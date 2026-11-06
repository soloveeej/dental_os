"""Етап 2, крок 2: знеособлення й ID — ``dentalceph import`` / ``redact`` (рішення 30.10; Р2 і Р3 від 06.11.2026) — на
синтетичних файлах.  Вигадані імена, ID, дати, установи й назви файлів не з'являються ніде в теці копій (копії, види,
заготовки файлу точок, маніфест) і в повідомленнях; ID — за правилами dental-ct; копія показується так само, як
оригінал, і дає ті самі блоки файлу точок; вшитий текст — підтвердження лікаря чи зафарбовування областей."""

import csv
import hashlib
import io
import json
import shutil
import zlib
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


def _run(src, base, **kw):
    logs = []
    s = D.import_images(src, base / "dst", base / "clinic" / "ids.csv", log=logs.append, **kw)
    return s, logs


def _csv(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _no_secrets(dst: Path, logs=(), extra=()):
    blobs = [(p.name, p.read_bytes()) for p in dst.rglob("*") if p.is_file()]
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


# --------------------------------------------------------------------------------------------- privacy (Р2)
def test_dicom_whitelist_copy_leaks_nothing(tmp_path):
    """Р2: далі йде нова копія з пікселів і технічних атрибутів білого списку — ні імені, ні ID, ні дат, ні установи,
    оператора, описів, тексту біля калібрування, вікна й LUT, ні приватних тегів, накладок, мініатюр; назви справи
    й файлу — лише в таблицях клініки."""
    case = tmp_path / "export" / "Testenko_Ivanna_demo"
    case.mkdir(parents=True)
    _identified_dicom(case / "Testenko^Ivanna.dcm")
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 1 and s["errors"] == 0
    dst = tmp_path / "dst"
    _no_secrets(dst, logs)
    copy_ = next((dst / "pending").glob("*_ceph.dcm"))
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
    assert priv["device_serial"] == FAKE_SERIAL and priv["case"] == "Testenko_Ivanna_demo"
    ids = _csv(tmp_path / "clinic" / "ids.csv")
    assert list(ids[0]) == D.MAPPING_FIELDS and ids[0]["jaw"] == "ceph" and ids[0]["case"] == "Testenko_Ivanna_demo"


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
    dst = tmp_path / "dst"
    _no_secrets(dst, logs)
    copy_ = next((dst / "pending").glob("*_ceph.png"))
    assert set(_png_chunks(copy_.read_bytes())) <= {"IHDR", "pHYs", "IDAT", "IEND"}
    assert set(_png_chunks(next((dst / "pending").glob("*_view.png")).read_bytes())) <= {"IHDR", "IDAT", "IEND"}
    o, c = IO.read_image(path), IO.read_image(copy_)
    assert np.allclose(o.display, c.display, atol=1e-6)


def test_private_tables_stay_outside_and_the_folders_do_not_nest(tmp_path):
    """Таблиці клініки й оригінали — поза текою копій; тека копій — не всередині вхідної (інакше копії ставали б
    входом наступного запуску)."""
    src = tmp_path / "export"
    src.mkdir()
    make_dicom(src / "a.dcm")
    with pytest.raises(D.DeidError) as e:
        D.import_images(src, tmp_path / "dst", tmp_path / "dst" / "ids.csv", log=lambda *_: None)
    assert e.value.code == "private_inside_dst"
    with pytest.raises(D.DeidError) as e:
        D.import_images(src, src / "dst", tmp_path / "ids.csv", log=lambda *_: None)
    assert e.value.code == "dst_inside_src"
    inner = tmp_path / "share" / "export"
    inner.mkdir(parents=True)
    make_dicom(inner / "a.dcm")
    with pytest.raises(D.DeidError) as e:
        D.import_images(inner, tmp_path / "share", tmp_path / "ids.csv", log=lambda *_: None)
    assert e.value.code == "src_inside_dst"
    assert not (tmp_path / "dst").exists() and not (tmp_path / "ids.csv").exists()


# ----------------------------------------------------------------------------------------- IDs (dental-ct rules)
def _ids(base, rows):
    p = base / "clinic" / "ids.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=D.MAPPING_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return p


def _row(anon, jaw, case):
    return {"anon_id": anon, "jaw": jaw, "case": case, "source": "x", "sha256": anon.lower() * 8,
            "anonymized_at": "2026-01-01T00:00:00"}


def test_ids_follow_the_shared_table(tmp_path):
    """ID: справа з тією самою назвою (без регістру й роздільників) — ID сканів; таблиця пар; PatientID = назва справи
    КПКТ — її ID (моє розширення правила dental-ct на всі справи таблиці); інакше — новий, 8 знаків A–Z і 0–9."""
    _ids(tmp_path, [_row("AAAA1111", "upper", "demo"), _row("BBBB2222", "cbct", "demob"),
                    _row("CCCC3333", "lower", "2001")])
    src = tmp_path / "export"
    for name in ("13-77", "Ivanenko", "unknown", "fresh"):
        (src / name).mkdir(parents=True)
    make_dicom(src / "13-77" / "a.dcm", identifiers=False)
    make_dicom(src / "Ivanenko" / "a.dcm", identifiers=False)
    make_dicom(src / "unknown" / "a.dcm", extra={"PatientID": "demob"})
    make_dicom(src / "fresh" / "a.dcm", identifiers=False)
    pairs = tmp_path / "clinic" / "pairs.csv"
    pairs.write_text("ceph_case,case\nivanenko,2001\n", encoding="utf-8")
    s, logs = _run(src, tmp_path, pairs_csv=pairs)
    assert s["imported"] == 4, logs
    got = {r["id_source"]: r["anon_id"] for r in s["rows"]}
    assert got["same_case_name"] == "AAAA1111" and got["pairs_table"] == "CCCC3333"
    assert got["dicom_patient_id"] == "BBBB2222"
    assert got["new"] not in ("AAAA1111", "BBBB2222", "CCCC3333") and len(got["new"]) == 8
    assert got["new"].isalnum() and got["new"].upper() == got["new"]
    ids = _csv(tmp_path / "clinic" / "ids.csv")
    assert len(ids) == 3 + 4 and all(r["jaw"] == "ceph" for r in ids[3:])


def test_a_case_mixing_patients_is_refused(tmp_path):
    """Справа зі знімками різних PatientID дала б одному ID двох людей — помилка, нічого не записано."""
    src = tmp_path / "export" / "mixed"
    src.mkdir(parents=True)
    make_dicom(src / "a.dcm", extra={"PatientID": "P-1"})
    make_dicom(src / "b.dcm", extra={"PatientID": "P-2"})
    s, logs = _run(tmp_path / "export", tmp_path)
    assert s["imported"] == 0 and s["errors"] == 1 and any("case_mixes_patients" in m for m in logs)
    assert not (tmp_path / "clinic" / "ids.csv").exists()
    assert not list((tmp_path / "dst" / "pending").glob("*.dcm"))


def test_tags_by_date_days_and_reruns(tmp_path):
    """Знімки пацієнта — ceph, ceph2 … за датою; у маніфесті дні від першого (дат немає); повторний запуск нічого не
    дописує; копію видалено — відтворено з тим самим ID і назвою, вшитий текст знову не перевірено; новий знімок —
    наступний номер; той самий файл двічі — один знімок."""
    case = tmp_path / "export" / "demo"
    case.mkdir(parents=True)
    make_dicom(case / "a_late.dcm", extra={"StudyDate": "20260101"})
    make_dicom(case / "b_early.dcm", extra={"StudyDate": "20250101"})
    shutil.copy(case / "b_early.dcm", case / "c_same_as_b.dcm")
    s, logs = _run(tmp_path / "export", tmp_path)
    assert (s["imported"], s["already"]) == (2, 1), logs
    priv = {r["tag"]: r for r in _csv(tmp_path / "clinic" / "ceph_private.csv") if r["status"] == "imported"}
    assert priv["ceph"]["source"].endswith("b_early.dcm") and priv["ceph2"]["source"].endswith("a_late.dcm")
    man = D.read_manifest(tmp_path / "dst")
    anon = priv["ceph"]["anon_id"]
    assert man[f"{anon}_ceph.dcm"]["days_from_first_ceph"] == "0"
    assert man[f"{anon}_ceph2.dcm"]["days_from_first_ceph"] == "365"
    n_ids, n_priv = len(_csv(tmp_path / "clinic" / "ids.csv")), len(_csv(tmp_path / "clinic" / "ceph_private.csv"))
    s2, _ = _run(tmp_path / "export", tmp_path)
    assert (s2["imported"], s2["already"]) == (0, 3)
    assert len(_csv(tmp_path / "clinic" / "ids.csv")) == n_ids
    assert len(_csv(tmp_path / "clinic" / "ceph_private.csv")) == n_priv
    D.redact(tmp_path / "dst", f"{anon}_ceph2", no_text=True, log=lambda *_: None)
    (tmp_path / "dst" / f"{anon}_ceph2.dcm").unlink()
    s3, _ = _run(tmp_path / "export", tmp_path)
    assert s3["imported"] == 1 and s3["rows"][0]["file"] == f"{anon}_ceph2.dcm"
    assert s3["rows"][0]["burned_in_text"] == "unchecked" and (tmp_path / "dst" / "pending" / f"{anon}_ceph2.dcm").exists()
    assert len(_csv(tmp_path / "clinic" / "ids.csv")) == n_ids
    make_dicom(case / "d_new.dcm", extra={"StudyDate": "20270101"})
    s4, _ = _run(tmp_path / "export", tmp_path)
    assert [r["tag"] for r in s4["rows"]] == ["ceph3"] and s4["rows"][0]["anon_id"] == anon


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
}


@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_dicom_copy_shows_and_measures_like_the_original(tmp_path, variant):
    """Копія: ті самі пікселі для показу, ті самі блоки image і scale файлу точок, без стиснення; стиснення з
    втратами запам'ятовано (Lossy Image Compression 01) і в маніфесті."""
    src = tmp_path / "export"
    src.mkdir()
    orig_p = VARIANTS[variant](src / "a.dcm")
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 1, logs
    row = s["rows"][0]
    copy_ = tmp_path / "dst" / "pending" / row["file"]
    o, c = IO.read_image(orig_p), IO.read_image(copy_)
    assert np.allclose(o.display, c.display, atol=1e-6) and (o.width_px, o.height_px) == (c.width_px, c.height_px)
    bo, bc = IO.input_blocks(o), IO.input_blocks(c)
    assert {k: v for k, v in bo["image"].items() if k != "sha256"} == \
        {k: v for k, v in bc["image"].items() if k != "sha256"}
    assert bo["scale"] == bc["scale"]
    ds = pydicom.dcmread(copy_)
    assert ds.file_meta.TransferSyntaxUID == ExplicitVRLittleEndian
    if variant == "jpeg_lossy":
        assert ds.LossyImageCompression == "01" and ds.LossyImageCompressionMethod == "ISO_10918_1"
        assert row["lossy"] == "yes" and "lossy_compression" in IO.read_image(copy_).notes
    stub = json.loads((tmp_path / "dst" / "pending" / row["landmarks"]).read_text(encoding="utf-8"))
    validate_input(stub)
    assert stub["image"]["sha256"] == hashlib.sha256(copy_.read_bytes()).hexdigest()
    assert {k: v for k, v in stub["image"].items() if k != "sha256"} == \
        {k: v for k, v in bo["image"].items() if k != "sha256"} and stub["scale"] == bo["scale"]


def test_invalid_number_tag_is_not_copied(tmp_path):
    """Тег, що не читається як число (десяткова кома), — як відсутній і в оригіналі (крок 1), і в копії: ті самі
    блоки, у маніфесті — позначка."""
    src = tmp_path / "export"
    src.mkdir()
    make_dicom(src / "a.dcm", imager_pixel_spacing=[0.1, 0.1], raw={"PixelSpacing": b"0,1\\0,1"})
    s, logs = _run(src, tmp_path)
    assert s["imported"] == 1, logs
    row = s["rows"][0]
    ds = pydicom.dcmread(tmp_path / "dst" / "pending" / row["file"])
    assert "PixelSpacing" not in ds and "pixel_spacing_invalid" in row["notes"]
    assert row["scale_method"] == "imager_spacing_magnification"


def test_what_is_not_a_ceph_is_skipped(tmp_path):
    """Пропущено, а не імпортовано: DICOMDIR, DICOM без пікселів, кількакадровий, серія ≥ 20 зрізів (КПКТ), растри
    поруч із DICOM (піктограми переглядача); без декодера (JPEG Lossless) — помилка з кодом; ТРГ поруч — імпортовано."""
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
    assert len([r for r in priv if r["status"] == "imported"]) == 1
    assert len(list((tmp_path / "dst" / "pending").glob("*.dcm"))) == 1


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
        o, c = IO.read_image(orig), IO.read_image(tmp_path / "dst" / "pending" / row["file"])
        assert np.allclose(o.display, c.display, atol=1e-6)
        stub = json.loads((tmp_path / "dst" / "pending" / row["landmarks"]).read_text(encoding="utf-8"))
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
            assert Image.open(tmp_path / "dst" / "pending" / row["file"]).mode.startswith("I;16")


def _csv_case(base, row):
    return next(r["case"] for r in _csv(base / "clinic" / "ceph_private.csv") if r["file"] == row["file"])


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
    stubs = {r["format"] + str(i): json.loads((tmp_path / "dst" / "pending" / r["landmarks"]).read_text("utf-8"))
             for i, r in enumerate(s["rows"])}
    pats = sorted(json.dumps(st.get("patient"), sort_keys=True) for st in stubs.values())
    assert pats == sorted([json.dumps({"age_years": 35, "sex": "M"}, sort_keys=True),
                           json.dumps({"age_years": 34}, sort_keys=True), "null"])
    doc = tracing_to_input(typical, case_id="AB12CD34")
    doc.update(version="1.1", study="ceph2")
    out = measure_case(doc, cfg, sigma_mm=0.3, samples=300)
    assert out["study"] == "ceph2" and out["schema_version"] == "1.11"
    jsonschema.validate(out, json.loads((SCHEMA_DIR / "ceph.schema.json").read_text(encoding="utf-8")))
    assert write_case(out, tmp_path / "out").name == "AB12CD34_ceph2.json"
    doc.update(version="1.0")
    with pytest.raises(Exception):
        validate_input(doc)


def test_journal_counts_each_image_of_a_patient(tmp_path):
    """Журнал апріорного (О2 а): два знімки одного пацієнта (ceph, ceph2) — два записи, той самий знімок двічі —
    один."""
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
    самий ключ, інший серійний номер — інший); сіль — лише в клініці й стала між запусками; виробник і модель — як є,
    лише коли пара збігається з профілем апарата."""
    src = tmp_path / "export"
    for n in ("a", "b", "c"):
        (src / n).mkdir(parents=True)
    make_dicom(src / "a" / "x.dcm", manufacturer="ACME", model="Ceph 9", serial="SN-1")
    make_dicom(src / "b" / "x.dcm", manufacturer="ACME", model="Ceph 9", serial="SN-1")
    make_dicom(src / "c" / "x.dcm", manufacturer="ACME", model="Ceph 9", serial="SN-2")
    s, _ = _run(src, tmp_path)
    keys = [r["device_key"] for r in s["rows"]]
    assert keys[0] == keys[1] != keys[2] and all(len(k) == 16 for k in keys)
    salt = _csv(tmp_path / "clinic" / "ceph_salt_private.csv")[0]["salt"]
    assert len(salt) == 64 and all(r["manufacturer"].startswith("anon:") for r in s["rows"])
    (src / "d").mkdir()
    make_dicom(src / "d" / "x.dcm", manufacturer="acme ", model="CEPH  9", serial="SN-1")
    s2, _ = _run(src, tmp_path, known_devices={("ACME", "CEPH 9")})
    assert _csv(tmp_path / "clinic" / "ceph_salt_private.csv")[0]["salt"] == salt
    assert s2["rows"][0]["device_key"] == keys[0] and s2["rows"][0]["manufacturer"] == "acme"
    (tmp_path / "clinic" / "ceph_salt_private.csv").write_text("salt\nbroken\n", encoding="utf-8")
    with pytest.raises(D.DeidError) as e:
        _run(src, tmp_path)
    assert e.value.code == "salt_invalid"


# --------------------------------------------------------------------------------------------- redaction (Р3)
def _imported(tmp_path, **kw):
    src = tmp_path / "export"
    src.mkdir(exist_ok=True)
    make_dicom(src / "a.dcm", pixel_spacing=[0.1, 0.1], window=(2048, 4096), burned_in="YES", **kw)
    s, _ = _run(src, tmp_path)
    r = s["rows"][0]
    return tmp_path / "dst", f"{r['anon_id']}_{r['tag']}", r


def test_redaction_fills_regions_and_moves_the_files(tmp_path):
    """Р3 (в): позначені лікарем області зафарбовано в копії й виді (найтемніше показане значення), заготовка — з
    новим sha256, файли — зі pending/ у спільну теку, у маніфесті — redacted, кількість областей і код працівника;
    тег BurnedInAnnotation з оригіналу — у маніфесті."""
    dst, name, row = _imported(tmp_path)
    assert row["burned_in_annotation"] == "YES" and row["burned_in_text"] == "unchecked"
    doc = {"format": "dentalceph-redaction", "version": "1.0", "case_id": name[:8], "study": "ceph",
           "regions": [[30, 0, 50, 6], [0, 35, 12, 40]]}
    D.redact(dst, name, regions_doc=doc, by="IS", log=lambda *_: None)
    assert not list((dst / "pending").glob(name + "*"))
    c = IO.read_image(dst / f"{name}.dcm")
    dark = c.display.min()
    assert np.allclose(c.display[0:6, 30:50], dark) and np.allclose(c.display[35:40, 0:12], dark)
    assert c.display[20, 49] > dark + 0.5                       # the rest is untouched
    view = np.asarray(Image.open(dst / f"{name}_view.png"))
    assert (view[0:6, 30:50] == view.min()).all()
    stub = json.loads((dst / f"{name}_landmarks.json").read_text(encoding="utf-8"))
    assert stub["image"]["sha256"] == hashlib.sha256((dst / f"{name}.dcm").read_bytes()).hexdigest()
    m = D.read_manifest(dst)[f"{name}.dcm"]
    assert (m["burned_in_text"], m["redacted_regions"], m["checked_by"]) == ("redacted", "2", "IS")
    D.redact(dst, name, regions_doc={**doc, "regions": [[0, 0, 5, 5]]}, log=lambda *_: None)
    assert D.read_manifest(dst)[f"{name}.dcm"]["redacted_regions"] == "3"


def test_no_text_confirmation_and_refusals(tmp_path):
    """Р3 (а): «тексту з даними пацієнта немає» — none_confirmed, файли переходять до спільної теки.  Хибне — нічого
    не змінює: назва не за зразком, обидва чи жоден вибір, код працівника, область за кадром, області іншого знімка."""
    dst, name, row = _imported(tmp_path)
    doc = {"format": "dentalceph-redaction", "version": "1.0", "case_id": name[:8], "regions": [[0, 0, 51, 5]]}
    for kw, code in ((dict(name="demo"), "name_invalid"), (dict(no_text=True, regions_doc=doc), "redact_what"),
                     (dict(), "redact_what"), (dict(no_text=True, by="ivan"), "code_invalid"),
                     (dict(regions_doc=doc), "region_outside_image"),
                     (dict(regions_doc={**doc, "case_id": "ZZZZ9999", "regions": [[0, 0, 5, 5]]}),
                      "regions_other_image"),
                     (dict(regions_doc={**doc, "regions": [[0, 0, 5]]}), "regions_invalid")):
        args = {"name": name, **kw}
        with pytest.raises(D.DeidError) as e:
            D.redact(dst, args.pop("name"), log=lambda *_: None, **args)
        assert e.value.code == code, kw
    assert (dst / "pending" / f"{name}.dcm").exists()
    D.redact(dst, name, no_text=True, by="IS", log=lambda *_: None)
    m = D.read_manifest(dst)[f"{name}.dcm"]
    assert m["burned_in_text"] == "none_confirmed" and (dst / f"{name}.dcm").exists()
    assert not (dst / "pending" / f"{name}.dcm").exists()


def test_raster_redaction_keeps_the_density(tmp_path):
    src = tmp_path / "export"
    src.mkdir()
    Image.fromarray(np.full((30, 40), 120, np.uint8)).save(src / "x.png", dpi=(254, 127))
    s, _ = _run(src, tmp_path)
    r = s["rows"][0]
    name = f"{r['anon_id']}_{r['tag']}"
    D.redact(tmp_path / "dst", name, regions_doc={"format": "dentalceph-redaction", "version": "1.0",
                                                  "case_id": r["anon_id"], "regions": [[0, 0, 10, 10]]},
             log=lambda *_: None)
    c = IO.read_image(tmp_path / "dst" / r["file"])
    assert np.allclose(c.display[0:10, 0:10], 0.0) and c.display[20, 20] == pytest.approx(120 / 255)
    assert c.meta["density"]["y"] / c.meta["density"]["x"] == pytest.approx(0.5, rel=1e-3)


# ----------------------------------------------------------------------------------------------------------- CLI
def test_cli_import_dry_run_and_redact(tmp_path, capsys):
    """CLI: --dry-run нічого не пише (ні копій, ні таблиць, ні солі); import — код 0, з помилками — 1; redact — 0,
    хибний — 2.  Повідомлення — без назв файлів і справ."""
    case = tmp_path / "export" / "Testenko_demo"
    case.mkdir(parents=True)
    make_dicom(case / "Testenko^Ivanna.dcm", pixel_spacing=[0.1, 0.1])
    dst, ids = tmp_path / "dst", tmp_path / "clinic" / "ids.csv"
    assert main(["import", str(tmp_path / "export"), str(dst), "--ids", str(ids), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "[план]" in out and "Testenko" not in out and not dst.exists() and not ids.parent.exists()
    assert main(["import", str(tmp_path / "export"), str(dst), "--ids", str(ids)]) == 0
    out = capsys.readouterr().out
    assert "Імпортовано: 1" in out and "Testenko" not in out
    name = next((dst / "pending").glob("*_ceph.dcm")).stem
    assert main(["redact", str(dst), name, "--no-text", "--by", "ivan"]) == 2
    assert main(["redact", str(dst), name, "--no-text", "--by", "IS"]) == 0
    assert (dst / f"{name}.dcm").exists()
    bad = tmp_path / "export2"
    bad.mkdir()
    Image.fromarray(np.zeros((10, 10), np.float32)).save(bad / "f.tif")
    assert main(["import", str(bad), str(dst), "--ids", str(ids)]) == 1
