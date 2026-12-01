"""Phase 3, the files for display (decisions Д-47, Д-48; docs/phase3.md, section 2): what the orchestrator keeps of
dental-ct's runs - its reports and the surfaces of its own `meshes` command - what the builder takes of them, and the
module's words that go with its result. The fused phantom case of phase 2 (phantom_cases.py) is run by the real
dental-ct."""
from __future__ import annotations

import json
import shutil
import struct

import pytest

from dentalcase import build, case, manifest, orchestrate, views

from phantom_cases import CT, STUDY


def _analysis(doc: dict) -> dict:
    return next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis"
                and r["study_key"] == CT)


def _stl(structure: str, triangles: int = 1) -> bytes:
    return f"dentalct {structure} SPACE=LPS".encode().ljust(80, b" ") + struct.pack("<I", triangles) \
        + b"\0" * (50 * triangles)


def test_the_cbct_step_keeps_its_report_and_the_surfaces_dental_ct_wrote(fused):
    case_dir, doc = fused
    analysis = _analysis(doc)
    own = [v for v in doc["views"] if v["result_id"] == analysis["result_id"]]
    surfaces = {v["structure"]: v for v in own if v["role"] == "surface"}
    reports = [v for v in own if v["role"] == "report"]
    assert len(reports) == 1 and reports[0]["structure"] is None and reports[0]["frame_id"] is None
    # what dental-ct's own meshes wrote of its phantom: the jaws, the sinuses, the pharynx, restorations and the teeth
    assert {"maxilla", "mandible", "sinus_left", "sinus_right", "pharynx"} <= set(surfaces)
    assert any(s.startswith("tooth_") for s in surfaces)
    assert not any("canal" in s or s == "mental_foramen" for s in surfaces)       # R-SEG-13: never a canal surface
    for v in own:
        assert v["accepted"] and v["problem"] is None and v["study_key"] == CT
        assert (case_dir / v["path"]).is_file()
        if v["role"] == "surface":
            assert v["frame_id"] == f"study:{CT}" and v["path"].endswith(f"-surface-{v['structure']}.stl")
    # every fusion keeps its own report, and no surface
    fusions = [r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_fusion"]
    assert fusions
    for f in fusions:
        assert [v["role"] for v in doc["views"] if v["result_id"] == f["result_id"]] == ["report"]
    assert [v["view_id"] for v in doc["views"]] == [f"v{n}" for n in range(1, len(doc["views"]) + 1)]


def test_the_report_sections_of_dental_ct_go_with_its_result_in_its_own_words(fused):
    case_dir, doc = fused
    analysis = _analysis(doc)
    notices = {n["source"]: n for n in analysis["module_notices"]}
    assert "report#not-assessed" in notices and "report#disabled" in notices
    assert notices["report#not-assessed"]["uk"][0] == "Не оцінено"
    assert notices["report#disabled"]["uk"][0].startswith("Вимкнені перевірки")
    assert all(n["en"] == [] for k, n in notices.items() if k.startswith("report#"))   # its report is in Ukrainian
    assert notices["result:research_use_only"]["en"] == ["Research use only"]             # its result's words (Д-63)
    report = next(v for v in doc["views"] if v["result_id"] == analysis["result_id"] and v["role"] == "report")
    sections = [n for n in analysis["module_notices"] if n["source"].startswith("report#")]
    assert sections == views.report_sections((case_dir / report["path"]).read_bytes())


def test_the_mri_findings_carry_their_three_notices_and_both_files_their_intended_use(full_case):
    tmj = next(r for r in full_case["module_results"] if r["accepted"] and r["kind"] == "tmj_findings")
    assert [n["source"] for n in tmj["module_notices"]] == ["result:intended_use", "result:disclaimer",
                                                           "result:out_of_scope_notice", "result:laterality_notice"]
    out_of_scope = tmj["module_notices"][2]
    assert out_of_scope["uk"][0].startswith("Поза межами оцінки модуля") and out_of_scope["en"][0]
    flags = next(r for r in full_case["module_results"] if r["accepted"] and r["kind"] == "tmj_flags")
    assert flags["module_notices"] == [{"source": "result:intended_use", "uk": [],
                                        "en": ["Research use only — not for clinical decision-making"]}]


@pytest.mark.parametrize("raw, structure, problem", [
    (_stl("tooth_36"), "tooth_36", None),
    (_stl("mandible", 3), "mandible", None),
    (_stl("canal_left"), "canal_left", "structure"),            # R-SEG-13: never, even if a file appeared
    (_stl("mental_foramen"), "mental_foramen", "structure"),
    (_stl("tooth_36"), "tooth_37", "header"),                    # the file names another structure
    (_stl("hyoid"), "hyoid", "structure"),                       # a name dental-ct gives no surface
    (_stl("tooth_36")[:-1], "tooth_36", "size"),
    (_stl("tooth_36", 0)[:84], "tooth_36", "size"),
    (b"solid ascii\n", "tooth_36", "header"),
])
def test_a_surface_is_taken_only_as_dental_ct_writes_it(raw, structure, problem):
    assert views.surface_problem(raw, structure) == problem


@pytest.mark.parametrize("raw, problem", [
    (b"<!DOCTYPE html><html><body><h2 id='not-assessed'>x</h2></body></html>", None),
    (b"<!doctype html><script>alert(1)</script>", "active_content"),
    (b"<!doctype html><iframe src='x'></iframe>", "active_content"),
    (b"<!doctype html><link rel='stylesheet' href='https://example.invalid/a.css'>", "active_content"),
    (b"<!doctype html><style>@import url(x)</style>", "active_content"),
    (b"<!doctype html><a href='javascript:x'>a</a>", "active_content"),
    (b"<!doctype html><meta http-equiv='refresh' content='0;url=x'>", "active_content"),
    (b"just text", "not_html"),
    (b"\xff\xfe<html>", "not_text"),
])
def test_a_report_is_taken_only_without_active_content(raw, problem):
    assert views.report_problem(raw) == problem


def test_a_view_changed_after_the_run_is_listed_never_shown_and_the_step_runs_again(fused, tmp_path):
    case_dir = tmp_path / "case"
    shutil.copytree(fused[0], case_dir, symlinks=True)
    doc = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    analysis = _analysis(doc)
    report = next(v for v in doc["views"] if v["result_id"] == analysis["result_id"] and v["role"] == "report")
    tooth = next(v for v in doc["views"] if v["result_id"] == analysis["result_id"] and v["role"] == "surface")
    raw = (case_dir / report["path"]).read_bytes()
    (case_dir / report["path"]).write_bytes(raw.replace(b"<body>", b"<body><script>x()</script>", 1))
    (case_dir / tooth["path"]).write_bytes(_stl("canal_left"))
    assert sorted(build.changed_inputs(case_dir, doc)) == sorted([report["path"], tooth["path"]])
    again = build.build(manifest.compose(case_dir), case_dir)
    by_path = {v["path"]: v for v in again["views"]}
    assert (by_path[report["path"]]["accepted"], by_path[report["path"]]["problem"]) == (False, "active_content")
    assert (by_path[tooth["path"]]["accepted"], by_path[tooth["path"]]["problem"]) == (False, "header")
    # the report's words come only from a report the platform takes; the result's own stay (Д-63)
    assert [n["source"] for n in _analysis(again)["module_notices"]] == ["result:research_use_only"]
    # the orchestrator finds its kept views changed: the step runs again
    step = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["step"] == f"{CT}/dental-ct")
    assert not orchestrate._holds(case_dir, orchestrate._view_files(step))


def test_the_parser_holds_the_views_to_their_results(fused):
    _, doc = fused
    analysis = _analysis(doc)

    def broken(edit) -> list[str]:
        d = json.loads(json.dumps(doc))
        edit(d)
        return case.problems(d, derived=False)

    surface = next(i for i, v in enumerate(doc["views"]) if v["role"] == "surface")
    report = next(i for i, v in enumerate(doc["views"]) if v["role"] == "report")
    fusion = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_fusion")
    assert broken(lambda d: d["views"][surface].update(view_id="v999"))
    assert broken(lambda d: d["views"][surface].update(result_id=fusion["result_id"]))
    assert broken(lambda d: d["views"][surface].update(frame_id=f"study:{STUDY['right']}"))
    assert broken(lambda d: d["views"][surface].update(structure="tooth_99"))
    assert broken(lambda d: d["views"][surface].update(accepted=False))         # refused without a problem
    assert broken(lambda d: (d["views"][report].update(structure="mandible"),
                             d["null_reasons"].pop(f"/views/{report}/structure")))
    assert broken(lambda d: (d["views"][report].update(problem="size"), d["views"][report].update(accepted=False),
                             d["null_reasons"].pop(f"/views/{report}/problem")))   # a surface's problem on a report
    assert not broken(lambda d: None)
    assert analysis["result_id"] in {v["result_id"] for v in doc["views"]}


def test_a_surfaces_command_that_dental_ct_ends_with_an_error_fails_no_step(tmp_path):
    from test_orchestrate import CLINICIAN, FakeModules, ct_parts, fake_env, states, take_in

    case_dir = take_in(tmp_path, {**ct_parts()})
    fake = FakeModules(fail=("meshes",))
    doc = orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert fake.subcommands() == ["confirm-age", "analyze", "meshes"]
    assert states(case_dir)[f"{CT}/dental-ct"] == ("done", [])
    assert any(r["kind"] == "cbct_analysis" for r in doc["module_results"] if r["accepted"])
    assert [v for v in doc["views"] if v["role"] == "surface"] == []
