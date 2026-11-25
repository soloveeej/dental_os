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
    """name in the inbox -> bytes; the names are raw-looking on purpose (synthetic year 2090)."""
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("a.txt", "synthetic")
    return {
        "series/demo_20900101_1.dcm": b"\x00" * 128 + b"DICM" + b"\x02\x00" * 20,
        "demo_cbct.nii": _nifti(),
        "demo_cbct2.nii.gz": gzip.compress(_nifti() + b"\x00" * 4),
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
        sha("upper.stl"): {"role": "intraoral_scan", "study": "scan-upper"},
        sha("face.obj"): {"role": "face_scan"},
        sha("ceph.png"): {"role": "cbct"}})                         # a PNG cannot be a CBCT
    by = {e["sha256"]: e for e in report["files"]}
    assert by[sha("upper.stl")]["fate"] == "input" and by[sha("upper.stl")]["study_key"] == "scan-upper"
    assert by[sha("face.obj")]["fate"] == "attachment" and by[sha("face.obj")]["role"] == "face_scan"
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


def test_the_intake_is_idempotent(inbox, tmp_path):
    a = _run(inbox, tmp_path / "a")
    b = _run(inbox, tmp_path / "a")
    assert a == b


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
