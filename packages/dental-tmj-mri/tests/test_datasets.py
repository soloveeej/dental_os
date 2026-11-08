"""Stage 1: manifests, labels, splits, face check, reformatting and the importer (SYNTHETIC data only)."""

from __future__ import annotations

import copy
import csv
import gzip
import json
import shutil
import zipfile
from pathlib import Path

import numpy as np
import pytest
import yaml

from synthetic_dicom import StudySpec, standard_bilateral_study, write_study
from tmjmri.datasets import labels as LB
from tmjmri.datasets import splits as SP
from tmjmri.datasets.imageio import LPS_RAS, affine_2d, load_nifti, save_nifti, voxel_to_patient
from tmjmri.datasets.importer import ImportBlocked, import_dataset
from tmjmri.datasets.manifest import ManifestError, UnknownValue, load_manifest, manifest_errors, packaged_manifests
from tmjmri.deid import face as F
from tmjmri.ingest import reformat as RF
from tmjmri.schemas import validation_errors

nib = pytest.importorskip("nibabel")
needs_dcm2niix = pytest.mark.skipif(shutil.which("dcm2niix") is None, reason="dcm2niix not installed")


def _manifest(name: str, **changes) -> dict:
    data = copy.deepcopy(load_manifest(name).data)
    # a synthetic cohort of two or three patients cannot keep 70/15/15 within +-5 % (decision
    # 2026-11-03, item 9); tests of the split shares set their ratios explicitly
    data["splits"]["ratios"] = {"train": 1.0}
    data.update(changes)
    return data


def _prov(tmp: Path, src: Path) -> dict:
    """What a gate-passing import must record (decision 2026-11-01, item 2): the archive the
    source came from (here a zip of the synthetic source, as a data owner would send it), the
    date it was received and a clean importer commit."""
    arc = tmp / f"{src.name}_received.zip"
    if not arc.exists():
        with zipfile.ZipFile(arc, "w") as zf:
            for f in sorted(src.rglob("*")):
                if f.is_file():
                    zf.write(f, "delivery/" + f.relative_to(src).as_posix())
    return {"archives": [arc], "received": "2026-11-01", "git_sha": "a" * 40, "git_dirty": False}


def _write_manifest(tmp: Path, data: dict) -> Path:
    p = tmp / f"{data['id']}.yaml"
    p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return p


# ------------------------------------------------------------------ manifests
def test_packaged_manifests_are_valid():
    names = packaged_manifests()
    assert {"ixi", "template_dicom_cohort", "template_image2d_cohort", "template_nifti_masks"} <= set(names)
    for n in names:
        m = load_manifest(n)
        assert not LB.label_map_errors(m.data)


@pytest.mark.parametrize("change,needle", [
    (lambda d: d["attributes"].update(side={"from": "regex", "key": "nope"}), "regex group 'nope'"),
    (lambda d: d["attributes"].update(side={"from": "regex", "key": "side", "map": {"L": "left"}}), "not among"),
    (lambda d: d.pop("orientation_2d"), "orientation_2d"),
    (lambda d: d["source"]["table"].update(item_key="patient_id"), "patient_id keys work only"),
])
def test_manifest_consistency_errors(change, needle):
    d = _manifest("template_image2d_cohort")
    change(d)
    assert any(needle in e for e in manifest_errors(d)), manifest_errors(d)


def test_dicom_manifest_needs_dicom_patient_id_and_joint_labels():
    d = _manifest("template_dicom_cohort")
    d["attributes"]["patient"] = {"from": "constant", "value": "x"}
    d["labels"]["level"] = "image"
    errs = manifest_errors(d)
    assert any("dicom_patient_id" in e for e in errs) and any("per joint" in e for e in errs)


def test_label_map_targets_and_values_are_checked():
    d = _manifest("template_image2d_cohort")
    d["labels"]["fields"][0]["map"]["ADD"] = {"disc_closed.category": "anteriorly_displaced"}
    d["labels"]["fields"][1]["map"]["ADD"] = {"disc_open.unknown_field": "anterior"}
    errs = LB.label_map_errors(d)
    assert any("is not a value of disc_closed.category" in e for e in errs)
    assert any("unknown target 'disc_open.unknown_field'" in e for e in errs)


# ------------------------------------------------------------------ labels
FIELDS = _manifest("template_image2d_cohort")["labels"]["fields"]


def test_map_item_respects_when_and_keeps_native():
    native, mapped = LB.map_item(FIELDS, {"mouth": "closed"}, groups=None, row={"label": "ADD"})
    assert native == {"disc_position": "ADD"} and mapped == {"disc_closed.category": "displaced"}
    native, mapped = LB.map_item(FIELDS, {"mouth": "open"}, groups=None, row={"label": "ADD"})
    assert mapped == {"disc_open.iz_position": "anterior"}
    with pytest.raises(UnknownValue):
        LB.map_item(FIELDS, {"mouth": "closed"}, groups=None, row={"label": "partial ADD"})


def _img(subject, side, mouth, target, value, ref):
    return {"level": "image", "subject_ref": subject, "side": side, "mouth": mouth, "item_ref": ref,
            "mapped": {target: value}}


@pytest.mark.parametrize("closed,opened,expected", [
    ("normal", "between", "not_applicable"),
    ("displaced", "between", "yes"),
    ("displaced", "anterior", "no"),
])
def test_reduction_from_pair(closed, opened, expected):
    recs = [_img("pt_a", "R", "closed", "disc_closed.category", closed, "im_000000000001"),
            _img("pt_a", "R", "open", "disc_open.iz_position", opened, "im_000000000002")]
    (out,) = LB.reduction_from_closed_open_pair(recs)
    assert out["derived"] == {"disc_open.reduction": expected} and out["opening_adequacy"] == "not_assessable"


def test_reduction_not_derived_without_a_clean_pair():
    recs = [_img("pt_a", "R", "closed", "disc_closed.category", "displaced", "im_000000000001"),
            _img("pt_a", "R", "closed", "disc_closed.category", "displaced", "im_000000000003"),
            _img("pt_a", "R", "open", "disc_open.iz_position", "anterior", "im_000000000002"),
            _img("pt_b", "L", "closed", "disc_closed.category", "indeterminate", "im_000000000004"),
            _img("pt_b", "L", "open", "disc_open.iz_position", "between", "im_000000000005")]
    out = {(r["subject_ref"]): r for r in LB.reduction_from_closed_open_pair(recs)}
    assert out["pt_a"]["derived"] == {} and out["pt_a"]["reason"] == "multiple_images_per_mouth_state"
    assert out["pt_b"]["derived"] == {} and out["pt_b"]["reason"].startswith("not_derivable:indeterminate")


# ------------------------------------------------------------------ splits
def test_splits_are_deterministic_by_patient_and_near_the_ratios():
    ratios = {"train": 0.7, "val": 0.15, "test": 0.15}
    patients = {f"P{i:04d}": {"center": "A" if i % 3 else "B"} for i in range(3000)}
    a1 = SP.assign(patients, seed="s1", ratios=ratios)
    assert a1 == SP.assign(dict(reversed(list(patients.items()))), seed="s1", ratios=ratios)
    counts = {s: sum(1 for v in a1.values() if v == s) / 3000 for s in ratios}
    assert all(abs(counts[s] - ratios[s]) < 0.03 for s in ratios), counts
    assert SP.assign(patients, seed="s2", ratios=ratios) != a1
    ext = SP.assign(patients, seed="s1", ratios={"train": 0.8, "val": 0.2}, external_test_centers=["B"])
    assert all(ext[k] == "external_test" for k, v in patients.items() if v["center"] == "B")
    assert not any(ext[k] == "external_test" for k, v in patients.items() if v["center"] == "A")
    assert SP.leakage([{"subject_ref": "a", "split": "train"}, {"subject_ref": "a", "split": "test"}]) == ["a"]


def test_external_test_is_a_whole_held_out_scanner_or_centre():
    # Decision 2026-11-03, item 9: a held-out centre or scanner, not a hash share; a patient
    # with any series from the held-out scanner goes there with all of his items
    ratios = {"train": 0.8, "val": 0.2}
    patients = {f"P{i:03d}": {"center": "A", "scanners": {("siemens", "Skyra")}} for i in range(40)}
    patients.update({f"Q{i:03d}": {"center": "A", "scanners": {("ge", "Signa")}} for i in range(10)})
    patients["MIX"] = {"center": "A", "scanners": {("siemens", "Skyra"), ("ge", "Signa")}}
    a = SP.assign(patients, seed="s", ratios=ratios, external_test_scanners=[{"vendor": "ge", "model": "Signa"}])
    assert all(a[k] == "external_test" for k in patients if k.startswith("Q")) and a["MIX"] == "external_test"
    assert not any(a[k] == "external_test" for k in patients if k.startswith("P"))
    by_vendor = SP.assign(patients, seed="s", ratios=ratios, external_test_scanners=[{"vendor": "ge"}])
    assert by_vendor == a                                       # model omitted = any model of the vendor


def test_split_proportions_are_checked_within_5_percentage_points():
    ratios = {"train": 0.7, "val": 0.15, "test": 0.15}
    ok = SP.proportions({"train": 70, "val": 16, "test": 14, "external_test": 50}, ratios)
    assert ok["check"] == "pass" and ok["deviation_pct_points"] == {"train": 0.0, "val": 1.0, "test": -1.0}
    edge = SP.proportions({"train": 75, "val": 10, "test": 15}, ratios)
    assert edge["check"] == "pass"                               # exactly +-5 is acceptable
    bad = SP.proportions({"train": 3, "val": 0, "test": 0}, ratios)
    assert bad["check"] == "fail" and bad["deviation_pct_points"]["train"] == 30.0
    assert SP.proportions({"external_test": 4}, ratios)["check"] == "not_applicable"


def test_adding_patients_never_moves_existing_ones():
    ratios = {"train": 0.7, "val": 0.15, "test": 0.15}
    first = {f"P{i:03d}": {} for i in range(60)}
    more = dict(first, **{f"Q{i:03d}": {} for i in range(25)})
    a1, a2 = SP.assign(first, seed="s", ratios=ratios), SP.assign(more, seed="s", ratios=ratios)
    assert all(a2[k] == a1[k] for k in first)


# ------------------------------------------------------------------ NIfTI I/O
def test_nifti_round_trip_keeps_lps_and_blanks_text(tmp_path):
    aff = np.array([[0.0, 0.0, 0.5, -60.0], [-0.5, 0.0, 0.0, 10.0], [0.0, -0.5, 0.0, 5.0], [0, 0, 0, 1]])
    data = np.arange(24, dtype=np.int16).reshape(2, 3, 4)
    p = save_nifti(tmp_path / "v.nii.gz", data, aff)
    img = nib.load(str(p))
    assert np.allclose(img.affine, LPS_RAS @ aff)                     # stored as RAS
    d2, a2, meta = load_nifti(p)
    assert np.allclose(a2, aff) and np.array_equal(d2, data) and meta["text_fields_present"] == []
    assert np.allclose(voxel_to_patient(a2, [1, 2, 3]), aff[:3, :3] @ [1, 2, 3] + aff[:3, 3])


def test_affine_2d_follows_declared_orientation():
    a, flags = affine_2d({"image_right": "anterior", "image_down": "inferior"}, 0.4)
    assert np.allclose(a[:3, 0], [0, -0.4, 0]) and np.allclose(a[:3, 1], [0, 0, -0.4]) and not flags
    a, flags = affine_2d({"image_right": "posterior", "image_down": "inferior"}, None)
    assert np.allclose(a[:3, 0], [0, 1, 0]) and flags == ["pixel_spacing_unknown"]


# ------------------------------------------------------------------ face
def _head(shape=(120, 140, 60), spacing=2.0):
    """Synthetic head (ellipsoid + nose) in LPS: centre at origin, nose at y = -110 mm."""
    aff = np.diag([spacing, spacing, spacing, 1.0])
    aff[:3, 3] = [-(shape[0] - 1) * spacing / 2, -(shape[1] - 1) * spacing / 2, -(shape[2] - 1) * spacing / 2]
    ii, jj, kk = np.meshgrid(*[np.arange(n) for n in shape], indexing="ij")
    x, y, z = (aff[0, 0] * ii + aff[0, 3], aff[1, 1] * jj + aff[1, 3], aff[2, 2] * kk + aff[2, 3])
    head = (x / 75) ** 2 + (y / 100) ** 2 + (z / 55) ** 2 <= 1
    nose = (np.abs(x) < 10) & (y > -115) & (y < -95) & (np.abs(z) < 15)
    return (head | nose).astype(np.int16) * 100, aff


JOINTS = F.JointReference({"R": np.array([-50.0, 10.0, -20.0]), "L": np.array([50.0, 10.0, -20.0])})


def test_whole_head_is_a_risk_and_defacing_removes_only_the_front():
    data, aff = _head()
    risk = F.face_risk(data.shape, aff, JOINTS)
    assert risk["risk"] == "yes" and risk["anterior_reach_mm"] > F.FACE_CUT_MM
    assert F.decide(risk, JOINTS, "check")["action"] == "deface"
    out, n = F.deface(data, aff, JOINTS)
    jj = np.arange(data.shape[1])
    y = aff[1, 1] * jj + aff[1, 3]
    front = y < JOINTS.y - F.FACE_CUT_MM
    assert n > 0 and not out[:, front, :].any()                          # nose and face gone
    assert np.array_equal(out[:, ~front, :], data[:, ~front, :])          # joints and behind untouched


def _slab(center, normal, fov=120.0, n=12, gap=3.0, px=0.5):
    """Affine of an oblique slab: in-plane axes (anterior-ish, inferior), slices along normal."""
    normal = np.asarray(normal, float) / np.linalg.norm(normal)
    down = np.array([0.0, 0.0, -1.0])
    right = np.cross(down, normal)
    right /= np.linalg.norm(right)
    w = int(fov / px)
    aff = np.eye(4)
    aff[:3, 0], aff[:3, 1], aff[:3, 2] = right * px, down * px, normal * gap
    aff[:3, 3] = np.asarray(center) - right * px * (w - 1) / 2 - down * px * (w - 1) / 2 - normal * gap * (n - 1) / 2
    return (w, w, n), aff


def test_slab_over_one_joint_and_coronal_slab_are_kept():
    shape, aff = _slab([-50.0, 10.0, -20.0], [1.0, 0.3, 0.0])           # oblique sagittal over the right joint
    assert F.face_risk(shape, aff, JOINTS)["risk"] == "no"               # reaches the cheek, not the central band
    shape, aff = _slab([0.0, 10.0, -20.0], [0.0, 1.0, 0.0], fov=240.0, n=10)  # coronal through both joints
    r = F.face_risk(shape, aff, JOINTS)
    assert r["risk"] == "no" and r["anterior_reach_mm"] <= F.FACE_CUT_MM


def test_without_joint_reference_the_face_cannot_be_placed_and_the_volume_is_excluded():
    data, aff = _head()
    r = F.face_risk(data.shape, aff, None)
    assert r == {"risk": "unknown", "basis": "no_joint_reference", "anterior_reach_mm": None}
    assert F.decide(r, None, "check")["action"] == "exclude"
    shape, aff = _slab([-50.0, 10.0, -20.0], [1.0, 0.3, 0.0])            # even a TMJ slab: no reference, no upload
    assert F.decide(F.face_risk(shape, aff, None), None, "check")["action"] == "exclude"
    # the width of a 2D export: only a declared pixel size on a raster of the declared matrix
    # (pixel_mm_2d); the file itself is in pixel units (decision 2026-11-08, item 1)
    assert F.face_risk((256, 256, 1), np.eye(4), None, n_dims_image=2, pixel_mm_2d=0.5)["risk"] == "no"   # 128 mm
    assert F.face_risk((256, 256, 1), np.eye(4), None, n_dims_image=2, pixel_mm_2d=1.0)["basis"] == "large_fov_2d"
    half = np.diag([0.5, 0.5, 1.0, 1.0])                                  # an affine never gives the width
    assert F.face_risk((256, 256, 1), half, None, n_dims_image=2,
                       published=True)["basis"] == "single_2d_slice_fov_unknown"        # published: kept
    unpublished = F.face_risk((256, 256, 1), half, None, n_dims_image=2)
    assert unpublished == {"risk": "unknown", "basis": "fov_unknown_unpublished", "anterior_reach_mm": None}


def test_one_known_joint_keeps_only_a_sagittal_slab_over_it():
    one = F.JointReference({"R": JOINTS.centers["R"]})
    shape, aff = _slab([-50.0, 10.0, -20.0], [1.0, 0.3, 0.0])            # over the right joint
    r = F.face_risk(shape, aff, one)
    assert r["risk"] == "no" and r["basis"] == "joint_reference_one_side"
    shape, aff = _slab([0.0, 10.0, -20.0], [1.0, 0.0, 0.0])              # midsagittal: the profile
    assert F.face_risk(shape, aff, one)["risk"] == "yes"
    # axial slab through the face, 180 mm FOV, 15 x 3 mm: was kept by the field-of-view rule
    aff = np.diag([2.0, 2.0, 3.0, 1.0])
    aff[:3, 3] = [-89.0, -79.0, -41.0]
    r = F.face_risk((90, 90, 15), aff, one)
    assert r["risk"] == "yes" and F.decide(r, one, "check")["action"] == "deface"
    data = np.ones((90, 90, 15), dtype=np.int16)
    out, n = F.deface(data, aff, one)
    jj = np.arange(90)
    front = (aff[1, 1] * jj + aff[1, 3]) < one.y - F.FACE_CUT_MM
    assert n > 0 and not out[:, front, :].any()


def test_joint_reference_refuses_pooled_visits():
    a = {"side": "R", "plane": "oblique_sagittal", "center_lps_mm": [-50.0, 0.0, -20.0]}
    b = {"side": "R", "plane": "oblique_sagittal", "center_lps_mm": [-50.0, 70.0, -20.0]}
    assert F.joint_reference([a, dict(a)]) is not None
    assert F.joint_reference([a, b]) is None                             # two visits in one reference


# ------------------------------------------------------------------ reformat
def test_reformat_identity_and_point_mapping():
    rng = np.random.default_rng(0)
    vol = rng.random((20, 20, 20))
    aff = np.eye(4)
    # true sagittal through x = 10: image right = anterior (-y), down = inferior (-z)
    out, oaff, info = RF.true_sagittal(vol, aff, center=np.array([10.0, 10.0, 10.0]), fov_mm=(9.0, 9.0),
                                       pixel_mm=1.0, slice_spacing_mm=1.0, n_slices=1)
    assert info["normal_lps"] == [1.0, 0.0, 0.0] and np.allclose(oaff[:3, 0], [0, -1, 0]) and np.allclose(oaff[:3, 1], [0, 0, -1])
    for (i, j) in ((0, 0), (4, 4), (8, 3)):
        p = voxel_to_patient(oaff, [i, j, 0])
        assert out[i, j, 0] == pytest.approx(vol[tuple(np.round(p).astype(int))])
    # oblique: a bright point lands at the centre of the output
    vol = np.zeros((40, 40, 40))
    vol[20, 18, 22] = 1000.0
    axis = np.array([np.cos(np.radians(20)), np.sin(np.radians(20)), 0.0])
    out, oaff, _ = RF.oblique_sagittal(vol, aff, center=np.array([20.0, 18.0, 22.0]), condyle_axis=axis,
                                       fov_mm=(11.0, 11.0), pixel_mm=1.0, slice_spacing_mm=1.0, n_slices=3)
    assert np.unravel_index(np.argmax(out), out.shape) == (5, 5, 1) and out.max() == pytest.approx(1000.0)


def test_coronal_reformat_runs_down_to_the_feet_and_axial_is_refused():
    vol = np.zeros((10, 10, 10))
    _, oaff, _ = RF.true_coronal(vol, np.eye(4), center=np.array([5.0, 5.0, 5.0]), fov_mm=(5.0, 5.0),
                                 pixel_mm=1.0, slice_spacing_mm=1.0, n_slices=1)
    assert np.allclose(oaff[:3, 1], [0, 0, -1]) and np.allclose(oaff[:3, 0], [1, 0, 0])
    with pytest.raises(ValueError, match="no vertical direction"):
        RF.reformat(vol, np.eye(4), center=np.zeros(3), normal=[0, 0, 1], image_right=[1, 0, 0],
                    fov_mm=(5, 5), pixel_mm=1, slice_spacing_mm=1, n_slices=1)


# ------------------------------------------------------------------ importer: 2D images
def _png(path: Path, seed: int, size=(64, 48)):
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.random.default_rng(seed).integers(0, 255, size=(size[1], size[0]), dtype=np.uint8)
    Image.fromarray(arr, mode="L").save(path)


def _image2d_cohort(root: Path) -> None:
    """3 patients x 2 joints x closed/open PNGs + a label table keyed by '<patient>/<file>'."""
    rows = [("p001", "L", "ADD", "normal", "H1"), ("p001", "R", "normal", "normal", "H1"),
            ("p002", "L", "ADD", "ADD", "H2"), ("p002", "R", "ADD", "normal", "H2"),
            ("p003", "L", "normal", "normal", "H1"), ("p003", "R", "ADD", "ADD", "H1")]
    table = [("key", "label", "hospital")]
    for k, (pid, side, closed, opened, hosp) in enumerate(rows):
        for mouth, lab in (("closed", closed), ("open", opened)):
            _png(root / pid / f"{side}_{mouth}.png", 2 * k + (mouth == "open"))
            table.append((f"{pid}/{side}_{mouth}.png", lab, hosp))
    with open(root / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(table)


def _image2d_manifest(tmp_path: Path, dataset_id: str, access: str = "open") -> Path:
    # published by default: without a pixel size only published images are kept unmeasured
    # (decision 2026-11-05, item 3); unpublished ones are tested in test_decisions_1105.py
    data = _manifest("template_image2d_cohort", id=dataset_id, status="unverified_layout", access=access)
    # file names repeat across patients, so the table key is '<patient>/<file>' (a regex group)
    data["source"]["path_regex"] = r"(?P<key>(?P<patient>p\d{3})/(?P<side>[LR])_(?P<mouth>closed|open)\.png)$"
    data["source"]["table"] = {"path": "labels.csv", "key_column": "key", "item_key": "group:key"}
    return _write_manifest(tmp_path, data)


def test_import_2d_cohort_end_to_end(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)
    res = import_dataset(_image2d_manifest(tmp_path, "synth_2d"), src, tmp_path / "out", **_prov(tmp_path, src))
    card = res.card
    assert not validation_errors("data_card", card)
    assert card["counts"]["items_kept"] == 12 and card["counts"]["subjects"] == 3
    assert card["labels"]["mapped_counts"]["disc_closed.category"] == {"displaced": 4, "normal": 2}
    assert card["labels"]["derived"]["disc_open.reduction"] == {"yes": 2, "no": 2, "not_applicable": 2}
    assert card["classification_check"]["classified_pct"] == 100.0
    g = card["gate_stage1"]
    assert g["labelled_tmj_cohort"] and g["zero_phi_leaks"] and not g["met"]
    # decision 2026-11-03, item 4: checks are automatic; the QA sheet never blocks
    assert g["reasons"] == ["burned_in_text_not_screened"]
    assert "orientation_2d_not_verified" in card["limitations"]
    assert "pixel_spacing_unknown_mm_outputs_not_assessable" in card["limitations"]
    # no pixel size: classification and angles only, never in a test set for mm metrics
    assert card["counts"]["items_mm_unavailable"] == 12 and card["splits"]["mm_metric_items"] == {}
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert {r["mm"]["mm_outputs"] for r in rows if not r["excluded"]} == {"mm_unavailable"}
    items = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    _, aff, _ = load_nifti(res.out_dir / items[0]["outputs"][0])
    assert np.allclose(aff[:3, 0], [0, -1, 0])                           # image right = anterior, as declared
    assert (res.out_dir / "qa" / "sample_sheet.png").exists()
    # shareable files hold no source names or patient keys; the private map does
    blob = "".join(p.read_text(encoding="utf-8") for p in res.out_dir.glob("*.json*"))
    blob += (res.out_dir / "data_card.md").read_text(encoding="utf-8")
    assert "p001" not in blob and "closed.png" not in blob
    assert "p001" in (res.private_dir / "map.csv").read_text(encoding="utf-8")
    splits = json.loads((res.out_dir / "splits.json").read_text())
    assert splits["summary"]["leakage_check"] == "pass" and sum(splits["summary"]["patients"].values()) == 3


def test_duplicated_table_keys_are_refused(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)
    data = _manifest("template_image2d_cohort", id="synth_dup", access="open")
    data["source"]["path_regex"] = r"(?P<patient>p\d{3})/(?P<side>[LR])_(?P<mouth>closed|open)\.png$"
    data["source"]["table"] = {"path": "labels.csv", "key_column": "label", "item_key": "name"}
    with pytest.raises(Exception, match="duplicated key"):
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out")


def test_unknown_label_value_stops_the_import_and_leaves_nothing(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)
    text = (src / "labels.csv").read_text(encoding="utf-8").replace("p002/R_closed.png,ADD", "p002/R_closed.png,partial ADD")
    (src / "labels.csv").write_text(text, encoding="utf-8")
    with pytest.raises(UnknownValue) as exc:
        import_dataset(_image2d_manifest(tmp_path, "synth_bad"), src, tmp_path / "out")
    assert exc.value.what == "labels/disc_position" and "partial" not in str(exc.value)
    left = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert left == ["synth_bad.import_error.private.txt"]                 # no partial output, a local note
    assert "partial ADD" in (tmp_path / "out" / left[0]).read_text(encoding="utf-8")


# ------------------------------------------------------------------ importer: NIfTI + masks
def _nifti_cohort(root: Path, bad_mask_value: bool = False) -> None:
    for pid in ("A01", "A02"):
        for side, x in (("R", -50.0), ("L", 50.0)):
            shape, aff = _slab([x, 10.0, -20.0], [1.0 if side == "L" else -1.0, 0.2, 0.0], fov=40.0, n=6, px=1.0)
            vol = np.random.default_rng(len(pid) + int(abs(x))).integers(0, 500, size=shape).astype(np.int16)
            mask = np.zeros(shape, dtype=np.uint8)
            mask[15:25, 15:20, 2:4] = 1
            if bad_mask_value and pid == "A02" and side == "L":
                mask[0, 0, 0] = 2
            save_nifti(root / "images" / f"{pid}_{side}.nii.gz", vol, aff)
            save_nifti(root / "masks" / f"{pid}_{side}.nii.gz", mask, aff)


def test_import_nifti_with_masks(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    data = _manifest("template_nifti_masks", id="synth_nifti", status="unverified_layout")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    card = res.card
    assert card["counts"]["items_kept"] == 4 and card["labels"]["masks"] == {"disc": 4}
    assert card["face"]["kept"] == 4 and card["face"]["by_basis"] == {"joint_reference": 4}
    assert card["gate_stage1"]["met"], card["gate_stage1"]
    assert card["composition"]["plane"] == {"oblique_sagittal": 4}
    m, _, _ = load_nifti(next((res.out_dir / "masks").rglob("*_mask.nii.gz")))
    assert set(np.unique(m)) == {0, LB.MASK_VALUES["disc"]}


def test_unknown_mask_value_stops_the_import(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src, bad_mask_value=True)
    data = _manifest("template_nifti_masks", id="synth_nifti_bad")
    with pytest.raises(UnknownValue):
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out")


# ------------------------------------------------------------------ importer: blocked cases
def test_import_is_blocked_for_undecided_face_policy_forbidden_cloud_and_existing_output(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    # IXI (decision 2026-11-01, item 1): only TMJ crops from a confirmed joint localization
    with pytest.raises(ImportBlocked, match="TMJ crops"):
        import_dataset("ixi", src, tmp_path / "out")
    data = _manifest("template_nifti_masks", id="synth_undecided", face_policy="undecided")
    with pytest.raises(ImportBlocked, match="undecided"):
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out")
    data = _manifest("template_nifti_masks", id="synth_exempt", face_policy="public_source_exempt")
    with pytest.raises(ManifestError):                     # no exemption for public data
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out")
    with pytest.raises(ValueError):
        F.decide({"risk": "yes", "basis": "x"}, None, "public_source_exempt")
    data = _manifest("template_nifti_masks", id="synth_forbidden")
    data["licence"]["cloud_processing"] = "forbidden"
    with pytest.raises(ImportBlocked, match="forbids cloud"):
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out")
    data = _manifest("template_nifti_masks", id="synth_twice")
    p = _write_manifest(tmp_path, data)
    import_dataset(p, src, tmp_path / "out")
    with pytest.raises(ImportBlocked, match="exists already"):
        import_dataset(p, src, tmp_path / "out")


# ------------------------------------------------------------------ importer: DICOM
def _dicom_cohort(root: Path) -> None:
    rows = [("patient_id", "joint", "disc_diagnosis", "effusion", "center")]
    for pid, center, dx in (("SYNTH0001", "A", ("ddwr", "normal")), ("SYNTH0002", "B", ("ddwor", "ddwr"))):
        study, _ = standard_bilateral_study("siemens")
        study = StudySpec(study.series, patient_id=pid, patient_name=pid)
        write_study(study, root / pid)
        rows.append((pid, "right", dx[0], "frank" if dx[0] == "ddwor" else "absent", center))
        rows.append((pid, "left", dx[1], "slight", center))
    with open(root / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)


SYNTH_SOURCE_AGREEMENT = {
    # what the synthetic owner's de-identification keeps by agreement (decision 2026-11-03,
    # item 7): acquisition dates and times (retain option) and a pseudonymous PatientID
    "retained_options": ["dates"],
    "acknowledged_findings": ["patientid_present"],
}


def _dicom_manifest(tmp_path: Path, **split_changes) -> Path:
    data = _manifest("template_dicom_cohort", id="synth_dicom", status="unverified_layout")
    data["licence"]["cloud_processing"] = "allowed_in_writing"
    data["source"].update(SYNTH_SOURCE_AGREEMENT)
    data["splits"].update(split_changes)
    return _write_manifest(tmp_path, data)


def test_import_dicom_dry_run_checks_without_conversion(tmp_path):
    src = tmp_path / "src"
    _dicom_cohort(src)
    res = import_dataset(_dicom_manifest(tmp_path), src, tmp_path / "out", convert=False, **_prov(tmp_path, src))
    card = res.card
    assert card["counts"]["subjects"] == 2 and card["exclusions"] == [{"reason": "localizer", "count": 2}]
    assert card["classification_check"]["classified_pct"] == 100.0
    assert card["labels"]["mapped_counts"]["disc_closed.summary"] == {"ddwor": 1, "ddwr": 2, "normal": 1}
    assert card["labels"]["mapped_counts"]["effusion.binary"] == {"absent": 3, "present": 1}
    assert card["gate_stage1"]["reasons"] == ["dry_run_face_not_checked"]
    assert not list((res.out_dir).rglob("*.nii.gz"))
    assert (res.out_dir / "inventory.json").exists()


@needs_dcm2niix
def test_import_dicom_end_to_end_with_external_centre(tmp_path):
    src = tmp_path / "src"
    _dicom_cohort(src)
    res = import_dataset(_dicom_manifest(tmp_path, external_test_centers=["centre_b"]), src, tmp_path / "out",
                         **_prov(tmp_path, src))
    card = res.card
    assert card["gate_stage1"]["met"], card["gate_stage1"]
    assert card["face"]["kept"] == 16 and card["face"]["defaced"] == 0 and card["face"]["excluded"] == 0
    assert card["splits"]["patients"]["external_test"] == 1 and sum(card["splits"]["patients"].values()) == 2
    for nii in res.out_dir.rglob("*.nii.gz"):                           # clean headers: no acquisition time
        raw = gzip.decompress(nii.read_bytes())
        assert raw[148:228].strip(b"\0 ") == b""
        sidecar = json.loads(nii.with_name(nii.name[:-7] + ".json").read_text())
        assert "SeriesDescription" not in sidecar and "AcquisitionTime" not in sidecar
    labels = [json.loads(x) for x in (res.out_dir / "labels.jsonl").read_text().splitlines()]
    assert {(r["side"], r["mapped"]["disc_closed.summary"], r["split"]) for r in labels} >= {("R", "ddwor", "external_test")}
    assert all(len(r["items"]) >= 4 for r in labels)                     # the joint's series are linked


@needs_dcm2niix
def test_stage0_convert_scrubs_the_nifti_description(tmp_path):
    from tmjmri.cli import main

    study, _ = standard_bilateral_study("siemens")
    write_study(study, tmp_path / "in")
    assert main(["convert", str(tmp_path / "in"), "--out", str(tmp_path / "nii")]) == 0
    files = list((tmp_path / "nii").glob("*.nii.gz"))
    assert files
    for f in files:
        assert gzip.decompress(f.read_bytes())[148:228].strip(b"\0 ") == b""


def test_cli_dataset_commands(tmp_path, capsys, monkeypatch):
    from tmjmri.cli import main
    from tmjmri.datasets import provenance

    monkeypatch.setattr(provenance, "git_state", lambda: ("a" * 40, False))

    assert main(["dataset", "list"]) == 0
    assert "template_dicom_cohort" in capsys.readouterr().out
    bad = _manifest("template_image2d_cohort", id="bad")
    bad["labels"]["fields"][0]["map"]["ADD"] = {"disc_closed.category": "nonsense"}
    assert main(["dataset", "lint", str(_write_manifest(tmp_path, bad))]) == 6
    src = tmp_path / "src"
    _nifti_cohort(src)
    assert main(["dataset", "import", "ixi", str(src), "--out", str(tmp_path / "o")]) == 5
    good = _manifest("template_nifti_masks", id="cli_nifti")
    arc = _prov(tmp_path, src)["archives"][0]
    assert main(["dataset", "import", str(_write_manifest(tmp_path, good)), str(src), "--out", str(tmp_path / "o"),
                 "--archive", str(arc), "--received", "2026-11-01"]) == 0
    out = capsys.readouterr().out
    assert "stage-1 gate for this dataset: met" in out and "A01" not in out
    assert main(["dataset", "verify", str(tmp_path / "o" / "cli_nifti")]) == 0
    assert "files verified" in capsys.readouterr().out
    (tmp_path / "o" / "cli_nifti" / "labels.jsonl").write_text("changed\n", encoding="utf-8")
    assert main(["dataset", "verify", str(tmp_path / "o" / "cli_nifti")]) == 1
