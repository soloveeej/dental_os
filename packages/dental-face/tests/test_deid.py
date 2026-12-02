"""The clinic's path of the import: the scan registered in the shared ID table (the platform's brief 4.4; the review
of phase 4, R4-06). The table and the "export" are made here - synthetic names, synthetic days; the repository test
`tests/test_anchor_contract.py` holds this copy of the anchor rules to the other modules'."""
import csv
import datetime as dt
import hashlib
import json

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


def test_the_same_file_is_not_imported_twice(clinic):
    first = run(clinic)
    before = {p: p.read_bytes() for p in list(clinic["dst"].rglob("*")) + [clinic["ids"]] if p.is_file()}
    again = run(clinic, case="another name", day="2020-05-05")
    assert again == {"imported": 0, "already": 1, "anon_id": first["anon_id"], "new_id": False, "tag": "face",
                     "folder": first["folder"], "days_from_anchor": 0}
    assert before == {p: p.read_bytes() for p in before}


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


@pytest.mark.parametrize("options,code", [
    ({"day": "04.03.2020"}, "date"), ({"day": "20200304"}, "date"), ({"day": "2020-02-30"}, "date"),
    ({"day": "2999-01-01"}, "date_in_future"), ({"case": ""}, "case"), ({"case": " - "}, "case"),
    ({"state": "unknown"}, "state"), ({"source": "scanner"}, "source"),
    ({"calibration_declared_by": "patient:p-1", "declared_unit": "mm"}, "declared_by_role"),
    ({"calibration_declared_by": "clinician:c-1"}, "declaration_incomplete"),
])
def test_a_refused_import_writes_nothing(clinic, options, code):
    with pytest.raises(deid.DeidError) as e:
        run(clinic, **options)
    assert e.value.code == code
    assert not clinic["ids"].exists() and not clinic["dst"].exists()
    assert not clinic["ids"].with_name("ids.csv.lock").exists()
    assert not clinic["ids"].with_name(deid.PRIVATE).exists()


def test_a_file_that_is_no_surface_registers_nothing(clinic):
    """The scan is read whole before the table is touched: no ID, no anchor, no tag for a file the package refuses;
    the refusal is the reader's code alone (its detail could quote the file)."""
    bad = clinic["raw"].with_name("bad.obj")
    bad.write_bytes(b"v 0 0 0\nv 1 0 0\nv inf 1 0\nf 1 2 3\n")
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=bad)
    assert e.value.code == "not_finite" and str(e.value) == "not_finite"
    assert not clinic["ids"].exists() and not clinic["dst"].exists()
    with pytest.raises(deid.DeidError) as e:
        run(clinic, raw=clinic["raw"].with_name("missing.obj"))
    assert e.value.code == "file_not_read" and "missing" not in str(e.value)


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
