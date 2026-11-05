"""Decisions of 2026-11-05 (answers to the questions of ADR-0011). SYNTHETIC data only.

The parts replaced on 2026-11-06 (anatomical scale, box centre, form of the safety metric)
are tested in test_decisions_1106.py."""

from __future__ import annotations

import json

import numpy as np
import pytest

from test_datasets import _image2d_cohort, _image2d_manifest, _manifest, _prov
from tmjmri.datasets import cloud as CL
from tmjmri.datasets import importer as IM
from tmjmri.datasets.imageio import save_nifti
from tmjmri.datasets.importer import import_dataset
from tmjmri.deid import crop as CR
from tmjmri.deid import face as F


# ------------------------------------------------------------------ item 1: the joint box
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
def test_exporter_keeps_unmeasured_2d_only_for_published_data(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)
    res = import_dataset(_image2d_manifest(tmp_path, "pub"), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12
    assert "pixel_spacing_unknown_mm_outputs_not_assessable" in res.card["limitations"]
    assert CL._face_problems(res.out_dir, published=True) == []
    assert {p.split(":")[0] for p in CL._face_problems(res.out_dir, published=False)} == {"face_risk_2d"}
    # a record without the "spacing unknown" mark is still checked as unmeasured (the file and
    # the card say so too)
    items = res.out_dir / "items.jsonl"
    rows = [json.loads(x) for x in items.read_text().splitlines()]
    assert {r["face"]["spacing"] for r in rows} == {"unknown"}
    for r in rows:
        (r.get("face") or {}).pop("spacing", None)
    items.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert {p.split(":")[0] for p in CL._face_problems(res.out_dir, spacing_unknown_2d=True)} == {"face_risk_2d"}


# ------------------------------------------------------------------ item 5: consent covers our de-identification
def test_cohort_templates_allow_de_identification_on_our_side():
    for name in ("template_dicom_cohort", "template_image2d_cohort", "template_nifti_masks"):
        assert _manifest(name)["licence"]["recipient_deidentification"] == "allowed"
    assert _manifest("ixi")["licence"].get("recipient_deidentification") in (None, "unknown")
