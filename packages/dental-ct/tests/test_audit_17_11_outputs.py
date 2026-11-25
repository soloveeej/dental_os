"""Dental-ct audit of 17.11.2026, stage 4: what every output says about v0 (P1-07), no surface of a canal (P1-08), two
names for the two planner files (P2-12).  The expected values are spelled out here, not taken from the module under
test (review of stage 4, S1)."""
from __future__ import annotations

import json

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.mesh import NO_SURFACE, export_meshes
from dentalct.synthetic import PhantomConfig, make_phantom

OUTPUTS = ("ABCDEFGH_cbct_segmentation.json", "ABCDEFGH_cbct_analysis.json", "ABCDEFGH_cbct_planner.json",
           "fusion/ABCDEFGH_cbct_fusion.json", "fusion/ABCDEFGH_cbct_planner_scan_frame.json")
PLANNERS = ("ABCDEFGH_cbct_planner.json", "fusion/ABCDEFGH_cbct_planner_scan_frame.json")
# what v0 is, literally (P1-07): not taken from PV.VALIDATION, the constant under test
V0 = {"state": "not_validated", "for_clinical_decisions": False, "validated_on_sirona": False,
      "uncertainty_intervals": False, "volume_review_recorded": False}
# the classes no surface is made of (R-SEG-13 and its extension, Л-6)
CANALS = {3, 4, 92, 101, 102, 103, 104, 105}
NOT_RUN = ["integrity", "modality", "device", "voxel", "coverage", "metal", "image_quality", "out_of_distribution"]


@pytest.fixture(scope="module")
def adult():
    return make_phantom(PhantomConfig(spacing=0.6))


def test_every_output_of_a_run_says_what_v0_is_and_no_canal_gets_a_surface(tmp_path, monkeypatch, adult):
    """P1-07: segmentation, analysis, both planner files and the fusion file carry ``validation`` (not validated, not
    for clinical decisions, not validated on Sirona, no uncertainty intervals, the volume not reviewed); both planner
    files carry ``qa``; the report says it.  P2-12: the two planner files have two format names.  P1-08 (BT-94): the
    meshes hold no canal, and a canal's STL an earlier version left under this study's name goes - another study's
    stays."""
    from test_dentition import _fake_model, _write_input

    from dentalct import cli
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    _fake_model(adult, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(adult, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(adult), tmp_path / "scans", "ABCDEFGH")
    out = tmp_path / "out"
    meshes = out / "meshes"
    meshes.mkdir(parents=True)
    from dentalct.io import save_stl

    tri = (np.eye(3), np.array([[0, 1, 2]]))
    save_stl(meshes / "ABCDEFGH_cbct_canal_left.stl", *tri, header="dentalct canal_left SPACE=LPS")  # an earlier
    save_stl(meshes / "ABCDEFGH_cbct_mental_foramen.stl", *tri, header="dentalct mental_foramen SPACE=LPS")  # version's
    (meshes / "ABCDEFGH_cbct_canal_right.stl").write_bytes(b"solid saved by another program")   # not dental-ct's
    save_stl(meshes / "ZZZZZZZZ_cbct_canal_left.stl", *tri, header="dentalct canal_left SPACE=LPS")  # another study's
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(out), "--meshes", "--no-figures", "--scan",
                     str(tmp_path / "scans")]) == 0
    docs = {name: json.loads((out / name).read_text(encoding="utf-8")) for name in OUTPUTS}
    for name, doc in docs.items():
        assert doc["validation"] == V0, name
    for name in PLANNERS + ("fusion/ABCDEFGH_cbct_fusion.json",):
        qa = docs[name]["qa"]
        assert qa["checks_not_run"] == NOT_RUN, name
        assert qa["status"] == "not_run" and qa["dentition"] == "permanent" and qa["orientation"] == "confirmed", name
    assert docs["ABCDEFGH_cbct_segmentation.json"]["qa"]["checks_not_run"] == NOT_RUN
    assert docs["ABCDEFGH_cbct_planner.json"]["schema_version"] == "planner_export.v1"
    assert docs["fusion/ABCDEFGH_cbct_planner_scan_frame.json"]["schema_version"] == "planner_scan_frame.v1"
    html = (out / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    assert "На Sirona не валідовано" in html and "Об'єм не переглянуто повністю" in html
    names = sorted(p.name for p in meshes.glob("*.stl"))
    assert "ABCDEFGH_cbct_mandible.stl" in names and "ABCDEFGH_cbct_tooth_47.stl" in names
    # dental-ct's old canal files go; another program's file of that name stays (and is said), another study's stays
    assert not [n for n in names if n.startswith("ABCDEFGH_cbct_") and ("canal" in n or "foramen" in n)
                and n != "ABCDEFGH_cbct_canal_right.stl"], names
    assert "ABCDEFGH_cbct_canal_right.stl" in names and "ZZZZZZZZ_cbct_canal_left.stl" in names


def test_an_export_that_says_more_than_v0_has_is_refused(analysis):
    """P1-07: a result without ``validation``, or one that says it is for clinical decisions or validated on Sirona,
    gives no planner file."""
    import copy

    from dentalct.analysis.pipeline import planner_export, to_json
    from dentalct.provenance import ProvenanceError

    p = to_json(planner_export(analysis))
    assert p["validation"] == V0 and p["qa"]["checks_not_run"] == NOT_RUN
    # every key that says more, a missing key, a value of another type, a key v0 does not have, a block that is no
    # object (review of stage 4, M4, mutants M04-M06)
    changes = [{"for_clinical_decisions": True}, {"validated_on_sirona": True}, {"volume_review_recorded": True},
               {"uncertainty_intervals": True}, {"state": "validated"}, {"for_clinical_decisions": 0},
               {"approved_for_surgical_guides": True}]
    for change in changes:
        bad = dict(analysis)
        bad["validation"] = {**copy.deepcopy(analysis["validation"]), **change}
        with pytest.raises(ProvenanceError, match="validation"):
            planner_export(bad)
    for key in V0:
        bad = dict(analysis)
        bad["validation"] = {k: v for k, v in analysis["validation"].items() if k != key}
        with pytest.raises(ProvenanceError, match=f"validation.{key}"):
            planner_export(bad)
    bad = {k: v for k, v in analysis.items() if k != "validation"}
    with pytest.raises(ProvenanceError, match="validation"):
        planner_export(bad)
    # a block that is no object is refused as such - also one that names every key (author mutant M4c)
    for wrong in ([1], "not_validated", list(V0)):
        with pytest.raises(ProvenanceError, match="validation \\(not an object\\)"):
            planner_export({**analysis, "validation": wrong})
    # two extra keys of different types (a library call's dict): named, never a TypeError (recheck of stage 4, F6)
    with pytest.raises(ProvenanceError, match="not of v0"):
        planner_export({**analysis, "validation": {**V0, 1: True, "x": True}})


def test_a_blocked_planner_file_carries_its_qa_and_validation(adult):
    """A study the orientation check blocks: the planner file holds the status, its reasons, ``qa`` and
    ``validation``."""
    from dentalct.analysis import analyze_case
    from dentalct.analysis.pipeline import planner_export, to_json

    res = analyze_case(adult.hu, adult.labels, "ABCDEFGH_cbct", log=lambda *a: None)      # a clinic study, unconfirmed
    p = to_json(planner_export(res))
    assert p["status"] == "not_assessable" and "orientation_unconfirmed" in p["reasons"]
    assert p["validation"] == V0 and p["qa"]["orientation"] == "unconfirmed"
    assert "teeth" not in p
    # a blocked result whose numbering checks had named teeth: none of them in the file (review of stage 4, M3)
    res["qa"]["numbering_checks"] = [{"kind": "side", "tooth": 47, "side": "left"}]
    p = to_json(planner_export(res))
    assert "numbering_checks" not in p["qa"] and "47" not in json.dumps({k: v for k, v in p.items()
                                                                          if k != "provenance"})


def test_no_canal_class_gets_a_surface(tmp_path, adult):
    """BT-94 (R-SEG-13, Q7 a): whichever canal the label map holds - the mandibular canal with or without its side, the
    incisive and lingual canals, the nasopalatine canal, the mental foramen - no STL of it; the bone and the teeth
    stay."""
    arr = sitk.GetArrayFromImage(adult.labels).copy()
    extra = sorted(NO_SURFACE - set(int(v) for v in np.unique(arr)))
    for i, v in enumerate(extra):                       # small blocks of the classes the phantom does not draw
        arr[2:7, 2:7, 3 + 7 * i:8 + 7 * i] = v
    lbl = sitk.GetImageFromArray(arr)
    lbl.CopyInformation(adult.labels)
    assert set(NO_SURFACE) == CANALS and CANALS <= set(int(v) for v in np.unique(arr))
    files = export_meshes(lbl, tmp_path, "S")
    assert files and not set(files) & CANALS
    assert L.MANDIBLE in files and 47 in files
    assert not list(tmp_path.glob("*canal*")) and not list(tmp_path.glob("*foramen*"))


def test_an_earlier_canal_surface_goes_only_from_the_folder_itself_and_never_as_a_link(tmp_path):
    """Review of stage 4, M5 (the author's mutant M5b survived without it): dental-ct's earlier canal STL goes from the
    output folder itself; reached through a folder that is a link to another one, or as a link itself, it stays and
    the log says so."""
    from dentalct.io import save_stl

    tri = (np.eye(3), np.array([[0, 1, 2]]))
    empty = sitk.GetImageFromArray(np.zeros((4, 4, 4), np.uint8))
    real, elsewhere = tmp_path / "real", tmp_path / "elsewhere"
    for d in (real, elsewhere):
        save_stl(d / "S_canal_left.stl", *tri, header="dentalct canal_left SPACE=LPS")
    (real / "S_canal_right.stl").symlink_to(elsewhere / "S_canal_left.stl")
    (tmp_path / "linked").symlink_to(elsewhere, target_is_directory=True)
    logs = []
    assert export_meshes(empty, real, "S", log=logs.append) == {}
    assert not (real / "S_canal_left.stl").exists()
    assert (real / "S_canal_right.stl").is_symlink() and (elsewhere / "S_canal_left.stl").is_file()
    assert any("removed S_canal_left.stl" in x for x in logs), logs
    assert any(x.startswith("[meshes] S_canal_right.stl:") and "left as it is" in x for x in logs), logs
    logs = []
    export_meshes(empty, tmp_path / "linked", "S", log=logs.append)
    assert (elsewhere / "S_canal_left.stl").is_file()
    assert [x for x in logs if "S_canal_left.stl" in x] == [
        "[meshes] S_canal_left.stl: named like a canal surface but not written by dental-ct here (a link, or another "
        "program's file): left as it is - check it"], logs


def _near_canal(V: np.ndarray, centre: np.ndarray, r_mm: float) -> int:
    from scipy.spatial import cKDTree

    return int((cKDTree(centre).query(V)[0] < r_mm).sum())


@pytest.mark.parametrize("canal", [None, 92, 103])
def test_the_bone_s_surface_has_no_tunnel_along_a_canal(tmp_path, adult, canal):
    """Review of stage 4, C1: the mandible was meshed without its canal voxels, so its STL carried the canal's wall as
    a tunnel (2499 of 29990 vertices within 2 mm of the canal's centre line).  Meshed with the canal voxels it
    encloses, it has about as few there as a mandible whose canal voxels were bone - for the sided canal, the canal
    without its side (92) and an incisive canal (103) alike."""
    from dentalct.io import load_mesh

    arr = sitk.GetArrayFromImage(adult.labels).copy()
    if canal is not None:                                  # the same canal under another class
        arr[np.isin(arr, [L.CANAL_LEFT, L.CANAL_RIGHT])] = canal
    lbl = sitk.GetImageFromArray(arr)
    lbl.CopyInformation(adult.labels)
    ideal = arr.copy()
    ideal[np.isin(arr, sorted(CANALS))] = L.MANDIBLE
    ideal_img = sitk.GetImageFromArray(ideal)
    ideal_img.CopyInformation(adult.labels)
    centre = np.concatenate([np.asarray(v, float) for v in adult.truth["canals"].values()])
    V, _ = load_mesh(export_meshes(lbl, tmp_path / "a", "S", values=[L.MANDIBLE])[L.MANDIBLE])
    V0, _ = load_mesh(export_meshes(ideal_img, tmp_path / "b", "S", values=[L.MANDIBLE])[L.MANDIBLE])
    near, near0 = _near_canal(V, centre, 2.0), _near_canal(V0, centre, 2.0)
    assert near <= 1.5 * near0 + 30, (near, near0, len(V))
    # without the fill the tunnel is there: the test sees it
    from dentalct import mesh as M

    raw = M.mask_to_mesh(arr == L.MANDIBLE, lbl, target_faces=60000)
    assert _near_canal(raw[0], centre, 2.0) > 10 * (near0 + 30)


def test_meshes_refuses_a_map_without_tooth_numbers_and_writes_none_of_a_canal(tmp_path, adult, monkeypatch):
    """Review of stage 4, S1 (checklist item 4): ``dentalct meshes`` on a map with no tooth numbers but a canal without
    its side is refused; on predict's numbered map whose canal has no side (an adult, orientation confirmed) it writes
    the teeth and bones and no canal."""
    from test_dentition import _fake_model, _write_input

    from dentalct import cli

    arr = sitk.GetArrayFromImage(adult.labels).copy()
    unsided = np.where(np.isin(arr, [L.CANAL_LEFT, L.CANAL_RIGHT]), L.CANAL_UNSIDED, arr)
    teeth = [int(v) for v in np.unique(unsided) if L.is_tooth(int(v)) or L.is_pulp(int(v))]
    for name, a, want in (("a", np.where(np.isin(unsided, teeth), 0, unsided), 2), ("b", unsided, 0)):
        lbl = sitk.GetImageFromArray(a.astype(np.uint8))
        lbl.CopyInformation(adult.labels)

        class Ph:
            hu, labels = adult.hu, lbl

        _fake_model(Ph, monkeypatch)
        d = tmp_path / name
        (d / "in").mkdir(parents=True)
        inp = _write_input(adult, d / "in", "040Y")
        assert cli.main(["predict", str(inp), "--model", "x", "--out", str(d / "p"), "--no-postprocess"]) == 0
        rc = cli.main(["meshes", "--labels", str(d / "p" / "ABCDEFGH_cbct_labels.nii.gz"), "--image",
                       str(d / "p" / "ABCDEFGH_cbct_image.nii.gz"), "--out", str(d / "m")])
        names = sorted(q.name for q in (d / "m").glob("*.stl"))
        assert rc == want, (name, rc)
        assert not [n for n in names if "canal" in n or "foramen" in n], names
        if want == 0:
            assert any("tooth_47" in n for n in names) and any("mandible" in n for n in names), names
        else:
            assert not names


def test_a_canal_outside_the_bone_adds_nothing_to_the_bone_s_mask():
    """Author mutant C1c of the stage-4 fixes: only the canal the bone encloses joins the bone's mask - where the
    canal runs on outside the bone (soft tissue past a foramen) the mask stays the bone's."""
    from dentalct.mesh import bone_with_canals

    arr = np.zeros((30, 30, 60), dtype=np.uint8)
    arr[5:25, 5:25, 5:40] = L.MANDIBLE                   # a block of bone
    arr[13:17, 13:17, 0:55] = L.CANAL_LEFT               # a canal through it, out into soft tissue on both sides
    m = bone_with_canals(arr, L.MANDIBLE, (0.3, 0.3, 0.3))
    x = np.arange(arr.shape[2])[None, None, :]
    canal = arr == L.CANAL_LEFT
    assert m[canal & (x >= 6) & (x < 39)].all()            # the tunnel is filled
    assert not m[canal & ((x < 5) | (x >= 40))].any()      # the canal outside the bone is not
    assert (m & ~canal).sum() == (arr == L.MANDIBLE).sum()  # and nothing but canal voxels joins


# the canal classes of each bone (CANALS_IN), spelled out: the mandible's seven, the maxilla's nasopalatine canal
IN_BONE = {L.MANDIBLE: (3, 4, 92, 102, 103, 104, 105), L.MAXILLA: (101,)}


@pytest.mark.parametrize("bone, canal", [(b, c) for b, cs in IN_BONE.items() for c in cs])
def test_every_canal_class_is_filled_in_its_own_bone_and_only_there(bone, canal):
    """Recheck of stage 4, F2 (mutant N4567: 101, 102, 104 and 105 were not pinned): each canal class running through
    a block of its bone is filled where the bone encloses it and nowhere else; the other bone does not take it."""
    from dentalct.mesh import bone_with_canals

    arr = np.zeros((30, 30, 60), dtype=np.uint8)
    arr[5:25, 5:25, 5:40] = bone
    arr[13:17, 13:17, 0:55] = canal
    x = np.arange(arr.shape[2])[None, None, :]
    inside = (arr == canal) & (x >= 6) & (x < 39)
    m = bone_with_canals(arr, bone, (0.3, 0.3, 0.3))
    assert m[inside].all() and not m[(arr == canal) & ~inside & ((x < 5) | (x >= 40))].any()
    assert (m & (arr != canal)).sum() == (arr == bone).sum()
    other = L.MAXILLA if bone == L.MANDIBLE else L.MANDIBLE
    swapped = np.where(arr == bone, other, arr).astype(np.uint8)
    assert not bone_with_canals(swapped, other, (0.3, 0.3, 0.3))[arr == canal].any()


def test_a_canal_whose_box_is_all_near_bone_is_filled():
    """Recheck of stage 4, F1: a canal in bone that fills the whole map, in the map's corner - no voxel of the closing's
    box is farther than R from bone, so the closing is that whole box (scipy's distance transform of an array without
    background measures to a point just outside the array's first corner: near it the canal stayed open)."""
    from dentalct.mesh import bone_with_canals

    arr = np.full((40, 40, 40), L.MANDIBLE, np.uint8)
    arr[0:4, 0:4, 0:20] = L.CANAL_LEFT
    assert bone_with_canals(arr, L.MANDIBLE, (0.3, 0.3, 0.3)).all()


def _whole_volume_fill(arr, bone, classes, sp):
    """The fill as the review of stage 4 checked it (C1): the half-width over the whole volume, the closing over the
    bone's box - the reference for the boxed computation."""
    from scipy import ndimage

    m, c = arr == bone, np.isin(arr, classes)
    sp = np.asarray(sp, dtype=float)
    R = float(ndimage.distance_transform_edt(c, sampling=sp).max()) + float(sp.max())
    sl = ndimage.find_objects((m | c).astype(np.uint8))[0]
    pad = [int(np.ceil(R / s)) + 2 for s in sp]
    box = tuple(slice(max(0, s.start - p), min(n, s.stop + p)) for s, p, n in zip(sl, pad, arr.shape))
    dilated = ndimage.distance_transform_edt(~m[box], sampling=sp) <= R
    closed = ndimage.distance_transform_edt(dilated, sampling=sp) > R
    out = m.copy()
    out[box] |= c[box] & closed
    return out


def test_the_fill_in_boxes_is_the_whole_volume_s_and_adds_only_canal_voxels(adult):
    """Recheck of stage 4: F1 - the fill is computed in boxes (the canals' own, the closing's widened by 2R) to keep
    its memory near the bone's; its result is the whole volume's, voxel for voxel, on the phantom's two canals, on
    one relabelled as an incisive canal, on a canal leaving its block of bone, a thick one across the bone's surface
    one without a roof (a closing box one voxel wider than the canal filled all of it: the author's mutant F1c), and
    the second recheck's two (G1: a lid of bone that only the 2R box sees - mutant F1b; canal 3 in bone going on as
    103 out of it - mutant G5).  F2 (mutant N03) - it adds
    nothing but canal voxels: every voxel the closing reaches (an implant, root tips, background) would add 3978 on
    the phantom."""
    from dentalct.mesh import bone_with_canals

    arr = sitk.GetArrayFromImage(adult.labels)
    sp = adult.labels.GetSpacing()[::-1]
    mixed = np.where(arr == L.CANAL_LEFT, 103, arr).astype(arr.dtype)
    block = np.zeros((30, 30, 60), dtype=np.uint8)
    block[5:25, 5:25, 5:40] = L.MANDIBLE
    block[13:17, 13:17, 0:55] = L.CANAL_LEFT
    plug = np.zeros((30, 30, 30), dtype=np.uint8)            # a thick canal across the bone's surface
    plug[:, :, :15] = L.MANDIBLE
    plug[10:18, 10:18, 9:21] = L.CANAL_LEFT
    roofless = np.zeros((30, 30, 60), dtype=np.uint8)        # a canal just under the bone's surface, through it along
    roofless[10:, :, :] = L.MANDIBLE                         # its length: whether its top joins the bone depends on
    zz, yy = np.mgrid[:30, :30]                              # soft tissue beside it, beyond its own box
    roofless[((zz - 12) ** 2 + (yy - 15) ** 2 <= 9)[:, :, None] & (np.arange(60) >= 5)[None, None, :]] = L.CANAL_LEFT
    # the second recheck's shapes (G1): a canal open on top under soft tissue and a lid of bone between R and 2R from
    # its box - only a closing box widened by 2R sees the lid (one widened by R left 120 of 1152 canal voxels open);
    # and canal 3 in bone continuing as 103 out of it - each class's box adds that class only (adding every class
    # there made a stub of 103 outside the bone)
    lid = np.zeros((40, 44, 24), dtype=np.uint8)
    lid[:, :19, :] = L.MANDIBLE
    lid[:, 26:32, :] = L.MANDIBLE
    zz, yy = np.mgrid[:40, :44]
    lid[((zz - 20) ** 2 + (yy - 15) ** 2 <= 16) & (yy <= 18)] = L.CANAL_LEFT
    two = np.zeros((40, 40, 90), dtype=np.uint8)
    two[5:30, 5:35, 5:48] = L.MANDIBLE
    two[15:20, 18:23, 0:40] = L.CANAL_LEFT
    two[15:20, 18:23, 40:85] = 103
    for a, s in ((arr, sp), (mixed, sp), (block, (0.3, 0.3, 0.3)), (plug, (0.3, 0.3, 0.3)),
                 (roofless, (0.3, 0.3, 0.3)), (lid, (0.3, 0.3, 0.3)), (two, (0.3, 0.3, 0.3))):
        got = bone_with_canals(a, L.MANDIBLE, s)
        assert np.array_equal(got, _whole_volume_fill(a, L.MANDIBLE, IN_BONE[L.MANDIBLE], s))
    canal = np.isin(arr, [L.CANAL_LEFT, L.CANAL_RIGHT])
    got = bone_with_canals(arr, L.MANDIBLE, sp)
    assert got[canal].sum() > 1000 and (got & ~canal).sum() == (arr == L.MANDIBLE).sum()


def test_a_withdrawal_keeps_the_record_s_own_qa(tmp_path):
    """Author mutant M1 of the stage-4 fixes (review M1): withdrawing the numbers replaces the record's dentition and
    orientation and keeps the rest of its qa - an earlier record's list of checks not run stays as it was."""
    from dentalct.predict import withdraw_numbers

    seg = tmp_path / "ABCDEFGH_cbct_segmentation.json"
    qa = {"dentition": {"blocked": False}, "orientation": {"status": "confirmed"}, "checks_not_run": ["QA-01"]}
    seg.write_text(json.dumps({"present": [11, 21], "volumes_mm3": {}, "qa": qa}), encoding="utf-8")
    dent = {"blocked": True, "basis": ["age_under_adult"]}
    assert withdraw_numbers(tmp_path / "ABCDEFGH_cbct_labels.nii.gz", dent, {"status": "confirmed"},
                            log=lambda *a: None, keep_map=True)
    after = json.loads(seg.read_text(encoding="utf-8"))
    assert after["qa"]["checks_not_run"] == ["QA-01"] and after["qa"]["dentition"] == dent
    assert after["numbers_withdrawn"] and not L.numbered_values(after["present"])
    # a record of an earlier version, without the list and the validation state, gains both (recheck of stage 4, F2,
    # mutant N0910)
    seg.write_text(json.dumps({"present": [11, 21], "volumes_mm3": {}, "qa": {"dentition": {"blocked": False}}}),
                   encoding="utf-8")
    assert withdraw_numbers(tmp_path / "ABCDEFGH_cbct_labels.nii.gz", dent, {"status": "confirmed"},
                            log=lambda *a: None, keep_map=True)
    after = json.loads(seg.read_text(encoding="utf-8"))
    assert after["qa"]["checks_not_run"] == NOT_RUN and after["validation"] == V0
