"""The user's answers of 12.11.2026 to the age rules: the studies whose PatientAge has its unit on a line of their own
in age-units - never toward a minimum, but a number of the export's age or of neither stops the rule; a device profile
that takes no PatientAge without a birth date as an age from the adult age on (the user's advice, for a device that
counts it at the export date); and the refusal in predict's folder comparing what predict, analyze and meshes take from
the sidecar for their decisions - the device strings too - and nothing else.  All data are synthetic."""

import ast
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml
from dentalct import cli, volmeta
from dentalct.synthetic import write_dicom_series
from test_age_rules import (
    CONFIGS,
    MATCH,
    _anonymise,
    _as_v2,
    _clinic_volume,
    _doc,
    _fake_model,
    _profile_config,
    _record,
    _rows,
    ph,
    small_raw,
)
from test_age_rules_11_11 import _hand_edit, _rule_config, _seg, _soft_config

__all__ = ["ph", "small_raw"]          # the fixtures, shared with test_age_rules
STEM = "ABCDEFGH_cbct"
VA20 = {"SoftwareVersions": "VA20"}
# PatientAge with its unit, studied on 10.03.2026 (or the date given) and exported on 01.01.2027: (birth date,
# PatientAge[, study date]); a case's patient is its first two characters
UNIT_CASES = {"U1": ("20080601", "017Y"),     # 17 at the study, 18 at the export: the study's age
              "U2": ("20080601", "018Y"),     # the same dates, the export's age
              "U3": ("19800101", "050Y"),     # 46 and 47: neither
              "U4": ("20240310", "024M"),     # 24 months at the study (33 at the export): a child of the band
              "U5": ("20240910", "1.5Y"),     # 18 months at the study: a fraction of a year as months
              "U6": ("20260217", "003W"),     # 21 days: three weeks
              "U7": ("19900115", "036Y"),     # 36 at both dates: it cannot show the date
              "U7b": ("19900115", "035Y", "20250310"),   # U7's patient a year before: 35 at the study, 36 at the export
              "U8": (None, "040Y"),           # no birth date: counted, not checked
              "U9": ("19000101", "040Y")}     # a placeholder birth date (126 years): counted, not checked
LINE = ("SYNTHETIC | PHANTOM | VA20: {n} stud(ies) with a unit (015Y, 180M) of its manufacturer and model, any "
        "software version - never toward a minimum: {d} of them with dates that give an age, {s} of these with another "
        "age at the export than at the study (only they show the date) - equal to the age at the study {a}, at the "
        "export {e}, neither {x}")


def _export(folder, raw, cases, unitless=True, versions=None, makers=None):
    """Two children of 18-100 months with a number without a unit (one with a birthday before the export), and the
    studies with a unit given (``versions``: a case's software version, VA20 otherwise; ``makers``: its
    manufacturer as the header writes it)."""
    if unitless:
        for case, (birth, age) in {"C1": ("20240310", "2"), "C2": ("20230101", "3")}.items():
            write_dicom_series(raw, folder / case, patient_id=case, patient_name=f"Kovalenko^{case}", birth_date=birth,
                               patient_age=age, study_date="20260310", extra_phi=VA20)
    for case, (birth, age, *date) in cases.items():
        write_dicom_series(raw, folder / case, patient_id=case[:2], patient_name=f"Kovalenko^{case[:2]}",
                           birth_date=birth, patient_age=age, study_date=(date or ["20260310"])[0],
                           manufacturer=(makers or {}).get(case, "SYNTHETIC"),
                           extra_phi={"SoftwareVersions": (versions or {}).get(case, "VA20")})


def _age_units(capsys, *args):
    capsys.readouterr()
    assert cli.main(["age-units", *[str(a) for a in args]]) == 0
    return capsys.readouterr().out


# ------------------------------------------------------------------------- 1: the studies with a unit, a line apart
def test_age_units_counts_the_studies_with_a_unit_apart_and_they_stop_the_rule(tmp_path, small_raw, monkeypatch,
                                                                                capsys):
    """Answer 1: a PatientAge with its unit is held, in its unit, against the age at the study and at the export; one
    of the export's age or of neither stops the rule (the verdict, the record, check-config), while those studies -
    children of 18-100 months among them - never count toward a minimum.  The console advises the profile's flag.
    Counts only in the record."""
    from dentalct import age_units
    from dentalct.params import check_config

    monkeypatch.setattr(age_units, "export_day", lambda: dt.date(2027, 1, 1))
    cfg = _soft_config(tmp_path, age_device_rule_min_children=2, age_device_rule_min_birthday_studies=1)
    exp = tmp_path / "export"
    _export(exp, small_raw, UNIT_CASES)
    out = _age_units(capsys, exp, "--config", cfg, "--write", tmp_path / "recs")
    assert LINE.format(n=10, d=8, s=7, a=6, e=1, x=1) in out
    assert "SYNTHETIC | PHANTOM | VA20: its PatientAge with a unit is not always the whole age at the study (1 at " \
           "the export date, 1 at neither)" in out and "patient_age.without_birth_date: unreadable" in out
    # the unitless part passes under these minimums: the studies with a unit alone stop it
    assert ("verdict: SYNTHETIC | PHANTOM | VA20: not passed - 2 PatientAge(s) with a unit not equal to the age at the "
            "study (1 equal to the age at the export, 1 to neither)") in out
    rec = next((tmp_path / "recs").iterdir())
    doc = json.loads(rec.read_text(encoding="utf-8"))
    assert doc["schema_version"] == "ct_age_units_record.v2"
    assert doc["with_a_unit"] == {"patients": 7, "studies": 8, "dates_differ": 7, "at_study": 6, "at_export": 1,
                                  "neither": 1}                 # patients, not studies: U7 twice
    assert doc["studies"] == {"number_without_a_unit": 2, "with_dates": 2, "with_a_unit": 10,
                              "deidentified_elsewhere": 0}
    assert doc["groups"]["band"]["patients"] == 2              # U4 and U5 are of the band, but have a unit
    assert doc["verdict"]["passed"] is False
    plain = json.dumps({k: v for k, v in doc.items() if k not in ("series_sha256", "limits")})
    for raw in ("Kovalenko", "U1", "U8", "C1", "2026", "2027", "2008", "1980", "1900", "017Y", "1.5Y", "003W"):
        assert raw not in plain, raw
    # a profile naming it: check-config refuses it, for that reason only
    prof_cfg = _profile_config(tmp_path / "p", record=doc)
    shutil.copy(cfg / "thresholds.yaml", prof_cfg / "thresholds.yaml")       # the same minimums
    errors = "; ".join(check_config(prof_cfg)[0])
    assert "2 PatientAge(s) with a unit not equal to the age at the study" in errors
    assert "child(ren)" not in errors and "birthday" not in errors
    # the same export without the export's age and neither: the check may be recorded as passed
    exp2 = tmp_path / "export2"
    _export(exp2, small_raw, {k: v for k, v in UNIT_CASES.items() if k not in ("U2", "U3")})
    out = _age_units(capsys, exp2, "--config", cfg, "--write", tmp_path / "recs2")
    assert "verdict: SYNTHETIC | PHANTOM | VA20: the check may be recorded as passed" in out
    assert "not always the whole age at the study" not in out
    # ... and they never help a minimum: three children and two birthday studies needed, the unitless part has two
    # and one, while the line with a unit has five patients, two of them of the band, and five studies whose dates
    # differ - in the verdict and in the record judged under that configuration
    strict = _soft_config(tmp_path / "s32", age_device_rule_min_children=3, age_device_rule_min_birthday_studies=2)
    out = _age_units(capsys, exp2, "--config", strict)
    assert "2 child(ren) of 18-100 months by their dates (3 needed)" in out
    assert "1 stud(ies) with a birthday between the study and the export (2 needed" in out
    good = json.loads(next((tmp_path / "recs2").iterdir()).read_text(encoding="utf-8"))
    assert good["verdict"]["passed"] is True and good["with_a_unit"] == {
        "patients": 5, "studies": 6, "dates_differ": 5, "at_study": 6, "at_export": 0, "neither": 0}
    judged = _profile_config(tmp_path / "p2", record=good)
    shutil.copy(strict / "thresholds.yaml", judged / "thresholds.yaml")
    errors = "; ".join(check_config(judged)[0])
    assert "2 child(ren) of 18-100 months (3 needed)" in errors
    assert "1 stud(ies) with a birthday between the study and the export (2 needed)" in errors
    # neither alone stops it too, and the console says so
    exp4 = tmp_path / "export4"
    _export(exp4, small_raw, {"U3": UNIT_CASES["U3"]})
    out = _age_units(capsys, exp4, "--config", cfg)
    assert "not passed - 1 PatientAge(s) with a unit not equal to the age at the study (0 equal to the age at the " \
           "export, 1 to neither)" in out
    assert "not always the whole age at the study (0 at the export date, 1 at neither)" in out
    # the line is the manufacturer's and model's: the export's age on another software version - the manufacturer
    # written in another case - stops the rule here
    exp5 = tmp_path / "export5"
    _export(exp5, small_raw, {"U2": UNIT_CASES["U2"]}, versions={"U2": "VA21"}, makers={"U2": "Synthetic"})
    out = _age_units(capsys, exp5, "--config", cfg)
    assert LINE.format(n=1, d=1, s=1, a=0, e=1, x=0) in out
    assert ("verdict: SYNTHETIC | PHANTOM | VA20: not passed - 1 PatientAge(s) with a unit not equal to the age at the "
            "study (1 equal to the age at the export, 0 to neither)") in out
    assert "verdict: Synthetic | PHANTOM | VA21: no number without a unit counted" in out
    # a device with no number without a unit: its line, no verdict and no record
    exp3 = tmp_path / "export3"
    _export(exp3, small_raw, {"U1": UNIT_CASES["U1"]}, unitless=False)
    out = _age_units(capsys, exp3, "--config", cfg, "--write", tmp_path / "recs3")
    assert LINE.format(n=1, d=1, s=1, a=1, e=0, x=0) in out and "no number without a unit counted" in out
    assert not (tmp_path / "recs3").exists() or not list((tmp_path / "recs3").iterdir())
    # a record of the earlier format holds no more: written again, it may
    old = _record()
    old["schema_version"] = "ct_age_units_record.v1"
    old.pop("with_a_unit")
    old["studies"].pop("with_a_unit")
    errors = "; ".join(check_config(_profile_config(tmp_path / "v1", record=old))[0])
    assert "the record is ct_age_units_record.v1, written before age-units counted the studies with a unit " \
           "(12.11.2026): run age-units --write again" in errors


def test_a_record_s_line_of_the_studies_with_a_unit_must_add_up(tmp_path):
    """Answer 1: a record whose line of the studies with a unit lacks a count or does not add up is not one
    age-units writes; one with a number of the export's age or of neither does not pass."""
    from dentalct.params import check_config

    good = _record()
    assert check_config(_profile_config(tmp_path / "ok", record=good))[0] == []

    def broken(change):
        doc = json.loads(json.dumps(good))
        change(doc)
        return doc

    cases = {"no line": lambda d: d.pop("with_a_unit"),
             "a count missing": lambda d: d["with_a_unit"].pop("dates_differ"),
             "a count that does not read": lambda d: d["with_a_unit"].update(at_study="4"),
             "numbers not adding up": lambda d: d["with_a_unit"].update(at_study=3),
             "patients over studies": lambda d: d["with_a_unit"].update(patients=5),
             "more showing the date than studies": lambda d: d["with_a_unit"].update(dates_differ=5),
             "the export's age without dates that differ": lambda d: d["with_a_unit"].update(
                 at_study=1, at_export=3, dates_differ=2),
             "more with dates than with a unit": lambda d: d["studies"].update(with_a_unit=3),
             "no count of the studies with a unit": lambda d: d["studies"].pop("with_a_unit"),
             "an extra study count": lambda d: d["studies"].update(by_hand=1)}
    for k, (name, change) in enumerate(cases.items()):
        errors = check_config(_profile_config(tmp_path / f"c{k}", record=broken(change)))[0]
        assert any("not as age-units --write writes it" in e for e in errors), (name, errors)
    for k, (at_export, neither) in enumerate(((1, 0), (0, 1))):
        doc = broken(lambda d, a=at_export, n=neither: d["with_a_unit"].update(at_study=4 - a - n, at_export=a,
                                                                                neither=n))
        errors = "; ".join(check_config(_profile_config(tmp_path / f"d{k}", record=doc))[0])
        assert f"1 PatientAge(s) with a unit not equal to the age at the study ({at_export} equal to the age at the " \
               f"export, {neither} to neither)" in errors, errors


# --------------------------------------------------------- 1, the advice: PatientAge without a birth date as no age
def _flag_config(tmp_path, value="unreadable", match=None, base=CONFIGS):
    """A copy of a configuration (the package's by default) whose Axeos profile matches the synthetic exports and
    takes no PatientAge without a birth date as an age from the adult age on."""
    d = tmp_path / "cfg_flag"
    shutil.copytree(base, d)
    p = d / "devices" / "sirona_axeos.yaml"
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    doc["match"] = dict(match or MATCH)
    doc["patient_age"]["without_birth_date"] = value
    p.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return d


FLAGGED = "devices/sirona_axeos.yaml: patient_age.without_birth_date: unreadable"


def test_a_device_profile_can_take_no_patient_age_without_a_birth_date_as_an_age(tmp_path, small_raw, monkeypatch):
    """The advice of 12.11.2026: patient_age.without_birth_date: unreadable - the anonymiser reads PatientAge without
    a birth date that reads as no age from the adult age on, for every export of the manufacturer and model whatever
    the software version, and says so once a run and in the manifest; a minor's stays a minor's (review S1); a study
    with its birth date keeps its age, another device keeps its PatientAge; a device-rule age is held the same way;
    check-config takes read or unreadable, a profile with only the flag, and not the flag with the rule."""
    from dentalct.age_units import age_needs_birth_date
    from dentalct.anonymize import anonymize_cbct
    from dentalct.params import check_config

    cfg = _flag_config(tmp_path)
    assert check_config(cfg)[0] == []
    lines = []
    exp = tmp_path / "export"
    cases = {"A1": {"patient_age": "040Y", "extra_phi": {"SoftwareVersions": "VA21"}},     # another version
             "A2": {"patient_age": "015Y", "extra_phi": VA20},                             # a minor's
             "A3": {"patient_age": "046Y", "birth_date": "19800101", "extra_phi": VA20},
             "A4": {"patient_age": "040Y", "model": "OTHER", "extra_phi": VA20},          # another device
             "A5": {"patient_age": "040Y", "birth_date": "12.03.1985", "extra_phi": VA20},  # a birth date not read
             "A6": {"patient_age": "15", "extra_phi": VA20},                               # a minor's without a unit
             "B17": {"patient_age": "017Y", "extra_phi": VA20},          # the adult age's boundary (recheck N1)
             "B18": {"patient_age": "018Y", "extra_phi": VA20},
             "B215": {"patient_age": "215M", "extra_phi": VA20},
             "B216": {"patient_age": "216M", "extra_phi": VA20}}
    for name, kw in cases.items():
        write_dicom_series(small_raw, exp / name, patient_id=name, **{"study_date": "20260310", "birth_date": None,
                                                                     **kw})
    anonymize_cbct(exp, tmp_path / "share", tmp_path / "clinic" / "ids.csv", log=lines.append, config=cfg)
    file_of = {r["case"]: r["file"] for r in _rows(tmp_path / "clinic" / "cbct_private.csv")}
    got = {c: (_doc(tmp_path / "share", f)["patient"]["age"], _doc(tmp_path / "share", f)["patient"]["age_status"])
           for c, f in file_of.items()}
    assert got == {"A1": (None, "unreadable"), "A2": ("015Y", "known"), "A3": ("046Y", "known"),
                   "A4": ("040Y", "known"), "A5": (None, "unreadable"), "A6": ("015Y", "known"),
                   "B17": ("017Y", "known"), "B18": (None, "unreadable"), "B215": ("215M", "known"),
                   "B216": (None, "unreadable")}
    warnings = {r["file"]: r["warnings"] for r in _rows(tmp_path / "share" / "manifest_cbct.csv")}
    assert warnings[file_of["A1"]] == volmeta.AGE_NEEDS_BIRTH_DATE
    assert warnings[file_of["A2"]] == volmeta.MINOR_IN_YEARS
    assert warnings[file_of["A5"]] == f"{volmeta.AGE_BIRTH_UNREADABLE}; {volmeta.AGE_NEEDS_BIRTH_DATE}"
    said = [ln for ln in lines if "PatientAge without a birth date reads as no age" in ln]
    assert said == [f"note: PatientAge without a birth date reads as no age from the adult age on ({FLAGGED}) - such "
                    "studies read as unreadable, and the doctor gives the age (confirm-age); under the adult age it "
                    "stays a minor's"]
    # under an adult age approved at 20 the boundary moves with it (recheck N1): 019Y a minor's, 020Y none
    adult20 = _flag_config(tmp_path / "a20", base=_soft_config(tmp_path / "a20", dentition_adult_age_years=20))
    exp20 = tmp_path / "export20"
    for name, age in {"T19": "019Y", "T20": "020Y"}.items():
        write_dicom_series(small_raw, exp20 / name, patient_id=name, birth_date=None, patient_age=age,
                           study_date="20260310", extra_phi=VA20)
    anonymize_cbct(exp20, tmp_path / "share20", tmp_path / "clinic20" / "ids.csv", log=lambda *a: None,
                   config=adult20)
    file_of20 = {r["case"]: r["file"] for r in _rows(tmp_path / "clinic20" / "cbct_private.csv")}
    assert {c: _doc(tmp_path / "share20", f)["patient"]["age_status"] for c, f in file_of20.items()} == {
        "T19": "known", "T20": "unreadable"}
    # a header without its model or its manufacturer: the device is not known, and a profile naming one holds it
    # (review S2; recheck N2) - an adult's none and said once, a minor's kept
    lines3 = []
    exp3 = tmp_path / "export3"
    for name, kw in {"D1": {"patient_age": "040Y", "model": ""}, "D2": {"patient_age": "045Y", "manufacturer": ""},
                     "D3": {"patient_age": "015Y", "model": ""}}.items():
        write_dicom_series(small_raw, exp3 / name, patient_id=name, birth_date=None, study_date="20260310",
                           extra_phi=VA20, **kw)
    anonymize_cbct(exp3, tmp_path / "share3", tmp_path / "clinic3" / "ids.csv", log=lines3.append, config=cfg)
    file_of3 = {r["case"]: r["file"] for r in _rows(tmp_path / "clinic3" / "cbct_private.csv")}
    assert {c: _doc(tmp_path / "share3", f)["patient"]["age_status"] for c, f in file_of3.items()} == {
        "D1": "unreadable", "D2": "unreadable", "D3": "known"}
    assert [ln for ln in lines3 if "PatientAge without a birth date reads as no age" in ln] == [
        "note: PatientAge without a birth date reads as no age from the adult age on (its device is not known, and "
        "devices/sirona_axeos.yaml takes no such PatientAge as an age) - such studies read as unreadable, and the "
        "doctor gives the age (confirm-age); under the adult age it stays a minor's"]
    # the share guard takes the new warning as the anonymiser's (review M39)
    from dentalct.deface import _WARNINGS

    assert _WARNINGS.match(f"{volmeta.AGE_BIRTH_UNREADABLE}; {volmeta.AGE_NEEDS_BIRTH_DATE}")

    def prof(value=..., match=None, file="x.yaml"):
        pa = {} if value is ... else {"without_birth_date": value}
        return {"_file": file, "match": dict(match or MATCH), "patient_age": pa}

    x = "devices/x.yaml: patient_age.without_birth_date: unreadable"
    # at run time any value but read flags (also null, which check-config refuses: review m1); absent or read does
    # not; the device by manufacturer and model whatever its version; every profile of the model is held, not only
    # the first (m5); a profile still at verify names no device; a device that is not known - a copy defaced while
    # the profiles named no strings - is flagged by a profile that names one (S2)
    assert age_needs_birth_date(MATCH, [prof("Unreadable")]) == x
    assert age_needs_birth_date(MATCH, [prof(None)]) == x
    assert age_needs_birth_date(MATCH, [prof("read"), prof()]) is None
    assert age_needs_birth_date({**MATCH, "software_versions": "VB10"}, [prof("unreadable")]) == x
    assert age_needs_birth_date(MATCH, [prof("read", file="a.yaml"), prof("unreadable")]) == x
    assert age_needs_birth_date(MATCH, [prof("unreadable"), prof("read", file="a.yaml")]) == x
    assert age_needs_birth_date(MATCH, [prof("unreadable", {"manufacturer": "verify", "model": "PHANTOM"})]) is None
    for unknown in ({**MATCH, "model": ""}, {"manufacturer": None, "model": None, "software_versions": None}, None):
        assert age_needs_birth_date(unknown, [prof("unreadable")]) == \
            "its device is not known, and devices/x.yaml takes no such PatientAge as an age"
        assert age_needs_birth_date(unknown, [prof("read")]) is None
        assert age_needs_birth_date(unknown, [prof("unreadable", {"manufacturer": "verify", "model": "x"})]) is None
    for value in ("maybe", None, True):
        errors = check_config(_flag_config(tmp_path / f"v{value}", value=value))[0]
        assert any("patient_age.without_birth_date must be read or unreadable" in e for e in errors), (value, errors)
    assert check_config(_flag_config(tmp_path / "read", value="read"))[0] == []
    # a profile with only the flag (another device's) passes; the flag with the rule switched on does not (m8, m10)
    third = _flag_config(tmp_path / "third")
    (third / "devices" / "third_device.yaml").write_text(yaml.safe_dump(
        {"schema_version": 1, "name": "third_device", "device": "a third device",
         "match": {"manufacturer": "OTHER", "model": "UNIT", "software_versions": "1"},
         "orientation": {"lr_header_verified": False, "lr_phantom_test": {"result": "not_done", "record": None,
                                                                          "export_path": "verify"}},
         "patient_age": {"without_birth_date": "unreadable"}}, sort_keys=False), encoding="utf-8")
    assert check_config(third)[0] == []
    # a key check-config does not know under patient_age (a misspelt flag would leave it off), or the flag outside
    # it, is refused (recheck N4)
    for k, (where, doc) in enumerate((("patient_age", {"without_birthdate": "unreadable"}),
                                      ("patient_age", {"unitless_number_is_year": True}),
                                      ("without_birth_date", "unreadable"))):
        bad = _flag_config(tmp_path / f"typo{k}")
        p = bad / "devices" / "third_device.yaml"
        p.write_text((third / "devices" / "third_device.yaml").read_text(encoding="utf-8"), encoding="utf-8")
        prof = yaml.safe_load(p.read_text(encoding="utf-8"))
        if where == "patient_age":
            prof["patient_age"] = doc
        else:
            prof[where] = doc
        p.write_text(yaml.safe_dump(prof, sort_keys=False), encoding="utf-8")
        errors = "; ".join(check_config(bad)[0])
        assert ("patient_age holds keys check-config does not know" in errors if where == "patient_age" else
                "without_birth_date belong(s) under patient_age" in errors), (k, errors)
    rule_cfg, _rec = _rule_config(tmp_path / "rule", small_raw, monkeypatch)
    both = _flag_config(tmp_path / "both", base=rule_cfg)
    errors = "; ".join(check_config(both)[0])
    assert "unitless_number_is_years with without_birth_date: unreadable" in errors and "switch one of them off" in \
        errors
    # at run time the two still meet (check-config is the user's to run): the flag holds a device-rule age from the
    # adult age on, a minor's stays a minor's (review M19)
    lines = []
    exp2 = tmp_path / "export2"
    for name, age in {"R1": "34", "R2": "15"}.items():
        write_dicom_series(small_raw, exp2 / name, patient_id=name, birth_date=None, patient_age=age,
                           study_date="20260310", extra_phi=VA20)
    anonymize_cbct(exp2, tmp_path / "share2", tmp_path / "clinic2" / "ids.csv", log=lines.append, config=both)
    file_of = {r["case"]: r["file"] for r in _rows(tmp_path / "clinic2" / "cbct_private.csv")}
    r1, r2 = (_doc(tmp_path / "share2", file_of[c])["patient"] for c in ("R1", "R2"))
    assert (r1["age"], r1["age_status"]) == (None, "unreadable")
    assert (r2["age"], r2["age_source"], r2["age_status"]) == ("015Y", "header_patient_age_device_rule", "known")


def test_the_profile_s_flag_holds_for_a_study_read_before_and_migrate_reads_the_export_by_it(tmp_path, small_raw, ph,
                                                                                           monkeypatch, capsys):
    """The advice of 12.11.2026, for what was anonymised before the profile said so: every run reads an adult's age
    from PatientAge without a birth date as none (predict blocks the numbering and says why), the doctor's age is then
    taken; a minor's stays a minor's (the doctor's age is not taken: review S1); a sidecar without device strings is
    held too (S2); migrate reading an earlier sidecar again from its export reads it by the flag."""
    from dentalct import age_units
    from dentalct.params import load_params

    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"B1": {"patient_age": "040Y", "extra_phi": VA20},
                                                                   "M1": {"patient_age": "040Y", "extra_phi": VA20},
                                                                   "M2": {"patient_age": "040Y", "model": "",
                                                                          "extra_phi": VA20}})
    b1 = _doc(share, file_of["B1"])["patient"]
    assert (b1["age"], b1["age_source"], b1["age_status"]) == ("040Y", "header_patient_age", "known")
    cfg = _flag_config(tmp_path)
    vol = share / file_of["B1"]
    sid = file_of["B1"].removesuffix(".nii.gz")
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test", "--config", str(cfg)]) == 0
    out = tmp_path / "out"
    capsys.readouterr()
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(out), "--config", str(cfg)]) == 0
    said = capsys.readouterr().out
    assert "the age of this study was read from PatientAge without a birth date, which is no age from the adult age " \
           f"on ({FLAGGED}): it reads as no age" in said
    seg = _seg(out, sid)
    assert seg["mask_variant"] == "unnumbered" and seg["qa"]["dentition"]["basis"][0] == "age_unreadable"
    # without the flag the same sidecar gives its age again
    out0 = tmp_path / "out0"
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(out0)]) == 0
    assert _seg(out0, sid)["mask_variant"] == "fdi"
    capsys.readouterr()
    assert cli.main(["confirm-age", str(vol), "--by", "dr-test", "--age", "40Y", "--config", str(cfg)]) == 0
    assert "it reads as no age, and the doctor's age is taken for it" in capsys.readouterr().out
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(out), "--config", str(cfg)]) == 0
    assert _seg(out, sid)["mask_variant"] == "fdi"
    # a minor's age from the header stays a minor's under the flag: the doctor's age is not taken for it (S1); and a
    # sidecar that names no device is held by the flag of a profile that names one (S2)
    (tmp_path / "s").mkdir()
    for age, kind in (("015Y", "minor"), ("040Y", "adult")):
        d = tmp_path / "s" / kind
        d.mkdir()
        inp = _clinic_volume(d, ph, status="known", age=age)             # no device strings in its sidecar
        assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test", "--config", str(cfg)]) == 0
        capsys.readouterr()
        assert cli.main(["predict", str(inp), "--model", "x", "--out", str(d / "out"), "--config", str(cfg)]) == 0
        said = capsys.readouterr().out
        assert _seg(d / "out", STEM)["mask_variant"] == "unnumbered"
        if kind == "minor":
            assert "reads as no age" not in said
            with pytest.raises(SystemExit, match="gives this study's age"):
                cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "40Y", "--config", str(cfg)])
        else:
            assert "which is no age from the adult age on (its device is not known, and devices/sirona_axeos.yaml " \
                   "takes no such PatientAge as an age)" in said
    # a device-rule age under the flag (the two together, as check-config would refuse): an adult's none, a minor's
    # kept - also while the rule holds (review M16, M18)
    rule_cfg, _rec = _rule_config(tmp_path / "rule", small_raw, monkeypatch)
    both = _flag_config(tmp_path / "both", base=rule_cfg)
    P = load_params(both)
    from dentalct.io import image_info

    def side(age):
        return volmeta.sidecar(STEM, sex="F", age=age, days_from_anchor="0", tech={
            "Manufacturer": "SYNTHETIC", "ManufacturerModelName": "PHANTOM", "SoftwareVersions": "VA20"},
            info=image_info(ph.raw()), age_source="header_patient_age_device_rule")

    now, why = age_units.effective_sidecar(side("034Y"), P, both)
    assert (now["patient"]["age"], now["patient"]["age_status"]) == (None, "unreadable") and FLAGGED in why
    now, why = age_units.effective_sidecar(side("015Y"), P, both)
    assert (now["patient"]["age"], now["patient"]["age_status"], why) == ("015Y", "known", None)
    assert age_units.effective_sidecar(side("034Y"), P, rule_cfg)[1] is None        # without the flag the rule reads

    def header(age):
        return {**side(age), "patient": {**side(age)["patient"], "age_source": "header_patient_age"}}

    # the boundary in every run (recheck N1): from the adult age in force on none, under it a minor's
    P0 = load_params(cfg)
    for age, status in (("017Y", "known"), ("018Y", "unreadable"), ("215M", "known"), ("216M", "unreadable")):
        assert age_units.effective_sidecar(header(age), P0, cfg)[0]["patient"]["age_status"] == status, age
    adult20 = _flag_config(tmp_path / "a20", base=_soft_config(tmp_path / "a20", dentition_adult_age_years=20))
    P20 = load_params(adult20)
    for age, status in (("019Y", "known"), ("020Y", "unreadable"), ("239M", "known"), ("240M", "unreadable")):
        assert age_units.effective_sidecar(header(age), P20, adult20)[0]["patient"]["age_status"] == status, age
    # an earlier sidecar read again from its export by migrate: the flag decides there too
    # (M2: an export without its model - the device is not known, and the profile naming one holds it: recheck N2)
    _as_v2(share, {c: file_of[c] for c in ("M1", "M2")}, {"M1": ("040Y", "known"), "M2": ("040Y", "known")},
           {"M1": [], "M2": []})
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv"), "--config", str(cfg)]) == 0
    warnings = {r["file"]: r["warnings"] for r in _rows(share / "manifest_cbct.csv")}
    for c in ("M1", "M2"):
        m = _doc(share, file_of[c])["patient"]
        assert (m["age"], m["age_status"]) == (None, "unreadable"), c
        assert volmeta.AGE_NEEDS_BIRTH_DATE in warnings[file_of[c]], c


def test_migrate_takes_a_defaced_copy_s_age_only_where_nothing_else_of_the_study_is_found(tmp_path, small_raw, ph,
                                                                                         monkeypatch, capsys):
    """Recheck 12.11 N3: deface cuts the device strings no profile names, so under the flag a defaced copy may read as
    no age where the study's own sidecar reads one.  migrate takes the sidecar next to the volume, then predict's
    copies, and the defaced copy only where nothing else of the study is among the folders given - and says so; a
    defaced copy that differs is no "copy of predict's that differs", and predict's numbers stay."""
    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"O1": {
        "patient_age": "040Y", "manufacturer": "OTHERCO", "model": "MODEL9", "extra_phi": VA20}})
    cfg = _flag_config(tmp_path)                        # a profile names another device and sets the flag
    vol = share / file_of["O1"]
    sid = file_of["O1"].removesuffix(".nii.gz")
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test", "--config", str(cfg)]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(out), "--config", str(cfg)]) == 0
    assert _seg(out, sid)["mask_variant"] == "fdi"                     # its own device: the flag is not its
    shared = tmp_path / "shared"                                       # a defaced copy, its device strings cut
    shared.mkdir()
    shutil.copy(vol, shared / vol.name)
    doc = _doc(share, file_of["O1"])
    doc["device"] = {"manufacturer": None, "model": None, "software_versions": None}
    doc["deidentification"]["defaced"] = True
    (shared / f"{sid}.json").write_text(json.dumps(doc), encoding="utf-8")
    mapping = ["--mapping", str(clinic / "ids.csv"), "--config", str(cfg)]
    for folders in ((share, shared, out), (shared, out)):
        capsys.readouterr()
        assert cli.main(["migrate", *map(str, folders), *mapping]) == 0
        said = capsys.readouterr().out
        assert f"{sid}: predict's copies of its sidecar give another age" not in said
        assert f"{sid}: its age was read from PatientAge" not in said and "only its defaced copy" not in said
        assert _seg(out, sid)["mask_variant"] == "fdi"
    capsys.readouterr()
    assert cli.main(["migrate", str(shared), *mapping]) == 0
    said = capsys.readouterr().out
    assert f"{sid}: only its defaced copy is among the folders given - its age decides" in said
    assert f"{sid}: its age was read from PatientAge without a birth date, which is no age from the adult age on " \
           "(its device is not known" in said
    assert _seg(out, sid)["mask_variant"] == "fdi"


# ------------------------------------------------------- 2: the refusal compares the decision fields, device too
def _making_the_copy() -> bool:
    """Is the read inside io.write_json - predict writing the folder's copy of the sidecar, not a decision?"""
    f = sys._getframe(2)
    while f is not None:
        if f.f_code.co_name == "write_json" and f.f_globals.get("__name__") == "dentalct.io":
            return True
        f = f.f_back
    return False


class _Reads(dict):
    """A sidecar, or a block of it, that notes the keys a command reads by their path (``patient.age``); reading it
    whole - items(), keys(), values(), copy() - is noted as ``<path>*``, unless it is a file written (io.write_json:
    predict's copy of the sidecar).  A copy made with ``{**d}`` or ``dict(d)`` reads nothing here (the test wraps
    effective_sidecar's copy again; the scan below finds a key read by its name)."""

    def __init__(self, doc, seen, prefix=""):
        super().__init__(doc)
        self.seen, self.prefix = seen, prefix

    def _read(self, key, value):
        self.seen.add(f"{self.prefix}{key}")
        if isinstance(value, dict) and not isinstance(value, _Reads):
            return _Reads(value, self.seen, f"{self.prefix}{key}.")
        return value

    def __getitem__(self, key):
        return self._read(key, super().__getitem__(key))

    def get(self, key, default=None):
        return self._read(key, super().get(key, default))

    def __contains__(self, key):
        self.seen.add(f"{self.prefix}{key}")
        return super().__contains__(key)

    def _whole(self):
        if not _making_the_copy():
            self.seen.add(f"{self.prefix}*")

    def items(self):
        self._whole()
        return super().items()

    def keys(self):
        self._whole()
        return super().keys()

    def values(self):
        self._whole()
        return super().values()

    def copy(self):
        self._whole()
        return _Reads(super().copy(), self.seen, self.prefix)


def _paths(fields) -> set:
    return {p for field, keys in fields.items() for p in (field, *(f"{field}.{k}" for k in keys or ()))}


def test_the_compared_fields_are_the_ones_predict_analyze_and_meshes_read(tmp_path, small_raw, ph, monkeypatch):
    """Answer 2: the refusal compares what predict, analyze and meshes take from the sidecar for their decisions, and
    nothing else - the list against the fields and keys they read: predict, analyze (also renumbering from a scan),
    meshes (also on an edited map), with a profile naming the device, under the profile's flag and with a device-rule
    age, on a minor's age (blocked) and with the doctor's age; the sidecar's fields against the list and the ones none
    of them reads; and no module but the writers names a field or key outside the list, nor uses a constant of theirs
    that names one (review m4; recheck 12.11 N5)."""
    from dentalct import age_units
    from dentalct import doctor_age as DA
    from dentalct.deface import _SIDE_KEYS
    from dentalct.io import image_info, write_image, write_json
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    written = volmeta.sidecar(STEM, sex="F", age="046Y", days_from_anchor="0", tech={}, info=image_info(ph.raw()),
                              age_source="header_patient_age")
    assert set(DA.DECISION_FIELDS) | set(DA.OTHER_FIELDS) == set(written) == _SIDE_KEYS
    assert not set(DA.DECISION_FIELDS) & set(DA.OTHER_FIELDS)
    for field, keys in DA.DECISION_FIELDS.items():
        if keys is not None:
            assert set(keys) | set(DA.OTHER_KEYS[field]) == set(written[field]) and not set(keys) & set(
                DA.OTHER_KEYS[field]), field
    _fake_model(ph, monkeypatch)
    tech = {"Manufacturer": "SYNTHETIC", "ManufacturerModelName": "PHANTOM", "SoftwareVersions": "VA20"}
    named = _flag_config(tmp_path / "named", value="read")          # a profile naming the device: all strings read
    flagged = _flag_config(tmp_path / "flagged")
    rule_cfg, _rec = _rule_config(tmp_path / "rule", small_raw, monkeypatch)

    def volume(folder, age, source, status=None):
        folder.mkdir(parents=True)
        inp = folder / f"{STEM}.nii.gz"
        write_image(ph.raw(), inp)
        write_json(volmeta.sidecar_path(inp), volmeta.sidecar(STEM, sex="F", age=age, days_from_anchor="0", tech=tech,
                                                              info=image_info(ph.raw()), age_source=source,
                                                              age_status=status))
        assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
        return inp

    read = {}
    real, real_eff = volmeta.read_sidecar, age_units.effective_sidecar

    def run(name, args, code=0):
        seen = read.setdefault(name, set())

        def noting(path, foreign_ok=False):
            doc = real(path, foreign_ok=foreign_ok)
            return None if doc is None else _Reads(doc, seen)

        def effective(meta, *a, **k):
            now, why = real_eff(meta, *a, **k)
            if isinstance(meta, _Reads) and isinstance(now, dict) and not isinstance(now, _Reads):
                now = _Reads(now, meta.seen)               # its copy is read on: note that too
            return now, why

        with monkeypatch.context() as m:
            m.setattr(volmeta, "read_sidecar", noting)
            m.setattr(age_units, "effective_sidecar", effective)
            assert cli.main([str(a) for a in args]) == code

    inp = volume(tmp_path / "a", "046Y", "header_patient_age")
    out = tmp_path / "a" / "out"
    image, labels = out / f"{STEM}_image.nii.gz", out / f"{STEM}_labels.nii.gz"
    run("predict", ["predict", inp, "--model", "x", "--out", out, "--config", named])
    run("analyze", ["analyze", "--image", image, "--labels", labels, "--out", tmp_path / "res", "--no-figures",
                    "--config", named])
    write_ios_crowns(ios_crowns(ph), tmp_path / "scans", "ABCDEFGH")
    run("analyze --scan", ["analyze", "--image", image, "--labels", labels, "--out", tmp_path / "res_scan",
                           "--no-figures", "--renumber-from-scan", "--scan", tmp_path / "scans", "--config", named])
    run("meshes", ["meshes", "--labels", labels, "--image", image, "--out", tmp_path / "m", "--config", named])
    edited = tmp_path / "edited"
    edited.mkdir()
    for f in out.iterdir():
        if f.is_file():
            shutil.copy(f, edited / f.name)
    _hand_edit(edited / f"{STEM}_labels.nii.gz")
    run("meshes, an edited map", ["meshes", "--labels", edited / f"{STEM}_labels.nii.gz", "--image",
                                  edited / f"{STEM}_image.nii.gz", "--out", tmp_path / "m2", "--config", named])
    inp = volume(tmp_path / "f", "046Y", "header_patient_age")
    out = tmp_path / "f" / "out"
    run("predict, the flag", ["predict", inp, "--model", "x", "--out", out, "--config", flagged])
    run("analyze, the flag", ["analyze", "--image", out / f"{STEM}_image.nii.gz", "--labels",
                              out / f"{STEM}_labels.nii.gz", "--out", tmp_path / "res_f", "--no-figures",
                              "--config", flagged])          # an age that reads as none: a status that blocks
    inp = volume(tmp_path / "r", "034Y", "header_patient_age_device_rule")
    run("predict, the rule", ["predict", inp, "--model", "x", "--out", tmp_path / "r" / "out", "--config", rule_cfg])
    assert _seg(tmp_path / "r" / "out", STEM)["mask_variant"] == "fdi"        # the rule held: a read age
    inp = volume(tmp_path / "k", "015Y", "header_patient_age")                 # a minor's: blocked
    out = tmp_path / "k" / "out"
    run("predict, a minor", ["predict", inp, "--model", "x", "--out", out, "--config", named])
    run("analyze, a minor", ["analyze", "--image", out / f"{STEM}_image.nii.gz", "--labels",
                             out / f"{STEM}_labels.nii.gz", "--out", tmp_path / "res_k", "--no-figures",
                             "--config", named])
    run("meshes, a minor", ["meshes", "--labels", out / f"{STEM}_labels.nii.gz", "--image",
                            out / f"{STEM}_image.nii.gz", "--out", tmp_path / "m_k", "--config", named], code=2)
    inp = volume(tmp_path / "d", "", None, status="unknown")                   # the doctor's age
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "40Y", "--config", str(named)]) == 0
    out = tmp_path / "d" / "out"
    run("predict, the doctor's age", ["predict", inp, "--model", "x", "--out", out, "--config", named])
    assert _seg(out, STEM)["mask_variant"] == "fdi"
    run("analyze, the doctor's age", ["analyze", "--image", out / f"{STEM}_image.nii.gz", "--labels",
                                      out / f"{STEM}_labels.nii.gz", "--out", tmp_path / "res_d", "--no-figures",
                                      "--config", named])
    allowed = _paths(DA.DECISION_FIELDS)
    assert all(seen <= allowed for seen in read.values()), {k: v - allowed for k, v in read.items()}
    assert set().union(*read.values()) == allowed, allowed - set().union(*read.values())
    # and on the paths none of these runs takes: no module names a field or key outside the list but the anonymiser,
    # migrate and deface, which read the days, the sex and the de-identification of their own, and volmeta's writer,
    # readers and characteristics (schema_version aside: every record of the package has one) - nor uses a constant
    # of those modules that names one (migrate.NEW_DAYS, say)
    src = Path(DA.__file__).resolve().parent
    others = (set(DA.OTHER_FIELDS) - {"schema_version"}) | {k for keys in DA.OTHER_KEYS.values() for k in keys}
    whole = {"anonymize.py", "migrate.py", "deface.py"}
    functions = {"volmeta.py": {"sidecar", "read_sidecar", "marked", "characteristics"}}
    constants = set()                                   # the writers' names for those fields and keys
    for rel in sorted(whole) + ["volmeta.py"]:
        for n in ast.parse((src / rel).read_text(encoding="utf-8")).body:
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and n.value.value in others:
                constants |= {t.id for t in n.targets if isinstance(t, ast.Name)}
    found = []
    for f in sorted(src.rglob("*.py")):
        rel = f.relative_to(src).as_posix()
        if rel in whole:
            continue
        tree = ast.parse(f.read_text(encoding="utf-8"))
        skip = set()
        for n in ast.walk(tree):
            if (isinstance(n, ast.FunctionDef) and n.name in functions.get(rel, ())) or (
                    isinstance(n, ast.Assign) and any(getattr(t, "id", None) in ("DECISION_FIELDS", "OTHER_FIELDS",
                                                                                   "OTHER_KEYS") for t in n.targets)):
                skip |= {id(c) for c in ast.walk(n)}
        found += [f"{rel}:{n.lineno} {n.value}" for n in ast.walk(tree) if isinstance(n, ast.Constant) and
                  isinstance(n.value, str) and n.value in others and id(n) not in skip]
        found += [f"{rel}:{n.lineno} {getattr(n, 'attr', None) or n.name}" for n in ast.walk(tree)
                  if (isinstance(n, ast.Attribute) and n.attr in constants) or
                  (isinstance(n, ast.alias) and n.name in constants)]
    assert not found, found


def test_other_device_strings_refuse_predict_s_folder_and_the_other_fields_do_not(tmp_path, ph, monkeypatch):
    """Answer 2: a sidecar of the volume whose device strings changed after predict (a new export after a software
    update) refuses analyze and meshes in predict's folder, as another age or another study does, and says which; the
    fields and keys no decision of theirs takes - the days, the acquisition, the geometry, the version mark, the
    de-identification text, the sex - and the spaces and case of the device strings do not (review m2, m3)."""
    from dentalct import doctor_age as DA
    from dentalct.io import image_info, write_image, write_json

    _fake_model(ph, monkeypatch)
    d = tmp_path / "in"
    d.mkdir()
    inp = d / f"{STEM}.nii.gz"
    write_image(ph.raw(), inp)
    tech = {"Manufacturer": "SYNTHETIC", "ManufacturerModelName": "PHANTOM", "SoftwareVersions": "VA20"}
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar(STEM, sex="F", age="046Y", days_from_anchor="0", tech=tech,
                                                          info=image_info(ph.raw()), age_source="header_patient_age"))
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    side = volmeta.sidecar_path(inp)
    base = json.loads(side.read_text(encoding="utf-8"))
    analyze = ["analyze", "--image", str(out / f"{STEM}_image.nii.gz"), "--labels", str(out / f"{STEM}_labels.nii.gz"),
               "--out", str(tmp_path / "res"), "--no-figures"]
    meshes = ["meshes", "--labels", str(out / f"{STEM}_labels.nii.gz"), "--out", str(tmp_path / "m")]

    def sidecar(**change):
        doc = json.loads(json.dumps(base))
        for k, v in change.items():
            doc[k] = v
        side.write_text(json.dumps(doc), encoding="utf-8")

    sidecar(device={**base["device"], "software_versions": "VA21"})
    for args in (analyze, meshes):
        with pytest.raises(SystemExit, match="gives other device strings than its copy in this folder.*run predict "
                                             "here again") as ex:
            cli.main(args)
        assert str(tmp_path) not in str(ex.value)
    sidecar(device={**base["device"], "model": "PHANTOM 2"}, patient={**base["patient"], "age": "045Y"})
    with pytest.raises(SystemExit, match="gives another age and other device strings than its copy"):
        cli.main(analyze)
    sidecar(study_id="ZYXWVUTS_cbct")
    with pytest.raises(SystemExit, match="gives another study than its copy"):
        cli.main(analyze)
    sidecar(days_from_anchor=7, acquisition={"kvp": "90", "tube_current_ma": None, "exposure_time_ms": None},
            geometry={**base["geometry"], "fov_mm": [1, 2, 3]}, written_by="dental-ct 0.2.0.dev12",
            deidentification={**base["deidentification"], "profile": "another text"},
            patient={**base["patient"], "sex": "M"},
            device={"manufacturer": " synthetic", "model": "Phantom ", "software_versions": "va20"})
    assert cli.main(analyze) == 0
    assert cli.main(meshes) == 0
    # a copy that is gone, or does not read: refused, said as such
    (out / f"{STEM}.json").write_text("[", encoding="utf-8")
    state, why = DA.source_state(out / f"{STEM}_image.nii.gz", STEM)
    assert state == "differs" and "one of them is not there or does not read" in why
