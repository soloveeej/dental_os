"""Resumable parallel download against a local server that misbehaves like a busy data host:
redirects, stalls longer than the client timeout, 429 with Retry-After, connections cut mid-body."""

import hashlib
import http.server
import random
import threading
import time

import pytest

from alignerseg.download import DownloadError, download

DATA = random.Random(0).randbytes(3 << 20)
MD5 = hashlib.md5(DATA).hexdigest()


class _Server:
    def __init__(self, faults: float = 0.0, ranges: bool = True):
        self.faults, self.ranges = faults, ranges
        self.rng = random.Random(1)
        self.lock = threading.Lock()
        self.bytes_sent = 0
        self.budget = None  # after this many bytes every request stalls (server "goes away")
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.startswith("/missing"):
                    self.send_response(404)
                    self.end_headers()
                    return
                if self.path.startswith("/records"):  # like Zenodo: redirect to the storage
                    self.send_response(302)
                    self.send_header("Location", "/blob")
                    self.end_headers()
                    return
                with server.lock:
                    roll = server.rng.random()
                    exhausted = server.budget is not None and server.bytes_sent >= server.budget
                if exhausted:
                    time.sleep(1.0)
                    return
                if roll < server.faults * 0.4:
                    time.sleep(1.0)  # stall longer than the client timeout
                elif roll < server.faults * 0.7:
                    self.send_response(429)
                    self.send_header("Retry-After", "0")
                    self.end_headers()
                    return
                rng = self.headers.get("Range") if server.ranges else None
                start, end = 0, len(DATA) - 1
                if rng:
                    a, b = rng.split("=")[1].split("-")
                    start, end = int(a), min(int(b), len(DATA) - 1)
                body = DATA[start:end + 1]
                self.send_response(206 if rng else 200)
                if rng:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{len(DATA)}")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if roll < server.faults:  # cut the connection half-way through the body
                    body = body[: len(body) // 2]
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    return
                with server.lock:
                    server.bytes_sent += len(body)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/records/1/files/data.zip?download=1"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def server():
    srv = _Server(faults=0.35)
    yield srv
    srv.close()


FAST = dict(workers=4, chunk=128 << 10, timeout=0.4, backoff=0.01, progress_every=0.2, log=lambda s: None)


def test_download_survives_stalls_429_and_cut_connections(server, tmp_path):
    dead_mirror = server.url.replace("/records/1/files/", "/missing/")  # answers 404
    out = download([dead_mirror, server.url], tmp_path / "data.zip", md5=MD5, deadline_min=1, **FAST)
    assert out.read_bytes() == DATA
    assert not (tmp_path / "data.zip.part").exists() and not (tmp_path / "data.zip.part.json").exists()
    # a second call finds the finished file and transfers nothing
    sent = server.bytes_sent
    download(server.url, out, md5=MD5, **FAST)
    assert server.bytes_sent == sent


def test_interrupted_download_resumes_where_it_stopped(tmp_path):
    srv = _Server(faults=0.0)
    try:
        srv.budget = 1 << 20  # the server stops responding after the first megabyte
        out = tmp_path / "data.zip"
        with pytest.raises(DownloadError, match="run again"):
            download(srv.url, out, md5=MD5, deadline_min=1.5 / 60, **FAST)
        assert (tmp_path / "data.zip.part.json").exists()  # progress kept on disk
        first = srv.bytes_sent
        assert first >= 1 << 20
        srv.budget = None
        download(srv.url, out, md5=MD5, deadline_min=1, **FAST)
        assert out.read_bytes() == DATA
        # only the missing chunks again (+1 byte for the size probe)
        assert srv.bytes_sent - first <= len(DATA) - (1 << 20) + 1
    finally:
        srv.close()


def test_server_without_ranges_and_bad_checksum(tmp_path):
    srv = _Server(faults=0.0, ranges=False)
    try:
        out = download(srv.url, tmp_path / "a.zip", md5=MD5, deadline_min=1, **FAST)
        assert out.read_bytes() == DATA
        with pytest.raises(DownloadError, match="checksum"):
            download(srv.url, tmp_path / "b.zip", md5="0" * 32, deadline_min=1, **FAST)
        assert not (tmp_path / "b.zip").exists()
    finally:
        srv.close()
