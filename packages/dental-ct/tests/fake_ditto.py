"""A small stand-in for ditto.ing.unimore.it, for tests and dry runs of scripts/runpod_ct.sh.

Django-style login (CSRF token in a cookie and a hidden field, Referer checked), a dataset page
that shows the download link only to signed-in users, and the archive served with HTTP ranges.
Faults on request: dropped connections, an outage after N bytes, expiring sessions, no ranges.

``email_link=True`` behaves like the real portal: no link on the page, a download button whose
script opens ``/<slug>/generate/link/dataset`` (only after the licence boxes are ticked), which
"e-mails" a token link (``emails``; the CLI appends them to ``--mail-file``).  Token links can
expire, allow a limited number of requests or open a page with the file link.

    python3 tests/fake_ditto.py --payload ToothFairy2_Dataset.zip --user ivan --password secret
"""
from __future__ import annotations

import argparse
import http.cookies
import http.server
import json
import re
import secrets
import socket
import sys
import threading
import time
import urllib.parse

LOGGED_OUT = """<p>You need to have an account to download the dataset.
Please <a href="/login/?next=%2F{slug}%2F">sign in</a> or <a href="/register/">sign up!</a></p>"""
LOGGED_IN = """<p><a class="btn btn-primary" href="{file_path}">Download</a></p>"""

EMAIL_SECTION = """<p>Please read the terms and tick every box to enable the download button.
You will receive an e-mail with the download link.</p>
<label><input type="checkbox" class="terms"> I will cite the dataset papers</label>
<label><input type="checkbox" class="terms"> Non-commercial use (CC BY-NC-SA 4.0)</label>
<button id="download-btn" class="btn btn-primary" disabled>Download</button>
<script>
  var boxes = document.querySelectorAll('.terms');
  boxes.forEach(function (b) {{ b.addEventListener('change', function () {{
    document.getElementById('download-btn').disabled = !Array.from(boxes).every(function (x) {{ return x.checked; }});
  }}); }});
  document.getElementById('download-btn').addEventListener('click', function () {{
    {go}
  }});
</script>"""

NAV_IN = """<a href="/{slug}/">{user}</a> <a href="/unsubscribe_email/{unsub}/">Email settings</a>
<form method="post" action="/logout/"><input type="hidden" name="csrfmiddlewaretoken" value="{token}">
<button type="submit">Logout</button></form>"""

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>ToothFairy2 Dataset</title></head>
<body><nav><a href="/">AImageLab Datasets</a> {nav}</nav>
<a class="btn" href="#download">Get the dataset</a>
<a href="https://github.com/AImageLab-zip/ToothFairy">Benchmarking Code (CVPR)</a>
<a href="/{slug}/checkpoints/">Checkpoints</a>
<h2 id="download">Download</h2>
{download}
<h3>Changelog</h3><p>{file_name}</p><p>Last dataset update: July 7, 2024</p>
</body></html>"""

LOGIN = """<!doctype html><html><body>
{errors}
<form method="post" action="/login/?next={next_q}">
<input type="hidden" name="csrfmiddlewaretoken" value="{token}">
<label>Username*</label><input type="text" name="username" maxlength="150" required>
<label>Password*</label><input type="password" name="password" required>
<input type="hidden" name="next" value="{next}">
<button type="submit">Login</button>
</form>
<a href="/password-reset/">Forgot your password?</a>
<a href="/resend-activation/">Resend activation email</a>
<p>Don't have an account? <a href="/register">Create an account</a></p>
</body></html>"""

ERRORS = """<ul class="errorlist nonfield"><li>Please enter a correct username and password. Note that
both fields may be case-sensitive.</li></ul>"""


class FakeDitto:
    def __init__(self, payload: bytes, user: str = "ivan", password: str = "secret", *,
                 ranges: bool = True, drop_first: int = 0, die_after: int | None = None,
                 expire_after: int | None = None, link_html: str | None = None,
                 slug: str = "toothfairy2", file_name: str = "ToothFairy2_Dataset.zip",
                 file_path: str | None = None, content_type: str = "application/zip",
                 max_range: int | None = None, full_range_200: bool = False,
                 form_download: bool = False, max_conn: int | None = None,
                 chunk_delay: float = 0.0, extra_files: dict | None = None, port: int = 0,
                 email_link: bool = False, link_in_script: bool = True, generate_method: str = "get",
                 link_page: bool = False, link_needs_login: bool = False,
                 link_max_requests: int | None = None, mail_file: str | None = None):
        self.payload, self.user, self.password = payload, user, password
        self.ranges = ranges
        self.drop_first = drop_first        # the first N transfers send half and hang up
        self.die_after = die_after          # after this many bytes every file request gets 503
        self.expire_after = expire_after    # a session expires after this many file requests
        self.link_html = link_html          # replaces the signed-in download section
        self.slug, self.file_name = slug, file_name
        self.file_path = file_path or f"/{slug}/download/{file_name}"
        self.content_type = content_type
        self.max_range = max_range              # longest range answered (shorter than asked)
        self.full_range_200 = full_range_200    # a range covering the whole file gets a plain 200
        self.form_download = form_download      # download through a POST form with a consent box
        self.max_conn = max_conn                # simultaneous transfers allowed (others get 503)
        self.chunk_delay = chunk_delay          # seconds per 64 KB sent (a slow site)
        # path -> (file name, bytes); the main archive plus any extra parts
        self.files = {self.file_path: (file_name, payload)}
        self.files.update(extra_files or {})
        self.email_link = email_link            # the portal e-mails a token link (real ditto)
        self.link_in_script = link_in_script    # the button's script names the address literally
        self.generate_method = generate_method  # "get", or "post" (CSRF, JSON answer)
        self.link_page = link_page              # a token link opens a page that links the file
        self.link_needs_login = link_needs_login
        self.link_max_requests = link_max_requests
        self.mail_file = mail_file
        self.emails: list[str] = []             # token links "sent" by e-mail
        self.tokens_ok: dict[str, int] = {}     # token -> requests served
        self.generate_requests = 0
        self.unsubscribe = secrets.token_urlsafe(32)
        self.unsubscribed = False
        self.active = 0
        self.sessions: dict[str, int] = {}
        self.tokens: set[str] = set()
        self.served = 0
        self.transfers = 0
        self.file_requests: list[str | None] = []
        self.logins = 0
        self.lock = threading.Lock()
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), self._handler())
        self.httpd.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.page_url = f"{self.url}/{slug}/"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()

    def make_link(self) -> str:
        """A token link, as the portal e-mails it."""
        token = secrets.token_urlsafe(24)
        with self.lock:
            self.tokens_ok[token] = 0
        link = f"{self.url}/{self.slug}/download/{token}/"
        self.emails.append(link)
        if self.mail_file:
            with open(self.mail_file, "a") as f:
                f.write(link + "\n")
        return link

    def expire_links(self):
        with self.lock:
            self.tokens_ok.clear()

    def _handler(self):
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *args):
                pass

            def _cookie(self, name):
                jar = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
                return jar[name].value if name in jar else None

            def _session(self):
                sid = self._cookie("sessionid")
                return sid if sid in fake.sessions else None

            def _send(self, code, body=b"", ctype="text/html; charset=utf-8", headers=()):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _redirect(self, location, headers=()):
                self.send_response(302)
                self.send_header("Location", location)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                path = self.path.partition("?")[0]
                if path == f"/{fake.slug}/":
                    return self._page()
                if path == "/login/":
                    return self._login_form()
                if path.startswith("/unsubscribe_email/"):
                    fake.unsubscribed = True
                    return self._send(200, b"<p>You have been unsubscribed.</p>")
                if fake.email_link and path.rstrip("/") == f"/{fake.slug}/generate/link/dataset":
                    return self._generate("GET")
                m = re.match(rf"^/{re.escape(fake.slug)}/download/([A-Za-z0-9_-]+)/(file)?$", path)
                if fake.email_link and m:
                    return self._token(m.group(1), bool(m.group(2)))
                if path in fake.files:
                    if fake.email_link and path == fake.file_path:     # only through e-mailed links
                        return self._send(404, b"not found")
                    if fake.form_download and path == fake.file_path:   # only through the form
                        return self._send(405, b"<p>Method not allowed</p>")
                    return self._file()
                if path == f"/{fake.slug}/checkpoints/":
                    return self._send(200, b'<a href="/media/checkpoint_fold0.zip">checkpoint</a>')
                if path.endswith(".pdf"):
                    return self._send(200, b"%PDF-1.4 paper", "application/pdf")
                return self._send(404, b"not found")

            def do_POST(self):
                path = self.path.partition("?")[0]
                if path == "/login/":
                    return self._login_post()
                if fake.email_link and path.rstrip("/") == f"/{fake.slug}/generate/link/dataset":
                    return self._generate("POST")
                if path == fake.file_path and fake.form_download:
                    n = int(self.headers.get("Content-Length") or 0)
                    form = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}
                    token = self._cookie("csrftoken")
                    if (not token or form.get("csrfmiddlewaretoken") != token
                            or not self.headers.get("Referer", "").startswith(fake.url)):
                        return self._send(403, b"<h1>Forbidden (CSRF verification failed)</h1>")
                    if form.get("accept") != "yes":
                        return self._send(400, b"<p>Please accept the licence</p>")
                    return self._file()
                return self._send(405)

            def _page(self, alert=""):
                headers = []
                if self._session():
                    nav = '<a href="/logout/">Logout</a>'
                    download = (fake.link_html if fake.link_html is not None
                                else LOGGED_IN.format(file_path=fake.file_path))
                    if fake.form_download or fake.email_link:
                        token = self._cookie("csrftoken")
                        if token not in fake.tokens:
                            token = secrets.token_hex(16)
                            fake.tokens.add(token)
                            headers.append(("Set-Cookie", f"csrftoken={token}; Path=/"))
                    if fake.form_download:
                        download = (f'<form method="post" action="{fake.file_path}">'
                                    f'<input type="hidden" name="csrfmiddlewaretoken" value="{token}">'
                                    '<label><input type="checkbox" name="accept" value="yes" required> '
                                    'I accept the CC BY-SA licence</label>'
                                    '<button type="submit">Download</button></form>')
                    if fake.email_link:
                        nav = NAV_IN.format(slug=fake.slug, user=f"{fake.user}@example.org",
                                            unsub=fake.unsubscribe, token=token)
                        go = (f'window.location.href = "/{fake.slug}/generate/link/dataset";'
                              if fake.link_in_script else
                              f"window.location.href = '/' + '{fake.slug}' + '/generate/' + 'link/' + 'dataset';")
                        download = EMAIL_SECTION.format(go=go)
                else:
                    nav = f'<a href="/login/?next=%2F{fake.slug}%2F">Login</a>'
                    download = LOGGED_OUT.format(slug=fake.slug)
                body = PAGE.format(nav=nav, slug=fake.slug, download=download, file_name=fake.file_name)
                if alert:
                    body = body.replace("<body>", "<body>" + alert, 1)
                self._send(200, body.encode(), headers=headers)

            def _generate(self, method):
                if not self._session():
                    return self._redirect(f"/login/?next={urllib.parse.quote(self.path, safe='')}")
                with fake.lock:
                    fake.generate_requests += 1
                if fake.generate_method == "post":
                    if method != "POST":
                        return self._send(405, b"<p>Method not allowed</p>")
                    n = int(self.headers.get("Content-Length") or 0)
                    form = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}
                    token = self._cookie("csrftoken")
                    sent = self.headers.get("X-CSRFToken") or form.get("csrfmiddlewaretoken")
                    if (not token or sent != token
                            or not self.headers.get("Referer", "").startswith(fake.url)):
                        return self._send(403, b"<h1>Forbidden (CSRF verification failed)</h1>")
                    fake.make_link()
                    body = json.dumps({"status": "ok", "message": "An email with the download link "
                                       f"has been sent to {fake.user}@example.org"}).encode()
                    return self._send(200, body, "application/json")
                if method != "GET":
                    return self._send(405, b"<p>Method not allowed</p>")
                fake.make_link()
                return self._page(alert='<div class="alert alert-success">An email with the download '
                                        f'link has been sent to {fake.user}@example.org. The link is '
                                        'valid for 7 days.</div>')

            def _token(self, token, file_part):
                if fake.link_needs_login and not self._session():
                    return self._redirect(f"/login/?next={urllib.parse.quote(self.path, safe='')}")
                over = False
                with fake.lock:
                    ok = token in fake.tokens_ok
                    if ok:
                        fake.tokens_ok[token] += 1
                        over = (fake.link_max_requests is not None
                                and fake.tokens_ok[token] > fake.link_max_requests)
                if not ok or over:
                    return self._send(410, b"<p>This download link has expired.</p>")
                if fake.link_page and not file_part:
                    body = (f'<html><body><h1>{fake.slug}</h1><p>Your download is ready.</p>'
                            f'<a href="/{fake.slug}/download/{token}/file">Download {fake.file_name}</a>'
                            '</body></html>')
                    return self._send(200, body.encode())
                rng = self.headers.get("Range")
                self._serve(None, rng, rng == "bytes=0-0", "/login/")

            def _login_form(self, errors="", status=200):
                query = urllib.parse.parse_qs(self.path.partition("?")[2])
                nxt = query.get("next", [f"/{fake.slug}/"])[0]
                token = self._cookie("csrftoken")
                if token not in fake.tokens:
                    token = secrets.token_hex(16)
                    fake.tokens.add(token)
                body = LOGIN.format(errors=errors, token=token, next=nxt,
                                    next_q=urllib.parse.quote(nxt, safe=""))
                self._send(status, body.encode(), headers=[("Set-Cookie", f"csrftoken={token}; Path=/")])

            def _login_post(self):
                n = int(self.headers.get("Content-Length") or 0)
                form = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}
                token = self._cookie("csrftoken")
                referer = self.headers.get("Referer", "")
                if (not token or token not in fake.tokens or form.get("csrfmiddlewaretoken") != token
                        or not referer.startswith(fake.url)):
                    return self._send(403, b"<h1>Forbidden (CSRF verification failed)</h1>")
                if form.get("username") != fake.user or form.get("password") != fake.password:
                    return self._login_form(ERRORS)
                sid = secrets.token_hex(16)
                with fake.lock:
                    fake.sessions[sid] = 0
                    fake.logins += 1
                self._redirect(form.get("next") or "/",
                               headers=[("Set-Cookie", f"sessionid={sid}; Path=/; HttpOnly")])

            def _file(self):
                login = f"/login/?next={urllib.parse.quote(self.path, safe='')}"
                sid = self._session()
                if sid is None:
                    return self._redirect(login)
                rng = self.headers.get("Range")
                self._serve(sid, rng, rng == "bytes=0-0", login)

            def _serve(self, sid, rng, probe, login):
                with fake.lock:
                    busy = (fake.max_conn is not None and not probe and fake.active >= fake.max_conn)
                    if not busy and not probe:
                        fake.active += 1
                if busy:
                    return self._send(503, b"too many connections", headers=[("Retry-After", "0")])
                try:
                    self._transfer(sid, rng, probe, login)
                finally:
                    if not probe:
                        with fake.lock:
                            fake.active -= 1

            def _transfer(self, sid, rng, probe, login):
                with fake.lock:
                    fake.file_requests.append(rng)
                    expired = False
                    if sid is not None:          # token links carry no session
                        fake.sessions[sid] = fake.sessions.get(sid, 0) + 1
                        expired = fake.expire_after is not None and fake.sessions[sid] > fake.expire_after
                        if expired:
                            fake.sessions.pop(sid, None)
                    dead = fake.die_after is not None and fake.served >= fake.die_after
                if expired:
                    return self._redirect(login)
                if dead:
                    return self._send(503, b"busy", headers=[("Retry-After", "0")])
                file_name, payload = fake.files.get(self.path.partition("?")[0],
                                                    (fake.file_name, fake.payload))
                total = len(payload)
                start, end, code = 0, total - 1, 200
                m = re.match(r"bytes=(\d+)-(\d*)$", rng or "") if fake.ranges else None
                if m:
                    start = int(m.group(1))
                    end = min(int(m.group(2)) if m.group(2) else total - 1, total - 1)
                    if start >= total:
                        return self._send(416, b"", headers=[("Content-Range", f"bytes */{total}")])
                    if fake.max_range and not probe:
                        end = min(end, start + fake.max_range - 1)
                    code = 200 if fake.full_range_200 and start == 0 and end == total - 1 else 206
                body = payload[start:end + 1]
                self.send_response(code)
                self.send_header("Content-Type", fake.content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Disposition", f'attachment; filename="{file_name}"')
                if fake.ranges:
                    self.send_header("Accept-Ranges", "bytes")
                if code == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                self.end_headers()
                with fake.lock:
                    drop = not probe and fake.transfers < fake.drop_first
                    if not probe:
                        fake.transfers += 1
                self._body(body, drop)

            def _body(self, body, drop):
                if drop:
                    self.wfile.write(body[:len(body) // 2])
                    self.wfile.flush()
                    self.connection.shutdown(socket.SHUT_RDWR)
                    self.close_connection = True
                    return
                step = 64 << 10
                for i in range(0, len(body), step):
                    with fake.lock:
                        if fake.die_after is not None and fake.served >= fake.die_after:
                            cut = True
                        else:
                            cut = False
                            fake.served += len(body[i:i + step])
                    if cut:
                        self.wfile.flush()
                        self.connection.shutdown(socket.SHUT_RDWR)
                        self.close_connection = True
                        return
                    try:
                        self.wfile.write(body[i:i + step])
                    except OSError:          # the client closed (e.g. the probe)
                        return
                    if fake.chunk_delay:
                        time.sleep(fake.chunk_delay)

        return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(description="fake ditto.ing.unimore.it for dry runs")
    ap.add_argument("--payload", required=True)
    ap.add_argument("--user", default="ivan")
    ap.add_argument("--password", default="secret")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--slug", default="toothfairy2")
    ap.add_argument("--file-name", default="ToothFairy2_Dataset.zip")
    ap.add_argument("--email-link", action="store_true", help="the real portal's flow: link by e-mail")
    ap.add_argument("--mail-file", help="append the e-mailed links to this file")
    ap.add_argument("--chunk-delay", type=float, default=0.0, help="seconds per 64 KB sent (a slow site)")
    a = ap.parse_args(argv)
    with open(a.payload, "rb") as f:
        payload = f.read()
    site = FakeDitto(payload, a.user, a.password, slug=a.slug, file_name=a.file_name, port=a.port,
                     email_link=a.email_link, mail_file=a.mail_file, chunk_delay=a.chunk_delay)
    print(f"READY {site.page_url}", flush=True)
    try:
        site.httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(main())
