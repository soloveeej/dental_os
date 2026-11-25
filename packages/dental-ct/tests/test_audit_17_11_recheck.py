"""The recheck of stages 2-3 of the dental-ct audit of 17.11.2026 (its findings N1-N9, from the reviewer's probes): the
mirror check when the scan and the CBCT hold different teeth, what a renumbering leaves after a later analysis,
dental-seg's flag on the jaw its document is of, the document's codes, a jaw whose scan does not register, the journal
before the map."""
from __future__ import annotations

import dataclasses
import json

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
