"""The viewer in a headless browser (PLT-VIEW-01…03, PLT-REV-01, PLT-REV-02; gate 3): on the demo case the modules
made (`packages/dental-case/scripts/make_demo_case.py`) served by `dentalcase serve`, the page draws the surfaces the
server's scene lists and nothing else, every request goes to the server, the caveats of the drawn CBCT are on the
screen in the module's own words, the evidence comes before the answers, a decision reaches the journal, the module's
report opens without a script; on a case without 3D data the page shows the schema.

Skipped where no Python with Playwright or no Chrome is found (`VIEWER_BROWSER_PYTHON`, `VIEWER_CHROME`); the made
scans of `DENTAL_CASE_PHASE2_CACHE` are reused when present (the demo case is made anew each time)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from dentalcase import capabilities, case, review, roles, scene, serve, synthetic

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


def _word(term: str) -> str:
    return next(t["uk"] for t in capabilities.glossary()["terms"] if t["id"] == term)


def _flat(text: str) -> str:
    return " ".join(text.split())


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
    def __init__(self, case_dir: Path, actor: roles.Actor):
        self.server = serve.CaseServer(case_dir, APP / "web", [actor])
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = self.server.urls()[0][1]

    def close(self):
        self.server.shutdown()


@pytest.fixture(scope="module")
def demo(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("demo")
    cache = os.environ.get("DENTAL_CASE_PHASE2_CACHE")
    args = [sys.executable, str(REPO / "packages" / "dental-case" / "scripts" / "make_demo_case.py"), str(out)]
    if cache and (Path(cache) / "scans" / "made.json").is_file():
        args += ["--scans", str(Path(cache) / "scans")]
    subprocess.run(args, check=True, capture_output=True, timeout=3000)
    return out / "case"


def test_the_viewer_draws_the_scene_shows_the_caveats_and_takes_one_decision(demo, tmp_path):
    clinician = roles.Actor("clinician", "dr-demo")
    served = Served(demo, clinician)
    try:
        doc = case.load(demo / "case.json")
        sc = scene.scene(doc, None, served.server.params)
        report = _check(served.url, tmp_path / "shots", "--decide")
    finally:
        served.close()
    port = served.server.port
    # every request to the server it came from, and the token gone from the address bar
    assert {u.split("/")[2] for u in report["requests"]} == {f"127.0.0.1:{port}"}
    assert "#token=" not in report["address_after_start"] and report["errors"] == []
    # the surfaces the scene lists - the patient frame's CBCT only - and nothing else
    assert sc["state"] == "patient_frame"
    assert report["drawn"] == sum(len(layer["surfaces"]) for layer in sc["layers"]) > 0
    surfaces = [u for u in report["requests"] if "/api/views/" in u and not u.endswith("/ticket")]
    drawn_ids = {s["view_id"] for layer in sc["layers"] for s in layer["surfaces"]}
    assert {u.rsplit("/", 1)[1] for u in surfaces} == drawn_ids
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
    assert _word("viewer_banner") in report["banner"]
    # the evidence first, then the platform's outcome, then the answers; one decision in the journal
    heads = report["evidence_heads"]
    assert heads[:2] == [_word("viewer_evidence"), _word("viewer_platform_outcome")]
    a, b, c = report["evidence_order"]
    assert 0 <= a < b < c
    assert report["decision_message"].startswith(_word("viewer_recorded"))
    entries = review.read(demo)
    assert len(entries) == 1 and entries[0]["actor"] == {"role": "clinician", "id": "dr-demo"}
    assert report["decision_item"].startswith("platform:pair_identity:")
    assert _word("answer_" + entries[0]["answer"]) in report["decisions_pane"]
    # the module's report opens as it is, without a script
    assert report["report_h1"].startswith("Аналіз КПКТ") and report["report_scripts"] == 0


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
    assert report["drawn"] == 0 and report["canvas_hidden"] is True and report["errors"] == []
