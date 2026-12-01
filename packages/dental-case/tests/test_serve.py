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
import threading
import time
from urllib.parse import quote

import pytest

from dentalcase import access_log, case, cli, confirmations, manifest, review, roles, serve

from phantom_cases import CT, STUDY

CLIN = roles.Actor("clinician", "clin-01")
ASST = roles.Actor("assistant", "asst-01")
AUD = roles.Actor("auditor", "aud-01")
PAT = roles.Actor("patient", "pat-01")
ADMIN = roles.Actor("admin", "adm-01")
PAIR = {"scan_study": STUDY["right"], "jaw": "lower", "cbct_study": CT}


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
])
def test_each_role_has_its_rights_and_no_more(running, actor, path, status):
    server, _ = running
    assert call(server, "GET", path, actor)[0] == status


def test_a_token_is_needed_and_only_the_servers_own(running):
    server, _ = running
    assert call(server, "GET", "/api/case", headers={"Authorization": "Bearer not-a-token"})[0] == 401
    assert call(server, "GET", "/api/case", headers={"Authorization": f"Basic {token_of(server, CLIN)}"})[0] == 401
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


def test_a_surface_is_given_by_its_view_id_and_a_report_only_through_a_one_time_ticket(running):
    server, case_dir = running
    doc = case.load(case_dir / "case.json")
    surface = next(v for v in doc["views"] if v["role"] == "surface")
    report = next(v for v in doc["views"] if v["role"] == "report")
    status, headers, body = call(server, "GET", f"/api/views/{surface['view_id']}", CLIN)
    assert status == 200 and body == (case_dir / surface["path"]).read_bytes()
    assert call(server, "GET", f"/api/views/{report['view_id']}", CLIN)[0] == 404
    assert call(server, "GET", "/api/views/v9999", CLIN)[0] == 404
    url = js(call(server, "POST", f"/api/views/{report['view_id']}/ticket", CLIN, body={}))["url"]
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
    assert call(server, "GET", f"/api/views/{surface['view_id']}", CLIN)[0] == 409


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
    status, _, body = call(server, "GET", f"/api/views/{surface['view_id']}", CLIN)
    assert status == 200 and hashlib.sha256(body).hexdigest() == surface["sha256"]
    url = js(call(server, "POST", f"/api/views/{report['view_id']}/ticket", CLIN, body={}))["url"]
    reads.clear()
    status, _, body = call(server, "GET", url)
    assert status == 200 and hashlib.sha256(body).hexdigest() == report["sha256"]


def test_a_ticket_ends_after_its_time(running, monkeypatch):
    server, case_dir = running
    report = next(v for v in case.load(case_dir / "case.json")["views"] if v["role"] == "report")
    url = js(call(server, "POST", f"/api/views/{report['view_id']}/ticket", CLIN, body={}))["url"]
    later = time.monotonic() + serve.TICKET_SECONDS + 1
    monkeypatch.setattr(serve.time, "monotonic", lambda: later)
    assert call(server, "GET", url)[0] == 404


def test_an_invalid_case_is_not_shown(running):
    server, case_dir = running
    doc = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    doc["links"][0]["level"] = "geometric" if doc["links"][0]["level"] != "geometric" else "semantic"
    (case_dir / "case.json").write_text(json.dumps(doc), encoding="utf-8")
    assert js(call(server, "GET", "/api/case", CLIN)) == {"error": "case_invalid"}


# ------------------------------------------------------------------------------------------------ decisions
def _evidence(server, actor, kind, subject):
    return call(server, "GET", f"/api/evidence?kind={kind}&subject={quote(json.dumps(subject))}", actor)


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
    lines[0] = lines[0].replace('"denied"', '"allowed"') if '"denied"' in lines[0] else lines[0].replace(
        '"allowed"', '"denied"')
    (case_dir / access_log.LOG).write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert any("altered" in p for p in log.problems())
    assert cli.main(["verify-logs", str(case_dir)]) == 1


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
