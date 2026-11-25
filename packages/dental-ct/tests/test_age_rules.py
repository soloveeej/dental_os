"""The age rules of 08.11.2026 (the user's decisions, evening): 'unknown' only without any age data, 'unreadable'
when the data give no unambiguous age (it blocks the numbering as a minor's age does), the plausible maximum of an
age, ct_volume.v3 and its migration, the doctor's age (confirm-orientation --age), the device rule for a PatientAge
without a unit, and the refusal of an export de-identified elsewhere.  All data are synthetic."""

import csv
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest
import SimpleITK as sitk
import yaml

from dentalct import cli, volmeta
from dentalct.anonymize import anonymize_cbct
from dentalct.synthetic import PhantomConfig, make_phantom, write_dicom_series

CONFIGS = Path(__file__).resolve().parents[1] / "configs"


@pytest.fixture(scope="module")
def small_raw():
    return make_phantom(PhantomConfig(spacing=1.0)).raw()


@pytest.fixture(scope="module")
def ph():
    return make_phantom(PhantomConfig(spacing=0.6))


def _rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def _anonymise(tmp_path, raw, cases, config=None):
    """cases: name -> keyword arguments of write_dicom_series; returns (share, clinic, file of each case)."""
    exp = tmp_path / "export"
    for name, kw in cases.items():
        write_dicom_series(raw, exp / name, patient_id=name, **{"study_date": "20260310", "birth_date": None, **kw})
    share, clinic = tmp_path / "share", tmp_path / "clinic"
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None, config=config)
    return exp, share, clinic, {r["case"]: r["file"] for r in _rows(clinic / "cbct_private.csv")}


def _doc(share, f):
    return json.loads((share / f.replace(".nii.gz", ".json")).read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------------------------- the anonymiser
def test_the_anonymiser_writes_the_status_of_the_new_rules(tmp_path, small_raw):
    """Through the whole anonymiser: a number without a unit from 18 on, a birth date in a form not read, a
    placeholder birth date, the two sources on different sides of 18 - 'unreadable'; nothing at all - 'unknown'; a
    dated birth in YYYY-MM-DD - 'known'; a number without a unit under 18 - a minor's age whatever its unit, 'known'
    with both warnings.  Nothing of the raw values reaches the shareable files."""
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {
        "N1": {"patient_age": "34"}, "B2": {"birth_date": "12.03.1985"}, "P3": {"birth_date": "19000101"},
        "C4": {"birth_date": "20080311", "patient_age": "018Y"}, "U5": {}, "K6": {"birth_date": "1985-03-12"},
        "M7": {"patient_age": "15"}})
    status = {c: _doc(share, f)["patient"]["age_status"] for c, f in file_of.items()}
    assert status == {"N1": "unreadable", "B2": "unreadable", "P3": "unreadable", "C4": "unreadable", "U5": "unknown",
                      "K6": "known", "M7": "known"}
    assert _doc(share, file_of["K6"])["patient"]["age"] == "040Y"
    assert _doc(share, file_of["M7"])["patient"]["age"] == "015Y"
    warnings = {r["file"]: r["warnings"] for r in _rows(share / "manifest_cbct.csv")}
    assert volmeta.AGE_NO_UNIT in warnings[file_of["N1"]] and volmeta.AGE_CONFLICT in warnings[file_of["C4"]]
    assert volmeta.AGE_BIRTH_IMPLAUSIBLE in warnings[file_of["P3"]]
    assert warnings[file_of["M7"]] == f"{volmeta.AGE_NO_UNIT}; {volmeta.MINOR_IN_YEARS}"
    for p in share.iterdir():
        if p.suffix in (".json", ".csv"):
            text = p.read_text(encoding="utf-8")
            assert "1985" not in text and "19000101" not in text and "126Y" not in text, p.name


def _code_sequence():
    from pydicom.dataset import Dataset
    from pydicom.sequence import Sequence

    code = Dataset()
    code.CodeValue, code.CodingSchemeDesignator = "113100", "DCM"
    code.CodeMeaning = "Basic Application Confidentiality Profile"
    return Sequence([code])


def test_an_export_de_identified_elsewhere_is_refused(tmp_path, small_raw):
    """An export de-identified elsewhere is refused (its age would be 'unknown' and it would get no days): Patient
    Identity Removed = YES, a De-identification Method or its code sequence, each alone - and the browser page's own
    markers since 17.11.2026 (Patient Identity Removed = NO, a 'partial' method, Recognizable Visual Features = YES:
    audit P0-01); the original export of another case in the same run goes through."""
    lines = []
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "A1", patient_id="A1", birth_date=None, sex="", study_date="",
                       extra_phi={"PatientIdentityRemoved": "YES",
                                  "DeidentificationMethod": "dental-ct browser anonymizer; pixel data unchanged"})
    write_dicom_series(small_raw, exp / "B2", patient_id="B2", birth_date="19800101", study_date="20260310")
    write_dicom_series(small_raw, exp / "C3", patient_id="C3", birth_date="19800101", study_date="20260310",
                       extra_phi={"DeidentificationMethod": "another tool"})       # the method alone (review m9)
    write_dicom_series(small_raw, exp / "D4", patient_id="D4", birth_date="19800101", study_date="20260310",
                       extra_phi={"PatientIdentityRemoved": "YES"})                # the flag alone (recheck N7)
    write_dicom_series(small_raw, exp / "E5", patient_id="E5", birth_date="19800101", study_date="20260310",
                       extra_phi={"DeidentificationMethodCodeSequence": _code_sequence()})   # the code sequence alone
    write_dicom_series(small_raw, exp / "F6", patient_id="F6", birth_date=None, sex="", study_date="",
                       extra_phi={"PatientIdentityRemoved": "NO", "RecognizableVisualFeatures": "YES",
                                  "DeidentificationMethod": "dental-ct browser anonymizer: partial, pixel data "
                                                            "unchanged"})          # the page since 17.11 (P0-01)
    rows = anonymize_cbct(exp, tmp_path / "share", tmp_path / "clinic" / "ids.csv", log=lines.append)
    assert len([r for r in rows if r.get("file")]) == 1
    errors = [ln for ln in lines if ln.startswith("[error]")]
    assert len(errors) == 5 and all("Patient Identity Removed = YES" in e and "original export" in e and
                                    "stays in the clinic" in e for e in errors)
    assert {r["case"] for r in _rows(tmp_path / "clinic" / "cbct_private.csv")} == {"B2"}


# ------------------------------------------------------------------------------- the device rule (unitless years)
def _approved_config(tmp_path, name="approved", **values):
    """A copy of the package's configuration with these parameters approved at these values (stricter ones)."""
    d = tmp_path / name
    shutil.copytree(CONFIGS, d)
    doc = yaml.safe_load((d / "thresholds.yaml").read_text(encoding="utf-8"))
    for k, v in values.items():
        doc["parameters"][k].update(value=v, status="approved", approved_by="dr-test", approved_at="1970-01-02")
    (d / "thresholds.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return d


MATCH = {"manufacturer": "SYNTHETIC", "model": "PHANTOM", "software_versions": "VA20"}


def _record(match=None):
    """A record of the check as age-units --write writes it, passing under the package's configuration (36 children
    of 18-100 months, 10 studies with a birthday between the study and the export, no discrepancy - also none among
    the studies with a unit, 12.11.2026)."""
    def tally(patients, studies):
        return {"patients": patients, "studies": studies, "years": studies, "months": 0, "neither": 0}

    return {"schema_version": "ct_age_units_record.v2", "device": dict(match or MATCH),
            "groups": {"adults": tally(50, 60), "band": tally(36, 40), "other_children": tally(5, 5)},
            "birthday_since_study": tally(10, 10),
            "with_a_unit": {"patients": 3, "studies": 4, "dates_differ": 2, "at_study": 4, "at_export": 0,
                            "neither": 0},
            "studies": {"number_without_a_unit": 105, "with_dates": 105, "with_a_unit": 5,
                        "deidentified_elsewhere": 0},
            "limits": {"dentition_adult_age_years": 18, "age_plausible_max_years": 100,
                       "age_device_rule_min_children": 36, "age_device_rule_min_birthday_studies": 10,
                       "thresholds_sha256": "0" * 64},
            "dentalct_version": "0.2.0.dev10", "series_sha256": "1" * 64, "verdict": {"passed": True, "why": []}}


def _write_record(devices, doc, name="age_units/record.json"):
    """The record next to the device profiles; returns (its path as the profile names it, its sha256)."""
    p = Path(devices) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return name, hashlib.sha256(p.read_bytes()).hexdigest()


def _profile_config(tmp_path, match=None, record=None, **patient_age):
    """A copy of the package's configuration whose Axeos profile matches the synthetic exports and carries the rule
    "a number without a unit is years" with a passing record (the user's decision of 11.11.2026)."""
    d = tmp_path / "configs"
    shutil.copytree(CONFIGS, d)
    m = MATCH if match is None else match
    rel, sha = _write_record(d / "devices", record if record is not None else _record(m if isinstance(m, dict)
                                                                                      else MATCH))
    p = d / "devices" / "sirona_axeos.yaml"
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    doc["match"] = m
    doc["patient_age"] = {"unitless_number_is_years": True,
                          "unitless_check": {"result": "passed", "record": rel, "sha256": sha}, **patient_age}
    p.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return d


def test_a_device_profile_with_a_passed_check_reads_a_number_without_a_unit_as_years(tmp_path, small_raw):
    """Decision of 08.11.2026: for the whole device the block of a PatientAge without a unit is lifted by its profile
    - "a number without a unit is years", checked on its dated studies - and only for the export path it pins."""
    from dentalct.params import check_config

    cfg = _profile_config(tmp_path)
    assert check_config(cfg)[0] == []
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {
        "S1": {"patient_age": "34", "extra_phi": {"SoftwareVersions": "VA20"}},
        "S2": {"patient_age": "15", "extra_phi": {"SoftwareVersions": "VA20"}},
        "O3": {"patient_age": "34", "extra_phi": {"SoftwareVersions": "VA21"}}}, config=cfg)   # another export path
    got = {c: (_doc(share, f)["patient"]["age"], _doc(share, f)["patient"]["age_status"]) for c, f in file_of.items()}
    assert got == {"S1": ("034Y", "known"), "S2": ("015Y", "known"), "O3": (None, "unreadable")}
    # a study read by the rule says so (review S3): its own age source, a warning in the manifest
    assert {c: _doc(share, f)["patient"]["age_source"] for c, f in file_of.items()} == {
        "S1": "header_patient_age_device_rule", "S2": "header_patient_age_device_rule", "O3": None}
    warnings = {r["file"]: r["warnings"] for r in _rows(share / "manifest_cbct.csv")}
    assert warnings[file_of["S1"]] == volmeta.AGE_DEVICE_RULE
    assert warnings[file_of["S2"]] == f"{volmeta.AGE_DEVICE_RULE}; {volmeta.MINOR_IN_YEARS}"
    assert warnings[file_of["O3"]] == volmeta.AGE_NO_UNIT


@pytest.mark.parametrize("change, error", [
    ({"unitless_check": {"result": "not_done", "record": None}}, "without a passed check"),
    ({"unitless_check": {"result": "passed", "record": None}}, "without a passed check"),
    ({"unitless_check": {"result": "maybe", "record": "x"}}, "must be passed, failed or not_done"),
    ({"unitless_check": "passed"}, "must be a mapping"),
    ({"unitless_number_is_years": "yes"}, "must be true or false"),
    ({"unitless_number_is_years": 1}, "must be true or false"),                     # review m7: 1 == True
    ({"match": {"manufacturer": ["SYNTHETIC"], "model": "PHANTOM", "software_versions": "VA20"}},
     "without a passed check"),
    ({"match": {"manufacturer": "SYNTHETIC", "model": "PHANTOM", "software_versions": "verify"}},
     "without a passed check")])
def test_check_config_refuses_the_rule_without_its_check(tmp_path, change, error):
    from dentalct.params import check_config

    errors, _ = check_config(_profile_config(tmp_path, **change))
    assert any(error in e for e in errors), errors


@pytest.mark.parametrize("match", ["SYNTHETIC PHANTOM", ["SYNTHETIC", "PHANTOM"]])
def test_a_profile_whose_match_is_not_a_mapping_is_refused_and_matches_nothing(tmp_path, small_raw, match):
    """Recheck N4: check-config refuses it, and the anonymiser does not stop on it (the profile matches nothing, so a
    number without a unit from 18 on stays unreadable)."""
    from dentalct.params import check_config

    cfg = _profile_config(tmp_path, match=match)
    assert any("match must be a mapping" in e for e in check_config(cfg)[0])
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {
        "S1": {"patient_age": "34", "extra_phi": {"SoftwareVersions": "VA20"}}}, config=cfg)
    assert _doc(share, file_of["S1"])["patient"]["age_status"] == "unreadable"


def test_age_units_counts_per_device_adults_and_minors_apart_and_prints_no_patient_data(tmp_path, small_raw,
                                                                                         capsys):
    """The record the profile rule needs: per device, the studies with a PatientAge without a unit, and how many of
    those numbers are the whole years or the whole months by the dates - adults and minors apart, since the rule would
    read a child's months as years (review S3).  Born 1980-01-01 or 1979-12-31 and studied 2026-03-10: 46 years, 554
    months; born 2024-03-10: 2 years, 24 months.  A study counts once (its copy in a zip too)."""
    exp = tmp_path / "export"
    for case, pid, age, birth in (("Y1", "Y1", "46", "19800101"), ("Y2", "Y2", "46", "19791231"),
                                  ("M3", "M3", "554", "19800101"), ("X4", "X4", "34", "19800101"),
                                  ("N5", "N5", "34", None), ("U6", "U6", "046Y", "19800101"),
                                  ("C7", "C7", "24", "20240310"), ("S8", "S8", "2", "20240310"),
                                  ("S8b", "S8", "2", "20240310"), ("P9", "P9", "34", "19000101"),
                                  ("O10", "O10", "12", "20140101")):
        name = "Bondar^Maria" if case == "C7" else "Kovalenko^Olena"   # S8's name and birth date: one child
        write_dicom_series(small_raw, exp / case, patient_id=pid, patient_name=name, birth_date=birth,
                           patient_age=age, study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    shutil.make_archive(str(exp / "again"), "zip", exp / "Y1")
    (exp / "Kovalenko_broken.zip").write_bytes(b"not a zip")                  # recheck N5: said, not named
    capsys.readouterr()
    assert cli.main(["age-units", str(exp)]) == 0
    out = capsys.readouterr().out
    assert "note: 1 zip(s) did not read - their studies are not counted" in out
    assert ("SYNTHETIC | PHANTOM | VA20: 10 stud(ies) with a number without a unit, 8 of them with dates that give an "
            "age - adults 4 stud(ies) (equal to the whole years 2, to the whole months 1, neither 1); children of "
            "18-100 months 2 patient(s), 3 stud(ies) (equal to the whole years 2, to the whole months 1, neither 0); "
            "other children 1 stud(ies) (equal to the whole years 1, to the whole months 0, neither 0)") in out
    # the user's decision of 09.11.2026: no discrepancy anywhere, and at least 36 children of 18-100 months
    assert ("verdict: SYNTHETIC | PHANTOM | VA20: not passed - 3 number(s) equal to the whole months or to neither "
            "(none may be); 2 child(ren) of 18-100 months by their dates (36 needed)") in out
    for raw in ("Kovalenko", "Bondar", "1980", "2014", "2024", "2026", "Y1", "M3", "N5", "S8", str(tmp_path)):
        assert raw not in out
    assert cli.main(["age-units", str(tmp_path / "Kovalenko_777001")]) == 2         # review m8: no path shown
    assert "Kovalenko" not in capsys.readouterr().out


def test_age_units_stops_without_showing_what_failed(tmp_path, monkeypatch, capsys):
    from dentalct import age_units

    def broken(src, params=None):
        raise OSError(f"{src}/Kovalenko_777001/IM0001.dcm: unreadable")       # the counts and the zips never come

    monkeypatch.setattr(age_units, "check_export", broken)
    capsys.readouterr()
    assert cli.main(["age-units", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert "age-units stopped: OSError" in out and "Kovalenko" not in out and str(tmp_path) not in out


def test_age_units_counts_a_child_once_and_leaves_out_exports_de_identified_elsewhere(tmp_path, small_raw, capsys):
    """Review m2, m3 (09.11): a child's studies linked by the PatientID (spaces and case aside) or by the name with
    the birth date are one patient; a study of an export de-identified elsewhere is not counted (said apart)."""
    exp = tmp_path / "export"
    for case, pid, name in (("A1", "abc7", "Petrenko^Ivan"), ("A2", "ABC 7", ""), ("A3", "", "PETRENKO Ivan"),
                            ("B1", "x9", "Shevchenko^Olha")):
        write_dicom_series(small_raw, exp / case, patient_id=pid, patient_name=name, birth_date="20240310",
                           patient_age="2", study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    write_dicom_series(small_raw, exp / "D1", patient_id="d1", birth_date="20240310", patient_age="2",
                       study_date="20260310", extra_phi={"SoftwareVersions": "VA20", "PatientIdentityRemoved": "YES"})
    capsys.readouterr()
    assert cli.main(["age-units", str(exp)]) == 0
    out = capsys.readouterr().out
    assert "children of 18-100 months 2 patient(s), 4 stud(ies)" in out and "with neither a patient ID" not in out
    assert "1 stud(ies) of exports de-identified elsewhere" in out and "not counted" in out
    for raw in ("Petrenko", "PETRENKO", "Shevchenko", "abc7", "x9"):
        assert raw not in out


def test_age_units_judges_under_the_configuration_given(tmp_path, small_raw, capsys):
    """Review m4, CL8: the band and the number of children needed follow --config (both approved stricter here)."""
    cfg = _approved_config(tmp_path, dentition_adult_age_years=20, age_device_rule_min_children=72)
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "C1", patient_id="c1", birth_date="20240310", patient_age="24",
                       study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    capsys.readouterr()
    assert cli.main(["age-units", str(exp), "--config", str(cfg)]) == 0
    out = capsys.readouterr().out
    assert "children of 20-100 months 1 patient(s), 1 stud(ies)" in out
    assert "1 child(ren) of 20-100 months by their dates (72 needed)" in out


def test_age_units_takes_the_acquisition_date_and_names_children_without_a_patient_id(tmp_path, small_raw, capsys):
    """Without the study's date the series' or the acquisition's stands in, as for the anonymiser; a child of
    18-100 months without a patient ID is not counted as a child (a note); adults alone never pass."""
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "Y1", patient_id="Y1", birth_date="19800101", patient_age="46",
                       study_date="", extra_phi={"SoftwareVersions": "VA20", "AcquisitionDate": "20260310"})
    write_dicom_series(small_raw, exp / "C2", patient_id="", patient_name="", birth_date="20240310",
                       patient_age="2", study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    capsys.readouterr()
    assert cli.main(["age-units", str(exp)]) == 0
    out = capsys.readouterr().out
    assert "2 stud(ies) with a number without a unit, 2 of them with dates" in out
    assert "adults 1 stud(ies) (equal to the whole years 1" in out
    assert "children of 18-100 months 0 patient(s), 1 stud(ies)" in out
    assert ("1 stud(ies) of children of 18-100 months with neither a patient ID nor a name and birth date - not "
            "counted as children") in out
    assert "not passed - 0 child(ren) of 18-100 months by their dates (36 needed)" in out


def test_an_age_block_and_what_the_console_shows_of_a_noted_folder(tmp_path):
    """Review DA11, m7, m8: predict's verdict blocked by the age (also under an unknown one) - not where a known age
    let the image decide; a noted folder's control characters never start a console line; a linked fusion folder
    is not followed, and only this study's exact file names are taken."""
    from dentalct import doctor_age as DA

    assert DA._age_block({"blocked": True, "basis": ["age_under_adult"]})
    assert DA._age_block({"blocked": True, "basis": ["age_unknown", "mixed_signs"]})
    assert not DA._age_block({"blocked": True, "basis": ["adult", "mixed_signs"]})
    assert not DA._age_block({"blocked": False, "basis": ["age_under_adult"]})
    assert cli._shown("../out\nproblem: fake") == "../out?problem: fake"
    folder = tmp_path / "f"
    (folder / "fusion").mkdir(parents=True)
    for name in ("S_analysis.json", "S_x_analysis.json", "fusion/S_11_root.stl", "fusion/S_x_11_root.stl",
                 "fusion/S_fusion.json", "fusion/S_planner_scan_frame.json"):
        (folder / name).write_text("x", encoding="utf-8")
    assert sorted(p.name for p in DA.analysis_files(folder, "S")) == [
        "S_11_root.stl", "S_analysis.json", "S_fusion.json", "S_planner_scan_frame.json"]
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "S_11_root.stl").write_text("x", encoding="utf-8")
    shutil.rmtree(folder / "fusion")
    (folder / "fusion").symlink_to(outside, target_is_directory=True)
    assert [p.name for p in DA.analysis_files(folder, "S")] == ["S_analysis.json"]


def test_the_check_of_the_device_rule_needs_children_of_18_to_100_months_and_no_discrepancy():
    """The user's decision of 09.11.2026: the band of children whose months the rule would read as an adult's years
    (from dentition_adult_age_years to age_plausible_max_years, as months), at least age_device_rule_min_children of
    them, and no number of any group equal to the months or to neither."""
    from dentalct.age_units import GROUPS, _group, _group_of, verdict

    assert [_group_of(w, 18, 100) for w in ((1, 17), (1, 18), (8, 100), (8, 101), (17, 215), (18, 216))] == [
        "other_children", "band", "band", "other_children", "other_children", "adults"]

    def counts(children, birthdays=10, **off):
        c = {g: _group() for g in (*GROUPS, "birthday_since")}
        c["band"]["patients"] = [frozenset({("id", f"p{i}")}) for i in range(children)]
        c["birthday_since"]["with_dates"] = birthdays
        for g, n in off.items():
            c[g]["months"] = n
        return c

    assert verdict(counts(36)) == (True, [])
    assert verdict(counts(35))[0] is False
    assert verdict(counts(36, adults=1))[0] is False and verdict(counts(36, other_children=1))[0] is False
    passed, why = verdict(counts(36, birthdays=9))                  # the user's decision of 11.11.2026
    assert not passed and why == ["9 stud(ies) with a birthday between the study and the export (10 needed: the export "
                                  "date is the day age-units runs - a fresh export of an archive)"]
    p72 = {"age_device_rule_min_children": 72, "dentition_adult_age_years": 18, "age_plausible_max_years": 100,
           "age_device_rule_min_birthday_studies": 10}
    assert verdict(counts(72), p72)[0]
    assert verdict(counts(36), p72) == (False, ["36 child(ren) of 18-100 months by their dates (72 needed)"])


def test_the_rule_needs_its_switch_a_passed_check_its_record_and_pinned_strings(tmp_path):
    """Reviews AU1, AU2, AU4, m6: anything short of the whole rule - also a section that is not a mapping - is no
    rule; and the user's decision of 11.11.2026: the check is a record age-units --write wrote, named with its
    sha256 next to the profiles, and it passes only while its counts pass under the configuration in force - a larger
    minimum or other bounds end it by themselves."""
    from dentalct.age_units import record_problems, unitless_years
    from dentalct.params import load_params

    match, folder = dict(MATCH), str(tmp_path)
    rel, sha = _write_record(tmp_path, _record())
    rule = {"unitless_number_is_years": True, "unitless_check": {"result": "passed", "record": rel, "sha256": sha}}
    base = {"match": match, "patient_age": rule, "_dir": folder}
    assert unitless_years(base) and record_problems(base) == []
    check = rule["unitless_check"]
    for prof in ({**base, "patient_age": {**rule, "unitless_number_is_years": False}},
                 {**base, "patient_age": {**rule, "unitless_number_is_years": "true"}},
                 {**base, "patient_age": {**rule, "unitless_number_is_years": 1}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "result": "failed"}}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "result": "not_done"}}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "record": None}}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "record": "verify"}}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "sha256": None}}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "sha256": "0" * 64}}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "sha256": sha.upper()}}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "record": "../record.json"}}},
                 {**base, "patient_age": {**rule, "unitless_check": {**check, "record": str(tmp_path / rel)}}},
                 {"match": match, "patient_age": rule},                     # no folder: the record is not there
                 {**base, "patient_age": {**rule, "unitless_check": "passed"}},
                 {**base, "patient_age": "yes"},
                 {**base, "match": {**match, "software_versions": None}},
                 {**base, "match": {**match, "model": "verify"}},
                 {**base, "match": {**match, "manufacturer": ["SYNTHETIC"]}},
                 {**base, "match": "SYNTHETIC"}, {"patient_age": rule, "_dir": folder}, None, "profile"):
        assert not unitless_years(prof), prof

    def judged(change, params=None):
        doc = _record()
        change(doc)
        name, digest = _write_record(tmp_path, doc, "age_units/changed.json")
        prof = {**base, "patient_age": {**rule, "unitless_check": {**check, "record": name, "sha256": digest}}}
        return unitless_years(prof, params), record_problems(prof, params)

    def at(path, value, *more):
        def change(doc):
            for p_, v_ in ((path, value), *zip(more[::2], more[1::2])):
                d = doc
                for k in p_[:-1]:
                    d = d[k]
                d[p_[-1]] = v_
        return change

    # each change keeps the record's counts adding up (review m4 refuses one whose counts do not)
    for change, why in ((at(("device", "software_versions"), "VA21"), "device strings are not the profile's"),
                        (at(("groups", "band", "patients"), 35), "35 child(ren) of 18-100 months (36 needed)"),
                        (at(("groups", "adults", "months"), 1, ("groups", "adults", "years"), 59),
                         "1 number(s) equal to the whole months or to neither"),
                        (at(("birthday_since_study", "neither"), 1, ("birthday_since_study", "years"), 9),
                         "1 number(s) equal to the whole months"),
                        (at(("limits", "dentition_adult_age_years"), 20), "other bounds than the ones in force"),
                        (at(("limits", "age_plausible_max_years"), 110), "other bounds than the ones in force"),
                        (at(("birthday_since_study", "studies"), 9, ("birthday_since_study", "years"), 9,
                            ("birthday_since_study", "patients"), 9), "9 stud(ies) with a birthday between"),
                        (at(("groups", "band", "patients"), "36"), "counts do not read"),
                        (at(("groups", "band", "patients"), True), "counts do not read"),
                        (at(("schema_version",), "ct_age_units_record.v0"), "not one age-units --write writes")):
        ok, problems = judged(change)
        assert not ok and any(why in x for x in problems), (why, problems)
    # the record holds no more once the minimum in force is larger (an approved, stricter value)
    cfg = tmp_path / "cfg72"
    shutil.copytree(CONFIGS, cfg)
    doc = yaml.safe_load((cfg / "thresholds.yaml").read_text(encoding="utf-8"))
    doc["parameters"]["age_device_rule_min_children"].update(value=72, status="approved", approved_by="dr-test",
                                                             approved_at="1970-01-02")
    (cfg / "thresholds.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    assert not unitless_years(base, load_params(cfg))
    assert record_problems(base, load_params(cfg)) == ["36 child(ren) of 18-100 months (72 needed)"]
    (tmp_path / "age_units" / "linked.json").symlink_to(tmp_path / rel)          # a link is not the record
    assert not unitless_years({**base, "patient_age": {**rule, "unitless_check": {**check, "record":
                                                                                    "age_units/linked.json"}}})


# ------------------------------------------------------------------------------------------ the dentition gate
def test_the_gate_reads_an_implausible_age_as_unreadable(ph):
    from dentalct.qa import dentition as DQ

    d = DQ.assess(ph.labels, "126Y", age_source="sidecar", age_status="known")
    assert d["blocked"] and d["basis"][0] == "age_implausible"
    assert not DQ.assess(ph.labels, "100Y", age_source="sidecar", age_status="known")["blocked"]
    for age in ("45", "45 years", "forty"):              # review S4: an age given that does not read as DICOM AS
        d = DQ.assess(ph.labels, age, age_source="sidecar", age_status="known")
        assert d["blocked"] and d["basis"][0] == "age_unreadable", age


def test_the_report_has_words_for_every_age_basis():
    """Review RE1: every age basis the gate gives reads in words in the report, and the doctor's age says so."""
    from dentalct import report

    for b in ("age_under_adult", "age_unknown", "age_implausible",
              *(f"age_{s}" for s in volmeta.BLOCKING_AGE_STATUSES)):
        assert b in report.BASIS_UK, b
    line = report.dentition_line({"type": "unknown", "basis": ["age_implausible"],
                                  "age": {"value": "126Y", "source": "sidecar", "status": "known"}})
    assert "неправдоподібний" in line and "age_implausible" not in line and "вказав лікар" not in line
    assert "вказав лікар" in report.dentition_line({"type": "unknown", "basis": ["age_under_adult"],
                                                    "age": {"value": "015Y", "source": "doctor", "status": "known"}})


def test_an_age_read_by_the_device_rule_still_meets_the_dates():
    """Recheck N7: the rule reads a number without a unit as years, and the dates still decide which side of the
    adult age the study is on - a bare 15 with an adult's dates, or a two-year-old's 24 months, is unreadable."""
    from types import SimpleNamespace

    def pc(**fields):
        c = volmeta.characteristics(SimpleNamespace(**fields), "20260310", unitless_years=True)
        return c["age"], c["age_status"], c["warnings"]

    assert pc(PatientBirthDate="19800101", PatientAge="15") == ("", "unreadable", [volmeta.AGE_CONFLICT])
    assert pc(PatientBirthDate="20240310", PatientAge="24") == ("", "unreadable", [volmeta.AGE_CONFLICT])
    assert pc(PatientBirthDate="19800101", PatientAge="46") == ("046Y", "known", [])
    assert pc(PatientAge="34") == ("034Y", "known", [volmeta.AGE_DEVICE_RULE])


def test_the_adult_age_parameter_sets_both_sides_of_a_conflict():
    """Review C6: the sides of the conflict and the bare number's boundary follow dentition_adult_age_years (here
    16 for the test; 18 in the package).  Born 2009-01-01, studied 2026-03-10: 17 years (206 months)."""
    from types import SimpleNamespace

    p16 = {"age_plausible_max_years": 100, "dentition_adult_age_years": 16}

    def pc(params, **fields):
        c = volmeta.characteristics(SimpleNamespace(**fields), "20260310", params=params)
        return c["age"], c["age_status"]

    assert pc(p16, PatientBirthDate="20090101", PatientAge="015Y") == ("", "unreadable")
    assert pc(None, PatientBirthDate="20090101", PatientAge="015Y") == ("206M", "known")
    assert pc(p16, PatientBirthDate="20090101", PatientAge="017Y") == ("206M", "known")   # both adults by 16
    assert pc(p16, PatientAge="17") == ("", "unreadable")
    assert pc(None, PatientAge="17") == ("017Y", "known")


# ------------------------------------------------------------------------------------------- the doctor's age
def _without_digests(rec: dict) -> dict:
    """A record without its random or hashed parts (a hex digest or event ID may hold "2026" by chance)."""
    return {k: v for k, v in rec.items() if k not in ("volume_sha256", "event", "derived")}


def _clinic_volume(tmp_path, ph, status="unreadable", age=None):
    from dentalct.io import image_info, write_image, write_json

    d = tmp_path / "in"
    d.mkdir(exist_ok=True)
    inp = d / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar(
        "ABCDEFGH_cbct", sex="F", age=age or "", days_from_anchor="0", tech={}, info=image_info(ph.raw()),
        age_source="header_patient_age" if age else None, age_status=status))
    return inp


def _fake_model(ph, monkeypatch):
    from dentalct import predict
    from dentalct.io import image_info

    class FakeModel:
        index_to_value = np.array(sorted({int(v) for v in np.unique(sitk.GetArrayFromImage(ph.labels))}),
                                  dtype=np.uint8)

    def fake_segment(img, model, roi=True, log=print, P=None):
        info = {"model": "model_ct.zip", "model_kind": "dentalct", "folds": ["0"], "model_sha256": "ab" * 32,
                "device": "cpu", "input": image_info(img), "warnings": [],
                "present": [int(v) for v in FakeModel.index_to_value if v]}
        return predict.SegResult(sitk.Image(ph.hu), sitk.Image(ph.labels), info)

    monkeypatch.setattr(predict, "segment", fake_segment)
    monkeypatch.setattr(cli, "_load_model", lambda a: FakeModel())


def test_the_doctor_s_age_never_overrides_a_header_age(tmp_path, ph):
    inp = _clinic_volume(tmp_path, ph, status="known", age="040Y")
    with pytest.raises(SystemExit, match="only for a study without one"):
        cli.main(["confirm-orientation", str(inp), "--by", "dr-test", "--age", "15Y"])
    assert not list(inp.parent.glob("*_age.json")) and not list(inp.parent.glob("*_orientation.json"))


@pytest.mark.parametrize("given, error", [("34", "with its unit"), ("15", "with its unit"),
                                          ("130Y", "under 100 years"), ("abc", "under 100"), ("", "empty")])
def test_the_doctor_s_age_must_read(tmp_path, ph, given, error):
    inp = _clinic_volume(tmp_path, ph)
    with pytest.raises(SystemExit, match=error):
        cli.main(["confirm-orientation", str(inp), "--by", "dr-test", "--age", given])
    assert not list(inp.parent.glob("*_age.json")) and not list(inp.parent.glob("*_orientation.json"))


@pytest.mark.parametrize("given, blocked, basis", [("15Y", True, "age_under_adult"), ("034Y", False, "adult")])
def test_the_doctor_s_age_decides_where_the_header_gives_none(tmp_path, ph, monkeypatch, given, blocked, basis):
    """An unreadable header age blocks; the doctor's age at the study (bound to the voxels, no date) decides
    instead: a child's still blocks (rule 3.6), an adult's lifts the age block - in predict and in analyze, which
    finds the record predict carried to its image."""
    from dentalct import doctor_age as DA

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph)
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test", "--age", given]) == 0
    rec = DA.read_record(inp)
    conf = json.loads((inp.parent / "ABCDEFGH_cbct_orientation.json").read_text(encoding="utf-8"))
    assert rec["age"] == ("015Y" if given == "15Y" else "034Y") and rec["event"] == conf["event"]
    assert "date" not in json.dumps(rec) and "2026" not in json.dumps(_without_digests(rec))
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    dent = seg["qa"]["dentition"]
    assert dent["blocked"] is blocked and dent["basis"][0] == basis and dent["age"]["source"] == "doctor"
    assert DA.holds_for(DA.read_record(out / "ABCDEFGH_cbct_image.nii.gz"), seg["provenance"]["inputs"]["image_sha256"])
    res = tmp_path / "res"
    cli.main(["analyze", "--image", str(out / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
              str(out / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(res), "--no-figures"])
    analysis = json.loads(next(res.glob("*_analysis.json")).read_text(encoding="utf-8"))
    assert analysis["qa"]["dentition"]["age"]["source"] == "doctor"
    assert analysis["qa"]["dentition"]["blocked"] is blocked
    rc = cli.main(["meshes", "--labels", str(out / "ABCDEFGH_cbct_labels.nii.gz"), "--image",
                   str(out / "ABCDEFGH_cbct_image.nii.gz"), "--out", str(tmp_path / "m")])
    assert rc == (2 if blocked else 0)                  # meshes finds the record predict carried (review ME1)


def test_the_doctor_s_age_holds_only_for_its_own_voxels(tmp_path, ph, monkeypatch):
    """A record copied next to another volume of the study (other voxels) gives no age: the unreadable age blocks."""
    from dentalct.io import write_image

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph)
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test", "--age", "034Y"]) == 0
    other = sitk.Image(ph.raw())
    arr = sitk.GetArrayFromImage(other)
    arr[0, 0, 0] += 1
    changed = sitk.GetImageFromArray(arr)
    changed.CopyInformation(other)
    write_image(changed, inp)                               # the volume changed after the doctor's look
    out = tmp_path / "out"
    cli.main(["predict", str(inp), "--model", "x", "--out", str(out)])
    dent = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["qa"]["dentition"]
    assert dent["blocked"] and dent["basis"][0] == "age_unreadable" and dent["age"]["source"] is None
    assert not (out / "ABCDEFGH_cbct_age.json").exists()
    # the same age for the new voxels: the stale record is not "kept" - the doctor replaces it
    from dentalct import doctor_age as DA
    from dentalct import provenance as PV
    from dentalct.io import read_image

    with pytest.raises(SystemExit, match="--replace-age"):
        cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "034Y"])
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "034Y", "--replace-age"]) == 0
    assert DA.holds_for(DA.read_record(inp), PV.image_digest(read_image(inp)), "ABCDEFGH_cbct")


def test_patient_age_takes_the_doctor_s_age_only_where_the_sidecar_has_none():
    """Reviews D1, D2: the doctor's age never overrides the sidecar's age, and where it decides its status is known."""
    known = {"patient": {"age": "040Y", "age_status": "known"}}
    unread = {"patient": {"age": None, "age_status": "unreadable"}}
    assert volmeta.patient_age(known, "015Y") == ("040Y", "sidecar", "known")
    assert volmeta.patient_age(unread, "015Y") == ("015Y", "doctor", "known")
    assert volmeta.patient_age(unread, "15") == (None, None, "unreadable")          # only a DICOM AS age
    assert volmeta.patient_age(unread, None) == (None, None, "unreadable")
    assert volmeta.patient_age(None, "034Y") == ("034Y", "doctor", "known")              # a phantom's, say
    unknown = {"patient": {"age": None, "age_status": "unknown"}}
    assert volmeta.patient_age(unknown, "015Y") == ("015Y", "doctor", "known")           # recheck N7 (DU2)
    # recheck N2: a clinic study without its sidecar - nothing shows whether its header had an age
    assert volmeta.patient_age(None, "034Y", clinic=True) == (None, None, volmeta.NO_SIDECAR)
    assert volmeta.patient_age(None, None, clinic=False) == (None, None, None)


def test_the_doctor_s_record_holds_only_when_whole():
    """Reviews HF2-HF6: the record holds for its study and voxels only, given by a doctor named by ID, at an event,
    with a DICOM AS age."""
    from dentalct import doctor_age as DA

    sha, sid = "a" * 64, "ABCDEFGH_cbct"
    rec = DA.record(sid, sha, "015Y", user="dr-test", role="doctor", event_id="e" * 32)
    assert DA.holds_for(rec, sha, sid) and DA.holds_for(rec, ["b" * 64, sha])
    assert DA.holds_for(DA.with_derived(rec, "c" * 64, "predict"), "c" * 64, sid)
    for broken in ({**rec, "schema_version": "ct_doctor_age.v0"}, {**rec, "volume_sha256": "b" * 64},
                   {**rec, "study_id": "ZZZZZZZZ_cbct"}, {**rec, "by": {"user": "dr-test", "role": "assistant"}},
                   {**rec, "by": {"user": "", "role": "doctor"}}, {**rec, "by": {"role": "doctor"}},
                   {**rec, "event": {"id": ""}}, {**rec, "event": {}}, {**rec, "age": "15"},
                   {**rec, "age": "fifteen"}, {**rec, "age": None},
                   # recheck N3: a field of the wrong type - no age, no crash
                   {**rec, "by": "dr-test"}, {**rec, "event": "e1"}, {**rec, "volume_sha256": [sha]},
                   {**rec, "age": 15}, {**rec, "by": {"user": 7, "role": "doctor"}}, "not a record", None):
        assert not DA.holds_for(broken, sha, sid), broken
    # a malformed list of derived volumes is no list: the record holds for its own volume only
    assert DA.holds_for({**rec, "derived": 5}, sha, sid) and not DA.holds_for({**rec, "derived": 5}, "c" * 64, sid)
    assert not DA.holds_for({**rec, "derived": [{"volume_sha256": ["c" * 64]}]}, "c" * 64, sid)
    assert DA.with_derived({**rec, "derived": [5, {"volume_sha256": ["x"]}]}, "c" * 64, "predict")["derived"] == [
        {"volume_sha256": "c" * 64, "by": "predict"}]


def test_a_recorded_age_changes_only_with_replace_age_and_then_predict_again(tmp_path, ph, monkeypatch, capsys):
    """Review S2: the same age again keeps the record; another age needs --replace-age (confirm-age, without a new
    orientation confirmation); the new age reaches predict's folder of the volume at once (the user's decision of
    09.11.2026), and predict made again carries it too."""
    from dentalct import doctor_age as DA

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph)
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test", "--age", "034Y"]) == 0
    first = DA.read_record(inp)
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "34Y"]) == 0
    assert DA.read_record(inp) == first                                       # the same age: kept as it is
    with pytest.raises(SystemExit, match="--replace-age"):
        cli.main(["confirm-age", str(inp), "--by", "dr-other", "--age", "15Y"])
    assert DA.read_record(inp) == first
    out = tmp_path / "out"

    def predicted():
        assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
        seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
        return seg["qa"]["dentition"], DA.read_record(out / "ABCDEFGH_cbct_image.nii.gz")["age"]

    dent, carried = predicted()
    assert not dent["blocked"] and carried == "034Y"
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-other", "--age", "15Y", "--replace-age"]) == 0
    said = capsys.readouterr().out
    rec = DA.read_record(inp)
    assert rec["age"] == "015Y" and rec["by"]["user"] == "dr-other" and rec["event"] != first["event"]
    assert "date" not in json.dumps(rec) and "2026" not in json.dumps(_without_digests(rec))
    # the user's decision of 09.11.2026: the new age reaches predict's folder at once - a child's withdraws its
    # numbers there, as a late age does in analyze
    assert "the age reached 1 predict folder(s) of this volume; numbers withdrawn by rule 3.6 in 1" in said
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "unnumbered" and "doctor's new age" in seg["numbers_withdrawn"]
    assert DA.read_record(out / "ABCDEFGH_cbct_image.nii.gz")["age"] == "015Y"
    dent, carried = predicted()
    assert dent["blocked"] and dent["basis"][0] == "age_under_adult" and carried == "015Y"


@pytest.mark.parametrize("status", ["unknown", "unverified"])
def test_the_doctor_gives_the_age_of_an_unknown_or_unverified_study(tmp_path, ph, monkeypatch, status):
    """The user's text: the doctor's age "може дати вік і знімку зі статусом unknown"; for 'unverified' it lifts the
    block - a child's 15Y blocks by rule 3.6 again, with the doctor's age (recheck N7)."""
    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status=status)
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0
    out = tmp_path / "out"
    cli.main(["predict", str(inp), "--model", "x", "--out", str(out)])
    dent = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["qa"]["dentition"]
    assert dent["blocked"] and dent["basis"][0] == "age_under_adult" and dent["age"]["source"] == "doctor"


def test_predict_takes_no_record_of_another_study(tmp_path, ph, monkeypatch):
    """Recheck N7 (PR4): a record of these voxels named for another study gives no age."""
    from dentalct import doctor_age as DA
    from dentalct import provenance as PV
    from dentalct.io import read_image, write_json

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph)
    write_json(DA.record_path(inp), DA.record("ZZZZZZZZ_cbct", PV.image_digest(read_image(inp)), "034Y",
                                              user="dr-test", role="doctor", event_id="e" * 32))
    out = tmp_path / "out"
    cli.main(["predict", str(inp), "--model", "x", "--out", str(out)])
    dent = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["qa"]["dentition"]
    assert dent["blocked"] and dent["basis"][0] == "age_unreadable" and dent["age"]["source"] is None


def test_a_late_age_of_the_doctor_reaches_predict_s_folders(tmp_path, ph, monkeypatch, capsys):
    """The user's decision of 09.11.2026: predict notes its folders next to the volume (relative paths, with the
    configuration it ran under); the doctor's first age, given after predict of an 'unknown' study, reaches them as a
    late age reaches analyze - here given with a new orientation confirmation (confirm-orientation --age) - a child's
    withdraws predict's numbers there and the folder's analysis files of the study go (exact names: another study's
    stay, and so does the colour table of the folder while another study's numbered map is there - review m6, DA8); a
    folder that moved is named, with predict again as its remedy, and what lies elsewhere is said not to be updated
    (recheck S3).  A blocked analyze into a folder that holds an earlier numbered analysis of the study leaves no
    number there (recheck N9)."""
    from dentalct import doctor_age as DA
    from dentalct import labels as L
    from dentalct import provenance as PV
    from dentalct.io import read_image

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    a, b = tmp_path / "out_a", tmp_path / "out_b"
    for out in (a, b, a):                                   # a folder is noted once
        assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    noted = json.loads(DA.outputs_path(inp).read_text(encoding="utf-8"))
    assert noted == {"schema_version": "ct_predict_outputs.v1", "study_id": "ABCDEFGH_cbct",
                     "folders": [{"path": "../out_b", "config": None}, {"path": "../out_a", "config": None}]}
    seg = json.loads((a / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "fdi"                     # the age unknown: the image decided
    mine = ["ABCDEFGH_cbct_analysis.json", "ABCDEFGH_cbct_planner.json", "ABCDEFGH_cbct_report.html",
            "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", "fusion/ABCDEFGH_cbct_11_root.stl",
            "fusion/ABCDEFGH_cbct_fusion.json", f"meshes/ABCDEFGH_cbct_{L.label_name(11)}.stl"]
    theirs = ["ZZZZZZZZ_cbct_analysis.json", "ABCDEFGH_cbct_x_analysis.json", "fusion/ZZZZZZZZ_cbct_11_root.stl",
              f"meshes/ZZZZZZZZ_cbct_{L.label_name(11)}.stl", f"meshes/ABCDEFGH_cbct_x_{L.label_name(11)}.stl"]
    for name in mine + theirs:                              # an analysis made into the folder (as run does), meshes
        (a / name).parent.mkdir(exist_ok=True)
        (a / name).write_text("{}", encoding="utf-8")
    (a / "ZZZZZZZZ_cbct_segmentation.json").write_text(json.dumps({"mask_variant": "fdi"}), encoding="utf-8")
    colours = (a / "dentalct_colors.ctbl").read_text(encoding="utf-8")       # ...and another study numbered there
    rec = json.loads((a / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    rec["superseded_by"] = "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"      # numbered again from a scan (run)
    (a / "ABCDEFGH_cbct_segmentation.json").write_text(json.dumps(rec), encoding="utf-8")
    shutil.rmtree(b)                                        # moved away
    capsys.readouterr()
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0
    said = capsys.readouterr().out
    assert "the age reached 1 predict folder(s) of this volume; numbers withdrawn by rule 3.6 in 1" in said
    assert ("predict's folder not found (moved or deleted): ../out_b - if it was moved, run predict and analyze (or "
            "run) again there") in said
    assert "what lies elsewhere is not updated - copies of predict's folders: run predict and analyze (or run)" in said
    assert "[confirm-orientation] rule 3.6" in said and str(tmp_path) not in said
    seg = json.loads((a / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    dent = seg["qa"]["dentition"]
    assert seg["mask_variant"] == "unnumbered" and "doctor's new age" in seg["numbers_withdrawn"]
    assert "superseded_by" not in seg                       # it named a map that is gone (review m13)
    assert (dent["age"]["source"], dent["age"]["status"], dent["basis"][0]) == ("doctor", "known", "age_under_adult")
    rec = DA.read_record(a / "ABCDEFGH_cbct_image.nii.gz")      # the record for the folder's image ("derived")
    image_sha = PV.image_digest(read_image(a / "ABCDEFGH_cbct_image.nii.gz"))
    assert rec["age"] == "015Y" and {"volume_sha256": image_sha, "by": "predict"} in rec["derived"]
    assert not [n for n in mine if (a / n).exists()]
    assert all((a / n).exists() for n in theirs)
    assert (a / "dentalct_colors.ctbl").read_text(encoding="utf-8") == colours
    # analyze of the folder now: blocked by the doctor's age, nothing to withdraw any more; an earlier numbered
    # analysis of the study in its folder leaves nothing numbered (N9)
    res = tmp_path / "res"
    stale = ["ABCDEFGH_cbct_labels_scan_numbering.nii.gz", "fusion/ABCDEFGH_cbct_11_root.stl",
             f"meshes/ABCDEFGH_cbct_{L.label_name(11)}.stl"]
    for name in stale:
        (res / name).parent.mkdir(parents=True, exist_ok=True)
        (res / name).write_text("{}", encoding="utf-8")
    cli.main(["analyze", "--image", str(a / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
              str(a / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(res), "--no-figures"])
    analysis = json.loads(next(res.glob("*_analysis.json")).read_text(encoding="utf-8"))
    assert analysis["qa"]["dentition"]["blocked"] and analysis["qa"]["dentition"]["age"]["source"] == "doctor"
    assert not [n for n in stale if (res / n).exists()]
    renumbered = res / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"         # ...but never the label map analysed
    shutil.copy(a / "ABCDEFGH_cbct_labels.nii.gz", renumbered)
    cli.main(["analyze", "--image", str(a / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(renumbered), "--out",
              str(res), "--no-figures"])
    assert renumbered.exists()


def test_a_lifted_age_block_tells_to_predict_again_and_other_voxels_are_left(tmp_path, ph, monkeypatch, capsys):
    """A child's age replaced by an adult's: predict's folder keeps its block (stricter) and the console says to run
    predict again; a noted folder that holds the outputs of other voxels is not changed."""
    from dentalct import doctor_age as DA
    from dentalct.io import write_image

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph)
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0
    a = tmp_path / "out_a"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(a)]) == 0
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "018Y", "--replace-age"]) == 0
    said = capsys.readouterr().out                          # 18: the adult age itself (review DA13)
    assert "1 predict folder(s) were made under an age block this age may lift - run predict / run again there" in said
    assert DA.read_record(a / "ABCDEFGH_cbct_image.nii.gz")["age"] == "018Y"
    seg = json.loads((a / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "unnumbered" and "numbers_withdrawn" not in seg
    # other voxels under the same name: the folder of the earlier ones is left as it is
    arr = sitk.GetArrayFromImage(ph.raw())
    arr[0, 0, 0] += 1
    img = sitk.GetImageFromArray(arr)
    img.CopyInformation(ph.raw())
    write_image(img, inp)
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y", "--replace-age"]) == 0
    assert ("1 noted folder(s) hold the outputs of other voxels now - not changed: run predict again for this "
            "volume") in capsys.readouterr().out
    assert DA.read_record(a / "ABCDEFGH_cbct_image.nii.gz")["age"] == "018Y"


def test_a_folder_that_fails_is_named_and_the_same_age_again_finishes_the_rest(tmp_path, ph, monkeypatch, capsys):
    """Recheck S1: a predict folder that cannot take the age (here a directory where its record goes; a segmentation
    record that does not read) is named with the type of the error only, and the other folders are still reached;
    the same age given again keeps the record and finishes what the first command could not."""
    from dentalct import doctor_age as DA

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    a, b, c, d = (tmp_path / f"out_{x}" for x in "abcd")
    for out in (a, b, c, d):
        assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    (a / "ABCDEFGH_cbct_age.json").mkdir()                  # the record cannot be written there
    (c / "ABCDEFGH_cbct_segmentation.json").write_text("{not json", encoding="utf-8")
    rec = json.loads((d / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    rec["qa"] = "not a mapping"                             # a record of the wrong shape
    (d / "ABCDEFGH_cbct_segmentation.json").write_text(json.dumps(rec), encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"                      # review m7: a linked meshes folder is not followed
    elsewhere.mkdir()
    (elsewhere / "ABCDEFGH_cbct_tooth_11.stl").write_text("solid", encoding="utf-8")
    (b / "meshes").symlink_to(elsewhere, target_is_directory=True)

    def variant(folder):
        return json.loads((folder / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["mask_variant"]

    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 1      # not all went through
    said = capsys.readouterr().out
    assert "predict's folder could not be updated: ../out_a (IsADirectoryError)" in said
    assert "predict's folder could not be updated: ../out_c (JSONDecodeError)" in said
    assert "predict's folder could not be updated: ../out_d (AttributeError)" in said
    assert "the age reached 1 predict folder(s) of this volume; numbers withdrawn by rule 3.6 in 1" in said
    assert str(tmp_path) not in said and (variant(a), variant(b)) == ("fdi", "unnumbered")
    assert (elsewhere / "ABCDEFGH_cbct_tooth_11.stl").exists()
    (a / "ABCDEFGH_cbct_age.json").rmdir()
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 1      # c and d still fail
    said = capsys.readouterr().out
    assert "the age at the study 015Y is recorded for this volume already - kept" in said
    assert "the age reached 2 predict folder(s) of this volume; numbers withdrawn by rule 3.6 in 1" in said
    assert variant(a) == "unnumbered" and DA.read_record(a / "ABCDEFGH_cbct_image.nii.gz")["age"] == "015Y"


def test_a_failure_on_the_way_is_finished_by_the_same_age_again(tmp_path, ph, monkeypatch, capsys):
    """Recheck N1, N2, N3, S1d: whatever fails in a folder - an analysis file or a mesh that cannot be removed, a
    folder that cannot even be looked into - is named by the type of the error only, predict's record there stays as
    it was, and the same age again finishes it; a linked label map or colour table is replaced, never written
    through (the file elsewhere keeps what it had); anything else that escapes is one line without its text.  The
    doctor's records are refused next to predict's outputs (N6)."""
    from dentalct import doctor_age as DA

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    e, f, g, h = (tmp_path / f"out_{x}" for x in "efgh")
    for out in (e, f, g, h):
        assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    carried = (e / "ABCDEFGH_cbct_orientation.json").read_bytes()          # predict's copy of the confirmation
    for cmd in (["confirm-age", str(e / "ABCDEFGH_cbct_image.nii.gz"), "--by", "dr-test", "--age", "15Y"],
                ["confirm-orientation", str(e / "ABCDEFGH_cbct_labels.nii.gz"), "--by", "dr-test"]):
        with pytest.raises(SystemExit, match="an output of predict"):
            cli.main(cmd)
    assert not (e / "ABCDEFGH_cbct_age.json").exists()
    assert (e / "ABCDEFGH_cbct_orientation.json").read_bytes() == carried
    (e / "ABCDEFGH_cbct_planner.json").write_text("{}", encoding="utf-8")
    (g / "meshes").mkdir()
    (g / "meshes" / "ABCDEFGH_cbct_tooth_11.stl").write_text("solid", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    for name, kept in (("ABCDEFGH_cbct_labels.nii.gz", "kept_labels.nii.gz"), ("dentalct_colors.ctbl", "shared.ctbl")):
        (h / name).rename(outside / kept)
        (h / name).symlink_to(outside / kept)
    before = {n: (outside / n).read_bytes() for n in ("kept_labels.nii.gz", "shared.ctbl")}
    fail_once = {"out_e/ABCDEFGH_cbct_planner.json", "out_g/meshes/ABCDEFGH_cbct_tooth_11.stl"}
    real_unlink, real_is_file = Path.unlink, Path.is_file

    def unlink(self, *args, **kwargs):
        hit = next((k for k in fail_once if self.as_posix().endswith(k)), None)
        if hit:
            fail_once.discard(hit)
            raise PermissionError(13, "Permission denied")
        return real_unlink(self, *args, **kwargs)

    def is_file(self, *args, **kwargs):                     # a folder closed to this user (Python 3.13 raises)
        if "out_f" in self.parts:
            raise PermissionError(13, "Permission denied", str(self))
        return real_is_file(self, *args, **kwargs)

    def variant(folder):
        return json.loads((folder / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["mask_variant"]

    capsys.readouterr()
    with monkeypatch.context() as m:
        m.setattr(Path, "unlink", unlink)
        m.setattr(Path, "is_file", is_file)
        assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 1
    said = capsys.readouterr().out
    for x in "efg":
        assert f"predict's folder could not be updated: ../out_{x} (PermissionError)" in said
    assert "Traceback" not in said and str(tmp_path) not in said
    assert [variant(x) for x in (e, f, g, h)] == ["fdi", "fdi", "fdi", "unnumbered"]
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0
    said = capsys.readouterr().out
    assert "the age reached 4 predict folder(s) of this volume; numbers withdrawn by rule 3.6 in 3" in said
    assert [variant(x) for x in (e, f, g, h)] == ["unnumbered"] * 4
    assert not (e / "ABCDEFGH_cbct_planner.json").exists()
    assert not (g / "meshes" / "ABCDEFGH_cbct_tooth_11.stl").exists()
    assert {n: (outside / n).read_bytes() for n in before} == before
    assert not (h / "ABCDEFGH_cbct_labels.nii.gz").is_symlink() and not (h / "dentalct_colors.ctbl").is_symlink()
    assert not [q for q in tmp_path.rglob(".*") if q.is_file()]               # no temporary file left behind

    def broken(*args, **kwargs):
        raise RuntimeError(f"{tmp_path}/Kovalenko_777001/ABCDEFGH_cbct_image.nii.gz")

    monkeypatch.setattr(DA, "update_outputs", broken)
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 1
    said = capsys.readouterr().out
    assert "predict's folders of this volume could not be reached (RuntimeError" in said and "Kovalenko" not in said


def test_a_folder_without_predict_s_map_or_verdicts_still_takes_the_age(tmp_path, ph, monkeypatch, capsys):
    """Recheck N4: a folder whose label map is not there under predict's name (saved by another program as
    <ID>_labels.nrrd, say) gets the record for its image - an analysis there sees the doctor's age - and loses the
    study's analysis files to a minor's age, and predict's own record there its numbers (review 10 m5); N5: predict's record without its verdicts (edited by hand) does not
    keep the numbers - the map that holds them is withdrawn, without sides as nothing confirms them."""
    from dentalct import doctor_age as DA
    from dentalct.io import read_image, write_image

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    i, j = tmp_path / "out_i", tmp_path / "out_j"
    for out in (i, j):
        assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    write_image(read_image(i / "ABCDEFGH_cbct_labels.nii.gz"), i / "ABCDEFGH_cbct_labels.nrrd")
    (i / "ABCDEFGH_cbct_labels.nii.gz").unlink()
    (i / "ABCDEFGH_cbct_planner.json").write_text("{}", encoding="utf-8")
    rec = json.loads((j / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    rec.pop("qa")
    (j / "ABCDEFGH_cbct_segmentation.json").write_text(json.dumps(rec), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0
    said = capsys.readouterr().out
    assert "in ../out_i predict's label map is not there under its name: the age is recorded there" in said
    assert "the age reached 2 predict folder(s) of this volume; numbers withdrawn by rule 3.6 in 2" in said
    assert DA.read_record(i / "ABCDEFGH_cbct_image.nii.gz")["age"] == "015Y"
    assert not (i / "ABCDEFGH_cbct_planner.json").exists()
    # review 10 m5: predict's own record there loses its numbers too
    rec_i = json.loads((i / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert rec_i["mask_variant"] == "unnumbered" and rec_i["labels_not_found_at_withdrawal"] and "teeth" not in rec_i
    assert json.loads((j / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["mask_variant"] == \
        "unnumbered_unsided"
    res = tmp_path / "res"
    cli.main(["analyze", "--image", str(i / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
              str(i / "ABCDEFGH_cbct_labels.nrrd"), "--out", str(res), "--no-figures"])
    dent = json.loads(next(res.glob("*_analysis.json")).read_text(encoding="utf-8"))["qa"]["dentition"]
    assert dent["blocked"] and dent["age"]["source"] == "doctor"


def test_a_folder_is_judged_under_the_configuration_predict_ran_under(tmp_path, ph, monkeypatch, capsys):
    """Recheck S2: predict ran under a configuration whose adult age is 20 (approved, stricter); the doctor's 19Y,
    given without --config, is a minor's age there - predict's numbers in that folder are withdrawn, as analyze under
    that configuration would block them.  While that configuration is not where predict noted it, the folder is
    named and judged under this command's only."""
    from dentalct import doctor_age as DA

    _fake_model(ph, monkeypatch)
    cfg = _approved_config(tmp_path, "cfg20", dentition_adult_age_years=20)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out), "--config", str(cfg)]) == 0
    assert json.loads(DA.outputs_path(inp).read_text(encoding="utf-8"))["folders"] == [
        {"path": "../out", "config": "../cfg20"}]                       # relative, as the folders (recheck N7)

    def seg():
        return json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))

    listed = DA.outputs_path(inp).read_text(encoding="utf-8")
    assert listed.count('"../cfg20"') == 1
    DA.outputs_path(inp).write_text(listed.replace('"../cfg20"', "5"), encoding="utf-8")
    cfg.rename(tmp_path / "cfg20_moved")
    for _ in ("a configuration that is no path", "a configuration that moved"):
        capsys.readouterr()
        assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "19Y"]) == 0
        assert "../out was made under another configuration than this command's" in capsys.readouterr().out
        assert seg()["mask_variant"] == "fdi"               # 19 years: an adult's age by the package's configuration
        DA.outputs_path(inp).write_text(listed, encoding="utf-8")
    (tmp_path / "cfg20_moved").rename(cfg)
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "19Y"]) == 0
    said = capsys.readouterr().out
    assert "numbers withdrawn by rule 3.6 in 1" in said and "another configuration" not in said
    assert seg()["mask_variant"] == "unnumbered" and seg()["qa"]["dentition"]["basis"][0] == "age_under_adult"
    # the same age again: 19 years blocks under the folder's own configuration - no advice that it may lift (G2)
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "19Y"]) == 0
    assert "may lift" not in capsys.readouterr().out
    # a folder made under the package's configuration, the age given with the stricter one: a block of the
    # command's configuration holds too (S2b, S2e)
    pkg = tmp_path / "out_pkg"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(pkg)]) == 0
    assert json.loads((pkg / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["mask_variant"] == "fdi"
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "19Y", "--config", str(cfg)]) == 0
    assert "numbers withdrawn by rule 3.6 in 1" in capsys.readouterr().out
    assert json.loads((pkg / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["mask_variant"] == \
        "unnumbered"


@pytest.mark.parametrize("listed, said", [
    (None, "no list of predict's folders lies next to the volume"),
    ("{not json", "the list of predict's folders next to the volume does not read"),
    ({"schema_version": "ct_predict_outputs.v1", "study_id": "ZZZZZZZZ_cbct", "folders": [{"path": "../out"}]},
     "the list of predict's folders next to the volume is not this study's")])
def test_without_a_list_of_this_study_s_folders_the_console_says_so(tmp_path, ph, listed, said, capsys):
    """Recheck S3, DA1: the doctor's age - the first one too, with no folder to reach - always says that what lies
    elsewhere is not updated, and a list of predict's folders that is absent, does not read or is another study's
    reaches nothing and is said to (predict again there)."""
    from dentalct import doctor_age as DA

    inp = _clinic_volume(tmp_path, ph, status="unknown")
    if listed is not None:
        DA.outputs_path(inp).write_text(listed if isinstance(listed, str) else json.dumps(listed), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0
    out = capsys.readouterr().out
    assert said in out and "its folders are not updated: run predict again there" in out
    assert "what lies elsewhere is not updated" in out and "the age reached" not in out


def test_predict_says_when_it_writes_the_list_anew_and_notes_none_for_an_open_dataset(tmp_path, ph, monkeypatch,
                                                                                     capsys):
    """An earlier list next to the volume that does not read is said to be written anew (the folders it held are no
    longer reached); next to an open dataset's image predict notes no list (review m12)."""
    from dentalct import doctor_age as DA
    from dentalct.io import write_image

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    DA.outputs_path(inp).write_text("{not json", encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "out")]) == 0
    assert "it is written anew with this folder" in capsys.readouterr().out
    assert DA.read_outputs(inp, "ABCDEFGH_cbct") == ([{"path": "../out", "config": None}], "ok")
    pub = tmp_path / "pub"
    pub.mkdir()
    write_image(ph.raw(), pub / "P042.nii.gz")
    assert cli.main(["predict", str(pub / "P042.nii.gz"), "--model", "x", "--out", str(tmp_path / "out_pub"),
                     "--study-id", "pub:toothfairy3:P042"]) == 0
    assert (tmp_path / "out_pub").is_dir() and not list(pub.glob("*.json"))
    write_image(ph.raw(), pub / "phantom-test1.nii.gz")      # a phantom's: noted
    assert cli.main(["predict", str(pub / "phantom-test1.nii.gz"), "--model", "x", "--out",
                     str(tmp_path / "out_phantom")]) == 0
    assert DA.read_outputs(pub / "phantom-test1.nii.gz", "phantom:test1") == (
        [{"path": "../out_phantom", "config": None}], "ok")


def test_the_list_of_predict_s_folders_is_this_study_s_and_keeps_entries_with_a_path(tmp_path):
    """Reviews DA2, DA15: a list of another schema, or whose folders are not a list, is not this study's; entries
    that are not mappings with a path are left out."""
    from dentalct import doctor_age as DA

    img = tmp_path / "ABCDEFGH_cbct.nii.gz"
    assert DA.read_outputs(img, "ABCDEFGH_cbct") == ([], "absent")
    good = {"path": "../out", "config": None}
    doc = {"schema_version": "ct_predict_outputs.v1", "study_id": "ABCDEFGH_cbct",
           "folders": [5, "../x", {"path": ""}, {"path": "  "}, {"config": None}, {"path": 7}, good]}
    for listed, want in ((doc, ([good], "ok")), ({**doc, "schema_version": "ct_predict_outputs.v0"}, ([], "foreign")),
                         ({**doc, "folders": "../out"}, ([], "foreign")), ({**doc, "folders": None}, ([], "foreign")),
                         ([good], ([], "foreign"))):
        DA.outputs_path(img).write_text(json.dumps(listed), encoding="utf-8")
        assert DA.read_outputs(img, "ABCDEFGH_cbct") == want, listed
    assert DA.read_outputs(img, "ZZZZZZZZ_cbct") == ([], "foreign")
    DA.outputs_path(img).write_text("[" * 200000 + "]" * 200000, encoding="utf-8")     # recheck N1
    assert DA.read_outputs(img, "ABCDEFGH_cbct") == ([], "unreadable")


def test_an_edited_map_keeps_its_numbers_and_a_map_without_sides_has_none_to_withdraw(tmp_path, ph, monkeypatch,
                                                                                     capsys):
    """Recheck S4: a label map edited after predict (corrected in 3D Slicer, say) is not rewritten as predict's own:
    its record keeps predict's digest - the share guard still tells the edited map from predict's - its analysis
    files go and the folder is named; the user's decision of 11.11.2026: the edited map is the doctor's work and
    keeps its numbers, while predict's own files there (the tooth list of segmentation.json, the colour table, its
    meshes) lose theirs.  Review m1: predict's map of a study whose orientation nobody had confirmed has neither
    numbers nor sides - no age withdraws anything there, and its analysis files stay (a blocked analysis: review 10
    S1 removes only analysis files that may hold numbers)."""
    from dentalct import labels as L
    from dentalct import doctor_age as DA
    from dentalct import provenance as PV
    from dentalct.io import read_image, write_image

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    unsided, out = tmp_path / "out_unsided", tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(unsided)]) == 0
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0

    def seg(folder):
        return json.loads((folder / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))

    assert seg(unsided)["mask_variant"] == "unnumbered_unsided" and seg(out)["mask_variant"] == "fdi"
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "034Y"]) == 0
    said = capsys.readouterr().out
    assert "the age reached 2 predict folder(s) of this volume" in said and "rule 3.6" not in said
    predict_digest = seg(out)["provenance"]["inputs"]["labels_sha256"]
    labels = out / "ABCDEFGH_cbct_labels.nii.gz"
    edited = read_image(labels)
    arr = sitk.GetArrayFromImage(edited)
    arr[0, 0, 0] = 1 if arr[0, 0, 0] != 1 else 2
    corrected = sitk.GetImageFromArray(arr)
    corrected.CopyInformation(edited)
    write_image(corrected, labels)                          # corrected by hand after predict
    digest = PV.image_digest(read_image(labels))
    (out / "ABCDEFGH_cbct_analysis.json").write_text("{}", encoding="utf-8")         # may hold numbers
    (unsided / "ABCDEFGH_cbct_analysis.json").write_text(json.dumps({"blocked": {"reasons": ["orientation"]}}),
                                                         encoding="utf-8")       # what analyze writes there
    (out / "meshes").mkdir()
    (out / "meshes" / f"ABCDEFGH_cbct_{L.label_name(11)}.stl").write_text("solid", encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y", "--replace-age"]) == 0
    said = capsys.readouterr().out
    assert ("the label map in ../out was edited after predict: kept with its numbers (the doctor's work) - rule 3.6 "
            "blocks it with this age, nothing numbered comes from it; predict's own files there lose theirs") in said
    assert "the age reached 2 predict folder(s) of this volume" in said and "numbers withdrawn by rule" not in said
    rec = seg(out)
    assert rec["mask_variant"] == "unnumbered" and rec["labels_edited_after_predict"] is True
    assert "doctor's new age" in rec["numbers_withdrawn"] and "teeth" not in rec
    assert not any(L.numbered_values([v]) for v in rec["present"])
    assert rec["provenance"]["inputs"]["labels_sha256"] != digest           # predict's digest: the guard refuses
    assert rec["provenance"]["inputs"]["labels_sha256"] == predict_digest   # kept as predict wrote it (review R02)
    assert PV.image_digest(read_image(labels)) == digest and not (out / "ABCDEFGH_cbct_analysis.json").exists()
    assert L.numbered_values(np.unique(sitk.GetArrayFromImage(read_image(labels))))    # the doctor's map: as it was
    assert not list((out / "meshes").glob("*.stl"))
    ctbl = (out / "dentalct_colors.ctbl").read_text(encoding="utf-8").splitlines()
    assert not L.numbered_values([int(x.split()[0]) for x in ctbl if x and not x.startswith("#")])
    assert DA.read_record(out / "ABCDEFGH_cbct_image.nii.gz")["age"] == "015Y"
    assert seg(unsided)["mask_variant"] == "unnumbered_unsided" and "numbers_withdrawn" not in seg(unsided)
    assert (unsided / "ABCDEFGH_cbct_analysis.json").exists()


def test_predict_carries_the_doctor_s_record_only_when_its_age_decided(tmp_path, ph, monkeypatch):
    """Review S2: a record next to a volume whose sidecar gives the age (written by hand: the CLI refuses it) is
    not used, and predict does not carry it to its outputs."""
    from dentalct import doctor_age as DA
    from dentalct import provenance as PV
    from dentalct.io import read_image, write_json

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="known", age="040Y")
    write_json(DA.record_path(inp), DA.record("ABCDEFGH_cbct", PV.image_digest(read_image(inp)), "015Y",
                                              user="dr-test", role="doctor", event_id="e" * 32))
    out = tmp_path / "out"
    cli.main(["predict", str(inp), "--model", "x", "--out", str(out)])
    dent = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["qa"]["dentition"]
    assert dent["age"]["value"] == "040Y" and dent["age"]["source"] == "sidecar"
    assert not (out / "ABCDEFGH_cbct_age.json").exists()


def test_a_clinic_volume_without_its_sidecar_blocks_and_takes_no_doctor_s_age(tmp_path, ph, monkeypatch, capsys):
    """Review m10 and recheck N2: a clinic volume whose sidecar did not come along - nothing shows whether its header
    had an age - takes no doctor's age, and predict, analyze and meshes block its numbering as for a minor, whatever
    the image, until the sidecar is back (a phantom without one is judged by the image, as before)."""
    from dentalct.io import write_image

    _fake_model(ph, monkeypatch)
    d = tmp_path / "in"
    d.mkdir()
    inp = d / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    for cmd in (["confirm-age", str(inp), "--by", "dr-test", "--age", "34Y"],
                ["confirm-orientation", str(inp), "--by", "dr-test", "--age", "34Y"]):
        with pytest.raises(SystemExit, match="no anonymiser's sidecar"):
            cli.main(cmd)
    assert not list(d.glob("*_age.json")) and not list(d.glob("*_orientation.json"))
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    capsys.readouterr()
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    assert "no anonymiser's sidecar next to this clinic volume" in capsys.readouterr().out
    dent = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))["qa"]["dentition"]
    assert dent["blocked"] and dent["basis"][0] == "age_no_sidecar" and dent["age"]["status"] == volmeta.NO_SIDECAR
    res = tmp_path / "res"
    cli.main(["analyze", "--image", str(out / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
              str(out / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(res), "--no-figures"])
    analysis = json.loads(next(res.glob("*_analysis.json")).read_text(encoding="utf-8"))
    assert analysis["qa"]["dentition"]["blocked"] and analysis["qa"]["dentition"]["basis"][0] == "age_no_sidecar"
    report = next(res.glob("*_report.html")).read_text(encoding="utf-8")
    assert "немає бічного файлу знеособлювача" in report
    assert cli.main(["meshes", "--labels", str(out / "ABCDEFGH_cbct_labels.nii.gz"), "--image",
                     str(out / "ABCDEFGH_cbct_image.nii.gz"), "--out", str(tmp_path / "m")]) == 2
    # a numbered map of the volume (its orientation confirmed): meshes itself blocks it by rule 3.6
    write_image(ph.labels, d / "ABCDEFGH_cbct_labels.nii.gz")
    capsys.readouterr()
    assert cli.main(["meshes", "--labels", str(d / "ABCDEFGH_cbct_labels.nii.gz"), "--image", str(inp), "--out",
                     str(tmp_path / "m2")]) == 2
    assert "rule 3.6" in capsys.readouterr().out and not (tmp_path / "m2").exists()


# ------------------------------------------------------------------------------------- ct_volume.v2 -> v3
def _as_v2(share, file_of, statuses, warnings):
    """What 0.2.0.dev6-dev7 wrote: ct_volume.v2 with the age statuses of the earlier rules and their manifest
    warnings (the old texts)."""
    for case, f in file_of.items():
        p = share / f.replace(".nii.gz", ".json")
        doc = json.loads(p.read_text(encoding="utf-8"))
        age, status = statuses[case]
        doc["schema_version"] = "ct_volume.v2"
        doc["patient"].update(age=age, age_status=status, age_source="header_patient_age" if age else None)
        p.write_text(json.dumps(doc), encoding="utf-8")
    man = _rows(share / "manifest_cbct.csv")
    case_of = {f: c for c, f in file_of.items()}
    for r in (r for r in man if r["file"] in case_of):
        r["age"] = statuses[case_of[r["file"]]][0] or ""
        r["warnings"] = "; ".join(warnings[case_of[r["file"]]])
    _write(share / "manifest_cbct.csv", list(man[0]), man)


OLD_NO_UNIT = next(k for k, v in volmeta.OLD_AGE_WARNINGS.items() if v == volmeta.AGE_NO_UNIT)
OLD_UNREADABLE = next(k for k, v in volmeta.OLD_AGE_WARNINGS.items() if v == volmeta.AGE_UNREADABLE)
V2 = ({"N1": ("", "unknown"), "U2": ("", "unknown"), "P3": ("126Y", "known"), "A4": ("", "unreadable"),
       "K5": ("040Y", "known"), "M6": ("015Y", "known")},
      {"N1": [OLD_NO_UNIT, volmeta.AGE_UNKNOWN], "U2": [volmeta.AGE_UNKNOWN], "P3": [],
       "A4": [OLD_UNREADABLE, volmeta.AGE_UNKNOWN], "K5": [], "M6": [OLD_NO_UNIT, volmeta.MINOR_IN_YEARS]})
V2_CASES = {"N1": {"patient_age": "34"}, "U2": {}, "P3": {"birth_date": "19000101"}, "A4": {"patient_age": "abc"},
            "K5": {"birth_date": "19851231"}, "M6": {"patient_age": "15"}}


@pytest.mark.parametrize("export", [True, False])
def test_ct_volume_v2_is_refused_until_migrated_by_the_new_rules(tmp_path, small_raw, export, capsys):
    """v2 wrote 'unknown' for a number without a unit and a 126-year age from a placeholder date: every reader
    refuses v2, and the migration rewrites it - read again from the export when it is there, else from what the
    records say ('unknown' no longer tells no data from data that did not read: 'unverified')."""
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, V2_CASES)
    _as_v2(share, file_of, *V2)
    with pytest.raises(volmeta.OldSidecarError, match="ct_volume.v2"):
        volmeta.read_sidecar(share / file_of["N1"])
    with pytest.raises(Exception, match="migrate"):
        anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    if not export:
        shutil.rmtree(exp)
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv"), "--dry-run"]) == 0
    planned = capsys.readouterr().out                     # review m10: a dry run counts and words what it would do
    assert ("2 study(ies) would be unverified - they would block" in planned) is (not export)
    assert "- written as unverified" not in planned
    assert ("would be written as unverified" in planned) is (not export)
    assert _doc(share, file_of["K5"])["schema_version"] == "ct_volume.v2"
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    out = capsys.readouterr().out
    got = {c: _doc(share, f)["patient"]["age_status"] for c, f in file_of.items()}
    want = {"N1": "unreadable", "U2": "unknown" if export else "unverified", "P3": "unreadable", "A4": "unreadable",
            "K5": "known" if export else "unverified", "M6": "known"}
    assert got == want and all(_doc(share, f)["schema_version"] == volmeta.SCHEMA for f in file_of.values())
    assert _doc(share, file_of["P3"])["patient"]["age"] is None
    assert ("unverified" in out) is (not export)
    man = {r["file"]: r for r in _rows(share / "manifest_cbct.csv")}
    assert man[file_of["P3"]]["age"] == "" and man[file_of["K5"]]["age"] == ("040Y" if export else "")
    assert (volmeta.AGE_ADULT_UNVERIFIED in man[file_of["K5"]]["warnings"]) is (not export)
    assert ("2 study(ies) unverified" in out) is (not export)                  # U2 and K5 (09.11.2026)
    assert volmeta.AGE_NO_UNIT in man[file_of["N1"]]["warnings"] and OLD_NO_UNIT not in man[file_of["N1"]]["warnings"]
    assert (volmeta.AGE_UNVERIFIED in man[file_of["U2"]]["warnings"]) is (not export)
    assert volmeta.read_sidecar(share / file_of["N1"])["patient"]["age_status"] == "unreadable"
    # a minor's age from a number without a unit stays, as this version reads it (review S1)
    assert _doc(share, file_of["M6"])["patient"]["age"] == "015Y"
    assert man[file_of["M6"]]["age"] == "015Y"
    assert man[file_of["M6"]]["warnings"] == f"{volmeta.AGE_NO_UNIT}; {volmeta.MINOR_IN_YEARS}"


def test_without_the_export_the_adult_age_is_the_parameter_s():
    """Review MI6: with dentition_adult_age_years at 20, a 19-year-old's age is a minor's - kept known."""
    from dentalct.migrate import patient_without_export

    p20 = {"age_plausible_max_years": 100, "dentition_adult_age_years": 20}
    block, got = patient_without_export({"age": "019Y", "age_status": "known"}, None, p20)
    assert (block["age"], block["age_status"]) == ("019Y", "known")
    block, got = patient_without_export({"age": "020Y", "age_status": "known"}, None, p20)
    assert (block["age"], block["age_status"], got) == (None, "unverified", [volmeta.AGE_ADULT_UNVERIFIED])


@pytest.mark.parametrize("old, warnings, want", [
    (("015Y", "known"), ["OLD_NO_UNIT", "MINOR_IN_YEARS"], ("015Y", "known", ["AGE_NO_UNIT", "MINOR_IN_YEARS"])),
    (("015Y", "known"), ["AGE_NO_UNIT"], ("015Y", "known", ["AGE_NO_UNIT", "MINOR_IN_YEARS"])),
    (("015Y", "known"), [], ("015Y", "known", ["MINOR_IN_YEARS"])),
    (("200M", "known"), [], ("200M", "known", [])),
    (("040Y", "known"), [], (None, "unverified", ["AGE_ADULT_UNVERIFIED"])),         # 09.11.2026: not checked again
    (("018Y", "known"), [], (None, "unverified", ["AGE_ADULT_UNVERIFIED"])),
    (("215M", "known"), [], ("215M", "known", [])),
    (("034Y", "known"), ["AGE_NO_UNIT"], (None, "unreadable", ["AGE_NO_UNIT"])),      # from 18: years or months?
    (("126Y", "known"), [], (None, "unreadable", ["AGE_IMPLAUSIBLE"])),
    (("15", "known"), [], (None, "unreadable", ["AGE_UNREADABLE"])),
    ((None, "unreadable"), None, (None, "unreadable", ["AGE_UNREADABLE"])),
    ((None, "unknown"), ["OLD_UNREADABLE", "AGE_UNKNOWN"], (None, "unreadable", ["AGE_UNREADABLE"])),
    ((None, "unknown"), ["OLD_NO_UNIT", "AGE_UNKNOWN"], (None, "unreadable", ["AGE_NO_UNIT"])),
    ((None, "unknown"), ["AGE_UNKNOWN"], (None, "unverified", ["AGE_UNVERIFIED"])),
    ((None, "unknown"), None, (None, "unverified", ["AGE_UNVERIFIED"]))])
def test_without_the_export_migrate_keeps_only_what_a_record_says(old, warnings, want):
    """Reviews MI1 (now S1), MI3, MI10: a sidecar of an earlier format without its export - the age it kept, its
    status and the manifest row's warnings (the earlier texts read as this version's; None: no manifest row)."""
    from dentalct.migrate import patient_without_export

    texts = {"OLD_NO_UNIT": OLD_NO_UNIT, "OLD_UNREADABLE": OLD_UNREADABLE}
    row = None if warnings is None else {"warnings": "; ".join(texts.get(w) or getattr(volmeta, w) for w in warnings)}
    block, got = patient_without_export({"sex": "F", "age": old[0], "age_source": "header_patient_age" if old[0]
                                         else None, "age_status": old[1]}, row)
    assert (block["age"], block["age_status"], got) == (want[0], want[1], [getattr(volmeta, w) for w in want[2]])
    assert block["sex"] == "F" and (block["age_source"] is None) is (want[0] is None)


def test_migrate_reads_the_export_again_with_the_device_rule(tmp_path, small_raw):
    """Review AU10: the export read again under a device profile whose rule reads a number without a unit as years."""
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {
        "S1": {"patient_age": "34", "extra_phi": {"SoftwareVersions": "VA20"}}})
    assert _doc(share, file_of["S1"])["patient"]["age_status"] == "unreadable"      # the package's profiles: no rule
    _as_v2(share, file_of, {"S1": ("", "unknown")}, {"S1": [OLD_NO_UNIT, volmeta.AGE_UNKNOWN]})
    cfg = _profile_config(tmp_path)
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv"), "--config", str(cfg)]) == 0
    p = _doc(share, file_of["S1"])["patient"]
    assert (p["age"], p["age_source"], p["age_status"]) == ("034Y", "header_patient_age_device_rule", "known")
    row = _rows(share / "manifest_cbct.csv")[0]
    assert row["age"] == "034Y" and row["warnings"] == volmeta.AGE_DEVICE_RULE


@pytest.mark.parametrize("export, private", [(True, True), (False, True), (True, False)])
def test_migrate_reads_a_manifest_row_without_its_sidecar_again_or_names_it(tmp_path, small_raw, export, private,
                                                                             capsys):
    """Review m3: a manifest row whose sidecar is not in the folders given is read again from the export; without
    the export it is a problem, and the row gets the status of what it records itself (the earlier texts read as this
    version's); a row whose sidecar is of this version stays as it is."""
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {
        "N1": {"patient_age": "34"}, "K2": {"birth_date": "19851231"}, "C3": {"birth_date": "19800101"}})
    current = _doc(share, file_of["C3"])
    _as_v2(share, {c: file_of[c] for c in ("N1", "K2")}, {"N1": ("", "unknown"), "K2": ("040Y", "known")},
           {"N1": [OLD_NO_UNIT, volmeta.AGE_UNKNOWN], "K2": []})
    for c in ("N1", "K2"):
        (share / file_of[c].replace(".nii.gz", ".json")).unlink()     # their sidecars are not here: the manifest
    if not export:                                                     # is found by its earlier texts
        shutil.rmtree(exp)
    sid = {c: file_of[c].removesuffix(".nii.gz") for c in file_of}
    if not private:                                                    # recheck N6: N1's private row is gone too
        priv = _rows(clinic / "cbct_private.csv")
        _write(clinic / "cbct_private.csv", list(priv[0]), [r for r in priv if r["file"] != file_of["N1"]])
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == (0 if export and private else 1)
    out = capsys.readouterr().out
    man = {r["file"]: r for r in _rows(share / "manifest_cbct.csv")}
    assert man[file_of["N1"]]["warnings"] == volmeta.AGE_NO_UNIT and OLD_NO_UNIT not in man[file_of["N1"]]["warnings"]
    assert man[file_of["K2"]]["age"] == ("040Y" if export else "")             # an adult's age not checked again
    assert man[file_of["K2"]]["warnings"] == ("" if export else volmeta.AGE_ADULT_UNVERIFIED)
    assert (f"problem: {sid['N1']}: its sidecar is not in the folders given and its export is not there" in out) is \
        (not export)
    assert (f"problem: {sid['N1']}: its sidecar is not in the folders given and no private row names its export"
            in out) is (not private)
    assert (f"problem: {sid['K2']}: its sidecar is not in the folders given" in out) is (not export)
    assert ("1 study(ies) unverified" in out) is (not export)                  # K2 counted (review m10)
    assert f"{sid['C3']}:" not in out and "nothing of an earlier format" not in out
    assert _doc(share, file_of["C3"]) == current and man[file_of["C3"]]["age"] == "046Y"


def test_migrate_reads_an_export_de_identified_elsewhere_as_unverified(tmp_path, small_raw, monkeypatch, capsys):
    """Recheck N1: an export de-identified elsewhere (here by the browser anonymiser's markers) that a version before
    0.2.0.dev8 anonymised as 'unknown' becomes 'unverified' with a problem - also when the export is still there -
    since the anonymiser now refuses it (the user's decision: not taken, or at least unverified)."""
    from dentalct import anonymize as AN

    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "A1", patient_id="A1", birth_date=None, sex="", study_date="20260310",
                       extra_phi={"PatientIdentityRemoved": "YES", "DeidentificationMethod": "browser anonymizer"})
    share, clinic = tmp_path / "share", tmp_path / "clinic"
    with monkeypatch.context() as m:                     # as a version before the refusal anonymised it
        m.setattr(AN, "deidentified_elsewhere", lambda hdr: False)
        anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    file_of = {r["case"]: r["file"] for r in _rows(clinic / "cbct_private.csv")}
    _as_v2(share, file_of, {"A1": ("", "unknown")}, {"A1": [volmeta.AGE_UNKNOWN]})
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 1
    out = capsys.readouterr().out
    assert _doc(share, file_of["A1"])["patient"]["age_status"] == "unverified"
    assert _rows(share / "manifest_cbct.csv")[0]["warnings"] == volmeta.AGE_DEIDENTIFIED
    assert f"problem: {file_of['A1'].removesuffix('.nii.gz')}: its export was de-identified elsewhere" in out
    assert "1 study(ies) unverified" in out                                     # review MI3


@pytest.mark.parametrize("export", [True, False])
def test_migrate_rewrites_a_v2_manifest_without_earlier_texts(tmp_path, small_raw, export):
    """Recheck N7 (MI8): a v2 manifest whose rows carry no text of an earlier version is rewritten too - the
    placeholder's 126 years become no age, as in the sidecar."""
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"P3": {"birth_date": "19000101"},
                                                                    "K5": {"birth_date": "19851231"}})
    _as_v2(share, file_of, {"P3": ("126Y", "known"), "K5": ("040Y", "known")}, {"P3": [], "K5": []})
    if not export:
        shutil.rmtree(exp)
    cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")])
    man = {r["file"]: r for r in _rows(share / "manifest_cbct.csv")}
    assert man[file_of["P3"]]["age"] == "" and man[file_of["K5"]]["age"] == ("040Y" if export else "")
    assert (volmeta.AGE_BIRTH_IMPLAUSIBLE if export else volmeta.AGE_IMPLAUSIBLE) in man[file_of["P3"]]["warnings"]


def test_a_configuration_that_does_not_load_is_named(tmp_path, small_raw, capsys):
    """Review m12: anonymize and migrate say what is wrong with --config (it names configuration files only)."""
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"A1": {"birth_date": "19800101"}})
    for cmd in (["anonymize", str(exp), str(tmp_path / "share2"), "--mapping", str(tmp_path / "c2" / "ids.csv")],
                ["migrate", str(share), "--mapping", str(clinic / "ids.csv")]):
        capsys.readouterr()
        assert cli.main([*cmd, "--config", str(tmp_path / "nowhere")]) == 2
        assert "no thresholds.yaml there" in capsys.readouterr().out
