"""Phase 3, `dentalcase serve` (serve.py; decisions Р-1, Р-16, Д-51, Д-52; brief 5.7, 5.8; PLT-VIEW-03, PLT-REV-02,
PLT-H10, PLT-H14): the local server of the viewer on the fused phantom case - where it listens, who may do what, which
files it gives, how a decision reaches the journal, and the access log."""
from __future__ import annotations

import hashlib
import http.client
import inspect
import json
import pathlib
import shutil
import socket
import threading
import time
from urllib.parse import quote

import pytest

from dentalcase import access_log, case, cli, confirmations, lenses, manifest, params as P, review, roles, serve

from phantom_cases import CT, STUDY

CLIN = roles.Actor("clinician", "clin-01")
ASST = roles.Actor("assistant", "asst-01")
AUD = roles.Actor("auditor", "aud-01")
PAT = roles.Actor("patient", "pat-01")
ADMIN = roles.Actor("admin", "adm-01")
PAIR = {"scan_study": STUDY["right"], "jaw": "lower", "cbct_study": CT}
UPPER = {**PAIR, "jaw": "upper"}


@pytest.fixture
def running(fused, tmp_path):
    case_dir = tmp_path / "case"
    shutil.copytree(fused[0], case_dir, symlinks=True)
    viewer = tmp_path / "viewer"
    (viewer / "vendor").mkdir(parents=True)
    (viewer / "index.html").write_text("<!doctype html><title>v</title>", encoding="utf-8")
    (viewer / "viewer.js").write_text("export const x = 1;\n", encoding="utf-8")
    (viewer / "vendor" / "lib.js").write_text("export {};\n", encoding="utf-8")
    (viewer / ".secret.js").write_text("no", encoding="utf-8")
    (viewer / "notes.md").write_text("no", encoding="utf-8")
    server = serve.CaseServer(case_dir, viewer, [CLIN, ASST, AUD, PAT, ADMIN])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server, case_dir
    server.shutdown()


def token_of(server, actor) -> str:
    return next(t for t, a in server.tokens.items() if a == actor)


def call(server, method, path, actor=None, body=None, headers=None, host=None):
    c = http.client.HTTPConnection(serve.HOST, server.port, timeout=60)
    h = {"Host": host or f"{serve.HOST}:{server.port}", **(headers or {})}
    if actor is not None:
        h["Authorization"] = f"Bearer {token_of(server, actor)}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        h.setdefault("Content-Type", "application/json")
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = (r.status, dict(r.getheaders()), r.read())
    c.close()
    return out


def js(resp):
    return json.loads(resp[2].decode("utf-8"))


def vurl(v: dict, ticket: bool = False) -> str:
    """A view's address: its id and the sha256 the case names for it."""
    return f"/api/views/{v['view_id']}/{v['sha256']}" + ("/ticket" if ticket else "")


def raw_request(server, text: str) -> tuple[int, dict]:
    """A request sent as it is written (a header the client libraries would not send): its status and JSON answer."""
    with socket.create_connection((serve.HOST, server.port), timeout=60) as sock:
        sock.sendall(text.encode("utf-8"))
        data = b""
        while chunk := sock.recv(65536):
            data += chunk
    head, _, body = data.partition(b"\r\n\r\n")
    return int(head.split()[1]), (json.loads(body) if body.startswith(b"{") else {})


# ------------------------------------------------------------------------------------------------ where it listens
def test_it_listens_on_127_0_0_1_only_and_has_no_option_to_change_it(running):
    server, _ = running
    assert server.httpd.server_address[0] == "127.0.0.1"
    assert "host" not in inspect.signature(serve.CaseServer).parameters
    assert "--host" not in inspect.getsource(cli)      # the command line offers none either


def test_another_host_or_origin_is_refused(running):
    server, _ = running
    assert call(server, "GET", "/api/case", CLIN, host=f"evil.example:{server.port}")[0] == 403
    assert call(server, "GET", "/api/case", CLIN, headers={"Origin": "http://evil.example"})[0] == 403
    assert call(server, "GET", "/api/case", CLIN, host=f"localhost:{server.port}")[0] == 200


# ------------------------------------------------------------------------------------------------ the page
def test_the_page_is_served_from_memory_with_its_security_policy_and_nothing_else(running):
    server, _ = running
    status, headers, body = call(server, "GET", "/")
    assert status == 200 and body.startswith(b"<!doctype html>")
    assert "script-src 'self'" in headers["Content-Security-Policy"] and headers["X-Content-Type-Options"] == "nosniff"
    assert call(server, "GET", "/vendor/lib.js")[0] == 200
    for path in ("/.secret.js", "/notes.md", "/../case.json", "/%2e%2e/case.json", "/case.json", "/api"):
        assert call(server, "GET", path)[0] == 404, path


# ------------------------------------------------------------------------------------------------ who may do what
@pytest.mark.parametrize("actor, path, status", [
    (None, "/api/case", 401), (CLIN, "/api/case", 200), (ASST, "/api/case", 200), (AUD, "/api/case", 200),
    (PAT, "/api/case", 403), (ADMIN, "/api/case", 403),
    (CLIN, "/api/logs", 403), (AUD, "/api/logs", 200), (ADMIN, "/api/logs", 200),
    (CLIN, "/api/queue", 200), (CLIN, "/api/scene", 200), (CLIN, "/api/session", 200), (CLIN, "/api/nothing", 404),
    (CLIN, "/api/lenses", 200), (ASST, "/api/lenses", 200), (PAT, "/api/lenses", 403), (None, "/api/lenses", 401),
])
def test_each_role_has_its_rights_and_no_more(running, actor, path, status):
    server, _ = running
    assert call(server, "GET", path, actor)[0] == status


def test_a_token_is_needed_and_only_the_servers_own(running):
    server, _ = running
    assert call(server, "GET", "/api/case", headers={"Authorization": "Bearer not-a-token"})[0] == 401
    assert call(server, "GET", "/api/case", headers={"Authorization": f"Basic {token_of(server, CLIN)}"})[0] == 401
    token = token_of(server, CLIN)
    for wrong in (token[:-1], token[:8], token + "x", token[1:], ""):         # a token is all of it, nothing more
        assert call(server, "GET", "/api/case", headers={"Authorization": f"Bearer {wrong}"})[0] == 401, wrong
    assert call(server, "GET", "/api/case", headers={"Authorization": f"Bearer {token}"})[0] == 200
    url = dict((a, u) for a, u in server.urls())[CLIN]
    assert url.startswith(f"http://127.0.0.1:{server.port}/#token=")     # the token travels in the fragment only


# ------------------------------------------------------------------------------------------------ what it gives
def test_the_case_the_queue_and_the_scene_are_the_packages_own(running):
    server, case_dir = running
    doc = case.load(case_dir / "case.json")
    assert js(call(server, "GET", "/api/case", CLIN)) == doc
    q = js(call(server, "GET", "/api/queue", CLIN))
    assert q["count"] == confirmations.count(doc) == len(q["items"]) and q["installation"]
    s = js(call(server, "GET", "/api/scene", CLIN))
    assert s["state"] == "patient_frame" and s["study_key"] == CT
    assert js(call(server, "GET", "/api/scene?day=0", CLIN))["state"] == "patient_frame"
    assert call(server, "GET", "/api/scene?day=x", CLIN)[0] == 400
    session = js(call(server, "GET", "/api/session", ASST))
    assert session["may_decide"] is False and session["case_sha256"] == case.case_sha256(doc)
    # the lenses on the case as stored (Д-142): the package's own view, computed on the request, never stored
    got = js(call(server, "GET", "/api/lenses", CLIN))
    assert got == {"case_version": doc["case_version"], "lenses": lenses.views(doc)}
    assert case.load(case_dir / "case.json") == doc


def test_a_surface_is_given_by_its_view_id_and_a_report_only_through_a_one_time_ticket(running):
    server, case_dir = running
    doc = case.load(case_dir / "case.json")
    surface = next(v for v in doc["views"] if v["role"] == "surface")
    report = next(v for v in doc["views"] if v["role"] == "report")
    status, headers, body = call(server, "GET", vurl(surface), CLIN)
    assert status == 200 and body == (case_dir / surface["path"]).read_bytes()
    assert call(server, "GET", vurl(report), CLIN)[0] == 404                       # a report never as a surface
    assert call(server, "GET", f"/api/views/{surface['view_id']}", CLIN)[0] == 404       # never by its id alone
    url = js(call(server, "POST", vurl(report, ticket=True), CLIN, body={}))["url"]
    status, headers, body = call(server, "GET", url)
    assert status == 200 and body == (case_dir / report["path"]).read_bytes()
    assert headers["Content-Security-Policy"].startswith("sandbox;") and "script-src" not in \
        headers["Content-Security-Policy"]
    assert call(server, "GET", url)[0] == 404                               # one use
    assert call(server, "GET", "/views/" + "x" * 32)[0] == 404


def test_a_file_changed_on_disk_is_never_served(running):
    server, case_dir = running
    doc = case.load(case_dir / "case.json")
    surface = next(v for v in doc["views"] if v["role"] == "surface")
    (case_dir / surface["path"]).write_bytes(b"changed")
    assert js(call(server, "GET", vurl(surface), CLIN)) == {"error": "view_changed"}


def test_a_view_the_builder_did_not_take_is_never_served(running):
    server, case_dir = running
    doc = case.load(case_dir / "case.json")
    surface = next(v for v in doc["views"] if v["role"] == "surface")
    (case_dir / surface["path"]).write_bytes(b"not a surface dental-ct wrote")
    again = manifest.refresh(case_dir)
    listed = next(v for v in again["views"] if v["path"] == surface["path"])
    assert (listed["accepted"], listed["problem"]) == (False, "header")
    assert call(server, "GET", vurl(listed), CLIN)[0] == 404


def test_the_bytes_served_are_the_bytes_whose_hash_was_checked(running, monkeypatch):
    """A file changed between its check and its sending is never served: the server reads it once (the review of
    01.12: it read a view twice)."""
    server, case_dir = running
    doc = case.load(case_dir / "case.json")
    surface = next(v for v in doc["views"] if v["role"] == "surface")
    report = next(v for v in doc["views"] if v["role"] == "report")
    real = pathlib.Path.read_bytes
    reads: dict = {}

    def read_bytes(self):
        if self.name in (pathlib.Path(surface["path"]).name, pathlib.Path(report["path"]).name):
            reads[self.name] = reads.get(self.name, 0) + 1
            if reads[self.name] > 1:
                return b"changed after the check"
        return real(self)
    monkeypatch.setattr(pathlib.Path, "read_bytes", read_bytes)
    status, _, body = call(server, "GET", vurl(surface), CLIN)
    assert status == 200 and hashlib.sha256(body).hexdigest() == surface["sha256"]
    url = js(call(server, "POST", vurl(report, ticket=True), CLIN, body={}))["url"]
    reads.clear()
    status, _, body = call(server, "GET", url)
    assert status == 200 and hashlib.sha256(body).hexdigest() == report["sha256"]


def test_a_ticket_ends_after_its_time(running, monkeypatch):
    server, case_dir = running
    report = next(v for v in case.load(case_dir / "case.json")["views"] if v["role"] == "report")
    url = js(call(server, "POST", vurl(report, ticket=True), CLIN, body={}))["url"]
    later = time.monotonic() + serve.TICKET_SECONDS + 1
    monkeypatch.setattr(serve.time, "monotonic", lambda: later)
    assert call(server, "GET", url)[0] == 404


def test_a_view_named_by_a_case_shown_before_is_refused_as_the_case_changed(running):
    """A view id names another file once the case is made again: the page asks by the sha256 its case named, and a
    ticket is bound to it (the review of 01.12, finding 7)."""
    server, case_dir = running
    doc = case.load(case_dir / "case.json")
    surface = next(v for v in doc["views"] if v["role"] == "surface")
    report = next(v for v in doc["views"] if v["role"] == "report")
    other = {**surface, "sha256": "0" * 64}
    assert js(call(server, "GET", vurl(other), CLIN)) == {"error": "case_changed"}
    # an id the case does not name, or another view's file under an id: the page's case is not the server's (the
    # re-check of 01.12: answered as a changed case, so that the page shows the case again)
    assert js(call(server, "GET", f"/api/views/v{len(doc['views']) + 1}/{surface['sha256']}", CLIN)) == \
        {"error": "case_changed"}
    assert js(call(server, "GET", vurl({**report, "sha256": surface["sha256"]}), CLIN)) == {"error": "case_changed"}
    assert js(call(server, "POST", vurl(surface, ticket=True), CLIN, body={})) == {"error": "view_not_found"}
    assert js(call(server, "POST", vurl({**report, "sha256": "0" * 64}, ticket=True), CLIN, body={})) == \
        {"error": "case_changed"}
    # a ticket given, then the report made anew (another file under the same view id): the ticket opens nothing
    url = js(call(server, "POST", vurl(report, ticket=True), CLIN, body={}))["url"]
    path = case_dir / report["path"]
    path.write_bytes(path.read_bytes() + b"\n<p>made again</p>\n")
    again = manifest.refresh(case_dir)
    anew = next(v for v in again["views"] if v["path"] == report["path"])
    assert anew["accepted"] and anew["view_id"] == report["view_id"] and anew["sha256"] != report["sha256"]
    assert js(call(server, "GET", url)) == {"error": "case_changed"}
    assert call(server, "GET", vurl(anew), CLIN)[0] == 404                 # a report never without a ticket
    url = js(call(server, "POST", vurl(anew, ticket=True), CLIN, body={}))["url"]
    assert call(server, "GET", url)[0] == 200


def test_head_is_answered_on_the_page_only(running):
    """A HEAD would count as the evidence shown or use a ticket without anything shown: refused on the API and the
    tickets (the review of 01.12, finding 8)."""
    server, case_dir = running
    status, headers, body = call(server, "HEAD", "/")
    assert status == 200 and body == b"" and int(headers["Content-Length"]) > 0
    for path in ("/api/case", "/api/session", f"/api/evidence?kind=pair_identity&subject={quote(json.dumps(PAIR))}"):
        assert call(server, "HEAD", path, CLIN)[0] == 405, path
    report = next(v for v in case.load(case_dir / "case.json")["views"] if v["role"] == "report")
    url = js(call(server, "POST", vurl(report, ticket=True), CLIN, body={}))["url"]
    assert call(server, "HEAD", url)[0] == 405
    assert call(server, "GET", url)[0] == 200                                # the ticket was not used by the HEAD
    sha = js(call(server, "GET", "/api/session", CLIN))["case_sha256"]
    body = {"kind": "pair_identity", "subject": PAIR, "answer": "same_patient", "case_sha256": sha}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}


def test_a_request_body_has_a_stated_length_and_its_fields_their_types(running):
    """The review of 01.12, finding 9: a negative or other length, a kind that is not a string - refused, never an
    error of the server."""
    server, case_dir = running
    token = token_of(server, CLIN)
    head = (f"POST /api/decisions HTTP/1.1\r\nHost: {serve.HOST}:{server.port}\r\nAuthorization: Bearer {token}\r\n"
            "Content-Type: application/json\r\n")
    for length in ("-1", "12x", "0x10", "+5", "1e3", "٣"):     # no body sent: the server reads none of these
        assert raw_request(server, head + f"Content-Length: {length}\r\n\r\n") == (400, {"error": "bad_length"}), \
            length
    assert raw_request(server, head + f"Content-Length: {serve.MAX_BODY + 1}\r\n\r\n")[0] == 413
    sha = js(call(server, "GET", "/api/session", CLIN))["case_sha256"]
    _evidence(server, CLIN, "pair_identity", PAIR)
    for kind in (["pair_identity"], {"k": 1}, 7, None):
        body = {"kind": kind, "subject": PAIR, "answer": "same_patient", "case_sha256": sha}
        assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "unknown_subject"}, kind
    for answer in (["same_patient"], {"a": 1}, 7, None):
        body = {"kind": "pair_identity", "subject": PAIR, "answer": answer, "case_sha256": sha}
        assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "unknown_answer"}, answer
    body = {"kind": "pair_identity", "subject": PAIR, "answer": "another_patient", "note": ["x"], "case_sha256": sha}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "note_required"}
    assert not (case_dir / review.JOURNAL).exists()
    assert serve._handler(server).timeout == serve.TIMEOUT > 0              # a stalled client holds no handler


def test_what_the_parser_cannot_take_is_refused_never_an_error_of_the_server(running, monkeypatch):
    """The re-check of 01.12: JSON nested past what the parser takes, a body that never comes whole, a note with half
    an emoji - each refused with its code; nothing reaches the journal."""
    server, case_dir = running
    deep = "[" * 10000 + "]" * 10000                     # past the parser's depth, within the request line's limit
    assert js(call(server, "GET", f"/api/evidence?kind=pair_identity&subject={quote(deep)}", CLIN)) == \
        {"error": "subject"}
    sha = js(call(server, "GET", "/api/session", CLIN))["case_sha256"]
    raw = "[" * 2000 + "]" * 2000                         # as deep as MAX_BODY allows: parsed, and refused as a list
    assert len(raw) <= serve.MAX_BODY
    c = http.client.HTTPConnection(serve.HOST, server.port, timeout=60)
    c.request("POST", "/api/decisions", body=raw.encode(), headers={
        "Host": f"{serve.HOST}:{server.port}", "Authorization": f"Bearer {token_of(server, CLIN)}",
        "Content-Type": "application/json"})
    r = c.getresponse()
    assert (r.status, json.loads(r.read())) == (400, {"error": "one_decision_per_request"})
    c.close()
    # a body shorter than its stated length, the client silent: the handler waits its timeout, then refuses
    monkeypatch.setattr(server.httpd.RequestHandlerClass, "timeout", 1)
    head = (f"POST /api/decisions HTTP/1.1\r\nHost: {serve.HOST}:{server.port}\r\n"
            f"Authorization: Bearer {token_of(server, CLIN)}\r\nContent-Type: application/json\r\n"
            "Content-Length: 100\r\n\r\n{\"kind\": ")
    with socket.create_connection((serve.HOST, server.port), timeout=60) as sock:
        sock.sendall(head.encode())
        data = b""
        while chunk := sock.recv(65536):
            data += chunk
    status_line, _, rest = data.partition(b"\r\n")
    assert status_line.split()[1] == b"408" and json.loads(rest.partition(b"\r\n\r\n")[2]) == \
        {"error": "request_timeout"}
    monkeypatch.undo()
    _evidence(server, CLIN, "pair_identity", PAIR)
    body = {"kind": "pair_identity", "subject": PAIR, "answer": "another_patient", "note": "інша дуга \ud83d",
            "case_sha256": sha}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "note_not_text"}
    assert not (case_dir / review.JOURNAL).exists()


def test_an_error_of_the_server_is_answered_and_logged_never_printed(running, capfd):
    """The re-check of 01.12: a report whose file went away after its ticket was given - answered 500, in the access
    log by its route and the error's type, no trace printed (it would name the case's paths)."""
    server, case_dir = running
    report = next(v for v in case.load(case_dir / "case.json")["views"] if v["role"] == "report")
    url = js(call(server, "POST", vurl(report, ticket=True), CLIN, body={}))["url"]
    (case_dir / report["path"]).unlink()
    assert (call(server, "GET", url)[0], js(call(server, "GET", "/api/session", CLIN))["actor"]["id"]) == \
        (500, CLIN.id)
    entries = [json.loads(x) for x in (case_dir / access_log.LOG).read_text(encoding="utf-8").splitlines()]
    assert ("GET /views/<ticket>", "FileNotFoundError", "error") in {(e["action"], e["object"], e["outcome"])
                                                                     for e in entries}
    try:
        raise RuntimeError("outside a handler")
    except RuntimeError:
        server.httpd.handle_error(None, None)          # what escapes a handler: logged by its type only
    last = json.loads((case_dir / access_log.LOG).read_text(encoding="utf-8").splitlines()[-1])
    assert (last["action"], last["object"], last["outcome"]) == ("<connection>", "RuntimeError", "error")
    out, err = capfd.readouterr()
    assert "Traceback" not in err and str(case_dir) not in err and str(case_dir) not in out


def test_the_journal_cut_back_is_reported_and_takes_no_decision(running):
    """Д-77 and the re-check of 01.12: the journal cut back to before a stored version, the case put back - the logs
    say so, and the server takes no decision on it."""
    server, case_dir = running
    doc0 = case.load(case_dir / "case.json")
    review.decide(case_dir, doc0, CLIN, "pair_identity", PAIR, "same_patient")
    doc1 = manifest.refresh(case_dir)
    review.decide(case_dir, doc1, CLIN, "pair_side", UPPER, "side_agrees")
    doc2 = manifest.refresh(case_dir)
    review.decide(case_dir, doc2, CLIN, "pair_side", UPPER, "revoked", "looked again")
    manifest.refresh(case_dir)                         # the versions of the second decision now under versions/
    first = (case_dir / review.JOURNAL).read_text(encoding="utf-8").splitlines()[0]
    (case_dir / review.JOURNAL).write_text(first + "\n", encoding="utf-8")
    (case_dir / review.HEAD).write_text(json.dumps({"count": 1, "hash": json.loads(first)["hash"]}), encoding="utf-8")
    (case_dir / "case.json").write_bytes(case.canonical_bytes(doc1))
    logs = js(call(server, "GET", "/api/logs", AUD))
    assert any("no longer holds" in p for p in logs["journal"])
    _evidence(server, CLIN, "pair_side", UPPER)
    body = {"kind": "pair_side", "subject": UPPER, "answer": "side_agrees", "case_sha256": case.case_sha256(doc1)}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "journal_not_intact"}
    assert len((case_dir / review.JOURNAL).read_text(encoding="utf-8").splitlines()) == 1


def test_the_evidence_of_a_decision_whose_results_left_the_case_is_shown_to_revoke_it(running, monkeypatch):
    """A subject none of whose results is in the case any more, with a decision in force: its evidence is shown, so
    that the decision can be revoked (the review of 01.12, finding 14); without a decision it is not in the case."""
    server, case_dir = running
    sha = js(call(server, "GET", "/api/session", CLIN))["case_sha256"]
    _evidence(server, CLIN, "pair_identity", PAIR)
    body = {"kind": "pair_identity", "subject": PAIR, "answer": "same_patient", "case_sha256": sha}
    assert call(server, "POST", "/api/decisions", CLIN, body=body)[0] == 200

    class Gone:                           # the server's view only: the pair's results have left the case
        def __getattr__(self, name):
            return getattr(review, name)

        @staticmethod
        def basis(doc, kind, subject):
            return []
    monkeypatch.setattr(serve, "review", Gone())
    ev = js(_evidence(server, CLIN, "pair_identity", PAIR))
    assert ev["basis"] == [] and ev["decision"]["answer"] == "same_patient"
    other = {**PAIR, "jaw": "upper" if PAIR["jaw"] == "lower" else "lower"}
    assert js(_evidence(server, CLIN, "pair_identity", other)) == {"error": "subject_not_in_case"}


def test_a_stale_case_is_not_shown(running):
    """A case made again with other parameters than the server's while it runs (or with other data files, another
    glossary): its derived parts are not trusted until it is made again - the server shows nothing of it (PLT-H04)."""
    server, case_dir = running
    assert call(server, "GET", "/api/case", CLIN)[0] == 200
    manifest.refresh(case_dir, params=P.Params.for_test(max_layer_age_days=30))
    assert js(call(server, "GET", "/api/case", CLIN)) == {"error": "case_stale"}
    assert js(call(server, "GET", "/api/scene", CLIN)) == {"error": "case_stale"}
    assert js(call(server, "GET", "/api/queue", CLIN)) == {"error": "case_stale"}
    manifest.refresh(case_dir)
    assert call(server, "GET", "/api/case", CLIN)[0] == 200


def test_an_invalid_case_is_not_shown(running):
    server, case_dir = running
    doc = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    doc["links"][0]["level"] = "geometric" if doc["links"][0]["level"] != "geometric" else "semantic"
    (case_dir / "case.json").write_text(json.dumps(doc), encoding="utf-8")
    assert js(call(server, "GET", "/api/case", CLIN)) == {"error": "case_invalid"}


# ------------------------------------------------------------------------------------------------ decisions
def _evidence(server, actor, kind, subject):
    return call(server, "GET", f"/api/evidence?kind={kind}&subject={quote(json.dumps(subject))}", actor)


def test_a_lens_entry_needs_the_lens_shown_first_and_its_evidence_is_the_lens(running):
    """Phase 5 (Д-143, Д-146): the clinician's own entry on a lens's question is taken only after the lens was shown
    to that person for that case version; its evidence is the lens, never the pairs' evidence route."""
    server, case_dir = running
    sha = js(call(server, "GET", "/api/session", CLIN))["case_sha256"]
    subject = {"lens": "orthodontics", "question": "O-8"}
    body = {"kind": "lens_entry", "subject": subject, "answer": "entry", "note": "the roots of 13 and 23",
            "case_sha256": sha}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}
    assert _evidence(server, CLIN, "lens_entry", subject)[0] == 404
    # the lenses' names, for the page's choice of a lens: nothing shown, so no evidence recorded (the review of phase 5)
    names = js(call(server, "GET", "/api/lenses?ids=1", CLIN))
    assert names["lenses"] == [{"lens": i} for i in lenses.LENS_IDS] and set(names) == {"case_version", "lenses"}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}
    js(call(server, "GET", "/api/lenses?lens=orthodontics", ASST))   # shown to another person: not to this one
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}
    # every lens computed, none chosen: shown to nobody (the review of lens 2, R5A-03)
    assert len(js(call(server, "GET", "/api/lenses", CLIN))["lenses"]) == len(lenses.LENS_IDS)
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}
    # another lens shown: not this one - the aligner lens chosen takes no entry on the orthodontic lens, and its own
    # questions take one only once it is shown
    aligner = {**body, "subject": {"lens": "aligners", "question": "A-2"}}
    shown = js(call(server, "GET", "/api/lenses?lens=aligners", CLIN))
    assert [v["lens"] for v in shown["lenses"]] == ["aligners"] and shown["case_version"] == names["case_version"]
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}
    for bad in ("/api/lenses?lens=no_such_lens", "/api/lenses?lens=aligners&lens=orthodontics"):
        assert call(server, "GET", bad, CLIN)[0] == 400, bad
    # an empty choice is no choice: every lens, shown to nobody
    assert len(js(call(server, "GET", "/api/lenses?lens=", CLIN))["lenses"]) == len(lenses.LENS_IDS)
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}
    js(call(server, "GET", "/api/lenses?lens=orthodontics", CLIN))
    assert call(server, "POST", "/api/decisions", ASST, body=body)[0] == 403
    out = js(call(server, "POST", "/api/decisions", CLIN, body=body))
    after = case.load(case_dir / "case.json")
    assert out["case_sha256"] == case.case_sha256(after)
    items = lenses.view(after, "orthodontics")["problems"]["items"]
    assert [(x["question"], x["note"], x["state"]) for x in items] == [("O-8", "the roots of 13 and 23", "applied")]
    # the aligner lens shown before this version of the case: its entry is asked for again on this version
    aligner["case_sha256"] = out["case_sha256"]
    assert js(call(server, "POST", "/api/decisions", CLIN, body=aligner)) == {"error": "evidence_not_shown"}
    # a question no result rests on is offered no entry and takes none
    js(call(server, "GET", "/api/lenses?lens=orthodontics", CLIN))
    o1 = {**body, "subject": {"lens": "orthodontics", "question": "O-1"}, "case_sha256": out["case_sha256"]}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=o1)) == {"error": "evidence_not_shown"}
    # the aligner lens shown on this version: its entry is taken, the orthodontic one stays
    js(call(server, "GET", "/api/lenses?lens=aligners", CLIN))
    out = js(call(server, "POST", "/api/decisions", CLIN, body=aligner))
    after = case.load(case_dir / "case.json")
    assert out.get("case_sha256") == case.case_sha256(after), out
    assert [(x["question"], x["state"]) for x in lenses.view(after, "aligners")["problems"]["items"]] == [("A-2", "applied")]
    assert [x["question"] for x in lenses.view(after, "orthodontics")["problems"]["items"]] == ["O-8"]


def test_a_lens_entry_whose_results_left_stays_revocable_and_takes_no_new_entry(running):
    """The results a lens entry rests on may leave (a result the clinician sets aside): the entry goes stale and stays
    in the draft list until revoked - revocable after the lens was shown, as a pair decision is; a new entry there is
    refused, no result resting on it."""
    server, case_dir = running
    sha = js(call(server, "GET", "/api/session", CLIN))["case_sha256"]
    subject = {"lens": "orthodontics", "question": "O-8"}
    js(call(server, "GET", "/api/lenses?lens=orthodontics", CLIN))
    out = js(call(server, "POST", "/api/decisions", CLIN, body={"kind": "lens_entry", "subject": subject,
                                                                  "answer": "entry", "note": "x", "case_sha256": sha}))
    ct = next(r for r in case.load(case_dir / "case.json")["module_results"]
              if r["accepted"] and r["kind"] == "cbct_analysis")
    use = {"result_sha256": ct["sha256"]}
    js(_evidence(server, CLIN, "result_use", use))
    out = js(call(server, "POST", "/api/decisions", CLIN, body={"kind": "result_use", "subject": use,
                                                                  "answer": "not_used", "note": "set aside",
                                                                  "case_sha256": out["case_sha256"]}))
    shown = js(call(server, "GET", "/api/lenses?lens=orthodontics", CLIN))["lenses"][0]
    o8 = next(x for x in shown["questions"] if x["id"] == "O-8")
    assert not o8["results"] and [(x["question"], x["state"]) for x in shown["problems"]["items"]] == [("O-8", "stale")]
    new = {"kind": "lens_entry", "subject": subject, "answer": "entry", "note": "y", "case_sha256": out["case_sha256"]}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=new)) == {"error": "subject_not_in_case"}
    out = js(call(server, "POST", "/api/decisions", CLIN, body={**new, "answer": "revoked", "note": "results left"}))
    after = case.load(case_dir / "case.json")
    assert out["case_sha256"] == case.case_sha256(after)
    assert lenses.view(after, "orthodontics")["problems"]["items"] == []


def test_a_decision_needs_the_evidence_first_and_is_one_per_request(running):
    server, case_dir = running
    sha = js(call(server, "GET", "/api/session", CLIN))["case_sha256"]
    body = {"kind": "pair_identity", "subject": PAIR, "answer": "same_patient", "case_sha256": sha}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}
    assert call(server, "POST", "/api/decisions", CLIN, body=[body, body])[0] == 400
    ev = js(_evidence(server, CLIN, "pair_identity", PAIR))
    assert ev["registrations"] and ev["reports"] and ev["basis"] == review.basis(
        case.load(case_dir / "case.json"), "pair_identity", PAIR)
    # the evidence was served to the clinician: not to the assistant, who may not decide anyway
    assert call(server, "POST", "/api/decisions", ASST, body=body)[0] == 403
    status, _, raw = call(server, "POST", "/api/decisions", CLIN, body=body)
    assert status == 200
    out = json.loads(raw)
    after = case.load(case_dir / "case.json")
    assert out == {"decision_id": "d1", "case_sha256": case.case_sha256(after)}
    assert after["review"]["decisions"][0]["state"] == "applied" and len(review.read(case_dir)) == 1
    # the version the clinician saw is gone: a second decision on it is refused, and the evidence must be seen again
    assert js(call(server, "POST", "/api/decisions", CLIN, body={**body, "answer": "revoked", "note": "x"})) == \
        {"error": "case_changed"}
    body2 = {**body, "answer": "revoked", "note": "decided too early", "case_sha256": out["case_sha256"]}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body2)) == {"error": "evidence_not_shown"}
    _evidence(server, CLIN, "pair_identity", PAIR)
    assert call(server, "POST", "/api/decisions", CLIN, body=body2)[0] == 200


def test_the_evidence_of_a_pair_whose_numbers_are_withheld_shows_counts_never_numbers(running, monkeypatch):
    """Д-32: a registration whose tooth numbers nobody may use shows its teeth as counts per state in the evidence."""
    from dentalcase import registration

    server, case_dir = running

    class Withheld:                       # the server's view of the registration only: the case itself stays valid
        def __getattr__(self, name):
            return getattr(registration, name)

        @staticmethod
        def numbers_withheld(doc, r):
            return ["clinical_input.age_at_study.x=null"]
    monkeypatch.setattr(serve, "registration", Withheld())
    ev = js(call(server, "GET", "/api/evidence?kind=pair_identity&subject=" + quote(json.dumps(PAIR)), CLIN))
    assert ev["registrations"]
    for g in ev["registrations"]:
        assert g["teeth"] == [] and sum(g["teeth_counts"].values()) > 0 and g["numbers_withheld"]
        assert g["module_values"] and not [k for k, v in g["module_values"].items() if serve._holds_a_number(v)
                                            and isinstance(v, list)]
        assert "common_teeth" not in g["module_values"] and "crown_fit_median_mm" in g["module_values"]
    monkeypatch.undo()
    ev = js(call(server, "GET", "/api/evidence?kind=pair_identity&subject=" + quote(json.dumps(PAIR)), CLIN))
    assert all(g["teeth"] and "teeth_counts" not in g and g["numbers_withheld"] == [] for g in ev["registrations"])


def test_a_decision_the_layer_refuses_writes_nothing(running):
    server, case_dir = running
    sha = js(call(server, "GET", "/api/session", CLIN))["case_sha256"]
    _evidence(server, CLIN, "pair_identity", PAIR)
    body = {"kind": "pair_identity", "subject": PAIR, "answer": "another_patient", "note": "born 2026-11-30",
            "case_sha256": sha}
    assert js(call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "note_identifier_suspect"}
    assert js(call(server, "POST", "/api/decisions", CLIN, body={**body, "extra": 1})) == {"error": "unknown_field"}
    assert call(server, "POST", "/api/decisions", CLIN, body=body,
                headers={"Content-Type": "text/plain"})[0] == 415
    assert not (case_dir / review.JOURNAL).exists()


# ------------------------------------------------------------------------------------------------ the access log
def test_every_api_request_is_in_the_hash_chained_access_log_without_a_time_or_a_secret(running):
    server, case_dir = running
    call(server, "GET", "/api/case")                     # no token
    call(server, "GET", "/api/case", CLIN)
    call(server, "GET", "/api/case", PAT)
    log = access_log.AccessLog(case_dir)
    assert log.problems() == []
    entries = [json.loads(x) for x in (case_dir / access_log.LOG).read_text(encoding="utf-8").splitlines()]
    assert [(e["actor"]["role"] if e["actor"] else None, e["action"], e["outcome"]) for e in entries[-3:]] == [
        (None, "GET /api/case", "denied"), ("clinician", "GET /api/case", "allowed"),
        ("patient", "GET /api/case", "denied")]
    text = (case_dir / access_log.LOG).read_text(encoding="utf-8")
    assert not any(token in text for token in server.tokens)
    assert not any(k in e for e in entries for k in ("ts", "time", "at", "date"))
    lines = text.splitlines()
    good = list(lines)
    lines[0] = lines[0].replace('"denied"', '"allowed"') if '"denied"' in lines[0] else lines[0].replace(
        '"allowed"', '"denied"')
    (case_dir / access_log.LOG).write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert any("altered" in p for p in log.problems())
    assert cli.main(["verify-logs", str(case_dir)]) == 1
    # an entry chained to another one, its own hash made again: only the chain shows it
    second = json.loads(good[1])
    second["prev"] = "f" * 64
    second["hash"] = access_log._hash(second)
    (case_dir / access_log.LOG).write_text("\n".join([good[0], json.dumps(second)] + good[2:]) + "\n", encoding="utf-8")
    found = log.problems()
    assert "entry 2: chain broken" in found and not any("altered" in p for p in found)
    # the last entry cut off: the head shows it
    (case_dir / access_log.LOG).write_text("\n".join(good[:-1]) + "\n", encoding="utf-8")
    assert log.problems() and all("head" in p for p in log.problems())


def test_the_access_log_names_each_request_by_its_route_never_by_its_path(running):
    """A path may hold anything (the review of 01.12, finding 10): the log keeps the route; the page's files, a path
    not found, a method not allowed and a request the standard library refuses are logged too."""
    server, case_dir = running
    doc = case.load(case_dir / "case.json")
    surface = next(v for v in doc["views"] if v["role"] == "surface")
    before = len((case_dir / access_log.LOG).read_text(encoding="utf-8").splitlines()) if \
        (case_dir / access_log.LOG).exists() else 0
    call(server, "GET", vurl(surface), CLIN)
    call(server, "GET", "/api/2091-03-04-pt-somebody", CLIN)
    call(server, "GET", "/views/2091-03-04")
    call(server, "GET", "/")
    call(server, "GET", "/2091-03-04/somebody.html")
    call(server, "DELETE", "/api/case-2091-03-04", CLIN)
    call(server, "HEAD", "/api/case", CLIN)
    raw_request(server, "BREW /pot-2091-03-04 HTTP/1.1\r\nHost: x\r\n\r\n")
    call(server, "HEAD", "/", host="evil.example:1")
    lines = (case_dir / access_log.LOG).read_text(encoding="utf-8").splitlines()[before:]
    entries = [json.loads(x) for x in lines]
    assert [(e["action"], e["outcome"]) for e in entries] == [
        ("GET /api/views/<view>/<sha256>", "allowed"), ("GET /api/<other>", "not_found"),
        ("GET /views/<ticket>", "denied"), ("GET /", "allowed"), ("GET <other>", "not_found"),
        ("DELETE /api/<other>", "refused"), ("HEAD /api/<other>", "refused"), ("OTHER <other>", "refused"),
        ("HEAD <other>", "refused")]
    text = "\n".join(lines)
    assert "2091" not in text and "somebody" not in text and surface["sha256"] not in text
    assert access_log.AccessLog(case_dir).problems() == []


def test_verify_logs_passes_an_intact_case(running, capsys):
    server, case_dir = running
    call(server, "GET", "/api/case", CLIN)
    assert cli.main(["verify-logs", str(case_dir)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["journal"] == {"problems": [], "head": None} and out["access"] == {"problems": []}


def test_an_actor_is_role_and_pseudonymous_id():
    assert serve.parse_actor("clinician:dr-a") == roles.Actor("clinician", "dr-a")
    for bad in ("clinician", "doctor:dr-a", "clinician:Dr A", "clinician:12345678"):
        with pytest.raises(ValueError):
            serve.parse_actor(bad)


def test_the_command_line_prints_no_case_data(fused, tmp_path, monkeypatch, capsys):
    """`dentalcase serve` prints the address, each actor's link and how to stop: no path, no folder name, nothing of
    the case (test_privacy: the command line is the package's only printer)."""
    case_dir = tmp_path / "SECRETNAME-case"
    shutil.copytree(fused[0], case_dir, symlinks=True)
    monkeypatch.setattr(serve.CaseServer, "serve_forever", lambda self: None)
    assert cli.main(["serve", str(case_dir), "--viewer", str(tmp_path), "--actor", "clinician:dr-a"]) == 0
    out = capsys.readouterr().out
    assert "SECRETNAME" not in out and str(tmp_path) not in out and "SYNTHPT1" not in out
    assert "clinician:dr-a  http://127.0.0.1:" in out and "#token=" in out
