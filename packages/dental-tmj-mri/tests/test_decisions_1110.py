"""Decisions of 2026-11-10 (answers to the questions of ADR-0018). SYNTHETIC data only."""

from __future__ import annotations

import json

import numpy as np
import pytest

from test_datasets import _manifest, _prov, _write_manifest
from test_decisions_1108 import needs_dcm2niix
from test_decisions_1109 import CORONAL, SAGITTAL, _distinct_cohort, _series
from tmjmri import assemble as A
from tmjmri import examples as EX
from tmjmri import validation as V
from tmjmri.datasets.importer import import_dataset
from tmjmri.ingest import orientation as O
from tmjmri.rules.engine import load_rules
from tmjmri.schemas import validation_errors

ALL = {name: 1.20 for name in O.FALSE_VARIANTS}
CLOSED, OPEN, ML = "se_0123456789ab", "se_ba9876543210", "se_c0c0c0c0c0c1"


# ------------------------------------------------------------------ item 2: the margin and the overlap
def test_the_margin_is_the_lead_as_a_share_of_the_gain_over_independence():
    assert O.pair_margin(1.5, {"a": 1.4, "b": 1.2}) == pytest.approx(0.2)        # (1.5 - 1.4) / (1.5 - 1)
    assert O.pair_margin(1.0, ALL) is None and O.pair_margin(0.9, ALL) is None   # no gain over independence
    assert O.pair_margin(None, ALL) is None and O.pair_margin(1.5, {"a": float("nan")}) is None
    rules = load_rules()
    assert rules.param("cross_series_margin_min") == 0.10
    assert rules.param("cross_series_overlap_min_voxels") == 5000
    assert {"cross_series_margin_min", "cross_series_overlap_min_voxels"} <= set(rules.provisional_params())
    assert len(O.FALSE_VARIANTS) + 1 == 8                                       # eight candidates

    def status(own=1.5, variants=None, overlap=5000, landmark=True):
        return O.pair_status(own, ALL if variants is None else variants, overlap, landmark, 0.10, 5000)

    assert status() == "match"
    assert status(overlap=4999) == "not_performed"                  # fewer voxels: the comparison is not made
    assert status(landmark=False) == "not_performed"                # the overlap must hold the landmark
    assert status(variants={**ALL, "mirror_i": 1.45}) == "match"    # lead 0.05 of a gain 0.5: exactly 0.10
    assert status(variants={**ALL, "mirror_i": 1.4501}) == "mismatch"
    assert status(own=1.0) == "mismatch"                            # a sufficient overlap that shares nothing
    assert status(variants={k: v for k, v in ALL.items() if k != "inversion"}) == "not_performed"
    assert status(own=None) == "not_performed"


def _pair(series, partner, own=1.5, variants=None, overlap=12000, landmark=True, same_for=True):
    return {"series_ref": series, "partner_ref": partner, "same_frame_of_reference": same_for,
            "overlap_voxels": overlap, "landmark_in_overlap": landmark, "own": own,
            "variants": ALL if variants is None else variants}


def test_one_pair_that_does_not_match_stops_the_whole_group_without_a_vote():
    pairs = [_pair("A", "B"), _pair("B", "A"), _pair("A", "C"), _pair("C", "A"),
             _pair("B", "C", own=1.21), _pair("C", "B"),                    # B-C: a lead of 0.02 of 0.21
             _pair("D", "E"), _pair("E", "D"),                              # another frame of reference
             _pair("G", "H", overlap=4000), _pair("H", "G", landmark=False),   # never performed
             _pair("A", "D", own=1.0, same_for=False)]                       # not a pair of the check
    status = O.group_status(pairs, 0.10, 5000)
    assert {k: status[k] for k in "ABC"} == {"A": "mismatch", "B": "mismatch", "C": "mismatch"}   # A matched both
    assert status["D"] == status["E"] == "partnered"
    assert status["G"] == status["H"] == "without_partner"
    lonely = O.group_status([_pair("F", "F")], 0.10, 5000)
    assert lonely == {"F": "without_partner"}


def test_series_in_different_mouth_states_are_compared_on_the_temporal_bone_above_the_condyle():
    centre = np.array([-50.0, 0.0, -20.0])

    def phantom(condyle_shift):
        """Temporal bone blobs above the condyle, fixed; the condyle blob moves at opening."""
        def f(points):
            out = np.zeros(len(points))
            for offset, amplitude in (((3, 2, 7), 90.0), ((-4, -5, 9), 70.0), ((5, -8, 6), 60.0), ((-2, 6, 11), 50.0)):
                d = points - (centre + np.asarray(offset, dtype=float))
                out += amplitude * np.exp(-(d * d).sum(axis=1) / (2 * 2.5 ** 2))
            d = points - (centre + np.asarray(condyle_shift, dtype=float))
            return out + 120.0 * np.exp(-(d * d).sum(axis=1) / (2 * 4.0 ** 2))
        return f

    def sample(f, axes, shape):
        aff = np.eye(4)
        aff[:3, :3] = np.column_stack([np.asarray(a, dtype=float) for a in axes])
        aff[:3, 3] = centre + np.array([0.0, 0.0, 4.0]) - aff[:3, :3] @ ((np.asarray(shape) - 1) / 2.0)
        grid = np.stack(np.meshgrid(*[np.arange(n) for n in shape], indexing="ij"), axis=-1).reshape(-1, 3)
        return f(grid @ aff[:3, :3].T + aff[:3, 3]).reshape(shape), aff

    closed, c_aff = sample(phantom((0, 0, 0)), SAGITTAL, (56, 56, 9))
    opened, o_aff = sample(phantom((0, -12, -5)), SAGITTAL, (56, 56, 9))
    region = O.above_condyle(np.ones(closed.shape, dtype=bool), c_aff, centre)
    assert 0 < region.sum() < closed.size                                         # only above the condyle
    roof = centre + np.array([0.0, 0.0, 6.0])
    assert O.point_in_box(roof, c_aff, closed.shape) and O.point_in_box(roof, o_aff, opened.shape)
    assert not O.point_in_box(roof + np.array([0.0, 0.0, 40.0]), c_aff, closed.shape)
    res = O.cross_series_similarity(opened, o_aff, closed, c_aff, region=region)
    assert res["points"] == int(region.sum()) >= 5000
    assert O.pair_status(res["own"], res["variants"], res["points"], True, 0.10, 5000) == "match"
    flipped = O.cross_series_similarity(opened[:, ::-1, :], o_aff, closed, c_aff, region=region)
    assert O.pair_status(flipped["own"], flipped["variants"], flipped["points"], True, 0.10, 5000) == "mismatch"


def test_the_calibration_separates_correct_from_false_candidates():
    cal = O.calibrate_margin([{"own": 1.5, "variants": ALL}, {"own": 1.4, "variants": {**ALL, "mirror_i": 1.35}}],
                             current=0.10)
    assert cal["correct_margins"] == pytest.approx([0.125, 0.6])
    assert max(cal["false_margins"]) < 0 and len(cal["false_margins"]) == 14
    assert cal["separates"] and cal["separating_above"] == 0.0 and cal["separating_up_to"] == pytest.approx(0.125)
    assert cal["proposed"] == pytest.approx(0.0625) and cal["current_separates"] is True
    assert O.calibrate_margin([{"own": 1.4, "variants": {**ALL, "mirror_i": 1.35}}], current=0.2)["current_separates"] \
        is False                                                        # 0.2 would reject a correct pair
    # a correct candidate that does not lead: nothing separates
    assert not O.calibrate_margin([{"own": 1.3, "variants": {**ALL, "mirror_i": 1.35}}])["separates"]
    # on images: the false variants applied to a series that passes, at several sizes of the overlap
    ref, ref_aff = _series(SAGITTAL, (48, 48, 9))
    cor, cor_aff = _series(CORONAL, (48, 48, 9))
    res = O.cross_series_similarity(cor, cor_aff, ref, ref_aff)
    assert O.calibrate_margin([res], current=0.10)["current_separates"] is True
    curve = O.calibrate_overlap([{"volume": cor, "affine": cor_aff, "partner_volume": ref, "partner_affine": ref_aff}],
                                [500, 5000])
    assert [p["size"] for p in curve["curve"]] == [500, 5000] and curve["curve"][-1]["separates"]
    assert curve["smallest"] in (500, 5000)


# ------------------------------------------------------------------ item 1: every series against the others
def _joint(pairs=None, proven=()):
    j = EX.synthetic_ddwr_right()
    if pairs is not None:
        j.series_pair_checks = pairs
    j.pixel_proven_series = list(proven)
    return j


def _assemble(j):
    rules = load_rules()
    out = A.assemble_joint(j, rules)
    findings = A.build_findings(EX.synthetic_study(), [out], rules, models={}, now=EX.FIXED_NOW, record_git_sha=False)
    assert not validation_errors("findings", findings), validation_errors("findings", findings)
    return out


def test_a_pair_that_does_not_match_stops_every_series_of_the_group():
    plain = _assemble(_joint())
    assert plain["acceptance_eligible"] is True and plain["acceptance_exclusions"] == []
    assert len(plain["disc_closed"]["per_slice"]) == 3 and plain["disc_open"]["per_slice"]
    j = _joint()
    j.series_pair_checks = [c if (c.series_ref, c.partner_ref) != (OPEN, ML) else
                            A.SeriesPairCheck(OPEN, ML, True, "open", "closed", False, 12000, True, 1.21, ALL)
                            for c in j.series_pair_checks]                    # one pair: no margin
    out = _assemble(j)
    assert out["disc_closed"]["per_slice"] == [] and out["disc_open"]["per_slice"] == []   # all three stop
    assert out["direction"]["ml_component"] == "not_assessable"
    assert "series_not_processed:cross_series_mismatch" in out["limitations"]
    assert "series_not_processed_cross_series_mismatch" in out["review_reasons"]
    # only a DICOM slice with its pixels releases a series of the group
    released = _joint(j.series_pair_checks, proven=[CLOSED])
    out = _assemble(released)
    assert len(out["disc_closed"]["per_slice"]) == 3 and out["disc_open"]["per_slice"] == []


def test_a_series_without_a_partner_is_processed_but_enters_no_acceptance_test():
    for pairs in ([], [A.SeriesPairCheck(a.series_ref, a.partner_ref, True, a.series_mouth, a.partner_mouth,
                                         a.partner_sagittal, 4000, True, 1.5, ALL)   # overlaps below 5000
                       for a in EX.synthetic_ddwr_right().series_pair_checks]):
        out = _assemble(_joint(pairs))
        assert len(out["disc_closed"]["per_slice"]) == 3                   # processed, with the residual risk
        assert "series_without_cross_series_partner" in out["limitations"]
        assert out["acceptance_eligible"] is False
        assert out["acceptance_exclusions"] == ["series_without_cross_series_partner"]
        assert not V.eligible_for_acceptance(out)
    j = _joint()
    for s in j.closed_slices:
        s.aspect_assumed_square = True
    out = _assemble(j)
    assert out["acceptance_exclusions"] == ["aspect_assumed_square"] and not V.eligible_for_acceptance(out)
    assert V.eligible_for_acceptance(_assemble(_joint()))


def test_the_examples_carry_every_ordered_pair_of_their_series():
    for j in (EX.synthetic_ddwr_right(), EX.synthetic_ddwor_left()):
        refs = {c.series_ref for c in j.series_pair_checks}
        assert len(refs) == 3 and len(j.series_pair_checks) == 6
        assert all(O.pair_status(c.similarity_own, c.similarity_variants, c.overlap_voxels, c.landmark_in_overlap,
                                 0.10, 5000) == "match" for c in j.series_pair_checks)
    findings = EX.build_examples()["tmj_findings"]
    assert findings["schema_version"] == "0.12.0" and all(j["acceptance_eligible"] for j in findings["joints"])


# ------------------------------------------------------------------ the slice where the header raises no stop
@needs_dcm2niix
def test_a_slice_proves_a_file_without_a_stop_and_stops_one_whose_voxels_it_contradicts(tmp_path):
    import nibabel as nib
    import pydicom

    src = tmp_path / "src"
    files = _distinct_cohort(tmp_path, src)
    images, slices = src / "images", src / "slices"
    slices.mkdir()
    for stem in files:
        ds = pydicom.dcmread(files[stem][1])
        for k in ("PatientID", "AcquisitionDate", "AcquisitionTime"):
            if k in ds:
                delattr(ds, k)
        ds.save_as(slices / f"{stem}.dcm")
    img = nib.load(str(images / "A02_L.nii.gz"))                  # the voxel order reversed along the slices,
    data = np.asanyarray(img.dataobj)[:, :, ::-1]                  # the header unchanged: a pure mirror
    out = nib.Nifti1Image(np.ascontiguousarray(data), img.affine, img.header)
    nib.save(out, str(images / "A02_L.nii.gz"))
    doc = _manifest("template_nifti_masks", id="slices_everywhere", status="unverified_layout")
    del doc["source"]["masks"]
    doc["source"]["include"] = ["images/*", "slices/*"]
    doc["source"]["dicom_tags"] = {"path_regex": r"\.nii\.gz$", "replace": ".json"}
    doc["source"]["dicom_slice"] = {"path_regex": r"^images/(.*)\.nii\.gz$", "replace": r"slices/\1.dcm"}
    res = import_dataset(_write_manifest(tmp_path, doc), src, tmp_path / "out", **_prov(tmp_path, src))
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert res.card["exclusions"] == [{"reason": "proof_slice_contradicts_transforms", "count": 1}]
    kept = [r for r in rows if not r["excluded"]]
    assert len(kept) == 3 and all("orientation_proven_by_dicom_slice" in r["notes"] for r in kept)
    assert all(r["plane_geometry"]["proven_transform"] == "sform" for r in kept)
    assert all(r["plane_geometry"]["scanner_space_confirmed"] for r in kept)
