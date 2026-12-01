"""`dentalcase serve`: the viewer's local server (brief 5.7, 5.8; decisions Р-1, Р-16, Д-51, Д-52; PLT-VIEW-03,
PLT-REV-01, PLT-REV-02, PLT-H10, PLT-H14).

- It binds 127.0.0.1 and nothing else; there is no option to change it.
- Each actor named at start (`role:id`, a pseudonymous id) gets a random token, printed once and held in memory only.
  An API call carries it as `Authorization: Bearer <token>`: no cookie, so a page of another site cannot act with it,
  and no CORS header, so it cannot read an answer either. A request naming another Host than the server's own address
  (a DNS-rebinding page) or another Origin is refused.
- The viewer's page and scripts (`--viewer`) are read into memory at start and served without a token: they hold no
  patient data. Everything of the case needs a token and the role's right (`roles.py`); every API request goes into
  the access log (`access_log.py`).
- A module file is served only by a view id the case document names, and only one the platform takes: a surface to
  the page's script; a report through a one-time ticket, so that it opens in a sandboxed frame under its own content
  security policy (no script, nothing loaded but its inline images and styles).
- The case document is served only when it is valid and current (not stale): the page shows nothing derived with
  other data files.
- The clinician's decisions (`review.py`): one per request (a list is refused), only by a clinician, only on the case
  version shown (its sha256), and only after the evidence of that very subject was served to that very person for that
  version (brief 5.8: the evidence comes before the decision). The case is made again after each decision.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import access_log, capabilities, case, confirmations, manifest, params as P, registration, review, roles, scene

HOST = "127.0.0.1"
TICKET_SECONDS = 120
MAX_BODY = 4096
STATIC_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8", ".txt": "text/plain; charset=utf-8",
                ".svg": "image/svg+xml", ".png": "image/png"}
PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
            "connect-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
REPORT_CSP = ("sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; "
              "form-action 'none'; frame-ancestors 'self'")
COMMON_HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
                  "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin",
                  "Connection": "close"}      # one request per connection: an unread body never becomes the next one


class Refusal(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


def parse_actor(text: str) -> roles.Actor:
    """`role:id` (`clinician:dr-a`)."""
    role, sep, ident = text.partition(":")
    if not sep:
        raise ValueError("an actor is role:id, as clinician:dr-a")
    return roles.Actor(role, ident)


def load_static(folder) -> dict:
    """The viewer's files, read once: {url path: (bytes, content type)}. Only files of known types, never a dotfile;
    the server touches the folder no more after this."""
    if folder is None:
        return {}
    root = Path(folder).resolve()
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or p.is_symlink() or any(part.startswith(".") for part in rel.parts):
            continue
        ctype = STATIC_TYPES.get(p.suffix.lower())
        if ctype is None or not re.fullmatch(r"[A-Za-z0-9_./-]+", rel.as_posix()):
            continue
        out["/" + rel.as_posix()] = (p.read_bytes(), ctype)
    if "/index.html" in out:
        out["/"] = out["/index.html"]
    return out


class CaseServer:
    def __init__(self, case_dir, viewer_dir=None, actors=(), port: int = 0, params=None):
        self.case_dir = Path(case_dir)
        self.params = params or P.load()
        self.tokens = {secrets.token_urlsafe(32): a for a in actors}
        if len({a.id for a in actors}) != len(actors):
            raise ValueError("each actor once")
        self.static = load_static(viewer_dir)
        self.log = access_log.AccessLog(self.case_dir)
        g = capabilities.glossary()
        self.glossary = {"version": g["version"], "status": g["status"],
                         "terms": {x["id"]: {"uk": x["uk"], "en": x["en"], "src": x["src"]} for x in g["terms"]}}
        self.evidence: set = set()
        self.tickets: dict = {}
        self._lock = threading.Lock()
        self._serving = threading.Event()
        self._cache: tuple = (None, None)
        if manifest.report(self.case_dir) is not None:
            manifest.refresh(self.case_dir)          # the stored case is never older than its sources (PLT-H04)
        self.httpd = ThreadingHTTPServer((HOST, port), _handler(self))
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]

    # -------------------------------------------------------------------------------------------- the case
    def doc(self) -> dict:
        raw = (self.case_dir / "case.json").read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        with self._lock:
            if self._cache[0] == digest:
                return self._cache[1]
        doc = json.loads(raw.decode("utf-8"))
        if case.problems(doc, derived=True, params=self.params):
            raise Refusal(409, "case_invalid")
        if case.stale(doc, self.params):
            raise Refusal(409, "case_stale")
        with self._lock:
            self._cache = (digest, doc)
        return doc

    def urls(self) -> list[tuple[roles.Actor, str]]:
        return [(a, f"http://{HOST}:{self.port}/#token={t}") for t, a in self.tokens.items()]

    def serve_forever(self):
        self._serving.set()
        try:
            self.httpd.serve_forever()
        finally:
            self._serving.clear()

    def shutdown(self):
        """Stop serving (from another thread) and close the socket; a server that never served is only closed
        (`http.server`'s shutdown waits for a loop that never ran)."""
        if self._serving.is_set():
            self.httpd.shutdown()
        self.httpd.server_close()

    # -------------------------------------------------------------------------------------------- evidence
    def evidence_of(self, doc: dict, kind: str, subject: dict) -> dict:
        """What the clinician sees before deciding on a subject (brief 5.8): the results it rests on and their
        reports, the platform's own checks with their codes, the links and the contradictions it is part of, and the
        decision in force on it."""
        res = {r["result_id"]: r for r in doc["module_results"]}
        if kind == "result_use":
            ids = [r["result_id"] for r in doc["module_results"] if r["sha256"] == subject["result_sha256"]]
            regs = []
        else:
            regs = review.pair_registrations(doc, subject)
            ids = sorted({r["result_id"] for r in regs} | {v for r in regs for v in r["pairing"].values() if v})
            # a registration whose numbers are withheld (Д-32) shows its teeth as counts, never by number
            shown = []
            for r in regs:
                held = registration.numbers_withheld(doc, r)
                if held:
                    counts: dict = {}
                    for t in r["teeth"]:
                        counts[t["state"]] = counts.get(t["state"], 0) + 1
                    r = {**{k: v for k, v in r.items() if k != "teeth"}, "teeth": [], "teeth_counts": counts}
                shown.append({**r, "numbers_withheld": held})
            regs = shown
        reports = [v["view_id"] for v in doc["views"] if v["result_id"] in ids and v["role"] == "report"
                   and v["accepted"]]
        links = [x for x in doc["links"] if kind != "result_use" and x["link_id"] ==
                 f"scan:{subject['scan_study']}:{subject['jaw']}"]
        key = review.subject_key(kind, subject)
        return {"kind": kind, "subject": subject, "basis": review.basis(doc, kind, subject),
                "results": [res[i] for i in ids], "reports": reports,
                "registrations": regs, "links": links,
                "contradictions": [c for c in doc["contradictions"] if set(c["sources"]) & set(ids)],
                "decision": next((d for d in doc["review"]["decisions"]
                                  if review.subject_key(d["kind"], d["subject"]) == key), None)}


def _handler(server: CaseServer):
    class Handler(BaseHTTPRequestHandler):
        server_version = "dentalcase"
        sys_version = ""
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):          # nothing to stderr: the access log is the record (no time, no address)
            pass

        # ------------------------------------------------------------------------------------ plumbing
        def _send(self, status: int, body: bytes, ctype: str, extra=None):
            self.close_connection = True
            self.send_response(status)
            for k, v in {**COMMON_HEADERS, "Content-Type": ctype, "Content-Length": str(len(body)),
                         "X-Frame-Options": "DENY", **(extra or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, obj, extra=None):
            self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
                       {"Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'", **(extra or {})})

        def _host_ok(self) -> bool:
            own = {f"{HOST}:{server.port}", f"localhost:{server.port}"}
            if self.headers.get("Host") not in own:
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin in {f"http://{h}" for h in own}

        def _actor(self) -> roles.Actor | None:
            auth = self.headers.get("Authorization") or ""
            if not auth.startswith("Bearer "):
                return None
            given = auth[len("Bearer "):].strip()
            for token, actor in server.tokens.items():
                if secrets.compare_digest(token.encode(), given.encode()):
                    return actor
            return None

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise Refusal(413, "body_too_large")
            if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
                raise Refusal(415, "json_only")
            try:
                return json.loads(self.rfile.read(n).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise Refusal(400, "not_json") from None

        # ------------------------------------------------------------------------------------ methods
        def do_GET(self):
            self._route("GET")

        def do_HEAD(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")

        def _other(self):
            self._json(405, {"error": "method_not_allowed"})

        do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _other

        def _route(self, method: str):
            if not self._host_ok():
                server.log.record(None, "request", "host_or_origin", "refused")
                self._json(403, {"error": "host_or_origin"})
                return
            path = urlsplit(self.path).path
            if path == "/api/glossary" and method == "GET":         # the page's words: no patient data, no token
                server.log.record(self._actor(), "GET /api/glossary", "glossary", "allowed")
                self._json(200, server.glossary)
            elif path.startswith("/api/"):
                self._api(method, path)
            elif path.startswith("/views/"):
                self._ticket(method, path)
            elif method == "GET" and path in server.static:
                body, ctype = server.static[path]
                self._send(200, body, ctype, {"Content-Security-Policy": PAGE_CSP})
            else:
                self._json(404, {"error": "not_found"})

        # ------------------------------------------------------------------------------------ the API
        def _api(self, method: str, path: str):
            actor = self._actor()
            action = f"{method} {path}"
            if actor is None:
                server.log.record(None, action, "-", "denied")
                self._json(401, {"error": "token"})
                return
            try:
                status, obj, what = self._dispatch(actor, method, path)
            except roles.PermissionDenied:
                server.log.record(actor, action, "-", "denied")
                self._json(403, {"error": "role"})
                return
            except Refusal as r:
                server.log.record(actor, action, r.code, "refused" if r.status != 404 else "not_found")
                self._json(r.status, {"error": r.code})
                return
            except review.DecisionRefused as r:
                server.log.record(actor, action, r.code, "refused")
                self._json(409, {"error": r.code})
                return
            except Exception as exc:     # noqa: BLE001 - logged and answered, never a trace to the client
                server.log.record(actor, action, type(exc).__name__, "error")
                self._json(500, {"error": "server_error"})
                return
            server.log.record(actor, action, what, "allowed")
            if isinstance(obj, tuple):
                self._send(status, obj[0], obj[1], {"Content-Security-Policy": "default-src 'none'"})
            else:
                self._json(status, obj)

        def _dispatch(self, actor: roles.Actor, method: str, path: str):
            q = parse_qs(urlsplit(self.path).query)
            if method == "GET" and path == "/api/session":
                roles.require(actor, "view_case")
                doc = server.doc()
                return 200, {"actor": {"role": actor.role, "id": actor.id}, "case_id": doc["case_id"],
                             "case_version": doc["case_version"], "case_sha256": case.case_sha256(doc),
                             "may_decide": roles.may(actor, "review_finding")}, "session"
            if method == "GET" and path == "/api/case":
                roles.require(actor, "view_case")
                return 200, server.doc(), "case"
            if method == "GET" and path == "/api/queue":
                roles.require(actor, "view_case")
                doc = server.doc()
                items = confirmations.items(doc)
                return 200, {"items": items, "count": len(items),
                             "installation": confirmations.installation_items(doc)}, "queue"
            if method == "GET" and path == "/api/scene":
                roles.require(actor, "view_case")
                day = (q.get("day") or [""])[0]
                if day and not re.fullmatch(r"-?[0-9]{1,6}", day):
                    raise Refusal(400, "day")
                return 200, scene.scene(server.doc(), int(day) if day else None, server.params), "scene"
            if method == "GET" and path == "/api/evidence":
                roles.require(actor, "view_case")
                doc = server.doc()
                kind = (q.get("kind") or [""])[0]
                try:
                    subject = json.loads((q.get("subject") or [""])[0])
                except json.JSONDecodeError:
                    raise Refusal(400, "subject") from None
                if kind not in review.KINDS or not review._subject_ok(kind, subject) or \
                        not review.basis(doc, kind, subject):
                    raise Refusal(404, "subject_not_in_case")
                key = review.subject_key(kind, subject)
                with server._lock:
                    server.evidence.add((actor.id, key, case.case_sha256(doc)))
                return 200, server.evidence_of(doc, kind, subject), key
            m = re.fullmatch(r"/api/views/(v[0-9]{1,5})", path)
            if method == "GET" and m:
                roles.require(actor, "view_case")
                v, raw = self._view(m.group(1), "surface")
                return 200, (raw, "model/stl"), v["view_id"]
            m = re.fullmatch(r"/api/views/(v[0-9]{1,5})/ticket", path)
            if method == "POST" and m:
                roles.require(actor, "view_case")
                v, _ = self._view(m.group(1), "report")
                ticket = secrets.token_urlsafe(24)
                with server._lock:
                    server.tickets[ticket] = (v["view_id"], actor.id, time.monotonic() + TICKET_SECONDS)
                return 200, {"url": f"/views/{ticket}"}, v["view_id"]
            if method == "POST" and path == "/api/decisions":
                roles.require(actor, "review_finding")
                body = self._body()
                if not isinstance(body, dict):
                    raise Refusal(400, "one_decision_per_request")
                if set(body) - {"kind", "subject", "answer", "note", "case_sha256"}:
                    raise Refusal(400, "unknown_field")
                doc = server.doc()
                if body.get("case_sha256") != case.case_sha256(doc):
                    raise Refusal(409, "case_changed")
                kind, subject = body.get("kind"), body.get("subject")
                if kind not in review.KINDS or not review._subject_ok(kind, subject):
                    raise Refusal(400, "unknown_subject")
                key = review.subject_key(kind, subject)
                with server._lock:
                    shown = (actor.id, key, body["case_sha256"]) in server.evidence
                if not shown:
                    raise Refusal(409, "evidence_not_shown")
                if manifest.report(server.case_dir) is None:
                    raise Refusal(409, "case_without_intake")      # the case could not be made again
                entry = review.decide(server.case_dir, doc, actor, kind, subject, body.get("answer"), body.get("note"))
                after = manifest.refresh(server.case_dir)
                return 200, {"decision_id": f"d{entry['seq']}", "case_sha256": case.case_sha256(after)}, \
                    f"{key}:d{entry['seq']}"
            if method == "GET" and path == "/api/logs":
                roles.require(actor, "read_logs")
                return 200, {"journal": review.problems(server.case_dir), "access": server.log.problems()}, "logs"
            raise Refusal(404, "not_found")

        def _view(self, view_id: str, role: str) -> tuple[dict, bytes]:
            """The view and its bytes, read once: the bytes served are the bytes whose sha256 was checked."""
            v = next((v for v in server.doc()["views"] if v["view_id"] == view_id), None)
            if v is None or v["role"] != role or not v["accepted"]:
                raise Refusal(404, "view_not_found")
            raw = (server.case_dir / v["path"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != v["sha256"]:
                raise Refusal(409, "view_changed")          # the file is not what the case named: never served
            return v, raw

        # ------------------------------------------------------------------------------------ a report's ticket
        def _ticket(self, method: str, path: str):
            m = re.fullmatch(r"/views/([A-Za-z0-9_-]{20,64})", path)
            with server._lock:
                found = server.tickets.pop(m.group(1), None) if m and method == "GET" else None
            if found is None or found[2] < time.monotonic():
                server.log.record(None, "GET /views", "ticket", "denied")
                self._json(404, {"error": "not_found"})
                return
            view_id, actor_id, _ = found
            actor = next(a for a in server.tokens.values() if a.id == actor_id)
            try:
                v, raw = self._view(view_id, "report")
            except Refusal as r:
                server.log.record(actor, "GET /views", r.code, "refused")
                self._json(r.status, {"error": r.code})
                return
            server.log.record(actor, "GET /views", view_id, "allowed")
            self._send(200, raw, "text/html; charset=utf-8",
                       {"Content-Security-Policy": REPORT_CSP, "X-Frame-Options": "SAMEORIGIN"})

    return Handler
