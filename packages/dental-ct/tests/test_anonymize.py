import csv
import datetime as dt
import gzip
import json
import re
from pathlib import Path

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct.anonymize import AnonymizeError, anonymize_cbct
from dentalct.synthetic import PhantomConfig, make_phantom, write_dicom_series

PHI = [b"Ivanenko", b"Petrenko", b"19800101", b"20260310", b"Test Clinic", b"Doctor"]


@pytest.fixture(scope="module")
def small_raw():
    ph = make_phantom(PhantomConfig(spacing=1.0))
    return ph.raw()


def _write_mapping(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["anon_id", "jaw", "case", "source", "sha256", "anonymized_at"])
        w.writeheader()
        w.writerows(rows)


def test_anonymize_pairs_and_strips(tmp_path, small_raw):
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "0001" / "DICOM", patient_name="Ivanenko^Ivan",
                       patient_id="0001", study_date="20260310")
    write_dicom_series(small_raw, exp / "Petrenko_P" / "a", patient_name="Petrenko^Petro",
                       patient_id="5555", study_date="20251001", flip_x=True)
    write_dicom_series(small_raw, exp / "Petrenko_P" / "b", patient_name="Petrenko^Petro",
                       patient_id="5555", study_date="20260415")
    write_dicom_series(small_raw, exp / "card_0042", patient_name="Sydorenko^S", patient_id="0042",
                       study_date="20260101")
    private = tmp_path / "clinic"
    private.mkdir()
    mapping = private / "ids.csv"
    _write_mapping(mapping, [
        dict(anon_id="GLKFXILD", jaw="upper", case="0001", source="x", sha256="a", anonymized_at="t"),
        dict(anon_id="QWERTY12", jaw="lower", case="0042", source="x", sha256="b", anonymized_at="t")])
    share = tmp_path / "share"
    rows = anonymize_cbct(exp, share, mapping, log=lambda *a: None)
    files = {r["file"]: r for r in rows if r.get("file")}
    assert "GLKFXILD_cbct.nii.gz" in files                    # same case name as the scans
    assert "QWERTY12_cbct.nii.gz" in files                    # DICOM PatientID = scan case
    pet = [r for r in rows if r.get("file") and r["file"].endswith(("cbct.nii.gz", "cbct2.nii.gz"))
           and not r["file"].startswith(("GLKF", "QWER"))]
    assert {r["tag"] for r in pet} == {"cbct", "cbct2"}
    assert sorted(r["days_from_anchor"] for r in pet) == ["0", "196"]     # anchor: the first registered study
    # nothing identifying in anything that may leave the clinic
    for p in share.iterdir():
        data = gzip.open(p).read() if p.suffix == ".gz" else p.read_bytes()
        for s in PHI:
            assert s not in data, (p.name, s)
    # the flipped export decodes to the same voxels in patient space
    a = sitk.ReadImage(str(share / pet[0]["file"]))
    b = sitk.ReadImage(str(share / pet[1]["file"]))
    a = sitk.DICOMOrient(a, "LPS")
    b = sitk.DICOMOrient(b, "LPS")
    assert np.array_equal(sitk.GetArrayFromImage(a), sitk.GetArrayFromImage(b))
    # private table has the names, shared mapping only IDs / case names
    priv = (private / "cbct_private.csv").read_text()
    assert "Ivanenko" in priv
    assert "Ivanenko" not in mapping.read_text()
    # re-run: same IDs, no duplicate rows
    n_rows = len(mapping.read_text().splitlines())
    anonymize_cbct(exp, share, mapping, log=lambda *a: None)
    assert len(mapping.read_text().splitlines()) == n_rows


def _anchors(mapping):
    return {r["anon_id"]: r["anchor_date"] for r in csv.DictReader(open(mapping, encoding="utf-8"))
            if r["jaw"] == "anchor"}


def test_days_count_from_the_anchor_set_by_the_first_registered_study(tmp_path, small_raw):
    """R-ANON-07 (decision of 08.11.2026): two case folders of one patient (linked by the PatientID of the scans'
    table) in one run, the later study first - the anchor is the date of the first study registered (a scan row
    without an anchor gives none), set once in the ID table; the earlier study gets negative days; the sidecars
    and the manifest say the same; the ID table keeps its old rows and gets the column."""
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "A_late", patient_name="Kovalenko^Olena", patient_id="777001",
                       study_date="20260310")
    write_dicom_series(small_raw, exp / "B_early", patient_name="Kovalenko^Olena", patient_id="777001",
                       study_date="20250310")
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    _write_mapping(clinic / "ids.csv", [dict(anon_id="GLKFXILD", jaw="upper", case="777001", source="x", sha256="a",
                                             anonymized_at="t")])
    share = tmp_path / "share"
    rows = [r for r in anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None) if r.get("file")]
    assert {r["anon_id"] for r in rows} == {"GLKFXILD"} and len(rows) == 2
    assert _anchors(clinic / "ids.csv") == {"GLKFXILD": "2026-03-10"}
    table = list(csv.DictReader(open(clinic / "ids.csv", encoding="utf-8")))
    assert table[0]["case"] == "777001" and table[0]["anchor_date"] == "" and len(table) == 4
    private = {r["file"]: r for r in csv.DictReader(open(clinic / "cbct_private.csv", encoding="utf-8"))}
    want = {f: str((dt.date(int(r["study_date"][:4]), int(r["study_date"][4:6]), int(r["study_date"][6:]))
                    - dt.date(2026, 3, 10)).days) for f, r in private.items()}
    assert sorted(want.values()) == ["-365", "0"]
    manifest = {r["file"]: r["days_from_anchor"] for r in csv.DictReader(open(share / "manifest_cbct.csv"))}
    assert manifest == want
    for f, days in want.items():
        doc = json.loads((share / f.replace(".nii.gz", ".json")).read_text())
        assert doc["schema_version"] == "ct_volume.v3" and doc["days_from_anchor"] == int(days)
        assert "days_from_first_cbct" not in doc and not {"20260310", "2026-03-10"} & set(json.dumps(doc).split('"'))


def test_a_later_export_of_the_same_case_never_overwrites_an_earlier_study(tmp_path, small_raw):
    """S11 (E17b): run 1 brings the 2026 study of a case folder, run 2 the same folder name with only the 2025
    study - the second gets the next tag instead of overwriting the first.  R-ANON-07: the anchor stays the 2026
    study's date, so the earlier study gets negative days and the first one's days never move."""
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    share = tmp_path / "share"
    write_dicom_series(small_raw, tmp_path / "run1" / "Kovalenko", patient_name="Kovalenko^Olena",
                       patient_id="777001", study_date="20260310")
    first = [r for r in anonymize_cbct(tmp_path / "run1", share, clinic / "ids.csv", log=lambda *a: None)
             if r.get("file")]
    assert [r["tag"] for r in first] == ["cbct"]
    vol = share / first[0]["file"]
    before = vol.read_bytes()
    write_dicom_series(small_raw, tmp_path / "run2" / "Kovalenko", patient_name="Kovalenko^Olena",
                       patient_id="777001", study_date="20250310")
    second = [r for r in anonymize_cbct(tmp_path / "run2", share, clinic / "ids.csv", log=lambda *a: None)
              if r.get("file")]
    assert [r["tag"] for r in second] == ["cbct2"] and second[0]["anon_id"] == first[0]["anon_id"]
    assert vol.read_bytes() == before                                  # the 2026 study is still there, untouched
    days = {r["file"]: r["days_from_anchor"] for r in csv.DictReader(open(share / "manifest_cbct.csv"))}
    assert days == {first[0]["file"]: "0", second[0]["file"]: "-365"}
    side1 = vol.with_name(vol.name.replace(".nii.gz", ".json"))
    assert json.loads(side1.read_text())["days_from_anchor"] == 0
    assert _anchors(clinic / "ids.csv") == {first[0]["anon_id"]: "2026-03-10"}
    private = list(csv.DictReader(open(clinic / "cbct_private.csv", encoding="utf-8")))
    assert sorted(r["file"] for r in private) == sorted([first[0]["file"], second[0]["file"]])
    # the same study again: its own tag, no third file
    again = [r for r in anonymize_cbct(tmp_path / "run2", share, clinic / "ids.csv", log=lambda *a: None)
             if r.get("file")]
    assert [r["tag"] for r in again] == ["cbct2"] and len(list(share.glob("*.nii.gz"))) == 2


def test_a_re_export_of_the_same_study_keeps_its_tag(tmp_path, small_raw):
    """m-3 (recheck): the same study exported again (same study and series UIDs, other file bytes) keeps its tag
    instead of becoming a second study; with other voxels under the same UIDs nothing is overwritten."""
    import shutil

    import pydicom

    clinic = tmp_path / "clinic"
    clinic.mkdir()
    share = tmp_path / "share"
    first = tmp_path / "run1" / "Kovalenko"
    write_dicom_series(small_raw, first, patient_name="Kovalenko^Olena", patient_id="777001", study_date="20260310")
    rows = [r for r in anonymize_cbct(tmp_path / "run1", share, clinic / "ids.csv", log=lambda *a: None) if r.get("file")]
    vol = share / rows[0]["file"]
    before = vol.read_bytes()
    again = tmp_path / "run2" / "Kovalenko"
    shutil.copytree(first, again)
    for f in sorted(p for p in again.iterdir() if p.is_file()):
        ds = pydicom.dcmread(f)
        ds.InstanceCreationTime = "101010"                      # a re-export: other bytes, the same study
        ds.save_as(f)
    rows2 = [r for r in anonymize_cbct(tmp_path / "run2", share, clinic / "ids.csv", log=lambda *a: None)
             if r.get("file")]
    assert [r["tag"] for r in rows2] == ["cbct"] and len(list(share.glob("*.nii.gz"))) == 1
    changed = tmp_path / "run3" / "Kovalenko"
    shutil.copytree(first, changed)
    f = sorted(p for p in changed.iterdir() if p.is_file())[0]
    ds = pydicom.dcmread(f)
    arr = ds.pixel_array.copy()
    arr[0, 0] = arr[0, 0] + 1
    ds.PixelData = arr.tobytes()
    ds.save_as(f)
    rows3 = anonymize_cbct(tmp_path / "run3", share, clinic / "ids.csv", log=lambda *a: None)
    assert not [r for r in rows3 if r.get("file")] and any("other voxels" in r.get("warnings", "") for r in rows3)
    assert vol.read_bytes() == before and len(list(share.glob("*.nii.gz"))) == 1


def test_mapping_must_stay_outside_share(tmp_path, small_raw):
    write_dicom_series(small_raw, tmp_path / "exp" / "1")
    with pytest.raises(AnonymizeError):
        anonymize_cbct(tmp_path / "exp", tmp_path / "share", tmp_path / "share" / "ids.csv",
                       log=lambda *a: None)


# identifying attributes of PS3.15 Table E.1-1 a CBCT export may carry (synthetic values)
EVERY_PHI = {"AccessionNumber": "ACC778899", "OtherPatientIDs": "OPID4455", "PatientAddress": "Zelena 17",
             "PatientTelephoneNumbers": "0501112233", "InstitutionAddress": "Clinic street 7",
             "PerformingPhysicianName": "Performer^Anna", "OperatorsName": "Operator^Oleh", "StudyID": "STUDY5566",
             "DeviceSerialNumber": "SN99887766", "StationName": "STATION42", "StudyDescription": "Kovalenko jaw",
             "PatientComments": "Kovalenko notes", "RequestingPhysician": "Requester^Ira"}


def test_phi_audit_keeps_only_sex_age_and_intervals(tmp_path, small_raw):
    """R-ANON-01: every identifying field of the header is gone from what may leave the clinic; sex, the age at
    the study (years from 18 on, months below) and the days between studies stay; the birth date never does."""
    import datetime as dt
    import json

    exp = tmp_path / "export"
    for sub, date in (("first", "20240115"), ("second", "20250301")):
        write_dicom_series(small_raw, exp / "A1" / sub, patient_name="Kovalenko^Olena", patient_id="777001",
                           study_date=date, birth_date="19900620", sex="F", extra_phi=EVERY_PHI)
    write_dicom_series(small_raw, exp / "B2", patient_name="Boyko^Taras", patient_id="777002",
                       study_date="20260310", birth_date="20160402", sex="M")
    write_dicom_series(small_raw, exp / "C3", patient_name="Shevchuk^Ira", patient_id="777003",
                       study_date="20260310", birth_date=None, patient_age="045Y", sex="X")
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    share = tmp_path / "share"
    anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    private = list(csv.DictReader(open(clinic / "cbct_private.csv", encoding="utf-8")))
    case_of = {r["file"]: r["case"] for r in private}
    manifest = {r["file"]: r for r in csv.DictReader(open(share / "manifest_cbct.csv", encoding="utf-8"))}
    assert set(manifest) == set(case_of) and len(manifest) == 4
    side = {f: json.loads((share / f.replace(".nii.gz", ".json")).read_text(encoding="utf-8")) for f in manifest}
    want_days = str((dt.date(2025, 3, 1) - dt.date(2024, 1, 15)).days)
    for f, row in manifest.items():
        sc = side[f]
        assert sc["schema_version"] == "ct_volume.v3" and sc["study_id"] == f.removesuffix(".nii.gz")
        assert sc["deidentification"]["defaced"] is False
        assert (sc["patient"]["sex"] or "", sc["patient"]["age"] or "") == (row["sex"], row["age"])
        case = case_of[f]
        if case == "A1":
            assert row["sex"] == "F" and row["age"] in ("033Y", "034Y")    # 33 at the first study, 34 at the second
        elif case == "B2":
            assert (row["sex"], row["age"]) == ("M", "119M")                # under 18: months
        else:
            assert (row["sex"], row["age"]) == ("", "045Y")                 # header age; sex X is not a DICOM code
    a1 = sorted((manifest[f]["age"], manifest[f]["days_from_anchor"]) for f in manifest if case_of[f] == "A1")
    assert a1 == [("033Y", "0"), ("034Y", want_days)]
    # nothing identifying in anything that may leave the clinic - nor the birth date in the clinic's own table
    phi = [b"Kovalenko", b"Olena", b"Boyko", b"Shevchuk", b"777001", b"777002", b"777003", b"19900620",
           b"20160402", b"20240115", b"20250301", b"20260310", b"Test Clinic", b"Doctor"]
    phi += [v.encode() for v in EVERY_PHI.values()]
    phi += [r[k].encode() for r in private for k in ("study_uid", "series_uid") if r[k]]
    for p in share.iterdir():
        data = gzip.open(p).read() if p.suffix == ".gz" else p.read_bytes()
        for s in phi:
            assert s not in data, (p.name, s)
    priv = (clinic / "cbct_private.csv").read_bytes()
    assert b"19900620" not in priv and b"20160402" not in priv


@pytest.mark.parametrize("birth, study, want", [
    ("19900620", "20240115", "033Y"), ("20080310", "20260310", "018Y"), ("20080311", "20260310", "215M"),
    ("20260101", "20260310", "002M"), ("", "20260310", ""), ("19900620", "", ""), ("20300101", "20260310", ""),
    ("bad", "20260310", ""),
    # the forms read (08.11.2026): DICOM's DA and the four-digit year first; 20.06.1990 is not guessed
    ("1990-06-20", "20240115", "033Y"), ("1990.06.20", "20240115", "033Y"), ("20.06.1990", "20240115", ""),
    ("06/20/1990", "20240115", ""), ("19900230", "20240115", ""), ("199006201200", "20240115", "")])
def test_age_at_the_study(birth, study, want):
    from dentalct.volmeta import age_string, age_years

    assert age_string(birth, study) == want
    if want.endswith("Y"):
        assert age_years(want) == float(int(want[:3]))
    assert age_years("119M") == pytest.approx(119 / 12) and age_years("") is None


# ----------------------------------------------------------------------------------------------
# BT-14: the PHI audit driven by PS3.15 Table E.1-1, not by the anonymiser's own list
# ----------------------------------------------------------------------------------------------

E11 = Path(__file__).parent / "data" / "ps3_15_table_e1_1.csv"
NOT_IN_AN_IMAGE = (0x0000, 0x0002, 0x0004)       # command set, file meta (pydicom writes it), DICOMDIR records


def _rows(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _e11_rows() -> list[dict]:
    return _rows(E11)


def _tag(text: str) -> int | None:
    m = re.match(r"^\(([0-9A-F]{4}),([0-9A-F]{4})\)$", text)
    return int(m.group(1) + m.group(2), 16) if m else None


def _marker(vr: str, i: int):
    """(DICOM value, bytes to look for) unique to attribute ``i``; None for binary VRs (no text to look for)."""
    from pydicom.dataset import Dataset

    day = (dt.date(1901, 1, 1) + dt.timedelta(days=i)).strftime("%Y%m%d")
    tm = f"1015{i % 60:02d}.{i:06d}"
    text = {"AE": f"PHIAE{i:04d}", "CS": f"PHICS{i:04d}", "SH": f"PHISH{i:04d}", "PN": f"PHIPN{i:04d}^Marker",
            "LO": f"PHILO{i:04d}", "LT": f"PHILT{i:04d}", "ST": f"PHIST{i:04d}", "UT": f"PHIUT{i:04d}",
            "UC": f"PHIUC{i:04d}", "UR": f"http://phi{i:04d}.invalid/", "DA": day, "TM": tm, "DT": day + tm,
            "UI": f"2.25.{987654321000 + i}", "IS": str(987650000 + i), "DS": f"98765.{i:04d}",
            "AS": f"{i % 1000:03d}W"}
    if vr in text:
        return text[vr], text[vr].encode()
    if vr in ("OB", "UN"):
        b = f"PHIOB{i:04d}X".encode()
        return b, b
    if vr == "SQ":
        item = Dataset()
        item.CodeMeaning = f"PHISQ{i:04d}"
        return [item], item.CodeMeaning.encode()
    return None


def _every_e11_attribute(skip_tags: set[int]) -> tuple[dict, dict[str, bytes], list[str]]:
    """``extra_phi`` with a marker in every attribute of Table E.1-1 an image can carry, the marker of each
    (by table tag) and the rows left out with the reason."""
    from pydicom.datadict import dictionary_VR

    extra, markers, left_out = {}, {}, []
    for i, row in enumerate(_e11_rows()):
        tag = _tag(row["tag"])
        if tag is None:                                   # repeating groups and private attributes: one of each
            if row["attribute"] == "Overlay Comments":
                extra[(0x60004000, "LT")] = markers[row["tag"]] = b"PHIOVERLAY0001"
            elif row["attribute"] == "Private Attributes":
                extra[(0x00090010, "LO")] = "PHI PRIVATE CREATOR"
                extra[(0x00091001, "LO")] = markers[row["tag"]] = b"PHIPRIVATE0001"
            else:
                left_out.append(f"{row['tag']} {row['attribute']}: binary curve / overlay data")
            continue
        if tag >> 16 in NOT_IN_AN_IMAGE or tag in skip_tags:
            left_out.append(f"{row['tag']} {row['attribute']}: not in an image dataset or set by the writer")
            continue
        m = _marker(dictionary_VR(tag), i)
        if m is None:
            left_out.append(f"{row['tag']} {row['attribute']}: binary VR {dictionary_VR(tag)}")
            continue
        extra[(tag, dictionary_VR(tag))] = m[0]
        markers[row["tag"]] = m[1]
    for k, v in extra.items():                           # values as bytes go in as such
        if isinstance(v, bytes) and k[1] == "LT":
            extra[k] = v.decode()
    return extra, markers, left_out


def test_kept_attributes_are_the_ones_the_options_keep():
    """The anonymiser's list of kept attributes is checked against the table, not the other way round."""
    from pydicom.datadict import keyword_for_tag

    from dentalct.volmeta import KEPT_ATTRIBUTES

    table = {r["tag"]: r for r in _e11_rows()}
    assert len(table) > 600                              # the whole table, not a hand-picked part of it
    for tag, keyword in KEPT_ATTRIBUTES.items():
        assert keyword_for_tag(_tag(tag)) == keyword
        assert table[tag]["retain_patient_characteristics"] == "K", keyword
    assert table["(0010,0030)"]["retain_patient_characteristics"] == ""    # the birth date is never kept
    assert table["(0008,0020)"]["retain_modified_dates"] == "C"             # the study date: modified only


def test_phi_audit_every_attribute_of_table_e1_1(tmp_path, small_raw):
    """BT-14 (R-ANON-01): a marker in every attribute of PS3.15 Table E.1-1 a CBCT image can carry; none of them
    reaches any byte of the shareable files, nor the clinic's own tables; sex and age reach them only as the
    Retain Patient Characteristics option allows."""
    import pydicom

    from dentalct.volmeta import KEPT_ATTRIBUTES

    probe = write_dicom_series(small_raw, tmp_path / "probe", patient_age="033Y")
    first = pydicom.dcmread(min(probe.glob("*.dcm")))
    written = {int(e.tag) for e in first} | {_tag(t) for t in KEPT_ATTRIBUTES}
    extra, markers, _left_out = _every_e11_attribute(written)
    assert len(markers) > 500, len(markers)               # most of the table, binary VRs and the writer's own aside
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "card_441122", patient_name="Kovalenko^Olena", patient_id="441122",
                       study_date="20240115", birth_date="19900620", sex="F", extra_phi=extra)
    one = min((exp / "card_441122").glob("*.dcm"))
    raw = one.read_bytes()
    missing = [t for t, m in markers.items() if m not in raw]
    assert not missing, missing[:10]                      # every marker really is in the synthetic header
    # the table's attributes the writer sets itself (names, IDs, dates, UIDs, institution): their actual values
    ds = pydicom.dcmread(one)
    own = {r["tag"]: str(ds[_tag(r["tag"])].value).encode() for r in _e11_rows()
           if r["tag"] not in markers and r["tag"] not in KEPT_ATTRIBUTES and _tag(r["tag"]) is not None
           and _tag(r["tag"]) in ds}
    assert len(own) >= 13 and b"Kovalenko^Olena" in own.values() and b"20240115" in own.values()
    clinic, share = tmp_path / "clinic", tmp_path / "share"
    clinic.mkdir()
    rows = anonymize_cbct(exp, share, clinic / "ids.csv", log=lambda *a: None)
    assert [r["file"] for r in rows if r.get("file")] and {p.suffix for p in share.iterdir()} == {".gz", ".json",
                                                                                                    ".csv"}
    (row,) = _rows(share / "manifest_cbct.csv")
    assert (row["sex"], row["age"]) == ("F", "033Y")
    side = json.loads((share / row["file"].replace(".nii.gz", ".json")).read_text(encoding="utf-8"))
    assert side["patient"] == {"sex": "F", "age": "033Y", "age_source": "birth_and_study_dates", "age_status": "known"}
    for p in sorted(share.iterdir()) + sorted(clinic.iterdir()):
        data = gzip.open(p).read() if p.suffix == ".gz" else p.read_bytes()
        found = [t for t, mk in markers.items() if mk in data]
        assert not found, (p.name, found[:10])
        for s in (b"Kovalenko", b"Olena", b"441122", b"19900620"):
            if p.parent == share or s == b"19900620":   # the clinic's tables keep the name, never the birth date
                assert s not in data, (p.name, s)
        if p.parent == share:
            leaked = [t for t, v in own.items() if v in data]
            assert not leaked, (p.name, leaked)


def test_console_and_outputs_name_no_case(tmp_path, small_raw, monkeypatch):
    """Privacy rule 4 (R-OPS-04): the console shows case numbers, never card numbers or folder names; the
    numbers -> names table and the reasons stay in the clinic, outside the share."""
    import zipfile

    from dentalct import anonymize as A
    from dentalct.anonymize import list_series

    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "card_778801", patient_id="778801", patient_name="Melnyk^Ivan")
    (exp / "card_778802").mkdir(parents=True)
    (exp / "card_778802" / "report.txt").write_text("no images", encoding="utf-8")
    with zipfile.ZipFile(exp / "card_778803.zip", "w") as z:
        z.writestr("../card_778803_escape.dcm", b"x")
    write_dicom_series(small_raw, exp / "card_778804", patient_id="778804")
    real = A.read_dicom_volume

    def failing(series):                     # an unexpected error whose text holds a path, as OS errors do
        if "card_778804" in str(series.folder):
            raise OSError(f"cannot read {series.folder}")
        return real(series)

    monkeypatch.setattr(A, "read_dicom_volume", failing)
    lines = []
    clinic, share = tmp_path / "clinic", tmp_path / "share"
    rows = anonymize_cbct(exp, share, clinic / "ids.csv", log=lines.append)
    console = "\n".join(lines)
    assert "card_7788" not in console and "778801" not in console, console
    assert "Melnyk" not in console and "case 1" in console and "case 3" in console
    cases = {r["case_no"]: r for r in _rows(clinic / "cbct_cases_private.csv")}
    status = {r["case"]: r["status"] for r in cases.values()}
    assert status == {"card_778803": "error", "card_778801": "ok", "card_778802": "skipped", "card_778804": "error"}
    reason = {r["case"]: r["reason"] for r in cases.values()}
    assert "unsafe path" in reason["card_778803"] and "card_778804" in reason["card_778804"]   # in the clinic
    assert "[error] case 4: OSError" in console
    ok = next(r for r in cases.values() if r["status"] == "ok")
    assert ok["files"] == next(r["file"] for r in rows if r.get("file"))
    assert not any("card_7788" in r.get("warnings", "") for r in rows)
    for p in share.iterdir():
        data = gzip.open(p).read() if p.suffix == ".gz" else p.read_bytes()
        assert b"card_7788" not in data and b"778801" not in data and b"Melnyk" not in data, p.name
    # the listing: numbers on the console, names in the clinic table
    lines.clear()
    list_series(exp, log=lines.append, cases_csv=clinic / "cbct_cases_private.csv")
    assert "card_7788" not in "\n".join(lines) and "case 2" in "\n".join(lines)
    listed = _rows(clinic / "cbct_cases_private.csv")
    assert {r["case"] for r in listed} == {"card_778801", "card_778802", "card_778803", "card_778804"}
    # the private tables must stay outside the share
    with pytest.raises(AnonymizeError):
        anonymize_cbct(exp, share, clinic / "ids.csv", private_csv=share / "cbct_private.csv",
                       log=lambda *a: None)


@pytest.mark.parametrize("fields, want", [
    # dates and PatientAge on different sides of 18: no unambiguous age (08.11.2026)
    ({"PatientBirthDate": "20080311", "PatientAge": "018Y"}, ("", None, ["AGE_CONFLICT"])),
    ({"PatientBirthDate": "20080311", "PatientAge": "017Y"}, ("215M", "birth_and_study_dates", [])),
    ({"PatientAge": "015Y"}, ("015Y", "header_patient_age", ["MINOR_IN_YEARS"])),
    ({"PatientAge": "200M"}, ("200M", "header_patient_age", [])),
    ({"PatientAge": "045Y"}, ("045Y", "header_patient_age", [])),
    ({"PatientAge": "017Y"}, ("017Y", "header_patient_age", ["MINOR_IN_YEARS"])),      # M13: the boundary
    ({"PatientAge": "018Y"}, ("018Y", "header_patient_age", [])),
    ({"PatientAge": "17Y"}, ("017Y", "header_patient_age", ["MINOR_IN_YEARS"])),       # m5: not padded
    ({"PatientAge": " 17 y "}, ("017Y", "header_patient_age", ["MINOR_IN_YEARS"])),
    ({"PatientAge": "150 M"}, ("150M", "header_patient_age", [])),
    ({"PatientAge": "15"}, ("015Y", "header_patient_age", ["AGE_NO_UNIT", "MINOR_IN_YEARS"])),  # a minor's either way
    ({"PatientAge": "17"}, ("017Y", "header_patient_age", ["AGE_NO_UNIT", "MINOR_IN_YEARS"])),
    ({"PatientAge": "18"}, ("", None, ["AGE_NO_UNIT"])),                               # from 18: years or months?
    ({"PatientAge": "34"}, ("", None, ["AGE_NO_UNIT"])),                               # 34 may be months
    ({"PatientAge": "0017Y"}, ("017Y", "header_patient_age", ["MINOR_IN_YEARS"])),     # the recheck's forms
    ({"PatientAge": "15 years"}, ("015Y", "header_patient_age", ["MINOR_IN_YEARS"])),
    ({"PatientAge": "15 Y."}, ("015Y", "header_patient_age", ["MINOR_IN_YEARS"])),
    ({"PatientAge": "17yrs"}, ("017Y", "header_patient_age", ["MINOR_IN_YEARS"])),
    ({"PatientAge": "1.5Y"}, ("018M", "header_patient_age", [])),                      # under 18: in months
    ({"PatientAge": "1234Y"}, ("", None, ["AGE_UNREADABLE"])),
    ({"PatientAge": "about fifteen"}, ("", None, ["AGE_UNREADABLE"])),
    ({"PatientAge": "126Y"}, ("", None, ["AGE_IMPLAUSIBLE"])),                         # over the plausible maximum
    ({"PatientAge": "100Y"}, ("100Y", "header_patient_age", [])),                      # the maximum itself is plausible
    ({"PatientBirthDate": "19000101"}, ("", None, ["AGE_BIRTH_IMPLAUSIBLE"])),          # a placeholder: 126 years
    ({"PatientBirthDate": "19260310"}, ("100Y", "birth_and_study_dates", [])),          # the maximum itself: plausible
    ({"PatientBirthDate": "19250310"}, ("", None, ["AGE_BIRTH_IMPLAUSIBLE"])),          # 101 years
    ({"PatientBirthDate": "19000101", "PatientAge": "034Y"}, ("034Y", "header_patient_age", ["AGE_BIRTH_IMPLAUSIBLE"])),
    ({"PatientBirthDate": "1980-01-01"}, ("046Y", "birth_and_study_dates", [])),
    ({"PatientBirthDate": "01.01.1980"}, ("", None, ["AGE_BIRTH_UNREADABLE"])),        # not guessed
    ({"PatientBirthDate": "01.01.1980", "PatientAge": "046Y"},
     ("046Y", "header_patient_age", ["AGE_BIRTH_UNREADABLE"])),
    ({"PatientBirthDate": "20300101"}, ("", None, ["AGE_BIRTH_UNREADABLE"])),          # after the study
    ({"PatientBirthDate": "19800101", "PatientAge": "15"}, ("", None, ["AGE_CONFLICT"])),   # a minor whatever the unit
    ({"PatientBirthDate": "20200101", "PatientAge": "15"}, ("074M", "birth_and_study_dates", [])),  # both a minor's
    ({"PatientBirthDate": "19800101", "PatientAge": "34"}, ("046Y", "birth_and_study_dates", [])),
    ({"PatientBirthDate": "19800101", "PatientAge": "150"}, ("", None, ["AGE_CONFLICT"])),  # only 150 months plausible
    ({"PatientBirthDate": "19800101", "PatientAge": "1500"}, ("046Y", "birth_and_study_dates", [])),  # no reading is
    ({}, ("", None, ["AGE_UNKNOWN"]))])
def test_patient_characteristics(fields, want):
    """The decisions of 08.11.2026: the dates win over the header's age when both read and agree on the side of 18;
    a minor's age known only in whole years is kept with a warning; 'unknown' only without any age data - age data
    from which no unambiguous age follows is 'unreadable' (a number without a unit, a birth date in another form or
    after the study, the two on different sides of 18, an age over the plausible maximum)."""
    from types import SimpleNamespace

    from dentalct import volmeta

    hdr = SimpleNamespace(PatientSex="M", **fields)
    pc = volmeta.characteristics(hdr, "20260310")
    assert (pc["age"], pc["age_source"], pc["warnings"]) == (want[0], want[1],
                                                               [getattr(volmeta, w) for w in want[2]])
    assert pc["age_status"] == ("known" if want[0] else "unknown" if not fields else "unreadable")
    assert pc["sex"] == "M" and volmeta.characteristics(None, "20260310")["age_status"] == "unknown"


def test_predict_carries_the_sidecar(tmp_path, monkeypatch, phantom):
    """The de-identified sidecar of an anonymised volume reaches predict's output folder (where analyze finds
    it, next to ``<ID>_image.nii.gz``); one that belongs to another study is not copied."""
    from dentalct import predict, volmeta
    from dentalct.io import image_info, write_image, write_json

    ph = phantom

    class FakeModel:
        index_to_value = np.array(sorted({int(v) for v in np.unique(sitk.GetArrayFromImage(ph.labels))}),
                                  dtype=np.uint8)

    def fake_segment(img, model, roi=True, log=print, P=None):
        info = {"model": "model_ct.zip", "model_kind": "dentalct", "folds": ["0"], "model_sha256": "ab" * 32,
                "device": "cpu", "input": image_info(img), "warnings": []}
        return predict.SegResult(sitk.Image(ph.hu), sitk.Image(ph.labels), info)

    monkeypatch.setattr(predict, "segment", fake_segment)
    inp = tmp_path / "in" / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    doc = volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="150M", days_from_anchor="0", tech={},
                          info=image_info(ph.raw()), age_source="birth_and_study_dates")
    write_json(volmeta.sidecar_path(inp), doc)
    assert volmeta.sidecar_path(inp).name == "ABCDEFGH_cbct.json"
    out = tmp_path / "out"
    predict.run_segmentation(inp, FakeModel(), out, study="ABCDEFGH_cbct", postprocess=False, log=lambda *a: None)
    assert volmeta.read_sidecar(out / "ABCDEFGH_cbct_image.nii.gz") == doc
    # a sidecar of another study next to the input: its age would be lost - predict stops (S-3)
    write_json(volmeta.sidecar_path(inp), {**doc, "study_id": "ZZZZZZZZ_cbct"})
    other = tmp_path / "other"
    with pytest.raises(ValueError, match="another study"):
        predict.run_segmentation(inp, FakeModel(), other, study="ABCDEFGH_cbct", postprocess=False, log=lambda *a: None)
    assert not other.exists()
