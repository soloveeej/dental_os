"""Етап 2, крок 2: знеособлення й ID — ``dentalceph import`` / ``redact`` (рішення 30.10; Р2 і Р3 від 06.11.2026; огляд
кроку 2) — на синтетичних файлах.  Вигадані імена, ID, дати, установи й назви файлів не з'являються ні в спільній теці
(копії, види, заготовки файлу точок, маніфест), ні в ``ceph_pending/``, звідки файли туди переходять, ні в
повідомленнях; ID — за правилами dental-ct, і той самий ID — лише тому самому пацієнтові; копія показується так само,
як оригінал, і дає ті самі блоки файлу точок; вшитий текст — підтвердження лікаря чи зафарбовування областей.  Номери
справ і пацієнтів — явно вигадані (T-…, SYN-…)."""

import copy
import csv
import hashlib
import io
import json
import os
import tempfile
import unicodedata
import zipfile
from pathlib import Path

import jsonschema
import numpy as np
import pydicom
import pytest
from PIL import Image, PngImagePlugin
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian

from dentalceph import deid as D
from dentalceph import imageio as IO
from dentalceph.cli import main
from dentalceph.measure import measure_case, validate_input, write_case
from dentalceph.phantoms import tracing_to_input
from dentalceph.prior_journal import read_records
from dicom_synth import FAKE_ID, FAKE_NAME, FAKE_SERIAL, make_dicom

SCHEMA_DIR = Path(IO.__file__).parent / "schema"
# лише довгі рядки: короткі (номер справи, дата без століття) можуть випадково трапитися в хешах і UID
SECRETS = (FAKE_NAME, "Testenko", "Ivanna", FAKE_ID, FAKE_SERIAL, "Clinic Testova", "Kyivska street", "Dr^House",
           "19900101", "20260101", "20250101", "TESTENKO PRIV")


def _ids_csv(base):
    return base / "clinic" / "ids.csv"


def _pend(base):
    return base / "clinic" / D.PENDING_DIR


def _run(src, base, **kw):
    logs = []
    s = D.import_images(src, base / "dst", _ids_csv(base), log=logs.append, **kw)
    return s, logs


def _redact(base, name, **kw):
    kw.setdefault("log", lambda *_: None)
    return D.redact(base / "dst", name, _ids_csv(base), **kw)


def _csv(p):
    with open(p, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _files_of(base):
    """Рядки файлів таблиці ID (без рядків якоря, R-ANON-07)."""
    return [r for r in _csv(_ids_csv(base)) if r["jaw"] != "anchor"]


def _anchors_of(base):
    return {r["anon_id"]: r["anchor_date"] for r in _csv(_ids_csv(base)) if r["jaw"] == "anchor"}


def _sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _no_secrets(base: Path, logs=(), extra=()):
    """Ні в спільній теці, ні в ceph_pending/ (звідти файли переходять до спільної), ні в повідомленнях."""
    blobs = [(p.name, p.read_bytes()) for d in (base / "dst", _pend(base)) if d.exists()
             for p in d.rglob("*") if p.is_file()]
    blobs += [("log", "\n".join(logs).encode("utf-8"))]
    for name, b in blobs:
        for s in SECRETS + tuple(extra):
            assert s.encode("utf-8") not in b, (s, name)
            assert s.encode("utf-16-le") not in b, (s, name)


def _identified_dicom(path, **kw):
    """DICOM з усім, що не має вийти: імена, ID, дати, установа, оператор, описи, вільний текст біля калібрування,
    вікна й LUT, приватний тег, накладка, мініатюра."""
    extra = {"StudyDate": "20260101", "PatientBirthDate": "19900101", "PatientSex": "F",
             "InstitutionAddress": "Kyivska street 1", "OperatorsName": "Dr^House", "ReferringPhysicianName": "Dr^House",
             "StudyDescription": "Testenko ceph", "SeriesDescription": FAKE_NAME, "ImageComments": FAKE_NAME,
             "AccessionNumber": "ACC20260101", "StudyInstanceUID": "1.2.3.20260101.1", "SeriesInstanceUID": "1.2.3.4",
             "AcquisitionDateTime": "20260101101010", "WindowCenterWidthExplanation": "Testenko window",
             "RescaleType": "Testenko"}
    extra.update(kw.pop("extra", {}))
    kw.setdefault("window", (2048, 4096))
    kw.setdefault("voi_lut", (0, 16, [int(v) for v in np.linspace(0, 65535, 4096)]))
    p = make_dicom(path, pixel_spacing=[0.1, 0.1], imager_pixel_spacing=[0.11, 0.11], magnification=1.1,
                   calibration_type="GEOMETRY", calibration_description="plane of Testenko",
                   manufacturer="ACME Clinic Testova", model="Ceph Testenko", serial=FAKE_SERIAL, burned_in="NO",
                   extra=extra, **kw)
    ds = pydicom.dcmread(p)
    ds.VOILUTSequence[0].LUTExplanation = "Testenko LUT"
    ds.add_new(0x00090010, "LO", "TESTENKO PRIV")
    ds.add_new(0x00091010, "LO", FAKE_NAME)
    ds.add_new(0x60000010, "US", ds.Rows)
    ds.add_new(0x60000011, "US", ds.Columns)
    ds.add_new(0x60003000, "OW", np.zeros(ds.Rows * ds.Columns // 8, np.uint8).tobytes())
    icon = Dataset()
    icon.Rows, icon.Columns, icon.SamplesPerPixel, icon.PhotometricInterpretation = 4, 4, 1, "MONOCHROME2"
    icon.BitsAllocated, icon.BitsStored, icon.HighBit, icon.PixelRepresentation = 8, 8, 7, 0
    icon.PixelData = FAKE_NAME.encode()[:16].ljust(16, b"x")
    ds.IconImageSequence = Sequence([icon])
    ds.save_as(p, enforce_file_format=True)
    return p


def _modality_lut_dicom(path, lut_type="US"):
    """Modality LUT послідовністю (а не Rescale): дескриптор, тип, дані й вільний текст LUT Explanation."""
    p = make_dicom(path, pixel_spacing=[0.1, 0.1])
    ds = pydicom.dcmread(p)
    it = Dataset()
    it.add_new(0x00283002, "US", [4096, 0, 16])                                     # LUT Descriptor
    it.add_new(0x00283003, "LO", "Testenko LUT")                                    # LUT Explanation
    it.add_new(0x00283004, "LO", lut_type)                                          # Modality LUT Type
    it.add_new(0x00283006, "US", [int(v) for v in np.linspace(0, 65535, 4096)])     # LUT Data
    ds.ModalityLUTSequence = Sequence([it])
    ds.save_as(p, enforce_file_format=True)
    return p


# --------------------------------------------------------------------------------------------- privacy (Р2)
def test_dicom_whitelist_copy_leaks_nothing(tmp_path):
    """Р2: далі йде нова копія з пікселів і технічних атрибутів білого списку — ні імені, ні ID, ні дат, ні установи,
    оператора, описів, тексту біля калібрування, вікна й LUT, ні приватних тегів, накладок, мініатюр; назви справи
    й файлу — лише в таблицях клініки."""
    case = tmp_path / "export" / "Testenko_Ivanna_T001"
    case.mkdir(parents=True)
    _identified_dicom(case / "Testenko^Ivanna.dcm")
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 1 and s["errors"] == 0
    _no_secrets(tmp_path, logs)
    copy_ = next(_pend(tmp_path).glob("*_ceph.dcm"))
    ds = pydicom.dcmread(copy_)
    kept = {el.keyword for el in ds}
    for kw in ("InstitutionAddress", "OperatorsName", "StudyDescription", "SeriesDescription", "ImageComments",
               "AcquisitionDateTime", "WindowCenterWidthExplanation", "RescaleType", "IconImageSequence",
               "DeviceSerialNumber", "PixelSpacingCalibrationDescription", "InstitutionName", "OverlayData"):
        assert kw not in kept, kw
    assert not any(el.tag.is_private for el in ds) and not any(el.tag.group == 0x6000 for el in ds)
    assert ds.PatientName == ds.PatientID == copy_.name[:8] and ds.StudyDate == "" and ds.PatientBirthDate == ""
    assert ds.PatientIdentityRemoved == "YES" and ds.file_meta.TransferSyntaxUID == ExplicitVRLittleEndian
    assert ds.Manufacturer.startswith("anon:") and ds.ManufacturerModelName.startswith("anon:")
    assert "LUTExplanation" not in ds.VOILUTSequence[0] and ds.VOILUTSequence[0].LUTData
    orig = pydicom.dcmread(case / "Testenko^Ivanna.dcm")
    assert ds.SOPInstanceUID != orig.SOPInstanceUID and ds.StudyInstanceUID != orig.StudyInstanceUID
    # the clinic's tables hold what the copy does not
    priv = _csv(tmp_path / "clinic" / "ceph_private.csv")[0]
    assert priv["patient_name"] == FAKE_NAME and priv["patient_id"] == FAKE_ID and priv["study_date"] == "20260101"
    assert priv["device_serial"] == FAKE_SERIAL and priv["case"] == "Testenko_Ivanna_T001"
    ids = _files_of(tmp_path)
    assert list(ids[0]) == D.MAPPING_FIELDS and ids[0]["jaw"] == "ceph" and ids[0]["case"] == "Testenko_Ivanna_T001"
    assert _anchors_of(tmp_path) == {ids[0]["anon_id"]: "2026-01-01"}       # the first dated ceph sets it


def test_free_text_in_code_elements_is_not_copied(tmp_path):
    """Огляд кроку 2 (5): рядкові коди (CS) і тип Modality LUT — лише відомі значення: вписане туди ім'я не
    переходить ні в копію, ні в маніфест; копія показується й міряє так само."""
    src = tmp_path / "export"
    for n in ("a", "b"):
        (src / n).mkdir(parents=True)
    make_dicom(src / "a" / "x.dcm", pixel_spacing=[0.1, 0.1], rescale=(1.0, 0.0),
               extra={"ViewPosition": "TESTENKO IVANNA", "PatientOrientation": ["TESTENKO", "IVANNA"],
                      "ConversionType": "TESTENKO", "PresentationIntentType": "TESTENKO IVANNA",
                      "PixelSpacingCalibrationType": "TESTENKO", "Modality": "TESTENKO",
                      "VOILUTFunction": "TESTENKO", "PixelIntensityRelationship": "TESTENKO"})
    _modality_lut_dicom(src / "b" / "x.dcm", lut_type="Testenko")
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 2 and s["errors"] == 0, logs
    _no_secrets(tmp_path, logs, extra=("TESTENKO", "IVANNA"))
    for row in s["rows"]:
        assert row["view_position"] == "" and row["modality"] in ("", "DX")
        c = IO.read_image(_pend(tmp_path) / row["file"])
        o = IO.read_image(src / _csv_case(tmp_path, row) / "x.dcm")
        assert np.allclose(o.display, c.display, atol=1e-6)
        assert IO.input_blocks(o)["scale"] == IO.input_blocks(c)["scale"]
    lut = pydicom.dcmread(_pend(tmp_path) / s["rows"][1]["file"]).ModalityLUTSequence[0]
    assert "ModalityLUTType" not in lut and "LUTExplanation" not in lut and lut.LUTData


def _png_chunks(data: bytes) -> list:
    out, i = [], 8
    while i < len(data):
        n = int.from_bytes(data[i:i + 4], "big")
        out.append(data[i + 4:i + 8].decode("ascii"))
        i += 12 + n
    return out


@pytest.mark.parametrize("fmt", ["png", "jpeg", "tiff"])
def test_raster_copy_has_only_pixels(tmp_path, fmt):
    """Растр: PNG лише з IHDR, pHYs, IDAT, IEND — без текстових блоків, EXIF, XMP, ICC, коментаря JPEG і тегів
    TIFF з іменем; назва файлу (ім'я пацієнта) — лише в таблицях клініки."""
    src = tmp_path / "export"
    src.mkdir()
    a = (np.arange(64 * 80) % 251).reshape(64, 80).astype(np.uint8)
    im = Image.fromarray(a)
    ex = im.getexif()
    ex[0x013B] = FAKE_NAME                                      # Artist
    ex[0x010E] = "Testenko 20260101"                            # ImageDescription
    path = src / f"Testenko_Ivanna.{ 'jpg' if fmt == 'jpeg' else fmt }"
    if fmt == "png":
        info = PngImagePlugin.PngInfo()
        info.add_text("Author", FAKE_NAME)
        info.add_text("Comment", "Testenko", zip=True)
        info.add_itxt("Description", "Clinic Testova", lang="uk")
        im.save(path, pnginfo=info, exif=ex.tobytes(), icc_profile=b"Testenko" * 20, dpi=(300, 300))
    elif fmt == "jpeg":
        im.save(path, quality=95, exif=ex.tobytes(), comment=FAKE_NAME, dpi=(300, 300))
    else:
        im.save(path, tiffinfo={270: "Testenko 20260101", 315: FAKE_NAME}, dpi=(300, 300))
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 1, logs
    _no_secrets(tmp_path, logs)
    copy_ = next(_pend(tmp_path).glob("*_ceph.png"))
    assert set(_png_chunks(copy_.read_bytes())) <= {"IHDR", "pHYs", "IDAT", "IEND"}
    assert set(_png_chunks(next(_pend(tmp_path).glob("*_view.png")).read_bytes())) <= {"IHDR", "IDAT", "IEND"}
    o, c = IO.read_image(path), IO.read_image(copy_)
    assert np.allclose(o.display, c.display, atol=1e-6)


def test_private_tables_stay_outside_and_the_folders_do_not_nest(tmp_path):
    """Таблиці клініки (ID, приватна, сіль, пари) і ceph_pending/ — поза текою копій, і за іншим регістром назви теж
    (APFS на Mac його не розрізняє, огляд кроку 2, 8); тека копій — не всередині вхідної й не в ceph_pending/;
    оригінали — не всередині теки копій."""
    src = tmp_path / "export"
    src.mkdir()
    make_dicom(src / "a.dcm")
    dst = tmp_path / "dst"
    dst.mkdir()
    for kw, code in ((dict(ids=dst / "ids.csv"), "private_inside_dst"),
                     (dict(ids=tmp_path / "DST" / "ids.csv"), "private_inside_dst"),
                     (dict(salt_csv=dst / "salt.csv"), "private_inside_dst"),
                     (dict(private_csv=dst / "sub" / "p.csv"), "private_inside_dst"),
                     (dict(pairs_csv=dst / "pairs.csv"), "private_inside_dst"),
                     (dict(dst=src / "dst"), "dst_inside_src"),
                     (dict(dst=tmp_path / "clinic" / D.PENDING_DIR / "share"), "dst_inside_pending")):
        args = {"dst": dst, "ids": tmp_path / "clinic" / "ids.csv", **kw}
        with pytest.raises(D.DeidError) as e:
            D.import_images(src, args.pop("dst"), args.pop("ids"), log=lambda *_: None, **args)
        assert e.value.code == code, kw
    inner = tmp_path / "share" / "export"
    inner.mkdir(parents=True)
    make_dicom(inner / "a.dcm")
    with pytest.raises(D.DeidError) as e:
        D.import_images(inner, tmp_path / "share", tmp_path / "ids.csv", log=lambda *_: None)
    assert e.value.code == "src_inside_dst"
    assert not list(dst.iterdir()) and not (tmp_path / "clinic").exists() and not (tmp_path / "ids.csv").exists()
    # a symlink to the shared folder is the shared folder
    (tmp_path / "link").symlink_to(dst, target_is_directory=True)
    with pytest.raises(D.DeidError) as e:
        D.import_images(src, dst, tmp_path / "link" / "ids.csv", log=lambda *_: None)
    assert e.value.code == "private_inside_dst"


def test_pending_holds_the_unchecked_copies(tmp_path):
    """Огляд кроку 2 (2): до перевірки вшитого тексту копія, вид і заготовка — у ceph_pending/ поруч з ids.csv (у
    клініці); у спільній теці — лише маніфест; після перевірки — усе там."""
    src = tmp_path / "export"
    src.mkdir()
    make_dicom(src / "a.dcm", pixel_spacing=[0.1, 0.1])
    s, _ = _run(src, tmp_path)
    r = s["rows"][0]
    name = f"{r['anon_id']}_{r['tag']}"
    assert sorted(p.name for p in (tmp_path / "dst").iterdir()) == [D.MANIFEST]
    assert sorted(p.name for p in _pend(tmp_path).iterdir()) == sorted([r["file"], r["view"], r["landmarks"]])
    assert (r["file"], r["view"], r["landmarks"]) == (f"{name}.dcm", f"{name}_view.png", f"{name}_landmarks.json")
    _redact(tmp_path, name, no_text=True)
    assert not list(_pend(tmp_path).iterdir())
    assert sorted(p.name for p in (tmp_path / "dst").iterdir()) == sorted([D.MANIFEST, r["file"], r["view"],
                                                                           r["landmarks"]])


# ----------------------------------------------------------------------------------------- IDs (dental-ct rules)
def _ids(base, rows, encoding="utf-8"):
    p = _ids_csv(base)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding=encoding) as fh:
        w = csv.DictWriter(fh, fieldnames=D.MAPPING_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return p


def _row(anon, jaw, case, sha=None):
    return {"anon_id": anon, "jaw": jaw, "case": case, "source": "x", "sha256": sha or anon.lower() * 8,
            "anonymized_at": "2026-01-01T00:00:00"}


def test_ids_follow_the_shared_table(tmp_path):
    """ID: справа з тією самою назвою (без регістру й роздільників) — ID сканів; таблиця пар; PatientID = назва справи
    КПКТ — її ID (моє розширення правила dental-ct на всі справи таблиці); інакше — новий, 8 знаків A–Z і 0–9."""
    _ids(tmp_path, [_row("AAAA1111", "upper", "T-001"), _row("BBBB2222", "cbct", "T-002"),
                    _row("CCCC3333", "lower", "T-003")])
    src = tmp_path / "export"
    for name in ("t 001", "Synthpair", "unknown", "fresh"):
        (src / name).mkdir(parents=True)
    make_dicom(src / "t 001" / "a.dcm", identifiers=False)
    make_dicom(src / "Synthpair" / "a.dcm", identifiers=False)
    make_dicom(src / "unknown" / "a.dcm", extra={"PatientID": "T-002"})
    make_dicom(src / "fresh" / "a.dcm", identifiers=False)
    pairs = tmp_path / "clinic" / "pairs.csv"
    pairs.write_text("ceph_case,case\nsynthpair,T-003\n", encoding="utf-8")
    s, logs = _run(src, tmp_path, pairs_csv=pairs)
    assert s["imported"] == 4, logs
    got = {r["id_source"]: r["anon_id"] for r in s["rows"]}
    assert got["same_case_name"] == "AAAA1111" and got["pairs_table"] == "CCCC3333"
    assert got["dicom_patient_id"] == "BBBB2222"
    assert got["new"] not in ("AAAA1111", "BBBB2222", "CCCC3333") and len(got["new"]) == 8
    assert got["new"].isalnum() and got["new"].upper() == got["new"]
    ids = _files_of(tmp_path)
    assert len(ids) == 3 + 4 and all(r["jaw"] == "ceph" for r in ids[3:])


def test_case_name_wins_over_patient_id_but_is_flagged(tmp_path):
    """Назва справи важить більше за PatientID (порядок dental-ct); коли PatientID — назва іншої справи таблиці, у
    маніфесті й повідомленні — позначка (огляд кроку 2, 1; питання Р7)."""
    _ids(tmp_path, [_row("AAAA1111", "upper", "T-004"), _row("BBBB2222", "cbct", "T-005")])
    src = tmp_path / "export" / "T-004"
    src.mkdir(parents=True)
    make_dicom(src / "a.dcm", extra={"PatientID": "T-005"})
    s, logs = _run(tmp_path / "export", tmp_path)
    r = s["rows"][0]
    assert (r["anon_id"], r["id_source"]) == ("AAAA1111", "same_case_name")
    assert "patient_id_is_other_case" in r["notes"] and any("іншої справи" in m for m in logs)


def test_same_case_name_other_patient_is_refused(tmp_path):
    """Огляд кроку 2 (1): справа з назвою наявної, але з PatientID, якого цей ID ще не мав, — помилка, нічого не
    записано; той самий пацієнт (PatientID без регістру й роздільників) — наступний знімок під тим самим ID."""
    for d, n, pid, date in (("e1", "T-006", "SYN-P1", "20250101"), ("e2", "t006", "SYN-P2", "20260101"),
                            ("e3", "T-006", "syn p1", "20270101")):
        (tmp_path / d / n).mkdir(parents=True)
        make_dicom(tmp_path / d / n / "a.dcm", extra={"PatientID": pid, "StudyDate": date})
    s1, _ = _run(tmp_path / "e1", tmp_path)
    n_ids, n_rows = len(_csv(_ids_csv(tmp_path))), len(D.read_manifest(tmp_path / "dst"))
    s2, logs = _run(tmp_path / "e2", tmp_path)
    assert s2["imported"] == 0 and s2["errors"] == 1 and any("case_other_patient" in m for m in logs)
    assert len(_csv(_ids_csv(tmp_path))) == n_ids and len(D.read_manifest(tmp_path / "dst")) == n_rows
    assert len(list(_pend(tmp_path).iterdir())) == 3
    s3, _ = _run(tmp_path / "e3", tmp_path)
    assert s3["imported"] == 1 and s3["rows"][0]["anon_id"] == s1["rows"][0]["anon_id"]
    assert s3["rows"][0]["tag"] == "ceph2"


def test_partly_missing_patient_id_is_refused(tmp_path):
    """Огляд кроку 2 (1): у справі частина DICOM без PatientID — не видно, чи це той самий пацієнт: помилка."""
    case = tmp_path / "export" / "T-007"
    case.mkdir(parents=True)
    make_dicom(case / "a.dcm", extra={"PatientID": "SYN-P3"})
    make_dicom(case / "b.dcm", identifiers=False)
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 0 and s["errors"] == 1 and any("case_patient_id_partly_missing" in m for m in logs)
    assert not _ids_csv(tmp_path).exists()


def test_raster_by_case_name_is_flagged(tmp_path):
    """Огляд кроку 2 (1): растр (без PatientID), що взяв ID за назвою справи, у якої вже є знімки ТРГ, — позначка
    в маніфесті й повідомленні; перший знімок ТРГ справи — без позначки (правило dental-ct)."""
    _ids(tmp_path, [_row("DDDD4444", "cbct", "T-009")])
    for d, n in (("e1", "T-008"), ("e2", "T-008"), ("e2", "T-009")):
        (tmp_path / d / n).mkdir(parents=True, exist_ok=True)
    make_dicom(tmp_path / "e1" / "T-008" / "a.dcm", extra={"PatientID": "SYN-P4"})
    Image.fromarray(np.full((20, 30), 60, np.uint8)).save(tmp_path / "e2" / "T-008" / "x.png")
    Image.fromarray(np.full((20, 30), 70, np.uint8)).save(tmp_path / "e2" / "T-009" / "x.png")
    s1, _ = _run(tmp_path / "e1", tmp_path)
    s2, logs = _run(tmp_path / "e2", tmp_path)
    by = {r["anon_id"]: r for r in s2["rows"]}
    assert set(by) == {s1["rows"][0]["anon_id"], "DDDD4444"}
    assert "id_by_name_unverified" in by[s1["rows"][0]["anon_id"]]["notes"] and by[s1["rows"][0]["anon_id"]]["tag"] == "ceph2"
    assert "id_by_name_unverified" not in by["DDDD4444"]["notes"]
    assert sum("той самий пацієнт" in m for m in logs) == 1


def test_a_case_mixing_patients_is_refused(tmp_path):
    """Справа зі знімками різних PatientID дала б одному ID двох людей — помилка, нічого не записано."""
    src = tmp_path / "export" / "mixed"
    src.mkdir(parents=True)
    make_dicom(src / "a.dcm", extra={"PatientID": "SYN-1"})
    make_dicom(src / "b.dcm", extra={"PatientID": "SYN-2"})
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 0 and s["errors"] == 1 and any("case_mixes_patients" in m for m in logs)
    assert not _ids_csv(tmp_path).exists()
    assert not list(_pend(tmp_path).glob("*.dcm"))


def test_files_under_different_ids_are_refused(tmp_path):
    """Справа з файлами, уже імпортованими під різними ID, — помилка (не вирішуємо, чий це пацієнт)."""
    for n in ("A", "B"):
        (tmp_path / "e1" / n).mkdir(parents=True)
        make_dicom(tmp_path / "e1" / n / f"{n}.dcm", identifiers=False)
    s1, _ = _run(tmp_path / "e1", tmp_path)
    assert len({r["anon_id"] for r in s1["rows"]}) == 2
    (tmp_path / "e2" / "C").mkdir(parents=True)
    for n in ("A", "B"):
        (tmp_path / "e2" / "C" / f"{n}.dcm").write_bytes((tmp_path / "e1" / n / f"{n}.dcm").read_bytes())
    s2, logs = _run(tmp_path / "e2", tmp_path)
    assert s2["errors"] == 1 and any("case_files_have_different_ids" in m for m in logs)


def test_unicode_case_names_match(tmp_path):
    """Огляд кроку 2 (15): назва теки, розкладена (NFD, так пишуть macOS і zip), — та сама, що складена (NFC) у
    таблиці."""
    nfc = unicodedata.normalize("NFC", "Синтетичний Йосип")
    nfd = unicodedata.normalize("NFD", "синтетичний_йосип")
    assert nfc != nfd and D.norm_key(nfc) == D.norm_key(nfd)
    _ids(tmp_path, [_row("EEEE5555", "cbct", nfc)])
    (tmp_path / "export" / nfd).mkdir(parents=True)
    make_dicom(tmp_path / "export" / nfd / "a.dcm", identifiers=False)
    s, _ = _run(tmp_path / "export", tmp_path)
    assert (s["rows"][0]["anon_id"], s["rows"][0]["id_source"]) == ("EEEE5555", "same_case_name")


def test_bom_tables_are_read(tmp_path):
    """Огляд кроку 2 (3): ids.csv, збережений Excel (UTF-8 з BOM), читається; нові рядки — під тим самим заголовком."""
    _ids(tmp_path, [_row("FFFF6666", "cbct", "T-010")], encoding="utf-8-sig")
    (tmp_path / "export" / "T-010").mkdir(parents=True)
    make_dicom(tmp_path / "export" / "T-010" / "a.dcm", identifiers=False)
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 1 and s["rows"][0]["anon_id"] == "FFFF6666", logs
    ids = _files_of(tmp_path)
    assert [r["anon_id"] for r in ids] == ["FFFF6666", "FFFF6666"] and ids[1]["jaw"] == "ceph"


def test_ids_table_alone_gives_tags_and_files(tmp_path):
    """Огляд кроку 2 (14): без ceph_private.csv рядки ТРГ з ids.csv теж дають номери знімків і «той самий файл»."""
    case = tmp_path / "export" / "T-011"
    case.mkdir(parents=True)
    make_dicom(case / "a.dcm", identifiers=False)
    make_dicom(case / "b.dcm", identifiers=False, extra={"StudyDate": "20270101"})
    _ids(tmp_path, [_row("GGGG7777", "ceph", "T-011", sha=_sha(case / "a.dcm")),
                    _row("GGGG7777", "ceph2", "T-011", sha="0" * 64)])
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 2, logs
    tags = {_csv_source(tmp_path, r): (r["anon_id"], r["tag"], r["id_source"]) for r in s["rows"]}
    assert tags["a.dcm"] == ("GGGG7777", "ceph", "same_file") and tags["b.dcm"][:2] == ("GGGG7777", "ceph3")
    assert len(_files_of(tmp_path)) == 3                                # a.dcm is already in the table


def _csv_source(base, row):
    return Path(next(r["source"] for r in _csv(base / "clinic" / "ceph_private.csv")
                     if r["file"] == row["file"] and r["status"] == "imported")).name


def test_tags_by_date_days_and_reruns(tmp_path):
    """Знімки пацієнта — ceph, ceph2 … за датою (і в ids.csv); у маніфесті дні від першого (дат немає); повторний
    запуск нічого не дописує; той самий файл в іншій справі — той самий знімок; копію видалено — відтворено з тим
    самим ID і назвою, вшитий текст знову не перевірено; новий знімок — наступний номер; той самий файл двічі — один
    знімок."""
    case = tmp_path / "export" / "T-012"
    case.mkdir(parents=True)
    make_dicom(case / "a_late.dcm", extra={"StudyDate": "20260101"})
    make_dicom(case / "b_early.dcm", extra={"StudyDate": "20250101"})
    (case / "c_same_as_b.dcm").write_bytes((case / "b_early.dcm").read_bytes())
    s, logs = _run(tmp_path / "export", tmp_path)
    assert (s["imported"], s["already"]) == (2, 1), logs
    priv = {r["tag"]: r for r in _csv(tmp_path / "clinic" / "ceph_private.csv") if r["status"] == "imported"}
    assert priv["ceph"]["source"].endswith("b_early.dcm") and priv["ceph2"]["source"].endswith("a_late.dcm")
    assert sorted(r["jaw"] for r in _files_of(tmp_path)) == ["ceph", "ceph2"]
    man = D.read_manifest(tmp_path / "dst")
    anon = priv["ceph"]["anon_id"]
    assert man[f"{anon}_ceph.dcm"]["days_from_anchor"] == "0"
    assert man[f"{anon}_ceph2.dcm"]["days_from_anchor"] == "365"
    n_ids, n_priv = len(_csv(_ids_csv(tmp_path))), len(_csv(tmp_path / "clinic" / "ceph_private.csv"))
    (tmp_path / "export" / "other").mkdir()
    (tmp_path / "export" / "other" / "x.dcm").write_bytes((case / "a_late.dcm").read_bytes())
    s2, _ = _run(tmp_path / "export", tmp_path)
    assert (s2["imported"], s2["already"], s2["errors"]) == (0, 4, 0)
    assert len(_csv(_ids_csv(tmp_path))) == n_ids
    assert len(_csv(tmp_path / "clinic" / "ceph_private.csv")) == n_priv
    (tmp_path / "export" / "other" / "x.dcm").unlink()
    _redact(tmp_path, f"{anon}_ceph2", no_text=True)
    (tmp_path / "dst" / f"{anon}_ceph2.dcm").unlink()
    s3, _ = _run(tmp_path / "export", tmp_path)
    assert s3["imported"] == 1 and s3["rows"][0]["file"] == f"{anon}_ceph2.dcm"
    assert s3["rows"][0]["burned_in_text"] == "unchecked" and (_pend(tmp_path) / f"{anon}_ceph2.dcm").exists()
    assert len(_csv(_ids_csv(tmp_path))) == n_ids
    make_dicom(case / "d_new.dcm", extra={"StudyDate": "20270101"})
    s4, _ = _run(tmp_path / "export", tmp_path)
    assert [r["tag"] for r in s4["rows"]] == ["ceph3"] and s4["rows"][0]["anon_id"] == anon


# ------------------------------------------------------------------------------------- robustness (огляд, 3 і 6)
def test_unexpected_errors_do_not_stop_the_batch(tmp_path, monkeypatch):
    """Огляд кроку 2 (3): пошкоджений zip і будь-який несподіваний виняток (тут — зі шляхом і ім'ям у тексті) — помилка
    лише цієї справи чи цього знімка з кодом типу; решта імпортується; у повідомленнях — ні шляху, ні імені."""
    src = tmp_path / "export"
    src.mkdir()
    (src / "Testenko_broken.zip").write_bytes(b"PK\x03\x04 not really a zip")
    for n in ("T-013", "T-014"):
        (src / n).mkdir()
        make_dicom(src / n / f"{n}.dcm")
    make_dicom(src / "T-013" / "T-013b.dcm")                    # the same case: imported after the failure
    real = D._import_one

    def boom(f, *a, **k):
        if f.path.name == "T-013.dcm":
            raise FileNotFoundError(f"{tmp_path}/Testenko/{f.path}")
        return real(f, *a, **k)

    monkeypatch.setattr(D, "_import_one", boom)
    s, logs = _run(src, tmp_path)
    assert (s["imported"], s["errors"]) == (2, 2), logs
    priv = _csv(tmp_path / "clinic" / "ceph_private.csv")
    assert {r["reason"] for r in priv if r["status"] == "error"} == {"unexpected_BadZipFile",
                                                                     "unexpected_FileNotFoundError"}
    assert sorted(_csv_source(tmp_path, r) for r in s["rows"]) == ["T-013b.dcm", "T-014.dcm"]
    assert not any("Testenko" in m or str(tmp_path) in m for m in logs)


def test_failed_writes_leave_no_orphans(tmp_path, monkeypatch):
    """Огляд кроку 2 (6): таблицю не записано — копії, виду й заготовки немає (ні тимчасових файлів); наступний запуск
    імпортує знімок як новий."""
    (tmp_path / "export" / "T-015").mkdir(parents=True)
    make_dicom(tmp_path / "export" / "T-015" / "a.dcm")
    real = D._append_csv

    def boom(path, *a, **k):
        if Path(path).name == "ids.csv":
            raise OSError("disk full")
        return real(path, *a, **k)

    monkeypatch.setattr(D, "_append_csv", boom)
    s, logs = _run(tmp_path / "export", tmp_path)
    assert (s["imported"], s["errors"]) == (0, 1) and any("unexpected_OSError" in m for m in logs)
    assert not list(_pend(tmp_path).iterdir()) and not D.read_manifest(tmp_path / "dst")
    monkeypatch.undo()
    s2, _ = _run(tmp_path / "export", tmp_path)
    assert s2["imported"] == 1 and len(list(_pend(tmp_path).iterdir())) == 3


def test_lost_manifest_rows_are_restored(tmp_path):
    """Огляд кроку 2 (6): копія є, а рядка маніфесту немає — рядок відновлено з оригіналу: у ceph_pending/ —
    unchecked, у спільній теці — checked (як саме перевірено — невідомо)."""
    src = tmp_path / "export"
    for n in ("T-016", "T-017"):
        (src / n).mkdir(parents=True)
        make_dicom(src / n / "a.dcm", pixel_spacing=[0.1, 0.1])
    s, _ = _run(src, tmp_path)
    by_case = {_csv_case(tmp_path, r): r for r in s["rows"]}
    a, b = by_case["T-016"], by_case["T-017"]
    _redact(tmp_path, f"{b['anon_id']}_{b['tag']}", no_text=True)
    (tmp_path / "dst" / D.MANIFEST).unlink()
    s2, logs = _run(src, tmp_path)
    assert (s2["imported"], s2["restored"], s2["errors"]) == (0, 2, 0), logs
    man = D.read_manifest(tmp_path / "dst")
    assert man[a["file"]]["burned_in_text"] == "unchecked" and man[a["file"]]["scale_method"] == "pixel_spacing"
    assert (man[b["file"]]["burned_in_text"], man[b["file"]]["redacted_regions"]) == ("checked", "")
    s3, _ = _run(src, tmp_path)
    assert (s3["already"], s3["restored"]) == (2, 0)


def test_zip_cases_and_unsafe_paths(tmp_path, monkeypatch):
    """zip — справа: знімок у ньому імпортовано (джерело — «zip::член»); zip з «..» — помилка, нічого не розпаковано
    поза тимчасовою текою; тимчасові теки прибрано."""
    src = tmp_path / "export"
    src.mkdir()
    one = make_dicom(tmp_path / "one.dcm", pixel_spacing=[0.1, 0.1])
    with zipfile.ZipFile(src / "T-018.zip", "w") as z:
        z.write(one, "disc/IMG0001.dcm")
    with zipfile.ZipFile(src / "T-019.zip", "w") as z:
        z.writestr("../evil.dcm", one.read_bytes())
    made, real = [], tempfile.mkdtemp
    (tmp_path / "tmpz").mkdir()

    def mk(*a, **k):
        made.append(Path(real(dir=tmp_path / "tmpz", prefix=k.get("prefix", "z"))))
        return str(made[-1])

    monkeypatch.setattr(D.tempfile, "mkdtemp", mk)
    s, logs = _run(src, tmp_path)
    assert (s["imported"], s["errors"]) == (1, 1), logs
    priv = _csv(tmp_path / "clinic" / "ceph_private.csv")
    assert next(r for r in priv if r["status"] == "imported")["source"].endswith("T-018.zip::disc/IMG0001.dcm")
    assert next(r for r in priv if r["status"] == "error")["reason"] == "zip_unsafe_path"
    assert len(made) == 2 and not any(d.exists() for d in made)
    assert not (tmp_path / "evil.dcm").exists() and not (src / "evil.dcm").exists()


# ------------------------------------------------------------------------------------- DICOM copy fidelity
def _jpeg_dicom(path):
    from pydicom.encaps import encapsulate
    from pydicom.uid import JPEGBaseline8Bit

    a = np.tile(np.linspace(0, 255, 50), (40, 1)).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, format="JPEG", quality=95)
    p = make_dicom(path, bits_stored=8, bits_allocated=8, pixel_spacing=[0.1, 0.1])
    ds = pydicom.dcmread(p)
    ds.PixelData = encapsulate([buf.getvalue()])
    ds["PixelData"].VR = "OB"
    ds.file_meta.TransferSyntaxUID = JPEGBaseline8Bit
    ds.save_as(p, enforce_file_format=True)
    return p


def _rle_dicom(path):
    from pydicom.uid import RLELossless

    p = make_dicom(path, pixel_spacing=[0.1, 0.1], window=(2048, 4096))
    ds = pydicom.dcmread(p)
    ds.compress(RLELossless, encoding_plugin="pydicom")
    ds.save_as(p, enforce_file_format=True)
    return p


VARIANTS = {
    "mono1_window": lambda p: make_dicom(p, photometric="MONOCHROME1", window=(2048, 4096), pixel_spacing=[0.1, 0.1]),
    "voi_lut_16": lambda p: make_dicom(p, voi_lut=(0, 16, [int(v) for v in np.linspace(0, 65535, 4096)]),
                                       imager_pixel_spacing=[0.1, 0.12], magnification=1.12),
    "negative_slope": lambda p: make_dicom(p, rescale=(-1.0, 4095.0), window=(2048, 4096)),
    "signed": lambda p: make_dicom(p, signed=True, bits_stored=12, window=(0, 4096), pixel_spacing=[0.1, 0.1]),
    "palette": lambda p: make_dicom(p, sop="SC", photometric="PALETTE COLOR", bits_stored=8, bits_allocated=8,
                                    pixels=np.tile(np.arange(50) * 5, (40, 1)), palette=[v * 257 for v in range(256)]),
    "rgb": lambda p: make_dicom(p, sop="SC", samples=3, photometric="RGB", bits_stored=8, bits_allocated=8),
    "eight_bit": lambda p: make_dicom(p, bits_stored=8, bits_allocated=8, nominal_scanned=[0.2, 0.2], sop="SC",
                                      conversion_type="DF"),
    "no_window": lambda p: make_dicom(p, pixel_aspect_ratio=[1, 1], patient_orientation=["A", "F"]),
    "rle": _rle_dicom,
    "jpeg_lossy": _jpeg_dicom,
    "modality_lut": _modality_lut_dicom,
    "sid_sod": lambda p: make_dicom(p, imager_pixel_spacing=[0.1, 0.1], sid=1650.0, sod=1500.0),
    "presentation_inverse": lambda p: make_dicom(p, presentation_lut_shape="INVERSE", window=(2048, 4096)),
    "raw_dataset": lambda p: make_dicom(p, file_meta=False, pixel_spacing=[0.1, 0.1]),
    "odd_length": lambda p: make_dicom(p, rows=5, cols=7, bits_stored=8, bits_allocated=8, pixel_spacing=[0.1, 0.1]),
}


@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_dicom_copy_shows_and_measures_like_the_original(tmp_path, variant):
    """Копія: ті самі пікселі для показу, ті самі блоки image і scale файлу точок, без стиснення, з преамбулою Part 10;
    стиснення з втратами запам'ятовано (Lossy Image Compression 01) і в маніфесті; заготовка — зі study."""
    src = tmp_path / "export"
    src.mkdir()
    orig_p = VARIANTS[variant](src / "a.dcm")
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 1, logs
    row = s["rows"][0]
    copy_ = _pend(tmp_path) / row["file"]
    o, c = IO.read_image(orig_p), IO.read_image(copy_)
    assert np.allclose(o.display, c.display, atol=1e-6) and (o.width_px, o.height_px) == (c.width_px, c.height_px)
    bo, bc = IO.input_blocks(o), IO.input_blocks(c)
    assert {k: v for k, v in bo["image"].items() if k != "sha256"} == \
        {k: v for k, v in bc["image"].items() if k != "sha256"}
    assert bo["scale"] == bc["scale"]
    data = copy_.read_bytes()
    assert data[128:132] == b"DICM" and len(pydicom.dcmread(copy_).PixelData) % 2 == 0
    ds = pydicom.dcmread(copy_)
    assert ds.file_meta.TransferSyntaxUID == ExplicitVRLittleEndian
    if variant == "jpeg_lossy":
        assert ds.LossyImageCompression == "01" and ds.LossyImageCompressionMethod == "ISO_10918_1"
        assert row["lossy"] == "yes" and "lossy_compression" in IO.read_image(copy_).notes
    stub = json.loads((_pend(tmp_path) / row["landmarks"]).read_text(encoding="utf-8"))
    validate_input(stub)
    assert stub["study"] == row["tag"] == "ceph" and stub["case_id"] == row["anon_id"]
    assert stub["image"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert {k: v for k, v in stub["image"].items() if k != "sha256"} == \
        {k: v for k, v in bo["image"].items() if k != "sha256"} and stub["scale"] == bo["scale"]


WHITELISTED = ("SOPClassUID", "Modality", "PixelSpacing", "ImagerPixelSpacing", "NominalScannedPixelSpacing",
               "PixelSpacingCalibrationType", "EstimatedRadiographicMagnificationFactor", "DistanceSourceToDetector",
               "DistanceSourceToPatient", "PixelAspectRatio", "PatientOrientation", "ViewPosition", "ConversionType",
               "BurnedInAnnotation", "PresentationLUTShape", "RescaleSlope", "RescaleIntercept", "RescaleType",
               "WindowCenter", "WindowWidth", "VOILUTFunction", "PixelIntensityRelationship",
               "PixelIntensityRelationshipSign", "PixelPaddingValue", "PresentationIntentType",
               "LossyImageCompression", "LossyImageCompressionRatio", "LossyImageCompressionMethod",
               "BitsStored", "HighBit", "BitsAllocated", "PixelRepresentation", "PhotometricInterpretation", "Rows",
               "Columns")


def test_whitelisted_tags_survive(tmp_path):
    """Кожен атрибут білого списку з відомим значенням — у копії такий самий; ImageType (там буває текст виробника) —
    ні."""
    src = tmp_path / "export"
    src.mkdir()
    p = make_dicom(src / "a.dcm", pixel_spacing=[0.1, 0.1], imager_pixel_spacing=[0.11, 0.11],
                   nominal_scanned=[0.11, 0.11], calibration_type="GEOMETRY", magnification=1.1, sid=1650.0,
                   sod=1500.0, pixel_aspect_ratio=[1, 1], patient_orientation=["P", "F"], window=(2048, 4096),
                   presentation_lut_shape="IDENTITY", conversion_type="DI", burned_in="NO", rescale=(1.0, 0.0),
                   extra={"ViewPosition": "LL", "PresentationIntentType": "FOR PRESENTATION",
                          "VOILUTFunction": "LINEAR_EXACT", "PixelIntensityRelationship": "LIN",
                          "PixelIntensityRelationshipSign": 1, "PixelPaddingValue": 0, "LossyImageCompression": "01",
                          "LossyImageCompressionRatio": 10, "LossyImageCompressionMethod": "ISO_10918_1",
                          "ImageType": ["ORIGINAL", "PRIMARY", "TESTENKO"]})
    ds = pydicom.dcmread(p)
    it = Dataset()
    it.add_new(0x00283002, "US", [256, 0, 12])                                       # LUT Descriptor
    it.add_new(0x00283003, "LO", "Testenko LUT")                                     # LUT Explanation
    it.add_new(0x00283006, "US", list(range(0, 4096, 16)))                           # LUT Data
    ds.PresentationLUTSequence = Sequence([it])
    ds.save_as(p, enforce_file_format=True)
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 1, logs
    c, o = pydicom.dcmread(_pend(tmp_path) / s["rows"][0]["file"]), pydicom.dcmread(p)
    for kw in WHITELISTED:
        assert kw in o and kw in c and c[kw].value == o[kw].value, kw
    assert "ImageType" not in c and s["rows"][0]["lossy"] == "yes"
    lut = c.PresentationLUTSequence[0]
    assert list(lut.LUTDescriptor) == [256, 0, 12] and list(lut.LUTData) == list(range(0, 4096, 16))
    assert "LUTExplanation" not in lut
    assert IO.input_blocks(IO.read_image(p))["image"]["profile"] == "left"


def test_invalid_number_tag_is_not_copied(tmp_path):
    """Тег, що не читається як число (десяткова кома), — як відсутній і в оригіналі (крок 1), і в копії: ті самі
    блоки, у маніфесті — позначка."""
    src = tmp_path / "export"
    src.mkdir()
    make_dicom(src / "a.dcm", imager_pixel_spacing=[0.1, 0.1], raw={"PixelSpacing": b"0,1\\0,1"})
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 1, logs
    row = s["rows"][0]
    ds = pydicom.dcmread(_pend(tmp_path) / row["file"])
    assert "PixelSpacing" not in ds and "pixel_spacing_invalid" in row["notes"]
    assert row["scale_method"] == "imager_spacing_magnification"


@pytest.mark.parametrize("how", ["pixels", "blocks", "raster_pixels", "density"])
def test_the_copy_is_checked_against_the_original(tmp_path, monkeypatch, how):
    """Копію прочитано назад: інші пікселі показу, інші блоки файлу точок (тут — без PixelSpacing) чи інша щільність
    растру — помилка, нічого не записано (ні копії, ні тимчасових файлів, ні рядків таблиць)."""
    src = tmp_path / "export"
    src.mkdir()
    if how in ("pixels", "blocks"):
        make_dicom(src / "a.dcm", pixel_spacing=[0.1, 0.1])
        real = D.dicom_copy

        def bad(ds, arr, meta, notes, *a, **k):
            if how == "pixels":
                arr = np.array(arr)
                arr[0, 0] += 7
            else:
                ds = copy.deepcopy(ds)
                del ds.PixelSpacing
            return real(ds, arr, meta, notes, *a, **k)

        monkeypatch.setattr(D, "dicom_copy", bad)
    else:
        Image.fromarray(np.tile(np.arange(40, dtype=np.uint8) * 5, (30, 1))).save(src / "x.png", dpi=(254, 127))
        if how == "raster_pixels":
            real_r = D.raster_copy
            monkeypatch.setattr(D, "raster_copy", lambda im: np.ascontiguousarray(real_r(im)[:, ::-1]))
        else:
            monkeypatch.setattr(D, "_with_phys", lambda png, density: png)
    s, logs = _run(src, tmp_path)
    assert (s["imported"], s["errors"]) == (0, 1) and any("copy_check_failed" in m for m in logs), logs
    assert not list(_pend(tmp_path).iterdir()) and not _ids_csv(tmp_path).exists()


def test_what_is_not_a_ceph_is_skipped(tmp_path):
    """Пропущено, а не імпортовано (і записано в ceph_private.csv): DICOM без пікселів, кількакадровий, серія ≥ 20
    зрізів (КПКТ), растри поруч із DICOM (піктограми переглядача); DICOMDIR — лише в підсумку; без декодера (JPEG
    Lossless) — помилка з кодом; ТРГ поруч — імпортовано."""
    from pydicom.encaps import encapsulate
    from pydicom.uid import JPEGLosslessSV1

    case = tmp_path / "export" / "cd"
    (case / "slices").mkdir(parents=True)
    make_dicom(case / "ceph.dcm", pixel_spacing=[0.1, 0.1])
    make_dicom(case / "sr.dcm", with_pixels=False)
    make_dicom(case / "multi.dcm", frames=2, sop="SC_MF")
    for i in range(D.SLICE_SERIES_MIN):
        make_dicom(case / "slices" / f"s{i:03d}.dcm", extra={"SeriesInstanceUID": "1.2.3.999"})
    Image.fromarray(np.zeros((32, 32), np.uint8)).save(case / "icon.png")
    dd = Dataset()
    dd.DirectoryRecordSequence = Sequence([])
    dd.file_meta = pydicom.dataset.FileMetaDataset()
    dd.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    dd.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.1.3.10"
    dd.file_meta.MediaStorageSOPInstanceUID = pydicom.uid.generate_uid()
    dd.save_as(case / "DICOMDIR", enforce_file_format=True)
    p = make_dicom(case / "jll.dcm", pixel_spacing=[0.1, 0.1])
    ds = pydicom.dcmread(p)
    ds.PixelData = encapsulate([b"\xff\xd8garbage\xff\xd9"])
    ds["PixelData"].VR = "OB"
    ds.file_meta.TransferSyntaxUID = JPEGLosslessSV1
    ds.save_as(p, enforce_file_format=True)
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 1 and s["errors"] == 1, logs
    assert s["skips"] == {"dicomdir": 1, "dicom_no_pixels": 1, "dicom_multiframe": 1,
                          "series_of_slices": D.SLICE_SERIES_MIN, "raster_beside_dicom": 1}
    priv = _csv(tmp_path / "clinic" / "ceph_private.csv")
    assert {r["reason"] for r in priv if r["status"] == "error"} == {"dicom_pixels_not_decoded"}
    skipped = [r["reason"] for r in priv if r["status"] == "skipped"]
    assert sorted(set(skipped)) == ["dicom_multiframe", "dicom_no_pixels", "raster_beside_dicom", "series_of_slices"]
    assert len(skipped) == 3 + D.SLICE_SERIES_MIN
    assert len([r for r in priv if r["status"] == "imported"]) == 1
    assert len(list(_pend(tmp_path).glob("*.dcm"))) == 1


def test_series_limit_is_twenty(tmp_path):
    """Межа dental-ct: 19 файлів однієї серії — знімки, 20 — об'єм (зрізи)."""
    assert D.SLICE_SERIES_MIN == 20
    root = tmp_path / "s"
    root.mkdir()
    for i in range(19):
        make_dicom(root / f"s{i:03d}.dcm", extra={"SeriesInstanceUID": "1.2.3.999"})
    images, skipped = D.studies_in(root, str)
    assert len(images) == 19 and not skipped
    make_dicom(root / "s999.dcm", extra={"SeriesInstanceUID": "1.2.3.999"})
    images, skipped = D.studies_in(root, str)
    assert not images and len(skipped) == 20 and {f.skip for f in skipped} == {"series_of_slices"}


def test_raster_beside_unimportable_dicom_is_kept(tmp_path):
    """Огляд кроку 2 (13): растр поруч із DICOM, який не є знімком ТРГ (без пікселів, кількакадровий), — імпортовано."""
    case = tmp_path / "export" / "cd"
    case.mkdir(parents=True)
    make_dicom(case / "sr.dcm", with_pixels=False)
    make_dicom(case / "multi.dcm", frames=2, sop="SC_MF")
    Image.fromarray(np.full((20, 30), 77, np.uint8)).save(case / "scan.png")
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 1 and s["rows"][0]["format"] == "png", logs
    assert s["skips"] == {"dicom_no_pixels": 1, "dicom_multiframe": 1}


# ---------------------------------------------------------------------------------------------- raster copies
def test_raster_orientation_density_and_aspect_survive(tmp_path):
    """TIFF з EXIF-поворотом на чверть і 254 × 127 dpi: копія вже повернута, щільність осей переставлено — блоки
    заготовки такі, як з оригіналу (крок 1); JPEG з JFIF лише відношенням 2 : 1 — pHYs з одиницею 0; 16-бітний
    PNG — 16 біт."""
    src = tmp_path / "export"
    src.mkdir()
    a = np.zeros((30, 40), dtype=np.uint8)
    a[:, :20] = 200
    im0 = Image.fromarray(a)
    ex = im0.getexif()
    ex[0x0112] = 6
    im0.save(src / "t.tif", exif=ex.tobytes(), dpi=(254, 127))
    buf = io.BytesIO()
    Image.fromarray(np.full((20, 30), 90, np.uint8)).save(buf, format="JPEG", quality=95)
    j = bytearray(buf.getvalue())
    k = j.find(b"JFIF\x00")
    j[k + 7], j[k + 8:k + 10], j[k + 10:k + 12] = 0, (2).to_bytes(2, "big"), (1).to_bytes(2, "big")
    (src / "j.jpg").write_bytes(bytes(j))
    Image.fromarray((np.arange(40 * 50).reshape(40, 50) * 30).astype(np.uint16)).save(src / "p16.png")
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 3, logs
    for row in s["rows"]:
        orig = next(p for p in src.iterdir() if p.stem == _csv_case(tmp_path, row))
        o, c = IO.read_image(orig), IO.read_image(_pend(tmp_path) / row["file"])
        assert np.allclose(o.display, c.display, atol=1e-6)
        stub = json.loads((_pend(tmp_path) / row["landmarks"]).read_text(encoding="utf-8"))
        bo = IO.input_blocks(o)
        assert stub["scale"] == bo["scale"]
        assert stub["image"].get("pixel_aspect_y_over_x") == bo["image"].get("pixel_aspect_y_over_x")
        if orig.suffix == ".tif":
            assert (c.width_px, c.height_px) == (30, 40) and c.meta["density"]["absolute"]
            assert stub["image"]["pixel_aspect_y_over_x"] == pytest.approx(0.5)
        if orig.suffix == ".jpg":
            assert c.meta["density"]["absolute"] is False and stub["image"]["pixel_aspect_y_over_x"] == pytest.approx(2)
            assert row["lossy"] == "yes"
        if orig.name == "p16.png":
            assert Image.open(_pend(tmp_path) / row["file"]).mode.startswith("I;16")


def _csv_case(base, row):
    return next(r["case"] for r in _csv(base / "clinic" / "ceph_private.csv") if r["file"] == row["file"])


@pytest.mark.parametrize("fmt", ["png", "tiff", "jpeg"])
def test_anisotropic_dpi_survives(tmp_path, fmt):
    """Огляд кроку 2 (10): 300 × 150 dpi — цілі пікселі на метр у pHYs міняють відношення на ~10⁻⁴: копію прийнято
    (допуск — половина одиниці на кожній осі), відношення — 2."""
    src = tmp_path / "export"
    src.mkdir()
    path = src / f"x.{ {'jpeg': 'jpg', 'tiff': 'tif'}.get(fmt, fmt) }"
    Image.fromarray(np.tile(np.arange(40, dtype=np.uint8) * 5, (30, 1))).save(path, dpi=(300, 150), quality=95)
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 1, logs
    row = s["rows"][0]
    c = IO.read_image(_pend(tmp_path) / row["file"])
    assert c.meta["density"]["absolute"] and c.meta["density"]["x"] / c.meta["density"]["y"] == pytest.approx(2, rel=2e-4)
    assert float(row["pixel_aspect"]) == pytest.approx(2.0, rel=2e-4)


def test_float_raster_is_refused(tmp_path):
    src = tmp_path / "export"
    src.mkdir()
    Image.fromarray(np.linspace(0, 1, 400, dtype=np.float32).reshape(20, 20)).save(src / "f.tif")
    s, logs = _run(src, tmp_path)
    assert s["errors"] == 1 and any("raster_mode_unsupported" in m for m in logs)


# --------------------------------------------------------------------------------------------- stub and study
def test_stub_patient_and_measure_naming(tmp_path, cfg, typical):
    """Заготовка файлу точок: стать і вік у повних роках на дату знімка (з дати народження чи PatientAge), без дат;
    у растра — без patient.  measure пише ceph/<ID>_<study>.json і study у виході; формат 1.0 не знає study."""
    src = tmp_path / "export"
    for n in ("a", "b", "c"):
        (src / n).mkdir(parents=True)
    make_dicom(src / "a" / "x.dcm", extra={"StudyDate": "20260101", "PatientBirthDate": "19900102", "PatientSex": "M"})
    make_dicom(src / "b" / "x.dcm", extra={"PatientAge": "034Y", "PatientSex": "O"})
    Image.fromarray(np.zeros((20, 20), np.uint8)).save(src / "c" / "x.png")
    s, logs = _run(src, tmp_path)
    stubs = {r["format"] + str(i): json.loads((_pend(tmp_path) / r["landmarks"]).read_text("utf-8"))
             for i, r in enumerate(s["rows"])}
    pats = sorted(json.dumps(st.get("patient"), sort_keys=True) for st in stubs.values())
    assert pats == sorted([json.dumps({"age_years": 35, "sex": "M"}, sort_keys=True),
                           json.dumps({"age_years": 34}, sort_keys=True), "null"])
    doc = tracing_to_input(typical, case_id="AB12CD34")
    doc.update(version="1.1", study="ceph2")
    out = measure_case(doc, cfg, sigma_mm=0.3, samples=300)
    assert out["study"] == "ceph2" and out["schema_version"] == "1.12"
    jsonschema.validate(out, json.loads((SCHEMA_DIR / "ceph.schema.json").read_text(encoding="utf-8")))
    assert write_case(out, tmp_path / "out").name == "AB12CD34_ceph2.json"
    doc.update(version="1.0")
    with pytest.raises(Exception):
        validate_input(doc)


def test_patient_age_units():
    """Вік у повних роках: PatientAge у роках, місяцях, тижнях, днях; без нього — з дати народження на дату знімка;
    дата народження після знімка — немає."""
    def hdr(**kw):
        ds = Dataset()
        for k, v in kw.items():
            setattr(ds, k, v)
        return ds

    assert D.patient_block(hdr(PatientAge="030M"), "") == {"age_years": 2}
    assert D.patient_block(hdr(PatientAge="104W"), "") == {"age_years": 2}
    assert D.patient_block(hdr(PatientAge="800D"), "") == {"age_years": 2}
    assert D.patient_block(hdr(PatientAge="034Y", PatientSex="F"), "") == {"age_years": 34, "sex": "F"}
    assert D.patient_block(hdr(PatientBirthDate="20000302"), "20260301") == {"age_years": 25}
    assert D.patient_block(hdr(PatientBirthDate="20000301"), "20260301") == {"age_years": 26}
    assert D.patient_block(hdr(PatientBirthDate="20300101"), "20260301") == {}
    assert D.patient_block(None, "20260301") == {}


def test_journal_counts_each_image_of_a_patient(tmp_path):
    """Журнал апріорного (О2 а): два знімки одного пацієнта (ceph, ceph2) — два записи, той самий знімок двічі —
    один (питання Р8: чи рахувати пацієнтів)."""
    d = tmp_path / "ceph"
    d.mkdir()
    rec = {"recorded_at": "2026-11-06T00:00:00", "prior": {"file_sha256": "0" * 64}}
    for study, name in (("ceph", "A"), ("ceph2", "B"), ("ceph2", "C")):
        (d / f"{name}_ceph.json").write_text(json.dumps({"case_id": "AB12CD34", "study": study,
                                                         "doubling": {"Ar": {"prior_check": rec}}}), encoding="utf-8")
    assert sorted(r["study"] for r in read_records([d])) == ["ceph", "ceph2"]


# ----------------------------------------------------------------------------------------- device key and salt
def test_device_key_salt_and_known_devices(tmp_path):
    """Р2: ключ апарата — солоний хеш виробника, моделі, серійного номера й розміру кадру (той самий апарат — той
    самий ключ; інший серійний номер, інший кадр чи інша сіль — інший); сіль — лише в клініці й стала між запусками;
    пошкоджена — помилка, а зникла чи порожня, коли ключі вже писано, — теж (огляд кроку 2, 11); виробник і модель —
    як є, лише коли пара збігається з профілем апарата."""
    src = tmp_path / "export"
    for n in ("a", "b", "c"):
        (src / n).mkdir(parents=True)
    make_dicom(src / "a" / "x.dcm", manufacturer="ACME", model="Ceph 9", serial="SN-1")
    make_dicom(src / "b" / "x.dcm", manufacturer="ACME", model="Ceph 9", serial="SN-1")
    make_dicom(src / "c" / "x.dcm", manufacturer="ACME", model="Ceph 9", serial="SN-2")
    s, _ = _run(src, tmp_path)
    keys = [r["device_key"] for r in s["rows"]]
    assert keys[0] == keys[1] != keys[2] and all(len(k) == 16 for k in keys)
    salt_p = tmp_path / "clinic" / "ceph_salt_private.csv"
    salt = _csv(salt_p)[0]["salt"]
    assert len(salt) == 64 and all(r["manufacturer"].startswith("anon:") for r in s["rows"])
    k = D.device_key(salt, "ACME", "Ceph 9", "SN-1", 40, 50)
    assert k == keys[0] == D.device_key(salt, "acme ", "CEPH  9", "sn-1", 40, 50)
    assert k != D.device_key(salt, "ACME", "Ceph 9", "SN-1", 50, 40) != D.device_key("1" * 64, "ACME", "Ceph 9",
                                                                                      "SN-1", 40, 50)
    assert D.device_key("", "ACME", "Ceph 9", "SN-1", 40, 50) == "" == D.device_key(salt, "", " ", "", 40, 50)
    (src / "d").mkdir()
    make_dicom(src / "d" / "x.dcm", manufacturer="acme ", model="CEPH  9", serial="SN-1")
    s2, _ = _run(src, tmp_path, known_devices={("ACME", "CEPH 9")})
    assert _csv(salt_p)[0]["salt"] == salt
    assert s2["rows"][0]["device_key"] == keys[0] and s2["rows"][0]["manufacturer"] == "acme"
    for content, code in (("salt\nbroken\n", "salt_invalid"), ("salt\n", "salt_missing"), (None, "salt_missing")):
        if content is None:
            salt_p.unlink()
        else:
            salt_p.write_text(content, encoding="utf-8")
        with pytest.raises(D.DeidError) as e:
            _run(src, tmp_path)
        assert e.value.code == code


# --------------------------------------------------------------------------------------------- redaction (Р3)
def _imported(tmp_path, **kw):
    src = tmp_path / "export"
    src.mkdir(exist_ok=True)
    kw.setdefault("pixel_spacing", [0.1, 0.1])
    kw.setdefault("window", (2048, 4096))
    make_dicom(src / "a.dcm", burned_in="YES", **kw)
    s, _ = _run(src, tmp_path)
    r = s["rows"][0]
    return tmp_path / "dst", f"{r['anon_id']}_{r['tag']}", r


def test_redaction_fills_regions_and_moves_the_files(tmp_path):
    """Р3 (в): позначені лікарем області зафарбовано в копії й виді (найтемніше показане значення), заготовка — з
    новим sha256, файли — з ceph_pending/ у спільну теку, у маніфесті — redacted, кількість областей і код
    працівника; тег BurnedInAnnotation з оригіналу — у маніфесті, у копії після перевірки — NO; «тексту немає» після
    областей лишає redacted."""
    dst, name, row = _imported(tmp_path)
    assert row["burned_in_annotation"] == "YES" and row["burned_in_text"] == "unchecked"
    doc = {"format": "dentalceph-redaction", "version": "1.0", "case_id": name[:8], "study": "ceph",
           "regions": [[30, 0, 50, 6], [0, 35, 12, 40]]}
    _redact(tmp_path, name, regions_doc=doc, by="IS")
    assert not list(_pend(tmp_path).glob(name + "*"))
    c = IO.read_image(dst / f"{name}.dcm")
    dark = c.display.min()
    assert np.allclose(c.display[0:6, 30:50], dark) and np.allclose(c.display[35:40, 0:12], dark)
    assert c.display[20, 49] > dark + 0.5                       # the rest is untouched
    assert pydicom.dcmread(dst / f"{name}.dcm").BurnedInAnnotation == "NO"
    view = np.asarray(Image.open(dst / f"{name}_view.png"))
    assert (view[0:6, 30:50] == view.min()).all()
    stub = json.loads((dst / f"{name}_landmarks.json").read_text(encoding="utf-8"))
    assert stub["image"]["sha256"] == _sha(dst / f"{name}.dcm")
    m = D.read_manifest(dst)[f"{name}.dcm"]
    assert (m["burned_in_text"], m["redacted_regions"], m["checked_by"], m["burned_in_annotation"]) == \
        ("redacted", "2", "IS", "YES")
    _redact(tmp_path, name, regions_doc={**doc, "regions": [[0, 0, 5, 5]]})
    assert D.read_manifest(dst)[f"{name}.dcm"]["redacted_regions"] == "3"
    _redact(tmp_path, name, no_text=True, by="AB1")
    m = D.read_manifest(dst)[f"{name}.dcm"]
    assert (m["burned_in_text"], m["redacted_regions"], m["checked_by"]) == ("redacted", "3", "AB1")
    stub = json.loads((dst / f"{name}_landmarks.json").read_text(encoding="utf-8"))
    assert stub["image"]["sha256"] == _sha(dst / f"{name}.dcm")


@pytest.mark.parametrize("kw", [dict(photometric="MONOCHROME1"), dict(rescale=(-1.0, 4095.0))],
                         ids=["monochrome1", "negative_slope"])
def test_redaction_fill_is_the_darkest_shown(tmp_path, kw):
    """Заливка — збережене значення найтемнішого показаного пікселя: для MONOCHROME1 і від'ємного нахилу це
    найбільше збережене значення; решта кадру показується як була."""
    dst, name, row = _imported(tmp_path, **kw)
    _redact(tmp_path, name, regions_doc={"format": "dentalceph-redaction", "version": "1.0", "case_id": name[:8],
                                         "regions": [[0, 0, 10, 10]]})
    c, o = IO.read_image(dst / row["file"]), IO.read_image(tmp_path / "export" / "a.dcm")
    assert o.display[0:10, 0:10].min() > o.display.min() + 0.5        # the region was bright
    assert np.allclose(c.display[0:10, 0:10], o.display.min(), atol=1e-6)
    assert np.allclose(c.display[:, 10:], o.display[:, 10:]) and np.allclose(c.display[10:, :], o.display[10:, :])


def test_no_text_confirmation_and_refusals(tmp_path):
    """Р3 (а): «тексту з даними пацієнта немає» — none_confirmed, файли переходять до спільної теки.  Хибне — нічого
    не змінює: назва не за зразком, обидва чи жоден вибір, код працівника, область за кадром (по x, по y, порожня),
    області іншого знімка (ID чи study), файл областей не за схемою, знімка немає в маніфесті."""
    dst, name, row = _imported(tmp_path)
    doc = {"format": "dentalceph-redaction", "version": "1.0", "case_id": name[:8], "regions": [[0, 0, 51, 5]]}
    before = {p.name: p.read_bytes() for p in _pend(tmp_path).iterdir()}
    with pytest.raises(D.DeidError) as e:
        D.redact(dst, name, dst / "ids.csv", no_text=True, log=lambda *_: None)
    assert e.value.code == "private_inside_dst"
    for kw, code in ((dict(name="T-001"), "name_invalid"), (dict(no_text=True, regions_doc=doc), "redact_what"),
                     (dict(), "redact_what"), (dict(no_text=True, by="ivan"), "code_invalid"),
                     (dict(regions_doc=doc), "region_outside_image"),
                     (dict(regions_doc={**doc, "regions": [[0, 35, 5, 41]]}), "region_outside_image"),
                     (dict(regions_doc={**doc, "regions": [[5, 5, 5, 9]]}), "region_outside_image"),
                     (dict(regions_doc={**doc, "case_id": "ZZZZ9999", "regions": [[0, 0, 5, 5]]}),
                      "regions_other_image"),
                     (dict(regions_doc={**doc, "study": "ceph2", "regions": [[0, 0, 5, 5]]}), "regions_other_image"),
                     (dict(regions_doc={**doc, "regions": [[0, 0, 5]]}), "regions_invalid"),
                     (dict(name="ZZZZ9999_ceph", no_text=True), "not_in_manifest")):
        args = {"name": name, **kw}
        with pytest.raises(D.DeidError) as e:
            _redact(tmp_path, args.pop("name"), **args)
        assert e.value.code == code, kw
    assert {p.name: p.read_bytes() for p in _pend(tmp_path).iterdir()} == before
    assert D.read_manifest(dst)[f"{name}.dcm"]["burned_in_text"] == "unchecked"
    _redact(tmp_path, name, no_text=True, by="IS")
    m = D.read_manifest(dst)[f"{name}.dcm"]
    assert (m["burned_in_text"], m["checked_by"]) == ("none_confirmed", "IS") and (dst / f"{name}.dcm").exists()
    assert not (_pend(tmp_path) / f"{name}.dcm").exists()


def test_raster_redaction_keeps_the_density(tmp_path):
    src = tmp_path / "export"
    src.mkdir()
    Image.fromarray(np.full((30, 40), 120, np.uint8)).save(src / "x.png", dpi=(254, 127))
    s, _ = _run(src, tmp_path)
    r = s["rows"][0]
    name = f"{r['anon_id']}_{r['tag']}"
    _redact(tmp_path, name, regions_doc={"format": "dentalceph-redaction", "version": "1.0", "case_id": r["anon_id"],
                                         "regions": [[0, 0, 10, 10]]})
    c = IO.read_image(tmp_path / "dst" / r["file"])
    # a uniform image: its darkest pixel is 120 — the region holds 120 too (nothing else changes)
    assert np.allclose(c.display[0:10, 0:10], 120 / 255) and c.display[20, 20] == pytest.approx(120 / 255)
    assert c.meta["density"]["y"] / c.meta["density"]["x"] == pytest.approx(0.5, rel=1e-3)


def test_raster_redaction_hides_text(tmp_path):
    """Растр: «текст» (світлі пікселі) в області зафарбовано найтемнішим значенням кадру; решта — без змін."""
    src = tmp_path / "export"
    src.mkdir()
    a = np.full((30, 40), 50, np.uint8)
    a[2:6, 2:20] = 250                                          # the burned-in «text»
    a[20:, 30:] = 10                                            # the darkest part of the image
    Image.fromarray(a).save(src / "x.png")
    s, _ = _run(src, tmp_path)
    r = s["rows"][0]
    _redact(tmp_path, f"{r['anon_id']}_{r['tag']}", regions_doc={"format": "dentalceph-redaction", "version": "1.0",
                                                                 "case_id": r["anon_id"], "regions": [[0, 0, 22, 8]]})
    got = np.asarray(Image.open(tmp_path / "dst" / r["file"]))
    assert (got[0:8, 0:22] == 10).all() and (got[8:, :] == a[8:, :]).all() and (got[:, 22:] == a[:, 22:]).all()


def test_redact_refuses_an_existing_target_and_finishes_a_cut_move(tmp_path):
    """Огляд кроку 2 (4): у спільній теці вже є копія з такою назвою — відмова, нічого не змінено (ні тимчасових
    файлів); переміщення, перерване раніше (копія вже там, вид і заготовка — ще в ceph_pending/), — доведено."""
    dst, name, row = _imported(tmp_path)
    pend = _pend(tmp_path)
    (dst / f"{name}.dcm").write_bytes(b"something else")
    with pytest.raises(D.DeidError) as e:
        _redact(tmp_path, name, no_text=True)
    assert e.value.code == "target_exists"
    assert (pend / f"{name}.dcm").exists() and not list(pend.glob("*.tmp")) and not list(dst.glob("*.tmp"))
    assert D.read_manifest(dst)[f"{name}.dcm"]["burned_in_text"] == "unchecked"
    (dst / f"{name}.dcm").unlink()
    os.replace(pend / f"{name}.dcm", dst / f"{name}.dcm")
    _redact(tmp_path, name, no_text=True, by="IS")
    assert not list(pend.iterdir())
    stub = json.loads((dst / f"{name}_landmarks.json").read_text(encoding="utf-8"))
    assert stub["image"]["sha256"] == _sha(dst / f"{name}.dcm") and (dst / f"{name}_view.png").exists()
    assert D.read_manifest(dst)[f"{name}.dcm"]["burned_in_text"] == "none_confirmed"


def test_redact_refuses_a_stub_of_another_copy(tmp_path):
    """Заготовка в ceph_pending/ — не від цієї копії (sha256 інший) — відмова."""
    dst, name, row = _imported(tmp_path)
    stub_p = _pend(tmp_path) / f"{name}_landmarks.json"
    stub = json.loads(stub_p.read_text(encoding="utf-8"))
    stub["image"]["sha256"] = "0" * 64
    stub_p.write_text(json.dumps(stub), encoding="utf-8")
    with pytest.raises(D.DeidError) as e:
        _redact(tmp_path, name, no_text=True)
    assert e.value.code == "stub_copy_mismatch"


def test_redact_keeps_landmarks_already_placed(tmp_path):
    """У спільній теці — файл точок з уже поставленими точками, а копію зроблено знову (стару видалено): після
    перевірки точки лишаються, sha256 — нової копії; ceph_pending/ порожня."""
    dst, name, row = _imported(tmp_path)
    _redact(tmp_path, name, no_text=True)
    stub_p = dst / f"{name}_landmarks.json"
    stub = json.loads(stub_p.read_text(encoding="utf-8"))
    stub["landmarks"] = {"S": {"x": 10.0, "y": 10.0}}
    stub_p.write_text(json.dumps(stub), encoding="utf-8")
    (dst / f"{name}.dcm").unlink()
    s, _ = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 1 and (_pend(tmp_path) / f"{name}.dcm").exists()
    _redact(tmp_path, name, no_text=True)
    kept = json.loads(stub_p.read_text(encoding="utf-8"))
    assert kept["landmarks"] == {"S": {"x": 10.0, "y": 10.0}} and kept["image"]["sha256"] == _sha(dst / f"{name}.dcm")
    assert not list(_pend(tmp_path).iterdir())


# ----------------------------------------------------------------------------------------------------------- CLI
def test_cli_import_dry_run_and_redact(tmp_path, capsys, monkeypatch):
    """CLI: --dry-run нічого не пише (ні копій, ні таблиць, ні солі); import — код 0, з помилками — 1; redact — 0,
    хибний — 2; несподіваний виняток — 2 і лише його тип.  Повідомлення — без назв файлів і справ."""
    case = tmp_path / "export" / "Testenko_T020"
    case.mkdir(parents=True)
    make_dicom(case / "Testenko^Ivanna.dcm", pixel_spacing=[0.1, 0.1])
    dst, ids = tmp_path / "dst", _ids_csv(tmp_path)
    assert main(["import", str(tmp_path / "export"), str(dst), "--ids", str(ids), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "[план]" in out and "Testenko" not in out and not dst.exists() and not ids.parent.exists()
    assert main(["import", str(tmp_path / "export"), str(dst), "--ids", str(ids)]) == 0
    out = capsys.readouterr().out
    assert "Імпортовано: 1" in out and "Testenko" not in out and D.PENDING_DIR in out
    name = next(_pend(tmp_path).glob("*_ceph.dcm")).stem
    assert main(["redact", str(dst), name, "--ids", str(ids), "--no-text", "--by", "ivan"]) == 2
    assert main(["redact", str(dst), name, "--ids", str(ids), "--no-text", "--by", "IS"]) == 0
    assert (dst / f"{name}.dcm").exists()
    bad = tmp_path / "export2"
    bad.mkdir()
    Image.fromarray(np.zeros((10, 10), np.float32)).save(bad / "f.tif")
    assert main(["import", str(bad), str(dst), "--ids", str(ids)]) == 1
    capsys.readouterr()

    def boom(*a, **k):
        raise OSError(f"{tmp_path}/Testenko/secret.dcm")

    monkeypatch.setattr(D, "import_images", boom)
    monkeypatch.setattr(D, "redact", boom)
    assert main(["import", str(bad), str(dst), "--ids", str(ids)]) == 2
    assert main(["redact", str(dst), name, "--ids", str(ids), "--no-text"]) == 2
    out = capsys.readouterr().out
    assert out.count("OSError") == 2 and "Testenko" not in out and str(tmp_path) not in out


def test_ids_are_never_all_digits(monkeypatch):
    """Як у dental-ct (m7): новий ID — 8 знаків з хоч однією літерою (вісім цифр читалися б як номер картки). Але ID
    зі спільної таблиці, виданий aligner-seg (його new_id цифр не виключає), — той самий пацієнт: його приймають і назва
    знімка, і файл точок, і файл областей."""
    seq = iter("12345678" + "1234567A")
    monkeypatch.setattr(D.secrets, "choice", lambda alphabet: next(seq))
    assert D.new_id(set()) == "1234567A"
    monkeypatch.undo()
    assert D.NAME_RE.match("1234567A_ceph") and D.NAME_RE.match("12345678_ceph")
    from dentalceph.phantoms import tracing_to_input

    doc = tracing_to_input({"S": (0.0, 0.0), "N": (70.0, 10.0)}, case_id="12345678")
    validate_input(doc)
    rs = json.loads((SCHEMA_DIR / "redaction.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate({"format": "dentalceph-redaction", "version": "1.0", "case_id": "12345678",
                         "regions": [[0, 0, 1, 1]]}, rs)


# ------------------------------------------------------------------ спільний якір пацієнта (R-ANON-07, 08.11.2026)
def test_days_count_from_the_shared_anchor(tmp_path):
    """Якір, який поставив інший модуль (рядок КПКТ і якоря в ids.csv), — від нього рахує й ТРГ; старіший знімок,
    знайдений пізніше, має від'ємні дні, уже записані не змінюються; другого рядка якоря немає."""
    _ids(tmp_path, [_row("HHHH8888", "cbct", "T-020"),
                    {"anon_id": "HHHH8888", "jaw": "anchor", "case": "", "source": "dentalct", "sha256": "",
                     "anonymized_at": "t", "anchor_date": "2026-01-05"}])
    (tmp_path / "export" / "T-020").mkdir(parents=True)
    make_dicom(tmp_path / "export" / "T-020" / "a.dcm", identifiers=False, extra={"StudyDate": "20260115"})
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 1, logs
    man = D.read_manifest(tmp_path / "dst")
    assert man["HHHH8888_ceph.dcm"]["days_from_anchor"] == "10"
    (tmp_path / "export2" / "T-020").mkdir(parents=True)
    make_dicom(tmp_path / "export2" / "T-020" / "old.dcm", identifiers=False, extra={"StudyDate": "20251226"})
    s, logs = _run(tmp_path / "export2", tmp_path)
    man = D.read_manifest(tmp_path / "dst")
    assert {f: r["days_from_anchor"] for f, r in man.items()} == {"HHHH8888_ceph.dcm": "10",
                                                                   "HHHH8888_ceph2.dcm": "-10"}
    assert _anchors_of(tmp_path) == {"HHHH8888": "2026-01-05"}


def test_a_broken_anchor_table_stops_the_import(tmp_path):
    anchor = {"anon_id": "HHHH8888", "jaw": "anchor", "case": "", "source": "x", "sha256": "", "anonymized_at": "t"}
    _ids(tmp_path, [{**anchor, "anchor_date": "2026-01-05"}, {**anchor, "anchor_date": "2026-02-05"}])
    before = _ids_csv(tmp_path).read_bytes()
    (tmp_path / "export" / "T-021").mkdir(parents=True)
    make_dicom(tmp_path / "export" / "T-021" / "a.dcm", identifiers=False)
    with pytest.raises(D.DeidError, match="два різні якорі") as e:
        _run(tmp_path / "export", tmp_path)
    assert e.value.code == "anchor_table" and _ids_csv(tmp_path).read_bytes() == before
    assert not (tmp_path / "clinic" / "ceph_private.csv").exists()


def test_an_earlier_manifest_is_rewritten_by_the_next_import(tmp_path):
    """Маніфест старішої версії (days_from_first_ceph) переписує цілим наступний import — навіть без нових знімків;
    до того redact відмовляє (інакше дні загубилися б); таблиця старішої версії отримує стовпець і якір."""
    case = tmp_path / "export" / "T-022"
    case.mkdir(parents=True)
    make_dicom(case / "a.dcm", identifiers=False, extra={"StudyDate": "20250101"})
    make_dicom(case / "b.dcm", identifiers=False, extra={"StudyDate": "20260101"})
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 2, logs
    man_p = tmp_path / "dst" / "manifest_ceph.csv"
    rows = _csv(man_p)
    fields = ["days_from_first_ceph" if k == "days_from_anchor" else k for k in rows[0]]
    for r in rows:
        r.pop("days_from_anchor")
        r["days_from_first_ceph"] = "999"
    with open(man_p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    table = [{k: v for k, v in r.items() if k != "anchor_date"} for r in _files_of(tmp_path)]
    with open(_ids_csv(tmp_path), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    anon = rows[0]["anon_id"]
    with pytest.raises(D.DeidError) as e:
        _redact(tmp_path, f"{anon}_ceph", no_text=True)
    assert e.value.code == "manifest_old"
    s, logs = _run(tmp_path / "export", tmp_path)               # nothing new: the manifest is rewritten
    assert (s["imported"], s["already"]) == (0, 2), logs
    man = _csv(man_p)
    assert "days_from_first_ceph" not in man[0] and sorted(r["days_from_anchor"] for r in man) == ["0", "365"]
    assert _anchors_of(tmp_path) == {anon: "2025-01-01"}
    _redact(tmp_path, f"{anon}_ceph", no_text=True)
    assert sorted(r["days_from_anchor"] for r in _csv(man_p)) == ["0", "365"]


def test_one_run_at_a_time_on_the_shared_table(tmp_path):
    """R-ANON-07, огляд S2: поки таблицю ID тримає інший запуск (файл замка поруч з нею), import зупиняється, нічого
    не прочитавши й не записавши; звичайний запуск замка не лишає."""
    _ids(tmp_path, [_row("HHHH8888", "cbct", "T-030")])
    (tmp_path / "export" / "T-030").mkdir(parents=True)
    make_dicom(tmp_path / "export" / "T-030" / "a.dcm", identifiers=False)
    lock = _ids_csv(tmp_path).with_name("ids.csv.lock")
    lock.write_text("alignerseg anonymize pid 1")
    before = _ids_csv(tmp_path).read_bytes()
    with pytest.raises(D.DeidError) as e:
        _run(tmp_path / "export", tmp_path)
    assert e.value.code == "table_locked" and lock.exists() and _ids_csv(tmp_path).read_bytes() == before
    lock.unlink()
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 1 and not lock.exists(), logs
