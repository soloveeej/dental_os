"""Findings of the independent review of ADR-0012 ... ADR-0024 (2026-11-18, step 7 of the audit
of that day): one test per problem, on the property it protects. The record of the review and
its table «problem -> test» is docs/gates/review-2026-11-18.md.

SYNTHETIC data only (prompt section 14).
"""

from __future__ import annotations

import json
from pathlib import Path

import nibabel as nib
import numpy as np
import pytest

from test_datasets import _manifest, _prov, _slab, _write_manifest
from tmjmri.datasets import cloud as CL
from tmjmri.datasets.imageio import LPS_RAS, nifti_header_facts
from tmjmri.datasets.importer import import_dataset
from tmjmri.deid import face as F
from tmjmri.ingest import classify as C


# ------------------------------------------------------------------ A-01, A-02 / B-05: a face to the cloud folder
def _write(path: Path, data: np.ndarray, aff_lps_mm: np.ndarray, unit: str, scale: float = 1.0,
           nan_y: bool = False) -> None:
    """A NIfTI as another tool writes it: sform = qform, code 1, the given unit, the transforms in
    that unit (0.001 for metres)."""
    ras = (LPS_RAS @ np.asarray(aff_lps_mm, float)).copy()
    ras[:3, :] *= scale
    if nan_y:
        ras[1, 3] = np.nan
    path.parent.mkdir(parents=True, exist_ok=True)
    img = nib.Nifti1Image(data, ras)
    img.set_sform(ras, code=1)
    img.set_qform(ras, code=1)
    img.header.set_xyzt_units(unit, "sec")
    nib.save(img, str(path))


def _head_cohort(src: Path, unit: str, scale: float = 1.0, nan_y: bool = False) -> None:
    """Joint slabs in mm (they give the joint reference) and one whole-head block - 180 x 200 x
    60 mm, the face in front of y = -40 - written in the given unit."""
    rng = np.random.default_rng(1)
    for pid in ("A01", "A02"):
        for side, x in (("R", -50.0), ("L", 50.0)):
            shape, aff = _slab([x, 10.0, -20.0], [1.0 if side == "L" else -1.0, 0.2, 0.0], fov=40.0, n=6, px=0.5)
            _write(src / "images" / f"{pid}_{side}.nii.gz", rng.integers(1, 500, size=shape).astype(np.int16), aff, "mm")
    aff = np.diag([2.0, 2.0, 2.0, 1.0])
    aff[:3, 3] = [-90.0, -110.0, -50.0]
    _write(src / "images" / "A01_B.nii.gz", rng.integers(1, 500, size=(90, 100, 30)).astype(np.int16), aff, unit,
           scale, nan_y)


def _import_head(tmp_path: Path, name: str, **kw):
    src = tmp_path / f"src_{name}"
    _head_cohort(src, **kw)
    data = _manifest("template_nifti_masks", id=f"head_{name}", status="unverified_layout")
    del data["source"]["masks"]
    data["source"]["path_regex"] = r"images/(?P<patient>[A-Za-z0-9]+)_(?P<side>[LRB])\.nii\.gz$"
    data["attributes"]["side"] = {"from": "regex", "key": "side", "map": {"L": "L", "R": "R", "B": "bilateral"}}
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / f"out_{name}", **_prov(tmp_path, src))
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    (head,) = [r for r in rows if r["attributes"].get("side") == "bilateral"]
    return res, head


def _face_voxels_left(res, head) -> int:
    data = np.asanyarray(nib.load(str(res.out_dir / head["outputs"][0])).dataobj)
    return int((data[:, :40, :] != 0).sum())            # the 40 anterior rows: 80 mm in front of y = -30


def test_a_whole_head_in_millimetres_is_defaced(tmp_path):
    """The control of the two tests below: the same head in mm is defaced before it is written."""
    res, head = _import_head(tmp_path, "mm", unit="mm")
    assert not head["excluded"] and head["face"]["action"] == "deface" and _face_voxels_left(res, head) == 0
    assert not CL._face_problems(res.out_dir)


@pytest.mark.parametrize("unit, scale", [("meter", 0.001), ("micron", 1000.0)])
def test_a_nifti_in_metres_or_microns_has_no_known_size(tmp_path, unit, scale):
    """A-01: the module reads every transform as millimetres; a head in metres looked 0.2 mm wide,
    passed the face check and reached the cloud folder. A unit other than mm is unknown, like a
    missing one: the volume is excluded, never measured, never exported."""
    res, head = _import_head(tmp_path, unit, unit=unit, scale=scale)
    assert head["excluded"] == "face_not_placeable:voxel_size_unknown" and not head["outputs"]
    path = tmp_path / f"src_{unit}" / "images" / "A01_B.nii.gz"
    assert nifti_header_facts(path)["spacing_known"] is False


def test_a_nifti_whose_transform_holds_nan_or_infinity_is_excluded(tmp_path):
    """A-02 / B-05: a NaN compares false with every limit - the face check read "no face" and kept
    the head; NaN in either transform compared as agreeing. Any non-finite number of pixdim, the
    quaternion or either transform excludes the volume; the face check and the stops refuse it."""
    res, head = _import_head(tmp_path, "nan", unit="mm", nan_y=True)
    assert head["excluded"] == "transform_not_finite" and not head["outputs"]
    assert nifti_header_facts(tmp_path / "src_nan" / "images" / "A01_B.nii.gz")["transform_finite"] is False
    eye = np.eye(4)
    for bad in (np.nan, np.inf, -np.inf):
        hdr = {"pixdim": [1.0, 1.0, 1.0], "qfac": 1.0, "qform": eye, "sform": eye.copy()}
        hdr["sform"][0, 3] = bad
        assert C.orientation_stops(hdr) == ["transform_not_finite"]
    ref = F.JointReference(centers={"R": np.array([-50.0, 0.0, 0.0]), "L": np.array([50.0, 0.0, 0.0])})
    aff = np.diag([2.0, 2.0, 2.0, 1.0])
    aff[:3, 3] = [-90.0, -110.0, -50.0]
    assert F.face_risk((90, 100, 30), aff, ref)["risk"] == "yes"                   # the head, finite
    aff[1, 3] = np.nan
    assert F.face_risk((90, 100, 30), aff, ref) == {"risk": "unknown", "basis": "transform_not_finite",
                                                     "anterior_reach_mm": None}


# ------------------------------------------------------------------ B-01: the mask of a NIfTI source
def _coronal_through_both_joints():
    """A coronal slab through both joints: i to the patient's left (+x), j down, k front to back."""
    aff = np.eye(4)
    aff[:3, 0], aff[:3, 1], aff[:3, 2] = [1.0, 0, 0], [0, 0, -1.0], [0, 3.0, 0]
    aff[:3, 3] = [-79.5, 2.5, 9.5]
    return (160, 60, 6), aff


def _bilateral_mask_cohort(src: Path, mirror_the_mask_of_a01: bool) -> None:
    from tmjmri.datasets.imageio import save_nifti
    from tmjmri.ingest import orientation as O

    for pid in ("A01", "A02"):
        for side, x in (("R", -50.0), ("L", 50.0)):
            shape, aff = _slab([x, 10.0, -20.0], [1.0 if side == "L" else -1.0, 0.2, 0.0], fov=40.0, n=6, px=1.0)
            save_nifti(src / "images" / f"{pid}_{side}.nii.gz",
                       np.random.default_rng(3).integers(0, 500, size=shape).astype(np.int16), aff)
            save_nifti(src / "masks" / f"{pid}_{side}.nii.gz", np.zeros(shape, dtype=np.uint8), aff)
        shape, aff = _coronal_through_both_joints()
        ii, jj, kk = np.meshgrid(*(np.arange(n) for n in shape), indexing="ij")
        x_lps = aff[0, 0] * ii + aff[0, 3]
        save_nifti(src / "images" / f"{pid}_B.nii.gz", (200 + 50 * np.sin(ii / 7.0) + 3 * jj + kk).astype(np.int16), aff)
        mask = ((np.abs(x_lps + 50.0) < 6.0) & (np.abs(jj - 30) < 5)).astype(np.uint8)       # the RIGHT condyle
        mpath = src / "masks" / f"{pid}_B.nii.gz"
        save_nifti(mpath, mask, aff)
        if pid == "A01" and mirror_the_mask_of_a01:
            img = nib.load(str(mpath))
            img.set_sform(LPS_RAS @ O.variant_affine(aff, shape, (0,)), code=1)   # left-right reversed; qform kept
            nib.save(img, str(mpath))


@pytest.mark.parametrize("mirrored", [False, True])
def test_a_mask_whose_own_header_mirrors_is_never_used(tmp_path, mirrored):
    """B-01: a mask was placed by its own sform and never checked: with only the mask's sform
    mirrored, the label of the right condyle of a bilateral slab was written on the LEFT joint. A
    mask header whose transforms mirror, turn or hold no finite number stops its item, as for an
    image (decisions 2026-11-08, 22:05 and 23:19)."""
    src = tmp_path / "src"
    _bilateral_mask_cohort(src, mirrored)
    data = _manifest("template_nifti_masks", id=f"bilateral_mask_{int(mirrored)}", status="unverified_layout")
    data["source"]["path_regex"] = r"images/(?P<patient>[A-Za-z0-9]+)_(?P<side>[LRB])\.nii\.gz$"
    data["attributes"]["side"] = {"from": "regex", "key": "side", "map": {"L": "L", "R": "R", "B": "bilateral"}}
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    private = {r.split(",")[0]: r for r in (res.private_dir / "map.csv").read_text().splitlines()[1:]}
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    (row,) = [r for r in rows if "images/A01_B.nii.gz" in private[r["item_ref"]]]
    if mirrored:
        assert row["excluded"] == "mask_qform_sform_mirrored" and not row["outputs"]
        return
    from tmjmri.datasets.imageio import nifti_affine

    m = np.asanyarray(nib.load(str(res.out_dir / row["outputs"][1])).dataobj) > 0
    a = nifti_affine(res.out_dir / row["outputs"][1])
    xs = np.argwhere(m) @ a[:3, :3].T[:, 0] + a[0, 3]
    assert len(xs) and xs.max() < 0                              # the right condyle: patient x < 0 (LPS)


@pytest.mark.skipif(__import__("shutil").which("dcm2niix") is None, reason="needs the dcm2niix binary")
@pytest.mark.parametrize("mask_header", ["image", "own_consistent_qform", "own_scanner_sform"])
def test_a_mask_follows_the_transform_proven_for_its_image(tmp_path, mask_header):
    """B-01 (ADR-0018, item 1: the proven transform is used for the geometry and the written
    files): an image whose sform is turned about its centre, proven by one DICOM slice to use its
    qform. Its mask with the image's own header is placed by the same proven transform (it was
    written turned by 180 degrees); a mask with a consistent header of its own counts only where
    it places its voxels by the proven transform; any other is refused."""
    import pydicom
    from test_decisions_1108 import _resave, _turned_180
    from test_decisions_1109 import _distinct_cohort

    src = tmp_path / "src"
    files = _distinct_cohort(tmp_path, src)
    (src / "slices").mkdir()
    (src / "masks").mkdir()
    block = (slice(4, 10), slice(6, 16), slice(1, 3))
    labelled = {}
    for stem in files:
        img = nib.load(str(src / "images" / f"{stem}.nii.gz"))
        data = np.asanyarray(img.dataobj)
        s, q = img.header.get_sform(), img.header.get_qform()
        mask = np.zeros(img.shape[:3], dtype=np.uint8)
        mask[block] = 1
        ms, mq = s, q
        if stem == "A01_R":
            s = _turned_180(s, about_centre_of=img.shape)
            _resave(src / "images" / f"{stem}.nii.gz", data, s, q)
            ms, mq = {"image": (s, q), "own_consistent_qform": (q, q), "own_scanner_sform": (s, s)}[mask_header]
        _resave(src / "masks" / f"{stem}.nii.gz", mask, ms, mq)
        labelled[stem] = np.sort(data[mask == 1].astype(float))
        ds = pydicom.dcmread(files[stem][1])
        for k in ("PatientID", "AcquisitionDate", "AcquisitionTime"):
            if k in ds:
                delattr(ds, k)
        ds.save_as(src / "slices" / f"{stem}.dcm")
    doc = _manifest("template_nifti_masks", id=f"mask_proven_{mask_header}", status="unverified_layout")
    doc["source"]["include"] = ["images/*", "slices/*", "masks/*"]
    doc["source"]["dicom_tags"] = {"path_regex": r"\.nii\.gz$", "replace": ".json"}
    doc["source"]["dicom_slice"] = {"path_regex": r"^images/(.*)\.nii\.gz$", "replace": r"slices/\1.dcm"}
    res = import_dataset(_write_manifest(tmp_path, doc), src, tmp_path / "out", **_prov(tmp_path, src))
    private = {r.split(",")[0]: r for r in (res.private_dir / "map.csv").read_text().splitlines()[1:]}
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    (row,) = [r for r in rows if "images/A01_R.nii.gz" in private[r["item_ref"]]]
    if mask_header == "own_scanner_sform":
        assert row["excluded"] == "mask_header_differs_from_its_proven_image"
        return
    assert not row["excluded"] and "qform_used_as_proven" in row["notes"]
    out_img = np.asanyarray(nib.load(str(res.out_dir / row["outputs"][0])).dataobj)
    out_mask = np.asanyarray(nib.load(str(res.out_dir / row["outputs"][1])).dataobj) > 0
    assert np.array_equal(np.sort(out_img[out_mask].astype(float)), labelled["A01_R"])   # the same voxels


# ------------------------------------------------------------------ stage R: what findings may not hold (C-01 ...)
def _example():
    import copy

    from tmjmri import examples as EX

    return copy.deepcopy(EX.build_examples()["tmj_findings"])


def _cli(args) -> tuple[int, str]:
    import contextlib
    import io

    from tmjmri.cli import main

    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        rc = main(args)
    return rc, err.getvalue()


def _commands(tmp_path, doc) -> dict[str, int]:
    """The exit code of every command that reads findings, on this document."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "findings.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    return {"report": _cli(["report", str(path), "--out", str(out)])[0],
            "review-page": _cli(["review-page", str(path), "--out", str(out)])[0],
            "review-verify": _cli(["review-verify", str(path)])[0]}


def test_two_joints_of_one_side_are_refused_by_every_command(tmp_path):
    """C-01: every check indexed the joints by side, so findings with two joints labelled R passed;
    one click confirmed both and a final report showed two right joints. One joint per side."""
    import copy

    from tmjmri.report import review_errors

    doc = _example()
    left = next(j for j in doc["joints"] if j["side"] == "L")
    left["side"] = "R"
    assert any("2 joints labelled R" in e for e in review_errors(doc))
    assert set(_commands(tmp_path, doc).values()) == {1} and not (tmp_path / "out").exists()
    assert not any("labelled" in e for e in review_errors(copy.deepcopy(_example())))


def test_a_joint_that_reads_a_series_of_the_other_side_is_refused(tmp_path):
    """C-05 (prompt section 5): a joint R whose evidence cites a series the study lists with side
    L is the usual way a wrong side enters; the findings are refused."""
    from tmjmri.report import review_errors

    doc = _example()
    right = next(j for j in doc["joints"] if j["side"] == "R")
    left_series = next(s["series_ref"] for s in doc["study"]["series_found"] if s["side"] == "L")
    right["disc_closed"]["evidence"][0]["series_ref"] = left_series
    assert any(f"reads series {left_series}, which the study lists with side L" in e for e in review_errors(doc))
    assert _commands(tmp_path, doc)["report"] == 1


def test_a_block_the_module_does_not_implement_states_no_result_and_clears_no_flag(tmp_path):
    """C-06: a block 'not_implemented' that carried a category was printed as the system's result
    and its planner flag read false (cleared) after a complete review."""
    from tmjmri import assemble as A
    from tmjmri.report import review_errors

    doc = _example()
    right = next(j for j in doc["joints"] if j["side"] == "R")
    assert right["bone_marrow"]["status"] == "not_implemented"
    right["bone_marrow"]["category"] = "edema"
    assert any("bone_marrow: not implemented, but states category" in e for e in review_errors(doc))
    doc = _example()
    right = next(j for j in doc["joints"] if j["side"] == "R")
    right["effusion"]["status"] = "not_implemented"
    flags = A.flags_from_findings(doc)
    (fr,) = [j for j in flags["joints"] if j["side"] == "R"]
    assert fr["effusion_frank"]["value"] is None and fr["effusion_present"]["value"] is None


def test_an_assessed_item_and_the_routing_name_their_rule(tmp_path):
    """C-07 (ADR-0021: every reported category traceable to its rule)."""
    from tmjmri.report import review_errors

    doc = _example()
    right = next(j for j in doc["joints"] if j["side"] == "R")
    right["effusion"]["rule_trace"] = []
    right["routing_trace"] = []
    errs = review_errors(doc)
    assert "joint R effusion: assessed without the rule that produced it" in errs
    assert "joint R: the radiologist routing without its rule" in errs


def test_corrections_and_contradicting_side_marks_are_refused(tmp_path):
    """C-08: review.edits stays empty in v1 (nothing applies a correction); C-22: a side confirmed
    and still marked unconfirmed; C-15: a comment that looks like patient data in a hand-edited
    file is screened like on the page."""
    from tmjmri.report import review_errors

    doc = _example()
    doc["review"]["edits"] = [{"joint": "R", "item": "effusion", "field": "larheim", "from": "marked", "to": "none"}]
    assert any(e.startswith("review.edits") for e in review_errors(doc))
    doc = _example()
    right = next(j for j in doc["joints"] if j["side"] == "R")
    right["laterality_confirmed"] = True
    right["review_reasons"] = sorted(set(right["review_reasons"]) | {"laterality_not_confirmed"})
    assert "joint R: the side is confirmed and still marked not confirmed" in review_errors(doc)
    doc = _example()
    doc["review"]["items"] = [{"joint": "R", "item": "effusion", "decision": "rejected",
                               "comment": "synthetic: seen on 12.03.2091"}]
    assert any("looks like patient data" in e for e in review_errors(doc))


def test_findings_never_reviewed_hold_no_decision(tmp_path):
    """C-03: decisions written by hand into findings that name no audit log were carried by
    review-apply into a 'verified' review whose log held none of them. Such findings are refused
    by every command that shows a review, and by review-apply."""
    from test_review import NOW, every_item, review
    from tmjmri.report import review_errors, reviewable_items
    from tmjmri.report.review import ReviewRefused, apply_review

    doc = _example()
    doc["review"].update(status="accepted", reviewer="Dr Synthetic",
                         items=[{"joint": j["side"], "item": i, "decision": "accepted", "comment": None}
                                for j in doc["joints"] for i in reviewable_items(j)])
    for j in doc["joints"]:
        j["laterality_confirmed"] = True
        j["review_reasons"] = sorted(set(j["review_reasons"]) - {"laterality_not_confirmed"})
        j["needs_review"] = bool(j["review_reasons"])
    assert review_errors(doc) == []                                  # consistent in itself
    rc = _commands(tmp_path / "hand", doc)
    assert rc["report"] == 5 and rc["review-page"] == 5 and rc["review-verify"] == 5
    empty_session = review(doc)                                      # opened, saved: no decision
    with pytest.raises(ReviewRefused, match="hold review decisions"):
        apply_review(doc, empty_session, tmp_path / "out", review_bytes=json.dumps(empty_session).encode(), now=NOW)
    plain = _example()
    assert _commands(tmp_path / "plain", plain)["report"] == 0        # never reviewed and saying so: a draft
    assert every_item                                                # (the helper the review tests use)


def test_a_report_shows_a_review_only_when_its_audit_log_ends_with_it(tmp_path):
    """C-02 (R24): `report` took the review fields at their word - a review pasted from other
    findings, a value changed after the review, a log that is missing - and wrote a final report.
    Now it verifies the audit log first, like review-verify: refused (exit 5) otherwise."""
    from test_review import NOW, every_item, review
    from tmjmri.report.review import apply_review

    doc = _example()
    out = tmp_path / "applied"
    rv = review(doc, *every_item(doc))
    apply_review(doc, rv, out, review_bytes=json.dumps(rv).encode(), now=NOW)
    reviewed = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    path = out / "tmj_findings.json"
    assert _cli(["report", str(path), "--out", str(tmp_path / "r1")])[0] == 0          # the log ends with it
    changed = json.loads(path.read_text(encoding="utf-8"))
    next(j for j in changed["joints"] if j["side"] == "R")["effusion"]["rdc_tmd"] = "absent"
    path.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
    rc, err = _cli(["report", str(path), "--out", str(tmp_path / "r2")])
    assert rc == 5 and "changed after the last review" in err and not (tmp_path / "r2").exists()
    path.write_text(json.dumps(reviewed, ensure_ascii=False), encoding="utf-8")
    (out / "audit-log.jsonl").unlink()
    assert _cli(["report", str(path), "--out", str(tmp_path / "r3")])[0] == 5          # the log is missing


def test_a_rejected_analysis_loses_its_old_report_before_anything_is_written(tmp_path, monkeypatch):
    """C-04 (ADR-0022, decision 7: a rejected analysis keeps no report): the old final report was
    removed last, so a run stopped on the way left it next to the rejected findings. Now it goes
    first: a failure at the first write leaves no report."""
    from test_review import NOW, every_item, review
    from tmjmri.report import review as RV
    from tmjmri.report.review import apply_review

    doc = _example()
    out = tmp_path / "out"
    rv = review(doc, *every_item(doc))
    apply_review(doc, rv, out, review_bytes=json.dumps(rv).encode(), now=NOW)
    assert (out / "report.uk.html").exists()
    reviewed = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    wrong = review(reviewed, {"type": "item", "joint": "R", "item": "laterality", "decision": "rejected",
                              "comment": "synthetic: the other joint"})

    def broken(path, text):
        raise OSError("synthetic: the disk is full")
    monkeypatch.setattr(RV, "_write", broken)
    with pytest.raises(OSError):
        apply_review(reviewed, wrong, out, review_bytes=json.dumps(wrong).encode(), now=NOW)
    assert not (out / "report.uk.html").exists() and not (out / "report.en.html").exists()


# ------------------------------------------------------------------ key images (D-01, D-02, D-03, D-06)
def test_a_series_that_holds_both_joints_in_one_image_gives_no_key_image():
    """D-01: a coronal series over both joints keeps the side its name gives (inventory flag
    both_joints_in_plane), and an axial series is never placed against the joints: the badge
    would name one of two joints. Both are refused (exit 2), whatever their side."""
    from test_key_images import DOWN, FRONT, _slice
    from tmjmri.report.keyimage import SideConflict, check_side

    _, geom = _slice(FRONT, DOWN, centre=(-50.0, 0.0, 0.0))
    named_r = {"side": {"value": "R", "conflict": False}, "plane": {"label": "coronal"},
               "qc": {"flags": ["both_joints_in_plane"]}}
    with pytest.raises(SideConflict, match="both joints in one image"):
        check_side(named_r, "R", (65, 65), geom)
    for plane in ("axial", "oblique_axial", "mixed", "unknown"):
        with pytest.raises(SideConflict, match="does not place a series of this plane"):
            check_side({**named_r, "plane": {"label": plane}, "qc": {"flags": []}}, "R", (65, 65), geom)
    check_side({**named_r, "plane": {"label": "coronal"}, "qc": {"flags": []}}, "R", (65, 65), geom)   # one joint


def test_key_images_come_only_from_mr_images_without_burned_in_text(tmp_path):
    """D-03, D-06: a CT, a secondary capture or a localizer is no MR image of the series (ADR-0023,
    decision 8); a series that declares text burned into its pixels would carry a name or a date
    into the report. No key image from either (exit 1)."""
    import pydicom
    from test_key_images import _study
    from tmjmri.cli import main
    from tmjmri.report.keyimage import KeyImageError, check_series

    mr = {"series_ref": "se_x", "sop_class": "mr", "is_localizer": False}
    check_series(mr, [])
    for record, why in (({**mr, "sop_class": "other"}, "not a series of MR images"),
                        ({**mr, "is_localizer": True}, "a localizer")):
        with pytest.raises(KeyImageError, match=why):
            check_series(record, [])
    root, f, refs = _study(tmp_path)
    for p in sorted((root / "series_003").glob("*.dcm"))[:1]:
        ds = pydicom.dcmread(p)
        ds.BurnedInAnnotation = "YES"
        ds.save_as(p, enforce_file_format=True)
    src = tmp_path / "f.json"
    src.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8")
    rc, err = _cli(["key-images", str(src), str(root), "--salt", "synthetic-salt", "--out", str(tmp_path / "out")])
    assert rc == 1 and "burned into its pixels" in err and not (tmp_path / "out").exists()
    assert main is not None


def _png_variant(png: bytes, kind: str) -> bytes:
    """The same RGB pixels with something a browser shows differently, or text a page must not carry."""
    import io

    from PIL import Image, PngImagePlugin

    img = Image.open(io.BytesIO(png)).convert("RGB")
    buf = io.BytesIO()
    if kind == "text":
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", "SYNTHETIC^NAME 01.01.2090")
        img.save(buf, format="PNG", pnginfo=info)
    elif kind == "alpha":
        rgba = img.convert("RGBA")
        a = np.array(rgba)
        a[:60, :60, 3] = 0                                           # the corner of the side badge transparent
        Image.fromarray(a, "RGBA").save(buf, format="PNG")
    elif kind == "exif_mirror":
        exif = Image.Exif()
        exif[0x0112] = 2                                             # orientation: mirrored left-right
        img.save(buf, format="PNG", exif=exif.tobytes())
    elif kind == "trailing":
        img.save(buf, format="PNG")
        return buf.getvalue() + b"SYNTHETIC^NAME 01.01.2090"
    return buf.getvalue()


@pytest.mark.parametrize("kind", ["text", "alpha", "exif_mirror", "trailing"])
def test_a_page_embeds_the_checked_pixels_never_the_files_own_bytes(kind):
    """D-02: the pages checked the decoded pixels but embedded the file's bytes - a mirroring
    orientation chunk, an alpha channel over the side badge, text chunks or bytes after the end
    reached the browser. The page embeds the checked pixels encoded again: IHDR, IDAT, IEND only."""
    import base64
    import re
    import struct

    from test_key_images import EXAMPLE, IMAGES
    from tmjmri.report import report_html

    name, png = next(iter(IMAGES.items()))
    images = {**IMAGES, name: _png_variant(png, kind)}
    page = report_html(EXAMPLE, "uk", images=images)
    assert "SYNTHETIC^NAME" not in page and "01.01.2090" not in page
    shown = [base64.b64decode(b) for b in re.findall(r'data:image/png;base64,([A-Za-z0-9+/=]+)', page)]
    assert len(shown) == len(IMAGES)
    for data in shown:
        chunks, i = [], 8
        while i < len(data):
            n, kind_ = struct.unpack(">I4s", data[i:i + 8])
            chunks.append(kind_.decode())
            i += 12 + n
        assert set(chunks) == {"IHDR", "IDAT", "IEND"} and chunks[-1] == "IEND" and i == len(data)


# ------------------------------------------------------------------ B-02, B-03: series the reads do not name
def test_a_failing_series_takes_the_reads_that_cannot_name_their_series():
    """B-02: effusion, marrow and bone reads name no series; a T2 series whose landmarks show a
    turn (or whose group mismatches) left them assessed. A series the joint lists - its landmarks
    or its pairs - is a series a read comes from: its failure takes those reads (assumption 38)."""
    import copy

    from tmjmri import assemble as A
    from tmjmri import examples as EX
    from tmjmri.rules import load_rules

    rules = load_rules()
    plain = A.assemble_joint(EX.synthetic_ddwr_right(), rules)
    assert plain["effusion"]["status"] == "assessed"
    j = EX.synthetic_ddwr_right()
    lm = copy.deepcopy(j.series_landmarks[0])
    roof, centre, apex = lm.fossa_roof_lps_mm, lm.condyle_centre_lps_mm, lm.eminence_apex_lps_mm
    t2 = A.SeriesLandmarks("se_7272727272a2", fossa_roof_lps_mm=[roof[0], roof[1], 2 * centre[2] - roof[2]],
                           condyle_centre_lps_mm=centre, eminence_apex_lps_mm=apex)         # the roof below the centre
    j.series_landmarks = [*j.series_landmarks, t2]
    out = A.assemble_joint(j, rules)
    assert out["effusion"]["status"] != "assessed" and out["osseous"]["status"] != "assessed"
    assert len(out["disc_closed"]["per_slice"]) == len(plain["disc_closed"]["per_slice"])    # the slices stay
    assert "series_not_processed:orientation_contradicts_anatomy" in out["limitations"]


def test_a_mismatch_found_through_one_joint_stops_the_series_for_both():
    """B-03: the group of the cross-series check was formed from the pairs one joint recorded; a
    bilateral series stopped for the left joint was read for the right one. assemble_joints
    gives every joint the pairs of the whole study."""
    from test_decisions_1110 import ALL, ML, OPEN
    from tmjmri import assemble as A
    from tmjmri import examples as EX
    from tmjmri.rules import load_rules

    rules = load_rules()
    right = EX.synthetic_ddwr_right()
    left = EX.synthetic_ddwor_left()
    right.series_pair_checks = [c for c in right.series_pair_checks if (c.series_ref, c.partner_ref) != (OPEN, ML)]
    left.series_pair_checks = [*left.series_pair_checks,                     # recorded through the left joint
                               A.SeriesPairCheck(OPEN, ML, True, "open", "closed", False, 12000, True, 1.21, ALL)]
    alone = A.assemble_joint(right, rules)
    assert alone["disc_open"]["per_slice"]                                   # per joint: nothing stopped it
    r_out, l_out = A.assemble_joints([right, left], rules)
    assert r_out["disc_open"]["per_slice"] == [] and r_out["disc_closed"]["per_slice"] == []
    assert "series_not_processed:cross_series_mismatch" in r_out["limitations"]


# ------------------------------------------------------------------ A-03, A-04, A-05: the safety gate's evidence
def _card(ref_list):
    return {"schema_version": "0.3.0", "model": {"name": "disc_position", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": ref_list,
            "intended_use": "research_use_only", "outputs": ["disc_position"]}


def _patients(n, misses=0):
    return [(f"p{i}", "ddwor", "ddwor") for i in range(n - misses)] + [(f"m{i}", "ddwor", "ddwr") for i in range(misses)]


def test_what_the_safety_gate_reads_from_a_data_card_is_hashed_with_the_dataset(tmp_path):
    """A-03: the gate reads the reference standard and the eligibility for acceptance from
    data_card.json, which no hash covered: a single-reader dataset edited to «consensus» passed.
    Both are part of provenance.json (hashed): the edit breaks the verification."""
    from test_decisions_1106 import _joint_label_dataset
    from tmjmri import validation as V
    from tmjmri.datasets.integrity import DatasetIntegrityError, dataset_reference, verify_dataset, verify_model_card

    res = _joint_label_dataset(tmp_path, 59, "single_reader")
    verify_dataset(res.out_dir)
    ref = dataset_reference(res.out_dir, ["train", "external_test"])
    path = res.out_dir / "data_card.json"
    card = json.loads(path.read_text(encoding="utf-8"))
    for edit in (lambda c: c["labels"].update(reference_standard="consensus"),
                 lambda c: c["acceptance"].update(eligible=not c["acceptance"]["eligible"])):
        changed = json.loads(json.dumps(card))
        edit(changed)
        path.write_text(json.dumps(changed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        with pytest.raises(DatasetIntegrityError, match="disagrees with provenance"):
            verify_dataset(res.out_dir)
        with pytest.raises(DatasetIntegrityError):
            verify_model_card({**_card([ref]), "safety": {V.METRIC_KEY: V.ddwor_safety(
                _patients(59), datasets=[ref["dataset_sha256"]])}}, [res.out_dir])
    path.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    verify_dataset(res.out_dir)


def test_the_external_test_is_never_a_share_of_the_training_centres():
    """A-04 (decision 2026-11-03, item 9): the external test is a held-out centre or scanner; as a
    ratio it was a hash share of the same centres and its metric was accepted."""
    from tmjmri.datasets import splits as SP
    from tmjmri.schemas import validation_errors

    with pytest.raises(ValueError, match="only train, val and test"):
        SP.assign({"a": {"center": "A"}}, seed="s", ratios={"train": 0.5, "external_test": 0.5})
    data = _manifest("template_dicom_cohort", id="ratio_external")
    data["splits"]["ratios"] = {"train": 0.5, "external_test": 0.5}
    assert any("ratios" in e for e in validation_errors("dataset_manifest", data))
    data["splits"]["ratios"] = {"train": 0.7, "val": 0.15, "test": 0.15}
    assert not [e for e in validation_errors("dataset_manifest", data) if "ratios" in e]


def test_the_safety_metric_counts_every_external_test_the_card_uses(tmp_path):
    """A-05 (decision 2026-11-05, item 4: an evaluation on a subset is refused): a card that uses
    two external tests may not name only the one without misses."""
    from test_decisions_1106 import _joint_label_dataset
    from tmjmri import validation as V
    from tmjmri.datasets.integrity import DatasetIntegrityError, dataset_reference, verify_model_card

    a = _joint_label_dataset(tmp_path / "a", 59, "consensus")
    b = _joint_label_dataset(tmp_path / "b", 60, "consensus")                 # another dataset (other content)
    ra = dataset_reference(a.out_dir, ["train", "external_test"])
    rb = dataset_reference(b.out_dir, ["train", "external_test"])
    assert ra["dataset_sha256"] != rb["dataset_sha256"]
    one = {**_card([ra, rb]), "safety": {V.METRIC_KEY: V.ddwor_safety(_patients(59), datasets=[ra["dataset_sha256"]])}}
    with pytest.raises(DatasetIntegrityError, match="every external test the card lists"):
        verify_model_card(one, [a.out_dir, b.out_dir])
    assert verify_model_card({**_card([ra]), "safety": one["safety"]}, [a.out_dir])


# ------------------------------------------------------------------ guarantees no test held (B-08, D-05, C-21)
def test_the_clinicians_limits_are_inclusive_at_their_exact_value():
    """B-08: «≥ 3 mm» of the anatomical check and «≥ 0,10» of the cross-series margin hold at the
    value itself; the earlier tests used values whose binary form lay above the limit."""
    from tmjmri.ingest import orientation as O
    from tmjmri.rules import geometry as G

    roof, centre = np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, -3.0])          # exactly 3 mm below
    apex = roof + 3.0 * np.asarray(G.ANTERIOR_LPS, dtype=float)                    # exactly 3 mm in front
    assert G.orientation_conditions(roof, centre, apex) == {"fossa_roof_above_condyle_centre": True,
                                                            "eminence_apex_anterior_to_roof": True}
    assert G.orientation_conditions(roof, centre + [0, 0, 1e-6], apex - 1e-6 * np.asarray(G.ANTERIOR_LPS)) == {
        "fossa_roof_above_condyle_centre": False, "eminence_apex_anterior_to_roof": False}
    variants = {name: 1.2 for name in O.FALSE_VARIANTS}
    margin = O.pair_margin(1.5, variants)
    assert O.pair_status(1.5, variants, 6000, True, margin, 5000) == "match"     # the margin equal to the limit
    assert O.pair_status(1.5, variants, 6000, True, margin + 1e-12, 5000) == "mismatch"
    assert O.pair_status(1.5, variants, 5000, True, 0.1, 5000) == "match"       # the overlap equal to its limit


@pytest.mark.parametrize("spacing", [(0.5, 0.6), (0.6, 0.5)])
@pytest.mark.parametrize("transposed", [False, True])
def test_a_point_lands_on_its_voxel_with_non_square_pixels(spacing, transposed):
    """D-05: the order of the two PixelSpacing values (between rows, between columns) was held by
    no test - every test slice had square pixels. A patient point maps to the row and column of
    the voxel it lies in, and back, for both orders and both storages."""
    from tmjmri.report.keyimage import SliceGeometry

    row_dir, col_dir = (np.array([0.0, -1.0, 0.0]), np.array([0.0, 0.0, -1.0]))
    if transposed:
        row_dir, col_dir = col_dir, row_dir
    ipp = np.array([-50.0, 10.0, 20.0])
    geom = SliceGeometry(ipp=ipp, row_dir=row_dir, col_dir=col_dir, spacing=spacing, plane_tolerance_mm=1.5)
    for r, c in ((0, 0), (7, 3), (40, 61)):
        point = ipp + col_dir * r * spacing[0] + row_dir * c * spacing[1]
        rr, cc, d = geom.to_pixel(point)
        assert (rr, cc) == pytest.approx((r, c)) and d == pytest.approx(0.0)


def test_the_alternative_text_of_a_key_image_is_escaped():
    """C-21: the alternative text of a key image carries the free series_ref; with its escape
    removed no test failed."""
    import copy

    from test_key_images import EXAMPLE, IMAGES
    from tmjmri.report import report_html

    doc = copy.deepcopy(EXAMPLE)
    hostile = 'se_x" onerror="alert(1)'
    for j in doc["joints"]:
        for ev in j["disc_closed"]["evidence"]:
            if ev.get("image_ref"):
                ev["series_ref"] = hostile
    page = report_html(doc, "uk", images=IMAGES)
    assert hostile not in page and 'onerror="' not in page and "se_x&quot; onerror=&quot;alert(1)" in page


# ------------------------------------------------------------------ minor findings fixed in the same pass
def test_a_pending_parameter_reason_shows_only_a_parameter_name(tmp_path):
    """C-17: «param_pending:<anything>» printed its detail verbatim - a word nobody approved."""
    doc = _example()
    doc["joints"][0]["limitations"].append("param_pending:the_patient_is_healthy")
    assert _commands(tmp_path / "bad", doc)["report"] == 6
    doc = _example()
    doc["joints"][0]["limitations"].append("param_pending:pb_anterior_limit_deg")      # a parameter of the rules
    assert _commands(tmp_path / "good", doc)["report"] == 0


def test_findings_read_with_a_message_and_never_as_nan(tmp_path):
    """C-18, C-20: NaN or Infinity is no JSON number (Python's reader took them and the pages
    showed «nan»); a file that is not JSON, not text or a folder gets a message, not a traceback."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    text = json.dumps(_example(), ensure_ascii=False)
    for name, body in (("nan.json", text.replace('"confidence": null', '"confidence": NaN', 1)),
                       ("inf.json", text.replace('"confidence": null', '"confidence": Infinity', 1)),
                       ("broken.json", text[:200])):
        assert body != text
        (tmp_path / name).write_text(body, encoding="utf-8")
        rc, err = _cli(["report", str(tmp_path / name), "--out", str(tmp_path / "o")])
        assert rc == 1 and "Traceback" not in err and err.startswith("not read:")
    (tmp_path / "latin1.json").write_bytes("{\"x\": \"\xe9\"}".encode("latin-1"))
    assert _cli(["report", str(tmp_path / "latin1.json"), "--out", str(tmp_path / "o")])[0] == 1
    from test_review import NOW, every_item, review
    from tmjmri.report.review import apply_review

    doc = _example()
    rv = review(doc, *every_item(doc))
    apply_review(doc, rv, tmp_path / "applied", review_bytes=json.dumps(rv).encode(), now=NOW)
    (tmp_path / "folder").mkdir()
    for log in (tmp_path / "folder", tmp_path / "latin1.json"):          # a folder; a file that is not text
        rc, err = _cli(["review-verify", str(tmp_path / "applied" / "tmj_findings.json"), "--log", str(log)])
        assert rc == 5 and "cannot be read" in err


def test_a_name_is_carried_only_by_the_reviewer_event():
    """C-16: a name on an «opened» event went verbatim into the audit log."""
    from test_review import review
    from tmjmri.report.review import ReviewInvalid, derive_review

    doc = _example()
    rv = review(doc)
    rv["events"][0]["name"] = "synthetic 12.03.2091"
    with pytest.raises(ReviewInvalid, match="only a reviewer event carries a name"):
        derive_review(doc, rv)
    rv = review(doc, {"type": "reviewer", "name": "Dr Synthetic 12.03.2091"})
    with pytest.raises(ReviewInvalid, match="reviewer's name looks like patient data"):
        derive_review(doc, rv)


def test_the_comment_screen_reads_alike_in_python_and_in_the_browser():
    """C-14: «\\s» is not the same class in Python and in JavaScript (U+FEFF): a comment the page
    let through was refused by review-apply and the session was lost. The patterns name their
    characters."""
    from tmjmri.report.review_page import PHI_PATTERNS, looks_like_patient_data

    assert not any("\\s" in p.pattern for p in PHI_PATTERNS)
    assert looks_like_patient_data("synthetic: x﻿@example.org")


def test_the_concentric_limit_holds_at_twelve_percent():
    """C-11 (section 4.11: concentric within ±12 %): 3.3 and 4.2 mm give 12.000000000000005 in
    binary and read «anterior»."""
    from tmjmri.rules import criteria as K
    from tmjmri.rules import load_rules

    rules = load_rules()
    assert K.pullinger(4.2, 3.3, rules)[1] == "concentric" and K.pullinger(3.3, 4.2, rules)[1] == "concentric"
    assert K.pullinger(4.2, 3.29, rules)[1] == "anterior" and K.pullinger(3.29, 4.2, rules)[1] == "posterior"


def test_eligibility_and_landmarks_are_read_strictly():
    """B-10: the text "false" counted as eligible, and so did a joint with an exclusion; B-11: an
    apex at minus infinity passed the anatomical check and a NaN overlap crashed the assembler."""
    from tmjmri import validation as V
    from tmjmri.ingest import orientation as O
    from tmjmri.rules import geometry as G

    assert V.eligible_for_acceptance({"acceptance_eligible": True, "acceptance_exclusions": []})
    for joint in ({"acceptance_eligible": "false"}, {"acceptance_eligible": 1},
                  {"acceptance_eligible": True, "acceptance_exclusions": ["aspect_assumed_square"]}):
        assert not V.eligible_for_acceptance(joint)
    roof, centre = [0.0, 0.0, 0.0], [0.0, 0.0, -5.0]
    for apex in ([0.0, -np.inf, 0.0], [np.nan, -5.0, 0.0]):
        assert G.orientation_conditions(roof, centre, apex)["eminence_apex_anterior_to_roof"] is None
    variants = {name: 1.2 for name in O.FALSE_VARIANTS}
    assert O.pair_status(1.5, variants, float("nan"), True, 0.1, 5000) == "not_performed"
    pairs = [{"series_ref": "a", "partner_ref": "b", "same_frame_of_reference": True, "overlap_voxels": float("nan"),
              "landmark_in_overlap": True, "own": 1.5, "variants": variants}]
    assert O.group_status(pairs, 0.1, 5000) == {"a": "without_partner", "b": "without_partner"}


@pytest.mark.parametrize("bad", [0.0, -0.5, float("nan"), float("inf"), True])
def test_the_assembler_reads_a_bad_pixel_size_as_unknown(bad):
    """A-15 (decision 2026-11-06, item 1: a pixel size is unknown, never assumed): only None was
    unknown; 0, a negative, NaN, infinity or True gave a category."""
    from tmjmri import assemble as A
    from tmjmri import examples as EX
    from tmjmri.rules import load_rules

    rules = load_rules()
    unknown = EX.synthetic_ddwr_right()
    unknown.open_pixel_spacing_mm = None
    bad_one = EX.synthetic_ddwr_right()
    bad_one.open_pixel_spacing_mm = bad
    assert A.assemble_joint(bad_one, rules)["condyle_mobility"] == A.assemble_joint(unknown, rules)["condyle_mobility"]


def test_a_pixel_size_of_zero_or_less_is_missing_at_the_gate():
    """A-09: PixelSpacing 0\\0 passed the 0.7 mm gate (0 <= 0.7); a negative or an infinite one
    was a size too."""
    from tmjmri.ingest import gates as G

    base = {"slice_thickness_mm": 3.0, "n_slices": 7, "fov_mm": None}
    for ps in ([0.0, 0.0], [-0.5, 0.5], [float("inf"), float("inf")], [float("nan"), 0.5]):
        failed, _ = G.series_gates({**base, "pixel_spacing_mm": ps}, {"agreement": "agree"},
                                   {"label": "oblique_sagittal"}, [], "siemens")
        assert failed == ["pixel_spacing_missing"], ps


def test_a_manifest_number_that_is_not_finite_is_refused():
    """A-12 / B-09: YAML .nan passed the schema's minimum and skipped the 0.7 mm rule."""
    from tmjmri.datasets.manifest import manifest_errors

    data = _manifest("template_dicom_cohort", id="nan_number")
    data["splits"]["ratios"]["train"] = float("nan")
    assert "splits/ratios/train: a number that is not finite" in manifest_errors(data)


def test_two_centres_of_one_side_more_than_20_mm_apart_give_no_joint_reference():
    """A-07: the documents say «more than 20 mm apart»; the code compared each centre with their
    mean, which let two centres 40 mm apart through."""
    def items(dy):
        return [{"side": "R", "plane": "sagittal", "center_lps_mm": [-50.0, 0.0, 0.0]},
                {"side": "R", "plane": "oblique_sagittal", "center_lps_mm": [-50.0, dy, 0.0]}]

    assert F.joint_reference(items(19.0)) is not None
    assert F.joint_reference(items(21.0)) is None and F.joint_reference(items(39.0)) is None


@pytest.mark.parametrize("fmt", ["BMP", "TIFF", "APNG"])
def test_a_file_that_is_not_one_png_image_is_named_as_changed(fmt):
    """D-02 (ADR-0023, decision 9: one that is not a PNG is named and not shown): the same pixels
    as a BMP or a TIFF under the PNG's name, or an animated PNG whose first frame is the image."""
    import io

    from PIL import Image
    from test_key_images import EXAMPLE, IMAGES
    from tmjmri.report import report_html

    names = list(IMAGES)
    name, png = names[0], IMAGES[names[0]]
    img = Image.open(io.BytesIO(png)).convert("RGB")
    buf = io.BytesIO()
    if fmt == "APNG":
        other = Image.open(io.BytesIO(IMAGES[names[1]])).convert("RGB").resize(img.size)
        img.save(buf, format="PNG", save_all=True, append_images=[other], duration=100, loop=1)
    else:
        img.save(buf, format=fmt)
    page = report_html(EXAMPLE, "uk", images={**IMAGES, name: buf.getvalue()})
    assert f"зображення {name} змінено після аналізу" in page


# ------------------------------------------------------------------ second pass (2026-11-25): what needed no decision
# Directions in LPS (+x = the patient's left, +y = posterior, +z = superior).
_ANT, _POST, _SUP, _INF = (0.0, -1.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, -1.0)
_RIGHT, _LEFT = (-1.0, 0.0, 0.0), (1.0, 0.0, 0.0)


def _rgb(png: bytes) -> np.ndarray:
    import io

    from PIL import Image

    return np.asarray(Image.open(io.BytesIO(png)).convert("RGB"))


def _slice_geom(row_dir, col_dir, rows: int, cols: int, spacing, centre=(0.0, 0.0, 0.0)):
    """A slice of ``rows`` x ``cols`` voxels of ``spacing`` (between rows, between columns) whose
    middle voxel is at ``centre``."""
    from tmjmri.report.keyimage import SliceGeometry

    row_dir, col_dir = np.asarray(row_dir, float), np.asarray(col_dir, float)
    ipp = np.asarray(centre, float) - row_dir * spacing[1] * (cols - 1) / 2 - col_dir * spacing[0] * (rows - 1) / 2
    return SliceGeometry(ipp=ipp, row_dir=row_dir, col_dir=col_dir, spacing=tuple(spacing), plane_tolerance_mm=1.5)


def _letter_in(im: np.ndarray, x0: int, x1: int, y0: int, y1: int) -> str:
    """The letter of the image's 5 x 7 font (scale 2, white) drawn inside the window, read back
    from its pixels; "?" when none is."""
    from tmjmri.report.keyimage import _GLYPHS

    white = np.all(im[y0:y1, x0:x1] == 255, axis=2)
    ys, xs = np.nonzero(white)
    if not len(xs):
        return "?"
    block = white[ys.min():ys.max() + 1, xs.min():xs.max() + 1][::2, ::2]      # one pixel per cell of the font
    for ch, g in _GLYPHS.items():
        cells = np.array([[g[r * 5 + c] == "#" for c in range(5)] for r in range(7)])
        if cells.any():
            rr, cc = np.nonzero(cells)
            if np.array_equal(cells[rr.min():rr.max() + 1, cc.min():cc.max() + 1], block):
                return ch
    return "?"


def _edge_letters(png: bytes) -> dict[str, str]:
    im = _rgb(png)
    h, w = im.shape[:2]
    return {"left": _letter_in(im, 0, 30, h // 2 - 15, h // 2 + 15),
            "right": _letter_in(im, w - 30, w, h // 2 - 15, h // 2 + 15),
            "top": _letter_in(im, w // 2 - 15, w // 2 + 15, 0, 30),
            "bottom": _letter_in(im, w // 2 - 15, w // 2 + 15, h - 30, h)}


@pytest.mark.parametrize("row_dir, col_dir", [
    (_ANT, _INF), (_INF, _ANT), (_POST, _SUP),                         # sagittal: plain, transposed, both flipped
    (_LEFT, _INF), (_RIGHT, _SUP), (_INF, _LEFT),                      # coronal
    (_LEFT, _POST), (_POST, _RIGHT),                                   # axial
])
def test_the_letters_at_the_edges_name_where_the_patient_is(row_dir, col_dir):
    """D-07: the patient letters at the edges were held by no test (coronal, axial) or only by the
    stored examples (sagittal), yet they are side information on the picture (prompt section 5).
    For every way a slice is stored, a point toward each patient direction of its plane is shown
    on the edge whose letter, read back from the pixels, names that direction."""
    from test_key_images import _bright_centroid
    from tmjmri.report.keyimage import render_key_image

    n = 101
    geom = _slice_geom(row_dir, col_dir, n, n, (0.5, 0.5))
    letters = _edge_letters(render_key_image(np.full((n, n), 300.0), geom, None, "R").png)
    pairs = {"sagittal": ((_ANT, "A", "P"), (_SUP, "S", "I")), "coronal": ((_RIGHT, "R", "L"), (_SUP, "S", "I")),
             "axial": ((_RIGHT, "R", "L"), (_ANT, "A", "P"))}[geom.plane]
    opposite = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}
    for direction, toward, away in pairs:
        a = np.full((n, n), 300.0)
        r, c, _ = geom.to_pixel(12.0 * np.asarray(direction))
        a[int(round(r)), int(round(c))] = 4000.0
        x, y, w, h = _bright_centroid(render_key_image(a, geom, None, "R").png)
        if abs(x - w / 2) > abs(y - h / 2):
            edge = "left" if x < w / 2 else "right"
        else:
            edge = "top" if y < h / 2 else "bottom"
        assert (letters[edge], letters[opposite[edge]]) == (toward, away), (geom.plane, edge, letters)


@pytest.mark.parametrize("spacing", [(0.5, 0.5), (0.6, 0.5), (0.5, 0.6), (0.3, 0.45)])
@pytest.mark.parametrize("row_dir, col_dir", [(_ANT, _INF), (_INF, _ANT), (_POST, _SUP), (_SUP, _POST)])
def test_the_scale_bar_is_ten_millimetres_on_every_slice(spacing, row_dir, col_dir):
    """D-07 and D-05: the 10 mm bar was held only by the stored examples, and the millimetres of a
    displayed pixel (which size the bar and the crop) follow the slice's transpose with no test
    on non-square pixels. Measured in the pixels: 10 mm within 0.5 mm, plain or transposed."""
    from tmjmri.report.keyimage import render_key_image

    n = 200
    geom = _slice_geom(row_dir, col_dir, n, n, spacing)
    im = _rgb(render_key_image(np.full((n, n), 300.0), geom, None, "R").png)
    h, w = im.shape[:2]
    white = np.all(im == 255, axis=2)
    longest = 0
    for y in range(h - 20, h):                                  # the bar is a white run along the bottom edge
        run = 0
        for x in range(w):
            run = run + 1 if white[y, x] else 0
            longest = max(longest, run)
    sx = w / n                                                  # screen pixels per displayed voxel, horizontally
    mm_h = spacing[1] if abs(row_dir[1]) > 0.5 else spacing[0]  # the screen's horizontal is posterior (sagittal)
    bar_mm = (longest + 2) / sx * mm_h                          # + the 1 px outline at both ends
    assert bar_mm == pytest.approx(10.0, abs=0.5)


def test_the_window_is_the_1st_to_99th_percentile_of_the_slice():
    """D-07: the grey levels span the 1st to 99th percentile of the shown crop (ADR-0023,
    decision 1) - held only by the stored examples. One voxel far above and one far below the
    rest do not wash the slice out: its two halves are shown black and white."""
    from tmjmri.report.keyimage import render_key_image

    n = 101
    a = np.zeros((n, n))
    a[:, 51:] = 1000.0
    a[10, 10], a[90, 90] = 1e6, -1e6
    im = _rgb(render_key_image(a, _slice_geom(_ANT, _INF, n, n, (0.5, 0.5)), None, "R").png)
    h, w = im.shape[:2]
    assert sorted([int(im[h // 2, int(0.35 * w), 0]), int(im[h // 2, int(0.65 * w), 0])]) == [0, 255]


def test_the_caption_of_a_key_image_names_its_series_and_slice():
    """D-07: the alternative text and the caption of each key image name the series and the
    slice it comes from (ADR-0023, decision 11) - held only by the stored examples."""
    import base64
    import html
    import re

    from test_key_images import EXAMPLE, IMAGES
    from tmjmri.report import report_html
    from tmjmri.report.keyimage import png_content_sha256

    page = report_html(EXAMPLE, "en", images=IMAGES)
    figures = re.findall(r'<figure class="key"><img src="data:image/png;base64,([^"]+)" alt="([^"]*)">', page)
    alt_by_pixels = {png_content_sha256(base64.b64decode(data)): html.unescape(alt) for data, alt in figures}

    def items(node):
        if isinstance(node, dict):
            if node.get("image_ref"):
                yield node
            for v in node.values():
                yield from items(v)
        elif isinstance(node, list):
            for v in node:
                yield from items(v)

    shown = list(items(EXAMPLE["joints"]))
    assert len(shown) == len(figures) == 4
    for ev in shown:
        alt = alt_by_pixels[Path(ev["image_ref"]).stem]
        assert f"series {ev['series_ref']}" in alt and f"slice {ev['slice_index']}" in alt


def test_a_bilateral_series_with_non_square_pixels_picks_the_slab_of_its_slice():
    """D-05: the centre of a slice - which picks the slab, and so the side, in a series that holds
    both joints - comes from the slice's own pixel size; with the two values swapped no test
    failed. An oblique slice of 0.3 x 0.9 mm pixels lies in the right slab; swapped, its centre
    would move about 60 mm toward the left one."""
    from tmjmri.report.keyimage import SideConflict, _slice_centre, check_side

    rows, cols = 100, 400
    row_dir = (-0.5, float(np.sqrt(3.0) / 2.0), 0.0)            # 30 degrees oblique
    geom = _slice_geom(row_dir, _INF, rows, cols, (0.3, 0.9), centre=(-50.0, 0.0, 0.0))
    centre = _slice_centre((rows, cols), geom)
    assert centre == pytest.approx([-50.0, 0.0, 0.0])
    assert geom.to_pixel(centre) == pytest.approx(((rows - 1) / 2, (cols - 1) / 2, 0.0))
    slabs = [{"side": "R", "n_slices": 5, "center_lps_mm": [-50.0, 0.0, 0.0]},
             {"side": "L", "n_slices": 5, "center_lps_mm": [50.0, 0.0, 0.0]}]
    series = {"side": {"value": "bilateral", "conflict": False}, "subseries": slabs,
              "plane": {"label": "oblique_sagittal"}, "qc": {"flags": []}}
    check_side(series, "R", (rows, cols), geom)
    with pytest.raises(SideConflict, match="lies in the R slab"):
        check_side(series, "L", (rows, cols), geom)


def test_a_model_card_with_no_outputs_is_refused(tmp_path):
    """A-14: ``outputs`` must name at least one output family - an empty list would pass the
    safety gate by naming no disc output; with ``minItems`` removed no test failed."""
    from tmjmri.datasets.integrity import DatasetIntegrityError, dataset_reference, verify_model_card

    res = _joint_label_dataset_1118(tmp_path)
    ref = dataset_reference(res.out_dir, ["train", "external_test"])
    card = {"schema_version": "0.3.0", "model": {"name": "disc_position", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": [ref],
            "intended_use": "research_use_only", "outputs": []}
    with pytest.raises(DatasetIntegrityError, match="schema"):
        verify_model_card(card, [res.out_dir])


def _joint_label_dataset_1118(tmp_path):
    from test_audit_1118 import _joint_label_dataset

    return _joint_label_dataset(tmp_path, 59, "consensus")


def _stack_at(folder: Path, xs, photometric: str = "MONOCHROME2", slope=None, preamble: bool = True,
              n: int = 64) -> list[Path]:
    """SYNTHETIC classic sagittal MR images, n x n voxels of 0.5 mm from y = z = 8 mm, at the given
    positions along the normal (x); pixels 100 + their order."""
    import pydicom
    from pydicom.uid import generate_uid
    from test_key_images import SAG, _dataset

    folder.mkdir(parents=True, exist_ok=True)
    uid, paths = generate_uid(), []
    for k, x in enumerate(xs):
        ds = _dataset("1.2.840.10008.5.1.4.1.1.4")
        ds.SeriesInstanceUID, ds.InstanceNumber, ds.PhotometricInterpretation = uid, k + 1, photometric
        ds.ImageOrientationPatient, ds.ImagePositionPatient = SAG, [float(x), 8.0, 8.0]
        ds.PixelSpacing, ds.SliceThickness, ds.Rows, ds.Columns = [0.5, 0.5], 1.0, n, n
        if slope is not None:
            ds.RescaleSlope, ds.RescaleIntercept = slope, "0"
        ds.PixelData = np.full((n, n), 100 + k, dtype=np.uint16).tobytes()
        p = folder / f"f{k}.dcm"
        pydicom.dcmwrite(p, ds, enforce_file_format=True)
        if not preamble:                              # as some exporters write: no preamble, no "DICM"
            p.write_bytes(p.read_bytes()[132:])
        paths.append(p)
    return paths


def test_the_plane_tolerance_is_half_the_gap_to_the_nearer_neighbour(tmp_path):
    """D-09: in a stack of 1 mm steps then 5 mm steps every slice got half the MEDIAN gap
    (2.5 mm), so a point measured nearer another slice was drawn on the slice at 1 mm. The
    tolerance is half the gap to the slice's own nearer neighbour (ADR-0023, decision 4)."""
    from tmjmri.report.keyimage import dicom_stack_slice, render_key_image

    paths = _stack_at(tmp_path, [0.0, 1.0, 6.0, 11.0, 16.0, 21.0])
    assert [dicom_stack_slice(paths, i).geom.plane_tolerance_mm for i in range(6)] == pytest.approx(
        [0.5, 0.5, 2.5, 2.5, 2.5, 2.5])
    sl = dicom_stack_slice(paths, 1)
    off = {"points": [{"name": "fossa_roof", "lps_mm": [3.0, -8.0, -8.0]}]}        # 2 mm off the slice at 1 mm
    on = {"points": [{"name": "fossa_roof", "lps_mm": [1.4, -8.0, -8.0]}]}
    assert render_key_image(sl.pixels, sl.geom, off, "R").not_drawn == [("fossa_roof", "off_slice")]
    assert render_key_image(sl.pixels, sl.geom, on, "R").drawn == ["fossa_roof"]


def test_a_series_the_inventory_finds_repeating_its_positions_gives_no_key_image(tmp_path):
    """D-10: key images called slices 0.01 mm apart different, the inventory merges them up to
    0.1 mm: a repeat 0.05 mm off was a repeated acquisition for the inventory but a longer stack
    for key-images, and an image was made. A series the inventory flags is refused (exit 1)."""
    import pydicom
    from pydicom.uid import generate_uid
    from test_key_images import _study
    from tmjmri.report.keyimage import KeyImageError, check_series

    with pytest.raises(KeyImageError, match="repeats slice positions"):
        check_series({"series_ref": "se_x", "sop_class": "mr", "is_localizer": False,
                      "qc": {"flags": ["repeated_positions"]}}, [])
    root, f, _ = _study(tmp_path)
    central = root / "series_003" / "s003_0003.dcm"
    ds = pydicom.dcmread(central)
    ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    ds.ImagePositionPatient = [float(ds.ImagePositionPatient[0]) + 0.05] + [float(v) for v in ds.ImagePositionPatient[1:]]
    ds.save_as(root / "series_003" / "s003_0003b.dcm", enforce_file_format=True)
    src = tmp_path / "f.json"
    src.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8")
    rc, err = _cli(["key-images", str(src), str(root), "--salt", "synthetic-salt", "--out", str(tmp_path / "out")])
    assert rc == 1 and "repeats slice positions" in err and not (tmp_path / "out").exists()


def test_an_element_is_named_with_the_reason_it_is_not_drawn():
    """D-12: an element inside the slice but outside the joint box was called «outside the
    image», and one on a slice whose tolerance nobody knows «off the slice»: the operator read
    a wrong reason."""
    from test_key_images import FRONT, DOWN, _slice
    from tmjmri.report.keyimage import SliceGeometry, render_key_image

    a, geom = _slice(FRONT, DOWN, n=256, px=0.5)                      # 128 mm of 0.5 mm voxels
    box = [{"name": "condyle_centre", "lps_mm": [0.0, 0.0, 0.0]}]      # anchors the 50 mm joint box
    in_slice = render_key_image(a, geom, {"points": box + [{"name": "fossa_roof", "lps_mm": [0.0, -40.0, 0.0]}]}, "R")
    beyond = render_key_image(a, geom, {"points": box + [{"name": "fossa_roof", "lps_mm": [0.0, -90.0, 0.0]}]}, "R")
    assert in_slice.not_drawn == [("fossa_roof", "outside_crop")] and beyond.not_drawn == [("fossa_roof", "outside_image")]
    unknown = SliceGeometry(geom.ipp, geom.row_dir, geom.col_dir, geom.spacing, None)
    assert render_key_image(a, unknown, {"points": box}, "R").not_drawn == [("condyle_centre", "plane_tolerance_unknown")]


def test_a_slice_index_is_a_whole_number(tmp_path):
    """D-12: an index 2.0 (valid for the schema) ended key-images with a traceback; it names slice
    2, and what is not a whole number names no slice."""
    from tmjmri.report.keyimage import KeyImageError, dicom_stack_slice

    paths = _stack_at(tmp_path, [0.0, 3.0, 6.0, 9.0, 12.0])
    assert dicom_stack_slice(paths, 2.0).pixels[0, 0] == 102
    for bad in (2.5, True, "2", float("nan")):
        with pytest.raises(KeyImageError, match="not a whole number"):
            dicom_stack_slice(paths, bad)


def test_a_file_without_preamble_is_read_as_the_inventory_reads_it(tmp_path):
    """D-12: a file without its 128-byte preamble, which the inventory reads, ended key-images
    with a traceback - and the burned-in text check skipped it as unreadable. Both read it."""
    import pydicom
    from tmjmri.report.keyimage import KeyImageError, check_series, dicom_stack_slice

    paths = _stack_at(tmp_path / "a", [0.0, 3.0, 6.0], preamble=False)
    assert dicom_stack_slice(paths, 1).pixels[0, 0] == 101
    marked = _stack_at(tmp_path / "b", [0.0, 3.0, 6.0])
    ds = pydicom.dcmread(marked[1])
    ds.BurnedInAnnotation = "YES"
    ds.save_as(marked[1], enforce_file_format=True)
    marked[1].write_bytes(marked[1].read_bytes()[132:])
    with pytest.raises(KeyImageError, match="burned into its pixels"):
        check_series({"series_ref": "se_x", "sop_class": "mr", "is_localizer": False, "qc": {"flags": []}}, marked)


def test_a_missing_library_is_an_installation_error_with_its_own_code(tmp_path, monkeypatch):
    """D-12: without Pillow key-images ended with a traceback and exit 1, the code of invalid
    findings. A library that is not installed is named, exit 3 (as dcm2niix for convert)."""
    import sys

    from test_key_images import _study

    root, f, _ = _study(tmp_path)
    src = tmp_path / "f.json"
    src.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setitem(sys.modules, "PIL", None)                     # import PIL now raises ImportError
    rc, err = _cli(["key-images", str(src), str(root), "--salt", "synthetic-salt", "--out", str(tmp_path / "out")])
    assert rc == 3 and "not installed (PIL)" in err and "Traceback" not in err and not (tmp_path / "out").exists()


@pytest.mark.filterwarnings("ignore:Invalid value for VR DS")      # the «NaN» written on purpose
def test_a_slice_that_shows_nothing_or_no_grey_levels_is_refused(tmp_path):
    """D-13: a RescaleSlope «NaN» gave a black key image with its badge (exit 0), and a PALETTE
    COLOR slice showed its palette indices as grey levels. Neither is shown."""
    from test_key_images import FRONT, DOWN, _slice
    from tmjmri.report.keyimage import KeyImageError, dicom_stack_slice, render_key_image

    a, geom = _slice(FRONT, DOWN)
    a[3, 3] = np.nan
    with pytest.raises(KeyImageError, match="not finite numbers"):
        render_key_image(a, geom, None, "R")
    nan_slope = dicom_stack_slice(_stack_at(tmp_path / "a", [0.0, 3.0, 6.0], slope="NaN"), 1)
    with pytest.raises(KeyImageError, match="not finite numbers"):
        render_key_image(nan_slope.pixels, nan_slope.geom, None, "R")
    with pytest.raises(KeyImageError, match="not a greyscale image .PhotometricInterpretation PALETTE COLOR"):
        dicom_stack_slice(_stack_at(tmp_path / "b", [0.0, 3.0, 6.0], photometric="PALETTE COLOR"), 1)


def test_an_element_under_a_label_is_named_and_not_drawn():
    """D-14: a landmark in a corner was reported drawn although the side badge covered it (0 of
    its pixels visible). The labels are drawn over the image, so an element they would cover is
    named and not drawn - and key-images makes no such image (ADR-0023, decision 4)."""
    from tmjmri.report.keyimage import render_key_image

    n = 101
    geom = _slice_geom(_ANT, _INF, n, n, (0.5, 0.5))

    def at(row, col):                                  # the patient point of a stored voxel
        return list(geom.ipp + geom.row_dir * geom.spacing[1] * col + geom.col_dir * geom.spacing[0] * row)

    corner = at(3, n - 1 - 3)                          # shown 3 voxels from the top-left corner (face to the left)
    middle = at(50, 50)
    a = np.full((n, n), 300.0)
    img = render_key_image(a, geom, {"points": [{"name": "fossa_roof", "lps_mm": corner},
                                                {"name": "condyle_centre", "lps_mm": middle}]}, "R")
    assert img.not_drawn == [("fossa_roof", "under_label")] and img.drawn == ["condyle_centre"]
    line = {"lines": [{"name": "pb_line", "from_lps_mm": at(50, 50), "to_lps_mm": at(n - 2, 50)}]}   # down to the letter I
    assert render_key_image(a, geom, line, "R").not_drawn == [("pb_line", "under_label")]


def test_the_notice_on_the_display_convention_stands_above_the_images():
    """D-15: ADR-0023 (decision 11) puts the notice on the display convention above the items;
    it stood below them, after the images."""
    import re

    from test_key_images import EXAMPLE, IMAGES
    from tmjmri.report import load_glossary, report_html
    from tmjmri.report.review_page import build_review_page

    for lang in ("uk", "en"):
        notice = getattr(load_glossary().get("ui.image_convention"), lang).replace("'", "&#x27;")
        for page in (report_html(EXAMPLE, lang, images=IMAGES), build_review_page(EXAMPLE, lang, images=IMAGES)):
            marks = [m.group(0) for m in re.finditer(re.escape(notice) + '|<figure class="key">', page)]
            assert marks and marks[0] == notice
            assert "".join("N" if m == notice else "F" for m in marks) == "NFFNFF"


def _reviewed(tmp_path: Path) -> Path:
    """The SYNTHETIC example findings with a review applied (the page opened): out/ holds the
    reviewed findings with their report text, and the audit log."""
    from test_key_images import EXAMPLE
    from tmjmri.report import findings_digest
    from tmjmri.report.review import apply_review

    doc = {"kind": "tmj_review", "format": "0.1.0", "findings_sha256": findings_digest(EXAMPLE),
           "pseudo_id": EXAMPLE["study"]["pseudo_id"], "events": [{"seq": 1, "at": "2026-11-13T00:00:00Z",
                                                                  "type": "opened"}]}
    apply_review(EXAMPLE, doc, tmp_path / "out")
    return tmp_path / "out" / "tmj_findings.json"


def test_review_verify_compares_the_stored_report_text_with_the_findings(tmp_path):
    """C-09: the findings' digest leaves the report text out, so a text edited by hand (a degree
    of effusion changed in one language) passed validate and review-verify. review-verify now
    renders it again and refuses a text that says something else (exit 5)."""
    path = _reviewed(tmp_path)
    assert _cli(["review-verify", str(path)])[0] == 0
    doc = json.loads(path.read_text(encoding="utf-8"))
    for lang in ("uk", "en"):
        edited = json.loads(json.dumps(doc))
        text = edited["report_text"][lang]
        edited["report_text"][lang] = text.replace("SYNTH", "SYNTX", 1)
        assert edited["report_text"][lang] != text
        path.write_text(json.dumps(edited, ensure_ascii=False), encoding="utf-8")
        rc, err = _cli(["review-verify", str(path)])
        assert rc == 5 and f"stored report_text ({lang})" in err
    doc["report_text"] = {"uk": None, "en": None}                      # not written yet: nothing to compare
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    assert _cli(["review-verify", str(path)])[0] == 0


def test_the_trace_of_a_withheld_djd_grade_names_what_withheld_it():
    """C-12: a DJD grade withheld because the most severe finding is seen in one orientation only
    had a trace whose inputs did not name that input (ADR-0021: the trace names inputs -> output)."""
    from dataclasses import replace

    from tmjmri import assemble as A
    from tmjmri import examples as EX
    from tmjmri.rules import load_rules

    def trace(findings):
        j = replace(EX.synthetic_ddwor_left(), modality="CBCT", osseous_findings=findings)
        t = [r for r in A.assemble_joint(j, load_rules())["osseous"]["rule_trace"] if r.get("rule_id") == "djd_grade"]
        return t[0]["inputs"], t[0]["outputs"]

    one_view = {"type": "osteophyte", "location": "condyle", "size_mm": 3.0, "visible_in_two_orientations": False,
                "merged_with_erosion": False, "evidence_ref": None}
    inputs, outputs = trace([one_view])
    assert outputs == {"grade": "none"} and inputs["most_severe_in_two_orientations"] == "no"
    inputs, outputs = trace([{**one_view, "visible_in_two_orientations": True}])
    assert outputs == {"grade": "2"} and inputs["most_severe_in_two_orientations"] == "yes"
    inputs, outputs = trace([{**one_view, "size_mm": None}])
    assert outputs == {"grade": "none"} and inputs["sizes_missing"] == "1"


def test_an_application_interrupted_between_the_log_and_its_files_completes_when_run_again(tmp_path, monkeypatch):
    """C-19: a failure after the audit log was appended and before the findings were written left
    a log whose last application had no result anywhere; running the command again said «apply
    the review to the findings that log ends with» (they existed nowhere). The same command run
    again now writes the files the log describes and appends nothing."""
    from test_key_images import EXAMPLE
    from tmjmri.report import findings_digest
    from tmjmri.report import review as RV

    src = tmp_path / "f.json"
    src.write_text(json.dumps(EXAMPLE, ensure_ascii=False), encoding="utf-8")
    review = tmp_path / "review.json"
    review.write_text(json.dumps({"kind": "tmj_review", "format": "0.1.0", "findings_sha256": findings_digest(EXAMPLE),
                                  "pseudo_id": EXAMPLE["study"]["pseudo_id"],
                                  "events": [{"seq": 1, "at": "2026-11-13T00:00:00Z", "type": "opened"}]}),
                      encoding="utf-8")
    out = tmp_path / "out"
    real_write = RV._write

    def failing(path, text):
        raise OSError("the disk is full")                    # after the log, before the first file

    monkeypatch.setattr(RV, "_write", failing)
    rc, _ = _cli(["review-apply", str(src), str(review), "--out", str(out)])
    assert rc == 1 and not (out / "tmj_findings.json").exists()
    log = (out / "audit-log.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(log[-1])["event"]["type"] == "applied"
    monkeypatch.setattr(RV, "_write", real_write)
    # another review of the same findings, as long, is not the interrupted application: refused
    second = tmp_path / "second.json"
    doc = json.loads(review.read_text(encoding="utf-8"))
    doc["events"][0]["at"] = "2026-11-13T00:00:01Z"
    second.write_text(json.dumps(doc), encoding="utf-8")
    rc, _ = _cli(["review-apply", str(src), str(second), "--out", str(out)])
    assert rc == 5 and not (out / "tmj_findings.json").exists()
    rc, _ = _cli(["review-apply", str(src), str(review), "--out", str(out)])
    assert rc == 0 and (out / "audit-log.jsonl").read_text(encoding="utf-8").splitlines() == log   # nothing appended
    assert _cli(["review-verify", str(out / "tmj_findings.json")])[0] == 0
    assert (out / "tmj_flags.json").exists()
    (out / "tmj_flags.json").unlink()                         # interrupted after the findings, before the flags
    assert _cli(["review-apply", str(src), str(review), "--out", str(out)])[0] == 0 and (out / "tmj_flags.json").exists()
    rc, err = _cli(["review-apply", str(src), str(review), "--out", str(out)])     # all written: a second application
    assert rc == 5 and "already holds a review history" in err
    # another review of the same findings is not «the same application»: refused, nothing written
    from test_review import every_item
    from test_review import review as full_review

    other = tmp_path / "other.json"
    other.write_text(json.dumps(full_review(EXAMPLE, *every_item(EXAMPLE))), encoding="utf-8")
    before = (out / "tmj_findings.json").read_bytes()
    rc, err = _cli(["review-apply", str(src), str(other), "--out", str(out)])
    assert rc == 5 and (out / "tmj_findings.json").read_bytes() == before
    assert (out / "audit-log.jsonl").read_text(encoding="utf-8").splitlines() == log


def _broken_spacing_cohort(src: Path) -> None:
    """The SYNTHETIC two-patient DICOM cohort of test_datasets, one coronal series of each patient
    with a pixel size of 0\\0 and of -0.5\\-0.5."""
    import pydicom
    from test_datasets import _dicom_cohort

    _dicom_cohort(src)
    for pid, series, value in (("SYNTH0001", "series_004", [0.0, 0.0]), ("SYNTH0002", "series_008", [-0.5, -0.5])):
        for f in sorted((src / pid / series).glob("*.dcm")):
            ds = pydicom.dcmread(f)
            ds.PixelSpacing = value
            ds.save_as(f, enforce_file_format=True)


@pytest.mark.parametrize("convert", [False, pytest.param(True, marks=pytest.mark.skipif(
    __import__("shutil").which("dcm2niix") is None, reason="dcm2niix not installed"))])
def test_a_series_with_a_pixel_size_of_zero_or_below_is_excluded_by_name(tmp_path, convert):
    """A-10: only a missing PixelSpacing excluded a series; one series of 0\\0 ended the whole
    DICOM import (exit 7, nothing written) and a negative one was kept with the converter's
    absolute value. Both are unknown: the series is excluded by name, the cohort imported."""
    from test_datasets import _dicom_manifest

    src = tmp_path / "src"
    _broken_spacing_cohort(src)
    res = import_dataset(_dicom_manifest(tmp_path), src, tmp_path / "out", convert=convert, **_prov(tmp_path, src))
    assert {"reason": "pixel_spacing_unknown", "count": 2} in res.card["exclusions"]
    assert res.card["counts"]["subjects"] == 2


def test_a_matrix_in_the_tags_is_a_whole_number_or_a_mismatch():
    """A-12: ReconMatrixPE «Infinity» in a tag JSON ended the import with an error, and 48.7
    was truncated to 48 and matched. A count of pixels is a finite whole number, else the
    tags do not vouch for the size."""
    from test_decisions_1108 import _tags_case

    tags, aff, shape, header = _tags_case()
    d2n = {"Modality": "MR", "ImageType": ["ORIGINAL", "PRIMARY", "M", "ND", "MAGNITUDE"],
           "ImageOrientationPatientDICOM": [round(v, 6) for v in tags["ImageOrientationPatient"]],
           "SpacingBetweenSlices": 3.3, "ReconMatrixPE": 48, "PhaseEncodingAxis": "j"}     # the file has 48 along j
    assert C.nifti_scale_from_tags({**d2n, "ReconMatrixPE": 48.0}, aff, shape, True, header)["trusted"]
    for bad in (float("inf"), 48.7, "48.7", True):
        assert C.nifti_scale_from_tags({**d2n, "ReconMatrixPE": bad}, aff, shape, True, header)["reasons"] == [
            "recon_matrix_pe_mismatch"], bad
    assert C.nifti_scale_from_tags({**tags, "Rows": 48.0}, aff, shape, True, header)["trusted"]
    for bad in (float("inf"), 48.4):
        assert C.nifti_scale_from_tags({**tags, "Rows": bad}, aff, shape, True, header)["reasons"] == [
            "matrix_mismatch"], bad


def test_a_declared_size_that_leaves_no_pixel_on_the_model_grid_is_refused(tmp_path):
    """B-09: a declared 2D size of 0.004 mm on a 64 x 48 matrix wrote an image of 0 rows on the
    0.4 mm model grid and kept it. Such an image is excluded by name."""
    import yaml
    from test_datasets import _image2d_cohort, _image2d_manifest

    src = tmp_path / "src"
    _image2d_cohort(src)                                                   # 64 x 48 PNGs
    data = yaml.safe_load(_image2d_manifest(tmp_path, "tiny", access="dua").read_text())
    data["orientation_2d"].update(pixel_spacing_mm=0.004, image_matrix=[64, 48])
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 0
    assert {"reason": "declared_pixel_size_gives_an_empty_image", "count": 12} in res.card["exclusions"]
    assert not list((tmp_path / "out").rglob("*.nii.gz"))


def test_a_size_within_1_percent_of_the_grid_is_on_it():
    """A-12, B-09: 0.404 mm (exactly 1 % above 0.4 mm) was resampled although «within 1 %», the
    binary rounding of 0.404 - 0.4 lying just above 0.004, and below 0.4 mm the 1 % was taken of
    the smaller size. The register (assumption 35): within 1 % of 0.4 mm, so 0.396 to 0.404 mm."""
    from tmjmri.datasets.sources import grid_raster

    for size in (0.396, 0.4, 0.404):
        assert grid_raster(64, 48, (size, size)) == (64, 48), size
    assert grid_raster(64, 48, (0.405, 0.405)) == (65, 49)
    assert grid_raster(64, 48, (0.395, 0.404)) == (63, 48)
