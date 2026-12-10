"""Round 5 of the stages 2-3 tests (fourth recheck: m-E, m-F and the surviving mutants MA1, MA2, MA4, MB2, MN2, MJ3).
usage: s2r5_tests.py <package dir>"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "tests/test_audit_17_11_recheck.py"
s = p.read_text(encoding="utf-8")


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:100], s.count(a))
    s = s.replace(a, b)


# m-F: the console names where the meshes went and says that meshes elsewhere keep the old numbers
rep('''    assert "meshes had the numbers before this renumbering: removed" in console
''', '''    assert "meshes have the numbers before this renumbering: removed from meshes/" in console
    assert "meshes written anywhere else keep those numbers" in console                            # m-F
''')
# MB2: another renumbered map without its journal holds the folder too
rep('''    # its journal alone, its renumbered map gone, still holds the folder (the author's mutant B5)
    (q / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz").unlink()
    with pytest.raises(SystemExit, match="this folder holds another renumbering"):
        cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(q)])
    assert (q / "ABCDEFGH_cbct_renumbering.json").read_bytes() == held
''', '''    # its journal alone, its renumbered map gone, still holds the folder (the author's mutant B5); so does its
    # renumbered map alone, its journal gone (the fourth recheck's mutant MB2)
    q_map, q_journal = q / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", q / "ABCDEFGH_cbct_renumbering.json"
    map_bytes = q_map.read_bytes()
    q_map.unlink()
    with pytest.raises(SystemExit, match="this folder holds another renumbering"):
        cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(q)])
    assert q_journal.read_bytes() == held
    q_map.write_bytes(map_bytes)
    q_journal.unlink()
    with pytest.raises(SystemExit, match=r"this folder holds another renumbering of the study \\(event unknown"):
        cli.main(base + ["--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(q)])
    assert q_map.read_bytes() == map_bytes and not q_journal.exists()
''')
rep('''    journal and map, or its journal alone: the first folder's renumbered map is not analysed or renumbered into it
    (m-B; the author's mutant B5)."""''', '''    journal and map, its journal alone or its map alone: the first folder's renumbered map is not analysed or
    renumbered into it (m-B; the author's mutant B5, the fourth recheck's MB2)."""''')
# MN2: a map known by its name alone is not renumbered further
rep('''    assert "its journal (<ID>_renumbering.json) is not here" in console
    assert "журналу перенумерації тут немає" in (p / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
''', '''    assert "its journal (<ID>_renumbering.json) is not here" in console
    assert "журналу перенумерації тут немає" in (p / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    # nor is it renumbered further: the earlier renumbering would end unrecorded (the fourth recheck's mutant MN2)
    with pytest.raises(SystemExit, match="its journal is not here"):
        cli.main(again + ["--scan", str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by",
                          "DOCTORX"])
''')
rep('''    changes its lost journal held; the report says so."""''', '''    changes its lost journal held; the report says so - and a further confirmed renumbering of it is refused (fourth
    recheck, MN2)."""''')
new_tests = '''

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
    """Fourth recheck (cosmetic, probe R4b): a refused run - here the intermediate map of the test above analysed
    into the folder of the chain is not, a map whose journal is nowhere renumbered further is - makes no output
    folder."""
    from dentalct import cli

    p = _predict_and_confirm(tmp_path, monkeypatch, permanent)
    (p / "ABCDEFGH_cbct_renumbering.json").unlink()            # the renumbered map known by its name alone
    fresh = tmp_path / "fresh"
    with pytest.raises(SystemExit, match="its journal is not here"):
        cli.main(["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                  str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--out", str(fresh), "--no-figures",
                  "--scan", str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by", "DOCTORX"])
    assert not fresh.exists()
'''
s = s.rstrip("\n") + new_tests
p.write_text(s, encoding="utf-8")
print("ok")
