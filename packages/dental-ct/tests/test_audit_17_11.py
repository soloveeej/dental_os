"""The independent audit of 17.11.2026: silent paths of the fusion and the analysis (P1-01 ... P1-06, P1-12, P3-01,
P3-02).

* P1-01 - the CBCT numbers change only by the changes a doctor confirmed (R-FUS-01, R-REV-04), each one the scan still
  proposes, never one that merges two teeth (experiment E2: a scan without 17 whose first molar is called 17) or moves
  a label that holds two teeth; the report names each confirmed change, or the proposal that changed nothing.
* P1-02 - the scan's dental-seg document is read: deferred or not in millimetres is refused, an unreviewed one is
  reported; the sha256 of the scan's files go into both fusion files.
* P1-03 - a mirrored scan with mirrored numbering (E1) is told apart by its mirrored copy fitting at least as well,
  measured without numbers (crown to the nearest CBCT tooth surface); the jaw's teeth are limited and the report says
  it; the rigid fit is never a reflection (M10).
* P1-04 - a lower tooth is measured to the canal of its own side (M8); the report's side words (M20).
* P1-05 - a canal or sinus the segmentation did not find: every tooth of its side has the relation not assessed, and
  the study a flag (E3) - no missing record.
* P1-06 - a level of the bone profile without a ray stays unknown; a side that cannot be judged is not assessed.
* P1-12 - the numbering checks reach the analysis, its flags, the report and the planner file.
* P3-01 - a thickness ray that ends inside bone gives a lower bound (``ray_limit``).
* P3-02 - a canal without a side when no midline is found, never all "left".
"""
from __future__ import annotations

import json
import re
import types
from pathlib import Path

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.fusion import RenumberingError, ScanInputError, fuse, kabsch, renumber_from_scan, scan_document
from dentalct.synthetic import PhantomConfig, ios_crowns, make_phantom, random_rigid, write_ios_crowns


def _cleared(labels) -> dict:
    from dentalct.qa import dentition as DQ
    from dentalct.qa import orientation as OQ

    return {"dentition": DQ.assess(labels, "040Y"),
            "orientation": OQ.assess(labels, study_kind="phantom", trust_phantom_id=True)}


def _relabel(img: sitk.Image, fn) -> sitk.Image:
    out = sitk.GetImageFromArray(fn(sitk.GetArrayFromImage(img)))
    out.CopyInformation(img)
    return out


def _mirrored(crowns: dict) -> dict:
    """A mirrored export with mirrored numbering: x -> -x, faces turned, 16 -> 26."""
    return {jaw: {L.mirror_fdi(f): (V * np.array([-1.0, 1.0, 1.0]), F[:, ::-1].copy()) for f, (V, F) in t.items()}
            for jaw, t in crowns.items()}


# ----------------------------------------------------------------------------------------------
# P1-03: the rigid fit is a rotation; a mirrored scan is told apart
# ----------------------------------------------------------------------------------------------

def test_the_rigid_fit_of_reflected_points_is_still_a_rotation():
    """M10: without the determinant correction the best fit of a reflected point set is a reflection."""
    rng = np.random.default_rng(3)
    src = rng.normal(size=(30, 3)) * 10
    dst = src * np.array([-1.0, 1.0, 1.0]) + np.array([5.0, -2.0, 1.0])
    T = kabsch(src, dst)
    assert np.linalg.det(T[:3, :3]) == pytest.approx(1.0, abs=1e-9)
    assert np.allclose(T[:3, :3] @ T[:3, :3].T, np.eye(3), atol=1e-9)


@pytest.fixture(scope="module")
def asymmetric():
    """22 missing too, 12 present: the two sides of the upper arch differ, as on a patient."""
    from dentalct.analysis import analyze_case

    ph = make_phantom(PhantomConfig(spacing=0.4, missing=(18, 28, 48, 46, 36, 22)))
    an = analyze_case(ph.hu, ph.labels, "phantom:asym", trust_phantom_id=True, log=lambda *a: None)
    return ph, an


def test_a_mirrored_scan_is_flagged_and_its_jaw_limited(asymmetric, tmp_path):
    ph, an = asymmetric
    T = random_rigid(np.random.default_rng(7), 25, 30)
    crowns = ios_crowns(ph, transform=T)
    write_ios_crowns(crowns, tmp_path / "true", "PH")
    write_ios_crowns(_mirrored(crowns), tmp_path / "mirrored", "PH")
    good = fuse(ph.labels, [tmp_path / "true"], tmp_path / "o1", "PH", analysis=an, log=lambda *a: None)
    lines: list[str] = []
    bad = fuse(ph.labels, [tmp_path / "mirrored"], tmp_path / "o2", "PH", analysis=an, log=lines.append)
    assert good["upper"]["handedness"]["checked"] and not good["upper"]["handedness"]["possibly_mirrored"]
    h = bad["upper"]["handedness"]
    # measured without numbers, the copy of the mirrored scan (the true scan) fits far better: 22 is missing
    assert h["possibly_mirrored"] and h["mirrored_copy_crown_fit_mean_mm"] < h["crown_fit_mean_mm"] - 0.05
    # the mirrored scan registers by its numbers no worse than the true one: only the copy tells them apart (E1)
    assert not bad["upper"]["numbering_disagreements"]
    assert any("the scan may be mirrored" in x for x in lines)
    sf = json.loads((tmp_path / "o2" / "PH_planner_scan_frame.json").read_text(encoding="utf-8"))
    upper = {f: t for f, t in sf["teeth"].items() if L.jaw_of(int(f)) == "upper"}
    assert upper and all("possibly_mirrored" in t["limited"]["registration"] for t in upper.values())
    sf_good = json.loads((tmp_path / "o1" / "PH_planner_scan_frame.json").read_text(encoding="utf-8"))
    assert not any("possibly_mirrored" in (t.get("limited") or {}).get("registration", [])
                   for f, t in sf_good["teeth"].items() if L.jaw_of(int(f)) == "upper")
    from dentalct.report import build_report

    html = build_report(an, tmp_path / "r.html", fusion=bad, figures=False).read_text(encoding="utf-8")
    assert "Скан верхньої щелепи може бути дзеркальним" in html


# ----------------------------------------------------------------------------------------------
# P1-01: renumbering only by confirmed changes, never merging teeth
# ----------------------------------------------------------------------------------------------

def _e2_scan(phantom, folder):
    """E2: the scan without 17, its first molar called 17."""
    crowns = ios_crowns(phantom)
    up = crowns["upper"]
    up.pop(17)
    up[17] = up.pop(16)
    write_ios_crowns(crowns, folder, "PH")


def test_e2_the_scan_s_wrong_number_changes_nothing_and_merging_is_refused(phantom, analysis, tmp_path):
    _e2_scan(phantom, tmp_path / "scan")
    res = fuse(phantom.labels, [tmp_path / "scan"], tmp_path / "out", "PH", log=lambda *a: None,
               **_cleared(phantom.labels))
    prop = res["numbering_proposal"]
    assert prop["changes"] == [[16, 17]]
    assert {"kind": "merge", "teeth": [16, 17], "to": 17} in prop["problems"]
    with pytest.raises(RenumberingError, match="merge two teeth"):
        renumber_from_scan(phantom.labels, res, {16: 17})
    with pytest.raises(RenumberingError, match="not what the scan proposes"):
        renumber_from_scan(phantom.labels, res, {26: 27})
    with pytest.raises(RenumberingError, match="no confirmed change"):
        renumber_from_scan(phantom.labels, res, {})
    # the report of an analysis with this scan names the proposal and why it cannot be applied
    from dentalct.report import build_report

    full = fuse(phantom.labels, [tmp_path / "scan"], tmp_path / "out2", "PH", analysis=analysis, log=lambda *a: None)
    html = build_report(analysis, tmp_path / "r.html", fusion=full, figures=False).read_text(encoding="utf-8")
    assert "Номери КПКТ не змінено" in html and "16 → 17" in html and "стали б одним зубом 17" in html
    # the planner file in the scan's frame never joins the crown called 17 to CBCT 17's root: it sits on CBCT 16
    # (review minor 11; author mutants m11a, m11b) - 17 is not assessed, and 16, left without a crown, too
    sf = json.loads((tmp_path / "out2" / "PH_planner_scan_frame.json").read_text(encoding="utf-8"))
    assert "17" not in sf["teeth"] and "16" not in sf["teeth"], sorted(sf["teeth"])
    assert sf["not_assessed"]["teeth.17"] == ["dependency:scan_numbering"]
    assert sf["not_assessed"]["teeth.16"] == ["dependency:scan_crown"]


def test_a_confirmed_renumbering_is_applied_journalled_and_reported(tmp_path, capsys):
    """Via the CLI: the CBCT map with 12 and 13 swapped.  The proposal changes nothing; the doctor's confirmed swap
    renumbers the map, writes the journal and a report line per change; a confirmation that merges teeth stops."""
    from dentalct import cli

    assert cli.main(["phantom", str(tmp_path / "ph"), "--name", "swap", "--scan", "--spacing", "0.6"]) == 0
    lab = tmp_path / "ph" / "phantom-swap_cbct_labels.nii.gz"
    img = sitk.ReadImage(str(lab))
    sitk.WriteImage(_relabel(img, lambda a: np.where(a == 12, 13, np.where(a == 13, 12, a))), str(lab))
    image = tmp_path / "ph" / "phantom-swap_cbct.nii.gz"
    # the phantom's record vouches for its own label map: written again for the map with the swapped numbers, as
    # `dentalct phantom` writes it
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_json
    from dentalct.qa import orientation as OQ

    write_json(OQ.phantom_record_path(image), OQ.phantom_record(study_id_from_path(image).study_id,
                                                                PV.image_digest(read_image(image)),
                                                                PV.image_digest(sitk.ReadImage(str(lab)))))
    base = ["analyze", "--image", str(image), "--labels", str(lab), "--no-figures", "--scan", str(tmp_path / "ph" / "scan"),
            "--renumber-from-scan"]
    capsys.readouterr()
    out = tmp_path / "a"
    assert cli.main(base + ["--out", str(out)]) == 0
    console = capsys.readouterr().out
    assert "the CBCT numbers stay" in console and "--confirm-renumbering 12:13,13:12" in console
    assert not (out / "phantom-swap_cbct_labels_scan_numbering.nii.gz").exists()
    a = json.loads((out / "phantom-swap_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["provenance"]["inputs"]["labels_renumbered_from_scan"] is False
    assert "Номери КПКТ не змінено" in (out / "phantom-swap_cbct_report.html").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="--by"):
        cli.main(base + ["--out", str(tmp_path / "x"), "--confirm-renumbering", "12:13,13:12"])
    with pytest.raises(SystemExit, match="merge two teeth") as refused:
        cli.main(base + ["--out", str(tmp_path / "y"), "--confirm-renumbering", "12:13", "--by", "D1"])
    assert isinstance(refused.value.code, str)       # a message: the process exits with status 1 (recheck N7)
    assert not (tmp_path / "y" / "phantom-swap_cbct_labels_scan_numbering.nii.gz").exists()
    out = tmp_path / "b"
    assert cli.main(base + ["--out", str(out), "--confirm-renumbering", "12:13,13:12", "--by", "D1"]) == 0
    assert (out / "phantom-swap_cbct_labels_scan_numbering.nii.gz").exists()
    j = json.loads((out / "phantom-swap_cbct_renumbering.json").read_text(encoding="utf-8"))
    assert j["schema_version"] == "ct_renumbering.v1" and j["changes"] == [[12, 13], [13, 12]]
    assert j["confirmed_by"] == "D1" and j["labels_sha256"] != j["labels_scan_numbering_sha256"]
    assert j["intraoral_scans"] and all(len(h) == 64 for files in j["intraoral_scans"] for h in files)
    a = json.loads((out / "phantom-swap_cbct_analysis.json").read_text(encoding="utf-8"))
    ren = a["provenance"]["inputs"]["renumbering"]
    assert ren["changes"] == [[12, 13], [13, 12]] and ren["event_id"] == j["event_id"] and "confirmed_by" not in ren
    html = (out / "phantom-swap_cbct_report.html").read_text(encoding="utf-8")
    assert "підтвердив лікар" in html and "<li>12 → 13</li>" in html and "<li>13 → 12</li>" in html
    assert "D1" not in html                          # who confirmed it: the journal only (review, minor 4)
    # the symmetric phantom: the scan's side is not determined, and the change made there is said (review, S3)
    assert j["jaws_with_doubtful_scan_side"] == ["upper"] and "Зміну підтверджено для щелепи" in html
    assert "нічого не змінюють" not in html


# ----------------------------------------------------------------------------------------------
# P1-02: the scan as an input
# ----------------------------------------------------------------------------------------------

def _doc(folder, name, **kw):
    doc = {"schema": "dental-seg/2.0", "tags": [], "meta": {"status": "reviewed", "producer": {"tool": "dental-seg",
                                                                                              "version": "0.0.0-test"}},
           "mesh": {"units_detected": "mm", "scale_to_mm": 1.0}, "quality": {"flags": []}, "labels": []}
    for k, v in kw.items():
        doc[k] = v
    (folder / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")


def test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status(phantom, analysis,
                                                                                            tmp_path):
    scan = tmp_path / "scan"
    write_ios_crowns(ios_crowns(phantom), scan, "PH")
    for jaw in ("upper", "lower"):
        _doc(scan, f"PH_{jaw}")
    kw = dict(log=lambda *a: None, **_cleared(phantom.labels))
    res = fuse(phantom.labels, [scan], tmp_path / "o0", "PH", **kw)
    assert res["scan_inputs"][0]["warnings"] == [] and len(res["scan_inputs"][0]["documents"]) == 2
    _doc(scan, "PH_upper", tags=["deferred", "orientation_uncertain"],
         meta={"status": "auto", "deferred_reason": "orientation_uncertain"})
    with pytest.raises(ScanInputError, match="deferred"):
        fuse(phantom.labels, [scan], tmp_path / "o1", "PH", **kw)
    _doc(scan, "PH_upper", mesh={"units_detected": "inch", "scale_to_mm": 25.4})
    with pytest.raises(ScanInputError, match="not in millimetres"):
        fuse(phantom.labels, [scan], tmp_path / "o2", "PH", **kw)
    _doc(scan, "PH_upper", meta={"status": "auto"}, quality={"flags": [{"code": "orientation_uncertain"}]})
    lines: list[str] = []
    out = tmp_path / "o3"
    res = fuse(phantom.labels, [scan], out, "PH", analysis=analysis, log=lines.append)
    entry = res["scan_inputs"][0]
    assert entry["warnings"] == ["status:auto", "orientation_uncertain"]
    assert any("status auto" in x for x in lines) and any("orientation" in x for x in lines)
    # the scan's files in both fusion files, by sha256 only - no name of the scan
    fu = json.loads((out / "PH_fusion.json").read_text(encoding="utf-8"))
    sf = json.loads((out / "PH_planner_scan_frame.json").read_text(encoding="utf-8"))
    for doc in (fu, sf):
        scans = doc["provenance"]["inputs"]["intraoral_scans"]
        assert scans[0]["files_sha256"] == entry["files_sha256"] and len(entry["files_sha256"]) == len(
            list((scan / "crowns").glob("*.stl")))
        assert scans[0]["documents"][0]["status"] in ("auto", "reviewed")
        assert "PH_upper" not in json.dumps(scans)
    assert "provenance" in analysis and "intraoral_scans" not in analysis["provenance"]["inputs"]
    # another scan, another hash
    other = tmp_path / "other"
    write_ios_crowns(ios_crowns(phantom, seed=5), other, "PH")
    res2 = fuse(phantom.labels, [other], tmp_path / "o4", "PH", **kw)
    assert res2["scan_inputs"][0]["files_sha256"] != entry["files_sha256"]
    assert res2["scan_inputs"][0]["warnings"] == ["no_document"]
    # the report says it
    from dentalct.report import build_report

    html = build_report(analysis, tmp_path / "r.html", fusion=res, figures=False).read_text(encoding="utf-8")
    assert "статус «auto»" in html and "не визначив орієнтації скану" in html


def test_a_document_s_free_text_never_reaches_the_outputs(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"schema": "free text name2090", "tags": ["deferred", "a name with spaces",
                                                                     "card2091"],
                             "meta": {"status": "reviewed by name2090", "deferred_reason": "card2091 said so",
                                      "producer": {"tool": "dental-seg", "version": "x y"}}}), encoding="utf-8")
    info, problems, warnings = scan_document(p)
    assert info["schema"] is None and info["status"] is None and info["producer"] == {"tool": "dental-seg"}
    assert info["tags"] == ["deferred"] and problems == ["dental-seg deferred this scan"]
    assert warnings == ["status_unknown"]
    # units and reasons: dental-seg's words only (review of stages 2-3, minor 1); a code-like card number is no tag
    p.write_text(json.dumps({"mesh": {"units_detected": "name2090 card2091", "scale_to_mm": "card2091"},
                             "meta": {"deferred_reason": "card-20910042"}, "tags": ["card20910042"]}), encoding="utf-8")
    info, problems, _ = scan_document(p)
    text = json.dumps([info, problems])
    assert "2091" not in text and "2090" not in text and info["tags"] == [] and len(problems) == 2
    assert info["units_detected"] == "other" and info["scale_to_mm"] == "other"
    # a document not shaped as dental-seg writes it is refused (minor 3): never iterated by character
    for bad in ({"tags": 5}, {"tags": "deferred"}, {"quality": {"flags": 5}}, {"meta": [1]}):
        p.write_text(json.dumps(bad), encoding="utf-8")
        assert any("malformed" in x for x in scan_document(p)[1]), bad
    # dental-seg's flag of a mirrored scan, and a deferred scan by its flag
    p.write_text(json.dumps({"meta": {"status": "reviewed"}, "quality": {"flags": [{"code": "chirality_conflict"}]}}),
                 encoding="utf-8")
    assert scan_document(p)[2] == ["seg_possibly_mirrored"]
    p.write_text(json.dumps({"quality": {"flags": [{"code": "scan_deferred"}]}}), encoding="utf-8")
    assert scan_document(p)[1] == ["dental-seg deferred this scan"]
    # the units and the scale each refuse a scan not in millimetres (recheck of stages 2-3, N9, mutants D2n, D3n)
    for mesh in ({"units_detected": "cm", "scale_to_mm": 1.0}, {"units_detected": "mm", "scale_to_mm": 10.0}):
        p.write_text(json.dumps({"mesh": mesh}), encoding="utf-8")
        assert any("not in millimetres" in x for x in scan_document(p)[1]), mesh


def test_the_vocabulary_is_dental_seg_s(tmp_path):
    """The copies of dental-seg's tags, statuses, reasons, units and mirror flags equal its schema's."""
    from dentalct import fusion as FU

    schema = Path(__file__).resolve().parents[2] / "dental-seg" / "src" / "dentalseg" / "schemas" / \
        "dental-seg-2.0.schema.json"
    if not schema.is_file():
        pytest.skip("dental-seg is not next to dental-ct")
    sch = json.loads(schema.read_text(encoding="utf-8"))
    pr = sch["properties"]
    assert set(FU.SEG_TAGS) == set(pr["tags"]["items"]["enum"])
    assert set(FU.SEG_STATUSES) == set(pr["meta"]["properties"]["status"]["enum"])
    assert set(FU.SEG_DEFERRED_REASONS) == set(pr["meta"]["properties"]["deferred_reason"]["anyOf"][0]["enum"])
    assert set(FU.SEG_UNITS) == set(pr["mesh"]["properties"]["units_detected"]["anyOf"][0]["enum"])
    codes = set(sch["$defs"]["flag"]["properties"]["code"]["enum"])
    assert set(FU.SEG_MIRROR_FLAGS) <= codes and {"orientation_uncertain", "scan_deferred"} <= codes


def test_a_scan_that_does_not_read_is_named_by_its_place_only(phantom, tmp_path):
    """Minor 2: a missing path, or a mesh whose labels do not match it, is refused as "scan i of n" - never by its
    name or path, which may carry a card number."""
    kw = dict(log=lambda *a: None, **_cleared(phantom.labels))
    with pytest.raises(ScanInputError, match="scan 1 of 1: no such file") as e:
        fuse(phantom.labels, [tmp_path / "card2091_upper"], tmp_path / "o", "PH", **kw)
    assert "card2091" not in str(e.value)
    import trimesh

    folder = tmp_path / "s"
    folder.mkdir()
    trimesh.Trimesh(np.eye(3), np.array([[0, 1, 2]]), process=False).export(folder / "card2091_upper.ply")
    (folder / "card2091_upper.json").write_text(json.dumps({"labels": [11, 11]}), encoding="utf-8")
    with pytest.raises(ScanInputError, match="scan 1 of 1: cannot be read") as e:
        fuse(phantom.labels, [folder], tmp_path / "o2", "PH", **kw)
    assert "card2091" not in str(e.value)


# ----------------------------------------------------------------------------------------------
# P1-04, P1-05: the canal of the tooth's side; a canal the segmentation did not find
# ----------------------------------------------------------------------------------------------

def _world(img, zyx: np.ndarray) -> np.ndarray:
    """LPS millimetres of (z, y, x) voxel indices."""
    D = np.array(img.GetDirection()).reshape(3, 3)
    return np.array(img.GetOrigin()) + (zyx[:, ::-1].astype(float) * np.array(img.GetSpacing())) @ D.T


def test_a_lower_tooth_is_measured_to_the_canal_of_its_side(analysis, phantom):
    """P1-04 (M8): each lower tooth's root-to-canal distance is the distance to the canal of its own side, computed
    here from the label map - not to the other side's canal across the arch (the gate's mutant S1 swapped the two
    canals and passed the earlier form of this test, which looked at the root point only)."""
    from scipy.spatial import cKDTree

    arr = sitk.GetArrayFromImage(phantom.labels)
    trees = {v: cKDTree(_world(phantom.labels, np.argwhere(arr == v))) for v in (L.CANAL_LEFT, L.CANAL_RIGHT)}
    sc = analysis["structures"]["sinus_canal"]
    lower = {int(f): r for f, r in sc.items() if L.jaw_of(int(f)) == "lower"}
    assert lower and all(r["structure"] == "canal" for r in lower.values())
    measured = 0
    for f, r in lower.items():
        own = L.CANAL_LEFT if L.side_of(f) == "left" else L.CANAL_RIGHT
        other = L.CANAL_RIGHT if own == L.CANAL_LEFT else L.CANAL_LEFT
        x = r["closest_point"][0]            # LPS: +x is the patient's left
        assert (x > 0) == (L.side_of(f) == "left"), (f, x)
        d_own, d_other = trees[own].query(r["closest_point"])[0], trees[other].query(r["closest_point"])[0]
        v = r.get("min_root_distance_mm")
        if v is not None:
            measured += 1
            assert abs(v - d_own) < 1.0 and v < d_other - 5.0, (f, v, d_own, d_other)
    assert measured                              # some distance is above the resolution limit on the phantom


def test_a_side_without_a_valid_ray_is_not_assessed_never_left_out(analysis, monkeypatch):
    """P1-06 (the gate's mutant B4): at a level where no ray of a side reaches bone without another tooth, the side
    stays in the result, not assessed with its reason - never missing, which would read as nothing to say."""
    from dentalct.analysis import bone as B
    from dentalct.analysis.frame import frame_for

    case, frames = analysis["_case"], analysis["_frames"]
    monkeypatch.setattr(B, "_ray", lambda *a, **k: {"valid": False})
    r = B.thickness_at(case, analysis["teeth"][11], frame_for(frames, 11), 3.0)
    assert set(r) == {"buccal", "lingual"}
    for e in r.values():
        assert e["bone_present"] is None and e.get("thickness_mm") is None
        assert e["not_assessed"]["thickness_mm"] == ["dependency:roots_at_level"]


def test_a_canal_the_segmentation_did_not_find_leaves_its_teeth_not_assessed_and_flags_the_study(phantom):
    """E3: the right canal removed.  44, 45 and 47 have the relation not assessed with the reason; the left side is
    measured to the left canal (M8 would measure the right side to it); the study has a flag."""
    from dentalct.analysis import analyze_case
    from dentalct.params import load_reasons

    lab = _relabel(phantom.labels, lambda a: np.where(a == L.CANAL_RIGHT, L.MANDIBLE, a))
    res = analyze_case(phantom.hu, lab, "phantom:e3", trust_phantom_id=True, log=lambda *a: None)
    sc = res["structures"]["sinus_canal"]
    right = {int(f): r for f, r in sc.items() if L.jaw_of(int(f)) == "lower" and L.side_of(int(f)) == "right"}
    left = {int(f): r for f, r in sc.items() if L.jaw_of(int(f)) == "lower" and L.side_of(int(f)) == "left"}
    assert set(right) == {44, 45, 47}
    for r in right.values():
        assert r["min_root_distance_mm"] is None and r["relation"] is None
        assert r["not_assessed"]["min_root_distance_mm"] == ["not_found:canal_right"]
    # the left side is measured to the left canal (a value, or below the resolution limit - never "not found")
    assert left and not any("not_found" in json.dumps(r.get("not_assessed")) for r in left.values())
    assert any(r.get("min_root_distance_mm") is not None for r in left.values())
    fl = [f for f in res["flags"] if f["code"] == "structure_not_found"]
    assert len(fl) == 1 and fl[0]["data"]["teeth"] == [44, 45, 47] and fl[0]["severity"] == "attention"
    assert load_reasons().text("not_found:canal_right") == \
        "не оцінено («канал нижньої щелепи справа» не знайдено в сегментації)"


def test_the_report_names_the_patient_s_side():
    """M20: the side words of a tooth's section."""
    from dentalct.report import patient_side

    assert patient_side(16) == patient_side(46) == "права сторона пацієнта"
    assert patient_side(26) == patient_side(36) == "ліва сторона пацієнта"


def test_a_canal_without_a_side_stays_without_one_and_is_measured_limited(phantom):
    """P3-02: no midline to split a canal class without side: the pieces keep no side (never all "left"); the
    analysis measures the lower teeth to that canal and limits the values."""
    from dentalct.analysis import analyze_case
    from dentalct.postprocess import split_unsided_canal

    arr = np.zeros((20, 20, 20), dtype=np.uint8)
    arr[5:8, 5:8, 2:6] = L.CANAL_UNSIDED
    arr[5:8, 5:8, 12:16] = L.CANAL_UNSIDED
    img = sitk.GetImageFromArray(arr)
    out, rep = split_unsided_canal(arr, img)
    assert np.array_equal(out, arr) and rep["canal_unsided"] == 2 and rep["canal_split_midline_x"] is None
    lab = _relabel(phantom.labels, lambda a: np.where(np.isin(a, L.CANALS), L.CANAL_UNSIDED, a))
    res = analyze_case(phantom.hu, lab, "phantom:unsided", trust_phantom_id=True, log=lambda *a: None)
    lower = [r for f, r in res["structures"]["sinus_canal"].items() if L.jaw_of(int(f)) == "lower"]
    measured = [r for r in lower if r["min_root_distance_mm"] is not None]
    assert lower and not any("not_found" in json.dumps(r.get("not_assessed")) for r in lower)
    assert measured and all(r["limited"]["min_root_distance_mm"] == ["dependency:canal_side"] for r in measured)
    # the implant site of 46: a canal without a side is no canal not found (recheck of stages 2-3, N9, mutant NS6)
    site = {e["fdi"]: e for e in res["structures"]["implant_sites"] if e.get("status") == "site"}[46]
    for key in ("crest_to_canal_mm", "available_length_mm"):
        assert site[key] is None and site["not_assessed"][key] == ["dependency:canal_side"], site


# ----------------------------------------------------------------------------------------------
# P1-06, P3-01: the bone profile and the thickness ray
# ----------------------------------------------------------------------------------------------

def _stub_case():
    from dentalct.analysis.status import resolution
    from dentalct.params import load_params

    P = load_params()
    return types.SimpleNamespace(P=P, res=resolution(P, 0.3, 0.3))


def test_an_unknown_level_of_the_bone_profile_is_never_filled_from_a_neighbour():
    from dentalct.analysis.bone import dehiscence_fenestration

    case = _stub_case()
    hs = [round(10.0 - 0.5 * i, 2) for i in range(12)]
    covered = [1.2] * 12
    # all known: the margin at the first level, 0.5 mm below the CEJ
    out = dehiscence_fenestration(case, {"buccal": covered, "lingual": covered, "height_mm": hs}, 10.5, False)
    assert out["buccal"]["margin_below_cej_mm"] == 0.5
    # the levels next to the CEJ could not be measured: the bone may begin there - not assessed, never a margin
    # from the neighbours' values (a filled profile gave 0.5 mm here, M30) nor from the first measured level (2.0)
    unknown_top = [None, None, None] + [1.2] * 9
    out = dehiscence_fenestration(case, {"buccal": unknown_top, "lingual": covered, "height_mm": hs}, 10.5, False)
    b = out["buccal"]
    assert b["margin_below_cej_mm"] is None and b["not_assessed"]["margin_below_cej_mm"] == ["dependency:bone_thickness"]
    assert out["lingual"]["margin_below_cej_mm"] == 0.5
    # fewer than three known levels: the side is there, not assessed - never left out
    few = [None] * 10 + [1.2, 1.2]
    out = dehiscence_fenestration(case, {"buccal": few, "lingual": covered, "height_mm": hs}, 10.5, False)
    assert "buccal" in out and out["buccal"]["not_assessed"]["margin_below_cej_mm"] == ["dependency:bone_thickness"]
    # no covered run, and unknown levels: "no bone over the root" is not established
    bare = [0.0, None] * 6
    out = dehiscence_fenestration(case, {"buccal": bare, "lingual": covered, "height_mm": hs}, 10.5, False)
    assert out["buccal"]["not_assessed"]["margin_below_cej_mm"] == ["dependency:bone_thickness"]
    assert "dehiscence" not in out["buccal"] or out["buccal"]["dehiscence"] is None


def test_a_ray_that_ends_inside_bone_gives_at_least_its_length(analysis, monkeypatch):
    from dentalct.analysis import bone as B
    from dentalct.analysis.frame import frame_for

    case, frames = analysis["_case"], analysis["_frames"]
    t = analysis["teeth"][11]
    limited = []
    rays = case.P["bone_rays"]                                  # the ray's length: configs/thresholds.yaml (P1-11)
    for ray_len in np.arange(1.0, 8.0, 0.5):                  # a ray ending inside the bone around the root
        shorter = case.P.with_changes("bone_rays", value={**rays, "length_mm": float(ray_len)})
        monkeypatch.setattr(case, "params", shorter)
        r = B.thickness_at(case, t, frame_for(frames, 11), 3.0)
        limited += [s for s, e in r.items() if (e.get("limited") or {}).get("thickness_mm") == ["ray_limit"]]
    assert limited
    monkeypatch.undo()
    r = B.thickness_at(case, t, frame_for(frames, 11), 3.0)
    assert not any("ray_limit" in (e.get("limited") or {}).get("thickness_mm", []) for e in r.values())
    assert set(r) == {"buccal", "lingual"}


# ----------------------------------------------------------------------------------------------
# P1-12: the numbering checks reach the analysis, the report and the planner file
# ----------------------------------------------------------------------------------------------

def test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner(phantom, tmp_path):
    from dentalct.analysis import analyze_case
    from dentalct.analysis.pipeline import planner_export, to_json
    from dentalct.report import build_report

    lab = _relabel(phantom.labels, lambda a: np.where(a == 37, 47, np.where(a == 47, 37, a)))
    res = analyze_case(phantom.hu, lab, "phantom:p112", trust_phantom_id=True, log=lambda *a: None)
    checks = res["qa"]["numbering_checks"]
    assert {"kind": "side", "tooth": 47, "side": "left"} in checks
    assert any(f["code"] == "numbering_check" for f in res["flags"])
    # the checks' numbers are protective and pending: the limit says so too (P1-11)
    assert res["teeth"][47]["limited"]["numbering"] == ["qa_limited:numbering_check", "param_pending:numbering_checks"]
    pl = to_json(planner_export(res))
    assert pl["teeth"]["47"]["limited"]["numbering"] == ["qa_limited:numbering_check", "param_pending:numbering_checks"]
    assert {"kind": "side", "tooth": 47, "side": "left"} in pl["qa"]["numbering_checks"]     # review of stage 4, S1
    html = build_report(res, tmp_path / "r.html", figures=False).read_text(encoding="utf-8")
    assert "Перевірка нумерації" in html and "47 — ліворуч від середньої лінії пацієнта" in html     # minor 8


def test_the_phantom_s_own_numbering_passes_the_checks(analysis):
    assert "numbering_checks" not in analysis["qa"]


# ----------------------------------------------------------------------------------------------
# Review of stages 2-3 of the audit of 17.11.2026: the mirror check, wrong sides, missing structures, renumbering
# ----------------------------------------------------------------------------------------------

def _write_labelled(teeth: dict, folder: Path, name: str, stray: int | None = None) -> None:
    """One labelled mesh (``<name>.ply`` + ``<name>.json``); ``stray``: three more vertices with that number on no
    face."""
    import trimesh

    Vs, Fs, labs, off = [], [], [], 0
    for f, (V, F) in teeth.items():
        Vs.append(V)
        Fs.append(F + off)
        labs += [f] * len(V)
        off += len(V)
    V, F = np.vstack(Vs), np.vstack(Fs)
    if stray is not None:
        V = np.vstack([V, V[:3] + 0.01])
        labs += [stray] * 3
    folder.mkdir(parents=True, exist_ok=True)
    trimesh.Trimesh(V, F, process=False).export(folder / f"{name}.ply")
    (folder / f"{name}.json").write_text(json.dumps({"labels": labs, "meta": {"status": "reviewed"}}),
                                         encoding="utf-8")


def _strict(path: Path) -> dict:
    def refuse(c):
        raise ValueError(f"not strict JSON: {c}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=refuse)


def test_a_crown_without_faces_neither_switches_the_mirror_check_off_nor_writes_nan(asymmetric, tmp_path):
    """Review S1: three stray vertices labelled 28 (no face) were an empty crown - every fit NaN, the mirrored scan let
    through, NaN in fusion.json.  Such a number is left out and said; the check runs as without it."""
    ph, an = asymmetric
    crowns = _mirrored(ios_crowns(ph, transform=random_rigid(np.random.default_rng(7), 25, 30)))
    lines: list[str] = []
    for stray, name in ((None, "clean"), (28, "stray")):
        _write_labelled(crowns["upper"], tmp_path / name, "PH_upper", stray)
        res = fuse(ph.labels, [tmp_path / name], tmp_path / f"o_{name}", "PH", analysis=an, log=lines.append)
        h = res["upper"]["handedness"]
        assert h["state"] == "mirrored_copy_fits_better" and h["possibly_mirrored"], (name, h)
        assert np.isfinite(h["crown_fit_mean_mm"]) and np.isfinite(h["mirrored_copy_crown_fit_mean_mm"])
        _strict(tmp_path / f"o_{name}" / "PH_fusion.json")
        sf = _strict(tmp_path / f"o_{name}" / "PH_planner_scan_frame.json")
        assert all("possibly_mirrored" in t["limited"]["registration"] for t in sf["teeth"].values())
    assert res["scan_inputs"][0]["crowns_without_faces"] == [28]
    assert any("no face" in x for x in lines)


def test_the_mirror_check_says_when_it_cannot_tell(asymmetric, phantom, analysis, tmp_path):
    """Review S2: three outcomes.  On the asymmetric upper arch (22 missing) the true scan fits better than its
    mirrored copy and the mirrored scan worse; on a symmetric arch the two fit within a crown's own fit -
    "undetermined", and the jaw is limited (handedness_undetermined) whichever way the scan was exported."""
    ph, an = asymmetric
    crowns = ios_crowns(ph, transform=random_rigid(np.random.default_rng(7), 25, 30))
    write_ios_crowns(crowns, tmp_path / "true", "PH")
    write_ios_crowns(_mirrored(crowns), tmp_path / "mirrored", "PH")
    good = fuse(ph.labels, [tmp_path / "true"], tmp_path / "o1", "PH", analysis=an, log=lambda *a: None)
    bad = fuse(ph.labels, [tmp_path / "mirrored"], tmp_path / "o2", "PH", analysis=an, log=lambda *a: None)
    g, b = good["upper"]["handedness"], bad["upper"]["handedness"]
    assert g["state"] == "given_fits_better" and not g["possibly_mirrored"], g
    assert b["state"] == "mirrored_copy_fits_better" and b["possibly_mirrored"], b
    assert g["margin_mm"] > 0 and g["crowns_compared"] >= 3
    # the symmetric phantom: the check cannot tell, for the true scan and for the mirrored one
    sym = ios_crowns(phantom, transform=random_rigid(np.random.default_rng(3), 25, 30))
    write_ios_crowns(sym, tmp_path / "sym", "PH")
    write_ios_crowns(_mirrored(sym), tmp_path / "symm", "PH")
    lines: list[str] = []
    for folder in ("sym", "symm"):
        res = fuse(phantom.labels, [tmp_path / folder], tmp_path / f"o_{folder}", "PH", analysis=analysis,
                   log=lines.append)
        for jaw in ("upper", "lower"):
            h = res[jaw]["handedness"]
            assert h["state"] == "undetermined" and not h["possibly_mirrored"] and h["why"], (folder, jaw, h)
        sf = json.loads((tmp_path / f"o_{folder}" / "PH_planner_scan_frame.json").read_text(encoding="utf-8"))
        assert sf["teeth"] and all(t["limited"]["registration"] == ["handedness_undetermined"]
                                   or "handedness_undetermined" in t["limited"]["registration"]
                                   for t in sf["teeth"].values())
    assert any("cannot be told" in x for x in lines)
    from dentalct.report import build_report

    html = build_report(analysis, tmp_path / "r.html", fusion=res, figures=False).read_text(encoding="utf-8")
    assert "Не визначено, чи скан верхньої щелепи не дзеркальний: скан і його дзеркальна копія лягають" in html


def test_a_mirrored_copy_that_does_not_register_leaves_the_check_undetermined(phantom, analysis, tmp_path):
    """Review S2, the third way to "undetermined" (author mutant S2c): one side of the lower arch only, in the scan and
    in the CBCT (the other side's teeth lost) - the mirrored copy carries the other side's numbers, none of which the
    CBCT has, so it does not register and nothing can be compared.  The check cannot tell: "undetermined" with that
    reason, never "given_fits_better", and the jaw's teeth are limited (handedness_undetermined)."""
    from dentalct.fusion import cbct_teeth, export_scan_frame, fuse_jaw

    cbct = {f: t for f, t in cbct_teeth(phantom.labels, analysis).items() if f // 10 == 3}
    crowns = ios_crowns(phantom, transform=random_rigid(np.random.default_rng(5), 25, 30))["lower"]
    scan = {f: c for f, c in crowns.items() if f // 10 == 3}
    assert len(set(scan) & set(cbct)) >= 3 and not {L.mirror_fdi(f) for f in scan} & set(cbct)
    r = fuse_jaw(scan, cbct, "lower")
    assert "error" not in r and r["teeth"], r.get("error")
    h = r["handedness"]
    assert h["state"] == "undetermined" and not h["possibly_mirrored"], h
    assert h["why"] == "the mirrored copy does not register: fewer than 3 teeth numbered in both", h
    sf = export_scan_frame({"lower": r, "scan_inputs": []}, cbct, scan, analysis, tmp_path, "PH")
    assert sf["teeth"] and all("handedness_undetermined" in t["limited"]["registration"] for t in sf["teeth"].values())
    # the report gives the check's own reason - never "a near-symmetric arch" for a copy that did not register
    import inspect

    from dentalct import fusion as FU
    from dentalct.report import UNDETERMINED_UK, build_report

    html = build_report(analysis, tmp_path / "r.html", fusion={"lower": r}, figures=False).read_text(encoding="utf-8")
    assert ("Не визначено, чи скан нижньої щелепи не дзеркальний: дзеркальну копію скану не вдалося "
            "зареєструвати") in html
    assert "майже симетрична дуга" not in html
    source = inspect.getsource(FU.handedness)
    assert all(f'"{k}"' in source for k in UNDETERMINED_UK), "the report's reasons are the check's own"


def test_dental_seg_s_own_mirror_flag_limits_the_jaw(phantom, analysis, tmp_path):
    scan = tmp_path / "scan"
    write_ios_crowns(ios_crowns(phantom), scan, "PH")
    _doc(scan, "PH_upper", quality={"flags": [{"code": "possibly_mirrored", "target": "scan"}]})
    _doc(scan, "PH_lower")
    res = fuse(phantom.labels, [scan], tmp_path / "o", "PH", analysis=analysis, log=lambda *a: None)
    assert res["upper"]["handedness"]["possibly_mirrored"] and res["upper"]["handedness"]["dental_seg_flag"]
    sf = json.loads((tmp_path / "o" / "PH_planner_scan_frame.json").read_text(encoding="utf-8"))
    up = [t for f, t in sf["teeth"].items() if L.jaw_of(int(f)) == "upper"]
    assert up and all("possibly_mirrored" in t["limited"]["registration"] for t in up)


def test_a_tooth_on_the_wrong_side_is_not_measured_to_the_canal_of_its_number(phantom, tmp_path):
    """Review S4: 37 and 47 swapped - each sits on the other side, so the canal of its number's side is the far one;
    those relations are not assessed (dependency:numbering_check), no plain value and no "possible contact".  The
    impacted 38 numbered 48 (recheck N9, mutant NS4): its eruption record's canal relation too."""
    from dentalct.analysis import analyze_case

    swap = {37: 47, 47: 37, 38: 48}
    lab = _relabel(phantom.labels, lambda a: np.vectorize(lambda v: swap.get(int(v), int(v)), otypes=[a.dtype])(a))
    res = analyze_case(phantom.hu, lab, "phantom:p37", trust_phantom_id=True, log=lambda *a: None)
    named = {c["tooth"] for c in res["qa"]["numbering_checks"] if c["kind"] == "side"}
    assert {37, 47, 48} <= named
    for f in (37, 47):
        r = res["structures"]["sinus_canal"][f]
        assert r["min_root_distance_mm"] is None and r.get("relation") is None and "suspicion" not in r
        assert r["not_assessed"]["min_root_distance_mm"] == ["dependency:numbering_check"]
    canal48 = res["structures"]["eruption"][48]["canal"]
    assert canal48["min_root_distance_mm"] is None and "suspicion" not in canal48, canal48
    assert canal48["not_assessed"]["min_root_distance_mm"] == ["dependency:numbering_check"], canal48
    others = [f for f in res["structures"]["sinus_canal"] if f not in named]
    assert others and all("numbering_check" not in json.dumps(res["structures"]["sinus_canal"][f]) for f in others)
    # the report names the relation that is not assessed in words, never by its key (review minor 7)
    from dentalct.report import build_report

    html = build_report(res, tmp_path / "r.html", figures=False).read_text(encoding="utf-8")
    assert "відношення кореня до структури" in html and ">relation<" not in html


def test_a_tooth_on_the_wrong_side_keeps_no_possible_contact_with_the_other_side_s_canal(phantom):
    """Author mutant S4b: with every distance below the resolution limit (a floor of 100 mm - stricter than the
    release's, so allowed), every relation of a lower tooth is "possible contact" - except those of 37 and 47,
    swapped: the canal of their number's side is the other side's, so that suspicion says nothing and goes with the
    value."""
    from dentalct.analysis import analyze_case
    from dentalct.params import load_params

    P = load_params()
    P = P.with_changes("resolution_limit_mm", value={**P["resolution_limit_mm"], "floor_mm": 100.0})
    lab = _relabel(phantom.labels, lambda a: np.where(a == 37, 47, np.where(a == 47, 37, a)))
    res = analyze_case(phantom.hu, lab, "phantom:p37b", trust_phantom_id=True, log=lambda *a: None, params=P)
    sc = res["structures"]["sinus_canal"]
    assert all("suspicion" not in sc[f] for f in (37, 47)), {f: sc[f] for f in (37, 47)}
    below = [f for f in sc if L.jaw_of(f) == "lower" and f not in (37, 47)
             and "below_resolution" in (sc[f].get("not_assessed") or {}).get("min_root_distance_mm", [])]
    assert len(below) >= 3, below
    assert all(sc[f].get("suspicion") == "possible_contact" for f in below), {f: sc[f] for f in below}


def test_an_implant_site_without_its_canal_has_no_distance_and_no_length(phantom, tmp_path):
    """Review S5: a site of a missing lower tooth on the side whose canal the segmentation did not find: the distance
    to the canal and the available length are not assessed (not_found:canal_right) - never the length to the end of
    the bone - and the flag names the site."""
    from dentalct.analysis import analyze_case

    lab = _relabel(phantom.labels, lambda a: np.where(a == 46, 0, np.where(a == L.CANAL_RIGHT, 0, a)))
    res = analyze_case(phantom.hu, lab, "phantom:i46", trust_phantom_id=True, log=lambda *a: None)
    sites = {e["fdi"]: e for e in res["structures"]["implant_sites"] if e.get("status") == "site"}
    assert 46 in sites, sorted(sites)
    e = sites[46]
    assert e["crest_to_canal_mm"] is None and e["not_assessed"]["crest_to_canal_mm"] == ["not_found:canal_right"]
    assert e["available_length_mm"] is None and e["not_assessed"]["available_length_mm"] == ["not_found:canal_right"]
    assert e["limited_by"] is None
    fl = [x for x in res["flags"] if x["code"] == "structure_not_found" and x["data"]["structure"] == "canal_right"]
    assert fl and 46 in fl[0]["data"]["sites"] and "ділянок імплантації 46" in fl[0]["text"]
    # the report's row: the distance and the available length both «н/в» - not assessed, never "—" (recheck of
    # stages 2-3, the cosmetic of S5)
    from dentalct.report import NA_CELL, build_report

    html = build_report(res, tmp_path / "r.html", figures=False).read_text(encoding="utf-8")
    row = re.search(r"<tr><td>46</td><td>без зуба</td>.*?</tr>", html)
    assert row and row.group(0).count(NA_CELL) == 2, row and row.group(0)


def test_a_sinus_the_segmentation_did_not_find_flags_the_study(phantom):
    """Review mutant S6: a missing sinus leaves its teeth not assessed and raises the flag, as a missing canal does."""
    from dentalct.analysis import analyze_case

    lab = _relabel(phantom.labels, lambda a: np.where(a == L.SINUS_LEFT, 0, a))
    res = analyze_case(phantom.hu, lab, "phantom:s", trust_phantom_id=True, log=lambda *a: None)
    upper_left = [f for f in res["structures"]["sinus_canal"] if L.jaw_of(f) == "upper" and L.side_of(f) == "left"]
    assert upper_left
    for f in upper_left:
        assert res["structures"]["sinus_canal"][f]["not_assessed"]["relation"] == ["not_found:sinus_left"]
    assert any(x["code"] == "structure_not_found" and x["data"]["structure"] == "sinus_left" for x in res["flags"])


def test_an_upper_implant_site_without_its_sinus_has_no_distance_and_no_length(phantom):
    """Author mutant S5c: the sinus branch of review S5 - 26 healed into bone (a gap between 25 and 27) and the left
    sinus not found: the site's depth to the sinus floor and its available length are not assessed
    (not_found:sinus_left), never the length to the end of the bone, and the flag names the site."""
    from dentalct.analysis import analyze_case

    lab = _relabel(phantom.labels, lambda a: np.where(a == 26, L.MAXILLA, np.where(a == L.SINUS_LEFT, 0, a)))
    res = analyze_case(phantom.hu, lab, "phantom:i26", trust_phantom_id=True, log=lambda *a: None)
    sites = {e["fdi"]: e for e in res["structures"]["implant_sites"] if e.get("status") == "site"}
    assert 26 in sites, sorted(sites)
    e = sites[26]
    na = e["not_assessed"]
    assert e["crest_to_sinus_floor_mm"] is None and na["crest_to_sinus_floor_mm"] == ["not_found:sinus_left"], e
    assert e["available_length_mm"] is None and na["available_length_mm"] == ["not_found:sinus_left"], e
    assert e["limited_by"] is None
    fl = [x for x in res["flags"] if x["code"] == "structure_not_found" and x["data"]["structure"] == "sinus_left"]
    assert fl and 26 in fl[0]["data"]["sites"]


def test_renumbering_refuses_merged_pulps_split_labels_and_other_targets():
    """Review minor 9 and mutant F7: an orphan pulp 117 and a confirmed 16:17 would merge two pulps; a number that is
    two separate parts may hold two teeth; a confirmation must name the scan's own target (16:18 against a proposed
    16:17 is refused)."""
    from dentalct.fusion import renumbering_problems

    arr = np.zeros((10, 10, 30), dtype=np.uint8)
    arr[2:5, 2:5, 2:5], arr[3, 3, 3] = 16, 116
    arr[2:5, 2:5, 10:13] = 117                         # a pulp whose tooth 17 is not in the map
    kinds = {p["kind"] for p in renumbering_problems(np.unique(arr), {16: 17}, None, arr)}
    assert kinds == {"merge_pulp"}
    arr2 = np.zeros_like(arr)
    arr2[2:5, 2:5, 2:5], arr2[2:5, 2:5, 20:23] = 16, 16          # one number, two separate parts
    assert {p["kind"] for p in renumbering_problems(np.unique(arr2), {16: 17}, None, arr2)} == {"split"}
    img = sitk.GetImageFromArray(np.where(arr == 117, 0, arr).astype(np.uint8))
    fusion = {"upper": {"numbering_disagreements": [{"scan": 17, "cbct": 16}], "teeth": {}}}
    with pytest.raises(RenumberingError, match="not what the scan proposes"):
        renumber_from_scan(img, fusion, {16: 18})
    out, changes = renumber_from_scan(img, fusion, {16: 17})
    assert changes == [[16, 17]] and set(np.unique(sitk.GetArrayFromImage(out))) == {0, 17, 117}


# ----------------------------------------------------------------------------------------------
# The reviewer's surviving mutants of stages 2-3, run again on the fixed branch: each kept by a test
# ----------------------------------------------------------------------------------------------

def test_renumbering_refuses_a_tooth_not_in_the_map_and_a_move_to_the_other_jaw():
    """Mutants F5, F6b: a confirmed change of a number no tooth of the map has, or one to the other jaw, is refused."""
    from dentalct.fusion import renumbering_problems

    assert renumbering_problems([16, 26, 36], {15: 14}) == [{"kind": "not_in_map", "tooth": 15}]
    assert renumbering_problems([16, 26, 36], {16: 46}) == [{"kind": "other_jaw", "from": 16, "to": 46}]


def test_a_draft_document_is_unreviewed_and_a_document_in_the_crowns_folder_counts(phantom, tmp_path):
    """Mutants D4, D7: dental-seg's "draft" is a status nobody reviewed, as "auto" is; a scan's document may lie in its
    crowns folder as well as beside it."""
    from dentalct.fusion import scan_input

    scan = tmp_path / "scan"
    write_ios_crowns(ios_crowns(phantom), scan, "PH")
    _doc(scan / "crowns", "PH_upper", meta={"status": "draft"})
    _doc(scan, "PH_lower")
    entry, problems = scan_input(scan)
    assert problems == [] and len(entry["documents"]) == 2
    assert entry["warnings"] == ["status:draft"]


def _profile(buccal, lingual=None):
    hs = [10.0 - 0.5 * i for i in range(len(buccal))]         # every 0.5 mm from the CEJ (10.5 mm) towards the apex
    return {"buccal": list(buccal), "lingual": list(lingual or [1.2] * len(buccal)), "height_mm": hs}


def test_two_known_levels_are_too_few_to_judge_a_side(analysis):
    """Mutant B1: a side whose profile knows two levels only is not assessed, even with nothing unknown above them."""
    from dentalct.analysis.bone import dehiscence_fenestration

    out = dehiscence_fenestration(analysis["_case"], _profile([1.2, 1.2] + [None] * 10), 10.5, False)
    assert out["buccal"]["margin_below_cej_mm"] is None
    assert out["buccal"]["not_assessed"]["margin_below_cej_mm"] == ["dependency:bone_thickness"]
    assert out["lingual"]["margin_below_cej_mm"] == 0.5


def test_an_unknown_level_below_the_margin_limits_the_fenestrations_and_a_side_not_judged_says_why(
        analysis_approved):
    """Mutants B5, B9 (enabled verdicts): a fenestration found above an unknown level is limited, wherever below the
    margin that level lies; a side that cannot be judged says why for the dehiscence and the fenestrations too.
    (Mutant B4 is equivalent: a stretch next to an unknown level always has that level below the margin.)"""
    from dentalct.analysis.bone import dehiscence_fenestration

    case = analysis_approved["_case"]
    #           margin      no bone (1.5 mm)   bone again       unknown, away from the stretch
    buccal = [1.2, 1.2] + [0.0, 0.0, 0.0] + [1.2, 1.2, 1.2] + [1.2, None, 1.2, 1.2]
    out = dehiscence_fenestration(case, _profile(buccal), 10.5, False)
    b = out["buccal"]
    assert b["verdicts"]["fenestrations"]["status"] == "enabled" and b["fenestrations"]
    assert b["limited"]["fenestrations"] == ["dependency:bone_thickness"]
    assert "fenestrations" not in (out["lingual"].get("limited") or {})
    few = dehiscence_fenestration(case, _profile([None] * 10 + [1.2, 1.2]), 10.5, False)["buccal"]
    assert few["verdicts"]["dehiscence"]["status"] == "enabled"
    assert few["dehiscence"] is None and few["not_assessed"]["dehiscence"] == ["dependency:bone_thickness"]
    assert few["not_assessed"]["fenestrations"] == ["dependency:bone_thickness"]


def test_a_reversed_arch_order_limits_its_two_teeth_and_upper_teeth_below_lower_limit_all(phantom):
    """Mutants P4, P5: the teeth an order check names are limited (and no other); with the upper teeth below the lower
    ones every tooth is."""
    from dentalct.analysis import analyze_case

    swap = {15: 16, 16: 15}
    lab = _relabel(phantom.labels, lambda a: np.vectorize(lambda v: swap.get(int(v), int(v)), otypes=[a.dtype])(a))
    res = analyze_case(phantom.hu, lab, "phantom:p4", trust_phantom_id=True, log=lambda *a: None)
    checks = res["qa"]["numbering_checks"]
    assert {"kind": "order", "teeth": [15, 16]} in checks and not [c for c in checks if c["kind"] == "side"]
    limited = {f for f, t in res["teeth"].items() if "qa_limited:numbering_check" in (t.get("limited") or {}).get(
        "numbering", [])}
    assert limited == {15, 16}
    other = {1: 4, 2: 3, 3: 2, 4: 1}                         # each quadrant's number to the other jaw, the same side
    jaws = {f: other[f // 10] * 10 + f % 10 for f in L.PERMANENT_FDI}
    lab2 = _relabel(phantom.labels, lambda a: np.vectorize(lambda v: jaws.get(int(v), int(v)), otypes=[a.dtype])(a))
    res2 = analyze_case(phantom.hu, lab2, "phantom:p5", trust_phantom_id=True, log=lambda *a: None)
    if res2.get("blocked"):
        pytest.fail(f"the swapped jaws were blocked before the numbering checks: {res2['blocked']}")
    assert {"kind": "jaws"} in res2["qa"]["numbering_checks"]
    assert all("qa_limited:numbering_check" in (t.get("limited") or {}).get("numbering", [])
               for t in res2["teeth"].values()) and res2["teeth"]
    # every tooth was measured to the canal or sinus of the other jaw: none of those relations is assessed (recheck
    # of stages 2-3, N9, mutant NS3)
    sc2 = res2["structures"]["sinus_canal"]
    assert sc2 and all(r.get("min_root_distance_mm") is None and "dependency:numbering_check" in
                       (r.get("not_assessed") or {}).get("min_root_distance_mm", []) for r in sc2.values()), sc2
