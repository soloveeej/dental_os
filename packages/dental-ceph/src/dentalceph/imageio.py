"""Етап 2, крок 1: читання знімка ТРГ і блоки ``image`` та ``scale`` файлу точок з його метаданих.

Формати (рішення А1, 30.10): DICOM (DX / CR / SC) > TIFF 8 / 16 біт > PNG > JPEG > BMP.  Масштаб — за А1 і Ж4
(лінійка назіон-упора → PixelSpacing → ImagerPixelSpacing зі збільшенням → без масштабу); класи A / B / C (З6, И5, І1)
визначає ``measure._scale_class`` з полів, які тут лише переносяться з тегів як є — правила класів тут не
повторюються.

Знеособлення — до будь-якої обробки (правило лікаря): цей модуль читає вже знеособлену копію (крок 2 етапу 2 —
``dentalceph import``) або синтетичні файли тестів.  З метаданих він бере лише технічні теги з білого списку
(``DICOM_TECH``): жодних імен, ID, дат, установ чи вільного тексту — опис калібрування (0028,0A04) лише «є / немає»,
серійний номер апарата — лише «є / немає» (як його вживати для ключа апарата, Л5, — питання Р2, docs/stage2.md).

Відтінки сірого DICOM — за конвеєром PS3.4: Modality LUT (Rescale Slope / Intercept чи послідовність) → VOI LUT
(послідовність чи вікно Window Center / Width з функцією LINEAR / LINEAR_EXACT / SIGMOID — реалізація pydicom) →
інверсія для MONOCHROME1 (мінімальне значення — біле, PS3.3 C.7.6.3.1.2) або для Presentation LUT Shape INVERSE при
MONOCHROME2.  Результат ``display`` — лише для показу лікарю (анотатор, звіт): координати точок від нього не
залежать.  Стиснені DICOM (JPEG Lossless, JPEG 2000 тощо) потребують декодерів, яких у пакеті немає (питання Р5) —
тоді помилка з кодом, а не мовчазна підміна.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# DICOM — лише ці технічні атрибути (ключове слово pydicom → поле meta); ідентифікаційних серед них немає
DICOM_TECH = {
    "SOPClassUID": "sop_class_uid", "Modality": "modality", "Rows": "rows", "Columns": "columns",
    "SamplesPerPixel": "samples_per_pixel", "PhotometricInterpretation": "photometric",
    "BitsAllocated": "bits_allocated", "BitsStored": "bits_stored", "PixelRepresentation": "pixel_representation",
    "NumberOfFrames": "number_of_frames", "PixelSpacing": "pixel_spacing", "ImagerPixelSpacing": "imager_pixel_spacing",
    "NominalScannedPixelSpacing": "nominal_scanned_pixel_spacing",
    "PixelSpacingCalibrationType": "calibration_type",
    "EstimatedRadiographicMagnificationFactor": "magnification_0018_1114",
    "DistanceSourceToDetector": "sid_mm", "DistanceSourceToPatient": "sod_mm", "PixelAspectRatio": "pixel_aspect_ratio",
    "PatientOrientation": "patient_orientation", "ViewPosition": "view_position", "ConversionType": "conversion_type",
    "BurnedInAnnotation": "burned_in_annotation", "PresentationLUTShape": "presentation_lut_shape",
    "Manufacturer": "manufacturer", "ManufacturerModelName": "model_name",
}
# наявність без значення (вільний текст / ідентифікатор апарата)
DICOM_PRESENCE = {"PixelSpacingCalibrationDescription": "calibration_description_present",
                  "DeviceSerialNumber": "device_serial_present"}

# PS3.4 SOP-класи → тип об'єкта для правил І1 (у DX ImagerPixelSpacing — тип 1, у SC його немає)
IOD_BY_SOP = {
    "1.2.840.10008.5.1.4.1.1.1": "CR",
    "1.2.840.10008.5.1.4.1.1.1.1": "DX", "1.2.840.10008.5.1.4.1.1.1.1.1": "DX",         # for presentation / processing
    "1.2.840.10008.5.1.4.1.1.7": "SC", "1.2.840.10008.5.1.4.1.1.7.1": "SC", "1.2.840.10008.5.1.4.1.1.7.2": "SC",
    "1.2.840.10008.5.1.4.1.1.7.3": "SC", "1.2.840.10008.5.1.4.1.1.7.4": "SC",
}
DX_FOR_PROCESSING = "1.2.840.10008.5.1.4.1.1.1.1.1"
# «рівні» кроки / відношення — округлення десяткових рядків DICOM (технічний допуск, як measure.EQUAL_SPACING_REL)
EQUAL_REL = 1e-3
MAGNIFICATION_RANGE = (1.0, 1.3)       # межі поля scale.magnification у схемі файлу точок (етап 1)
RASTER_MAGIC = ((b"II*\x00", "tiff"), (b"MM\x00*", "tiff"), (b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8", "jpeg"),
                (b"BM", "bmp"))
# звідки відношення кроків растру (поле image.pixel_aspect_source)
ASPECT_SOURCE = {"tiff": "tiff_resolution", "jpeg": "jfif_density", "png": "png_phys", "bmp": "bmp_resolution"}


class ImageReadError(ValueError):
    """Знімок не прочитано: ``code`` — машинний код, повідомлення — українською."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class CephImage:
    """Прочитаний знімок: ``display`` — float32 рядки × стовпці, 0 — чорне, 1 — біле (як має бачити лікар)."""

    format: str
    width_px: int
    height_px: int
    display: np.ndarray
    bits_stored: int | None
    sha256: str
    meta: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)


def _sniff(data: bytes, path: Path) -> str:
    if len(data) >= 132 and data[128:132] == b"DICM":
        return "dicom"
    for magic, fmt in RASTER_MAGIC:
        if data.startswith(magic):
            return fmt
    if path.suffix.lower() in (".dcm", ".dicom"):
        return "dicom_raw"                      # DICOM без преамбули Part 10 — спробувати з force
    raise ImageReadError("format_unknown", "формат не розпізнано: очікується DICOM, TIFF, PNG, JPEG чи BMP")


def read_image(path) -> CephImage:
    """Прочитати знімок (DICOM, TIFF, PNG, JPEG, BMP) — пікселі для показу й технічні метадані."""
    path = Path(path)
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    fmt = _sniff(data, path)
    if fmt in ("dicom", "dicom_raw"):
        return _read_dicom(data, sha, force=fmt == "dicom_raw")
    return _read_raster(data, sha, fmt)


# ---------------------------------------------------------------------------------------------------------- DICOM
def _num_list(v):
    if v is None:
        return None
    vals = list(v) if hasattr(v, "__iter__") and not isinstance(v, (str, bytes)) else [v]
    try:
        out = [float(x) for x in vals]
    except (TypeError, ValueError):
        return None
    return out if all(np.isfinite(out)) else None


def dicom_meta(ds) -> dict:
    """Білий список технічних атрибутів (``DICOM_TECH``) і наявність ``DICOM_PRESENCE`` — більше нічого."""
    meta = {}
    for kw, key in DICOM_TECH.items():
        if kw not in ds:
            continue
        v = ds.get(kw)
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        if kw in ("PixelSpacing", "ImagerPixelSpacing", "NominalScannedPixelSpacing", "PixelAspectRatio"):
            v = _num_list(v)
        elif kw in ("EstimatedRadiographicMagnificationFactor", "DistanceSourceToDetector", "DistanceSourceToPatient"):
            v = (_num_list(v) or [None])[0]
        elif kw == "PatientOrientation":
            v = [str(x).strip().upper() for x in (v if not isinstance(v, str) else v.split("\\"))]
        elif kw in ("Rows", "Columns", "SamplesPerPixel", "BitsAllocated", "BitsStored", "PixelRepresentation",
                    "NumberOfFrames"):
            try:
                v = int(v)
            except (TypeError, ValueError):
                continue
        else:
            v = str(v).strip()
            if kw in ("PixelSpacingCalibrationType", "BurnedInAnnotation", "PresentationLUTShape", "ConversionType",
                      "PhotometricInterpretation", "Modality", "ViewPosition"):
                v = v.upper()
        if v is not None:
            meta[key] = v
    for kw, key in DICOM_PRESENCE.items():
        v = ds.get(kw)
        meta[key] = bool(v is not None and str(v).strip())
    meta["iod"] = IOD_BY_SOP.get(meta.get("sop_class_uid"), "other")
    return meta


def _voi_range(ds) -> tuple[float, float] | None:
    """Діапазон виходу VOI для нормування в 0…1: послідовність VOI LUT — 0…2^біт − 1; вікно — як у pydicom
    (діапазон виходу Modality LUT); немає ні того, ні того — None (тоді розтяг за мінімумом і максимумом)."""
    seq = ds.get("VOILUTSequence")
    if seq:
        desc = list(seq[0].LUTDescriptor)
        return 0.0, float(2 ** int(desc[2]) - 1)
    if "WindowCenter" in ds and "WindowWidth" in ds:
        if ds.get("ModalityLUTSequence"):
            lo, hi = 0.0, float(2 ** int(list(ds.ModalityLUTSequence[0].LUTDescriptor)[2]) - 1)
        elif int(ds.get("PixelRepresentation", 0)) == 0:
            lo, hi = 0.0, float(2 ** int(ds.BitsStored) - 1)
        else:
            lo, hi = float(-(2 ** (int(ds.BitsStored) - 1))), float(2 ** (int(ds.BitsStored) - 1) - 1)
        slope, icpt = ds.get("RescaleSlope"), ds.get("RescaleIntercept")
        if slope is not None and icpt is not None:
            lo, hi = lo * float(slope) + float(icpt), hi * float(slope) + float(icpt)
        return (lo, hi) if hi > lo else (hi, lo)
    return None


def _normalise(arr, rng, notes) -> np.ndarray:
    a = np.asarray(arr, dtype=np.float64)
    if rng is None:
        lo, hi = float(np.nanmin(a)), float(np.nanmax(a))
        notes.append("display_minmax_stretch")
    else:
        lo, hi = rng
    if not hi > lo:
        return np.zeros(a.shape, dtype=np.float32)
    return np.clip((a - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)


def _read_dicom(data: bytes, sha: str, force: bool = False) -> CephImage:
    import pydicom
    from pydicom.pixels import apply_modality_lut, apply_voi_lut

    try:
        ds = pydicom.dcmread(io.BytesIO(data), force=force)
    except Exception as e:                                  # noqa: BLE001 — any parse error is «not a DICOM»
        raise ImageReadError("dicom_unreadable", f"DICOM не прочитано ({type(e).__name__})") from None
    if "PixelData" not in ds:
        raise ImageReadError("dicom_no_pixels", "у DICOM немає піксельних даних")
    meta = dicom_meta(ds)
    notes = []
    if int(meta.get("number_of_frames", 1) or 1) > 1:
        raise ImageReadError("dicom_multiframe", "DICOM має кілька кадрів — очікується один знімок ТРГ")
    try:
        arr = ds.pixel_array
    except Exception as e:                                  # noqa: BLE001 — a missing decoder raises various errors
        ts = str(getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", "") or "")
        raise ImageReadError("dicom_pixels_not_decoded",
                             f"пікселі DICOM не розкодовано (синтаксис передачі {ts or 'невідомий'}; стиснені "
                             f"DICOM потребують декодера — питання Р5): {type(e).__name__}") from None
    photometric = meta.get("photometric", "MONOCHROME2")
    if meta.get("sop_class_uid") == DX_FOR_PROCESSING:
        notes.append("dx_for_processing")              # «сирі» дані детектора — показ може бути неправильним
    if arr.ndim == 3:                                  # колір (SC, растрові експорти) — яскравість лише для показу
        rgb = np.asarray(arr, dtype=np.float64)
        bits = int(meta.get("bits_stored", 8) or 8)
        disp = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]) / float(2 ** bits - 1)
        disp = np.clip(disp, 0.0, 1.0).astype(np.float32)
        notes.append("color_converted_to_gray")
    else:
        mod = apply_modality_lut(arr, ds)
        voi = apply_voi_lut(mod, ds, index=0)
        rng = _voi_range(ds)
        disp = _normalise(voi, rng, notes)
        shape = meta.get("presentation_lut_shape")
        invert = photometric == "MONOCHROME1" or (photometric == "MONOCHROME2" and shape == "INVERSE")
        if photometric == "MONOCHROME1" and shape == "IDENTITY":
            notes.append("presentation_lut_conflicts_with_monochrome1")
        if invert:
            disp = (1.0 - disp).astype(np.float32)
    if meta.get("burned_in_annotation") == "YES":
        notes.append("burned_in_annotation")
    h, w = disp.shape[:2]
    return CephImage("dicom", int(w), int(h), disp, meta.get("bits_stored"), sha, meta, notes)


# --------------------------------------------------------------------------------------------------------- raster
def _read_raster(data: bytes, sha: str, fmt: str) -> CephImage:
    from PIL import Image, ImageOps

    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception as e:                                  # noqa: BLE001
        raise ImageReadError("raster_unreadable", f"зображення не прочитано ({type(e).__name__})") from None
    notes, meta = [], {"mode": im.mode}
    if getattr(im, "n_frames", 1) > 1:
        raise ImageReadError("raster_multiframe", "файл має кілька кадрів — очікується один знімок ТРГ")
    info = dict(im.info)
    dens = _raster_density(fmt, info, im)                # з тегів самого файлу, до будь-якого повороту
    try:
        orient = int((im.getexif() or {}).get(0x0112, 1))
    except Exception:                                       # noqa: BLE001 — a broken EXIF block: no orientation
        orient = 1
    if orient not in (0, 1):
        # EXIF Orientation: лікар бачить знімок повернутим, тож і координати точок — у поверненому кадрі
        im = ImageOps.exif_transpose(im)
        notes.append("exif_orientation_applied")
        meta["exif_orientation"] = orient
        if orient in (5, 6, 7, 8) and dens is not None:
            dens = {**dens, "x": dens["y"], "y": dens["x"]}  # чверть оберту міняє осі місцями
    if dens is not None:
        meta["density"] = dens
    mode = im.mode
    if mode in ("I;16", "I;16B", "I;16L", "I;16N", "I", "F"):
        disp = _normalise(np.asarray(im, dtype=np.float64), None, notes)
        bits = 16 if mode.startswith("I;16") else None
    else:
        if mode not in ("L", "1"):
            notes.append("color_converted_to_gray")    # RGB, палітра тощо — яскравість лише для показу
        if mode != "L":
            im = im.convert("L")
        disp = (np.asarray(im, dtype=np.float32) / 255.0).astype(np.float32)
        bits = 8
    h, w = disp.shape[:2]
    return CephImage(fmt, int(w), int(h), disp, bits, sha, meta, notes)


def _raster_density(fmt: str, info: dict, im) -> dict | None:
    """Щільність пікселів растру: {x, y, absolute} — пікселі на дюйм (absolute) чи лише їхнє відношення.  TIFF —
    XResolution / YResolution з ResolutionUnit; JPEG — JFIF (одиниця 0 — лише відношення); PNG — pHYs (одиниця 0 —
    лише відношення); BMP — пікселі на метр."""
    if fmt == "jpeg" and "jfif_density" in info:
        x, y = (float(v) for v in info["jfif_density"])
        unit = int(info.get("jfif_unit", 0))
        if x > 0 and y > 0:
            if unit == 1:
                return {"x": x, "y": y, "absolute": True}
            if unit == 2:
                return {"x": x * 2.54, "y": y * 2.54, "absolute": True}
            return {"x": x, "y": y, "absolute": False}
    if fmt == "png" and "aspect" in info:
        x, y = (float(v) for v in info["aspect"])
        if x > 0 and y > 0:
            return {"x": x, "y": y, "absolute": False}
    if fmt == "tiff":
        tags = getattr(im, "tag_v2", None) or {}
        xr, yr, unit = tags.get(282), tags.get(283), tags.get(296, 2)
        if xr is not None and yr is not None and float(xr) > 0 and float(yr) > 0:
            x, y = float(xr), float(yr)
            if int(unit or 1) == 2:
                return {"x": x, "y": y, "absolute": True}
            if int(unit or 1) == 3:
                return {"x": x * 2.54, "y": y * 2.54, "absolute": True}
            return {"x": x, "y": y, "absolute": False}
    if "dpi" in info:
        try:
            x, y = (float(v) for v in info["dpi"])
        except (TypeError, ValueError):
            return None
        if x > 0 and y > 0:
            return {"x": x, "y": y, "absolute": True}
    return None


# --------------------------------------------------------------------------------- the blocks of the landmarks file
def _rel_equal(a, b) -> bool:
    a, b = np.asarray(a, float), np.asarray(b, float)
    return bool(np.all(np.abs(a / b - 1.0) <= EQUAL_REL))


def input_blocks(img: CephImage) -> dict:
    """Блоки ``image`` і ``scale`` файлу точок (schema/landmarks.schema.json) з метаданих знімка і коди позначок для
    лікаря (``notes``).  Порядок джерел масштабу — А1: лінійки тут ще немає (її позначає анотатор — метод ``ruler``,
    клас A); PixelSpacing (0028,0030) — як є, з ImagerPixelSpacing, NominalScannedPixelSpacing, типом калібрування й
    збільшенням поруч (клас вирішить measure, И5, І1); без PixelSpacing — ImagerPixelSpacing / M (``imager_spacing_
    magnification``; без M — клас C, Ж4); растр — щільність пікселів (``dpi``, клас C: лише відношення кроків, Ж5)."""
    m, notes = img.meta, list(img.notes)
    image = {"width_px": img.width_px, "height_px": img.height_px, "sha256": img.sha256}
    scale: dict = {}
    if img.format == "dicom":
        _dicom_blocks(m, image, scale, notes)
    else:
        _raster_blocks(img.format, m, image, scale, notes)
    if "profile" not in image:
        notes.append("profile_unknown")                 # Р4: лікар підтверджує в анотаторі
    if image.get("acquisition") is None:
        image.pop("acquisition", None)
        notes.append("acquisition_unknown")             # цифровий, скан плівки, фото плівки — каже лікар (З7)
    return {"image": image, "scale": scale or {"method": "none"}, "notes": sorted(set(notes))}


def _dicom_blocks(m: dict, image: dict, scale: dict, notes: list) -> None:
    iod = m.get("iod", "other")
    image["dicom_iod"] = iod
    acq = {"DX": "digital", "CR": "digital"}.get(iod)
    if iod == "SC" and m.get("conversion_type") == "DF":           # (0008,0064) DF — digitized film
        acq = "film_scan"
    image["acquisition"] = acq
    po = m.get("patient_orientation") or []
    if po and po[0][:1] in ("A", "P"):
        # (0020,0020): перше значення — напрямок осі рядка (зліва направо); A — обличчя праворуч, P — ліворуч
        image["profile"] = "right" if po[0][0] == "A" else "left"
        notes.append("profile_from_patient_orientation")
    ps, ips, nsps = m.get("pixel_spacing"), m.get("imager_pixel_spacing"), m.get("nominal_scanned_pixel_spacing")
    for key, v in (("pixel_spacing", ps), ("imager_pixel_spacing", ips), ("nominal_scanned_pixel_spacing", nsps)):
        if v is not None and (len(v) != 2 or min(v) <= 0):
            notes.append(f"{key}_invalid")
    ps = ps if ps is not None and len(ps) == 2 and min(ps) > 0 else None
    ips = ips if ips is not None and len(ips) == 2 and min(ips) > 0 else None
    nsps = nsps if nsps is not None and len(nsps) == 2 and min(nsps) > 0 else None
    mag, msrc = m.get("magnification_0018_1114"), "dicom_0018_1114"
    sid, sod = m.get("sid_mm"), m.get("sod_mm")
    if mag is None and sid and sod and sod > 0:
        mag, msrc = sid / sod, "dicom_sid_sod"         # за визначенням (0018,1114) — те саме SID / SOD (Р1)
    if mag is not None and not (MAGNIFICATION_RANGE[0] <= mag <= MAGNIFICATION_RANGE[1]):
        notes.append("magnification_out_of_range")
        mag = None
    if mag is not None:
        notes.append("magnification_plane_vendor_defined")         # Р1: SOD — до опори, площину визначає виробник
    ctype = m.get("calibration_type")
    if ctype is not None and ctype not in ("GEOMETRY", "FIDUCIAL"):
        notes.append("calibration_type_unknown_value")
        ctype = None
    if m.get("calibration_description_present") and ctype is not None:
        notes.append("calibration_description_present")           # площину / об'єкт — підтвердити (кодом, И5)
    if ps is not None:
        scale.update(method="pixel_spacing", pixel_spacing_mm=ps, plane="midsagittal", imager_pixel_spacing_mm=ips)
        if nsps is not None:
            scale["nominal_scanned_pixel_spacing_mm"] = nsps
        if ctype is not None:
            scale["calibration_type"] = ctype
    elif ips is not None or nsps is not None:
        ref = ips if ips is not None else nsps
        scale.update(method="imager_spacing_magnification", plane="midsagittal", imager_pixel_spacing_mm=ips)
        if nsps is not None:
            scale["nominal_scanned_pixel_spacing_mm"] = nsps
        # з M — уже в серединній площині; без M measure дає клас C (Ж4), а крок детектора лишається для відношення
        # кроків (Ж5)
        scale["pixel_spacing_mm"] = [x / mag for x in ref] if mag is not None else list(ref)
        if ctype is not None:
            notes.append("calibration_type_without_pixel_spacing")
    if mag is not None and scale:
        scale.update(magnification=mag, magnification_source=msrc)
        if sid:
            scale["source_to_midsagittal_mm"] = sid / mag             # D = SID / M (Ж2)
    # відношення кроків (Ж5): з кроків, інакше з PixelAspectRatio; розбіжність джерел — metadata_conflict
    par = m.get("pixel_aspect_ratio")
    asp_par = (par[0] / par[1]) if par is not None and len(par) == 2 and min(par) > 0 else None
    spacings = [s for s in (ps, ips, nsps) if s is not None]
    aspects = [s[0] / s[1] for s in spacings] + ([asp_par] if asp_par is not None else [])
    if len(aspects) >= 2 and not all(_rel_equal(a, aspects[0]) for a in aspects[1:]):
        image["metadata_conflict"] = True
        notes.append("pixel_aspect_sources_disagree")
    if not spacings and asp_par is not None:
        image.update(pixel_aspect_y_over_x=asp_par, pixel_aspect_source="pixel_aspect_ratio_tag")


def _raster_blocks(fmt: str, m: dict, image: dict, scale: dict, notes: list) -> None:
    image["acquisition"] = None
    dens = m.get("density")
    if dens is None:
        notes.append("pixel_aspect_unknown")
        return
    image.update(pixel_aspect_y_over_x=dens["x"] / dens["y"], pixel_aspect_source=ASPECT_SOURCE[fmt])
    if dens["absolute"]:
        # щільність у пікселях на дюйм — лише клас C (теги DPI, З6); крок рядків = 25,4 / y, стовпців = 25,4 / x
        scale.update(method="dpi", pixel_spacing_mm=[25.4 / dens["y"], 25.4 / dens["x"]], plane="midsagittal")
        notes.append("scale_from_dpi_tags")
