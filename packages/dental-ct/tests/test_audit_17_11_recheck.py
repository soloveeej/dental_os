"""The recheck of stages 2-3 of the dental-ct audit of 17.11.2026 (its findings N1-N9, from the reviewer's probes): the
mirror check when the scan and the CBCT hold different teeth, what a renumbering leaves after a later analysis,
dental-seg's flag on the jaw its document is of, the document's codes, a jaw whose scan does not register, the journal
before the map.  The second recheck (S-1, m-1 ... m-5 and its surviving mutants): a renumbered map renumbered again, a
blocked analysis of a renumbered map, a renumbered map without its journal, the first pass of a renumbering against
the final fusion, a mark an earlier version wrote, a date-shaped version, the words of the tooth sets."""
from __future__ import annotations

import dataclasses
import json
import shutil

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.fusion import cbct_teeth, fuse, fuse_jaw, scan_document
from dentalct.synthetic import PhantomConfig, ios_crowns, make_phantom, random_rigid, write_ios_crowns
from test_audit_17_11 import _doc, _mirrored, _relabel
from test_dentition import _fake_model, _write_input, permanent  # noqa: F401 - the fixture

TOOTH_SETS = "the scan and the CBCT hold different teeth on the two sides"


def _swap(img):
    return _relabel(img, lambda a: np.where(a == 12, 13, np.where(a == 13, 12, a)))


# ----------------------------------------------------------------------------------------------
# N1: the mirror check's tooth sets
# ----------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def no14(phantom):
    """The CBCT of the phantom without 14 (a tooth the segmentation missed, or one whose crown was placed after the
    CBCT) and the true upper scan in one pose (the reviewer's X1b)."""
    lab = _relabel(phantom.labels, lambda a: np.where(a == 14, L.MAXILLA, a))
    up = ios_crowns(phantom, transform=random_rigid(np.random.default_rng(600), 25, 30), seed=1)["upper"]
    return cbct_teeth(lab), up


@pytest.mark.parametrize("case", ["partial_right_and_front", "scan_without_24", "full_scan"])
def test_the_mirror_check_when_the_scan_and_the_cbct_hold_different_teeth(no14, case):
    """Recheck N1.  A crown lands on a CBCT tooth one way and on none the other when only one tooth of its pair is on
    the CBCT: a partial scan, or a tooth in one dataset only, can then make either orientation fit better.
    - A partial scan (11-17, 21-23; the CBCT has 24-27 and no 14): undetermined for the true and the mirrored scan
      (both were decided before, the mirrored one as "no sign of mirroring").
    - A full scan without 24: the true scan holds exactly the CBCT's teeth mirrored - what a mirrored export looks
      like - and is "possibly mirrored" (its jaw limited); the mirrored scan holds exactly the CBCT's teeth, as a
      true scan of an unchanged mouth does: no rule on the tooth sets tells them apart - "given_fits_better" says only
      that there is no sign of mirroring (hazards H04, H35; README).
    - The control, a full scan: the sets decide nothing."""
    cbct, up = no14
    scan = {"partial_right_and_front": {f: v for f, v in up.items() if f in (11, 12, 13, 14, 15, 16, 17, 21, 22, 23)},
            "scan_without_24": {f: v for f, v in up.items() if f != 24},
            "full_scan": up}[case]
    true = fuse_jaw(scan, cbct, "upper", per_tooth=False)["handedness"]
    mirrored = fuse_jaw(_mirrored({"upper": scan})["upper"], cbct, "upper", per_tooth=False)["handedness"]
    if case == "partial_right_and_front":
        for h in (true, mirrored):
            assert h["state"] == "undetermined" and not h["possibly_mirrored"] and h["why"] == TOOTH_SETS, h
        assert true["tooth_sets"]["cbct_teeth_the_scan_lacks"] == [24, 25, 26, 27]
        assert mirrored["tooth_sets"]["cbct_teeth_the_scan_lacks"] == [15, 16, 17]
    elif case == "scan_without_24":
        assert true["state"] == "mirrored_copy_fits_better" and true["possibly_mirrored"], true
        assert mirrored["state"] == "given_fits_better" and "tooth_sets" not in mirrored, mirrored
    else:
        for h in (true, mirrored):
            assert "tooth_sets" not in h and h["state"] == "undetermined", h


def test_a_tooth_below_the_occlusal_plane_is_left_out_of_the_tooth_sets():
    """Recheck N1: a tooth the analysis finds deep below the occlusal plane (maybe unerupted) has no crown in a scan -
    its absence there is no partial scan.  Lower jaw: 38 impacted, 48 erupted, 32 missing (the asymmetry the check
    reads).  The true scan holds 48 and no 38: with 38 marked below the plane (structures.eruption) - "no sign of
    mirroring"; were 38 counted, the scan would lack a CBCT tooth whose partner it holds - undetermined."""
    ph = make_phantom(PhantomConfig(spacing=0.6, missing=(18, 28, 46, 36, 32)))
    marked = cbct_teeth(ph.labels, {"structures": {"eruption": {"38": {"tip_below_plane_mm": 9.0}}}})
    assert marked[38].below_plane and not any(t.below_plane for f, t in marked.items() if f != 38)
    scan = ios_crowns(ph, transform=random_rigid(np.random.default_rng(8), 25, 30))["lower"]
    assert 48 in scan and 38 not in scan
    lower = {f: t for f, t in marked.items() if L.jaw_of(f) == "lower"}
    h = fuse_jaw(scan, lower, "lower", per_tooth=False)["handedness"]
    assert h["state"] == "given_fits_better" and "tooth_sets" not in h, h
    counted = {f: dataclasses.replace(t, below_plane=False) for f, t in lower.items()}
    h2 = fuse_jaw(scan, counted, "lower", per_tooth=False)["handedness"]
    assert h2["state"] == "undetermined" and h2["tooth_sets"]["cbct_teeth_the_scan_lacks"] == [38], h2


# ----------------------------------------------------------------------------------------------
# N2, N8: a renumbering's files after a later analysis; the journal before the map
# ----------------------------------------------------------------------------------------------

def _predict_and_confirm(tmp_path, monkeypatch, ph):
    """predict (12 and 13 swapped by the model), then the doctor's confirmed swap from the scan in predict's folder."""
    from dentalct import cli

    class Ph:
        hu, labels = ph.hu, _swap(ph.labels)

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(ph, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(ph), tmp_path / "scans", "ABCDEFGH")
    p = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess"]) == 0
    assert cli.main(["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(p), "--no-figures", "--scan",
                     str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORX"]) == 0
    return p


def test_the_renumbered_map_analysed_again_keeps_its_journal_and_records_it(tmp_path, monkeypatch, permanent, capsys):
    """Recheck N2 (A): the renumbered map analysed again in its folder keeps its journal (R-REV-04), and the analysis
    records the renumbering it carries - never who confirmed it; edited since, it is still that map's history, said so.
    N8: predict's map, superseded by it, analysed in another folder, says so."""
    from dentalct import cli

    p = _predict_and_confirm(tmp_path, monkeypatch, permanent)
    journal = json.loads((p / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    ren = p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"
    again = ["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(ren), "--out", str(p),
             "--no-figures"]
    capsys.readouterr()
    assert cli.main(again) == 0
    console = capsys.readouterr().out
    assert (p / "ABCDEFGH_cbct_renumbering.json").is_file() and ren.is_file()
    assert "renumbering confirmed earlier" in console and "removed" not in console
    a = json.loads((p / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    inputs = a["provenance"]["inputs"]
    assert inputs["labels_renumbered_from_scan"] is True
    rec = inputs["renumbering"]
    assert rec["event_id"] == journal["event_id"] and rec["changes"] == [[12, 13], [13, 12]]
    assert rec["confirmed_in"] == "earlier_run" and "labels_changed_since" not in rec
    assert rec["jaws_with_doubtful_scan_side"] == journal["jaws_with_doubtful_scan_side"]       # mutant R18
    assert "DOCTORX" not in json.dumps(a)
    html = (p / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    assert "змінено за сканом раніше" in html and "12 → 13" in html and "DOCTORX" not in html
    # a copy of the renumbered map, analysed into this folder: the same map by its digest in the journal
    copy = tmp_path / "copy" / "ABCDEFGH_cbct_labels.nii.gz"
    copy.parent.mkdir()
    copy.write_bytes(ren.read_bytes())
    assert cli.main([x if x != str(ren) else str(copy) for x in again]) == 0
    a = json.loads((p / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert (p / "ABCDEFGH_cbct_renumbering.json").is_file() and ren.is_file()
    assert a["provenance"]["inputs"]["renumbering"]["event_id"] == journal["event_id"]
    # edited after the renumbering (a speck of bone in a corner): the same file, the journal its history
    arr = sitk.GetArrayFromImage(sitk.ReadImage(str(ren)))
    assert arr[0, 0, 0] == 0
    arr[0, 0, 0] = L.MANDIBLE
    edited = sitk.GetImageFromArray(arr)
    edited.CopyInformation(sitk.ReadImage(str(ren)))
    sitk.WriteImage(edited, str(ren))
    capsys.readouterr()
    assert cli.main(again) == 0
    assert (p / "ABCDEFGH_cbct_renumbering.json").is_file() and "changed since" in capsys.readouterr().out
    a = json.loads((p / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["provenance"]["inputs"]["renumbering"]["labels_changed_since"] is True
    # predict's map in another folder: its record says the renumbering superseded it (N8); this folder is left alone
    capsys.readouterr()
    assert cli.main(["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(tmp_path / "elsewhere"),
                     "--no-figures"]) == 0
    assert "superseded by the scan's renumbering" in capsys.readouterr().out
    assert (p / "ABCDEFGH_cbct_renumbering.json").is_file() and ren.is_file()


def test_a_later_analysis_of_predict_s_map_removes_what_the_renumbering_made(tmp_path, monkeypatch, permanent,
                                                                              capsys):
    """Recheck N2 (B, C, C2): `run` with a confirmed renumbering and meshes, then predict's map analysed in the same
    folder without a confirmation and without the scan: the renumbered map, its journal, the fusion files that name it
    and the meshes it numbered go (a mesh named 12 was the tooth now called 13); predict's record no longer names the
    removed map, and `meshes` takes predict's map again (it stopped at a file that was gone).  Between the two, a new
    confirmed renumbering with the upper scan only: no fusion file of the first one stays beside it."""
    from dentalct import cli

    class Ph:
        hu, labels = permanent.hu, _swap(permanent.labels)

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    crowns = ios_crowns(permanent)
    write_ios_crowns(crowns, tmp_path / "scans", "ABCDEFGH")
    write_ios_crowns({"upper": crowns["upper"]}, tmp_path / "upper_scan", "ABCDEFGH")
    r = tmp_path / "r"
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(r), "--no-figures", "--scan",
                     str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORX",
                     "--meshes"]) == 0
    seg = json.loads((r / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    journal = json.loads((r / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    assert seg["superseded_by"] == "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"
    assert seg["superseded_by_event"] == journal["event_id"]
    assert (r / "meshes" / "ABCDEFGH_cbct_tooth_12.stl").is_file() and list((r / "fusion").glob("ABCDEFGH_cbct_*"))

    def lower_roots():
        return [f.name for f in (r / "fusion").glob("ABCDEFGH_cbct_*_root.stl")
                if L.jaw_of(int(f.name.split("_")[2])) == "lower"]

    assert lower_roots()
    analyze = ["analyze", "--image", str(r / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
               str(r / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(r), "--no-figures"]
    assert cli.main(analyze + ["--scan", str(tmp_path / "upper_scan"), "--confirm-renumbering", "12:13,13:12", "--by",
                               "DOCTORX"]) == 0
    second = json.loads((r / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    assert second["event_id"] != journal["event_id"] and not lower_roots()
    # the meshes of the renumbered map, as `dentalct meshes` writes them into the study's folder
    assert cli.main(["meshes", "--labels", str(r / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--image",
                     str(r / "ABCDEFGH_cbct_image.nii.gz"), "--out", str(r / "meshes")]) == 0
    assert (r / "meshes" / "ABCDEFGH_cbct_tooth_12.stl").is_file()
    capsys.readouterr()
    assert cli.main(analyze) == 0
    console = capsys.readouterr().out
    for gone in ("ABCDEFGH_cbct_labels_scan_numbering.nii.gz", "ABCDEFGH_cbct_renumbering.json"):
        assert not (r / gone).exists(), gone
    assert not list((r / "fusion").glob("ABCDEFGH_cbct_*")) and not list((r / "meshes").glob("ABCDEFGH_cbct_*"))
    seg = json.loads((r / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert "superseded_by" not in seg and "superseded_by_event" not in seg
    a = json.loads((r / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["provenance"]["inputs"]["labels_renumbered_from_scan"] is False
    assert "renumbering" not in a["provenance"]["inputs"]
    assert "fusion files made with that renumbering removed" in console and "takes predict's map again" in console
    assert "meshes in meshes/ may carry the numbers of that renumbering: removed" in console
    assert cli.main(["meshes", "--labels", str(r / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(tmp_path / "m")]) == 0


def _swapped_phantom(tmp_path):
    """`dentalct phantom` with 12 and 13 swapped in its label map, the phantom's record written for that map."""
    from dentalct import cli
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_json
    from dentalct.qa import orientation as OQ

    assert cli.main(["phantom", str(tmp_path / "ph"), "--name", "swap", "--scan", "--spacing", "0.6"]) == 0
    lab = tmp_path / "ph" / "phantom-swap_cbct_labels.nii.gz"
    sitk.WriteImage(_swap(sitk.ReadImage(str(lab))), str(lab))
    image = tmp_path / "ph" / "phantom-swap_cbct.nii.gz"
    write_json(OQ.phantom_record_path(image), OQ.phantom_record(study_id_from_path(image).study_id,
                                                                PV.image_digest(read_image(image)),
                                                                PV.image_digest(sitk.ReadImage(str(lab)))))
    return image, lab, tmp_path / "ph" / "scan"


def test_the_journal_is_written_before_the_renumbered_map(tmp_path, monkeypatch):
    """Review of stages 2-3, minor 5 (recheck N9, mutant NJ1): the journal first - a renumbered map that fails to be
    written leaves the journal of the change, never a renumbered map without its record."""
    from dentalct import cli
    from dentalct import io as IO

    image, lab, scan = _swapped_phantom(tmp_path)
    real = IO.write_image

    def failing(img, path, *a, **k):
        if str(path).endswith("_labels_scan_numbering.nii.gz"):
            raise OSError("no space left (test)")
        return real(img, path, *a, **k)

    monkeypatch.setattr(IO, "write_image", failing)
    out = tmp_path / "a"
    with pytest.raises(OSError, match="no space left"):
        cli.main(["analyze", "--image", str(image), "--labels", str(lab), "--no-figures", "--scan", str(scan),
                  "--out", str(out), "--confirm-renumbering", "12:13,13:12", "--by", "D1"])
    assert (out / "phantom-swap_cbct_renumbering.json").is_file()
    assert not (out / "phantom-swap_cbct_labels_scan_numbering.nii.gz").exists()


# ----------------------------------------------------------------------------------------------
# N3, N4: dental-seg's flag - the journal of a confirmed change, and the jaw its document is of
# ----------------------------------------------------------------------------------------------

def test_dental_seg_s_flag_reaches_the_journal_of_a_confirmed_change(tmp_path, capsys):
    """Recheck N3 (probe D): the geometry finds no sign of mirroring on the upper scan (22 missing on both), dental-seg
    flagged it: a change confirmed there is recorded as made in a jaw whose scan may be mirrored - the journal, the
    console and the report say the same."""
    from dentalct import cli
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_image, write_json
    from dentalct.qa import orientation as OQ

    ph = make_phantom(PhantomConfig(spacing=0.4, missing=(18, 28, 48, 46, 36, 22)))     # at 0.6 mm: undetermined
    folder = tmp_path / "ph"
    folder.mkdir()
    vol, lab = folder / "phantom-asym_cbct.nii.gz", folder / "phantom-asym_cbct_labels.nii.gz"
    write_image(ph.raw(), vol)
    write_image(_swap(ph.labels), lab)
    write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,
                                                              PV.image_digest(read_image(vol)),
                                                              PV.image_digest(sitk.ReadImage(str(lab)))))
    scan = tmp_path / "scan"
    write_ios_crowns(ios_crowns(ph, transform=random_rigid(np.random.default_rng(7), 25, 30)), scan, "PH")
    _doc(scan, "PH_upper", quality={"flags": [{"code": "possibly_mirrored", "target": "scan"}]})
    _doc(scan, "PH_lower")
    out = tmp_path / "a"
    capsys.readouterr()
    assert cli.main(["analyze", "--image", str(vol), "--labels", str(lab), "--out", str(out), "--no-figures", "--scan",
                     str(scan), "--confirm-renumbering", "12:13,13:12", "--by", "D1"]) == 0
    console = capsys.readouterr().out
    fu = json.loads((out / "fusion" / "phantom-asym_cbct_fusion.json").read_text(encoding="utf-8"))
    h = fu["upper"]["handedness"]
    assert h["state"] == "given_fits_better" and h["dental_seg_flag"] and h["possibly_mirrored"], h
    j = json.loads((out / "phantom-asym_cbct_renumbering.json").read_text(encoding="utf-8"))
    assert j["jaws_with_doubtful_scan_side"] == ["upper"] and "recorded with the change" in console
    assert "Зміну підтверджено для щелепи" in (out / "phantom-asym_cbct_report.html").read_text(encoding="utf-8")


def test_dental_seg_s_flag_limits_only_the_jaw_its_document_is_of(phantom, analysis, tmp_path):
    """Recheck N4 (probe G): one scan folder with both jaws, dental-seg flagged the upper document only - the lower jaw
    is not flagged, nor called flagged in the report.  A document's jaw: its own field, else its crowns'."""
    from dentalct.report import build_report

    scan = tmp_path / "scan"
    write_ios_crowns(ios_crowns(phantom), scan, "PH")
    _doc(scan, "PH_upper", quality={"flags": [{"code": "possibly_mirrored", "target": "scan"}]})
    _doc(scan, "PH_lower")
    res = fuse(phantom.labels, [scan], tmp_path / "o", "PH", analysis=analysis, log=lambda *a: None)
    assert res["upper"]["handedness"]["dental_seg_flag"] and not res["lower"]["handedness"].get("dental_seg_flag")
    docs = {d["jaw"]: d for d in res["scan_inputs"][0]["documents"]}
    assert set(docs) == {"upper", "lower"}
    assert docs["upper"]["seg_possibly_mirrored"] and not docs["lower"]["seg_possibly_mirrored"]
    html = build_report(analysis, tmp_path / "r.html", fusion=res, figures=False).read_text(encoding="utf-8")
    assert "Скан верхньої щелепи може бути дзеркальним:</b> так позначив dental-seg" in html
    assert "Скан нижньої щелепи може бути дзеркальним" not in html
    p = tmp_path / "d.json"
    p.write_text(json.dumps({"jaw": "lower", "quality": {"flags": [{"code": "chirality_conflict"}]}}), encoding="utf-8")
    info = scan_document(p)[0]
    assert info["jaw"] == "lower" and info["seg_possibly_mirrored"]
    p.write_text(json.dumps({"jaw": "card20910042", "quality": {"flags": [{"code": ["x"]}]}}), encoding="utf-8")
    info = scan_document(p)[0]
    assert info["jaw"] is None and not info["seg_possibly_mirrored"]


# ----------------------------------------------------------------------------------------------
# N5: the document's schema, producer and version
# ----------------------------------------------------------------------------------------------

def test_a_document_s_schema_and_producer_are_dental_seg_s_or_left_out(phantom, analysis, tmp_path):
    """Recheck N5 (probe F): a code-like schema, tool or version - a card number, a name - never reaches the fusion
    files; dental-seg's own ("dental-seg/2.0", "dental-seg", "0.2.0.dev0") does."""
    scan = tmp_path / "scan"
    write_ios_crowns(ios_crowns(phantom), scan, "PH")
    for jaw in ("upper", "lower"):
        _doc(scan, f"PH_{jaw}", schema="card20910042",
             meta={"status": "reviewed", "producer": {"tool": "name2091", "version": "card-2091-0042"}})
    fuse(phantom.labels, [scan], tmp_path / "o", "PH", analysis=analysis, log=lambda *a: None)
    text = (tmp_path / "o" / "PH_fusion.json").read_text(encoding="utf-8") + \
        (tmp_path / "o" / "PH_planner_scan_frame.json").read_text(encoding="utf-8")
    assert not [s for s in ("card20910042", "name2091", "card-2091-0042") if s in text]
    p = tmp_path / "d.json"
    for schema, tool, version, kept in (("dental-seg/2.0", "dental-seg", "0.2.0.dev0", True),
                                        ("dental-seg/2.0", "dental-seg", "0.0.0-test", True),
                                        ("dental-seg/2091.0042", "dental-seg", "2091.0042", False),
                                        ("dental-seg/2.0x", "dental-seg x", "0.2.0-card2091", False)):
        p.write_text(json.dumps({"schema": schema, "meta": {"producer": {"tool": tool, "version": version}}}),
                     encoding="utf-8")
        info = scan_document(p)[0]
        if kept:
            assert info["schema"] == schema and info["producer"] == {"tool": tool, "version": version}, info
        else:
            assert info["schema"] is None and (info["producer"] or {}).get("version") is None, info


# ----------------------------------------------------------------------------------------------
# N6: a jaw whose scan does not register
# ----------------------------------------------------------------------------------------------

def test_every_tooth_of_a_jaw_without_a_registered_scan_is_named_in_the_scan_frame_file(phantom, analysis, tmp_path):
    """Recheck N6 (probe E): the lower scan has two crowns - it does not register; every lower CBCT tooth is named in
    the scan-frame file, not assessed (its scan's registration), never silently absent.  An upper scan alone: the
    lower teeth are named too, with no scan."""
    crowns = ios_crowns(phantom)
    two = {"upper": crowns["upper"], "lower": {f: v for f, v in crowns["lower"].items() if f in (31, 41)}}
    write_ios_crowns(two, tmp_path / "scan", "PH")
    res = fuse(phantom.labels, [tmp_path / "scan"], tmp_path / "o", "PH", analysis=analysis, log=lambda *a: None)
    assert res["lower"].get("error")
    lower = sorted(f for f in res["cbct_teeth"] if L.jaw_of(f) == "lower")
    sf = json.loads((tmp_path / "o" / "PH_planner_scan_frame.json").read_text(encoding="utf-8"))
    assert lower and not [f for f in sf["teeth"] if L.jaw_of(int(f)) == "lower"]
    assert all(sf["not_assessed"][f"teeth.{f}"] == ["dependency:scan_registration"] for f in lower), sf["not_assessed"]
    write_ios_crowns({"upper": crowns["upper"]}, tmp_path / "upper_only", "PH")
    fuse(phantom.labels, [tmp_path / "upper_only"], tmp_path / "o2", "PH", analysis=analysis, log=lambda *a: None)
    sf2 = json.loads((tmp_path / "o2" / "PH_planner_scan_frame.json").read_text(encoding="utf-8"))
    assert all(sf2["not_assessed"][f"teeth.{f}"] == ["no_scan"] for f in lower), sf2["not_assessed"]
    from dentalct.params import load_reasons

    assert "реєстрація скану цієї щелепи" in load_reasons().text("dependency:scan_registration", "uk")


# ----------------------------------------------------------------------------------------------
# Second recheck of stages 2-3: S-1, m-1 ... m-5 and the surviving mutants
# ----------------------------------------------------------------------------------------------

def _analysis(folder) -> dict:
    return json.loads((folder / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))


def _seg(folder) -> dict:
    return json.loads((folder / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))


MARK_KEYS = {"superseded_by", "superseded_by_event", "superseded_by_sha256"}


def test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering(tmp_path, monkeypatch, permanent, capsys):
    """Second recheck S-1 (probe P5), third recheck S-A, S1c, S1e, S1h, m-D (probe Q1): predict swapped 12/13, 22/23
    and 32/33.  The doctor confirms 12:13,13:12 on predict's map; `dentalct meshes` writes the renumbered map's meshes
    as the console advises; 22:23,23:22 - the scan's next proposal - is confirmed on the renumbered map: its journal
    keeps the first renumbering as the earlier one, with who confirmed it; the meshes with the numbers before it go;
    the analysis and the report name both changes and nobody, nor does the console; predict's record names the latest
    event and the map's digest.  The renumbered map edited (a speck of bone), 32:33,33:32 confirmed on it: three in
    the journal, newest first, and predict's record moves to the third by its event (the map's digest is no longer the
    one it named).  predict's map analysed again - its record naming the oldest event, as one not moved would - every
    renumbering's files go, and the mark: `meshes` takes predict's map."""
    from dentalct import cli

    table = {12: 13, 13: 12, 22: 23, 23: 22, 32: 33, 33: 32}

    class Ph:
        hu, labels = permanent.hu, _relabel(permanent.labels, lambda a: np.vectorize(
            lambda v: table.get(int(v), int(v)), otypes=[a.dtype])(a))

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    p = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess"]) == 0
    image, own = p / "ABCDEFGH_cbct_image.nii.gz", p / "ABCDEFGH_cbct_labels.nii.gz"
    ren, journal = p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", p / "ABCDEFGH_cbct_renumbering.json"
    base = ["analyze", "--image", str(image), "--out", str(p), "--no-figures", "--scan", str(tmp_path / "scans")]
    capsys.readouterr()
    assert cli.main(base + ["--labels", str(own), "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORONE"]) == 0
    assert "DOCTORONE" not in capsys.readouterr().out
    first = json.loads(journal.read_text(encoding="utf-8"))
    assert cli.main(["meshes", "--labels", str(ren), "--image", str(image), "--out", str(p / "meshes")]) == 0
    assert (p / "meshes" / "ABCDEFGH_cbct_tooth_22.stl").is_file()
    capsys.readouterr()
    assert cli.main(base + ["--labels", str(ren), "--confirm-renumbering", "22:23,23:22", "--by", "DOCTORTWO"]) == 0
    console = capsys.readouterr().out
    assert "the journal keeps that renumbering as an earlier one" in console and "DOCTORTWO" not in console
    assert "meshes have the numbers before this renumbering: removed from meshes/" in console
    assert "meshes written anywhere else keep those numbers" in console                            # m-F
    assert not list((p / "meshes").glob("ABCDEFGH_cbct_*"))                                     # S-A
    second = json.loads(journal.read_text(encoding="utf-8"))
    assert second["changes"] == [[22, 23], [23, 22]] and second["confirmed_by"] == "DOCTORTWO"
    assert second["labels_sha256"] == first["labels_scan_numbering_sha256"]
    (earlier,) = second["earlier"]
    assert earlier["event_id"] == first["event_id"] and earlier["changes"] == [[12, 13], [13, 12]]
    assert earlier["confirmed_by"] == "DOCTORONE"
    rec = _analysis(p)["provenance"]["inputs"]["renumbering"]
    assert rec["event_id"] == second["event_id"] and rec["earlier"][0]["changes"] == [[12, 13], [13, 12]]
    html = (p / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    assert "22 → 23" in html and "Раніше на цій мапі" in html and "12 → 13" in html
    outputs = html + "".join(f.read_text(encoding="utf-8") for f in p.rglob("*.json") if f != journal)
    assert "DOCTORONE" not in outputs and "DOCTORTWO" not in outputs
    seg = _seg(p)
    assert seg["superseded_by_event"] == second["event_id"]
    assert seg["superseded_by_sha256"] == second["labels_scan_numbering_sha256"]
    # the renumbered map edited, then renumbered again: a third in the chain, the mark moved by its event
    arr = sitk.GetArrayFromImage(sitk.ReadImage(str(ren)))
    assert arr[0, 0, 0] == 0
    arr[0, 0, 0] = L.MANDIBLE
    edited = sitk.GetImageFromArray(arr)
    edited.CopyInformation(sitk.ReadImage(str(ren)))
    sitk.WriteImage(edited, str(ren))
    assert cli.main(base + ["--labels", str(ren), "--confirm-renumbering", "32:33,33:32", "--by", "DOCTORTHREE"]) == 0
    third = json.loads(journal.read_text(encoding="utf-8"))
    assert [(e["event_id"], e["confirmed_by"]) for e in third["earlier"]] == [
        (second["event_id"], "DOCTORTWO"), (first["event_id"], "DOCTORONE")]                   # S1c
    assert _seg(p)["superseded_by_event"] == third["event_id"]                                  # S1e
    # predict's record naming the oldest event of the chain (as one not moved would): it goes with the chain (S1h)
    seg = _seg(p)
    seg["superseded_by_event"] = first["event_id"]
    (p / "ABCDEFGH_cbct_segmentation.json").write_text(json.dumps(seg), encoding="utf-8")
    assert cli.main(["analyze", "--image", str(image), "--labels", str(own), "--out", str(p), "--no-figures"]) == 0
    assert not ren.exists() and not journal.exists() and not MARK_KEYS & set(_seg(p))
    assert cli.main(["meshes", "--labels", str(own), "--out", str(tmp_path / "m")]) == 0


def test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering(tmp_path, monkeypatch,
                                                                                             permanent):
    """Second recheck S-1, the renumbered map of another folder: predict's folder holds the first renumbering
    (12:13,13:12) and its journal; the second (22:23,23:22) is confirmed on that map with the outputs in another
    folder - its journal there keeps the first, read from beside the map analysed; the meshes written from the first
    renumbered map, in its folder, go (third recheck S-A).  Then that folder holds a renumbering of its own - its
    journal and map, its journal alone or its map alone: the first folder's renumbered map is not analysed or
    renumbered into it (m-B; the author's mutant B5, the fourth recheck's MB2)."""
    from dentalct import cli

    table = {12: 13, 13: 12, 22: 23, 23: 22}

    class Ph:
        hu, labels = permanent.hu, _relabel(permanent.labels, lambda a: np.vectorize(
            lambda v: table.get(int(v), int(v)), otypes=[a.dtype])(a))

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    p, q = tmp_path / "p", tmp_path / "q"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess"]) == 0
    base = ["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--no-figures", "--scan",
            str(tmp_path / "scans")]
    assert cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(p),
                            "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORONE"]) == 0
    first = json.loads((p / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    # the renumbered map's meshes, in its folder: they carry its numbers (third recheck S-A)
    assert cli.main(["meshes", "--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--image",
                     str(p / "ABCDEFGH_cbct_image.nii.gz"), "--out", str(p / "meshes")]) == 0
    assert (p / "meshes" / "ABCDEFGH_cbct_tooth_22.stl").is_file()
    assert cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(q),
                            "--confirm-renumbering", "22:23,23:22", "--by", "DOCTORTWO"]) == 0
    assert not list((p / "meshes").glob("ABCDEFGH_cbct_*"))
    second = json.loads((q / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    (earlier,) = second["earlier"]
    assert earlier["event_id"] == first["event_id"] and earlier["confirmed_by"] == "DOCTORONE"
    assert _seg(p)["superseded_by_event"] == second["event_id"]
    # q holds its own renumbering now: predict's folder's renumbered map is not analysed or renumbered into it -
    # the one there would be replaced or left beside other numbers (third recheck m-B, probes Q3, Q4)
    held = (q / "ABCDEFGH_cbct_renumbering.json").read_bytes()
    for extra in ([], ["--confirm-renumbering", "22:23,23:22", "--by", "DOCTORTWO"]):
        with pytest.raises(SystemExit, match="this folder holds another renumbering"):
            cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(q),
                             *extra])
        assert (q / "ABCDEFGH_cbct_renumbering.json").read_bytes() == held
    # its journal alone, its renumbered map gone, still holds the folder (the author's mutant B5); so does its
    # renumbered map alone, its journal gone (the fourth recheck's mutant MB2)
    q_map, q_journal = q / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", q / "ABCDEFGH_cbct_renumbering.json"
    map_bytes = q_map.read_bytes()
    q_map.unlink()
    with pytest.raises(SystemExit, match="this folder holds another renumbering"):
        cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(q)])
    assert q_journal.read_bytes() == held
    q_map.write_bytes(map_bytes)
    q_journal.unlink()
    with pytest.raises(SystemExit, match=r"this folder holds another renumbering of the study \(event unknown"):
        cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(q)])
    assert q_map.read_bytes() == map_bytes and not q_journal.exists()


def test_a_blocked_analysis_of_the_renumbered_map_records_none_and_its_journal_s_loss_is_said(
        tmp_path, monkeypatch, permanent, capsys):
    """Second recheck m-1 (probe P1b; mutants R9, R10): the renumbered map analysed while the study is blocked (the
    anonymiser's sidecar, both copies, now gives a child's age: rule 3.6) - the analysis records no renumbering (its
    outputs carry no number) and the console says the journal goes with the numbered outputs, never that it stays.
    Then, the sidecar as it was: the map is still the renumbered one - by its name - and is recorded so, without the
    changes its lost journal held; the report says so - and a further confirmed renumbering of it is refused (fourth
    recheck, MN2)."""
    from dentalct import cli, volmeta
    from dentalct.io import image_info, write_json

    p = _predict_and_confirm(tmp_path, monkeypatch, permanent)
    ren, journal = p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", p / "ABCDEFGH_cbct_renumbering.json"
    again = ["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(ren), "--out", str(p),
             "--no-figures"]
    sides = [tmp_path / "in" / "ABCDEFGH_cbct.json", p / "ABCDEFGH_cbct.json"]
    saved = [s.read_bytes() for s in sides]
    child = volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="120M", days_from_anchor="0", tech={},
                            info=image_info(permanent.raw()), age_source="birth_and_study_dates")
    for side in sides:
        write_json(side, child)
    capsys.readouterr()
    assert cli.main(again) == 0
    console = capsys.readouterr().out
    inputs = _analysis(p)["provenance"]["inputs"]
    assert inputs["labels_renumbered_from_scan"] is True and "renumbering" not in inputs          # mutant R9
    assert "its journal stays" not in console and "its journal among them" in console
    assert not journal.exists() and ren.is_file()
    for side, b in zip(sides, saved):
        side.write_bytes(b)
    capsys.readouterr()
    assert cli.main(again) == 0
    console = capsys.readouterr().out
    inputs = _analysis(p)["provenance"]["inputs"]
    assert inputs["labels_renumbered_from_scan"] is True                                         # mutant R10
    rec = inputs["renumbering"]
    assert {k: rec[k] for k in ("journal", "known_by", "confirmed_in")} == {
        "journal": "not_found", "known_by": "name", "confirmed_in": "earlier_run"} and "changes" not in rec
    assert "its journal (<ID>_renumbering.json) is not here" in console
    assert "журналу перенумерації тут немає" in (p / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    # nor is it renumbered further: the earlier renumbering would end unrecorded (the fourth recheck's mutant MN2)
    with pytest.raises(SystemExit, match="its journal is not here"):
        cli.main(again + ["--scan", str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by",
                          "DOCTORX"])


def test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record(tmp_path, monkeypatch, permanent, capsys):
    """Second recheck m-4 (probe P1 i), third recheck m-A (probe Q2): a copy of the renumbered map, under another name,
    analysed into a folder without its journal.  Renumbered in predict's folder, its journal there is read: the
    analysis records the renumbering with its changes.  Renumbered in another folder, only predict's record names its
    digest: the analysis records that it is renumbered (the event, no changes), never "not renumbered" - and refuses a
    further renumbering of it, which would leave the earlier one unrecorded."""
    from dentalct import cli

    p = _predict_and_confirm(tmp_path, monkeypatch, permanent)
    journal = json.loads((p / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    c = tmp_path / "c"
    c.mkdir()
    shutil.copy(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", c / "ABCDEFGH_cbct_labels.nii.gz")
    capsys.readouterr()
    assert cli.main(["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(c / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(c), "--no-figures"]) == 0
    assert "renumbering confirmed earlier" in capsys.readouterr().out
    rec = _analysis(c)["provenance"]["inputs"]["renumbering"]
    assert rec["event_id"] == journal["event_id"] and rec["changes"] == [[12, 13], [13, 12]] and "journal" not in rec
    # predict's map renumbered into another folder; a copy of that map, its journal nowhere here
    p2, q2, c2 = tmp_path / "p2", tmp_path / "q2", tmp_path / "c2"
    assert cli.main(["predict", str(tmp_path / "in" / "ABCDEFGH_cbct.nii.gz"), "--model", "x", "--out", str(p2),
                     "--no-postprocess"]) == 0
    assert cli.main(["analyze", "--image", str(p2 / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(p2 / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(q2), "--no-figures", "--scan",
                     str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORX"]) == 0
    event = json.loads((q2 / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))["event_id"]
    c2.mkdir()
    shutil.copy(q2 / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", c2 / "ABCDEFGH_cbct_labels.nii.gz")
    copy = ["analyze", "--image", str(p2 / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
            str(c2 / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(c2), "--no-figures"]
    capsys.readouterr()
    assert cli.main(copy) == 0
    assert "predict's record names it" in capsys.readouterr().out
    inputs = _analysis(c2)["provenance"]["inputs"]
    assert inputs["labels_renumbered_from_scan"] is True
    rec = inputs["renumbering"]
    assert rec["journal"] == "not_found" and rec["known_by"] == "predict_record" and "changes" not in rec
    assert rec["event_id"] == event and _seg(p2)["superseded_by_event"] == event
    with pytest.raises(SystemExit, match="its journal is not here"):
        cli.main(copy + ["--scan", str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by",
                         "DOCTORX"])
    assert not (c2 / "ABCDEFGH_cbct_renumbering.json").exists()


def test_a_mark_of_an_earlier_version_goes_only_with_the_renumbered_map_in_predict_s_folder(
        tmp_path, monkeypatch, permanent, capsys):
    """Second recheck m-3 (probe P3; mutants R11, R12): a mark an earlier version wrote names the renumbered map's file
    and no event, no folder.  A renumbered map of that name removed in another folder may be another renumbering's:
    the mark stays, and the console and `meshes` say what the record does not know.  Removed in predict's own folder,
    it is the mark's: the mark goes, and `meshes` takes predict's map again."""
    from dentalct import cli

    p = _predict_and_confirm(tmp_path, monkeypatch, permanent)
    own = p / "ABCDEFGH_cbct_labels.nii.gz"
    base = ["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(own), "--no-figures"]
    q = tmp_path / "q"
    assert cli.main(base + ["--out", str(q), "--scan", str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12",
                            "--by", "DOCTORX"]) == 0
    segp = p / "ABCDEFGH_cbct_segmentation.json"

    def as_an_earlier_version_wrote():
        d = _seg(p)
        d.pop("superseded_by_event", None)
        d.pop("superseded_by_sha256", None)
        segp.write_text(json.dumps(d), encoding="utf-8")

    as_an_earlier_version_wrote()
    capsys.readouterr()
    assert cli.main(base + ["--out", str(q)]) == 0
    console = capsys.readouterr().out
    assert not (q / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz").exists()
    assert _seg(p)["superseded_by"] == "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"            # mutant R12
    assert "does not say in which folder that map is" in console
    capsys.readouterr()
    assert cli.main(["meshes", "--labels", str(own), "--out", str(tmp_path / "m")]) == 2
    assert "names no folder" in capsys.readouterr().out
    assert cli.main(base + ["--out", str(p)]) == 0
    assert not (p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz").exists() and not MARK_KEYS & set(_seg(p))  # R11
    assert cli.main(["meshes", "--labels", str(own), "--out", str(tmp_path / "m2")]) == 0


def test_predict_s_mark_goes_by_the_journal_s_own_event(tmp_path, monkeypatch, permanent):
    """Second recheck, mutant R13: the fusion files of a renumbering gone (removed by hand) - the removed journal's own
    event is what takes predict's mark away when predict's map is analysed again in that folder."""
    from dentalct import cli

    p = _predict_and_confirm(tmp_path, monkeypatch, permanent)
    shutil.rmtree(p / "fusion")
    assert cli.main(["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(p), "--no-figures"]) == 0
    assert not (p / "ABCDEFGH_cbct_renumbering.json").exists() and not MARK_KEYS & set(_seg(p))


def test_the_report_names_the_jaw_the_journal_names_and_the_first_pass_is_said_as_such(tmp_path, capsys):
    """Second recheck m-2 (probe P2): 42 and 43 swapped in a lower jaw with 38 impacted, 48 erupted, 32 missing.  The
    renumbering's first fusion pass has no analysis yet - 38 counts as a tooth the scan lacks: the side is not
    determined, and the journal records the change as made in a doubtful jaw.  The final fusion, with 38 below the
    plane, finds no sign of mirroring.  The report says what the journal says, as the first pass's; the console's
    first-pass lines are said as such."""
    from dentalct import cli
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_image, write_json
    from dentalct.qa import orientation as OQ

    ph = make_phantom(PhantomConfig(spacing=0.6, missing=(18, 28, 46, 36, 32)))
    folder = tmp_path / "ph"
    folder.mkdir()
    vol, lab = folder / "phantom-lowj_cbct.nii.gz", folder / "phantom-lowj_cbct_labels.nii.gz"
    write_image(ph.raw(), vol)
    write_image(_relabel(ph.labels, lambda a: np.where(a == 42, 43, np.where(a == 43, 42, a))), lab)
    write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,
                                                              PV.image_digest(read_image(vol)),
                                                              PV.image_digest(sitk.ReadImage(str(lab)))))
    scan = tmp_path / "scan"
    write_ios_crowns(ios_crowns(ph, transform=random_rigid(np.random.default_rng(8), 25, 30), seed=1), scan, "PH")
    out = tmp_path / "a"
    capsys.readouterr()
    assert cli.main(["analyze", "--image", str(vol), "--labels", str(lab), "--out", str(out), "--no-figures",
                     "--scan", str(scan), "--confirm-renumbering", "42:43,43:42", "--by", "DOCTORONE"]) == 0
    console = capsys.readouterr().out
    j = json.loads((out / "phantom-lowj_cbct_renumbering.json").read_text(encoding="utf-8"))
    fu = json.loads((out / "fusion" / "phantom-lowj_cbct_fusion.json").read_text(encoding="utf-8"))
    assert j["jaws_with_doubtful_scan_side"] == ["lower"]
    assert fu["lower"]["handedness"]["state"] == "given_fits_better", fu["lower"]["handedness"]
    html = (out / "phantom-lowj_cbct_report.html").read_text(encoding="utf-8")
    assert "Зміну підтверджено для щелепи, скан якої може бути дзеркальним чи сторону якого не визначено (нижньої) " \
           "— так сказав перший прохід злиття" in html
    assert "[fusion, first pass on the map's own numbers] lower: whether the scan is mirrored cannot be told" in console


def test_an_erupted_third_molar_counts_in_the_tooth_sets():
    """Second recheck, mutant R1 (the reviewer's X3): the analysis writes an eruption entry for every third molar - an
    erupted one without a depth below the plane; only that depth leaves a tooth out of the sets.  38 impacted (9 mm),
    48 erupted, 32 missing: the true scan - no sign of mirroring; its mirrored export holds exactly the CBCT's teeth
    mirrored, 48 counted - possibly mirrored.  Were 48 left out, the mirrored scan would hold a tooth (38, from 48) that
    the mirrored CBCT set lacks: undetermined, no longer "may be mirrored"."""
    ph = make_phantom(PhantomConfig(spacing=0.6, missing=(18, 28, 46, 36, 32)))
    rec = {"structures": {"eruption": {"38": {"tip_below_plane_mm": 9.0, "winter_angle_deg": 0.0},
                                       "48": {"winter_angle_deg": 0.0}}}}      # as an analysis writes them
    teeth = cbct_teeth(ph.labels, rec)
    assert teeth[38].below_plane and not teeth[48].below_plane
    lower = {f: t for f, t in teeth.items() if L.jaw_of(f) == "lower"}
    scan = ios_crowns(ph, transform=random_rigid(np.random.default_rng(8), 25, 30))["lower"]
    true = fuse_jaw(scan, lower, "lower", per_tooth=False)["handedness"]
    mirrored = fuse_jaw(_mirrored({"lower": scan})["lower"], lower, "lower", per_tooth=False)["handedness"]
    assert true["state"] == "given_fits_better", true
    assert mirrored["state"] == "mirrored_copy_fits_better" and mirrored["possibly_mirrored"], mirrored


def test_the_console_and_the_report_name_the_teeth_the_scan_lacks(phantom, analysis, tmp_path):
    """Second recheck, mutants R5-R7: the tooth sets' undetermined state names its teeth on the console and in the
    report, in the report's own words (the partial upper scan 11-17, 21-23 of the CBCT without 14)."""
    from dentalct.report import _fusion_inputs_html

    lab = _relabel(phantom.labels, lambda a: np.where(a == 14, L.MAXILLA, a))
    up = ios_crowns(phantom, transform=random_rigid(np.random.default_rng(600), 25, 30), seed=1)["upper"]
    write_ios_crowns({"upper": {f: v for f, v in up.items() if f in (11, 12, 13, 14, 15, 16, 17, 21, 22, 23)}},
                     tmp_path / "scan", "PH")
    lines: list[str] = []
    qa = analysis["qa"]          # the checks that clear the phantom: the fusion runs (as the renumbering's first pass)
    res = fuse(lab, [tmp_path / "scan"], tmp_path / "o", "PH", analysis=None, per_tooth=False, log=lines.append,
               dentition=qa["dentition"], orientation=qa["orientation"])
    h = res["upper"]["handedness"]
    assert h["state"] == "undetermined" and h["tooth_sets"]["cbct_teeth_the_scan_lacks"] == [24, 25, 26, 27], h
    assert any("the scan lacks 24, 25, 26, 27, which the CBCT has, while holding their partners" in x
               for x in lines), lines                                                           # mutant R7
    html = "".join(_fusion_inputs_html(res, {}))
    assert "скан і КПКТ мають різні зуби на двох боках дуги" in html                           # mutant R6
    assert "у скані немає 24, 25, 26, 27, які є на КПКТ" in html                                # mutant R5


def test_a_flagged_document_without_a_jaw_flags_only_the_jaws_of_its_own_scan(phantom, analysis, tmp_path):
    """Second recheck, mutant R31: a labelled upper mesh whose dental-seg document names no jaw - no crown is named
    after it to tell - flags the jaws its own scan holds, the upper; never the lower jaw of another scan."""
    import trimesh

    crowns = ios_crowns(phantom)
    up = tmp_path / "up"
    up.mkdir()
    V, F, lab = [], [], []
    for f, (v, faces) in sorted(crowns["upper"].items()):
        F.append(faces + sum(len(x) for x in V))
        V.append(v)
        lab += [f] * len(v)
    trimesh.Trimesh(np.vstack(V), np.vstack(F), process=False).export(up / "PH_upper.ply")
    _doc(up, "PH_upper", quality={"flags": [{"code": "possibly_mirrored", "target": "scan"}]}, labels=lab)
    write_ios_crowns({"lower": crowns["lower"]}, tmp_path / "low", "PH")
    _doc(tmp_path / "low", "PH_lower")
    res = fuse(phantom.labels, [up / "PH_upper.ply", tmp_path / "low"], tmp_path / "o", "PH", analysis=analysis,
               log=lambda *a: None)
    first = res["scan_inputs"][0]
    assert first["jaws"] == ["upper"] and first["documents"][0]["jaw"] is None
    assert first["documents"][0]["seg_possibly_mirrored"]
    assert res["upper"]["handedness"]["dental_seg_flag"] and not res["lower"]["handedness"].get("dental_seg_flag")


def test_a_date_shaped_schema_or_version_is_left_out(tmp_path):
    """Second recheck m-5 (probe P4): a schema or version that reads as a date ("14.03.92", "31.12.95", "1.2.24") or a
    number of the 2090s never reaches the fusion files; dental-seg's own ("dental-seg/2.0", 0.x versions) does."""
    p = tmp_path / "d.json"
    for schema, version, kept in (("dental-seg/2.0", "0.2.0.dev0", (True, True)),
                                  ("dental-seg/14.03", "14.03.92", (False, False)),
                                  ("dental-seg/2.0", "31.12.95", (True, False)),
                                  ("dental-seg/2.0", "1.2.24", (True, False)),
                                  ("dental-seg/2.0", "209.104.2", (True, False)),
                                  ("dental-seg/2091.1", "2091.1", (False, False))):
        p.write_text(json.dumps({"schema": schema, "meta": {"producer": {"tool": "dental-seg", "version": version}}}),
                     encoding="utf-8")
        info = scan_document(p)[0]
        assert (info["schema"] == schema) is kept[0], (schema, info)
        assert ((info["producer"] or {}).get("version") == version) is kept[1], (version, info)


def test_the_fusion_section_of_a_renumbered_map_without_its_journal_names_no_change():
    """The author's mutant B3 (round 3): a renumbered map without its journal, analysed with a scan - the report's
    fusion section says the journal is not here and lists no change."""
    from dentalct.report import NO_JOURNAL_UK, _fusion_inputs_html

    result = {"provenance": {"inputs": {"renumbering": {"journal": "not_found", "known_by": "name",
                                                        "confirmed_in": "earlier_run"}}}}
    html = "".join(_fusion_inputs_html({"scan_inputs": []}, result))
    assert NO_JOURNAL_UK in html and "<li>" not in html

def _two_pairs_swapped(tmp_path, monkeypatch, permanent):
    """predict swapped 12/13 and 22/23; the scans and predict's folder p (fourth recheck's probes)."""
    from dentalct import cli

    table = {12: 13, 13: 12, 22: 23, 23: 22}

    class Ph:
        hu, labels = permanent.hu, _relabel(permanent.labels, lambda a: np.vectorize(
            lambda v: table.get(int(v), int(v)), otypes=[a.dtype])(a))

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    p = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess"]) == 0
    return p, ["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--no-figures", "--scan",
               str(tmp_path / "scans")]


def test_a_copy_renumbered_elsewhere_keeps_the_renumbering_the_journal_in_predict_s_folder_holds(
        tmp_path, monkeypatch, permanent):
    """Third recheck m-A, fourth recheck MJ3 (probe Q2): 12:13,13:12 confirmed in predict's folder p; a copy of the
    renumbered map, under another name in c, renumbered there (22:23,23:22).  Its journal keeps the first
    renumbering as the earlier one - its changes and who confirmed it, read from the journal in predict's folder - and
    predict's record names the latest event; predict's map analysed again in p removes p's renumbering, while c's
    journal keeps both and c's map still supersedes predict's."""
    from dentalct import cli

    p, base = _two_pairs_swapped(tmp_path, monkeypatch, permanent)
    c = tmp_path / "c"
    own = p / "ABCDEFGH_cbct_labels.nii.gz"
    assert cli.main(base + ["--labels", str(own), "--out", str(p), "--confirm-renumbering", "12:13,13:12", "--by",
                            "DOCTORONE"]) == 0
    first = json.loads((p / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    c.mkdir()
    shutil.copy(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", c / "ABCDEFGH_cbct_labels.nii.gz")
    assert cli.main(base + ["--labels", str(c / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(c),
                            "--confirm-renumbering", "22:23,23:22", "--by", "DOCTORTWO"]) == 0
    second = json.loads((c / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    (earlier,) = second["earlier"]
    assert earlier["event_id"] == first["event_id"] and earlier["changes"] == [[12, 13], [13, 12]]
    assert earlier["confirmed_by"] == "DOCTORONE" and second["confirmed_by"] == "DOCTORTWO"
    assert _seg(p)["superseded_by_event"] == second["event_id"]
    assert cli.main(base[:4] + ["--labels", str(own), "--out", str(p)]) == 0
    assert not (p / "ABCDEFGH_cbct_renumbering.json").exists()
    assert json.loads((c / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8")) == second
    assert _seg(p)["superseded_by_event"] == second["event_id"]


def test_a_renumbering_removes_the_study_s_meshes_from_each_of_its_three_folders(tmp_path, monkeypatch, permanent,
                                                                              capsys):
    """Third recheck S-A, fourth recheck MA1, MA2, MA4, m-F: predict's folder p, q (12:13,13:12 on predict's map) and
    r (22:23,23:22 on q's renumbered map) each hold the study's meshes of q's map in meshes/ before the second
    renumbering; it removes them from all three - the output folder, the analysed map's, predict's - and says so, and
    that meshes written anywhere else keep the numbers before it."""
    from dentalct import cli

    p, base = _two_pairs_swapped(tmp_path, monkeypatch, permanent)
    q, r = tmp_path / "q", tmp_path / "r"
    assert cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(q),
                            "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORONE"]) == 0
    m1 = q / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"
    for folder in (p, q, r):
        assert cli.main(["meshes", "--labels", str(m1), "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--out",
                         str(folder / "meshes")]) == 0
        assert list((folder / "meshes").glob("ABCDEFGH_cbct_*.stl")), folder.name
    capsys.readouterr()
    assert cli.main(base + ["--labels", str(m1), "--out", str(r), "--confirm-renumbering", "22:23,23:22", "--by",
                            "DOCTORTWO"]) == 0
    console = capsys.readouterr().out
    for folder in (p, q, r):
        assert not list((folder / "meshes").glob("ABCDEFGH_cbct_*")), folder.name
    assert "removed from meshes/ in this folder, in the analysed map's and in predict's" in console
    assert "meshes written anywhere else keep those numbers" in console


def test_an_intermediate_map_of_a_chain_is_a_renumbered_map(tmp_path, monkeypatch, permanent, capsys):
    """Fourth recheck m-E (probe R5): two renumberings in p (12:13,13:12, then 22:23,23:22 on its renumbered map) and
    a copy of the map between them, in m.  Analysed into its own folder, the copy is the scan's renumbering - the
    first, read from the journal of the later one, which holds it - never "not renumbered"; analysed into p, refused:
    p's renumbered map, journal and predict's record stay as they are."""
    from dentalct import cli

    p, base = _two_pairs_swapped(tmp_path, monkeypatch, permanent)
    ren, journal = p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", p / "ABCDEFGH_cbct_renumbering.json"
    assert cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(p),
                            "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORONE"]) == 0
    first = json.loads(journal.read_text(encoding="utf-8"))
    m = tmp_path / "m"
    m.mkdir()
    shutil.copy(ren, m / "ABCDEFGH_cbct_labels.nii.gz")
    assert cli.main(base + ["--labels", str(ren), "--out", str(p), "--confirm-renumbering", "22:23,23:22", "--by",
                            "DOCTORTWO"]) == 0
    second = json.loads(journal.read_text(encoding="utf-8"))
    mid = base[:4] + ["--labels", str(m / "ABCDEFGH_cbct_labels.nii.gz")]
    capsys.readouterr()
    assert cli.main(mid + ["--out", str(m)]) == 0
    console = capsys.readouterr().out
    inputs = _analysis(m)["provenance"]["inputs"]
    assert inputs["labels_renumbered_from_scan"] is True
    rec = inputs["renumbering"]
    assert rec["event_id"] == first["event_id"] and rec["changes"] == [[12, 13], [13, 12]] and "journal" not in rec
    assert "earlier" not in rec and "labels_changed_since" not in rec
    assert f"a map between two renumberings - the journal of the later one (event {second['event_id']})" in console
    assert "DOCTORONE" not in console and "DOCTORONE" not in json.dumps(inputs)
    held = {f: f.read_bytes() for f in (ren, journal)}
    with pytest.raises(SystemExit, match="this folder holds a later renumbering of this map"):
        cli.main(mid + ["--out", str(p)])
    assert {f: f.read_bytes() for f in (ren, journal)} == held
    assert _seg(p)["superseded_by_event"] == second["event_id"]


def test_a_refused_analysis_leaves_no_new_folder(tmp_path, monkeypatch, permanent):
    """Fourth recheck (cosmetic, probe R4b): a refused run makes no output folder - here a renumbered map known by its
    name alone, its journal gone, renumbered further into a folder that does not exist yet."""
    from dentalct import cli

    p = _predict_and_confirm(tmp_path, monkeypatch, permanent)
    (p / "ABCDEFGH_cbct_renumbering.json").unlink()            # the renumbered map known by its name alone
    fresh = tmp_path / "fresh"
    with pytest.raises(SystemExit, match="its journal is not here"):
        cli.main(["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                  str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(fresh), "--no-figures",
                  "--scan", str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORX"])
    assert not fresh.exists()


def test_each_intermediate_map_of_a_three_step_chain_carries_the_chain_up_to_it(tmp_path, monkeypatch, permanent,
                                                                                 capsys):
    """Fifth recheck, mutants ME1, ME2, MF2: three renumberings in p (12:13,13:12, 22:23,23:22, 32:33,33:32), a copy of
    the map after the first and one after the second.  The first copy is the first renumbering, matched with the older
    of the journal's earlier entries; the second is the second renumbering with the first as its earlier one.  The
    first renumbering, with no meshes anywhere, says that meshes written elsewhere keep the old numbers - and claims no
    removal."""
    from dentalct import cli

    table = {12: 13, 13: 12, 22: 23, 23: 22, 32: 33, 33: 32}

    class Ph:
        hu, labels = permanent.hu, _relabel(permanent.labels, lambda a: np.vectorize(
            lambda v: table.get(int(v), int(v)), otypes=[a.dtype])(a))

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    p = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess"]) == 0
    image = p / "ABCDEFGH_cbct_image.nii.gz"
    ren, journal = p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", p / "ABCDEFGH_cbct_renumbering.json"
    base = ["analyze", "--image", str(image), "--out", str(p), "--no-figures", "--scan", str(tmp_path / "scans")]
    events, copies = [], []
    for k, (change, by) in enumerate((("12:13,13:12", "DOCTORONE"), ("22:23,23:22", "DOCTORTWO"),
                                      ("32:33,33:32", "DOCTORTHREE"))):
        capsys.readouterr()
        assert cli.main(base + ["--labels", str(ren if k else p / "ABCDEFGH_cbct_labels.nii.gz"),
                                "--confirm-renumbering", change, "--by", by]) == 0
        console = capsys.readouterr().out
        if k == 0:                                           # no meshes yet: nothing removed, and none claimed (MF2)
            assert "removed from meshes/" not in console and "meshes written anywhere else keep" in console
        events.append(json.loads(journal.read_text(encoding="utf-8"))["event_id"])
        if k < 2:
            copies.append(tmp_path / f"copy{k + 1}")
            copies[-1].mkdir()
            shutil.copy(ren, copies[-1] / "ABCDEFGH_cbct_labels.nii.gz")
    assert [e["event_id"] for e in json.loads(journal.read_text(encoding="utf-8"))["earlier"]] == events[1::-1]
    records = []
    for c in copies:
        assert cli.main(["analyze", "--image", str(image), "--labels", str(c / "ABCDEFGH_cbct_labels.nii.gz"), "--out",
                         str(c), "--no-figures"]) == 0
        inputs = _analysis(c)["provenance"]["inputs"]
        assert inputs["labels_renumbered_from_scan"] is True, c.name
        records.append(inputs["renumbering"])
    first, second = records
    # ME1: the first copy matches the older of the journal's earlier entries
    assert first["event_id"] == events[0] and first["changes"] == [[12, 13], [13, 12]] and "earlier" not in first
    # ME2: the second copy's record is the chain up to it - the first renumbering its earlier one
    assert second["event_id"] == events[1] and second["changes"] == [[22, 23], [23, 22]]
    assert [e["event_id"] for e in second["earlier"]] == [events[0]]
    assert "DOCTORONE" not in json.dumps(records) and "DOCTORTWO" not in json.dumps(records)
