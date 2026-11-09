"""The age rules of 08.11.2026 (the user's decisions, evening): 'unknown' only without any age data, 'unreadable'
when the data give no unambiguous age (it blocks the numbering as a minor's age does), the plausible maximum of an
age, ct_volume.v3 and its migration, the doctor's age (confirm-orientation --age), the device rule for a PatientAge
without a unit, and the refusal of an export de-identified elsewhere.  All data are synthetic."""

import csv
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
    """The browser anonymiser removes the age, the sex and every date and writes Patient Identity Removed = YES:
    such an export is refused (its age would be 'unknown' and it would get no days); the original export of another
    case in the same run goes through."""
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
    rows = anonymize_cbct(exp, tmp_path / "share", tmp_path / "clinic" / "ids.csv", log=lines.append)
    assert len([r for r in rows if r.get("file")]) == 1
    errors = [ln for ln in lines if ln.startswith("[error]")]
    assert len(errors) == 4 and all("Patient Identity Removed = YES" in e and "original export" in e for e in errors)
    assert {r["case"] for r in _rows(tmp_path / "clinic" / "cbct_private.csv")} == {"B2"}


# ------------------------------------------------------------------------------- the device rule (unitless years)
def _profile_config(tmp_path, match=None, **patient_age):
    d = tmp_path / "configs"
    shutil.copytree(CONFIGS, d)
    p = d / "devices" / "sirona_axeos.yaml"
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    doc["match"] = match or {"manufacturer": "SYNTHETIC", "model": "PHANTOM", "software_versions": "VA20"}
    doc["patient_age"] = {"unitless_number_is_years": True,
                          "unitless_check": {"result": "passed", "record": "age-units of a test export: 3 of 3"},
                          **patient_age}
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
    for case, age, birth in (("Y1", "46", "19800101"), ("Y2", "46", "19791231"), ("M3", "554", "19800101"),
                             ("X4", "34", "19800101"), ("N5", "34", None), ("U6", "046Y", "19800101"),
                             ("C7", "24", "20240310"), ("S8", "2", "20240310"), ("P9", "34", "19000101")):
        write_dicom_series(small_raw, exp / case, patient_id=case, patient_name="Kovalenko^Olena", birth_date=birth,
                           patient_age=age, study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    shutil.make_archive(str(exp / "again"), "zip", exp / "Y1")
    (exp / "Kovalenko_broken.zip").write_bytes(b"not a zip")                  # recheck N5: said, not named
    capsys.readouterr()
    assert cli.main(["age-units", str(exp)]) == 0
    out = capsys.readouterr().out
    assert "note: 1 zip(s) did not read - their studies are not counted" in out
    assert ("SYNTHETIC | PHANTOM | VA20: 8 stud(ies) with a number without a unit, 6 of them with dates that give an "
            "age - adults 4 (equal to the whole years 2, to the whole months 1, neither 1); minors 2 (equal to the "
            "whole years 1, to the whole months 1, neither 0)") in out
    for raw in ("Kovalenko", "1980", "2024", "2026", "Y1", "M3", "N5", str(tmp_path)):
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


def test_age_units_says_when_no_minor_shows_how_the_device_writes_a_child_s_age(tmp_path, small_raw, capsys):
    """Without the study's date the series' or the acquisition's stands in, as for the anonymiser; no dated minor -
    a note."""
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "Y1", patient_id="Y1", birth_date="19800101", patient_age="46",
                       study_date="", extra_phi={"SoftwareVersions": "VA20", "AcquisitionDate": "20260310"})
    capsys.readouterr()
    assert cli.main(["age-units", str(exp)]) == 0
    out = capsys.readouterr().out
    assert "1 stud(ies) with a number without a unit, 1 of them with dates" in out
    assert "adults 1 (equal to the whole years 1" in out and "no minor among the dated studies" in out


def test_the_rule_needs_its_switch_a_passed_check_its_record_and_pinned_strings():
    """Reviews AU1, AU2, AU4, m6: anything short of the whole rule - also a section that is not a mapping - is no
    rule."""
    from dentalct.age_units import unitless_years

    match = {"manufacturer": "SYNTHETIC", "model": "PHANTOM", "software_versions": "VA20"}
    rule = {"unitless_number_is_years": True, "unitless_check": {"result": "passed", "record": "3 of 3"}}
    assert unitless_years({"match": match, "patient_age": rule})
    check = rule["unitless_check"]
    for prof in ({"match": match, "patient_age": {**rule, "unitless_number_is_years": False}},
                 {"match": match, "patient_age": {**rule, "unitless_number_is_years": "true"}},
                 {"match": match, "patient_age": {**rule, "unitless_number_is_years": 1}},
                 {"match": match, "patient_age": {**rule, "unitless_check": {**check, "result": "failed"}}},
                 {"match": match, "patient_age": {**rule, "unitless_check": {**check, "result": "not_done"}}},
                 {"match": match, "patient_age": {**rule, "unitless_check": {**check, "record": None}}},
                 {"match": match, "patient_age": {**rule, "unitless_check": {**check, "record": "verify"}}},
                 {"match": match, "patient_age": {**rule, "unitless_check": "passed"}},
                 {"match": match, "patient_age": "yes"},
                 {"match": {**match, "software_versions": None}, "patient_age": rule},
                 {"match": {**match, "model": "verify"}, "patient_age": rule},
                 {"match": {**match, "manufacturer": ["SYNTHETIC"]}, "patient_age": rule},
                 {"match": "SYNTHETIC", "patient_age": rule}, {"patient_age": rule}, None, "profile"):
        assert not unitless_years(prof), prof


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

    def fake_segment(img, model, roi=True, log=print):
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
    assert not any(k in json.dumps(rec) for k in ("date", "2026"))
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
    orientation confirmation), which says that predict / run must be made again - and once it is, its outputs carry
    the new age."""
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
    assert "run predict / run again" in capsys.readouterr().out
    rec = DA.read_record(inp)
    assert rec["age"] == "015Y" and rec["by"]["user"] == "dr-other" and rec["event"] != first["event"]
    assert not any(k in json.dumps(rec) for k in ("date", "2026"))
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
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    out = capsys.readouterr().out
    got = {c: _doc(share, f)["patient"]["age_status"] for c, f in file_of.items()}
    want = {"N1": "unreadable", "U2": "unknown" if export else "unverified", "P3": "unreadable", "A4": "unreadable",
            "K5": "known", "M6": "known"}
    assert got == want and all(_doc(share, f)["schema_version"] == volmeta.SCHEMA for f in file_of.values())
    assert _doc(share, file_of["P3"])["patient"]["age"] is None
    assert ("unverified" in out) is (not export)
    man = {r["file"]: r for r in _rows(share / "manifest_cbct.csv")}
    assert man[file_of["P3"]]["age"] == "" and man[file_of["K5"]]["age"] == "040Y"
    assert volmeta.AGE_NO_UNIT in man[file_of["N1"]]["warnings"] and OLD_NO_UNIT not in man[file_of["N1"]]["warnings"]
    assert (volmeta.AGE_UNVERIFIED in man[file_of["U2"]]["warnings"]) is (not export)
    assert volmeta.read_sidecar(share / file_of["N1"])["patient"]["age_status"] == "unreadable"
    # a minor's age from a number without a unit stays, as this version reads it (review S1)
    assert _doc(share, file_of["M6"])["patient"]["age"] == "015Y"
    assert man[file_of["M6"]]["age"] == "015Y"
    assert man[file_of["M6"]]["warnings"] == f"{volmeta.AGE_NO_UNIT}; {volmeta.MINOR_IN_YEARS}"


@pytest.mark.parametrize("old, warnings, want", [
    (("015Y", "known"), ["OLD_NO_UNIT", "MINOR_IN_YEARS"], ("015Y", "known", ["AGE_NO_UNIT", "MINOR_IN_YEARS"])),
    (("015Y", "known"), ["AGE_NO_UNIT"], ("015Y", "known", ["AGE_NO_UNIT", "MINOR_IN_YEARS"])),
    (("015Y", "known"), [], ("015Y", "known", ["MINOR_IN_YEARS"])),
    (("200M", "known"), [], ("200M", "known", [])),
    (("040Y", "known"), [], ("040Y", "known", [])),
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
    assert man[file_of["K2"]]["age"] == "040Y" and man[file_of["K2"]]["warnings"] == ""
    assert (f"problem: {sid['N1']}: its sidecar is not in the folders given and its export is not there" in out) is \
        (not export)
    assert (f"problem: {sid['N1']}: its sidecar is not in the folders given and no private row names its export"
            in out) is (not private)
    assert (f"problem: {sid['K2']}: its sidecar is not in the folders given" in out) is (not export)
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
    assert man[file_of["P3"]]["age"] == "" and man[file_of["K5"]]["age"] == "040Y"
    assert (volmeta.AGE_BIRTH_IMPLAUSIBLE if export else volmeta.AGE_IMPLAUSIBLE) in man[file_of["P3"]]["warnings"]


def test_a_configuration_that_does_not_load_is_named(tmp_path, small_raw, capsys):
    """Review m12: anonymize and migrate say what is wrong with --config (it names configuration files only)."""
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"A1": {"birth_date": "19800101"}})
    for cmd in (["anonymize", str(exp), str(tmp_path / "share2"), "--mapping", str(tmp_path / "c2" / "ids.csv")],
                ["migrate", str(share), "--mapping", str(clinic / "ids.csv")]):
        capsys.readouterr()
        assert cli.main([*cmd, "--config", str(tmp_path / "nowhere")]) == 2
        assert "no thresholds.yaml there" in capsys.readouterr().out
