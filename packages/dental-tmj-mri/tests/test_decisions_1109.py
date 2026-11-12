"""Decisions of 2026-11-09 (answers to the questions of ADR-0017). SYNTHETIC data only."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian

from synthetic_dicom import SeriesSpec, StudySpec, write_series
from test_datasets import _manifest, _prov, _write_manifest
from test_decisions_1108 import _resave, _tags_case, _turned_180, needs_dcm2niix
from tmjmri import LATERALITY_NOTICE_EN, LATERALITY_NOTICE_UK
from tmjmri import assemble as A
from tmjmri import examples as EX
from tmjmri.datasets.importer import import_dataset
from tmjmri.ingest import classify as C
from tmjmri.ingest import orientation as O
from tmjmri.rules import geometry as G
from tmjmri.rules.engine import load_rules
from tmjmri.schemas import validation_errors

LPS = np.diag([-1.0, -1.0, 1.0, 1.0])


# ------------------------------------------------------------------ item 1: one DICOM slice with its pixels
def _slice_ds(pixels, iop, ipp, spacing) -> Dataset:
    """An in-memory DICOM slice (no identifying attributes) with its pixel data."""
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.Modality = "MR"
    ds.ImageOrientationPatient = [float(v) for v in iop]
    ds.ImagePositionPatient = [float(v) for v in ipp]
    ds.PixelSpacing = [float(spacing), float(spacing)]
    arr = np.asarray(pixels, dtype=np.uint16)
    ds.Rows, ds.Columns = arr.shape
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
    ds.PixelData = arr.tobytes()
    return ds


def _proof_case(seed: int = 3):
    """The geometry of ``_tags_case`` (dcm2niix layout: j runs against the column direction),
    a volume whose every slice differs, and the DICOM slice of index k."""
    tags, aff, shape, header = _tags_case()
    vol = np.random.default_rng(seed).integers(0, 4000, size=shape).astype(np.uint16)
    iop, px = tags["ImageOrientationPatient"], float(np.linalg.norm(aff[:3, 0]))

    def dicom(k: int, volume=None, ipp_shift=0.0) -> Dataset:
        v = vol if volume is None else volume
        ipp = aff[:3, :3] @ np.array([0.0, shape[1] - 1, k]) + aff[:3, 3] + ipp_shift
        return _slice_ds(v[:, ::-1, k].T, iop, ipp, px)            # pixel (r, c) = voxel (c, n_j - 1 - r, k)

    return vol, aff, shape, header, dicom


def _ras(lps_affine):
    return LPS @ np.asarray(lps_affine, dtype=float)


def test_one_slice_with_its_pixels_tells_what_the_tags_cannot():
    vol, aff, shape, header, dicom = _proof_case()
    boxed = _turned_180(header["sform"], about_centre_of=shape)         # the qform turned about the centre
    tags = {**_tags_case()[0], "ImagePositionPatient": list(dicom(0).ImagePositionPatient)}
    assert C.tags_prove(tags, {**header, "qform": boxed}, shape) is None   # the tags fit both
    assert O.pixel_proof(dicom(1), vol, {**header, "qform": boxed}, []) == ("sform", [])
    assert O.pixel_proof(dicom(1), vol, {**header, "sform": boxed}, []) == ("qform", [])   # the qform proven
    match = O.slice_matches(vol, dicom(1).pixel_array)
    assert len(match) == 1 and match[0]["axis"] == 2 and match[0]["index"] == 1 and match[0]["r"] > 0.999999
    # a mirror through the middle of the stack maps the central slice onto itself
    mirrored = {**header, "qform": _ras(O.variant_affine(aff, shape, (2,))), "qfac": -header["qfac"]}
    assert C.orientation_stops(mirrored) == ["qform_sform_mirrored"]
    assert O.pixel_proof(dicom(2), vol, mirrored, []) == ("sform", [])
    proven, why = O.pixel_proof(dicom(3), vol, mirrored, [])                       # 7 slices: index 3
    assert proven is None and why == ["proof_slice_central", "proof_slice_fits_both_transforms"]
    proven, why = O.pixel_proof(dicom(3), vol, {**header, "qform": boxed}, [])      # central: refused anyway
    assert proven is None and why == ["proof_slice_central"]


def test_the_four_conditions_of_the_slice_proof():
    vol, aff, shape, header, dicom = _proof_case()
    boxed = {**header, "qform": _turned_180(header["sform"], about_centre_of=shape)}
    # the PHI audit (its identifying findings, from the caller)
    assert O.pixel_proof(dicom(1), vol, boxed, ["patient_name_looks_real"]) == (None, ["proof_slice_phi"])
    # a resampled volume gives no exact match: the series stays stopped
    blended = ((vol.astype(float) + np.roll(vol, 1, axis=0)) / 2).astype(np.uint16)
    assert O.pixel_proof(dicom(1), blended, boxed, []) == (None, ["proof_slice_no_exact_match"])
    near = vol.astype(float) + np.random.default_rng(9).normal(0, 60.0, vol.shape)  # r about 0.99: not exact
    assert 0.99 < O.slice_matches(near, dicom(1).pixel_array, min_r=0.9)[0]["r"] < O.PROOF_CORRELATION_MIN
    assert O.pixel_proof(dicom(1), near, boxed, []) == (None, ["proof_slice_no_exact_match"])
    # exactly one pair: a slice symmetric under an in-plane flip matches twice
    symmetric = vol.copy()
    symmetric[:, :, 1] = (vol[:, :, 1] // 2 + vol[::-1, :, 1] // 2)
    assert O.pixel_proof(dicom(1, symmetric), symmetric, boxed, []) == (None, ["proof_slice_matches_more_than_once"])
    # the pair must agree with exactly one transform
    assert O.pixel_proof(dicom(1, ipp_shift=1.0), vol, boxed, []) == (None, ["proof_slice_fits_no_transform"])
    # transforms that agree count as one (2026-11-10): the slice proves the file it was taken for
    assert O.pixel_proof(dicom(1), vol, {**header, "qform": header["sform"]}, []) == ("sform", [])
    assert O.pixel_proof(dicom(1), vol[:, ::-1, :].copy(), {**header, "qform": header["sform"]}, []) == \
        (None, ["proof_slice_fits_no_transform"])                     # the voxel order mirrored, the header not
    no_position = dicom(1)
    del no_position.ImagePositionPatient
    assert O.pixel_proof(no_position, vol, boxed, []) == (None, ["proof_slice_without_geometry"])
    assert O.PROOF_CORRELATION_MIN == 0.999
    assert len(O.IN_PLANE) == 8 and len(set(O.IN_PLANE)) == 8


def _distinct_cohort(tmp_path: Path, root: Path, n_slices: int = 7) -> dict[str, list[Path]]:
    """Synthetic DICOM series whose every slice differs, converted by dcm2niix; the DICOM files
    of each series sorted along the slice normal."""
    import pydicom

    files: dict[str, list[Path]] = {}
    for pid in ("A01", "A02"):
        for side, x in (("R", -50.0), ("L", 50.0)):
            spec = SeriesSpec(f"PD_TSE_SAG_{side}_CLOSED", joint_x=x, rows=40, cols=40, n_slices=n_slices,
                              extra={"SpacingBetweenSlices": 3.0, "InPlanePhaseEncodingDirection": "COL"})
            dicom = tmp_path / "dicom" / f"{pid}_{side}"
            write_series(spec, StudySpec([spec], patient_id=pid, patient_name=pid), dicom)
            series = sorted(dicom.rglob("*.dcm"))
            for n, f in enumerate(series):
                ds = pydicom.dcmread(f)
                ds.PixelData = np.random.default_rng(100 * len(files) + n).integers(
                    0, 4000, size=(40, 40), dtype=np.uint16).tobytes()
                ds.save_as(f)
            (root / "images").mkdir(parents=True, exist_ok=True)
            subprocess.run(["dcm2niix", "-z", "y", "-f", f"{pid}_{side}", "-o", str(root / "images"), str(dicom)],
                           check=True, capture_output=True)
            normal = np.cross(*np.reshape(pydicom.dcmread(series[0]).ImageOrientationPatient, (2, 3)))
            files[f"{pid}_{side}"] = sorted(series, key=lambda f: float(np.dot(
                normal, np.asarray(pydicom.dcmread(f).ImagePositionPatient, dtype=float))))
    return files


@needs_dcm2niix
def test_import_lifts_the_stop_only_with_a_slice_that_meets_all_four_conditions(tmp_path):
    import nibabel as nib
    import pydicom

    src = tmp_path / "src"
    files = _distinct_cohort(tmp_path, src)
    images, slices = src / "images", src / "slices"
    slices.mkdir()

    def turn(stem, which):
        img = nib.load(str(images / f"{stem}.nii.gz"))
        s, q = img.header.get_sform(), img.header.get_qform()
        data = np.asanyarray(img.dataobj)
        if which == "sform":
            s = _turned_180(s, about_centre_of=img.shape)
        else:
            q = _turned_180(q, about_centre_of=img.shape)
        _resave(images / f"{stem}.nii.gz", data, s, q)
        return LPS @ np.asarray(img.header.get_qform(), dtype=float)

    def give(stem, index, **change):
        ds = pydicom.dcmread(files[stem][index])
        for k in ("PatientID", "AcquisitionDate", "AcquisitionTime"):  # as the authors would send it
            if k in ds:
                delattr(ds, k)
        for k, v in change.items():
            setattr(ds, k, v)
        ds.save_as(slices / f"{stem}.dcm")

    qform_a01r = turn("A01_R", "sform")       # sform turned about the centre: the slice proves the qform
    give("A01_R", 1)
    turn("A01_L", "qform")                    # the central slice: refused
    give("A01_L", 3)
    turn("A02_R", "sform")                    # the slice carries a name: refused
    give("A02_R", 1, PatientName="DOE^JANE")
    turn("A02_L", "sform")                    # the volume resampled: no exact match
    img = nib.load(str(images / "A02_L.nii.gz"))
    data = np.asanyarray(img.dataobj).astype(float)
    _resave(images / "A02_L.nii.gz", ((data + np.roll(data, 1, axis=0)) / 2).astype(np.int16),
            img.header.get_sform(), img.header.get_qform())
    give("A02_L", 1)
    doc = _manifest("template_nifti_masks", id="proof_slices", status="unverified_layout")
    del doc["source"]["masks"]
    doc["source"]["include"] = ["images/*", "slices/*"]
    doc["source"]["dicom_tags"] = {"path_regex": r"\.nii\.gz$", "replace": ".json"}   # without positions
    doc["source"]["dicom_slice"] = {"path_regex": r"^images/(.*)\.nii\.gz$", "replace": r"slices/\1.dcm"}
    res = import_dataset(_write_manifest(tmp_path, doc), src, tmp_path / "out", **_prov(tmp_path, src))
    rows = {r["item_ref"]: r for r in map(json.loads, (res.out_dir / "items.jsonl").read_text().splitlines())}
    assert len(rows) == 4                                                     # the slices are not items
    assert res.card["counts"]["items_kept"] == 1
    assert res.card["exclusions"] == [{"reason": "qform_sform_rotated", "count": 3}]   # no slice skipped as an item
    for note in ("orientation_proven_by_dicom_slice:1", "qform_used_as_proven:1", "proof_slice_central:1",
                 "proof_slice_phi:1", "proof_slice_no_exact_match:1"):
        assert note in res.card["limitations"]
    kept = [r for r in rows.values() if not r["excluded"]][0]
    assert kept["plane_geometry"]["proven_transform"] == "qform"
    from tmjmri.datasets.imageio import corners, nifti_affine
    assert np.allclose(nifti_affine(res.out_dir / kept["outputs"][0]), qform_a01r, atol=1e-4)
    # its geometry comes from the transform proven, and so does its scanner space: the tags of
    # this delivery carry no positions, the slice confirmed it
    centre = corners(nib.load(str(images / "A01_R.nii.gz")).shape[:3], qform_a01r).mean(axis=0)
    assert np.allclose(kept["plane_geometry"]["center_lps_mm"], centre, atol=0.01)
    assert kept["plane_geometry"]["scanner_space_confirmed"] is True
    assert {r["plane_geometry"]["scanner_space_confirmed"] for r in rows.values() if r["excluded"]} == {False}
    # the slices were audited with the source: the name is a finding, never its value
    assert "source:patient_name_looks_real" in {f["code"] for f in res.card["phi"]["findings"]}
    assert res.card["phi"]["source_leak_findings"] == 1
    assert "source_phi_removed_by_recipient_as_the_dua_allows" in res.card["limitations"]
    assert "DOE" not in (res.out_dir / "items.jsonl").read_text() + json.dumps(res.card)
    # a published dataset: the item whose slice holds PHI is listed for the platform notice
    doc.update(id="proof_slices_open", access="open")
    res = import_dataset(_write_manifest(tmp_path, doc), src, tmp_path / "out_open", **_prov(tmp_path, src))
    notice = (res.private_dir / "platform_notice_items.csv").read_text().splitlines()
    assert len(notice) == 2 and "patient_name_looks_real" in notice[1]


def test_proofs_that_name_different_transforms_prove_nothing():
    from tmjmri.datasets.sources import proven_transform

    assert proven_transform({"dicom_tags": "qform"}) == "qform"
    assert proven_transform({"dicom_tags": "sform", "dicom_slice": "sform"}) == "sform"
    assert proven_transform({"dicom_tags": "sform", "dicom_slice": "qform"}) is None
    assert proven_transform({}) is None


def test_the_slice_is_sought_along_every_axis_of_the_file():
    cube = np.random.default_rng(5).integers(0, 1000, size=(9, 9, 9)).astype(float)
    for axis, o in ((0, (True, False, True)), (1, (False, True, False)), (2, (True, True, True))):
        found = O.slice_matches(cube, O.oriented(np.take(cube, 2, axis=axis), o))
        assert [(m["axis"], m["index"], m["orientation"]) for m in found] == [(axis, 2, o)]


def test_proof_slices_are_for_nifti_sources_only():
    from tmjmri.datasets.manifest import manifest_errors

    data = _manifest("template_image2d_cohort", id="x2d", status="unverified_layout")
    data["source"]["dicom_slice"] = {"path_regex": r"\.png$", "replace": ".dcm"}
    assert any("dicom_slice works for nifti sources only" in e for e in manifest_errors(data))
    data = _manifest("template_nifti_masks", id="xn", status="unverified_layout")
    data["source"]["dicom_slice"] = {"path_regex": "(", "replace": ".dcm"}
    assert any("dicom_slice/path_regex" in e for e in manifest_errors(data))
    data["source"]["dicom_slice"] = {"path_regex": r"\.nii\.gz$", "replace": ".dcm"}
    assert not manifest_errors(data)


# ------------------------------------------------------------------ item 2: the cross-series check
def _phantom(points: np.ndarray) -> np.ndarray:
    """An invented, asymmetric pattern of blobs around a joint at (-50, 0, -20) LPS mm."""
    centre = np.array([-50.0, 0.0, -20.0])
    out = np.zeros(len(points))
    for offset, amplitude in (((5, 2, 3), 100.0), ((-4, 6, -2), 60.0), ((2, -7, 4), 80.0), ((-6, -3, -5), 40.0),
                              ((1, 4, 8), 70.0), ((-3, -6, 6), 50.0)):
        d = points - (centre + np.asarray(offset, dtype=float))
        out += amplitude * np.exp(-(d * d).sum(axis=1) / (2 * 3.0 ** 2))
    return out


def _series(axes, shape, centre=(-50.0, 0.0, -20.0)):
    """A series sampling the phantom: axes are the LPS steps of i, j, k."""
    aff = np.eye(4)
    aff[:3, :3] = np.column_stack([np.asarray(a, dtype=float) for a in axes])
    aff[:3, 3] = np.asarray(centre) - aff[:3, :3] @ ((np.asarray(shape) - 1) / 2.0)
    grid = np.stack(np.meshgrid(*[np.arange(n) for n in shape], indexing="ij"), axis=-1).reshape(-1, 3)
    return _phantom(grid @ aff[:3, :3].T + aff[:3, 3]).reshape(shape), aff


SAGITTAL = ([0.0, -0.5, 0.0], [0.0, 0.0, -0.5], [3.0, 0.0, 0.0])      # i anterior, j down, k to the left
CORONAL = ([0.5, 0.0, 0.0], [0.0, 0.0, -0.5], [0.0, -3.0, 0.0])       # i to the left, j down, k anterior


def test_a_series_is_most_similar_to_the_reference_under_its_own_transform():
    ref, ref_aff = _series(SAGITTAL, (48, 48, 9))
    cor, cor_aff = _series(CORONAL, (48, 48, 9))
    res = O.cross_series_similarity(cor, cor_aff, ref, ref_aff)
    assert res["points"] > 5000 and set(res["variants"]) == set(O.FALSE_VARIANTS) and len(O.FALSE_VARIANTS) == 7
    assert O.pair_status(res["own"], res["variants"], res["points"], True, 0.10, 5000) == "match"
    # the voxel order turned about the vertical axis (left-right and front-back: medial and
    # lateral swapped) with the header unchanged: a false variant fits better
    turned = O.cross_series_similarity(cor[::-1, :, ::-1], cor_aff, ref, ref_aff)
    assert O.pair_status(turned["own"], turned["variants"], turned["points"], True, 0.10, 5000) == "mismatch"
    assert max(turned["variants"], key=turned["variants"].get) == "turn_ik"
    mirrored = O.cross_series_similarity(cor[::-1], cor_aff, ref, ref_aff)
    assert max(mirrored["variants"], key=mirrored["variants"].get) == "mirror_i"
    inverted = O.cross_series_similarity(cor[::-1, ::-1, ::-1], cor_aff, ref, ref_aff)
    assert max(inverted["variants"], key=inverted["variants"].get) == "inversion"
    far = cor_aff.copy()
    far[:3, 3] += 200.0
    assert O.cross_series_similarity(cor, far, ref, ref_aff)["own"] is None   # no overlap: nothing passes
    assert O.pair_status(None, res["variants"], res["points"], True, 0.10, 5000) == "not_performed"
    variant = O.variant_affine(cor_aff, cor.shape, (0, 2))
    assert np.allclose(variant[:3, :3] @ np.array([47.0, 0.0, 8.0]) + variant[:3, 3], cor_aff[:3, 3])  # box kept


ML, CLOSED, OPEN = "se_c0c0c0c0c0c1", "se_0123456789ab", "se_ba9876543210"
ROOF, CENTRE, APEX = [-50.0, 0.0, 6.0], [-50.0, 0.0, 0.0], [-50.0, -10.0, 0.0]


def _joint(ml_landmarks, checks=(), extra=()):
    j = EX.synthetic_ddwr_right()
    j.series_landmarks = [lm for lm in j.series_landmarks if lm.series_ref != ML] + \
        ([A.SeriesLandmarks(ML, *ml_landmarks)] if ml_landmarks else []) + list(extra)
    j.series_pair_checks = [c for c in j.series_pair_checks if c.series_ref != ML] + list(checks)
    return j


def _check(**change):
    base = dict(series_ref=ML, partner_ref=CLOSED, same_frame_of_reference=True, series_mouth="closed",
                partner_mouth="closed", partner_sagittal=True, overlap_voxels=12000, landmark_in_overlap=True,
                similarity_own=1.5, similarity_variants={name: 1.2 for name in O.FALSE_VARIANTS})
    return A.SeriesPairCheck(**{**base, **change})


def test_a_coronal_series_without_the_apex_passes_only_by_the_cross_series_check():
    rules = load_rules()

    def ml(j):
        out = A.assemble_joint(j, rules)
        findings = A.build_findings(EX.synthetic_study(), [out], rules, models={}, now=EX.FIXED_NOW,
                                    record_git_sha=False)
        assert not validation_errors("findings", findings)
        return out["direction"]["ml_component"], out

    partial = (ROOF, CENTRE, None)
    assert G.orientation_conditions(*partial) == {"fossa_roof_above_condyle_centre": True,
                                                   "eminence_apex_anterior_to_roof": None}
    value, out = ml(_joint(partial))                              # no apex, no cross-check: no ML
    assert value == "not_assessable" and "series_not_processed:orientation_not_checked" in out["limitations"]
    value, out = ml(_joint(partial, [_check()]))                  # the second way through the check
    assert value == "none" and not [r for r in out["limitations"] if r.startswith("series_not_processed")]
    assert out["effusion"]["status"] == "assessed"
    unchecked_ref = A.SeriesLandmarks("se_aaaaaaaaaaaa", ROOF, CENTRE, None)
    for check, extra in (
            (_check(similarity_variants={n: 1.2 for n in list(O.FALSE_VARIANTS)[:-1]}), ()),   # a variant missing
            (_check(similarity_own=1.2), ()),                                           # a tie: no margin
            (_check(similarity_variants={**{n: 1.2 for n in O.FALSE_VARIANTS}, "turn_ik": 1.6}), ()),
            (_check(similarity_own=None), ()),
            (_check(same_frame_of_reference=False), ()),
            (_check(partner_ref=OPEN, partner_mouth="open"), ()),
            (_check(partner_sagittal=False), ()),
            (_check(partner_ref=ML), ()),                                                 # not itself
            (_check(partner_ref="se_aaaaaaaaaaaa"), (unchecked_ref,)),                   # partner not checked in full
            (_check(partner_ref="se_ffffffffffff"), ()),                                  # partner without landmarks
    ):
        assert ml(_joint(partial, [check], extra))[0] == "not_assessable", check
    # a violated condition stops the series whatever the cross-check says
    value, out = ml(_joint(([-50.0, 0.0, -6.0], CENTRE, None), [_check()]))
    assert value == "not_assessable" and "series_not_processed:orientation_contradicts_anatomy" in out["limitations"]
    assert out["effusion"]["status"] != "assessed"
    # a reference whose own landmarks are violated is no reference
    flipped_closed = A.SeriesLandmarks(CLOSED, [-50.0, 0.0, -6.0], CENTRE, [-50.0, 10.0, 0.0])
    assert ml(_joint(partial, [_check()], (flipped_closed,)))[0] == "not_assessable"


def test_partial_landmarks_still_catch_a_violation():
    assert G.orientation_check([0.0, 0.0, -5.0], [0.0, 0.0, 0.0], None) == ["fossa_roof_not_above_condyle_centre"]
    assert G.orientation_check(None, [0.0, 0.0, 0.0], [0.0, -8.0, 0.0]) == []           # nothing checkable
    assert G.orientation_check([0.0, 0.0, 6.0], None, [0.0, 2.0, 0.0]) == ["eminence_apex_not_anterior_to_roof"]
    assert G.orientation_conditions(None, None, None) == {"fossa_roof_above_condyle_centre": None,
                                                           "eminence_apex_anterior_to_roof": None}
    rules = load_rules()
    j = EX.synthetic_ddwr_right()
    j.series_landmarks = [lm if lm.series_ref != CLOSED else A.SeriesLandmarks(CLOSED, [-50.0, 0.0, -6.0], CENTRE, None)
                          for lm in j.series_landmarks]
    out = A.assemble_joint(j, rules)
    assert out["disc_closed"]["per_slice"] == []
    assert "series_not_processed:orientation_contradicts_anatomy" in out["limitations"]


# ------------------------------------------------------------------ residual risk of H3: the side's source
def test_every_report_says_the_side_comes_from_the_image_headers():
    docs = EX.build_examples()
    findings = docs["tmj_findings"]
    assert findings["laterality_notice"] == {"uk": "Бік визначено за заголовками зображень.",
                                             "en": "The side is determined from the image headers."}
    assert (LATERALITY_NOTICE_UK, LATERALITY_NOTICE_EN) == tuple(findings["laterality_notice"].values())
    assert findings["schema_version"] == "0.11.0" and not validation_errors("findings", findings)
    for broken in ({**findings, "laterality_notice": {"uk": "Бік визначено.", "en": LATERALITY_NOTICE_EN}},
                   {k: v for k, v in findings.items() if k != "laterality_notice"}):
        assert validation_errors("findings", broken)


@pytest.mark.parametrize("seed", [3, 11])
def test_voxel_of_pixel_inverts_the_orientation(seed):
    vol = np.random.default_rng(seed).integers(0, 1000, size=(5, 6, 4))
    for axis in range(3):
        for o in O.IN_PLANE:
            for index in (0, vol.shape[axis] - 1):
                sl = O.oriented(np.take(vol, index, axis=axis), o)
                match = {"axis": axis, "index": index, "orientation": o}
                for r, c in ((0, 0), (sl.shape[0] - 1, 0), (0, sl.shape[1] - 1), (sl.shape[0] - 1, sl.shape[1] - 1)):
                    i, j, k = O.voxel_of_pixel(match, r, c, vol.shape).astype(int)
                    assert vol[i, j, k] == sl[r, c]
