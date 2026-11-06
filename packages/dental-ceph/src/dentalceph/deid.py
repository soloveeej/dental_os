"""Етап 2, крок 2: знеособлення знімків ТРГ і ID — ``dentalceph import`` і ``dentalceph redact`` (рішення 30.10;
Р2 і Р3 від 06.11.2026).

Правила — ті самі, що в ``dentalct.anonymize`` («only voxels and geometry leave»), власною копією: пакети обмінюються
лише файлами (docs/architecture.md); кандидат на ``dental-core``, коли там з'явиться спільний модуль ID.

* ID — випадкові 8 знаків A–Z і 0–9 (не з імені, тож не обертається).  Спільна таблиця ``ids.csv`` (``anon_id, jaw,
  case, source, sha256, anonymized_at``; рядки ТРГ — ``jaw`` = ``ceph``, ``ceph2`` …) лишається в клініці.
* Справа (тека, zip або файл знімка) бере ID: того самого файлу, імпортованого раніше; справи з тією самою назвою (без
  регістру й роздільників — ``norm_key``); з таблиці пар (``--pairs``: стовпці ``ceph_case`` і ``case``); справи,
  назва якої дорівнює DICOM PatientID (номер пацієнта; у dental-ct — лише назви справ сканів, тут — будь-яких справ
  таблиці: сканів, КПКТ і ТРГ, — моє розширення).  Інакше — новий.  Справа зі знімками різних PatientID — помилка.
* Далі йде нова копія, а не оригінал, очищений за PS3.15 (Р2): DICOM — розкодовані пікселі без стиснення й технічні
  атрибути білого списку (``COPY_TAGS``); растр — PNG лише з пікселями (EXIF-поворот застосовано) і щільністю pHYs.
  UID — нові; ім'я й ID пацієнта в копії — псевдонім.  Виробник і модель (вільний текст) — як є лише тоді, коли
  збігаються з профілем апарата (крок 3; до нього профілів немає), інакше солоний хеш; серійний номер — лише в
  ``ceph_private.csv``; ключ апарата в маніфесті — sha256 виробника, моделі, серійного номера й розміру кадру з сіллю,
  що лежить лише в клініці (``ceph_salt_private.csv`` поруч з ``ids.csv``).  Накладки (60xx), мініатюри, приватні
  теги, описи й інший вільний текст у копію не потрапляють.
* Вшитий текст (Р3 а + в): тег BurnedInAnnotation — у маніфест; кожна копія спершу в ``pending/`` (``burned_in_text:
  unchecked``) і до спільної теки переходить лише після підтвердження лікаря «тексту з даними пацієнта немає» чи
  зафарбовування позначених ним областей (``redact``).
* Імена, дати, UID, назви файлів — лише в ``ceph_private.csv``; маніфест ``manifest_ceph.csv`` — апарат і параметри
  знімка без дат, лише дні від першого знімка ТРГ пацієнта (рішення 30.10).  Повідомлення — без назв файлів і справ:
  номер знімка й справи в порядку обходу (``ceph_private.csv`` називає їх).
* Заготовка файлу точок ``<ID>_<знімок>_landmarks.json`` — блоки ``image`` і ``scale`` з метаданих оригіналу (крок 1),
  ``study``, а зі заголовка DICOM — стать і вік у повних роках на дату знімка (дати нікуди не пишуться).
"""

from __future__ import annotations

import copy
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import string
import struct
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import __version__
from .imageio import (DICOM_TECH, MAGNIFICATION_BAND, RASTER_MAGIC, ImageReadError, input_blocks, load_dicom,
                      open_raster, read_image)

_ALPHABET = string.ascii_uppercase + string.digits
MAPPING_FIELDS = ["anon_id", "jaw", "case", "source", "sha256", "anonymized_at"]      # як у dental-ct і aligner-seg
PRIVATE_FIELDS = ["anon_id", "tag", "file", "status", "reason", "case", "source", "sha256", "patient_id",
                  "patient_name", "study_date", "study_uid", "series_uid", "sop_uid", "manufacturer", "model",
                  "device_serial", "anonymized_at"]
MANIFEST_FIELDS = ["anon_id", "tag", "file", "view", "landmarks", "format", "dicom_iod", "modality", "view_position",
                   "width_px", "height_px", "bits_stored", "photometric", "manufacturer", "model", "device_key",
                   "scale_method", "pixel_spacing_mm", "imager_pixel_spacing_mm", "calibration_type", "magnification",
                   "pixel_aspect", "lossy", "burned_in_annotation", "burned_in_text", "redacted_regions",
                   "checked_by", "days_from_first_ceph", "id_source", "notes"]
SALT_FIELDS = ["salt"]
MANIFEST = "manifest_ceph.csv"
PENDING = "pending"
LANDMARKS_VERSION = "1.1"
# dentalct.anonymize: ≥ 20 файлів однієї серії — об'єм (зрізи КПКТ), а не ТРГ (технічна межа dental-ct)
SLICE_SERIES_MIN = 20
TAG_RE = re.compile(r"^ceph([2-9]|[1-9][0-9]+)?$")
CODE_RE = re.compile(r"^[A-Z0-9]{1,4}$")          # код працівника, як у журналі файлу точок
NAME_RE = re.compile(r"^([A-Z0-9]{8})_(ceph(?:[2-9]|[1-9][0-9]+)?)$")

# технічні атрибути, які нова копія DICOM бере з оригіналу як є (Р2; без вільного тексту: LO, LT, ST, UT, PN тут
# немає — ані Rescale Type, ані описів калібрування, вікна чи LUT); атрибути модуля пікселів (Rows, Columns, Bits …)
# пишуться з розкодованого масиву
COPY_TAGS = (
    "SOPClassUID", "Modality", "ImageType", "PresentationIntentType", "PixelSpacing", "ImagerPixelSpacing",
    "NominalScannedPixelSpacing", "PixelSpacingCalibrationType", "EstimatedRadiographicMagnificationFactor",
    "DistanceSourceToDetector", "DistanceSourceToPatient", "PixelAspectRatio", "PatientOrientation", "ViewPosition",
    "ConversionType", "BurnedInAnnotation", "PresentationLUTShape", "RescaleSlope", "RescaleIntercept",
    "WindowCenter", "WindowWidth", "VOILUTFunction", "PixelIntensityRelationship", "PixelIntensityRelationshipSign",
    "PixelPaddingValue", "LossyImageCompression", "LossyImageCompressionRatio", "LossyImageCompressionMethod",
    "RedPaletteColorLookupTableDescriptor", "GreenPaletteColorLookupTableDescriptor",
    "BluePaletteColorLookupTableDescriptor", "RedPaletteColorLookupTableData", "GreenPaletteColorLookupTableData",
    "BluePaletteColorLookupTableData",
)
# послідовності LUT — лише ці елементи кожного пункту (LUT Explanation — вільний текст, ні)
LUT_SEQUENCES = {"VOILUTSequence": ("LUTDescriptor", "LUTData"),
                 "ModalityLUTSequence": ("LUTDescriptor", "ModalityLUTType", "LUTData")}
_TECH_KEYWORD = {v: k for k, v in DICOM_TECH.items()}
_LOSSY_METHOD = {"1.2.840.10008.1.2.4.50": "ISO_10918_1", "1.2.840.10008.1.2.4.51": "ISO_10918_1",
                 "1.2.840.10008.1.2.4.81": "ISO_14495_1"}
_DATE_KEYWORDS = ("StudyDate", "SeriesDate", "AcquisitionDate", "ContentDate")
# не знімок ТРГ — пропуск, а не помилка: DICOM без пікселів (SR, KO, PR …) і кількакадровий
SKIP_CODES = ("dicom_no_pixels", "dicom_multiframe")


class DeidError(RuntimeError):
    """Знеособлення не виконано: ``code`` — машинний код, повідомлення — українською, без назв файлів."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------------------------------- ID rules (dental-ct)
def new_id(used: set) -> str:
    while True:
        cid = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if cid not in used:
            used.add(cid)
            return cid


def norm_key(s: str) -> str:
    """Назви справ і номери пацієнтів порівнюються без регістру, пробілів і роздільників (як у dental-ct)."""
    return re.sub(r"[\s_\-\.]+", "", str(s)).strip().lower()


def _tag(n: int) -> str:
    return "ceph" if n <= 1 else f"ceph{n}"


def _tag_number(tag: str) -> int:
    m = TAG_RE.match(tag or "")
    return (int(m.group(1)) if m.group(1) else 1) if m else 0


# ------------------------------------------------------------------------------------------------ tables (CSV)
def _read_csv(path: Path | None) -> list[dict]:
    if path is None or not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _append_csv(path: Path, fields: list[str], rows: list[dict], key: tuple[str, ...]) -> None:
    """Дописати рядки, пропустивши ті, чиї стовпці ``key`` уже є у файлі (повторні запуски)."""
    seen = {tuple(r.get(k, "") for k in key) for r in _read_csv(path)}
    rows = [r for r in rows if tuple(str(r.get(k, "")) for k in key) not in seen]
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    header = None
    if path.exists() and path.stat().st_size > 0:
        with open(path, newline="", encoding="utf-8") as fh:
            header = next(csv.reader(fh), None)
    if header and header != fields:
        missing = [f for f in fields if f not in header]
        if missing:
            raise DeidError("table_columns", f"{path.name}: інші стовпці; бракує {missing}")
        fields = header
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if not header:
            w.writeheader()
        w.writerows(rows)


def _check_private_location(dst: Path, *private: Path) -> None:
    """Таблиці клініки — поза текою, яку ділитимуть (як у dental-ct)."""
    d = dst.resolve()
    for p in private:
        if p is None:
            continue
        pr = p.resolve()
        if d == pr.parent or d in pr.parents:
            raise DeidError("private_inside_dst", f"{p.name} має лежати поза текою знеособлених копій")


def load_salt(path: Path, create: bool) -> str:
    """Сіль ключа апарата й хешів вільного тексту (Р2): лише в клініці, поруч з ``ids.csv``.  Втратити — ключі апаратів
    нових знімків не збігатимуться зі старими."""
    rows = _read_csv(path)
    if rows and re.fullmatch(r"[0-9a-f]{64}", rows[0].get("salt", "") or ""):
        return rows[0]["salt"]
    if rows:
        raise DeidError("salt_invalid", f"{path.name}: сіль пошкоджено — відновіть файл з резервної копії")
    if not create:
        return ""
    salt = secrets.token_hex(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SALT_FIELDS)
        w.writeheader()
        w.writerow({"salt": salt})
    return salt


def _hash(salt: str, kind: str, *parts) -> str:
    h = hashlib.sha256(salt.encode("ascii"))
    h.update(kind.encode("ascii"))
    for p in parts:
        h.update(b"\x1f" + str(p).encode("utf-8"))
    return h.hexdigest()[:16]


def _norm_text(v) -> str:
    return " ".join(str(v or "").split()).upper()


def device_key(salt: str, manufacturer, model, serial, rows, cols) -> str:
    """Ключ апарата (Л5, Р2): виробник + модель + серійний номер + розмір кадру з сіллю; без жодного з перших трьох —
    невідомий (порожній), бо інакше всі невідомі апарати одного кадру злилися б."""
    if not (salt and (_norm_text(manufacturer) or _norm_text(model) or _norm_text(serial))):
        return ""
    return _hash(salt, "device", _norm_text(manufacturer), _norm_text(model), _norm_text(serial), f"{rows}x{cols}")


def free_text_value(salt: str, kind: str, text, known: bool) -> str:
    """Виробник чи модель для копії й маніфесту (Р2): як є, коли пара збігається з профілем апарата, інакше хеш."""
    t = " ".join(str(text or "").split())
    if not t:
        return ""
    return t if known else f"anon:{_hash(salt, kind, _norm_text(t))}"


# ------------------------------------------------------------------------------------------------ discovering
@dataclass
class Case:
    key: str                 # назва справи (тека, zip, основа назви файлу) — приватна
    path: Path
    kind: str                # file | zip | dir


@dataclass
class Found:
    path: Path
    source: str              # приватне: шлях або «zip::член»
    kind: str                # dicom | dicom_raw | tiff | png | jpeg | bmp
    header: object = None
    sha256: str = ""
    date: str = ""
    skip: str = ""
    order: int = 0


def _sniff_path(p: Path) -> str | None:
    try:
        with open(p, "rb") as fh:
            head = fh.read(132)
    except OSError:
        return None
    if len(head) >= 132 and head[128:132] == b"DICM":
        return "dicom"
    for magic, fmt in RASTER_MAGIC:
        if head.startswith(magic):
            return fmt
    if p.suffix.lower() in (".dcm", ".dicom") or p.name.upper() == "DICOMDIR":
        return "dicom_raw"
    return None


def discover_cases(src) -> list[Case]:
    """Справи: файл знімка чи zip — одна справа; тека з DICOM просто в ній — одна справа (як у dental-ct); інакше
    кожна підтека, zip і файл знімка — окрема справа."""
    src = Path(src)
    if not src.exists():
        raise DeidError("src_missing", "вхідної теки чи файлу немає")
    if src.is_file():
        if src.suffix.lower() == ".zip":
            return [Case(src.stem, src, "zip")]
        if _sniff_path(src):
            return [Case(src.stem, src, "file")]
        raise DeidError("src_not_image", "вхідний файл — не знімок і не zip")
    entries = sorted(p for p in src.iterdir() if not p.name.startswith(".") and p.name != "__MACOSX")
    files = [p for p in entries if p.is_file() and not p.is_symlink()]
    if any(_sniff_path(p) in ("dicom", "dicom_raw") for p in files):
        return [Case(src.name, src, "dir")]
    cases = []
    for p in files:
        if p.suffix.lower() == ".zip":
            cases.append(Case(p.stem, p, "zip"))
        elif _sniff_path(p):
            cases.append(Case(p.stem, p, "file"))
    for d in entries:
        if d.is_dir() and not d.is_symlink():
            cases.append(Case(d.name, d, "dir"))
    return cases


def _safe_extract(zpath: Path, out: Path) -> None:
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            parts = Path(info.filename).parts
            if info.filename.startswith(("/", "\\")) or ".." in parts or (parts and ":" in parts[0]):
                raise DeidError("zip_unsafe_path", "у zip є небезпечний шлях (абсолютний чи з «..»)")
        z.extractall(out)


def _files(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    out = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(part.startswith(".") or part == "__MACOSX" for part in rel.parts):
            continue
        if p.is_file() and not p.is_symlink():
            out.append(p)
    return out


def _dicom_header(p: Path, raw: bool):
    import pydicom

    return pydicom.dcmread(str(p), stop_before_pixels=True, force=raw)


def _date_of(hdr) -> str:
    for kw in _DATE_KEYWORDS:
        v = str(hdr.get(kw, "") or "").strip() if hdr is not None else ""
        if _parse_date(v):
            return v
    return ""


def _parse_date(v) -> dt.date | None:
    v = str(v or "").strip()
    if not re.fullmatch(r"\d{8}", v):
        return None
    try:
        return dt.datetime.strptime(v, "%Y%m%d").date()
    except ValueError:
        return None


def studies_in(root: Path, source_of) -> tuple[list[Found], list[Found]]:
    """Знімки справи й пропущені файли.  DICOM: без DICOMDIR, без серій зрізів (≥ ``SLICE_SERIES_MIN`` файлів однієї
    серії — об'єм); коли DICOM-знімки є, растри поруч (піктограми переглядача на диску тощо) не беруться."""
    found, skipped = [], []
    for p in _files(root):
        kind = _sniff_path(p)
        if kind is None:
            continue
        f = Found(p, source_of(p), kind)
        if kind in ("dicom", "dicom_raw"):
            try:
                f.header = _dicom_header(p, kind == "dicom_raw")
            except Exception:                               # noqa: BLE001 — not a DICOM after all
                f.skip = "dicom_unreadable"
                skipped.append(f)
                continue
            if "DirectoryRecordSequence" in f.header or p.name.upper() == "DICOMDIR":
                f.skip = "dicomdir"
                skipped.append(f)
                continue
            f.date = _date_of(f.header)
        found.append(f)
    dicoms = [f for f in found if f.kind in ("dicom", "dicom_raw")]
    series: dict[str, int] = {}
    for f in dicoms:
        uid = str(f.header.get("SeriesInstanceUID", "") or "")
        if uid:
            series[uid] = series.get(uid, 0) + 1
    images = []
    for f in dicoms:
        if series.get(str(f.header.get("SeriesInstanceUID", "") or ""), 0) >= SLICE_SERIES_MIN:
            f.skip = "series_of_slices"
            skipped.append(f)
        else:
            images.append(f)
    rasters = [f for f in found if f.kind not in ("dicom", "dicom_raw")]
    if images:
        for f in rasters:
            f.skip = "raster_beside_dicom"
            skipped.append(f)
    else:
        images = rasters
    images.sort(key=lambda f: (f.date or "99999999", str(f.path)))
    return images, skipped


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------------------------------- the copies
def _with_phys(png: bytes, density: dict | None) -> bytes:
    """pHYs відразу після IHDR: щільність у пікселях на метр (одиниця 1) або лише відношення (одиниця 0)."""
    if not density:
        return png
    x, y = float(density["x"]), float(density["y"])
    if not (x > 0 and y > 0):
        return png
    if density.get("absolute"):
        px, py, unit = round(x / 0.0254), round(y / 0.0254), 1
    else:
        k = 1e6 / max(x, y)
        px, py, unit = round(x * k), round(y * k), 0
    body = b"pHYs" + struct.pack(">IIB", max(px, 1), max(py, 1), unit)
    chunk = struct.pack(">I", 9) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    return png[:33] + chunk + png[33:]                   # 8 байтів підпису + 25 байтів IHDR


def png_bytes(arr: np.ndarray, density: dict | None = None) -> bytes:
    """PNG лише з пікселями (нове зображення — без EXIF, XMP, ICC, текстових блоків) і, коли є, pHYs."""
    from PIL import Image

    a = np.ascontiguousarray(arr)
    im = Image.fromarray(a)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return _with_phys(buf.getvalue(), density)


def raster_copy(im) -> np.ndarray:
    """Пікселі растру для копії: 16 біт — як є, решта — яскравість 8 біт (те, що бачить лікар, крок 1)."""
    mode = im.mode
    if mode.startswith("I;16"):
        return np.asarray(im, dtype=np.uint16)
    if mode == "I":
        a = np.asarray(im)
        if a.size and (int(a.min()) < 0 or int(a.max()) > 65535):
            raise DeidError("raster_mode_unsupported", "32-бітний растр поза 0–65535 — копії не зроблено")
        return a.astype(np.uint16)
    if mode == "F":
        raise DeidError("raster_mode_unsupported", "растр з дійсними числами (режим F) — копії не зроблено")
    if mode != "L":
        im = im.convert("L")
    return np.asarray(im, dtype=np.uint8)


def _copy_element(src, dst, kw, notes) -> None:
    try:
        el = src[kw]
        v = el.value
    except Exception:                                       # noqa: BLE001 — a value pydicom cannot convert
        notes.append(f"{kw}_not_copied")
        return
    if v is None or (isinstance(v, (str, bytes)) and not v) or (hasattr(v, "__len__") and len(v) == 0):
        return
    dst.add(copy.deepcopy(el))


def dicom_copy(ds, arr, meta, notes_in, anon_id: str, manufacturer: str, model: str) -> tuple[bytes, list]:
    """Нова копія DICOM (Р2): технічні атрибути ``COPY_TAGS`` і LUT, пікселі — розкодовані збережені значення без
    стиснення (Explicit VR Little Endian), нові UID, псевдонім замість імені й ID пацієнта, без дат."""
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.sequence import Sequence
    from pydicom.uid import ExplicitVRLittleEndian, SecondaryCaptureImageStorage, generate_uid

    notes = []
    new = Dataset()
    invalid = {_TECH_KEYWORD.get(k) for k in meta.get("invalid") or []}
    for kw in COPY_TAGS:
        if kw in ds and kw not in invalid:
            _copy_element(ds, new, kw, notes)
    for seq_kw, keep in LUT_SEQUENCES.items():
        if seq_kw not in ds:
            continue
        try:
            items = []
            for it in ds[seq_kw].value:
                ni = Dataset()
                for kw in keep:
                    if kw in it:
                        ni.add(copy.deepcopy(it[kw]))
                items.append(ni)
            setattr(new, seq_kw, Sequence(items))
        except Exception:                                   # noqa: BLE001
            notes.append(f"{seq_kw}_not_copied")
    a = np.asarray(arr)
    if a.ndim == 3:
        if a.shape[-1] != 3:
            raise DeidError("copy_pixels_unsupported", "кольоровий DICOM не з трьома каналами — копії не зроблено")
        new.SamplesPerPixel, new.PhotometricInterpretation, new.PlanarConfiguration = 3, "RGB", 0
    else:
        new.SamplesPerPixel = 1
        new.PhotometricInterpretation = meta.get("photometric", "MONOCHROME2")
    if a.dtype.itemsize not in (1, 2) or not np.issubdtype(a.dtype, np.integer):
        raise DeidError("copy_pixels_unsupported", f"пікселі типу {a.dtype} — копії не зроблено")
    bits_alloc = 8 * a.dtype.itemsize
    bits_stored = min(int(meta.get("bits_stored") or bits_alloc), bits_alloc)
    new.Rows, new.Columns = int(a.shape[0]), int(a.shape[1])
    new.BitsAllocated, new.BitsStored, new.HighBit = bits_alloc, bits_stored, bits_stored - 1
    new.PixelRepresentation = 1 if np.issubdtype(a.dtype, np.signedinteger) else 0
    data = np.ascontiguousarray(a).astype(a.dtype.newbyteorder("<")).tobytes()
    new.PixelData = data + (b"\x00" if len(data) % 2 else b"")
    ts = str(getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", "") or "")
    if "lossy_compression" in notes_in and str(new.get("LossyImageCompression", "") or "") != "01":
        new.LossyImageCompression = "01"                    # PS3.3: once lossy, always «01»
        if ts in _LOSSY_METHOD and "LossyImageCompressionMethod" not in new:
            new.LossyImageCompressionMethod = _LOSSY_METHOD[ts]
    sop = str(new.get("SOPClassUID", "") or "")
    if not sop:
        sop = SecondaryCaptureImageStorage
        new.SOPClassUID = sop
        notes.append("sop_class_set_to_secondary_capture")
    new.SOPInstanceUID, new.StudyInstanceUID, new.SeriesInstanceUID = generate_uid(), generate_uid(), generate_uid()
    new.PatientName, new.PatientID = anon_id, anon_id
    for kw in ("PatientBirthDate", "PatientSex", "StudyDate", "StudyTime", "ReferringPhysicianName", "StudyID",
               "AccessionNumber"):
        setattr(new, kw, "")
    new.SeriesNumber, new.InstanceNumber = 1, 1
    if manufacturer:
        new.Manufacturer = manufacturer
    if model:
        new.ManufacturerModelName = model
    new.PatientIdentityRemoved = "YES"
    new.DeidentificationMethod = f"dental-ceph {__version__}: whitelist copy"      # LO: ≤ 64 знаки
    fm = FileMetaDataset()
    fm.MediaStorageSOPClassUID, fm.MediaStorageSOPInstanceUID = sop, new.SOPInstanceUID
    fm.TransferSyntaxUID = ExplicitVRLittleEndian
    new.file_meta = fm
    buf = io.BytesIO()
    try:
        new.save_as(buf, enforce_file_format=True)
    except Exception as e:                                  # noqa: BLE001
        raise DeidError("copy_write_failed", f"копію DICOM не записано ({type(e).__name__})") from None
    return buf.getvalue(), notes


# ------------------------------------------------------------------------------------------- patient: sex, age
def patient_block(hdr, study_date: str) -> dict:
    """Стать (M / F) і вік у повних роках на дату знімка з заголовка DICOM — для норм; дати нікуди не пишуться."""
    out = {}
    if hdr is None:
        return out
    sex = str(hdr.get("PatientSex", "") or "").strip().upper()
    if sex in ("M", "F"):
        out["sex"] = sex
    age = None
    m = re.fullmatch(r"(\d{1,3})([DWMY])", str(hdr.get("PatientAge", "") or "").strip().upper())
    if m:
        n, u = int(m.group(1)), m.group(2)
        age = n if u == "Y" else n // 12 if u == "M" else n // 52 if u == "W" else n // 365
    else:
        bd, sd = _parse_date(hdr.get("PatientBirthDate")), _parse_date(study_date)
        if bd and sd and sd >= bd:
            age = sd.year - bd.year - ((sd.month, sd.day) < (bd.month, bd.day))
    if age is not None and 0 <= age <= 120:
        out["age_years"] = age
    return out


def _hdr_str(hdr, kw) -> str:
    try:
        return " ".join(str(hdr.get(kw, "") or "").split()) if hdr is not None else ""
    except Exception:                                       # noqa: BLE001
        return ""


# ------------------------------------------------------------------------------------------------- importing
@dataclass
class _State:
    known: dict
    known_norm: dict
    used: set
    pairs: dict
    by_sha: dict                       # sha256 оригіналу → приватний рядок імпортованого знімка
    tags: dict                         # anon_id → set тегів
    first: dict = field(default_factory=dict)


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _fmt_list(v) -> str:
    return ";".join(f"{float(x):g}" for x in v) if v else ""


def _manifest_row(anon, tag, names, orig, blocks, man, model, dkey, how, notes) -> dict:
    m, image, scale = orig.meta, blocks["image"], blocks["scale"]
    asp = image.get("pixel_aspect_y_over_x")
    if orig.format == "dicom":
        lossy = "yes" if "lossy_compression" in notes else "possibly" if "possibly_lossy_compression" in notes else ""
    else:
        lossy = "yes" if orig.format == "jpeg" else ""
    return {"anon_id": anon, "tag": tag, "file": names["copy"], "view": names["view"], "landmarks": names["stub"],
            "format": orig.format, "dicom_iod": image.get("dicom_iod", ""), "modality": m.get("modality", ""),
            "view_position": m.get("view_position", ""), "width_px": orig.width_px, "height_px": orig.height_px,
            "bits_stored": orig.bits_stored or "", "photometric": m.get("photometric", m.get("mode", "")),
            "manufacturer": man, "model": model, "device_key": dkey, "scale_method": scale.get("method", ""),
            "pixel_spacing_mm": _fmt_list(scale.get("pixel_spacing_mm")),
            "imager_pixel_spacing_mm": _fmt_list(scale.get("imager_pixel_spacing_mm")),
            "calibration_type": scale.get("calibration_type", ""),
            "magnification": f"{scale['magnification']:g}" if scale.get("magnification") else "",
            "pixel_aspect": f"{asp:.6g}" if asp else "", "lossy": lossy,
            "burned_in_annotation": m.get("burned_in_annotation", ""), "burned_in_text": "unchecked",
            "redacted_regions": "0", "checked_by": "", "id_source": how, "notes": ";".join(sorted(set(notes)))}


def _write_manifest(dst: Path, rows: dict, private_rows: list[dict] | None) -> None:
    """Маніфест; з ``private_rows`` (імпорт) дні від першого знімка ТРГ пацієнта перераховано з дат приватної таблиці
    (дат у маніфесті немає), без них (``redact`` — приватної таблиці не бачить) — як були."""
    if private_rows is not None:
        date_of = {r["file"]: r.get("study_date", "") for r in private_rows if r.get("status") == "imported"}
        first: dict[str, dt.date] = {}
        for r in rows.values():
            d = _parse_date(date_of.get(r["file"]))
            if d and (r["anon_id"] not in first or d < first[r["anon_id"]]):
                first[r["anon_id"]] = d
        for r in rows.values():
            d = _parse_date(date_of.get(r["file"]))
            r["days_from_first_ceph"] = str((d - first[r["anon_id"]]).days) if d and r["anon_id"] in first else ""
    tmp = dst / (MANIFEST + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows[k] for k in sorted(rows))
    os.replace(tmp, dst / MANIFEST)


def read_manifest(dst: Path) -> dict:
    return {r["file"]: r for r in _read_csv(Path(dst) / MANIFEST) if r.get("file")}


def _names(anon: str, tag: str, fmt: str) -> dict:
    base = f"{anon}_{tag}"
    return {"copy": base + (".dcm" if fmt == "dicom" else ".png"), "view": base + "_view.png",
            "stub": base + "_landmarks.json"}


def _locate(dst: Path, name: str) -> Path | None:
    for d in (dst / PENDING, dst):
        if (d / name).exists():
            return d / name
    return None


def _decide_id(case: Case, images: list[Found], st: _State) -> tuple[str, str]:
    ids_by_sha = {st.by_sha[f.sha256]["anon_id"] for f in images if f.sha256 in st.by_sha}
    if len(ids_by_sha) > 1:
        raise DeidError("case_files_have_different_ids", "файли справи вже імпортовано під різними ID")
    pids = {norm_key(_hdr_str(f.header, "PatientID")) for f in images if f.header is not None}
    pids.discard("")
    if len(pids) > 1:
        raise DeidError("case_mixes_patients", "у справі знімки різних пацієнтів (різні PatientID) — розкладіть по "
                                               "теках, по одній на пацієнта")
    if ids_by_sha:
        return ids_by_sha.pop(), "same_file"
    if case.key in st.known:
        return st.known[case.key], "same_case_name"
    nk = norm_key(case.key)
    if nk in st.known_norm:
        return st.known_norm[nk], "same_case_name"
    if nk in st.pairs and norm_key(st.pairs[nk]) in st.known_norm:
        return st.known_norm[norm_key(st.pairs[nk])], "pairs_table"
    if pids and next(iter(pids)) in st.known_norm:
        return st.known_norm[next(iter(pids))], "dicom_patient_id"
    return "", "new"


def import_images(src, dst, ids_csv, private_csv=None, pairs_csv=None, salt_csv=None, known_devices=frozenset(),
                  magnification_band=MAGNIFICATION_BAND, dry_run: bool = False, log=print) -> dict:
    """Знеособити кожен знімок ТРГ під ``src`` у ``dst/pending`` (копія, вид, заготовка файлу точок), дописати
    ``ids.csv`` і ``ceph_private.csv``, переписати ``dst/manifest_ceph.csv``.  ``known_devices`` — пари (виробник,
    модель) профілів апаратів у верхньому регістрі (крок 3).  Повертає підсумок (рядки маніфесту цього запуску)."""
    src, dst, ids_csv = Path(src), Path(dst), Path(ids_csv)
    private_csv = Path(private_csv) if private_csv else ids_csv.with_name("ceph_private.csv")
    salt_csv = Path(salt_csv) if salt_csv else ids_csv.with_name("ceph_salt_private.csv")
    _check_private_location(dst, ids_csv, private_csv, salt_csv, Path(pairs_csv) if pairs_csv else None)
    if dst.resolve() == src.resolve() or src.resolve() in dst.resolve().parents:
        raise DeidError("dst_inside_src", "тека копій не може лежати всередині вхідної теки")
    if dst.resolve() in src.resolve().parents:
        raise DeidError("src_inside_dst", "вхідна тека (оригінали з даними пацієнтів) — всередині теки копій, яку "
                                          "ділитимуть; перенесіть її")
    mapping, private = _read_csv(ids_csv), _read_csv(private_csv)
    imported = [r for r in private if r.get("status") == "imported"]
    st = _State(known={r["case"]: r["anon_id"] for r in mapping if r.get("case") and r.get("anon_id")},
                known_norm={norm_key(r["case"]): r["anon_id"] for r in mapping if r.get("case") and r.get("anon_id")},
                used={r["anon_id"] for r in mapping + private if r.get("anon_id")},
                pairs={}, by_sha={r["sha256"]: r for r in imported if r.get("sha256")}, tags={})
    for r in imported:
        st.tags.setdefault(r["anon_id"], set()).add(r.get("tag", ""))
    if pairs_csv:
        for r in _read_csv(Path(pairs_csv)):
            a, b = r.get("ceph_case") or r.get("ceph") or "", r.get("case") or r.get("scan_case") or ""
            if a and b:
                st.pairs[norm_key(a)] = b
    salt = "" if dry_run else load_salt(salt_csv, create=True)
    pend = dst / PENDING
    if not dry_run:
        pend.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(dst)
    now = dt.datetime.now().isoformat(timespec="seconds")
    summary = {"imported": 0, "already": 0, "skipped": 0, "errors": 0, "rows": [], "skips": {}}
    n_img = 0
    for ci, case in enumerate(discover_cases(src), 1):
        tmp = None
        try:
            root = case.path
            if case.kind == "zip":
                tmp = Path(tempfile.mkdtemp(prefix="dentalceph_zip_"))
                _safe_extract(case.path, tmp)
                root = tmp

            def source_of(p, case=case, root=root):
                if case.kind == "zip":
                    return f"{case.path.resolve()}::{p.relative_to(root).as_posix()}"
                return str(p.resolve())

            images, skipped = studies_in(root, source_of)
            for f in skipped:
                summary["skipped"] += 1
                summary["skips"][f.skip] = summary["skips"].get(f.skip, 0) + 1
                if not dry_run and f.skip != "dicomdir":
                    _append_csv(private_csv, PRIVATE_FIELDS, [{"status": "skipped", "reason": f.skip,
                                                               "case": case.key, "source": f.source,
                                                               "anonymized_at": now}], key=("source", "status"))
            if not images:
                log(f"[skip] справа {ci}: знімків ТРГ не знайдено")
                continue
            for f in images:
                f.sha256 = _sha256_file(f.path)
            anon, how = _decide_id(case, images, st)
            for f in images:
                n_img += 1
                where = f"знімок {n_img} (справа {ci})"
                prev = st.by_sha.get(f.sha256)
                if prev is not None and _locate(dst, prev["file"]) is not None:
                    summary["already"] += 1
                    log(f"[skip] {where}: уже імпортовано як {prev['anon_id']}_{prev['tag']}")
                    continue
                if dry_run:
                    try:
                        o_ = read_image(f.path)
                        b_ = input_blocks(o_, magnification_band)
                        what = (f"{o_.format} {o_.width_px}×{o_.height_px}, масштаб — "
                                f"{b_['scale'].get('method', 'none')}")
                    except ImageReadError as e:
                        what = f"не прочитано ({e.code})"
                    log(f"[план] {where}: {what}; ID — {how if anon else 'новий'}")
                    continue
                if not anon:
                    anon = new_id(st.used)
                st.known[case.key] = anon
                st.known_norm[norm_key(case.key)] = anon
                if prev is not None:
                    tag, how_f = prev["tag"], "same_file"
                else:
                    tags = st.tags.setdefault(anon, set())
                    tag = _tag(max([_tag_number(t) for t in tags] + [0]) + 1)
                    how_f = how
                try:
                    row, priv = _import_one(f, anon, tag, how_f, dst, salt, known_devices, magnification_band)
                except (DeidError, ImageReadError) as e:
                    status = "skipped" if e.code in SKIP_CODES else "error"
                    summary["skipped" if status == "skipped" else "errors"] += 1
                    if status == "skipped":
                        summary["skips"][e.code] = summary["skips"].get(e.code, 0) + 1
                    log(f"[{'skip' if status == 'skipped' else 'error'}] {where}: {e.code}")
                    _append_csv(private_csv, PRIVATE_FIELDS, [{"status": status, "reason": e.code, "case": case.key,
                                                               "source": f.source, "sha256": f.sha256,
                                                               "anonymized_at": now}],
                                key=("source", "sha256", "status"))
                    continue
                st.tags.setdefault(anon, set()).add(tag)
                priv.update(case=case.key, anonymized_at=now)
                if prev is None:
                    _append_csv(ids_csv, MAPPING_FIELDS, [{"anon_id": anon, "jaw": tag, "case": case.key,
                                                           "source": f.source, "sha256": f.sha256,
                                                           "anonymized_at": now}], key=("anon_id", "sha256"))
                _append_csv(private_csv, PRIVATE_FIELDS, [priv], key=("file", "sha256", "status"))
                st.by_sha[f.sha256] = priv
                manifest[row["file"]] = row
                _write_manifest(dst, manifest, _read_csv(private_csv))
                summary["imported"] += 1
                summary["rows"].append(row)
                log(f"[ok] {where} → {anon}_{tag}: {row['format']} {row['width_px']}×{row['height_px']}, масштаб — "
                    f"{row['scale_method'] or 'немає'}; ID — {how_f}; вшитий текст не перевірено ({PENDING}/)")
        except DeidError as e:
            summary["errors"] += 1
            log(f"[error] справа {ci}: {e.code} — {e}")
        finally:
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)
    return summary


def _import_one(f: Found, anon, tag, how, dst, salt, known_devices, band) -> tuple[dict, dict]:
    data = f.path.read_bytes()
    orig = read_image(f.path)
    if orig.sha256 != f.sha256:
        raise DeidError("source_changed", "файл змінився під час імпорту")
    blocks = input_blocks(orig, band)
    notes = list(blocks["notes"])
    hdr, priv = f.header, {}
    man_raw, model_raw, serial = _hdr_str(hdr, "Manufacturer"), _hdr_str(hdr, "ManufacturerModelName"), \
        _hdr_str(hdr, "DeviceSerialNumber")
    known = (_norm_text(man_raw), _norm_text(model_raw)) in known_devices
    man, model = free_text_value(salt, "manufacturer", man_raw, known), free_text_value(salt, "model", model_raw, known)
    dkey = device_key(salt, man_raw, model_raw, serial, orig.height_px, orig.width_px) if orig.format == "dicom" else ""
    if orig.format == "dicom":
        ds, arr, meta, rnotes = load_dicom(data, force=f.kind == "dicom_raw")
        copy_bytes, cnotes = dicom_copy(ds, arr, meta, rnotes, anon, man, model)
        notes += cnotes
        priv = {"patient_id": _hdr_str(hdr, "PatientID"), "patient_name": _hdr_str(hdr, "PatientName"),
                "study_date": f.date, "study_uid": _hdr_str(hdr, "StudyInstanceUID"),
                "series_uid": _hdr_str(hdr, "SeriesInstanceUID"), "sop_uid": _hdr_str(hdr, "SOPInstanceUID"),
                "manufacturer": man_raw, "model": model_raw, "device_serial": serial}
        density = None
    else:
        im, _meta, _notes = open_raster(data, orig.format)
        density = orig.meta.get("density")
        copy_bytes = png_bytes(raster_copy(im), density)
    names = _names(anon, tag, orig.format)
    pend = dst / PENDING
    tmp = pend / (names["copy"] + ".tmp")
    tmp.write_bytes(copy_bytes)
    try:
        chk = read_image(tmp)
        if (chk.width_px, chk.height_px) != (orig.width_px, orig.height_px) or \
                not np.allclose(chk.display, orig.display, atol=1e-6, rtol=0.0):
            raise DeidError("copy_check_failed", "копія показується не так, як оригінал — не записано")
        d2 = chk.meta.get("density")
        if density is not None and (d2 is None or bool(d2["absolute"]) != bool(density["absolute"])
                                    or abs((d2["x"] / d2["y"]) / (density["x"] / density["y"]) - 1.0) > 1e-6):
            raise DeidError("copy_check_failed", "у копії інша щільність пікселів — не записано")
        os.replace(tmp, pend / names["copy"])
    finally:
        if tmp.exists():
            tmp.unlink()
    copy_sha = hashlib.sha256(copy_bytes).hexdigest()
    view = png_bytes(np.round(np.clip(orig.display, 0.0, 1.0) * 255.0).astype(np.uint8))
    _write_atomic(pend / names["view"], view)
    stub = {"format": "dentalceph-landmarks", "version": LANDMARKS_VERSION, "case_id": anon, "study": tag,
            "image": {**blocks["image"], "sha256": copy_sha}, "scale": blocks["scale"], "landmarks": {}}
    pat = patient_block(hdr, f.date)
    if pat:
        stub["patient"] = pat
    from .measure import InputError, validate_input

    try:
        validate_input(stub)
    except InputError as e:
        for n_ in names.values():
            if (pend / n_).exists():
                (pend / n_).unlink()
        raise DeidError("stub_invalid", f"заготовка файлу точок не відповідає схемі: {e}") from None
    _write_atomic(pend / names["stub"], (json.dumps(stub, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    row = _manifest_row(anon, tag, names, orig, blocks, man, model, dkey, how, notes)
    priv.update(anon_id=anon, tag=tag, file=names["copy"], status="imported", source=f.source, sha256=f.sha256)
    return row, priv


# ---------------------------------------------------------------------------------------------------- redaction
def _regions(doc: dict, width: int, height: int, anon: str, tag: str) -> list[tuple[int, int, int, int]]:
    """Файл областей (пише анотатор, крок 5; ``schema/redaction.schema.json``): [x0, y0, x1, y1] у пікселях копії,
    x1 і y1 — не включно; кожна область — усередині кадру й непорожня."""
    import jsonschema

    schema = json.loads((Path(__file__).parent / "schema" / "redaction.schema.json").read_text(encoding="utf-8"))
    try:
        jsonschema.validate(doc, schema)
    except jsonschema.ValidationError as e:
        raise DeidError("regions_invalid", f"файл областей не відповідає схемі: {e.message}") from None
    if doc["case_id"] != anon or doc.get("study", "ceph") != tag:
        raise DeidError("regions_other_image", "файл областей — від іншого знімка")
    out = []
    for x0, y0, x1, y1 in doc["regions"]:
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise DeidError("region_outside_image", "область виходить за кадр або порожня")
        out.append((int(x0), int(y0), int(x1), int(y1)))
    return out


def _fill_dicom(path: Path, regions) -> bytes:
    import pydicom

    img = read_image(path)
    ds = pydicom.dcmread(str(path))
    arr = np.array(ds.pixel_array)
    if arr.ndim == 3:
        fill = np.zeros(arr.shape[-1], dtype=arr.dtype)
    else:
        fill = arr.flat[int(np.argmin(img.display))]       # збережене значення найтемнішого показаного пікселя
    for x0, y0, x1, y1 in regions:
        arr[y0:y1, x0:x1] = fill
    data = np.ascontiguousarray(arr).astype(arr.dtype.newbyteorder("<")).tobytes()
    ds.PixelData = data + (b"\x00" if len(data) % 2 else b"")
    buf = io.BytesIO()
    ds.save_as(buf, enforce_file_format=True)
    return buf.getvalue()


def _fill_raster(path: Path, regions) -> bytes:
    from PIL import Image

    img = read_image(path)
    with Image.open(path) as im:
        arr = np.array(raster_copy(im))
    for x0, y0, x1, y1 in regions:
        arr[y0:y1, x0:x1] = 0
    return png_bytes(arr, img.meta.get("density"))


def redact(dst, name: str, regions_doc: dict | None = None, no_text: bool = False, by: str | None = None,
           log=print) -> dict:
    """Р3: ``no_text`` — лікар переглянув знімок і підтвердив «тексту з даними пацієнта немає» (а); ``regions_doc`` —
    області, які лікар позначив, зафарбувати в копії й виді (в).  Тоді копія, вид і заготовка файлу точок переходять
    з ``pending/`` до спільної теки; у маніфесті — ``burned_in_text`` (none_confirmed / redacted),
    ``redacted_regions``, ``checked_by``.  ``name`` — ``<ID>_<знімок>`` (як у маніфесті)."""
    dst = Path(dst)
    m = NAME_RE.match(name or "")
    if not m:
        raise DeidError("name_invalid", "очікується назва знімка <ID>_<знімок>, як у маніфесті (Q7K2M9XA_ceph)")
    if (regions_doc is None) == (not no_text):
        raise DeidError("redact_what", "вкажіть або області (--regions), або «тексту немає» (--no-text)")
    if by is not None and not CODE_RE.match(by):
        raise DeidError("code_invalid", "код працівника — до 4 латинських великих літер і цифр")
    manifest = read_manifest(dst)
    rows = [r for r in manifest.values() if f"{r['anon_id']}_{r['tag']}" == name]
    if not rows:
        raise DeidError("not_in_manifest", "такого знімка в маніфесті немає")
    row = rows[0]
    paths = {k: _locate(dst, row[k]) for k in ("file", "view", "landmarks")}
    if paths["file"] is None:
        raise DeidError("copy_missing", "копії знімка немає ні в pending/, ні в спільній теці")
    pending = paths["file"].parent.name == PENDING and paths["file"].parent.parent.resolve() == dst.resolve()
    if regions_doc is not None:
        img = read_image(paths["file"])
        regs = _regions(regions_doc, img.width_px, img.height_px, m.group(1), m.group(2))
        data = _fill_dicom(paths["file"], regs) if row["format"] == "dicom" else _fill_raster(paths["file"], regs)
        _write_atomic(paths["file"], data)
        new = read_image(paths["file"])
        dark = float(np.min(new.display))
        for x0, y0, x1, y1 in regs:
            if not np.allclose(new.display[y0:y1, x0:x1], dark, atol=1e-6):
                raise DeidError("redaction_check_failed", "область не зафарбовано — перевірте копію вручну")
        _write_atomic(paths["view"] or (paths["file"].parent / row["view"]),
                      png_bytes(np.round(np.clip(new.display, 0.0, 1.0) * 255.0).astype(np.uint8)))
        paths["view"] = paths["view"] or (paths["file"].parent / row["view"])
        if paths["landmarks"] is not None:
            stub = json.loads(paths["landmarks"].read_text(encoding="utf-8"))
            stub.setdefault("image", {})["sha256"] = new.sha256
            _write_atomic(paths["landmarks"], (json.dumps(stub, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        row["burned_in_text"] = "redacted"
        row["redacted_regions"] = str(int(row.get("redacted_regions") or 0) + len(regs))
    elif row.get("burned_in_text") != "redacted":
        row["burned_in_text"] = "none_confirmed"
    row["checked_by"] = by or ""
    if pending:
        for k, p in paths.items():
            if p is not None:
                target = dst / p.name
                if target.exists():
                    raise DeidError("target_exists", "у спільній теці вже є файл з такою назвою")
                os.replace(p, target)
    _write_manifest(dst, manifest, None)
    log(f"[ok] {name}: вшитий текст — {row['burned_in_text']}"
        + (f", зафарбовано областей: {row['redacted_regions']}" if regions_doc is not None else "")
        + ("; файли — у спільній теці" if pending else ""))
    return row
