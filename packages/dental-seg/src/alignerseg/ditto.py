"""Signing in to ditto.ing.unimore.it (UNIMORE AImageLab datasets: Bite2Text, Bits2Bites, ...).

The dataset archives (``/download/dataset/<id>/``) are served only to a signed-in account. The site
is a Django app: ``GET /login/`` sets the ``csrftoken`` cookie and serves a form (hidden
``csrfmiddlewaretoken`` + a user / e-mail field + a password field); posting it back with the
Referer header gives the session cookie. Only the cookies are saved (Netscape cookie file, mode
600); the password is read from the terminal (or ``DITTO_PASSWORD``) and never written anywhere.
"""

from __future__ import annotations

import getpass
import http.cookiejar
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

BASE = os.environ.get("DITTO_BASE", "https://ditto.ing.unimore.it")   # override only for tests
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) aligner-seg dataset download"
_USER_NAMES = ("username", "email", "login", "user", "identification", "e-mail")


class LoginError(RuntimeError):
    pass


class _Forms(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms: list[dict] = []
        self._cur: dict | None = None

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "form":
            self._cur = {"action": a.get("action", ""), "method": a.get("method", "get").lower(), "inputs": []}
            self.forms.append(self._cur)
        elif tag in ("input", "button") and self._cur is not None and a.get("name"):
            self._cur["inputs"].append({"name": a["name"], "type": a.get("type", "text").lower(),
                                        "value": a.get("value", "")})

    def handle_endtag(self, tag):
        if tag == "form":
            self._cur = None


def parse_forms(html: str) -> list[dict]:
    p = _Forms()
    p.feed(html)
    return p.forms


def login_form(html: str) -> dict | None:
    """The form with a password field: {action, method, fields (hidden values), user, password}."""
    for f in parse_forms(html):
        pw = [i for i in f["inputs"] if i["type"] == "password"]
        if not pw:
            continue
        texts = [i for i in f["inputs"] if i["type"] in ("text", "email")]
        user = next((i for i in texts if i["name"].lower() in _USER_NAMES), texts[0] if texts else None)
        if user is None:
            continue
        fields = {i["name"]: i["value"] for i in f["inputs"]
                  if i["type"] in ("hidden",) or (i["type"] in ("checkbox",) and i["value"])}
        return {"action": f["action"], "method": f["method"], "fields": fields,
                "user": user["name"], "password": pw[0]["name"]}
    return None


def _opener(jar):
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    op.addheaders = [("User-Agent", USER_AGENT)]
    return op


def login(username: str, password: str, base: str = BASE, timeout: float = 60.0,
          jar: http.cookiejar.CookieJar | None = None) -> http.cookiejar.MozillaCookieJar:
    jar = jar if jar is not None else http.cookiejar.MozillaCookieJar()
    op = _opener(jar)
    url = f"{base}/login/"
    with op.open(url, timeout=timeout) as r:
        page, url = r.read().decode("utf-8", "replace"), r.geturl()
    form = login_form(page)
    if form is None:
        raise LoginError(f"no login form with a password field at {url}")
    data = dict(form["fields"])
    data[form["user"]] = username
    data[form["password"]] = password
    target = urllib.parse.urljoin(url, form["action"] or url)
    req = urllib.request.Request(target, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Referer": url, "Origin": base,
                                          "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with op.open(req, timeout=timeout) as r:
            after, final = r.read().decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as exc:
        raise LoginError(f"the site answered {exc.code} to the login") from exc
    names = {c.name for c in jar}
    if login_form(after) is not None and "sessionid" not in names:
        raise LoginError("login refused: check the e-mail / user name and the password")
    if not names - {"csrftoken"}:
        raise LoginError(f"no session cookie after the login (ended at {final})")
    return jar


def check(jar, url: str, timeout: float = 60.0) -> dict:
    """Does ``url`` serve a file with these cookies?
    {ok, status, type, size, name, final_url, page (title of a web page sent instead), login_page}."""
    from .download import html_title

    req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
    try:
        with _opener(jar).open(req, timeout=timeout) as r:
            ctype = r.headers.get("Content-Type", "")
            disp = r.headers.get("Content-Disposition", "")
            size = r.headers.get("Content-Range", "").rsplit("/", 1)[-1] or r.headers.get("Content-Length", "")
            head = r.read(64)
            html = "text/html" in ctype.lower() or head.lstrip()[:1] == b"<"
            if html:
                head += r.read(65536)
            status, final = r.status, r.geturl()
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "type": "", "size": "", "name": "", "final_url": url,
                "page": "", "login_page": False}
    name = ""
    if "filename=" in disp:
        name = disp.split("filename=", 1)[1].strip().strip('";')
    page = html_title(head) if html else ""
    login_page = bool(html and login_form(head.decode("utf-8", "replace")))
    return {"ok": not html, "status": status, "type": ctype, "size": size, "name": name, "final_url": final,
            "page": page, "login_page": login_page}


def describe_refusal(r: dict) -> str:
    """One line on what the site sent instead of the archive (for the terminal)."""
    if r.get("login_page"):
        return "сторінка входу: сайт не прийняв сесію (вхід не вдався або сесію закрито)"
    if r.get("page"):
        return f"вебсторінка «{r['page']}» (HTTP {r['status']})"
    return f"HTTP {r['status']}, {r.get('type') or 'без типу'}"


def save(jar: http.cookiejar.MozillaCookieJar, path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    jar.filename = str(path)
    old = os.umask(0o077)
    try:
        jar.save(ignore_discard=True, ignore_expires=True)
    finally:
        os.umask(old)
    os.chmod(path, 0o600)


def load(path) -> http.cookiejar.MozillaCookieJar:
    jar = http.cookiejar.MozillaCookieJar(str(path))
    jar.load(ignore_discard=True, ignore_expires=True)
    return jar


def interactive_login(out, check_urls=(), user: str | None = None, tries: int = 3, base: str = BASE) -> bool:
    """Ask for the account (terminal), sign in, check the archive links, save the cookies.
    False if the user leaves the name empty (skip) or every try fails."""
    asked = 0
    for attempt in range(tries + 2):
        if asked >= tries:
            break
        try:
            name = user or os.environ.get("DITTO_USER") or input(
                "  Логін на ditto.ing.unimore.it (e-mail або ім'я користувача; Enter — без входу): ").strip()
            if not name:
                return False
            if any(c.isspace() for c in name) or len(name) > 120:
                print("  Це не схоже на логін (у ньому пробіли). Введіть лише e-mail або ім'я користувача.",
                      flush=True)
                user = None
                continue
            asked += 1
            pw = os.environ.get("DITTO_PASSWORD") if attempt == 0 and os.environ.get("DITTO_PASSWORD") else \
                getpass.getpass("  Пароль ditto (символи не видно): ")
        except (EOFError, KeyboardInterrupt):
            print("\n  Вхід пропущено.", flush=True)
            return False
        try:
            jar = login(name, pw, base)
        except (LoginError, OSError) as exc:
            print(f"  Вхід не вдався: {exc}", flush=True)
            user = None
            continue
        bad = []
        for u in check_urls:
            r = check(jar, u)
            if r["ok"]:
                size = f"{int(r['size']) / 1e9:.1f} ГБ" if str(r["size"]).isdigit() else "розмір невідомий"
                print(f"  {u}: архів {r['name'] or ''} ({size})", flush=True)
            else:
                bad.append(f"{u}: {describe_refusal(r)}")
        if bad:
            print("  Вхід є, але за посиланням не архів: " + "; ".join(bad), flush=True)
            print("  Перевірте, що на сайті вам відкрито доступ до цього набору.", flush=True)
        save(jar, out)
        print(f"  Вхід на ditto успішний; збережено лише cookie сесії ({out}).", flush=True)
        return True
    return False


def main(argv=None) -> int:  # python -m alignerseg.ditto --out cookies.txt [--check URL ...]
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--check", nargs="*", default=[])
    ap.add_argument("--user")
    a = ap.parse_args(argv)
    return 0 if interactive_login(a.out, a.check, a.user) else 1


if __name__ == "__main__":
    sys.exit(main())
