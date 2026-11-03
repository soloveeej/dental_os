import numpy as np
import SimpleITK as sitk

from dentalct.fusion import fuse, renumber_from_scan, rotation_deg
from dentalct.synthetic import ios_crowns, random_rigid, write_ios_crowns


def test_fusion_recovers_transform(phantom, analysis, tmp_path):
    T = random_rigid(np.random.default_rng(7), 25, 30)
    write_ios_crowns(ios_crowns(phantom, transform=T), tmp_path / "scan", "PH")
    res = fuse(phantom.labels, [tmp_path / "scan"], tmp_path / "out", "PH", analysis=analysis,
               log=lambda *a: None)
    for jaw in ("upper", "lower"):
        E = np.array(res[jaw]["transform_scan_to_cbct"]) @ T
        assert rotation_deg(E) < 0.4
        assert np.linalg.norm(E[:3, 3]) < 0.25
        assert res[jaw]["crown_fit_median_mm"] < 0.25
        assert not res[jaw]["numbering_disagreements"]
    # planner export in the scan frame: apex = T @ apex_cbct
    t = res["planner"]["teeth"]["11"]
    apex_cbct = np.array(analysis["teeth"][11]["apex"])
    assert np.linalg.norm(np.array(t["apex"]) - (T[:3, :3] @ apex_cbct + T[:3, 3])) < 0.5
    assert (tmp_path / "out" / "PH_11_root.stl").exists()


def test_numbering_from_scan(phantom, tmp_path):
    lbl = sitk.GetArrayFromImage(phantom.labels).copy()
    a, b = lbl == 12, lbl == 13
    lbl[a], lbl[b] = 13, 12                      # CBCT model swapped two numbers
    bad = sitk.GetImageFromArray(lbl)
    bad.CopyInformation(phantom.labels)
    write_ios_crowns(ios_crowns(phantom), tmp_path / "scan", "PH")
    res = fuse(bad, [tmp_path / "scan"], tmp_path / "out", "PH", log=lambda *a: None)
    dis = {(d["scan"], d["cbct"]) for d in res["upper"]["numbering_disagreements"]}
    assert dis == {(12, 13), (13, 12)}
    fixed, changes = renumber_from_scan(bad, res)
    arr = sitk.GetArrayFromImage(fixed)
    assert np.array_equal(arr == 12, sitk.GetArrayFromImage(phantom.labels) == 12)


def test_tooth_moved_between_cbct_and_scan(phantom, tmp_path):
    from dentalct.fusion import apply

    crowns = ios_crowns(phantom)
    V, F = crowns["upper"][11]
    # tooth 11 moved 1 mm labially and rotated 3 degrees in the scan
    c = V.mean(0)
    th = np.radians(3)
    R = np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1]])
    crowns["upper"][11] = ((V - c) @ R.T + c + np.array([0, -1.0, 0]), F)
    write_ios_crowns(crowns, tmp_path / "scan", "PH")
    res = fuse(phantom.labels, [tmp_path / "scan"], tmp_path / "out", "PH", log=lambda *a: None)
    e = res["upper"]["teeth"][11]
    assert e["moved_mm"] > 0.6 and "tooth position differs between CBCT and scan" in e["flags"]
    assert e["residual_after_tooth_icp_mm"] < 0.25
    others = [v for k, v in res["upper"]["teeth"].items() if k != 11 and "moved_mm" in v]
    assert np.median([v["moved_mm"] for v in others]) < 0.15
    _ = apply
