import numpy as np
import pytest
import SimpleITK as sitk

from dentalct.fusion import RenumberingError, fuse, renumber_from_scan, rotation_deg
from dentalct.synthetic import ios_crowns, random_rigid, write_ios_crowns


def _cleared(labels) -> dict:
    """The qa records of a pass without the analysis, which fuse() requires (S6): an adult, the phantom's own
    orientation."""
    from dentalct.qa import dentition as DQ
    from dentalct.qa import orientation as OQ

    return {"dentition": DQ.assess(labels, "040Y"),
            "orientation": OQ.assess(labels, study_kind="phantom", trust_phantom_id=True)}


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
    pl = res["planner"]
    t = pl["teeth"]["11"]
    apex_cbct = np.array(analysis["teeth"][11]["apex"])
    assert np.linalg.norm(np.array(t["apex"]) - (T[:3, :3] @ apex_cbct + T[:3, 3])) < 0.5
    assert (tmp_path / "out" / "PH_11_root.stl").exists()
    # format version and provenance; no movement envelope before approval and review (R-MIG-01)
    assert pl["schema_version"] == "planner_scan_frame.v1" and pl["provenance"]["inputs"]["labels_sha256"]
    for f, item in pl["teeth"].items():
        env = item["envelope_mm"]
        assert all(v is None for side in ("buccal", "lingual") for v in env[side].values()), f
        assert item["not_assessed"]["envelope_mm"] == ["param_pending:envelope_margin_mm"], f
    # crowned 16: the CEJ was not found, so its crown/root boundary is estimated (R-MIG-02, R-FUS-02)
    assert t["boundary_estimated"] is False and t["files"]["root_boundary"] == "cej_enamel"
    t16 = pl["teeth"]["16"]
    assert t16["boundary_estimated"] is True and t16["limited"]["root_boundary"] == ["cej_not_found"]
    assert t16["root_length_mm"] is None and "cej_not_found" in t16["not_assessed"]["root_length_mm"]
    assert b"boundary_estimated" in (tmp_path / "out" / "PH_16_root.stl").read_bytes()[:80]
    assert b"boundary_estimated" not in (tmp_path / "out" / "PH_11_root.stl").read_bytes()[:80]
    assert 16 in res["boundary_estimated"] and 11 not in res["boundary_estimated"]


def test_numbering_from_scan(phantom, tmp_path):
    lbl = sitk.GetArrayFromImage(phantom.labels).copy()
    a, b = lbl == 12, lbl == 13
    lbl[a], lbl[b] = 13, 12                      # CBCT model swapped two numbers
    bad = sitk.GetImageFromArray(lbl)
    bad.CopyInformation(phantom.labels)
    write_ios_crowns(ios_crowns(phantom), tmp_path / "scan", "PH")
    res = fuse(bad, [tmp_path / "scan"], tmp_path / "out", "PH", log=lambda *a: None, **_cleared(bad))
    dis = {(d["scan"], d["cbct"]) for d in res["upper"]["numbering_disagreements"]}
    assert dis == {(12, 13), (13, 12)}
    # numbering pass without the analysis: no planner export (its statuses come from the analysis)
    assert res["planner"] is None and not (tmp_path / "out" / "PH_planner_scan_frame.json").exists()
    assert (tmp_path / "out" / "PH_fusion.json").exists()
    # the numbers change only by what a doctor confirmed (R-FUS-01, R-REV-04; audit 17.11.2026, P1-01)
    assert res["numbering_proposal"] == {"changes": [[12, 13], [13, 12]], "problems": []}
    with pytest.raises(RenumberingError):
        renumber_from_scan(bad, res, {})
    with pytest.raises(RenumberingError, match="merge"):
        renumber_from_scan(bad, res, {12: 13})           # half of the swap: 12 and 13 would both be 13
    fixed, changes = renumber_from_scan(bad, res, {12: 13, 13: 12})
    assert changes == [[12, 13], [13, 12]]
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
    res = fuse(phantom.labels, [tmp_path / "scan"], tmp_path / "out", "PH", log=lambda *a: None,
               **_cleared(phantom.labels))
    e = res["upper"]["teeth"][11]
    assert e["moved_mm"] > 0.6 and "tooth position differs between CBCT and scan" in e["flags"]
    assert e["residual_after_tooth_icp_mm"] < 0.25
    others = [v for k, v in res["upper"]["teeth"].items() if k != 11 and "moved_mm" in v]
    assert np.median([v["moved_mm"] for v in others]) < 0.15
    _ = apply
