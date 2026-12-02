"""The clinic's path of the import: the scan registered in the shared ID table (the platform's brief 4.4; the review
of phase 4, R4-06). The table and the "export" are made here - synthetic names, synthetic days; the repository test
`tests/test_anchor_contract.py` holds this copy of the anchor rules to the other modules'."""
import csv
import datetime as dt
import hashlib
import json
import shutil
import unicodedata

import pytest

from dentalface import deid, scan, synthetic
from test_mesh import grid

CASE = "Synthetic Case 7"
DAY = "2020-03-04"


def rows(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def patch(tmp_path, name="patch.obj", **kw):
    raw = tmp_path / "export" / name
    raw.parent.mkdir(exist_ok=True)
    raw.write_bytes(synthetic._obj(*grid(**kw)))
    return raw


@pytest.fixture()
def clinic(tmp_path):
    return {"ids": tmp_path / "clinic" / "ids.csv", "dst": tmp_path / "faces", "raw": patch(tmp_path)}


def run(clinic, raw=None, **kw):
    options = {"case": CASE, "state": "rest", "source": "face_scanner", "day": DAY, **kw}
    return deid.import_face(raw or clinic["raw"], clinic["dst"], clinic["ids"], **options)


def held(clinic):
    """Every file of the clinic's tables and of the folder of imported scans, with its bytes."""
    return {p: p.read_bytes() for root in (clinic["ids"].parent, clinic["dst"]) if root.exists()
            for p in sorted(root.rglob("*")) if p.is_file()}


def table(path, *records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=deid.MAPPING_FIELDS)
        w.writeheader()
        w.writerows({**dict.fromkeys(deid.MAPPING_FIELDS, ""), **r} for r in records)


def test_a_first_scan_gets_an_id_a_tag_an_anchor_and_its_days(clinic):
    done = run(clinic)
    assert done["imported"] == 1 and done["new_id"] is True and done["tag"] == "face"
    assert done["days_from_anchor"] == 0 and done["folder"] == f"{done['anon_id']}_face"
    assert scan.PSEUDONYM.fullmatch(done["anon_id"])
    doc, ply = scan.load(clinic["dst"] / done["folder"])
    assert not list(scan.validator("face_scan.v1.schema.json").iter_errors(doc))
    assert (doc["case_id"], doc["study_id"], doc["days_from_anchor"], doc["synthetic"]) == \
        (done["anon_id"], "face", 0, False)
    anchor, row = rows(clinic["ids"])
    assert anchor == {"anon_id": done["anon_id"], "jaw": "anchor", "case": "", "source": anchor["source"],
                      "sha256": "", "anonymized_at": anchor["anonymized_at"], "anchor_date": DAY}
    assert anchor["source"].startswith("dentalface import")
    assert (row["anon_id"], row["jaw"], row["case"], row["source"], row["anchor_date"]) == \
        (done["anon_id"], "face", CASE, "dentalface import", "")
    assert row["sha256"] == doc["surface"]["sha256"] == hashlib.sha256(ply).hexdigest()
    (private,) = rows(clinic["ids"].with_name(deid.PRIVATE))
    assert private["scan_date"] == DAY and private["case"] == CASE and private["status"] == "imported"
    assert private["sha256"] == hashlib.sha256(clinic["raw"].read_bytes()).hexdigest() == doc["input"]["sha256"]
    (listed,) = rows(clinic["dst"] / deid.MANIFEST)
    assert listed == {"anon_id": done["anon_id"], "tag": "face", "folder": done["folder"], "state": "rest",
                      "source_class": "face_scanner", "days_from_anchor": "0", "sha256": doc["surface"]["sha256"]}
    assert not clinic["ids"].with_name("ids.csv.lock").exists()


def test_nothing_beside_the_scan_names_the_case_the_day_or_a_path(clinic, tmp_path):
    """What is written into the folder of imported scans holds the pseudonym and whole days only: the case's name,
    the day and the path of the export stay in the two tables next to each other, outside that folder."""
    run(clinic)
    for p in clinic["dst"].rglob("*"):
        if p.is_file():
            data = p.read_bytes()
            for word in (CASE, CASE.replace(" ", ""), DAY, DAY.replace("-", ""), str(tmp_path), "patch.obj"):
                assert word.encode() not in data, (p.name, word)
    assert clinic["ids"].parent != clinic["dst"] and not list(clinic["dst"].glob("*.lock"))


def test_a_case_keeps_its_id_whoever_registered_it_first(clinic):
    """A case another module registered keeps its ID - found by the case's name without case, spaces or
    separators - and counts from the anchor that module set; an earlier scan gets negative days."""
    table(clinic["ids"], {"anon_id": "GLKFXILD", "jaw": "upper", "case": "synthetic_case-7", "source": "x",
                          "sha256": "a", "anonymized_at": "t"},
          {"anon_id": "GLKFXILD", "jaw": "anchor", "source": "x", "anonymized_at": "t", "anchor_date": "2020-03-14"})
    done = run(clinic)
    assert (done["anon_id"], done["new_id"], done["tag"], done["days_from_anchor"]) == ("GLKFXILD", False, "face", -10)
    assert [r["jaw"] for r in rows(clinic["ids"])] == ["upper", "anchor", "face"]       # no second anchor
    second = run(clinic, raw=patch(clinic["raw"].parent.parent, "second.obj", without={(1, 1)}), day="2020-03-24",
                 state="smile")
    assert (second["tag"], second["days_from_anchor"], second["folder"]) == ("face2", 10, "GLKFXILD_face2")
    assert scan.load(clinic["dst"] / "GLKFXILD_face2")[0]["study_id"] == "face2"
    assert [r["tag"] for r in rows(clinic["dst"] / deid.MANIFEST)] == ["face", "face2"]


def test_the_same_scan_said_again_is_not_imported_twice(clinic):
    """A second run with the same words answers that the scan is imported and writes nothing - for the same file,
    and for the same surface exported once more (another file, the same geometry)."""
    first = run(clinic)
    before = held(clinic)
    again = run(clinic)
    assert again == {"imported": 0, "already": 1, "anon_id": first["anon_id"], "new_id": False, "tag": "face",
                     "folder": first["folder"], "days_from_anchor": 0}
    once_more = clinic["raw"].with_name("once_more.obj")
    once_more.write_bytes(clinic["raw"].read_bytes() + b"# exported once more\n")
    assert hashlib.sha256(once_more.read_bytes()).digest() != hashlib.sha256(clinic["raw"].read_bytes()).digest()
    assert run(clinic, raw=once_more) == again
    assert held(clinic) == before


def test_a_scan_is_found_by_its_surface_when_the_private_table_is_gone(clinic):
    """The re-check's probe: the private table lost (or another one given) and the same file imported again got a
    second tag - one scan as two studies of the patient. The ID table still holds the scan's surface: no second
    tag, nothing written, no new private table."""
    first = run(clinic)
    clinic["ids"].with_name(deid.PRIVATE).unlink()
    before = held(clinic)
    again = run(clinic)
    assert (again["already"], again["tag"], again["folder"], again["days_from_anchor"]) == (
        1, "face", first["folder"], 0)
    assert held(clinic) == before and [r["jaw"] for r in rows(clinic["ids"])] == ["anchor", "face"]


@pytest.mark.parametrize("private_table", ["kept", "gone"])
@pytest.mark.parametrize("name", ["a name the table does not hold", "Synthetic Case 8"])
def test_a_scan_of_another_case_is_never_answered_as_this_cases(clinic, private_table, name):
    """One scan is one patient's. The same file - or the same surface, when the private table is gone - asked for
    under another case's name stops the run: a mistyped name, a wrong file, or the earlier import was the mistake.
    The tool does not guess which, registers nothing, and names the earlier import by its ID and tag alone."""
    first = run(clinic)
    other = run(clinic, case="Synthetic Case 8", raw=patch(clinic["raw"].parent.parent, "other.obj",
                                                           without={(1, 1)}))
    assert other["new_id"] is True and other["anon_id"] != first["anon_id"]
    if private_table == "gone":
        clinic["ids"].with_name(deid.PRIVATE).unlink()
    before = held(clinic)
    with pytest.raises(deid.DeidError) as e:
        run(clinic, case=name)
    assert e.value.code == "scan_of_another_case" and f"({first['folder']})" in str(e.value)
    for word in (CASE, name, str(clinic["ids"].parent.parent), "patch"):
        assert word not in str(e.value)
    assert held(clinic) == before


def test_a_case_the_table_holds_under_two_names_is_one_case(clinic):
    """Whose scan it is the ID table says, not the spelling: a case the table gives one ID under two names (a new
    card, another module's way of writing it) is one case, and its scan asked for under the other name is held."""
    first = run(clinic)
    table(clinic["ids"], *rows(clinic["ids"]),
          {"anon_id": first["anon_id"], "jaw": "upper", "case": "Synthetic Case Seven", "source": "x", "sha256": "a",
           "anonymized_at": "t"})
    before = held(clinic)
    again = run(clinic, case="Synthetic Case Seven")
    assert (again["already"], again["anon_id"], again["folder"]) == (1, first["anon_id"], first["folder"])
    assert held(clinic) == before


SAID = {"day": {"day": "2020-03-05"}, "no_day": {"day": None}, "state": {"state": "smile"},
        "source": {"source": "phone"},
        "calibration": {"calibration_declared_by": "clinician:c-1", "declared_unit": "mm"}}


@pytest.mark.parametrize("private_table", ["kept", "gone"])
@pytest.mark.parametrize("what,word", [("day", "day"), ("no_day", "day"), ("state", "state"), ("source", "source"),
                                       ("calibration", "calibration declaration")])
def test_a_second_run_with_other_words_changes_nothing_and_says_so(clinic, private_table, what, word):
    """A second run is no correction. A scan imported with one day, state, source or calibration declaration and
    asked for again with another keeps what it has - and the run says so instead of answering "already imported",
    which would read as if the new words had been taken."""
    first = run(clinic)
    if private_table == "gone":
        clinic["ids"].with_name(deid.PRIVATE).unlink()
    before = held(clinic)
    with pytest.raises(deid.DeidError) as e:
        run(clinic, **SAID[what])
    assert e.value.code == "imported_differently"
    assert f"({first['folder']}) with another {word}:" in str(e.value)
    assert held(clinic) == before
    assert run(clinic)["already"] == 1                       # the words of the first run: imported already


@pytest.mark.parametrize("private_table", ["kept", "gone"])
def test_a_scan_imported_without_a_day_is_not_given_one_by_a_second_run(clinic, private_table):
    """The other direction of the day, and several words at once: every one of them is named."""
    first = run(clinic, day=None)
    if private_table == "gone":
        clinic["ids"].with_name(deid.PRIVATE).unlink()
    before = held(clinic)
    with pytest.raises(deid.DeidError) as e:
        run(clinic, state="smile", source="phone")           # with the day of the fixture
    assert e.value.code == "imported_differently"
    assert f"({first['folder']}) with another day, state, source:" in str(e.value)
    assert held(clinic) == before and run(clinic, day=None)["already"] == 1


@pytest.mark.parametrize("how", ["another_folder", "folder_gone", "another_scan_in_it", "another_surface_under_its_ids",
                                 "its_surface_under_other_ids", "surface_not_the_documents"])
def test_a_scan_the_folder_given_does_not_hold_is_not_called_imported(clinic, how):
    """"Already imported" is said of a scan that is there. A folder given that does not hold it - another folder,
    the scan's folder deleted, another scan in it (its files copied, or written under this scan's ids), this
    surface under another case's ids, a surface that is not the document's - stops the run."""
    first = run(clinic)
    folder, dst = clinic["dst"] / first["folder"], clinic["dst"]
    other_raw = patch(clinic["raw"].parent.parent, "other.obj", without={(1, 1)})
    if how == "another_folder":
        dst = clinic["dst"].with_name("elsewhere")
    elif how == "folder_gone":
        shutil.rmtree(folder)
    elif how == "another_scan_in_it":
        other = run(clinic, raw=other_raw, day="2020-03-14")
        for name in (scan.DOCUMENT_FILE, scan.SURFACE_FILE):
            (folder / name).write_bytes((clinic["dst"] / other["folder"] / name).read_bytes())
    elif how == "another_surface_under_its_ids":
        scan.write(folder, *scan.import_scan(other_raw.read_bytes(), state="rest", source="face_scanner",
                                             case_id=first["anon_id"], study_id="face", days_from_anchor=0))
    elif how == "its_surface_under_other_ids":
        scan.write(folder, *scan.import_scan(clinic["raw"].read_bytes(), state="rest", source="face_scanner",
                                             case_id="SYNTHFC1", study_id="face", days_from_anchor=0))
    else:
        (folder / scan.SURFACE_FILE).write_bytes(b"ply\n")
    before = held(clinic)
    with pytest.raises(deid.DeidError) as e:
        deid.import_face(clinic["raw"], dst, clinic["ids"], case=CASE, state="rest", source="face_scanner", day=DAY)
    assert e.value.code == "scan_not_in_folder" and f"({first['folder']})" in str(e.value)
    assert held(clinic) == before and not clinic["dst"].with_name("elsewhere").exists()


@pytest.mark.parametrize("how", ["another_id_table", "face_row_gone", "face_row_without_its_id", "two_tags"])
def test_tables_that_do_not_hold_one_import_of_the_scan_stop_the_run(clinic, how):
    """The private table holds the file as imported and the ID table given does not know it (another table, or one
    restored from an older copy), or the scan is held under two tags: nothing is answered and nothing repaired -
    the tables are the clinic's to put right."""
    first = run(clinic)
    kept = rows(clinic["ids"])
    if how == "another_id_table":
        table(clinic["ids"])                                 # its header alone
    elif how == "face_row_gone":                             # the case is known by another module's row
        table(clinic["ids"], *[r for r in kept if r["jaw"] != "face"],
              {"anon_id": first["anon_id"], "jaw": "upper", "case": CASE, "source": "x", "sha256": "a",
               "anonymized_at": "t"})
    elif how == "face_row_without_its_id":                   # a row edited by hand: the table gives the case no ID
        table(clinic["ids"], *[{**r, "anon_id": ""} if r["jaw"] == "face" else r for r in kept])
    else:
        table(clinic["ids"], *kept, {**next(r for r in kept if r["jaw"] == "face"), "jaw": "face2"})
    before = held(clinic)
    with pytest.raises(deid.DeidError) as e:
        run(clinic)
    assert e.value.code == "tables_disagree"
    for word in (CASE, first["anon_id"], str(clinic["ids"].parent.parent), "patch"):
        assert word not in str(e.value)
    assert held(clinic) == before


def test_a_scan_held_already_is_answered_even_at_the_last_tag(clinic):
    first = run(clinic)
    table(clinic["ids"], *rows(clinic["ids"]),
          {"anon_id": first["anon_id"], "jaw": f"face{deid.MAX_SCANS}", "case": CASE, "source": "x", "sha256": "a",
           "anonymized_at": "t"})
    before = held(clinic)
    assert run(clinic)["already"] == 1
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=patch(clinic["raw"].parent.parent, "new.obj", without={(1, 1)}))
    assert e.value.code == "too_many_scans" and held(clinic) == before


def test_a_message_names_an_import_only_in_the_packages_own_form(clinic):
    """A table edited by hand may hold anything in its columns, and a message quotes none of it: an import is named
    only when its ID and its tag are identifiers of the package's own form."""
    run(clinic)
    private = clinic["ids"].with_name(deid.PRIVATE)
    edited = rows(private)
    edited[0]["anon_id"], edited[0]["tag"] = "words typed by hand", "../elsewhere"
    with open(private, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=deid.PRIVATE_FIELDS)
        w.writeheader()
        w.writerows(edited)
    with pytest.raises(deid.DeidError) as e:
        run(clinic)
    assert e.value.code == "scan_of_another_case" and "(see the tables)" in str(e.value)
    assert "typed by hand" not in str(e.value) and "elsewhere" not in str(e.value)
    assert deid._label("GLKFXILD", "face2") == "GLKFXILD_face2" and deid._label("GLKFXILD", "upper") == "see the tables"
    assert deid._label("12345678", "face") == "see the tables"          # eight digits read as a card number


def test_a_scan_without_a_day_has_no_days_and_sets_no_anchor(clinic):
    done = run(clinic, day=None)
    assert done["days_from_anchor"] is None
    assert scan.load(clinic["dst"] / done["folder"])[0]["days_from_anchor"] is None
    assert [r["jaw"] for r in rows(clinic["ids"])] == ["face"]
    assert rows(clinic["dst"] / deid.MANIFEST)[0]["days_from_anchor"] == ""
    # a later dated scan of the patient sets the anchor: the earliest day this tool knows
    later = run(clinic, raw=patch(clinic["raw"].parent.parent, "later.obj", without={(2, 2)}))
    assert later["days_from_anchor"] == 0 and later["tag"] == "face2"
    assert deid.read_anchors(rows(clinic["ids"])) == {done["anon_id"]: dt.date(2020, 3, 4)}


def test_the_anchor_is_the_earliest_day_this_tool_knows_of_the_patient(clinic):
    """Two undated-table scans, the second taken earlier than the first: the first set the anchor, and it never
    moves - the earlier scan gets negative days."""
    first = run(clinic)
    earlier = run(clinic, raw=patch(clinic["raw"].parent.parent, "earlier.obj", without={(3, 3)}), day="2020-02-03")
    assert first["days_from_anchor"] == 0 and earlier["days_from_anchor"] == -30
    assert deid.read_anchors(rows(clinic["ids"])) == {first["anon_id"]: dt.date(2020, 3, 4)}


def test_a_patient_whose_anchor_is_gone_gets_the_earliest_day_the_tool_knows(clinic):
    """The contract's rule for a patient who has no anchor (docs/architecture.md): the earliest study day this tool
    knows of the patient - its private table's too, not only the scan in hand. A table that lost its anchor row
    (restored from an older copy, edited by hand) is such a patient: the next scan sets the anchor at the earlier
    scan's day again, so the days already written beside that scan stay right."""
    first = run(clinic)                                      # its day is the anchor: 0 days
    table(clinic["ids"], *[r for r in rows(clinic["ids"]) if r["jaw"] != "anchor"])     # the anchor row is gone
    assert deid.read_anchors(rows(clinic["ids"])) == {}
    later = run(clinic, raw=patch(clinic["raw"].parent.parent, "later.obj", without={(3, 3)}), day="2020-04-03")
    assert later["anon_id"] == first["anon_id"] and later["new_id"] is False
    assert deid.read_anchors(rows(clinic["ids"])) == {first["anon_id"]: dt.date(2020, 3, 4)}
    assert later["days_from_anchor"] == 30
    assert scan.load(clinic["dst"] / first["folder"])[0]["days_from_anchor"] == 0      # still right


@pytest.mark.parametrize("options,code", [
    ({"day": "04.03.2020"}, "date"), ({"day": "20200304"}, "date"), ({"day": "2020-02-30"}, "date"),
    ({"day": "2999-01-01"}, "date_in_future"), ({"case": ""}, "case"), ({"case": " - "}, "case"),
    ({"state": "unknown"}, "state"), ({"source": "scanner"}, "source"),
    ({"calibration_declared_by": "patient:p-1", "declared_unit": "mm"}, "declared_by_role"),
    ({"calibration_declared_by": "clinician:c-1"}, "declaration_incomplete"),
])
def test_a_refused_import_writes_nothing(clinic, options, code):
    """Nothing: no table, no lock, no scan - and no folder made for a first table either (the re-check of phase 4:
    the lock's folder was left behind)."""
    with pytest.raises(deid.DeidError) as e:
        run(clinic, **options)
    assert e.value.code == code
    assert not clinic["ids"].parent.exists() and not clinic["dst"].exists()
    # ... and beside tables that are there, nothing new and nothing changed
    run(clinic, raw=patch(clinic["raw"].parent.parent, "other.obj", without={(1, 1)}), case="Synthetic Case 8")
    before = held(clinic)
    with pytest.raises(deid.DeidError):
        run(clinic, **options)
    assert held(clinic) == before


def test_a_file_that_is_no_surface_registers_nothing(clinic):
    """The scan is read whole before the table is touched: no ID, no anchor, no tag for a file the package refuses;
    the refusal is the reader's code alone (its detail could quote the file)."""
    bad = clinic["raw"].with_name("bad.obj")
    bad.write_bytes(b"v 0 0 0\nv 1 0 0\nv inf 1 0\nf 1 2 3\n")
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=bad)
    assert e.value.code == "not_finite" and str(e.value) == "not_finite"
    assert not clinic["ids"].parent.exists() and not clinic["dst"].exists()
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=clinic["raw"].with_name("missing.obj"))
    assert e.value.code == "file_not_read" and "missing" not in str(e.value)
    # a refusal the reader gives with a detail of its own: the code alone travels on
    bad.write_bytes(b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\n")
    with pytest.raises(scan.ImportRefused) as raw_refusal:
        scan.import_scan(bad.read_bytes(), state="rest", source="phone", case_id="SYNTHFC1", study_id="face")
    assert raw_refusal.value.detail and str(raw_refusal.value) != raw_refusal.value.code
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=bad)
    assert e.value.code == raw_refusal.value.code and str(e.value) == e.value.code
    # numbers that are finite and still too large to be squared: no surface either (and no warning of a library)
    bad.write_bytes(b"v 0 0 0\nv 1e200 0 0\nv 0 1e200 0\nf 1 2 3\n")
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=bad)
    assert e.value.code == "not_finite"
    assert not clinic["ids"].parent.exists() and not clinic["dst"].exists()


def test_a_case_is_found_by_its_name_however_it_is_typed(clinic):
    """One case, one ID: the name is compared without case, spaces, separators - and without the difference between
    a letter written whole and the same letter written as a base with its mark (NFC / NFD: a file system or a
    keyboard may give either). A name spelled apart on any of these would give the patient a second ID."""
    name = "Синтетичний Кейс-Й 7"                            # «Й» is one letter in NFC, two code points in NFD
    apart = unicodedata.normalize("NFD", "синтетичний_кейс й.7")
    assert apart != unicodedata.normalize("NFC", apart) and deid.norm_key(name) == deid.norm_key(apart)
    first = run(clinic, case=name)
    second = run(clinic, case=apart, raw=patch(clinic["raw"].parent.parent, "second.obj", without={(2, 2)}))
    assert (second["anon_id"], second["new_id"], second["tag"]) == (first["anon_id"], False, "face2")
    assert len({r["anon_id"] for r in rows(clinic["ids"])}) == 1
    other = run(clinic, case="Синтетичний Кейс-Й 8", raw=patch(clinic["raw"].parent.parent, "third.obj",
                                                                 without={(4, 4)}))
    assert other["new_id"] is True and other["anon_id"] != first["anon_id"]


def test_an_anchor_another_tool_set_meanwhile_is_held_to_the_span_too(clinic, monkeypatch):
    """The anchor a run adopts - set by another tool after this run read the table - is checked like the one it
    read: a day more than a century from it is a mistyped day, and nothing of the scan is written."""
    table(clinic["ids"], {"anon_id": "GLKFXILD", "jaw": "upper", "case": CASE, "source": "x", "sha256": "a",
                          "anonymized_at": "t"})
    before = clinic["ids"].read_bytes()
    monkeypatch.setattr(deid, "held_anchor", lambda path, anon: dt.date(1020, 3, 14))
    with pytest.raises(deid.DeidError) as e:
        run(clinic)
    assert e.value.code == "date_far_from_anchor"
    assert clinic["ids"].read_bytes() == before and not clinic["dst"].exists()
    assert not clinic["ids"].with_name(deid.PRIVATE).exists()
    # an anchor adopted within the span is counted from, and no second one is written
    monkeypatch.setattr(deid, "held_anchor", lambda path, anon: dt.date(2020, 2, 23))
    done = run(clinic)
    assert done["days_from_anchor"] == 10 and [r["jaw"] for r in rows(clinic["ids"])] == ["upper", "face"]


def test_an_anchor_this_run_would_set_is_held_to_the_span_too(clinic):
    """A patient whose anchor row is gone gets the earliest day the tool knows - and if that day lies a century from
    the scan in hand, one of the two is mistyped: nothing is set and nothing written (before, the anchor was written
    and the scan then failed on its own days)."""
    first = run(clinic, day="1020-03-04")
    table(clinic["ids"], *[r for r in rows(clinic["ids"]) if r["jaw"] != "anchor"])
    before = held(clinic)
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=patch(clinic["raw"].parent.parent, "later.obj", without={(3, 3)}))
    assert e.value.code == "date_far_from_anchor" and held(clinic) == before
    assert first["days_from_anchor"] == 0


@pytest.mark.parametrize("which", ["ids", "private"])
def test_a_row_is_appended_on_a_line_of_its_own(clinic, which):
    """The re-check's probe: a table whose last line was left without its end (saved by an editor). The import
    answered that all was well, its row joined that line - both rows spoilt, the next run refused. A new row starts
    a line of its own."""
    first = run(clinic)
    path = clinic["ids"] if which == "ids" else clinic["ids"].with_name(deid.PRIVATE)
    whole = path.read_bytes()
    path.write_bytes(whole.rstrip(b"\r\n"))
    assert path.read_bytes() != whole
    held_rows = rows(path)
    second = run(clinic, raw=patch(clinic["raw"].parent.parent, "second.obj", without={(2, 2)}), day="2020-03-14")
    assert (second["tag"], second["days_from_anchor"], second["anon_id"]) == ("face2", 10, first["anon_id"])
    now = rows(path)
    assert now[:len(held_rows)] == held_rows and len(now) == len(held_rows) + 1
    assert all(None not in r and len(r) == len(now[0]) for r in now)
    third = run(clinic, raw=patch(clinic["raw"].parent.parent, "third.obj", without={(4, 4)}), day="2020-03-24")
    assert (third["tag"], third["days_from_anchor"]) == ("face3", 20)
    assert [r["jaw"] for r in rows(clinic["ids"])] == ["anchor", "face", "face2", "face3"]


@pytest.mark.parametrize("which", ["ids", "private"])
@pytest.mark.parametrize("how,code", [("cp1251", "table_encoding"), ("cp1251_far_down", "table_encoding"),
                                      ("utf16", "table_encoding"), ("nul", "table_encoding")])
def test_a_table_that_is_not_utf8_text_stops_the_import_in_its_own_words(clinic, which, how, code):
    """A spreadsheet that saves the table in another encoding leaves the header readable and the names not: the
    refusal says so (it used to be "arguments") and nothing is written. A character no text holds is the same
    case - a name read with it would be another name, and the case would get a second ID."""
    run(clinic)
    path = clinic["ids"] if which == "ids" else clinic["ids"].with_name(deid.PRIVATE)
    text = path.read_text(encoding="utf-8")
    head, rest = text.split("\n", 1)
    other = "A{i:07d},upper,Other case {i},x,{i},t,\r\n" if which == "ids" else \
        "A{i:07d},face,A{i:07d}_face,imported,Other case {i},x,{i:064d},,t\r\n"
    far = head + "\n" + "".join(other.format(i=i) for i in range(3000)) + rest      # the name far beyond a first read
    spoilt = {"cp1251": text.replace(CASE, "Синтетичний кейс 7").encode("cp1251"),
              "cp1251_far_down": far.replace(CASE, "Синтетичний кейс 7").encode("cp1251"),
              "utf16": text.encode("utf-16"), "nul": text.replace(CASE, "Synthetic\0Case 7").encode("utf-8")}[how]
    assert how != "cp1251_far_down" or len(spoilt) > 100_000
    path.write_bytes(spoilt)
    before = held(clinic)
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=patch(clinic["raw"].parent.parent, "second.obj", without={(2, 2)}), day="2020-03-14")
    assert e.value.code == code and held(clinic) == before
    assert CASE not in str(e.value) and str(clinic["ids"].parent) not in str(e.value)


def test_a_folder_given_that_is_a_file_stops_the_import_before_anything(clinic):
    """The re-check's probe: `--out` naming a file. The run failed inside, after it had set the patient's anchor;
    the next run gave the case another ID. Refused before the table is touched."""
    clinic["dst"].write_bytes(b"not a folder")
    with pytest.raises(deid.DeidError) as e:
        run(clinic)
    assert e.value.code == "out_not_a_folder"
    assert not clinic["ids"].parent.exists() and clinic["dst"].read_bytes() == b"not a folder"


@pytest.mark.parametrize("patient", ["new", "known_without_anchor", "known_with_anchor"])
def test_a_scan_that_cannot_be_written_registers_nothing(clinic, patient, monkeypatch):
    """The scan is written before the table: a folder that cannot be written (a full disk, no right to write) leaves
    no ID, no anchor, no row - and no half-written folder."""
    if patient != "new":
        table(clinic["ids"], {"anon_id": "GLKFXILD", "jaw": "upper", "case": CASE, "source": "x", "sha256": "a",
                              "anonymized_at": "t"},
              *([{"anon_id": "GLKFXILD", "jaw": "anchor", "source": "x", "anonymized_at": "t",
                  "anchor_date": "2020-02-23"}] if patient == "known_with_anchor" else []))
    before = held(clinic)
    real = scan.write

    def half(folder, doc, ply):
        folder.mkdir(parents=True)
        (folder / scan.SURFACE_FILE).write_bytes(ply[:10])
        raise OSError("no space left on a device at a path of the machine")

    monkeypatch.setattr(scan, "write", half)
    with pytest.raises(deid.DeidError) as e:
        run(clinic)
    assert e.value.code == "not_written" and "path" not in str(e.value)
    assert held(clinic) == before and not clinic["dst"].exists()
    assert clinic["ids"].parent.exists() == (patient != "new")
    monkeypatch.setattr(scan, "write", real)
    done = run(clinic)                                       # the same run, the folder writable: all as a first run
    assert done["imported"] == 1 and done["tag"] == "face"
    assert done["days_from_anchor"] == (10 if patient == "known_with_anchor" else 0)


def test_a_scan_whose_anchor_was_raced_for_is_not_left_behind(clinic, monkeypatch):
    """Another tool writes the patient's anchor at the same moment (it does not hold the lock): the run stops, and
    the scan it had written is taken away - a folder nobody registered would look like an imported scan."""
    real = deid._append_csv

    def raced(path, fields, records, key):
        real(path, fields, records, key)
        if records and records[0].get("jaw") == deid.ANCHOR_TAG:
            with open(path, "a", newline="", encoding="utf-8") as fh:
                csv.DictWriter(fh, fieldnames=deid.MAPPING_FIELDS).writerow(
                    {**dict.fromkeys(deid.MAPPING_FIELDS, ""), **records[0], "anchor_date": "2020-01-01"})

    monkeypatch.setattr(deid, "_append_csv", raced)
    with pytest.raises(deid.DeidError) as e:
        run(clinic)
    assert e.value.code == "anchor_race"
    assert not clinic["dst"].exists() and [r["jaw"] for r in rows(clinic["ids"])] == ["anchor", "anchor"]
    assert not clinic["ids"].with_name(deid.PRIVATE).exists()


def test_a_folder_the_tables_do_not_hold_is_never_written_over(clinic):
    """Tables put back from an older copy number the next scan as one the folder already holds: the import does not
    write over a folder it finds - it stops, and the folder is as it was."""
    run(clinic)
    older = {p: p.read_bytes() for p in (clinic["ids"], clinic["ids"].with_name(deid.PRIVATE))}
    second = run(clinic, raw=patch(clinic["raw"].parent.parent, "second.obj", without={(2, 2)}), day="2020-03-14")
    for p, data in older.items():
        p.write_bytes(data)
    before = held(clinic)
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=patch(clinic["raw"].parent.parent, "third.obj", without={(4, 4)}), day="2020-03-24")
    assert e.value.code == "folder_exists" and f"({second['folder']})" in str(e.value)
    assert held(clinic) == before


def test_a_day_a_century_from_the_anchor_is_a_mistyped_day(clinic):
    table(clinic["ids"], {"anon_id": "GLKFXILD", "jaw": "upper", "case": CASE, "source": "x", "sha256": "a",
                          "anonymized_at": "t"},
          {"anon_id": "GLKFXILD", "jaw": "anchor", "source": "x", "anonymized_at": "t", "anchor_date": "2020-03-14"})
    before = clinic["ids"].read_bytes()
    with pytest.raises(deid.DeidError) as e:
        run(clinic, day="1020-03-04")
    assert e.value.code == "date_far_from_anchor"
    assert clinic["ids"].read_bytes() == before and not clinic["dst"].exists()


def test_the_tables_lie_outside_the_folder_of_imported_scans(clinic, tmp_path):
    for ids, private in ((clinic["dst"] / "ids.csv", None), (clinic["ids"], clinic["dst"] / "faces_private.csv")):
        with pytest.raises(deid.DeidError) as e:
            deid.import_face(clinic["raw"], clinic["dst"], ids, case=CASE, state="rest", source="other", day=DAY,
                             private_csv=private)
        assert e.value.code == "private_inside_dst"
    inside = clinic["dst"] / "raw.obj"
    inside.parent.mkdir()
    inside.write_bytes(clinic["raw"].read_bytes())
    with pytest.raises(deid.DeidError) as e:
        deid.import_face(inside, clinic["dst"], clinic["ids"], case=CASE, state="rest", source="other", day=DAY)
    assert e.value.code == "file_inside_dst" and not clinic["ids"].exists()


@pytest.mark.parametrize("which", ["ids", "private"])
@pytest.mark.parametrize("how", ["semicolons", "not_a_table", "blank_first_line"])
def test_a_table_whose_first_line_is_not_its_header_stops_the_import(clinic, which, how):
    """A spreadsheet that saves the table with «;» (or a file that is no table of ours) leaves no column to read:
    the case's name would not be found and the patient would get a second ID. Refused before anything is written -
    the table as it was, no folder, no lock left behind."""
    first = run(clinic)
    path = clinic["ids"] if which == "ids" else clinic["ids"].with_name(deid.PRIVATE)
    text = path.read_text(encoding="utf-8")
    broken = {"semicolons": text.replace(",", ";"), "not_a_table": "notes\nsomething else\n",
              "blank_first_line": "\n" + text}[how]
    path.write_text(broken, encoding="utf-8")
    before = {p: p.read_bytes() for p in clinic["ids"].parent.iterdir()}
    folders = sorted(p.name for p in clinic["dst"].iterdir())
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=patch(clinic["raw"].parent.parent, "second.obj", without={(3, 3)}), day="2020-03-14")
    assert e.value.code == "table_header" and CASE not in str(e.value) and str(clinic["ids"].parent) not in str(e.value)
    assert {p: p.read_bytes() for p in clinic["ids"].parent.iterdir()} == before
    assert sorted(p.name for p in clinic["dst"].iterdir()) == folders
    # the table put right again: the case keeps its ID
    path.write_text(text, encoding="utf-8")
    again = run(clinic, raw=patch(clinic["raw"].parent.parent, "second.obj", without={(3, 3)}), day="2020-03-14")
    assert (again["anon_id"], again["new_id"], again["tag"], again["days_from_anchor"]) == (
        first["anon_id"], False, "face2", 10)


def test_a_table_of_an_earlier_version_and_an_empty_file_are_tables(clinic):
    """Not every unusual table is a broken one: an ID table without the `anchor_date` column (written before the
    anchor rule) gets the column once, and an empty file is a table not started yet."""
    clinic["ids"].parent.mkdir(parents=True)
    clinic["ids"].write_text("anon_id,jaw,case,source,sha256,anonymized_at\nABCD1234,upper,Synthetic Case 7,x,,\n",
                             encoding="utf-8")
    clinic["ids"].with_name(deid.PRIVATE).write_bytes(b"")
    done = run(clinic)
    assert (done["anon_id"], done["new_id"], done["days_from_anchor"]) == ("ABCD1234", False, 0)
    assert deid.table_header(clinic["ids"]) == ["anon_id", "jaw", "case", "source", "sha256", "anonymized_at",
                                                "anchor_date"]


def test_a_case_name_with_two_ids_stops_the_import(clinic):
    table(clinic["ids"], {"anon_id": "GLKFXILD", "jaw": "upper", "case": CASE, "source": "x", "sha256": "a",
                          "anonymized_at": "t"},
          {"anon_id": "QWERTY12", "jaw": "cbct", "case": CASE.upper(), "source": "x", "sha256": "b",
           "anonymized_at": "t"})
    with pytest.raises(deid.DeidError) as e:
        run(clinic)
    assert e.value.code == "case_with_several_ids" and CASE not in str(e.value) and not clinic["dst"].exists()


def test_a_declared_calibration_travels_through_the_registered_import(clinic):
    done = run(clinic, calibration_declared_by="clinician:c-1", declared_unit="mm")
    doc, _ = scan.load(clinic["dst"] / done["folder"])
    assert doc["scale"] == {"status": "declared_calibration", "declared_by": {"role": "clinician", "id": "c-1"},
                            "unit": "mm", "factor_to_mm": 1.0}


def test_the_tag_is_always_an_id_the_import_takes(clinic):
    """A tag is the scan's study id: the largest the import issues still passes its own rule of ids."""
    assert not scan.identifier_like(deid._tag(deid.MAX_SCANS)) and scan.identifier_like(deid._tag(deid.MAX_SCANS + 1))
    table(clinic["ids"], {"anon_id": "GLKFXILD", "jaw": f"face{deid.MAX_SCANS}", "case": CASE, "source": "x",
                          "sha256": "a", "anonymized_at": "t"})
    with pytest.raises(deid.DeidError) as e:
        run(clinic)
    assert e.value.code == "too_many_scans"


def test_what_the_module_says_is_json_without_dates(clinic):
    done = run(clinic)
    text = json.dumps(done)
    assert DAY not in text and CASE not in text
