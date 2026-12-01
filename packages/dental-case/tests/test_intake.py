"""Intake (PLT-ING-01…04): a type from the content, one fate per file, no file lost, duplicates by hash,
questions for what may be several things, quarantine for what the platform does not take, no original name in
the report. One synthetic sample of every file type."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import struct
import zipfile

import pytest

from dentalcase import build, intake, roles

from conftest import MODULE_FIXTURES

CLINICIAN = roles.Actor("clinician", "u1")


def _nifti() -> bytes:
    hdr = bytearray(352)
    hdr[0:4] = struct.pack("<i", 348)
    hdr[344:348] = b"n+1\x00"
    return bytes(hdr)


def samples() -> dict[str, bytes]:
    """name in the inbox -> bytes; the names are raw-looking on purpose (synthetic year 2090). The same bytes every
    time: the archives carry a fixed time (a zip's and a gzip's own stamps are the clock's otherwise, and the test
    makes the samples twice)."""
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr(zipfile.ZipInfo("a.txt", date_time=(2090, 1, 1, 0, 0, 0)), "synthetic")
    return {
        "series/demo_20900101_1.dcm": b"\x00" * 128 + b"DICM" + b"\x02\x00" * 20,
        "demo_cbct.nii": _nifti(),
        "demo_cbct2.nii.gz": gzip.compress(_nifti() + b"\x00" * 4, mtime=0),
        "upper.stl": b"\x00" * 80 + struct.pack("<I", 1) + b"\x00" * 50,
        "lower_ascii.stl": b"solid demo\n facet normal 0 0 1\n  outer loop\n   vertex 0 0 0\n  endloop\n endfacet\nendsolid\n",
        "face.ply": b"ply\nformat ascii 1.0\nelement vertex 0\nend_header\n",
        "face.obj": b"# synthetic\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n",
        "ct_analysis.json": (MODULE_FIXTURES / "dental-ct/research/analysis.json").read_bytes(),
        "ct_planner.json": (MODULE_FIXTURES / "dental-ct/research/planner.json").read_bytes(),
        "zebris_export.json": json.dumps({"device": "jaw tracker", "samples": []}).encode(),
        "smile.jpg": b"\xff\xd8\xff\xe0" + b"\x00" * 32,
        "ceph.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
        "pano.tif": b"II*\x00" + b"\x00" * 32,
        "report.pdf": b"%PDF-1.4\n%synthetic\n",
        "case.zip": z.getvalue(),
        "unknown.bin": b"\x00\x01\x02\x03 not a known type",
        "empty.dat": b"",
        "copy_of_smile.jpg": b"\xff\xd8\xff\xe0" + b"\x00" * 32,
    }


EXPECTED_TYPE = {"series/demo_20900101_1.dcm": "dicom", "demo_cbct.nii": "nifti", "demo_cbct2.nii.gz": "nifti_gz",
                 "upper.stl": "stl", "lower_ascii.stl": "stl", "face.ply": "ply", "face.obj": "obj",
                 "ct_analysis.json": "module_output", "ct_planner.json": "module_output", "zebris_export.json": "json",
                 "smile.jpg": "jpeg", "ceph.png": "png", "pano.tif": "tiff", "report.pdf": "pdf", "case.zip": "zip",
                 "unknown.bin": "unknown", "empty.dat": "unknown", "copy_of_smile.jpg": "jpeg"}


@pytest.fixture
def inbox(tmp_path):
    root = tmp_path / "inbox"
    for name, data in samples().items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    return root


def _run(inbox, case_dir, **request):
    return intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, **request}, CLINICIAN)


def test_the_type_comes_from_the_content_never_the_name():
    for name, data in samples().items():
        assert intake.file_type(data) == EXPECTED_TYPE[name], name
    # a JPEG named .stl is a JPEG
    assert intake.file_type(samples()["smile.jpg"]) == "jpeg"


def test_no_file_disappears(inbox, tmp_path):
    case_dir = tmp_path / "case"
    report = _run(inbox, case_dir)
    by_sha = {}
    assert len(report["files"]) == len(samples())
    for e in report["files"]:
        if e["fate"] == "duplicate":
            assert report["files"][e["of"] - 1]["sha256"] == e["sha256"]
            continue
        kept = (case_dir / e["path"]).read_bytes()
        assert hashlib.sha256(kept).hexdigest() == e["sha256"]
        by_sha[e["sha256"]] = e
    assert {hashlib.sha256(d).hexdigest() for d in samples().values()} <= set(by_sha)
    assert sum(report["counts"].values()) == len(samples())


def test_each_type_gets_its_fate(inbox, tmp_path):
    report = _run(inbox, tmp_path / "case")
    fates = {e["type"]: set() for e in report["files"]}
    for e in report["files"]:
        fates[e["type"]].add(e["fate"])
    assert fates["module_output"] == {"module_result"}
    assert fates["zip"] == {"quarantine"} and fates["unknown"] == {"quarantine"}
    assert fates["pdf"] == {"attachment"}                       # one possible role: an attachment
    for kind in ("dicom", "nifti", "nifti_gz", "stl", "ply", "obj", "json", "png", "tiff"):
        assert fates[kind] == {"question"}, kind                 # several possible roles: the clinician says
    assert fates["jpeg"] == {"question", "duplicate"}


def test_module_outputs_of_one_study_go_to_one_study(inbox, tmp_path):
    report = _run(inbox, tmp_path / "case")
    keys = {e["study_key"] for e in report["files"] if e["fate"] == "module_result"}
    assert keys == {"cbct-1"}


def test_an_answer_settles_a_question_and_a_wrong_one_does_not(inbox, tmp_path):
    sha = lambda name: hashlib.sha256(samples()[name]).hexdigest()
    report = _run(inbox, tmp_path / "case", answers={
        sha("upper.stl"): {"role": "intraoral_scan_upper", "study": "scan-upper"},
        sha("face.obj"): {"role": "face_scan"},                     # a raw mesh is no face scan (phase 4, Д-94)
        sha("ceph.png"): {"role": "cbct"}})                         # a PNG cannot be a CBCT
    by = {e["sha256"]: e for e in report["files"]}
    assert by[sha("upper.stl")]["fate"] == "input" and by[sha("upper.stl")]["study_key"] == "scan-upper"
    face = by[sha("face.obj")]
    assert (face["fate"], face["reason"]) == ("question", "face_scan_not_imported")
    assert "face_scan" not in face["candidates"] and "role" not in face
    assert (by[sha("ceph.png")]["fate"], by[sha("ceph.png")]["reason"]) == ("question", "answer_not_a_candidate")


def test_the_report_holds_no_original_name_and_the_mapping_is_private(inbox, tmp_path):
    case_dir = tmp_path / "case"
    _run(inbox, case_dir)
    text = (case_dir / "intake_report.json").read_text() + (case_dir / "manifest.json").read_text()
    for name in samples():
        assert name.rsplit("/", 1)[-1] not in text
    assert "demo_20900101" not in text
    # the original names live only in a file the repository guard keeps out of git (`*mapping*.csv`)
    assert "series/demo_20900101_1.dcm" in (case_dir / "intake_private_mapping.csv").read_text()


def test_the_same_inbox_again_adds_only_duplicates(inbox, tmp_path):
    a = _run(inbox, tmp_path / "a")
    case_a = (tmp_path / "a" / "case.json").read_bytes()
    b = _run(inbox, tmp_path / "a")
    assert b["files"][:len(a["files"])] == a["files"] and b["batches"] == 2
    assert {e["fate"] for e in b["files"][len(a["files"]):]} == {"duplicate"}
    assert (tmp_path / "a" / "case.json").read_bytes() == case_a           # nothing new: no new case version


def test_a_later_intake_keeps_every_earlier_file_and_may_settle_its_questions(inbox, tmp_path):
    """Review of phase 1b, finding 2: a second intake into a case never drops or overwrites the first's files."""
    case_dir = tmp_path / "case"
    first = _run(inbox, case_dir)
    kept = {e["path"]: (case_dir / e["path"]).read_bytes() for e in first["files"] if e.get("path")}
    later = tmp_path / "later"
    later.mkdir()
    (later / "another.pdf").write_bytes(b"%PDF-1.4\n%another synthetic attachment\n")
    (later / "another.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
    stl = hashlib.sha256(samples()["upper.stl"]).hexdigest()
    report = _run(later, case_dir, answers={stl: {"role": "intraoral_scan_upper"}})
    assert [e["n"] for e in report["files"]] == list(range(1, len(samples()) + 3))
    settled = next(e for e in report["files"] if e["sha256"] == stl)
    assert (settled["fate"], settled["role"], settled["settled_in_batch"], settled["answered_by"]) == (
        "input", "intraoral_scan_upper", 2, "clinician")
    for path, data in kept.items():
        if path.startswith("pending/") and path == f"pending/p-{settled['n']}.stl":
            assert not (case_dir / path).exists() and (case_dir / settled["path"]).read_bytes() == data
        else:
            assert (case_dir / path).read_bytes() == data, path            # never overwritten
    rows = (case_dir / "intake_private_mapping.csv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1 + len(samples()) + 2
    doc = build.case.load(case_dir / "case.json")
    assert {r["kind"] for r in doc["module_results"]} == {"cbct_analysis", "cbct_planner_lps"}   # still there


def test_an_assistants_answers_need_the_clinicians_confirmation(inbox, tmp_path):
    stl = hashlib.sha256(samples()["upper.stl"]).hexdigest()
    request = {"case_id": "SYNTHPT1", "synthetic": True, "answers": {stl: {"role": "intraoral_scan_upper"}}}
    assistant = roles.Actor("assistant", "asst-01")
    with pytest.raises(roles.PermissionDenied):
        intake.intake(inbox, tmp_path / "c", request, assistant)
    report = intake.intake(inbox, tmp_path / "c", request, assistant, confirmed_by=CLINICIAN)
    assert next(e for e in report["files"] if e["sha256"] == stl)["answered_by"] == \
        "assistant_confirmed_by_clinician"


@pytest.mark.parametrize("case_id", ["Petrenko Ivan 2090-01-01", "12345678", "synthpt1", "SYNTHPT1\n", None])
def test_a_case_id_is_a_pseudonym(inbox, tmp_path, case_id):
    with pytest.raises(intake.IntakeError):
        intake.intake(inbox, tmp_path / "c", {"case_id": case_id, "synthetic": True}, CLINICIAN)
    assert not (tmp_path / "c").exists()


def test_the_case_folder_and_the_inbox_lie_apart(inbox, tmp_path):
    for case_dir in (inbox / "case", inbox):
        with pytest.raises(intake.IntakeError):
            _run(inbox, case_dir)
    with pytest.raises(intake.IntakeError):
        _run(tmp_path, tmp_path / "case")            # the inbox holds the case folder


def test_a_name_of_the_anonymiser_marks_the_file_and_is_not_kept(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "ABCD1234_cbct2.nii").write_bytes(_nifti())
    report = _run(inbox, tmp_path / "case")
    (e,) = report["files"]
    assert e["marks"] == ["anonymiser_name"]
    assert "ABCD1234" not in (tmp_path / "case" / "intake_report.json").read_text(encoding="utf-8")


def test_the_manifest_builds_a_case(inbox, tmp_path):
    case_dir = tmp_path / "case"
    _run(inbox, case_dir)
    m = json.loads((case_dir / "manifest.json").read_text())
    doc = build.build(m, case_dir)
    assert {r["kind"] for r in doc["module_results"]} == {"cbct_analysis", "cbct_planner_lps"}
    assert any(s["modality"] == "attachment" and s["attachment_kind"] == "other" for s in doc["studies"])


def test_only_synthetic_cases_and_only_the_roles_that_may(inbox, tmp_path):
    with pytest.raises(intake.IntakeError):
        intake.intake(inbox, tmp_path / "c", {"case_id": "SYNTHPT1", "synthetic": False}, CLINICIAN)
    for role in ("patient", "admin", "auditor"):
        with pytest.raises(roles.PermissionDenied):
            intake.intake(inbox, tmp_path / "c", {"case_id": "SYNTHPT1", "synthetic": True}, roles.Actor(role, "u2"))


RECORD = json.dumps({"schema_version": "ct_phantom.v1", "study_id": "phantom:demo_cbct", "volume_sha256": "0" * 64,
                     "labels_sha256": "1" * 64, "derived": []}).encode()
SIDECAR = json.dumps({"schema_version": "ct_volume.v3", "study_id": "SYNTH001_cbct"}).encode()
LANDMARKS = json.dumps({"format": "dentalceph-landmarks", "version": "1.0", "case_id": "SYNTHPT1"}).encode()


def test_a_modules_own_input_is_known_by_its_content_before_its_outputs():
    assert intake.file_type(RECORD) == intake.file_type(SIDECAR) == intake.file_type(LANDMARKS) == "module_input"
    assert [intake.module_input_role(json.loads(x)) for x in (RECORD, SIDECAR, LANDMARKS)] == \
        ["cbct_record", "cbct_sidecar", "ceph_landmarks"]
    assert intake.file_type((MODULE_FIXTURES / "dental-ct/research/analysis.json").read_bytes()) == "module_output"


@pytest.mark.parametrize("key", ["cbct-2091-03-04", "cbct-20910304", "scan-12345", "cbct-04_03_2091",
                                 # the re-check of 01.12: a short date, a month and year, a month's name
                                 "scan-01-12-26", "cbct-03-04", "scan-12-2026", "scan-2026-12", "cbct-1dec2026",
                                 "cbct-dec-1", "scan-1234"])
def test_a_study_key_like_a_date_or_a_card_number_is_refused(tmp_path, key):
    """A study key reaches the journal, the access log and the page (the review of 01.12): it is screened as a
    module's code is."""
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "demo_cbct.nii").write_bytes(_nifti())
    vol = hashlib.sha256(_nifti()).hexdigest()
    with pytest.raises(intake.IntakeError):
        _run(inbox, tmp_path / "a", answers={vol: {"role": "cbct", "study": key}})
    assert not (tmp_path / "a").exists() or not any((tmp_path / "a").iterdir())


def test_a_part_of_a_study_joins_only_the_study_the_answer_names(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "demo_cbct.nii").write_bytes(_nifti())
    (inbox / "demo_cbct_phantom.json").write_bytes(RECORD)
    (inbox / "demo_ceph_points.json").write_bytes(LANDMARKS)
    vol, rec = (hashlib.sha256(x).hexdigest() for x in (_nifti(), RECORD))
    report = _run(inbox, tmp_path / "a", answers={vol: {"role": "cbct", "study": "cbct-a"}})
    fates = {e["type"]: (e["fate"], e.get("reason"), e.get("study_key")) for e in report["files"]}
    assert fates["module_input"] != ("input", None, "cbct-a")
    record = next(e for e in report["files"] if e["sha256"] == hashlib.sha256(RECORD).hexdigest())
    assert (record["fate"], record["reason"], record["candidates"]) == ("question", "study_not_named", ["cbct_record"])
    landmarks = next(e for e in report["files"] if e["sha256"] == hashlib.sha256(LANDMARKS).hexdigest())
    assert (landmarks["fate"], landmarks["role"]) == ("input", "ceph_landmarks")      # one role, a study of its own
    report = _run(inbox, tmp_path / "b", answers={vol: {"role": "cbct", "study": "cbct-a"},
                                                  rec: {"role": "cbct_record", "study": "cbct-a"}})
    record = next(e for e in report["files"] if e["sha256"] == hashlib.sha256(RECORD).hexdigest())
    assert (record["fate"], record["role"], record["study_key"]) == ("input", "cbct_record", "cbct-a")
    assert report["inputs"]["cbct-a"] == sorted(report["inputs"]["cbct-a"]) and len(report["inputs"]["cbct-a"]) == 2


def test_a_study_holds_one_modality_and_a_made_up_key_never_joins_a_named_study(inbox, tmp_path):
    smile = hashlib.sha256(samples()["smile.jpg"]).hexdigest()
    vol = hashlib.sha256(samples()["demo_cbct.nii"]).hexdigest()
    report = _run(inbox, tmp_path / "c", answers={vol: {"role": "cbct", "study": "cbct-1"},
                                                  smile: {"role": "photo", "study": "cbct-1"}})
    for digest in (smile, vol):                 # neither file takes the study by coming first by name
        e = next(e for e in report["files"] if e["sha256"] == digest)
        assert (e["fate"], e["reason"]) == ("question", "study_of_another_modality")
    ct_results = {e["study_key"] for e in report["files"] if e["fate"] == "module_result"}
    assert "cbct-1" not in ct_results           # the module outputs got a key of their own
    report = _run(inbox, tmp_path / "d", answers={vol: {"role": "cbct", "study": "cbct-1"}})
    assert "cbct-1" not in {e["study_key"] for e in report["files"] if e["fate"] == "module_result"}
    m = build.build(json.loads((tmp_path / "d" / "manifest.json").read_text(encoding="utf-8")), tmp_path / "d")
    assert {s["study_key"]: s["modality"] for s in m["studies"]}["cbct-1"] == "cbct"


def test_an_intake_stopped_half_way_leaves_the_earlier_report_true(inbox, tmp_path, monkeypatch):
    """Re-check N1: a question settled by a later batch keeps its file in pending/ until the new report is stored."""
    case_dir = tmp_path / "case"
    first = _run(inbox, case_dir)
    stl = hashlib.sha256(samples()["upper.stl"]).hexdigest()
    pending = next(e["path"] for e in first["files"] if e["sha256"] == stl)
    real = build._atomic_write

    def failing(path, data):
        if path.name == "intake_report.json":
            raise OSError("no space left on the disk")
        real(path, data)
    monkeypatch.setattr(build, "_atomic_write", failing)
    later = tmp_path / "later"
    later.mkdir()
    with pytest.raises(OSError):
        _run(later, case_dir, answers={stl: {"role": "intraoral_scan_upper"}})
    monkeypatch.setattr(build, "_atomic_write", real)
    stored = json.loads((case_dir / "intake_report.json").read_text(encoding="utf-8"))
    assert stored == json.loads(json.dumps(first)) and (case_dir / pending).is_file()
    report = _run(later, case_dir, answers={stl: {"role": "intraoral_scan_upper"}})
    settled = next(e for e in report["files"] if e["sha256"] == stl)
    assert settled["fate"] == "input" and not (case_dir / pending).exists()
    rows = {r.split(",")[0]: r for r in (case_dir / "intake_private_mapping.csv").read_text(encoding="utf-8").splitlines()}
    assert rows[str(settled["n"])].endswith(settled["path"])          # the private mapping follows the file (N4)


def test_an_answer_that_settles_nothing_is_reported(inbox, tmp_path):
    case_dir = tmp_path / "case"
    vol = hashlib.sha256(samples()["demo_cbct.nii"]).hexdigest()
    _run(inbox, case_dir, answers={vol: {"role": "cbct", "study": "cbct-a"}})
    later = tmp_path / "later"
    later.mkdir()
    report = _run(later, case_dir, answers={vol: {"role": "cbct", "study": "cbct-b"}, "0" * 64: {"role": "photo"}})
    assert report["answers_not_applied"] == [{"sha256": "0" * 64, "reason": "no_such_file"},
                                             {"sha256": vol, "reason": "already_settled"}]
    assert next(e for e in report["files"] if e["sha256"] == vol)["study_key"] == "cbct-a"


@pytest.mark.parametrize("name, data, reason, marks", [
    ("ids.csv", b"pseudo,card\nSYNTH001,000000\n", "private_table", ["identifier_table"]),
    ("export_mapping.csv", b"n,original\n1,x\n", "private_table", ["identifier_table"]),
    ("list.csv", "surname,phone\nDemo,0\n".encode(), "private_table", ["identifier_table"]),
    ("notes.txt", b"seen on 2090-01-01", "identifier_suspect", []),
])
def test_a_table_of_identifiers_or_a_text_with_one_never_enters_the_case(tmp_path, name, data, reason, marks):
    """Re-check N5: such a file is listed, but its bytes stay in the inbox (CLAUDE.md rule 4)."""
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / name).write_bytes(data)
    report = _run(inbox, tmp_path / "case")
    (e,) = report["files"]
    assert (e["fate"], e["reason"], e.get("marks", [])) == ("refused", reason, marks) and "path" not in e
    held = [p for p in (tmp_path / "case").rglob("*") if p.is_file() and p.read_bytes() == data]
    assert held == []


def test_a_modules_result_of_a_clinic_study_marks_the_case(tmp_path):
    doc = json.loads((MODULE_FIXTURES / "dental-ct/research/analysis.json").read_text(encoding="utf-8"))
    doc.update(study_kind="clinic", study_id="ABCD1234_cbct", patient_pseudo_id="ABCD1234", case_id="ABCD1234")
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "result.json").write_text(json.dumps(doc), encoding="utf-8")
    report = _run(inbox, tmp_path / "case")
    (e,) = report["files"]
    assert e["fate"] == "module_result" and e["marks"] == ["clinic_result"]
    from dentalcase import manifest
    assert manifest.clinic_marks(report) == ["clinic_result"]


def test_the_clinicians_answer_names_the_study_of_a_modules_result(tmp_path):
    """Phase 2 (decision Д-4): a scan's dental-seg document joins the visit of its mesh because the clinician says
    so; answered into a study of another modality it stays where its own reference groups it."""
    inbox, case_dir = tmp_path / "inbox", tmp_path / "case"
    seg = (MODULE_FIXTURES / "dental-seg/scan_lower_ortho.json").read_bytes()
    other = (MODULE_FIXTURES / "dental-seg/scan_upper_mixed.json").read_bytes()
    stl = b"\x00" * 80 + __import__("struct").pack("<I", 1) + b"\x00" * 50
    inbox.mkdir()
    (inbox / "a.json").write_bytes(seg)
    (inbox / "b.json").write_bytes(other)
    (inbox / "lower.stl").write_bytes(stl)
    (inbox / "vol.nii").write_bytes(b"\x5c\x01" + b"\x00" * 342 + b"n+1\x00" + b"\x00" * 8)
    h = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    answers = {h(seg): {"study": "scan-a"}, h(stl): {"role": "intraoral_scan_lower", "study": "scan-a"},
               h(other): {"study": "cbct-x"},
               h((inbox / "vol.nii").read_bytes()): {"role": "cbct", "study": "cbct-x"}}
    report = intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": answers},
                           CLINICIAN)
    by = {e["sha256"]: e for e in report["files"]}
    assert by[h(seg)]["study_key"] == "scan-a" and by[h(seg)]["answered_by"] == "clinician"
    assert by[h(stl)]["study_key"] == "scan-a"
    assert by[h(other)]["study_key"] not in ("cbct-x", "scan-a") and "answered_by" not in by[h(other)]
    assert {"sha256": h(other), "reason": "study_of_another_modality"} in report["answers_not_applied"]
