"""Download a dataset archive from the DITTO portal (ditto.ing.unimore.it) onto the training machine.

ToothFairy2 and ToothFairy3 are free to download but sit behind a login, and the portal does not
link the archive on the dataset page: its download button asks the site to e-mail a download link
(``/<dataset>/generate/link/dataset``).  So ``fetch_ditto`` signs in with the user's own account and

* downloads the archive straight away when the page does link it (HTTP ranges, several connections
  at once, resumable: progress is kept next to the file in ``<name>.part.json``);
* otherwise requests the e-mail and stops with exit code 6 (``LinkSent``); the run is repeated
  with the link from the e-mail (``--url`` / DITTO_FILE_URL).  That link is downloaded through one
  connection whose first request is also the probe, so a link that may be used only a few times is
  not spent on probes, and the portal's download statistics see one download; a dropped
  connection, a restart or a fresh link to the same file continue where the download stopped.

* A link copied from Gmail or Outlook is the mail client's redirect (``google.com/url?q=…``,
  ``…safelinks.protection.outlook.com/?url=…``): the wrapper is removed, and a link that is not a
  download (unsubscribe, logout…) is refused before anything is opened; ``link-check`` does the
  same right when the link is pasted, without the account or the network.
* Credentials come from DITTO_USER / DITTO_PASSWORD or an interactive prompt.  They go only to the
  portal's login form and are never written to disk or to the log.  Links are logged without their
  query string and with token-like parts masked; pages saved for diagnosis (``--debug-dir``) have
  hidden form values and tokens masked.
* Standard library only, so the pod script can run it before the package is installed.  Run it
  with ``python3 -I``: the package's own modules (``io.py``) must not shadow the standard library.

    python3 -I src/dentalct/fetch.py ditto --page https://ditto.ing.unimore.it/toothfairy3/ \
        --out /workspace/ct-data/zips/toothfairy3 [--url 'link from the e-mail']
    python3 -I src/dentalct/fetch.py ditto-prepare --page https://ditto.ing.unimore.it/toothfairy3/
    python3 -I src/dentalct/fetch.py ditto-check --page https://ditto.ing.unimore.it/toothfairy3/
    python3 -I src/dentalct/fetch.py link-check --url 'link from the e-mail'   # nothing is opened

Exit codes: 0 done, 2 login refused, 3 no archive found, 4 download failed, 5 portal unreachable,
6 the portal e-mails the download link (repeat with ``--url``), 130 interrupted (the next run
resumes).
"""
from __future__ import annotations

import argparse
import getpass
import html
import http.client
import http.cookiejar
import json
import os
import queue
import re
import shutil
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from html.parser import HTMLParser

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) dentalct-fetch/1.0"
TIMEOUT = 60                  # seconds without data before a connection counts as dropped
CHUNK = 1 << 20
MIN_PARALLEL = 256 << 20      # smaller archives go through one connection
SEGMENT = 512 << 20           # unit of work of the parallel download
MAX_FAILS = 12                # consecutive failures of one piece before giving up (~10 min)
SKIP = ("login", "logout", "register", "signup", "sign-up", "password", "activation",
        "checkpoint", "github.com", "mailto:", "javascript:", "unsubscribe", "delete", "deactivate")
NET_ERRORS = (urllib.error.URLError, http.client.HTTPException, OSError)
ZIP_IN_TEXT = re.compile(r"""["']([^"'\s<>]+?\.zip(?:\?[^"'\s<>]*)?)["']""", re.I)
ZIP_TYPES = ("zip", "octet-stream", "x-compressed", "binary/")
SCRIPT_EXTS = ("php", "asp", "aspx", "jsp", "cgi", "py")    # names of download scripts, not files
ASSET_EXTS = (".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp", ".woff",
              ".woff2", ".ttf", ".map")
# addresses in scripts and attributes ("window.location.href = '/toothfairy3/generate/link/dataset'")
QUOTED_URL = re.compile(r"""["'`]((?:https?://|/)[^"'`\s<>]{1,400})["'`]""")
URL_WORDS = re.compile(r"download|generate|(?:get|request|send)[-_]?link", re.I)
ONCLICK_URL = re.compile(r"""(?:location(?:\.href)?\s*=|location\.(?:assign|replace)\(|window\.open\()"""
                         r"""\s*["']([^"']+)["']""")
# a request for a download link (the portal e-mails it): asked once, never probed like a file
LINK_REQUEST = re.compile(r"generate|(?:request|get|send)[-_]?link", re.I)
EMAIL_WORDS = re.compile(r"e-?mail|inbox|mailbox|\bsent\b|inviat|check your|posta", re.I)
ERROR_WORDS = re.compile(r"error|errore|\bmust\b|accept|denied|not allowed|invalid|forbidden|"
                         r"fail|expired|scadut|non autorizzat", re.I)
# token-like parts of addresses: masked in logs and in pages saved for diagnosis
TOKEN_SEGMENT = re.compile(r"(?<=/)(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{20,}"
                           r"""(?=[/"'?#\s<>&]|$)""")
SECRET_QUERY = re.compile(r"""([?&](?:[\w.-]*token|key|sig|signature|auth|code|hash|expires|t|k|s)=)"""
                          r"""[^&"'\s<>#]+""", re.I)
SECRET_JS = re.compile(r"""((?:csrf|token|secret|api_?key)[\w-]*["']?\s*[:=]\s*["'])[^"']{6,}(["'])""",
                       re.I)
INPUT_TAG = re.compile(r"<input\b[^>]*>", re.I)
# Mail clients hand out their own redirect instead of the link itself: Gmail's "Copy link address"
# gives https://www.google.com/url?q=<link>&source=gmail&ust=...&usg=..., Outlook gives
# https://<region>.safelinks.protection.outlook.com/?url=<link>&data=...
MAIL_WRAPPERS = (
    ("Gmail", re.compile(r"(?:www\.)?google(?:\.[a-z]{2,3}){1,2}"), "/url", ("q", "url")),
    ("Outlook", re.compile(r"(?:[a-z0-9-]+\.)*safelinks\.protection\.outlook\.com"), None, ("url",)),
)
# links of the portal's e-mails that are not the download: refused before they are ever opened
NOT_DOWNLOAD = re.compile(r"unsubscri|log-?out|sign-?out|deactivat|delete|password|activat|"
                          r"register|settings", re.I)


class FetchError(RuntimeError):
    """The download failed; ``code`` is the exit code of the command line."""
    code = 4


class LoginError(FetchError):
    code = 2


class NotFound(FetchError):
    code = 3


class Unreachable(FetchError):
    code = 5


class LinkExpired(NotFound):
    """The download link no longer gives the file (expired, used up or revoked)."""


class LinkSent(FetchError):
    """The portal e-mails the download link: repeat the run with that link (``--url``)."""
    code = 6

    def __init__(self, url: str, said: str = "", confident: bool = False):
        self.url, self.said, self.confident = url, said, confident
        msg = ("сайт надсилає посилання на скачування листом на пошту акаунта: запит відправлено"
               if confident else
               "запит на посилання відправлено, але сайт не показав, що надіслав лист")
        if said:
            msg += f" (сайт відповів: «{said}»)"
        super().__init__(msg + ". Скопіюйте посилання з листа (якщо листа немає, перевірте «Спам») "
                         "і передайте його скрипту як DITTO_FILE_URL")


class _Expired(Exception):
    """The portal answered with a web page instead of the file: the session has to be renewed."""


class _NoRanges(Exception):
    """The server stopped honouring range requests."""


def _log(msg: str) -> None:
    print(msg, flush=True)


def _gb(n) -> str:
    return f"{(n or 0) / 1e9:.1f}".replace(".", ",")


def _duration(sec: float) -> str:
    m = int(sec // 60)
    if m < 1:
        return "менше хвилини"
    return f"{m // 60} год {m % 60} хв" if m >= 60 else f"{m} хв"


def _origin(url: str) -> str:
    u = urllib.parse.urlparse(url)
    return f"{u.scheme}://{u.netloc}"


def _no_query(url: str) -> str:
    return urllib.parse.urlparse(url)._replace(query="", fragment="").geturl()


def _reason(e: BaseException) -> str:
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    return str(getattr(e, "reason", None) or e) or type(e).__name__


def _retry_after(e: urllib.error.HTTPError) -> float | None:
    v = (e.headers or {}).get("Retry-After", "") if e.headers is not None else ""
    return min(float(v), 300.0) if str(v).strip().isdigit() else None


def _mask_tokens(text: str) -> str:
    """Token-like path parts and secret query values replaced by "…" (logs, saved pages)."""
    return SECRET_QUERY.sub(r"\1…", TOKEN_SEGMENT.sub("…", text))


def _safe_url(url: str) -> str:
    """An address fit for the log: no query string, token-like path parts masked."""
    return _mask_tokens(_no_query(url))


def _sanitize(raw: str) -> str:
    """A page fit to be saved for diagnosis: hidden form values (CSRF tokens), secrets in scripts
    and token-like parts of addresses masked."""
    def hidden(m):
        tag = m.group(0)
        if not re.search(r"""type\s*=\s*["']?hidden""", tag, re.I):
            return tag
        return re.sub(r"""(\bvalue\s*=\s*)("[^"]*"|'[^']*'|[^\s>]+)""", r'\1"…"', tag, flags=re.I)
    return _mask_tokens(SECRET_JS.sub(r"\1…\2", INPUT_TAG.sub(hidden, raw)))


def _unwrap_once(url: str) -> tuple[str | None, str | None]:
    try:
        u = urllib.parse.urlparse(url)
        host = (u.hostname or "").lower()
    except ValueError:
        return None, None
    for who, host_re, path, keys in MAIL_WRAPPERS:
        if not host_re.fullmatch(host) or (path and u.path.rstrip("/") != path):
            continue
        q = urllib.parse.parse_qs(u.query)
        for k in keys:
            inner = (q.get(k) or [""])[0].strip()
            if re.match(r"https?://", inner, re.I):
                return inner, who
    return None, None


def _unwrap(url: str) -> tuple[str, str | None]:
    """The link inside a mail client's redirect (Gmail, Outlook) and that client's name; any other
    address comes back unchanged, with None."""
    who = None
    for _ in range(3):                  # a wrapped wrapper at most twice over
        inner, w = _unwrap_once(url)
        if inner is None:
            break
        url, who = inner, who or w
    return url, who


def _pasted(text: str | None) -> list[tuple[str, str | None]]:
    """Links pasted from an e-mail: one or several, separated by spaces; quotes, <> and HTML
    escapes trimmed; mail-client wrappers removed -> [(link, wrapper's name or None)]."""
    out: list[tuple[str, str | None]] = []
    for tok in re.split(r"\s+", text or ""):
        tok = html.unescape(tok.strip().strip("'\"<>()[]{}.,;"))
        if not re.match(r"https?://", tok, re.I):
            continue
        url, who = _unwrap(tok)
        if url not in [u for u, _ in out]:
            out.append((url, who))
    return out


def _split_urls(text: str | None) -> list[str]:
    """Links pasted from an e-mail (see ``_pasted``)."""
    return [u for u, _ in _pasted(text)]


def check_links(text: str | None) -> list[tuple[str, str | None]]:
    """Links pasted from the portal's e-mail, checked without opening them: mail-client wrappers
    removed; a link that is not a download (unsubscribe, logout, account settings...) is refused
    before the account is used, as is text without any link."""
    links = _pasted(text)
    if not links:
        raise NotFound("це не схоже на посилання: воно має починатися з https://")
    for url, _ in links:
        if NOT_DOWNLOAD.search(urllib.parse.urlparse(url).path):
            raise NotFound(f"{_safe_url(url)} - це не посилання на скачування, а відписка, вихід чи "
                           "налаштування акаунта. Скопіюйте з листа саме посилання на скачування")
    return links


# ----------------------------------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------------------------------
class _Page(HTMLParser):
    """Links, forms, buttons, visible text and error messages of one HTML page (best effort,
    tolerant of sloppy HTML).  Addresses in ``data-href``-like attributes, ``formaction`` and
    ``onclick`` count as links too."""

    ERROR_CLASSES = ("errorlist", "error", "errors", "alert-danger", "invalid-feedback")
    URL_ATTRS = ("data-href", "data-url", "data-download", "data-file", "data-link", "formaction")

    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.raw = ""
        self.links: list[tuple[str, str]] = []
        self.forms: list[dict] = []
        self.buttons: list[dict] = []
        self.scripts: list[str] = []          # addresses of external scripts
        self.text: list[str] = []             # visible text, in order
        self.errors: list[str] = []
        self._a: list | None = None
        self._form: dict | None = None
        self._button: dict | None = None
        self._hidden = 0                      # inside <script> / <style>
        self._err: list[str] = []
        self._err_text: list[str] = []

    def _abs(self, url: str) -> str:
        return urllib.parse.urljoin(self.base, url.strip())

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        classes = a.get("class", "").lower().split()
        if any(c in self.ERROR_CLASSES for c in classes):
            self._err.append(tag)
        hint = " ".join(a.get(k, "") for k in ("id", "title", "aria-label", "value")).strip()
        for key in self.URL_ATTRS:
            if a.get(key):
                self.links.append((self._abs(a[key]), hint))
        m = ONCLICK_URL.search(a.get("onclick", ""))
        if m:
            self.links.append((self._abs(html.unescape(m.group(1))), hint))
        if tag in ("script", "style"):
            self._hidden += 1
            if tag == "script" and a.get("src"):
                self.scripts.append(self._abs(a["src"]))
        elif tag == "a" and a.get("href"):
            self._a = [self._abs(a["href"]), []]
        elif tag == "meta" and a.get("http-equiv", "").lower() == "refresh":
            m = re.search(r"url\s*=\s*['\"]?([^'\";]+)", a.get("content", ""), re.I)
            if m:
                self.links.append((self._abs(m.group(1)), ""))
        elif tag == "form":
            self._form = {"action": self._abs(a.get("action") or self.base),
                          "method": (a.get("method") or "get").lower(), "inputs": [], "text": []}
            self.forms.append(self._form)
        elif tag in ("input", "select", "textarea"):
            kind = a.get("type", "").lower()
            if self._form is not None:
                self._form["inputs"].append(dict(a, _tag=tag))
                if kind in ("submit", "button") and a.get("value"):
                    self._form["text"].append(a["value"])
            if tag == "input" and kind in ("submit", "button"):
                self.buttons.append({"text": a.get("value", ""), "attrs": a})
        elif tag == "button":
            self._button = {"text": [], "attrs": a}

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in ("script", "style"):        # <script src=... /> has no end tag
            self._hidden = max(0, self._hidden - 1)
        if tag == "a" and self._a is not None:
            self._finish_a()

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._hidden = max(0, self._hidden - 1)
        elif tag == "a" and self._a is not None:
            self._finish_a()
        elif tag == "form":
            self._form = None
        elif tag == "button" and self._button is not None:
            text = " ".join(" ".join(self._button["text"]).split())
            self.buttons.append({"text": text, "attrs": self._button["attrs"]})
            if self._form is not None:
                self._form["text"].append(text)
            self._button = None
        if self._err and self._err[-1] == tag:
            self._err.pop()
            if not self._err:
                text = " ".join(" ".join(self._err_text).split())
                if text:
                    self.errors.append(text)
                self._err_text = []

    def handle_data(self, data):
        if self._hidden:
            return
        if self._a is not None:
            self._a[1].append(data)
        if self._button is not None:
            self._button["text"].append(data)
        if self._err:
            self._err_text.append(data)
        t = " ".join(data.split())
        if t:
            self.text.append(t)

    def _finish_a(self):
        href, text = self._a
        self.links.append((href, " ".join(" ".join(text).split())))
        self._a = None

    def login_form(self) -> dict | None:
        for f in self.forms:
            if any(i.get("_tag") == "input" and i.get("type", "").lower() == "password"
                   for i in f["inputs"]):
                return f
        return None

    def code_urls(self) -> list[str]:
        """Addresses quoted in scripts and attributes that look like downloads or link requests."""
        out: list[str] = []
        for m in QUOTED_URL.finditer(self.raw):
            u = html.unescape(m.group(1))
            if u.startswith("//") or not URL_WORDS.search(u):
                continue
            u = self._abs(u)
            if u not in out:
                out.append(u)
        return out


def _parse(resp, raw: bytes, s: "Session | None" = None) -> _Page:
    text = raw.decode(resp.headers.get_content_charset() or "utf-8", "replace")
    page = _Page(resp.geturl())
    page.raw = text
    page.feed(text)
    page.close()
    if s is not None:                         # kept for diagnosis (--debug-dir)
        s.pages.append(page)
        del s.pages[:-12]
    return page


class Session:
    """Cookie session shared by all connections (one opener per thread, one cookie jar)."""

    def __init__(self, timeout: float = TIMEOUT):
        self.jar = http.cookiejar.CookieJar()
        self.timeout = timeout
        self.pages: list[_Page] = []
        self._local = threading.local()

    def open(self, url: str, data: bytes | None = None, headers: dict | None = None):
        op = getattr(self._local, "opener", None)
        if op is None:
            op = self._local.opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(self.jar))
        h = {"User-Agent": USER_AGENT, "Accept": "*/*"}
        h.update(headers or {})
        return op.open(urllib.request.Request(url, data=data, headers=h), timeout=self.timeout)

    def page(self, url: str, data: bytes | None = None, headers: dict | None = None) -> _Page:
        h = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
        h.update(headers or {})
        with self.open(url, data, h) as r:
            return _parse(r, r.read(4 << 20), self)

    def csrf_token(self) -> str | None:
        return next((c.value for c in self.jar
                     if c.name.lower() in ("csrftoken", "csrf_token", "xsrf-token")), None)


# ----------------------------------------------------------------------------------------------
# Login
# ----------------------------------------------------------------------------------------------
def _login_fields(form: dict, user: str, password: str) -> list[tuple[str, str]]:
    texts = [i for i in form["inputs"] if i.get("_tag") == "input" and i.get("name")
             and (i.get("type") or "text").lower() in ("text", "email")]
    preferred = ("username", "login", "email", "user", "identification")
    user_field = next((i["name"] for i in texts if i["name"].lower() in preferred),
                      texts[0]["name"] if texts else None)
    fields, user_done, pw_done = [], False, False
    for i in form["inputs"]:
        name = i.get("name")
        if not name:
            continue
        kind = (i.get("type") or "text").lower() if i["_tag"] == "input" else i["_tag"]
        if kind == "password":
            if not pw_done:
                fields.append((name, password))
                pw_done = True
        elif name == user_field and not user_done:
            fields.append((name, user))
            user_done = True
        elif kind in ("checkbox", "radio"):
            if "checked" in i:
                fields.append((name, i.get("value") or "on"))
        elif kind not in ("submit", "button", "image", "reset", "file"):
            fields.append((name, i.get("value", "")))
    if not (user_done and pw_done):
        raise LoginError("форма входу має незнайомий вигляд (немає поля логіну чи пароля)")
    return fields


def login(s: Session, page_url: str, user: str, password: str, log=_log) -> None:
    """Sign in on the portal (Django-style form with a CSRF token in a cookie and a hidden field)."""
    try:
        page = s.page(page_url)
        login_url = next((h for h, _ in page.links
                          if urllib.parse.urlparse(h).path.rstrip("/").endswith("/login")), None)
        if login_url is None:
            path = urllib.parse.urlparse(page_url).path or "/"
            login_url = urllib.parse.urljoin(page_url, "/login/?next=" + urllib.parse.quote(path, safe=""))
        form_page = s.page(login_url)
    except urllib.error.HTTPError as e:
        raise Unreachable(f"сайт {_origin(page_url)} відповів {_reason(e)}") from None
    except NET_ERRORS as e:
        raise Unreachable(f"сайт {_origin(page_url)} недоступний: {_reason(e)}") from None
    form = form_page.login_form()
    if form is None:
        raise LoginError(f"не знайшов форми входу на {_no_query(login_url)}")
    body = urllib.parse.urlencode(_login_fields(form, user, password)).encode()
    try:
        after = s.page(form["action"], data=body, headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": form_page.base, "Origin": _origin(form_page.base)})
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise LoginError(f"сайт відхилив форму входу ({_reason(e)})") from None
        raise Unreachable(f"сайт відповів {_reason(e)} на вхід") from None
    except NET_ERRORS as e:
        raise Unreachable(f"сайт {_origin(page_url)} недоступний: {_reason(e)}") from None
    if after.login_form() is not None:
        why = "; ".join(after.errors[:2]).rstrip(". ") or "логін або пароль не прийнято"
        raise LoginError(f"вхід не вдався: {why}. Перевірте, що акаунт активовано листом із сайту")
    log(f"[download] вхід на {_origin(page_url)} успішний ({user})")


class _Relogin:
    """Renews the session once for all connections that noticed it had expired."""

    def __init__(self, s, page_url, user, password, log, limit: int = 6):
        self._args = (s, page_url, user, password, log)
        self._lock = threading.Lock()
        self.generation = 0
        self.limit = limit

    def __call__(self, seen_generation: int) -> None:
        with self._lock:
            if self.generation != seen_generation:
                return                     # another connection has already signed in again
            if self.generation >= self.limit:
                raise LoginError("сайт раз у раз завершує сесію")
            login(*self._args)
            self.generation += 1


# ----------------------------------------------------------------------------------------------
# Finding the archive
# ----------------------------------------------------------------------------------------------
def _score(href: str, text: str, prefer: str | None, slug: str) -> int:
    low, t = href.lower(), text.lower()
    if any(w in low for w in SKIP) or "checkpoint" in t:
        return 0
    path = urllib.parse.urlparse(href).path.lower()
    if LINK_REQUEST.search(path) or path.endswith(ASSET_EXTS):
        return 0           # a link request is made once by _request_link, never probed as a file
    score = 0
    if prefer and (prefer.lower() in low or prefer.lower() in t):
        score += 100
    if urllib.parse.urlparse(href).path.lower().endswith(".zip"):
        score += 50
    if "download" in low or "download" in t or "завантаж" in t:
        score += 30
    if score and slug and slug in low:
        score += 5
    return score if score >= 30 else 0


def _form_fields(f: dict) -> tuple[list[tuple[str, str]], bool]:
    """Fields a form submits, consent boxes ticked on the user's behalf (logged by the caller)."""
    fields, ticked = [], False
    for i in f["inputs"]:
        kind = (i.get("type") or "text").lower()
        if not i.get("name") or kind in ("submit", "button", "image", "reset", "file"):
            continue
        if kind == "checkbox":
            fields.append((i["name"], i.get("value") or "on"))
            ticked = True
        else:
            fields.append((i["name"], i.get("value", "")))
    return fields, ticked


def _candidates(page: _Page, prefer: str | None, slug: str) -> list[tuple[str, bytes | None, str, bool]]:
    """Download candidates, best first: (url, POST body or None, label, consent box ticked)."""
    here = page.base.split("#")[0]
    items = [(h, t, None, False) for h, t in page.links]
    items += [(urllib.parse.urljoin(page.base, html.unescape(m.group(1))), "", None, False)
              for m in ZIP_IN_TEXT.finditer(page.raw)]
    items += [(u, "", None, False) for u in page.code_urls()]
    for f in page.forms:
        label = " ".join(f["text"])
        if "download" not in (f["action"] + " " + label).lower() or page.login_form() is f:
            continue
        fields, ticked = _form_fields(f)
        if f["method"] == "post":
            items.append((f["action"], label or "форма завантаження",
                          urllib.parse.urlencode(fields).encode(), ticked))
        else:
            sep = "&" if "?" in f["action"] else "?"
            items.append((f["action"] + (sep + urllib.parse.urlencode(fields) if fields else ""),
                          label or "форма завантаження", None, ticked))
    scored, seen = [], set()
    for n, (href, text, data, ticked) in enumerate(items):
        href = href.split("#")[0]
        if not href or href == here or (href, data) in seen:
            continue
        seen.add((href, data))
        score = _score(href, text, prefer, slug)
        if score:
            scored.append((-score, n, href, data, text, ticked))
    scored.sort(key=lambda x: (x[0], x[1]))
    return [(h, d, t, k) for _, _, h, d, t, k in scored]


def _filename(disp: str, url: str) -> str | None:
    m = re.search(r"filename\*\s*=\s*[\w-]+''([^;]+)", disp, re.I)
    if m:
        name = urllib.parse.unquote(m.group(1).strip().strip('"'))
    else:
        m = re.search(r'filename\s*=\s*"?([^";]+)"?', disp, re.I)
        name = m.group(1).strip() if m else urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit("/", 1)[-1])
    name = os.path.basename(name.replace("\\", "/")).strip()
    return name if name and not name.startswith(".") else None


def _form_headers(referer: str) -> dict:
    """Headers a Django form POST needs besides the CSRF token (checked on HTTPS)."""
    return {"Content-Type": "application/x-www-form-urlencoded", "Referer": referer,
            "Origin": _origin(referer)}


def _probe(s: Session, url: str, data: bytes | None = None, referer: str | None = None):
    """("file", info) when ``url`` serves the archive, ("page", parsed page) when it is HTML."""
    headers = _form_headers(referer or url) if data else {"Range": "bytes=0-0"}
    with s.open(url, data=data, headers=headers) as r:
        ctype = (r.headers.get("Content-Type") or "").lower()
        disp = r.headers.get("Content-Disposition") or ""
        if "html" in ctype and "attachment" not in disp.lower():
            return "page", _parse(r, r.read(4 << 20), s)
        total, ranges = None, False
        if r.status == 206:
            m = re.search(r"/(\d+)\s*$", r.headers.get("Content-Range", ""))
            if m:
                total, ranges = int(m.group(1)), True
        else:
            n = r.headers.get("Content-Length", "")
            total = int(n) if n.isdigit() else None
        final = r.geturl()
    if data is not None and final != url:       # a form that redirected to the file
        url, data = final, None
    return "file", {"url": url, "data": data, "total": total, "ranges": ranges and data is None,
                    "filename": _filename(disp, final), "ctype": ctype, "referer": referer or url}


def _zip_like(info: dict) -> bool:
    name = (info.get("filename") or "").lower()
    if name.endswith(".zip"):
        return True
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    if ext and ext not in SCRIPT_EXTS:        # another file type (paper.pdf, weights.pth)
        return False
    return any(t in (info.get("ctype") or "") for t in ZIP_TYPES)


def _search(s, page, prefer, slug, depth, seen, log):
    for url, data, label, ticked in _candidates(page, prefer, slug):
        if (url, data) in seen:
            continue
        seen.add((url, data))
        try:
            kind, res = _probe(s, url, data, referer=page.base)
        except urllib.error.HTTPError as e:
            log(f"[download]   {label or _no_query(url)}: {_reason(e)}")
            continue
        except NET_ERRORS as e:
            log(f"[download]   {label or _no_query(url)}: {_reason(e)}")
            continue
        if kind == "file":
            if not _zip_like(res):
                log(f"[download]   {label or _no_query(url)}: не zip ({res['ctype'] or 'тип невідомий'}), пропускаю")
                continue
            if ticked:
                log("[download]   у формі завантаження є галочка згоди з умовами: відмічаю її від вашого імені")
            log(f"[download] знайшов архів: {_no_query(url)}")
            return res
        if depth < 2 and res.login_form() is None:
            found = _search(s, res, prefer, slug, depth + 1, seen, log)
            if found:
                return found
    return None


def _link_requests(page: _Page) -> list[tuple[str, bytes | None]]:
    """Addresses on the page that ask the portal for a download link - on ditto the download
    button's script opens ``/<dataset>/generate/link/dataset`` and the link comes by e-mail."""
    origin = _origin(page.base)
    found: list[tuple[str, bytes | None]] = []
    for h in [h for h, _ in page.links] + page.code_urls():
        h = h.split("#")[0]
        if (_origin(h) == origin and LINK_REQUEST.search(urllib.parse.urlparse(h).path)
                and not any(w in h.lower() for w in SKIP) and (h, None) not in found):
            found.append((h, None))
    for f in page.forms:
        if f is page.login_form() or not LINK_REQUEST.search(urllib.parse.urlparse(f["action"]).path):
            continue
        fields, _ = _form_fields(f)
        if f["method"] == "post":
            found.append((f["action"], urllib.parse.urlencode(fields).encode()))
        else:
            found.append((f["action"] + ("?" + urllib.parse.urlencode(fields) if fields else ""), None))
    return found


def _request_link(s: Session, url: str, data: bytes | None, root: _Page, retry_post: bool = True):
    """Ask the portal for a download link.  -> ("page", page) | ("json", object) |
    ("file", info) when the answer is the archive itself | ("error", reason)."""
    headers = {"Accept": "text/html,application/json;q=0.9,*/*;q=0.8", "Referer": root.base}
    if data is not None:
        headers.update(_form_headers(root.base))
        token = s.csrf_token()
        if token:
            headers["X-CSRFToken"] = token
    try:
        r = s.open(url, data=data, headers=headers)
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 405 and data is None and retry_post:     # the button posts the request
            token = s.csrf_token()
            body = urllib.parse.urlencode({"csrfmiddlewaretoken": token} if token else {}).encode()
            return _request_link(s, url, body, root, retry_post=False)
        return "error", _reason(e)
    except NET_ERRORS as e:
        return "error", _reason(e)
    with r:
        ctype = (r.headers.get("Content-Type") or "").lower()
        disp = r.headers.get("Content-Disposition") or ""
        if "json" in ctype:
            try:
                return "json", json.loads(r.read(1 << 20).decode("utf-8", "replace"))
            except ValueError:
                return "json", None
        if "html" in ctype and "attachment" not in disp.lower():
            return "page", _parse(r, r.read(4 << 20), s)
        n = r.headers.get("Content-Length", "")
        return "file", {"url": r.geturl(), "data": None, "total": int(n) if n.isdigit() else None,
                        "ranges": "bytes" in (r.headers.get("Accept-Ranges") or "").lower(),
                        "filename": _filename(disp, r.geturl()), "ctype": ctype, "referer": root.base}


def _new_text(page: _Page, root: _Page, limit: int = 300) -> str:
    """What the page says besides what the dataset page says anyway ("an e-mail was sent ...")."""
    known = set(root.text)
    out = " ".join(" ".join(t for t in page.text if t not in known).split())
    return out if len(out) <= limit else out[:limit] + "…"


def _json_strings(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [x for v in obj.values() for x in _json_strings(v)]
    if isinstance(obj, list):
        return [x for v in obj for x in _json_strings(v)]
    return []


def find_archive(s: Session, page_url: str, prefer: str | None = None, log=_log) -> dict:
    """The archive to download: the best download link of the dataset page (following up to two
    intermediate pages) -> dict(url, data, total, ranges, filename); or, when the portal answers a
    link request with the link itself, dict(link=url).  When it e-mails the link: ``LinkSent``."""
    try:
        root = s.page(page_url)
    except NET_ERRORS as e:
        raise Unreachable(f"сторінка {page_url} недоступна: {_reason(e)}") from None
    if root.login_form() is not None:
        raise LoginError("після входу сайт знову показує форму входу")
    slug = urllib.parse.urlparse(page_url).path.strip("/").split("/")[-1].lower()
    seen: set = set()
    found = _search(s, root, prefer, slug, 0, seen, log)
    if found:
        return found
    reqs = _link_requests(root)[:2]
    usual = urllib.parse.urljoin(page_url, "generate/link/dataset")   # ditto's download button
    if usual not in [u for u, _ in reqs]:    # (its script may build the address at run time)
        reqs.append((usual, None))
    tried = []
    for url, data in reqs:
        log(f"[download] на сторінці немає прямого посилання на архів: прошу сайт надіслати "
            f"посилання на скачування ({_safe_url(url)})")
        kind, res = _request_link(s, url, data, root)
        if kind == "error":
            tried.append(f"{_safe_url(url)}: {res}")
            continue
        if kind == "file":
            if _zip_like(res):
                log("[download] сайт одразу віддав архів")
                return res
            tried.append(f"{_safe_url(url)}: не zip ({res['ctype'] or 'тип невідомий'})")
            continue
        if kind == "json":
            texts = _json_strings(res)
            links = [urllib.parse.urljoin(url, x) for x in texts
                     if re.match(r"https?://", x) or (x.startswith("/") and URL_WORDS.search(x))]
            if links:
                log(f"[download] сайт дав посилання на скачування: {_safe_url(links[0])}")
                return {"link": links[0]}
            said = " ".join(" ".join(t for t in texts if t).split())[:300]
        else:
            if res.login_form() is not None:
                raise LoginError("сайт попросив увійти знову, коли скрипт запитав посилання")
            found = _search(s, res, prefer, slug, 1, seen, log)
            if found:
                return found
            said = _new_text(res, root)
        if said and ERROR_WORDS.search(said) and not EMAIL_WORDS.search(said):
            tried.append(f"{_safe_url(url)}: сайт відповів «{said}»")
            continue
        raise LinkSent(url, said, confident=bool(EMAIL_WORDS.search(said)))
    listed = [f"{t or '-'} -> {_safe_url(h)}" for h, t in root.links
              if not any(w in h.lower() for w in SKIP)]
    raise NotFound("на сторінці датасету немає посилання на архів"
                   + (f", а запит посилання не вдався ({'; '.join(tried)})" if tried else "")
                   + ". Посилання на сторінці: " + ("; ".join(listed[:12]) or "жодного")
                   + (f" і ще {len(listed) - 12}" if len(listed) > 12 else "")
                   + ". Натисніть кнопку завантаження на сторінці датасету в браузері: посилання "
                   "з листа (або адресу файлу, якщо скачування почнеться одразу) передайте скрипту "
                   "як DITTO_FILE_URL")


# ----------------------------------------------------------------------------------------------
# Downloading
# ----------------------------------------------------------------------------------------------
class _Progress:
    def __init__(self, total, done, every, log):
        self.total, self.done, self.every, self.log = total, done, every, log
        self.start, self.t0 = done, time.monotonic()
        self.last = self.t0
        self.lock = threading.Lock()

    def reset(self, done):
        with self.lock:
            self.done = self.start = done
            self.t0 = time.monotonic()

    def add(self, n):
        with self.lock:
            self.done += n

    def maybe_log(self, force=False):
        now = time.monotonic()
        if not force and now - self.last < self.every:
            return
        self.last = now
        with self.lock:
            done, start, t0 = self.done, self.start, self.t0
        speed = (done - start) / max(now - t0, 1e-6)
        msg = f"[download] {_gb(done)}"
        msg += f" з {_gb(self.total)} ГБ ({100 * done / self.total:.0f} %)" if self.total else " ГБ"
        msg += f", {speed / 1e6:.0f} МБ/с"
        if self.total and speed > 0 and done < self.total:
            msg += f", лишилось ~{_duration((self.total - done) / speed)}"
        self.log(msg)


def _pwrite(fd: int, buf: bytes, pos: int) -> None:
    view = memoryview(buf)
    while view:
        n = os.pwrite(fd, view, pos)
        view, pos = view[n:], pos + n


def _load_segments(state_path: str, part: str, total: int):
    try:
        with open(state_path) as f:
            st = json.load(f)
        segs = [[int(a), int(b), int(d)] for a, b, d in st["segments"]]
        if st.get("total") != total or os.path.getsize(part) != total:
            return None
        if not segs or segs[0][0] != 0 or segs[-1][1] != total:
            return None
        if any(not 0 <= d <= b - a for a, b, d in segs):
            return None
        return segs
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _parallel(s, url, part, state_path, total, connections, segment, *, chunk, max_fails, backoff,
              every, log, relogin):
    segs = _load_segments(state_path, part, total)
    if segs is None:
        n = max(1, -(-total // segment))
        cuts = [total * i // n for i in range(n + 1)]
        segs = [[cuts[i], cuts[i + 1], 0] for i in range(n)]
        with open(part, "wb") as f:
            f.truncate(total)
    else:
        log(f"[download] продовжую з місця зупинки: уже є {_gb(sum(d for _, _, d in segs))} ГБ")
    lock, stop, errors = threading.Lock(), threading.Event(), []
    prog = _Progress(total, sum(d for _, _, d in segs), every, log)
    live = {"alive": 0, "last": time.monotonic(), "limit": max(1, connections), "told": False}
    todo: queue.Queue = queue.Queue()
    fd = os.open(part, os.O_RDWR)

    def save():
        with lock:
            snap = [list(x) for x in segs]
        try:
            os.fsync(fd)
        except OSError:
            pass
        tmp = state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"total": total, "segments": snap}, f)
        os.replace(tmp, state_path)

    def fail(msg):
        errors.append(msg)
        stop.set()

    def give_up(i, msg) -> bool:
        """Too many failures on this connection: while the others still make progress (the site
        may allow fewer connections), hand the piece back to them; otherwise stop with an error."""
        with lock:
            others = live["alive"] > 1 and time.monotonic() - live["last"] < 300
            tell = others and not live["told"]
            if others:
                live["limit"] = max(1, live["limit"] - 1)
                live["told"] = True
        if not others:
            fail(msg)
            return False
        todo.put(i)
        if tell:
            log("[download] сайт не тримає стільки з'єднань одночасно: продовжую з меншою кількістю")
        return False

    def piece(i) -> bool:
        """Download piece ``i``; False when this connection should stop."""
        fails = 0
        while not stop.is_set():
            with lock:
                a, b, d = segs[i]
            pos = a + d
            if pos >= b:
                return True
            gen = relogin.generation if relogin else 0
            try:
                with s.open(url, headers={"Range": f"bytes={pos}-{b - 1}"}) as r:
                    ctype = (r.headers.get("Content-Type") or "").lower()
                    if "html" in ctype:
                        raise _Expired()
                    whole = r.status == 200 and pos == 0 and b == total   # a range covering the file
                    if r.status != 206 and not whole:
                        raise _NoRanges()
                    m = re.match(r"bytes\s+(\d+)-", r.headers.get("Content-Range", ""))
                    if not whole and (not m or int(m.group(1)) != pos):
                        raise _NoRanges()
                    n = r.headers.get("Content-Length", "")
                    expect, got = (int(n) if n.isdigit() else None), 0
                    while pos < b and not stop.is_set():
                        buf = r.read(min(chunk, b - pos))
                        if not buf:
                            if expect is not None and got >= expect:
                                break        # the server sent a shorter range: ask for the rest
                            raise ConnectionError("з'єднання обірвалося")
                        _pwrite(fd, buf, pos)
                        pos += len(buf)
                        got += len(buf)
                        with lock:
                            segs[i][2] = pos - a
                            live["last"] = time.monotonic()
                        prog.add(len(buf))
                        fails = 0
            except _NoRanges:
                fail("__noranges__")
                return False
            except _Expired:
                fails += 1
                if relogin is None or fails > 3:
                    fail("сайт віддає сторінку замість файлу")
                    return False
                try:
                    relogin(gen)
                except FetchError as e:
                    fail(str(e))
                    return False
            except urllib.error.HTTPError as e:
                e.close()
                if e.code in (404, 410, 416):
                    fail(f"файл на сайті зник або змінився ({_reason(e)})")
                    return False
                fails += 1
                if e.code in (401, 403) and relogin is not None and fails <= 3:
                    try:
                        relogin(gen)
                        continue
                    except FetchError as err:
                        fail(str(err))
                        return False
                if fails > max_fails:
                    return give_up(i, f"частина {i + 1}: {_reason(e)}")
                stop.wait(_retry_after(e) or backoff(fails))
            except NET_ERRORS as e:
                fails += 1
                if fails > max_fails:
                    return give_up(i, f"частина {i + 1}: {_reason(e)}")
                stop.wait(backoff(fails))
        return False

    def worker():
        with lock:
            live["alive"] += 1
        try:
            while not stop.is_set():
                try:
                    i = todo.get_nowait()
                except queue.Empty:
                    return
                if not piece(i):
                    return
        finally:
            with lock:
                live["alive"] -= 1

    threads: list[threading.Thread] = []
    last_save = time.monotonic()
    try:
        for _ in range(3):        # a piece handed back by a retiring connection may be left over
            while not todo.empty():
                todo.get_nowait()
            left = [i for i, (a, b, d) in enumerate(segs) if a + d < b]
            if not left or stop.is_set():
                break
            for i in left:
                todo.put(i)
            threads = [threading.Thread(target=worker, daemon=True) for _ in range(live["limit"])]
            for t in threads:
                t.start()
            while any(t.is_alive() for t in threads):
                for t in threads:
                    t.join(timeout=0.2)
                prog.maybe_log()
                if time.monotonic() - last_save > 15:
                    save()
                    last_save = time.monotonic()
    finally:
        stop.set()
        for t in threads:
            t.join(timeout=5)
        save()
        os.close(fd)
    if "__noranges__" in errors:
        raise _NoRanges()
    if errors:
        raise FetchError("; ".join(dict.fromkeys(errors))
                         + ". Запустіть ще раз: скачування продовжиться з місця зупинки")
    if any(a + d < b for a, b, d in segs):
        raise FetchError("скачування не завершено; запустіть ще раз, воно продовжиться")
    prog.maybe_log(force=True)


def _single(s, info, part, state_path, *, chunk, max_fails, backoff, every, log, relogin):
    url, data, total, ranges = info["url"], info["data"], info["total"], info["ranges"]
    if os.path.exists(state_path):           # leftovers of a parallel run: start over
        os.remove(state_path)
        if os.path.exists(part):
            os.remove(part)
    have = os.path.getsize(part) if ranges and os.path.exists(part) else 0
    prog = _Progress(total, have, every, log)
    fails = 0
    while True:
        have = os.path.getsize(part) if ranges and os.path.exists(part) else 0
        if total and have > total:
            os.remove(part)
            have = 0
        if total and have == total:
            return
        gen = relogin.generation if relogin else 0
        headers = {"Range": f"bytes={have}-"} if have else {}
        if data is not None:
            headers.update(_form_headers(info.get("referer") or url))
        try:
            with s.open(url, data=data, headers=headers) as r:
                ctype = (r.headers.get("Content-Type") or "").lower()
                disp = (r.headers.get("Content-Disposition") or "").lower()
                if "html" in ctype and "attachment" not in disp:
                    raise _Expired()
                if have and r.status != 206:
                    have = 0                 # the server ignored the range: start over
                prog.reset(have)
                with open(part, "ab" if have else "wb") as f:
                    while True:
                        buf = r.read(chunk)
                        if not buf:
                            break
                        f.write(buf)
                        prog.add(len(buf))
                        prog.maybe_log()
                        fails = 0
            got = os.path.getsize(part)
            if total and got < total:
                raise ConnectionError("з'єднання обірвалося")
            prog.maybe_log(force=True)
            return
        except _Expired:
            fails += 1
            if relogin is None or fails > 3:
                raise FetchError("сайт віддає сторінку замість файлу") from None
            relogin(gen)
        except urllib.error.HTTPError as e:
            e.close()
            if e.code in (404, 410):
                raise FetchError(f"файл на сайті не знайдено ({_reason(e)})") from None
            fails += 1
            if e.code in (401, 403) and relogin is not None and fails <= 3:
                relogin(gen)
                continue
            if fails > max_fails:
                raise FetchError(f"{_reason(e)}; запустіть ще раз пізніше") from None
            time.sleep(_retry_after(e) or backoff(fails))
        except NET_ERRORS as e:
            fails += 1
            if fails > max_fails:
                raise FetchError(f"{_reason(e)}; запустіть ще раз — скачування продовжиться"
                                 if ranges else f"{_reason(e)}; запустіть ще раз") from None
            time.sleep(backoff(fails))


def download(s: Session, info: dict, dest: str, connections: int = 4, log=_log, relogin=None, *,
             min_parallel: int = MIN_PARALLEL, segment: int = SEGMENT, chunk: int = CHUNK,
             max_fails: int = MAX_FAILS, backoff=None, every: float = 30.0) -> str:
    """Download the archive described by ``info`` (see find_archive) to ``dest`` via ``dest``.part."""
    backoff = backoff or (lambda n: min(60.0, 2.0 ** n))
    part, state_path = dest + ".part", dest + ".part.json"
    total = info["total"]
    if total:
        allocated = os.stat(part).st_blocks * 512 if os.path.exists(part) else 0
        free = shutil.disk_usage(os.path.dirname(os.path.abspath(dest))).free
        if total - allocated > free:
            raise FetchError(f"на диску вільно {_gb(free)} ГБ, а архів {_gb(total)} ГБ: збільште том пода")
    opts = dict(chunk=chunk, max_fails=max_fails, backoff=backoff, every=every, log=log, relogin=relogin)
    parallel = info["ranges"] and total and (total >= min_parallel or os.path.exists(state_path))
    if parallel:
        try:
            _parallel(s, info["url"], part, state_path, total, connections, segment, **opts)
        except _NoRanges:
            log("[download] сервер перестав віддавати файл частинами: качаю одним з'єднанням")
            for p in (part, state_path):
                if os.path.exists(p):
                    os.remove(p)
            info = dict(info, ranges=False)
            _single(s, info, part, state_path, **opts)
    else:
        _single(s, info, part, state_path, **opts)
    if total and os.path.getsize(part) != total:
        raise FetchError(f"розмір файлу {os.path.getsize(part)} замість {total}; запустіть ще раз")
    if not zipfile.is_zipfile(part):
        for p in (part, state_path):
            if os.path.exists(p):
                os.remove(p)
        raise FetchError("скачаний файл не є цілим zip-архівом: спробуйте ще раз; якщо повториться, "
                         "архів на сайті може бути пошкоджений — напишіть авторам")
    os.replace(part, dest)
    if os.path.exists(state_path):
        os.remove(state_path)
    log(f"[download] готово: {dest} ({_gb(os.path.getsize(dest))} ГБ)")
    return dest


def _load_link_state(state_path: str, part: str) -> dict | None:
    try:
        with open(state_path) as f:
            st = json.load(f)
        if not isinstance(st, dict) or not os.path.exists(part):
            return None
        if st.get("total") is not None and os.path.getsize(part) > int(st["total"]):
            return None
        return st
    except (OSError, ValueError, TypeError):
        return None


def download_link(s: Session, url: str, out_dir: str, name: str | None = None, slug: str = "dataset",
                  log=_log, relogin=None, *, part_name: str | None = None, chunk: int = CHUNK,
                  max_fails: int = MAX_FAILS, backoff=None, every: float = 30.0):
    """Download the file behind a direct link - e.g. the one ditto e-mails - through one connection.

    The first request is the probe and the download at once (``Range: bytes=0-``), so a link that
    may be used only a few times is not spent on probes and the portal counts one download.  After
    a dropped connection or a restart it continues with a range request, also from a fresh link to
    the same file (same size and name).
    -> ("file", path) | ("page", parsed page) when the link opens a web page |
    ("other", content type) when the link serves something that is not a zip (nothing downloaded)."""
    backoff = backoff or (lambda n: min(60.0, 2.0 ** n))
    os.makedirs(out_dir, exist_ok=True)
    part = os.path.join(out_dir, part_name or f".{slug or 'dataset'}.link.part")
    state_path = part + ".json"
    st = _load_link_state(state_path, part)
    if st is None:
        for p in (part, state_path):
            if os.path.exists(p):
                os.remove(p)
    prog, fails, answered = None, 0, False

    def save():
        tmp = state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f)
        os.replace(tmp, state_path)

    def drop_partial():
        for p in (part, state_path):
            if os.path.exists(p):
                os.remove(p)

    while True:
        have = os.path.getsize(part) if st is not None and os.path.exists(part) else 0
        total = st.get("total") if st else None
        if total is not None and have >= total:
            break
        gen = relogin.generation if relogin else 0
        try:
            with s.open(url, headers={"Range": f"bytes={have}-"}) as r:
                ctype = (r.headers.get("Content-Type") or "").lower()
                disp = r.headers.get("Content-Disposition") or ""
                if "html" in ctype and "attachment" not in disp.lower():
                    if not answered:
                        return "page", _parse(r, r.read(4 << 20), s)
                    raise _Expired()
                fname = _filename(disp, r.geturl())
                if not answered and not _zip_like({"filename": fname, "ctype": ctype}):
                    return "other", ctype or "тип невідомий"
                answered = True
                start, size = 0, None
                m = re.match(r"bytes\s+(\d+)-\d+/(\d+|\*)", r.headers.get("Content-Range", ""))
                if r.status == 206 and m:
                    start = int(m.group(1))
                    size = int(m.group(2)) if m.group(2) != "*" else None
                    ranges = True
                else:
                    n = r.headers.get("Content-Length", "")
                    size = int(n) if n.isdigit() and r.status == 200 else None
                    ranges = "bytes" in (r.headers.get("Accept-Ranges") or "").lower()
                if have:
                    same = ((total is None or size is None or total == size)
                            and (not st.get("filename") or not fname or st["filename"] == fname))
                    if r.status == 206 and (start != have or not same):
                        log("[download] за посиланням інший файл: починаю з початку")
                        drop_partial()
                        st = None
                        continue
                    if r.status != 206:
                        log("[download] сервер не продовжує з місця зупинки: качаю з початку")
                        have = 0
                if size is not None:
                    free = shutil.disk_usage(out_dir).free
                    if size - have > free:
                        raise FetchError(f"на диску вільно {_gb(free)} ГБ, а архів {_gb(size)} ГБ: "
                                         "збільште том пода")
                if not have:
                    st = {"total": size, "filename": fname, "ranges": ranges}
                    log(f"[download] {fname or 'архів'}: "
                        + (f"{_gb(size)} ГБ" if size else "розмір невідомий") + ", одне з'єднання"
                        + (", з докачуванням" if ranges else " (сервер не дає докачувати)"))
                else:
                    log(f"[download] продовжую з місця зупинки: уже є {_gb(have)} ГБ")
                st["ranges"] = ranges
                st["url"] = url           # a restart continues with it (kept on the volume only)
                if st.get("total") is None and size is not None:
                    st["total"] = size
                save()
                if prog is None:
                    prog = _Progress(st.get("total"), have, every, log)
                else:
                    prog.total = st.get("total")
                    prog.reset(have)
                with open(part, "ab" if have else "wb") as f:
                    while True:
                        buf = r.read(chunk)
                        if not buf:
                            break
                        f.write(buf)
                        prog.add(len(buf))
                        prog.maybe_log()
                        fails = 0
            if st.get("total") is not None and os.path.getsize(part) < st["total"]:
                raise ConnectionError("з'єднання обірвалося")
            break             # complete (or of unknown size and ended normally: the zip check decides)
        except _Expired:
            fails += 1
            if relogin is None or fails > 2:
                raise LinkExpired("посилання більше не віддає файл (сайт показує сторінку): мабуть, "
                                  "воно прострочене. Запросіть новий лист і запустіть з новим "
                                  "DITTO_FILE_URL - уже скачане продовжиться") from None
            relogin(gen)
        except urllib.error.HTTPError as e:
            e.close()
            if e.code == 416 and have:
                break         # nothing left to send: the file is complete
            if e.code in (401, 403, 404, 410):
                if e.code in (401, 403) and answered and relogin is not None and fails < 2:
                    fails += 1
                    relogin(gen)
                    continue
                if not answered:
                    raise LinkExpired(f"посилання не працює ({_reason(e)}): мабуть, воно "
                                      "прострочене або вже використане. Запросіть новий лист (кнопка "
                                      "завантаження на сторінці датасету) і передайте нове посилання"
                                      ) from None
                raise LinkExpired(f"посилання перестало працювати ({_reason(e)}): мабуть, воно "
                                  "прострочене. Запросіть новий лист і запустіть з новим "
                                  "DITTO_FILE_URL - уже скачане продовжиться") from None
            fails += 1
            if fails > max_fails:
                raise FetchError(f"{_reason(e)}; запустіть ще раз - скачування продовжиться") from None
            time.sleep(_retry_after(e) or backoff(fails))
        except NET_ERRORS as e:
            fails += 1
            if fails > max_fails:
                resumable = bool(st and st.get("ranges"))
                raise FetchError(f"{_reason(e)}; запустіть ще раз"
                                 + (" - скачування продовжиться" if resumable else "")) from None
            time.sleep(backoff(fails))
    if prog is not None:
        prog.maybe_log(force=True)
    if not zipfile.is_zipfile(part):
        drop_partial()
        raise FetchError("скачаний файл не є цілим zip-архівом: спробуйте ще раз; якщо повториться, "
                         "архів на сайті може бути пошкоджений - напишіть авторам")
    fname = name or (st or {}).get("filename") or f"{slug or 'dataset'}.zip"
    if not fname.lower().endswith(".zip"):
        fname += ".zip"
    dest = os.path.join(out_dir, fname)
    os.replace(part, dest)
    if os.path.exists(state_path):
        os.remove(state_path)
    log(f"[download] готово: {dest} ({_gb(os.path.getsize(dest))} ГБ)")
    return "file", dest


LINK_OPTS = ("chunk", "max_fails", "backoff", "every")


def _pending_link(out_dir: str, slug: str) -> str | None:
    """The link of an unfinished link download in ``out_dir`` (to continue after a restart)."""
    part = os.path.join(out_dir, f".{slug or 'dataset'}.link.part")
    st = _load_link_state(part + ".json", part)
    url = (st or {}).get("url")
    return url if isinstance(url, str) and url.startswith(("http://", "https://")) else None


def _forget_link(out_dir: str, slug: str) -> None:
    """The remembered link stopped working: keep the partial file, drop the link."""
    state_path = os.path.join(out_dir, f".{slug or 'dataset'}.link.part.json")
    try:
        with open(state_path) as f:
            st = json.load(f)
        st.pop("url", None)
        with open(state_path, "w") as f:
            json.dump(st, f)
    except (OSError, ValueError, AttributeError):
        pass


def _fetch_link(s: Session, url: str, out_dir: str, name: str | None, slug: str, log, relogin,
                **opts) -> list[str]:
    """What a direct link gives: the archive itself, or - when the link opens a web page - the
    archive(s) that page links to; all through one connection each (see download_link)."""
    lopts = {k: v for k, v in opts.items() if k in LINK_OPTS}
    kind, res = download_link(s, url, out_dir, name, slug, log, relogin, **lopts)
    if kind == "file":
        return [res]
    if kind == "other":
        raise NotFound(f"за посиланням {_safe_url(url)} не zip-архів ({res})")
    page = res
    if page.login_form() is not None:
        raise LoginError("посилання відкриває форму входу: вхід потрібен тим самим акаунтом, на "
                         "пошту якого прийшов лист")
    cands = [(u, t) for u, d, t, _ in _candidates(page, name, slug) if d is None]
    zips = [(u, t) for u, t in cands if urllib.parse.urlparse(u).path.lower().endswith(".zip")]
    if len(zips) > 1:
        log(f"[download] на сторінці за посиланням {len(zips)} архіви - скачую всі")
        paths = []
        for i, (u, _) in enumerate(zips, 1):
            k, r = download_link(s, u, out_dir, None, slug, log, relogin,
                                 part_name=f".{slug or 'dataset'}-{i}.link.part", **lopts)
            if k == "file":
                paths.append(r)
        if paths:
            return paths
    for u, t in cands:
        log(f"[download] сторінка за посиланням веде на {t or _safe_url(u)}")
        k, r = download_link(s, u, out_dir, name, slug, log, relogin, **lopts)
        if k == "file":
            return [r]
    raise NotFound(f"посилання {_safe_url(url)} відкриває сторінку без архіву. Відкрийте його в "
                   "браузері: якщо скачування почнеться, скопіюйте адресу файлу (список завантажень "
                   "-> правою кнопкою -> «Копіювати адресу посилання») і передайте її як DITTO_FILE_URL")


def _download_infos(s: Session, infos: list[dict], out_dir: str, name: str | None, slug: str,
                    connections: int, log, relogin, **opts) -> list[str]:
    paths = []
    for info in infos:
        if info.get("link"):
            paths += _fetch_link(s, info["link"], out_dir, name if len(infos) == 1 else None, slug,
                                 log, relogin, **opts)
            continue
        fname = (name if len(infos) == 1 and name else None) or info["filename"] or "dataset.zip"
        if not fname.lower().endswith(".zip"):
            fname += ".zip"
        dest = os.path.join(out_dir, fname)
        if os.path.exists(dest) and zipfile.is_zipfile(dest):
            log(f"[download] архів уже скачано: {dest}")
            paths.append(dest)
            continue
        size = f"{_gb(info['total'])} ГБ" if info["total"] else "розмір невідомий"
        how = (f"до {max(1, connections)} з'єднань, з докачуванням" if info["ranges"]
               else "одне з'єднання (сервер не дає докачувати)")
        log(f"[download] {fname}: {size}, {how}")
        paths.append(download(s, info, dest, connections, log=log, relogin=relogin, **opts))
    return paths


def _save_debug(s: Session, debug_dir: str, log=_log) -> None:
    """Pages the script saw, for diagnosis: <debug_dir>/NN_<path>.html with hidden form values and
    tokens masked, and links.txt (links, forms, buttons, scripts of every page)."""
    try:
        os.makedirs(debug_dir, exist_ok=True)
        lines: list[str] = []
        for i, page in enumerate(s.pages, 1):
            path = _safe_url(page.base).split("://", 1)[-1].split("/", 1)[-1]
            stem = re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_")[:60] or "root"
            with open(os.path.join(debug_dir, f"{i:02d}_{stem}.html"), "w", encoding="utf-8") as f:
                f.write(f"<!-- {_safe_url(page.base)} -->\n{_sanitize(page.raw)}")
            lines.append(f"== {i:02d} {_safe_url(page.base)}")
            lines += [f"link    {t or '-'} -> {_safe_url(h)}" for h, t in page.links]
            lines += [f"form    {fm['method'].upper()} {_safe_url(fm['action'])}: "
                      + ", ".join(f"{x.get('name') or '?'}[{x.get('type') or x['_tag']}]"
                                  for x in fm["inputs"]) for fm in page.forms]
            for b in page.buttons:
                attrs = {k: v for k, v in b["attrs"].items()
                         if k in ("id", "class", "type", "onclick", "formaction", "disabled")}
                lines.append(f"button  {b['text'] or '-'} {_mask_tokens(json.dumps(attrs, ensure_ascii=False))}")
            lines += [f"script  {_safe_url(u)}" for u in page.scripts]
            lines += [f"in code {_safe_url(u)}" for u in page.code_urls()]
        with open(os.path.join(debug_dir, "links.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        log(f"[download] сторінки, які бачив скрипт (без токенів), збережено в {debug_dir}")
    except OSError as e:
        log(f"[download] не вдалося зберегти сторінки для діагностики: {e}")


def _zip_links(s: Session, page_url: str, log=_log) -> list[dict]:
    """Every archive the dataset page links to directly (``*.zip``) - a dataset split into parts."""
    try:
        root = s.page(page_url)
    except NET_ERRORS:
        return []
    slug = urllib.parse.urlparse(page_url).path.strip("/").split("/")[-1].lower()
    out, names = [], set()
    for url, data, label, _ in _candidates(root, None, slug):
        if data is not None or not urllib.parse.urlparse(url).path.lower().endswith(".zip"):
            continue
        try:
            kind, res = _probe(s, url, referer=root.base)
        except NET_ERRORS:
            continue
        if kind == "file" and _zip_like(res) and (res["filename"] or url) not in names:
            names.add(res["filename"] or url)
            out.append(res)
    return out


def _sign_in(page: str, user: str, password: str, log, login_tries: int, login_wait: float) -> Session:
    s = Session()
    for attempt in range(1, login_tries + 1):
        try:
            login(s, page, user, password, log)
            return s
        except Unreachable as e:
            if attempt == login_tries:
                raise
            log(f"[download] {e}; повторю через {login_wait:.0f} с")
            time.sleep(login_wait)
    return s


def fetch_ditto(page: str, out_dir: str, user: str, password: str, name: str | None = None,
                url: str | None = None, connections: int = 4, log=_log, login_tries: int = 4,
                login_wait: float = 60.0, debug_dir: str | None = None, **opts) -> str:
    """Sign in and download the dataset archive into ``out_dir``; returns its path.

    * ``url``: link(s) from the portal's e-mail, or the archive's address (several separated by
      spaces), each downloaded through one resumable connection (``download_link``).  Gmail's and
      Outlook's redirect wrappers are removed and non-download links refused (``check_links``)
      before the account is used.
    * Otherwise the archive is looked for on the dataset page; a page that links several archives
      (a dataset in parts) gets all of them downloaded (the first path is returned).  When the
      portal e-mails the link instead, the link is requested and ``LinkSent`` raised.
    * ``debug_dir``: when no archive is found, the pages seen are saved there (secrets masked)."""
    os.makedirs(out_dir, exist_ok=True)
    if name:
        dest = os.path.join(out_dir, name)
        if os.path.exists(dest) and zipfile.is_zipfile(dest):
            log(f"[download] архів уже скачано: {dest}")
            return dest
    links = None
    if url is not None:
        try:
            links = check_links(url)
        except NotFound as e:
            raise NotFound(f"DITTO_FILE_URL: {e}") from None
    s = _sign_in(page, user, password, log, login_tries, login_wait)
    relogin = _Relogin(s, page, user, password, log)
    slug = urllib.parse.urlparse(page).path.strip("/").split("/")[-1].lower() or "dataset"
    try:
        if links is not None:
            paths = []
            for u, who in links:
                log(f"[download] качаю за посиланням {_safe_url(u)}"
                    + (f" (обгортку {who} знято)" if who else ""))
                paths += _fetch_link(s, u, out_dir, name if len(links) == 1 else None, slug, log,
                                     relogin, **opts)
            return paths[0]
        pending = _pending_link(out_dir, slug)
        if pending:                 # a restart: continue with the link from the e-mail
            log("[download] є незавершене скачування: продовжую за попереднім посиланням")
            try:
                return _fetch_link(s, pending, out_dir, name, slug, log, relogin, **opts)[0]
            except NotFound:
                _forget_link(out_dir, slug)
                log("[download] попереднє посилання вже не працює: запрошую новий лист "
                    "(уже скачане продовжиться з новим посиланням)")
        infos = _zip_links(s, page, log) if not name else []
        if len(infos) > 1:
            log(f"[download] на сторінці {len(infos)} архіви - скачую всі: "
                + ", ".join(i["filename"] or _safe_url(i["url"]) for i in infos))
        else:
            infos = [find_archive(s, page, prefer=name, log=log)]
        return _download_infos(s, infos, out_dir, name, slug, connections, log, relogin, **opts)[0]
    except (NotFound, LinkSent) as e:
        if debug_dir:      # said aloud only when something is wrong; a requested e-mail is normal
            _save_debug(s, debug_dir, log if isinstance(e, NotFound) else (lambda *_: None))
        raise


def prepare_ditto(page: str, user: str, password: str, name: str | None = None, log=_log,
                  login_tries: int = 1, login_wait: float = 0.0, debug_dir: str | None = None) -> dict:
    """Sign in and find out how the archive is obtained, without downloading it: returns the
    archive found on the page; raises ``LinkSent`` after asking the portal to e-mail the link."""
    s = _sign_in(page, user, password, log, login_tries, login_wait)
    try:
        info = find_archive(s, page, prefer=name, log=log)
    except (NotFound, LinkSent) as e:
        if debug_dir:
            _save_debug(s, debug_dir, log if isinstance(e, NotFound) else (lambda *_: None))
        raise
    if info.get("link"):
        log("[download] сайт дає посилання на скачування одразу")
    else:
        log(f"[download] архів є на сторінці: {_safe_url(info['url'])}")
    return info


# ----------------------------------------------------------------------------------------------
# Command line
# ----------------------------------------------------------------------------------------------
def credentials() -> tuple[str, str]:
    user = os.environ.get("DITTO_USER", "").strip()
    password = os.environ.get("DITTO_PASSWORD", "")
    if (not user or not password) and sys.stdin.isatty():
        user = user or input("Логін на ditto.ing.unimore.it: ").strip()
        password = password or getpass.getpass("Пароль (не відображається): ")
    if not user or not password:
        raise LoginError("немає логіну й пароля: задайте DITTO_USER і DITTO_PASSWORD")
    return user, password


def _interrupt(signum, frame):
    raise KeyboardInterrupt


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fetch.py", description="Download a dataset from ditto.ing.unimore.it")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ditto", help="sign in and download the dataset archive (or request the "
                                     "e-mail with the download link: exit code 6)")
    p.add_argument("--page", required=True, help="dataset page, e.g. https://ditto.ing.unimore.it/toothfairy3/")
    p.add_argument("--out", required=True, help="folder for the archive")
    p.add_argument("--name", help="archive file name, e.g. ToothFairy2_Dataset.zip")
    p.add_argument("--url", help="link(s) from the portal's e-mail, or the archive's address "
                                 "(separated by spaces; the login is still used)")
    p.add_argument("--connections", type=int, default=4,
                   help="parallel connections for an archive linked on the page")
    p.add_argument("--debug-dir", help="save the pages seen here (secrets masked) when no archive is found")
    q = sub.add_parser("ditto-prepare", help="sign in and find the archive without downloading it; "
                                             "when the portal e-mails the link, request it (exit code 6)")
    q.add_argument("--page", required=True)
    q.add_argument("--name")
    q.add_argument("--debug-dir")
    c = sub.add_parser("ditto-check", help="only check the login")
    c.add_argument("--page", required=True)
    k = sub.add_parser("link-check", help="check a link pasted from the portal's e-mail without opening "
                                          "it (no account, no network): mail-client wrappers removed, "
                                          "links that are not downloads refused (exit code 3)")
    k.add_argument("--url", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "link-check":
        try:
            for u, who in check_links(a.url):
                _log(f"[data] посилання прийнято: {_safe_url(u)}"
                     + (f" (обгортку {who} знято)" if who else ""))
            return 0
        except FetchError as e:
            _log(f"[data] {e}")
            return e.code
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, _interrupt)
    try:
        user, password = credentials()
        if a.cmd == "ditto-check":
            login(Session(), a.page, user, password)
        elif a.cmd == "ditto-prepare":
            prepare_ditto(a.page, user, password, name=a.name or None, debug_dir=a.debug_dir)
        else:
            fetch_ditto(a.page, a.out, user, password, name=a.name or None,
                        url=a.url if a.url and a.url.strip() else None,
                        connections=a.connections, debug_dir=a.debug_dir)
        return 0
    except LinkSent as e:
        _log(f"[download] {e}")
        return e.code
    except FetchError as e:
        _log(f"[download] ПОМИЛКА: {e}")
        return e.code
    except KeyboardInterrupt:
        _log("[download] зупинено; наступний запуск продовжить з місця зупинки")
        return 130


if __name__ == "__main__":
    sys.exit(main())
