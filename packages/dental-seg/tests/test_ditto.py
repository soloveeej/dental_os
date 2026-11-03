"""ditto.ing.unimore.it sign-in against a small local stand-in of its Django login (the real form,
checked on 29.10.2026: POST to /login/ with csrfmiddlewaretoken, username, password; a dataset
archive at /download/dataset/<id>/ redirects to /login/?next=... without a session)."""

import io
import threading
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from alignerseg import download as dl
from alignerseg.ditto import LoginError, check, load, login, login_form, save

ARCHIVE = io.BytesIO()
with zipfile.ZipFile(ARCHIVE, "w") as z:
    z.writestr("case_0001/ios/2026-02-25_1_UpperJaw.stl", b"solid x\nendsolid x\n")
ARCHIVE = ARCHIVE.getvalue()
LOGIN_PAGE = """<html><body><form method="post">
<input type="hidden" name="csrfmiddlewaretoken" value="tok123">
<input type="text" name="username"><input type="password" name="password">
<button type="submit">Sign in</button></form></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _cookies(self):
        out = {}
        for part in (self.headers.get("Cookie") or "").split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                out[k] = v
        return out

    def _send(self, code, body=b"", ctype="text/html; charset=utf-8", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/login/":
            self._send(200, LOGIN_PAGE.encode(), headers=[("Set-Cookie", "csrftoken=c1; Path=/")])
        elif path == "/download/dataset/20/":
            if self._cookies().get("sessionid") != "s3cr3t":
                self._send(302, headers=[("Location", "/login/?next=/download/dataset/20/")])
            else:
                self._send(200, ARCHIVE, "application/zip",
                           [("Content-Disposition", 'attachment; filename="Bite2Text.zip"')])
        else:
            self._send(200, b"<html>home</html>")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        form = urllib.parse.parse_qs(self.rfile.read(n).decode())
        ok = (form.get("csrfmiddlewaretoken") == ["tok123"] and self._cookies().get("csrftoken") == "c1"
              and (self.headers.get("Referer") or "").endswith("/login/")
              and form.get("username") == ["ivan@example.com"] and form.get("password") == ["pw"])
        if ok:
            self._send(302, headers=[("Location", "/"), ("Set-Cookie", "sessionid=s3cr3t; Path=/; HttpOnly")])
        else:
            self._send(200, LOGIN_PAGE.encode())


@pytest.fixture()
def site():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_login_form_of_the_real_page():
    f = login_form(LOGIN_PAGE)
    assert f["user"] == "username" and f["password"] == "password"
    assert f["fields"] == {"csrfmiddlewaretoken": "tok123"} and f["action"] == ""
    assert login_form("<form><input name='q'></form>") is None


def test_login_check_and_cookie_download(site, tmp_path):
    url = f"{site}/download/dataset/20/"
    with pytest.raises(LoginError):
        login("ivan@example.com", "wrong", base=site)
    jar = login("ivan@example.com", "pw", base=site)
    assert "sessionid" in {c.name for c in jar}
    r = check(jar, url)
    assert r["ok"] and r["name"] == "Bite2Text.zip"
    save(jar, tmp_path / "ck.txt")
    assert (tmp_path / "ck.txt").stat().st_mode & 0o077 == 0
    assert "pw" not in (tmp_path / "ck.txt").read_text()
    assert check(load(tmp_path / "ck.txt"), url)["ok"]

    # without the session the downloader refuses the login page instead of saving it as the archive
    dl._OPENER = None
    with pytest.raises(dl.DownloadError):
        dl.download([url], tmp_path / "a.zip", workers=1, deadline_min=0.2, log=lambda *a: None,
                    reject_html=True)
    assert not (tmp_path / "a.zip").exists()
    try:
        dl.use_cookies(tmp_path / "ck.txt")
        out = dl.download([url], tmp_path / "b.zip", workers=1, deadline_min=1, log=lambda *a: None,
                          reject_html=True)
        assert out.read_bytes() == ARCHIVE
    finally:
        dl._OPENER = None


def test_check_says_what_came_instead_of_the_archive(site):
    import http.cookiejar

    from alignerseg.ditto import describe_refusal
    from alignerseg.download import html_title

    r = check(http.cookiejar.CookieJar(), f"{site}/download/dataset/20/")    # no session
    assert not r["ok"] and r["login_page"]
    assert "сторінка входу" in describe_refusal(r)
    assert describe_refusal({"status": 200, "page": "Download limit reached", "login_page": False}) \
        == "вебсторінка «Download limit reached» (HTTP 200)"
    assert html_title(b"<html><TITLE>\n  Login &amp; access | DITTO </TITLE>") == "Login & access | DITTO"
