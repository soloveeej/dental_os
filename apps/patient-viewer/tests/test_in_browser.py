"""The viewer in a headless browser (PLT-VIEW-01…03, PLT-REV-01, PLT-REV-02; gate 3): on the demo case the modules
made (`packages/dental-case/scripts/make_demo_case.py`) served by `dentalcase serve`, the page draws the surfaces the
server's scene lists and nothing else, every request goes to the server, the caveats of the drawn CBCT are on the
screen in the module's own words, the patient's right structures stand on the screen's left, the page speaks both
languages, the evidence comes before the answers, a decision reaches the journal - and one refused because another
clinician changed the case first is given again after the page shows the case anew -, the module's report opens
without a script; a surface the platform did not take is named on the screen and never drawn; on a case without 3D data
the page shows the schema. Phase 4 (brief 5.3, 8; decisions Д-99, Д-102): a face scan with an approximate link is drawn
only when the clinician turns its layer on - with «наближено — не для вимірів» and «масштаб не перевірено» on the
screen and the section off -, any face scan can be looked at alone, in its own frame, where no side is marked; a
surface the page cannot read leaves its layer off; a role that is shown no face is offered none. After the review of
phase 4 (decisions Д-113, Д-120, Д-121): a scale a clinician declared and the teeth do not confirm, and one the teeth
contradict, are said as such on the screen; a registration that did not hold is worded as that, never as a layer's
level; what a fit was made with is shown.

Skipped where no Python with Playwright or no Chrome is found (`VIEWER_BROWSER_PYTHON`, `VIEWER_CHROME`); the made
scans of `DENTAL_CASE_PHASE2_CACHE` are reused when present (the demo case is made anew each time)."""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from dentalcase import (capabilities, case, confirmations, declare, intake, manifest, orchestrate, params as P, review,
                        roles, scene, serve, synthetic, views, vocab)

APP = Path(__file__).resolve().parents[1]
REPO = APP.parents[1]
CHECK = Path(__file__).resolve().parent / "browser_check.py"


def _browser_python() -> str | None:
    for py in [os.environ.get("VIEWER_BROWSER_PYTHON"), shutil.which("python3"), "/usr/bin/python3"]:
        if py and subprocess.run([py, "-c", "import playwright.sync_api"], capture_output=True).returncode == 0:
            return py
    return None


PY = _browser_python()
CHROME = os.environ.get("VIEWER_CHROME") or ("/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists()
                                              else None)
pytestmark = pytest.mark.skipif(PY is None, reason="no Python with Playwright (VIEWER_BROWSER_PYTHON)")


def _word(term: str, lang: str = "uk") -> str:
    return next(t[lang] for t in capabilities.glossary()["terms"] if t["id"] == term)


def _flat(text: str) -> str:
    return " ".join(text.split())


def _js(v) -> str:
    """A number as the page writes it (JavaScript's String: 13.0 is «13»)."""
    return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


def _all_words_shown(doc: dict, caveats: str) -> list[str]:
    """The lines of every accepted result's own words (Д-48, Д-63) that are not on the screen: none may be."""
    shown = _flat(caveats)
    return [line for r in doc["module_results"] if r["accepted"] for n in r["module_notices"]
            for line in (n["uk"] or n["en"]) if _flat(line) not in shown]


def _check(url: str, out: Path, *flags: str) -> dict:
    args = [PY, str(CHECK), url, str(out), *flags] + (["--chrome", CHROME] if CHROME else [])
    r = subprocess.run(args, capture_output=True, text=True, timeout=900)
    if r.returncode != 0 and "Executable doesn't exist" in r.stderr + r.stdout:
        pytest.skip("no Chrome for Playwright (VIEWER_CHROME)")
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


class Served:
    def __init__(self, case_dir: Path, *actors: roles.Actor, params=None):
        self.server = serve.CaseServer(case_dir, APP / "web", list(actors), params=params)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.urls = [u for _, u in self.server.urls()]
        self.url = self.urls[0]

    def close(self):
        self.server.shutdown()


@pytest.fixture(scope="module")
def demo(tmp_path_factory) -> Path:
    """The demo case, shared by the tests of this file - they write decisions into it. Beside it, `pristine`: the case
    as it was made, for a test whose own decisions need a case no other test answered (`_pristine`)."""
    out = tmp_path_factory.mktemp("demo")
    made = os.environ.get("DENTAL_CASE_DEMO_CASE")
    if made:
        # a demo case this tree's own code made beforehand (scripts/breakages_phase5.py makes one per run, for the
        # breakages of the page alone): a copy of it, never the folder itself - the tests write decisions into it
        shutil.copytree(made, out / "case", symlinks=True)
    else:
        cache = os.environ.get("DENTAL_CASE_PHASE2_CACHE")
        args = [sys.executable, str(REPO / "packages" / "dental-case" / "scripts" / "make_demo_case.py"), str(out)]
        if cache and (Path(cache) / "scans" / "made.json").is_file():
            args += ["--scans", str(Path(cache) / "scans")]
        subprocess.run(args, check=True, capture_output=True, timeout=3000)
    shutil.copytree(out / "case", out / "pristine", symlinks=True)
    return out / "case"


def _pristine(demo: Path, to: Path) -> Path:
    """A copy of the demo case as it was made - no decision of another test in it (the first test answers the first
    pair of the queue, whichever it is)."""
    shutil.copytree(demo.parent / "pristine", to, symlinks=True)
    return to


def _surfaces_asked(report: dict) -> set:
    """The (view id, sha256) of every surface the page asked for."""
    return {tuple(u.split("/api/views/", 1)[1].split("/")[:2]) for u in report["requests"]
            if "/api/views/" in u and not u.endswith("/ticket")}


def test_the_viewer_draws_the_scene_shows_the_caveats_and_takes_one_decision(demo, tmp_path):
    clinician, other = roles.Actor("clinician", "dr-demo"), roles.Actor("clinician", "dr-other")
    served = Served(demo, clinician, other)
    try:
        doc = case.load(demo / "case.json")
        sc = scene.scene(doc, None, served.server.params)
        report = _check(served.url, tmp_path / "shots", "--decide", "--other", served.urls[1])
    finally:
        served.close()
    port = served.server.port
    # every request to the server it came from, and the token gone from the address bar
    assert {u.split("/")[2] for u in report["requests"]} == {f"127.0.0.1:{port}"}
    assert "#token=" not in report["address_after_start"] and report["errors"] == []
    assert report["failed"] == [[409, "POST", "/api/decisions"]]            # the answer another decision overtook
    # the surfaces the scene lists - the patient frame's CBCT only - and nothing else
    assert sc["state"] == "patient_frame"
    assert report["drawn"] == sum(len(layer["surfaces"]) for layer in sc["layers"]) > 0
    # each by its view id and the sha256 the case names for it (a page shown before the case changed gets no other file)
    assert _surfaces_asked(report) == {(s["view_id"], s["sha256"]) for layer in sc["layers"] for s in layer["surfaces"]}
    # the caveats of the drawn CBCT in the module's words; the marks; every study not drawn listed
    assert "Не оцінено" in report["caveats"] and "Вимкнені перевірки" in report["caveats"]
    # and every other module's own words: the MRI's notice of what lies outside its analysis
    mri = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "tmj_findings")
    outside = next(n for n in mri["module_notices"] if n["source"] == "result:out_of_scope_notice")
    assert outside["uk"][0] in report["caveats"]
    assert _word("not_validated_notice") in report["caveats"]
    # every module's words about its result on the screen (Д-63): dental-ct's research use, dental-ceph's disclaimer
    # and messages, the MRI's intended use, a scan's quality flags; and how each module checked its input (Д-64)
    kinds = {r["kind"] for r in doc["module_results"] if r["accepted"]}
    assert {"cbct_analysis", "ceph_analysis", "tmj_findings", "scan_segmentation"} <= kinds
    assert _all_words_shown(doc, report["caveats"]) == []
    assert "Research use only" in report["caveats"]
    for how in ("quality_not_checked", "quality_headers_only", "quality_own_rules"):
        assert _word(how) in report["caveats"], how
    assert _word("mark_canal_on_slices_only") in report["marks"]
    for n in sc["not_drawn"]:
        assert n["study_key"] in report["not_drawn"]
    assert report["side_labels"] == [_word("viewer_side_right"), _word("viewer_side_left")]
    right_x, left_x = report["side_label_x"]
    assert right_x < left_x                     # seen from the front: the patient's right on the screen's left
    # and so the structures dental-ct names right and left (a sinus, the teeth of quadrants 1, 4 and 2, 3), not only
    # the labels: the surfaces are drawn as dental-ct wrote them, never mirrored (brief 5.4)
    assert report["sides"]["right"] is not None and report["sides"]["left"] is not None
    assert report["sides"]["right"] < report["sides"]["left"]
    assert _word("viewer_banner") in report["banner"]
    # the page in English and back
    assert report["lang_en"] == "en" and _word("viewer_banner", "en") in report["banner_en"]
    assert report["side_labels_en"] == [_word("viewer_side_right", "en"), _word("viewer_side_left", "en")]
    assert report["banner_back"] == report["banner"]
    # the case shown again by its button: the token kept, the same scene drawn
    assert report["reloads_by_button"] == 1 and report["drawn_after_reload"] == report["drawn"]
    # every result's mode as its file says it (Д-80): dental-ct's research mode, dental-ceph's none
    assert _word("research_mode") in report["caveats"] and _word("mode_not_given") in report["caveats"]
    # the evidence first, then the platform's outcome, then the answers; one decision in the journal
    heads = report["evidence_heads"]
    assert heads[:2] == [_word("viewer_evidence"), _word("viewer_platform_outcome")]
    a, b, c = report["evidence_order"]
    assert 0 <= a < b < c
    # the modules' evidence apart from the platform's outcome (the re-check of 01.12): dental-ct's own values under
    # «Докази», each check with its state under «Висновок платформи»
    evidence, outcome = report["evidence_parts"]
    assert "crown_fit_median_mm=" in evidence and _word("check_state_passed") not in evidence
    assert _word("check_state_passed") in outcome and _word("check_common_teeth") in outcome
    # another clinician decided first: the page's answer was refused, the page showed the case again and said why,
    # and the answer given again was recorded
    assert report["other_decision"]["evidence"] == 200 and report["other_decision"]["status"] == 200
    assert report["other_decision"]["item"] != report["decision_item"]
    assert report["reloads_after_refusal"] == 1 and "stop" in report["refused_class"]
    assert _word("viewer_refused") in report["refused_message"]
    assert _word("error_case_changed") in report["refused_message"]
    assert _word("viewer_case_reloaded") in report["refused_message"]
    assert report["reloads_after_decision"] == 2
    assert report["decision_message"].startswith(_word("viewer_recorded"))
    entries = review.read(demo)
    assert [e["actor"]["id"] for e in entries] == ["dr-other", "dr-demo"]
    assert report["decision_item"].startswith("platform:pair_identity:")
    assert report["decision_item"].split(":")[2:5] == [entries[1]["subject"][k] for k in ("scan_study", "jaw",
                                                                                          "cbct_study")]
    assert _word("answer_" + entries[1]["answer"]) in report["decisions_pane"]
    # the module's report opens as it is, without a script
    assert report["report_h1"].startswith("Аналіз КПКТ") and report["report_scripts"] == 0


def test_a_surface_the_platform_did_not_take_is_named_and_never_drawn(demo, tmp_path):
    """A surface file cut short (Д-58): the builder does not take it; the page lists it with its problem under the
    CBCT's caveats, draws every other surface, and never asks for it."""
    case_dir = tmp_path / "case"
    shutil.copytree(demo, case_dir)
    doc = case.load(case_dir / "case.json")
    cut = next(v for v in doc["views"] if v["accepted"] and v["role"] == "surface"
               and v["structure"].startswith("tooth_"))
    raw = (case_dir / cut["path"]).read_bytes()
    (case_dir / cut["path"]).write_bytes(raw[:-1])
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))       # the server makes the case again first
    try:
        doc = case.load(case_dir / "case.json")
        sc = scene.scene(doc, None, served.server.params)
        report = _check(served.url, tmp_path / "shots")
    finally:
        served.close()
    gone = next(v for v in doc["views"] if v["path"] == cut["path"])
    assert gone["accepted"] is False and gone["problem"] == "size"
    listed = {(s["view_id"], s["sha256"]) for layer in sc["layers"] for s in layer["surfaces"]}
    assert (gone["view_id"], gone["sha256"]) not in listed and len(listed) > 0
    assert report["drawn"] == len(listed) and _surfaces_asked(report) == listed
    assert all(gone["view_id"] not in u.split("/") for u in report["requests"])
    # named by the glossary's word, never by its tooth's number (a number may be withheld: Д-61, Д-75)
    assert _word("view_problem_size") in report["caveats"] and _word("structure_tooth_no_number") in report["caveats"]
    assert cut["structure"] not in report["caveats"]
    assert report["errors"] == [] and report["failed"] == []


def _scene_asked(report: dict) -> int:
    return sum(1 for u in report["requests"] if urlsplit(u).path == "/api/scene")


def test_a_surface_changed_on_disk_leaves_no_partial_scene(demo, tmp_path):
    """A surface file changed after the case was made: the server refuses it (`view_changed`); the page draws none of
    the scene - a surface missing would read as a structure absent - shows the schema and says why, and does not ask
    again (showing the case again would be refused the same way)."""
    case_dir = tmp_path / "case"
    shutil.copytree(demo, case_dir)
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))      # the case is made, then the file changes
    try:
        doc = case.load(case_dir / "case.json")
        cut = next(v for v in doc["views"] if v["accepted"] and v["role"] == "surface")
        (case_dir / cut["path"]).write_bytes((case_dir / cut["path"]).read_bytes()[:-50])
        report = _check(served.url, tmp_path / "shots", "--failed")
    finally:
        served.close()
    assert report["drawn"] == 0 and report["canvas_hidden"] is True
    assert report["schema_caption"] == _word("viewer_schema") and _word("viewer_schema") in report["layers"]
    assert _word("viewer_scene_failed") in report["status"] and _word("error_view_changed") in report["status"]
    assert report["reloads"] == 0 and _scene_asked(report) == 1
    assert [f for f in report["failed"] if f != [409, "GET", f"/api/views/{cut['view_id']}/{cut['sha256']}"]] == []
    assert report["errors"] == []


def test_a_surface_the_server_keeps_refusing_as_changed_is_shown_again_once_never_in_a_loop(demo, tmp_path,
                                                                                            monkeypatch):
    """A refusal that means the case changed (`case_changed`) shows the case again - once: when the case shown again is
    refused the same way, the page stays with the schema and the reason, and asks no more."""
    case_dir = tmp_path / "case"
    shutil.copytree(demo, case_dir)
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    doc = case.load(case_dir / "case.json")
    target = next(v for v in doc["views"] if v["accepted"] and v["role"] == "surface")
    handler = served.server.httpd.RequestHandlerClass
    real = handler._view

    def refusing(self, view_id, role, sha256, actor=None):
        if view_id == target["view_id"]:
            raise serve.Refusal(409, "case_changed")
        return real(self, view_id, role, sha256, actor)
    monkeypatch.setattr(handler, "_view", refusing)
    try:
        report = _check(served.url, tmp_path / "shots", "--failed")
    finally:
        served.close()
    assert report["drawn"] == 0 and report["canvas_hidden"] is True
    assert _word("viewer_scene_failed") in report["status"] and _word("error_case_changed") in report["status"]
    assert report["reloads"] == 1 and _scene_asked(report) == 2
    assert _word("viewer_case_reloaded") in report["notice"]
    assert report["errors"] == []


def test_a_late_answer_for_another_day_never_replaces_the_day_chosen(demo, tmp_path, monkeypatch):
    """The re-check of 01.12: a day chosen and at once no day; the server answers the day late - the scene shown is of
    the choice the selector shows (no date), the late answer dropped."""
    served = Served(demo, roles.Actor("clinician", "dr-demo"))
    real = scene.scene

    def late(doc, day, params, faces=True):
        if day is not None:
            time.sleep(3)
        return real(doc, day, params, faces)
    monkeypatch.setattr(serve.scene, "scene", late)
    try:
        report = _check(served.url, tmp_path / "shots", "--days")
    finally:
        served.close()
    assert report["chosen_day"] not in (None, "")
    assert f"/api/scene?day={report['chosen_day']}" in {u.split(str(served.server.port), 1)[1] for u in report["requests"]}
    assert report["day_value"] == "" and report["scene_day"] == "" and report["drawn_after"] > 0
    assert report["errors"] == [] and report["failed"] == []


def test_a_stop_gone_stale_offers_the_answers_the_layer_takes_and_says_it_still_stops(demo, tmp_path):
    """Д-69 and the re-check of 01.12: a side that disagrees, its results changed since - the queue asks to look again
    with the answers the review layer takes on it now; the decisions tab says it still stops the pair."""
    case_dir = tmp_path / "case"
    shutil.copytree(demo, case_dir)
    doc = case.load(case_dir / "case.json")
    subject = next(i["decision"]["subject"] for i in confirmations.items(doc) if i["what"] == "pair_side")
    entries = review.read(case_dir)
    entry = {"schema": review.SCHEMA, "seq": len(entries) + 1,
             "prev": entries[-1]["hash"] if entries else review.GENESIS,
             "actor": {"role": "clinician", "id": "dr-demo"}, "kind": "pair_side", "subject": subject,
             "basis": ["0" * 64], "answer": "side_disagrees", "note": "the export is mirrored",
             "case_sha256": case.case_sha256(doc)}            # bound to other bytes than the pair's results now
    entry["hash"] = review._hash(entry)
    review._append(case_dir, entry)
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))      # the case made again with it
    try:
        made = case.load(case_dir / "case.json")
        item = next(i for i in confirmations.items(made) if i["what"] == "decision_stale")
        report = _check(served.url, tmp_path / "shots", "--stale")
    finally:
        served.close()
    assert next(d for d in made["review"]["decisions"] if d["kind"] == "pair_side" and d["subject"] == subject)[
        "state"] == "stale"
    assert report["stale_item"] == item["item_id"] and report["stale_answers"] == item["answers"]
    assert "revoked" in item["answers"] and "side_disagrees" in item["answers"]
    assert _word("viewer_stale_still_stops") in report["decisions_pane"]
    assert _word("decision_state_stale") in report["decisions_pane"]
    assert report["errors"] == [] and report["failed"] == []


def test_a_mode_the_module_writes_is_shown_as_it_says_and_allows_nothing(tmp_path):
    """Brief 5.5 and its check before each gate («є тест із виходом dental-ct у режимі clinical»; Д-80): dental-ct's
    output in clinical mode is shown as its file says it, «сам нічого не дозволяє», beside «не валідовано — не для
    клінічних рішень»; a module that writes no mode says so. Its CBCT has no surface: the schema, no side marked."""
    case_dir = tmp_path / "case"
    doc = synthetic.make_case(case_dir, ("cbct", "ceph"), ct="clinical_mode")
    assert {r["module"]: r["mode"] for r in doc["module_results"] if r["accepted"]} == {"dental-ct": "clinical",
                                                                                      "dental-ceph": None}
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--schema")
    finally:
        served.close()
    for word in ("mode_clinical_in_file", "mode_not_given", "not_validated_notice"):
        assert _word(word) in report["caveats"], word
    assert report["schema_caption"] == _word("viewer_schema") and report["side_labels_hidden"] is True
    assert report["errors"] == [] and report["failed"] == []


def test_without_3d_data_the_page_shows_the_schema(tmp_path):
    case_dir = tmp_path / "case"
    synthetic.make_case(case_dir, ("photo", "tmj_mri"))
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--schema")
    finally:
        served.close()
    assert report["schema_caption"] == _word("viewer_schema")
    assert "Поза межами оцінки модуля" in report["caveats"]        # the MRI's own words, on the screen
    assert _all_words_shown(case.load(case_dir / "case.json"), report["caveats"]) == []
    assert _word("quality_headers_only") in report["caveats"] and _word("quality_own_rules") in report["caveats"]
    assert report["drawn"] == 0 and report["canvas_hidden"] is True and report["errors"] == [] and report["failed"] == []
    assert report["side_labels_hidden"] is True


# ------------------------------------------------------------------------------------------------ phase 4: the face
def _place_the_face(case_dir: Path, clinician: roles.Actor, faces: bool = True) -> dict:
    """The clinician's answers that place the retractor scan (with the shipped parameters nothing of it is verified):
    the right visit's upper jaw - one patient, the side agrees - and then (`faces`) the face's own pair with that
    scan; each through the review layer, the case made again after each (as the server does)."""
    doc = case.load(case_dir / "case.json")
    retractor = next(x["study_key"] for x in doc["studies"] if x["face_scan_state"] == "retractor")

    def wanted(i):
        if i["what"] in ("pair_identity", "pair_side"):
            return i["study_key"] == "scan-right" and i["detail"].startswith("upper")
        return faces and i["what"] in ("face_pair_identity", "face_pair_side") and i["study_key"] == retractor

    for _ in range(8):
        item = next((i for i in confirmations.items(doc) if i["decision"] and wanted(i)), None)
        if item is None:
            break
        answer = "same_patient" if item["what"].endswith("identity") else "side_agrees"
        review.decide(case_dir, doc, clinician, item["decision"]["kind"], item["decision"]["subject"], answer, None)
        doc = manifest.refresh(case_dir)
    return doc


@pytest.fixture(scope="module")
def placed(demo, tmp_path_factory) -> Path:
    """The demo case with the retractor face scan placed by the clinician's answers."""
    case_dir = tmp_path_factory.mktemp("placed") / "case"
    shutil.copytree(demo, case_dir)
    _place_the_face(case_dir, roles.Actor("clinician", "dr-demo"))
    return case_dir


def _face_view(doc: dict, key: str) -> dict:
    return next(v for v in doc["views"] if v["structure"] == views.FACE_STRUCTURE and v["study_key"] == key)


def test_an_approximate_face_layer_is_drawn_only_when_turned_on_and_a_scan_can_be_seen_alone(placed, tmp_path):
    served = Served(placed, roles.Actor("clinician", "dr-demo"))
    try:
        doc = case.load(placed / "case.json")
        sc = scene.scene(doc, None, served.server.params)
        report = _check(served.url, tmp_path / "shots", "--faces")
    finally:
        served.close()
    # with the shipped parameters and the clinician's answers: one face scan placed, approximately, its scale unverified
    [p] = sc["placed"]
    key = p["study_key"]
    assert (p["level"], p["scale"], p["face_scan_state"]) == ("approximate", "unverified", "retractor")
    cbct = {(x["view_id"], x["sha256"]) for layer in sc["layers"] for x in layer["surfaces"]}
    assert report["drawn"] == len(cbct) > 0
    # offered, and off: nothing of a face is asked for, no caption, the section as usual
    assert report["approx_boxes"] == [[key, False]]
    assert report["alone_options"] == [""] + [a["study_key"] for a in sc["alone"]] and len(sc["alone"]) == 3
    before = report["before"]
    assert before["approx"] == [] and before["caption"] == ""
    assert before["section"] == {"disabled": False, "value": "off", "note": ""}
    for word in ("level_approximate", "face_scale_unverified", "face_state_retractor",
                 "approximate_not_for_measurement"):
        assert _word(word) in report["approx_text"], word
    assert key in before["not_drawn"] and _word("scene_shown_on_request") in before["not_drawn"]
    assert report["section_chosen"]["value"] == "lr"
    # turned on: its surface asked for once, by its view id and sha256; the caption on the screen; the section off
    on = report["on"]
    face = _face_view(doc, key)
    assert [u.split("/api/views/", 1)[1] for u in on["views_asked"]] == [f"{face['view_id']}/{face['sha256']}"]
    assert on["approx"] == [key]
    [(opacity, transparent, visible)] = on["drawn_as"]              # semi-transparent, as the renderer is told
    assert 0 < opacity < 1 and transparent is True and visible is True
    assert on["caption"] == f"{_word('approximate_not_for_measurement')} · {_word('scale_unverified')}"
    assert on["section"] == {"disabled": True, "value": "off", "note": _word("viewer_section_off_approximate")}
    assert on["drawn"] == len(cbct) and on["side_labels_hidden"] is False     # the avatar stays, with its sides
    assert report["on_en"]["caption"] == (f"{_word('approximate_not_for_measurement', 'en')} · "
                                          f"{_word('scale_unverified', 'en')}")
    assert report["on_en"]["section"]["note"] == _word("viewer_section_off_approximate", "en")
    # turned off by hand: the caption goes and the section is offered again, with no plane chosen for the clinician
    assert report["off"]["approx"] == [] and report["off"]["caption"] == ""
    assert report["off"]["section"] == {"disabled": False, "value": "off", "note": ""}
    assert report["on_again"]["views_asked"] == report["off"]["views_asked"]       # the surface was asked for once
    # one face scan alone: its own frame, no side marked, no section, no approximate layer offered
    alone = report["alone"]
    lone = _face_view(doc, alone["key"])
    assert alone["key"] == sc["alone"][0]["study_key"] and alone["data_alone"] == alone["key"]
    assert [u.split("/api/views/", 1)[1] for u in alone["views_asked"]] == [f"{lone['view_id']}/{lone['sha256']}"]
    assert alone["caption"] == f"{_word('viewer_alone_caption')} · {_word('scale_unverified')}"
    assert alone["drawn"] == 1 and alone["canvas_hidden"] is False
    assert alone["sides"] is None and alone["side_labels_hidden"] is True
    assert alone["section"] == {"disabled": True, "value": "off", "note": _word("viewer_section_off_alone")}
    assert alone["approx"] == [] and alone["approx_text"].strip() == _word("page_none")
    assert _word("viewer_alone_caption") in alone["layers"]
    # back to the avatar: drawn anew, the approximate layer off again (nothing of the choice is kept)
    back = report["back"]
    assert back["drawn"] == len(cbct) and back["approx"] == [] and back["caption"] == ""
    assert back["boxes"] == [[key, False]] and back["side_labels_hidden"] is False
    assert back["section"] == {"disabled": False, "value": "off", "note": ""}
    # every request to the server it came from; nothing failed
    assert {u.split("/")[2] for u in report["requests"]} == {f"127.0.0.1:{served.server.port}"}
    assert report["errors"] == [] and report["failed"] == []


def _not_a_surface(raw: bytes, how: str) -> bytes:
    """A face surface file with one thing wrong: its size, a face that is no triangle, an index that is no vertex,
    a coordinate that is no number."""
    m = views.FACE_HEADER.match(raw[:512])
    n, start = int(m.group(1)), m.end()
    faces = start + 24 * n
    if how == "size":
        return raw[:-1]                                      # one byte short of what its header says
    if how == "triangle":
        return raw[:faces] + b"\x04" + raw[faces + 1:]
    if how == "index":
        return raw[:faces + 1] + struct.pack("<i", n) + raw[faces + 5:]
    return raw[:start] + struct.pack("<d", float("nan")) + raw[start + 8:]


@pytest.mark.parametrize("how", ["size", "triangle", "index", "number"])
def test_a_face_surface_the_page_cannot_read_leaves_its_layer_off_and_says_why(placed, tmp_path, monkeypatch, how):
    """The page reads exactly dental-face's own surface file, every number of it. Bytes that are not one (here: the
    server made to give another file under the view's name - the platform itself checks the whole file before it
    names it a view) are not drawn: the layer stays off, the page says why, the avatar stays as it was."""
    served = Served(placed, roles.Actor("clinician", "dr-demo"))
    handler = served.server.httpd.RequestHandlerClass
    real = handler._view

    def another_file(self, view_id, role, sha256, actor=None):
        v, raw = real(self, view_id, role, sha256, actor)
        if v["structure"] == views.FACE_STRUCTURE:
            assert views.face_surface_problem(raw) is None
            raw = _not_a_surface(raw, how)
            assert views.face_surface_problem(raw) == ("size" if how == "size" else "content")
        return v, raw
    monkeypatch.setattr(handler, "_view", another_file)
    try:
        doc = case.load(placed / "case.json")
        sc = scene.scene(doc, None, served.server.params)
        report = _check(served.url, tmp_path / "shots", "--face-refused")
    finally:
        served.close()
    key = sc["placed"][0]["study_key"]
    assert _word("viewer_layer_failed") in report["status"] and _word("error_surface_not_read") in report["status"]
    after = report["after"]
    assert after["approx"] == [] and after["caption"] == "" and after["boxes"] == [[key, False]]
    assert after["section"] == {"disabled": False, "value": "lr", "note": ""}        # as the clinician left it
    assert after["drawn"] == report["drawn"] > 0
    assert report["errors"] == [] and report["failed"] == []


def test_a_role_that_is_shown_no_face_is_offered_none(placed, tmp_path):
    """An auditor reads the case and its logs; a face - a biometric identifier - is shown to the clinician and the
    assistant only (decision Д-102): the page offers no face scan, says why, and asks the server for none."""
    served = Served(placed, roles.Actor("auditor", "aud-demo"))
    try:
        doc = case.load(placed / "case.json")
        report = _check(served.url, tmp_path / "shots", "--faces")
    finally:
        served.close()
    faces = {v["view_id"] for v in doc["views"] if v["structure"] == views.FACE_STRUCTURE}
    assert len(faces) == 3
    assert report["approx_boxes"] == [] and report["approx_text"].strip() == _word("page_none")
    assert report["alone_options"] == [""] and report["alone_disabled"] is True
    assert _word("scene_face_not_shown_to_this_role") in report["before"]["not_drawn"]
    assert not [u for u in report["requests"] if "/api/views/" in u and u.split("/api/views/", 1)[1].split("/")[0]
                in faces]
    assert report["drawn"] > 0 and report["errors"] == [] and report["failed"] == []


# ------------------------------------------------------------------------------- phase 4, after its review: the words
def _dentalface(*args) -> None:
    subprocess.run([str(Path(sys.executable).parent / "dentalface"), *map(str, args)], check=True,
                   capture_output=True, timeout=600)


@pytest.fixture(scope="module")
def second_face(demo, tmp_path_factory) -> dict:
    """The demo case with one more retractor scan - dental-face's synthetic head of another seed - imported by
    dental-face with a calibration a clinician declared, and registered with the teeth of the right visit's upper
    scan twice: once from its picked pairs (it holds), once from the two files as they are, which nothing aligned
    (it does not). Brought in by a second intake; the right visit's upper jaw placed by the clinician's answers, so
    that the queue asks about the face's pair. {"case": the folder, "surface": the scan's sha256}."""
    root = tmp_path_factory.mktemp("second-face")
    case_dir = root / "case"
    shutil.copytree(demo, case_dir)
    cache = os.environ.get("DENTAL_CASE_PHASE2_CACHE")
    made = Path(cache) / "scans" if cache and (Path(cache) / "scans" / "made.json").is_file() else demo.parent / "made"
    info = json.loads((made / "made.json").read_text(encoding="utf-8"))
    T = info["variants"]["right"]["true_transform_cbct_to_scan"]        # as make_demo_case.py reads the directions
    anterior, up = [str(-T[i][1]) for i in range(3)], [str(T[i][2]) for i in range(3)]
    mesh = made / "scans" / "right" / f"{info['variants']['right']['scan_ids']['upper']}.ply"
    head = root / "head"
    _dentalface("phantom", head, "--teeth", mesh, "--anterior", *anterior, "--up", *up, "--case-id", info["patient"],
                "--noise", "0.05", "--seed", "7")
    _dentalface("import", head / "raw" / "retractor.obj", "--state", "retractor", "--source", "face_scanner",
                "--synthetic", "--case-id", info["patient"], "--study-id", "face-second",
                "--calibration-declared-by", "clinician:dr-demo", "--declared-unit", "mm", "--out", head / "second")
    _dentalface("register-teeth", head / "second", "--scan", mesh, "--pairs", head / "pairs_teeth.json", "--out",
                head / "held")
    _dentalface("register-teeth", head / "second", "--scan", mesh, "--already-aligned", "--out", head / "attempt")
    inbox = root / "inbox"
    for src, name in ((head / "second" / "face_scan.json", "second/face_scan.json"),
                      (head / "second" / "face.ply", "second/face.ply"),
                      (head / "held" / "face_registration_teeth.json", "second/held.json"),
                      (head / "attempt" / "face_registration_teeth.json", "second/attempt.json")):
        (inbox / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, inbox / name)
    clinician = roles.Actor("clinician", "dr-demo")
    intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": {}}, clinician)
    faces = [k for k, (m, _) in manifest.study_modalities(case_dir).items() if m == "face_scan"]
    declare.declare(case_dir, clinician, days_from_anchor={k: 0 for k in faces})
    orchestrate.run(case_dir, clinician)
    _place_the_face(case_dir, clinician, faces=False)
    surface = json.loads((head / "second" / "face_scan.json").read_text(encoding="utf-8"))["surface"]["sha256"]
    return {"case": case_dir, "surface": surface}


def _second(doc: dict, surface: str) -> str:
    """The study key of the scan brought second."""
    return next(r["study_key"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "face_scan"
                and r["observations"]["surface_sha256"] == surface)


def test_a_declared_scale_and_an_attempt_that_did_not_hold_are_said_as_such(second_face, tmp_path):
    """Д-113: a calibration a clinician declared, which the teeth do not confirm (no tolerance is set), is «масштаб
    заявлено — зубами не підтверджено» with the scan on the screen - never millimetres, never «не перевірено» alone.
    Д-120: of the pair's two registrations the one that did not hold is «суміщення не відбулося», with no level of a
    layer; Д-121: what each fit was made with is among the module's values."""
    case_dir = second_face["case"]
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        doc = case.load(case_dir / "case.json")
        key = _second(doc, second_face["surface"])
        sc = scene.scene(doc, None, served.server.params)
        report = _check(served.url, tmp_path / "shots", "--face-words", key)
    finally:
        served.close()
    assert case.problems(doc) == []
    alone = next(a for a in sc["alone"] if a["study_key"] == key)
    assert alone["scale"] == "declared" and sc["placed"] == []
    assert report["alone"]["data_alone"] == key
    assert report["alone"]["caption"] == f"{_word('viewer_alone_caption')} · {_word('face_scale_declared')}"
    assert report["alone"]["caption_en"] == (f"{_word('viewer_alone_caption', 'en')} · "
                                             f"{_word('face_scale_declared', 'en')}")
    regs = [g for g in doc["face_registrations"] if g["face_study"] == key]
    held = next(g for g in regs if g["module_values"]["registered"])
    attempt = next(g for g in regs if not g["module_values"]["registered"])
    assert len(regs) == 2 and (held["level"], attempt["level"]) == ("approximate", "semantic")
    assert report["item"] == f"platform:face_pair_identity:{key}:scan-right"
    values, outcome = (_flat(x) for x in report["evidence_parts"])
    for g in regs:                                              # what each fit was made with: shown, as a value
        assert f"params_sha256={g['module_values']['params_sha256']}" in values
    assert f"{held['face_registration_id']} · {_word('level_approximate')}" in outcome
    assert f"{attempt['face_registration_id']} · {_word('face_registration_not_held')}" in outcome
    for level in vocab.LEVELS:
        assert f"{attempt['face_registration_id']} · {_word('level_' + level)}" not in outcome
    assert report["errors"] == [] and report["failed"] == []


def test_a_scale_the_teeth_contradict_is_said_as_a_mismatch(second_face, tmp_path):
    """Д-113: with a tolerance set (a test value: so small that the right head itself is outside it), the factor of
    the teeth contradicts millimetres whatever was declared - «масштаб не збігається із зубами» with the scan."""
    case_dir = second_face["case"]
    strict = P.Params.for_test(face_scale_tolerance=1e-9)
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"), params=strict)
    try:
        doc = manifest.refresh(case_dir, params=strict)
        key = _second(doc, second_face["surface"])
        sc = scene.scene(doc, None, strict)
        report = _check(served.url, tmp_path / "shots", "--face-words", key)
    finally:
        served.close()
        manifest.refresh(case_dir)                  # the case as the shipped parameters leave it, for the next test
    assert next(a for a in sc["alone"] if a["study_key"] == key)["scale"] == "mismatch"
    assert report["alone"]["caption"] == f"{_word('viewer_alone_caption')} · {_word('face_scale_mismatch')}"
    assert report["alone"]["caption_en"] == (f"{_word('viewer_alone_caption', 'en')} · "
                                             f"{_word('face_scale_mismatch', 'en')}")
    assert report["errors"] == [] and report["failed"] == []


NOTE = "перевірити нахил коренів"


def test_a_lens_says_the_findings_of_an_undated_study_with_date_unknown_never_a_day(tmp_path):
    """H04, brief 4.4: a study with no day (none declared) shows its findings under «дата невідома» - no day is
    written for it, and without the age no tooth is shown by number (П-6, П-11): its teeth's values held back are
    counted, and a tooth's value the module did not give held back with them is counted apart (RC5B-01)."""
    from dentalcase import lenses, synthetic

    # the photo module's example with one tooth's value it did not determine, as it writes one of low confidence
    fixtures = tmp_path / "fixtures"
    shutil.copytree(synthetic.FIXTURES, fixtures)
    photo = fixtures / "dental-photo" / "mvp-case-example.json"
    data = json.loads(photo.read_text(encoding="utf-8"))
    p = next(x for x in data["parameters"] if x["key"] == "smile.gingival_display" and x["fdi"] == 23)
    p.update(status="undetermined", value=None, value_px=None, value_ci95=None, confidence=0.3, norm_range=None,
             flag="not_evaluated", undetermined_reason="LOW_CONFIDENCE", display_text="synthetic: not determined")
    photo.write_text(json.dumps(data, indent=1), encoding="utf-8")
    case_dir = tmp_path / "case"
    doc = synthetic.make_case(case_dir, ("ceph", "cbct", "photo"), fixtures=fixtures, clinical="stage_only")
    view = lenses.view(doc, "orthodontics")
    assert {s["date"] for s in view["studies"].values()} == {"undated"}
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "orthodontics")
    finally:
        served.close()
    assert report["errors"] == []
    pane = _flat(report["lens_pane"])
    assert _word("page_undated") in pane and _word("page_layers_day") not in pane
    assert _word("lens_reason_awaiting_clinician") in pane
    # a value held back is counted, never shown: no tooth by its number anywhere in the pane (the re-check of phase 5,
    # RC5-01 - the photographs' values per tooth were drawn under «значення, яких модуль не дав»)
    assert "fdi=" not in pane and "fdi=" not in _flat(report["lens_pane_en"])
    held = [r["held"] for x in view["questions"] for r in x["not_assessed"] if r.get("held")]
    assert held and sorted(report["lens_held"]) == sorted(f"{_word('lens_values_held')}: {n}" for n in held)
    nulls = [r["held_not_given"] for x in view["questions"] for r in x["not_assessed"] if r.get("held_not_given")]
    assert nulls and sorted(report["lens_held_not_given"]) == sorted(f"{_word('lens_not_given_held')}: {n}" for n in nulls)


def _js(x) -> str:
    """A number as the page writes it (JavaScript: 82.0 is «82»)."""
    return str(int(x)) if isinstance(x, float) and x.is_integer() else str(x)


def _uncertainty_shown(f: dict, pane: str) -> bool:
    """Each uncertainty of a finding on the page with its own kind and numbers - a spread of samples never as an
    interval (brief 5.5)."""
    return all((f"{_word('lens_uncertainty_sample_spread')} {_js(u['value'])}" if u["kind"] == "sample_spread" else
                f"{_word('lens_uncertainty_' + u['kind'])} [{_js(u['low'])}; {_js(u['high'])}]") in pane
               for u in f["uncertainty"])


def _verdict_case(tmp: Path, holds: bool, blocked: bool = False) -> tuple[Path, dict]:
    """A case of dental-ct's small field of view whose airway verdict is as dental-ct gives one whose parameters are
    approved (enabled; its result `holds` - no fixture holds such a verdict yet), a cephalogram, and photographs whose
    day the clinician declares other than the module's (a contradiction withholds their date); the cephalogram taken in
    habitual occlusion, its sagittal rule enabled with a class the contract does not list (the platform's refusal);
    `blocked`: dental-ct blocks the analysis whole, as it writes such a block (its orientation unconfirmed: its fixture
    `blocked`)."""
    from dentalcase import declare, intake, manifest

    modules = REPO / "packages" / "dental-case" / "tests" / "data" / "modules"
    inbox, case_dir = tmp / "inbox", tmp / "case"
    ct = json.loads((modules / "dental-ct/small_field/analysis.json").read_text(encoding="utf-8"))
    ct["structures"]["airway"]["verdicts"]["small_mcsa"] = {"status": "enabled", "params": ["airway_mcsa_flag_mm2"],
                                                            "reasons": []}
    ct["structures"]["airway"]["small_mcsa"] = holds
    if blocked:
        ct["qa"]["orientation"]["status"] = "unconfirmed"
        ct["blocked"] = {"rule": "orientation", "reasons": ["orientation_unconfirmed"], "unsided": True}
    ceph = json.loads((modules / "dental-ceph/adult/ceph.json").read_text(encoding="utf-8"))
    ceph["interpretation"]["rules"]["sagittal_class"].update(enabled=True, result="class_IV")
    for name, text in (("ceph/demo_ceph_result_20900101.json", json.dumps(ceph)),
                       ("cbct/demo_ct_result_20900101.json", json.dumps(ct)),
                       ("photo/demo_photo_result_20900101.json",
                        (modules / "dental-photo/mvp-case-example.json").read_text(encoding="utf-8"))):
        (inbox / name).parent.mkdir(parents=True, exist_ok=True)
        (inbox / name).write_text(text, encoding="utf-8")
    clinician = roles.Actor("clinician", "dr-demo")
    intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": {}}, clinician)
    studies = {k: m for k, (m, _) in manifest.study_modalities(case_dir).items() if m != "attachment"}
    declare.declare(case_dir, clinician, dentition_stage={k: "permanent" for k in studies},
                    age_at_study={k: (29, "years") for k in studies},
                    days_from_anchor={k: 5 if m == "photo" else 0 for k, m in studies.items()}, sex="female",
                    mandible_state={k: "habitual_occlusion" for k, m in studies.items() if m == "ceph"})
    return case_dir, {m: k for k, m in studies.items()}


def test_a_lens_shows_a_verdict_its_module_enables_a_withheld_date_an_unassessed_jaw_and_a_withheld_entry(tmp_path):
    """The review of phase 5 (R5-03, R5-04, R5-14; the page's P1, P2): a module verdict its module enables with
    approved thresholds, whose result holds, enters the draft list - and «немає затверджених правил» is not said; one
    whose result does not hold is said as such; a study whose date a contradiction withholds says so, never a day
    (brief 4.4, 5.6); a jaw whose missing teeth dental-ct does not assess is said (H06); a clinician's entry whose
    result a contradiction withholds shows the stop and stays revocable (brief 5.6); each uncertainty with its kind.
    The entry is on O-1; then the clinician declares an age at the cephalogram that contradicts the module's."""
    from dentalcase import declare, lenses, manifest, review

    clinician = roles.Actor("clinician", "dr-demo")
    case_dir, key = _verdict_case(tmp_path / "holds", True)
    doc = manifest.refresh(case_dir)
    review.decide(case_dir, doc, clinician, "lens_entry", {"lens": "orthodontics", "question": "O-1"}, "entry", NOTE)
    manifest.refresh(case_dir)
    declare.declare(case_dir, clinician, age_at_study={key["ceph"]: (12, "years")})
    doc = manifest.refresh(case_dir)
    view = lenses.view(doc, "orthodontics")
    # the case as this test means it
    assert view["studies"][key["photo"]]["date"] == "withheld"
    verdicts = [x for x in view["problems"]["items"] if x["source"] == "module_verdict"]
    entry = next(x for x in view["problems"]["items"] if x["source"] == "clinician")
    assert view["problems"]["rules"] == "approved" and len(verdicts) == 1 and entry["withheld"]
    assert not next(x for x in view["questions"] if x["id"] == "O-1")["results"]
    inv = next(x for x in view["questions"] if x["id"] == "O-16")["inventory"]
    assert inv["missing_not_assessed"]
    served = Served(case_dir, clinician)
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "orthodontics")
    finally:
        served.close()
    assert report["errors"] == [] and report["failed"] == []
    pane, parts = _flat(report["lens_pane"]), report["lens_parts"]
    # the withheld date: said so on its result, no day written there (the others keep theirs)
    photo = next(r["result_id"] for r in doc["module_results"] if r["study_key"] == key["photo"])
    header = _flat(report["lens_result_headers"][photo])
    assert _word("lens_date_withheld") in header and _word("page_layers_day") not in header
    assert _word("page_layers_day") in _flat(report["lens_result_headers"][next(
        r["result_id"] for r in doc["module_results"] if r["study_key"] == key["cbct"])])
    # the module's verdict in the draft list, with its value; no «немає затверджених правил»
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    f = by_id[verdicts[0]["finding_id"]]
    assert parts["lens-no-rules"] is None and parts["lens-no-verdict"] is None
    assert _word("lens_problem_module_verdict") in _flat(parts["lens-verdicts"])
    assert f["quantity"] in parts["lens-verdicts"] and "small_mcsa: enabled" in parts["lens-verdicts"]
    # with its question's own words beside its code (R7-04: the canal's words would stand there too)
    terms = {x["id"]: x["term"] for x in lenses.spec("orthodontics")["questions"]}
    assert f"{verdicts[0]['question']} {_word(terms[verdicts[0]['question']])}" in _flat(parts["lens-verdicts"])
    # under its result: which module, which study and day, «не валідовано» (brief 5.5; the re-check, RC5-12)
    item = _flat(parts["lens-verdicts"])
    ct = next(r for r in doc["module_results"] if r["result_id"] == f["result_id"])
    assert f["result_id"] in item and ct["study_key"] in item and f"{_word('page_layers_day')} 0" in item
    assert _word("not_validated_notice") in item
    # the jaw dental-ct does not assess the missing teeth of, with its codes
    assert _word("lens_inventory_missing_not_assessed") in pane
    assert all(c in pane for n in inv["missing_not_assessed"] for c in n["codes"])
    # the entry whose result a contradiction withholds: the stop, with the contradiction; still offered, to revoke
    entries = _flat(parts["lens-entries"])
    assert NOTE in entries and _word("lens_reason_result_withheld") in entries
    assert f"{entry['question']} {_word(terms[entry['question']])} {NOTE}" in entries
    assert all(c in entries for c in entry["withheld"])
    assert "O-1" in report["entry_questions_offered"]
    # each uncertainty with its kind and numbers - the photographs' spread of samples among them
    shown = [by_id[i] for q in view["questions"] for i in q["findings"]]
    assert {"sample_spread", "ci95"} <= {u["kind"] for x in shown for u in x["uncertainty"]}
    assert all(_uncertainty_shown(x, pane) for x in shown)
    # the same verdict whose result does not hold: approved rules, no problem - said so
    case_dir, _ = _verdict_case(tmp_path / "does-not-hold", False)
    doc = manifest.refresh(case_dir)
    assert lenses.view(doc, "orthodontics")["problems"] == {"rules": "approved", "approved_shown": 1, "items": []}
    served = Served(case_dir, clinician)
    try:
        report = _check(served.url, tmp_path / "shots2", "--lens", "orthodontics")
    finally:
        served.close()
    parts = report["lens_parts"]
    assert report["errors"] == [] and parts["lens-no-rules"] is None and parts["lens-verdicts"] is None
    assert parts["lens-no-verdict"] == _word("lens_rules_no_verdict_holds")
    # the cephalogram's class its contract does not list: the platform's refusal, named as such - never as a value the
    # module did not give (Д-173)
    o1 = next(x for x in lenses.view(doc, "orthodontics")["questions"] if x["id"] == "O-1")
    assert [len(r["findings"]) for r in o1["not_assessed"] if r["reason"] == "value_not_taken"] == [1]
    pane = _flat(report["lens_pane"])
    assert _word("lens_reason_value_not_taken") in pane and f"{_word('lens_values_not_taken')}: 1" in pane
    # the same verdict, its analysis blocked whole by dental-ct: approved rules, the verdict held back with the result -
    # said so; never «немає затверджених правил», never «no verdict gave a problem» of one not shown (RC5-09)
    case_dir, key = _verdict_case(tmp_path / "blocked", True, blocked=True)
    doc = manifest.refresh(case_dir)
    view = lenses.view(doc, "orthodontics")
    assert view["problems"] == {"rules": "approved", "approved_shown": 0, "items": []}
    assert [r for r in next(x for x in view["questions"] if x["id"] == "O-13")["not_assessed"]
            if r["reason"] == "module_blocked" and r["study_key"] == key["cbct"]]
    served = Served(case_dir, clinician)
    try:
        report = _check(served.url, tmp_path / "shots3", "--lens", "orthodontics")
    finally:
        served.close()
    parts = report["lens_parts"]
    assert report["errors"] == [] and parts["lens-no-rules"] is None and parts["lens-verdicts"] is None
    assert parts["lens-no-verdict"] == _word("lens_rules_verdicts_held")


def test_a_lens_shows_its_three_parts_in_glossary_words_and_judges_nothing(demo, tmp_path):
    """Phase 5 (brief 6; Д-142…Д-146; PLT-LENS-01…03): the lens is offered, chosen, and shows each question of its
    specification - the findings as the modules gave them, with their verdicts as they stand, or why it is not
    assessed - and a draft problem list that says «немає затверджених правил»; both languages from the glossary."""
    from dentalcase import lenses

    clinician = roles.Actor("clinician", "dr-demo")
    served = Served(demo, clinician)
    try:
        doc = case.load(demo / "case.json")
        report = _check(served.url, tmp_path / "shots", "--lens", "orthodontics", "--lens-entry", NOTE,
                        "--lens-revoke", "written on the wrong question")
        after = case.load(demo / "case.json")
    finally:
        served.close()
    assert report["errors"] == [] and {u.split("/")[2] for u in report["requests"]} == {
        f"127.0.0.1:{served.server.port}"}
    assert report["lens_options"] == ["", *lenses.LENS_IDS] and report["tab_hidden_before"] is True
    assert report["lens_requests_before"] and all(u.endswith("/api/lenses?ids=1") for u in report["lens_requests_before"])
    assert report["tab_hidden_after"] is True and report["pane_hidden_after"] is True
    view = lenses.view(doc, "orthodontics")
    # the lens chooses the layers its questions look at; without it, every layer again (brief 6: «добір шарів»)
    names = {_word("layer_" + n): n for n in scene.LAYERS}
    drawn = {names[k] for k in report["layers_before"]}
    assert drawn and all(report["layers_before"].values()) and all(report["layers_after"].values())
    assert {names[k] for k, on in report["layers_with_lens"].items() if on} == drawn & set(view["layers"])
    assert drawn - set(view["layers"]), "the demo case draws a layer the lens leaves off"
    pane, pane_en = _flat(report["lens_pane"]), _flat(report["lens_pane_en"])
    for word in ("lens_seen", "lens_not_assessed", "lens_problems", "lens_rules_none_approved", "not_validated_notice"):
        assert _word(word) in pane and _word(word, "en") in pane_en, word
    for q in view["questions"]:
        assert _word(q["term"]) in pane and _word(q["term"], "en") in pane_en, q["id"]
        for r in q["not_assessed"]:
            assert _word("lens_reason_" + r["reason"]) in pane, (q["id"], r["reason"])
            if r.get("findings"):              # each value the module did not give (or the platform did not take)
                word = "lens_values_not_taken" if r["reason"] == "value_not_taken" else "lens_values_not_given"
                assert f"{_word(word)}: {len(r['findings'])}" in pane, q["id"]
            if r.get("held"):                  # each value held back, counted - never shown (RC5-01)
                assert f"{_word('lens_values_held')}: {r['held']}" in pane, q["id"]
            if r.get("held_not_given"):        # the findings without a value held back with them, apart (RC5B-01)
                assert f"{_word('lens_not_given_held')}: {r['held_not_given']}" in pane, q["id"]
    # a tooth dental-ct says is missing (the demo's CBCT says so of four), said as its module says it (O-16)
    assert any(r["state"] == "missing" for r in next(x for x in view["questions"] if x["id"] == "O-16")["inventory"]["teeth"])
    assert _word("lens_inventory_missing") in pane and _word("lens_inventory_missing", "en") in pane_en
    # each result it takes findings from, with its study's day and the module's own words on the screen (5.5, 5.7)
    assert _word("lens_results") in pane and _word("page_layers_day") in pane
    results = {r["result_id"]: r for r in doc["module_results"]}
    reports = {v["result_id"] for v in doc["views"] if v["role"] == "report" and v["accepted"]}
    assert reports & {i for q in view["questions"] for i in q["results"]}
    # a lens is computed when it is chosen, once (its evidence then): the page asked for it - and for it alone, never
    # every lens (the review of lens 2, R5A-03) - after the names
    assert report["lens_requests_after"][-1].endswith("/api/lenses?lens=orthodontics")
    assert not [u for u in report["lens_requests_after"] if u.endswith("/api/lenses")]
    for rid in {i for q in view["questions"] for i in q["results"]}:
        assert f"{rid} · {results[rid]['module']}" in pane, rid
        assert report["lens_result_buttons"][rid] == (1 if rid in reports else 0), rid     # its report, one click
        for n in results[rid]["module_notices"]:          # in the page's language where the module wrote it
            assert all(_flat(line) in pane for line in (n["uk"] or n["en"])), (rid, n["source"])
    # every finding a question shows, as the module gave it: its quantity and its value
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    shown = [by_id[i] for q in view["questions"] for i in q["findings"]]
    assert shown
    js = _js

    for f in shown[:40]:
        assert f["quantity"] in pane and js(f["value"]) in pane, f["finding_id"]
        assert all(c in pane for c in f["source_status"]), f["finding_id"]      # the module's own status, verbatim
        for v in f["verdicts"]:                  # its own verdicts as they stand, with what they rest on
            assert f"{v['name']}: {v['state']}" in pane and all(c in pane for c in v["codes"]), f["finding_id"]
            assert all(f"{k}={js(x)}" in pane for k, x in v["values"].items()), f["finding_id"]
            assert all(_flat(line) in pane for line in v["text"]), f["finding_id"]
        assert all(c in pane for c in f["evidence"]), f["finding_id"]          # its own evidence
    assert all(_uncertainty_shown(f, pane) for f in shown)        # each uncertainty with its kind and numbers
    # a click on a finding opens its evidence - its result's report, as its module made it (brief 5.7)
    assert [f for f in shown if f["result_id"] in reports] and report["lens_evidence_buttons"] >= len(
        [f for f in shown if f["result_id"] in reports])
    opened = report["lens_evidence_opened"]
    assert opened["title"] == f"{_word('view_report')} · {by_id[opened['finding']]['result_id']}"
    assert "[object" not in pane and "[object" not in pane_en                # no list written as text
    # a norm whose threshold its module has not confirmed says so; a joint whose side is not confirmed says so (5.4)
    assert _word("lens_threshold_not_confirmed") in pane
    joints = [by_id[i] for q in view["questions"] for i in q["findings"] if by_id[i]["entity"]["kind"] == "joint"]
    assert joints and not any(f["entity"]["side_confirmed"] for f in joints) and _word("side_not_confirmed") in pane
    # each group of values with the mark «не валідовано — не для клінічних рішень»; each result its study's mandible
    # state; a question's partial blocks of its module; the inventory's contradictions and placements
    groups = sum(len({by_id[i]["result_id"] for i in ids}) for q in view["questions"]
                 for ids in [q["findings"]] + [r.get("findings") or [] for r in q["not_assessed"]])
    used = {i for q in view["questions"] for i in q["results"]}
    states = {(x["module"], x["module_version"]): x["state"] for x in doc["validation"]}
    assert groups and all(states.get((results[i]["module"], results[i]["module_version"] or "unknown"))
                          == "not_validated" for i in used)
    assert pane.count(_word("not_validated_notice")) >= 1 + len(used) + groups
    assert pane.startswith(f"{_word('lens_orthodontics')} {_word('not_validated_notice')}")   # the lens's own mark
    assert _word("mandible_state") in pane
    # each result, and each group of values under it, with its study's links to the avatar - their level and reasons
    # (brief 5.5: the link level of every finding; the re-check of phase 5)
    for rid in used:
        header = _flat(report["lens_result_headers"][rid])
        for x in view["studies"][results[rid]["study_key"]]["links"]:
            assert x["link_id"] in header and f"{_word('link_level')}: {_word('level_' + x['level'])}" in header, rid
            assert all(_word("link_reason_" + r) in header for r in x["reasons"]), rid
    assert report["lens_group_headers"] and all(_word("link_level") in _flat(h) for h in report["lens_group_headers"])
    for q in view["questions"]:
        assert all(c in pane for c in q["module_blocks"]), q["id"]
    inv = next(x for x in view["questions"] if x["id"] == "O-16")["inventory"]
    assert inv["contradictions"] and _word("lens_inventory_contradictions") in pane
    assert all(c in pane for c in inv["contradictions"])
    assert any(r["placed"] for r in inv["teeth"]) and _word("lens_inventory_placed") in pane
    regs = {g["registration_id"]: g for g in doc["registrations"]}
    level = regs[next(x for r in inv["teeth"] for x in r["placed"])["registration_id"]]["level"]
    assert f"{_word('lens_inventory_placed')} " in pane and f"{_word('link_level')}: {_word('level_' + level)}" in pane
    assert view["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}
    # the clinician's own entry, through the form, on a question that rests on results (Д-143, Д-146): recorded once,
    # shown with its state; the line «немає затверджених правил» stays - an entry is no approved rule
    assert report["entry_questions"] == [x["id"] for x in view["questions"] if x["results"]]
    assert report["reloads_after_entry"] is not None
    first = report["entry_questions"][0]
    # with its question's words beside its code (lens 7, R7-04)
    term = next(x["term"] for x in lenses.spec("orthodontics")["questions"] if x["id"] == first)
    assert _flat(report["entries"]) == f"{first} {_word(term)} {NOTE} {_word('decision_state_applied')}"
    assert report["no_rules_after_entry"] == _word("lens_rules_none_approved")
    # in the decisions pane it names its lens and question; its revocation opens the lens on that question, where it is
    # revoked: the journal holds both, the case none
    assert f"{_word('lens_orthodontics')} · {first}" in _flat(report["decision_header"])
    # a note, no gate: none of its tags says passed or stopped (the re-check of phase 5, RC5-16)
    assert len(report["decision_tags"]) == 3 and set(report["decision_tags"]) == {"tag"}
    assert report["revoke_question"] == first and report["revoke_answers"] == ["entry", "revoked"]
    assert report["reloads_after_revoke"] is not None
    journal = [(e["kind"], e["subject"], e["answer"], e["note"]) for e in review.read(demo)]
    assert journal[-2:] == [("lens_entry", {"lens": "orthodontics", "question": first}, "entry", NOTE),
                            ("lens_entry", {"lens": "orthodontics", "question": first}, "revoked",
                             "written on the wrong question")]
    assert [d for d in after["review"]["decisions"] if d["kind"] == "lens_entry"] == []
    assert lenses.view(after, "orthodontics")["problems"]["items"] == []


def test_a_lens_of_another_version_of_the_case_is_never_drawn_and_one_that_does_not_come_says_so(demo, tmp_path):
    """The re-check of phase 5 (RC5-02, RC5-16; decisions Д-164, Д-172): another clinician sets the cephalogram's
    analysis aside after this page was loaded and before the lens is chosen - the lens, computed on the newer case, is never drawn
    against the page's older one: the page shows the case again and the lens with it, without the result set aside, no
    script error. A lens the server does not give says so in its pane - never the lens shown before, nor its choice
    of layers - and is shown once it comes; one that does not come when the page shows the case anew (an entry
    recorded) says so too, and the rest of the case is shown anew."""
    from dentalcase import lenses

    case_dir = tmp_path / "case"                 # its own copy: a result is set aside in it
    shutil.copytree(demo, case_dir, symlinks=True)
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"), roles.Actor("clinician", "dr-other"))
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "orthodontics", "--lens-elsewhere", served.urls[1],
                        "--lens-fail")
        after = case.load(case_dir / "case.json")
    finally:
        served.close()
    gone = report["elsewhere"]
    assert gone["evidence"] == 200 and gone["status"] == 200, gone
    assert report["errors"] == [] and report["failed"] == [[500, "GET", "/api/lenses"]] * 2, report["failed"]
    # the page showed the case again, with the reason, and the lens of the version it shows
    assert report["reloads_after_lens"] >= 1 and _word("error_case_changed") in report["notice_after_lens"]
    assert gone["case_version_after"] > gone["case_version_before"]
    assert report["case_line_before"].endswith(f" {gone['case_version_before']}")
    assert report["case_line_after"].endswith(f" {gone['case_version_after']}")
    view = lenses.view(after, "orthodontics")
    assert gone["result_id"] not in {i for q in view["questions"] for i in q["results"]}
    pane = _flat(report["lens_pane"])
    assert gone["result_id"].startswith("dental-ceph:") and f"{gone['result_id']} · dental-ceph" not in pane
    assert all(f"{rid} · " in pane for rid in {i for q in view["questions"] for i in q["results"]})
    # the lens refused once: its pane says so, with nothing of the lens shown before; then shown again
    assert report["lens_fail_pane"].strip() == _word("error_server_error") and report["lens_fail_headings"] == 0
    assert report["lens_fail_pane_hidden"] is False and report["lens_error_after"] == 0
    # no lens held while it does not come: no layer chosen by the lens shown before (the demo draws one it leaves off)
    assert report["layers_on_fail"] and all(report["layers_on_fail"].values())
    assert not all(report["layers_with_lens"].values())
    # an entry recorded while the lens does not come: the case shown anew (its version), the lens's pane says why
    assert report["reloads_on_fail"] == 1 and report["lens_fail_on_reload"].strip() == _word("error_server_error")
    assert report["case_line_on_fail"].endswith(f" {after['case_version']}")
    assert [d["note"] for d in after["review"]["decisions"] if d["kind"] == "lens_entry"] == [
        "written while the lens does not come"]


def test_the_aligner_lens_shows_the_inputs_of_the_planner_in_glossary_words_and_plans_nothing(demo, tmp_path):
    """Lens 2 (Д-177, Д-178): the aligner lens is offered beside the first, chosen, and shows each of its questions in
    both languages - a pair of neighbouring teeth by its module's two numbers, a value in a scan's frame held back while
    its registration waits for the clinician (counted, never shown) and shown once the clinician confirmed that jaw's
    pair, its group with the scan link it rests on and its level, each tooth with its registration's marks and its move;
    the types of movement not in this version (no entry offered on them) - and its draft list empty: «немає
    затверджених правил», no module verdict, no entry."""
    from dentalcase import lenses, manifest

    case_dir = _pristine(demo, tmp_path / "case")
    clinician = roles.Actor("clinician", "dr-demo")
    doc = case.load(case_dir / "case.json")
    # the clinician confirms one visit's lower jaw (its side agrees, its identity waits for the clinician's word)
    g = next(g for g in doc["registrations"] if g["jaw"] == "lower" and g["side"] == "agrees"
             and g["identity"] == "not_assessed" and (g.get("pairing") or {}).get("scan_frame_result"))
    review.decide(case_dir, doc, clinician, "pair_identity",
                  {"scan_study": g["scan_study"], "jaw": "lower", "cbct_study": g["cbct_study"]}, "same_patient")
    manifest.refresh(case_dir)
    served = Served(case_dir, clinician)
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "aligners", "--lens-switch", "orthodontics")
        doc = case.load(case_dir / "case.json")
    finally:
        served.close()
    assert report["errors"] == [] and report["lens_options"] == ["", *lenses.LENS_IDS] and "aligners" in lenses.LENS_IDS
    view = lenses.view(doc, "aligners")
    pane, pane_en = _flat(report["lens_pane"]), _flat(report["lens_pane_en"])
    assert pane.startswith(f"{_word('lens_aligners')} {_word('not_validated_notice')}")
    for q in view["questions"]:
        assert _word(q["term"]) in pane and _word(q["term"], "en") in pane_en, q["id"]
        for r in q["not_assessed"]:
            assert _word("lens_reason_" + r["reason"]) in pane, (q["id"], r["reason"])
            if r.get("held"):
                assert f"{_word('lens_values_held')}: {r['held']}" in pane, q["id"]
            if r.get("held_not_given"):
                assert f"{_word('lens_not_given_held')}: {r['held_not_given']}" in pane, q["id"]
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    pairs = [by_id[i]["entity"] for q in view["questions"] for i in q["findings"] + q["verdicts"]
             if by_id[i]["entity"]["kind"] == "tooth_pair"]
    assert pairs and all(f"fdi={e['fdi']}-{e['fdi2']}" in pane for e in pairs)
    a3 = next(q for q in view["questions"] if q["id"] == "A-3")
    link_id = f"scan:{g['scan_study']}:lower"
    assert a3["findings"] and a3["links"] == [link_id] and [r for r in a3["not_assessed"] if r["reason"] == "link_not_ready"]
    level = next(x["level"] for x in doc["links"] if x.get("link_id") == link_id)
    assert f"{_word('lens_links')} jaw=lower {link_id} {_word('link_level')}: {_word('level_' + level)}" in pane
    # every group of the planner file's values, and the file in the list of results, says the scan links of its jaws,
    # never its CBCT study's own (R5A-10, RC5A-05)
    planner = g["pairing"]["scan_frame_result"]
    heads = [_flat(h) for h in report["lens_group_headers"] if _flat(h).startswith(planner + " ")]
    heads.append(_flat(report["lens_result_headers"][planner]))
    assert len(heads) > 1 and all(f"jaw=lower {link_id}" in h and f"study:{g['cbct_study']}" not in h for h in heads)
    assert [(x["jaw"], x["link_id"]) for x in view["scan_frames"][planner]][0] == ("lower", link_id)
    # each jaw's link with its level, its reasons and what stops its registration (the visit's upper jaw still waits)
    for x in view["scan_frames"][planner]:
        assert f"jaw={x['jaw']}" in heads[0] and _word("level_" + x["level"]) in heads[0], x
        assert all(_word("link_reason_" + c) in heads[0] for c in x["reasons"]), x
        assert all(_word("lens_stop_" + c) in heads[0] for c in x["stops"]), x
    assert any(x["reasons"] for x in view["scan_frames"][planner])
    assert any(x["stops"] for x in view["scan_frames"][planner])
    # each tooth so shown that its registration marks: its marks, its move between the studies and its level (4.4)
    marked = [x for x in a3["placements"] if x["marks"]]
    assert marked and report["lens_placements"]
    for x in marked:
        line = f"{_word('lens_tooth_marks')} fdi={x['fdi']} {x['registration_id']}"
        assert any(_flat(t).startswith(line) for t in report["lens_placements"]), x
    moved = next(x for x in marked if "moved" in x["marks"])
    assert any(f"fdi={moved['fdi']} " in _flat(t) and _word("tooth_mark_moved") in _flat(t)
               and f"{_word('page_moved_mm')}: {moved['moved_mm']}" in _flat(t) for t in report["lens_placements"])
    assert _word("lens_reason_link_not_ready") in pane and _word("lens_reason_not_in_v1") in pane
    assert report["lens_parts"]["lens-no-rules"] == _word("lens_rules_none_approved")
    assert view["problems"]["items"] == [] and report["lens_parts"]["lens-verdicts"] is None
    assert report["lens_parts"]["lens-entries"] is None
    assert report["lens_held"] and "[object" not in pane
    # a lens chosen, then another before the first came: the first's answer, when it comes, is dropped - the second
    # stays shown (the page asks for the chosen lens alone: R5A-03)
    assert report["lens_switch_held"] == 1
    assert report["lens_switch_before"] == report["lens_switch_title"] == _word("lens_aligners")
    # and the first lens's late answer a failure: no error drawn in the chosen lens's pane (RC5A-04)
    assert report["lens_switch_fail_held"] == 1 and report["lens_switch_fail_error"] == 0
    assert report["lens_switch_fail_title"] == _word("lens_aligners")
    # an entry is offered only on a question a result answers: never on the types of movement (no result answers them)
    assert report["entry_questions_offered"] == [x["id"] for x in view["questions"] if x["results"]]
    assert "A-5" not in report["entry_questions_offered"] and "A-3" in report["entry_questions_offered"]



def test_the_bracket_lens_shows_the_inputs_of_a_fixed_appliance_in_glossary_words_and_places_nothing(demo, tmp_path):
    """Lens 3 (Д-196, Д-197): the bracket lens is offered and chosen, and shows each of its questions in both languages
    - a pair of neighbouring teeth by its module's two numbers, a value its module did not give counted with its codes,
    a site outside the alveolar process said as not in this version - and its draft list empty: «немає затверджених
    правил», no module verdict enabled, no entry; no point by its coordinates."""
    from dentalcase import lenses

    case_dir = _pristine(demo, tmp_path / "case")
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "brackets")
        doc = case.load(case_dir / "case.json")
    finally:
        served.close()
    assert report["errors"] == [] and report["lens_options"] == ["", *lenses.LENS_IDS] and "brackets" in lenses.LENS_IDS
    view = lenses.view(doc, "brackets")
    pane, pane_en = _flat(report["lens_pane"]), _flat(report["lens_pane_en"])
    assert pane.startswith(f"{_word('lens_brackets')} {_word('not_validated_notice')}")
    for q in view["questions"]:
        assert _word(q["term"]) in pane and _word(q["term"], "en") in pane_en, q["id"]
        for r in q["not_assessed"]:
            assert _word("lens_reason_" + r["reason"]) in pane, (q["id"], r["reason"])
            assert all(c in pane for c in r["codes"]), (q["id"], r["codes"])
            if r.get("held"):
                assert f"{_word('lens_values_held')}: {r['held']}" in pane, q["id"]
            if r.get("held_not_given"):
                assert f"{_word('lens_not_given_held')}: {r['held_not_given']}" in pane, q["id"]
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    pairs = [by_id[i]["entity"] for q in view["questions"] for i in q["findings"] + q["verdicts"]
             if by_id[i]["entity"]["kind"] == "tooth_pair"]
    assert pairs and all(f"fdi={e['fdi']}-{e['fdi2']}" in pane for e in pairs)
    assert "tad_sites_outside_alveolar_process" in pane and _word("lens_reason_not_in_v1") in pane
    assert report["lens_parts"]["lens-no-rules"] == _word("lens_rules_none_approved")
    assert view["problems"]["items"] == [] and report["lens_parts"]["lens-entries"] is None
    # no point's coordinates: neither as a list nor as a code would carry one (the platform's codes turn "[", "," and a
    # space into "_": RC5C-01)
    assert "[object" not in pane and not re.search(r"\[-?\d+\.\d+, ?-?\d+\.\d+", pane)
    assert not re.search(r"-?\d+\.\d+_+-?\d+\.\d+", pane)


def test_the_implant_lens_shows_the_inputs_of_an_implant_site_in_glossary_words_and_proposes_nothing(demo, tmp_path):
    """Lens 4 (Д-211, Д-212): the implant lens is offered and chosen, and shows each of its six questions in both
    languages, each reason with its codes and what it holds back - what the lens cannot assess said as not in this
    version in the glossary's words beside its code (bone density, a site's neighbours, the mucosa's thickness, the
    target crown, a defect, the sinus's septa: R5E-13) -, each site by its number with its state and a value with its
    unit (R5E-10), and its draft list empty: «немає затверджених правил», no entry; no point by its coordinates."""
    from dentalcase import lenses

    case_dir = _pristine(demo, tmp_path / "case")
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "implants")
        doc = case.load(case_dir / "case.json")
    finally:
        served.close()
    assert report["errors"] == [] and report["lens_options"] == ["", *lenses.LENS_IDS] and "implants" in lenses.LENS_IDS
    view = lenses.view(doc, "implants")
    pane, pane_en = _flat(report["lens_pane"]), _flat(report["lens_pane_en"])
    assert pane.startswith(f"{_word('lens_implants')} {_word('not_validated_notice')}")
    for q in view["questions"]:
        assert _word(q["term"]) in pane and _word(q["term"], "en") in pane_en, q["id"]
        for r in q["not_assessed"]:
            assert _word("lens_reason_" + r["reason"]) in pane, (q["id"], r["reason"])
            assert all(c in pane for c in r["codes"]), (q["id"], r["codes"])
            if r.get("held"):
                assert f"{_word('lens_values_held')}: {r['held']}" in pane, q["id"]
            if r.get("held_not_given"):
                assert f"{_word('lens_not_given_held')}: {r['held_not_given']}" in pane, q["id"]
    # what the lens cannot assess: the glossary's words beside each code, in both languages (brief 6; R5E-13)
    nv = [c for x in view["questions"] for r in x["not_assessed"] if r["reason"] == "not_in_v1" for c in r["codes"]]
    assert set(nv) == {"bone_density_hounsfield_units", "implant_site_neighbours_not_named", "soft_tissue_thickness",
                       "target_crown_position", "ridge_defect_relative_to_target_crown", "defect_volume",
                       "sinus_septa_membrane_volume", "canal_uncertainty_band_not_given"}
    for c in nv:
        assert f"{_word('lens_reason_not_in_v1')} {_word('lens_nv_' + c)} {c}" in pane, c
        assert f"{_word('lens_reason_not_in_v1', 'en')} {_word('lens_nv_' + c, 'en')} {c}" in pane_en, c
    # each site I-1 shows, by its number: its state as dental-ct writes it - an implant present among them - with the
    # quadrant it rests on, and a value with its unit (R5E-10)
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    i1 = next(x for x in view["questions"] if x["id"] == "I-1")
    states = [by_id[i] for i in i1["findings"] if by_id[i]["quantity"] == "implant_site:state"]
    assert "implant present" in {f["value"] for f in states} and "site" in {f["value"] for f in states}
    for f in states:
        n = f["entity"]["fdi"]
        assert f"fdi={n} implant_site:state {f['value']} rests_on_quadrant={n // 10}" in pane, n
    heights = [by_id[i] for i in i1["findings"] if by_id[i]["quantity"] == "implant_site:bone_height_mm"]
    assert heights and all(f"fdi={f['entity']['fdi']} implant_site:bone_height_mm {_js(f['value'])} mm" in pane
                           for f in heights)
    assert report["lens_parts"]["lens-no-rules"] == _word("lens_rules_none_approved")
    assert view["problems"]["items"] == [] and report["lens_parts"]["lens-entries"] is None
    assert "[object" not in pane and not re.search(r"\[-?\d+\.\d+, ?-?\d+\.\d+", pane)
    assert not re.search(r"-?\d+\.\d+_+-?\d+\.\d+", pane)


def test_the_prosthodontic_lens_shows_the_inputs_of_a_prosthesis_in_glossary_words_and_designs_nothing(demo, tmp_path):
    """Lens 5 (Д-222, Д-223): the prosthodontic lens is offered and chosen, and shows each of its six questions in both
    languages, each reason with its codes and what it holds back - what the lens cannot assess said as not in this
    version in the glossary's words beside its code (which teeth could bear a prosthesis, the interalveolar distance,
    the target state) -, a crown by the tooth it sits on with the teeth it touches, an implant by its place in
    dental-ct's table with its length and diameter, their units and what they are, a crown tip's distance to its jaw's
    occlusal plane with its sign's meaning, and its draft list empty: «немає затверджених правил», no entry; no point
    by its coordinates."""
    from dentalcase import lenses

    case_dir = _pristine(demo, tmp_path / "case")
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "prosthodontics")
        doc = case.load(case_dir / "case.json")
    finally:
        served.close()
    assert report["errors"] == [] and report["lens_options"] == ["", *lenses.LENS_IDS]
    assert "prosthodontics" in lenses.LENS_IDS
    view = lenses.view(doc, "prosthodontics")
    pane, pane_en = _flat(report["lens_pane"]), _flat(report["lens_pane_en"])
    assert pane.startswith(f"{_word('lens_prosthodontics')} {_word('not_validated_notice')}")
    for q in view["questions"]:
        assert _word(q["term"]) in pane and _word(q["term"], "en") in pane_en, q["id"]
        for r in q["not_assessed"]:
            assert _word("lens_reason_" + r["reason"]) in pane, (q["id"], r["reason"])
            assert all(c in pane for c in r["codes"]), (q["id"], r["codes"])
            if r.get("held"):
                assert f"{_word('lens_values_held')}: {r['held']}" in pane, q["id"]
            if r.get("held_not_given"):
                assert f"{_word('lens_not_given_held')}: {r['held_not_given']}" in pane, q["id"]
    nv = [c for x in view["questions"] for r in x["not_assessed"] if r["reason"] == "not_in_v1" for c in r["codes"]]
    assert set(nv) == {"abutments_not_named", "interalveolar_distance", "prosthesis_target_state"}
    for c in nv:
        assert f"{_word('lens_reason_not_in_v1')} {_word('lens_nv_' + c)} {c}" in pane, c
        assert f"{_word('lens_reason_not_in_v1', 'en')} {_word('lens_nv_' + c, 'en')} {c}" in pane_en, c
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    p1 = next(x for x in view["questions"] if x["id"] == "P-1")
    shown = [by_id[i] for i in p1["findings"]]
    crowns = [f for f in shown if f["quantity"] == "restoration:crown" and f["entity"]["kind"] == "tooth"]
    assert crowns and all(" ".join([f"fdi={f['entity']['fdi']} restoration:crown true", *f["source_status"]]) in pane
                          for f in crowns)
    for q, basis in (("length_mm", "extent_along_its_principal_axis"), ("diameter_mm", "cylinder_of_its_volume_and_length")):
        values = [f for f in shown if f["quantity"] == f"restoration:implant:{q}"]
        assert values and all(f"restorations restoration:implant:{q} {_js(f['value'])} mm implant=" in pane
                              and f"basis={basis}" in pane for f in values), q
    p2 = next(x for x in view["questions"] if x["id"] == "P-2")
    tips = [by_id[i] for i in p2["findings"] if by_id[i]["quantity"] == "tooth:tip_to_occlusal_plane_mm"]
    assert tips and all(f"fdi={f['entity']['fdi']} tooth:tip_to_occlusal_plane_mm {_js(f['value'])} mm" in pane
                        for f in tips)
    assert "sign=positive_beyond_the_plane_towards_the_opposing_jaw" in pane
    assert report["lens_parts"]["lens-no-rules"] == _word("lens_rules_none_approved")
    assert view["problems"]["items"] == [] and report["lens_parts"]["lens-entries"] is None
    assert "[object" not in pane and not re.search(r"\[-?\d+\.\d+, ?-?\d+\.\d+", pane)
    assert not re.search(r"-?\d+\.\d+_+-?\d+\.\d+", pane)


def test_the_endodontic_lens_shows_the_inputs_of_a_tooths_treatment_in_glossary_words_and_diagnoses_nothing(demo,
                                                                                                           tmp_path):
    """Lens 6 (Д-235, Д-236): the endodontic and restorative lens is offered and chosen, and shows each of its seven
    questions in both languages, each reason with its codes and what it holds back - what the lens cannot assess said
    as not in this version in the glossary's words beside its code (caries, a crown's visible defects, the number of
    canals, the working length) -, the inventory of teeth as lens 1 gives it (each tooth by its module's number and
    state), a crown by the tooth it sits on, each tooth's root length - one per tooth, from the mean of its apices -
    with what it is and its apex given or not - never its coordinates -, what dental-ct writes no entry for said with its code (no root filling found, no pulp in its label
    map, no sign near the apex), and its draft list empty: «немає затверджених правил», no entry."""
    from dentalcase import lenses

    case_dir = _pristine(demo, tmp_path / "case")
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "endodontics")
        doc = case.load(case_dir / "case.json")
    finally:
        served.close()
    assert report["errors"] == [] and report["lens_options"] == ["", *lenses.LENS_IDS]
    assert "endodontics" in lenses.LENS_IDS
    view = lenses.view(doc, "endodontics")
    pane, pane_en = _flat(report["lens_pane"]), _flat(report["lens_pane_en"])
    assert pane.startswith(f"{_word('lens_endodontics')} {_word('not_validated_notice')}")
    for q in view["questions"]:
        assert _word(q["term"]) in pane and _word(q["term"], "en") in pane_en, q["id"]
        for r in q["not_assessed"]:
            assert _word("lens_reason_" + r["reason"]) in pane, (q["id"], r["reason"])
            assert all(c in pane for c in r["codes"]), (q["id"], r["codes"])
            if r.get("held"):
                assert f"{_word('lens_values_held')}: {r['held']}" in pane, q["id"]
            if r.get("held_not_given"):
                assert f"{_word('lens_not_given_held')}: {r['held_not_given']}" in pane, q["id"]
    nv = [c for x in view["questions"] for r in x["not_assessed"] if r["reason"] == "not_in_v1" for c in r["codes"]]
    assert set(nv) == {"caries_not_detected", "crown_defects_not_given", "canal_count", "working_length"}
    for c in nv:
        assert f"{_word('lens_reason_not_in_v1')} {_word('lens_nv_' + c)} {c}" in pane, c
        assert f"{_word('lens_reason_not_in_v1', 'en')} {_word('lens_nv_' + c, 'en')} {c}" in pane_en, c
    # the inventory of teeth as lens 1 gives it: each tooth by its module's number and state
    inv = next(x for x in view["questions"] if x["id"] == "E-1")["inventory"]
    assert inv == next(x for x in lenses.view(doc, "orthodontics")["questions"] if x["id"] == "O-16")["inventory"]
    present = [r for r in inv["teeth"] if r["state"] == "present" and r["fdi"] is not None]
    assert present and all(f"{r['result_id']} fdi={r['fdi']} {_word('lens_inventory_present')}" in pane and
                           f"{r['result_id']} fdi={r['fdi']} {_word('lens_inventory_present', 'en')}" in pane_en
                           for r in present)
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    e2 = next(x for x in view["questions"] if x["id"] == "E-2")
    crowns = [by_id[i] for i in e2["findings"] if by_id[i]["quantity"] == "restoration:crown"
              and by_id[i]["entity"]["kind"] == "tooth"]
    assert crowns and all(" ".join([f"fdi={f['entity']['fdi']} restoration:crown true", *f["source_status"]]) in pane
                          for f in crowns)
    e6 = next(x for x in view["questions"] if x["id"] == "E-6")
    lengths = [by_id[i] for i in e6["findings"] if by_id[i]["quantity"] == "tooth:root_length_mm"]
    assert lengths and all(f"fdi={f['entity']['fdi']} tooth:root_length_mm {_js(f['value'])} mm" in pane
                           for f in lengths)
    assert "basis=apex_to_cej_along_the_axis" in pane
    apices = [by_id[i] for i in e6["findings"] if by_id[i]["quantity"] == "tooth:apex"]
    assert apices and all(f"fdi={f['entity']['fdi']} tooth:apex true" in pane for f in apices)
    # what dental-ct writes no entry for: said with its code, never as a negative finding
    for code in ("root_filling=no_entry", "pulp=no_entry", "periapical=no_entry"):
        assert code in pane, code
    assert report["lens_parts"]["lens-no-rules"] == _word("lens_rules_none_approved")
    assert view["problems"]["items"] == [] and report["lens_parts"]["lens-entries"] is None
    assert "[object" not in pane and not re.search(r"\[-?\d+\.\d+, ?-?\d+\.\d+", pane)
    assert not re.search(r"-?\d+\.\d+_+-?\d+\.\d+", pane)


def test_the_endodontic_lens_shows_dental_cts_experimental_signs_only_as_such_and_a_post_not_told_apart(tmp_path):
    """Lens 6 on dental-ct's own analysis of its phantom with the pulp labelled, in research mode (the fixture
    `dental-ct/pulp/research/analysis.json`), with a filling dental-ct finds in 11's root and a darker zone it finds at
    12 and dense material it finds in 14's crown, as its code writes them (R6-11, RC6-04, H05): the page shows each
    pulp's volume with what it is, whether it found the pulp and the sign near the apex each with `sign=experimental` -
    never a lesion -, the filling's kind in the restorations and the endodontic question with dental-ct's own limit (a
    post is not told apart), the crown's dense material said as what dental-ct's rule decided - less than its minimum
    of it in the root - and that a root filling under that minimum is not excluded (never «no root filling»), the
    filling's extent and end with what each is, a canal's end below the resolution said with its reasons and with what it may
    be (an end at or past the mean apex), and a tooth's apex with the count of the apices it is the mean of - never a
    coordinate."""
    from dentalcase import lenses

    fixtures = tmp_path / "fixtures"
    shutil.copytree(synthetic.FIXTURES, fixtures)
    analysis = json.loads((synthetic.FIXTURES / "dental-ct/pulp/research/analysis.json").read_text(encoding="utf-8"))
    analysis["teeth"]["11"]["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 9.4,
                                               "closest_to_apex_mm": 1.2}
    analysis["teeth"]["12"]["periapical"] = {"relative_drop": 0.62}
    analysis["teeth"]["14"]["root_filling"] = {"kind": "dense material in the crown (restoration)", "volume_mm3": 3.2}
    (fixtures / "dental-ct/small_field/analysis.json").write_text(json.dumps(analysis, indent=1), encoding="utf-8")
    case_dir = tmp_path / "case"
    doc = synthetic.make_case(case_dir, ("cbct",), fixtures=fixtures, ct="small_field")
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "endodontics")
    finally:
        served.close()
    assert report["errors"] == []
    view = lenses.view(doc, "endodontics")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    pane = _flat(report["lens_pane"])

    def row(f):
        value = "true" if f["value"] is True else f"{_js(f['value'])} {f['unit']}" if f["unit"] else str(f["value"])
        return " ".join([f"fdi={f['entity']['fdi']} {f['quantity']} {value}", *f["source_status"]])

    qs = {x["id"]: x for x in view["questions"]}
    shown = {qid: [by_id[i] for i in x["findings"]] for qid, x in qs.items()}
    sign = [f for f in shown["E-7"] if f["quantity"] == "periapical:relative_drop"]
    assert [row(f) for f in sign] == ["fdi=12 periapical:relative_drop 0.62 ratio "
                                      "basis=bone_shell_median_less_apex_zone_mean_over_bone_less_soft_tissue "
                                      "sign=experimental"]
    found = [f for f in shown["E-5"] if f["quantity"] == "pulp:detected"]
    assert found and all(row(f) == f"fdi={f['entity']['fdi']} pulp:detected true sign=experimental" for f in found)
    volumes = [f for f in shown["E-5"] if f["quantity"] == "pulp:volume_mm3"]
    assert volumes and all("basis=its_pulp_labels_voxels" in row(f) for f in volumes)
    kind = sorted((f for f in shown["E-3"] if f["quantity"] == "root_filling"), key=lambda f: f["entity"]["fdi"])
    assert [row(f) for f in kind] == ["fdi=11 root_filling root canal filling suspected "
                                      "limit=post_not_told_apart_from_filling",
                                      "fdi=14 root_filling dense material in the crown (restoration) "
                                      "basis=less_than_root_min_mm3_of_it_below_the_crown_root_boundary "
                                      "limit=a_root_filling_under_root_min_mm3_not_excluded"]
    assert all(f["finding_id"] in qs["E-2"]["findings"] for f in kind)
    measures = [f for f in shown["E-3"] if f["quantity"].startswith("root_filling:")]
    assert len(measures) == 2 and all("basis=" in row(f) and "limit=post_not_told_apart_from_filling" in row(f)
                                      for f in measures)
    apices = [f for f in shown["E-6"] if f["quantity"] == "tooth:apex"]
    assert apices and all(
        row(f) == f"fdi={f['entity']['fdi']} tooth:apex true apices={len(analysis['teeth'][str(f['entity']['fdi'])]['apices'])}"
        for f in apices)
    for f in sign + found + volumes + kind + measures + apices:
        assert row(f) in pane, row(f)
    assert "canal_end_to_apex_mm=below_resolution" in pane
    assert "canal_end=below_resolution_includes_at_or_past_the_mean_apex" in pane          # RC6-04
    assert "lesion" not in pane.lower() and "уражен" not in pane
    assert "[object" not in pane and not re.search(r"\[-?\d+\.\d+, ?-?\d+\.\d+", pane)


def test_the_surgery_lens_shows_the_inputs_of_impacted_teeth_and_third_molars_and_the_canals_words(demo, tmp_path):
    """Lens 7 (Д-257, Д-258): the oral surgery lens is offered and chosen, and shows each of its six questions in both
    languages - the question of the roots and the canal with the brief's words beside it, not for planning surgical
    guides (brief 5.7) -, each reason with its codes and what it holds back, what the lens cannot assess said as not in
    this version in the glossary's words beside its code (the class against the ramus, a root's shape, pathology around
    a tooth, an extraction's difficulty), the inventory of teeth as lens 1 gives it, a third molar's angle against its
    second molar with what it is and the tooth it is measured against, the third molars dental-ct says absent, each
    root's distance to the canal or the sinus with its unit, a tooth outside dental-ct's scope said with its code, and
    its draft list empty: «немає затверджених правил», no entry. No impaction, no lesion, no coordinate."""
    from dentalcase import lenses

    case_dir = _pristine(demo, tmp_path / "case")
    served = Served(case_dir, roles.Actor("clinician", "dr-demo"))
    try:
        report = _check(served.url, tmp_path / "shots", "--lens", "surgery")
        doc = case.load(case_dir / "case.json")
    finally:
        served.close()
    assert report["errors"] == [] and report["lens_options"] == ["", *lenses.LENS_IDS]
    assert "surgery" in lenses.LENS_IDS
    view = lenses.view(doc, "surgery")
    pane, pane_en = _flat(report["lens_pane"]), _flat(report["lens_pane_en"])
    assert pane.startswith(f"{_word('lens_surgery')} {_word('not_validated_notice')}")
    for q in view["questions"]:
        assert _word(q["term"]) in pane and _word(q["term"], "en") in pane_en, q["id"]
        for r in q["not_assessed"]:
            assert _word("lens_reason_" + r["reason"]) in pane, (q["id"], r["reason"])
            assert all(c in pane for c in r["codes"]), (q["id"], r["codes"])
            if r.get("held"):
                assert f"{_word('lens_values_held')}: {r['held']}" in pane, q["id"]
            if r.get("held_not_given"):
                assert f"{_word('lens_not_given_held')}: {r['held_not_given']}" in pane, q["id"]
    # the canal's words beside the question that shows a distance to it, in both languages
    assert "не для проєктування хірургічних шаблонів" in _word("lens_q_roots_canal_sinus")
    assert "not for planning surgical guides" in _word("lens_q_roots_canal_sinus", "en")
    nv = [c for x in view["questions"] for r in x["not_assessed"] if r["reason"] == "not_in_v1" for c in r["codes"]]
    assert set(nv) == {"pell_gregory_ramus_class", "root_shape_not_given", "pathology_around_teeth_not_given",
                       "extraction_difficulty_not_given", "canal_uncertainty_band_not_given"}
    for c in nv:
        assert f"{_word('lens_reason_not_in_v1')} {_word('lens_nv_' + c)} {c}" in pane, c
        assert f"{_word('lens_reason_not_in_v1', 'en')} {_word('lens_nv_' + c, 'en')} {c}" in pane_en, c
    inv = next(x for x in view["questions"] if x["id"] == "S-1")["inventory"]
    assert inv == next(x for x in lenses.view(doc, "orthodontics")["questions"] if x["id"] == "O-16")["inventory"]
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    qs = {x["id"]: x for x in view["questions"]}
    angles = [by_id[i] for i in qs["S-3"]["findings"] if by_id[i]["quantity"] == "eruption:winter_angle_deg"]
    assert angles and all(" ".join([f"fdi={f['entity']['fdi']} eruption:winter_angle_deg {_js(f['value'])} deg",
                                    *f["source_status"]]) in pane for f in angles)
    assert all(f"measured_against={f['entity']['fdi'] - 1}" in f["source_status"] for f in angles)
    absent = [by_id[i] for i in qs["S-3"]["findings"] if by_id[i]["quantity"] == "inventory:third_molar_absent"]
    assert absent and all(f"fdi={f['entity']['fdi']} inventory:third_molar_absent true" in pane for f in absent)
    canal = [by_id[i] for i in qs["S-4"]["findings"] if by_id[i]["quantity"].startswith(("root_to_canal:", "root_to_sinus:"))]
    assert canal and all(f"fdi={f['entity']['fdi']} {f['quantity']} {_js(f['value'])} mm" in pane for f in canal)
    assert any(c.startswith("sinus_canal.") and c.endswith("=no_entry")
               for r in qs["S-4"]["not_assessed"] for c in r["codes"])
    assert report["lens_parts"]["lens-no-rules"] == _word("lens_rules_none_approved")
    assert view["problems"]["items"] == [] and report["lens_parts"]["lens-entries"] is None
    # a lesion is named only where the lens says it cannot assess one (S-6's words), never as a finding - in both
    # languages (R7-08)
    rest, rest_en = pane, pane_en
    for c in nv:
        rest, rest_en = rest.replace(_word("lens_nv_" + c), ""), rest_en.replace(_word("lens_nv_" + c, "en"), "")
    assert "уражен" in pane and "уражен" not in rest and "lesion" in pane_en and "lesion" not in rest_en.lower()
    assert "[object" not in pane and not re.search(r"\[-?\d+\.\d+, ?-?\d+\.\d+", pane)
    assert not re.search(r"-?\d+\.\d+_+-?\d+\.\d+", pane)
