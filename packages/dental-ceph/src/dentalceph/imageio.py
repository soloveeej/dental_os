"""Етап 2, крок 1: читання знімка ТРГ і блоки ``image`` та ``scale`` файлу точок з його метаданих.

Формати (рішення А1, 30.10): DICOM (DX / CR / SC) > TIFF 8 / 16 біт > PNG > JPEG > BMP.  Масштаб — за А1 і Ж4
(лінійка назіон-упора → PixelSpacing → ImagerPixelSpacing зі збільшенням → без масштабу); класи A / B / C (З6, И5, І1)
визначає ``measure._scale_class`` з полів, які тут лише переносяться з тегів як є — правила класів тут не
повторюються.

Знеособлення — до будь-якої обробки (правило лікаря): цей модуль читає вже знеособлену копію (крок 2 етапу 2 —
``dentalceph import``) або синтетичні файли тестів.  З метаданих він бере лише технічні теги з білого списку
(``DICOM_TECH``): жодних імен, ID, дат, установ чи вільного тексту — опис калібрування (0028,0A04) лише «є / немає»,
серійний номер апарата — лише «є / немає» (як його вживати для ключа апарата, Л5, — питання Р2, docs/stage2.md).
Виробник і модель (0008,0070), (0008,1090) — теж вільний текст: вони лише в ``meta`` (для профілю апарата, крок 3), у
блоки файлу точок не потрапляють.  Повідомлення помилок не містять шляху файлу.

Відтінки сірого DICOM — за конвеєром PS3.4: Modality LUT (Rescale Slope / Intercept чи послідовність) → VOI LUT
(послідовність, а без неї — вікно Window Center / Width з функцією LINEAR / LINEAR_EXACT / SIGMOID — реалізація
pydicom; 8-бітна VOI LUT — ні: pydicom 3.0.2 рахує її індекси в 8 бітах, огляд кроку 1) → інверсія для MONOCHROME1
(мінімальне значення — біле) або для Presentation LUT Shape INVERSE при MONOCHROME2; PALETTE COLOR і колір —
яскравість.  Будь-який збій цього конвеєра — розтяг за мінімумом і максимумом з позначкою: ``display`` — лише для
показу лікарю (анотатор, звіт), координати точок від нього не залежать.  Стиснені DICOM: JPEG Baseline / Extended і
JPEG 2000 розкодовує Pillow, RLE — сам pydicom; для JPEG Lossless і JPEG-LS декодера в пакеті немає (питання Р5) —
тоді помилка з кодом і назвою синтаксису передачі; стиснення з втратами — позначка.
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
    "LossyImageCompression": "lossy_image_compression",
    "Manufacturer": "manufacturer", "ManufacturerModelName": "model_name",
}
# наявність без значення (вільний текст / ідентифікатор апарата)
DICOM_PRESENCE = {"PixelSpacingCalibrationDescription": "calibration_description_present",
                  "DeviceSerialNumber": "device_serial_present"}
_NUMERIC_LISTS = ("PixelSpacing", "ImagerPixelSpacing", "NominalScannedPixelSpacing", "PixelAspectRatio")
_NUMERIC = ("EstimatedRadiographicMagnificationFactor", "DistanceSourceToDetector", "DistanceSourceToPatient")
_INTS = ("Rows", "Columns", "SamplesPerPixel", "BitsAllocated", "BitsStored", "PixelRepresentation", "NumberOfFrames")
_UPPER = ("PixelSpacingCalibrationType", "BurnedInAnnotation", "PresentationLUTShape", "ConversionType",
          "PhotometricInterpretation", "Modality", "ViewPosition", "LossyImageCompression")

# PS3.4 SOP-класи → тип об'єкта для правил І1 (у DX ImagerPixelSpacing — тип 1, у SC його немає)
IOD_BY_SOP = {
    "1.2.840.10008.5.1.4.1.1.1": "CR",
    "1.2.840.10008.5.1.4.1.1.1.1": "DX", "1.2.840.10008.5.1.4.1.1.1.1.1": "DX",         # for presentation / processing
    "1.2.840.10008.5.1.4.1.1.7": "SC", "1.2.840.10008.5.1.4.1.1.7.1": "SC", "1.2.840.10008.5.1.4.1.1.7.2": "SC",
    "1.2.840.10008.5.1.4.1.1.7.3": "SC", "1.2.840.10008.5.1.4.1.1.7.4": "SC",
}
DX_FOR_PROCESSING = "1.2.840.10008.5.1.4.1.1.1.1.1"
# синтаксиси передачі зі стисненням з втратами: завжди / можливо (лише з LossyImageCompression «00» — без втрат)
LOSSY_TS = {"1.2.840.10008.1.2.4.50", "1.2.840.10008.1.2.4.51", "1.2.840.10008.1.2.4.81"}   # JPEG Baseline, Extended, JPEG-LS near
MAYBE_LOSSY_TS = {"1.2.840.10008.1.2.4.91", "1.2.840.10008.1.2.4.203"}                       # JPEG 2000, HTJ2K
# «рівні» кроки / відношення — округлення десяткових рядків DICOM (технічний допуск, як measure.EQUAL_SPACING_REL)
EQUAL_REL = 1e-3
# А1 (30.10): розбіжність джерел масштабу > 2 % → мм приховано — тут для двох тегів збільшення, (0018,1114) і SID / SOD
SOURCES_DISAGREE_REL = 0.02
# И5: збільшення ТРГ цитованих апаратів (geometry.yaml: pixel_spacing_to_imager_ratio); M з тегів поза ним не
# передається — моє поширення смуги И5 на M з тегів, питання Р1 (docs/stage2.md)
MAGNIFICATION_BAND = (1.08, 1.16)
RASTER_MAGIC = ((b"II*\x00", "tiff"), (b"MM\x00*", "tiff"), (b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8", "jpeg"),
                (b"BM", "bmp"))
# звідки відношення кроків растру (поле image.pixel_aspect_source)
ASPECT_SOURCE = {"tiff": "tiff_resolution", "jpeg": "jfif_density", "png": "png_phys", "bmp": "bmp_resolution"}


class ImageReadError(ValueError):
    """Знімок не прочитано: ``code`` — машинний код, повідомлення — українською, без шляху файлу."""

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
    raise ImageReadError("format_unknown", "формат не розпізнано: очікується DICOM, TIFF, PNG, JPEG чи BMP (DICOM без "
                                           "преамбули Part 10 — з розширенням .dcm)")


def read_image(path) -> CephImage:
    """Прочитати знімок (DICOM, TIFF, PNG, JPEG, BMP) — пікселі для показу й технічні метадані."""
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as e:
        raise ImageReadError("file_unreadable", f"файл не прочитано ({type(e).__name__})") from None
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
    return out if out and all(np.isfinite(out)) else None


def dicom_meta(ds) -> dict:
    """Білий список технічних атрибутів (``DICOM_TECH``) і наявність ``DICOM_PRESENCE`` — більше нічого; атрибут, що є,
    але не читається як число, — у ``invalid`` (лише його поле, без значення)."""
    meta, invalid = {}, []
    for kw, key in DICOM_TECH.items():
        if kw not in ds:
            continue
        try:
            v = ds.get(kw)
        except Exception:                                   # noqa: BLE001 — a value pydicom cannot convert
            invalid.append(key)
            continue
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        if kw in _NUMERIC_LISTS:
            v = _num_list(v)
        elif kw in _NUMERIC:
            v = (_num_list(v) or [None])[0]
        elif kw == "PatientOrientation":
            v = [str(x).strip().upper() for x in (v if not isinstance(v, str) else v.split("\\"))]
        elif kw in _INTS:
            try:
                v = int(v)
            except (TypeError, ValueError):
                v = None
        else:
            v = str(v).strip()
            if kw in _UPPER:
                v = v.upper()
        if v is None:
            invalid.append(key)
        else:
            meta[key] = v
    for kw, key in DICOM_PRESENCE.items():
        v = ds.get(kw)
        meta[key] = bool(v is not None and str(v).strip())
    meta["iod"] = IOD_BY_SOP.get(meta.get("sop_class_uid"), "other")
    ts = getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", None)
    if ts:
        meta["transfer_syntax_uid"] = str(ts)
    if invalid:
        meta["invalid"] = sorted(invalid)
    return meta


def _voi_kind(ds) -> str | None:
    """Яку VOI вжити — так само, як ``pydicom.pixels.apply_voi_lut`` (послідовність VOI LUT, коли в її першому елементі є
    і LUT Descriptor, і LUT Data, перед вікном): ``lut``, ``window`` або None."""
    seq = ds.get("VOILUTSequence")
    if seq and seq[0].get("LUTDescriptor") is not None and seq[0].get("LUTData") is not None:
        return "lut"
    if ds.get("WindowCenter") is not None and ds.get("WindowWidth") is not None:
        return "window"
    return None


def _window_range(ds) -> tuple[float, float]:
    """Діапазон виходу вікна, як у ``pydicom.pixels.apply_windowing``: нижче вікна — перше значення, вище — друге (з
    від'ємним Rescale Slope перше більше — тоді й нормування навпаки, огляд кроку 1)."""
    if ds.get("ModalityLUTSequence"):
        lo, hi = 0.0, float(2 ** int(list(ds.ModalityLUTSequence[0].LUTDescriptor)[2]) - 1)
    elif int(ds.get("PixelRepresentation", 0)) == 0:
        lo, hi = 0.0, float(2 ** int(ds.BitsStored) - 1)
    else:
        lo, hi = float(-(2 ** (int(ds.BitsStored) - 1))), float(2 ** (int(ds.BitsStored) - 1) - 1)
    slope, icpt = ds.get("RescaleSlope"), ds.get("RescaleIntercept")
    if slope is not None and icpt is not None:
        lo, hi = lo * float(slope) + float(icpt), hi * float(slope) + float(icpt)
    return lo, hi


def _normalise(arr, rng, notes) -> np.ndarray:
    a = np.asarray(arr, dtype=np.float64)
    if rng is None:
        lo, hi = float(np.nanmin(a)), float(np.nanmax(a))
        notes.append("display_minmax_stretch")
    else:
        lo, hi = rng
    if hi == lo or not np.isfinite(hi - lo):
        return np.zeros(a.shape, dtype=np.float32)
    return np.clip((a - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)


def _grey_display(arr, ds, meta, notes) -> np.ndarray:
    """PS3.4: Modality LUT → VOI → Presentation; будь-який збій кроку — без нього, з позначкою (лише показ)."""
    from pydicom.pixels import apply_modality_lut, apply_voi, apply_windowing

    try:
        mod = apply_modality_lut(arr, ds)
    except Exception:                                       # noqa: BLE001 — e.g. a Modality LUT of 12-bit entries
        mod = np.asarray(arr, dtype=np.float64)
        notes.append("display_modality_lut_not_applied")
    try:
        kind = _voi_kind(ds)
        if kind == "lut" and int(list(ds.VOILUTSequence[0].LUTDescriptor)[2]) == 8:
            # pydicom 3.0.2 keeps the LUT index in the entries' type (8 bits): indices wrap modulo 256 — not applied
            notes.append("display_voi_lut_8bit_not_applied")
            kind = "window" if ds.get("WindowCenter") is not None and ds.get("WindowWidth") is not None else None
        if kind == "lut":
            voi = apply_voi(mod, ds, index=0)
            rng = (0.0, float(2 ** int(list(ds.VOILUTSequence[0].LUTDescriptor)[2]) - 1))
        elif kind == "window":
            voi = apply_windowing(mod, ds, index=0)
            rng = _window_range(ds)
        else:
            voi, rng = mod, None
    except Exception:                                       # noqa: BLE001 — width 0, an unknown function, text …
        voi, rng = mod, None
        notes.append("display_voi_not_applied")
    disp = _normalise(voi, rng, notes)
    photometric, shape = meta.get("photometric", "MONOCHROME2"), meta.get("presentation_lut_shape")
    invert = photometric == "MONOCHROME1"
    if photometric == "MONOCHROME2" and shape == "INVERSE":
        invert = True
        notes.append("presentation_lut_inverse_with_monochrome2")
    elif photometric == "MONOCHROME1" and shape == "IDENTITY":
        notes.append("presentation_lut_identity_with_monochrome1")       # MONOCHROME1 stays inverted
    if "PresentationLUTSequence" in ds:
        notes.append("presentation_lut_sequence_ignored")
    return (1.0 - disp).astype(np.float32) if invert else disp


def load_dicom(data: bytes, force: bool = False):
    """``(ds, arr, meta, notes)``: розібраний набір даних, його розкодовані збережені значення, технічні метадані з
    білого списку й позначки читання (стиснення, дані «для обробки») — для читача й для знеособлення (крок 2)."""
    import pydicom
    from pydicom.dataset import FileMetaDataset
    from pydicom.uid import ExplicitVRBigEndian, ExplicitVRLittleEndian, ImplicitVRLittleEndian

    try:
        ds = pydicom.dcmread(io.BytesIO(data), force=force)
    except Exception as e:                                  # noqa: BLE001 — any parse error is «not a DICOM»
        raise ImageReadError("dicom_unreadable", f"DICOM не прочитано ({type(e).__name__})") from None
    if "PixelData" not in ds:
        raise ImageReadError("dicom_no_pixels", "у DICOM немає піксельних даних")
    if getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", None) is None:
        # a raw dataset without the file meta group: its own encoding is the transfer syntax (uncompressed)
        implicit, little = ds.original_encoding
        if not hasattr(ds, "file_meta") or ds.file_meta is None:
            ds.file_meta = FileMetaDataset()
        ds.file_meta.TransferSyntaxUID = (ImplicitVRLittleEndian if implicit else
                                          ExplicitVRLittleEndian if little else ExplicitVRBigEndian)
    meta = dicom_meta(ds)
    notes = []
    if int(meta.get("number_of_frames", 1) or 1) > 1:
        raise ImageReadError("dicom_multiframe", "DICOM має кілька кадрів — очікується один знімок ТРГ")
    ts = ds.file_meta.TransferSyntaxUID
    try:
        arr = ds.pixel_array
    except Exception as e:                                  # noqa: BLE001 — a missing decoder raises various errors
        if getattr(ts, "is_compressed", False):
            raise ImageReadError("dicom_pixels_not_decoded",
                                 f"пікселі DICOM не розкодовано: для синтаксису передачі {ts} ({ts.name}) у пакеті "
                                 f"немає декодера (питання Р5; {type(e).__name__})") from None
        raise ImageReadError("dicom_pixels_unreadable",
                             f"пікселі DICOM не прочитано (обрізані дані чи суперечливі атрибути зображення; "
                             f"{type(e).__name__})") from None
    if str(ts) in LOSSY_TS or meta.get("lossy_image_compression") == "01":
        notes.append("lossy_compression")
    elif str(ts) in MAYBE_LOSSY_TS and meta.get("lossy_image_compression") != "00":
        notes.append("possibly_lossy_compression")
    if meta.get("sop_class_uid") == DX_FOR_PROCESSING:
        notes.append("dx_for_processing")              # «сирі» дані детектора — показ може бути неправильним
    return ds, arr, meta, notes


def _read_dicom(data: bytes, sha: str, force: bool = False) -> CephImage:
    ds, arr, meta, notes = load_dicom(data, force)
    disp = dicom_display(ds, arr, meta, notes)
    if meta.get("burned_in_annotation") == "YES":
        notes.append("burned_in_annotation")
    h, w = disp.shape[:2]
    return CephImage("dicom", int(w), int(h), disp, meta.get("bits_stored"), sha, meta, notes)


def dicom_display(ds, arr, meta, notes) -> np.ndarray:
    """Пікселі для показу (0 — чорне, 1 — біле): колір і PALETTE COLOR — яскравість, сірі — конвеєр PS3.4."""
    from pydicom.pixels import apply_color_lut

    photometric = meta.get("photometric", "MONOCHROME2")
    if photometric == "PALETTE COLOR" or arr.ndim == 3:   # колір — яскравість лише для показу
        try:
            if photometric == "PALETTE COLOR":          # the palette's own output range (its entries' type)
                rgb = apply_color_lut(arr, ds)
                top = float(np.iinfo(rgb.dtype).max) if np.issubdtype(rgb.dtype, np.integer) else 1.0
            else:                                       # RGB samples — their stored bits
                rgb, top = arr, float(2 ** int(meta.get("bits_stored", 8) or 8) - 1)
            rgb = np.asarray(rgb, dtype=np.float64)
            disp = np.clip((0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]) / top, 0.0, 1.0)
            disp = disp.astype(np.float32)
        except Exception:                                   # noqa: BLE001 — a broken palette: the indices stretched
            disp = _normalise(arr if arr.ndim == 2 else np.mean(arr, axis=-1), None, notes)
            notes.append("display_palette_not_applied")
        notes.append("color_converted_to_gray")
        return disp
    return _grey_display(arr, ds, meta, notes)


# --------------------------------------------------------------------------------------------------------- raster
def _read_raster(data: bytes, sha: str, fmt: str) -> CephImage:
    im, meta, notes = open_raster(data, fmt)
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


def open_raster(data: bytes, fmt: str):
    """``(im, meta, notes)``: зображення Pillow так, як його бачить лікар (основний кадр, EXIF-поворот застосовано,
    пікселі завантажено), метадані (режим, щільність, поворот) і позначки — для читача й для знеособлення (крок 2)."""
    from PIL import Image, ImageOps

    notes, meta = [], {}
    try:
        im = Image.open(io.BytesIO(data))
        frames = int(getattr(im, "n_frames", 1) or 1)
        if frames > 1:
            # MPO (a JPEG with an MPF preview) — the first image is the primary one; a TIFF with a thumbnail page —
            # its largest page; anything else — an error
            if im.format not in ("MPO", "TIFF"):
                raise ImageReadError("raster_multiframe", "файл має кілька кадрів — очікується один знімок ТРГ")
            best = 0
            if im.format == "TIFF":
                sizes = []
                for i_ in range(frames):
                    im.seek(i_)
                    sizes.append(im.size[0] * im.size[1])
                best = int(np.argmax(sizes))
            im.seek(best)
            notes.append("raster_extra_frames_ignored")
        meta["mode"] = im.mode
        info = dict(im.info)
        dens = _raster_density(fmt, info, im)          # з тегів самого файлу, до будь-якого повороту
        try:
            orient = int((im.getexif() or {}).get(0x0112, 1) or 1)     # before load: Pillow's TIFF load applies it
        except Exception:                                   # noqa: BLE001 — a broken EXIF block: no orientation
            orient = 1
        im.load()
    except ImageReadError:
        raise
    except Exception as e:                                  # noqa: BLE001
        raise ImageReadError("raster_unreadable", f"зображення не прочитано ({type(e).__name__})") from None
    if 2 <= orient <= 8:
        # EXIF Orientation: лікар бачить знімок повернутим, тож і координати точок — у поверненому кадрі; TIFF
        # Pillow повертає сам під час читання (і прибирає тег), решту — ми
        try:
            still = int((im.getexif() or {}).get(0x0112, 1) or 1)
        except Exception:                                   # noqa: BLE001
            still = 1
        if still == orient:
            im = ImageOps.exif_transpose(im)
        notes.append("exif_orientation_applied")
        meta["exif_orientation"] = orient
        if orient >= 5 and dens is not None:
            dens = {**dens, "x": dens["y"], "y": dens["x"]}  # чверть оберту міняє осі місцями
    elif orient not in (0, 1):
        notes.append("exif_orientation_invalid")             # значення поза 1–8: нічого не повернуто
    if dens is not None:
        meta["density"] = dens
    return im, meta, notes


def _raster_density(fmt: str, info: dict, im) -> dict | None:
    """Щільність пікселів растру з полів самого файлу: {x, y, absolute} — пікселі на дюйм (absolute) чи лише їхнє
    відношення.  TIFF — XResolution / YResolution з ResolutionUnit (за замовчуванням — дюйм); JPEG — лише сегмент JFIF
    (одиниця 0 — лише відношення; без JFIF Pillow підставляє EXIF XResolution для обох осей або 72 — це не поле файлу,
    огляд кроку 1); PNG — pHYs (одиниця 0 — лише відношення); BMP — пікселі на метр."""
    if fmt == "jpeg":
        if "jfif_density" not in info:
            return None
        x, y = (float(v) for v in info["jfif_density"])
        unit = int(info.get("jfif_unit", 0))
        if not (x > 0 and y > 0):
            return None
        if unit == 1:
            return {"x": x, "y": y, "absolute": True}
        if unit == 2:
            return {"x": x * 2.54, "y": y * 2.54, "absolute": True}
        return {"x": x, "y": y, "absolute": False}
    if fmt == "tiff":
        tags = getattr(im, "tag_v2", None) or {}
        xr, yr, unit = tags.get(282), tags.get(283), tags.get(296, 2)
        if xr is None or yr is None or not (float(xr) > 0 and float(yr) > 0):
            return None
        x, y = float(xr), float(yr)
        if int(unit or 1) == 2:
            return {"x": x, "y": y, "absolute": True}
        if int(unit or 1) == 3:
            return {"x": x * 2.54, "y": y * 2.54, "absolute": True}
        return {"x": x, "y": y, "absolute": False}
    if fmt == "png" and "aspect" in info:
        x, y = (float(v) for v in info["aspect"])
        return {"x": x, "y": y, "absolute": False} if x > 0 and y > 0 else None
    if fmt in ("png", "bmp") and "dpi" in info:                   # pHYs in metres / BMP pixels per metre
        try:
            x, y = (float(v) for v in info["dpi"])
        except (TypeError, ValueError):
            return None
        return {"x": x, "y": y, "absolute": True} if x > 0 and y > 0 else None
    return None


# --------------------------------------------------------------------------------- the blocks of the landmarks file
def _rel_equal(a, b, tol=EQUAL_REL) -> bool:
    a, b = np.asarray(a, float), np.asarray(b, float)
    return bool(np.all(np.abs(a / b - 1.0) <= tol))


def input_blocks(img: CephImage, magnification_band=MAGNIFICATION_BAND, profile=None) -> dict:
    """Блоки ``image`` і ``scale`` файлу точок (schema/landmarks.schema.json) з метаданих знімка і коди позначок для
    лікаря (``notes``).  Порядок джерел масштабу — А1: лінійки тут ще немає (її позначає анотатор — метод ``ruler``,
    клас A); PixelSpacing (0028,0030) — як є, з ImagerPixelSpacing, NominalScannedPixelSpacing, типом калібрування й
    збільшенням поруч (клас вирішить measure, И5, І1); без PixelSpacing — ImagerPixelSpacing / M (``imager_spacing_
    magnification``; без M — клас C, Ж4); растр — щільність пікселів (``dpi``, клас C: лише відношення кроків, Ж5).
    ``magnification_band`` — смуга И5 (geometry.yaml: pixel_spacing_to_imager_ratio): M з тегів поза нею не передається.
    ``profile`` — звірений профіль апарата (devices.py, крок 3): доповнює те, чого в тегах немає (M, площину
    калібрування, конвенцію PixelSpacing, крок рідного кадру, D, g)."""
    from .devices import apply_profile

    m, notes = img.meta, list(img.notes)
    image = {"width_px": img.width_px, "height_px": img.height_px, "sha256": img.sha256}
    scale: dict = {}
    if img.format == "dicom":
        _dicom_blocks(m, image, scale, notes, magnification_band)
    else:
        _raster_blocks(img.format, m, image, scale, notes)
    apply_profile(m, image, scale, notes, profile, magnification_band)
    if scale and "method" not in scale:
        scale["method"] = "none"
    if "profile" not in image:
        notes.append("profile_unknown")                 # Р4: лікар підтверджує в анотаторі
    if image.get("acquisition") is None:
        image.pop("acquisition", None)
        notes.append("acquisition_unknown")             # цифровий, скан плівки, фото плівки — каже лікар (З7)
    return {"image": image, "scale": scale or {"method": "none"}, "notes": sorted(set(notes))}


def _magnification(m: dict, notes: list, band) -> tuple[float | None, str | None]:
    """M із (0018,1114), без нього — SID / SOD (за визначенням те саме відношення, Р1); обидва є й різняться > 2 % — M
    немає (А1: джерела розходяться); поза смугою И5 — немає (Р1)."""
    m_tag = m.get("magnification_0018_1114")
    sid, sod = m.get("sid_mm"), m.get("sod_mm")
    m_ss = sid / sod if (sid is not None and sod is not None and sid > 0 and sod > 0) else None
    if m_tag is not None and m_ss is not None and not _rel_equal(m_tag, m_ss, SOURCES_DISAGREE_REL):
        notes.append("magnification_tags_disagree")
        return None, None
    mag, src = (m_tag, "dicom_0018_1114") if m_tag is not None else (m_ss, "dicom_sid_sod")
    if mag is not None and not (band[0] * (1.0 - 1e-9) <= mag <= band[1] * (1.0 + 1e-9)):
        notes.append("magnification_outside_ceph_range")
        return None, None
    return (mag, src) if mag is not None else (None, None)


def _dicom_blocks(m: dict, image: dict, scale: dict, notes: list, band) -> None:
    iod = m.get("iod", "other")
    image["dicom_iod"] = iod
    acq = {"DX": "digital", "CR": "digital"}.get(iod)
    if iod == "SC" and m.get("conversion_type") == "DF":           # (0008,0064) DF — digitized film
        acq = "film_scan"
    image["acquisition"] = acq
    for key in m.get("invalid") or []:
        notes.append(f"{key}_invalid")                 # тег є, але не читається — як відсутній, з позначкою
    po = m.get("patient_orientation") or []
    # (0020,0020): перше значення — напрямок осі рядка (зліва направо): A — обличчя праворуч, P — ліворуч; друге — осі
    # стовпця (згори вниз): F — знімок стоїть як звичайно; інакше (H — догори дриґом, …) профіль не визначаємо
    if len(po) >= 2 and po[0][:1] in ("A", "P") and po[1][:1] == "F":
        image["profile"] = "right" if po[0][0] == "A" else "left"
        notes.append("profile_from_patient_orientation")
    elif po:
        notes.append("patient_orientation_not_upright_lateral")
    ps, ips, nsps = m.get("pixel_spacing"), m.get("imager_pixel_spacing"), m.get("nominal_scanned_pixel_spacing")
    for key, v in (("pixel_spacing", ps), ("imager_pixel_spacing", ips), ("nominal_scanned_pixel_spacing", nsps)):
        if v is not None and (len(v) != 2 or min(v) <= 0):
            notes.append(f"{key}_invalid")
    ps = ps if ps is not None and len(ps) == 2 and min(ps) > 0 else None
    ips = ips if ips is not None and len(ips) == 2 and min(ips) > 0 else None
    nsps = nsps if nsps is not None and len(nsps) == 2 and min(nsps) > 0 else None
    ctype = m.get("calibration_type")
    if ctype is not None and ctype not in ("GEOMETRY", "FIDUCIAL"):
        notes.append("calibration_type_unknown_value")
        ctype = None
    if m.get("calibration_description_present") and ctype is not None:
        notes.append("calibration_description_present")           # площину / об'єкт — підтвердити (кодом, И5)
    mag, msrc = (None, None)
    if ps is not None or ips is not None or nsps is not None:
        mag, msrc = _magnification(m, notes, band)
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
        # з M — уже в серединній площині; без M — крок детектора як є: measure дає клас C (Ж4), а відношення кроків
        # лишається відомим (Ж5) — виняток, описаний у схемі
        scale["pixel_spacing_mm"] = [x / mag for x in ref] if mag is not None else list(ref)
        if ctype is not None:
            notes.append("calibration_type_without_pixel_spacing")
    if mag is not None:
        scale.update(magnification=mag, magnification_source=msrc)
        notes.append("magnification_plane_vendor_defined")         # Р1: SOD — до опори, площину визначає виробник
        sid = m.get("sid_mm")
        if sid is not None and sid > 0:
            scale["source_to_midsagittal_mm"] = sid / mag             # D = SID / M (Ж2)
    # відношення кроків (Ж5): з кроків, інакше з PixelAspectRatio; розбіжність джерел — metadata_conflict
    par = m.get("pixel_aspect_ratio")
    asp_par = (par[0] / par[1]) if par is not None and len(par) == 2 and min(par) > 0 else None
    if par is not None and asp_par is None:
        notes.append("pixel_aspect_ratio_invalid")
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
