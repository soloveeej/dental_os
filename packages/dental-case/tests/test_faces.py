"""Phase 4, the face scan in a case (faces.py; PLT-FACE-01, PLT-FACE-02, PLT-SEC-03; docs/phase4.md; decisions
Д-94…Д-101): dental-face's files through the adapter and the intake, the face study's state and surface, the
registrations with their checks, scales, outcomes and levels, the links, the contradictions, the queue, the review
layer's face pairs, the capability rows, the scene and the parser.

The heads are dental-face's synthetic head showing the teeth of dental-ct's phantom scan, made and registered by
the modules' own commands (phantom_faces.py); the case is the fused phantom case of phase 2. Every bound is a test
value: with the shipped parameters each of these checks is «не оцінено»."""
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
    assert reg.fields["observations"] == {
        "registration_kind": "face_to_scan", "registered": True, "moving_surface_sha256": obs["surface_sha256"],
        "fixed_sha256": json.loads(registration_files(heads)["teeth"].read_text())["fixed"]["mesh_sha256"]}
    g = adapters.geometry("dental-face", registration_files(heads)["teeth"].read_bytes())
    assert g["registered"] and FR.is_rigid(g["matrix"]) and g["scale_estimated"] and g["fit"]["converged"]
    assert adapters.geometry("dental-face", (heads / "right" / "retractor" / "face_scan.json").read_bytes()) is None


def test_who_declared_the_calibration_stays_in_the_modules_file(heads):
    """The person's id is dental-face's record; the case keeps the role (as the review layer's `by`)."""
    r = adapters.read("dental-face", heads / "declared" / "rest" / "face_scan.json")
    assert r.accepted and r.fields["observations"]["scale_declared"] is True
    assert "scale.declared_by.role=clinician" in r.fields["contents"]
    assert "scale.status=declared_calibration" in r.fields["contents"]
    assert "clin-01" not in json.dumps(r.fields)
    assert "scale.status=unverified" not in r.fields["module_blocks"]
    # the same exported file, so the same surface: the declaration changes the result, never the geometry
    assert sha(heads / "declared" / "rest" / "face.ply") == sha(heads / "right" / "rest" / "face.ply")


def _mirror_matrix(d):
    d["transform_moving_to_fixed"][0] = [-x for x in d["transform_moving_to_fixed"][0]]


@pytest.mark.parametrize("which,edit,code", [
    ("teeth", lambda d: d.update(format="face_registration.v2"), "unknown_version"),
    ("teeth", _mirror_matrix, "schema_invalid"),                                    # a reflection is no rigid transform
    ("teeth", lambda d: d["fit"].update(stability=None), "schema_invalid"),         # a fit without its numbers
    ("teeth", lambda d: d.update(scale_moving_to_fixed=0), "schema_invalid"),
    ("teeth", lambda d: d["moving"].update(state="rest"), "schema_invalid"),        # only a retractor scan shows teeth
    ("teeth", lambda d: d.update(operator="demo"), "schema_invalid"),
    ("teeth", lambda d: d["moving"].update(study_id="face-2090-03-01"), "identifier_suspect"),
    ("rest", lambda d: d.update(scale_moving_to_fixed=1.02), "schema_invalid"),     # a rigid fit has the scale 1
    ("rest", lambda d: d["region"].update(name="cheeks"), "schema_invalid"),        # a region the module does not know
    ("rest", lambda d: d.update(region=None), "schema_invalid"),
    ("rest", lambda d: d["mirror"].update(verdict="fits"), "schema_invalid"),
])
def test_a_changed_registration_is_refused_with_its_code(heads, tmp_path, which, edit, code):
    r = adapters.read("dental-face", _edited(tmp_path, registration_files(heads)[which], edit))
    assert not r.accepted and r.fields == {} and r.rejection["code"] == code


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
    # what the case waits for of a face scan is its day alone (Д-101)
    for key in by_state.values():
        for name in ("dentition_stage", "age_at_study", "mandible_state"):
            assert doc["null_reasons"][f"/clinical_input/{name}/{key}"]["reason"] == "not_applicable"
        assert doc["clinical_input"]["days_from_anchor"][key]["value"] == 0
    assert not [i for i in confirmations.items(doc) if i["what"] == "declaration_missing"
                and i["study_key"] in by_state.values()]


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
    is verified by the teeth, nothing is geometric."""
    _, doc = shipped
    f = face_studies(doc)
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert checks(teeth) == {"face_inputs": "passed", "face_state": "passed", "face_scale": "not_assessed",
                             "face_mirror": "passed", "face_fit": "not_assessed", "face_identity": "not_assessed",
                             "time": "not_assessed"}
    assert "param_not_set:face_scale_tolerance" in codes(teeth, "face_scale")
    assert {f"param_not_set:{k}" for k in ("face_teeth_fit_median_mm", "face_teeth_fit_p95_mm",
                                           "face_fit_min_stability", "face_fit_min_used_fraction")} <= set(
        codes(teeth, "face_fit"))
    assert (teeth["identity"], teeth["side"], teeth["level"]) == ("not_assessed", "agrees", "approximate")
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


def test_the_right_head_is_registered_with_the_teeth_within_the_test_bounds(fresh, heads):
    _, doc = fresh
    assert case.problems(doc, params=FACE_TEST) == []
    f = face_studies(doc)
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert set(checks(teeth).values()) == {"passed"}
    assert (teeth["identity"], teeth["side"], teeth["marks"], teeth["level"]) == ("consistent", "agrees", [], "geometric")
    mv = teeth["module_values"]
    assert abs(mv["scale"] - 1.0) < 0.001 and mv["fit"]["residual_median"] < 0.1 and mv["scale_estimated"]
    edge = next(t for t in doc["transforms"] if t["transform_id"] == teeth["transform_id"])
    assert (edge["from"], edge["to"], edge["body"], edge["method"], edge["units"], edge["level"]) == (
        f"face:{f['retractor']}", f"scan:{STUDY['right']}:upper", "cranium", "dental-face_teeth", "mm", "geometric")
    assert edge["scale"] == mv["scale"] and FR.is_rigid(edge["matrix"])         # the scale apart, never in the matrix
    assert edge["residual"] == {"kind": "surface_fit", "median": mv["fit"]["residual_median"],
                                "p95": mv["fit"]["residual_p95"]}
    # the teeth confirm millimetres: the retractor scan's frame is in millimetres, the other states' are not
    frames = {x["frame_id"]: x for x in doc["frames"]}
    assert (frames[f"face:{f['retractor']}"]["scale"], frames[f"face:{f['retractor']}"]["units"]) == ("verified", "mm")
    for state in ("rest", "smile"):
        assert (frames[f"face:{f[state]}"]["scale"], frames[f"face:{f[state]}"]["units"]) == (
            "unverified", "as_exported")
    # the known transform: the planted points of the teeth land where the scan holds them
    kp, m = truth(heads)["known_points"]["teeth"], FR.similarity(edge["matrix"], edge["scale"])
    worst = max(math.dist(FR.apply(m, p), q) for p, q in zip(kp["retractor_file"], kp["scan"]))
    assert worst < 0.15                                    # test bound: the head's surface noise is 0.05 mm
    # the face is tied through the scan's upper jaw, which itself waits for the clinician (a symmetric arch)
    assert link(doc, f"scan:{STUDY['right']}:upper")["reasons"] == ["awaiting_clinician"]
    own = link(doc, f"face:{f['retractor']}")
    assert (own["level"], own["path"], own["reasons"], own["scale"]) == ("semantic", [], ["scan_not_placed"], "verified")


def test_a_face_scan_is_placed_through_the_scans_upper_jaw_never_above_its_level(fresh, heads, scans):
    case_dir, doc = fresh
    f = face_studies(doc)
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    scan_link = link(doc, f"scan:{STUDY['right']}:upper")
    assert scan_link["level"] == "approximate" and scan_link["path"]           # a confirmation is never geometric
    own = link(doc, f"face:{f['retractor']}")
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert teeth["level"] == "geometric"                                       # its own edge holds every check
    assert own["path"] == [teeth["transform_id"]] + scan_link["path"]
    assert (own["level"], own["reasons"], own["identity"], own["side"]) == (
        "approximate", [], "consistent", "confirmed_by_clinician")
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


def test_a_declared_calibration_verifies_the_scale_and_the_teeth_may_still_contradict_it(fused, heads, tmp_path):
    case_dir = copy_of(fused, tmp_path / "a")
    add_faces(case_dir, tmp_path / "a", heads, "declared", scans_from="declared")
    doc = manifest.refresh(case_dir)                       # the shipped parameters: no bound is needed for this
    f = face_studies(doc)
    frames = {x["frame_id"]: x for x in doc["frames"]}
    for key in f.values():
        assert (frames[f"face:{key}"]["scale"], frames[f"face:{key}"]["units"]) == ("verified", "mm")
    assert "scale_unverified" not in output(doc, "face_3d")["notices"]
    states = face_reg(doc, f["rest"], f["retractor"])
    assert checks(states)["face_scale"] == "passed"         # both scans' own scales verified
    assert checks(states)["face_identity"] == "not_assessed"
    # a declaration the teeth contradict is a mismatch, whatever was declared
    doc = manifest.refresh(case_dir, params=P.Params.for_test(**PHASE2, **{**FACE, "face_scale_tolerance": 1e-9}))
    teeth = face_reg(doc, f["retractor"], STUDY["right"])
    assert checks(teeth)["face_scale"] == "failed"
    assert next(x for x in doc["frames"] if x["frame_id"] == f"face:{f['retractor']}")["scale"] == "mismatch"
    assert checks(face_reg(doc, f["rest"], f["retractor"]))["face_scale"] == "failed"


def test_a_mirrored_head_is_a_side_conflict_and_a_contradiction(fused, heads, tmp_path):
    """Brief 5.4: a mirrored file blocks. dental-face fits the mirrored copy too; the platform reads its verdict."""
    case_dir = copy_of(fused, tmp_path)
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
    assert set(found[0]["sources"]) == {teeth["result_id"], teeth["pairing"]["moving_result"], scan_doc}
    assert f"face_registration={teeth['face_registration_id']}" in found[0]["codes"]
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
    assert right["identity"] == "consistent" and set(checks(right).values()) == {"passed"}
    assert checks(wide)["face_fit"] == "failed" and checks(wide)["face_identity"] == "failed"
    assert set(codes(wide, "face_identity")) <= set(faces.INCONSISTENT) and codes(wide, "face_identity")
    assert (wide["identity"], wide["level"]) == ("pair_inconsistent", "approximate")
    assert checks(wide)["face_scale"] == "failed"           # another arch form fits only at another scale
    # one head with two scans: the teeth that contradict it leave its scale a mismatch
    assert next(x for x in doc["frames"] if x["frame_id"] == f"face:{key}")["scale"] == "mismatch"
    items = {(i["what"], i["detail"]): i for i in confirmations.items(doc) if i["study_key"] == key}
    cause = items[("face_pair_cause", WIDE)]
    assert cause["decision"] == {"kind": "pair_identity", "subject": {"face_study": key, "with_study": WIDE}}
    assert not review.asked(doc, "pair_identity", cause["decision"]["subject"], "same_patient")
    # the clinician names the cause; the pair stays stopped and is asked no more
    doc = decide(case_dir, doc, "pair_identity", cause["decision"]["subject"], "another_patient",
                 "the scan of another visit", params=FACE_TEST)
    assert face_reg(doc, key, WIDE)["identity"] == "pair_inconsistent"
    assert ("face_pair_cause", WIDE) not in {(i["what"], i["detail"]) for i in confirmations.items(doc)}
    # with the shipped parameters nothing says inconsistent: the pair waits for the clinician
    doc = manifest.refresh(case_dir)
    assert face_reg(doc, key, WIDE)["identity"] == "pair_inconsistent"          # the cause named still stops (Д-69)
    assert checks(face_reg(doc, key, WIDE))["face_identity"] == "not_assessed"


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
    (_values(mirror__verdict="undetermined"), "face_mirror", "failed", "mirror_not_excluded", "consistent"),
    (_values(mirror__verdict="mirrored_copy_fits_better"), "face_mirror", "failed", "laterality_conflict",
     "consistent"),
    (_days_apart, "time", "failed", "gap_days=45", "consistent"),
    (_undated, "time", "not_assessed", "undated:", "consistent"),
    (_date_withheld, "time", "not_assessed", "date_withheld:", "consistent"),
]


@pytest.mark.parametrize("change,check,state,code,identity", TEETH_RULES,
                         ids=[r[3].rstrip(":").replace("=", "_") + f"-{i}" for i, r in enumerate(TEETH_RULES)])
def test_each_rule_of_a_registration_with_the_teeth_keeps_it_from_the_geometric_level(fresh, change, check, state,
                                                                                    code, identity):
    """The right head's registration holds every check (the test above). One thing changed in what the case holds of
    it - a document no builder makes, read by the rules themselves: the one check that sees it does not pass, with
    its code; the pair is never geometric, and its identity is what the fit and the scale say - an inconsistency
    only where the surfaces do not fit as one anatomy."""
    _, stored = fresh
    doc = copy.deepcopy(stored)
    reg = face_reg(doc, face_studies(doc)["retractor"], STUDY["right"])
    before = {c["check"]: c["state"] for c in faces.teeth_checks(doc, reg, FACE_TEST)}
    assert set(before.values()) == {"passed"}
    change(doc, reg)
    found = {c["check"]: c for c in faces.teeth_checks(doc, reg, FACE_TEST)}
    assert found[check]["state"] == state, found[check]
    assert any(c.startswith(code) for c in found[check]["codes"]), found[check]
    # nothing else that the change does not touch moves
    untouched = {"face_inputs": ("face_state", "face_scale", "face_mirror", "time"),
                 "face_state": ("face_inputs", "face_scale", "face_mirror", "face_fit", "time"),
                 "face_scale": ("face_inputs", "face_state", "face_mirror", "face_fit", "time"),
                 "face_fit": ("face_inputs", "face_state", "face_scale", "face_mirror", "time"),
                 "face_mirror": ("face_inputs", "face_state", "face_scale", "face_fit", "face_identity", "time"),
                 "time": ("face_inputs", "face_state", "face_scale", "face_mirror", "face_fit", "face_identity")}
    if change is not _surface_of_another_scan:                # without its scan the state cannot be told either
        assert all(found[k]["state"] == "passed" for k in untouched[check]), {k: found[k]["state"] for k in found}
    derived = faces.derive(doc, FACE_TEST, {})
    at = [g["face_registration_id"] for g in doc["face_registrations"]].index(reg["face_registration_id"])
    assert derived["registrations"][at]["level"] == "approximate"
    assert derived["platform"][reg["face_registration_id"]][0] == identity
    # the scale is the teeth's to confirm only when the inputs, the state, the fit and the scale all hold
    scale = derived["scales"][reg["face_study"]]
    assert scale == ("mismatch" if code == "scale_mismatch" else
                     "verified" if check in ("face_mirror", "time") else "unverified"), scale
    side = derived["platform"][reg["face_registration_id"]][1]
    assert side == {"mirror_not_excluded": "laterality_not_cross_checked",
                    "laterality_conflict": "laterality_conflict"}.get(code, "agrees")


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


def _fixed_gone(doc, reg):
    _result(doc, reg["pairing"]["fixed_result"])["observations"]["surface_sha256"] = "3" * 64


STATES_RULES = [
    (_region_unknown, "face_region", "failed", "region_not_known"),
    (_no_region, "face_region", "failed", "region=null"),
    (_fixed_in_two_studies, "face_inputs", "failed", "fixed_surface_in_several_studies"),
    (_fixed_gone, "face_inputs", "failed", "fixed_surface_not_in_another_study"),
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
    wrong = of({f["rest"]: "mismatch", f["retractor"]: "verified"})
    assert (wrong["face_scale"]["state"], wrong["face_scale"]["codes"]) == ("failed", [f"scale_mismatch:{f['rest']}"])
    assert of({})["face_scale"]["state"] == "not_assessed"           # nothing known of either: never assumed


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
        # the scan of that state has no reference of its own scale: not assessed, never assumed from the other's
        assert c["face_scale"] == "not_assessed" and codes(g, "face_scale") == [f"scale_unverified:{f[state]}"]
        # a forehead lets the surfaces slide on each other: the fit says so, and is no geometric link
        assert c["face_fit"] == "failed" and "stability_below_bound" in codes(g, "face_fit")
        # brief 10: no conclusion on who a person is from a face - whatever the fit
        assert c["face_identity"] == "not_assessed"
        assert codes(g, "face_identity") == ["faces_are_not_compared_for_identity"]
        assert (g["identity"], g["level"]) == ("not_assessed", "approximate")
        edge = next(t for t in doc["transforms"] if t["transform_id"] == g["transform_id"])
        assert (edge["from"], edge["to"], edge["method"], edge["units"], edge["scale"]) == (
            f"face:{f[state]}", f"face:{f['retractor']}", "dental-face_region", "fixed_as_exported", 1.0)
    # with a floor a forehead clears, the fit of a pair whose scales are verified would be read; here it is not: the
    # rest scan's units are not millimetres
    loose = manifest.refresh(case_dir, params=FACE_SLIDING)
    g = face_reg(loose, f["rest"], f["retractor"])
    assert checks(g)["face_fit"] == "passed" and checks(g)["face_identity"] == "not_assessed"
    assert g["level"] == "approximate"                     # never geometric: its identity is not the platform's to say


def test_a_state_reaches_the_avatar_through_the_retractor_scan_once_the_clinician_confirms(fresh, heads, scans):
    case_dir, doc = fresh
    f = face_studies(doc)
    subject = pair(doc, "rest", f["retractor"])
    # asked only where it places a scan: the retractor scan is not placed yet
    assert not [i for i in confirmations.items(doc) if i["what"].startswith("face_pair")]
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    asked = {(i["what"], i["study_key"]) for i in confirmations.items(doc) if i["what"].startswith("face_pair")}
    assert asked == {(w, f[s]) for w in ("face_pair_identity", "face_pair_side") for s in ("rest", "smile")}
    assert link(doc, f"face:{f['rest']}")["reasons"] == ["awaiting_clinician"]
    # the evidence of the pair names both surfaces, to look at each alone before deciding
    doc = decide(case_dir, doc, "pair_identity", subject, "same_patient", params=FACE_TEST)
    assert face_reg(doc, f["rest"], f["retractor"])["identity"] == "confirmed_by_clinician"
    assert link(doc, f"face:{f['rest']}")["reasons"] == ["awaiting_clinician"]          # its side still waits
    doc = decide(case_dir, doc, "pair_side", subject, "side_agrees", params=FACE_TEST)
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
    sc = scene.scene(doc, None, FACE_TEST)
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
    # only a geometric link is a layer drawn as the others: every other placed scan is «shown on request»
    assert next(n for n in sc["not_drawn"] if n["study_key"] == key)["codes"] == ["shown_on_request"]
    geometric = copy.deepcopy(doc)
    link(geometric, f"face:{key}")["level"] = "geometric"       # a document no builder makes: the scene's own rule
    drawn = scene.scene(geometric, None, FACE_TEST)
    assert [x["level"] for x in drawn["placed"]] == ["geometric"]
    assert key not in {n["study_key"] for n in drawn["not_drawn"]}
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
    """The face case with the right scan's upper jaw confirmed, served with the test parameters."""
    case_dir, doc = fresh
    decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees", params=FACE_TEST)
    viewer = tmp_path / "viewer"
    viewer.mkdir()
    (viewer / "index.html").write_text("<!doctype html><title>v</title>", encoding="utf-8")
    server = serve.CaseServer(case_dir, viewer, [CLIN, ASST, AUD], params=FACE_TEST)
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
    assert any("its level is not the derived one" in x for x in broken(lambda d: reg(d, "rest").update(level="geometric")))
    assert any("its identity is not the derived one" in x for x in broken(
        lambda d: reg(d, "rest").update(identity="consistent")))
    assert any("its side is not the derived one" in x for x in broken(lambda d: reg(d, "rest").update(side="agrees")))
    assert any("its checks is not the derived one" in x for x in broken(
        lambda d: reg(d, "rest")["checks"][-2].update(state="passed", codes=[])))
    assert any("frames differ" in x for x in broken(
        lambda d: next(x for x in d["frames"] if x["frame_id"] == f"face:{f['rest']}").update(scale="verified",
                                                                                              units="mm")))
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


def test_a_cycle_through_a_face_frame_is_composed_with_the_scale(fused, heads, scans, tmp_path):
    """One head registered with two scan visits whose own edges reach the CBCT: a cycle of the cranium's graph. Its
    closure is measured at the data's own points, each face edge applied with its scale; a cycle that does not close
    within the bound leaves none of its edges geometric."""
    case_dir = copy_of(fused, tmp_path)
    add_wide_scan(case_dir, tmp_path, scans)
    add_faces(case_dir, tmp_path, heads, states=("retractor",), registrations=("teeth", "wide"))
    doc = manifest.refresh(case_dir, params=FACE_TEST)
    key = face_studies(doc)["retractor"]
    by_id = {t["transform_id"]: t for t in doc["transforms"]}
    through_face = [c for c in doc["cycles"] if any(t.startswith("t-dental-face") for t in c["transforms"])]
    assert through_face and all(c["body"] == "cranium" for c in through_face)
    measured = [c for c in through_face if c["points"]]
    assert measured, through_face
    for c in measured:
        # a face scan's frame holds no point of the data's own: measured at the scan it passes, in millimetres
        assert c["from"] == f"face:{key}" and f"measured_at={c['to']}" in c["codes"] and c["to"].startswith("scan:")
        assert c["state"] == "failed"                               # the wider arch is not this patient's
        assert all(by_id[i]["level"] == "approximate" for i in c["transforms"])
        edges = [by_id[i] for i in c["transforms"]]
        assert {t["method"] for t in edges} >= {"dental-face_teeth"} and any(abs(t["scale"] - 1.0) > 0.01 for t in edges)
    assert face_reg(doc, key, STUDY["right"])["level"] == "approximate"   # every check passed, its cycle is open
    # with the wider arch's registration not used, no cycle is left and the right one is geometric again
    wide = next(r for r in doc["module_results"] if r["result_id"] == face_reg(doc, key, WIDE)["result_id"])
    doc = decide(case_dir, doc, "result_use", {"result_sha256": wide["sha256"]}, "not_used", "another arch form",
                 params=FACE_TEST)
    assert not [c for c in doc["cycles"] if any(t.startswith("t-dental-face") for t in c["transforms"])]
    assert face_reg(doc, key, STUDY["right"])["level"] == "geometric"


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
    assert "/tmp" not in html and "face_scan.json" not in html


def test_the_face_vocabulary_is_closed_and_worded():
    assert set(faces.METHOD.values()) | {"dental-ct_fusion"} == set(vocab.TRANSFORM_METHODS)
    assert set(faces.UNITS.values()) == set(vocab.TRANSFORM_UNITS)
    assert set(faces.STOPS) <= set(vocab.LINK_REASONS) and set(faces.SCALE_WORST) == set(vocab.FACE_SCALE_STATES)
    assert faces.IDENTITY_WORST == registration.IDENTITY_WORST and faces.SIDE_WORST == registration.SIDE_WORST
    shipped = P.load()
    for name in list(FACE) + ["face_states_fit_median_mm"]:
        assert shipped.value(name) is None                  # none is set: no source (brief, rule 4)
    assert set(FACE) == {k for k in shipped.values if k.startswith("face_")}
