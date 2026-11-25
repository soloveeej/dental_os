"""R-ANON-07 (the user's decision of 08.11.2026): one anchor date per patient in the shared ID table, set once and
never moved; days from it (negative before it); ct_volume.v3; ``dentalct migrate`` for the files of earlier
versions; an unreadable header age recorded as such (it blocks the numbering, test_dentition).  All dates and
names are synthetic."""

import csv
import datetime as dt
import json

import pytest

from dentalct import volmeta
from dentalct.anchor import AnchorError, MAPPING_FIELDS, read_anchors, study_day
from dentalct.anonymize import AnonymizeError, anonymize_cbct
from dentalct.synthetic import PhantomConfig, make_phantom, write_dicom_series


@pytest.fixture(scope="module")
def small_raw():
    return make_phantom(PhantomConfig(spacing=1.0)).raw()


def _rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def _anchor(anon, date, by="alignerseg"):
    return {"anon_id": anon, "jaw": "anchor", "case": "", "source": by, "sha256": "", "anonymized_at": "t",
            "anchor_date": date}


def _file(anon, jaw, case, sha):
    return {"anon_id": anon, "jaw": jaw, "case": case, "source": "x", "sha256": sha, "anonymized_at": "t",
            "anchor_date": ""}


def test_the_anchor_rules_of_the_table():
    assert read_anchors([]) == {}
    rows = [_file("GLKFXILD", "upper", "0001", "a"), _anchor("GLKFXILD", "2026-01-05")]
    assert read_anchors(rows) == {"GLKFXILD": dt.date(2026, 1, 5)}
    assert read_anchors(rows + [_anchor("GLKFXILD", "2026-01-05", "dentalct")]) == {"GLKFXILD": dt.date(2026, 1, 5)}
    broken = [rows + [_anchor("GLKFXILD", "2025-01-05")],                       # two different anchors
              [_anchor("GLKFXILD", "05.01.2026")], [_anchor("", "2026-01-05")],  # unreadable date, no patient
              [{**_file("GLKFXILD", "upper", "0001", "a"), "anchor_date": "2026-01-05"}]]   # a date on a file row
    for b in broken:
        with pytest.raises(AnchorError):
            read_anchors(b)
    assert study_day("20260310") == dt.date(2026, 3, 10) == study_day("2026-03-10")
    assert study_day("") is None and study_day("2026031") is None and study_day("20261310") is None


def test_an_anchor_set_by_another_module_is_used_and_never_moved(tmp_path, small_raw):
    """A scan set the patient's anchor (aligner-seg wrote the row): the CBCT counts from it - an older CBCT gets
    negative days - and no second anchor row appears."""
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_file("GLKFXILD", "upper", "0001", "a"),
                                                _anchor("GLKFXILD", "2026-01-05")])
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "0001" / "a", patient_id="0001", study_date="20260310")
    write_dicom_series(small_raw, exp / "0001" / "b", patient_id="0001", study_date="20251231")
    share = tmp_path / "share"
    rows = [r for r in anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None) if r.get("file")]
    assert sorted(r["days_from_anchor"] for r in rows) == ["-5", "64"]
    assert [r for r in _rows(clinic / "ids.csv") if r["jaw"] == "anchor"] == [_anchor("GLKFXILD", "2026-01-05")]


def test_a_broken_anchor_table_stops_before_anything_is_written(tmp_path, small_raw):
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_anchor("GLKFXILD", "2026-01-05"), _anchor("GLKFXILD", "2026-02-05")])
    write_dicom_series(small_raw, tmp_path / "export" / "0001", patient_id="0001", study_date="20260310")
    with pytest.raises(AnonymizeError, match="two different anchor dates"):
        anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    assert not (tmp_path / "share").exists() and not (clinic / "cbct_private.csv").exists()


def test_a_study_without_a_date_sets_no_anchor(tmp_path, small_raw):
    write_dicom_series(small_raw, tmp_path / "export" / "0001", patient_id="0001", study_date="")
    clinic = tmp_path / "clinic"
    rows = [r for r in anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv",
                                      log=lambda *a: None) if r.get("file")]
    assert rows[0]["days_from_anchor"] == "" and not [r for r in _rows(clinic / "ids.csv") if r["jaw"] == "anchor"]
    assert json.loads((tmp_path / "share" / rows[0]["file"].replace(".nii.gz", ".json")).read_text())[
        "days_from_anchor"] is None


def test_an_unreadable_header_age_is_recorded_as_such(tmp_path, small_raw):
    """Decisions of 08.11.2026: a PatientAge that does not read is 'unreadable' in the sidecar (it blocks the
    numbering), and so is a number without a unit (34 may be months); 'unknown' only without any age data."""
    exp = tmp_path / "export"
    for case, age in (("A1", "abc"), ("B2", None), ("C3", "34"), ("D4", "034Y")):
        write_dicom_series(small_raw, exp / case, patient_id=case, birth_date=None, patient_age=age,
                           study_date="20260310")
    clinic = tmp_path / "clinic"
    share = tmp_path / "share"
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    case_of = {r["file"]: r["case"] for r in _rows(clinic / "cbct_private.csv")}
    status = {case_of[f.name.replace(".json", ".nii.gz")]: json.loads(f.read_text())["patient"]["age_status"]
              for f in share.glob("*.json")}
    assert status == {"A1": "unreadable", "B2": "unknown", "C3": "unreadable", "D4": "known"}
    warnings = {case_of[r["file"]]: r["warnings"] for r in _rows(share / "manifest_cbct.csv")}
    assert volmeta.AGE_UNREADABLE in warnings["A1"] and volmeta.AGE_UNREADABLE not in warnings["B2"]


def _as_v1(share, days_by_file, before_dev5=False, ages=None):
    """Turn the folder back into what an earlier version wrote: ct_volume.v1 sidecars counting from the first CBCT,
    the manifest's column days_from_first_cbct; ``before_dev5``: as 0.2.0.dev1-dev4 wrote them - no warning that a
    header age did not read, and the ages of the forms they did not read (``ages``: file -> None) left out."""
    ages = ages or {}
    for p in share.glob("*.json"):
        f = p.name.replace(".json", ".nii.gz")
        doc = json.loads(p.read_text(encoding="utf-8"))
        doc.pop("days_from_anchor")
        doc["patient"].pop("age_status")
        if f in ages:
            doc["patient"].update(age=ages[f], age_source=None)
        doc["schema_version"] = "ct_volume.v1"
        doc["days_from_first_cbct"] = days_by_file[f]
        doc["deidentification"]["profile"] = doc["deidentification"]["profile"].replace(
            "days from the patient's anchor date in the clinic's ID table", "days since the first CBCT")
        p.write_text(json.dumps(doc), encoding="utf-8")
    rows = _rows(share / "manifest_cbct.csv")
    fields = [("days_from_first_cbct" if k == "days_from_anchor" else k) for k in rows[0]]
    for r in rows:
        r.pop("days_from_anchor")
        r["days_from_first_cbct"] = str(days_by_file[r["file"]])
        if r["file"] in ages:
            r["age"] = ages[r["file"]] or ""
        if before_dev5:
            r["warnings"] = "; ".join(w for w in r["warnings"].split("; ")
                                      if w not in (volmeta.AGE_UNREADABLE, volmeta.AGE_NO_UNIT, volmeta.MINOR_IN_YEARS))
    _write(share / "manifest_cbct.csv", fields, rows)


def _v1_table(clinic):
    """The ID table of 0.2.0.dev5: six columns, no anchor rows."""
    rows = [r for r in _rows(clinic / "ids.csv") if r["jaw"] != "anchor"]
    _write(clinic / "ids.csv", MAPPING_FIELDS[:6], [{k: r[k] for k in MAPPING_FIELDS[:6]} for r in rows])


def _old_folder(tmp_path, small_raw, before_dev5=False):
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "A1" / "late", patient_id="A1", study_date="20260310", birth_date=None,
                       patient_age="abc")
    write_dicom_series(small_raw, exp / "A1" / "early", patient_id="A1", study_date="20250310", birth_date=None,
                       patient_age="abc")
    write_dicom_series(small_raw, exp / "B2", patient_id="B2", study_date="20260101", birth_date="19800101")
    write_dicom_series(small_raw, exp / "C3", patient_id="C3", study_date="20260201", birth_date=None,
                       patient_age="15 years")
    clinic, share = tmp_path / "clinic", tmp_path / "share"
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    private = {r["file"]: r for r in _rows(clinic / "cbct_private.csv")}
    a1 = sorted((f for f, r in private.items() if r["case"] == "A1"), key=lambda f: private[f]["study_date"])
    b2 = next(f for f, r in private.items() if r["case"] == "B2")
    c3 = next(f for f, r in private.items() if r["case"] == "C3")
    # numbers the migration must not keep; before 0.2.0.dev5 "15 years" did not read as an age at all
    _as_v1(share, {a1[0]: 7, a1[1]: 8, b2: 9, c3: 9}, before_dev5=before_dev5,
           ages={c3: None} if before_dev5 else None)
    _v1_table(clinic)
    return exp, clinic, share, a1, b2, c3


def _doc(folder, f):
    return json.loads((folder / f.replace(".nii.gz", ".json")).read_text(encoding="utf-8"))


def test_earlier_formats_are_refused_until_migrated(tmp_path, small_raw):
    """The two counts never mix unnoticed: a v1 sidecar stops every reader and the anonymiser's next run into its
    folder; `dentalct migrate` rewrites sidecars, copies (in sub-folders too) and manifests from the private table
    and the anchors (the earliest CBCT date of a patient without one), and reads the patient block again from the
    export - so an unreadable header age of a version before 0.2.0.dev5 (which did not note it) is found, and a
    minor's '15 years' that it did not read becomes the age (review S1)."""
    from dentalct import cli

    exp, clinic, share, a1, b2, c3 = _old_folder(tmp_path, small_raw, before_dev5=True)
    cases = tmp_path / "cases"                         # predict's outputs: cases/<ID>/<ID>.json next to its image
    (cases / "B2x").mkdir(parents=True)
    (cases / "B2x" / b2.replace(".nii.gz", ".json")).write_text((share / b2.replace(".nii.gz", ".json")).read_text())

    # refused everywhere until migrated
    with pytest.raises(volmeta.SidecarError, match="migrate"):
        volmeta.read_sidecar(share / b2)
    with pytest.raises(AnonymizeError, match="migrate"):
        anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    with pytest.raises(SystemExit, match="ct_volume.v1"):
        cli.main(["analyze", "--image", str(share / b2), "--labels", str(share / b2), "--out", str(tmp_path / "x")])

    # a dry run says what it would do and writes nothing
    before = {p: p.read_bytes() for p in [*share.iterdir(), clinic / "ids.csv"]}
    assert cli.main(["migrate", str(share), str(cases), "--mapping", str(clinic / "ids.csv"), "--dry-run"]) == 0
    assert {p: p.read_bytes() for p in before} == before

    assert cli.main(["migrate", str(share), str(cases), "--mapping", str(clinic / "ids.csv")]) == 0
    table = _rows(clinic / "ids.csv")
    anchors = {r["anon_id"]: r["anchor_date"] for r in table if r["jaw"] == "anchor"}
    assert sorted(anchors.values()) == ["2025-03-10", "2026-01-01", "2026-02-01"] and list(table[0]) == MAPPING_FIELDS
    docs = {f: _doc(share, f) for f in (*a1, b2, c3)}
    assert {f: d["days_from_anchor"] for f, d in docs.items()} == {a1[0]: 0, a1[1]: 365, b2: 0, c3: 0}
    assert {f: d["patient"]["age_status"] for f, d in docs.items()} == {
        a1[0]: "unreadable", a1[1]: "unreadable", b2: "known", c3: "known"}
    assert docs[c3]["patient"]["age"] == "015Y"        # read again: a minor, so rule 3.6 blocks
    assert all(d["schema_version"] == volmeta.SCHEMA and "days_from_first_cbct" not in d and
               d["deidentification"]["profile"] == volmeta.PROFILE for d in docs.values())
    assert _doc(cases / "B2x", b2) == docs[b2]
    man = {r["file"]: r for r in _rows(share / "manifest_cbct.csv")}
    assert {f: r["days_from_anchor"] for f, r in man.items()} == {a1[0]: "0", a1[1]: "365", b2: "0", c3: "0"}
    assert "days_from_first_cbct" not in next(iter(man.values()))
    # review N1: the manifest's sex, age and age warnings are the ones read again, as the sidecars have them
    assert man[c3]["age"] == "015Y" and volmeta.MINOR_IN_YEARS in man[c3]["warnings"]
    assert volmeta.AGE_UNKNOWN not in man[c3]["warnings"]
    assert all(volmeta.AGE_UNREADABLE in man[f]["warnings"] for f in a1)
    assert man[b2]["age"] == docs[b2]["patient"]["age"]
    # after the migration: readers take the files, the anonymiser runs into the folder again, nothing moves
    assert volmeta.read_sidecar(share / b2)["days_from_anchor"] == 0
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    assert {r["file"]: r["days_from_anchor"] for r in _rows(share / "manifest_cbct.csv")} == \
        {a1[0]: "0", a1[1]: "365", b2: "0", c3: "0"}
    assert len([r for r in _rows(clinic / "ids.csv") if r["jaw"] == "anchor"]) == 3
    # a second migration finds nothing to do, and says so
    assert cli.main(["migrate", str(share), str(cases), "--mapping", str(clinic / "ids.csv")]) == 0


def test_without_the_export_the_status_is_only_what_a_record_says(tmp_path, small_raw, capsys):
    """The export is gone: a sidecar with a minor's age keeps it, with an adult's age it becomes 'unverified' (the
    user's decision of 09.11.2026: nothing can check it again); without an age, the manifest's warning of 0.2.0.dev5
    makes it unreadable; a version before dev5 noted nothing, so it is written 'unverified' - it blocks the
    numbering until the study is anonymised again - and the console says so and counts them (nothing guessed)."""
    import shutil

    from dentalct import cli

    for before_dev5, want, unverified in ((False, "unreadable", 1), (True, "unverified", 4)):
        base = tmp_path / ("old" if before_dev5 else "dev5")
        base.mkdir()
        exp, clinic, share, a1, b2, c3 = _old_folder(base, small_raw, before_dev5=before_dev5)
        shutil.rmtree(exp)
        capsys.readouterr()
        assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
        out = capsys.readouterr().out
        assert {_doc(share, f)["patient"]["age_status"] for f in a1} == {want}
        assert _doc(share, b2)["patient"]["age_status"] == "unverified" and _doc(share, b2)["patient"]["age"] is None
        assert _doc(share, c3)["patient"]["age_status"] == ("unverified" if before_dev5 else "known")   # 15 years
        assert "an adult's age it cannot check again" in out
        assert ("no age, and no record says why" in out) == before_dev5
        assert f"{unverified} study(ies) unverified" in out
        assert "0 patient block(s) read again" in out
    from dentalct.qa import dentition as DQ

    ph = make_phantom(PhantomConfig(spacing=1.0))
    d = DQ.assess(ph.labels, None, age_status="unverified")
    assert d["blocked"] and d["basis"][0] == "age_unverified"


def test_migrate_refuses_what_it_cannot_vouch_for(tmp_path, small_raw, capsys):
    """Review D5, D6, M2, M4: a sidecar whose name is not its study ID is not migrated and its name is not shown; a
    JSON file that does not read is a problem; a folder holding the clinic's tables is refused; a folder with nothing
    of an earlier format is said; the lock of another run stops it."""
    from dentalct import cli

    exp, clinic, share, a1, b2, c3 = _old_folder(tmp_path, small_raw)
    odd = tmp_path / "odd"
    odd.mkdir()
    (odd / "0001_Kovalenko_Olena.json").write_text((share / b2.replace(".nii.gz", ".json")).read_text())
    (odd / "QWERTYUI_cbct.json").write_bytes(b"\xff{")
    empty = tmp_path / "empty"
    empty.mkdir()
    capsys.readouterr()
    assert cli.main(["migrate", str(odd), str(empty), "--mapping", str(clinic / "ids.csv")]) == 1
    out = capsys.readouterr().out
    assert "Kovalenko" not in out and "0001" not in out and out.count("problem:") == 2
    assert "folder 2: nothing of an earlier format" in out
    assert json.loads((odd / "0001_Kovalenko_Olena.json").read_text())["schema_version"] == "ct_volume.v1"
    assert cli.main(["migrate", str(clinic), "--mapping", str(clinic / "ids.csv")]) == 2
    lock = clinic / "ids.csv.lock"
    lock.write_text("another run")
    before = (clinic / "ids.csv").read_bytes()
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 2
    assert "ids.csv.lock" in capsys.readouterr().out and lock.exists()
    assert (clinic / "ids.csv").read_bytes() == before and _doc(share, b2)["schema_version"] == "ct_volume.v1"
    lock.unlink()
    # review D18: an unexpected error shows its type only - its text may hold a path with a card number
    import dentalct.migrate as M

    def broken(*a, **k):
        raise RuntimeError("/Users/clinic/0001_Kovalenko_Olena/ids.csv")

    real, M.migrate = M.migrate, broken
    try:
        capsys.readouterr()
        assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 2
    finally:
        M.migrate = real
    out = capsys.readouterr()
    assert "RuntimeError" in out.out and "Kovalenko" not in out.out + out.err and "Traceback" not in out.out + out.err
    # review N3: a mistyped table creates no folder for its lock
    assert cli.main(["migrate", str(share), "--mapping", str(tmp_path / "typo" / "ids.csv")]) == 2
    assert not (tmp_path / "typo").exists()


def test_migrate_appends_the_anchor_under_the_tables_own_header(tmp_path, small_raw):
    """Review M3: a hand-edited table lacking a column gets it before the anchor row is appended - the row is there."""
    exp, clinic, share, a1, b2, c3 = _old_folder(tmp_path, small_raw)
    rows = _rows(clinic / "ids.csv")
    _write(clinic / "ids.csv", ["anon_id", "jaw", "case", "source", "sha256", "anchor_date"],
           [{k: r[k] for k in ("anon_id", "jaw", "case", "source", "sha256")} | {"anchor_date": ""} for r in rows])
    from dentalct import cli

    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    table = _rows(clinic / "ids.csv")
    assert len([r for r in table if r["jaw"] == "anchor"]) == 3 and "anonymized_at" in table[0]
    assert read_anchors(table)


def test_a_foreign_file_in_the_sidecars_place_is_not_read_as_no_sidecar(tmp_path):
    p = tmp_path / "ABCDEFGH_cbct.nii.gz"
    (tmp_path / "ABCDEFGH_cbct.json").write_text(json.dumps({"patient": {"age": "150M"}}), encoding="utf-8")
    with pytest.raises(volmeta.SidecarError, match="not a sidecar"):
        volmeta.read_sidecar(p)
    (tmp_path / "ABCDEFGH_cbct.json").write_bytes(b"\xff{")
    with pytest.raises(volmeta.SidecarError):
        volmeta.read_sidecar(p)


def test_a_converters_json_beside_a_phantom_is_no_sidecar(tmp_path):
    """Review M9: next to a phantom's or an open dataset's volume a JSON the anonymiser did not write is read as no
    sidecar; next to a clinic volume it stops - and its raw name is not shown (review M1)."""
    p = tmp_path / "phantom-x_cbct.nii.gz"
    (tmp_path / "phantom-x_cbct.json").write_text(json.dumps({"Modality": "CT"}), encoding="utf-8")
    assert volmeta.read_sidecar(p, foreign_ok=True) is None
    (tmp_path / "phantom-x_cbct.json").write_text(json.dumps({"schema_version": "ct_volume.v1"}), encoding="utf-8")
    with pytest.raises(volmeta.OldSidecarError):
        volmeta.read_sidecar(p, foreign_ok=True)                       # a clinic sidecar is never ignored
    raw = tmp_path / "0001_Kovalenko_Olena.nii.gz"
    (tmp_path / "0001_Kovalenko_Olena.json").write_text("{}", encoding="utf-8")
    with pytest.raises(volmeta.ForeignSidecarError) as e:
        volmeta.read_sidecar(raw)
    assert "Kovalenko" not in str(e.value) and "0001" not in str(e.value)


def test_a_dry_run_writes_nothing_and_kept_rows_are_recounted(tmp_path, small_raw):
    """Review B4, C5: the anonymiser's dry run leaves the ID table, the private table and the output folder as they
    were; the manifest's rows of other studies are counted again from the anchor, whatever they said."""
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_file("GLKFXILD", "upper", "0001", "a")])
    write_dicom_series(small_raw, tmp_path / "export" / "0001", patient_id="0001", study_date="20260310")
    before = (clinic / "ids.csv").read_bytes()
    rows = anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", dry_run=True,
                          log=lambda *a: None)
    assert rows[0]["days_from_anchor"] == "0" and (clinic / "ids.csv").read_bytes() == before
    assert not (tmp_path / "share").exists() and not (clinic / "cbct_private.csv").exists()
    anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    man = _rows(tmp_path / "share" / "manifest_cbct.csv")
    man[0]["days_from_anchor"] = "999"                                 # a kept row that says something else
    _write(tmp_path / "share" / "manifest_cbct.csv", list(man[0]), man)
    write_dicom_series(small_raw, tmp_path / "export2" / "0042", patient_id="0042", study_date="20260101")
    anonymize_cbct(tmp_path / "export2", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    days = {r["file"]: r["days_from_anchor"] for r in _rows(tmp_path / "share" / "manifest_cbct.csv")}
    assert days["GLKFXILD_cbct.nii.gz"] == "0" and len(days) == 2


def test_an_existing_patient_gets_the_earliest_date_and_the_anchor_comes_first(tmp_path, small_raw, monkeypatch):
    """Review B1, B3: a patient whose CBCTs were anonymised before the anchor existed gets the earliest of their
    dates; the anchor and the study's rows are in the tables before its files are written - a run killed while
    writing leaves no file whose days count from an anchor the table does not hold."""
    import dentalct.anonymize as A

    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write(clinic / "ids.csv", MAPPING_FIELDS[:6], [{k: v for k, v in _file("GLKFXILD", "cbct", "0001", "a").items()
                                                     if k != "anchor_date"}])
    _write(clinic / "cbct_private.csv", A.PRIVATE_FIELDS, [
        {"anon_id": "GLKFXILD", "tag": "cbct", "file": "GLKFXILD_cbct.nii.gz", "case": "0001", "study_date": "20240105",
         "sha256": "a"},
        {"anon_id": "GLKFXILD", "tag": "cbct2", "file": "GLKFXILD_cbct2.nii.gz", "case": "0001",
         "study_date": "20250105", "sha256": "b"}])
    write_dicom_series(small_raw, tmp_path / "export" / "0001", patient_id="0001", study_date="20260105")

    def killed(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(A, "write_image", killed)
    with pytest.raises(KeyboardInterrupt):
        anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    table = _rows(clinic / "ids.csv")
    assert [(r["jaw"], r["anchor_date"]) for r in table if r["anon_id"] == "GLKFXILD"][-2:] == \
        [("anchor", "2024-01-05"), ("cbct3", "")]
    # review G2: the study date is in the private table before the volume (its days can always be counted)
    assert [(r["tag"], r["study_date"]) for r in _rows(clinic / "cbct_private.csv")][-1] == ("cbct3", "20260105")
    assert not (clinic / "ids.csv.lock").exists()                      # the lock goes with the run
    monkeypatch.undo()
    rows = [r for r in anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv",
                                      log=lambda *a: None) if r.get("file")]
    assert [(r["tag"], r["days_from_anchor"]) for r in rows] == [("cbct3", str((dt.date(2026, 1, 5)
                                                                                 - dt.date(2024, 1, 5)).days))]


def test_one_run_at_a_time(tmp_path, small_raw):
    """Review S2: a second run while the ID table is held stops before it reads or writes anything; a run that sees
    another anchor appear after its own append stops the whole run (nothing more counts from its date)."""
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_file("GLKFXILD", "upper", "0001", "a")])
    (clinic / "ids.csv.lock").write_text("alignerseg anonymize pid 1")
    write_dicom_series(small_raw, tmp_path / "export" / "0001", patient_id="0001", study_date="20260310")
    with pytest.raises(AnonymizeError, match="another run is writing"):
        anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    assert (clinic / "ids.csv.lock").exists() and not (tmp_path / "share").exists()
    # review L8: a dry run writes nothing, so the lock does not stop it - and it leaves the lock alone
    assert anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", dry_run=True,
                          log=lambda *a: None)
    assert (clinic / "ids.csv.lock").read_text() == "alignerseg anonymize pid 1"
    (clinic / "ids.csv.lock").unlink()
    write_dicom_series(small_raw, tmp_path / "export" / "0000", patient_id="0000", study_date="20260101")   # first by name
    import dentalct.anonymize as A

    real = A._append_csv

    def racing(path, fields, rows, key=("anon_id", "sha256")):
        if rows and rows[0].get("jaw") == "anchor" and rows[0]["anon_id"] == "GLKFXILD":   # another writer first
            real(path, fields, [_anchor("GLKFXILD", "2025-08-11", "someone")], key=key)
        return real(path, fields, rows, key=key)

    A._append_csv = racing
    try:
        with pytest.raises(AnonymizeError, match="at the same time"):
            anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    finally:
        A._append_csv = real
    share = tmp_path / "share"
    assert [p.name for p in share.glob("*.json")] == [p.name for p in share.glob("*.json") if "GLKFXILD" not in p.name]
    assert read_anchors(_rows(clinic / "ids.csv"))["GLKFXILD"] == dt.date(2025, 8, 11)   # one anchor: the other's
    # review N4: the run stopped after the cases table and the manifest of what it had written (the patient 0000)
    man = _rows(share / "manifest_cbct.csv")
    assert [r["days_from_anchor"] for r in man] == ["0"] and "GLKFXILD" not in man[0]["file"]
    assert [r["status"] for r in _rows(clinic / "cbct_cases_private.csv")] == ["ok", "error"]


def test_a_refused_run_creates_nothing(tmp_path, small_raw):
    """Review L9 / N3: the checks that refuse a run come before the lock - a refused run leaves no folder and no lock
    behind (a table inside the share; a share holding sidecars of an earlier format)."""
    write_dicom_series(small_raw, tmp_path / "export" / "0001", patient_id="0001", study_date="20260310")
    share = tmp_path / "share"
    with pytest.raises(AnonymizeError, match="outside the folder"):
        anonymize_cbct(tmp_path / "export", share, share / "clinic" / "ids.csv", log=lambda *a: None)
    assert not share.exists()
    share.mkdir()
    (share / "QWERTYUI_cbct.json").write_text(json.dumps({"schema_version": "ct_volume.v1"}), encoding="utf-8")
    with pytest.raises(AnonymizeError, match="migrate"):
        anonymize_cbct(tmp_path / "export", share, tmp_path / "clinic" / "ids.csv", log=lambda *a: None)
    assert not (tmp_path / "clinic").exists()


def test_another_tools_anchor_set_during_the_run_is_adopted(tmp_path, small_raw, monkeypatch):
    """Review N2 / S2: an anchor that another tool set after this run read the table (here: while the export is being
    listed) is taken - the days count from it and the table keeps one anchor row."""
    import dentalct.anonymize as A

    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_file("GLKFXILD", "upper", "0001", "a")])
    write_dicom_series(small_raw, tmp_path / "export" / "0001", patient_id="0001", study_date="20260310")
    real = A.discover_cases

    def listing(src):
        with open(clinic / "ids.csv", "a", newline="", encoding="utf-8") as fh:
            csv.DictWriter(fh, fieldnames=MAPPING_FIELDS).writerow(_anchor("GLKFXILD", "2026-03-01", "alignerseg"))
        return real(src)

    monkeypatch.setattr(A, "discover_cases", listing)
    rows = [r for r in anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv",
                                      log=lambda *a: None) if r.get("file")]
    assert [r["days_from_anchor"] for r in rows] == ["9"]
    assert [r["anchor_date"] for r in _rows(clinic / "ids.csv") if r["jaw"] == "anchor"] == ["2026-03-01"]


def test_a_volume_left_half_written_is_named_as_such(tmp_path, small_raw):
    """Review N5: a study is registered before its volume is written, so a run stopped while writing leaves half a
    file; a later export of the same series (other bytes) says that - not just 'RuntimeError' - and overwrites
    nothing."""
    import pydicom

    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "0001", patient_id="0001", study_date="20260310")
    clinic, share = tmp_path / "clinic", tmp_path / "share"
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    (vol,) = share.glob("*.nii.gz")
    vol.write_bytes(vol.read_bytes()[:200])                            # half a file
    half = vol.read_bytes()
    f = sorted((exp / "0001").iterdir())[0]
    ds = pydicom.dcmread(f)
    ds.ImageComments = "exported again"
    ds.save_as(f)
    lines = []
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lines.append)
    errors = [ln for ln in lines if ln.startswith("[error]")]
    assert len(errors) == 1 and "does not read" in errors[0] and "RuntimeError" not in errors[0]
    assert vol.read_bytes() == half


def test_migrate_reads_again_only_the_files_it_anonymised(tmp_path, small_raw, monkeypatch):
    """Review D12-D15: the patient block is read again from a zipped export (extracted into a temporary folder that
    goes with the run); a series exported again with other bytes is not taken for the one anonymised (unverified);
    without its export, a number without a unit - the warning as 0.2.0.dev5-dev7 wrote it - is 'unreadable' now (the
    decision of 08.11.2026 evening)."""
    import shutil
    import tempfile
    import zipfile

    import pydicom

    from dentalct import cli

    exp, zipped = tmp_path / "export", tmp_path / "zipped"
    write_dicom_series(small_raw, zipped / "Z1", patient_id="Z1", study_date="20260201", birth_date=None,
                       patient_age="15 years")
    exp.mkdir()
    with zipfile.ZipFile(exp / "Z1.zip", "w") as z:
        for f in sorted((zipped / "Z1").iterdir()):
            z.write(f, f"Z1/{f.name}")
    shutil.rmtree(zipped)
    write_dicom_series(small_raw, exp / "N2", patient_id="N2", study_date="20260202", birth_date=None,
                       patient_age="34")
    write_dicom_series(small_raw, exp / "U3", patient_id="U3", study_date="20260203", birth_date=None,
                       patient_age="abc")
    clinic, share = tmp_path / "clinic", tmp_path / "share"
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    file_of = {r["case"]: r["file"] for r in _rows(clinic / "cbct_private.csv")}
    z1, n2, u3 = file_of["Z1"], file_of["N2"], file_of["U3"]
    _as_v1(share, {z1: 1, n2: 1, u3: 1}, ages={z1: None})
    man = _rows(share / "manifest_cbct.csv")              # as versions before dev5 wrote Z1 and U3: nothing noted
    old_no_unit = next(k for k, v in volmeta.OLD_AGE_WARNINGS.items() if v == volmeta.AGE_NO_UNIT)
    for r in man:
        if r["file"] in (z1, u3):
            r["warnings"] = "; ".join(w for w in r["warnings"].split("; ")
                                      if w not in (volmeta.AGE_UNREADABLE, volmeta.MINOR_IN_YEARS, volmeta.AGE_NO_UNIT))
        if r["file"] == n2:                          # the text an earlier version wrote
            r["warnings"] = r["warnings"].replace(volmeta.AGE_NO_UNIT, old_no_unit)
    _write(share / "manifest_cbct.csv", list(man[0]), man)
    _v1_table(clinic)
    shutil.rmtree(exp / "N2")                              # N2's export is gone
    f = sorted((exp / "U3").iterdir())[0]                  # U3's series exported again: same UIDs, other bytes
    ds = pydicom.dcmread(f)
    ds.ImageComments = "exported again"
    ds.save_as(f)
    tmpd = tmp_path / "tmpdir"
    tmpd.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmpd))
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    patient = {f: _doc(share, f)["patient"] for f in (z1, n2, u3)}
    assert (patient[z1]["age"], patient[z1]["age_status"]) == ("015Y", "known")       # read again from the zip
    assert patient[n2]["age_status"] == "unreadable" and patient[u3]["age_status"] == "unverified"
    assert not list(tmpd.iterdir())                         # the extracted copy went with the run
    man = {r["file"]: r for r in _rows(share / "manifest_cbct.csv")}
    assert man[z1]["age"] == "015Y" and volmeta.MINOR_IN_YEARS in man[z1]["warnings"]


def test_migrate_stops_when_another_run_sets_an_anchor_meanwhile(tmp_path, small_raw):
    """Review R3 / S2: an anchor that appears while the migration appends its own stops the migration before
    anything counts from its date; the table keeps one anchor - the other's - and the next migration counts from it."""
    import dentalct.migrate as M

    from dentalct import cli

    exp, clinic, share, a1, b2, c3 = _old_folder(tmp_path, small_raw)
    real = M._append_row
    raced = []

    def racing(path, row):
        if row.get("jaw") == "anchor" and not raced:                    # another writer got there first
            raced.append(row["anon_id"])
            real(path, _anchor(row["anon_id"], "2020-02-02", "someone"))
        return real(path, row)

    M._append_row = racing
    try:
        assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 2
    finally:
        M._append_row = real
    (anon,) = raced
    assert read_anchors(_rows(clinic / "ids.csv")) == {anon: dt.date(2020, 2, 2)}
    assert {_doc(share, f)["schema_version"] for f in (*a1, b2, c3) if f.startswith(anon)} == {"ct_volume.v1"}
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    day = {r["file"]: study_day(r["study_date"]) for r in _rows(clinic / "cbct_private.csv")}
    for f in (*a1, b2, c3):
        if f.startswith(anon):
            assert _doc(share, f)["days_from_anchor"] == (day[f] - dt.date(2020, 2, 2)).days


def test_a_converters_json_beside_a_phantom_does_not_stop_the_commands(tmp_path, monkeypatch):
    """Review V2, V3 (M9 at the command line): analyze and predict take a phantom's volume with a converter's JSON
    beside it as a volume without a sidecar."""
    import numpy as np
    import SimpleITK as sitk

    from dentalct import cli, predict
    from dentalct.io import image_info, write_image

    ph = make_phantom(PhantomConfig(spacing=1.0))
    d = tmp_path / "in"
    d.mkdir()
    inp, lab = d / "phantom-m9.nii.gz", d / "phantom-m9_labels.nii.gz"
    write_image(ph.raw(), inp)
    write_image(ph.labels, lab)
    (d / "phantom-m9.json").write_text(json.dumps({"Modality": "CT", "ConversionSoftware": "dcm2niix"}))
    assert cli.main(["analyze", "--image", str(inp), "--labels", str(lab), "--out", str(tmp_path / "a"),
                     "--no-figures"]) == 0

    class FakeModel:
        index_to_value = np.array(sorted({int(v) for v in np.unique(sitk.GetArrayFromImage(ph.labels))}),
                                  dtype=np.uint8)

    def fake_segment(img, model, roi=True, log=print, P=None):
        info = {"model": "model_ct.zip", "model_kind": "dentalct", "folds": ["0"], "model_sha256": "ab" * 32,
                "device": "cpu", "input": image_info(img), "warnings": []}
        return predict.SegResult(sitk.Image(ph.hu), sitk.Image(ph.labels), info)

    monkeypatch.setattr(predict, "segment", fake_segment)
    predict.run_segmentation(inp, FakeModel(), tmp_path / "p", study="phantom:m9", postprocess=False,
                             log=lambda *a: None)                     # the study ID as the command line passes it
    assert (tmp_path / "p").is_dir()


def test_a_case_twice_in_an_export_is_one_manifest_row(tmp_path, small_raw):
    """Recheck (pre-existing): the same case as a folder and as its zip in one export is one study - one row of each
    table and one manifest row."""
    import shutil

    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "0001", patient_id="0001", study_date="20260310")
    shutil.make_archive(str(exp / "0001"), "zip", exp / "0001")
    clinic, share = tmp_path / "clinic", tmp_path / "share"
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    assert [r["file"] for r in _rows(share / "manifest_cbct.csv")] == ["{}_cbct.nii.gz".format(
        _rows(clinic / "cbct_private.csv")[0]["anon_id"])]
    assert len([r for r in _rows(clinic / "ids.csv") if r["jaw"] != "anchor"]) == 1
