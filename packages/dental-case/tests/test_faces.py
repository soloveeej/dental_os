"""Phase 4, the face scan in a case (faces.py; PLT-FACE-01, PLT-FACE-02, PLT-SEC-03; docs/phase4.md; decisions
Д-94…Д-101, Д-112…): dental-face's files through the adapter and the intake, the face study's state and surface, the
registrations with their checks, scales, outcomes and levels, the links, the contradictions, the queue, the review
layer's face pairs, the capability rows, the scene and the parser.

The heads are dental-face's synthetic head showing the teeth of dental-ct's phantom scan, made and registered by
the modules' own commands (phantom_faces.py); the case is the fused phantom case of phase 2. Every bound is a test
value: with the shipped parameters each of these checks is «не оцінено».

The rules the independent review of the phase changed (2026-12-02; its findings R4-01…R4-17) are held here with
the finding named: no check ever calls a face pair consistent and no face scan is geometric (R4-01); a declared
calibration is the clinician's, names its unit and does not stand against the teeth (R4-02); the marked region's
size (R4-03); a face contradiction's sources (R4-04); results that disagree on a state (R4-05); the pseudonym and
the day of a face scan (R4-06); the cycles (R4-07); the scale of a stopped pair (R4-08); a result without its
surface (R4-09); a registration that did not hold (R4-10); a file that contradicts itself (R4-16)."""
from __future__ import annotations

import copy
import hashlib
import http.client
import json
import math
import shutil
import struct
import threading
from urllib.parse import quote

import pytest

from dentalcase import (access_log, adapters, build, capabilities, case, confirmations, faces, frames as FR, intake,
                        manifest, page, params as P, registration, review, roles, scene, serve, views, vocab)

from phantom_cases import CLINICIAN, CT, STUDY, copy_of, rebuild

PACKAGE = __import__("pathlib").Path(__file__).resolve().parents[1]
from phantom_faces import (FACE, FACE_SLIDING, FACE_TEST, PHASE2, WIDE, add_faces, add_wide_scan, checks, codes,
                           face_reg, face_studies, registration_files, sha, truth)

RIGHT_UPPER = {"scan_study": STUDY["right"], "jaw": "upper", "cbct_study": CT}


def _edited(tmp_path, src, edit) -> str:
    doc = json.loads(src.read_text(encoding="utf-8"))
    edit(doc)
    p = tmp_path / "edited.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return str(p)


def decide(case_dir, doc, kind, subject, answer, note=None, params=None):
    review.decide(case_dir, doc, CLINICIAN, kind, subject, answer, note)
    return manifest.refresh(case_dir, params=params)


def link(doc: dict, link_id: str) -> dict:
    return next(x for x in doc["links"] if x["link_id"] == link_id)


def bring(case_dir, inbox, answers=None, day=0, params=None) -> dict:
    """An inbox a test made by hand, brought into the case as `phantom_faces.add_faces` brings a head: the intake,
    the face studies' day declared, the orchestrator run again; the case stored with `params`."""
    from dentalcase import declare, orchestrate

    rep = manifest.report(case_dir)
    intake.intake(inbox, case_dir, {"case_id": rep["case_id"], "synthetic": True, "answers": answers or {}}, CLINICIAN)
    if day is not None:
        keys = [k for k, (m, _) in manifest.study_modalities(case_dir).items() if m == "face_scan"]
        declare.declare(case_dir, CLINICIAN, days_from_anchor={k: day for k in keys})
    orchestrate.run(case_dir, CLINICIAN)
    return manifest.refresh(case_dir, params=params)


def output(doc: dict, name: str) -> dict:
    return next(o for o in doc["outputs"] if o["output_id"] == name)


def pair(doc: dict, state: str, with_study: str) -> dict:
    return {"face_study": face_studies(doc)[state], "with_study": with_study}


@pytest.fixture
def fresh(face_case, tmp_path):
    """A copy of the face case, stored with the test parameters."""
    case_dir = copy_of(face_case, tmp_path)
    return case_dir, manifest.refresh(case_dir, params=FACE_TEST)


@pytest.fixture
def shipped(face_case, tmp_path):
    """A copy of the face case, stored with the shipped parameters."""
    case_dir = copy_of(face_case, tmp_path)
    return case_dir, manifest.refresh(case_dir)


# ------------------------------------------------------------------------------------------------ the adapter
def test_dental_faces_files_are_read_as_written(heads):
    scan = adapters.read("dental-face", heads / "right" / "retractor" / "face_scan.json")
    assert scan.accepted, scan.rejection
    f = scan.fields
    assert (f["kind"], f["format"], f["format_version"]) == ("face_scan", "dental-face/face_scan", "face_scan.v1")
    assert (f["mode"], f["review"], f["synthetic"], f["whole_result_blocked"]) == ("research", "unreviewed", True, False)
    assert f["subject"] == {"pseudonym": "SYNTHPT1", "study_ref": "face-retractor"}
    obs = f["observations"]
    assert obs["face_state"] == "retractor" and obs["scale_declared"] is False
    assert obs["surface_sha256"] == sha(heads / "right" / "retractor" / "face.ply")
    assert views.face_counts((heads / "right" / "retractor" / "face.ply").read_bytes()) == (
        obs["surface_vertices"], obs["surface_triangles"])
    # the scale is the module's own word, never assumed; what it does not assess is said with the result
    assert "scale.status=unverified" in f["module_blocks"] and "scale.status=unverified" in f["contents"]
    assert {"quality.not_assessed=hair_or_beard", "quality.not_assessed=glasses", "quality.not_assessed=eyes_closed",
            "quality.not_assessed=motion", "quality.not_assessed=texture_seams"} <= set(f["module_blocks"])
    sources = {n["source"]: n for n in f["module_notices"]}
    assert set(sources) == {"result:notices", "result:quality_advice"}
    assert any("Масштаб не перевірено" in line for line in sources["result:notices"]["uk"])
    assert f["quality_check"] == "own_rules"
    reg = adapters.read("dental-face", registration_files(heads)["teeth"])
    assert reg.accepted and reg.fields["kind"] == "face_registration" and reg.fields["quality_check"] == "not_applicable"
    written = json.loads(registration_files(heads)["teeth"].read_text())
    assert reg.fields["observations"] == {
        "registration_kind": "face_to_scan", "registered": True, "moving_surface_sha256": obs["surface_sha256"],
        "fixed_sha256": written["fixed"]["mesh_sha256"]}
    g = adapters.geometry("dental-face", registration_files(heads)["teeth"].read_bytes())
    assert g["registered"] and FR.is_rigid(g["matrix"]) and g["scale_estimated"] and g["fit"]["converged"]
    # what the fit was made with travels with it (R4-16): the parameters, the mirror's share, the band of the fit
    assert g["params_sha256"] == written["params_sha256"] and g["mirror"]["ratio"] == written["mirror"]["ratio"]
    assert g["fit"]["band_final"] == written["fit"]["band_final"] > written["fit"]["residual_p95"]
    assert adapters.geometry("dental-face", (heads / "right" / "retractor" / "face_scan.json").read_bytes()) is None
    # a region as marked: its triangles beside the whole surface's and its share of the area (R4-03)
    states = adapters.geometry("dental-face", registration_files(heads)["rest"].read_bytes())
    whole = adapters.read("dental-face", heads / "right" / "retractor" / "face_scan.json").fields["observations"]
    assert states["region"]["surface_triangles"] == whole["surface_triangles"] > states["region"]["triangles"]
    assert 0.03 < states["region"]["area_share"] < 0.15
    # a face scan of the phantom holds no day (the synthetic path); a registered import writes its days (R4-06)
    assert f["module_dates"] == [] and reg.fields["module_dates"] == []


def test_a_face_scans_day_is_the_modules_own_date_compared_with_the_declared_one(heads, tmp_path):
    """dental-face's registered import counts the scan's day from the patient's anchor (the shared ID table); the
    platform reads it as the module's own date - compared with the clinician's declaration, never taken over it."""
    src = heads / "right" / "rest" / "face_scan.json"
    r = adapters.read("dental-face", _edited(tmp_path, src, lambda d: d.update(days_from_anchor=12)))
    assert r.accepted and r.fields["module_dates"] == [{"where": "scan", "days_from_anchor": 12}]
    for bad in (1.5, "12", True, 99999):
        r = adapters.read("dental-face", _edited(tmp_path, src, lambda d, bad=bad: d.update(days_from_anchor=bad)))
        assert not r.accepted and r.rejection["code"] == "schema_invalid"


@pytest.mark.parametrize("study_id", ["face-2090-12", "visit-90-12-01", "face-2090", "scan1234"])
def test_an_id_that_could_spell_a_date_is_refused_as_dental_face_refuses_it(heads, tmp_path, study_id):
    """dental-face's own rule for its ids - one number, of at most three digits (Д-114) - held by the platform too,
    on a file edited by hand (the re-check of phase 4: `face-2090-12` was taken); the id itself is not repeated.
    The ids dental-face writes pass: the synthetic head's, and the tags of the registered import."""
    scan_file, teeth_file = heads / "right" / "rest" / "face_scan.json", registration_files(heads)["teeth"]
    for src, change in ((scan_file, lambda d: d.update(study_id=study_id)),
                        (teeth_file, lambda d: d["moving"].update(study_id=study_id))):
        r = adapters.read("dental-face", _edited(tmp_path, src, change))
        assert not r.accepted and r.rejection == {"code": "identifier_suspect", "codes": ["study_id"]}
    for fine in ("face-rest", "face", "face2", "face999"):
        assert adapters.read("dental-face", _edited(tmp_path, scan_file, lambda d: d.update(study_id=fine))).accepted


def test_who_declared_the_calibration_stays_in_the_modules_file(heads):
    """The person's id is dental-face's record; the case keeps the role (as the review layer's `by`)."""
    r = adapters.read("dental-face", heads / "declared" / "rest" / "face_scan.json")
    assert r.accepted and r.fields["observations"]["scale_declared"] is True
    assert "scale.declared_by.role=clinician" in r.fields["contents"] and "scale.unit=mm" in r.fields["contents"]
    assert "scale.status=declared_calibration" in r.fields["contents"]
    assert "clin-01" not in json.dumps(r.fields)
    assert "scale.status=unverified" not in r.fields["module_blocks"]
    # the same exported file, so the same surface: the declaration changes the result, never the geometry
    assert sha(heads / "declared" / "rest" / "face.ply") == sha(heads / "right" / "rest" / "face.ply")


@pytest.mark.parametrize("edit", [
    lambda d: d["scale"]["declared_by"].update(role="patient"),          # who declares is the clinician alone
    lambda d: d["scale"]["declared_by"].update(role="assistant"),
    lambda d: d["scale"]["declared_by"].update(role="solovei_ivan"),     # nor a word that could be a name (R4-13)
    lambda d: d["scale"].update(unit=None),                              # a calibration without the file's unit
    lambda d: d["scale"].update(unit="cm"),
    lambda d: d["scale"].update(declared_by=None),
    lambda d: d["scale"].update(status="unverified"),                    # unverified, yet with a declarer and a unit
])
def test_a_declaration_the_module_could_not_have_written_is_refused(heads, tmp_path, edit):
    """The review's R4-02, R4-13: a calibration is declared by a clinician and names the unit of the file; a file
    that says otherwise is not dental-face's - the platform's copy of its schema refuses it."""
    r = adapters.read("dental-face", _edited(tmp_path, heads / "declared" / "rest" / "face_scan.json", edit))
    assert not r.accepted and r.rejection["code"] == "schema_invalid"
    assert "solovei" not in json.dumps(r.rejection)


def _mirror_matrix(d):
    d["transform_moving_to_fixed"][0] = [-x for x in d["transform_moving_to_fixed"][0]]


def _costs(given, mirrored, verdict):
    return lambda d: d["mirror"].update(cost_given=given, cost_mirrored=mirrored, verdict=verdict)


@pytest.mark.parametrize("which,edit,code", [
    ("teeth", lambda d: d.update(format="face_registration.v2"), "unknown_version"),
    ("teeth", _mirror_matrix, "schema_invalid"),                                    # a reflection is no rigid transform
    ("teeth", lambda d: d["fit"].update(stability=None), "schema_invalid"),         # a fit without its numbers
    ("teeth", lambda d: d.update(scale_moving_to_fixed=0), "schema_invalid"),
    ("teeth", lambda d: d["moving"].update(state="rest"), "schema_invalid"),        # only a retractor scan shows teeth
    ("teeth", lambda d: d.update(operator="demo"), "schema_invalid"),
    ("teeth", lambda d: d["moving"].update(study_id="face-2090-03-01"), "identifier_suspect"),
    ("rest", lambda d: d.update(scale_moving_to_fixed=1.02), "schema_invalid@scale_moving_to_fixed"),  # rigid: 1
    ("rest", lambda d: d["region"].update(name="cheeks"), "schema_invalid"),        # a region the module does not know
    ("rest", lambda d: d.update(region=None), "schema_invalid"),
    ("rest", lambda d: d["mirror"].update(verdict="fits"), "schema_invalid"),
    # a file that contradicts itself is not the module's (R4-16): a verdict its own two costs do not give ...
    ("teeth", lambda d: d["mirror"].update(verdict="mirrored_copy_fits_better"), "schema_invalid@mirror.verdict"),
    ("teeth", lambda d: d["mirror"].update(verdict="undetermined"), "schema_invalid@mirror.verdict"),
    ("mirrored", lambda d: d["mirror"].update(verdict="given_fits_better"), "schema_invalid@mirror.verdict"),
    ("rest", lambda d: d["mirror"].update(verdict="given_fits_better"), "schema_invalid@mirror.verdict"),
    ("teeth", _costs(0.2, 0.1, "given_fits_better"), "schema_invalid@mirror.verdict"),
    ("teeth", lambda d: d["mirror"].update(cost_given=None), "schema_invalid@mirror.cost"),      # it registered: it has its cost
    ("teeth", lambda d: d["mirror"].update(cost_mirrored=None, verdict="mirrored_copy_fits_better"), "schema_invalid@mirror.cost"),
    ("teeth", lambda d: d["mirror"].update(cost_given=-0.1), "schema_invalid@mirror.cost"),
    # ... a cost of the copy as given its own fit numbers do not give: lowered, or the two costs swapped with the
    # verdict that goes with them (the re-check of phase 4, RC4-07)
    ("teeth", lambda d: d["mirror"].update(cost_given=round(d["mirror"]["cost_given"] / 2, 6)),
     "schema_invalid@mirror.cost_given"),
    ("teeth", lambda d: d["mirror"].update(cost_given=d["mirror"]["cost_mirrored"], cost_mirrored=d["mirror"][
        "cost_given"], verdict="mirrored_copy_fits_better"), "schema_invalid@mirror.cost_given"),
    ("mirrored", lambda d: d["mirror"].update(cost_given=d["mirror"]["cost_mirrored"], cost_mirrored=d["mirror"][
        "cost_given"], verdict="given_fits_better"), "schema_invalid@mirror.cost_given"),
    ("teeth", lambda d: d["mirror"].update(ratio=1.0), "schema_invalid"),
    ("teeth", lambda d: d["mirror"].update(                                    # no cost counts a point beyond the band
        cost_given=d["fit"]["band_final"] + 0.05,
        cost_mirrored=(d["fit"]["band_final"] + 0.05) / d["mirror"]["ratio"] + 1.0), "schema_invalid@mirror.cost"),
    # ... a residual of the points it used beyond the band it used them within, or a median above the p95 ...
    ("teeth", lambda d: d["fit"].update(residual_median=-1, residual_p95=-1), "schema_invalid@fit.residual"),
    ("teeth", lambda d: d["fit"].update(residual_p95=d["fit"]["band_final"] + 0.01), "schema_invalid@fit.residual"),
    ("teeth", lambda d: d["fit"].update(residual_median=d["fit"]["residual_p95"] + 0.01), "schema_invalid@fit.residual"),
    ("teeth", lambda d: d["fit"].update(residual_rms=d["fit"]["band_final"] * 2), "schema_invalid@fit.residual"),
    ("teeth", lambda d: d["fit"].update(band_final=0), "schema_invalid@fit.band_final"),
    # ... a share that is not its two counts', counts that cannot be, a stability that is no ratio ...
    ("teeth", lambda d: d["fit"].update(used_fraction=5, stability=7), "schema_invalid@fit.used_fraction"),
    ("teeth", lambda d: d["fit"].update(used_fraction=0.5), "schema_invalid@fit.used_fraction"),
    ("teeth", lambda d: d["fit"].update(points_used=0, near_points=0), "schema_invalid@fit.points_used"),
    ("teeth", lambda d: d["fit"].update(points_used=d["fit"]["near_points"] + 1), "schema_invalid@fit.points_used"),
    ("teeth", lambda d: d["fit"].update(stability=1.5), "schema_invalid@fit.stability"),
    ("teeth", lambda d: d["fit"].update(extent_rms=0), "schema_invalid@fit.extent_rms"),
    # ... a number that is none, a factor no two units of length differ by, a shift that is no place of a head
    ("teeth", lambda d: d["fit"].update(residual_median=float("nan")), "schema_invalid"),
    ("teeth", lambda d: d.update(scale_moving_to_fixed=float("inf")), "schema_invalid@scale_moving_to_fixed"),
    ("teeth", lambda d: d.update(scale_moving_to_fixed=1e-12), "schema_invalid@scale_moving_to_fixed"),
    ("teeth", lambda d: d.update(scale_moving_to_fixed=1e9), "schema_invalid@scale_moving_to_fixed"),
    ("teeth", lambda d: d["transform_moving_to_fixed"][0].__setitem__(3, 1e300), "schema_invalid@transform_moving_to_fixed"),
    # a region is a part of the surface it is marked on, with its share (R4-03)
    ("rest", lambda d: d["region"].pop("area_share"), "schema_invalid"),
    ("rest", lambda d: d["region"].update(area_share=0), "schema_invalid"),
    ("rest", lambda d: d["region"].update(area_share=1.2), "schema_invalid"),
    ("rest", lambda d: d["region"].update(triangles=d["region"]["surface_triangles"] + 1), "schema_invalid@region.triangles"),
])
def test_a_changed_registration_is_refused_with_its_code(heads, tmp_path, which, edit, code):
    """`code`: the refusal's code - and, after an `@`, where the file is refused: each rule the platform holds
    beyond the schema (the consistency of a file with itself, R4-16; the bounds of the type) is held on its own, so
    that one of them left out is seen even where another would still refuse the file."""
    src = registration_files(heads, "mirrored", ("teeth",))["teeth"] if which == "mirrored" else \
        registration_files(heads)[which]
    code, _, where = code.partition("@")
    r = adapters.read("dental-face", _edited(tmp_path, src, edit))
    assert not r.accepted and r.fields == {} and r.rejection["code"] == code
    if where:
        assert r.rejection["codes"] == [where]


def test_every_registration_the_module_wrote_is_taken(heads):
    """The other side of the refusals above: none of the consistency rules refuses a file dental-face did write -
    the heads' eight registrations, the one that did not hold among them - and a cost within the rounding of the
    six decimals the module writes is no contradiction."""
    files = dict(registration_files(heads, "right", ("teeth", "rest", "smile", "wide", "other", "unaligned")))
    files.update({h: registration_files(heads, h, ("teeth",))["teeth"] for h in ("scaled", "cm", "mirrored")})
    for name, path in files.items():
        r = adapters.read("dental-face", path)
        assert r.accepted, (name, r.rejection)
    doc = json.loads(files["teeth"].read_text())
    ratio = doc["mirror"]["ratio"]
    edge = round(doc["mirror"]["cost_given"] / ratio, 6)        # the two costs on the verdict's own border
    for verdict in ("given_fits_better", "undetermined"):
        g = adapters.face_geometry({**doc, "mirror": {**doc["mirror"], "cost_mirrored": edge, "verdict": verdict}})
        assert g["mirror"]["verdict"] == verdict


# ------------------------------------------------------------------------------------------------ the intake
def _inbox(tmp_path, heads, *names, head="right") -> tuple:
    inbox = tmp_path / f"inbox{len(list(tmp_path.glob('inbox*')))}"
    for name in names:
        src = heads / head / name
        (inbox / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, inbox / name)
    return inbox, tmp_path / "case"


def _take(inbox, case_dir, answers=None) -> dict:
    return intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": answers or {}},
                         CLINICIAN)


def test_a_face_scan_enters_as_its_result_and_the_surface_that_result_names(heads, tmp_path):
    inbox, case_dir = _inbox(tmp_path, heads, "rest/face.ply", "rest/face_scan.json")
    report = _take(inbox, case_dir)
    by_type = {e["type"]: e for e in report["files"]}
    assert set(by_type) == {"face_surface", "module_output"}
    surface, result = by_type["face_surface"], by_type["module_output"]
    assert (surface["fate"], surface["role"], result["fate"], result["module"]) == (
        "attachment", "face_scan", "module_result", "dental-face")
    assert surface["study_key"] == result["study_key"] == "face-scan-1"       # one study, tied by the sha256
    assert surface["path"] == "attachments/face-scan-1-1.ply" and "answered_by" not in surface
    doc = json.loads((case_dir / "case.json").read_text())
    assert case.problems(doc) == []
    study = doc["studies"][0]
    assert (study["modality"], study["face_scan_state"]) == ("face_scan", "rest")
    view = doc["views"][0]
    assert (view["role"], view["structure"], view["frame_id"], view["accepted"], view["path"]) == (
        "surface", "face", "face:face-scan-1", True, surface["path"])
    assert view["sha256"] == surface["sha256"] and view["result_id"] == "dental-face:1"
    # the names the files came under stay in the private mapping only
    text = (case_dir / "intake_report.json").read_text() + (case_dir / "case.json").read_text()
    assert "face_scan.json" not in text and "rest/face.ply" not in text


def test_a_surface_without_its_result_waits_and_is_taken_by_the_intake_that_brings_it(heads, tmp_path):
    inbox, case_dir = _inbox(tmp_path, heads, "smile/face.ply")
    first = _take(inbox, case_dir)["files"][0]
    assert (first["type"], first["fate"], first["reason"]) == ("face_surface", "question", "face_result_missing")
    assert first["candidates"] == ["face_scan", "attachment:other"] and "study_key" not in first
    assert json.loads((case_dir / "case.json").read_text())["studies"] == []
    # an answer cannot make it a face scan: only its result does
    again = intake.intake(tmp_path / "empty", case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": {
        first["sha256"]: {"role": "face_scan"}}}, CLINICIAN) if (tmp_path / "empty").mkdir() is None else None
    assert again["files"][0]["fate"] == "question" and again["files"][0]["reason"] == "face_result_missing"
    inbox2, _ = _inbox(tmp_path, heads, "smile/face_scan.json")
    report = _take(inbox2, case_dir)
    surface = report["files"][0]
    result = next(e for e in report["files"] if e["fate"] == "module_result")
    assert (surface["fate"], surface["role"], surface["study_key"]) == ("attachment", "face_scan", result["study_key"])
    assert surface["settled_in_batch"] == report["batches"] and not (case_dir / first["path"]).exists()
    doc = json.loads((case_dir / "case.json").read_text())
    assert doc["studies"][0]["face_scan_state"] == "smile" and doc["views"][0]["accepted"]


def test_a_surface_the_clinician_names_another_attachment_is_no_face_scan(heads, tmp_path):
    inbox, case_dir = _inbox(tmp_path, heads, "rest/face.ply")
    digest = sha(inbox / "rest" / "face.ply")
    e = _take(inbox, case_dir, {digest: {"role": "attachment:other"}})["files"][0]
    assert (e["fate"], e["role"], e["answered_by"]) == ("attachment", "attachment:other", "clinician")
    doc = json.loads((case_dir / "case.json").read_text())
    assert doc["studies"][0]["modality"] == "attachment" and doc["views"] == []


def test_a_raw_mesh_is_never_taken_as_a_face_scan(heads, tmp_path):
    """Д-94: a scanner's export may carry names in its comments, textures and header; only the geometry dental-face's
    import wrote is a face scan. The raw file stays a question - in no study, shown by nothing."""
    inbox, case_dir = _inbox(tmp_path, heads, "raw/retractor.obj", "raw/rest.ply", "raw/smile.stl")
    answers = {sha(p): {"role": "face_scan"} for p in sorted((inbox / "raw").iterdir())}
    report = _take(inbox, case_dir, answers)
    assert [e["type"] for e in report["files"]] == ["ply", "obj", "stl"]
    for e in report["files"]:
        assert (e["fate"], e["reason"]) == ("question", "face_scan_not_imported")
        assert "face_scan" not in e["candidates"] and "study_key" not in e
    doc = json.loads((case_dir / "case.json").read_text())
    assert doc["studies"] == [] and doc["views"] == []
    # the text the raw files carry (the phantom plants one) is nowhere in what the case shows
    planted = b"SYNTHETIC-OPERATOR-NAME"
    assert any(planted in (inbox / "raw" / n).read_bytes() for n in ("retractor.obj", "rest.ply", "smile.stl"))
    for name in ("case.json", "manifest.json", "intake_report.json"):
        assert planted not in (case_dir / name).read_bytes()


def test_only_exactly_dental_faces_file_is_a_face_surface(heads):
    raw = (heads / "right" / "rest" / "face.ply").read_bytes()
    assert intake.file_type(raw) == "face_surface"
    assert intake.file_type(raw + b"\x00") == "ply" and intake.file_type(raw[:-1]) == "ply"
    assert intake.file_type(raw.replace(b"ply\n", b"ply\ncomment made by demo\n", 1)) == "ply"
    assert intake.file_type((heads / "right" / "raw" / "rest.ply").read_bytes()) == "ply"
    assert "face_scan" not in intake.CANDIDATES["ply"] + intake.CANDIDATES["stl"] + intake.CANDIDATES["obj"]


def test_a_large_obj_is_known_by_its_content_whatever_its_size():
    """A scan's faces come after megabytes of vertices: the first part of the file holds none (found in phase 4)."""
    vertices = "".join(f"v {i * 0.001:.6f} {i * 0.002:.6f} {i * 0.003:.6f}\n" for i in range(6000))
    assert len(vertices) > 65536
    assert intake.file_type((vertices + "f 1 2 3\n").encode()) == "obj"
    assert intake.file_type(vertices.encode()) == "unknown"                    # vertices alone are no surface
    assert intake.file_type((vertices + "f 1 2 3\nnot an obj line\n").encode()) == "obj"   # read by its first part
    assert intake.file_type(("# a note\nv 0 0 0\nv 1 0 0\nv 0 1 0\nhello 1 2 3\nf 1 2 3\n").encode()) == "unknown"


def test_the_face_surface_check_reads_the_whole_file(heads):
    raw = (heads / "right" / "smile" / "face.ply").read_bytes()
    n, k = views.face_counts(raw)
    start = views.FACE_HEADER.match(raw[:512]).end()
    assert views.face_surface_problem(raw) is None and views.face_surface_problem(raw, n, k) is None
    assert views.face_surface_problem(raw, n + 1, k) == "size" and views.face_surface_problem(raw, n, k - 1) == "size"
    assert views.face_surface_problem(raw[:-1]) == "size" and views.face_surface_problem(raw + b"\x00") == "size"
    assert views.face_surface_problem(raw.replace(b"ply\n", b"ply\ncomment x\n", 1)) == "header"
    assert views.face_surface_problem(b"solid x\nendsolid x\n") == "header"

    def with_bytes(at: int, data: bytes) -> bytes:
        return raw[:at] + data + raw[at + len(data):]

    faces_at = start + 24 * n
    for bad in (with_bytes(start + 8, struct.pack("<d", math.nan)), with_bytes(start, struct.pack("<d", math.inf)),
                with_bytes(start + 24 * (n - 1), struct.pack("<d", -math.inf)),
                with_bytes(faces_at, b"\x04"),                                   # a face that is no triangle
                with_bytes(faces_at + 1, struct.pack("<i", n)),                  # an index past the vertices
                with_bytes(faces_at + 13 * (k - 1) + 9, struct.pack("<i", -1))):
        assert views.face_surface_problem(bad) == "content"


# ------------------------------------------------------------------------------------------------ the case: state, frames
def test_the_state_the_frame_and_the_surface_of_each_face_study(shipped):
    _, doc = shipped
    assert case.problems(doc) == []
    by_state = face_studies(doc)
    assert set(by_state) == {"rest", "smile", "retractor"}
    frames = {f["frame_id"]: f for f in doc["frames"]}
    for state, key in by_state.items():
        f = frames[f"face:{key}"]
        # the file's unit is not assumed: with the shipped parameters no reference confirms millimetres
        assert (f["kind"], f["convention"], f["state"], f["units"], f["scale"]) == (
            "face_scan", "face_as_exported", "defined", "as_exported", "unverified")
        shown = [v for v in doc["views"] if v["study_key"] == key]
        assert len(shown) == 1 and shown[0]["accepted"] and shown[0]["structure"] == "face"
        scan = next(r for r in doc["module_results"] if r["result_id"] == shown[0]["result_id"])
        assert scan["kind"] == "face_scan" and scan["observations"]["face_state"] == state
        assert f["defined_by"] == [scan["result_id"]]
    # what the case waits for of a face scan is its day alone (Д-101). The mandible's state is the study's own all
    # the same (brief 5.3 names the face scan): unknown until declared, and not asked for because no output of this
    # version reads it - which is what the case says, not «не застосовно» (Д-124)
    studies = {s["study_key"]: s for s in doc["studies"]}
    for key in by_state.values():
        for name in ("dentition_stage", "age_at_study"):
            assert doc["null_reasons"][f"/clinical_input/{name}/{key}"] == {
                "reason": "not_applicable", "codes": ["modality=face_scan"]}
        assert doc["null_reasons"][f"/clinical_input/mandible_state/{key}"] == {
            "reason": "not_implemented_in_this_version", "codes": ["modality=face_scan", "read_by_no_output"]}
        assert studies[key]["mandible_state"] == "unknown"
        assert doc["clinical_input"]["days_from_anchor"][key]["value"] == 0
    assert not [i for i in confirmations.items(doc) if i["what"] == "declaration_missing"
                and i["study_key"] in by_state.values()]


def test_a_face_studys_mandible_state_is_its_own_once_declared(shipped):
    """Brief 5.3: the mandible's position is a property of the study, the face scan among them (Д-124). It is not
    asked for; declared, it is the study's - and of that study alone."""
    from dentalcase import declare

    case_dir, doc = shipped
    by_state = face_studies(doc)
    declare.declare(case_dir, CLINICIAN, mandible_state={by_state["rest"]: "rest"})
    doc = manifest.refresh(case_dir)
    assert case.problems(doc) == []
    studies = {s["study_key"]: s for s in doc["studies"]}
    assert studies[by_state["rest"]]["mandible_state"] == "rest"
    assert f"/clinical_input/mandible_state/{by_state['rest']}" not in doc["null_reasons"]
    for other in ("smile", "retractor"):
        assert studies[by_state[other]]["mandible_state"] == "unknown"
        assert doc["null_reasons"][f"/clinical_input/mandible_state/{by_state[other]}"]["reason"] == \
            "not_implemented_in_this_version"


def test_two_surfaces_in_one_study_leave_its_state_unknown_and_its_frame_ambiguous(heads, tmp_path):
    for n, state in enumerate(("rest", "smile"), start=1):
        for src, dst in ((f"{state}/face_scan.json", f"modules/face-scan/dental-face-{n}.json"),
                         (f"{state}/face.ply", f"attachments/face-scan-{n}.ply")):
            (tmp_path / dst).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(heads / "right" / src, tmp_path / dst)
    m = {"case_id": "SYNTHPT1", "synthetic": True, "studies": [{
        "study_key": "face-scan", "modality": "face_scan",
        "results": [{"module": "dental-face", "path": f"modules/face-scan/dental-face-{n}.json"} for n in (1, 2)],
        "attachments": [f"attachments/face-scan-{n}.ply" for n in (1, 2)]}]}
    doc = build.build(m, tmp_path)
    assert doc["studies"][0]["face_scan_state"] == "unknown"
    frame = next(f for f in doc["frames"] if f["frame_id"] == "face:face-scan")
    assert frame["state"] == "ambiguous" and len(frame["defined_by"]) == 2
    assert link(doc, "face:face-scan")["reasons"] == ["face_frames_ambiguous"]
    assert len(doc["views"]) == 2                                   # both shown as files, neither placed
    assert "face=face-scan:frame=ambiguous" in output(doc, "face_3d")["codes"]
    # the scene offers neither surface, alone or in place - and says why as it is: the surfaces are in the case,
    # it is the study that holds more than one (the re-check of phase 4)
    sc = scene.scene(doc, None, P.load())
    assert sc["alone"] == [] and sc["placed"] == []
    assert [(n["study_key"], n["codes"]) for n in sc["not_drawn"]] == [("face-scan", ["face_frames_ambiguous"])]
    assert page.term("scene_face_frames_ambiguous", "uk") != page.term("scene_face_surface_not_held", "uk")
    # a manifest cannot say the state: it is the result's own
    with pytest.raises(build.ManifestError, match="unknown keys"):
        build.build({**m, "studies": [dict(m["studies"][0], face_scan_state="rest")]}, tmp_path)


def test_a_surface_is_shown_only_as_the_result_names_and_counts_it(heads, tmp_path):
    """A result is a claim: the platform reads the surface itself. A file the result does not name is no view; one it
    names that is no surface is listed with its problem and shown by nothing."""
    def lay(result_edit=None, surface=None):
        root = tmp_path / f"c{len(list(tmp_path.glob('c*')))}"
        (root / "modules/face-scan").mkdir(parents=True)
        (root / "attachments").mkdir()
        doc = json.loads((heads / "right" / "rest" / "face_scan.json").read_text())
        raw = surface if surface is not None else (heads / "right" / "rest" / "face.ply").read_bytes()
        if result_edit:
            result_edit(doc, raw)
        (root / "modules/face-scan/dental-face-1.json").write_text(json.dumps(doc))
        (root / "attachments/face-scan-1.ply").write_bytes(raw)
        m = {"case_id": "SYNTHPT1", "synthetic": True, "studies": [{
            "study_key": "face-scan", "modality": "face_scan",
            "results": [{"module": "dental-face", "path": "modules/face-scan/dental-face-1.json"}],
            "attachments": ["attachments/face-scan-1.ply"]}]}
        return build.build(m, root)

    assert [v["accepted"] for v in lay()["views"]] == [True]
    other = (heads / "right" / "smile" / "face.ply").read_bytes()
    doc = lay(surface=other)                                        # the attachment is another file
    assert doc["views"] == [] and output(doc, "face_3d")["codes"] == ["face=face-scan:surface=missing"]
    assert output(doc, "face_3d")["reason"] == "data_missing"
    good = (heads / "right" / "rest" / "face.ply").read_bytes()
    start = views.FACE_HEADER.match(good[:512]).end()
    broken = good[:start] + struct.pack("<d", math.nan) + good[start + 8:]

    def names(doc, raw):
        doc["surface"]["sha256"] = hashlib.sha256(raw).hexdigest()

    doc = lay(names, broken)                                        # a forged result names a file that is no surface
    assert [(v["accepted"], v["problem"]) for v in doc["views"]] == [(False, "content")]
    assert output(doc, "face_3d")["codes"] == ["face=face-scan:surface=content"]

    def miscounted(doc, raw):
        doc["surface"]["vertices"] += 1

    doc = lay(miscounted)
    assert [(v["accepted"], v["problem"]) for v in doc["views"]] == [(False, "size")]
    assert scene.scene(doc, None, P.load())["alone"] == []          # nothing to look at


# ------------------------------------------------------------------------------------------------ with the teeth
def test_with_the_shipped_parameters_nothing_is_verified_and_every_pair_waits(shipped):
    """Brief, rule 4: no bound has a source, so none is set - each check that needs one is «не оцінено», no scale
    is verified by the teeth, nothing is geometric. The side too: dental-face's own ratio of the two copies' costs
    is an engineering number, and no such number waives the clinician's question (Д-135)."""
    _, doc = shipped
    f = face_studies(doc)
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert checks(teeth) == {"face_inputs": "passed", "face_state": "passed", "face_scale": "not_assessed",
                             "face_mirror": "not_assessed", "face_fit": "not_assessed",
                             "face_identity": "not_assessed", "time": "not_assessed"}
    assert "param_not_set:face_scale_tolerance" in codes(teeth, "face_scale")
    assert codes(teeth, "face_mirror") == ["param_not_set:face_mirror_max_cost_ratio", "mirror=given_fits_better"]
    assert {f"param_not_set:{k}" for k in ("face_teeth_fit_median_mm", "face_teeth_fit_p95_mm",
                                           "face_fit_min_stability", "face_fit_min_used_fraction")} <= set(
        codes(teeth, "face_fit"))
    assert (teeth["identity"], teeth["side"], teeth["marks"], teeth["level"]) == (
        "not_assessed", "laterality_not_cross_checked", ["mirror_not_excluded"], "approximate")
    assert "teeth_not_compared" in codes(teeth, "face_identity")
    for g in doc["face_registrations"]:
        assert g["level"] == "approximate"
    assert {t["level"] for t in doc["transforms"] if t["method"].startswith("dental-face")} == {"approximate"}
    assert {x["scale"] for x in doc["links"] if x["link_id"].startswith("face:")} == {"unverified"}
    # the face scans are shown, as files; nothing is merged with the teeth
    shown = output(doc, "face_3d")
    assert shown["assessment"] == "available" and "scale_unverified" in shown["notices"]
    assert sorted(shown["platform_blocks"]) == sorted(f"face={k}:scale=unverified" for k in f.values())
    merged = output(doc, "face_with_teeth")
    assert (merged["assessment"], merged["reason"]) == ("not_assessed", "awaiting_clinician")
    for key in f.values():
        assert link(doc, f"face:{key}")["level"] == "semantic"
        assert "scan_not_placed" in link(doc, f"face:{key}")["reasons"]


def test_a_face_pair_is_asked_only_once_its_scan_is_placed_and_never_while_it_is_stopped(shipped, fused, heads,
                                                                                         tmp_path):
    """Д-106 with the shipped parameters, where every pair waits: the identity and the side of the face scan with
    the teeth are asked only once the scan's own upper jaw is in the avatar (an answer before that would place
    nothing); a pair its side stops is asked for no confirmation at all (Д-57)."""
    case_dir, doc = shipped
    f = face_studies(doc)
    subject = {"face_study": f["retractor"], "with_study": STUDY["right"]}
    assert face_reg(doc, f["retractor"], STUDY["right"])["identity"] == "not_assessed"
    assert not [i for i in confirmations.items(doc) if i["what"].startswith("face_pair")]      # the scan is not placed
    assert link(doc, f"scan:{STUDY['right']}:upper")["path"] == []
    doc = decide(case_dir, doc, "pair_identity", RIGHT_UPPER, "same_patient")
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees")
    assert link(doc, f"scan:{STUDY['right']}:upper")["path"]                                # placed, approximately
    asked = [(i["what"], i["study_key"], i["detail"]) for i in confirmations.items(doc)
             if i["what"].startswith("face_pair")]
    # its side too: dental-face found no sign of mirroring, and the platform's bound that would let that stand is
    # not set (Д-135)
    assert asked == [("face_pair_identity", f["retractor"], STUDY["right"]),
                     ("face_pair_side", f["retractor"], STUDY["right"])]
    doc = decide(case_dir, doc, "pair_identity", subject, "same_patient")
    assert link(doc, f"face:{f['retractor']}")["reasons"] == ["awaiting_clinician"]      # its side still waits
    doc = decide(case_dir, doc, "pair_side", subject, "side_agrees")
    own = link(doc, f"face:{f['retractor']}")
    assert (own["level"], own["scale"], own["identity"]) == ("approximate", "unverified", "confirmed_by_clinician")
    # now the other states are asked: each would be placed through the retractor scan
    asked = {(i["what"], i["study_key"]) for i in confirmations.items(doc) if i["what"].startswith("face_pair")}
    assert asked == {(w, f[s]) for w in ("face_pair_identity", "face_pair_side") for s in ("rest", "smile")}
    # a mirrored head, the same answers about the scan: the pair's sides conflict - no confirmation is asked of it,
    # though its identity is not assessed either
    other = copy_of(fused, tmp_path / "mirrored")
    add_faces(other, tmp_path, heads, "mirrored", states=("retractor",), registrations=("teeth",))
    d = manifest.refresh(other)
    d = decide(other, d, "pair_identity", RIGHT_UPPER, "same_patient")
    d = decide(other, d, "pair_side", RIGHT_UPPER, "side_agrees")
    key = face_studies(d)["retractor"]
    g = face_reg(d, key, STUDY["right"])
    assert (g["identity"], g["side"]) == ("not_assessed", "laterality_conflict")
    assert link(d, f"scan:{STUDY['right']}:upper")["path"]
    assert not [i for i in confirmations.items(d) if i["what"] in ("face_pair_identity", "face_pair_side")]
    assert not review.asked(d, "pair_identity", {"face_study": key, "with_study": STUDY["right"]}, "same_patient")


def test_the_right_head_is_registered_with_the_teeth_within_the_test_bounds(fresh, heads):
    """The gate's known transform: with the test bounds every check of the geometry passes - and still nothing says
    whose teeth these are (R4-01): the identity waits for the clinician, the scan's millimetres too, and the level
    is approximate whatever is answered."""
    case_dir, doc = fresh
    assert case.problems(doc, params=FACE_TEST) == []
    f = face_studies(doc)
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert checks(teeth) == {"face_inputs": "passed", "face_state": "passed", "face_scale": "passed",
                             "face_mirror": "passed", "face_fit": "passed", "face_identity": "not_assessed",
                             "time": "passed"}
    assert codes(teeth, "face_identity") == ["teeth_not_compared"]
    assert (teeth["identity"], teeth["side"], teeth["marks"], teeth["level"]) == (
        "not_assessed", "agrees", [], "approximate")
    mv = teeth["module_values"]
    assert abs(mv["scale"] - 1.0) < 0.001 and mv["fit"]["residual_median"] < 0.1 and mv["scale_estimated"]
    edge = next(t for t in doc["transforms"] if t["transform_id"] == teeth["transform_id"])
    assert (edge["from"], edge["to"], edge["body"], edge["method"], edge["units"], edge["level"]) == (
        f"face:{f['retractor']}", f"scan:{STUDY['right']}:upper", "cranium", "dental-face_teeth", "mm", "approximate")
    assert edge["scale"] == mv["scale"] and FR.is_rigid(edge["matrix"])         # the scale apart, never in the matrix
    assert edge["residual"] == {"kind": "surface_fit", "median": mv["fit"]["residual_median"],
                                "p95": mv["fit"]["residual_p95"]}
    # the known transform: the planted points of the teeth land where the scan holds them
    kp, m = truth(heads)["known_points"]["teeth"], FR.similarity(edge["matrix"], edge["scale"])
    worst = max(math.dist(FR.apply(m, p), q) for p, q in zip(kp["retractor_file"], kp["scan"]))
    assert worst < 0.15                                    # test bound: the head's surface noise is 0.05 mm
    # the teeth of a scan nobody confirmed as this patient's confirm nothing: no frame is in millimetres yet
    frames = {x["frame_id"]: x for x in doc["frames"]}
    for state in ("retractor", "rest", "smile"):
        assert (frames[f"face:{f[state]}"]["scale"], frames[f"face:{f[state]}"]["units"]) == (
            "unverified", "as_exported")
    # the face is tied through the scan's upper jaw, which itself waits for the clinician (a symmetric arch)
    assert link(doc, f"scan:{STUDY['right']}:upper")["reasons"] == ["awaiting_clinician"]
    own = link(doc, f"face:{f['retractor']}")
    assert (own["level"], own["path"], own["reasons"], own["scale"]) == (
        "semantic", [], ["awaiting_clinician", "scan_not_placed"], "unverified")
    # the clinician confirms the pair: now the teeth confirm the retractor scan's millimetres - its alone
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_TEST)
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert (teeth["identity"], teeth["level"]) == ("confirmed_by_clinician", "approximate")
    assert checks(teeth)["face_identity"] == "not_assessed"            # the platform's own check stays what it was
    frames = {x["frame_id"]: x for x in doc["frames"]}
    assert (frames[f"face:{f['retractor']}"]["scale"], frames[f"face:{f['retractor']}"]["units"]) == ("verified", "mm")
    for state in ("rest", "smile"):
        assert (frames[f"face:{f[state]}"]["scale"], frames[f"face:{f[state]}"]["units"]) == (
            "unverified", "as_exported")
    own = link(doc, f"face:{f['retractor']}")
    assert (own["level"], own["reasons"], own["scale"]) == ("semantic", ["scan_not_placed"], "verified")
    assert {t["level"] for t in doc["transforms"] if t["method"].startswith("dental-face")} == {"approximate"}


def test_no_face_scan_is_ever_at_the_geometric_level(fresh):
    """Д-112 (R4-01): the platform compares no teeth of a face scan with the scan's, so its identity check never
    passes; and the level of a registration that held is approximate - stated in the code (`faces.LEVEL`), not left
    to follow from the checks - whatever the parameters, whatever the clinician confirms. Held on every
    registration of the case, on the document's own format and on the vocabulary of the check's outcomes."""
    case_dir, doc = fresh
    for state, other in (("retractor", STUDY["right"]), ("rest", None), ("smile", None)):
        with_study = other or face_studies(doc)["retractor"]
        doc = decide(case_dir, doc, "pair_identity", pair(doc, state, with_study), "same_patient", params=FACE_SLIDING)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_SLIDING)
    assert case.problems(doc, params=FACE_SLIDING) == []
    assert len(doc["face_registrations"]) == 3
    for g in doc["face_registrations"]:
        assert checks(g)["face_identity"] == "not_assessed" and g["identity"] == "confirmed_by_clinician"
        assert g["level"] == "approximate"
    for x in doc["links"]:
        if x["link_id"].startswith("face:"):
            assert x["level"] in ("approximate", "semantic")
    assert {t["level"] for t in doc["transforms"] if t["method"].startswith("dental-face")} == {"approximate"}
    assert faces.LEVEL == "approximate"
    # nor can a document say otherwise: its format holds no geometric level and no «consistent» for a face scan -
    # of a registration, of its edge, of its link (the case document cannot carry one: its schema since 0.7.0)
    def refused(edit, where: str) -> bool:
        forged = copy.deepcopy(doc)
        edit(forged)
        found = case.problems(forged, params=FACE_SLIDING)
        return bool(found) and all(x.startswith("schema: ") for x in found) and any(where in x for x in found)

    key = face_studies(doc)["retractor"]
    assert refused(lambda d: d["face_registrations"][0].update(level="geometric"), "face_registrations/0/level")
    assert refused(lambda d: d["face_registrations"][0].update(identity="consistent"),
                   "face_registrations/0/identity")
    edge = next(i for i, t in enumerate(doc["transforms"]) if t["method"].startswith("dental-face"))
    assert refused(lambda d: d["transforms"][edge].update(level="geometric"), f"transforms/{edge}")
    at = next(i for i, x in enumerate(doc["links"]) if x["link_id"] == f"face:{key}")
    assert doc["links"][at]["path"] and doc["links"][at]["identity"] == "confirmed_by_clinician"
    assert refused(lambda d: d["links"][at].update(level="geometric"), f"links/{at}")
    assert refused(lambda d: d["links"][at].update(identity="consistent"), f"links/{at}")
    # a scan's own registration and link may be geometric as before: the rule is the face scan's alone
    scan_edge = next(t for t in doc["transforms"] if t["method"] == "dental-ct_fusion")
    assert scan_edge["level"] in ("geometric", "approximate")
    # the check's own outcomes: a pass is not among what any rule of faces.py writes
    src = (PACKAGE / "src" / "dentalcase" / "faces.py").read_text(encoding="utf-8")
    assert '_check("face_identity", "passed"' not in src


def test_a_scan_of_another_anatomy_fits_within_every_bound_and_is_never_called_consistent(fused, heads, tmp_path):
    """R4-01, planted: the right head with the scan of another visit that lacks two teeth - another anatomy by the
    platform's own tooth comparison with the CBCT. dental-face's fit to it is within every test bound (a surface fit
    does not see teeth that are missing), so each check of the geometry passes; and nothing follows from that: the
    identity is not assessed, the scan's millimetres not verified, the scan not placed, until the clinician - who
    may name the cause instead."""
    case_dir = copy_of(fused, tmp_path)
    add_faces(case_dir, tmp_path, heads, states=("retractor",), registrations=("other",))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    g = face_reg(doc, key, STUDY["other"])
    assert checks(g) == {"face_inputs": "passed", "face_state": "passed", "face_scale": "passed",
                         "face_mirror": "passed", "face_fit": "passed", "face_identity": "not_assessed",
                         "time": "passed"}
    mv = g["module_values"]
    assert abs(mv["scale"] - 1.0) < 0.005 and mv["fit"]["used_fraction"] > 0.95
    assert (g["identity"], g["level"]) == ("not_assessed", "approximate")
    assert codes(g, "face_identity") == ["teeth_not_compared"]
    frame = next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")
    assert (frame["scale"], frame["units"]) == ("unverified", "as_exported")
    own = link(doc, f"face:{key}")
    assert own["level"] == "semantic" and "awaiting_clinician" in own["reasons"] and own["path"] == []
    # the same scan with the CBCT is an inconsistent pair by the teeth themselves (phase 2): the face's link never
    # gets past it either
    assert link(doc, f"scan:{STUDY['other']}:upper")["path"] == []
    assert output(doc, "face_with_teeth")["assessment"] == "not_assessed"
    # the clinician names the cause: the pair is stopped, its scale says nothing of the face scan
    subject = {"face_study": key, "with_study": STUDY["other"]}
    assert review.asked(doc, "pair_identity", subject, "same_patient")
    doc = decide(case_dir, doc, "pair_identity", subject, "another_patient", "the scan of another visit",
                 params=FACE_TEST)
    g = face_reg(doc, key, STUDY["other"])
    assert g["identity"] == "pair_inconsistent"
    assert "pair_inconsistent" in link(doc, f"face:{key}")["reasons"]
    assert next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")["scale"] == "unverified"


def test_a_face_scan_is_placed_through_the_scans_upper_jaw_never_above_its_level(fresh, heads, scans):
    case_dir, doc = fresh
    f = face_studies(doc)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    scan_link = link(doc, f"scan:{STUDY['right']}:upper")
    assert scan_link["level"] == "approximate" and scan_link["path"]           # a confirmation is never geometric
    # the face pair itself still waits: its identity is the clinician's to confirm
    own = link(doc, f"face:{f['retractor']}")
    assert (own["level"], own["path"], own["reasons"]) == ("semantic", [], ["awaiting_clinician"])
    assert output(doc, "face_with_teeth")["reason"] == "awaiting_clinician"
    asked = [(i["what"], i["study_key"], i["detail"]) for i in confirmations.items(doc)
             if i["what"].startswith("face_pair")]
    assert asked == [("face_pair_identity", f["retractor"], STUDY["right"])]
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_TEST)
    own = link(doc, f"face:{f['retractor']}")
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert teeth["level"] == "approximate"
    assert own["path"] == [teeth["transform_id"]] + scan_link["path"]
    assert (own["level"], own["reasons"], own["identity"], own["side"], own["scale"]) == (
        "approximate", [], "confirmed_by_clinician", "confirmed_by_clinician", "verified")
    merged = output(doc, "face_with_teeth")
    assert merged["assessment"] == "available" and "approximate_link" in merged["notices"]
    assert f"face={f['retractor']}:level=approximate" in merged["platform_blocks"]
    assert "limits_not_validated" not in merged["notices"]
    # where the scene puts it: the planted teeth points land on the CBCT's own, through both edges
    sc = scene.scene(doc, None, FACE_TEST)
    placed = {p["study_key"]: p for p in sc["placed"]}
    assert set(placed) == {f["retractor"]} and placed[f["retractor"]]["level"] == "approximate"
    made = json.loads((scans / "made.json").read_text())
    to_scan = made["variants"]["right"]["true_transform_cbct_to_scan"]
    kp = truth(heads)["known_points"]["teeth"]
    worst = max(math.dist(FR.apply(placed[f["retractor"]]["matrix"], p), FR.apply(FR.inverse(to_scan), q))
                for p, q in zip(kp["retractor_file"], kp["scan"]))
    assert worst < 0.5                    # test bound: dental-face's fit and dental-ct's fusion, at a 0.7 mm grid
    assert f["retractor"] in {n["study_key"] for n in sc["not_drawn"] if n["codes"] == ["shown_on_request"]}


def test_a_face_link_is_at_the_worst_level_of_its_whole_path(fresh):
    """`faces.links`, on its own: the link's level is the worst of the face edges and of the scan's own link it
    passes - never the first edge's alone. No face edge is geometric in this version (Д-112), so the case itself
    cannot show a face edge better than its scan's link; the rule is held on the function with the levels given to
    it, as it must hold the day a face link may be geometric."""
    case_dir, doc = fresh
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    own = link(doc, f"face:{key}")
    edge, scan_edge = own["path"][0], own["path"][1]
    by_face = {g["face_registration_id"]: g for g in doc["face_registrations"]}
    scales = {f["study_key"]: f["scale"] for f in doc["frames"] if f["kind"] == "face_scan"}
    stored = {t["transform_id"]: t["level"] for t in doc["transforms"]}

    def level(face_edge: str, scan: str) -> str:
        scan_links = {x["link_id"]: dict(x, level=scan) if x["link_id"] == f"scan:{STUDY['right']}:upper" else x
                      for x in doc["links"] if x["link_id"].startswith("scan:")}
        levels = dict(stored, **{edge: face_edge, scan_edge: scan})
        found = next(x for x in faces.links(doc, levels, by_face, scan_links, scales) if x["study_key"] == key)
        assert found["path"] == own["path"]
        return found["level"]

    assert level("approximate", "approximate") == own["level"] == "approximate"
    assert level("geometric", "approximate") == "approximate"          # never above its scan's own link
    assert level("approximate", "geometric") == "approximate"          # nor above its own edge
    assert level("geometric", "geometric") == "geometric"


@pytest.mark.parametrize("head,factor", [("scaled", 1 / 1.05), ("cm", 10.0)])
def test_a_head_exported_at_another_scale_is_a_mismatch(fused, heads, tmp_path, head, factor):
    """PLT-FACE-01, the gate: a wrong scale of the synthetic head is caught - no millimetres, no geometric link."""
    case_dir = copy_of(fused, tmp_path)
    add_faces(case_dir, tmp_path, heads, head, states=("retractor",), registrations=("teeth",))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    teeth = face_reg(doc, key)
    assert teeth["module_values"]["scale"] == pytest.approx(factor, rel=2e-3)
    assert checks(teeth)["face_scale"] == "failed" and "scale_mismatch" in codes(teeth, "face_scale")
    assert (checks(teeth)["face_fit"], checks(teeth)["face_identity"]) == ("passed", "not_assessed")
    assert teeth["level"] == "approximate" and teeth["identity"] == "not_assessed"
    frame = next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")
    assert (frame["scale"], frame["units"]) == ("mismatch", "as_exported")
    assert link(doc, f"face:{key}")["scale"] == "mismatch"
    assert f"face={key}:scale=mismatch" in output(doc, "face_3d")["platform_blocks"]
    assert "scale_unverified" in output(doc, "face_3d")["notices"]
    # with the scale apart, the edge still takes the planted points onto the scan (for display)
    edge = next(t for t in doc["transforms"] if t["transform_id"] == teeth["transform_id"])
    kp = truth(heads, head)["known_points"]["teeth"]
    m = FR.similarity(edge["matrix"], edge["scale"])
    assert max(math.dist(FR.apply(m, p), q) for p, q in zip(kp["retractor_file"], kp["scan"])) < 0.2
    assert edge["level"] == "approximate"


def test_a_declared_calibration_stands_only_where_the_teeth_do_not_leave_it_unconfirmed(fused, heads, tmp_path):
    """R4-02. A clinician's declaration of the scanner's calibration and the file's unit is an independent reference
    (brief 8) - of a scan no registration with the teeth says anything about. Where the platform holds an estimate
    of the teeth, the declaration never stands against it: an estimate it cannot call millimetres (the tolerance
    not set) leaves the scale `declared`, said and not verified; one outside the tolerance is a mismatch; one within
    it agrees, and the scale is verified."""
    case_dir = copy_of(fused, tmp_path / "a")
    add_faces(case_dir, tmp_path / "a", heads, "declared", scans_from="declared")
    doc = manifest.refresh(case_dir)                       # the shipped parameters: no tolerance is set
    f = face_studies(doc)

    def scale_of(doc, state):
        frame = next(x for x in doc["frames"] if x["frame_id"] == f"face:{f[state]}")
        assert frame["units"] == ("mm" if frame["scale"] == "verified" else "as_exported")
        assert link(doc, f"face:{f[state]}")["scale"] == frame["scale"]
        return frame["scale"]

    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert checks(teeth)["face_scale"] == "not_assessed" and teeth["module_values"]["scale_estimated"]
    # the retractor scan: the teeth give a factor nobody can judge - the declaration is said, not taken
    assert scale_of(doc, "retractor") == "declared"
    # the other two states are of the retractor scan's unit - a registration of two face scans is rigid: what leaves
    # its declaration unconfirmed leaves theirs (the re-check of phase 4, RC4-01; Д-131)
    assert scale_of(doc, "rest") == scale_of(doc, "smile") == "declared"
    shown = output(doc, "face_3d")
    assert "scale_unverified" in shown["notices"]
    assert sorted(shown["platform_blocks"]) == sorted(f"face={f[s]}:scale=declared" for s in f)
    states = face_reg(doc, f["rest"], f["retractor"])
    assert checks(states)["face_scale"] == "not_assessed"
    assert codes(states, "face_scale") == [f"scale_declared:{f['rest']}", f"scale_declared:{f['retractor']}"]
    assert checks(states)["face_identity"] == "not_assessed"
    # a declaration the teeth contradict is a mismatch, whatever was declared - for each scan of that unit
    doc = manifest.refresh(case_dir, params=P.Params.for_test(**PHASE2, **{**FACE, "face_scale_tolerance": 1e-9}))
    assert checks(face_reg(doc, f["retractor"], STUDY["right"]))["face_scale"] == "failed"
    assert {scale_of(doc, state) for state in f} == {"mismatch"}
    assert checks(face_reg(doc, f["rest"], f["retractor"]))["face_scale"] == "failed"
    # the teeth within the tolerance: nothing contradicts the declaration - verified, the three alike
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    assert checks(face_reg(doc, f["retractor"], STUDY["right"]))["face_scale"] == "passed"
    assert {scale_of(doc, state) for state in f} == {"verified"}
    assert "scale_unverified" not in output(doc, "face_3d")["notices"]
    assert checks(face_reg(doc, f["rest"], f["retractor"]))["face_scale"] == "passed"   # both scans' own scales


def test_a_declared_calibration_never_makes_centimetres_millimetres(fused, heads, tmp_path):
    """R4-02, the review's own case: a head exported in centimetres whose import declares the calibration. The teeth
    say ten to one. With the tolerance unset the scale is only `declared`; with it set, a mismatch - never
    millimetres, and the face scan's frame stays in the file's own units."""
    case_dir = copy_of(fused, tmp_path)
    inbox = tmp_path / "inbox-cm"
    (inbox / "retractor").mkdir(parents=True)
    shutil.copyfile(heads / "cm" / "retractor" / "face.ply", inbox / "retractor" / "face.ply")
    doc = json.loads((heads / "cm" / "retractor" / "face_scan.json").read_text(encoding="utf-8"))
    doc["scale"] = {"status": "declared_calibration", "declared_by": {"role": "clinician", "id": "clin-01"},
                    "unit": "mm", "factor_to_mm": 1.0}          # as `dentalface import --declared-unit mm` writes it
    (inbox / "retractor" / "face_scan.json").write_text(json.dumps(doc), encoding="utf-8")
    shutil.copyfile(registration_files(heads, "cm", ("teeth",))["teeth"], inbox / "teeth.json")
    bring(case_dir, inbox)
    for params, want in ((None, "declared"), (FACE_TEST, "mismatch")):
        doc = manifest.refresh(case_dir, params=params)
        key = face_studies(doc)["retractor"]
        g = face_reg(doc, key, STUDY["right"])
        assert g["module_values"]["scale"] == pytest.approx(10.0, rel=2e-3)
        frame = next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")
        assert (frame["scale"], frame["units"]) == (want, "as_exported")
        assert next(r for r in doc["module_results"] if r["kind"] == "face_scan")["observations"]["scale_declared"]


def test_a_calibration_is_declared_only_when_every_result_of_the_surface_says_so(fresh, heads, tmp_path):
    """One export imported twice, once with the scanner's calibration declared and once without: a study's one
    surface with two accepted results. A declaration one import gave and the other did not is no declaration of
    the surface - which import is right no file's place in a list decides (as with the state, R4-05). The scale
    stays unverified until the clinician sets one of the two results aside."""
    case_dir, doc = fresh
    key = face_studies(doc)["rest"]                  # no registration with the teeth speaks of a rest scan

    def frame(d):
        return next(x for x in d["frames"] if x["frame_id"] == f"face:{key}")

    assert frame(doc)["scale"] == "unverified"
    inbox = tmp_path / "inbox-declared-twin" / "rest"
    inbox.mkdir(parents=True)
    for name in ("face_scan.json", "face.ply"):
        shutil.copyfile(heads / "declared" / "rest" / name, inbox / name)
    doc = bring(case_dir, inbox.parent, answers={sha(inbox / "face_scan.json"): {"study": key}}, params=FACE_TEST)
    assert case.problems(doc, params=FACE_TEST) == []
    scans = [r for r in doc["module_results"] if r["accepted"] and r["kind"] == "face_scan" and r["study_key"] == key]
    assert sorted(r["observations"]["scale_declared"] for r in scans) == [False, True]
    assert len({r["observations"]["surface_sha256"] for r in scans}) == 1 and frame(doc)["state"] == "defined"
    assert (frame(doc)["scale"], frame(doc)["units"]) == ("unverified", "as_exported")
    assert link(doc, f"face:{key}")["scale"] == "unverified"
    # the import without the declaration is not used: the surface's one result declares it
    plain = next(r for r in scans if not r["observations"]["scale_declared"])
    doc = decide(case_dir, doc, "result_use", {"result_sha256": plain["sha256"]}, "not_used",
                 "imported again with the calibration declared", params=FACE_TEST)
    assert (frame(doc)["scale"], frame(doc)["units"]) == ("verified", "mm")


def test_a_mirrored_head_is_a_side_conflict_and_a_contradiction(fused, heads, tmp_path):
    """Brief 5.4: a mirrored file blocks. dental-face fits the mirrored copy too; the platform reads its verdict."""
    case_dir = copy_of(fused, tmp_path)
    before = {o["output_id"]: o for o in manifest.refresh(case_dir, params=FACE_TEST)["outputs"]}
    add_faces(case_dir, tmp_path, heads, "mirrored", states=("retractor",), registrations=("teeth",))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    teeth = face_reg(doc, key)
    assert teeth["module_values"]["mirror"]["verdict"] == "mirrored_copy_fits_better"
    assert checks(teeth)["face_mirror"] == "failed" and "laterality_conflict" in codes(teeth, "face_mirror")
    assert (teeth["side"], teeth["marks"], teeth["level"]) == ("laterality_conflict", ["mirror_not_excluded"],
                                                               "approximate")
    found = [c for c in doc["contradictions"] if teeth["result_id"] in c["sources"]]
    assert len(found) == 1 and (found[0]["topic"], found[0]["withholds"]) == ("laterality", "link")
    scan_doc = next(r["result_id"] for r in doc["module_results"] if r["kind"] == "scan_segmentation"
                    and r["study_key"] == STUDY["right"] and r["observations"]["jaw"] == "upper")
    # R4-04: its sources are dental-face's own results; the scan visit and its document are named, never a source
    assert set(found[0]["sources"]) == {teeth["result_id"], teeth["pairing"]["moving_result"]}
    assert {f"face_registration={teeth['face_registration_id']}", f"with_study={STUDY['right']}",
            f"scan_document={scan_doc}"} <= set(found[0]["codes"])
    # ... so a face scan added to the case takes nothing of the teeth away: every other output is what it was
    after = {o["output_id"]: o for o in doc["outputs"]}
    changed = {k for k in before if before[k] != after[k]}
    names_a_face_scan = {row["id"] for row in capabilities.matrix()["outputs"]
                         if "face_scan" in row["requires"] or any("face_scan" in g for g in row.get("requires_any", []))}
    assert {"face_3d", "face_with_teeth"} <= changed <= names_a_face_scan, sorted(changed - names_a_face_scan)
    assert not [o for o in doc["outputs"] if o["output_id"] not in ("face_with_teeth",)
                and f"contradiction={found[0]['contradiction_id']}" in o.get("codes", [])]
    # the scale of a pair in a conflict of sides says nothing of the scan (R4-08)
    assert next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")["scale"] == "unverified"
    # stopped, whatever happens to the scan's own jaw, and no confirmation is asked for it
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    own = link(doc, f"face:{key}")
    assert own["level"] == "semantic" and {"laterality_conflict", "contradiction_unresolved"} <= set(own["reasons"])
    assert output(doc, "face_with_teeth")["reason"] == "contradiction_unresolved"
    # named by the contradiction itself (what reads the links is withheld by a contradiction across a registration)
    again = next(c for c in doc["contradictions"] if teeth["result_id"] in c["sources"])
    assert output(doc, "face_with_teeth")["codes"] == [f"contradiction={again['contradiction_id']}"]
    subject = {"face_study": key, "with_study": STUDY["right"]}
    assert not review.asked(doc, "pair_side", subject, "side_agrees")
    assert not review.asked(doc, "pair_identity", subject, "same_patient")
    asked = {i["what"] for i in confirmations.items(doc) if i["study_key"] == key}
    assert "face_pair_side" not in asked and "face_pair_identity" not in asked
    # the clinician decides which file is not used (brief 5.6): without the registration, no contradiction
    res = next(r for r in doc["module_results"] if r["result_id"] == teeth["result_id"])
    doc = decide(case_dir, doc, "result_use", {"result_sha256": res["sha256"]}, "not_used", "mirrored export",
                 params=FACE_TEST)
    assert not [c for c in doc["contradictions"] if c["topic"] == "laterality" and any(
        s.startswith("dental-face") for s in c["sources"])]
    assert doc["face_registrations"] == [] and link(doc, f"face:{key}")["reasons"] == ["face_not_registered"]


def test_the_teeth_of_another_arch_are_an_inconsistent_pair(fused, heads, scans, tmp_path):
    """The gate's «інша анатомія»: the right head against a scan of another arch form. With the test bounds the fit
    is beyond them - an inconsistency the clinician names the cause of; with the shipped ones the pair waits."""
    case_dir = copy_of(fused, tmp_path)
    add_wide_scan(case_dir, tmp_path, scans)
    add_faces(case_dir, tmp_path, heads, states=("retractor",), registrations=("teeth", "wide"))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    right, wide = face_reg(doc, key, STUDY["right"]), face_reg(doc, key, WIDE)
    assert right["identity"] == "not_assessed" and {k: v for k, v in checks(right).items() if v != "passed"} == {
        "face_identity": "not_assessed"}
    assert checks(wide)["face_fit"] == "failed" and checks(wide)["face_identity"] == "failed"
    assert set(codes(wide, "face_identity")) <= set(faces.INCONSISTENT) and codes(wide, "face_identity")
    assert (wide["identity"], wide["level"]) == ("pair_inconsistent", "approximate")
    assert checks(wide)["face_scale"] == "failed"           # another arch form fits only at another scale
    # R4-08: a pair the platform found inconsistent says nothing of the head's scale - no mismatch from it; nor is
    # the scale verified by the right scan before the clinician confirms that pair
    scale = lambda d: next(x for x in d["frames"] if x["frame_id"] == f"face:{key}")["scale"]  # noqa: E731
    assert scale(doc) == "unverified"
    items = {(i["what"], i["detail"]): i for i in confirmations.items(doc) if i["study_key"] == key}
    cause = items[("face_pair_cause", WIDE)]
    assert cause["decision"] == {"kind": "pair_identity", "subject": {"face_study": key, "with_study": WIDE}}
    assert not review.asked(doc, "pair_identity", cause["decision"]["subject"], "same_patient")
    # the clinician names the cause; the pair stays stopped and is asked no more
    doc = decide(case_dir, doc, "pair_identity", cause["decision"]["subject"], "another_patient",
                 "the scan of another visit", params=FACE_TEST)
    assert face_reg(doc, key, WIDE)["identity"] == "pair_inconsistent"
    assert ("face_pair_cause", WIDE) not in {(i["what"], i["detail"]) for i in confirmations.items(doc)}
    # the right pair confirmed: its teeth verify the head's millimetres, the stopped pair notwithstanding
    doc = decide(case_dir, doc, "pair_identity", {"face_study": key, "with_study": STUDY["right"]}, "same_patient",
                 params=FACE_TEST)
    assert scale(doc) == "verified"
    # with the shipped parameters nothing says inconsistent: the pair waits for the clinician
    doc = manifest.refresh(case_dir)
    assert face_reg(doc, key, WIDE)["identity"] == "pair_inconsistent"          # the cause named still stops (Д-69)
    assert checks(face_reg(doc, key, WIDE))["face_identity"] == "not_assessed"
    assert scale(doc) == "unverified"


def test_a_registration_whose_scan_is_not_in_the_case_gives_no_edge(heads, tmp_path):
    inbox = tmp_path / "inbox"
    for name in ("face.ply", "face_scan.json"):
        (inbox / "retractor").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(heads / "right" / "retractor" / name, inbox / "retractor" / name)
    shutil.copyfile(registration_files(heads)["teeth"], inbox / "teeth.json")
    intake.intake(inbox, tmp_path / "case", {"case_id": "SYNTHPT1", "synthetic": True, "answers": {}}, CLINICIAN)
    doc = manifest.refresh(tmp_path / "case", params=FACE_TEST)
    g = doc["face_registrations"][0]
    assert (g["with_study"], g["transform_id"], g["pairing"]["fixed_result"]) == (None, None, None)
    assert checks(g)["face_inputs"] == "failed" and codes(g, "face_inputs") == ["scan_mesh_not_in_case"]
    assert checks(g)["face_fit"] == "not_assessed" and "units_not_millimetres" in codes(g, "face_fit")
    assert checks(g)["time"] == "not_assessed" and doc["transforms"] == []
    assert link(doc, f"face:{g['face_study']}")["reasons"] == ["face_not_registered"]
    assert [i["what"] for i in confirmations.items(doc) if i["owner"] == "platform" and i["decision"]] == []


# ------------------------------------------------------------------------------------------------ each rule
def _seg(doc: dict, study: str, jaw: str = "upper") -> dict:
    return next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "scan_segmentation"
                and r["study_key"] == study and r["observations"]["jaw"] == jaw)


def _result(doc: dict, result_id: str) -> dict:
    return next(r for r in doc["module_results"] if r["result_id"] == result_id)


def _copy_of_result(doc: dict, source: dict, result_id: str, **changes) -> dict:
    new = copy.deepcopy(source)
    new.update(result_id=result_id, **changes)
    doc["module_results"].append(new)
    return new


def _jaw_lower(doc, reg):
    _seg(doc, STUDY["right"])["observations"]["jaw"] = "lower"


def _units_unknown(doc, reg):
    _seg(doc, STUDY["right"])["observations"]["units_mm"] = None


def _document_withheld(doc, reg):
    _seg(doc, STUDY["right"])["whole_result_blocked"] = True


def _mesh_in_two_studies(doc, reg):
    _copy_of_result(doc, _seg(doc, STUDY["right"]), "dental-seg:99", study_key=STUDY["mirrored"])


def _two_meshes_of_the_jaw(doc, reg):
    other = _copy_of_result(doc, _seg(doc, STUDY["right"]), "dental-seg:98")
    other["observations"]["input_sha256"] = "0" * 64


def _mesh_gone(doc, reg):
    _seg(doc, STUDY["right"])["observations"]["input_sha256"] = "1" * 64


def _surface_of_another_scan(doc, reg):
    _result(doc, reg["pairing"]["moving_result"])["observations"]["surface_sha256"] = "2" * 64


def _a_rest_scan(doc, reg):
    _result(doc, reg["pairing"]["moving_result"])["observations"]["face_state"] = "rest"


def _surface_file_gone(doc, reg):
    """The result is in the case, the surface it names is not (R4-09)."""
    doc["views"] = [v for v in doc["views"] if v["result_id"] != reg["pairing"]["moving_result"]]


def _surface_not_taken(doc, reg):
    """The surface was brought and is not a surface the platform takes: listed with its problem, never shown."""
    next(v for v in doc["views"] if v["result_id"] == reg["pairing"]["moving_result"]).update(
        accepted=False, problem="content")


def _two_states_of_one_surface(doc, reg):
    """A second accepted result of the same surface that says another state (R4-05)."""
    twin = _copy_of_result(doc, _result(doc, reg["pairing"]["moving_result"]), "dental-face:98")
    twin["observations"]["face_state"] = "rest"


def _values(**changes):
    def change(doc, reg):
        for path, value in changes.items():
            at = reg["module_values"]
            *parents, last = path.split("__")
            for k in parents:
                at = at[k]
            at[last] = value
    return change


def _days_apart(doc, reg):
    next(x for x in doc["studies"] if x["study_key"] == reg["face_study"])["days_from_anchor"] = 45


def _undated(doc, reg):
    next(x for x in doc["studies"] if x["study_key"] == reg["face_study"])["days_from_anchor"] = None


def _date_withheld(doc, reg):
    doc["contradictions"].append({"contradiction_id": "c99", "topic": "date", "withholds": "date", "resolved": False,
                                  "sources": [reg["pairing"]["moving_result"]], "codes": []})


TEETH_RULES = [
    # (the change, the check it fails, its state, a code it gives, the identity the platform's checks give)
    (_surface_file_gone, "face_inputs", "failed", "moving_surface_not_in_case", "not_assessed"),
    (_surface_not_taken, "face_inputs", "failed", "moving_surface_not_in_case", "not_assessed"),
    (_two_states_of_one_surface, "face_state", "failed", "states_disagree", "not_assessed"),
    (_jaw_lower, "face_inputs", "failed", "scan_of_another_jaw", "not_assessed"),
    (_units_unknown, "face_inputs", "failed", "scan_units_not_mm", "not_assessed"),
    (_document_withheld, "face_inputs", "failed", "scan_document_withheld", "not_assessed"),
    (_mesh_in_two_studies, "face_inputs", "failed", "scan_mesh_in_several_studies", "not_assessed"),
    (_two_meshes_of_the_jaw, "face_inputs", "failed", "scan_frames_ambiguous", "not_assessed"),
    (_mesh_gone, "face_inputs", "failed", "scan_mesh_not_in_case", "not_assessed"),
    (_surface_of_another_scan, "face_inputs", "failed", "moving_surface_not_in_its_study", "not_assessed"),
    (_a_rest_scan, "face_state", "failed", "state=rest", "not_assessed"),
    (_values(moving_state="rest"), "face_state", "failed", "registration_state=rest", "not_assessed"),
    (_values(scale_estimated=False), "face_scale", "not_assessed", "scale_not_estimated", "not_assessed"),
    (_values(scale=1.02), "face_scale", "failed", "scale_mismatch", "not_assessed"),
    (_values(fit__converged=False), "face_fit", "failed", "converged=false", "not_assessed"),
    (_values(fit__residual_median=0.11), "face_fit", "failed", "residual_median_above_bound", "pair_inconsistent"),
    (_values(fit__residual_p95=0.31), "face_fit", "failed", "residual_p95_above_bound", "pair_inconsistent"),
    (_values(fit__used_fraction=0.94), "face_fit", "failed", "used_fraction_below_bound", "pair_inconsistent"),
    (_values(fit__stability=0.19), "face_fit", "failed", "stability_below_bound", "not_assessed"),
    # a residual's bound that is not below the band dental-face counted its points within cannot fail (R4-16)
    (_values(fit__band_final=0.25), "face_fit", "not_assessed", "bound_not_below_band:face_teeth_fit_p95_mm",
     "not_assessed"),
    (_values(fit__band_final=0.1), "face_fit", "not_assessed", "bound_not_below_band:face_teeth_fit_median_mm",
     "not_assessed"),
    (_values(mirror__verdict="undetermined"), "face_mirror", "failed", "mirror_not_excluded", "not_assessed"),
    # dental-face found the scan as given fitting better, by its own ratio - and not by the platform's bound (Д-135)
    (_values(mirror__cost_given=0.14), "face_mirror", "failed", "cost_ratio_above_bound", "not_assessed"),
    (_values(mirror__cost_mirrored=None), "face_mirror", "not_assessed", "mirror_costs_not_given", "not_assessed"),
    (_values(mirror__verdict="mirrored_copy_fits_better"), "face_mirror", "failed", "laterality_conflict",
     "not_assessed"),
    (_days_apart, "time", "failed", "gap_days=45", "not_assessed"),
    (_undated, "time", "not_assessed", "undated:", "not_assessed"),
    (_date_withheld, "time", "not_assessed", "date_withheld:", "not_assessed"),
]


@pytest.mark.parametrize("change,check,state,code,identity", TEETH_RULES,
                         ids=[r[3].rstrip(":").replace("=", "_").replace(":", "_") + f"-{i}"
                              for i, r in enumerate(TEETH_RULES)])
def test_each_rule_of_a_registration_with_the_teeth(fresh, change, check, state, code, identity):
    """The right head's registration holds every check of the geometry (the test above; its identity is never the
    platform's to pass). One thing changed in what the case holds of it - a document no builder makes, read by the
    rules themselves: the one check that sees it does not pass, with its code; the pair is never geometric, and the
    platform's own word on its identity is an inconsistency only where the surfaces do not fit as one anatomy -
    otherwise «не оцінено». The scale is the teeth's to confirm only when the inputs, the state, the scale and the
    fit all hold, the pair is not stopped, and the clinician confirmed whose teeth they are."""
    _, stored = fresh
    doc = copy.deepcopy(stored)
    reg = face_reg(doc, face_studies(doc)["retractor"], STUDY["right"])
    before = {c["check"]: c["state"] for c in faces.teeth_checks(doc, reg, FACE_TEST)}
    assert before.pop("face_identity") == "not_assessed" and set(before.values()) == {"passed"}
    change(doc, reg)
    found = {c["check"]: c for c in faces.teeth_checks(doc, reg, FACE_TEST)}
    assert found[check]["state"] == state, found[check]
    assert any(c.startswith(code) for c in found[check]["codes"]), found[check]
    # nothing else that the change does not touch moves
    untouched = {"face_inputs": ("face_state", "face_scale", "face_mirror", "time"),
                 "face_state": ("face_inputs", "face_scale", "face_mirror", "face_fit", "time"),
                 "face_scale": ("face_inputs", "face_state", "face_mirror", "face_fit", "time"),
                 "face_fit": ("face_inputs", "face_state", "face_scale", "face_mirror", "time"),
                 "face_mirror": ("face_inputs", "face_state", "face_scale", "face_fit", "time"),
                 "time": ("face_inputs", "face_state", "face_scale", "face_mirror", "face_fit")}
    if change is not _surface_of_another_scan:                # without its scan the state cannot be told either
        assert all(found[k]["state"] == "passed" for k in untouched[check]), {k: found[k]["state"] for k in found}
    assert found["face_identity"]["state"] == {"pair_inconsistent": "failed"}.get(identity, "not_assessed")
    derived = faces.derive(doc, FACE_TEST, {})
    at = [g["face_registration_id"] for g in doc["face_registrations"]].index(reg["face_registration_id"])
    assert derived["registrations"][at]["level"] == "approximate"
    assert derived["platform"][reg["face_registration_id"]][0] == identity
    side = derived["platform"][reg["face_registration_id"]][1]
    not_crossed = ("mirror_not_excluded", "cost_ratio_above_bound", "mirror_costs_not_given")
    assert side == ("laterality_not_cross_checked" if code in not_crossed else
                    "laterality_conflict" if code == "laterality_conflict" else "agrees")
    # a check of its own that failed stops the pair whatever anybody answers (Д-133): the inputs, the state, a fit
    # that failed without being the pair's inconsistency (which stops as that, its cause the clinician's to name)
    want = {"face_inputs": ["face_inputs_failed"], "face_state": ["face_state_failed"]}.get(check, [])
    if check == "face_fit" and state == "failed" and identity != "pair_inconsistent":
        want = ["face_fit_failed"]
    if change is _surface_of_another_scan:                    # without its scan the state cannot be told either
        want = ["face_inputs_failed", "face_state_failed"]
    assert faces.check_stops(list(found.values())) == want
    # the scale: nobody confirmed whose teeth these are - nothing is verified; a factor outside the tolerance of a
    # pair that holds is a mismatch all the same
    assert derived["scales"][reg["face_study"]] == ("mismatch" if code == "scale_mismatch" else "unverified")
    # ... and with the clinician's confirmation of the pair: verified only where the inputs, the state, the scale
    # and the fit all hold and the pair is not stopped (a side in conflict stops it: R4-08)
    confirmed = {faces.pair_of(reg): {"pair_identity": {"answer": "same_patient"}}}
    scale = faces.derive(doc, FACE_TEST, confirmed)["scales"][reg["face_study"]]
    assert scale == ("mismatch" if code == "scale_mismatch" else
                     "verified" if check == "time" or code in not_crossed else "unverified"), scale


def test_a_scan_of_the_lower_jaw_or_of_two_studies_gives_no_edge(fresh):
    """Only the upper jaw ties the face to the cranium (brief 5.3): a registration whose mesh a dental-seg document
    calls the lower jaw's, or whose mesh two studies hold, has no frame to end in - the builder makes no edge of it
    and the parser refuses one."""
    _, stored = fresh
    for change in (_jaw_lower, _mesh_in_two_studies):
        doc = copy.deepcopy(stored)
        reg = face_reg(doc, face_studies(doc)["retractor"], STUDY["right"])
        change(doc, reg)
        p = faces.pairing(doc["module_results"], _result(doc, reg["result_id"]), reg["module_values"])
        assert p["to"] is None
        problems = faces.structure_problems(doc)
        assert any("its transform is not its own" in x or "its pairing is not" in x for x in problems), problems
        geometry = {g["result_id"]: {**g["module_values"], "kind": g["kind"], "matrix": [[1, 0, 0, 0], [0, 1, 0, 0],
                                                                                         [0, 0, 1, 0], [0, 0, 0, 1]]}
                    for g in doc["face_registrations"]}
        regs, edges, _, _ = faces.observe(doc["module_results"], geometry)
        made = next(g for g in regs if g["face_registration_id"] == reg["face_registration_id"])
        assert made["transform_id"] is None and reg["transform_id"] not in {e["transform_id"] for e in edges}


def _region_unknown(doc, reg):
    reg["module_values"]["region"]["name"] = "cheeks"


def _no_region(doc, reg):
    reg["module_values"]["region"] = None


def _fixed_in_two_studies(doc, reg):
    _copy_of_result(doc, _result(doc, reg["pairing"]["fixed_result"]), "dental-face:99",
                    study_key=face_studies(doc)["smile"])


def _moving_in_two_studies(doc, reg):
    _copy_of_result(doc, _result(doc, reg["pairing"]["moving_result"]), "dental-face:97",
                    study_key=face_studies(doc)["smile"])


def _fixed_gone(doc, reg):
    _result(doc, reg["pairing"]["fixed_result"])["observations"]["surface_sha256"] = "3" * 64


def _fixed_surface_file_gone(doc, reg):
    doc["views"] = [v for v in doc["views"] if v["result_id"] != reg["pairing"]["fixed_result"]]


STATES_RULES = [
    (_region_unknown, "face_region", "failed", "region_not_known"),
    (_no_region, "face_region", "failed", "region=null"),
    # marks ten times too large cover the whole face and register all the same: the share says so (R4-03)
    (_values(region__area_share=0.21), "face_region", "failed", "region_share_above_bound"),
    (_values(region__area_share=1.0), "face_region", "failed", "region_share_above_bound"),
    (_fixed_in_two_studies, "face_inputs", "failed", "fixed_surface_in_several_studies"),
    (_moving_in_two_studies, "face_inputs", "failed", "moving_surface_in_several_studies"),
    # the region is marked on the fixed surface: a count of its triangles that is not the fixed scan's own
    (_values(region__surface_triangles=1742000), "face_inputs", "failed", "region_not_of_the_fixed_surface"),
    (_fixed_gone, "face_inputs", "failed", "fixed_surface_not_in_another_study"),
    (_fixed_surface_file_gone, "face_inputs", "failed", "fixed_surface_not_in_case"),
    (_surface_file_gone, "face_inputs", "failed", "moving_surface_not_in_case"),
    (_values(scale_estimated=True), "face_scale", "not_assessed", "scale_estimated_between_face_scans"),
    (_values(fit__converged=False), "face_fit", "failed", "converged=false"),
    (_values(mirror__verdict="mirrored_copy_fits_better"), "face_mirror", "failed", "laterality_conflict"),
    (_days_apart, "time", "failed", "gap_days=45"),
]


@pytest.mark.parametrize("change,check,state,code", STATES_RULES, ids=[r[3].replace("=", "_") for r in STATES_RULES])
def test_each_rule_of_a_registration_of_two_face_scans(fresh, change, check, state, code):
    """The same for a pair of two face scans, both in millimetres by their own references and with a floor a
    forehead's fit clears (so that every check but the identity passes before the change): one thing changed, the
    check that sees it does not pass; the identity is never the platform's (brief 10), the level never geometric."""
    _, stored = fresh
    doc = copy.deepcopy(stored)
    f = face_studies(doc)
    reg = face_reg(doc, f["rest"], f["retractor"])
    scales = {k: "verified" for k in f.values()}
    before = {c["check"]: c["state"] for c in faces.states_checks(doc, reg, FACE_SLIDING, scales)}
    assert before.pop("face_identity") == "not_assessed" and before.pop("face_mirror") in ("passed", "failed")
    assert set(before.values()) == {"passed"}, before
    change(doc, reg)
    if change is _fixed_in_two_studies or change is _fixed_gone:      # the builder would find no study to pair with
        reg["with_study"] = faces.pairing(doc["module_results"], _result(doc, reg["result_id"]),
                                          reg["module_values"])["with_study"]
    found = {c["check"]: c for c in faces.states_checks(doc, reg, FACE_SLIDING, scales)}
    assert found[check]["state"] == state and any(c.startswith(code) for c in found[check]["codes"]), found[check]
    assert (found["face_identity"]["state"], found["face_identity"]["codes"]) == (
        "not_assessed", ["faces_are_not_compared_for_identity"])
    # what stops the pair whatever anybody answers (Д-133): its inputs, its region, its fit - never its scale or the
    # days between the two scans, which are said
    want = {"face_inputs": ["face_inputs_failed"], "face_region": ["face_region_failed"],
            "face_fit": ["face_fit_failed"]}.get(check, []) if state == "failed" else []
    assert faces.check_stops(list(found.values())) == want


def test_the_marked_region_is_no_larger_than_the_platforms_bound_allows(fresh):
    """R4-03. The region check reads dental-face's own share of the surface: «не оцінено» while the platform's bound
    is not set (the shipped file sets none), passed at or under it, failed above it - each with the numbers shown."""
    _, stored = fresh
    doc = copy.deepcopy(stored)
    f = face_studies(doc)
    reg = face_reg(doc, f["rest"], f["retractor"])
    share = reg["module_values"]["region"]["area_share"]
    assert 0.03 < share < 0.15

    def region(params):
        return next(c for c in faces.states_checks(doc, reg, params, {}) if c["check"] == "face_region")

    values = {f"region=forehead_glabella", f"triangles={reg['module_values']['region']['triangles']}",
              f"surface_triangles={reg['module_values']['region']['surface_triangles']}",
              f"area_share={round(share, 4)}"}
    unset = region(P.Params.for_test(**PHASE2))
    assert unset["state"] == "not_assessed" and "param_not_set:face_region_max_share" in unset["codes"]
    assert values <= set(unset["codes"])
    assert region(P.load())["state"] == "not_assessed"                       # the shipped file
    for bound, state in ((share, "passed"), (share + 0.01, "passed"), (share - 0.001, "failed")):
        c = region(P.Params.for_test(**PHASE2, face_region_max_share=bound))
        assert c["state"] == state and values <= set(c["codes"]), (bound, c)
    assert "region_share_above_bound" in region(P.Params.for_test(**PHASE2, face_region_max_share=0.01))["codes"]


def test_the_scales_of_two_face_scans_are_each_ones_own(fresh):
    """The fit of two face scans is rigid: its numbers are millimetres only where the fixed scan's are, and the
    pair's scale holds only where both scans' own references do - never one scan's taken for the other."""
    _, stored = fresh
    doc = copy.deepcopy(stored)
    f = face_studies(doc)
    reg = face_reg(doc, f["rest"], f["retractor"])

    def of(scales):
        return {c["check"]: c for c in faces.states_checks(doc, reg, FACE_SLIDING, scales)}

    both = of({f["rest"]: "verified", f["retractor"]: "verified"})
    assert both["face_scale"]["state"] == "passed" and both["face_fit"]["state"] == "passed"
    moving_only = of({f["rest"]: "verified", f["retractor"]: "unverified"})
    assert moving_only["face_scale"]["codes"] == [f"scale_unverified:{f['retractor']}"]
    assert moving_only["face_fit"]["state"] == "not_assessed" and "units_not_millimetres" in moving_only[
        "face_fit"]["codes"]
    fixed_only = of({f["rest"]: "unverified", f["retractor"]: "verified"})
    assert fixed_only["face_scale"]["state"] == "not_assessed" and fixed_only["face_fit"]["state"] == "passed"
    # a scale that is only declared is no millimetres either (R4-02)
    declared = of({f["rest"]: "verified", f["retractor"]: "declared"})
    assert (declared["face_scale"]["state"], declared["face_scale"]["codes"]) == (
        "not_assessed", [f"scale_declared:{f['retractor']}"])
    assert declared["face_fit"]["state"] == "not_assessed" and "units_not_millimetres" in declared["face_fit"]["codes"]
    wrong = of({f["rest"]: "mismatch", f["retractor"]: "verified"})
    assert (wrong["face_scale"]["state"], wrong["face_scale"]["codes"]) == ("failed", [f"scale_mismatch:{f['rest']}"])
    assert of({})["face_scale"]["state"] == "not_assessed"           # nothing known of either: never assumed


def test_a_contradiction_on_a_face_scans_own_result_stops_its_pairs_and_the_merge(fresh):
    """No module's rule contradicts a face scan's result today (dental-face reads no stage, age or date). The rule is
    there for the day one does: a contradiction that withholds a face result the pair rests on stops the pair's
    link, and with no face scan placed the merge with the teeth is not shown - named as a contradiction. A document
    no builder makes yet, derived by the rules themselves."""
    case_dir, doc = fresh
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_TEST)
    f = face_studies(doc)
    assert link(doc, f"face:{f['retractor']}")["path"] and output(doc, "face_with_teeth")["assessment"] == "available"
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    changed = copy.deepcopy(doc)
    changed["contradictions"].append({"contradiction_id": "c99", "topic": "date", "withholds": "numbers",
                                      "resolved": False, "sources": [teeth["pairing"]["moving_result"]],
                                      "codes": []})
    assert faces.stopped_by_contradiction(changed, face_reg(changed, f["retractor"], STUDY["right"]))
    registration.apply(changed, FACE_TEST)
    own = link(changed, f"face:{f['retractor']}")
    assert (own["level"], own["path"]) == ("semantic", []) and "contradiction_unresolved" in own["reasons"]
    # the other states reach the avatar only through that scan: stopped with it
    for state in ("rest", "smile"):
        assert link(changed, f"face:{f[state]}")["path"] == []
    validation_of, _ = capabilities.validation_entries(changed["module_results"])
    merged = next(o for o in capabilities.assess(changed, validation_of) if o["output_id"] == "face_with_teeth")
    assert (merged["assessment"], merged["reason"]) == ("not_assessed", "contradiction_unresolved")
    assert f"face={f['retractor']}:link=contradiction_unresolved" in merged["codes"]
    # resolved, it stops nothing
    changed["contradictions"][-1]["resolved"] = True
    registration.apply(changed, FACE_TEST)
    assert link(changed, f"face:{f['retractor']}")["path"]


def test_a_registration_that_did_not_hold_gives_no_edge_and_is_asked_again(fused, heads, tmp_path):
    """dental-face writes a fit that does not hold too, with `registered: false` and its reason (here: the two files
    as they are, which nothing aligned). The case keeps it as what it is: no transform, the fit failed with the
    module's reason, nothing of the scale, the mirror or the identity assessed, the face scan not placed, no level
    of a layer - and the queue asks dental-face for a registration again."""
    case_dir = copy_of(fused, tmp_path)
    add_faces(case_dir, tmp_path, heads, states=("retractor",), registrations=("unaligned",))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    assert case.problems(doc, params=FACE_TEST) == []
    key = face_studies(doc)["retractor"]
    g = face_reg(doc, key, STUDY["right"])
    mv = g["module_values"]
    assert mv["registered"] is False and mv["reason"] and (mv["scale"], mv["fit"]) == (None, None)
    assert g["transform_id"] is None and doc["null_reasons"][
        f"/face_registrations/{doc['face_registrations'].index(g)}/transform_id"] == {
        "reason": "not_applicable", "codes": ["registered=false"]}
    assert not [t for t in doc["transforms"] if t["method"].startswith("dental-face")]
    c = checks(g)
    assert (c["face_inputs"], c["face_state"]) == ("passed", "passed")
    assert c["face_fit"] == "failed" and codes(g, "face_fit") == ["registered=false", f"reason={mv['reason']}"]
    assert (c["face_scale"], c["face_mirror"], c["face_identity"]) == ("not_assessed", "not_assessed", "not_assessed")
    # it placed nothing: its level is no layer's (R4-17), and the page says so in its own words
    assert codes(g, "face_identity") == ["not_registered"] and (g["identity"], g["level"]) == (
        "not_assessed", "semantic")
    html_uk = page.render(doc, lang="uk", params=FACE_TEST, actor=CLINICIAN)
    table = html_uk[html_uk.index(page.term("page_face_registrations", "uk")):]       # its row among the registrations
    row = table[table.index(f"<code>{g['face_registration_id']}</code>"):]
    row = row[:row.index("</tr>")]
    assert page.term("face_registration_not_held", "uk") in row
    assert page.term("level_approximate", "uk") not in row and page.term("approximate_link", "uk") not in row
    res = next(r for r in doc["module_results"] if r["result_id"] == g["result_id"])
    assert res["accepted"] and "registered=false" in res["module_blocks"] and f"reason={mv['reason']}" in res[
        "module_blocks"]
    own = link(doc, f"face:{key}")
    assert (own["level"], own["path"], own["reasons"], own["scale"]) == ("semantic", [], ["face_not_registered"],
                                                                         "unverified")
    assert output(doc, "face_with_teeth")["assessment"] == "not_assessed"
    assert scene.scene(doc, None, FACE_TEST)["placed"] == []
    # asked of dental-face again, and nothing asked of the clinician about a pair that has no transform
    asked = [(i["owner"], i["what"]) for i in confirmations.items(doc) if i["study_key"] == key]
    assert ("dental-face", "face_teeth_registration_missing") in asked
    assert not [w for o, w in asked if w.startswith("face_pair")]
    # ... and the request names what dental-face said of the attempt (its mirrored copy did not hold either)
    again = next(i for i in confirmations.items(doc) if i["what"] == "face_teeth_registration_missing")
    assert f"attempt={g['face_registration_id']}:reason={mv['reason']}" in again["codes"]
    assert g["result_id"] in again["evidence"] and not [c for c in again["codes"] if "mirror=" in c]
    subject = {"face_study": key, "with_study": STUDY["right"]}
    assert not review.asked(doc, "pair_identity", subject, "same_patient")
    assert not review.asked(doc, "pair_side", subject, "side_agrees")
    assert review.asked(doc, "pair_identity", subject, "another_patient")       # a cause is always taken
    # a pair that holds nothing but the attempt is still its records: a cause named on it rests on them, and goes
    # stale with them like any other decision
    res = {r["result_id"]: r["sha256"] for r in doc["module_results"]}
    want = sorted({res[g["result_id"]]} | {res[v] for v in g["pairing"].values() if v is not None})
    assert len(want) >= 2 and review.basis(doc, "pair_identity", subject) == want
    doc = decide(case_dir, doc, "pair_identity", subject, "another_patient", "a wrong file", params=FACE_TEST)
    [named] = [d for d in doc["review"]["decisions"] if d["kind"] == "pair_identity"]
    assert (named["basis"], named["state"], named["answer"]) == (want, "applied", "another_patient")
    # the clinician said the scan visit is another patient's: dental-face is no longer asked to register the face
    # scan with it (the re-check of phase 4: the queue went on asking for the same two files) - only with the
    # case's other upper scans; revoked, it is asked again
    def offered(d):
        return [c for i in confirmations.items(d) if i["what"] == "face_teeth_registration_missing"
                for c in i["codes"] if c.startswith("scan=")]

    assert f"scan={STUDY['right']}" not in offered(doc) and offered(doc)
    doc = decide(case_dir, doc, "pair_identity", subject, "revoked", "asked again", params=FACE_TEST)
    assert f"scan={STUDY['right']}" in offered(doc)


def test_an_attempt_that_did_not_hold_weighs_nothing_on_the_pair_another_registration_places(fused, heads,
                                                                                            tmp_path):
    """R4-10. A registration that did not hold is no evidence either way: beside one that holds, it neither makes
    the pair wait nor asks the clinician anything (its mirror check tells nothing, which is no doubt about the side),
    it is no part of what a confirmation rests on, and dental-face is asked for nothing more."""
    case_dir = copy_of(fused, tmp_path)
    add_faces(case_dir, tmp_path, heads, states=("retractor",), registrations=("unaligned", "teeth"))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    subject = {"face_study": key, "with_study": STUDY["right"]}
    both = [g for g in doc["face_registrations"] if g["face_study"] == key]
    assert sorted(g["module_values"]["registered"] for g in both) == [False, True]
    failed = next(g for g in both if not g["module_values"]["registered"])
    held = next(g for g in both if g["module_values"]["registered"])
    assert (failed["side"], failed["level"], held["side"], held["level"]) == (
        "laterality_not_cross_checked", "semantic", "agrees", "approximate")
    assert ("dental-face", "face_teeth_registration_missing") not in [
        (i["owner"], i["what"]) for i in confirmations.items(doc) if i["study_key"] == key]
    # the side: the registration that holds found no sign of mirroring - nothing to ask, whatever the attempt says
    assert not review.asked(doc, "pair_side", subject, "side_agrees")
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    asked = [i["what"] for i in confirmations.items(doc) if i["study_key"] == key and i["what"].startswith("face_pair")]
    assert asked == ["face_pair_identity"]
    doc = decide(case_dir, doc, "pair_identity", subject, "same_patient", params=FACE_TEST)
    own = link(doc, f"face:{key}")
    assert own["path"] and (own["level"], own["reasons"], own["side"]) == ("approximate", [], "confirmed_by_clinician")
    # the confirmation rests on the registration that held: the attempt keeps its own words - never «confirmed by
    # the clinician» on the page of a registration that placed nothing (the re-check of phase 4)
    regs = {g["module_values"]["registered"]: g for g in doc["face_registrations"] if g["face_study"] == key}
    assert (regs[True]["identity"], regs[False]["identity"]) == ("confirmed_by_clinician", "not_assessed")
    assert (regs[True]["side"], regs[False]["side"]) == ("agrees", "laterality_not_cross_checked")
    decision = next(d for d in doc["review"]["decisions"] if d["subject"] == subject)
    res = {r["result_id"]: r["sha256"] for r in doc["module_results"]}
    assert decision["state"] == "applied" and res[failed["result_id"]] not in decision["basis"]
    assert res[held["result_id"]] in decision["basis"]
    # the attempt taken away: the confirmation stands, the scan stays placed
    doc = decide(case_dir, doc, "result_use", {"result_sha256": res[failed["result_id"]]}, "not_used",
                 "the files were not aligned", params=FACE_TEST)
    assert [x["module_values"]["registered"] for x in doc["face_registrations"] if x["face_study"] == key] == [True]
    assert next(d for d in doc["review"]["decisions"] if d["subject"] == subject)["state"] == "applied"
    assert link(doc, f"face:{key}")["path"]


def test_an_attempt_whose_mirrored_copy_fitted_is_named_to_who_registers_again(fused, heads, tmp_path):
    """dental-face writes `registered: false` with the verdict «the mirrored copy fits better» when the file as
    given lies nowhere near the scan and its mirror image registers (its fit.verdict). Such an attempt placed
    nothing and weighs nothing (R4-10): it is no contradiction and stops no pair - a registration that holds brings
    the pair's own verdict. But what the module said is not lost: the request to register again names it, since a
    file that keeps failing may be a mirror image. (The file here is the attempt dental-face wrote, with that
    verdict set as the module writes it in such a case.)"""
    case_dir = copy_of(fused, tmp_path)
    inbox = tmp_path / "inbox-mirrored-attempt"
    (inbox / "retractor").mkdir(parents=True)
    for name in ("face_scan.json", "face.ply"):
        shutil.copyfile(heads / "right" / "retractor" / name, inbox / "retractor" / name)
    attempt = json.loads(registration_files(heads, "right", ("unaligned",))["unaligned"].read_text(encoding="utf-8"))
    assert attempt["registered"] is False and attempt["reason"] == "too_few_points"
    attempt["mirror"].update(verdict="mirrored_copy_fits_better", mirrored_registered=True, cost_mirrored=0.2)
    (inbox / "attempt.json").write_text(json.dumps(attempt), encoding="utf-8")
    doc = bring(case_dir, inbox, params=FACE_TEST)
    assert case.problems(doc, params=FACE_TEST) == []
    key = face_studies(doc)["retractor"]
    [g] = [x for x in doc["face_registrations"] if x["face_study"] == key]
    assert g["module_values"]["registered"] is False
    assert g["module_values"]["mirror"]["verdict"] == "mirrored_copy_fits_better"

    def of_the_face(d) -> list:           # the case's own side contradiction is the mirrored scan visit's (phase 2)
        return [c for c in d["contradictions"] if c["topic"] == "laterality"
                and any(x.startswith("dental-face") for x in c["sources"])]

    assert of_the_face(doc) == []
    assert checks(g)["face_mirror"] == "not_assessed" and (g["level"], g["transform_id"]) == ("semantic", None)
    assert link(doc, f"face:{key}")["reasons"] == ["face_not_registered"]
    again = next(i for i in confirmations.items(doc) if i["what"] == "face_teeth_registration_missing")
    rid = g["face_registration_id"]
    assert again["study_key"] == key and g["result_id"] in again["evidence"]
    assert f"attempt={rid}:reason=too_few_points" in again["codes"]
    assert f"attempt={rid}:mirror=mirrored_copy_fits_better" in again["codes"]
    assert not [i for i in confirmations.items(doc) if i["what"].startswith("face_pair")]
    # beside a registration that holds, the attempt changes nothing: that one's own verdict is the pair's
    second = tmp_path / "inbox-held"
    second.mkdir()
    shutil.copyfile(registration_files(heads)["teeth"], second / "teeth.json")
    doc = bring(case_dir, second, params=FACE_TEST)
    held = next(x for x in doc["face_registrations"] if x["face_study"] == key and x["module_values"]["registered"])
    assert held["side"] == "agrees" and of_the_face(doc) == []
    assert link(doc, f"face:{key}")["reasons"] == ["awaiting_clinician", "scan_not_placed"]
    assert not [i for i in confirmations.items(doc) if i["what"] == "face_teeth_registration_missing"]


def test_two_results_of_one_surface_that_disagree_on_its_state_are_a_contradiction(fresh, heads, tmp_path):
    """R4-05. The same surface imported twice, once as a retractor scan and once as a rest scan: which is right no
    file's place in a list decides. The study's state is unknown, the state check fails with both states named, both
    results are withheld by a contradiction of their own, the pair is stopped and asks nothing - until the
    clinician decides which result is not used."""
    case_dir, doc = fresh
    f = face_studies(doc)
    key = f["retractor"]
    twin = json.loads((heads / "right" / "retractor" / "face_scan.json").read_text(encoding="utf-8"))
    twin["state"] = "rest"
    inbox = tmp_path / "inbox-twin" / "retractor"
    inbox.mkdir(parents=True)
    (inbox / "face_scan.json").write_text(json.dumps(twin), encoding="utf-8")
    shutil.copyfile(heads / "right" / "retractor" / "face.ply", inbox / "face.ply")
    doc = bring(case_dir, inbox.parent, answers={sha(inbox / "face_scan.json"): {"study": key}}, params=FACE_TEST)
    assert case.problems(doc, params=FACE_TEST) == []
    study = next(x for x in doc["studies"] if x["study_key"] == key)
    scans = [r for r in doc["module_results"] if r["accepted"] and r["kind"] == "face_scan" and r["study_key"] == key]
    assert len(scans) == 2 and study["face_scan_state"] == "unknown"
    g = face_reg(doc, key, STUDY["right"])
    assert checks(g)["face_state"] == "failed"
    assert codes(g, "face_state") == ["states_disagree", "state=rest", "state=retractor"]
    found = [c for c in doc["contradictions"] if c["topic"] == "face_state"]
    assert len(found) == 1 and found[0]["withholds"] == "result"
    assert found[0]["sources"] == sorted(r["result_id"] for r in scans)
    assert found[0]["codes"][0] == f"face_study={key}" and len(found[0]["codes"]) == 3
    own = link(doc, f"face:{key}")
    assert own["path"] == [] and "contradiction_unresolved" in own["reasons"]
    assert output(doc, "face_3d")["reason"] == "contradiction_unresolved"
    assert not [i for i in confirmations.items(doc) if i["what"] in ("face_pair_identity", "face_pair_side")
                and i["study_key"] == key]
    listed = [i for i in confirmations.items(doc) if i["what"] == "contradiction"
              and i["detail"] == found[0]["contradiction_id"]]
    assert len(listed) == 1 and "topic=face_state" in listed[0]["codes"]
    # whichever of the two files comes first, the answer is the same: nothing rests on the order
    swapped = copy.deepcopy(doc)
    a, b = (next(r for r in swapped["module_results"] if r["result_id"] == x["result_id"]) for x in scans)
    a["observations"]["face_state"], b["observations"]["face_state"] = (b["observations"]["face_state"],
                                                                        a["observations"]["face_state"])
    assert codes({"checks": faces.teeth_checks(swapped, face_reg(swapped, key, STUDY["right"]), FACE_TEST)},
                 "face_state") == ["states_disagree", "state=rest", "state=retractor"]
    # the clinician decides the wrong import is not used: one state again, no contradiction
    wrong = next(r for r in scans if r["observations"]["face_state"] == "rest")
    doc = decide(case_dir, doc, "result_use", {"result_sha256": wrong["sha256"]}, "not_used", "imported as rest",
                 params=FACE_TEST)
    assert not [c for c in doc["contradictions"] if c["topic"] == "face_state"]
    assert next(x for x in doc["studies"] if x["study_key"] == key)["face_scan_state"] == "retractor"
    assert checks(face_reg(doc, key, STUDY["right"]))["face_state"] == "passed"


def test_a_result_without_its_surface_is_no_scan_to_place(fused, heads, tmp_path):
    """R4-09. dental-face's result and a registration brought without the surface that result names: the result is
    taken, and nothing can be shown of the scan - so its registration's inputs fail, the scan is not placed, no
    confirmation is asked, the merge with the teeth is not available, and the scene says why the study is listed."""
    case_dir = copy_of(fused, tmp_path)
    inbox = tmp_path / "inbox-bare"
    (inbox / "retractor").mkdir(parents=True)
    shutil.copyfile(heads / "right" / "retractor" / "face_scan.json", inbox / "retractor" / "face_scan.json")
    shutil.copyfile(registration_files(heads)["teeth"], inbox / "teeth.json")
    doc = bring(case_dir, inbox, params=FACE_TEST)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    assert case.problems(doc, params=FACE_TEST) == []
    key = face_studies(doc)["retractor"]
    assert not [v for v in doc["views"] if v["structure"] == "face"]
    g = face_reg(doc, key, STUDY["right"])
    assert g["transform_id"] and checks(g)["face_inputs"] == "failed"
    assert codes(g, "face_inputs") == ["moving_surface_not_in_case"]
    assert link(doc, f"scan:{STUDY['right']}:upper")["path"]                    # the scan itself is placed
    own = link(doc, f"face:{key}")
    assert (own["level"], own["path"]) == ("semantic", []) and own["reasons"][0] == "face_inputs_failed"
    subject = {"face_study": key, "with_study": STUDY["right"]}
    assert not review.asked(doc, "pair_identity", subject, "same_patient")
    assert not [i for i in confirmations.items(doc) if i["what"].startswith("face_pair") and i["study_key"] == key]
    assert output(doc, "face_with_teeth")["assessment"] == "not_assessed"
    assert f"face={key}:link=face_inputs_failed" in output(doc, "face_with_teeth")["codes"]
    assert f"face={key}:surface=missing" in output(doc, "face_3d")["codes"]
    sc = scene.scene(doc, None, FACE_TEST)
    assert sc["placed"] == [] and sc["alone"] == []
    listed = next(n for n in sc["not_drawn"] if n["study_key"] == key)
    assert listed["codes"] == ["face_surface_not_held"]
    assert page.term("scene_face_surface_not_held", "uk") and page.term("link_reason_face_inputs_failed", "uk")
    # a scale estimated on a surface the case does not hold says nothing of the scan either
    assert next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")["scale"] == "unverified"


def test_a_dental_face_result_under_another_pseudonym_is_not_this_cases(fused, heads, tmp_path):
    """R4-06. dental-face registers a scan under the patient's pseudonym (the clinic's ID table); a result that
    names another one is another patient's, or a case mistyped at its import. It is listed and not taken - the scan
    and its registration alike - and nothing of that study is shown."""
    case_dir = copy_of(fused, tmp_path)
    inbox = tmp_path / "inbox-other"
    (inbox / "retractor").mkdir(parents=True)
    shutil.copyfile(heads / "right" / "retractor" / "face.ply", inbox / "retractor" / "face.ply")
    for src, name in ((heads / "right" / "retractor" / "face_scan.json", "retractor/face_scan.json"),
                      (registration_files(heads)["teeth"], "teeth.json")):
        d = json.loads(src.read_text(encoding="utf-8"))
        d["case_id"] = "OTHERPT9"
        (inbox / name).write_text(json.dumps(d), encoding="utf-8")
    rep = manifest.report(case_dir)
    assert rep["case_id"] == "SYNTHPT1"
    doc = bring(case_dir, inbox, params=FACE_TEST)
    assert case.problems(doc, params=FACE_TEST) == []
    mine = [r for r in doc["module_results"] if r["module"] == "dental-face"]
    assert len(mine) == 2 and not any(r["accepted"] for r in mine)
    assert {r["rejection"]["code"] for r in mine} == {"subject_of_another_case"}
    assert "OTHERPT9" not in json.dumps(doc)
    assert doc["face_registrations"] == [] and not [v for v in doc["views"] if v["structure"] == "face"]
    assert not [t for t in doc["transforms"] if t["method"].startswith("dental-face")]
    assert output(doc, "face_3d")["reason"] == "result_not_accepted"
    assert scene.scene(doc, None, FACE_TEST)["alone"] == []
    assert page.term("rejection_subject_of_another_case", "uk") in page.render(doc, lang="uk", params=FACE_TEST,
                                                                             actor=CLINICIAN)
    # the same files under the case's own pseudonym are taken (the heads are made under it)
    assert json.loads((heads / "right" / "retractor" / "face_scan.json").read_text())["case_id"] == rep["case_id"]


def test_a_face_scans_own_day_is_checked_against_the_declared_one(fused, heads, tmp_path):
    """R4-06. The day dental-face's registered import counted from the patient's anchor travels with the scan; a
    declared day that differs is a contradiction on the date (it withholds the study's place in time, never its
    result) - the clinician's declaration is never silently overruled, nor the module's day silently dropped."""
    case_dir = copy_of(fused, tmp_path)
    inbox = tmp_path / "inbox-dated"
    (inbox / "retractor").mkdir(parents=True)
    shutil.copyfile(heads / "right" / "retractor" / "face.ply", inbox / "retractor" / "face.ply")
    d = json.loads((heads / "right" / "retractor" / "face_scan.json").read_text(encoding="utf-8"))
    d["days_from_anchor"] = 3
    (inbox / "retractor" / "face_scan.json").write_text(json.dumps(d), encoding="utf-8")
    from dentalcase import declare
    doc = bring(case_dir, inbox, day=3, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    scan_result = next(r for r in doc["module_results"] if r["kind"] == "face_scan")
    assert scan_result["module_dates"] == [{"where": "scan", "days_from_anchor": 3}]
    assert not [c for c in doc["contradictions"] if c["topic"] == "date"]
    declare.declare(case_dir, CLINICIAN, days_from_anchor={key: 10})
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    found = [c for c in doc["contradictions"] if c["topic"] == "date"]
    assert len(found) == 1 and found[0]["withholds"] == "date"
    assert found[0]["sources"] == ["clinical_input", scan_result["result_id"]]
    assert {"clinical_input.days_from_anchor=10", "module_dates.scan=3"} <= set(found[0]["codes"])


# ------------------------------------------------------------------------------------------------ between states
def test_two_states_are_joined_within_the_named_region_and_their_identity_is_the_clinicians(fresh):
    case_dir, doc = fresh
    f = face_studies(doc)
    for state in ("rest", "smile"):
        g = face_reg(doc, f[state], f["retractor"])
        assert g["kind"] == "face_to_face" and g["module_values"]["region"]["name"] == "forehead_glabella"
        assert g["module_values"]["scale"] == 1.0 and g["module_values"]["scale_estimated"] is False
        c = checks(g)
        assert (c["face_inputs"], c["face_region"], c["time"]) == ("passed", "passed", "passed")
        assert f"area_share={round(g['module_values']['region']['area_share'], 4)}" in codes(g, "face_region")
        # neither scan has a reference of its own scale yet (the retractor scan's teeth confirm nothing before the
        # clinician confirms that pair): not assessed, never assumed
        assert c["face_scale"] == "not_assessed" and codes(g, "face_scale") == [
            f"scale_unverified:{f[state]}", f"scale_unverified:{f['retractor']}"]
        # the fixed scan's units are not millimetres by any reference: a bound in millimetres says nothing of the fit
        assert c["face_fit"] == "not_assessed" and "units_not_millimetres" in codes(g, "face_fit")
        # brief 10: no conclusion on who a person is from a face - whatever the fit
        assert c["face_identity"] == "not_assessed"
        assert codes(g, "face_identity") == ["faces_are_not_compared_for_identity"]
        assert (g["identity"], g["level"]) == ("not_assessed", "approximate")
        edge = next(t for t in doc["transforms"] if t["transform_id"] == g["transform_id"])
        assert (edge["from"], edge["to"], edge["method"], edge["units"], edge["scale"]) == (
            f"face:{f[state]}", f"face:{f['retractor']}", "dental-face_region", "fixed_as_exported", 1.0)
    # the retractor pair confirmed: its teeth verify the retractor scan's millimetres, and the fit on the forehead is
    # read - a forehead lets the surfaces slide on each other, the fit says so
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_TEST)
    g = face_reg(doc, f["rest"], f["retractor"])
    assert checks(g)["face_fit"] == "failed" and "stability_below_bound" in codes(g, "face_fit")
    assert codes(g, "face_scale") == [f"scale_unverified:{f['rest']}"]
    # with a floor a forehead clears the fit passes; the pair is no geometric link all the same
    loose = manifest.refresh(case_dir, params=FACE_SLIDING)
    g = face_reg(loose, f["rest"], f["retractor"])
    assert checks(g)["face_fit"] == "passed" and checks(g)["face_identity"] == "not_assessed"
    assert g["level"] == "approximate"                     # never geometric: its identity is not the platform's to say


def test_a_state_reaches_the_avatar_through_the_retractor_scan_once_the_clinician_confirms(fresh, heads, scans):
    """With a floor of the fit's stability a forehead clears (a forehead lets the surfaces slide on each other: the
    next test is the one it does not clear)."""
    case_dir, doc = fresh
    f = face_studies(doc)
    subject = pair(doc, "rest", f["retractor"])
    # asked only where it places a scan: the retractor scan is not placed yet
    assert not [i for i in confirmations.items(doc) if i["what"].startswith("face_pair")]
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_SLIDING)
    # the scan's jaw is in: the retractor pair is asked first - the other states would be placed through it
    asked = {(i["what"], i["study_key"]) for i in confirmations.items(doc) if i["what"].startswith("face_pair")}
    assert asked == {("face_pair_identity", f["retractor"])}
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_SLIDING)
    asked = {(i["what"], i["study_key"]) for i in confirmations.items(doc) if i["what"].startswith("face_pair")}
    assert asked == {(w, f[s]) for w in ("face_pair_identity", "face_pair_side") for s in ("rest", "smile")}
    assert link(doc, f"face:{f['rest']}")["reasons"] == ["awaiting_clinician"]
    # the evidence of the pair names both surfaces, to look at each alone before deciding
    doc = decide(case_dir, doc, "pair_identity", subject, "same_patient", params=FACE_SLIDING)
    assert face_reg(doc, f["rest"], f["retractor"])["identity"] == "confirmed_by_clinician"
    assert link(doc, f"face:{f['rest']}")["reasons"] == ["awaiting_clinician"]          # its side still waits
    doc = decide(case_dir, doc, "pair_side", subject, "side_agrees", params=FACE_SLIDING)
    own = link(doc, f"face:{f['rest']}")
    rest, teeth = face_reg(doc, f["rest"], f["retractor"]), face_reg(doc, f["retractor"], STUDY["right"])
    assert own["path"][:2] == [rest["transform_id"], teeth["transform_id"]] and len(own["path"]) == 3
    assert (own["level"], own["identity"], own["side"], own["scale"]) == (
        "approximate", "confirmed_by_clinician", "confirmed_by_clinician", "unverified")
    assert {d["state"] for d in doc["review"]["decisions"]} == {"applied"}
    # asked no more for the rest scan; the smile scan still waits
    left = {(i["what"], i["study_key"]) for i in confirmations.items(doc) if i["what"].startswith("face_pair")}
    assert left == {("face_pair_identity", f["smile"]), ("face_pair_side", f["smile"])}
    # in the scene: both placed scans, each on request; the rest scan's upper face lands on the CBCT's
    sc = scene.scene(doc, None, FACE_SLIDING)
    placed = {p["study_key"]: p for p in sc["placed"]}
    assert set(placed) == {f["rest"], f["retractor"]} and {p["level"] for p in placed.values()} == {"approximate"}
    made = json.loads((scans / "made.json").read_text())
    to_cbct = FR.inverse(made["variants"]["right"]["true_transform_cbct_to_scan"])
    kp = truth(heads)["known_points"]["upper_face"]
    worst = max(math.dist(FR.apply(placed[f["rest"]]["matrix"], p), FR.apply(to_cbct, q))
                for p, q in zip(kp["rest_file"], kp["scan"]))
    assert worst < 2.0        # test bound: a forehead's fit is ill-conditioned (dental-face README: up to 0.8 mm)
    merged = output(doc, "face_with_teeth")
    assert merged["assessment"] == "available" and "scale_unverified" in merged["notices"]
    assert f"face={f['smile']}:link=awaiting_clinician" in merged["platform_blocks"]


def test_a_registration_a_failed_check_of_its_own_stops_places_nothing_and_asks_nothing(fresh):
    """Д-133 (the re-check of phase 4, RC4-04): a check of a registration that failed - its inputs, the state of the
    scan placed on the teeth, the region between two states, the fit - stops its pair whatever anybody answers. The
    forehead's fit with the floor of FACE_TEST: a forehead lets the surfaces slide on each other, and once the
    retractor scan's millimetres are verified the fit is read and fails. Nothing is asked of such a pair, nothing
    places a scan by it, a decision on it is refused - and dental-face is asked for a registration again, with the
    check that stopped this one."""
    case_dir, doc = fresh
    f = face_studies(doc)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_TEST)
    assert link(doc, f"face:{f['retractor']}")["path"]                                   # placed
    items = confirmations.items(doc)
    again = {i["study_key"]: i for i in items if i["what"] == "face_states_registration_missing"}
    assert set(again) == {f["rest"], f["smile"]}
    for state in ("rest", "smile"):
        g = face_reg(doc, f[state], f["retractor"])
        assert checks(g)["face_fit"] == "failed" and "stability_below_bound" in codes(g, "face_fit")
        assert faces.check_stops(g["checks"]) == ["face_fit_failed"]
        own = link(doc, f"face:{f[state]}")
        assert (own["level"], own["path"]) == ("semantic", []) and own["reasons"][0] == "face_fit_failed"
        subject = pair(doc, state, f["retractor"])
        assert not review.asked(doc, "pair_identity", subject, "same_patient")
        assert not review.asked(doc, "pair_side", subject, "side_agrees")
        with pytest.raises(review.DecisionRefused) as e:
            decide(case_dir, doc, "pair_identity", subject, "same_patient", params=FACE_TEST)
        assert e.value.code == "not_asked"
        assert f"registration={g['face_registration_id']}:face_fit_failed" in again[f[state]]["codes"]
        assert g["result_id"] in again[f[state]]["evidence"]
    assert not [i for i in items if i["what"].startswith("face_pair")]
    assert {p_["study_key"] for p_ in scene.scene(doc, None, FACE_TEST)["placed"]} == {f["retractor"]}
    # the region: a bound below the share the marks cover - the pair stopped by its region, asked again
    tight = P.Params.for_test(**PHASE2, **{**FACE, "face_fit_min_stability": 0.005, "face_region_max_share": 0.01})
    doc = manifest.refresh(case_dir, params=tight)
    again = {i["study_key"]: i for i in confirmations.items(doc) if i["what"] == "face_states_registration_missing"}
    for state in ("rest", "smile"):
        g = face_reg(doc, f[state], f["retractor"])
        assert checks(g)["face_region"] == "failed" and checks(g)["face_fit"] == "passed"
        assert faces.check_stops(g["checks"]) == ["face_region_failed"]
        assert link(doc, f"face:{f[state]}")["reasons"][0] == "face_region_failed"
        assert f"registration={g['face_registration_id']}:face_region_failed" in again[f[state]]["codes"]
    # with a floor a forehead clears and the region within its bound, the same pairs are asked
    doc = manifest.refresh(case_dir, params=FACE_SLIDING)
    asked = {(i["what"], i["study_key"]) for i in confirmations.items(doc) if i["what"].startswith("face_pair")}
    assert asked == {(w, f[s]) for w in ("face_pair_identity", "face_pair_side") for s in ("rest", "smile")}
    assert not [i for i in confirmations.items(doc) if i["what"] == "face_states_registration_missing"]


def test_surfaces_held_together_are_of_one_unit_and_an_attempt_unties_nothing(fused, heads, tmp_path):
    """`faces.scale_states` on the ties it is given (Д-131, Д-132): surfaces a registration of two face scans holds
    together share a mismatch and an unconfirmed declaration; a registration of the pair that registered and does
    not hold unties them - each surface then left unconfirmed; an attempt that did not register unties nothing, and
    leaves the two declarations unconfirmed all the same."""
    case_dir = copy_of(fused, tmp_path / "declared")
    add_faces(case_dir, tmp_path / "declared", heads, "declared", scans_from="declared", registrations=("teeth",))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    f = face_studies(doc)
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    checks_of = {teeth["face_registration_id"]: teeth["checks"]}
    surf = {s: next(r["observations"]["surface_sha256"] for r in faces.face_scans(doc["module_results"])
                    if r["study_key"] == f[s]) for s in f}
    rest, retr = surf["rest"], surf["retractor"]

    def scales(ties, teeth_scale="passed"):
        checks = [dict(c, state=teeth_scale) if c["check"] == "face_scale" else c for c in teeth["checks"]]
        return faces.scale_states(doc, {teeth["face_registration_id"]: checks},
                                  {teeth["face_registration_id"]: ("not_assessed", "agrees")}, ties)

    assert checks(teeth)["face_scale"] == "passed"
    # no tie: each declaration stands on its own; the teeth's mismatch is the retractor scan's alone
    assert scales([]) == {f[s]: "verified" for s in f}
    assert scales([], "failed")[f["rest"]] == "verified" and scales([], "failed")[f["retractor"]] == "mismatch"
    # held together: one unit - the mismatch is the rest scan's too
    one = scales([(rest, retr, True, True)], "failed")
    assert (one[f["rest"]], one[f["retractor"]], one[f["smile"]]) == ("mismatch", "mismatch", "verified")
    # an attempt beside it unties nothing - and leaves both declarations unconfirmed
    beside = scales([(rest, retr, True, True), (retr, rest, False, False)], "failed")
    assert (beside[f["rest"]], beside[f["retractor"]]) == ("mismatch", "mismatch")
    assert scales([(rest, retr, True, True), (retr, rest, False, False)])[f["rest"]] == "declared"
    # a registration of the pair that registered and does not hold: untied, each unconfirmed
    loose = scales([(rest, retr, True, True), (retr, rest, False, True)], "failed")
    assert (loose[f["rest"]], loose[f["retractor"]]) == ("declared", "mismatch")
    # an unconfirmed surface of the unit leaves the others declared, as far as the ties reach
    chain = scales([(rest, retr, True, True), (surf["smile"], rest, True, True)], "not_assessed")
    assert set(chain.values()) == {"declared"}


def test_a_pair_of_two_face_scans_is_one_pair_whichever_way_it_was_registered(fresh):
    """Д-132 (the re-check of phase 4, RC4-02): a registration of the rest scan onto the retractor scan and one of
    the retractor scan onto the rest scan are of the same two files - one pair, named in one order: the same
    decisions, the same stops. A mirrored copy found by the registration made the other way round stops the link
    the first one would make; nothing is asked of the pair."""
    case_dir, doc = fresh
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_SLIDING)
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_SLIDING)
    f = face_studies(doc)
    reg = face_reg(doc, f["rest"], f["retractor"])
    back = copy.deepcopy(reg)
    back.update(face_registration_id="dental-face:97", result_id="dental-face:97", face_study=f["retractor"],
                with_study=f["rest"])
    _copy_of_result(doc, _result(doc, reg["result_id"]), "dental-face:97", study_key=f["retractor"],
                    sha256="9" * 64)
    back["pairing"] = dict(reg["pairing"], moving_result=reg["pairing"]["fixed_result"],
                           fixed_result=reg["pairing"]["moving_result"])
    assert faces.pair_of(back) == faces.pair_of(reg) == ("face", *sorted((f["rest"], f["retractor"])))
    assert faces.subject_of(back) == faces.subject_of(reg)
    assert review.pair_key(faces.subject_of(back)) == faces.pair_of(reg)
    # named the other way round, a subject is no pair of the case: nothing rests on it
    assert review.pair_registrations(doc, {"face_study": f["retractor"], "with_study": f["rest"]}) == []
    doc["face_registrations"].append(back)
    assert [g["face_registration_id"] for g in review.pair_registrations(doc, faces.subject_of(reg))] == [
        reg["face_registration_id"], "dental-face:97"]
    # the mirrored copy of the registration made the other way round fits better: its contradiction names it alone
    doc["contradictions"].append({"contradiction_id": "c98", "topic": "laterality", "withholds": "link",
                                  "resolved": False, "sources": ["dental-face:97"], "codes": []})
    assert faces.stopped_by_contradiction(doc, reg) and faces.stopped_by_contradiction(doc, back)
    by_face = {g["face_registration_id"]: g for g in doc["face_registrations"]}
    scales = {x["study_key"]: x["scale"] for x in doc["frames"] if x["kind"] == "face_scan"}
    levels = {t["transform_id"]: t["level"] for t in doc["transforms"]}
    scan_links = {x["link_id"]: x for x in doc["links"] if x["link_id"].startswith("scan:")}
    own = next(x for x in faces.links(doc, levels, by_face, scan_links, scales) if x["study_key"] == f["rest"])
    assert own["path"] == [] and "contradiction_unresolved" in own["reasons"]
    assert not [i for i in confirmations.items(doc) if i["what"].startswith("face_pair") and i["study_key"] in
                (f["rest"], f["retractor"]) and i["detail"] != STUDY["right"]]
    # ... and its side found in conflict by its own check stops the pair as well
    doc["contradictions"].pop()
    back["side"] = "laterality_conflict"
    own = next(x for x in faces.links(doc, levels, by_face, scan_links, scales) if x["study_key"] == f["rest"])
    assert own["path"] == [] and "laterality_conflict" in own["reasons"]


def test_the_queue_names_a_pair_of_two_face_scans_in_one_order_however_it_was_registered(fresh):
    """Д-132: the queue asks about a pair of two face scans under the pair's one name - its two studies in one
    order (`faces.subject_of`) - also when its only registration was made the other way round, so the clinician's
    answer names a pair the review layer knows (a subject the other way round names none and is refused)."""
    case_dir, doc = fresh
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_SLIDING)
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_SLIDING)
    f = face_studies(doc)
    reg = face_reg(doc, f["rest"], f["retractor"])
    named = faces.subject_of(reg)
    # the same registration, made the other way round: the retractor scan placed on the rest scan, and no other
    back = copy.deepcopy(reg)
    back.update(face_study=f["retractor"], with_study=f["rest"])
    back["pairing"] = dict(reg["pairing"], moving_result=reg["pairing"]["fixed_result"],
                           fixed_result=reg["pairing"]["moving_result"])
    doc["face_registrations"] = [g for g in doc["face_registrations"] if g is not reg] + [back]
    assert faces.subject_of(back) == named and review.pair_key(named) == faces.pair_of(back)
    asked = [i for i in confirmations.items(doc) if i["what"] == "face_pair_identity"
             and {i["study_key"], i["detail"]} == {f["rest"], f["retractor"]}]
    assert [i["decision"]["subject"] for i in asked] == [named]


def test_one_face_surface_in_two_studies_is_a_contradiction_whatever_comes_first(fused, heads, tmp_path):
    """Д-134 (the re-check of phase 4, RC4-03): one scan is one study. The retractor scan's surface brought once
    more under another study id: the two results are withheld until the clinician decides which is not used -
    whichever file the case took first - and its registration with the teeth places nothing (its inputs: the
    surface in two studies). The same surface said to be a rest scan is the state's contradiction, across studies."""
    def copy_into(case_dir, root, state="retractor", study_id="face-again"):
        inbox = root / f"inbox-again-{state}"
        (inbox / "again").mkdir(parents=True)
        src = heads / "right" / "retractor"
        shutil.copyfile(src / "face.ply", inbox / "again" / "face.ply")
        doc = json.loads((src / "face_scan.json").read_text(encoding="utf-8"))
        doc.update(study_id=study_id, state=state)
        (inbox / "again" / "face_scan.json").write_text(json.dumps(doc), encoding="utf-8")
        bring(case_dir, inbox, params=FACE_SLIDING)

    seen = []
    for order in ("copy_last", "copy_first"):
        case_dir = copy_of(fused, tmp_path / order)
        if order == "copy_first":
            copy_into(case_dir, tmp_path / order)
        add_faces(case_dir, tmp_path / order, heads)
        if order == "copy_last":
            copy_into(case_dir, tmp_path / order)
        doc = manifest.refresh(case_dir, params=FACE_SLIDING)
        assert case.problems(doc, params=FACE_SLIDING) == []
        surface = sha(heads / "right" / "retractor" / "face.ply")
        twins = [r for r in faces.face_scans(doc["module_results"]) if r["observations"]["surface_sha256"] == surface]
        assert len(twins) == 2 and len({r["study_key"] for r in twins}) == 2
        [c] = [c for c in doc["contradictions"] if c["topic"].startswith("face_")]
        assert (c["topic"], c["withholds"], c["resolved"]) == ("face_surface", "result", False)
        assert c["sources"] == sorted(r["result_id"] for r in twins)
        assert c["codes"] == sorted(f"face_study={r['study_key']}" for r in twins)
        teeth = next(g for g in doc["face_registrations"] if g["kind"] == "face_to_scan")
        assert "moving_surface_in_several_studies" in codes(teeth, "face_inputs")
        for key in {r["study_key"] for r in twins}:
            assert link(doc, f"face:{key}")["path"] == []
        sc = scene.scene(doc, None, FACE_SLIDING)
        assert not {r["study_key"] for r in twins} & {a["study_key"] for a in sc["alone"] + sc["placed"]}
        assert {n["study_key"]: n["codes"] for n in sc["not_drawn"] if n["study_key"] in
                {r["study_key"] for r in twins}} == {r["study_key"]: ["face_result_withheld"] for r in twins}
        assert any(i["what"] == "contradiction" and i["detail"] == c["contradiction_id"]
                   for i in confirmations.items(doc))
        seen.append(sorted(c["topic"] for c in doc["contradictions"]))
    assert seen[0] == seen[1]
    # said to be a rest scan: the state's contradiction, across the two studies
    case_dir = copy_of(fused, tmp_path / "as-rest")
    add_faces(case_dir, tmp_path / "as-rest", heads)
    copy_into(case_dir, tmp_path / "as-rest", state="rest", study_id="face-as-rest")
    doc = manifest.refresh(case_dir, params=FACE_SLIDING)
    [c] = [c for c in doc["contradictions"] if c["topic"].startswith("face_")]
    assert (c["topic"], c["withholds"]) == ("face_state", "result") and len(c["sources"]) == 2
    assert len([x for x in c["codes"] if x.startswith("face_study=")]) == 2


def test_a_centimetre_head_declared_in_millimetres_is_never_millimetres_whatever_stops_its_pair(fused, heads,
                                                                                                tmp_path):
    """RC4-01, the re-check's own case: a head exported in centimetres, all three states imported with the
    calibration declared in millimetres, registered as usual. The teeth say ten to one of the retractor scan; the
    other two states fit it rigidly - one unit. With the tolerance unset all three are `declared`, with it set all
    three a `mismatch` - and no stop of the retractor scan's pair (a side that disagrees, a cause named, the
    registration set aside, the same surface said to be another state) ever makes any of them millimetres: a stop
    says the teeth are no evidence, never that the declaration was confirmed (Д-131)."""
    case_dir = copy_of(fused, tmp_path / "cm")
    add_faces(case_dir, tmp_path / "cm", heads, "cm_declared")

    def scales(doc):
        out = {}
        for x in doc["frames"]:
            if x["kind"] == "face_scan":
                assert x["units"] == ("mm" if x["scale"] == "verified" else "as_exported")
                out[x["study_key"]] = x["scale"]
        return out

    for params, want in ((None, "declared"), (FACE_TEST, "mismatch")):
        doc = manifest.refresh(case_dir, params=params)
        f = face_studies(doc)
        assert face_reg(doc, f["retractor"], STUDY["right"])["module_values"]["scale"] == pytest.approx(10.0, rel=2e-3)
        for state in ("rest", "smile"):
            g = face_reg(doc, f[state], f["retractor"])
            assert g["module_values"]["registered"] and g["module_values"]["scale"] == 1.0
        assert set(scales(doc).values()) == {want}
        assert "scale_unverified" in output(doc, "face_3d")["notices"]
    subject = {"face_study": f["retractor"], "with_study": STUDY["right"]}
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    rid = face_reg(doc, f["retractor"], STUDY["right"])["result_id"]
    set_aside = {"result_sha256": _result(doc, rid)["sha256"]}
    stops = (("pair_side", subject, "side_disagrees"), ("pair_identity", subject, "another_patient"),
             ("pair_identity", subject, "anatomy_changed"), ("result_use", set_aside, "not_used"))
    for kind, subj, answer in stops:
        for params in (None, FACE_TEST):
            doc = decide(case_dir, doc, kind, subj, answer, note="the re-check of phase 4", params=params)
            assert set(scales(doc).values()) == {"declared"}, (kind, answer, params, scales(doc))
            assert "scale_unverified" in output(doc, "face_3d")["notices"]
            doc = decide(case_dir, doc, kind, subj, "revoked", note="back to the start", params=params)
            assert set(scales(doc).values()) == {"declared" if params is None else "mismatch"}
    # set aside, the registration is kept by its surfaces alone - the builder's codes, which the parser checks: the
    # codes taken away, the scales are no longer the derived ones; a code the builder does not give is refused
    doc = decide(case_dir, doc, "result_use", set_aside, "not_used", note="the re-check of phase 4", params=FACE_TEST)
    rec = _result(doc, rid)
    assert rec["rejection"]["code"] == "rejected_by_clinician" and rec["kind"] is None
    assert rec["rejection"]["codes"][1:] == [
        faces.SET_ASIDE, faces.SET_ASIDE_SURFACE + sha(heads / "cm_declared" / "retractor" / "face.ply")]
    assert case.problems(doc, params=FACE_TEST) == []
    forged = copy.deepcopy(doc)
    _result(forged, rid)["rejection"]["codes"] = rec["rejection"]["codes"][:1]
    assert faces.set_aside_surfaces(forged) == set() and case.problems(forged, params=FACE_TEST)
    for extra in (["face_surface=" + "0" * 63], ["kind=face_registration"], ["face_surface=" + "0" * 64] * 3):
        forged = copy.deepcopy(doc)
        _result(forged, rid)["rejection"]["codes"] = rec["rejection"]["codes"][:1] + extra
        assert any("codes the builder does not give" in x for x in case.problems(forged, params=FACE_TEST)), extra
    # the same surface said to be a rest scan: the state's contradiction withholds both of its results, whose
    # declaration then verifies nothing - and the scans tied to it stay `declared`: still never millimetres
    doc = decide(case_dir, doc, "result_use", set_aside, "revoked", note="back to the start", params=FACE_TEST)
    inbox = tmp_path / "inbox-cm-as-rest"
    (inbox / "again").mkdir(parents=True)
    src = heads / "cm_declared" / "retractor"
    shutil.copyfile(src / "face.ply", inbox / "again" / "face.ply")
    again = json.loads((src / "face_scan.json").read_text(encoding="utf-8"))
    again.update(study_id="face-as-rest", state="rest")
    (inbox / "again" / "face_scan.json").write_text(json.dumps(again), encoding="utf-8")
    doc = bring(case_dir, inbox, params=FACE_TEST)
    assert any(c["topic"] == "face_state" for c in doc["contradictions"])
    now = scales(doc)
    copy_key = next(k for k in now if k not in f.values())
    assert (now[f["retractor"]], now[copy_key]) == ("unverified", "unverified")
    assert (now[f["rest"]], now[f["smile"]]) == ("declared", "declared")


def test_a_pair_its_own_fit_stops_confirms_no_declaration_whatever_its_other_registrations(fused, heads, tmp_path):
    """Д-131, Д-133: a registration with the teeth whose fit fails without being the pair's inconsistency (here a
    floor of the fit's stability above the synthetic teeth's own) stops its pair as a whole. The teeth then confirm
    nothing: a declared calibration stays `declared`, never millimetres - and so it does beside another registration
    of the same pair that clears every check, the stop being the pair's, not one registration's."""
    case_dir = copy_of(fused, tmp_path)
    add_faces(case_dir, tmp_path, heads, "declared", scans_from="declared", states=("retractor",),
              registrations=("teeth",))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    reg = face_reg(doc, key, STUDY["right"])
    assert checks(reg)["face_scale"] == checks(reg)["face_fit"] == "passed"
    assert faces.derive(doc, FACE_TEST, {})["scales"][key] == "verified"         # nothing contradicts the declaration
    stability = reg["module_values"]["fit"]["stability"]
    floor = P.Params.for_test(**PHASE2, **{**FACE, "face_fit_min_stability": stability + 0.1})
    doc = manifest.refresh(case_dir, params=floor)
    reg = face_reg(doc, key, STUDY["right"])
    assert (checks(reg)["face_fit"], checks(reg)["face_identity"]) == ("failed", "not_assessed")
    assert "stability_below_bound" in codes(reg, "face_fit")
    assert faces.check_stops(reg["checks"]) == ["face_fit_failed"]
    frame = next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")
    assert (frame["scale"], frame["units"]) == ("declared", "as_exported")
    # a second registration of the same pair whose fit clears the floor: the pair stays stopped by the first
    again = copy.deepcopy(reg)
    again.update(face_registration_id="dental-face:98", result_id="dental-face:98")
    again["module_values"]["fit"]["stability"] = stability + 0.2
    _copy_of_result(doc, _result(doc, reg["result_id"]), "dental-face:98", sha256="8" * 64)
    doc["face_registrations"].append(again)
    own = faces.teeth_checks(doc, again, floor)
    assert {c["check"]: c["state"] for c in own}["face_fit"] == "passed" and faces.check_stops(own) == []
    assert faces.pair_of(again) == faces.pair_of(reg)
    assert faces.derive(doc, floor, {})["scales"][key] == "declared"


def test_a_cause_named_or_a_side_that_disagrees_stops_a_face_pair(fresh):
    case_dir, doc = fresh
    f = face_studies(doc)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    subject = pair(doc, "smile", f["retractor"])
    with pytest.raises(review.DecisionRefused, match="note_required"):
        review.decide(case_dir, doc, CLINICIAN, "pair_side", subject, "side_disagrees")
    doc = decide(case_dir, doc, "pair_side", subject, "side_disagrees", "mirrored on export", params=FACE_TEST)
    g = face_reg(doc, f["smile"], f["retractor"])
    assert g["side"] == "laterality_conflict" and link(doc, f"face:{f['smile']}")["level"] == "semantic"
    assert "laterality_conflict" in link(doc, f"face:{f['smile']}")["reasons"]
    assert not review.asked(doc, "pair_identity", subject, "same_patient")          # a stopped pair asks no more
    with pytest.raises(review.DecisionRefused, match="not_asked"):
        review.decide(case_dir, doc, CLINICIAN, "pair_identity", subject, "same_patient")
    doc = decide(case_dir, doc, "pair_side", subject, "revoked", "decided by mistake", params=FACE_TEST)
    assert face_reg(doc, f["smile"], f["retractor"])["side"] == "laterality_not_cross_checked"
    # only a clinician decides, and only a pair the case holds
    with pytest.raises(roles.PermissionDenied):
        review.decide(case_dir, doc, roles.Actor("assistant", "asst-01"), "pair_identity", subject, "same_patient")
    with pytest.raises(review.DecisionRefused, match="subject_not_in_case"):
        review.decide(case_dir, doc, CLINICIAN, "pair_identity",
                      {"face_study": f["smile"], "with_study": STUDY["other"]}, "same_patient")
    assert not review._subject_ok("pair_identity", {"face_study": f["smile"], "with_study": f["smile"]})
    assert not review._subject_ok("result_use", subject)


def test_a_decision_on_a_face_pair_goes_stale_with_its_results(fresh, heads):
    case_dir, doc = fresh
    f = face_studies(doc)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    subject = pair(doc, "rest", f["retractor"])
    doc = decide(case_dir, doc, "pair_identity", subject, "same_patient", params=FACE_TEST)
    basis = review.basis(doc, "pair_identity", subject)
    g = face_reg(doc, f["rest"], f["retractor"])
    by_id = {r["result_id"]: r["sha256"] for r in doc["module_results"]}
    assert basis == sorted({by_id[g["result_id"]], by_id[g["pairing"]["moving_result"]],
                            by_id[g["pairing"]["fixed_result"]]})
    # the registration replaced by another file of the same pair: the confirmation no longer holds
    doc = _another_file_of_the_registration(case_dir, doc, g)
    d = next(d for d in doc["review"]["decisions"] if d["subject"] == subject)
    assert d["state"] == "stale" and face_reg(doc, f["rest"], f["retractor"])["identity"] == "not_assessed"


def _another_file_of_the_registration(case_dir, doc: dict, g: dict) -> dict:
    """The registration's file replaced by another of the same pair (one number of its fit differs), taken in as
    the intake would record it; the case made again."""
    path = case_dir / next(r["path"] for r in doc["module_results"] if r["result_id"] == g["result_id"])
    changed = json.loads(path.read_text())
    changed["fit"]["iterations"] += 1
    path.write_text(json.dumps(changed))
    rep = json.loads((case_dir / "intake_report.json").read_text())
    for e in rep["files"]:
        if e.get("path") == str(path.relative_to(case_dir)):
            e["sha256"] = sha(path)
    (case_dir / "intake_report.json").write_text(json.dumps(rep))
    return manifest.refresh(case_dir, params=FACE_TEST)


def test_two_stops_of_one_face_pair_gone_stale_are_two_requests_and_still_stop(fresh):
    """Д-69 for a face pair: a cause named and a side that disagrees, their results changed since - each is asked to
    be looked at again under its own id, and both still stop the pair until the clinician revokes them."""
    case_dir, doc = fresh
    f = face_studies(doc)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    subject = pair(doc, "rest", f["retractor"])
    doc = decide(case_dir, doc, "pair_identity", subject, "another_patient", "the scan of another visit",
                 params=FACE_TEST)
    doc = decide(case_dir, doc, "pair_side", subject, "side_disagrees", "a mirrored export", params=FACE_TEST)
    g = face_reg(doc, f["rest"], f["retractor"])
    assert (g["identity"], g["side"]) == ("pair_inconsistent", "laterality_conflict")
    doc = _another_file_of_the_registration(case_dir, doc, g)
    assert {d["kind"]: d["state"] for d in doc["review"]["decisions"] if d["subject"] == subject} == {
        "pair_identity": "stale", "pair_side": "stale"}
    stale = [i for i in confirmations.items(doc) if i["what"] == "decision_stale" and i["study_key"] == f["rest"]]
    assert sorted(i["detail"] for i in stale) == [f"{f['retractor']}:pair_identity", f"{f['retractor']}:pair_side"]
    assert len({i["item_id"] for i in stale}) == 2
    assert {i["decision"]["kind"] for i in stale} == {"pair_identity", "pair_side"}
    g = face_reg(doc, f["rest"], f["retractor"])
    assert (g["identity"], g["side"]) == ("pair_inconsistent", "laterality_conflict")       # still stopped
    own = link(doc, f"face:{f['rest']}")
    assert own["path"] == [] and {"pair_inconsistent", "laterality_conflict"} <= set(own["reasons"])


# ------------------------------------------------------------------------------------------------ the queue
def test_the_queue_names_dental_faces_own_tool_for_a_registration_nobody_made(fused, heads, tmp_path):
    case_dir = copy_of(fused, tmp_path)
    doc = add_faces(case_dir, tmp_path, heads, registrations=())
    f = face_studies(doc)
    items = {(i["what"], i["study_key"]): i for i in confirmations.items(doc) if i["owner"] == "dental-face"}
    assert set(items) == {("face_teeth_registration_missing", f["retractor"]),
                          ("face_states_registration_missing", f["rest"]),
                          ("face_states_registration_missing", f["smile"])}
    teeth = items[("face_teeth_registration_missing", f["retractor"])]
    assert teeth["tool"] == {"kind": "command", "text": "dentalface register-teeth"} and teeth["decision"] is None
    assert f"scan={STUDY['right']}" in teeth["codes"]
    assert items[("face_states_registration_missing", f["rest"])]["tool"]["text"] == "dentalface register-states"
    assert items[("face_states_registration_missing", f["rest"])]["codes"] == [f"face_scan={f['retractor']}"]
    for key in f.values():
        assert link(doc, f"face:{key}")["reasons"] == ["face_not_registered"]
    assert output(doc, "face_with_teeth")["codes"] == ["no_result=face_registration"]
    # with the registrations in the case, none of these is asked
    doc = add_faces(case_dir, tmp_path, heads, states=(), registrations=("teeth", "rest", "smile"))
    assert not [i for i in confirmations.items(doc) if i["owner"] == "dental-face"]


def test_every_face_item_has_its_words_and_its_evidence(fresh):
    case_dir, doc = fresh
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    terms = {t["id"] for t in capabilities.glossary()["terms"]}
    ids = {r["result_id"] for r in doc["module_results"]} | {v["view_id"] for v in doc["views"]}
    face = [i for i in confirmations.items(doc) if i["what"].startswith("face_")]
    assert face
    for i in face:
        assert f"queue_{i['what']}" in terms and set(i["evidence"]) <= ids and i["evidence"]
        assert review._subject_ok(i["decision"]["kind"], i["decision"]["subject"])
        assert review.basis(doc, i["decision"]["kind"], i["decision"]["subject"])


# ------------------------------------------------------------------------------------------------ the scene
def test_every_face_scan_can_be_looked_at_alone_and_none_is_placed_before_its_scan(fresh):
    _, doc = fresh
    f = face_studies(doc)
    sc = scene.scene(doc, None, FACE_TEST)
    assert sc["state"] == "patient_frame" and sc["placed"] == []       # the scan's upper jaw waits for the clinician
    alone = {a["study_key"]: a for a in sc["alone"]}
    assert set(alone) == set(f.values())
    for state, key in f.items():
        a = alone[key]
        view = next(v for v in doc["views"] if v["view_id"] == a["view_id"])
        frame = next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")
        assert (a["frame_id"], a["face_scan_state"], a["sha256"], a["scale"]) == (
            frame["frame_id"], state, view["sha256"], frame["scale"])
        assert view["accepted"] and view["structure"] == views.FACE_STRUCTURE
        assert not {"matrix", "level", "path", "side"} & set(a)        # its own frame: nothing composed, no side
    # each listed as not drawn, with its link as the case holds it and no code of its own
    listed = {n["study_key"]: n for n in sc["not_drawn"] if n["modality"] == "face_scan"}
    assert set(listed) == set(f.values())
    for key, n in listed.items():
        own = link(doc, f"face:{key}")
        assert n["links"] == [{"link_id": own["link_id"], "level": "semantic", "reasons": own["reasons"]}]
        assert n["codes"] == []


def test_the_scene_places_a_face_scan_only_by_its_link_on_its_day_and_for_who_may_see_it(fresh):
    case_dir, doc = fresh
    f = face_studies(doc)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    assert scene.scene(doc, None, FACE_TEST)["placed"] == []            # the face pair itself waits for the clinician
    doc = decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient",
                 params=FACE_TEST)
    key = f["retractor"]
    sc = scene.scene(doc, None, FACE_TEST)
    [p] = sc["placed"]
    own = link(doc, f"face:{key}")
    assert (p["study_key"], p["layer"], p["level"], p["path"], p["side"], p["identity"], p["scale"]) == (
        key, "face", "approximate", own["path"], own["side"], own["identity"], "verified")
    assert sc["frame"]["frame_id"] == f"study:{CT}" and len(p["matrix"]) == 4 and p["matrix"][3] == [0, 0, 0, 1]
    # the matrix holds the scale of its face edge: the rows of its rotation part have that length
    teeth = face_reg(doc, key, STUDY["right"])
    edge = next(t for t in doc["transforms"] if t["transform_id"] == teeth["transform_id"])
    assert abs(edge["scale"] - 1.0) > 1e-5              # the fitted scale is not exactly one: the test tells them apart
    assert all(math.sqrt(sum(x * x for x in row[:3])) == pytest.approx(edge["scale"], abs=2e-6)
               for row in p["matrix"][:3])                  # the modules write their matrices to six decimals
    # a face scan dated after the chosen day is not that day's layer: listed, never placed
    later = copy.deepcopy(doc)
    next(x for x in later["studies"] if x["study_key"] == key)["days_from_anchor"] = 5
    on_day = scene.scene(later, 0, FACE_TEST)
    assert on_day["placed"] == [] and key in {a["study_key"] for a in on_day["alone"]}
    assert next(n for n in on_day["not_drawn"] if n["study_key"] == key)["codes"] == ["not_the_layer_of_the_day"]
    assert [x["study_key"] for x in scene.scene(later, 5, FACE_TEST)["placed"]] == [key]
    # no face scan is a layer drawn with the scene (Д-112): every placed one is approximate and «shown on request»
    assert next(n for n in sc["not_drawn"] if n["study_key"] == key)["codes"] == ["shown_on_request"]
    assert [x["level"] for x in sc["placed"]] == ["approximate"]
    assert {layer["layer"] for layer in sc["layers"]}.isdisjoint({"face"})
    # a link that does not end in the drawn CBCT's frame places nothing
    cut = copy.deepcopy(doc)
    link(cut, f"face:{key}")["path"] = own["path"][:1]
    assert scene.scene(cut, None, FACE_TEST)["placed"] == []
    with pytest.raises(ValueError):
        scene.to_frame(doc, f"face:{key}", own["path"][1:])            # a path that does not start at its frame
    # for a role that is shown no face, the scene offers none and says why
    hidden = scene.scene(doc, None, FACE_TEST, faces=False)
    assert hidden["placed"] == [] and hidden["alone"] == []
    assert {n["study_key"]: n["codes"] for n in hidden["not_drawn"] if n["modality"] == "face_scan"} == {
        k: ["face_not_shown_to_this_role"] for k in f.values()}
    assert hidden["layers"] == sc["layers"]                              # everything else as it was


# ------------------------------------------------------------------------------------------------ the server
CLIN, ASST, AUD = roles.Actor("clinician", "clin-01"), roles.Actor("assistant", "asst-01"), roles.Actor(
    "auditor", "aud-01")


@pytest.fixture
def served(fresh, tmp_path):
    """The face case with the right scan's upper jaw and the retractor scan's pair confirmed (the retractor scan
    placed), served with the test parameters and a floor of the fit's stability a forehead clears."""
    case_dir, doc = fresh
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_SLIDING)
    decide(case_dir, doc, "pair_identity", pair(doc, "retractor", STUDY["right"]), "same_patient", params=FACE_SLIDING)
    viewer = tmp_path / "viewer"
    viewer.mkdir()
    (viewer / "index.html").write_text("<!doctype html><title>v</title>", encoding="utf-8")
    # a floor of the fit's stability a forehead clears: with the floor of FACE_TEST the other states' pairs are
    # stopped by their own fit, and nothing is asked of them (Д-133)
    server = serve.CaseServer(case_dir, viewer, [CLIN, ASST, AUD], params=FACE_SLIDING)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server, case_dir
    server.shutdown()


def _call(server, method, path, actor=None, body=None):
    c = http.client.HTTPConnection(serve.HOST, server.port, timeout=60)
    h = {"Host": f"{serve.HOST}:{server.port}"}
    if actor is not None:
        h["Authorization"] = "Bearer " + next(t for t, a in server.tokens.items() if a == actor)
    data = None
    if body is not None:
        data, h["Content-Type"] = json.dumps(body).encode("utf-8"), "application/json"
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = (r.status, dict(r.getheaders()), r.read())
    c.close()
    return out


def _js(resp):
    return json.loads(resp[2].decode("utf-8"))


def test_a_face_surface_is_served_by_its_view_id_to_the_treating_roles_only(served):
    """A face is a biometric identifier (brief 10; PLT-SEC-03; decision Д-102): its surface goes to the clinician
    and the assistant - as dental-photo's `image.read` - and to nobody else; an auditor reads the case and the
    logs, and is offered no face scan."""
    server, case_dir = served
    doc = case.load(case_dir / "case.json")
    f = face_studies(doc)
    v = next(x for x in doc["views"] if x["structure"] == views.FACE_STRUCTURE and x["study_key"] == f["retractor"])
    url = f"/api/views/{v['view_id']}/{v['sha256']}"
    for actor in (CLIN, ASST):
        status, headers, body = _call(server, "GET", url, actor)
        assert status == 200 and headers["Content-Type"] == "application/octet-stream"
        assert body == (case_dir / v["path"]).read_bytes() and hashlib.sha256(body).hexdigest() == v["sha256"]
        assert views.face_surface_problem(body) is None
        assert headers["Cache-Control"] == "no-store"                    # nothing of a face is kept by the browser
        assert _js(_call(server, "GET", "/api/session", actor))["may_view_face"] is True
    assert _call(server, "GET", url)[0] == 401                                           # no token
    status, _, body = _call(server, "GET", url, AUD)
    assert (status, json.loads(body)) == (403, {"error": "role"})
    assert _js(_call(server, "GET", "/api/session", AUD))["may_view_face"] is False
    # the auditor still gets a CBCT's surface, the case and its scene - with no face scan offered in it
    ct_surface = next(x for x in doc["views"] if x["role"] == "surface" and x["structure"] != views.FACE_STRUCTURE)
    assert _call(server, "GET", f"/api/views/{ct_surface['view_id']}/{ct_surface['sha256']}", AUD)[0] == 200
    sc = _js(_call(server, "GET", "/api/scene", AUD))
    assert sc["placed"] == [] and sc["alone"] == [] and sc["layers"]
    assert {n["codes"][0] for n in sc["not_drawn"] if n["modality"] == "face_scan"} == {"face_not_shown_to_this_role"}
    assert [x["study_key"] for x in _js(_call(server, "GET", "/api/scene", CLIN))["placed"]] == [f["retractor"]]
    assert len(_js(_call(server, "GET", "/api/scene", ASST))["alone"]) == 3
    # never by another address: its id alone, its path, another sha256
    assert _call(server, "GET", f"/api/views/{v['view_id']}", CLIN)[0] == 404
    assert _call(server, "GET", "/" + v["path"], CLIN)[0] == 404
    assert _js(_call(server, "GET", f"/api/views/{v['view_id']}/{'0' * 64}", CLIN)) == {"error": "case_changed"}
    # the access log names the view by its id and who was refused; no path, no hash of the face
    assert access_log.AccessLog(case_dir).problems() == []
    text = (case_dir / access_log.LOG).read_text(encoding="utf-8")
    entries = [json.loads(x) for x in text.splitlines()]
    asked = [(e["actor"]["role"] if e["actor"] else None, e["outcome"]) for e in entries
             if e["action"] == "GET /api/views/<view>/<sha256>"]
    assert asked[:4] == [("clinician", "allowed"), ("assistant", "allowed"), (None, "denied"), ("auditor", "denied")]
    assert v["sha256"] not in text and v["path"] not in text and "face.ply" not in text


def test_a_face_surface_changed_on_disk_is_never_served(served):
    server, case_dir = served
    doc = case.load(case_dir / "case.json")
    v = next(x for x in doc["views"] if x["structure"] == views.FACE_STRUCTURE)
    raw = (case_dir / v["path"]).read_bytes()
    (case_dir / v["path"]).write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    status, _, body = _call(server, "GET", f"/api/views/{v['view_id']}/{v['sha256']}", CLIN)
    assert status == 409 and json.loads(body) == {"error": "view_changed"} and raw[:64] not in body


def test_the_evidence_of_a_face_pair_comes_before_its_decision_over_http(served):
    server, case_dir = served
    doc = case.load(case_dir / "case.json")
    f = face_studies(doc)
    subject = pair(doc, "rest", f["retractor"])
    queue = _js(_call(server, "GET", "/api/queue", CLIN))["items"]
    item = next(i for i in queue if i["what"] == "face_pair_identity" and i["study_key"] == f["rest"])
    assert item["decision"] == {"kind": "pair_identity", "subject": subject} and item["owner"] == "platform"
    sha = _js(_call(server, "GET", "/api/session", CLIN))["case_sha256"]
    body = {"kind": "pair_identity", "subject": subject, "answer": "same_patient", "case_sha256": sha}
    assert _js(_call(server, "POST", "/api/decisions", CLIN, body=body)) == {"error": "evidence_not_shown"}
    address = f"/api/evidence?kind=pair_identity&subject={quote(json.dumps(subject))}"
    ev = _js(_call(server, "GET", address, CLIN))
    # both surfaces to look at, dental-face's own values, the platform's checks, the links of both ends
    by_view = {x["view_id"]: x for x in doc["views"]}
    assert {by_view[i]["study_key"] for i in ev["surfaces"]} == {f["rest"], f["retractor"]}
    [reg] = ev["registrations"]
    assert (reg["kind"], reg["face_study"], reg["with_study"]) == ("face_to_face", f["rest"], f["retractor"])
    assert reg["module_values"]["region"]["name"] == "forehead_glabella" and reg["teeth"] == []
    assert {c["check"] for c in reg["checks"]} == {"face_inputs", "face_region", "face_scale", "face_mirror",
                                                   "face_fit", "face_identity", "time"}
    assert {x["link_id"] for x in ev["links"]} == {f"face:{f['rest']}", f"face:{f['retractor']}"}
    assert ev["basis"] == review.basis(doc, "pair_identity", subject) and ev["decision"] is None
    assert {r["kind"] for r in ev["results"]} == {"face_registration", "face_scan"}
    # for a role that is shown no face, the same evidence names no surface
    assert _js(_call(server, "GET", address, AUD))["surfaces"] == []
    assert _call(server, "POST", "/api/decisions", AUD, body=body)[0] == 403
    out = _js(_call(server, "POST", "/api/decisions", CLIN, body=body))
    after = case.load(case_dir / "case.json")
    assert out["case_sha256"] == case.case_sha256(after)
    assert face_reg(after, f["rest"], f["retractor"])["identity"] == "confirmed_by_clinician"
    entry = review.read(case_dir)[-1]
    assert (entry["kind"], entry["subject"], entry["answer"], entry["actor"]["id"]) == (
        "pair_identity", subject, "same_patient", "clin-01")
    # a subject that names no pair of the case is refused
    other = {"face_study": f["rest"], "with_study": f["smile"]}
    assert _call(server, "GET", f"/api/evidence?kind=pair_identity&subject={quote(json.dumps(other))}", CLIN)[0] == 404


# ------------------------------------------------------------------------------------------------ the parser
def test_the_parser_refuses_a_face_part_nobody_derived(fresh):
    _, doc = fresh
    f = face_studies(doc)

    def broken(edit) -> list[str]:
        d = copy.deepcopy(doc)
        edit(d)
        return case.problems(d, params=FACE_TEST)

    def reg(d, state="retractor"):
        return face_reg(d, f[state])

    assert broken(lambda d: None) == []
    # a level no face registration has, and one it has but did not derive
    assert any(x.startswith("schema: ") and "/level" in x for x in broken(
        lambda d: reg(d, "rest").update(level="geometric")))
    assert any("its level is not the derived one" in x for x in broken(lambda d: reg(d, "rest").update(level="semantic")))
    assert any(x.startswith("schema: ") and "/identity" in x for x in broken(
        lambda d: reg(d, "rest").update(identity="consistent")))
    assert any("its identity is not the derived one" in x for x in broken(
        lambda d: reg(d, "rest").update(identity="confirmed_by_clinician")))
    assert any("its side is not the derived one" in x for x in broken(lambda d: reg(d, "rest").update(side="agrees")))
    assert any("its checks is not the derived one" in x for x in broken(
        lambda d: reg(d, "rest")["checks"][-2].update(state="passed", codes=[])))
    assert any("frames differ" in x for x in broken(
        lambda d: next(x for x in d["frames"] if x["frame_id"] == f"face:{f['rest']}").update(scale="verified",
                                                                                              units="mm")))
    # the scale of the retractor scan is not verified before the clinician confirms its pair - nor only declared
    for forged in ("verified", "declared", "mismatch"):
        assert any("frames differ" in x for x in broken(
            lambda d, forged=forged: next(x for x in d["frames"] if x["frame_id"] == f"face:{f['retractor']}").update(
                scale=forged, units="mm" if forged == "verified" else "as_exported")))
    # R4-01: no face pair is consistent, none geometric - with the teeth either
    assert any(x.startswith("schema: ") and "/level" in x for x in broken(lambda d: reg(d).update(level="geometric")))
    assert any(x.startswith("schema: ") and "/identity" in x for x in broken(
        lambda d: reg(d).update(identity="consistent")))
    assert any("its identity is not the derived one" in x for x in broken(
        lambda d: reg(d).update(identity="confirmed_by_clinician")))
    assert any("its checks is not the derived one" in x for x in broken(
        lambda d: next(c for c in reg(d)["checks"] if c["check"] == "face_identity").update(state="passed", codes=[])))
    assert any(x.startswith("schema: transforms/") for x in broken(
        lambda d: next(t for t in d["transforms"] if t["method"] == "dental-face_teeth").update(level="geometric")))
    # what the fit was made with is observed and held to its result's place in the document (the schema)
    assert broken(lambda d: reg(d)["module_values"].pop("params_sha256"))
    assert broken(lambda d: reg(d)["module_values"]["mirror"].pop("ratio"))
    assert broken(lambda d: reg(d)["module_values"]["fit"].pop("band_final"))
    assert broken(lambda d: reg(d, "rest")["module_values"]["region"].pop("area_share"))
    assert any("links differ" in x for x in broken(
        lambda d: next(x for x in d["links"] if x["link_id"] == f"face:{f['rest']}").update(scale="verified")))
    assert any("face scan state is not its accepted result's" in x for x in broken(
        lambda d: next(s for s in d["studies"] if s["study_key"] == f["rest"]).update(face_scan_state="smile")))
    assert any("its pairing is not what the case's results give" in x for x in broken(
        lambda d: reg(d).update(with_study=STUDY["other"])))
    assert any("its values are not its result's" in x for x in broken(
        lambda d: reg(d)["module_values"].update(fixed_sha256="0" * 64)))
    assert any("not the edge of its face registration" in x for x in broken(
        lambda d: next(t for t in d["transforms"] if t["method"] == "dental-face_teeth").update(scale=1.5)))
    assert any("not a rigid transform" in x for x in broken(
        lambda d: next(t for t in d["transforms"] if t["method"] == "dental-face_teeth")["matrix"][0].__setitem__(0, 9.0)))
    assert any("a fusion's edge is rigid" in x for x in broken(
        lambda d: next(t for t in d["transforms"] if t["method"] == "dental-ct_fusion").update(scale=1.01)))
    assert any("that is no registration of the case" in x for x in broken(lambda d: d["face_registrations"].pop()))
    assert any("without its own facts" in x for x in broken(
        lambda d: next(r for r in d["module_results"] if r["kind"] == "face_scan")["observations"].pop("face_state")))
    assert any("not the surface an accepted face scan result" in x for x in broken(
        lambda d: next(v for v in d["views"] if v["structure"] == "face").update(sha256="0" * 64)))
    assert any("is not among the views" in x for x in broken(
        lambda d: [d["views"].remove(v) for v in list(d["views"]) if v["structure"] == "face"]))


def test_a_cycle_through_a_face_frame_is_measured_on_the_loop_and_lowers_no_scans_own_edge(fused, heads, scans,
                                                                                           tmp_path):
    """One head registered with two scan visits whose own edges reach the CBCT: a cycle of the cranium's graph. Its
    closure is measured at the data's own points - of a frame of the loop itself, each face edge applied with its
    scale - and shown. It is not weighed (R4-07): a face edge is approximate by its own checks, so a loop through it
    cannot close better than that edge and says nothing of the others - adding a face scan never takes the level of
    a scan's own registration with the CBCT."""
    case_dir = copy_of(fused, tmp_path)
    add_wide_scan(case_dir, tmp_path, scans)
    __import__("dentalcase.orchestrate", fromlist=["x"]).run(case_dir, CLINICIAN)
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    own_before = {t["transform_id"]: t["level"] for t in doc["transforms"]}
    assert "geometric" in own_before.values() and not doc["cycles"]
    add_faces(case_dir, tmp_path, heads, states=("retractor",), registrations=("teeth", "wide"))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    by_id = {t["transform_id"]: t for t in doc["transforms"]}
    through_face = [c for c in doc["cycles"] if any(t.startswith("t-dental-face") for t in c["transforms"])]
    assert len(through_face) == 1 and through_face[0]["body"] == "cranium"
    c = through_face[0]
    loop = {x for t in c["transforms"] for x in (by_id[t]["from"], by_id[t]["to"])}
    assert loop == {f"face:{key}", f"scan:{STUDY['right']}:upper", f"scan:{WIDE}:upper", f"study:{CT}"}
    # a face scan's frame holds no point of the data's own: measured at a scan the loop passes, in millimetres
    assert c["points"] and c["from"] == f"face:{key}" and c["to"].startswith("scan:")
    at = next(x.split("=", 1)[1] for x in c["codes"] if x.startswith("measured_at="))
    assert at in loop and at.startswith("scan:")
    assert c["state"] == "failed"                                   # the wider arch is not this patient's
    edges = [by_id[i] for i in c["transforms"]]
    assert {t["method"] for t in edges} == {"dental-face_teeth", "dental-ct_fusion"}
    assert any(abs(t["scale"] - 1.0) > 0.01 for t in edges)
    # not weighed: one of its edges is not geometric by its own checks - no other edge is lowered by it
    assert registration.NOT_WEIGHED in c["codes"]
    for tid, level in own_before.items():
        assert by_id[tid]["level"] == level, tid
    assert {by_id[t]["level"] for t in c["transforms"] if t.startswith("t-dental-face")} == {"approximate"}
    # ... and where that matters. The phantom's upper arch gives dental-ct's mirror check nothing to tell by, so an
    # upper jaw's own edge is never geometric here and the lines above could not show an edge kept. With that
    # verdict set as if it had told (an observed value changed in a copy, as the registration tests do), the right
    # visit's upper edge is geometric by its own checks - and the open loop through the face scan leaves it so
    forged = copy.deepcopy(doc)
    upper = next(g for g in forged["registrations"] if g["scan_study"] == STUDY["right"] and g["jaw"] == "upper")
    assert by_id[upper["transform_id"]]["level"] == "approximate" and upper["transform_id"] in c["transforms"]
    upper["module_values"]["handedness"] = "given_fits_better"
    d = registration.derive(forged, FACE_TEST)
    [again] = [x for x in d["cycles"] if any(t.startswith("t-dental-face") for t in x["transforms"])]
    assert again["state"] == "failed" and registration.NOT_WEIGHED in again["codes"]
    assert d["transform_levels"][upper["transform_id"]] == "geometric"
    # with the wider arch's registration not used, no cycle is left
    wide = next(r for r in doc["module_results"] if r["result_id"] == face_reg(doc, key, WIDE)["result_id"])
    doc = decide(case_dir, doc, "result_use", {"result_sha256": wide["sha256"]}, "not_used", "another arch form",
                 params=FACE_TEST)
    assert not [c for c in doc["cycles"] if any(t.startswith("t-dental-face") for t in c["transforms"])]


# ------------------------------------------------------------------------------------------------ privacy, profile, page
def test_the_product_profile_takes_no_face_scan_and_no_dental_face_result(heads, tmp_path):
    """PLT-SEC-03, decision Р-6: a face scan stays in `personal_research`, on the clinic's computer."""
    inbox = tmp_path / "inbox"
    (inbox / "rest").mkdir(parents=True)
    for name in ("face.ply", "face_scan.json"):
        shutil.copyfile(heads / "right" / "rest" / name, inbox / "rest" / name)
    intake.intake(inbox, tmp_path / "case", {"case_id": "SYNTHPT1", "synthetic": True, "answers": {}}, CLINICIAN)
    m = json.loads((tmp_path / "case" / "manifest.json").read_text())
    with pytest.raises(build.ManifestError, match="face scan"):
        build.build(m, tmp_path / "case", profile="product")
    spec = build.profiles()
    assert "dental-face" not in spec["profiles"]["product"]["modules"] and "dental-face" in spec["never_in_product"]
    assert spec["profiles"]["product"]["face_scan"] is False
    read = adapters.read("dental-face", heads / "right" / "rest" / "face_scan.json")
    assert build._profile_refusal(read, "product") == {"code": "module_not_in_profile", "codes": ["profile=product"]}


def test_the_page_shows_the_face_scans_in_glossary_words(shipped):
    case_dir, doc = shipped
    for lang in ("uk", "en"):
        html = page.render(doc, manifest.report(case_dir), lang=lang, actor=CLINICIAN, case_dir=case_dir)
        for term in ("page_face_registrations", "face_pair_face_to_scan", "face_pair_face_to_face",
                     "face_scale_unverified", "check_face_fit", "check_face_identity", "frame_kind_face_scan",
                     "link_reason_scan_not_placed"):
            assert page.term(term, lang) in html, (lang, term)
        assert "faces_are_not_compared_for_identity" in html and "param_not_set:face_scale_tolerance" in html
        assert "teeth_not_compared" in html and "param_not_set:face_region_max_share" in html
        # the approved words of a scan's pair («розбіжностей у зубах не знайдено») are never said of a face pair
        rows = html[html.index(page.term("page_face_registrations", lang)):]
        rows = rows[:rows.index("</table>")]
        assert page.term("identity_consistent", lang) not in rows
        # what each fit was made with, and what it says of itself beyond its residuals (Д-121)
        for g in doc["face_registrations"]:
            mv = g["module_values"]
            assert f"params_sha256={mv['params_sha256']}" in rows
            assert f"fit.band_final={mv['fit']['band_final']}" in rows
            assert f"mirror.ratio={mv['mirror']['ratio']}" in rows
            if mv["region"] is not None:
                assert f"region.area_share={mv['region']['area_share']}" in rows
    assert "/tmp" not in html and "face_scan.json" not in html


def shipped_names() -> set:
    return set(P.load().values)


def test_why_no_face_is_merged_names_the_first_stop_that_holds():
    """`capabilities._face_limits`, the order of its reasons when no face scan is placed: an unresolved
    contradiction first, then a pair that waits for the clinician or is stopped by its inconsistency or its side,
    else the data are missing. Held on the function itself: `assess` names a contradiction of the row's own results
    before it asks (it withholds a result or a link), and no rule of this version stops a face link by any other -
    so no case reaches the first of the three. The order is the function's own promise all the same, and nothing
    that is not placed is ever «available»."""
    def why(*reasons):
        doc = {"frames": [{"kind": "face_scan", "study_key": "face-a", "state": "defined", "scale": "unverified"}],
               "links": [{"link_id": "face:face-a", "study_key": "face-a", "path": [], "level": "semantic",
                          "reasons": list(reasons)}],
               "views": []}
        codes, levels, unscaled, reason = capabilities._face_limits(doc, links_read=True)
        assert codes == [f"face=face-a:link={r}" for r in reasons] and levels == set() and unscaled is False
        return reason

    assert why("contradiction_unresolved", "awaiting_clinician") == "contradiction_unresolved"
    assert why("pair_inconsistent", "contradiction_unresolved") == "contradiction_unresolved"
    for stop in ("pair_inconsistent", "laterality_conflict", "awaiting_clinician"):
        assert why(stop) == why(stop, "scan_not_placed") == "awaiting_clinician"
    for stop in ("scan_not_placed", "face_not_registered", "face_inputs_failed", "no_result",
                 "face_frames_ambiguous"):
        assert why(stop) == "data_missing"
    assert why() == "data_missing"


def test_the_face_vocabulary_is_closed_and_worded():
    assert set(faces.METHOD.values()) | {"dental-ct_fusion"} == set(vocab.TRANSFORM_METHODS)
    assert set(faces.UNITS.values()) == set(vocab.TRANSFORM_UNITS)
    assert set(faces.STOPS) <= set(vocab.LINK_REASONS) and set(faces.SCALE_WORST) == set(vocab.FACE_SCALE_STATES)
    assert faces.STRUCTURE == views.FACE_STRUCTURE and faces.REGION_SHARE in shipped_names()
    # of the four scale states only `verified` is millimetres (the frames' units) and the best of them
    assert faces.SCALE_WORST[-1] == "verified" and faces.SCALE_WORST[0] == "mismatch"
    assert faces.IDENTITY_WORST == registration.IDENTITY_WORST and faces.SIDE_WORST == registration.SIDE_WORST
    shipped = P.load()
    for name in list(FACE) + ["face_states_fit_median_mm"]:
        assert shipped.value(name) is None                  # none is set: no source (brief, rule 4)
    assert set(FACE) == {k for k in shipped.values if k.startswith("face_")}
