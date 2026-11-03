"""Files out of an incomplete zip download.

``download.py`` keeps a ranged download at its full size in ``<archive>.part`` and the chunks it
already has in ``<archive>.part.json`` ({size, chunk, done}). When the server stops serving the file
before the end (ditto.ing.unimore.it on 29.-30.10.2026: all of Bite2Text but its first 8 MiB), the
zip's table of contents at the end of the file is usually there. Every member that lies entirely in
downloaded chunks can then be extracted, and its CRC-32 checks it; members that touch a missing chunk
are reported as lost. Safe to run again: files already extracted with the right size are kept, and a
file left over for a lost member (an earlier attempt without the chunk map) is removed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

MESH_RE = r"\.(stl|ply|obj|off)$"
TMP_SUFFIX = ".salvage-tmp"


class SalvageError(RuntimeError):
    pass


def missing_ranges(state: dict) -> list[tuple[int, int]]:
    """[start, end) byte ranges of the chunks a ranged download does not have, merged."""
    size, chunk = int(state["size"]), int(state["chunk"])
    done = {int(i) for i in state.get("done", [])}
    out: list[tuple[int, int]] = []
    for i in range(-(-size // chunk)):
        if i in done:
            continue
        a, b = i * chunk, min(size, (i + 1) * chunk)
        if out and out[-1][1] == a:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def part_state(part) -> dict | None:
    """The download state next to ``<archive>.part`` (None if there is none or it is unreadable)."""
    p = Path(str(part) + ".json")
    try:
        st = json.loads(p.read_text())
        int(st["size"]), int(st["chunk"])
        return st
    except (OSError, ValueError, KeyError, TypeError):
        return None


def done_fraction(part) -> float:
    st = part_state(part)
    if not st:
        return 0.0
    size = int(st["size"])
    return 1.0 - sum(e - s for s, e in missing_ranges(st)) / max(size, 1)


def _overlaps(a: int, b: int, ranges) -> bool:
    return any(a < e and s < b for s, e in ranges)


def _parts(name: str) -> tuple[str, ...] | None:
    """Path parts of a member name, or None if it would leave the destination."""
    norm = name.replace("\\", "/")
    p = PurePosixPath(norm)
    if norm.startswith("/") or ".." in p.parts or (p.parts and p.parts[0].endswith(":")):
        return None
    return tuple(x for x in p.parts if x not in ("", "."))


def salvage_zip(part, out_dir, keep: str = MESH_RE, workers: int = 8, log=print) -> dict:
    """Extract the ``keep`` members of a (possibly incomplete) zip into ``out_dir``; a report dict."""
    part, out_dir = Path(part), Path(out_dir)
    size = part.stat().st_size
    st = part_state(part)
    if st is not None and int(st["size"]) != size:
        raise SalvageError(f"{part.name} is {size} bytes, its download state says {st['size']}")
    missing = missing_ranges(st) if st else []      # no state: the CRCs alone decide
    try:
        with zipfile.ZipFile(part) as z:
            infos = z.infolist()
            start_dir = getattr(z, "start_dir", None)
    except (zipfile.BadZipFile, OSError, ValueError, EOFError) as exc:
        raise SalvageError(f"the table of contents at the end of {part.name} is not readable ({exc}); "
                           "without it nothing can be recovered") from exc
    end_dir = size if start_dir is None else start_dir
    if start_dir is not None and _overlaps(start_dir, size, missing):
        raise SalvageError(f"the table of contents of {part.name} lies partly in the missing part")

    offsets = sorted({i.header_offset for i in infos} | {end_dir})
    span_end = {o: offsets[k + 1] for k, o in enumerate(offsets[:-1])}
    keep_re = re.compile(keep, re.I)
    by_ext: dict[str, int] = {}
    todo, lost, unsafe = [], [], []
    for info in infos:
        if info.is_dir():
            continue
        parts = _parts(info.filename)
        base = PurePosixPath(info.filename.replace("\\", "/")).name
        ext = PurePosixPath(base).suffix.lower() or "(none)"
        by_ext[ext] = by_ext.get(ext, 0) + 1
        if not keep_re.search(info.filename) or base.startswith("._") or "__MACOSX" in info.filename:
            continue
        if not parts:
            unsafe.append(info.filename)
            continue
        dest = out_dir.joinpath(*parts)
        end = span_end.get(info.header_offset, end_dir)
        if _overlaps(info.header_offset, max(end, info.header_offset + 30), missing):
            lost.append(info.filename)
            if dest.is_file():
                dest.unlink()                  # left by an attempt that did not know the gaps
            continue
        todo.append((info, dest))

    lock = threading.Lock()
    local = threading.local()
    opened: list[zipfile.ZipFile] = []
    stats = {"extracted": 0, "existing": 0, "done": 0}
    bad: list[str] = []
    t_last = [time.time()]

    def zf() -> zipfile.ZipFile:
        if getattr(local, "z", None) is None:
            local.z = zipfile.ZipFile(part)
            with lock:
                opened.append(local.z)
        return local.z

    def one(item):
        info, dest = item
        key = "existing"
        try:
            if not (dest.is_file() and dest.stat().st_size == info.file_size):
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + TMP_SUFFIX)
                try:
                    with zf().open(info) as src, open(tmp, "wb") as dst:   # CRC checked at the end
                        shutil.copyfileobj(src, dst, 1 << 20)
                    os.replace(tmp, dest)
                finally:
                    tmp.unlink(missing_ok=True)
                key = "extracted"
        except Exception as exc:  # noqa: BLE001 - one damaged member must not stop the rest
            dest.unlink(missing_ok=True)
            with lock:
                bad.append(f"{info.filename}: {exc}")
            key = None
        with lock:
            if key:
                stats[key] += 1
            stats["done"] += 1
            if time.time() - t_last[0] > 30:
                t_last[0] = time.time()
                log(f"  {stats['done']} of {len(todo)} files checked")

    try:
        with ThreadPoolExecutor(max(1, workers)) as ex:
            list(ex.map(one, todo))
    finally:
        for z in opened:
            z.close()
    rep = {
        "archive": part.name,
        "size_mb": round(size / 1e6, 1),
        "missing_mb": round(sum(e - s for s, e in missing) / 1e6, 1),
        "missing_ranges": [list(r) for r in missing[:50]],
        "members": len(infos),
        "by_extension": dict(sorted(by_ext.items(), key=lambda kv: (-kv[1], kv[0]))),
        "wanted": len(todo) + len(lost) + len(unsafe),
        "extracted": stats["extracted"],
        "already_there": stats["existing"],
        "lost": len(lost),
        "lost_names": lost[:50],
        "damaged": len(bad),
        "damaged_names": bad[:50],
        "unsafe_names": unsafe[:20],
    }
    log(f"{part.name}: {rep['wanted']} wanted files in the archive; {rep['extracted']} extracted, "
        f"{rep['already_there']} already there, {rep['lost']} lost in the missing part "
        f"({rep['missing_mb']} MB), {rep['damaged']} damaged")
    return rep
