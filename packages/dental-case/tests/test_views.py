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


def test_a_report_line_with_a_date_or_a_long_number_is_redacted():
    """The report's words reach the case document screened as every module's words are (Д-63)."""
    html = ("<!doctype html><html><body><h2 id='not-assessed'>Не оцінено</h2><p>знімок від 2091-03-04</p>"
            "<p>картка 1234567</p><table><tr><td>зуб 16</td><td>ЕЦМ не знайдено</td></tr></table>"
            "<h2 id='other'>Інше</h2><p>не береться</p></body></html>").encode("utf-8")
    assert views.report_sections(html) == [{"source": "report#not-assessed", "en": [],
                                            "uk": ["Не оцінено", "redacted", "redacted", "зуб 16 · ЕЦМ не знайдено"]}]


def test_dental_cts_report_banners_disclaimers_and_warnings_travel_with_it(fused):
    """The review of 01.12 (finding 5; Д-70): the report's banners, disclaimers and warnings (by their class), each a
    line - a `<br>` a new one - screened as every module's words, before its caveat sections."""
    html = ("<!doctype html><html><body><div class='banner'>Research use only.<br>Режим «дослідження»</div>"
            "<p class='disc'>Інструмент підтримки рішень</p><div class='banner wide'>Перша версія <b>без</b> інтервалів"
            "</div><p class='warn'>скан від 2091-03-04 може бути віддзеркалений</p><p class='other'>не береться</p>"
            "<div class='disc'>Не замінює <div>перегляду</div> зрізів</div>"
            "<h2 id='not-assessed'>Не оцінено</h2><p>зуб 16</p></body></html>").encode("utf-8")
    assert views.report_sections(html) == [
        {"source": "report#banners", "uk": ["Research use only.", "Режим «дослідження»", "Перша версія без інтервалів"],
         "en": []},
        {"source": "report#disclaimers", "uk": ["Інструмент підтримки рішень", "Не замінює перегляду зрізів"],
         "en": []},                                    # an element of the block's own tag inside it ends nothing
        {"source": "report#warnings", "uk": ["redacted"], "en": []},
        {"source": "report#not-assessed", "uk": ["Не оцінено", "зуб 16"], "en": []}]
    # dental-ct's own report of the phantom it analysed: its banners and disclaimers reach the analysis's words
    _, doc = fused
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis"
              and any(v["result_id"] == r["result_id"] and v["role"] == "report" for v in doc["views"]))
    sources = [n["source"] for n in ct["module_notices"]]
    assert "report#banners" in sources and "report#disclaimers" in sources
    assert sources.index("report#banners") < sources.index("report#not-assessed")


def test_the_mri_findings_carry_their_three_notices_and_both_files_their_intended_use(full_case):
    tmj = next(r for r in full_case["module_results"] if r["accepted"] and r["kind"] == "tmj_findings")
    assert [n["source"] for n in tmj["module_notices"]] == ["result:intended_use", "result:disclaimer",
                                                           "result:out_of_scope_notice", "result:laterality_notice",
                                                           "result:red_flags_assessed"]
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
    # the re-check of 01.12: anything that would load from elsewhere or run, however written
    (b"<!doctype html><img src='https://example.invalid/a.png'>", "active_content"),
    (b"<!doctype html><img src=x onerror=alert(1)>", "active_content"),
    (b"<!doctype html><form action='https://example.invalid/'></form>", "active_content"),
    (b"<!doctype html><div style=\"background:url(https://example.invalid/a.png)\">x</div>", "active_content"),
    (b"<!doctype html><div style='background:url(//example.invalid/a.png)'>x</div>", "active_content"),
    (b"<!doctype html><img srcset='//example.invalid/a.png 2x'>", "active_content"),
    (b"<!doctype html><video poster='http://example.invalid/p.png'></video>", "active_content"),
    (b"<!doctype html><base href='https://example.invalid/'>", "active_content"),
    (b"<!doctype html><svg><image href='https://example.invalid/a.png'/></svg>", "active_content"),
    (b"<!doctype html><a href='//example.invalid/'>x</a>", "active_content"),
    # what a report of its own may hold: an inline image, an anchor of its own page, words like "onboarding"
    (b"<!doctype html><img src='data:image/png;base64,AAAA'><div style='background:url(data:image/png;base64,AA)'>"
     b"</div><a href='#t16'>16</a><p>onboarding url(not css)</p>", None),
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
    # the orchestrator finds its kept views changed: the step is not kept, it runs again
    step = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["step"] == f"{CT}/dental-ct")
    assert not orchestrate._holds(case_dir, orchestrate._view_files(step))
    planned = {**json.loads(json.dumps(step)), "state": "queued"}
    assert orchestrate._keep(case_dir, [planned], {step["step"]: step}, []) == [planned]


def test_the_orchestrator_names_a_surface_by_its_header_and_takes_no_double(tmp_path):
    """Д-58: a surface is the structure its header names (a study key may hold an underscore, so a file name cannot be
    split); a file whose header is not dental-ct's is no surface; two files naming one structure are taken neither."""
    case_dir = tmp_path / "case"
    step = {"study_key": "cbct-a_b", "module": "dental-ct", "partner": None}
    work = orchestrate._work(case_dir, step)
    (work / "surfaces").mkdir(parents=True)
    (work / "out").mkdir(parents=True)
    (work / "out" / "x_report.html").write_bytes(b"<!doctype html><title>r</title>")
    (work / "surfaces" / "cbct-a_b_tooth_36.stl").write_bytes(_stl("mandible"))      # its header names the jaw
    (work / "surfaces" / "a.stl").write_bytes(_stl("tooth_11"))
    (work / "surfaces" / "b.stl").write_bytes(_stl("tooth_11"))                      # one structure twice
    (work / "surfaces" / "c.stl").write_bytes(b"solid ascii\n" + b"\0" * 100)        # no header of dental-ct
    out = orchestrate._collect_views(case_dir, step, "views/cbct-a_b/dental-ct-run-1")
    assert [(v["role"], v["structure"]) for v in out] == [("report", None), ("surface", "mandible")]
    assert out[1]["path"] == "views/cbct-a_b/dental-ct-run-1-surface-mandible.stl"
    assert (case_dir / out[1]["path"]).read_bytes() == _stl("mandible")


def test_the_parser_holds_the_views_to_their_results(fused):
    _, doc = fused
    analysis = _analysis(doc)

    def broken(edit) -> list[str]:
        d = json.loads(json.dumps(doc))
        edit(d)
        return case.problems(d, derived=False)

    def says(edit, words: str) -> bool:
        return any(words in p for p in broken(edit))

    surface = next(i for i, v in enumerate(doc["views"]) if v["role"] == "surface")
    report = next(i for i, v in enumerate(doc["views"]) if v["role"] == "report")
    fusion = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_fusion")
    of_result = "not of a dental-ct result of its study that is taken or withdrawn"
    assert says(lambda d: d["views"][surface].update(view_id="v999"), "numbered v1, v2")
    assert says(lambda d: d["views"][surface].update(result_id=fusion["result_id"]), "not named after its result")
    assert says(lambda d: d["views"][surface].update(frame_id=f"study:{STUDY['right']}"), "its CBCT study's frame")
    assert says(lambda d: d["views"][surface].update(structure="tooth_99"), "a surface names its structure")
    assert says(lambda d: d["views"][surface].update(accepted=False), "shown exactly when")   # refused, no problem
    assert says(lambda d: (d["views"][report].update(structure="mandible"),
                           d["null_reasons"].pop(f"/views/{report}/structure")), "a report has no structure")
    assert says(lambda d: (d["views"][report].update(problem="size"), d["views"][report].update(accepted=False),
                           d["null_reasons"].pop(f"/views/{report}/problem")), "shown exactly when")
    i = doc["module_results"].index(analysis)
    assert says(lambda d: d["module_results"][i].update(accepted=False), of_result)         # its result not taken
    # a result the clinician decided not to use keeps its views (Д-71)
    assert not says(lambda d: d["module_results"][i].update(
        accepted=False, rejection={"code": "rejected_by_clinician", "codes": ["decision=d1"]}), of_result)
    assert says(lambda d: d["module_results"][i].update(module="dental-seg"), of_result)    # of another module
    assert says(lambda d: d["views"][surface].update(study_key=STUDY["right"]), of_result)  # of another study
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


def test_a_run_state_whose_views_are_not_named_after_their_output_is_refused(fused, tmp_path):
    """The manifest reads only views the orchestrator names after their output (`_views_ok`): of another study or run,
    a report with a structure, a path twice, a hash that is not one."""
    case_dir = tmp_path / "case"
    shutil.copytree(fused[0], case_dir, symlinks=True)
    raw = (case_dir / "run_state.json").read_text(encoding="utf-8")
    case_id = json.loads(raw)["case_id"]
    assert manifest.read_state(case_dir, case_id) is not None

    def edited(edit):
        state = json.loads(raw)
        step = next(s for s in state["steps"] if s["step"] == f"{CT}/dental-ct")
        out = next(o for o in step["outputs"] if o.get("views"))
        edit(out["views"])
        (case_dir / "run_state.json").write_text(json.dumps(state), encoding="utf-8")

    surface = lambda vs: next(v for v in vs if v["role"] == "surface")
    report = lambda vs: next(v for v in vs if v["role"] == "report")
    for edit in (lambda vs: surface(vs).update(path=surface(vs)["path"].replace(f"views/{CT}/", "views/cbct-z/")),
                 lambda vs: surface(vs).update(path=surface(vs)["path"].replace("-run-", "-run-9")),
                 lambda vs: report(vs).update(structure="mandible"),
                 lambda vs: vs.append(dict(surface(vs))),
                 lambda vs: surface(vs).update(sha256="x" * 64),
                 lambda vs: surface(vs).update(role="image")):
        edited(edit)
        with pytest.raises(manifest.StateError):
            manifest.read_state(case_dir, case_id)
