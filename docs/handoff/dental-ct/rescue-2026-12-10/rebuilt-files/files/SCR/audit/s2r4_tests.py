"""Round 4 of the stages 2-3 tests (third recheck).  usage: s2r4_tests.py <package dir>"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "tests" / "test_audit_17_11_recheck.py"
s = p.read_text(encoding="utf-8")


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:100], s.count(a))
    s = s.replace(a, b)


# the chain test: meshes between the renumberings (S-A), a third step on an edited map (S1c, S1e), a mark of an earlier
# event of the chain (S1h, R13b), no doctor's ID on the console (m-D)
start = s.index("def test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering(")
end = s.index("def test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering(")
s = s[:start] + '''def test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering(tmp_path, monkeypatch, permanent, capsys):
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
    assert "meshes had the numbers before this renumbering: removed" in console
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


''' + s[end:]

# the other folder: allowed into a folder without a renumbering; refused into one that holds another (m-B)
rep('''    second = json.loads((q / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    (earlier,) = second["earlier"]
    assert earlier["event_id"] == first["event_id"] and earlier["confirmed_by"] == "DOCTORONE"
    assert _seg(p)["superseded_by_event"] == second["event_id"]
''', '''    second = json.loads((q / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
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
''')

# the copy elsewhere: by the journal in predict's folder (m-A); by predict's record alone, and then no further
# renumbering of it (its journal is not here)
start = s.index("def test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record(")
end = s.index("def test_a_mark_of_an_earlier_version_goes_only_with_the_renumbered_map_in_predict_s_folder(")
s = s[:start] + '''def test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record(tmp_path, monkeypatch, permanent, capsys):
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
    assert cli.main(["predict", str(tmp_path / "in"), "--model", "x", "--out", str(p2), "--no-postprocess"]) == 0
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


''' + s[end:]

# the fusion section of a map without its journal (the author's mutant B3, round 3)
s = s.rstrip("\n") + '''


def test_the_fusion_section_of_a_renumbered_map_without_its_journal_names_no_change():
    """The author's mutant B3 (round 3): a renumbered map without its journal, analysed with a scan - the report's
    fusion section says the journal is not here and lists no change."""
    from dentalct.report import NO_JOURNAL_UK, _fusion_inputs_html

    result = {"provenance": {"inputs": {"renumbering": {"journal": "not_found", "known_by": "name",
                                                        "confirmed_in": "earlier_run"}}}}
    html = "".join(_fusion_inputs_html({"scan_inputs": []}, result))
    assert NO_JOURNAL_UK in html and "<li>" not in html
'''
p.write_text(s, encoding="utf-8")
print("ok")
