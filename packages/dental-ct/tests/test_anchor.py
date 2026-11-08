"""R-ANON-07 (the user's decision of 08.11.2026): one anchor date per patient in the shared ID table, set once and
never moved; days from it (negative before it); ct_volume.v2; ``dentalct migrate`` for the files of earlier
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
    rows = [_file("GLKFXILD", "upper", "demo", "a"), _anchor("GLKFXILD", "2026-01-05")]
    assert read_anchors(rows) == {"GLKFXILD": dt.date(2026, 1, 5)}
    assert read_anchors(rows + [_anchor("GLKFXILD", "2026-01-05", "dentalct")]) == {"GLKFXILD": dt.date(2026, 1, 5)}
    broken = [rows + [_anchor("GLKFXILD", "2025-01-05")],                       # two different anchors
              [_anchor("GLKFXILD", "05.01.2026")], [_anchor("", "2026-01-05")],  # unreadable date, no patient
              [{**_file("GLKFXILD", "upper", "demo", "a"), "anchor_date": "2026-01-05"}]]   # a date on a file row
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
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_file("GLKFXILD", "upper", "demo", "a"),
                                                _anchor("GLKFXILD", "2026-01-05")])
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "demo" / "a", patient_id="demo", study_date="20260310")
    write_dicom_series(small_raw, exp / "demo" / "b", patient_id="demo", study_date="20251231")
    share = tmp_path / "share"
    rows = [r for r in anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None) if r.get("file")]
    assert sorted(r["days_from_anchor"] for r in rows) == ["-5", "64"]
    assert [r for r in _rows(clinic / "ids.csv") if r["jaw"] == "anchor"] == [_anchor("GLKFXILD", "2026-01-05")]


def test_a_broken_anchor_table_stops_before_anything_is_written(tmp_path, small_raw):
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_anchor("GLKFXILD", "2026-01-05"), _anchor("GLKFXILD", "2026-02-05")])
    write_dicom_series(small_raw, tmp_path / "export" / "demo", patient_id="demo", study_date="20260310")
    with pytest.raises(AnonymizeError, match="two different anchor dates"):
        anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    assert not (tmp_path / "share").exists() and not (clinic / "cbct_private.csv").exists()


def test_a_study_without_a_date_sets_no_anchor(tmp_path, small_raw):
    write_dicom_series(small_raw, tmp_path / "export" / "demo", patient_id="demo", study_date="")
    clinic = tmp_path / "clinic"
    rows = [r for r in anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv",
                                      log=lambda *a: None) if r.get("file")]
    assert rows[0]["days_from_anchor"] == "" and not [r for r in _rows(clinic / "ids.csv") if r["jaw"] == "anchor"]
    assert json.loads((tmp_path / "share" / rows[0]["file"].replace(".nii.gz", ".json")).read_text())[
        "days_from_anchor"] is None


def test_an_unreadable_header_age_is_recorded_as_such(tmp_path, small_raw):
    """Decision of 08.11.2026 (2 a): a PatientAge that does not read is 'unreadable' in the sidecar (it blocks the
    numbering); no age at all is 'unknown'; a number without a unit from 18 on stays 'unknown' (it may be months)."""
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
    assert status == {"A1": "unreadable", "B2": "unknown", "C3": "unknown", "D4": "known"}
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
    assert all(d["schema_version"] == "ct_volume.v2" and "days_from_first_cbct" not in d and
               d["deidentification"]["profile"] == volmeta.PROFILE for d in docs.values())
    assert _doc(cases / "B2x", b2) == docs[b2]
    man = {r["file"]: r for r in _rows(share / "manifest_cbct.csv")}
    assert {f: r["days_from_anchor"] for f, r in man.items()} == {a1[0]: "0", a1[1]: "365", b2: "0", c3: "0"}
    assert "days_from_first_cbct" not in next(iter(man.values()))
    # after the migration: readers take the files, the anonymiser runs into the folder again, nothing moves
    assert volmeta.read_sidecar(share / b2)["days_from_anchor"] == 0
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    assert {r["file"]: r["days_from_anchor"] for r in _rows(share / "manifest_cbct.csv")} == \
        {a1[0]: "0", a1[1]: "365", b2: "0", c3: "0"}
    assert len([r for r in _rows(clinic / "ids.csv") if r["jaw"] == "anchor"]) == 3
    # a second migration finds nothing to do, and says so
    assert cli.main(["migrate", str(share), str(cases), "--mapping", str(clinic / "ids.csv")]) == 0


def test_without_the_export_the_status_is_only_what_a_record_says(tmp_path, small_raw, capsys):
    """The export is gone: a sidecar with an age keeps it; without an age, the manifest's warning of 0.2.0.dev5 makes
    it unreadable; a version before dev5 noted nothing, so it is written 'unverified' - it blocks the numbering
    until the study is anonymised again - and the console says so (nothing guessed)."""
    import shutil

    from dentalct import cli

    for before_dev5, want in ((False, "unreadable"), (True, "unverified")):
        base = tmp_path / ("old" if before_dev5 else "dev5")
        base.mkdir()
        exp, clinic, share, a1, b2, c3 = _old_folder(base, small_raw, before_dev5=before_dev5)
        shutil.rmtree(exp)
        capsys.readouterr()
        assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
        out = capsys.readouterr().out
        assert {_doc(share, f)["patient"]["age_status"] for f in a1} == {want}
        assert _doc(share, b2)["patient"]["age_status"] == "known"
        assert ("note:" in out and "unverified" in out) == before_dev5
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
    (odd / "demo_Kovalenko_Olena.json").write_text((share / b2.replace(".nii.gz", ".json")).read_text())
    (odd / "QWERTYUI_cbct.json").write_bytes(b"\xff{")
    empty = tmp_path / "empty"
    empty.mkdir()
    capsys.readouterr()
    assert cli.main(["migrate", str(odd), str(empty), "--mapping", str(clinic / "ids.csv")]) == 1
    out = capsys.readouterr().out
    assert "Kovalenko" not in out and "demo" not in out and out.count("problem:") == 2
    assert "folder 2: nothing of an earlier format" in out
    assert json.loads((odd / "demo_Kovalenko_Olena.json").read_text())["schema_version"] == "ct_volume.v1"
    assert cli.main(["migrate", str(clinic), "--mapping", str(clinic / "ids.csv")]) == 2
    lock = clinic / "ids.csv.lock"
    lock.write_text("another run")
    before = (clinic / "ids.csv").read_bytes()
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 2
    assert "ids.csv.lock" in capsys.readouterr().out and lock.exists()
    assert (clinic / "ids.csv").read_bytes() == before and _doc(share, b2)["schema_version"] == "ct_volume.v1"
    lock.unlink()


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
    raw = tmp_path / "demo_Kovalenko_Olena.nii.gz"
    (tmp_path / "demo_Kovalenko_Olena.json").write_text("{}", encoding="utf-8")
    with pytest.raises(volmeta.ForeignSidecarError) as e:
        volmeta.read_sidecar(raw)
    assert "Kovalenko" not in str(e.value) and "demo" not in str(e.value)


def test_a_dry_run_writes_nothing_and_kept_rows_are_recounted(tmp_path, small_raw):
    """Review B4, C5: the anonymiser's dry run leaves the ID table, the private table and the output folder as they
    were; the manifest's rows of other studies are counted again from the anchor, whatever they said."""
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_file("GLKFXILD", "upper", "demo", "a")])
    write_dicom_series(small_raw, tmp_path / "export" / "demo", patient_id="demo", study_date="20260310")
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
    _write(clinic / "ids.csv", MAPPING_FIELDS[:6], [{k: v for k, v in _file("GLKFXILD", "cbct", "demo", "a").items()
                                                     if k != "anchor_date"}])
    _write(clinic / "cbct_private.csv", A.PRIVATE_FIELDS, [
        {"anon_id": "GLKFXILD", "tag": "cbct", "file": "GLKFXILD_cbct.nii.gz", "case": "demo", "study_date": "20240105",
         "sha256": "a"},
        {"anon_id": "GLKFXILD", "tag": "cbct2", "file": "GLKFXILD_cbct2.nii.gz", "case": "demo",
         "study_date": "20250105", "sha256": "b"}])
    write_dicom_series(small_raw, tmp_path / "export" / "demo", patient_id="demo", study_date="20260105")

    def killed(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(A, "write_image", killed)
    with pytest.raises(KeyboardInterrupt):
        anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    table = _rows(clinic / "ids.csv")
    assert [(r["jaw"], r["anchor_date"]) for r in table if r["anon_id"] == "GLKFXILD"][-2:] == \
        [("anchor", "2024-01-05"), ("cbct3", "")]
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
    _write(clinic / "ids.csv", MAPPING_FIELDS, [_file("GLKFXILD", "upper", "demo", "a")])
    (clinic / "ids.csv.lock").write_text("alignerseg anonymize pid 1")
    write_dicom_series(small_raw, tmp_path / "export" / "demo", patient_id="demo", study_date="20260310")
    with pytest.raises(AnonymizeError, match="another run is writing"):
        anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    assert (clinic / "ids.csv.lock").exists() and not (tmp_path / "share").exists()
    (clinic / "ids.csv.lock").unlink()
    import dentalct.anonymize as A

    real = A._append_csv

    def racing(path, fields, rows, key=("anon_id", "sha256")):
        if rows and rows[0].get("jaw") == "anchor":                    # another writer got there first
            real(path, fields, [_anchor("GLKFXILD", "2025-08-11", "someone")], key=key)
        return real(path, fields, rows, key=key)

    A._append_csv = racing
    try:
        with pytest.raises(AnonymizeError, match="at the same time"):
            anonymize_cbct(tmp_path / "export", tmp_path / "share", clinic / "ids.csv", log=lambda *a: None)
    finally:
        A._append_csv = real
    assert not list((tmp_path / "share").glob("*.json"))              # no sidecar counts from its own date
