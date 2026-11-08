"""Fixes of the independent review of 2026-11-05 (clarification 3). SYNTHETIC data only.

Each test fails when the safeguard it names is removed (the review found nine safeguards that no
test noticed missing)."""

from __future__ import annotations

import copy
import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest
import yaml

from synthetic_dicom import StudySpec, standard_bilateral_study, write_study
from test_datasets import (SYNTH_SOURCE_AGREEMENT, _dicom_cohort, _manifest, _nifti_cohort, _prov,
                           _write_manifest)
from test_datasets_decisions_1103 import _imported, _smooth_nifti_cohort
from tmjmri.assemble import ClosedSlice
from tmjmri.cli import main
from tmjmri.datasets import cloud as CL
from tmjmri.datasets import importer as IM
from tmjmri.datasets.card import render_markdown
from tmjmri.datasets.imageio import save_nifti
from tmjmri.datasets.importer import ImportBlocked, Quarantined, import_dataset
from tmjmri.datasets.manifest import manifest_errors
from tmjmri.deid import face as F
from tmjmri.examples import build_examples, synthetic_ddwr_right

needs_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")


def _nifti_manifest(tmp_path: Path, dataset_id: str, **changes) -> Path:
    data = _manifest("template_nifti_masks", id=dataset_id, status="unverified_layout")
    data["licence"]["cloud_processing"] = "allowed_in_writing"
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(data.get(key), dict):
            data[key].update(value)
        else:
            data[key] = value
    return _write_manifest(tmp_path, data)


def _only_marker(cloud: Path) -> bool:
    return sorted(p.name for p in cloud.iterdir()) == [CL.MARKER]


# ------------------------------------------------------------------ B3: links and ".."
def test_cloud_refusal_follows_links_and_dotdot(tmp_path):
    cloud = CL.init_cloud_folder(tmp_path / "cloud")
    (cloud / "sub").mkdir()
    link = tmp_path / "work_out"
    os.symlink(cloud / "sub", link)
    assert CL.cloud_root_of(link / "new" / "deeper") == cloud.resolve()
    assert CL.cloud_root_of(tmp_path / "nope" / ".." / "cloud" / "x") == cloud.resolve()
    assert CL.cloud_root_of(tmp_path / "elsewhere") is None
    src = tmp_path / "src"
    _nifti_cohort(src)
    with pytest.raises(ImportBlocked, match="cloud folder"):
        import_dataset(_nifti_manifest(tmp_path, "via_link"), src, link, **_prov(tmp_path, src))
    assert main(["examples", "--out", str(tmp_path / "nope" / ".." / "cloud" / "ex")]) == 5
    assert not any((cloud / "sub").iterdir()) and sorted(p.name for p in cloud.iterdir()) == [CL.MARKER, "sub"]


# ------------------------------------------------------------------ M1: every writer
def test_every_writer_and_the_key_store_refuse_the_cloud_folder(tmp_path):
    cloud = CL.init_cloud_folder(tmp_path / "cloud")
    spec, _ = standard_bilateral_study("ge")
    write_study(spec, tmp_path / "in")
    ok_out = str(tmp_path / "inv.json")
    assert main(["inventory", str(tmp_path / "in"), "--out", str(cloud / "inv.json"), "--salt", "s"]) == 5
    assert main(["inventory", str(tmp_path / "in"), "--out", ok_out, "--private-map", str(cloud / "uids.csv"),
                 "--salt", "s"]) == 5
    assert main(["phi-audit", str(tmp_path / "in"), "--out", str(cloud / "phi.json")]) == 5
    save_nifti(tmp_path / "head.nii.gz", np.zeros((4, 4, 4), np.int16), np.eye(4))
    assert main(["localize", "define", "--template", str(tmp_path / "head.nii.gz"), "--right=-50,8,-30",
                 "--left=50,8,-30", "--name", "x", "--method", "y", "--out", str(cloud / "jt.json")]) == 5
    src = tmp_path / "src"
    _nifti_cohort(src)
    with pytest.raises(ImportBlocked, match="key store"):
        import_dataset(_nifti_manifest(tmp_path, "keys_in_cloud"), src, tmp_path / "out",
                       key_dir=cloud / "keys", **{k: v for k, v in _prov(tmp_path, src).items()})
    assert _only_marker(cloud)


# ------------------------------------------------------------------ B1, B2: the gate before the cloud
def test_export_refuses_unscreened_pixels_and_an_unmet_gate(tmp_path, capsys):
    cloud = CL.init_cloud_folder(tmp_path / "cloud")
    plain = _imported(tmp_path, "no_ocr", ocr=False)
    assert main(["dataset", "export", str(plain.out_dir), "--to", str(cloud)]) == 5
    assert "pixels_not_screened_for_burned_in_text" in capsys.readouterr().err
    src = tmp_path / "dicom"
    _dicom_cohort(src)
    data = _manifest("template_dicom_cohort", id="dry", status="unverified_layout")
    data["licence"]["cloud_processing"] = "allowed_in_writing"
    data["source"].update(SYNTH_SOURCE_AGREEMENT)
    dry = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o_dry", convert=False, **_prov(tmp_path, src))
    assert main(["dataset", "export", str(dry.out_dir), "--to", str(cloud)]) == 5
    assert "gate_not_met:dry_run_face_not_checked" in capsys.readouterr().err
    assert _only_marker(cloud)


def test_pixel_flags_of_the_source_make_ocr_a_gate_condition(tmp_path):
    # B2: BurnedInAnnotation=YES cannot be cleaned by rewriting headers, also when the DUA
    # allows our de-identification
    src = tmp_path / "src"
    rows = [("patient_id", "joint", "disc_diagnosis", "effusion", "center")]
    study, _ = standard_bilateral_study("siemens")
    for s in study.series:
        s.extra = {"BurnedInAnnotation": "YES"}
    write_study(StudySpec(study.series, patient_id="SYNTH0001", patient_name="SYNTH0001"), src / "SYNTH0001")
    rows += [("SYNTH0001", "right", "normal", "absent", "A"), ("SYNTH0001", "left", "normal", "absent", "A")]
    (src / "labels.csv").write_text("\n".join(",".join(r) for r in rows) + "\n", encoding="utf-8")
    data = _manifest("template_dicom_cohort", id="burned", status="unverified_layout")
    data["licence"].update(cloud_processing="allowed_in_writing", recipient_deidentification="allowed")
    data["source"].update(SYNTH_SOURCE_AGREEMENT)
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", convert=False, **_prov(tmp_path, src))
    assert "burned_in_text_not_screened" in res.card["gate_stage1"]["reasons"]
    data["licence"]["recipient_deidentification"] = "unknown"           # without that permission: quarantine
    data["id"] = "burned2"
    with pytest.raises(Quarantined):
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out2", convert=False, **_prov(tmp_path, src))


# ------------------------------------------------------------------ M2: check-level findings
def test_unacknowledged_identifiers_and_dates_quarantine_a_dua_version(tmp_path):
    src = tmp_path / "src"
    _dicom_cohort(src)                              # pseudonymous PatientID, acquisition dates and times
    data = _manifest("template_dicom_cohort", id="no_agreement", status="unverified_layout")
    data["licence"].update(cloud_processing="allowed_in_writing", recipient_deidentification="unknown")
    with pytest.raises(Quarantined):
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", convert=False, **_prov(tmp_path, src))
    record = json.loads((tmp_path / "out" / "no_agreement.quarantine.private" / "quarantine.json").read_text())
    codes = {f["code"]: f["severity"] for f in record["findings"]}
    assert codes.get("patientid_present") == "check" and codes.get("acquisitiondate_present") == "check"
    data["source"].update(SYNTH_SOURCE_AGREEMENT)                       # acknowledged by agreement
    data["id"] = "with_agreement"
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", convert=False, **_prov(tmp_path, src))
    assert res.card["phi"]["source_leak_findings"] == 0


# ------------------------------------------------------------------ M3: the exporter's own checks
@needs_tesseract
def test_export_runs_its_own_phi_and_face_checks(tmp_path, monkeypatch):
    res = _imported(tmp_path, "own_checks")
    cloud = CL.init_cloud_folder(tmp_path / "cloud")
    for name in ("_phi_problems", "_face_problems"):
        with monkeypatch.context() as mp:
            mp.setattr(CL, name, lambda folder, **kw: ["seeded:problem"])
            with pytest.raises(CL.CloudFolderError, match="exporter's own checks"):
                CL.export_dataset(res.out_dir, cloud)
    assert _only_marker(cloud)


@needs_tesseract
def test_export_refuses_phi_recorded_in_the_card_and_a_forged_card_text(tmp_path):
    res = _imported(tmp_path, "card_phi")
    cloud = CL.init_cloud_folder(tmp_path / "cloud")
    folder = tmp_path / "copy"
    shutil.copytree(res.out_dir, folder)
    card = json.loads((folder / "data_card.json").read_text())
    (folder / "data_card.md").write_text("# edited\n", encoding="utf-8")
    with pytest.raises(CL.CloudFolderError, match="data_card_md_differs"):
        CL.export_dataset(folder, cloud)
    card["phi"]["leaks"] = 1                        # outside provenance.json, so the folder still verifies
    (folder / "data_card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (folder / "data_card.md").write_text(render_markdown(card), encoding="utf-8")
    with pytest.raises(CL.CloudFolderError, match="phi_findings_in_output"):
        CL.export_dataset(folder, cloud)
    assert _only_marker(cloud)


def test_exporter_finds_dicom_bytes_whatever_the_file_name(tmp_path):
    res = _imported(tmp_path, "dicom_bytes", ocr=False)
    folder = tmp_path / "copy"
    shutil.copytree(res.out_dir, folder)
    sidecar = sorted((folder / "images").rglob("*.json"))[0]
    sidecar.write_bytes(b"\0" * 128 + b"DICM" + b"\0" * 32)
    assert [p.split(":")[0] for p in CL._phi_problems(folder)] == ["dicom_file"]


def _face_folder(tmp_path: Path, items: list[dict], images: dict[str, tuple[np.ndarray, np.ndarray]]) -> Path:
    folder = tmp_path / "ds"
    for rel, (data, aff) in images.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        save_nifti(folder / rel, data, aff)
    (folder / "items.jsonl").write_text("".join(json.dumps(i) + "\n" for i in items), encoding="utf-8")
    return folder


def test_exporter_checks_2d_width_every_frame_and_unlisted_images(tmp_path):
    aff2d = np.eye(4)                       # a 2D export is written in pixel units (2026-11-08, item 1)
    wide = {"item_ref": "w", "excluded": None, "outputs": ["images/p/w.nii.gz"],
            "attributes": {"plane": "oblique_sagittal"}, "face": {"basis": "single_2d_slice", "risk": "no"}}
    # 320 x 240 at 0.7 mm, written on the 0.4 mm model grid: 560 x 420 (decision 2026-11-08, 22:05)
    folder = _face_folder(tmp_path / "a", [wide], {"images/p/w.nii.gz": (np.ones((560, 420, 1), np.int16), aff2d)})
    sidecar = folder / "images" / "p" / "w.json"
    sidecar.write_text(json.dumps({"PixelSpacingDeclared": 0.7, "ImageMatrixDeclared": [320, 240]}), encoding="utf-8")
    assert [p.split(":")[0] for p in CL._face_problems(folder)] == ["face_risk_2d"]     # 224 mm > 200 mm
    wide["attributes"]["plane"] = "coronal"
    (folder / "items.jsonl").write_text(json.dumps(wide) + "\n", encoding="utf-8")
    assert CL._face_problems(folder) == []                                              # within 240 mm
    # another raster than the declared matrix on the model grid: the size is not known, the width unknown
    sidecar.write_text(json.dumps({"PixelSpacingDeclared": 0.7, "ImageMatrixDeclared": [640, 480]}), encoding="utf-8")
    assert [p.split(":")[0] for p in CL._face_problems(folder)] == ["face_risk_2d"]     # unpublished: unknown
    assert CL._face_problems(folder, published=True) == []                              # published: kept unmeasured
    sidecar.write_text(json.dumps({"PixelSpacingDeclared": 0.7, "ImageMatrixDeclared": [320, 240]}), encoding="utf-8")
    save_nifti(folder / "images" / "p" / "orphan.nii.gz", np.zeros((4, 4, 1), np.int16), aff2d)
    assert [p.split(":")[0] for p in CL._face_problems(folder)] == ["file_not_in_items"]
    # 4D: the face left in the second frame only
    aff = np.eye(4)
    aff[:3, 3] = [-80.0, -100.0, -60.0]
    joints = {"R": [-50.0, 10.0, -20.0], "L": [50.0, 10.0, -20.0]}
    ref = F.JointReference({s: np.asarray(c) for s, c in joints.items()})
    vol = np.ones((160, 200, 120, 2), dtype=np.int16)
    first, _ = F.deface(vol[..., 0], aff, ref)
    vol[..., 0] = first
    item = {"item_ref": "h", "excluded": None, "outputs": ["images/p/h.nii.gz"], "attributes": {},
            "face": {"basis": "joint_reference", "risk": "yes", "joint_reference": {"centers_lps_mm": joints}}}
    folder = _face_folder(tmp_path / "b", [item], {"images/p/h.nii.gz": (vol, aff)})
    assert [p.split(":")[0] for p in CL._face_problems(folder)] == ["face_not_removed"]


# ------------------------------------------------------------------ M3: splits, OCR, mm status
def test_split_proportions_and_held_out_scanners_reach_the_card(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    by_patient = {"patient": {"from": "regex", "key": "patient"},
                  "vendor": {"from": "regex", "key": "patient", "map": {"A01": "siemens", "A02": "ge"}}}
    data = _manifest("template_nifti_masks", id="held", status="unverified_layout")
    data["attributes"].update(by_patient)
    data["splits"].update(ratios={"train": 0.7, "val": 0.15, "test": 0.15},
                          external_test_scanners=[{"vendor": "ge"}], external_test_centers=["nowhere"])
    card = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o1", **_prov(tmp_path, src)).card
    assert card["splits"]["patients"]["external_test"] == 1
    assert "split_proportions_outside_tolerance" in card["gate_stage1"]["reasons"]     # 1 hash patient of 1
    assert card["splits"]["external_test_unmatched"] == ["center:nowhere"]
    assert "external_test_entries_matched_no_patient" in card["limitations"]
    # a patient seen on the held-out scanner AND on another one keeps his hash split; his
    # held-out series are dropped (a new series never moves him into the external test)
    mixed = copy.deepcopy(data)
    mixed["id"] = "mixed"
    mixed["attributes"]["vendor"] = {"from": "regex", "key": "side", "map": {"L": "ge", "R": "siemens"}}
    mixed["splits"].pop("external_test_centers")
    card = import_dataset(_write_manifest(tmp_path, mixed), src, tmp_path / "o2", **_prov(tmp_path, src)).card
    assert {"reason": "held_out_scanner_series_of_a_hash_split_patient", "count": 2} in card["exclusions"]
    assert "external_test" not in card["splits"]["patients"]


def test_ocr_text_left_after_the_crop_excludes_the_item(tmp_path, monkeypatch):
    src = tmp_path / "src"
    _smooth_nifti_cohort(src)
    monkeypatch.setattr("tmjmri.deid.audit.ocr_available", lambda: True)
    calls: dict[str, int] = {}

    def fake(path, boxes, salt, seq=("margin", "margin")):
        n = calls.get(str(path), 0)
        calls[str(path)] = n + 1
        return {"status": seq[min(n, len(seq) - 1)] if boxes else "no_box", "digests": ["0" * 16]}

    monkeypatch.setattr(IM, "_ocr_check", fake)
    card = import_dataset(_nifti_manifest(tmp_path, "still_text"), src, tmp_path / "o1", ocr=True,
                          **_prov(tmp_path, src)).card
    assert card["counts"]["items_kept"] == 0
    assert {"reason": "burned_in_text_suspected", "count": 4} in card["exclusions"]
    calls.clear()
    monkeypatch.setattr(IM, "_ocr_check", lambda p, b, s: fake(p, b, s, ("margin", "none")))
    res = import_dataset(_nifti_manifest(tmp_path, "cropped"), src, tmp_path / "o2", ocr=True, **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 4
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert all("margin_text_cropped_to_joint_box" in r["notes"] for r in rows)


def test_3d_pixel_above_0_7_mm_gives_mm_unavailable(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)                                                  # 1 mm pixels
    res = import_dataset(_nifti_manifest(tmp_path, "coarse3d"), src, tmp_path / "out", **_prov(tmp_path, src))
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {r["mm"]["mm_outputs"] for r in rows} == {"mm_unavailable"}
    assert all("inplane_pixel_gt_0_7mm" in r["mm"]["reasons"] for r in rows)
    assert all("scale_not_from_original_mr_dicom" in r["mm"]["reasons"] for r in rows)   # H5, 2026-11-06
    assert res.card["splits"]["mm_metric_items"] == {} and res.card["counts"]["items_mm_unavailable"] == 4


# ------------------------------------------------------------------ M4 and minor items
def test_crop_to_joints_is_for_nifti_sources_only():
    data = _manifest("template_dicom_cohort", id="dicom_crop", face_policy="crop_to_joints")
    assert any("crop_to_joints works on whole-head NIfTI" in e for e in manifest_errors(data))
    assert not manifest_errors(yaml.safe_load(yaml.safe_dump(_manifest("ixi"))))


def test_a_failed_conversion_leaves_no_file_behind(tmp_path, monkeypatch):
    src = tmp_path / "src"
    _nifti_cohort(src)
    real = IM._write_image_item

    def half_written(it, root, dest, manifest):
        paths = real(it, root, dest, manifest)
        if it.attrs.get("side") == "L":
            raise RuntimeError("disk full after the first file")
        return paths

    monkeypatch.setattr(IM, "_write_image_item", half_written)
    res = import_dataset(_nifti_manifest(tmp_path, "half"), src, tmp_path / "out", **_prov(tmp_path, src))
    assert {"reason": "conversion_failed:runtimeerror", "count": 2} in res.card["exclusions"]
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    failed = {r["item_ref"] for r in rows if r["excluded"]}
    assert not [p for p in (res.out_dir / "images").rglob("*") if p.is_file() and p.name.split(".")[0] in failed]


def test_shaefer_point_and_effusion_present_are_recorded():
    from tmjmri.assemble import assemble_joint
    from tmjmri.rules import load_rules

    j = synthetic_ddwr_right()
    j.closed_slices[1] = ClosedSlice("central", "visible", dict(j.closed_slices[1].pb_angles), "anterior",
                                     j.closed_slices[1].series_ref, j.closed_slices[1].slice_index,
                                     shaefer_point_lps_mm=[-48.0, 1.5, -18.0], shaefer_point_note=None)
    j.closed_slices[0].shaefer_point_note = "condylar_radius_unknown"
    out = assemble_joint(j, load_rules())
    per = out["disc_closed"]["per_slice"]
    assert per[1]["shaefer_reference_point_lps_mm"] == [-48.0, 1.5, -18.0]
    assert per[0]["shaefer_reference_note"] == "condylar_radius_unknown"
    flags = build_examples()["tmj_flags"]                               # validated against its schema
    assert [j["effusion_present"]["value"] for j in flags["joints"]] == [False, True]
    assert [j["effusion_frank"]["value"] for j in flags["joints"]] == [False, True]
