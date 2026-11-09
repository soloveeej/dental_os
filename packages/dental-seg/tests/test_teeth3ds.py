import hashlib
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest

from alignerseg.download import DownloadError, osf_download, osf_list
from alignerseg.io import load_mesh, read_labels_json
from alignerseg.synth import write_teeth3ds_archives
from alignerseg.teeth3ds import import_teeth3ds, parse_obj


def test_parse_obj_keeps_file_vertex_order():
    obj = b"""# test
v 0 0 0 0.5 0.5 0.5
v 1 0 0 0.5 0.5 0.5
v 9 9 9 0.5 0.5 0.5
v 1 1 0
v 0 1 0
vn 0 0 1
f 1 2 4 5
f 1//1 2//1 4//1
f -5 -4 -2
"""
    V, F = parse_obj(obj)
    assert len(V) == 5                       # the unused vertex 3 stays, so labels keep lining up
    assert F.tolist() == [[0, 1, 3], [0, 3, 4], [0, 1, 3], [0, 1, 3]]
    assert np.allclose(V[2], [9, 9, 9])


def test_import_synthetic_archives(tmp_path):
    names = write_teeth3ds_archives(tmp_path / "t3ds", n_patients=6, seed=3, spacing=0.9)
    zips = sorted((tmp_path / "t3ds" / "zips").glob("*.zip"))
    assert len(zips) == 2 and len(names) == 12
    s = import_teeth3ds(zips, tmp_path / "raw", tmp_path / "rep", split_dir=tmp_path / "t3ds" / "split",
                        workers=2, render=False)
    assert s["accepted"] == 12 and s["excluded"] == 0, s
    assert s["split_source"] == "official Teeth3DS split"
    split = json.loads((tmp_path / "rep" / "split.json").read_text())
    official_test = set((tmp_path / "t3ds" / "split" / "testing_upper.txt").read_text().split()) | \
        set((tmp_path / "t3ds" / "split" / "testing_lower.txt").read_text().split())
    assert set(split["test"]) == official_test
    for n in names:
        m = load_mesh(tmp_path / "raw" / n / f"{n}.ply")
        lab = read_labels_json(tmp_path / "raw" / n / f"{n}.json")["labels"]
        assert len(lab) == len(m.vertices)


def test_a_mislabelled_test_scan_is_excluded_but_stays_in_the_official_test_list(tmp_path):
    """Like the real test scans the import rejects (pod run 2-2, D-55): the scan lives only in the zips."""
    names = write_teeth3ds_archives(tmp_path / "t3ds", n_patients=6, seed=3, spacing=0.9, mislabel_test=1)
    zips = sorted((tmp_path / "t3ds" / "zips").glob("*.zip"))
    s = import_teeth3ds(zips, tmp_path / "raw", tmp_path / "rep", split_dir=tmp_path / "t3ds" / "split",
                        workers=2, render=False)
    assert s["accepted"] == 11 and s["excluded"] == 1, s
    assert any("wrong side of the midline" in r for r in s["top_exclusion_reasons"]), s
    official_test = set((tmp_path / "t3ds" / "split" / "testing_upper.txt").read_text().split()) | \
        set((tmp_path / "t3ds" / "split" / "testing_lower.txt").read_text().split())
    rejected = [n for n in names if not (tmp_path / "raw" / n).exists()]
    assert len(rejected) == 1 and rejected[0] in official_test


class _FakeOSF(BaseHTTPRequestHandler):
    files = {}

    def log_message(self, *a):
        pass

    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.api+json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _status(self, code, headers=()):
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"

        def f(name, key=None):
            key = key or name
            data = self.files[key]
            return {"attributes": {"kind": "file", "name": name, "size": len(data),
                                   "extra": {"hashes": {"md5": hashlib.md5(data).hexdigest()}}},
                    "links": {"download": f"{base}/download/{key}"}}

        def folder(name, href):
            return {"attributes": {"kind": "folder", "name": name},
                    "relationships": {"files": {"links": {"related": {"href": base + href}}}}}

        split = ("training_upper.txt", "training_lower.txt", "testing_upper.txt", "testing_lower.txt")
        # root node: one storage provider, one private add-on, one child component
        if self.path.startswith("/v2/nodes/abcde/files/?"):
            return self._json({"data": [folder("osfstorage", "/v2/nodes/abcde/files/osfstorage/"),
                                        folder("googledrive", "/v2/private/")], "links": {"next": None}})
        if self.path == "/v2/nodes/abcde/files/osfstorage/":
            return self._json({"data": [f("data_part_1.zip"), folder("more", "/v2/folder/1/"),
                                        folder("Teeth3DS_train_test_split", "/v2/folder/t3ds/"),
                                        folder("3DTeethLand_challenge_train_test_split", "/v2/folder/land/")],
                               "links": {"next": f"{base}/v2/page2"}})
        if self.path == "/v2/page2":
            return self._json({"data": [f("landmarks.zip"), f("readme.txt")], "links": {"next": None}})
        if self.path == "/v2/folder/1/":
            return self._json({"data": [f("data_part_2.zip")], "links": {"next": None}})
        if self.path in ("/v2/folder/t3ds/", "/v2/folder/land/"):
            tag = self.path.split("/")[3]
            return self._json({"data": [f(n, f"{tag}/{n}") for n in split], "links": {"next": None}})
        if self.path.startswith("/v2/nodes/abcde/children/?"):
            return self._json({"data": [{"id": "kid01", "attributes": {"title": "Part 3"}}], "links": {"next": None}})
        if self.path.startswith("/v2/nodes/kid01/files/?"):
            return self._json({"data": [folder("osfstorage", "/v2/nodes/kid01/files/osfstorage/")],
                               "links": {"next": None}})
        if self.path == "/v2/nodes/kid01/files/osfstorage/":
            return self._json({"data": [f("data_part_3.zip")], "links": {"next": None}})
        if self.path.startswith("/v2/nodes/kid01/children/?"):
            return self._json({"data": [], "links": {"next": None}})
        if self.path == "/v2/private/":
            return self._status(401)
        # files by short id: g0001 via /files/, g0002 via /guids/, g0003 and g0004 only directly
        if self.path == "/v2/files/g0001/":
            return self._json({"data": f("data_part_1.zip", "p1.zip")})
        if self.path == "/v2/guids/g0002/":
            return self._json({"data": f("data_part_2.zip", "p2.zip")})
        if self.path.startswith(("/v2/files/", "/v2/guids/")):
            return self._status(404)
        if self.path == "/osf/download/g0003/":
            return self._status(302, [("Location", f"{base}/download/p3.zip")])
        if self.path == "/osf/download/g0004/":   # an error page instead of the archive
            body = b"<html><body>Service unavailable</body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/download/"):
            data = self.files[self.path[len("/download/"):]]
            rng = self.headers.get("Range")
            if rng:
                a, b = rng.split("=")[1].split("-")
                a, b = int(a), min(int(b), len(data) - 1)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
                chunk = data[a:b + 1]
            else:
                self.send_response(200)
                chunk = data
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            self.wfile.write(chunk)
            return
        self.send_response(404)
        self.end_headers()


def _zip_bytes(seed: int, n: int = 300_000) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr(f"scan{seed}/scan{seed}_upper.obj", np.random.default_rng(seed).bytes(n))
    return buf.getvalue()


def _fake_osf_files():
    rng = np.random.default_rng(0)
    files = {n: rng.bytes(300_000) for n in ("data_part_1.zip", "data_part_2.zip", "data_part_3.zip",
                                             "landmarks.zip", "readme.txt")}
    files.update({f"p{i}.zip": _zip_bytes(i) for i in (1, 2, 3)})
    for tag in ("t3ds", "land"):
        for n in ("training_upper.txt", "training_lower.txt", "testing_upper.txt", "testing_lower.txt"):
            files[f"{tag}/{n}"] = "\n".join(f"{tag}{k:03d}_{n.split('_')[1][:-4]}" for k in range(12)).encode()
    return files


def _serve():
    _FakeOSF.files = _fake_osf_files()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FakeOSF)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def test_osf_listing_and_download(tmp_path):
    srv, base = _serve()
    try:
        api = f"{base}/v2"
        notes = []
        listing = osf_list("abcde", api=api, log=notes.append)
        paths = {x["path"] for x in listing}
        assert {"Part 3/osfstorage/data_part_3.zip", "osfstorage/data_part_1.zip", "osfstorage/landmarks.zip",
                "osfstorage/more/data_part_2.zip", "osfstorage/readme.txt",
                "osfstorage/Teeth3DS_train_test_split/testing_lower.txt"} <= paths and len(paths) == 13
        assert any("googledrive" in n for n in notes)            # the private add-on is skipped, not fatal
        only_root = osf_list("abcde", api=api, provider="osfstorage", children=False)
        assert not any(x["path"].startswith("Part 3/") for x in only_root) and len(only_root) == 12
        got = osf_download("abcde", tmp_path / "zips", api=api, log=lambda s: None, workers=2)
        assert sorted(p.name for p in got) == ["data_part_1.zip", "data_part_2.zip", "data_part_3.zip"]
        for p in got:
            assert p.read_bytes() == _FakeOSF.files[p.name]
    finally:
        srv.shutdown()


def test_teeth3ds_download_by_osf_id(tmp_path, monkeypatch):
    import alignerseg.teeth3ds as t3

    srv, base = _serve()
    try:
        monkeypatch.setattr(t3, "OSF_PARTS", {"data_part_1.zip": "g0001", "data_part_2.zip": "g0002",
                                              "data_part_3.zip": "g0003"})
        log = []
        got = t3.download_teeth3ds(tmp_path / "zips", split_dir=tmp_path / "split", node="abcde",
                                   api=f"{base}/v2", osf_base=f"{base}/osf", workers=3, log=log.append)
        assert [p.name for p in got] == ["data_part_1.zip", "data_part_2.zip", "data_part_3.zip"]
        for i, p in enumerate(got, 1):                         # /files/, /guids/, and the redirect path
            assert p.read_bytes() == _FakeOSF.files[f"p{i}.zip"]
        assert any("size unknown" in s for s in log)            # g0003: no API record, no digest
        for n in ("training_upper.txt", "testing_lower.txt"):   # the Teeth3DS split, not the 3DTeethLand one
            assert (tmp_path / "split" / n).read_bytes() == _FakeOSF.files[f"t3ds/{n}"]
        # a server answering with an error page: the bad file is set aside and reported
        monkeypatch.setattr(t3, "OSF_PARTS", {"data_part_4.zip": "g0004"})
        with pytest.raises(DownloadError, match="not a zip"):
            t3.download_teeth3ds(tmp_path / "zips", api=f"{base}/v2", osf_base=f"{base}/osf", log=lambda s: None)
        assert (tmp_path / "zips" / "data_part_4.zip.bad").exists()
        assert not (tmp_path / "zips" / "data_part_4.zip").exists()
    finally:
        srv.shutdown()
