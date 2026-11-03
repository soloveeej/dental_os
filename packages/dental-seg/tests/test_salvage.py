"""Files out of an incomplete ranged download: Bite2Text on 30.10.2026 stopped with every chunk but the
first one (8 MiB) on disk, after ditto refused the rest. The download state says which byte ranges are
missing; members inside them are lost, every other member comes out CRC-checked, re-runs are cheap."""

import io
import json
import random
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from alignerseg import download as dl
from alignerseg.salvage import SalvageError, done_fraction, missing_ranges, salvage_zip

CHUNK = 1 << 16
rng = random.Random(3)
MEMBERS = [("Bite2Text/README.txt", rng.randbytes(500)),
           ("Bite2Text/case_0001/photos/front.jpg", rng.randbytes(90_000)),
           ("Bite2Text/case_0001/ios/2026-02-25_1_UpperJaw.stl", rng.randbytes(150_000)),
           ("Bite2Text/case_0001/ios/2026-02-25_1_LowerJaw.stl", rng.randbytes(150_000)),
           ("Bite2Text/case_0002/ios/2026-02-25_2_UpperJaw.stl", rng.randbytes(150_000)),
           ("Bite2Text/case_0002/ios/2026-02-25_2_LowerJaw.stl", rng.randbytes(150_000)),
           ("__MACOSX/Bite2Text/._x.stl", b"junk")]


def _zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Bite2Text/", b"")
        for name, data in MEMBERS:
            z.writestr(name, data)
    return buf.getvalue()


def _partial(tmp_path, missing_chunks, data=None):
    data = data if data is not None else _zip_bytes()
    n = -(-len(data) // CHUNK)
    buf = bytearray(data)
    for i in missing_chunks:
        buf[i * CHUNK:(i + 1) * CHUNK] = bytes(len(buf[i * CHUNK:(i + 1) * CHUNK]))
    part = tmp_path / "bite2text_download.zip.part"
    part.write_bytes(bytes(buf))
    (tmp_path / "bite2text_download.zip.part.json").write_text(json.dumps(
        {"size": len(data), "chunk": CHUNK, "done": [i for i in range(n) if i not in missing_chunks]}))
    return part, data


def _offsets(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {i.filename: i.header_offset for i in z.infolist()}


def test_missing_ranges_and_fraction(tmp_path):
    st = {"size": 10 * CHUNK + 5, "chunk": CHUNK, "done": [1, 2, 4, 5, 6, 7, 8, 9]}
    assert missing_ranges(st) == [(0, CHUNK), (3 * CHUNK, 4 * CHUNK), (10 * CHUNK, 10 * CHUNK + 5)]
    part, data = _partial(tmp_path, [0])
    assert 0.8 < done_fraction(part) < 1.0


def test_salvage_without_the_first_chunk(tmp_path):
    part, data = _partial(tmp_path, [0])
    out = tmp_path / "src" / "bite2text_download"
    rep = salvage_zip(part, out, workers=3, log=lambda *a: None)
    # the first 64 KiB hold the README and the start of the photo; the meshes all lie after it
    assert rep["wanted"] == 4 and rep["extracted"] == 4 and rep["lost"] == 0 and rep["damaged"] == 0
    for name, body in MEMBERS[2:6]:
        assert (out / name).read_bytes() == body
    assert not (out / "Bite2Text" / "README.txt").exists()          # not a mesh: never extracted
    assert not list(out.rglob("*.salvage-tmp"))
    assert rep["by_extension"][".stl"] == 5 and rep["by_extension"][".jpg"] == 1

    # again: nothing to do, a truncated leftover is redone
    (out / MEMBERS[3][0]).write_bytes(MEMBERS[3][1][:1000])
    rep2 = salvage_zip(part, out, workers=2, log=lambda *a: None)
    assert rep2["already_there"] == 3 and rep2["extracted"] == 1
    assert (out / MEMBERS[3][0]).read_bytes() == MEMBERS[3][1]


def test_member_in_a_missing_chunk_is_lost_and_its_leftover_removed(tmp_path):
    data = _zip_bytes()
    victim = MEMBERS[4][0]
    off = _offsets(data)[victim]
    part, _ = _partial(tmp_path, [0, (off + 2000) // CHUNK], data)
    out = tmp_path / "out"
    (out / victim).parent.mkdir(parents=True)
    (out / victim).write_bytes(b"\0" * len(MEMBERS[4][1]))           # left by a blind attempt
    rep = salvage_zip(part, out, workers=2, log=lambda *a: None)
    assert victim in rep["lost_names"] and rep["damaged"] == 0
    assert not (out / victim).exists()
    assert (out / MEMBERS[5][0]).read_bytes() == MEMBERS[5][1]


def test_wrong_state_is_caught_by_the_crc(tmp_path):
    data = bytearray(_zip_bytes())
    off = _offsets(bytes(data))[MEMBERS[3][0]]
    data[off + 400:off + 500] = bytes(100)          # damaged, though the state says downloaded
    part, _ = _partial(tmp_path, [], bytes(data))
    rep = salvage_zip(part, tmp_path / "out", workers=2, log=lambda *a: None)
    assert rep["damaged"] == 1 and rep["extracted"] == 3
    assert not (tmp_path / "out" / MEMBERS[3][0]).exists()


def test_table_of_contents_missing(tmp_path):
    data = _zip_bytes()
    part, _ = _partial(tmp_path, [(len(data) - 1) // CHUNK], data)
    with pytest.raises(SalvageError):
        salvage_zip(part, tmp_path / "out", log=lambda *a: None)


def test_cli_salvage_zip(tmp_path, capsys):
    from alignerseg.cli import main

    part, _ = _partial(tmp_path, [0])
    main(["salvage-zip", "--part", str(part), "--out", str(tmp_path / "src"), "--report",
          str(tmp_path / "salvage.json")])
    rep = json.loads((tmp_path / "salvage.json").read_text())
    assert rep["extracted"] == 4
    assert "4 extracted" in capsys.readouterr().out


# ------------------------------------------------------------------ the download stops on a login page

PAGE = b"<html><head><title>Login | DITTO</title></head><body><form><input type=password name=p></form></body></html>"


def test_download_stops_when_the_site_starts_sending_its_login_page(tmp_path):
    data = random.Random(5).randbytes(40 * CHUNK)
    served = {"probe": False, "ok": 0}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            rng_h = self.headers.get("Range", "")
            with lock:
                probe = not served["probe"]
                served["probe"] = True
                # chunk 0 is refused from the start (as on ditto); after 8 chunks the session ends
                page = not probe and (rng_h.startswith("bytes=0-") or served["ok"] >= 8)
                if not page and not probe:
                    served["ok"] += 1
            if page:
                self.send_response(200)                 # the login page instead of the file
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(PAGE)))
                self.end_headers()
                self.wfile.write(PAGE)
                return
            a, b = rng_h.split("=")[1].split("-")
            a, b = int(a), min(int(b), len(data) - 1)
            self.send_response(206)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
            self.send_header("Content-Length", str(b - a + 1))
            self.end_headers()
            self.wfile.write(data[a:b + 1])

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/download/dataset/20/"
    lines = []
    t0 = time.time()
    try:
        dl._OPENER = None
        with pytest.raises(dl.DownloadError) as e:
            dl.download(url, tmp_path / "b.zip", workers=2, chunk=CHUNK, deadline_min=5, backoff=0.01,
                        log=lines.append, reject_html=True, page_quiet_s=1.0)
    finally:
        srv.shutdown()
    assert time.time() - t0 < 60                       # not the 5-minute deadline
    assert "web page" in str(e.value) and "Login | DITTO" in str(e.value)
    st = json.loads((tmp_path / "b.zip.part.json").read_text())
    assert 0 not in st["done"] and len(st["done"]) == 8  # what came is kept for the next run / salvage
    assert any("chunk 0" in s for s in lines)          # the chunk that never came is named in the log
