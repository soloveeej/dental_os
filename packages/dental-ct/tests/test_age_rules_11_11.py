"""The user's answers of 11.11.2026 to the age rules: the record of a device rule's check written by age-units and
held by check-config and every run, the studies with a birthday between the study and the export, the version mark of
the sidecar and migrate reading an unmarked one again, migrate withdrawing predict's numbers where the age now
blocks, predict's folder noting its volume and analyze / meshes holding its copies against it, and a map edited
after predict kept while predict's own files lose their numbers.  All data are synthetic."""

import datetime as dt
import hashlib
import json
import re
import shutil
from importlib import metadata
from pathlib import Path

import numpy as np
import pytest
import SimpleITK as sitk
import yaml
from dentalct import cli, volmeta
from dentalct.synthetic import write_dicom_series
from test_age_rules import (
    CONFIGS,
    MATCH,
    OLD_NO_UNIT,
    _anonymise,
    _as_v2,
    _clinic_volume,
    _doc,
    _fake_model,
    _profile_config,
    ph,
    small_raw,
)

__all__ = ["ph", "small_raw"]          # the fixtures, shared with test_age_rules
STEM = "ABCDEFGH_cbct"


def _seg(folder, stem=STEM):
    return json.loads((Path(folder) / f"{stem}_segmentation.json").read_text(encoding="utf-8"))


def _soft_config(tmp_path, **values):
    """A copy of the package's configuration with these minimums approved softer (a test cites a validation row)."""
    d = tmp_path / "cfg_soft"
    shutil.copytree(CONFIGS, d)
    doc = yaml.safe_load((d / "thresholds.yaml").read_text(encoding="utf-8"))
    for k, v in values.items():
        doc["parameters"][k].update(value=v, status="approved", approved_by="dr-test", approved_at="1970-01-02",
                                    source="V-99 (a test configuration)")
    (d / "thresholds.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return d


# --------------------------------------------------------------------- 1, 6: the record of the check, birthdays
def test_age_units_writes_the_record_of_a_device_and_counts_birthdays_since_the_study(tmp_path, small_raw,
                                                                                      monkeypatch, capsys):
    """Answer 6: the export's date is the day age-units runs; the studies with a birthday between the study and the
    export are counted apart, a number of the years at the export is a discrepancy, and the verdict needs ten of
    them.  Answer 1: --write writes the record itself - counts, bounds, minimums, the digest of the thresholds and
    of the series, the version - no name, ID, UID or date; a profile naming it is refused by check-config while it
    does not pass."""
    from dentalct import age_units
    from dentalct.params import check_config, load_params

    monkeypatch.setattr(age_units, "export_day", lambda: dt.date(2027, 1, 1))
    exp = tmp_path / "export"
    cases = {"C1": ("20240310", "2"),      # 24 months: a child of the band; the next birthday after the export
             "C2": ("20230101", "3"),      # 38 months: the band; a birthday on the export day
             "O1": ("20150520", "10"),     # 129 months: another child; a birthday in May
             "B2": ("20000420", "26"),     # 25 at the study, 26 at the export: the export's years - a discrepancy
             "A1": ("19800101", "46")}     # an adult; a birthday on the export day
    for case, (birth, age) in cases.items():
        write_dicom_series(small_raw, exp / case, patient_id=case, patient_name=f"Kovalenko^{case}", birth_date=birth,
                           patient_age=age, study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    # C1's second study (review A06: patients, not studies): 26 months, no birthday before the export
    write_dicom_series(small_raw, exp / "C1b", patient_id="C1", patient_name="Kovalenko^C1", birth_date="20240310",
                       patient_age="2", study_date="20260601", extra_phi={"SoftwareVersions": "VA20"})
    capsys.readouterr()
    assert cli.main(["age-units", str(exp), "--write", str(tmp_path / "recs")]) == 0
    out = capsys.readouterr().out
    assert "the export's date is taken as today: run it on an export made today" in out
    assert "with a birthday between the study and the export 4 stud(ies) (equal to the whole years 3, to the whole " \
           "months 0, neither 1)" in out
    assert "1 number(s) equal to the whole months or to neither" in out
    assert "2 child(ren) of 18-100 months by their dates (36 needed)" in out
    assert "4 stud(ies) with a birthday between the study and the export (10 needed" in out
    files = list((tmp_path / "recs").iterdir())
    assert len(files) == 1 and re.fullmatch(r"age_units_synthetic_phantom_va20_[0-9a-f]{8}\.json", files[0].name)
    digest = hashlib.sha256(files[0].read_bytes()).hexdigest()
    assert f"record: SYNTHETIC | PHANTOM | VA20: {files[0].name}, sha256 {digest}" in out
    doc = json.loads(files[0].read_text(encoding="utf-8"))
    assert set(doc) == {"schema_version", "device", "groups", "birthday_since_study", "with_a_unit", "studies",
                        "limits", "dentalct_version", "series_sha256", "verdict"}
    assert doc["schema_version"] == "ct_age_units_record.v2" and doc["device"] == MATCH
    assert doc["groups"] == {"adults": {"patients": 2, "studies": 2, "years": 1, "months": 0, "neither": 1},
                             "band": {"patients": 2, "studies": 3, "years": 3, "months": 0, "neither": 0},
                             "other_children": {"patients": 1, "studies": 1, "years": 1, "months": 0, "neither": 0}}
    assert doc["birthday_since_study"] == {"patients": 4, "studies": 4, "years": 3, "months": 0, "neither": 1}
    assert doc["studies"] == {"number_without_a_unit": 6, "with_dates": 6, "with_a_unit": 0,
                              "deidentified_elsewhere": 0}
    assert doc["with_a_unit"] == {"patients": 0, "studies": 0, "dates_differ": 0, "at_study": 0, "at_export": 0,
                                  "neither": 0}
    import pydicom  # review A12: the digest of the series counted, their UIDs sorted

    uids = sorted({str(pydicom.dcmread(next(d.iterdir()), stop_before_pixels=True).SeriesInstanceUID)
                   for d in exp.iterdir()})
    assert doc["series_sha256"] == hashlib.sha256("\n".join(uids).encode()).hexdigest()
    assert doc["limits"] == {"dentition_adult_age_years": 18, "age_plausible_max_years": 100,
                             "age_device_rule_min_children": 36, "age_device_rule_min_birthday_studies": 10,
                             "thresholds_sha256": load_params().sha256}
    assert doc["dentalct_version"] == metadata.version("dental-ct")
    assert re.fullmatch(r"[0-9a-f]{64}", doc["series_sha256"]) and doc["verdict"]["passed"] is False
    plain = json.dumps({k: v for k, v in doc.items() if k not in ("series_sha256", "limits")})
    for raw in ("Kovalenko", "C1", "C2", "O1", "B2", "A1", "2026", "2027", "2024", "1980", "20260310", "1.2.",
                *uids):
        assert raw not in plain, raw
    # a profile naming this record: check-config refuses it, and says why
    cfg = _profile_config(tmp_path, record=doc)
    errors = "; ".join(check_config(cfg)[0])
    for why in ("2 child(ren) of 18-100 months (36 needed)",
                ("4 stud(ies) with a birthday between the study and the export (10 needed)"),
                "1 number(s) equal to the whole months or to neither"):
        assert why in errors, errors


def test_a_record_that_passes_turns_the_rule_on_and_a_larger_minimum_ends_it(tmp_path, small_raw, monkeypatch,
                                                                             capsys):
    """Answer 1, end to end: the record age-units --write wrote under a configuration whose minimums it meets turns
    the rule on - check-config passes and the anonymiser reads a number without a unit as years - and the same record
    under the package's larger minimums no longer does."""
    from dentalct import age_units
    from dentalct.age_units import record_problems, unitless_years
    from dentalct.params import check_config, load_params
    from dentalct.qa.orientation import load_profiles

    monkeypatch.setattr(age_units, "export_day", lambda: dt.date(2027, 1, 1))
    cfg = _soft_config(tmp_path, age_device_rule_min_children=2, age_device_rule_min_birthday_studies=1)
    exp = tmp_path / "check"
    for case, (birth, age) in {"C1": ("20240310", "2"), "C2": ("20230101", "3")}.items():
        write_dicom_series(small_raw, exp / case, patient_id=case, birth_date=birth, patient_age=age,
                           study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    capsys.readouterr()
    assert cli.main(["age-units", str(exp), "--config", str(cfg), "--write", str(cfg / "devices" / "age_units")]) == 0
    out = capsys.readouterr().out
    assert "verdict: SYNTHETIC | PHANTOM | VA20: the check may be recorded as passed" in out
    rec = next((cfg / "devices" / "age_units").iterdir())
    prof_path = cfg / "devices" / "sirona_axeos.yaml"
    prof = yaml.safe_load(prof_path.read_text(encoding="utf-8"))
    prof["match"] = MATCH
    prof["patient_age"] = {"unitless_number_is_years": True, "unitless_check": {
        "result": "passed", "record": f"age_units/{rec.name}", "sha256": hashlib.sha256(rec.read_bytes()).hexdigest()}}
    prof_path.write_text(yaml.safe_dump(prof, sort_keys=False), encoding="utf-8")
    assert check_config(cfg)[0] == []
    _exp, share, _clinic, file_of = _anonymise(tmp_path / "run", small_raw, {
        "S1": {"patient_age": "34", "extra_phi": {"SoftwareVersions": "VA20"}}}, config=cfg)
    p = _doc(share, file_of["S1"])["patient"]
    assert (p["age"], p["age_source"], p["age_status"]) == ("034Y", "header_patient_age_device_rule", "known")
    axeos = next(x for x in load_profiles(cfg) if x["_file"] == "sirona_axeos.yaml")
    assert unitless_years(axeos, load_params(cfg))
    assert not unitless_years(axeos, load_params())
    assert record_problems(axeos, load_params()) == [
        "2 child(ren) of 18-100 months (36 needed)",
        "1 stud(ies) with a birthday between the study and the export (10 needed)"]
    rec.write_text(rec.read_text(encoding="utf-8").replace('"patients": 2', '"patients": 3'), encoding="utf-8")
    assert not unitless_years(axeos, load_params(cfg))                  # edited by hand: its sha256 no longer holds
    assert "sha256 is not the one the profile names" in "; ".join(check_config(cfg)[0])


# ----------------------------------------------------------------------------- 2: the version mark of a sidecar
def test_the_sidecar_says_its_version_and_migrate_reads_an_unmarked_v3_again(tmp_path, small_raw, capsys):
    """Answer 2: the anonymiser writes which version wrote the sidecar; a ct_volume.v3 without that mark (written by
    0.2.0.dev8 or dev9) is read again as v2 is - from its export when it is there, else an adult's age becomes
    unverified - and marked; a marked one is left."""
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"K1": {"birth_date": "19800101"},
                                                                   "K2": {"birth_date": "19900101"}})
    mark = f"dental-ct {metadata.version('dental-ct')}"
    for f in file_of.values():
        p = share / f.replace(".nii.gz", ".json")
        doc = json.loads(p.read_text(encoding="utf-8"))
        assert doc["written_by"] == mark and volmeta.marked(doc)
        doc.pop("written_by")                               # as 0.2.0.dev8 and dev9 wrote it
        p.write_text(json.dumps(doc), encoding="utf-8")
    shutil.rmtree(exp / "K2")                               # K2's export is gone, K1's is there
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    out = capsys.readouterr().out
    k1, k2 = _doc(share, file_of["K1"]), _doc(share, file_of["K2"])
    assert k1["written_by"] == k2["written_by"] == mark
    assert (k1["patient"]["age"], k1["patient"]["age_status"]) == ("046Y", "known")       # read again
    assert (k2["patient"]["age"], k2["patient"]["age_status"]) == (None, "unverified")    # without its export
    assert "sidecar ct_volume.v3 without a version mark -> ct_volume.v3" in out and "1 study(ies) unverified" in out
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    assert "nothing of an earlier format in it" in capsys.readouterr().out
    assert not volmeta.marked({"written_by": "dental-ct unknown"})
    assert not volmeta.marked({"written_by": "dental-ct 0.2.0.dev10 (by hand)"})


def test_the_share_guard_refuses_a_sidecar_without_the_version_mark(tmp_path, ph):
    """Answer 2: a defaced share whose sidecar has no version mark goes through migrate first."""
    from dentalct.deface import guard_share
    from test_deface import _share

    share = _share(tmp_path, ph)
    assert guard_share(share) == []
    p = share / f"{STEM}.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    for mark in (None, "dental-ct 0.2.0.dev10 (by hand)"):
        if mark is None:
            doc.pop("written_by", None)
        else:
            doc["written_by"] = mark
        p.write_text(json.dumps(doc), encoding="utf-8")
        problems = guard_share(share)
        # the sidecar itself, and the volume whose sidecar no command reads until migrate (review S3)
        assert any(x.startswith(f"{STEM}.json: a sidecar without the version mark") for x in problems), problems
        assert any(x.startswith(f"{STEM}.nii.gz: ") and "without the version mark" in x for x in problems), problems


# ------------------------------------------------------------- 3, 7: migrate withdraws predict's numbers
def test_migrate_withdraws_predict_s_numbers_where_the_age_now_blocks(tmp_path, small_raw, ph, monkeypatch, capsys):
    """Answer 3: an adult's age that migrate leaves unverified withdraws predict's numbers in the study's folders -
    the ones among the folders given and the ones noted next to its volume; --dry-run says what it would change and
    changes nothing; a map edited after predict is kept with its numbers while predict's own files lose theirs
    (answer 7); a folder outside the folders given is said to need migrating too, and analyze there refuses its old
    copy of the sidecar (answer 4); a migration again changes nothing more."""
    from dentalct import labels as L
    from dentalct import provenance as PV
    from dentalct.io import read_image, write_image

    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"K1": {"birth_date": "19800101"}})
    f = file_of["K1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    inside, edited, outside = share / "cases" / sid, share / "cases" / "edited", tmp_path / "elsewhere" / sid
    for out in (inside, edited, outside):
        assert cli.main(["predict", str(vol), "--model", "x", "--out", str(out)]) == 0
        assert _seg(out, sid)["mask_variant"] == "fdi"
        (out / f"{sid}_planner.json").write_text("{}", encoding="utf-8")
    labels = edited / f"{sid}_labels.nii.gz"
    img = read_image(labels)
    arr = sitk.GetArrayFromImage(img)
    arr[0, 0, 0] = 1 if arr[0, 0, 0] != 1 else 2
    fixed = sitk.GetImageFromArray(arr)
    fixed.CopyInformation(img)
    write_image(fixed, labels)                              # corrected by hand after predict
    by_hand = PV.image_digest(read_image(labels))
    # what 0.2.0.dev6-dev7 wrote: the volume's sidecar and predict's copies of it among the folders given, as v2 with
    # the adult's age; its export is gone
    _as_v2(share, {"K1": f}, {"K1": ("046Y", "known")}, {"K1": []})
    for out in (inside, edited):
        p = out / f"{sid}.json"
        p.write_text((share / f"{sid}.json").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.rmtree(exp)
    migrate = ["migrate", str(share), "--mapping", str(clinic / "ids.csv")]
    capsys.readouterr()
    assert cli.main([*migrate, "--dry-run"]) == 0
    planned = capsys.readouterr().out
    assert (f"{sid}: its age (unverified) blocks the numbering - predict's numbers would be withdrawn in 3 predict "
            "folder(s), the study's numbered analysis files there would be removed") in planned
    assert f"{sid}: the label map in " in planned and "was edited after predict: would be kept with its numbers" in \
        planned
    assert f"{sid}: 1 predict folder(s) noted next to its volume lie outside the folders given" in planned
    for out in (inside, edited, outside):                   # a dry run changes nothing
        assert _seg(out, sid)["mask_variant"] == "fdi" and (out / f"{sid}_planner.json").exists()
    capsys.readouterr()
    assert cli.main(migrate) == 0
    said = capsys.readouterr().out
    assert f"{sid}: its age (unverified) blocks the numbering - predict's numbers withdrawn in 3 predict folder(s)" \
        in said and "[migrate] rule 3.6" in said
    assert "the doctor gives the age; predict's numbers withdrawn in 3 predict folder(s)" in said    # the summary
    for out in (inside, edited, outside):
        rec = _seg(out, sid)
        assert rec["mask_variant"] == "unnumbered" and "migration" in rec["numbers_withdrawn"]
        assert not (out / f"{sid}_planner.json").exists()
    assert _seg(edited, sid)["labels_edited_after_predict"] is True
    assert PV.image_digest(read_image(labels)) == by_hand                       # the doctor's map: as it was
    assert L.numbered_values(np.unique(sitk.GetArrayFromImage(read_image(labels))))
    for out in (inside, outside):
        assert not L.numbered_values(np.unique(sitk.GetArrayFromImage(read_image(out / f"{sid}_labels.nii.gz"))))
    with pytest.raises(SystemExit, match="gives another age than its copy in this folder.*run predict here again"):
        cli.main(["analyze", "--image", str(outside / f"{sid}_image.nii.gz"), "--labels",
                  str(outside / f"{sid}_labels.nii.gz"), "--out", str(tmp_path / "res"), "--no-figures"])
    capsys.readouterr()
    assert cli.main(migrate) == 0
    assert "blocks the numbering" not in capsys.readouterr().out


def test_migrate_withdraws_predict_s_numbers_where_the_export_now_gives_a_minor_s_age(tmp_path, small_raw, ph,
                                                                                      monkeypatch, capsys):
    """Answer 3 beyond unverified and unreadable: a sidecar of an earlier version without an age (a number without a
    unit under 18 was no age before 0.2.0.dev8), read again from its export, gives a minor's age - known, and it
    blocks the numbering - so predict's numbers go from the study's folder as well; the console names no age."""
    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"M1": {"patient_age": "15"}})
    f = file_of["M1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert _doc(share, f)["patient"]["age"] == "015Y"
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    side = share / f"{sid}.json"
    doc = json.loads(side.read_text(encoding="utf-8"))
    doc["patient"].update(age=None, age_source=None, age_status="unknown")      # predict ran without the age
    side.write_text(json.dumps(doc), encoding="utf-8")
    out = share / "cases" / sid
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(out)]) == 0
    assert _seg(out, sid)["mask_variant"] == "fdi"
    (out / f"{sid}_planner.json").write_text("{}", encoding="utf-8")
    # what 0.2.0.dev6-dev7 wrote: v2 without the age, its copy in predict's folder; the export is still there
    _as_v2(share, {"M1": f}, {"M1": (None, "unknown")}, {"M1": [OLD_NO_UNIT, volmeta.AGE_UNKNOWN]})
    (out / f"{sid}.json").write_text(side.read_text(encoding="utf-8"), encoding="utf-8")
    migrate = ["migrate", str(share), "--mapping", str(clinic / "ids.csv")]
    capsys.readouterr()
    assert cli.main([*migrate, "--dry-run"]) == 0
    assert f"{sid}: its age (a minor's) blocks the numbering - predict's numbers would be withdrawn in 1 predict " \
        "folder(s)" in capsys.readouterr().out
    assert _seg(out, sid)["mask_variant"] == "fdi"
    assert cli.main(migrate) == 0
    said = capsys.readouterr().out
    assert (_doc(share, f)["patient"]["age"], _doc(share, f)["patient"]["age_status"]) == ("015Y", "known")
    assert f"{sid}: its age (a minor's) blocks the numbering - predict's numbers withdrawn in 1 predict folder(s)" \
        in said and "015" not in said
    rec = _seg(out, sid)
    assert rec["mask_variant"] == "unnumbered" and "minor" in rec["numbers_withdrawn"]
    assert rec["qa"]["dentition"]["basis"][0] == "age_under_adult"
    assert not (out / f"{sid}_planner.json").exists()
    capsys.readouterr()
    assert cli.main(migrate) == 0
    assert "blocks the numbering" not in capsys.readouterr().out


# -------------------------------------------------------------------- 4: predict's folder notes its volume
def test_predict_notes_its_volume_and_a_copy_that_missed_the_age_is_refused(tmp_path, ph, monkeypatch, capsys):
    """Answer 4: predict notes in its folder where the volume it read lies (relative) and its voxels' sha256;
    analyze and meshes refuse a folder whose copies of the sidecar and of the doctor's age differ from the volume's
    (a copy of the folder the new age did not reach), and work with the copies - saying so - when the volume is not
    where the folder notes it."""
    from dentalct import provenance as PV
    from dentalct.io import read_image

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out, copy = tmp_path / "out", tmp_path / "copy"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    assert json.loads((out / f"{STEM}_predict_source.json").read_text(encoding="utf-8")) == {
        "schema_version": "ct_predict_source.v1", "study_id": STEM, "volume": "../in/ABCDEFGH_cbct.nii.gz",
        "volume_sha256": PV.image_digest(read_image(inp))}
    shutil.copytree(out, copy)                              # not noted: no age reaches it
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0

    def analyze(folder, res):
        return cli.main(["analyze", "--image", str(folder / f"{STEM}_image.nii.gz"), "--labels",
                         str(folder / f"{STEM}_labels.nii.gz"), "--out", str(res), "--no-figures"])

    with pytest.raises(SystemExit, match="doctor's age next to the volume predict read differs from its copy") as ex:
        analyze(copy, tmp_path / "res_copy")
    assert str(tmp_path) not in str(ex.value) and "confirm-age" in str(ex.value)
    with pytest.raises(SystemExit, match="doctor's age next to the volume predict read differs from its copy"):
        cli.main(["meshes", "--labels", str(copy / f"{STEM}_labels.nii.gz"), "--image",
                  str(copy / f"{STEM}_image.nii.gz"), "--out", str(tmp_path / "m")])
    capsys.readouterr()
    analyze(out, tmp_path / "res")                          # the noted folder: the age reached it
    assert "unchecked" not in capsys.readouterr().out
    (tmp_path / "in").rename(tmp_path / "in_moved")
    capsys.readouterr()
    analyze(copy, tmp_path / "res_copy")
    said = capsys.readouterr().out
    assert "the volume predict read is not where this folder notes it" in said and "used unchecked" in said


def test_analyze_withdraws_predict_s_numbers_next_to_an_edited_map_and_keeps_the_map(tmp_path, ph, monkeypatch):
    """Answer 7 in analyze: a block decided by the analysis on a map edited after predict - here the doctor's age
    in the folder - takes the numbers out of predict's own files next to it and keeps the map (the doctor's work)."""
    from dentalct import doctor_age as DA
    from dentalct import labels as L
    from dentalct import provenance as PV
    from dentalct.io import read_image, write_image, write_json

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    labels = out / f"{STEM}_labels.nii.gz"
    img = read_image(labels)
    arr = sitk.GetArrayFromImage(img)
    arr[0, 0, 0] = 1 if arr[0, 0, 0] != 1 else 2
    fixed = sitk.GetImageFromArray(arr)
    fixed.CopyInformation(img)
    write_image(fixed, labels)
    by_hand = PV.image_digest(read_image(labels))
    rec = DA.record(STEM, PV.image_digest(read_image(inp)), "015Y", "dr-test", "doctor", "e1")
    write_json(DA.record_path(inp), rec)                    # next to the volume and in the folder alike
    write_json(DA.record_path(out / f"{STEM}_image.nii.gz"),
               DA.with_derived(rec, PV.image_digest(read_image(out / f"{STEM}_image.nii.gz")), "predict"))
    cli.main(["analyze", "--image", str(out / f"{STEM}_image.nii.gz"), "--labels", str(labels), "--out",
              str(tmp_path / "res"), "--no-figures"])
    seg = _seg(out)
    assert seg["mask_variant"] == "unnumbered" and seg["labels_edited_after_predict"] is True
    assert "analysis blocked" in seg["numbers_withdrawn"] and "teeth" not in seg
    assert PV.image_digest(read_image(labels)) == by_hand
    assert L.numbered_values(np.unique(sitk.GetArrayFromImage(read_image(labels))))


# =============================================================================================== review 10's findings
def _hand_edit(labels):
    """The doctor corrects predict's map after predict (one voxel), as in 3D Slicer."""
    from dentalct.io import read_image, write_image

    img = read_image(labels)
    arr = sitk.GetArrayFromImage(img)
    arr[0, 0, 0] = 1 if arr[0, 0, 0] != 1 else 2
    fixed = sitk.GetImageFromArray(arr)
    fixed.CopyInformation(img)
    write_image(fixed, labels)


def test_review_s1_a_blocking_age_removes_a_numbered_analysis_of_a_hand_numbered_map(tmp_path, ph, monkeypatch,
                                                                                    capsys):
    """S1: predict blocked (an age that did not read), the doctor numbered the map by hand and gave an adult's age, and
    analyze wrote numbered files into predict's folder; a minor's age given then takes those files away and names the
    edited map - which keeps its numbers - and giving the same age again changes nothing more."""
    from dentalct.io import write_image
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unreadable")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    assert _seg(out)["mask_variant"] == "unnumbered"
    labels = out / f"{STEM}_labels.nii.gz"
    write_image(sitk.Image(ph.labels), labels)                       # numbered by hand
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "40Y"]) == 0
    assert cli.main(["analyze", "--image", str(out / f"{STEM}_image.nii.gz"), "--labels", str(labels), "--out",
                     str(out), "--no-figures"]) == 0
    planner = out / f"{STEM}_planner.json"
    assert planner.exists() and json.loads((out / f"{STEM}_analysis.json").read_text(encoding="utf-8")).get("teeth")
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y", "--replace-age"]) == 0
    said = capsys.readouterr().out
    assert not planner.exists() and not (out / f"{STEM}_analysis.json").exists()
    assert "was edited after predict: kept with its numbers" in said
    from dentalct import labels as L
    from dentalct.io import read_image

    assert L.numbered_values(np.unique(sitk.GetArrayFromImage(read_image(labels))))     # the doctor's map as it was
    assert cli.main(["analyze", "--image", str(out / f"{STEM}_image.nii.gz"), "--labels", str(labels), "--out",
                     str(out), "--no-figures"]) == 0                 # a blocked analysis: no number in it
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0      # the same age again
    said = capsys.readouterr().out
    # named again (nothing of it is rewritten: recheck N4), nothing else taken away - the blocked analysis stays
    assert "was edited after predict: kept with its numbers" in said and "lose theirs" not in said
    assert (out / f"{STEM}_analysis.json").exists()


def test_review_s2_migrate_leaves_predict_s_numbers_where_the_doctor_s_age_decides(tmp_path, small_raw, ph,
                                                                                 monkeypatch, capsys):
    """S2: an age status that blocks (unreadable; unverified after migrate) is lifted by the doctor's adult age - as
    analyze takes it in the folder - so migrate leaves predict's numbers there, on a run with nothing old and on a
    run that makes the age unverified."""
    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"N1": {"patient_age": "34"}, "U2": {}})
    n1, u2 = (file_of[c].removesuffix(".nii.gz") for c in ("N1", "U2"))
    assert _doc(share, file_of["N1"])["patient"]["age_status"] == "unreadable"
    for sid in (n1, u2):
        vol = share / f"{sid}.nii.gz"
        assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test", "--age", "40Y"]) == 0
        assert cli.main(["predict", str(vol), "--model", "x", "--out", str(share / "cases" / sid)]) == 0
        assert _seg(share / "cases" / sid, sid)["mask_variant"] == "fdi"
        (share / "cases" / sid / f"{sid}_planner.json").write_text("{}", encoding="utf-8")
    migrate = ["migrate", str(share), "--mapping", str(clinic / "ids.csv")]
    capsys.readouterr()
    assert cli.main(migrate) == 0                                        # nothing of an earlier format
    assert "predict's numbers" not in capsys.readouterr().out
    for p in (share / f"{u2}.json", share / "cases" / u2 / f"{u2}.json"):  # U2 as 0.2.0.dev9 wrote it
        d = json.loads(p.read_text(encoding="utf-8"))
        d.pop("written_by")
        p.write_text(json.dumps(d), encoding="utf-8")
    shutil.rmtree(exp)
    assert cli.main(migrate) == 0
    said = capsys.readouterr().out
    assert _doc(share, file_of["U2"])["patient"]["age_status"] == "unverified"
    assert f"{u2}: its age" not in said and "predict's numbers" not in said
    for sid in (n1, u2):
        assert _seg(share / "cases" / sid, sid)["mask_variant"] == "fdi"
        assert (share / "cases" / sid / f"{sid}_planner.json").exists()


def test_review_s3_no_command_but_migrate_reads_a_v3_sidecar_without_the_version_mark(tmp_path, small_raw, ph,
                                                                                      monkeypatch):
    """S3: a ct_volume.v3 without the version mark (0.2.0.dev8-dev9) is refused as v1 and v2 are - by predict,
    analyze, confirm-age and the anonymiser writing into its folder - until migrate rewrites it."""
    from dentalct.anonymize import AnonymizeError, anonymize_cbct
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="known", age="046Y")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    side = volmeta.sidecar_path(inp)
    d = json.loads(side.read_text(encoding="utf-8"))
    d.pop("written_by")
    for p in (side, out / f"{STEM}.json"):
        p.write_text(json.dumps(d), encoding="utf-8")
    for argv in (["predict", str(inp), "--model", "x", "--out", str(tmp_path / "out2")],
                 ["analyze", "--image", str(out / f"{STEM}_image.nii.gz"), "--labels",
                  str(out / f"{STEM}_labels.nii.gz"), "--out", str(tmp_path / "res"), "--no-figures"],
                 ["confirm-age", str(inp), "--by", "dr-test", "--age", "40Y"]):
        with pytest.raises(SystemExit, match="without the version mark.*dentalct migrate"):
            cli.main(argv)
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "K9", patient_id="K9", study_date="20260310", birth_date="19800101")
    with pytest.raises(AnonymizeError, match="v3 without the version mark"):
        anonymize_cbct(exp, inp.parent, tmp_path / "clinic" / "ids.csv", log=lambda *a: None)


def test_review_s4_migrate_judges_a_folder_under_its_own_configuration_too(tmp_path, small_raw, ph, monkeypatch,
                                                                         capsys):
    """S4 (answer 5 in migrate): predict ran under a configuration whose approved adult age is 20; the age migrate
    reads again (19) blocks there, though not under the package's configuration - a block of either holds."""
    from test_age_rules import _approved_config

    _fake_model(ph, monkeypatch)
    cfg20 = _approved_config(tmp_path, "cfg20", dentition_adult_age_years=20)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"Y1": {"birth_date": "2007-03-01"}})
    f = file_of["Y1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert _doc(share, f)["patient"]["age"] == "019Y"
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    side = share / f"{sid}.json"
    doc = json.loads(side.read_text(encoding="utf-8"))
    doc["patient"].update(age=None, age_source=None, age_status="unknown")      # predict ran without the age
    side.write_text(json.dumps(doc), encoding="utf-8")
    out = share / "cases" / sid
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(out), "--config", str(cfg20)]) == 0
    assert _seg(out, sid)["mask_variant"] == "fdi"
    _as_v2(share, {"Y1": f}, {"Y1": (None, "unknown")}, {"Y1": [volmeta.AGE_UNKNOWN]})
    (out / f"{sid}.json").write_text(side.read_text(encoding="utf-8"), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    said = capsys.readouterr().out
    assert _doc(share, f)["patient"]["age"] == "019Y"
    assert f"{sid}: its age (an age that blocks under a folder's own configuration) blocks the numbering" in said
    assert _seg(out, sid)["mask_variant"] == "unnumbered"


def test_review_s5_an_age_read_by_a_device_rule_ends_with_its_record(tmp_path, small_raw, ph, monkeypatch, capsys):
    """S5 (answer 1, "every run"): a record that passes lets the rule read 34 as years; once the minimum is raised the
    record no longer passes - predict reads that age as none (a block, and says why), the doctor's age is taken for
    it, and migrate takes predict's numbers from the folder made before."""
    from dentalct import age_units
    from dentalct.params import check_config

    monkeypatch.setattr(age_units, "export_day", lambda: dt.date(2027, 1, 1))
    cfg = _soft_config(tmp_path, age_device_rule_min_children=2, age_device_rule_min_birthday_studies=1)
    exp = tmp_path / "check"
    for case, (birth, age) in {"C1": ("20240310", "2"), "C2": ("20230101", "3")}.items():
        write_dicom_series(small_raw, exp / case, patient_id=case, birth_date=birth, patient_age=age,
                           study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    assert cli.main(["age-units", str(exp), "--config", str(cfg), "--write", str(cfg / "devices" / "age_units")]) == 0
    rec = next((cfg / "devices" / "age_units").iterdir())
    prof_path = cfg / "devices" / "sirona_axeos.yaml"
    prof = yaml.safe_load(prof_path.read_text(encoding="utf-8"))
    prof["match"] = MATCH
    prof["patient_age"] = {"unitless_number_is_years": True, "unitless_check": {
        "result": "passed", "record": f"age_units/{rec.name}", "sha256": hashlib.sha256(rec.read_bytes()).hexdigest()}}
    prof_path.write_text(yaml.safe_dump(prof, sort_keys=False), encoding="utf-8")
    assert check_config(cfg)[0] == []
    _exp, share, clinic, file_of = _anonymise(tmp_path / "run", small_raw, {
        "S1": {"patient_age": "34", "extra_phi": {"SoftwareVersions": "VA20"}}}, config=cfg)
    f = file_of["S1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert (_doc(share, f)["patient"]["age"], _doc(share, f)["patient"]["age_source"]) == \
        ("034Y", "header_patient_age_device_rule")
    _fake_model(ph, monkeypatch)
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    before = share / "cases" / sid
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(before), "--config", str(cfg)]) == 0
    assert _seg(before, sid)["mask_variant"] == "fdi"
    loose = tmp_path / "loose" / f"{sid}_labels.nii.gz"            # a numbered map kept outside predict's folder
    loose.parent.mkdir()
    shutil.copy(before / f"{sid}_labels.nii.gz", loose)
    doc = yaml.safe_load((cfg / "thresholds.yaml").read_text(encoding="utf-8"))
    doc["parameters"]["age_device_rule_min_children"].update(value=3)         # the minimum raised
    (cfg / "thresholds.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    capsys.readouterr()
    after = tmp_path / "after"
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(after), "--config", str(cfg)]) == 0
    assert _seg(after, sid)["mask_variant"] == "unnumbered"
    assert "read by its device profile's rule, which does not hold under this configuration (2 child(ren)" in \
        capsys.readouterr().out
    # analyze and meshes of that map read the age as none too (recheck S5c, S5d)
    assert cli.main(["analyze", "--image", str(vol), "--labels", str(loose), "--out", str(tmp_path / "res"),
                     "--no-figures", "--config", str(cfg)]) == 0
    dent = json.loads((tmp_path / "res" / f"{sid}_analysis.json").read_text(encoding="utf-8"))["qa"]["dentition"]
    assert dent["blocked"] and dent["basis"][0] == "age_unreadable"
    assert cli.main(["meshes", "--labels", str(loose), "--image", str(vol), "--out", str(tmp_path / "m"),
                     "--config", str(cfg)]) == 2
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv"), "--config", str(cfg)]) == 0
    said = capsys.readouterr().out
    assert f"{sid}: its age (unreadable) blocks the numbering" in said
    assert f"{sid}: its age was read by its device profile's rule, which does not hold under this configuration " \
           "(2 child(ren)" in said                                    # recheck N8
    assert _seg(before, sid)["mask_variant"] == "unnumbered"
    assert cli.main(["confirm-age", str(vol), "--by", "dr-test", "--age", "40Y", "--config", str(cfg)]) == 0
    assert "it reads as no age, and the doctor's age is taken for it" in capsys.readouterr().out


def test_review_m1_the_refusal_compares_the_age_and_says_what_to_do(tmp_path, small_raw, ph, monkeypatch, capsys):
    """m1: a sidecar rewritten without its age changing (a later version's mark) refuses no folder; one whose age
    changed refuses the copy with the advice to migrate it - and migrate names the noted folders outside the folders
    it was given; the doctor's record that differs refuses with the advice to give the age again."""
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="known", age="046Y")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    side = volmeta.sidecar_path(inp)
    d = json.loads(side.read_text(encoding="utf-8"))
    d["written_by"], d["days_from_anchor"] = "dental-ct 0.2.0.dev11", 5      # rewritten, the same age
    side.write_text(json.dumps(d), encoding="utf-8")
    analyze = ["analyze", "--image", str(out / f"{STEM}_image.nii.gz"), "--labels", str(out / f"{STEM}_labels.nii.gz"),
               "--out", str(tmp_path / "res"), "--no-figures"]
    assert cli.main(analyze) == 0
    d["patient"].update(age=None, age_source=None, age_status="unverified")
    side.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SystemExit, match="gives another age than its copy in this folder.*run predict here again"):
        cli.main(analyze)
    # migrate names a noted folder outside the folders given whose copy it does not rewrite
    exp, share, clinic, file_of = _anonymise(tmp_path / "b", small_raw, {"K1": {"birth_date": "19800101"}})
    f = file_of["K1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    outside = tmp_path / "elsewhere" / sid
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(outside)]) == 0
    _as_v2(share, {"K1": f}, {"K1": ("046Y", "known")}, {"K1": []})
    shutil.rmtree(exp)
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    assert f"{sid}: 1 predict folder(s) noted next to its volume lie outside the folders given" in \
        capsys.readouterr().out
    with pytest.raises(SystemExit, match="run predict here again"):
        cli.main(["analyze", "--image", str(outside / f"{sid}_image.nii.gz"), "--labels",
                  str(outside / f"{sid}_labels.nii.gz"), "--out", str(tmp_path / "res2"), "--no-figures"])
    # the doctor's record next to the volume differs from the folder's copy
    from dentalct import doctor_age as DA
    from dentalct import provenance as PV
    from dentalct.io import read_image, write_json

    (tmp_path / "c").mkdir()
    inp3 = _clinic_volume(tmp_path / "c", ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp3), "--by", "dr-test"]) == 0
    out3 = tmp_path / "c" / "out"
    assert cli.main(["predict", str(inp3), "--model", "x", "--out", str(out3)]) == 0
    write_json(DA.record_path(inp3), DA.record(STEM, PV.image_digest(read_image(inp3)), "015Y", "dr-test", "doctor",
                                               "e1"))       # written next to the volume only
    with pytest.raises(SystemExit, match="doctor's age next to the volume.*give the same age again"):
        cli.main(["meshes", "--labels", str(out3 / f"{STEM}_labels.nii.gz"), "--out", str(tmp_path / "m")])


def test_review_m2_m10_predict_s_folder_without_a_path_to_its_volume_is_said_unchecked(tmp_path, ph, monkeypatch,
                                                                                     capsys):
    """m2: a copy of predict's folder without the record of its volume (or predict before 0.2.0.dev10) is used, and
    the console says it could not check it; m10: a record without a path (two drives) reads as unchecked."""
    from dentalct import doctor_age as DA
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="known", age="046Y")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out, copy = tmp_path / "out", tmp_path / "copy"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    shutil.copytree(out, copy)
    (copy / f"{STEM}_predict_source.json").unlink()
    capsys.readouterr()
    assert cli.main(["analyze", "--image", str(copy / f"{STEM}_image.nii.gz"), "--labels",
                     str(copy / f"{STEM}_labels.nii.gz"), "--out", str(tmp_path / "res"), "--no-figures"]) == 0
    assert "holds no record of the volume it read" in capsys.readouterr().out
    src = out / f"{STEM}_predict_source.json"
    rec = json.loads(src.read_text(encoding="utf-8"))
    assert rec["volume"] == f"../in/{STEM}.nii.gz"
    src.write_text(json.dumps({**rec, "volume": None}), encoding="utf-8")
    state, why = DA.source_state(out / f"{STEM}_image.nii.gz", STEM)
    assert state == "unchecked" and "two drives" in why


def test_review_m3_m4_a_record_needs_its_folder_and_all_that_age_units_writes(tmp_path, monkeypatch):
    """m3: a profile not read from the profiles' folder never reads a record from the working folder; m4: a record
    that lacks what age-units writes, or whose counts do not add up, does not pass."""
    from dentalct.age_units import record_problems, unitless_years
    from dentalct.params import check_config
    from test_age_rules import _profile_config, _record, _write_record

    rel, sha = _write_record(tmp_path, _record())
    prof = {"match": dict(MATCH), "patient_age": {"unitless_number_is_years": True,
                                                  "unitless_check": {"result": "passed", "record": rel, "sha256": sha}}}
    monkeypatch.chdir(tmp_path)
    assert not unitless_years(prof) and "folder is not known" in record_problems(prof)[0]
    good = _record()
    assert check_config(_profile_config(tmp_path / "ok", record=good))[0] == []

    def broken(change):
        doc = json.loads(json.dumps(good))
        change(doc)
        return doc

    cases = {"no version": lambda d: d.pop("dentalct_version"),
             "no series": lambda d: d.pop("series_sha256"),
             "no verdict": lambda d: d.pop("verdict"),
             "no studies": lambda d: d.pop("studies"),
             "patients over studies": lambda d: d["groups"]["band"].update(patients=41),
             "numbers not adding up": lambda d: d["groups"]["band"].update(years=39),
             "groups not adding up": lambda d: d["studies"].update(with_dates=104),
             "more dated studies than numbers": lambda d: d["studies"].update(number_without_a_unit=104),
             "birthdays over the studies": lambda d: d["birthday_since_study"].update(studies=106, years=106),
             "a version that does not read": lambda d: d.update(dentalct_version="0.2.0.dev10 (by hand)")}
    for k, (name, change) in enumerate(cases.items()):
        errors = check_config(_profile_config(tmp_path / f"c{k}", record=broken(change)))[0]
        assert any("not as age-units --write writes it" in e for e in errors), (name, errors)


def test_review_m5_migrate_takes_numbers_from_other_voxels_and_from_a_folder_without_predict_s_map(
        tmp_path, small_raw, ph, monkeypatch, capsys):
    """m5: the age is the study's - a predict folder of another copy of its voxels loses its numbers too; a folder
    whose map is not under predict's name loses predict's record, colour table and meshes' numbers."""
    from dentalct import labels as L
    from dentalct.io import read_image, write_image

    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"K1": {"birth_date": "19800101"}})
    f = file_of["K1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    alt = tmp_path / "alt" / f
    im = read_image(vol)
    arr = sitk.GetArrayFromImage(im)
    arr[0, 0, 0] += 1
    im2 = sitk.GetImageFromArray(arr)
    im2.CopyInformation(im)
    write_image(im2, alt)
    shutil.copy(share / f"{sid}.json", alt.with_name(f"{sid}.json"))
    assert cli.main(["confirm-orientation", str(alt), "--by", "dr-test"]) == 0
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    other = share / "cases_alt" / sid
    assert cli.main(["predict", str(alt), "--model", "x", "--out", str(other)]) == 0
    nomap = share / "cases" / sid
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(nomap), "--meshes"]) == 0
    assert list((nomap / "meshes").glob("*.stl"))
    (nomap / f"{sid}_labels.nii.gz").rename(nomap / f"{sid}_labels_slicer.nii.gz")      # saved under another name
    _as_v2(share, {"K1": f}, {"K1": ("046Y", "known")}, {"K1": []})
    for folder in (other, nomap):
        (folder / f"{sid}.json").write_text((share / f"{sid}.json").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.rmtree(exp)
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    said = capsys.readouterr().out
    assert f"{sid}: its age (unverified) blocks the numbering - predict's numbers withdrawn in 2" in said
    assert "predict's label map is not there under its name: predict's own record, colour table and meshes there " \
           "lose their numbers" in said                                # recheck N4 (a): the folder is named
    assert _seg(other, sid)["mask_variant"] == "unnumbered"
    seg = _seg(nomap, sid)
    assert seg["mask_variant"] == "unnumbered" and not seg.get("teeth") and seg["labels_not_found_at_withdrawal"]
    assert not L.numbered_values(seg["present"]) and not list((nomap / "meshes").glob("*.stl"))
    ctbl = (nomap / "dentalct_colors.ctbl").read_text(encoding="utf-8").splitlines()
    assert not L.numbered_values([int(x.split()[0]) for x in ctbl if x and not x.startswith("#")])
    assert L.numbered_values(np.unique(sitk.GetArrayFromImage(read_image(nomap / f"{sid}_labels_slicer.nii.gz"))))


def test_review_m6_migrate_names_the_folder_of_an_edited_map(tmp_path, small_raw, ph, monkeypatch, capsys):
    """m6 (answer 7, "назвати в консолі"): migrate and its dry run name the folder of a map edited after predict,
    relative to the working folder."""
    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"K1": {"birth_date": "19800101"}})
    f = file_of["K1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    edited = share / "cases" / "edited"
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(edited)]) == 0
    _hand_edit(edited / f"{sid}_labels.nii.gz")
    _as_v2(share, {"K1": f}, {"K1": ("046Y", "known")}, {"K1": []})
    (edited / f"{sid}.json").write_text((share / f"{sid}.json").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.rmtree(exp)
    monkeypatch.chdir(tmp_path)
    migrate = ["migrate", "share", "--mapping", str(clinic / "ids.csv")]
    capsys.readouterr()
    assert cli.main([*migrate, "--dry-run"]) == 0
    planned = capsys.readouterr().out
    assert f"{sid}: the label map in share/cases/edited was edited after predict: would be kept" in planned
    assert "predict's own files there would lose theirs" in planned          # recheck N10
    assert cli.main(migrate) == 0
    said = capsys.readouterr().out
    assert f"{sid}: the label map in share/cases/edited was edited after predict: kept with its numbers" in said
    assert str(tmp_path) not in said


def test_review_m7_analyze_withdraws_in_predict_s_folder_when_the_edited_map_lies_elsewhere(tmp_path, ph,
                                                                                          monkeypatch):
    """m7: the doctor's edited map kept outside predict's folder, a minor's age arriving after predict - analyze of
    predict's image with that map takes the numbers out of predict's own files in predict's folder."""
    from dentalct import doctor_age as DA
    from dentalct import labels as L
    from dentalct import provenance as PV
    from dentalct.io import read_image, write_image, write_json
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    edited = tmp_path / "edited" / f"{STEM}_labels.nii.gz"
    edited.parent.mkdir()
    write_image(read_image(out / f"{STEM}_labels.nii.gz"), edited)
    _hand_edit(edited)
    rec = DA.record(STEM, PV.image_digest(read_image(inp)), "015Y", "dr-test", "doctor", "e1")
    write_json(DA.record_path(inp), rec)
    write_json(DA.record_path(out / f"{STEM}_image.nii.gz"),
               DA.with_derived(rec, PV.image_digest(read_image(out / f"{STEM}_image.nii.gz")), "predict"))
    assert cli.main(["analyze", "--image", str(out / f"{STEM}_image.nii.gz"), "--labels", str(edited), "--out",
                     str(tmp_path / "res"), "--no-figures"]) == 0
    assert _seg(out)["mask_variant"] == "unnumbered"                   # predict's own map in its folder
    assert not L.numbered_values(np.unique(sitk.GetArrayFromImage(read_image(out / f"{STEM}_labels.nii.gz"))))
    assert L.numbered_values(np.unique(sitk.GetArrayFromImage(read_image(edited))))     # the doctor's, as it was


def test_review_m8_a_kept_map_s_record_is_predict_s_and_an_edited_numbered_map_keeps_the_colour_table(
        tmp_path, ph, monkeypatch):
    """m8: predict's record, after its numbers are withdrawn next to a kept edited map, describes predict's own map
    without numbers (not the doctor's); another study's edited map kept with its numbers keeps the shared colour
    table."""
    from dentalct import labels as L
    from dentalct.predict import withdraw_numbers
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="known", age="046Y")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    before = _seg(out)
    labels = out / f"{STEM}_labels.nii.gz"
    _hand_edit(labels)
    dent = {**before["qa"]["dentition"], "blocked": True, "basis": ["age_under_adult"]}
    assert withdraw_numbers(labels, dent, before["qa"]["orientation"], log=lambda *a: None, keep_map=True)
    after = _seg(out)
    want = sorted({int(L.UNNUMBERED_LUT[v]) for v in before["present"]} - {0})
    assert after["present"] == want and not L.numbered_values(after["present"])
    assert after["labels_edited_after_predict"] is True
    assert sum(after["volumes_mm3"].values()) == pytest.approx(sum(
        v for k, v in before["volumes_mm3"].items()), rel=1e-6)
    # a second study in the folder loses its numbers: the first study's edited map, kept with its numbers, keeps the
    # folder's numbered colour table
    (out / "IJKLMNOP_cbct_segmentation.json").write_text(json.dumps({**before, "study_id": "IJKLMNOP_cbct"}),
                                                         encoding="utf-8")
    shutil.copy(labels, out / "IJKLMNOP_cbct_labels.nii.gz")
    table = L.slicer_color_table(values=before["present"])
    (out / "dentalct_colors.ctbl").write_text(table, encoding="utf-8")
    assert withdraw_numbers(out / "IJKLMNOP_cbct_labels.nii.gz", dent, before["qa"]["orientation"],
                            log=lambda *a: None)
    assert (out / "dentalct_colors.ctbl").read_text(encoding="utf-8") == table


def test_review_m11_the_anonymiser_says_once_when_a_switched_on_rule_is_refused_by_its_record(tmp_path, small_raw):
    """m11: the rule switched on, its record no longer passing under this configuration: the anonymiser reads such
    numbers as no age and says so once per profile."""
    from dentalct.anonymize import anonymize_cbct
    from test_age_rules import _profile_config, _record

    rec = _record()
    rec["groups"]["band"].update(patients=30)                   # fewer children than the minimum in force
    cfg = _profile_config(tmp_path, record=rec)
    exp = tmp_path / "export"
    for case in ("S1", "S2"):
        write_dicom_series(small_raw, exp / case, patient_id=case, study_date="20260310", patient_age="34",
                           extra_phi={"SoftwareVersions": "VA20"})
    said = []
    anonymize_cbct(exp, tmp_path / "share", tmp_path / "clinic" / "ids.csv", log=said.append, config=cfg)
    notes = [s for s in said if "reads a PatientAge without a unit as years, but not under this configuration" in s]
    assert len(notes) == 1 and "30 child(ren)" in notes[0]


def test_review_a03_a_record_reached_through_a_linked_folder_is_not_the_profiles(tmp_path):
    """Review A03: the records' folder linked to a folder outside the profiles' - its record is not taken."""
    from dentalct.params import check_config
    from test_age_rules import _profile_config, _record

    cfg = _profile_config(tmp_path, record=_record())
    assert check_config(cfg)[0] == []
    rec_dir, outside = cfg / "devices" / "age_units", tmp_path / "outside_records"
    shutil.move(str(rec_dir), str(outside))
    rec_dir.symlink_to(outside, target_is_directory=True)
    assert any("must lie in the device profiles' folder" in e for e in check_config(cfg)[0])


def test_review_g04_g05_a_migration_again_finishes_what_failed_and_finds_folders_without_the_list(
        tmp_path, small_raw, ph, monkeypatch, capsys):
    """Review G04: a folder migrate could not update keeps its numbers and is named; the next migrate finishes it (a
    marked sidecar whose age blocks is looked at again).  G05: predict's folders found among the folders given are
    reached without the list next to the volume, and without the volume itself."""
    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"K1": {"birth_date": "19800101"},
                                                                   "K2": {"birth_date": "19810101"}})
    sid, sid2 = (file_of[c].removesuffix(".nii.gz") for c in ("K1", "K2"))
    folders = {}
    for s_ in (sid, sid2):
        vol = share / f"{s_}.nii.gz"
        assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
        folders[s_] = tmp_path / "cases" / s_
        assert cli.main(["predict", str(vol), "--model", "x", "--out", str(folders[s_])]) == 0
        (share / f"{s_}_predict_outputs.json").unlink()            # predict before 0.2.0.dev9: no list
    _as_v2(share, {"K1": file_of["K1"], "K2": file_of["K2"]}, {"K1": ("046Y", "known"), "K2": ("045Y", "known")},
           {"K1": [], "K2": []})
    for s_ in (sid, sid2):
        (folders[s_] / f"{s_}.json").write_text((share / f"{s_}.json").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.rmtree(exp)
    seg = folders[sid] / f"{sid}_segmentation.json"
    good = seg.read_text(encoding="utf-8")
    seg.write_text("{", encoding="utf-8")                           # it does not read this time
    capsys.readouterr()
    assert cli.main(["migrate", str(share), str(tmp_path / "cases"), "--mapping", str(clinic / "ids.csv")]) == 1
    said = capsys.readouterr().out
    assert f"{sid}: 1 predict folder(s) could not be updated (JSONDecodeError) - migrate again" in said
    assert _seg(folders[sid2], sid2)["mask_variant"] == "unnumbered"            # found among the folders given
    seg.write_text(good, encoding="utf-8")
    assert cli.main(["migrate", str(share), str(tmp_path / "cases"), "--mapping", str(clinic / "ids.csv")]) == 0
    assert _seg(folders[sid], sid)["mask_variant"] == "unnumbered"              # finished
    # the predict folder given alone, without the volume: its copy is migrated and its numbers withdrawn
    (tmp_path / "c3").mkdir()
    exp3, share3, clinic3, file3 = _anonymise(tmp_path / "c3", small_raw, {"K3": {"birth_date": "19790101"}})
    sid3 = file3["K3"].removesuffix(".nii.gz")
    assert cli.main(["confirm-orientation", str(share3 / file3["K3"]), "--by", "dr-test"]) == 0
    alone = tmp_path / "alone" / sid3
    assert cli.main(["predict", str(share3 / file3["K3"]), "--model", "x", "--out", str(alone)]) == 0
    _as_v2(share3, {"K3": file3["K3"]}, {"K3": ("047Y", "known")}, {"K3": []})
    (alone / f"{sid3}.json").write_text((share3 / f"{sid3}.json").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.rmtree(exp3)
    assert cli.main(["migrate", str(alone), "--mapping", str(clinic3 / "ids.csv")]) in (0, 1)
    assert _seg(alone, sid3)["mask_variant"] == "unnumbered"


def test_review_c07_d10_d12_the_label_map_s_folder_is_checked_and_what_cannot_be_is_said(tmp_path, ph, monkeypatch,
                                                                                         capsys):
    """Review C07: analyze of the anonymiser's volume with a label map in a copy of predict's folder the age did not
    reach - the label map's folder is checked and refused; D10: other voxels where the folder notes its volume, D12: a
    record of the volume that is another study's - used unchecked, and said."""
    from dentalct import doctor_age as DA
    from dentalct import provenance as PV
    from dentalct.io import read_image, write_image
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unknown")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out, copy = tmp_path / "out", tmp_path / "copy"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    shutil.copytree(out, copy)
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0
    with pytest.raises(SystemExit, match="doctor's age next to the volume predict read differs from its copy"):
        cli.main(["analyze", "--image", str(inp), "--labels", str(copy / f"{STEM}_labels.nii.gz"), "--out",
                  str(tmp_path / "res0"), "--no-figures"])
    src = out / f"{STEM}_predict_source.json"
    rec = json.loads(src.read_text(encoding="utf-8"))
    src.write_text(json.dumps({**rec, "study_id": "IJKLMNOP_cbct"}), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["analyze", "--image", str(out / f"{STEM}_image.nii.gz"), "--labels",
                     str(out / f"{STEM}_labels.nii.gz"), "--out", str(tmp_path / "res1"), "--no-figures"]) == 0
    assert "does not read as this study's: the copies here (the sidecar, the doctor's age) are used unchecked" in \
        capsys.readouterr().out
    src.write_text(json.dumps(rec), encoding="utf-8")
    img = read_image(inp)
    arr = sitk.GetArrayFromImage(img)
    arr[0, 0, 0] += 1
    other = sitk.GetImageFromArray(arr)
    other.CopyInformation(img)
    write_image(other, inp)                                         # other voxels where the volume was
    assert PV.image_digest(read_image(inp)) != rec["volume_sha256"]
    state, why = DA.source_state(out / f"{STEM}_image.nii.gz", STEM)
    assert state == "unchecked" and "other voxels there" in why


def test_review_r17_a_record_s_bounds_are_held_against_the_configuration_given(tmp_path):
    """A record written under a configuration whose adult age is 20 passes under that configuration - its bounds are
    the ones in force there - and not under the package's (18)."""
    from dentalct.age_units import record_problems
    from dentalct.params import load_params
    from test_age_rules import _approved_config, _record, _write_record

    cfg = _approved_config(tmp_path, "cfg20", dentition_adult_age_years=20)
    rec = _record()
    rec["limits"]["dentition_adult_age_years"] = 20
    rel, sha = _write_record(tmp_path / "devices", rec)
    prof = {"match": dict(MATCH), "_dir": str(tmp_path / "devices"), "patient_age": {
        "unitless_number_is_years": True, "unitless_check": {"result": "passed", "record": rel, "sha256": sha}}}
    assert record_problems(prof, load_params(cfg)) == []
    assert any("other bounds than the ones in force" in x for x in record_problems(prof, load_params()))


# ============================================================================================ recheck 10's findings
def _rule_config(tmp_path, small_raw, monkeypatch):
    """A configuration whose Axeos profile reads a number without a unit as years, with a record age-units wrote
    under minimums of 2 children and 1 birthday study (softer: a test configuration with a V-row)."""
    from dentalct import age_units
    from dentalct.params import check_config

    monkeypatch.setattr(age_units, "export_day", lambda: dt.date(2027, 1, 1))
    cfg = _soft_config(tmp_path, age_device_rule_min_children=2, age_device_rule_min_birthday_studies=1)
    exp = tmp_path / "check"
    for case, (birth, age) in {"C1": ("20240310", "2"), "C2": ("20230101", "3")}.items():
        write_dicom_series(small_raw, exp / case, patient_id=case, birth_date=birth, patient_age=age,
                           study_date="20260310", extra_phi={"SoftwareVersions": "VA20"})
    assert cli.main(["age-units", str(exp), "--config", str(cfg), "--write", str(cfg / "devices" / "age_units")]) == 0
    rec = next((cfg / "devices" / "age_units").iterdir())
    prof_path = cfg / "devices" / "sirona_axeos.yaml"
    prof = yaml.safe_load(prof_path.read_text(encoding="utf-8"))
    prof["match"] = MATCH
    prof["patient_age"] = {"unitless_number_is_years": True, "unitless_check": {
        "result": "passed", "record": f"age_units/{rec.name}", "sha256": hashlib.sha256(rec.read_bytes()).hexdigest()}}
    prof_path.write_text(yaml.safe_dump(prof, sort_keys=False), encoding="utf-8")
    assert check_config(cfg)[0] == []
    return cfg, rec


def _raise_minimum(cfg, value=3):
    doc = yaml.safe_load((cfg / "thresholds.yaml").read_text(encoding="utf-8"))
    doc["parameters"]["age_device_rule_min_children"].update(value=value)
    (cfg / "thresholds.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")


def test_recheck_n1_a_minor_s_age_read_by_a_device_rule_stays_a_minor_s_when_the_rule_ends(tmp_path, small_raw, ph,
                                                                                          monkeypatch, capsys):
    """N1: the rule read 15 as years; once its record no longer passes, the age reads as the anonymiser reads it
    without the rule - under the adult age a minor's age whatever its unit - so it still blocks and the doctor's age
    is not taken for it; 19 under an adult age of 20 is a minor's too, and from the adult age on it reads as none."""
    from dentalct.age_units import effective_sidecar
    from dentalct.params import load_params
    from test_age_rules import _approved_config

    cfg, _rec = _rule_config(tmp_path, small_raw, monkeypatch)
    _exp, share, _clinic, file_of = _anonymise(tmp_path / "run", small_raw, {
        "M1": {"patient_age": "15", "extra_phi": {"SoftwareVersions": "VA20"}}}, config=cfg)
    f = file_of["M1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert (_doc(share, f)["patient"]["age"], _doc(share, f)["patient"]["age_source"]) == \
        ("015Y", "header_patient_age_device_rule")
    _raise_minimum(cfg)
    _fake_model(ph, monkeypatch)
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    with pytest.raises(SystemExit, match="gives this study's age"):
        cli.main(["confirm-age", str(vol), "--by", "dr-test", "--age", "40Y", "--config", str(cfg)])
    out = tmp_path / "out"
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(out), "--config", str(cfg)]) == 0
    seg = _seg(out, sid)
    assert seg["mask_variant"] == "unnumbered" and seg["qa"]["dentition"]["basis"][0] == "age_under_adult"
    # the unit: 19 under an approved adult age of 20, and under the package's 18
    meta = _doc(share, f)
    meta["patient"]["age"] = "019Y"
    P20 = load_params(_approved_config(tmp_path, "cfg20", dentition_adult_age_years=20))
    kept, why = effective_sidecar(meta, P20, cfg)
    assert (kept["patient"]["age"], kept["patient"]["age_source"], why) == ("019Y", "header_patient_age", None)
    gone, why = effective_sidecar(meta, load_params(cfg), cfg)
    assert (gone["patient"]["age"], gone["patient"]["age_status"]) == (None, "unreadable") and "child(ren)" in why


def test_recheck_n2_migrate_takes_the_stricter_of_the_doctor_s_records(tmp_path, small_raw, ph, monkeypatch, capsys):
    """N2: the doctor's 15Y next to the volume and a stale 40Y in a copy of predict's folder: migrate judges the copy
    by the stricter - the record next to the volume - and takes its numbers."""
    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"N1": {"patient_age": "34"}})
    f = file_of["N1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test", "--age", "40Y"]) == 0
    cases = share / "cases" / sid
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(cases)]) == 0
    copy = share / "copies" / sid
    shutil.copytree(cases, copy)                                 # not on the list next to the volume
    assert cli.main(["confirm-age", str(vol), "--by", "dr-test", "--age", "15Y", "--replace-age"]) == 0
    assert _seg(cases, sid)["mask_variant"] == "unnumbered" and _seg(copy, sid)["mask_variant"] == "fdi"
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    assert f"{sid}: its age (unreadable) blocks the numbering - predict's numbers withdrawn in 1" in \
        capsys.readouterr().out
    assert _seg(copy, sid)["mask_variant"] == "unnumbered"


def test_recheck_n4_an_edited_numbered_map_is_named_when_a_blocking_age_arrives(tmp_path, ph, monkeypatch, capsys):
    """N4 (b): predict blocked, the doctor numbered the map by hand in predict's folder, no analysis yet - a minor's
    age names the map (kept with its numbers), though nothing else there holds a number."""
    from dentalct.io import write_image
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="unreadable")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    write_image(sitk.Image(ph.labels), out / f"{STEM}_labels.nii.gz")      # numbered by hand
    capsys.readouterr()
    assert cli.main(["confirm-age", str(inp), "--by", "dr-test", "--age", "15Y"]) == 0
    said = capsys.readouterr().out
    assert "was edited after predict: kept with its numbers (the doctor's work) - rule 3.6 blocks it" in said
    assert "lose theirs" not in said and "numbers withdrawn by rule" not in said


def test_recheck_n5_n7_migrate_names_a_folder_judged_without_its_configuration_and_a_folder_it_could_not_read(
        tmp_path, small_raw, ph, monkeypatch, capsys):
    """N5: a folder whose configuration is no longer where predict noted it is named, also where nothing is withdrawn;
    N7: an adult's predict folder that does not read is a note, not a problem (exit 0)."""
    from test_age_rules import _approved_config

    _fake_model(ph, monkeypatch)
    cfg20 = _approved_config(tmp_path, "cfg20", dentition_adult_age_years=20)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"Y1": {"birth_date": "2007-03-01"},
                                                                   "K2": {"birth_date": "19800101"}})
    y1, k2 = (file_of[c].removesuffix(".nii.gz") for c in ("Y1", "K2"))
    for s_ in (y1, k2):
        assert cli.main(["confirm-orientation", str(share / f"{s_}.nii.gz"), "--by", "dr-test"]) == 0
    assert cli.main(["predict", str(share / f"{y1}.nii.gz"), "--model", "x", "--out", str(share / "cases" / y1),
                     "--config", str(cfg20)]) == 0
    assert cli.main(["predict", str(share / f"{k2}.nii.gz"), "--model", "x", "--out", str(share / "cases" / k2)]) == 0
    shutil.move(str(cfg20), str(tmp_path / "cfg20_moved"))
    (share / "cases" / k2 / f"{k2}_segmentation.json").write_text("[]", encoding="utf-8")    # reads, not a record
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    said = capsys.readouterr().out
    assert "was made under a configuration no longer where predict noted it" in said
    assert f"{k2}: 1 predict folder(s) could not be read (AttributeError) - not judged" in said
    assert "problem:" not in said


def test_recheck_n6_the_volume_s_sidecar_decides_over_predict_s_copies(tmp_path, small_raw, ph, monkeypatch, capsys):
    """N6: predict's copy (marked, an adult's age) and the volume's sidecar rewritten since (marked, unreadable): the
    volume's decides whatever order the folders sort in, and migrate says that the copy differs."""
    _fake_model(ph, monkeypatch)
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"K1": {"birth_date": "19800101"}})
    f = file_of["K1"]
    sid, vol = f.removesuffix(".nii.gz"), share / f
    assert cli.main(["confirm-orientation", str(vol), "--by", "dr-test"]) == 0
    first = share / "-cases" / sid                                    # sorts before the study's own files
    assert cli.main(["predict", str(vol), "--model", "x", "--out", str(first)]) == 0
    side = share / f"{sid}.json"
    d = json.loads(side.read_text(encoding="utf-8"))
    d["patient"].update(age=None, age_source=None, age_status="unreadable")   # rewritten since (marked)
    side.write_text(json.dumps(d), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) == 0
    said = capsys.readouterr().out
    assert _seg(first, sid)["mask_variant"] == "unnumbered"
    assert f"{sid}: predict's copies of its sidecar give another age than the volume's - the volume's decides" in said


def test_recheck_n9_a_kept_map_without_numbers_is_not_marked_edited(tmp_path, ph, monkeypatch):
    """N9: predict's own map left without numbers by an interrupted withdrawal (or a doctor's edit that removed every
    number) is not marked as an edited map, and does not keep a shared colour table numbered."""
    from dentalct.io import read_image, write_image
    from dentalct.predict import _numbered_record, _unnumbered_image, withdraw_numbers
    from test_age_rules import _clinic_volume

    _fake_model(ph, monkeypatch)
    inp = _clinic_volume(tmp_path, ph, status="known", age="046Y")
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out = tmp_path / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    before = _seg(out)
    labels = out / f"{STEM}_labels.nii.gz"
    write_image(_unnumbered_image(read_image(labels)), labels)          # the map replaced, the record not
    dent = {**before["qa"]["dentition"], "blocked": True, "basis": ["age_under_adult"]}
    assert withdraw_numbers(labels, dent, before["qa"]["orientation"], log=lambda *a: None, keep_map=True)
    after = _seg(out)
    assert "labels_edited_after_predict" not in after and after["mask_variant"] == "unnumbered"
    assert not _numbered_record(out / f"{STEM}_segmentation.json")


def test_recheck_n11_g09_s4b_s5cd_m1b_m8b(tmp_path, small_raw, ph, monkeypatch, capsys):
    """The recheck's survivors: G09 a defaced copy in the folders is never taken as the study's volume (the list next
    to the real volume reaches the folder outside); S4b an age over a folder's stricter plausible maximum blocks
    there; m1b the folders outside are named when the age changed though nothing was withdrawn; m8b predict's record
    of an unsided map after a kept-map withdrawal has no sided class."""
    from dentalct import labels as L
    from dentalct.predict import withdraw_numbers
    from test_age_rules import _approved_config, _clinic_volume

    _fake_model(ph, monkeypatch)
    # G09 and m1b
    exp, share, clinic, file_of = _anonymise(tmp_path, small_raw, {"K1": {"birth_date": "19800101"},
                                                                   "U2": {"birth_date": "19850101"}})
    sid, u2 = (file_of[c].removesuffix(".nii.gz") for c in ("K1", "U2"))
    for s_ in (sid, u2):
        assert cli.main(["confirm-orientation", str(share / f"{s_}.nii.gz"), "--by", "dr-test"]) == 0
    outside = tmp_path / "elsewhere" / sid
    assert cli.main(["predict", str(share / f"{sid}.nii.gz"), "--model", "x", "--out", str(outside)]) == 0
    defaced = share / "0defaced"
    defaced.mkdir()
    shutil.copy(share / f"{sid}.nii.gz", defaced / f"{sid}.nii.gz")
    d = json.loads((share / f"{sid}.json").read_text(encoding="utf-8"))
    d["deidentification"]["defaced"] = True
    (defaced / f"{sid}.json").write_text(json.dumps(d), encoding="utf-8")
    outside_u2 = tmp_path / "elsewhere" / u2
    assert cli.main(["predict", str(share / f"{u2}.nii.gz"), "--model", "x", "--out", str(outside_u2)]) == 0
    _as_v2(share, {"K1": file_of["K1"], "U2": file_of["U2"]}, {"K1": ("046Y", "known"), "U2": ("040Y", "known")},
           {"K1": [], "U2": []})
    shutil.rmtree(exp / "K1")                                    # K1's export gone: unverified; U2's read again
    capsys.readouterr()
    assert cli.main(["migrate", str(share), "--mapping", str(clinic / "ids.csv")]) in (0, 1)
    said = capsys.readouterr().out
    assert _seg(outside, sid)["mask_variant"] == "unnumbered"            # reached through the real volume's list
    assert f"{u2}: 1 predict folder(s) noted next to its volume lie outside the folders given" in said
    assert _doc(share, file_of["U2"])["patient"]["age"] == "041Y"         # read again: the age changed
    assert _seg(outside_u2, u2)["mask_variant"] == "fdi"                 # an adult's: nothing withdrawn
    # S4b: an approved, stricter plausible maximum of 90 in the folder's configuration; the age read again: 95
    cfg90 = _approved_config(tmp_path, "cfg90", age_plausible_max_years=90)
    exp2, share2, clinic2, file2 = _anonymise(tmp_path / "s4b", small_raw, {"O1": {"birth_date": "1931-01-01"}})
    o1 = file2["O1"].removesuffix(".nii.gz")
    assert _doc(share2, file2["O1"])["patient"]["age"] == "095Y"
    side = share2 / f"{o1}.json"
    doc = json.loads(side.read_text(encoding="utf-8"))
    doc["patient"].update(age=None, age_source=None, age_status="unknown")
    side.write_text(json.dumps(doc), encoding="utf-8")
    assert cli.main(["confirm-orientation", str(share2 / file2["O1"]), "--by", "dr-test"]) == 0
    o_out = share2 / "cases" / o1
    assert cli.main(["predict", str(share2 / file2["O1"]), "--model", "x", "--out", str(o_out), "--config",
                     str(cfg90)]) == 0
    assert _seg(o_out, o1)["mask_variant"] == "fdi"
    _as_v2(share2, {"O1": file2["O1"]}, {"O1": (None, "unknown")}, {"O1": [volmeta.AGE_UNKNOWN]})
    (o_out / f"{o1}.json").write_text(side.read_text(encoding="utf-8"), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["migrate", str(share2), "--mapping", str(clinic2 / "ids.csv")]) == 0
    assert f"{o1}: its age (an age that blocks under a folder's own configuration) blocks the numbering" in \
        capsys.readouterr().out
    assert _seg(o_out, o1)["mask_variant"] == "unnumbered"
    # m8b: an unsided map's record after a kept-map withdrawal
    (tmp_path / "m8").mkdir()
    inp = _clinic_volume(tmp_path / "m8", ph, status="known", age="046Y")
    out = tmp_path / "m8" / "out"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0      # unconfirmed: unsided
    before = _seg(out)
    assert before["mask_variant"] == "unnumbered_unsided"
    before["mask_variant"] = "fdi"                                  # as if predict's own files held numbers
    before["present"] = sorted(int(v) for v in np.unique(sitk.GetArrayFromImage(ph.labels)) if v)    # sided too
    assert set(before["present"]) & set(L.sided_values(range(1, 256)))
    (out / f"{STEM}_segmentation.json").write_text(json.dumps(before), encoding="utf-8")
    dent = {**before["qa"]["dentition"], "blocked": True, "basis": ["age_under_adult"]}
    assert withdraw_numbers(out / f"{STEM}_labels.nii.gz", dent, before["qa"]["orientation"], log=lambda *a: None,
                            keep_map=True)
    after = _seg(out)
    assert not set(after["present"]) & set(L.sided_values(range(1, 256)))
