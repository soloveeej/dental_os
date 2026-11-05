"""Decisions of 2026-11-05 (answers to the questions of ADR-0011). SYNTHETIC data only."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from test_datasets import _image2d_cohort, _image2d_manifest, _manifest, _prov, _write_manifest
from tmjmri.datasets import cloud as CL
from tmjmri.datasets import importer as IM
from tmjmri.datasets.imageio import load_nifti, save_nifti
from tmjmri.datasets.importer import import_dataset
from tmjmri.datasets.integrity import DatasetIntegrityError, dataset_reference, verify_model_card
from tmjmri.deid import crop as CR
from tmjmri.deid import face as F
from tmjmri import validation as V


# ------------------------------------------------------------------ item 1: the joint box
def test_box_centre_is_on_the_temporal_bone_between_fossa_and_eminence():
    fossa, base = np.array([-50.0, 0.0, 8.0]), np.array([-50.0, -12.0, 0.0])
    anchor = CR.temporal_anchor(fossa, base)
    assert anchor == pytest.approx([-50.0, -6.0, 4.0])
    box = CR.joint_box(anchor)
    closed_condyle, open_condyle = np.array([-50.0, 0.0, 0.0]), np.array([-50.0, -14.0, -4.0])
    head = 6.0                                    # a condylar head of 6 mm radius around each centre
    for c in (closed_condyle, open_condyle):      # both positions fit with the head inside the box
        assert box.contains(c - head) and box.contains(c + head)


def test_box_inside_the_volume_is_checked_in_plane_for_a_2d_series():
    # 8 sagittal slices of 3 mm (21 mm) cannot hold a 40 mm left-right box: in 3D this fails,
    # for a 2D series only the plane counts (decision 2026-11-05, item 1)
    aff = np.array([[0.0, 0.0, 3.0, -60.5], [-0.5, 0.0, 0.0, 30.0], [0.0, -0.5, 0.0, 20.0], [0, 0, 0, 1]])
    shape = (160, 160, 8)                         # 80 mm x 80 mm in plane
    box = CR.joint_box([-50.0, -10.0, -20.0])
    assert not CR.box_inside_volume(box, shape, aff, "3D")
    assert not CR.box_inside_volume(box, shape, aff, None)                # unknown -> the 3D rule
    assert CR.box_inside_volume(box, shape, aff, "2D")
    far = CR.joint_box([-50.0, -60.0, -20.0])                             # outside in plane too
    assert not CR.box_inside_volume(far, shape, aff, "2D")


def test_the_crop_path_passes_the_acquisition_type(tmp_path, monkeypatch):
    seen = {}

    def fake_localize(data, aff, jt, tpl, taff, cfg, acquisition="3D"):
        seen["acquisition"] = acquisition
        raise RuntimeError("stop here")

    import tmjmri.localize.joints as LJ

    monkeypatch.setattr(LJ, "localize", fake_localize)
    save_nifti(tmp_path / "v.nii.gz", np.zeros((4, 4, 4), np.int16), np.eye(4))
    loc = {"jt": None, "template": None, "template_affine": None, "cfg": None}
    for declared, expected in (({"acquisition": "2D"}, "2D"), ({}, "3D")):    # unknown -> the 3D rule
        it = IM.SRC.Item(item_ref="x", subject_key="k", subject_ref="s", kind="volume", rel_paths=["v.nii.gz"],
                         declared=declared)
        with pytest.raises(RuntimeError, match="stop here"):
            IM._write_joint_crops(it, tmp_path, tmp_path / "out", None, loc)
        assert seen["acquisition"] == expected


def test_dicom_series_carry_their_acquisition_type(tmp_path):
    from test_datasets import _dicom_cohort, _dicom_manifest
    from tmjmri.datasets import sources as SRC
    from tmjmri.datasets.manifest import load_manifest

    src = tmp_path / "src"
    _dicom_cohort(src)                            # synthetic series are written as MRAcquisitionType 2D
    items, _, _ = SRC.discover_dicom(src, load_manifest(_dicom_manifest(tmp_path)), "salt")
    kept = [it for it in items if not it.excluded]
    assert kept and {it.attrs["acquisition"] for it in kept} == {"2D"}
    side = IM._tech_sidecar(kept[0], load_manifest(_dicom_manifest(tmp_path)), None)
    assert side["MRAcquisitionType"] == "2D"


# ------------------------------------------------------------------ item 2: no cut crosses a joint box
def test_the_cut_plane_is_measured_from_the_most_anterior_joint():
    # a rotated head: the left joint 25 mm behind the right one. With the mean of the two the
    # plane would lie 22.5 mm in front of the right joint, inside its box; now it is 35 mm
    ref = F.JointReference({"R": np.array([-50.0, 0.0, -20.0]), "L": np.array([50.0, 25.0, -20.0])})
    assert ref.y == 0.0
    aff = np.eye(4)
    aff[:3, 3] = [-80.0, -100.0, -60.0]
    vol = np.ones((160, 200, 120), dtype=np.int16)
    out, n = F.deface(vol, aff, ref)
    ys = aff[1, 3] + np.arange(200)
    assert not out[:, ys < -35.0, :].any() and out[:, ys >= -35.0, :].all() and n > 0
    for box in ref.boxes():                       # every joint box stays whole
        assert box.lo[1] >= -35.0


def test_a_cut_that_would_cross_a_joint_box_is_refused_and_the_volume_excluded(tmp_path, monkeypatch):
    ref = F.JointReference({"R": np.array([-50.0, 0.0, -20.0])})
    aff = np.eye(4)
    vol = np.ones((10, 10, 10), dtype=np.int16)
    forward = CR.joint_box([-50.0, -15.0, -20.0])                         # a box reaching 40 mm forward
    with pytest.raises(F.CutCrossesJointBox):
        F.deface(vol, aff, ref, boxes=[forward])
    with pytest.raises(F.CutCrossesJointBox):
        F.deface(vol, aff, ref, cut_mm=20.0)                               # a plane inside the box

    def refuse(*a, **k):
        raise F.CutCrossesJointBox("x")

    monkeypatch.setattr(F, "deface", refuse)
    head = np.ones((160, 200, 120), dtype=np.int16)
    big = np.eye(4)
    big[:3, 3] = [-80.0, -100.0, -60.0]
    save_nifti(tmp_path / "h.nii.gz", head, big)
    both = F.JointReference({"R": np.array([-50.0, 10.0, -20.0]), "L": np.array([50.0, 10.0, -20.0])})
    info = IM._face_one(tmp_path / "h.nii.gz", both, "check", 3)
    assert (info["action"], info["reason"]) == ("exclude", "face_cut_would_cross_joint_box")


# ------------------------------------------------------------------ item 3: 2D without a pixel size
def test_condyle_width_is_measured_row_by_row():
    m = np.zeros((40, 60), dtype=bool)
    m[10:14, 20:30] = True                        # 10 px wide
    m[14:20, 22:41] = True                        # 19 px wide
    assert F.condyle_ap_width_px(m) == 19
    assert F.condyle_ap_width_px(np.zeros((5, 5), bool)) is None


def test_unpublished_2d_without_pixel_size_needs_a_scale_estimate(monkeypatch):
    shape, aff = (256, 256, 1), np.eye(4)
    kw = dict(n_dims_image=2, spacing_known=False)
    assert F.face_risk(shape, aff, None, published=True, **kw)["risk"] == "no"
    assert F.face_risk(shape, aff, None, **kw)["basis"] == "fov_unknown_scale_reference_pending"
    monkeypatch.setattr(F, "CONDYLE_AP_REFERENCE_MM", 10.0)                # a test value, not a norm
    assert F.face_risk(shape, aff, None, **kw)["basis"] == "fov_unknown_no_condyle_measure"
    ok = F.face_risk(shape, aff, None, condyle_ap_px=20, **kw)            # 0.5 mm/px -> 128 mm
    assert (ok["risk"], ok["basis"]) == ("no", "single_2d_slice_estimated_fov")
    wide = F.face_risk(shape, aff, None, condyle_ap_px=16, **kw)          # 0.625 mm/px -> 160 mm > 140
    assert (wide["risk"], wide["basis"]) == ("yes", "estimated_fov_2d")
    assert F.FOV_2D_ESTIMATED_MAX_MM == 140.0


def _masked_2d_cohort(root: Path, condyle_px: int) -> None:
    from PIL import Image

    _image2d_cohort(root)
    for img in sorted(root.glob("p*/*.png")):
        w, h = Image.open(img).size
        m = np.zeros((h, w), dtype=np.uint8)
        m[h // 3: h // 3 + 6, 4: 4 + condyle_px] = 2                       # condyle label
        out = root / "masks" / img.relative_to(root)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(m).save(out)


def _unpublished_2d_manifest(tmp_path: Path, dataset_id: str, masks: bool) -> Path:
    data = yaml.safe_load(_image2d_manifest(tmp_path, dataset_id, access="dua").read_text())
    if masks:
        data["source"]["masks"] = {"path_regex": r"^(p\d{3}/[LR]_(?:closed|open)\.png)$",
                                   "replace": r"masks/\1", "values": {"0": "background", "2": "condyle"}}
    return _write_manifest(tmp_path, data)


def test_unpublished_2d_import_estimates_the_width_from_the_condyle(tmp_path, monkeypatch):
    src = tmp_path / "plain"
    _image2d_cohort(src)
    card = import_dataset(_unpublished_2d_manifest(tmp_path, "unpub", masks=False), src, tmp_path / "o1",
                          **_prov(tmp_path, src)).card
    assert card["counts"]["items_kept"] == 0                               # reference size still pending
    assert {"reason": "face_not_placeable:fov_unknown_scale_reference_pending", "count": 12} in card["exclusions"]
    monkeypatch.setattr(F, "CONDYLE_AP_REFERENCE_MM", 10.0)                # a test value, not a norm
    for px, kept in ((20, 12), (4, 0)):          # 64 px wide images: 32 mm or 160 mm estimated
        src = tmp_path / f"masked{px}"
        _masked_2d_cohort(src, px)
        res = import_dataset(_unpublished_2d_manifest(tmp_path, f"unpub{px}", masks=True), src,
                             tmp_path / f"o{px}", **_prov(tmp_path, src))
        assert res.card["counts"]["items_kept"] == kept
        if kept:
            row = json.loads((res.out_dir / "items.jsonl").read_text().splitlines()[0])
            assert row["face"]["scale"] == {"published": False, "condyle_ap_px": px}
            assert CL._face_problems(res.out_dir) == []                    # the exporter agrees
            # the exporter re-measures the condyle on the written mask, not the recorded width
            mask_rel = next(o for o in row["outputs"] if o.startswith("masks/"))
            data, aff, _ = load_nifti(res.out_dir / mask_rel)
            narrow = np.where(np.asarray(data) == 2, 0, np.asarray(data)).astype(np.uint8)
            narrow[4:8, 16, 0] = 2                                         # 4 px wide -> 160 mm
            save_nifti(res.out_dir / mask_rel, narrow, aff)
            assert CL._face_problems(res.out_dir) == [f"face_risk_2d:{row['outputs'][0]}"]
        else:                                     # a 2D image is never defaced: excluded
            assert {"reason": "face_not_placeable:estimated_fov_2d", "count": 12} in res.card["exclusions"]


def test_exporter_keeps_unmeasured_2d_only_for_published_data(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)
    res = import_dataset(_image2d_manifest(tmp_path, "pub"), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12
    assert "pixel_spacing_unknown_mm_outputs_not_assessable" in res.card["limitations"]
    assert CL._face_problems(res.out_dir, published=True) == []
    assert {p.split(":")[0] for p in CL._face_problems(res.out_dir, published=False)} == {"face_risk_2d"}
    # a record without the scale basis is still checked as unmeasured when the card says so
    items = res.out_dir / "items.jsonl"
    rows = [json.loads(x) for x in items.read_text().splitlines()]
    for r in rows:
        (r.get("face") or {}).pop("scale", None)
    items.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert {p.split(":")[0] for p in CL._face_problems(res.out_dir, spacing_unknown_2d=True)} == {"face_risk_2d"}


# ------------------------------------------------------------------ item 4: the safety metric of stage (а)
def test_the_exact_upper_bound_and_the_2_percent_gate():
    assert V.upper_bound(0, 149) == pytest.approx(1 - 0.05 ** (1 / 149), abs=1e-9)    # rule of three
    assert V.upper_bound(0, 149) <= 0.02 < V.upper_bound(0, 148)
    assert V.upper_bound(5, 100) == pytest.approx(0.1023, abs=2e-4)
    pairs = [("ddwor", "ddwor")] * 300 + [("ddwor", "normal"), ("ddwr", "normal"), ("normal", "normal")]
    m = V.ddwor_missed(pairs)
    assert (m["n_ddwor"], m["n_missed"], m["missed_as"]) == (301, 1, {"normal": 1, "ddwr": 0})
    assert m["passed"] and m["upper_bound_95"] <= 0.02
    bad = V.ddwor_missed([("ddwor", "ddwor")] * 100 + [("ddwor", "ddwr")])
    assert not bad["passed"] and bad["missed_as"]["ddwr"] == 1
    assert not V.ddwor_missed([])["passed"]


def _joint_label_cohort(root: Path, n_external_ddwor: int) -> None:
    """One sagittal NIfTI slab per joint (smooth: nothing for OCR to find) and a joint table:
    centre H2 holds n_external_ddwor DDwoR joints (the external test), centre H1 a few others."""
    from test_datasets import _slab

    rows = [("stem", "diagnosis", "hospital")]
    joints = [(f"E{i:03d}", "R", "ddwor", "H2") for i in range(n_external_ddwor)]
    joints += [("T001", "R", "ddwr", "H1"), ("T001", "L", "ddwor", "H1"), ("T002", "R", "normal", "H1")]
    for pid, side, dx, hosp in joints:
        x = -50.0 if side == "R" else 50.0
        shape, aff = _slab([x, 10.0, -20.0], [1.0 if side == "L" else -1.0, 0.2, 0.0], fov=20.0, n=4, px=1.0)
        ii, jj, kk = np.meshgrid(*(np.arange(n) for n in shape), indexing="ij")
        save_nifti(root / "images" / f"{pid}_{side}.nii.gz", (100 + 2 * ii + jj + kk).astype(np.int16), aff)
        rows.append((f"{pid}_{side}", dx, hosp))
    import csv
    with open(root / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)


def _joint_label_dataset(tmp_path: Path, n_external_ddwor: int):
    src = tmp_path / "src_joint_labels"
    _joint_label_cohort(src, n_external_ddwor)
    data = _manifest("template_nifti_masks", id="disc_external", status="unverified_layout")
    del data["source"]["masks"]
    data["source"]["table"] = {"path": "labels.csv", "key_column": "stem", "item_key": "stem"}
    data["attributes"]["center"] = {"from": "table", "key": "hospital", "map": {"H1": "c1", "H2": "c2"}}
    data["labels"] = {"level": "joint", "reader": "synthetic", "fields": [
        {"name": "disc_diagnosis", "native": {"from": "table", "key": "diagnosis"},
         "map": {"normal": {"disc_closed.summary": "normal"}, "ddwr": {"disc_closed.summary": "ddwr"},
                 "ddwor": {"disc_closed.summary": "ddwor"}}}]}
    data["splits"]["external_test_centers"] = ["c2"]
    return import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))


def test_reference_ddwor_joints_are_counted_once_per_joint():
    recs = [{"level": "joint", "split": "external_test", "subject_ref": "a", "side": "R",
             "mapped": {"disc_closed.summary": "ddwor"}},
            {"level": "image", "split": "external_test", "subject_ref": "a", "side": "R",
             "mapped": {"disc_closed.summary": "ddwor"}},                  # the same joint again
            {"level": "joint", "split": "external_test", "subject_ref": "b", "side": "L",
             "derived": {"disc_open.reduction": "no"}},                    # derived from a closed/open pair
            {"level": "joint", "split": "external_test", "subject_ref": "c", "side": "L",
             "mapped": {"disc_closed.category": "displaced", "disc_open.reduction": "no"}},
            {"level": "joint", "split": "external_test", "subject_ref": "d", "side": "L",
             "mapped": {"disc_open.reduction": "no"}},                     # no displaced closed disc
            {"level": "joint", "split": "train", "subject_ref": "e", "side": "R",
             "mapped": {"disc_closed.summary": "ddwor"}}]
    assert V.reference_ddwor_joints(recs) == 3
    assert V.reference_ddwor_joints(recs, "train") == 1


def test_a_disc_model_card_must_pass_the_safety_gate_on_its_whole_external_test(tmp_path):
    res = _joint_label_dataset(tmp_path, 149)
    assert res.card["gate_stage1"]["met"], res.card["gate_stage1"]
    labels = [json.loads(x) for x in (res.out_dir / "labels.jsonl").read_text().splitlines()]
    assert V.reference_ddwor_joints(labels) == 149
    ref = dataset_reference(res.out_dir, ["train", "external_test"])
    sha = ref["dataset_sha256"]
    card = {"schema_version": "0.2.0", "model": {"name": "disc_position", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": [ref],
            "intended_use": "research_use_only", "outputs": ["disc_position"]}

    def with_metric(m):
        return {**card, "safety": {"ddwor_missed_as_normal_or_ddwr": m}}

    with pytest.raises(DatasetIntegrityError, match="safety metric .* missing"):
        verify_model_card(card, [res.out_dir])
    assert verify_model_card(with_metric(V.ddwor_missed([("ddwor", "ddwor")] * 149, datasets=[sha])), [res.out_dir])
    # 'passed' is recomputed from the counts
    forged = {**V.ddwor_missed([("ddwor", "ddwor")] * 50, datasets=[sha]), "passed": True}
    with pytest.raises(DatasetIntegrityError, match="upper bound"):
        verify_model_card(with_metric(forged), [res.out_dir])
    # one DDwoR read as DDwR among 149: the bound is above 2 %
    with pytest.raises(DatasetIntegrityError, match="upper bound"):
        verify_model_card(with_metric(V.ddwor_missed([("ddwor", "ddwor")] * 148 + [("ddwor", "ddwr")],
                                                     datasets=[sha])), [res.out_dir])
    # the denominator must be the whole external test, not more and not a subset
    with pytest.raises(DatasetIntegrityError, match="150 DDwoR joints counted"):
        verify_model_card(with_metric(V.ddwor_missed([("ddwor", "ddwor")] * 150, datasets=[sha])), [res.out_dir])
    with pytest.raises(DatasetIntegrityError, match="schema"):            # the datasets must be named
        verify_model_card(with_metric(V.ddwor_missed([("ddwor", "ddwor")] * 149)), [res.out_dir])
    train_only = {**card, "datasets": [{**ref, "splits": ["train"]}]}
    with pytest.raises(DatasetIntegrityError, match="external_test split"):
        verify_model_card({**train_only, "safety": with_metric(V.ddwor_missed([("ddwor", "ddwor")] * 149,
                                                                             datasets=[sha]))["safety"]},
                          [res.out_dir])
    assert verify_model_card({**card, "outputs": ["pretraining_only"]}, [res.out_dir])
    undeclared = {k: v for k, v in card.items() if k != "outputs"}       # leaving the outputs out
    with pytest.raises(DatasetIntegrityError, match="schema"):            # does not skip the gate
        verify_model_card(undeclared, [res.out_dir])


# ------------------------------------------------------------------ item 5: consent covers our de-identification
def test_cohort_templates_allow_de_identification_on_our_side():
    for name in ("template_dicom_cohort", "template_image2d_cohort", "template_nifti_masks"):
        assert _manifest(name)["licence"]["recipient_deidentification"] == "allowed"
    assert _manifest("ixi")["licence"].get("recipient_deidentification") in (None, "unknown")
