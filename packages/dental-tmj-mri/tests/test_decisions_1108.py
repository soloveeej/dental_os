"""Decisions of 2026-11-08 (answers to the questions of ADR-0013). SYNTHETIC data only."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
import yaml
from pydicom.uid import generate_uid

from synthetic_dicom import SeriesSpec, StudySpec, standard_bilateral_study, write_series, write_study
from test_datasets import _image2d_cohort, _image2d_manifest, _manifest, _prov, _write_manifest
from test_datasets_provenance import _wide_2d_cohort
from test_decisions_1106 import _edit, _series_dir
from tmjmri import assemble as A
from tmjmri import examples as EX
from tmjmri import validation as V
from tmjmri.datasets.imageio import nifti_header_facts
from tmjmri.datasets.importer import ImportBlocked, import_dataset
from tmjmri.datasets.integrity import DatasetIntegrityError, _bind_safety_metric, verify_dataset, verify_model_card
from tmjmri.ingest import classify as C
from tmjmri.ingest.inventory import build_inventory
from tmjmri.rules import criteria
from tmjmri.rules.engine import load_rules
from tmjmri.schemas import validation_errors

needs_dcm2niix = pytest.mark.skipif(shutil.which("dcm2niix") is None, reason="dcm2niix not installed")


def _rotate(v, axis, deg):
    """Rodrigues: v rotated about a unit axis by deg."""
    v, k = np.asarray(v, float), np.asarray(axis, float) / np.linalg.norm(axis)
    a = math.radians(deg)
    return v * math.cos(a) + np.cross(k, v) * math.sin(a) + k * np.dot(k, v) * (1 - math.cos(a))


def _rotated_iop(iop, deg):
    """IOP turned in its own plane: the slice normal and the slice positions stay."""
    r, c = np.asarray(iop[:3], float), np.asarray(iop[3:], float)
    n = np.cross(r, c)
    return [float(x) for x in list(_rotate(r, n, deg)) + list(_rotate(c, n, deg))]


# ------------------------------------------------------------------ item 3: tolerances, UIDs exactly
def _scale(tmp_path: Path, name: str, change=None, number: int = 9) -> dict:
    """mm_scale of one series of the standard study (9: left open-mouth PD) after a change."""
    spec, _ = standard_bilateral_study("siemens")
    folder = tmp_path / name
    write_study(spec, folder)
    if change is not None:
        _edit(_series_dir(folder, number), change)
    doc, _ = build_inventory(folder, salt="t")
    assert not validation_errors("series_inventory", doc)
    return {s["series_number"]: s for s in doc["studies"][0]["series"]}[number]["mm_scale"]


def _one_file(index, edit):
    return lambda i, ds: edit(ds) if i == index else None


def test_numeric_tags_are_compared_within_tolerances(tmp_path):
    trusted = {"trusted": True, "reasons": []}
    # pixel size within 1 % of the series median (the median of 7 frames stays 0.5)
    assert _scale(tmp_path, "px_ok", _one_file(3, lambda ds: setattr(ds, "PixelSpacing", [0.5, 0.5045]))) == trusted
    assert _scale(tmp_path, "px_bad", _one_file(3, lambda ds: setattr(ds, "PixelSpacing", [0.5, 0.506]))) == {
        "trusted": False, "reasons": ["pixel_spacing_inconsistent"]}
    # orientation within 0.5 deg of the first frame
    turn = lambda deg: _one_file(3, lambda ds: setattr(ds, "ImageOrientationPatient",  # noqa: E731
                                                        _rotated_iop(ds.ImageOrientationPatient, deg)))
    assert _scale(tmp_path, "iop_ok", turn(0.3)) == trusted
    assert _scale(tmp_path, "iop_bad", turn(1.0)) == {"trusted": False, "reasons": ["orientation_inconsistent"]}

    # slice step within 5 % of the median step (3 mm here): one slice moved along the normal
    def shift(frac):
        def edit(ds):
            iop = np.asarray(ds.ImageOrientationPatient, float)
            n = np.cross(iop[:3], iop[3:])
            ds.ImagePositionPatient = [float(x) for x in np.asarray(ds.ImagePositionPatient, float) + n * 3.0 * frac]
        return _one_file(3, edit)

    assert _scale(tmp_path, "step_ok", shift(0.02)) == trusted
    assert _scale(tmp_path, "step_bad", shift(0.10)) == {"trusted": False, "reasons": ["slice_step_inconsistent"]}
    # SpacingBetweenSlices, when present, within 5 % of the median step
    sbs = lambda v: lambda i, ds: setattr(ds, "SpacingBetweenSlices", v)  # noqa: E731
    assert _scale(tmp_path, "sbs_ok", sbs(3.09)) == trusted
    assert _scale(tmp_path, "sbs_bad", sbs(3.3)) == {"trusted": False, "reasons": ["slice_step_tag_mismatch"]}


def test_uids_are_compared_exactly(tmp_path):
    other = _one_file(2, lambda ds: setattr(ds, "FrameOfReferenceUID", generate_uid()))
    assert _scale(tmp_path, "for_other", other) == {"trusted": False, "reasons": ["frame_of_reference_inconsistent"]}
    gone = _one_file(2, lambda ds: delattr(ds, "FrameOfReferenceUID"))
    assert _scale(tmp_path, "for_gone", gone) == {"trusted": False, "reasons": ["frame_of_reference_missing"]}
    sop = _one_file(2, lambda ds: setattr(ds, "SOPClassUID", "1.2.840.10008.5.1.4.1.1.4.1"))   # enhanced MR UID
    assert "sop_class_inconsistent" in _scale(tmp_path, "sop", sop)["reasons"]


def test_the_slice_step_of_a_bilateral_series_is_checked_per_joint(tmp_path):
    spec = SeriesSpec("PD_TSE_SAG_BILAT_CLOSED", joint_x=-50.0, bilateral_second_x=50.0, series_number=2)
    write_study(StudySpec([spec]), tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (series,) = doc["studies"][0]["series"]
    assert len(series.get("subseries") or []) == 2                       # one stack per joint
    assert series["mm_scale"] == {"trusted": True, "reasons": []}          # the gap between them is no step


def test_a_frame_without_position_neither_breaks_the_joint_centres_nor_keeps_the_scale(tmp_path):
    # found on the way: the indices into the slice positions were used as indices into the
    # frames, so a frame without ImagePositionPatient broke the inventory (TypeError) or moved
    # the centre of a joint of a bilateral series to the wrong frames
    import pydicom

    spec = SeriesSpec("PD_TSE_SAG_BILAT_CLOSED", joint_x=-50.0, bilateral_second_x=50.0, series_number=2)
    write_study(StudySpec([spec]), tmp_path / "in")
    files = sorted((tmp_path / "in").rglob("*.dcm"))
    first_right = min(files, key=lambda f: float(pydicom.dcmread(f).ImagePositionPatient[0]))
    ds = pydicom.dcmread(first_right)
    del ds.ImagePositionPatient
    ds.save_as(first_right, enforce_file_format=True)
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (series,) = doc["studies"][0]["series"]
    centres = {s["side"]: s["center_lps_mm"] for s in series["subseries"]}
    assert centres["R"][0] < -45.0 and centres["L"][0] == pytest.approx(50.0, abs=0.01)
    assert series["mm_scale"] == {"trusted": False, "reasons": ["position_missing"]}   # its step is unknown


# ------------------------------------------------------------------ item 1: NIfTI from DICOM gives mm
def _tags_case():
    """A NIfTI geometry as dcm2niix writes it (j axis flipped, pixdim float32), its header and
    its tags (DICOM keywords)."""
    row = np.array([0.34202, -0.939693, 0.0])
    col = np.array([0.0, 0.0, -1.0])
    normal = np.cross(row, col)
    px, step = np.float32(0.4688), np.float32(3.3)
    aff = np.eye(4)
    aff[:3, 0], aff[:3, 1], aff[:3, 2] = row * float(px), -col * float(px), normal * float(step)
    ras = np.diag([-1.0, -1.0, 1.0, 1.0]) @ aff
    qfac = float(np.sign(np.linalg.det(ras[:3, :3])))                    # a consistent header: as dcm2niix writes
    header = {"pixdim": [float(px), float(px), float(step)], "qform": ras.copy(), "sform": ras.copy(),
              "qform_code": 1, "sform_code": 1, "qfac": qfac}
    tags = {"Modality": "MR", "SOPClassUID": "1.2.840.10008.5.1.4.1.1.4", "ImageType": "ORIGINAL\\PRIMARY\\M\\ND",
            "ImageOrientationPatient": [float(v) for v in list(row) + list(col)], "PixelSpacing": [0.4688, 0.4688],
            "Rows": 48, "Columns": 40, "SpacingBetweenSlices": 3.3}
    return tags, aff, (40, 48, 7), header


HEADER_CHECKS = ["pixdim_affine", "qform_sform"]


def test_a_nifti_scale_is_trusted_from_matching_dicom_tags():
    tags, aff, shape, header = _tags_case()
    assert float(np.float32(0.4688)) != 0.4688                           # why exact comparison fails (item 3)
    full = ["provenance", "orientation", "pixel_spacing", "matrix", "slice_step"] + HEADER_CHECKS
    assert C.nifti_scale_from_tags(tags, aff, shape, True, header) == {"trusted": True, "reasons": [], "checks": full}

    def reasons(**change):
        t = {k: v for k, v in {**tags, **change}.items() if v is not None}
        return C.nifti_scale_from_tags(t, aff, shape, True, header)["reasons"]

    assert reasons(ImageType=["DERIVED", "SECONDARY"]) == ["not_original_image"]
    assert reasons(ImageType=None) == ["image_type_missing"]
    assert reasons(Modality="CT") == ["not_mr_image"]
    assert reasons(Modality=None, SOPClassUID=None) == ["modality_missing"]
    assert reasons(Modality=None) == []                                   # the SOP class alone is enough
    iop = tags["ImageOrientationPatient"]
    assert reasons(ImageOrientationPatient=_rotated_iop(iop, 0.3)) == []
    assert reasons(ImageOrientationPatient=_rotated_iop(iop, 1.0)) == ["orientation_mismatch"]
    assert reasons(ImageOrientationPatient=None) == ["orientation_missing"]
    assert reasons(PixelSpacing=[0.4688 * 1.008, 0.4688]) == []           # within 1 %
    assert reasons(PixelSpacing=[0.5, 0.5]) == ["pixel_spacing_mismatch"]
    assert reasons(Rows=40, Columns=48) == ["matrix_mismatch"]
    assert reasons(SpacingBetweenSlices=3.4) == []                         # 3 %
    assert reasons(SpacingBetweenSlices=3.0) == ["slice_step_tag_mismatch"]
    assert C.nifti_scale_from_tags(None, aff, shape, True, header)["reasons"] == ["dicom_tags_missing"]
    assert "nifti_unit_unknown" in C.nifti_scale_from_tags(tags, aff, shape, False, header)["reasons"]
    # the size must be verified directly: PixelSpacing alone or the matrix alone is not enough
    assert reasons(Rows=None, Columns=None) == ["inplane_size_not_verifiable"]
    assert reasons(PixelSpacing=None) == ["inplane_size_not_verifiable"]


def test_a_dcm2niix_json_needs_recon_matrix_pe_along_the_phase_encoding_axis():
    # decision 2026-11-08 evening, item 3: provenance and orientation do not show that the volume
    # was not cropped or resampled after the conversion
    tags, aff, shape, header = _tags_case()
    d2n = {"Modality": "MR", "ImageType": ["ORIGINAL", "PRIMARY", "M", "ND", "MAGNITUDE"],
           "ImageOrientationPatientDICOM": [round(v, 6) for v in tags["ImageOrientationPatient"]],
           "SpacingBetweenSlices": 3.3}
    assert C.nifti_scale_from_tags(d2n, aff, shape, True, header) == {
        "trusted": False, "reasons": ["inplane_size_not_verifiable"],
        "checks": ["provenance", "orientation", "slice_step"] + HEADER_CHECKS}
    pe = {**d2n, "ReconMatrixPE": 48, "PhaseEncodingAxis": "j"}             # the file has 48 along j
    assert C.nifti_scale_from_tags(pe, aff, shape, True, header) == {
        "trusted": True, "reasons": [], "checks": ["provenance", "orientation", "recon_matrix_pe", "slice_step"]
        + HEADER_CHECKS}
    assert C.nifti_scale_from_tags({**pe, "PhaseEncodingAxis": None, "PhaseEncodingDirection": "j-"},
                                   aff, shape, True, header)["trusted"]     # the direction names the axis too
    cropped = C.nifti_scale_from_tags({**pe, "ReconMatrixPE": 52}, aff, shape, True, header)
    assert cropped["reasons"] == ["recon_matrix_pe_mismatch"]
    assert C.nifti_scale_from_tags({**pe, "PhaseEncodingAxis": "i"}, aff, shape, True, header)["reasons"] == [
        "recon_matrix_pe_mismatch"]                                         # 40 along i
    assert C.nifti_scale_from_tags({**pe, "PhaseEncodingAxis": None}, aff, shape, True, header)["reasons"] == [
        "inplane_size_not_verifiable"]                                      # without the axis: nothing to compare
    # documented post-processing keeps the mm, provenance and orientation are still required
    kept = C.nifti_scale_from_tags({**pe, "ReconMatrixPE": 52}, aff, shape, True, header, postprocessing_documented=True)
    assert (kept["trusted"], kept["reasons"], kept["waived"]) == (True, [], ["recon_matrix_pe_mismatch"])
    derived = C.nifti_scale_from_tags({**pe, "ImageType": ["DERIVED"], "ReconMatrixPE": 52}, aff, shape, True, header,
                                      postprocessing_documented=True)
    assert (derived["trusted"], derived["reasons"]) == (False, ["not_original_image"])
    assert set(kept["waived"]) <= set(C.POSTPROCESSING_REASONS)


def test_a_nifti_header_must_agree_with_itself():
    tags, aff, shape, header = _tags_case()

    def header_reasons(**change):
        return C.nifti_scale_from_tags(tags, aff, shape, True, {**header, **change})["reasons"]

    s = header["sform"]
    assert header_reasons(pixdim=[v * 1.005 for v in header["pixdim"]]) == []                 # 0.5 %
    assert header_reasons(pixdim=[v * 1.02 for v in header["pixdim"]]) == ["pixdim_affine_mismatch"]
    turned = s.copy()
    normal = s[:3, 2] / np.linalg.norm(s[:3, 2])
    for deg, expected in ((0.3, []), (1.0, ["qform_sform_mismatch"])):
        turned[:3, :2] = np.stack([_rotate(s[:3, k], normal, deg) for k in range(2)], axis=1)
        assert header_reasons(qform=turned.copy()) == expected
    scaled = s.copy()
    scaled[:3, 0] *= 1.02
    assert header_reasons(qform=scaled) == ["qform_sform_mismatch"]
    for shift, expected in ((0.003, []), (0.01, ["qform_sform_mismatch"])):  # 1 % of a 0.47 mm voxel
        moved = s.copy()
        moved[0, 3] += shift
        assert header_reasons(qform=moved) == expected
    assert header_reasons(qform=None) == ["qform_sform_not_both_set"]
    assert header_reasons(sform=None) == ["qform_sform_not_both_set"]


def _dcm2niix_cohort(tmp_path: Path, root: Path) -> None:
    """Two patients x two joints: synthetic DICOM series converted by dcm2niix (NIfTI + JSON)."""
    for pid in ("A01", "A02"):
        for side, x in (("R", -50.0), ("L", 50.0)):
            spec = SeriesSpec(f"PD_TSE_SAG_{side}_CLOSED", joint_x=x, rows=40, cols=40, n_slices=6,
                              extra={"SpacingBetweenSlices": 3.0, "InPlanePhaseEncodingDirection": "COL"})
            dicom = tmp_path / "dicom" / f"{pid}_{side}"
            write_series(spec, StudySpec([spec], patient_id=pid, patient_name=pid), dicom)
            (root / "images").mkdir(parents=True, exist_ok=True)
            subprocess.run(["dcm2niix", "-z", "y", "-f", f"{pid}_{side}", "-o", str(root / "images"), str(dicom)],
                           check=True, capture_output=True)


@needs_dcm2niix
def test_import_takes_mm_from_a_nifti_whose_dcm2niix_json_matches(tmp_path):
    src = tmp_path / "src"
    _dcm2niix_cohort(tmp_path, src)
    sidecar = lambda stem: src / "images" / f"{stem}.json"  # noqa: E731
    doc = json.loads(sidecar("A01_R").read_text())
    doc["ImageType"] = ["DERIVED", "SECONDARY"]
    sidecar("A01_R").write_text(json.dumps(doc))
    doc = json.loads(sidecar("A01_L").read_text())
    doc["ImageOrientationPatientDICOM"] = _rotated_iop(doc["ImageOrientationPatientDICOM"], 1.0)
    sidecar("A01_L").write_text(json.dumps(doc))
    sidecar("A02_L").unlink()
    data = _manifest("template_nifti_masks", id="from_dicom", status="unverified_layout")
    del data["source"]["masks"]
    data["source"]["dicom_tags"] = {"path_regex": r"\.nii\.gz$", "replace": ".json"}
    data["source"]["include"] = ["images/*"]                              # the JSON files are listed too
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    rows = {r["item_ref"]: r for r in map(json.loads, (res.out_dir / "items.jsonl").read_text().splitlines())}
    assert res.card["counts"]["items"] == 4                               # the JSON files are not items
    mm = sorted((r["mm"]["mm_outputs"], tuple(r["mm"].get("mm_scale_reasons", ())),
                 tuple(r["mm"].get("scale_checks", ()))) for r in rows.values())
    full = ("provenance", "orientation", "recon_matrix_pe", "slice_step", "pixdim_affine", "qform_sform")
    assert mm == [("available", (), full),
                  ("mm_unavailable", ("dicom_tags_missing",), ()),
                  ("mm_unavailable", ("not_original_image",), full),
                  ("mm_unavailable", ("orientation_mismatch",), ("provenance", "orientation"))]
    assert "mm_outputs_need_original_mr_dicom" not in res.card["limitations"]
    assert res.card["acceptance"] == {"eligible": True, "reasons": []}
    # only the technical keys of the JSON are read; nothing of it is written out
    texts = [p.read_text(errors="ignore") for p in res.out_dir.rglob("*") if p.is_file() and p.suffix in (".json", ".jsonl", ".md")]
    assert texts and not any("ConversionSoftware" in t or "PD_TSE_SAG" in t for t in texts)
    # without dicom_tags the same NIfTI give no mm (decision 2026-11-06 unchanged for them)
    del data["source"]["dicom_tags"]
    data["id"], data["source"]["include"] = "from_dicom_no_tags", ["images/*.nii.gz"]
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out2", **_prov(tmp_path, src))
    assert {json.loads(x)["mm"]["reason"] for x in (res.out_dir / "items.jsonl").read_text().splitlines()} == {
        "scale_not_from_original_mr_dicom"}


def _resave(path: Path, data, sform, qform) -> None:
    import nibabel as nib

    img = nib.Nifti1Image(np.asarray(data), sform)
    img.set_qform(qform, code=1)                  # pixdim follows the qform
    img.set_sform(sform, code=1)
    img.header.set_xyzt_units("mm", "sec")
    nib.save(img, str(path))


@needs_dcm2niix
def test_post_processed_nifti_keeps_mm_only_when_the_dataset_documents_it(tmp_path):
    import nibabel as nib

    src = tmp_path / "src"
    _dcm2niix_cohort(tmp_path, src)
    images = src / "images"

    def loaded(stem):
        img = nib.load(str(images / f"{stem}.nii.gz"))
        return np.asanyarray(img.dataobj), img.header.get_sform(), img.header.get_qform()

    data, s, q = loaded("A01_R")                  # cropped along the phase-encoding axis (j)
    _resave(images / "A01_R.nii.gz", data[:, :36, :], s, q)
    data, s, q = loaded("A01_L")                  # the sform moved 1 mm, the qform not
    moved = s.copy()
    moved[0, 3] += 1.0
    _resave(images / "A01_L.nii.gz", data, moved, q)
    data, s, q = loaded("A02_R")                  # the sform rescaled by 5 %, pixdim not
    scaled = s.copy()
    scaled[:3, :3] *= 1.05
    _resave(images / "A02_R.nii.gz", data, scaled, q)
    manifest_doc = _manifest("template_nifti_masks", id="processed", status="unverified_layout")
    del manifest_doc["source"]["masks"]
    manifest_doc["source"]["dicom_tags"] = {"path_regex": r"\.nii\.gz$", "replace": ".json"}
    res = import_dataset(_write_manifest(tmp_path, manifest_doc), src, tmp_path / "out", **_prov(tmp_path, src))
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    found = sorted((r["mm"]["mm_outputs"], tuple(r["mm"].get("mm_scale_reasons", ()))) for r in rows)
    assert found == [("available", ()),
                     ("mm_unavailable", ("pixdim_affine_mismatch", "qform_sform_mismatch")),
                     ("mm_unavailable", ("qform_sform_mismatch",)),
                     ("mm_unavailable", ("recon_matrix_pe_mismatch",))]
    assert "mm_scale_relies_on_documented_postprocessing" not in res.card["limitations"]
    # the dataset's documentation describes the post-processing: the mm are kept, the signs recorded
    manifest_doc["id"] = "processed_documented"
    manifest_doc["source"]["dicom_tags"]["postprocessing"] = {
        "documented_in": "synthetic data descriptor, section 2", "description": "cropped and resampled after dcm2niix"}
    res = import_dataset(_write_manifest(tmp_path, manifest_doc), src, tmp_path / "out2", **_prov(tmp_path, src))
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {r["mm"]["mm_outputs"] for r in rows} == {"available"}
    assert sorted(tuple(r["mm"].get("scale_waived_by_documentation", ())) for r in rows) == [
        (), ("pixdim_affine_mismatch", "qform_sform_mismatch"), ("qform_sform_mismatch",), ("recon_matrix_pe_mismatch",)]
    assert "mm_scale_relies_on_documented_postprocessing" in res.card["limitations"]


def test_dicom_tags_are_for_nifti_sources_only(tmp_path):
    from tmjmri.datasets.manifest import manifest_errors

    data = _manifest("template_image2d_cohort", id="x2d", status="unverified_layout")
    data["source"]["dicom_tags"] = {"path_regex": r"\.png$", "replace": ".json"}
    assert any("nifti sources only" in e for e in manifest_errors(data))
    data = _manifest("template_nifti_masks", id="xn", status="unverified_layout")
    data["source"]["dicom_tags"] = {"path_regex": "(", "replace": ".json"}
    assert any("dicom_tags/path_regex" in e for e in manifest_errors(data))


# ------------------------------------------------------------------ item 1: the declared 2D size and its matrix
def test_the_declared_2d_size_counts_only_on_a_raster_of_the_declared_matrix(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)                                                   # 64 x 48 PNGs
    data = yaml.safe_load(_image2d_manifest(tmp_path, "unpub", access="dua").read_text())
    data["orientation_2d"].update(pixel_spacing_mm=0.5, image_matrix=[64, 48])
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o1", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {(r["face"]["basis"], r["face"]["fov_mm_2d"]) for r in rows} == {("single_2d_slice", 32.0)}   # 64 x 0.5 mm
    # the file stays in pixel units: no mm, whatever the source declared
    assert {(r["mm"]["pixel_spacing_mm"], tuple(r["mm"]["reasons"])) for r in rows} == {
        (None, ("scale_not_from_original_mr_dicom",))}
    assert not any(nifti_header_facts(p)["spacing_known"] for p in res.out_dir.rglob("*.nii.gz"))
    sidecars = [json.loads(p.read_text()) for p in (res.out_dir / "images").rglob("*.json")]
    assert all((s["PixelSpacingDeclared"], s["ImageMatrixDeclared"], s["AspectAssumedSquare"], s["ModelGridMm"])
               == (0.5, [64, 48], True, 0.4) for s in sidecars)
    # another raster than the declared matrix (here a crop or a rescale: cannot be told apart)
    data["id"], data["orientation_2d"]["image_matrix"] = "unpub_other", [128, 96]
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o2", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 0
    assert {"reason": "raster_not_matching_declared_matrix", "count": 12} in res.card["exclusions"]


def test_a_downscaled_export_cannot_pass_a_whole_head_field_as_a_joint(tmp_path):
    # the clinician's example: 480 x 480 at 0.5 mm is a 240 mm field; exported at 240 x 240 it
    # would measure 120 mm with the declared size
    src = tmp_path / "src"
    _wide_2d_cohort(src, (240, 240))
    data = yaml.safe_load(_image2d_manifest(tmp_path, "head", access="dua").read_text())
    data["orientation_2d"].update(pixel_spacing_mm=0.5, image_matrix=[480, 480])
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o1", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 0
    assert {e["reason"] for e in res.card["exclusions"]} == {"raster_not_matching_declared_matrix"}
    # published: kept, unmeasured (decision 2026-11-05, item 3), its size never used
    data["id"], data["access"] = "head_pub", "open"
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o2", **_prov(tmp_path, src))
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {(r["face"]["basis"], r["face"]["fov_mm_2d"]) for r in rows} == {("single_2d_slice_fov_unknown", None)}


def test_an_image_matrix_needs_its_pixel_size(tmp_path):
    from tmjmri.datasets.manifest import manifest_errors

    data = _manifest("template_image2d_cohort", id="m", status="unverified_layout")
    data["orientation_2d"]["image_matrix"] = [512, 512]
    assert any("set pixel_spacing_mm too" in e for e in manifest_errors(data))
    data["orientation_2d"]["image_matrix"] = [512]
    assert manifest_errors(data)


def test_an_unpublished_2d_dataset_needs_both_size_and_matrix(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)
    data = yaml.safe_load(_image2d_manifest(tmp_path, "only_px", access="dua").read_text())
    data["orientation_2d"]["pixel_spacing_mm"] = 0.5
    with pytest.raises(ImportBlocked, match="image matrix"):
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o", **_prov(tmp_path, src))
    assert not (tmp_path / "o").exists()


# ------------------------------------------------------------------ evening, item 2: a size per axis
def _aniso_manifest(tmp_path: Path, dataset_id: str, spacing, matrix, access: str = "dua") -> dict:
    data = yaml.safe_load(_image2d_manifest(tmp_path, dataset_id, access=access).read_text())
    data["orientation_2d"].update(pixel_spacing_mm=spacing, image_matrix=matrix)
    data["attributes"]["plane"] = {"from": "constant", "value": "oblique_sagittal"}
    return data


def test_resampling_to_square_pixels_keeps_label_values_and_grey_ramps():
    from tmjmri.datasets import sources as SRC

    assert SRC.square_raster(64, 48, (0.4, 0.5)) == (64, 60)               # rows further apart: more rows
    assert SRC.square_raster(64, 48, (0.5, 0.4)) == (80, 48)
    assert SRC.square_raster(64, 48, (0.5, 0.503)) == (64, 48)              # within 1 %: one size
    ramp = np.tile((np.arange(48, dtype=np.uint16) * 10)[:, None], (1, 64))
    up = SRC.resample_raster(ramp, 64, 60, order=1)
    assert up.shape == (60, 64) and up.dtype == np.uint16
    assert (int(up[0, 0]), int(up[-1, 0])) == (0, 470) and np.all(np.diff(up[:, 0].astype(int)) >= 0)
    mask = np.zeros((48, 64), np.uint8)
    mask[10:20, 5:15], mask[30:40, 40:50] = 1, 3
    m = SRC.resample_raster(mask, 64, 60, order=0)
    assert m.shape == (60, 64) and set(np.unique(m).tolist()) == {0, 1, 3}  # nearest: no label value mixed
    assert 120 <= int((m == 1).sum()) <= 130                                # 100 pixels x 1.25
    assert np.array_equal(SRC.resample_raster(mask, 64, 48, order=0), mask)


def test_a_size_per_axis_on_the_matrix_goes_to_the_grid_and_off_it_to_square_pixels(tmp_path):
    import nibabel as nib

    from tmjmri.datasets import cloud as CL

    src = tmp_path / "src"
    _image2d_cohort(src)                                                   # 64 x 48 PNGs
    data = _aniso_manifest(tmp_path, "aniso", {"horizontal": 0.4, "vertical": 0.5}, [64, 48])
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o1", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {(r["face"]["basis"], r["face"]["fov_mm_2d"]) for r in rows} == {("single_2d_slice", 25.6)}
    assert all(r["plane_geometry"]["aspect_assumed_square"] is True for r in rows)   # the flag stays
    assert {nib.load(str(p)).shape for p in (res.out_dir / "images").rglob("*.nii.gz")} == {(64, 60, 1)}  # 0.4 mm grid
    sidecars = [json.loads(p.read_text()) for p in (res.out_dir / "images").rglob("*.json")]
    assert all((s["ModelGridMm"], s["PixelSpacingDeclared"], s["AspectAssumedSquare"], "ResampledToSquarePixels" in s)
               == (0.4, {"horizontal": 0.4, "vertical": 0.5}, True, False) for s in sidecars)
    assert res.card["acceptance"]["eligible"] is False
    assert CL._face_problems(res.out_dir) == []                            # the exporter finds the same raster
    # published, on a raster proportional to the declared matrix: the size is not known, the
    # aspect is — square pixels by the declared ratio (decision 2026-11-08, 22:05, item 2)
    data = _aniso_manifest(tmp_path, "aniso_pub", {"horizontal": 0.4, "vertical": 0.5}, [128, 96], access="open")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o2", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {(r["face"]["basis"], r["plane_geometry"]["angles_assessable"]) for r in rows} == {
        ("single_2d_slice_fov_unknown", True)}
    assert {nib.load(str(p)).shape for p in (res.out_dir / "images").rglob("*.nii.gz")} == {(64, 60, 1)}
    sidecars = [json.loads(p.read_text()) for p in (res.out_dir / "images").rglob("*.json")]
    assert all(s["ResampledToSquarePixels"] is True and "ModelGridMm" not in s for s in sidecars)


def test_both_declared_sizes_enter_the_gates(tmp_path):
    src = tmp_path / "src"
    _wide_2d_cohort(src, (240, 300))                     # at 0.5 x 0.7 mm: 120 mm wide, 210 mm high
    data = _aniso_manifest(tmp_path, "tall", {"horizontal": 0.5, "vertical": 0.7}, [240, 300])
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o1", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 0
    assert {e["reason"] for e in res.card["exclusions"]} == {"face_not_placeable:large_fov_2d"}
    data = _aniso_manifest(tmp_path, "coarse", {"horizontal": 0.5, "vertical": 0.75}, [240, 300])
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o2", **_prov(tmp_path, src))
    assert {e["reason"] for e in res.card["exclusions"]} == {"inplane_pixel_gt_0_7mm"}    # the coarser size counts


def test_the_mask_of_a_resampled_2d_export_follows_it(tmp_path):
    import nibabel as nib
    from PIL import Image

    src = tmp_path / "src"
    _image2d_cohort(src)
    for png in sorted(src.glob("p*/*.png")):
        m = np.zeros((48, 64), np.uint8)
        m[10:20, 5:15] = 3                          # a linear mix of 0 and 3 would make unknown values
        target = src / "masks" / png.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(m, mode="L").save(target)
    data = _aniso_manifest(tmp_path, "aniso_masks", {"horizontal": 0.4, "vertical": 0.5}, [64, 48])
    data["source"]["masks"] = {"path_regex": r"^(p\d{3}/[LR]_(?:closed|open))\.png$", "replace": r"masks/\1.png",
                               "values": {"0": "background", "3": "disc"}}
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12
    masks = sorted((res.out_dir / "masks").rglob("*.nii.gz"))
    assert len(masks) == 12 and {nib.load(str(p)).shape for p in masks} == {(64, 60, 1)}
    assert all(120 <= int((np.asanyarray(nib.load(str(p)).dataobj) > 0).sum()) <= 130 for p in masks)


def test_a_size_per_axis_needs_the_image_matrix(tmp_path):
    from tmjmri.datasets.manifest import manifest_errors

    data = _manifest("template_image2d_cohort", id="m2", status="unverified_layout")
    data["orientation_2d"]["pixel_spacing_mm"] = {"horizontal": 0.4, "vertical": 0.5}
    assert any("per axis needs image_matrix" in e for e in manifest_errors(data))
    data["orientation_2d"]["image_matrix"] = [64, 48]
    assert not manifest_errors(data)
    data["orientation_2d"]["pixel_spacing_mm"] = {"horizontal": 0.4}
    assert manifest_errors(data)


# ------------------------------------------------------------------ 22:05, item 1: the model grid
def test_a_known_2d_size_puts_the_image_on_the_model_grid(tmp_path):
    import nibabel as nib

    from tmjmri.datasets import sources as SRC

    assert SRC.MODEL_GRID_2D_MM == 0.4
    assert SRC.grid_raster(64, 48, (0.5, 0.5)) == (80, 60)
    assert SRC.grid_raster(64, 48, (0.4, 0.4)) == (64, 48)
    assert SRC.grid_raster(64, 48, (0.402, 0.402)) == (64, 48)              # within 1 %: already on the grid
    assert SRC.grid_raster(64, 48, (0.3, 0.3)) == (48, 36)                  # the grid of the model, finer or not
    assert SRC.grid_raster(512, 512, (0.403, 0.403)) == (512, 512)          # 0.75 % off: not resampled
    assert SRC.proportional(64, 48, [129, 96]) and not SRC.proportional(64, 48, [128, 128])
    src = tmp_path / "src"
    _image2d_cohort(src)
    data = yaml.safe_load(_image2d_manifest(tmp_path, "grid", access="dua").read_text())
    data["orientation_2d"].update(pixel_spacing_mm=0.5, image_matrix=[64, 48])
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    assert {nib.load(str(p)).shape for p in (res.out_dir / "images").rglob("*.nii.gz")} == {(80, 60, 1)}
    # the intensities interpolated linearly (decision 2026-11-08, 22:05, item 1): every written
    # image is one source image resampled linearly (the records hold no source path)
    from PIL import Image

    expected = [SRC.resample_raster(np.asarray(Image.open(p)), 80, 60, order=1) for p in sorted(src.glob("p*/*.png"))]
    for p in (res.out_dir / "images").rglob("*.nii.gz"):
        written = np.asanyarray(nib.load(str(p)).dataobj)[..., 0].T
        assert any(np.array_equal(written, e) for e in expected)
    # still pixel units: the grid normalises the input, it is not a millimetre output
    assert not any(nifti_header_facts(p)["spacing_known"] for p in res.out_dir.rglob("*.nii.gz"))
    assert {json.loads(x)["mm"]["mm_outputs"] for x in (res.out_dir / "items.jsonl").read_text().splitlines()} == {
        "mm_unavailable"}


# ------------------------------------------------------------------ 22:05, item 2: published, off the matrix
def test_a_published_raster_off_the_matrix_takes_the_path_without_a_size(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)                                                   # 64 x 48
    # proportional to 128 x 96: kept, unmeasured, no 0.7 mm rule (0.8 declared), angles as usual
    data = _aniso_manifest(tmp_path, "pub_prop", 0.8, [128, 96], access="open")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o1", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {(r["face"]["basis"], r["mm"]["mm_outputs"], r["plane_geometry"]["angles_assessable"]) for r in rows} == {
        ("single_2d_slice_fov_unknown", "mm_unavailable", True)}
    assert "angles_not_assessable_raster_not_proportional_to_declared_matrix" not in res.card["limitations"]
    # not proportional to 128 x 128: cropping cannot be told from non-uniform scaling, no angle
    data = _aniso_manifest(tmp_path, "pub_crop", 0.5, [128, 128], access="open")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o2", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {r["plane_geometry"]["angles_assessable"] for r in rows} == {False}
    sidecars = [json.loads(p.read_text()) for p in (res.out_dir / "images").rglob("*.json")]
    assert {s["AnglesAssessable"] for s in sidecars} == {False}
    assert "angles_not_assessable_raster_not_proportional_to_declared_matrix" in res.card["limitations"]
    # unpublished: such an image is still excluded (its width cannot be checked)
    data = _aniso_manifest(tmp_path, "unpub_crop", 0.5, [128, 128])
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o3", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 0


def test_no_angle_is_computed_where_the_aspect_is_unknown():
    rules = load_rules()
    j = EX.synthetic_ddwr_right()
    for s in j.closed_slices:
        s.angles_assessable = False
    out = A.assemble_joint(j, rules)
    per_slice = out["disc_closed"]["per_slice"]
    assert per_slice and all(s["angles_assessable"] is False and s["pb_angle_by_method"] == {}
                             and s["pb_criterion"] == "not_identified" for s in per_slice)
    assert "angles_not_assessable_aspect_unknown" in out["disc_closed"]["reasons"]
    assert out["disc_closed"]["pb_angle_by_method"] == {}
    assert all(s["angles_assessable"] is True for s in A.assemble_joint(EX.synthetic_ddwr_right(), rules)[
        "disc_closed"]["per_slice"])


# ------------------------------------------------------------------ 22:05, item 3: the whole transform
def test_a_mirrored_header_is_never_waived_and_codes_other_than_1_are_signs():
    tags, aff, shape, header = _tags_case()
    pe = {k: v for k, v in tags.items()}
    mirrored = {**header, "qfac": -header["qfac"]}
    assert C.transforms_mirrored(mirrored) and not C.transforms_mirrored(header)
    kept = C.nifti_scale_from_tags(pe, aff, shape, True, mirrored, postprocessing_documented=True)
    assert (kept["trusted"], kept["reasons"]) == (False, ["qform_sform_mirrored"])          # not waived
    s_flipped = header["sform"].copy()
    s_flipped[:3, 2] *= -1                                                 # the slice axis inverted in the sform
    assert C.transforms_mirrored({**header, "sform": s_flipped})
    coded = C.nifti_scale_from_tags(pe, aff, shape, True, {**header, "sform_code": 2})
    assert coded["reasons"] == ["xform_code_not_1"]
    waived = C.nifti_scale_from_tags(pe, aff, shape, True, {**header, "sform_code": 2}, postprocessing_documented=True)
    assert (waived["trusted"], waived["waived"]) == (True, ["xform_code_not_1"])


def test_a_nifti_series_with_mirrored_transforms_is_not_processed(tmp_path):
    import nibabel as nib

    from test_datasets import _slab
    from tmjmri.datasets.imageio import save_nifti

    src = tmp_path / "src"
    for pid in ("A01", "A02"):
        for side, x in (("R", -50.0), ("L", 50.0)):
            shape, aff = _slab([x, 10.0, -20.0], [1.0 if side == "L" else -1.0, 0.2, 0.0], fov=40.0, n=6, px=0.5)
            ii, jj, kk = np.meshgrid(*(np.arange(n) for n in shape), indexing="ij")
            save_nifti(src / "images" / f"{pid}_{side}.nii.gz", (100 + ii + jj + kk).astype(np.int16), aff)
    path = src / "images" / "A01_R.nii.gz"
    img = nib.load(str(path))
    s = img.header.get_sform()
    s[:3, 2] *= -1                                                         # the sform mirrors the slice axis
    img.set_sform(s, code=1)
    nib.save(img, str(path))
    data = _manifest("template_nifti_masks", id="mirrored", status="unverified_layout")
    del data["source"]["masks"]                                            # no dicom_tags: the rule holds for every NIfTI
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    assert {"reason": "qform_sform_mirrored", "count": 1} in res.card["exclusions"]
    assert res.card["counts"]["items_kept"] == 3


# ------------------------------------------------------------------ item 2: angles with square pixels assumed
def test_square_pixels_assumed_widen_every_angle_band_to_7_degrees():
    rules = load_rules()
    assert rules.param("angle_uncertainty_deg_aspect_assumed") == 7.0
    assert "angle_uncertainty_deg_aspect_assumed" in rules.provisional_params()
    primary, secondary = rules.param("primary_reference_method"), rules.param("secondary_reference_method")

    def pb(theta, sec=None, offset=None, aspect=False):
        return criteria.pb_assess({primary: theta, secondary: sec}, rules, offset, aspect)

    for theta in (21.0, 9.5):                                             # 6 and 5.5 deg from the 15 deg limit
        assert not pb(theta).borderline and pb(theta, aspect=True).borderline
    assert "aspect_assumed_square" in pb(21.0, aspect=True).reasons and "aspect_assumed_square" not in pb(21.0).reasons
    assert "pb_tangent_line_disagrees" in pb(30.0, offset=6.0).reasons   # tangent control: 5 deg ...
    assert "pb_tangent_line_disagrees" not in pb(30.0, offset=6.0, aspect=True).reasons   # ... or 7 deg
    assert "drace_borderline" in pb(-16.5, aspect=True).reasons and "drace_borderline" not in pb(-16.5).reasons
    assert pb(None, aspect=True).reasons == ("primary_method_not_computable", "aspect_assumed_square")


def test_the_flag_reaches_the_findings_per_slice():
    rules = load_rules()
    j = EX.synthetic_ddwr_right()
    for s in j.closed_slices:
        s.aspect_assumed_square = True
    out = A.assemble_joint(j, rules)
    per_slice = out["disc_closed"]["per_slice"]
    assert per_slice and all(s["aspect_assumed_square"] is True for s in per_slice)
    assert "aspect_assumed_square" in out["disc_closed"]["reasons"]
    plain = A.assemble_joint(EX.synthetic_ddwr_right(), rules)
    assert all(s["aspect_assumed_square"] is False for s in plain["disc_closed"]["per_slice"])
    assert not validation_errors("findings", EX.build_examples()["tmj_findings"])


def test_2d_exports_enter_no_acceptance_criterion(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)
    data = yaml.safe_load(_image2d_manifest(tmp_path, "pub2d").read_text())
    data["labels"]["reference_standard"] = "consensus"
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["acceptance"] == {"eligible": False, "reasons": ["aspect_assumed_square"]}
    assert "aspect_assumed_square_not_in_acceptance" in res.card["limitations"]
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert all(r["plane_geometry"]["aspect_assumed_square"] is True for r in rows)
    v = verify_dataset(res.out_dir)
    entry = {"dataset_id": v["dataset_id"], "dataset_sha256": v["dataset_sha256"],
             "manifest_sha256": v["manifest_sha256"], "splits": ["external_test"]}
    card = {"schema_version": "0.3.0", "model": {"name": "disc_position", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": [entry],
            "intended_use": "research_use_only", "outputs": ["disc_position"],
            "safety": {V.METRIC_KEY: V.ddwor_safety([(f"p{i}", "ddwor", "ddwor") for i in range(59)],
                                                     datasets=[v["dataset_sha256"]])}}
    with pytest.raises(DatasetIntegrityError, match="may not enter an acceptance criterion"):
        verify_model_card(card, [res.out_dir])


def test_a_card_without_the_acceptance_block_counts_as_not_eligible(tmp_path):
    folder = tmp_path / "old"
    folder.mkdir()
    (folder / "data_card.json").write_text(json.dumps({"dataset": {"id": "old"}, "labels": {
        "reference_standard": "consensus"}}), encoding="utf-8")
    card = {"outputs": ["disc_position"], "datasets": [{"dataset_sha256": "a" * 64, "splits": ["external_test"]}],
            "safety": {V.METRIC_KEY: {"datasets": ["a" * 64], "n_patients": 0}}}
    with pytest.raises(DatasetIntegrityError, match="not declared"):
        _bind_safety_metric(card, {"a" * 64: folder})
