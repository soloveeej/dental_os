"""Decisions of 2026-11-03 (clarification 3), import items 7, 8 and 10 (SYNTHETIC data only)."""

from __future__ import annotations

import csv
import json
import shutil
import stat
from pathlib import Path

import numpy as np
import pytest

from synthetic_dicom import StudySpec, standard_bilateral_study, write_study
from test_datasets import SYNTH_SOURCE_AGREEMENT, _manifest, _nifti_cohort, _prov, _write_manifest
from tmjmri.cli import main
from tmjmri.datasets import cloud as CL
from tmjmri.datasets.imageio import load_nifti, save_nifti
from tmjmri.datasets.importer import ImportBlocked, Quarantined, import_dataset
from tmjmri.datasets.integrity import verify_dataset
from tmjmri.deid import face as F
from tmjmri.deid import ocr as O

BIRTH = "19700101"
needs_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")


def _cohort_with_phi(root: Path) -> None:
    """Two patients; the series of the second carry a birth date the owner should have removed."""
    rows = [("patient_id", "joint", "disc_diagnosis", "effusion", "center")]
    for pid, leaky in (("SYNTH0001", False), ("SYNTH0002", True)):
        study, _ = standard_bilateral_study("siemens")
        for s in study.series:
            if leaky:
                s.patient = {"PatientBirthDate": BIRTH}
        write_study(StudySpec(study.series, patient_id=pid, patient_name=pid), root / pid)
        rows += [(pid, "right", "normal", "absent", "A"), (pid, "left", "normal", "absent", "A")]
    with open(root / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)


def _dicom_manifest(tmp_path: Path, dataset_id: str, **licence) -> Path:
    # a DUA dataset whose agreement does not allow de-identification on our side (the cohort
    # templates allow it since 2026-11-05, item 5)
    data = _manifest("template_dicom_cohort", id=dataset_id, status="unverified_layout")
    data["licence"]["cloud_processing"] = "allowed_in_writing"
    data["licence"]["recipient_deidentification"] = "unknown"
    data["licence"].update(licence)
    data["source"].update(SYNTH_SOURCE_AGREEMENT)
    return _write_manifest(tmp_path, data)


# ------------------------------------------------------------------ item 7: PHI in the source
def test_dua_source_with_phi_is_quarantined_and_nothing_is_written(tmp_path):
    src = tmp_path / "src"
    _cohort_with_phi(src)
    out = tmp_path / "out"
    with pytest.raises(Quarantined):
        import_dataset(_dicom_manifest(tmp_path, "q_cohort"), src, out, convert=False, **_prov(tmp_path, src))
    assert sorted(p.name for p in out.iterdir()) == ["q_cohort.quarantine.private"]   # no data, no card
    q = out / "q_cohort.quarantine.private"
    assert stat.S_IMODE(q.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in q.iterdir())
    record = json.loads((q / "quarantine.json").read_text())
    assert record["status"] == "quarantined" and record["rule"] == "decision 2026-11-03, item 7"
    assert any(f["code"] == "patientbirthdate_present" and f["count"] > 0 for f in record["findings"])
    assert record["version"]["received_archives"] and len(record["version"]["source_content_sha256"]) == 64
    for text in ((q / "quarantine.json").read_text(), (q / "notice_to_owner.txt").read_text()):
        assert BIRTH not in text and "SYNTH0002" not in text and "labels.csv" not in text  # codes and counts only
    assert "DRAFT" in (q / "notice_to_owner.txt").read_text()


def test_cli_exit_code_8_for_a_quarantined_version(tmp_path, capsys):
    src = tmp_path / "src"
    _cohort_with_phi(src)
    rc = main(["dataset", "import", str(_dicom_manifest(tmp_path, "q_cli")), str(src), "--out", str(tmp_path / "o"),
               "--no-convert"])
    assert rc == 8
    err = capsys.readouterr().err
    assert "quarantined" in err and BIRTH not in err and str(src) not in err


def test_recipient_deidentification_allowed_by_the_dua_lets_the_import_proceed(tmp_path):
    src = tmp_path / "src"
    _cohort_with_phi(src)
    res = import_dataset(_dicom_manifest(tmp_path, "deid_ok", recipient_deidentification="allowed"), src,
                         tmp_path / "out", convert=False, **_prov(tmp_path, src))
    assert "source_phi_removed_by_recipient_as_the_dua_allows" in res.card["limitations"]
    assert res.card["phi"]["source_leak_findings"] > 0 and res.card["phi"]["leaks"] == 0
    assert res.card["counts"]["items_kept"] > 0


def test_public_dataset_excludes_the_items_with_phi_and_drafts_a_platform_notice(tmp_path):
    src = tmp_path / "src"
    _cohort_with_phi(src)
    data = _manifest("template_dicom_cohort", id="open_cohort", status="unverified_layout", access="open")
    data["licence"]["cloud_processing"] = "allowed"
    data["source"].update(SYNTH_SOURCE_AGREEMENT)
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", convert=False, **_prov(tmp_path, src))
    card = res.card
    excluded = {e["reason"]: e["count"] for e in card["exclusions"]}
    assert excluded["source_phi_found_platform_to_notify"] >= 1
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert len({r["subject_ref"] for r in rows if r["excluded"] is None}) == 1   # only the clean patient stays
    assert (res.private_dir / "notice_to_platform.txt").exists()
    assert (res.private_dir / "platform_notice_items.csv").exists()
    assert "source_phi_items_excluded_platform_to_notify" in card["limitations"]
    assert not list(res.out_dir.rglob("*notice*"))                    # the notice stays local


# ------------------------------------------------------------------ item 8: OCR passes and hashes
def test_second_ocr_pass_confirms_only_words_at_the_same_place(monkeypatch):
    calls = []

    def fake(arr, factor=1, timeout_s=60):
        calls.append(factor)
        if factor == 1:
            return [{"text": "JANE", "box": (10, 10, 20, 40)}, {"text": "xqz", "box": (50, 50, 60, 80)}]
        return [{"text": "JANE", "box": (11, 9, 21, 41)}, {"text": "noise", "box": (90, 90, 95, 99)}]

    monkeypatch.setattr(O, "ocr_words", fake)
    words = O.confirmed_words(np.zeros((100, 100)))
    assert [w["text"] for w in words] == ["JANE"] and calls == [1, O.SECOND_PASS_FACTOR]
    calls.clear()
    monkeypatch.setattr(O, "ocr_words", lambda arr, factor=1, timeout_s=60: calls.append(factor) or [])
    assert O.confirmed_words(np.zeros((10, 10))) == [] and calls == [1]       # no second pass without text


def test_recognised_words_are_kept_only_as_keyed_hashes():
    a, b = O.text_digest("JANE", "salt-1"), O.text_digest("JANE", "salt-2")
    assert a != b and len(a) == 16 and "JANE" not in a
    assert a == O.text_digest("JANE", "salt-1")


# ------------------------------------------------------------------ item 10: the cloud folder
def test_writers_other_than_the_exporter_refuse_the_cloud_folder(tmp_path, capsys):
    cloud = CL.init_cloud_folder(tmp_path / "cloud")
    assert (cloud / CL.MARKER).is_file() and CL.cloud_root_of(cloud / "a" / "b") == cloud.resolve()
    assert main(["examples", "--out", str(cloud / "examples")]) == 5
    assert main(["convert", str(tmp_path), "--out", str(cloud / "nifti")]) == 5
    src = tmp_path / "src"
    _nifti_cohort(src)
    data = _manifest("template_nifti_masks", id="to_cloud", status="unverified_layout")
    with pytest.raises(ImportBlocked, match="cloud folder"):
        import_dataset(_write_manifest(tmp_path, data), src, cloud / "out", **_prov(tmp_path, src))
    assert sorted(p.name for p in cloud.iterdir()) == [CL.MARKER]


def _smooth_nifti_cohort(root: Path) -> None:
    """The NIfTI cohort of test_datasets with smooth images: OCR finds nothing in them (random
    noise upscaled 25 times can look like letters to it)."""
    _nifti_cohort(root)
    for f in sorted((root / "images").glob("*.nii.gz")):
        data, aff, _ = load_nifti(f)
        ii, jj, kk = np.meshgrid(*(np.arange(n) for n in data.shape[:3]), indexing="ij")
        save_nifti(f, (100 + 2 * ii + jj + kk).astype(np.int16), aff)


def _imported(tmp_path: Path, dataset_id: str, cloud_processing: str = "allowed_in_writing", ocr: bool = True):
    src = tmp_path / f"src_{dataset_id}"
    _smooth_nifti_cohort(src)
    data = _manifest("template_nifti_masks", id=dataset_id, status="unverified_layout")
    data["licence"]["cloud_processing"] = cloud_processing
    return import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", ocr=ocr, **_prov(tmp_path, src))


@needs_tesseract
def test_export_copies_a_verified_dataset_after_its_own_checks(tmp_path, capsys):
    res = _imported(tmp_path, "exp_ok")
    cloud = CL.init_cloud_folder(tmp_path / "cloud")
    assert main(["dataset", "export", str(res.out_dir), "--to", str(cloud)]) == 0
    copy = cloud / "exp_ok"
    v = verify_dataset(copy)
    assert v["dataset_sha256"] == res.card["import"]["outputs_sha256"]
    assert not (copy / "qa").exists() and not list(copy.rglob("map.csv"))
    assert main(["dataset", "export", str(res.out_dir), "--to", str(cloud)]) == 5   # already there
    assert main(["dataset", "export", str(res.private_dir), "--to", str(cloud)]) == 5  # local-only folder
    assert main(["dataset", "export", str(res.out_dir), "--to", str(tmp_path / "plain")]) == 5  # not a cloud folder
    other = _imported(tmp_path, "exp_licence", cloud_processing="unknown")
    assert main(["dataset", "export", str(other.out_dir), "--to", str(cloud)]) == 5
    assert "licence_does_not_allow_cloud_processing" in capsys.readouterr().err
    assert not (cloud / "exp_licence").exists()


@needs_tesseract
def test_exporter_finds_phi_in_files_by_itself(tmp_path):
    res = _imported(tmp_path, "exp_phi")
    folder = tmp_path / "tampered"
    shutil.copytree(res.out_dir, folder)
    assert CL._phi_problems(folder) == [] and CL._face_problems(folder) == []
    nii = sorted((folder / "images").rglob("*.nii.gz"))[0]
    import nibabel as nib

    img = nib.load(str(nii))
    img.header["descrip"] = b"DOE^JANE"
    nib.save(img, str(nii))
    (folder / "map.csv").write_text("item_ref,patient_key\n", encoding="utf-8")
    (folder / "images" / "x.dcm").write_bytes(b"\0" * 128 + b"DICM" + b"\0" * 16)
    (folder / "notes.txt").write_text("free text", encoding="utf-8")
    kinds = {p.split(":")[0] for p in CL._phi_problems(folder)}
    assert {"nifti_header_text", "local_only_file", "dicom_file", "unexpected_file_type"} <= kinds


def test_exporter_recomputes_the_face_check_from_the_recorded_joints(tmp_path):
    # a whole-head-like volume reaching far in front of the joints: risk yes -> must be zero
    # anterior to the cut plane (decision 2026-11-03, item 10: face check inside the exporter)
    folder = tmp_path / "ds"
    aff = np.eye(4)
    aff[:3, 3] = [-80.0, -100.0, -60.0]
    vol = np.ones((160, 200, 120), dtype=np.int16)
    joints = {"R": [-50.0, 10.0, -20.0], "L": [50.0, 10.0, -20.0]}
    ref = F.JointReference({s: np.asarray(c) for s, c in joints.items()})
    assert F.face_risk(vol.shape, aff, ref)["risk"] == "yes"
    item = {"item_ref": "it1", "subject_ref": "pt1", "excluded": None, "outputs": ["images/pt1/it1.nii.gz"],
            "attributes": {"side": None, "plane": "axial"},
            "face": {"risk": "yes", "basis": "joint_reference", "action": "deface",
                     "joint_reference": {"centers_lps_mm": joints}}}
    (folder / "images" / "pt1").mkdir(parents=True)
    (folder / "items.jsonl").write_text(json.dumps(item) + "\n", encoding="utf-8")
    save_nifti(folder / "images" / "pt1" / "it1.nii.gz", vol, aff)
    assert [p.split(":")[0] for p in CL._face_problems(folder)] == ["face_not_removed"]
    defaced, _ = F.deface(vol, aff, ref)
    save_nifti(folder / "images" / "pt1" / "it1.nii.gz", defaced, aff)
    assert CL._face_problems(folder) == []
    item["face"].pop("joint_reference")
    (folder / "items.jsonl").write_text(json.dumps(item) + "\n", encoding="utf-8")
    assert [p.split(":")[0] for p in CL._face_problems(folder)] == ["no_joint_reference_recorded"]


def test_imported_face_records_carry_the_joint_reference(tmp_path):
    res = _imported(tmp_path, "exp_ref", ocr=False)
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    refs = [r["face"]["joint_reference"]["centers_lps_mm"] for r in rows if r["face"]]
    assert refs and all(set(c) == {"R", "L"} for c in refs)
