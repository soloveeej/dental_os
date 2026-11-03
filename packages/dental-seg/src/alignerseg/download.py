"""Robust download of large files from slow or flaky servers (e.g. Zenodo).

The file is fetched as parallel HTTP range requests in fixed-size chunks. Every finished chunk
is flushed to disk and recorded in a small state file next to the output, so an interrupted
download resumes where it stopped, also after a pod restart. A stalled connection times out
and only its chunk is retried, with exponential backoff; HTTP 429/503 honour Retry-After.
The result is checked against an MD5 digest before it is moved into place; a valid partial
download is never thrown away.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

USER_AGENT = "aligner-seg/0.1 (dataset download)"


class DownloadError(RuntimeError):
    pass


def md5sum(path, block: int = 1 << 22) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(block), b""):
            h.update(b)
    return h.hexdigest()


_OPENER = None   # with a cookie jar when a site needs a signed-in session (ditto.py)


def use_cookies(path) -> None:
    """Send the cookies of a Netscape cookie file (only to their own sites) with every request."""
    global _OPENER
    import http.cookiejar

    jar = http.cookiejar.MozillaCookieJar(str(path))
    jar.load(ignore_discard=True, ignore_expires=True)
    _OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def _open(url: str, headers: dict, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
    if _OPENER is not None:
        return _OPENER.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def _is_html(r) -> bool:
    return "text/html" in (r.headers.get("Content-Type") or "").lower()


def html_title(data: bytes) -> str:
    """The <title> of a web page (what a site sent instead of the file), short and on one line."""
    import html
    import re

    m = re.search(rb"<title[^>]*>(.*?)</title>", data, re.I | re.S)
    if not m:
        return ""
    text = html.unescape(m.group(1).decode("utf-8", "replace"))
    return " ".join(text.split())[:80]


def _page_note(r) -> str:
    try:
        title = html_title(r.read(32768))
    except Exception:  # noqa: BLE001 - only a hint for the message
        title = ""
    return f" («{title}»)" if title else ""


def _retry_after(exc: Exception) -> float | None:
    if isinstance(exc, urllib.error.HTTPError) and exc.code in (429, 503):
        try:
            return min(300.0, max(0.0, float(exc.headers.get("Retry-After", ""))))
        except (TypeError, ValueError):
            return 30.0
    return None


def _wait(exc, attempt: int, backoff: float) -> float:
    ra = _retry_after(exc)
    base = ra if ra is not None else min(60.0, backoff * 2 ** min(attempt, 6))
    return base * random.uniform(0.8, 1.2)


def probe(urls: list[str], timeout: float, backoff: float, tries: int = 8, reject_html: bool = False):
    """(total size, range support, URLs that serve the file) from 1-byte range requests.

    A URL answering 4xx (other than 429) is dropped, so a wrong mirror costs nothing later."""
    alive, dead, size, ranged, last = [], set(), None, False, None
    for attempt in range(tries):
        for url in urls:
            if url in alive or url in dead:
                continue
            try:
                with _open(url, {"Range": "bytes=0-0"}, timeout) as r:
                    if reject_html and _is_html(r):
                        dead.add(url)
                        last = DownloadError(f"{url} serves a web page{_page_note(r)}, not a file "
                                             "(sign-in needed, or the link has expired)")
                        continue
                    tail = (r.headers.get("Content-Range") or "").rsplit("/", 1)[-1].strip()
                    if r.status == 206 and tail.isdigit():
                        s, rg = int(tail), True
                    else:
                        s, rg = int(r.headers.get("Content-Length") or 0), False
                if size is None:
                    size, ranged = s, rg
                if s == size:
                    alive.append(url)
                else:
                    dead.add(url)
            except urllib.error.HTTPError as exc:
                last = exc
                if 400 <= exc.code < 500 and exc.code != 429:
                    dead.add(url)
            except Exception as exc:  # noqa: BLE001 - network errors of every kind are retried
                last = exc
        pending = [u for u in urls if u not in alive and u not in dead]
        if alive and (not pending or attempt >= 1):
            return size, ranged, alive
        if not pending:
            break
        time.sleep(_wait(last, attempt, backoff))
    raise DownloadError(f"server not reachable ({last})")


class _Progress:
    def __init__(self, total: int, have: int, log, interval: float):
        self.total, self.have, self.log, self.interval = total, have, log, interval
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.t = threading.Thread(target=self._run, daemon=True)

    def add(self, n: int):
        with self.lock:
            self.have += n

    def _run(self):
        last_t, last_have = time.time(), self.have
        while not self.stop.wait(self.interval):
            now, have = time.time(), self.have
            speed = (have - last_have) / max(now - last_t, 1e-6)
            eta = (self.total - have) / speed / 60 if speed > 0 else float("inf")
            eta_s = f"~{eta:.0f} min left" if math.isfinite(eta) else "waiting for the server"
            self.log(f"  {100 * have / self.total:5.1f}%  {have / 1e6:7.0f} of {self.total / 1e6:.0f} MB"
                     f"  {speed / 1e6:5.1f} MB/s  {eta_s}")
            last_t, last_have = now, have


def _single_stream(urls, out: Path, md5, timeout, backoff, deadline, log, reject_html: bool = False) -> Path:
    """Fallback for servers without range support: whole-file attempts until the deadline."""
    part = out.with_name(out.name + ".part")
    attempt = 0
    while time.time() < deadline:
        prog = None
        try:
            with _open(urls[attempt % len(urls)], {}, timeout) as r, open(part, "wb") as fh:
                if reject_html and _is_html(r):
                    raise DownloadError("the server sent a web page, not a file "
                                        "(sign-in needed, or the link has expired)")
                total = int(r.headers.get("Content-Length") or 0)
                if total:
                    prog = _Progress(total, 0, log, 30.0)
                    prog.t.start()
                for b in iter(lambda: r.read(1 << 20), b""):
                    fh.write(b)
                    if prog:
                        prog.add(len(b))
            break
        except DownloadError:
            raise
        except Exception as exc:  # noqa: BLE001
            attempt += 1
            log(f"  retry {attempt}: {exc}")
            time.sleep(_wait(exc, attempt, backoff))
        finally:
            if prog:
                prog.stop.set()
    else:
        raise DownloadError("download did not finish before the deadline")
    if md5 and md5sum(part) != md5:
        part.unlink()
        raise DownloadError("checksum mismatch: the file arrived corrupted; run again")
    os.replace(part, out)
    return out


def download(urls, out, md5: str | None = None, workers: int = 6, chunk: int = 8 << 20,
             timeout: float = 60.0, deadline_min: float = 120.0, backoff: float = 3.0,
             progress_every: float = 30.0, log=print, reject_html: bool = False,
             page_quiet_s: float = 60.0) -> Path:
    """``reject_html``: a web page instead of the file is an error (sites that need a sign-in send
    their login page); off by default, as before, for the dataset servers that never do. With it, the
    download stops (chunks on disk kept) once only web pages have come for ``page_quiet_s`` seconds."""
    urls = [urls] if isinstance(urls, str) else list(urls)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        if md5 is None or md5sum(out) == md5:
            log(f"already downloaded: {out}")
            return out
        # possibly another tool's unfinished download: leave it, the finished file replaces it
        log(f"{out.name} exists but its checksum differs; downloading a fresh copy")
    deadline = time.time() + 60 * deadline_min
    total, ranged, urls = probe(urls, timeout, backoff, reject_html=reject_html)
    if not ranged or total <= 0:
        log("server does not support resuming; downloading in one piece")
        return _single_stream(urls, out, md5, timeout, backoff, deadline, log, reject_html)

    part = out.with_name(out.name + ".part")
    state_path = out.with_name(out.name + ".part.json")
    n_chunks = math.ceil(total / chunk)
    done: set[int] = set()
    if part.exists() and state_path.exists():
        try:
            st = json.loads(state_path.read_text())
            if st.get("size") == total and st.get("chunk") == chunk and part.stat().st_size == total:
                done = {int(i) for i in st.get("done", [])}
        except (ValueError, OSError):
            done = set()
    if not done:
        with open(part, "wb") as fh:
            fh.truncate(total)
    size_of = lambda i: min(total, (i + 1) * chunk) - i * chunk  # noqa: E731
    have = sum(size_of(i) for i in done)
    if done:
        log(f"resuming: {100 * have / total:.1f}% already on disk")
    log(f"downloading {total / 1e6:.0f} MB in {n_chunks} chunks, {workers} connections")

    fd = os.open(part, os.O_RDWR)
    lock = threading.Lock()
    prog = _Progress(total, have, log, progress_every)
    # a site that needs a sign-in answers with its login page once the session ends (ditto, 29.10.2026,
    # after ~2 h). When only such pages have come for a while, the download stops at once (the chunks on
    # disk stay) instead of retrying until the deadline; a single refused chunk does not stop the others
    abort = threading.Event()
    pages = {"since_ok": 0, "note": "", "last_ok": time.time()}

    def save_state():
        tmp = state_path.with_name(state_path.name + ".tmp")
        tmp.write_text(json.dumps({"size": total, "chunk": chunk, "done": sorted(done)}))
        os.replace(tmp, state_path)

    def fetch(i: int) -> bool:
        start, end = i * chunk, i * chunk + size_of(i) - 1
        attempt = 0
        while time.time() < deadline and not abort.is_set():
            try:
                with _open(urls[(i + attempt) % len(urls)], {"Range": f"bytes={start}-{end}"}, timeout) as r:
                    if reject_html and _is_html(r):
                        note = _page_note(r)
                        with lock:
                            pages["since_ok"] += 1
                            pages["note"] = note
                            if pages["since_ok"] >= 3 and time.time() - pages["last_ok"] >= page_quiet_s:
                                abort.set()
                        raise DownloadError(f"HTTP {r.status}: a web page{note} instead of the file")
                    if r.status != 206:
                        raise DownloadError(f"HTTP {r.status}: range request ignored")
                    buf = bytearray()
                    for b in iter(lambda: r.read(1 << 20), b""):
                        buf += b
                if len(buf) != end - start + 1:
                    raise OSError(f"short read: {len(buf)} of {end - start + 1} bytes")
                view, pos = memoryview(bytes(buf)), start
                while view:
                    written = os.pwrite(fd, view, pos)
                    view, pos = view[written:], pos + written
                os.fsync(fd)
                with lock:
                    done.add(i)
                    save_state()
                    pages["since_ok"], pages["last_ok"] = 0, time.time()
                prog.add(len(buf))
                return True
            except Exception as exc:  # noqa: BLE001
                attempt += 1
                if attempt in (3, 10) or attempt % 50 == 0:      # a chunk that keeps failing is visible
                    log(f"  chunk {i} (bytes {start}-{end}): attempt {attempt} failed: {exc}")
                if abort.is_set():
                    break
                time.sleep(_wait(exc, attempt, backoff))
        return False

    prog.t.start()
    try:
        with ThreadPoolExecutor(max(1, workers)) as ex:
            list(ex.map(fetch, [i for i in range(n_chunks) if i not in done]))
    finally:
        prog.stop.set()
        os.close(fd)
    if len(done) < n_chunks:
        have = sum(size_of(i) for i in done)
        if abort.is_set():
            raise DownloadError(f"the server now sends a web page{pages['note']} instead of the file "
                                f"(the session ended or access was withdrawn); {100 * have / total:.1f}% "
                                "is saved and the next run continues from there")
        raise DownloadError(f"stopped at {100 * have / total:.1f}% (deadline reached); "
                            "run again to continue from here")
    if md5 and md5sum(part) != md5:
        part.unlink()
        state_path.unlink(missing_ok=True)
        raise DownloadError("checksum mismatch: the file arrived corrupted; run again to download it anew")
    os.replace(part, out)
    state_path.unlink(missing_ok=True)
    log(f"download complete{', md5 ok' if md5 else ''}: {out}")
    return out


# ------------------------------------------------------------------ OSF projects

OSF_API = "https://api.osf.io/v2"


def _get_json(url: str, timeout: float = 60.0, tries: int = 6, backoff: float = 3.0) -> dict:
    last = None
    for attempt in range(tries):
        try:
            with _open(url, {"Accept": "application/vnd.api+json"}, timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403, 404, 410):
                break
            time.sleep(_wait(exc, attempt, backoff))
    raise DownloadError(f"OSF listing failed for {url}: {last}")


def osf_list(node: str, api: str = OSF_API, timeout: float = 60.0, log=None, provider: str | None = None,
             children: bool = True) -> list[dict]:
    """All files of an OSF project: every storage provider (osfstorage and add-ons) and every
    child component, folders walked recursively: [{"path", "name", "size", "md5", "sha256", "url"}].
    ``provider`` limits the listing to one storage (e.g. "osfstorage"), ``children=False`` skips
    the components. Parts that cannot be listed (private add-ons or components) are skipped with a note."""
    api = api.rstrip("/")
    out: list[dict] = []
    seen: set = set()

    def note(msg):
        if log:
            log(msg)

    def walk(url: str, prefix: str):
        while url:
            page = _get_json(url, timeout)
            for item in page.get("data", []):
                a = item.get("attributes", {})
                if a.get("kind") == "folder":
                    rel = item.get("relationships", {}).get("files", {}).get("links", {}).get("related", {})
                    href = rel.get("href") if isinstance(rel, dict) else rel
                    if href:
                        try:
                            walk(href, prefix + a.get("name", "") + "/")
                        except DownloadError as exc:
                            note(f"  skipped {prefix}{a.get('name', '')}/: {exc}")
                    continue
                h = (a.get("extra") or {}).get("hashes") or {}
                out.append({"path": prefix + a.get("name", ""), "name": a.get("name", ""), "size": a.get("size"),
                            "md5": h.get("md5"), "sha256": h.get("sha256"),
                            "url": (item.get("links") or {}).get("download")})
            url = (page.get("links") or {}).get("next")

    def walk_node(nid: str, prefix: str, depth: int = 0):
        if nid in seen or depth > 4:
            return
        seen.add(nid)
        try:
            if provider:
                walk(f"{api}/nodes/{nid}/files/{provider}/", f"{prefix}{provider}/")
            else:
                walk(f"{api}/nodes/{nid}/files/?page%5Bsize%5D=100", prefix)   # all storage providers
        except DownloadError as exc:
            note(f"  skipped files of {prefix or nid}: {exc}")
        if not children:
            return
        url = f"{api}/nodes/{nid}/children/?page%5Bsize%5D=100"
        while url:
            try:
                page = _get_json(url, timeout)
            except DownloadError as exc:
                note(f"  skipped components of {prefix or nid}: {exc}")
                return
            for item in page.get("data", []):
                cid = item.get("id")
                if cid:
                    title = (item.get("attributes") or {}).get("title") or cid
                    walk_node(cid, f"{prefix}{title}/", depth + 1)
            url = (page.get("links") or {}).get("next")

    walk_node(node, "")
    return out


def osf_download(node: str, out_dir, include: str = r"\.zip$", exclude: str = r"landmark|kpt|keypoint|sample",
                 max_gb: float = 60.0, workers: int = 6, api: str = OSF_API, log=print) -> list[Path]:
    """Download the matching files of an OSF project (resumable, md5-checked when OSF has it)."""
    import re

    listing = osf_list(node, api, log=log)
    files = [f for f in listing if f["url"] and re.search(include, f["path"], re.I)
             and not (exclude and re.search(exclude, f["path"], re.I))]
    if not files:
        seen = "; ".join(f"{f['path']} ({(f['size'] or 0) / 1e6:.0f} MB)" for f in listing[:30]) or "nothing"
        raise DownloadError(f"no files matching {include!r} in OSF project {node}; found: {seen}")
    total = sum(f["size"] or 0 for f in files)
    log(f"OSF {node}: {len(files)} files, {total / 1e9:.2f} GB")
    for f in files:
        log(f"  {f['path']}  {(f['size'] or 0) / 1e6:.0f} MB  md5={f['md5'] or '-'}")
    if total > max_gb * 1e9:
        raise DownloadError(f"{total / 1e9:.1f} GB is more than the {max_gb:.0f} GB limit")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for f in files:
        dest = out_dir / f["name"]
        log(f"--- {f['name']}")
        download([f["url"]], dest, md5=f["md5"], workers=workers, log=log)
        paths.append(dest)
    return paths


def osf_file_info(guid: str, api: str = OSF_API, timeout: float = 60.0) -> dict:
    """{"name", "size", "md5", "url"} of one OSF file given by its short id (the ``abcde`` of
    osf.io/abcde/), or {} when the API does not answer."""
    api = api.rstrip("/")
    for url in (f"{api}/files/{guid}/", f"{api}/guids/{guid}/"):
        try:
            page = _get_json(url, timeout, tries=3)
        except DownloadError:
            continue
        item = page.get("data") or {}
        if isinstance(item, list):
            item = item[0] if item else {}
        a = item.get("attributes") or {}
        if a.get("kind", "file") != "file":
            continue
        h = (a.get("extra") or {}).get("hashes") or {}
        link = (item.get("links") or {}).get("download")
        if a.get("name") or link:
            return {"name": a.get("name"), "size": a.get("size"), "md5": h.get("md5"), "url": link}
    return {}


def osf_download_files(files: dict, out_dir, api: str = OSF_API, osf_base: str = "https://osf.io",
                       max_gb: float = 60.0, workers: int = 6, chunk: int = 32 << 20, log=print) -> list[Path]:
    """Download OSF files given by short id, {local file name: id}: resumable, MD5-checked when the
    API gives the digest, else fetched from osf.io/download/<id>/ without a digest. A ``.zip`` that
    does not open as an archive (e.g. an error page) is set aside as ``.bad`` and reported."""
    import zipfile

    rows = []
    for name, guid in files.items():
        info = osf_file_info(guid, api)
        direct = f"{osf_base.rstrip('/')}/download/{guid}/"
        urls = list(dict.fromkeys(u for u in (info.get("url"), direct) if u))
        if info.get("name") and info["name"] != name:
            log(f"  note: OSF names {guid} '{info['name']}'; saved as {name}")
        rows.append({"name": name, "guid": guid, "size": info.get("size"), "md5": info.get("md5"), "urls": urls})
    known = sum(r["size"] or 0 for r in rows)
    log(f"OSF: {len(rows)} files, {known / 1e9:.2f} GB" + ("" if all(r["size"] for r in rows) else
                                                          " (+ files of unknown size)"))
    for r in rows:
        size = f"{r['size'] / 1e6:.0f} MB" if r["size"] else "size unknown"
        log(f"  {r['name']}  (osf.io/{r['guid']})  {size}  md5={r['md5'] or '-'}")
    if known > max_gb * 1e9:
        raise DownloadError(f"{known / 1e9:.1f} GB is more than the {max_gb:.0f} GB limit")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for r in rows:
        dest = out_dir / r["name"]
        log(f"--- {r['name']}")
        download(r["urls"], dest, md5=r["md5"], workers=workers, chunk=chunk, log=log)
        if dest.suffix.lower() == ".zip" and not zipfile.is_zipfile(dest):
            bad = dest.with_name(dest.name + ".bad")
            os.replace(dest, bad)
            raise DownloadError(f"{r['name']} arrived but is not a zip archive (kept as {bad.name}); "
                                "the server sent something else, e.g. an error page")
        paths.append(dest)
    return paths


# ------------------------------------------------------------------ Zenodo records

ZENODO = "https://zenodo.org"


def zenodo_parse_files(record: dict, record_id: str, base: str = ZENODO) -> list[dict]:
    """File list of a Zenodo record JSON (InvenioRDM ``files`` list, the ``files.entries`` map of
    the files endpoint, or the legacy ``filename`` / ``filesize`` form) -> [{name, size, md5, urls}]."""
    files = record.get("files", record.get("entries", []))
    if isinstance(files, dict):
        files = files.get("entries", files)
        files = list(files.values()) if isinstance(files, dict) else files
    out = []
    for f in files or []:
        if not isinstance(f, dict):
            continue
        name = f.get("key") or f.get("filename") or f.get("name")
        if not name:
            continue
        md5 = str(f.get("checksum") or "")
        md5 = md5.split(":", 1)[1] if md5.startswith("md5:") else (md5 if len(md5) == 32 else None)
        links = f.get("links") or {}
        # the record page link first (what worked for Poseidon3D), then the API content links;
        # a link to a file's metadata (no /content) would return JSON instead of the file
        urls = [f"{base}/records/{record_id}/files/{name}?download=1",
                f"{base}/api/records/{record_id}/files/{name}/content"]
        urls += [u for u in (links.get("content"), links.get("self")) if u and str(u).endswith("/content")]
        seen, uniq = set(), []
        for u in urls:
            if u not in seen:
                seen.add(u)
                uniq.append(u)
        out.append({"name": name, "size": int(f.get("size") or f.get("filesize") or 0), "md5": md5,
                    "urls": uniq})
    return out


def zenodo_files(record_id: str, base: str = ZENODO, timeout: float = 60.0, tries: int = 6,
                 backoff: float = 3.0) -> list[dict]:
    last = None
    for url in (f"{base}/api/records/{record_id}", f"{base}/api/records/{record_id}/files"):
        for attempt in range(tries):
            try:
                with _open(url, {"Accept": "application/json"}, timeout) as r:
                    files = zenodo_parse_files(json.loads(r.read().decode("utf-8")), record_id, base)
                if files:
                    return files
                last = DownloadError(f"{url}: no files listed")
                break
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                last = exc
                if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403, 404, 410):
                    break
                time.sleep(_wait(exc, attempt, backoff))
    raise DownloadError(f"Zenodo record {record_id}: file list not available ({last})")


def zenodo_download(record_id: str, out_dir, include: str = r".", exclude: str = "", max_gb: float = 60.0,
                    workers: int = 6, deadline_min: float = 240.0, base: str = ZENODO, log=print) -> list[Path]:
    """Every matching file of a public Zenodo record, resumable and md5-checked (Zenodo lists the
    digests). ``out_dir/.complete`` marks a finished download."""
    import re

    files = [f for f in zenodo_files(record_id, base) if re.search(include, f["name"], re.I)
             and not (exclude and re.search(exclude, f["name"], re.I))]
    if not files:
        raise DownloadError(f"Zenodo record {record_id}: no files match {include!r}")
    total = sum(f["size"] for f in files)
    log(f"Zenodo {record_id}: {len(files)} files, {total / 1e9:.2f} GB")
    if total > max_gb * 1e9:
        raise DownloadError(f"{total / 1e9:.1f} GB is more than the {max_gb:.0f} GB limit")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for f in files:
        log(f"--- {f['name']}  {f['size'] / 1e6:.0f} MB  md5={f['md5'] or '-'}")
        paths.append(download(f["urls"], out_dir / f["name"], md5=f["md5"], workers=workers,
                              deadline_min=deadline_min, log=log))
    (out_dir / ".complete").write_text("\n".join(f["name"] for f in files) + "\n")
    return paths
