"""Joint localization of whole-head volumes and the crop path (decision 2026-11-03, item 6).
SYNTHETIC heads only (tests/synthetic_heads.py)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from synthetic_heads import moved_head, synthetic_head
from test_datasets import _manifest, _prov, _write_manifest
from tmjmri.datasets.imageio import load_nifti, save_nifti
from tmjmri.datasets.importer import ImportBlocked, import_dataset
from tmjmri.deid import crop as CR
from tmjmri.deid import face as F

LJ = pytest.importorskip("tmjmri.localize.joints")
pytest.importorskip("SimpleITK")

APPROVED = {"registration_cost_max": -0.5, "box_similarity_min": 0.5, "lr_symmetry_min": 0.5}   # test values only
PACKAGED_CONFIG = LJ.load_config


def _approved_config() -> dict:
    cfg = copy.deepcopy(PACKAGED_CONFIG())
    for name, value in APPROVED.items():
        cfg["qa"][name].update(status="approved", value=value)
    return cfg


@pytest.fixture(scope="module")
def head():
    return synthetic_head()


def _template_files(tmp: Path, head) -> Path:
    tpl, taff, centers = head
    save_nifti(tmp / "template.nii.gz", tpl, taff)
    return LJ.define_joint_template(tmp / "template.nii.gz", {s: list(c) for s, c in centers.items()},
                                    tmp / "joint_template.json", name="synthetic head", method="known by construction",
                                    today="2026-11-05")


def test_box_size_is_the_decided_one_in_one_place():
    cfg = LJ.load_config()
    assert tuple(cfg["box_mm"]["value"]) == CR.TMJ_BOX_MM == (40.0, 50.0, 50.0)
    assert cfg["box_mm"]["provisional"] is True                     # the size is «about»; the axes confirmed 2026-11-05
    assert LJ.pending_qa_params(cfg) == ["box_similarity_min", "lr_symmetry_min", "registration_cost_max"]


def test_registration_maps_the_template_joints_into_a_moved_head(head):
    tpl, taff, centers = head
    vol, vaff, truth = moved_head(tpl, taff, centers, angles_deg=(4, 0, 6), shift=(5, -8, 6), scale=1.04)
    jt = LJ.JointTemplate(Path("unused"), "0" * 64, centers, "synthetic", "test", "2026-11-05")
    res = LJ.localize(vol, vaff, jt, tpl, taff, _approved_config())
    for s in LJ.SIDES:
        assert np.linalg.norm(res["centers_lps_mm"][s] - truth[s]) < 1.5          # mm
        assert res["joints"][s]["passed"] and res["joints"][s]["inside"]
    assert res["sides_kept"] and res["cost"] < APPROVED["registration_cost_max"]
    pending = LJ.localize(vol, vaff, jt, tpl, taff)                   # packaged config: thresholds pending
    assert not pending["joints"]["R"]["passed"]
    assert {"param_pending:registration_cost", "param_pending:box_similarity",
            "param_pending:lr_symmetry"} <= set(pending["joints"]["R"]["reasons"])


def test_a_joint_whose_box_leaves_the_volume_is_excluded(head):
    tpl, taff, centers = head
    # the field of view stops 10 mm lateral of the left condyle: its box does not fit
    vol, vaff, _ = moved_head(tpl, taff, centers, crop_x=(0, 37))
    jt = LJ.JointTemplate(Path("unused"), "0" * 64, centers, "synthetic", "test", "2026-11-05")
    res = LJ.localize(vol, vaff, jt, tpl, taff, _approved_config())
    assert res["joints"]["R"]["inside"] and not res["joints"]["L"]["inside"]
    assert "box_not_inside_volume" in res["joints"]["L"]["reasons"] and not res["joints"]["L"]["passed"]


def test_joint_template_definition_is_bound_to_its_template_file(tmp_path, head):
    definition = _template_files(tmp_path, head)
    jt = LJ.load_joint_template(definition)
    assert jt.centers["R"][0] < jt.centers["L"][0] and len(jt.sha256) == 64
    tpl, taff, _ = head
    save_nifti(tmp_path / "template.nii.gz", tpl * 1.01, taff)        # another file under the same name
    with pytest.raises(LJ.LocalizerUnavailable, match="differs"):
        LJ.load_joint_template(definition)
    with pytest.raises(ValueError, match="right joint"):
        LJ.define_joint_template(tmp_path / "template.nii.gz", {"R": [50, 0, 0], "L": [-50, 0, 0]},
                                 tmp_path / "bad.json", name="x", method="y")


def _whole_heads(src: Path, head) -> None:
    tpl, taff, centers = head
    for k, (sid, site) in enumerate((("001", "HH"), ("002", "Guys"))):
        vol, vaff, _ = moved_head(tpl, taff, centers, angles_deg=(2 * k, 0, 3 - 2 * k), shift=(3 * k, -4, 2),
                                  scale=1.0 + 0.02 * k, seed=20 + k)
        save_nifti(src / f"IXI{sid}-{site}-{1000 + k}-T1.nii.gz", vol, vaff)


def test_crop_path_refuses_without_template_or_with_pending_thresholds(tmp_path, head):
    src = tmp_path / "src"
    src.mkdir()
    _whole_heads(src, head)
    with pytest.raises(ImportBlocked, match="--joint-template"):
        import_dataset("ixi", src, tmp_path / "o1")
    definition = _template_files(tmp_path, head)
    with pytest.raises(ImportBlocked, match="pending thresholds"):
        import_dataset("ixi", src, tmp_path / "o2", joint_template=definition)
    assert not (tmp_path / "o2" / "ixi").exists()


def test_whole_head_import_writes_only_the_joint_crops(tmp_path, head, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    _whole_heads(src, head)
    definition = _template_files(tmp_path, head)
    monkeypatch.setattr(LJ, "load_config", _approved_config)
    data = _manifest("ixi", id="ixi_synth")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", joint_template=definition,
                         **_prov(tmp_path, src))
    card = res.card
    assert card["counts"]["items_kept"] == 2 and card["face"]["kept"] == 2 and card["face"]["defaced"] == 0
    assert card["face"]["by_basis"] == {"joint_reference": 4}             # two crops per head, both checked
    assert card["import"]["localizer"]["template"]["name"] == "synthetic head"
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    tpl, taff, _ = head
    for r in rows:
        # no DICOM tags confirm the scanner space: the crops carry no side (decision 2026-11-08,
        # 23:19, item 1); the template's right and left are only positions along X
        assert sorted(o.rsplit("_", 1)[1] for o in r["outputs"]) == ["a.nii.gz", "b.nii.gz"]
        assert r["localize"]["joints"]["R"]["passed"] and r["localize"]["joints"]["L"]["passed"]
        assert r["localize"]["sides_confirmed"] is False
        for o in r["outputs"]:
            img, aff, _ = load_nifti(res.out_dir / o)
            extent = np.array(img.shape[:3]) * np.linalg.norm(aff[:3, :3], axis=0)
            assert np.all(extent <= np.array(CR.TMJ_BOX_MM) + 2 * 3.0 + 1e-6)   # the box, not the head
            assert np.prod(img.shape[:3]) < 0.02 * tpl.size
            sidecar = json.loads((res.out_dir / o.replace(".nii.gz", ".json")).read_text())
            assert sidecar["JointSide"] is None and sidecar["JointCrop"] == "template_registration"
            ref = F.JointReference({s: np.asarray(c) for s, c in r["face"]["joint_reference"]["centers_lps_mm"].items()})
            assert F.face_risk(img.shape, aff, ref)["risk"] == "no"
    assert "crop_sides_unknown_scanner_space_not_confirmed:2" in card["limitations"]
    assert "no_tmj_labels" in card["gate_stage1"]["reasons"]
    again = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out2", joint_template=definition,
                           **_prov(tmp_path, src))
    assert (again.out_dir / "files.sha256").read_bytes() == (res.out_dir / "files.sha256").read_bytes()


def test_cli_defines_a_joint_template_next_to_its_file(tmp_path, head):
    from tmjmri.cli import main

    tpl, taff, _ = head
    save_nifti(tmp_path / "head.nii.gz", tpl, taff)
    args = ["localize", "define", "--template", str(tmp_path / "head.nii.gz"), "--right=-50,8,-30",
            "--left=50,8,-30", "--name", "synthetic", "--method", "known by construction"]
    assert main(args + ["--out", str(tmp_path / "jt.json")]) == 0
    assert LJ.load_joint_template(tmp_path / "jt.json").centers["L"][0] == 50.0
    (tmp_path / "elsewhere").mkdir()
    assert main(args + ["--out", str(tmp_path / "elsewhere" / "jt.json")]) == 6


def test_a_crop_has_a_side_only_in_a_scanner_space_the_series_tags_confirm(tmp_path, head, monkeypatch):
    # decision 2026-11-08, 23:19, item 1: X gives a side only in a confirmed scanner space
    from tmjmri.datasets.imageio import nifti_affine

    src = tmp_path / "src"
    src.mkdir()
    _whole_heads(src, head)
    definition = _template_files(tmp_path, head)
    monkeypatch.setattr(LJ, "load_config", _approved_config)
    files = sorted(src.glob("*.nii.gz"))
    for k, f in enumerate(files):                        # the series' orientation and first-pixel position
        a = nifti_affine(f)
        row, col = a[:3, 0] / np.linalg.norm(a[:3, 0]), a[:3, 1] / np.linalg.norm(a[:3, 1])
        ipp = a[:3, 3] + (np.array([5.0, 0.0, 0.0]) if k == 1 else 0.0)     # the second: 5 mm off
        f.with_name(f.name.replace(".nii.gz", ".json")).write_text(json.dumps(
            {"ImageOrientationPatient": [float(v) for v in [*row, *col]],
             "ImagePositionPatient": [float(v) for v in ipp]}))
    data = _manifest("ixi", id="ixi_tags")
    data["source"]["dicom_tags"] = {"path_regex": r"\.nii\.gz$", "replace": ".json"}
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", joint_template=definition,
                         **_prov(tmp_path, src))
    rows = {r["outputs"][0].split("/")[-2]: r for r in
            (json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines())}
    sides = sorted((r["localize"]["sides_confirmed"], tuple(sorted(o.rsplit("_", 1)[1] for o in r["outputs"])))
                   for r in rows.values())
    assert sides == [(False, ("a.nii.gz", "b.nii.gz")), (True, ("L.nii.gz", "R.nii.gz"))]
    for r in rows.values():
        for o in r["outputs"]:
            sidecar = json.loads((res.out_dir / o.replace(".nii.gz", ".json")).read_text())
            assert sidecar["JointSide"] == (o.rsplit("_", 1)[1][0] if r["localize"]["sides_confirmed"] else None)
    assert "crop_sides_unknown_scanner_space_not_confirmed:1" in res.card["limitations"]
