"""Етап 2, крок 2: знеособлення знімків ТРГ і ID — ``dentalceph import`` і ``dentalceph redact`` (рішення 30.10;
Р2 і Р3 від 06.11.2026; виправлення незалежного огляду кроку 2 позначено «огляд кроку 2, N»).

Правила — ті самі, що в ``dentalct.anonymize`` («only voxels and geometry leave»), власною копією: пакети обмінюються
лише файлами (docs/architecture.md); кандидат на ``dental-core``, коли там з'явиться спільний модуль ID.

* ID — випадкові 8 знаків A–Z і 0–9 (не з імені, тож не обертається).  Спільна таблиця ``ids.csv`` (``anon_id, jaw,
  case, source, sha256, anonymized_at``; рядки ТРГ — ``jaw`` = ``ceph``, ``ceph2`` …) лишається в клініці.
* Справа (тека, zip або файл знімка) бере ID: того самого файлу, імпортованого раніше; справи з тією самою назвою (без
  регістру, роздільників і різниці NFC / NFD — ``norm_key``); з таблиці пар (``--pairs``: стовпці ``ceph_case`` і
  ``case``); справи, назва якої дорівнює DICOM PatientID (у dental-ct — лише справи сканів, тут — будь-які справи
  таблиці: скани, КПКТ і ТРГ, — моє розширення).  Інакше — новий.  Той самий ID — лише тому самому пацієнтові: справа
  з різними PatientID, з PatientID лише в частини знімків чи з PatientID, якого цей ID ще не мав, — помилка (огляд
  кроку 2, 1); растр без PatientID, що взяв ID за назвою справи з уже наявними знімками ТРГ, — позначка.
* Далі йде нова копія, а не оригінал, очищений за PS3.15 (Р2): DICOM — розкодовані пікселі без стиснення й технічні
  атрибути білого списку (``COPY_TAGS``), рядкові коди — лише відомі значення (``CS_ALLOWED``); растр — PNG лише з
  пікселями (EXIF-поворот застосовано) і щільністю pHYs.  UID — нові; ім'я й ID пацієнта в копії — псевдонім.  Виробник
  і модель (вільний текст) — як є лише тоді, коли збігаються з профілем апарата (крок 3; до нього профілів немає),
  інакше солоний хеш; серійний номер — лише в ``ceph_private.csv``; ключ апарата в маніфесті — sha256 виробника, моделі,
  серійного номера й розміру кадру з сіллю, що лежить лише в клініці (``ceph_salt_private.csv`` поруч з ``ids.csv``).
  Накладки (60xx), мініатюри, приватні теги, описи й інший вільний текст у копію не потрапляють.  Кожну копію
  прочитано назад: показ і блоки файлу точок — як в оригіналу.
* Вшитий текст (Р3 а + в): тег BurnedInAnnotation — у маніфест; кожна копія спершу в ``ceph_pending/`` поруч із
  таблицями клініки (не в спільній теці — огляд кроку 2, 2) і переходить до спільної теки лише після підтвердження
  лікаря «тексту з даними пацієнта немає» чи зафарбовування позначених ним областей (``redact``).
* Імена, дати, UID, назви файлів — лише в ``ceph_private.csv``; маніфест ``manifest_ceph.csv`` — апарат і параметри
  знімка без дат, лише дні від якоря пацієнта (R-ANON-07, рішення 08.11.2026; до нього — від першого знімка ТРГ,
  рішення 30.10): одна дата на пацієнта в спільній таблиці ID — рядок ``jaw`` = ``anchor`` з ``anchor_date``, —
  однакова для сканів, КПКТ і ТРГ; її ставить раз перший інструмент, якому вона потрібна (найраніша відома йому дата
  знімка пацієнта; для нового пацієнта — дата першого зареєстрованого знімка з датою), і більше не змінює; старіший
  знімок, знайдений пізніше, має від'ємні дні.  Повідомлення — без назв файлів і справ і
  без текстів винятків (у них бувають шляхи): номер знімка й справи в порядку обходу (``ceph_private.csv`` називає
  їх) і код.
* Заготовка файлу точок ``<ID>_<знімок>_landmarks.json`` — блоки ``image`` і ``scale`` з метаданих оригіналу (крок 1),
  ``study``, а зі заголовка DICOM — стать і вік у повних роках на дату знімка (дати нікуди не пишуться).
"""

from __future__ import annotations

import contextlib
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

try:                                       # POSIX (Mac клініки, Linux); без нього залишки zip не прибираються
    import fcntl
except ImportError:                        # pragma: no cover — Windows
    fcntl = None
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import __version__
from . import filetime as FT
from .filetime import fix_times
from .imageio import MAGNIFICATION_BAND, RASTER_MAGIC, ImageReadError, input_blocks, load_dicom, open_raster, read_image

_ALPHABET = string.ascii_uppercase + string.digits
# як у dental-ct і aligner-seg; рядок якоря — jaw = anchor (R-ANON-07, рішення 08.11.2026)
MAPPING_FIELDS = ["anon_id", "jaw", "case", "source", "sha256", "anonymized_at", "anchor_date"]
ANCHOR_TAG = "anchor"
PRIVATE_FIELDS = ["anon_id", "tag", "file", "status", "reason", "case", "source", "sha256", "patient_id",
                  "patient_name", "study_date", "study_uid", "series_uid", "sop_uid", "manufacturer", "model",
                  "device_serial", "anonymized_at"]
MANIFEST_FIELDS = ["anon_id", "tag", "file", "view", "landmarks", "format", "dicom_iod", "modality", "view_position",
                   "width_px", "height_px", "bits_stored", "photometric", "manufacturer", "model", "device_key",
                   "device_profile", "scale_method", "pixel_spacing_mm", "imager_pixel_spacing_mm", "calibration_type", "magnification",
                   "pixel_aspect", "lossy", "burned_in_annotation", "burned_in_text", "redacted_regions",
                   "checked_by", "days_from_anchor", "id_source", "notes"]
SALT_FIELDS = ["salt"]
MANIFEST = "manifest_ceph.csv"
PENDING_DIR = "ceph_pending"          # поруч із таблицями клініки: неперевірені копії — поза спільною текою
UNZIP_DIR = "ceph_unzip"              # поруч із таблицями клініки: zip справи розпаковується тут (аудит 17.11, P3-06)
ZIP_PREFIX = "dentalceph_zip_"        # тека одного zip; своя — лише з замком UNZIP_LOCK (огляд 25.11, № 1, № 8)
UNZIP_LOCK = ".dentalceph_unzip.lock"  # flock на час справи: ОС знімає його, хоч би як закінчився процес
LANDMARKS_VERSION = "1.1"
# dentalct.anonymize: ≥ 20 файлів однієї серії — об'єм (зрізи КПКТ), а не ТРГ (технічна межа dental-ct)
SLICE_SERIES_MIN = 20
TAG_RE = re.compile(r"^ceph([2-9]|[1-9][0-9]+)?$")
CODE_RE = re.compile(r"^[A-Z0-9]{1,4}$")          # код працівника, як у журналі файлу точок
NAME_RE = re.compile(r"^([A-Z0-9]{8})_(ceph(?:[2-9]|[1-9][0-9]+)?)$")
_UID_RE = re.compile(r"^[0-9]+(\.[0-9]+)*$")
DICOM_KINDS = ("dicom", "dicom_raw")
# статуси вшитого тексту в маніфесті: checked — копія вже в спільній теці, а рядок маніфесту відновлено (як саме
# перевірено — невідомо)
BURNED_IN_STATES = ("unchecked", "none_confirmed", "redacted", "checked")

# числові атрибути й UID, які нова копія DICOM бере з оригіналу (Р2), — лише зі скінченними числами
NUMERIC_TAGS = ("PixelSpacing", "ImagerPixelSpacing", "NominalScannedPixelSpacing",
                "EstimatedRadiographicMagnificationFactor", "DistanceSourceToDetector", "DistanceSourceToPatient",
                "PixelAspectRatio", "RescaleSlope", "RescaleIntercept", "WindowCenter", "WindowWidth",
                "PixelIntensityRelationshipSign", "PixelPaddingValue", "LossyImageCompressionRatio")
PALETTE_TAGS = ("RedPaletteColorLookupTableDescriptor", "GreenPaletteColorLookupTableDescriptor",
                "BluePaletteColorLookupTableDescriptor", "RedPaletteColorLookupTableData",
                "GreenPaletteColorLookupTableData", "BluePaletteColorLookupTableData")
# рядкові коди (CS, а Rescale Type — LO з визначеними термінами) — лише відомі значення: інакше в них можна вписати
# ім'я (огляд кроку 2, 5); визначені терміни — PS3.3
CS_ALLOWED = {
    "Modality": {"DX", "CR", "OT", "PX", "IO", "XC", "DG", "MG", "RF", "XA", "RG", "CT", "MR", "SM", "ES"},
    "PresentationIntentType": {"FOR PRESENTATION", "FOR PROCESSING"},
    "PixelSpacingCalibrationType": {"GEOMETRY", "FIDUCIAL"},
    "ViewPosition": {"AP", "PA", "LL", "RL", "RLD", "LLD", "RLO", "LLO"},
    "ConversionType": {"DV", "DI", "DF", "WSD", "SD", "SI", "DRW", "SYN"},
    "BurnedInAnnotation": {"YES", "NO"},
    "PresentationLUTShape": {"IDENTITY", "INVERSE"},
    "VOILUTFunction": {"LINEAR", "LINEAR_EXACT", "SIGMOID"},
    "PixelIntensityRelationship": {"LIN", "LOG", "DISP"},
    "LossyImageCompression": {"00", "01"},
    "LossyImageCompressionMethod": {"ISO_10918_1", "ISO_14495_1", "ISO_15444_1", "ISO_15444_15", "ISO_13818_2",
                                    "ISO_14496_10", "ISO_23008_2"},
    "RescaleType": {"OD", "HU", "US", "MGML", "Z_EFF", "ED", "EDW", "HU_MOD", "PCT"},
}
LUT_TYPES = CS_ALLOWED["RescaleType"]               # Modality LUT Type — ті самі визначені терміни
COPY_TAGS = ("SOPClassUID", *NUMERIC_TAGS, *CS_ALLOWED, "PatientOrientation", *PALETTE_TAGS)
# послідовності LUT — лише ці елементи кожного пункту (LUT Explanation — вільний текст, ні)
LUT_SEQUENCES = {"VOILUTSequence": ("LUTDescriptor", "LUTData"),
                 "ModalityLUTSequence": ("LUTDescriptor", "ModalityLUTType", "LUTData"),
                 "PresentationLUTSequence": ("LUTDescriptor", "LUTData")}
_PHOTOMETRIC_GREY = {"MONOCHROME1", "MONOCHROME2", "PALETTE COLOR"}
_LOSSY_METHOD = {"1.2.840.10008.1.2.4.50": "ISO_10918_1", "1.2.840.10008.1.2.4.51": "ISO_10918_1",
                 "1.2.840.10008.1.2.4.81": "ISO_14495_1"}
_DATE_KEYWORDS = ("StudyDate", "SeriesDate", "AcquisitionDate", "ContentDate")
# не знімок ТРГ — пропуск, а не помилка: DICOM без пікселів (SR, KO, PR …) і кількакадровий
SKIP_CODES = ("dicom_no_pixels", "dicom_multiframe")
FATAL_CODES = ("anchor_race", "anchor_table")          # таблиця ID: зупиняють увесь запуск, а не знімок


class DeidError(RuntimeError):
    """Знеособлення не виконано: ``code`` — машинний код, повідомлення — українською, без назв файлів."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------------- якір пацієнта (R-ANON-07)
# власна копія правил dentalct.anchor; тест репозиторію tests/test_anchor_contract.py тримає копії однаковими
def _iso_day(text) -> dt.date | None:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(text or "").strip())
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def read_anchors(rows) -> dict:
    """``{anon_id: дата якоря}`` таблиці ID; таблиця, якорям якої не можна вірити, — помилка (рядок якоря без
    дати чи ID, два різні якорі пацієнта, дата якоря в іншому рядку)."""
    out = {}
    for r in rows:
        jaw = str(r.get("jaw") or "").strip()
        value = str(r.get("anchor_date") or "").strip()
        if jaw != ANCHOR_TAG:
            if value:
                raise DeidError("anchor_table", "у таблиці ID дата якоря в рядку, що не є рядком якоря: виправте "
                                                "таблицю вручну (нічого не записано)")
            continue
        anon, day = str(r.get("anon_id") or "").strip(), _iso_day(value)
        if not anon or day is None:
            raise DeidError("anchor_table", "у таблиці ID рядок якоря без ID пацієнта чи без дати РРРР-ММ-ДД: "
                                            "виправте таблицю вручну (нічого не записано)")
        if anon in out and out[anon] != day:
            raise DeidError("anchor_table", f"у таблиці ID два різні якорі для {anon}: модулі рахували б дні цього "
                                            "пацієнта від різних дат — виправте таблицю вручну (нічого не записано)")
        out[anon] = day
    return out


def anchor_row(anon: str, day: dt.date, source: str, now: str) -> dict:
    return {"anon_id": anon, "jaw": ANCHOR_TAG, "case": "", "source": source, "sha256": "", "anonymized_at": now,
            "anchor_date": day.isoformat()}


def check_written(rows, anon: str, day: dt.date) -> None:
    """Після дописаного якоря пацієнта в таблиці саме він, інакше від нього нічого не рахують."""
    try:
        held = read_anchors(rows).get(anon)
    except DeidError:
        raise DeidError("anchor_race", f"у таблиці ID тепер два якорі для {anon} (запуск водночас?): виправте таблицю "
                                       "вручну — від жодного з них цей запуск більше нічого не рахує") from None
    if held != day:
        raise DeidError("anchor_race", f"інший запуск поставив якір {anon} одночасно: від нього цей запуск більше "
                                       "нічого не рахує — запустіть знову (по одному запуску)")


def held_anchor(path: Path, anon: str) -> dt.date | None:
    """Якір пацієнта, як його тримає таблиця просто зараз (інший інструмент міг поставити його, відколи запуск прочитав
    таблицю): читається перед тим, як дописати якір, — щоб узяти наявний, а не записати другий."""
    try:
        return read_anchors(_read_csv(Path(path))).get(anon)
    except DeidError:
        raise DeidError("anchor_race", "таблиця ID змінилася під час запуску, і її якорям більше не можна вірити "
                                       "(запуск водночас?): виправте таблицю вручну — від неї цей запуск більше нічого "
                                       "не рахує") from None


def real_path(path) -> Path:
    """Власний шлях таблиці: символьне посилання на неї розкрито — переписують таблицю, а не посилання (перевірка
    огляду якоря, N6)."""
    p = Path(path)
    return p.resolve() if p.is_symlink() else p


@contextlib.contextmanager
def table_lock(ids_csv, tool: str):
    """``<таблиця>.lock`` поруч з таблицею ID на весь запуск (два запуски одночасно могли б кожен поставити якір чи
    новий ID тому самому пацієнтові).  У файлі — інструмент, процес і власна мітка запуску, жодного пацієнта; запуск
    видаляє замок, лише поки той ще його (замок, видалений вручну й узятий іншим запуском, лишається)."""
    p = real_path(ids_csv)
    lock = p.with_name(p.name + ".lock")
    if not lock.parent.is_dir():
        lock.parent.mkdir(parents=True, exist_ok=True)          # перша таблиця: теку запуск однаково створить
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise DeidError("table_locked", f"таблицю ID зараз пише інший запуск ({lock.name} поруч з нею): дочекайтеся "
                                        f"його кінця — якщо жоден не йде (запуск перервали), видаліть {lock.name}") \
            from None
    token = secrets.token_hex(8)
    try:
        try:
            os.write(fd, f"{tool} pid {os.getpid()} token {token}\n".encode())
        finally:
            os.close(fd)
    except BaseException:
        with contextlib.suppress(OSError):
            lock.unlink()                           # щойно створений і не записаний — він цього запуску
        raise
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            if token in lock.read_text(encoding="utf-8"):
                lock.unlink()


def _code(e: BaseException) -> str:
    """Код для повідомлень і таблиці: свій код або лише назва типу винятку — його текст буває зі шляхом файлу."""
    return getattr(e, "code", None) or f"unexpected_{type(e).__name__}"


# ------------------------------------------------------------------------------------------- ID rules (dental-ct)
def new_id(used: set) -> str:
    """8 великих латинських літер і цифр, хоч одна літера: вісім цифр читалися б як номер картки (як у dental-ct з
    0.2.0.dev4, m7)."""
    while True:
        cid = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if cid not in used and not cid.isdigit():
            used.add(cid)
            return cid


def norm_key(s: str) -> str:
    """Назви справ і номери пацієнтів порівнюються без регістру, пробілів і роздільників (як у dental-ct) і без різниці
    NFC / NFD (macOS і zip пишуть кирилицю розкладеною — огляд кроку 2, 15; у dental-ct і aligner-seg цього ще немає)."""
    return re.sub(r"[\s_\-\.]+", "", unicodedata.normalize("NFC", str(s))).strip().casefold()


def _tag(n: int) -> str:
    return "ceph" if n <= 1 else f"ceph{n}"


def _tag_number(tag: str) -> int:
    m = TAG_RE.match(tag or "")
    return (int(m.group(1)) if m.group(1) else 1) if m else 0


# ------------------------------------------------------------------------------------------------ tables (CSV)
def _read_csv(path: Path | None) -> list[dict]:
    """``utf-8-sig``: Excel пише CSV UTF-8 з BOM (огляд кроку 2, 3)."""
    if path is None or not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _append_csv(path: Path, fields: list[str], rows: list[dict], key: tuple[str, ...]) -> None:
    """Дописати рядки, пропустивши ті, чиї стовпці ``key`` уже є у файлі (повторні запуски)."""
    seen = {tuple(r.get(k, "") for k in key) for r in _read_csv(path)}
    rows = [r for r in rows if tuple(str(r.get(k, "")) for k in key) not in seen]
    if not rows:
        return
    path = real_path(path)              # посилання на таблицю: переписують таблицю, посилання лишається
    path.parent.mkdir(parents=True, exist_ok=True)
    header = None
    if path.exists() and path.stat().st_size > 0:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            header = next(csv.reader(fh), None)
    if header and header != fields:
        missing = [f for f in fields if f not in header]
        if missing:                     # стовпець нової версії (anchor_date таблиці ID): переписати раз із ним
            old = _read_csv(path)
            header = header + missing
            tmp = path.with_name(path.name + ".tmp")
            with open(tmp, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
                w.writeheader()
                w.writerows(old)
            os.replace(tmp, path)
        fields = header
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if not header:
            w.writeheader()
        w.writerows(rows)


# ------------------------------------------------------------------------------------------------- locations
def _norm_path(p: Path) -> str:
    return unicodedata.normalize("NFC", str(Path(p).resolve())).casefold()


def _is_inside(child, parent) -> bool:
    """``child`` — це ``parent`` або лежить у ньому: за тотожністю файлів, де обидва є (APFS на Mac не розрізняє
    регістру й NFC / NFD — огляд кроку 2, 8), інакше — за нормалізованим шляхом."""
    c, pa = Path(child), Path(parent)
    if pa.exists():
        for anc in (c, *c.parents):
            if anc.exists():
                try:
                    if os.path.samefile(anc, pa):
                        return True
                except OSError:
                    pass
    cn, pn = _norm_path(c), _norm_path(pa)
    return cn == pn or cn.startswith(pn.rstrip(os.sep) + os.sep)


def _check_private_location(dst: Path, *private: Path) -> None:
    """Таблиці клініки — поза текою, яку ділитимуть (як у dental-ct)."""
    for p in private:
        if p is not None and _is_inside(p, dst):
            raise DeidError("private_inside_dst", f"{Path(p).name} має лежати поза текою знеособлених копій")


def pending_dir(ids_csv) -> Path:
    """Неперевірені копії — поруч із таблицями клініки, не в спільній теці (огляд кроку 2, 2)."""
    return Path(ids_csv).parent / PENDING_DIR


def unzip_dir(ids_csv) -> Path:
    """Куди розпаковується zip справи — поруч із таблицею ID (з розкритим посиланням: поруч із самою таблицею, а не з
    посиланням на неї, яке може лежати в синхронізованій теці — огляд 25.11, № 10), а не в системну тимчасову теку:
    запуск, перерваний так, що ``finally`` не виконався (kill -9, вимкнене живлення), лишає там оригінали з даними
    пацієнтів, і з системної теки їх ніхто не прибере (аудит 17.11, P3-06)."""
    return real_path(ids_csv).parent / UNZIP_DIR


def _make_dirs(path: Path, made: list) -> None:
    """mkdir -p, що пам'ятає, які теки створив сам (``made``), — щоб пробний запуск їх прибрав і нічого не лишив."""
    todo, p = [], Path(path)
    while not p.exists():
        todo.append(p)
        p = p.parent
    for d in reversed(todo):
        try:
            d.mkdir()
        except FileExistsError:                        # інший запуск створив її щойно — не наша
            continue
        made.append(d)


def _new_unzip_folder(ids_csv, made: list):
    """Тека розпакування одного zip: ``ceph_unzip/dentalceph_zip_…/`` із замком ``.dentalceph_unzip.lock``, який цей
    запуск тримає (``flock``) до кінця справи: ОС знімає його, хоч би як процес закінчився (і kill -9), тож наступний
    запуск відрізнить теку мертвого процесу від живого — і на іншому просторі номерів процесів (огляд 25.11, № 8).
    Своєю тека вважається лише з цим замком, а не за назвою (№ 1); файл замка дістає свою назву, коли його вже взято.
    Повертає (тека, дескриптор замка)."""
    zroot = unzip_dir(ids_csv)
    if zroot.is_symlink():
        raise DeidError("unzip_dir_is_link", f"{UNZIP_DIR} поруч з ids.csv — посилання: оригінали розпакувалися б в "
                                             "інше місце, і їх ніхто не прибрав би; приберіть посилання")
    for attempt in range(3):
        _make_dirs(zroot, made)
        try:
            tmp = Path(tempfile.mkdtemp(prefix=ZIP_PREFIX, dir=zroot))
            break
        except FileNotFoundError:                      # інший запуск щойно прибрав порожню ceph_unzip/ (№ 9)
            if attempt == 2:
                raise
    new = tmp / (UNZIP_LOCK + ".new")
    fd = os.open(new, os.O_CREAT | os.O_WRONLY, 0o600)
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # під своєю назвою замок з'являється лише вже взятим: запуск, що прибирає залишки, не застане його вільним
        # між створенням і flock; теку, яку лишив запуск, не встигнувши взяти замок (знімків у ній ще немає), не
        # прибирає ніхто
        os.replace(new, tmp / UNZIP_LOCK)
    except BaseException:
        os.close(fd)
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return tmp, fd


def clear_unzip_leftovers(ids_csv, log=print) -> int:
    """Теки розпакування, які лишив перерваний запуск, — видалити: лише теки ``dentalceph_zip_…`` з нашим замком, який
    ніхто не тримає (процес, що його взяв, закінчився).  Теки живих запусків (і пробного, що йде поряд), теки з такою
    самою назвою без замка, посилання й усе інше в ``ceph_unzip/`` не чіпати; не POSIX (немає ``flock``) — не чіпати
    нічого.  Повертає, скільки прибрано."""
    root = unzip_dir(ids_csv)
    if fcntl is None or not root.is_dir() or root.is_symlink():
        return 0
    gone = 0
    for d in sorted(root.iterdir()):
        lock = d / UNZIP_LOCK
        if not d.name.startswith(ZIP_PREFIX) or d.is_symlink() or not d.is_dir() or lock.is_symlink() \
                or not lock.is_file():
            continue
        try:
            fd = os.open(lock, os.O_RDWR)
        except OSError:
            continue
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:                            # тримає живий запуск (чи замків тут немає) — лишити
                continue
            shutil.rmtree(d, ignore_errors=True)
            gone += not d.exists()
        finally:
            os.close(fd)
    if gone:
        log(f"[info] прибрано тек розпакування zip, які лишив перерваний запуск: {gone}")
    return gone


# ------------------------------------------------------------------------------------------------- salt, hashes
def load_salt(path: Path, create: bool, needed: bool) -> str:
    """Сіль ключа апарата й хешів вільного тексту (Р2): лише в клініці, поруч з ``ids.csv``.  Сіль немає чи порожня, а
    ключі апаратів уже писано (``needed``) — помилка: нова сіль дала б тим самим апаратам інші ключі (огляд кроку 2, 11)."""
    path = Path(path)
    rows = _read_csv(path)
    if rows and re.fullmatch(r"[0-9a-f]{64}", rows[0].get("salt", "") or ""):
        return rows[0]["salt"]
    if rows and (rows[0].get("salt") or "").strip():
        raise DeidError("salt_invalid", f"{path.name}: сіль пошкоджено — відновіть файл з резервної копії")
    if needed:
        raise DeidError("salt_missing", f"{path.name} немає або порожній, а ключі апаратів уже писано — відновіть файл "
                                        "з резервної копії")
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
    if any(_sniff_path(p) in DICOM_KINDS for p in files):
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
    """Розпакувати zip у тимчасову теку; абсолютний шлях, «..» чи диск — помилка (zipfile і сам їх обрізає)."""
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
    """Заголовок без завантаження великих значень (пікселі — відкладено): чи є пікселі й скільки кадрів — до імпорту
    (огляд кроку 2, 13)."""
    import pydicom

    return pydicom.dcmread(str(p), defer_size=1024, force=raw)


def _date_of(hdr) -> str:
    for kw in _DATE_KEYWORDS:
        v = _hdr_str(hdr, kw)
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


def _frames(hdr) -> int:
    try:
        return int(hdr.get("NumberOfFrames", 1) or 1)
    except (TypeError, ValueError):
        return 1


def studies_in(root: Path, source_of) -> tuple[list[Found], list[Found]]:
    """Знімки справи й пропущені файли.  DICOM: без DICOMDIR, без пікселів, кількакадрові й серії зрізів (≥
    ``SLICE_SERIES_MIN`` файлів однієї серії — об'єм) — пропущено; коли знімок DICOM, придатний до імпорту, є, растри
    поруч (піктограми переглядача на диску) не беруться."""
    found, skipped = [], []
    for p in _files(root):
        kind = _sniff_path(p)
        if kind is None:
            continue
        f = Found(p, source_of(p), kind)
        if kind in DICOM_KINDS:
            try:
                f.header = _dicom_header(p, kind == "dicom_raw")
            except Exception:                               # noqa: BLE001 — not a DICOM after all
                f.skip = "dicom_unreadable"
                skipped.append(f)
                continue
            if "DirectoryRecordSequence" in f.header or p.name.upper() == "DICOMDIR":
                f.skip = "dicomdir"
            elif "PixelData" not in f.header:
                f.skip = "dicom_no_pixels"
            elif _frames(f.header) > 1:
                f.skip = "dicom_multiframe"
            if f.skip:
                skipped.append(f)
                continue
            f.date = _date_of(f.header)
        found.append(f)
    dicoms = [f for f in found if f.kind in DICOM_KINDS]
    series: dict[str, int] = {}
    for f in dicoms:
        uid = _hdr_str(f.header, "SeriesInstanceUID")
        if uid:
            series[uid] = series.get(uid, 0) + 1
    images = []
    for f in dicoms:
        if series.get(_hdr_str(f.header, "SeriesInstanceUID"), 0) >= SLICE_SERIES_MIN:
            f.skip = "series_of_slices"
            skipped.append(f)
        else:
            images.append(f)
    rasters = [f for f in found if f.kind not in DICOM_KINDS]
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
    """pHYs відразу після IHDR: щільність у пікселях на метр (одиниця 1) або лише відношення (одиниця 0, з найбільшими
    цілими, що вміщує pHYs, — відношення до 10⁻⁹, огляд кроку 2, 10)."""
    if not density:
        return png
    x, y = float(density["x"]), float(density["y"])
    if not (x > 0 and y > 0):
        return png
    if density.get("absolute"):
        px, py, unit = round(x / 0.0254), round(y / 0.0254), 1
    else:
        k = (2 ** 31 - 1) / max(x, y)
        px, py, unit = round(x * k), round(y * k), 0
    body = b"pHYs" + struct.pack(">IIB", max(px, 1), max(py, 1), unit)
    chunk = struct.pack(">I", 9) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    return png[:33] + chunk + png[33:]                   # 8 байтів підпису + 25 байтів IHDR


def _phys_tolerance(density: dict) -> float:
    """Яку відносну похибку відношення кроків вносить pHYs: цілі пікселі на метр — половина одиниці на кожній осі."""
    if not density.get("absolute"):
        return 1e-9 * 4
    px, py = max(round(float(density["x"]) / 0.0254), 1), max(round(float(density["y"]) / 0.0254), 1)
    return 0.5 / px + 0.5 / py + 1e-9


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


def _values(v) -> list:
    if isinstance(v, (str, bytes)) or not hasattr(v, "__iter__"):
        return [v]
    return list(v)


def _allowed(kw: str, el) -> bool:
    """Чи можна взяти елемент у копію як є: коди — лише відомі значення, числа — скінченні, UID — цифри й крапки, дані
    LUT і палітри — байти (огляд кроку 2, 5)."""
    vals = _values(el.value)
    if kw in CS_ALLOWED:
        return all(str(x).strip().upper() in CS_ALLOWED[kw] for x in vals)
    if kw == "PatientOrientation":
        return len(vals) == 2 and all(re.fullmatch(r"[APRLHF]{1,3}", str(x).strip().upper()) for x in vals)
    if kw == "ModalityLUTType":
        return all(str(x).strip().upper() in LUT_TYPES for x in vals)
    if el.VR == "UI":
        return all(_UID_RE.match(str(x)) and len(str(x)) <= 64 for x in vals)
    if el.VR in ("OB", "OW") or (el.VR in ("US", "SS", "US or SS", "US or OW") and isinstance(el.value, bytes)):
        return True
    try:
        return all(np.isfinite(float(x)) for x in vals)
    except (TypeError, ValueError):
        return False


def _copy_element(src, dst, kw, notes) -> None:
    try:
        el = src[kw]
        v = el.value
    except Exception:                                       # noqa: BLE001 — a value pydicom cannot convert
        notes.append(f"{kw}_not_copied")
        return
    if v is None or (isinstance(v, (str, bytes)) and not v) or (hasattr(v, "__len__") and len(v) == 0):
        return
    if not _allowed(kw, el):
        notes.append(f"{kw}_not_copied")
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
    invalid = {k: True for k in meta.get("invalid") or []}
    for kw in COPY_TAGS:
        if kw in ds and not invalid.get(_meta_key(kw)):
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
                        _copy_element(it, ni, kw, notes)
                items.append(ni)
            setattr(new, seq_kw, Sequence(items))
        except Exception:                                   # noqa: BLE001
            notes.append(f"{seq_kw}_not_copied")
    a = np.asarray(arr)
    photometric = str(meta.get("photometric", "MONOCHROME2") or "MONOCHROME2")
    if a.ndim == 3:
        if a.shape[-1] != 3:
            raise DeidError("copy_pixels_unsupported", "кольоровий DICOM не з трьома каналами — копії не зроблено")
        new.SamplesPerPixel, new.PhotometricInterpretation, new.PlanarConfiguration = 3, "RGB", 0
    else:
        if photometric not in _PHOTOMETRIC_GREY:
            raise DeidError("copy_pixels_unsupported", "невідома фотометрична інтерпретація — копії не зроблено")
        new.SamplesPerPixel, new.PhotometricInterpretation = 1, photometric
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
        fm_sop = str(getattr(getattr(ds, "file_meta", None), "MediaStorageSOPClassUID", "") or "")
        if _UID_RE.match(fm_sop):
            sop = fm_sop
            notes.append("sop_class_from_file_meta")       # огляд кроку 2, 12 а
        else:
            sop = SecondaryCaptureImageStorage
            notes.append("sop_class_set_to_secondary_capture")
        new.SOPClassUID = sop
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


def _meta_key(kw: str) -> str:
    from .imageio import DICOM_TECH

    return DICOM_TECH.get(kw, "")


# ------------------------------------------------------------------------------------------- patient: sex, age
def patient_block(hdr, study_date: str) -> dict:
    """Стать (M / F) і вік у повних роках на дату знімка з заголовка DICOM — для норм; дати нікуди не пишуться."""
    out = {}
    if hdr is None:
        return out
    sex = _hdr_str(hdr, "PatientSex").upper()
    if sex in ("M", "F"):
        out["sex"] = sex
    age = None
    m = re.fullmatch(r"(\d{1,3})([DWMY])", _hdr_str(hdr, "PatientAge").upper())
    if m:
        n, u = int(m.group(1)), m.group(2)
        age = n if u == "Y" else n // 12 if u == "M" else n // 52 if u == "W" else n // 365
    else:
        bd, sd = _parse_date(_hdr_str(hdr, "PatientBirthDate")), _parse_date(study_date)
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
    by_sha: dict                       # sha256 оригіналу → {anon_id, tag, file}
    tags: dict                         # anon_id → set тегів
    pids: dict = field(default_factory=dict)            # anon_id → PatientID (norm_key), записані для нього раніше
    anchors: dict = field(default_factory=dict)         # anon_id → дата якоря (R-ANON-07)
    dates: dict = field(default_factory=dict)           # anon_id → дати імпортованих знімків ТРГ
    planned: set = field(default_factory=set)           # пробний запуск: sha256, уже в плані (огляд 25.11, № 15)


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    FT.replace(tmp, path)                                # аудит 17.11, P3-07: час — лічильник, не дата


def _fmt_list(v) -> str:
    return ";".join(f"{float(x):g}" for x in v) if v else ""


def _clean_code(kw: str, v) -> str:
    v = str(v or "").strip().upper()
    return v if v in CS_ALLOWED.get(kw, ()) else ""


def _manifest_row(anon, tag, names, orig, blocks, man, model, dkey, how, notes) -> dict:
    m, image, scale = orig.meta, blocks["image"], blocks["scale"]
    asp = image.get("pixel_aspect_y_over_x")
    if orig.format == "dicom":
        lossy = "yes" if "lossy_compression" in notes else "possibly" if "possibly_lossy_compression" in notes else ""
        photometric = m.get("photometric", "") if m.get("photometric", "") in _PHOTOMETRIC_GREY | {
            "RGB", "YBR_FULL", "YBR_FULL_422", "YBR_ICT", "YBR_RCT", "YBR_PARTIAL_420"} else ""
    else:
        lossy = "yes" if orig.format == "jpeg" else ""
        photometric = m.get("mode", "")
    return {"anon_id": anon, "tag": tag, "file": names["copy"], "view": names["view"], "landmarks": names["stub"],
            "format": orig.format, "dicom_iod": image.get("dicom_iod", ""),
            "modality": _clean_code("Modality", m.get("modality")),
            "view_position": _clean_code("ViewPosition", m.get("view_position")),
            "width_px": orig.width_px, "height_px": orig.height_px, "bits_stored": orig.bits_stored or "",
            "photometric": photometric, "manufacturer": man, "model": model, "device_key": dkey,
            "device_profile": scale.get("device_profile") or "", "scale_method": scale.get("method", ""), "pixel_spacing_mm": _fmt_list(scale.get("pixel_spacing_mm")),
            "imager_pixel_spacing_mm": _fmt_list(scale.get("imager_pixel_spacing_mm")),
            "calibration_type": scale.get("calibration_type", ""),
            "magnification": f"{scale['magnification']:g}" if scale.get("magnification") else "",
            "pixel_aspect": f"{asp:.6g}" if asp else "", "lossy": lossy,
            "burned_in_annotation": _clean_code("BurnedInAnnotation", m.get("burned_in_annotation")),
            "burned_in_text": "unchecked", "redacted_regions": "0", "checked_by": "", "id_source": how,
            "notes": ";".join(sorted(set(notes)))}


def _write_manifest(dst: Path, rows: dict, private_rows: list[dict] | None, anchor_of=None) -> None:
    """Маніфест; з ``private_rows`` (імпорт) дні від якоря пацієнта (``anchor_of``, R-ANON-07) перераховано з дат
    приватної таблиці для кожного рядка (дат у маніфесті немає; днів старішого маніфесту не лишається), без них — як
    були."""
    if private_rows is not None:
        date_of = {r["file"]: r.get("study_date", "") for r in private_rows if r.get("status") == "imported"}
        for r in rows.values():
            d = _parse_date(date_of.get(r["file"]))
            a = anchor_of(r["anon_id"]) if d is not None and anchor_of is not None else None
            r["days_from_anchor"] = str((d - a).days) if d is not None and a is not None else ""
    dst.mkdir(parents=True, exist_ok=True)
    tmp = dst / (MANIFEST + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows[k] for k in sorted(rows))
    FT.replace(tmp, dst / MANIFEST)                      # аудит 17.11, P3-07: час — лічильник, не дата
    fix_times(dst)


def read_manifest(dst: Path) -> dict:
    return {r["file"]: r for r in _read_csv(Path(dst) / MANIFEST) if r.get("file")}


def _names(anon: str, tag: str, fmt: str) -> dict:
    base = f"{anon}_{tag}"
    return {"copy": base + (".dcm" if fmt == "dicom" else ".png"), "view": base + "_view.png",
            "stub": base + "_landmarks.json"}


def _find_copy(dirs, anon: str, tag: str, file: str = "") -> Path | None:
    names = [file] if file else [f"{anon}_{tag}.dcm", f"{anon}_{tag}.png"]
    for d in dirs:
        for n in names:
            if n and (Path(d) / n).exists():
                return Path(d) / n
    return None


def _decide_id(case: Case, images: list[Found], st: _State) -> tuple[str, str]:
    ids_by_sha = {st.by_sha[f.sha256]["anon_id"] for f in images if f.sha256 in st.by_sha}
    if len(ids_by_sha) > 1:
        raise DeidError("case_files_have_different_ids", "файли справи вже імпортовано під різними ID")
    raw = [norm_key(_hdr_str(f.header, "PatientID")) for f in images if f.kind in DICOM_KINDS]
    pids = set(raw) - {""}
    if len(pids) > 1:
        raise DeidError("case_mixes_patients", "у справі знімки різних пацієнтів (різні PatientID) — розкладіть по "
                                               "теках, по одній на пацієнта")
    if pids and "" in raw:
        raise DeidError("case_patient_id_partly_missing", "у справі частина знімків без PatientID — не видно, чи це "
                                                          "той самий пацієнт; розкладіть по теках")
    pid = next(iter(pids)) if pids else ""
    nk = norm_key(case.key)
    if ids_by_sha:
        anon, how = ids_by_sha.pop(), "same_file"
    elif case.key in st.known:
        anon, how = st.known[case.key], "same_case_name"
    elif nk in st.known_norm:
        anon, how = st.known_norm[nk], "same_case_name"
    elif nk in st.pairs and norm_key(st.pairs[nk]) in st.known_norm:
        anon, how = st.known_norm[norm_key(st.pairs[nk])], "pairs_table"
    elif pid and pid in st.known_norm:
        anon, how = st.known_norm[pid], "dicom_patient_id"
    else:
        return "", "new"
    # огляд кроку 2 (1): той самий ID — лише тому самому пацієнтові
    if pid and st.pids.get(anon) and pid not in st.pids[anon]:
        raise DeidError("case_other_patient", "справа збігається з наявним ID, але PatientID інший — це інший пацієнт? "
                                              "Перейменуйте справу або вкажіть пару (--pairs)")
    return anon, how


def import_images(src, dst, ids_csv, private_csv=None, pairs_csv=None, salt_csv=None, known_devices=frozenset(),
                  magnification_band=MAGNIFICATION_BAND, dry_run: bool = False, log=print, profiles=(),
                  device: str | None = None) -> dict:
    """Знеособити кожен знімок ТРГ під ``src``: копія, вид і заготовка файлу точок — у ``ceph_pending/`` поруч з
    ``ids.csv`` (до перевірки вшитого тексту), рядки ``ids.csv`` і ``ceph_private.csv``, ``dst/manifest_ceph.csv``.
    ``profiles`` — профілі апаратів (devices.load_profiles, крок 3): звірений профіль, упізнаний за заголовком (чи
    названий ``device`` — для растрів), доповнює масштаб, D і g; його виробник і модель копія бере як є.
    ``known_devices`` — ще пари (виробник, модель) у верхньому регістрі, що їх копія бере як є.  Повертає підсумок.
    Справжній запуск тримає замок таблиці ID увесь запуск (один запис спільної таблиці за раз, R-ANON-07)."""
    args = (src, dst, ids_csv, private_csv, pairs_csv, salt_csv, known_devices, magnification_band, dry_run, log,
            profiles, device)
    if device is not None and not any(p_.name == device for p_ in (profiles or ())):     # до замка (N3)
        raise DeidError("device_unknown", f"профілю апарата «{device}» немає в configs/devices/")
    zroot = unzip_dir(ids_csv)                           # огляд 25.11, № 1, № 2 — і для пробного запуску
    for what_, p_, name_ in (("src", Path(src), "вхідна тека"), ("dst", Path(dst), "тека копій")):
        if _is_inside(p_, zroot):
            raise DeidError(f"{what_}_inside_unzip", f"{name_} лежить у {UNZIP_DIR}/ поруч з ids.csv — теці, куди "
                                                   "модуль розпаковує zip і яку прибирає; перенесіть її")
    if dry_run:
        return _import_images(*args)
    _check_locations(Path(src), Path(dst), Path(ids_csv), private_csv, pairs_csv, salt_csv)   # before the lock
    with table_lock(ids_csv, "dentalceph import"):
        return _import_images(*args)


def _check_locations(src: Path, dst: Path, ids_csv: Path, private_csv, pairs_csv, salt_csv) -> None:
    """Таблиці клініки — поза текою копій, теки не вкладені одна в одну (до замка: відмова нічого не створює)."""
    private_csv = Path(private_csv) if private_csv else ids_csv.with_name("ceph_private.csv")
    salt_csv = Path(salt_csv) if salt_csv else ids_csv.with_name("ceph_salt_private.csv")
    pend = pending_dir(ids_csv)
    _check_private_location(dst, ids_csv, private_csv, salt_csv, pend, Path(pairs_csv) if pairs_csv else None)
    if _is_inside(dst, pend):
        raise DeidError("dst_inside_pending", "тека копій не може лежати в ceph_pending")
    if _is_inside(dst, src):
        raise DeidError("dst_inside_src", "тека копій не може лежати всередині вхідної теки")
    if _is_inside(src, dst):
        raise DeidError("src_inside_dst", "вхідна тека (оригінали з даними пацієнтів) — всередині теки копій, яку "
                                          "ділитимуть; перенесіть її")


def _import_images(src, dst, ids_csv, private_csv, pairs_csv, salt_csv, known_devices, magnification_band,
                   dry_run: bool, log, profiles, device) -> dict:
    """Робота ``import_images`` (замок таблиці ID — у ній)."""
    from .devices import known_devices as _known_devices

    profiles = list(profiles or ())
    src, dst, ids_csv = Path(src), Path(dst), Path(ids_csv)
    private_csv = Path(private_csv) if private_csv else ids_csv.with_name("ceph_private.csv")
    salt_csv = Path(salt_csv) if salt_csv else ids_csv.with_name("ceph_salt_private.csv")
    pend = pending_dir(ids_csv)
    _check_private_location(dst, ids_csv, private_csv, salt_csv, pend, Path(pairs_csv) if pairs_csv else None)
    if _is_inside(dst, pend):
        raise DeidError("dst_inside_pending", "тека копій не може лежати в ceph_pending")
    if _is_inside(dst, src):
        raise DeidError("dst_inside_src", "тека копій не може лежати всередині вхідної теки")
    if _is_inside(src, dst):
        raise DeidError("src_inside_dst", "вхідна тека (оригінали з даними пацієнтів) — всередині теки копій, яку "
                                          "ділитимуть; перенесіть її")
    mapping, private = _read_csv(ids_csv), _read_csv(private_csv)
    imported = [r for r in private if r.get("status") == "imported"]
    st = _State(known={r["case"]: r["anon_id"] for r in mapping if r.get("case") and r.get("anon_id")},
                known_norm={norm_key(r["case"]): r["anon_id"] for r in mapping if r.get("case") and r.get("anon_id")},
                used={r["anon_id"] for r in mapping + private if r.get("anon_id")},
                pairs={}, by_sha={}, tags={}, anchors=read_anchors(mapping))
    for r in imported:
        d = _parse_date(r.get("study_date"))
        if d is not None and r.get("anon_id"):
            st.dates.setdefault(r["anon_id"], []).append(d)
    for r in imported:
        if r.get("sha256"):
            st.by_sha[r["sha256"]] = {"anon_id": r["anon_id"], "tag": r.get("tag", ""), "file": r.get("file", "")}
        st.tags.setdefault(r["anon_id"], set()).add(r.get("tag", ""))
        if norm_key(r.get("patient_id", "")):
            st.pids.setdefault(r["anon_id"], set()).add(norm_key(r["patient_id"]))
    for r in mapping:                                   # огляд кроку 2 (14): і ids.csv — коли приватної таблиці немає
        if TAG_RE.match(r.get("jaw", "") or "") and r.get("anon_id"):
            if r.get("sha256") and r["sha256"] not in st.by_sha:
                st.by_sha[r["sha256"]] = {"anon_id": r["anon_id"], "tag": r["jaw"], "file": ""}
            st.tags.setdefault(r["anon_id"], set()).add(r["jaw"])
    if pairs_csv:
        for r in _read_csv(Path(pairs_csv)):
            a, b = r.get("ceph_case") or r.get("ceph") or "", r.get("case") or r.get("scan_case") or ""
            if a and b:
                st.pairs[norm_key(a)] = b
    needed = any(r.get("manufacturer") or r.get("model") or r.get("device_serial") for r in imported)
    salt = "" if dry_run else load_salt(salt_csv, create=True, needed=needed)
    if not dry_run:
        pend.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(dst)
    now = dt.datetime.now().isoformat(timespec="seconds")
    summary = {"imported": 0, "already": 0, "restored": 0, "skipped": 0, "errors": 0, "rows": [], "skips": {}}
    n_img = 0

    def anchor_of(anon: str, day: dt.date | None = None) -> dt.date | None:
        """Якір пацієнта; його ставлять (раз), коли якоря немає, а знімок з датою відомий: найраніша відома дата
        знімка ТРГ пацієнта (для нового — знімка, що реєструється).  Рядок — у таблиці ID раніше за все, що від нього
        рахує."""
        if anon in st.anchors:
            return st.anchors[anon]
        known = [d for d in [day, *st.dates.get(anon, [])] if d is not None]
        if not known or dry_run:
            return None
        day0 = min(known)
        held = held_anchor(ids_csv, anon)       # поставлений, відколи запуск прочитав таблицю: узято, не подвоєно
        if held is not None:
            st.anchors[anon] = held
            return held
        _append_csv(ids_csv, MAPPING_FIELDS, [anchor_row(anon, day0, "dentalceph import: найраніша дата знімка ТРГ "
                                                         "пацієнта, яку він знав", now)],
                    key=("anon_id", "jaw"))
        check_written(_read_csv(ids_csv), anon, day0)        # anchor_race — зупиняє весь запуск
        st.anchors[anon] = day0
        return day0

    clear_unzip_leftovers(ids_csv, log)                  # аудит 17.11, P3-06: оригінали перерваного запуску
    made_dirs: list = []                                 # теки, які створило розпакування (пробний запуск їх прибере)
    ctx = {"dst": dst, "pend": pend, "salt": salt, "band": magnification_band, "profiles": profiles, "device": device,
           "known_devices": frozenset(known_devices) | _known_devices(profiles), "anchor_of": anchor_of}
    for ci, case in enumerate(discover_cases(src), 1):
        tmp, tmp_lock = None, None
        try:
            root = case.path
            if case.kind == "zip":
                tmp, tmp_lock = _new_unzip_folder(ids_csv, made_dirs)
                root = tmp / "zip"                         # окремо від замка: замок — не знімок
                root.mkdir()
                _safe_extract(case.path, root)

            def source_of(p, case=case, root=root):
                if case.kind == "zip":
                    return f"{case.path.resolve()}::{p.relative_to(root).as_posix()}"
                return str(p.resolve())

            images, skipped = studies_in(root, source_of)
            if case.kind == "zip" and not root.is_dir():
                # огляд 25.11, № 8: тека зникла під час читання (її прибрав інший запуск) — помилка справи, а не
                # «знімків не знайдено»
                raise DeidError("unzip_folder_vanished", "тека розпакування zip зникла під час читання — справу не "
                                                         "імпортовано; запустіть ще раз")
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
            if not anon and not dry_run:
                anon = new_id(st.used)                  # один ID на справу, навіть коли перший знімок не вдався
            for f in images:
                n_img += 1
                where = f"знімок {n_img} (справа {ci})"
                try:
                    out = _one(f, case, anon, how, st, manifest, ctx, ids_csv, private_csv, now, dry_run, where, log)
                except Exception as e:                      # noqa: BLE001 — one bad file must not stop the batch
                    if getattr(e, "code", "") in FATAL_CODES:
                        raise                               # таблиці ID не можна вірити: зупинено весь запуск
                    code = _code(e)
                    status = "skipped" if code in SKIP_CODES else "error"
                    summary["skipped" if status == "skipped" else "errors"] += 1
                    if status == "skipped":
                        summary["skips"][code] = summary["skips"].get(code, 0) + 1
                    known = isinstance(e, (DeidError, ImageReadError))       # їхні тексти — без шляхів
                    log(f"[{'skip' if status == 'skipped' else 'error'}] {where}: {code}" + (f" — {e}" if known else ""))
                    if not dry_run:
                        try:
                            _append_csv(private_csv, PRIVATE_FIELDS, [{"status": status, "reason": code,
                                                                       "case": case.key, "source": f.source,
                                                                       "sha256": f.sha256, "anonymized_at": now}],
                                        key=("source", "sha256", "status"))
                        except Exception:                   # noqa: BLE001 — the table itself is the problem
                            log(f"[error] {where}: помилку не записано в ceph_private.csv")
                    continue
                if out is None:
                    continue
                kind, row, anon = out
                summary[kind] += 1
                if row is not None:
                    summary["rows"].append(row)
        except Exception as e:                              # noqa: BLE001 — a bad zip, a vanished file …
            if getattr(e, "code", "") in FATAL_CODES:
                raise
            code = _code(e)
            summary["errors"] += 1
            log(f"[error] справа {ci}: {code}" + (f" — {e}" if isinstance(e, DeidError) else ""))
            if not dry_run:
                try:
                    _append_csv(private_csv, PRIVATE_FIELDS, [{"status": "error", "reason": code, "case": case.key,
                                                               "source": str(case.path), "anonymized_at": now}],
                                key=("source", "reason", "status"))
                except Exception:                           # noqa: BLE001 — the table itself is the problem
                    pass
        finally:
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)
                os.close(tmp_lock)
    for d in [unzip_dir(ids_csv)] + made_dirs[::-1]:     # порожні — прибрати; з чимось іншим — лишаються
        try:
            d.rmdir()
        except OSError:
            pass
    if not dry_run and manifest and (_header(dst / MANIFEST) or []) != MANIFEST_FIELDS:
        # маніфест старішої версії (days_from_first_ceph): переписано цілим, дні — від якоря (R-ANON-07)
        _write_manifest(dst, manifest, _read_csv(private_csv), anchor_of)
    if not dry_run:                                      # аудит 17.11, P3-07: власні читання — без дати
        FT.align_access(Path(dst), pending_dir(ids_csv))
    return summary


def _header(path: Path) -> list[str] | None:
    if not path.is_file() or path.stat().st_size == 0:
        return None
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return next(csv.reader(fh), None)


def _one(f, case, anon, how, st, manifest, ctx, ids_csv, private_csv, now, dry_run, where, log):
    """Один знімок: уже імпортовано (і рядок маніфесту є чи відновлено), план (dry run) або імпорт."""
    dst, pend = ctx["dst"], ctx["pend"]
    prev = st.by_sha.get(f.sha256)
    if prev is not None:
        found = _find_copy((pend, dst), prev["anon_id"], prev["tag"], prev.get("file", ""))
        if found is not None:
            if found.name in manifest:
                log(f"[skip] {where}: уже імпортовано як {prev['anon_id']}_{prev['tag']}")
                return "already", None, prev["anon_id"]
            if dry_run:
                log(f"[план] {where}: відновити рядок маніфесту {prev['anon_id']}_{prev['tag']}")
                return "restored", None, prev["anon_id"]       # аудит 17.11, P3-05: план теж рахується
            # огляд кроку 2 (6): копія є, а рядка маніфесту немає — відновити його з оригіналу
            orig, blocks, raw, man, model, dkey, _prof = _describe(f, ctx)
            row = _manifest_row(prev["anon_id"], prev["tag"], _names(prev["anon_id"], prev["tag"], orig.format),
                                orig, blocks, man, model, dkey, "same_file", list(blocks["notes"]))
            if found.parent != pend:
                row.update(burned_in_text="checked", redacted_regions="")     # як саме перевірено — невідомо
            manifest[row["file"]] = row
            _write_manifest(dst, manifest, _read_csv(private_csv), ctx["anchor_of"])
            log(f"[ok] {where}: рядок маніфесту {prev['anon_id']}_{prev['tag']} відновлено")
            return "restored", row, prev["anon_id"]
    if dry_run:
        if f.sha256 in st.planned:                       # огляд 25.11, № 15: той самий файл удруге — як справжній запуск
            log(f"[план] {where}: той самий файл, що вже в плані, — буде «уже імпортовано»")
            return "already", None, anon
        o_ = read_image(f.path)                          # не прочитано — помилка, як у справжньому запуску (№ 15)
        p_, _pn = _match(o_, ctx)
        b_ = input_blocks(o_, ctx["band"], p_)
        what = (f"{o_.format} {o_.width_px}×{o_.height_px}, масштаб — {b_['scale'].get('method', 'none')}"
                + (f", профіль апарата — {p_.name}" if p_ is not None else ""))
        st.planned.add(f.sha256)
        log(f"[план] {where}: {what}; ID — {how if anon else 'новий'}")
        return "imported", None, anon                      # аудит 17.11, P3-05: «План: N» — те, що було б імпортовано
    if prev is not None:
        tag, how_f = prev["tag"], "same_file"
    else:
        tags = st.tags.setdefault(anon, set())
        tag = _tag(max([_tag_number(t) for t in tags] + [0]) + 1)
        how_f = how
    extra_notes = []
    pid = norm_key(_hdr_str(f.header, "PatientID"))
    if how_f in ("same_case_name", "pairs_table") and not pid and st.tags.get(anon):
        extra_notes.append("id_by_name_unverified")     # огляд кроку 2 (1): растр без PatientID — перевірте
    if how_f in ("same_case_name", "pairs_table") and pid and st.known_norm.get(pid, anon) != anon:
        extra_notes.append("patient_id_is_other_case")  # назва справи важить більше (як у dental-ct) — перевірте
    row, priv, files = _import_one(f, anon, tag, how_f, ctx, extra_notes)
    try:
        priv.update(case=case.key, anonymized_at=now)
        ctx["anchor_of"](anon, _parse_date(f.date))          # перший знімок нового пацієнта з датою ставить якір
        if prev is None:
            _append_csv(ids_csv, MAPPING_FIELDS, [{"anon_id": anon, "jaw": tag, "case": case.key, "source": f.source,
                                                   "sha256": f.sha256, "anonymized_at": now}],
                        key=("anon_id", "sha256"))
        _append_csv(private_csv, PRIVATE_FIELDS, [priv], key=("file", "sha256", "status"))
        for tmp_, final in files:
            FT.replace(tmp_, final)                     # аудит 17.11, P3-07
        fix_times(*{f_.parent for _t, f_ in files})
    except BaseException:
        for tmp_, _final in files:
            if tmp_.exists():
                tmp_.unlink()
        raise
    st.known[case.key] = anon
    st.known_norm[norm_key(case.key)] = anon
    st.tags.setdefault(anon, set()).add(tag)
    if pid:
        st.pids.setdefault(anon, set()).add(pid)
    st.by_sha[f.sha256] = {"anon_id": anon, "tag": tag, "file": row["file"]}
    if _parse_date(f.date) is not None:
        st.dates.setdefault(anon, []).append(_parse_date(f.date))
    manifest[row["file"]] = row
    _write_manifest(dst, manifest, _read_csv(private_csv), ctx["anchor_of"])
    log(f"[ok] {where} → {anon}_{tag}: {row['format']} {row['width_px']}×{row['height_px']}, масштаб — "
        f"{row['scale_method'] or 'немає'}; ID — {how_f}"
        + ("; ID за назвою справи без PatientID — перевірте, що це той самий пацієнт"
           if "id_by_name_unverified" in extra_notes else "")
        + ("; PatientID збігається з назвою іншої справи таблиці — перевірте, чий це знімок"
           if "patient_id_is_other_case" in extra_notes else "")
        + (f"; профіль апарата — {row['device_profile']}" if row.get("device_profile") else "")
        + f"; вшитий текст не перевірено ({PENDING_DIR}/)")
    return "imported", row, anon


def _match(orig, ctx: dict):
    """Профіль апарата знімка (крок 3): названий лікарем (``--device``) чи впізнаний за заголовком; позначки."""
    from .devices import match_profile

    return match_profile(ctx.get("profiles") or (), orig.meta, orig.width_px, orig.height_px, ctx.get("device"))


def _describe(f: Found, ctx: dict):
    orig = read_image(f.path)
    if orig.sha256 != f.sha256:
        raise DeidError("source_changed", "файл змінився під час імпорту")
    prof, pnotes = _match(orig, ctx)
    blocks = input_blocks(orig, ctx["band"], prof)
    blocks["notes"] = sorted(set(blocks["notes"]) | set(pnotes))
    hdr = f.header
    raw = {"manufacturer": _hdr_str(hdr, "Manufacturer"), "model": _hdr_str(hdr, "ManufacturerModelName"),
           "serial": _hdr_str(hdr, "DeviceSerialNumber")}
    known = (_norm_text(raw["manufacturer"]), _norm_text(raw["model"])) in ctx["known_devices"]
    salt = ctx["salt"]
    man = free_text_value(salt, "manufacturer", raw["manufacturer"], known)
    model = free_text_value(salt, "model", raw["model"], known)
    dkey = device_key(salt, raw["manufacturer"], raw["model"], raw["serial"], orig.height_px, orig.width_px) \
        if orig.format == "dicom" else ""
    return orig, blocks, raw, man, model, dkey, prof


def _blocks_equal(bo: dict, bc: dict, ignore_iod: bool) -> bool:
    skip = {"sha256"} | ({"dicom_iod", "acquisition"} if ignore_iod else set())
    io_ = {k: v for k, v in bo["image"].items() if k not in skip}
    ic_ = {k: v for k, v in bc["image"].items() if k not in skip}
    return io_ == ic_ and bo["scale"] == bc["scale"]


def _import_one(f: Found, anon, tag, how, ctx, extra_notes) -> tuple[dict, dict, list]:
    """Копія, вид і заготовка — під тимчасовими назвами в ``ceph_pending/`` (перейменовуються, коли таблиці записано,
    огляд кроку 2, 6); копію прочитано назад: показ, блоки image / scale і щільність — як в оригіналу."""
    pend = ctx["pend"]
    data = f.path.read_bytes()
    orig, blocks, raw, man, model, dkey, prof = _describe(f, ctx)
    if hashlib.sha256(data).hexdigest() != f.sha256:
        raise DeidError("source_changed", "файл змінився під час імпорту")
    notes = list(blocks["notes"]) + list(extra_notes)
    hdr, priv = f.header, {}
    if orig.format == "dicom":
        ds, arr, meta, rnotes = load_dicom(data, force=f.kind == "dicom_raw")
        copy_bytes, cnotes = dicom_copy(ds, arr, meta, rnotes, anon, man, model)
        notes += cnotes
        priv = {"patient_id": _hdr_str(hdr, "PatientID"), "patient_name": _hdr_str(hdr, "PatientName"),
                "study_date": f.date, "study_uid": _hdr_str(hdr, "StudyInstanceUID"),
                "series_uid": _hdr_str(hdr, "SeriesInstanceUID"), "sop_uid": _hdr_str(hdr, "SOPInstanceUID"),
                "manufacturer": raw["manufacturer"], "model": raw["model"], "device_serial": raw["serial"]}
        density = None
    else:
        im, _meta, _notes = open_raster(data, orig.format)
        density = orig.meta.get("density")
        copy_bytes = png_bytes(raster_copy(im), density)
    names = _names(anon, tag, orig.format)
    files = [(pend / (names[k] + ".tmp"), pend / names[k]) for k in ("copy", "view", "stub")]
    try:
        files[0][0].write_bytes(copy_bytes)
        chk = read_image(files[0][0])
        if (chk.width_px, chk.height_px) != (orig.width_px, orig.height_px) or \
                not np.allclose(chk.display, orig.display, atol=1e-6, rtol=0.0):
            raise DeidError("copy_check_failed", "копія показується не так, як оригінал — не записано")
        ignore_iod = bool({"sop_class_from_file_meta", "sop_class_set_to_secondary_capture"} & set(notes))
        if orig.format == "dicom" and not _blocks_equal(blocks, input_blocks(chk, ctx["band"], prof), ignore_iod):
            raise DeidError("copy_check_failed", "копія дає інші блоки файлу точок, ніж оригінал — не записано")
        d2 = chk.meta.get("density")
        if density is not None and (d2 is None or bool(d2["absolute"]) != bool(density["absolute"])
                                    or abs((d2["x"] / d2["y"]) / (density["x"] / density["y"]) - 1.0)
                                    > _phys_tolerance(density)):
            raise DeidError("copy_check_failed", "у копії інша щільність пікселів — не записано")
        copy_sha = hashlib.sha256(copy_bytes).hexdigest()
        files[1][0].write_bytes(png_bytes(np.round(np.clip(orig.display, 0.0, 1.0) * 255.0).astype(np.uint8)))
        stub = {"format": "dentalceph-landmarks", "version": LANDMARKS_VERSION, "case_id": anon, "study": tag,
                "image": {**blocks["image"], "sha256": copy_sha}, "scale": blocks["scale"], "landmarks": {}}
        if dkey:
            stub["image"]["device_key"] = dkey          # Л5: device-g збирає знімки одного апарата за цим ключем
        pat = patient_block(hdr, f.date)
        if pat:
            stub["patient"] = pat
        from .measure import InputError, validate_input

        try:
            validate_input(stub)
        except InputError as e:
            raise DeidError("stub_invalid", f"заготовка файлу точок не відповідає схемі: {e}") from None
        files[2][0].write_bytes((json.dumps(stub, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    except BaseException:
        for tmp_, _final in files:
            if tmp_.exists():
                tmp_.unlink()
        raise
    row = _manifest_row(anon, tag, names, orig, blocks, man, model, dkey, how, notes)
    priv.update(anon_id=anon, tag=tag, file=names["copy"], status="imported", source=f.source, sha256=f.sha256)
    return row, priv, files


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


def _checked_dicom(path: Path, regions) -> bytes:
    """Копія DICOM після перевірки: області зафарбовано збереженим значенням найтемнішого показаного пікселя (колір —
    нулями), BurnedInAnnotation — NO (огляд кроку 2, 12 в: тексту з даними пацієнта в копії вже немає)."""
    import pydicom

    ds = pydicom.dcmread(str(path))
    if regions:
        img = read_image(path)
        arr = np.array(ds.pixel_array)
        fill = np.zeros(arr.shape[-1], dtype=arr.dtype) if arr.ndim == 3 else arr.flat[int(np.argmin(img.display))]
        for x0, y0, x1, y1 in regions:
            arr[y0:y1, x0:x1] = fill
        data = np.ascontiguousarray(arr).astype(arr.dtype.newbyteorder("<")).tobytes()
        ds.PixelData = data + (b"\x00" if len(data) % 2 else b"")
    ds.BurnedInAnnotation = "NO"
    buf = io.BytesIO()
    ds.save_as(buf, enforce_file_format=True)
    return buf.getvalue()


def _checked_raster(path: Path, regions) -> bytes:
    """Растр: області — значенням найтемнішого пікселя (16-бітний показ розтягнуто за мінімумом і максимумом — тож і
    решта кадру показується як була)."""
    from PIL import Image

    img = read_image(path)
    with Image.open(path) as im:
        arr = np.array(raster_copy(im))
    fill = arr.flat[int(np.argmin(img.display))]
    for x0, y0, x1, y1 in regions:
        arr[y0:y1, x0:x1] = fill
    return png_bytes(arr, img.meta.get("density"))


def _write_json(path: Path, doc: dict) -> None:
    _write_atomic(path, (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


def redact(dst, name: str, ids_csv, regions_doc: dict | None = None, no_text: bool = False, by: str | None = None,
           log=print) -> dict:
    """Див. ``_redact``; хоч би чим закінчився (і відмовою), теки ``dst`` і ``ceph_pending/`` дістають час без дати
    (аудит 17.11, P3-07; огляд 25.11, № 13)."""
    try:
        return _redact(dst, name, ids_csv, regions_doc=regions_doc, no_text=no_text, by=by, log=log)
    finally:
        FT.align_access(Path(dst), pending_dir(ids_csv))
        fix_times(*(p_ for p_ in (Path(dst), pending_dir(ids_csv)) if p_.is_dir()))


def _redact(dst, name: str, ids_csv, regions_doc: dict | None = None, no_text: bool = False, by: str | None = None,
           log=print) -> dict:
    """Р3: ``no_text`` — лікар переглянув знімок і підтвердив «тексту з даними пацієнта немає» (а); ``regions_doc`` —
    області, які лікар позначив, зафарбувати в копії й виді (в).  Тоді копія, вид і заготовка файлу точок переходять
    з ``ceph_pending/`` (поруч з ``ids.csv``) до спільної теки ``dst``; у маніфесті — ``burned_in_text``
    (none_confirmed / redacted), ``redacted_regions``, ``checked_by``.  ``name`` — ``<ID>_<знімок>``.  Спершу
    перевірено все (заготовка — від цієї копії, цілі переміщення), нові версії записано під тимчасовими назвами й
    прочитано назад, потім перейменовано й переміщено (огляд кроку 2, 4); переміщення, перерване раніше, — доведено."""
    dst, ids_csv = Path(dst), Path(ids_csv)
    pend = pending_dir(ids_csv)
    _check_private_location(dst, ids_csv, pend)
    m = NAME_RE.match(name or "")
    if not m:
        raise DeidError("name_invalid", "очікується назва знімка <ID>_<знімок>, як у маніфесті (Q7K2M9XA_ceph)")
    if (regions_doc is None) == (not no_text):
        raise DeidError("redact_what", "вкажіть або області (--regions), або «тексту немає» (--no-text)")
    if by is not None and not CODE_RE.match(by):
        raise DeidError("code_invalid", "код працівника — до 4 латинських великих літер і цифр")
    if (_header(dst / MANIFEST) or MANIFEST_FIELDS) != MANIFEST_FIELDS:
        # старіший маніфест (дні від першого ТРГ): його спершу переписує import, інакше дні загубилися б (R-ANON-07)
        raise DeidError("manifest_old", "маніфест старішої версії (дні від першого знімка ТРГ): спершу запустіть "
                                        "dentalceph import для цієї теки — він перепише його з днями від якоря")
    manifest = read_manifest(dst)
    rows = [r for r in manifest.values() if f"{r['anon_id']}_{r['tag']}" == name]
    if not rows:
        raise DeidError("not_in_manifest", "такого знімка в маніфесті немає")
    row = rows[0]
    copy_p = _find_copy((pend, dst), m.group(1), m.group(2), row["file"])
    if copy_p is None:
        raise DeidError("copy_missing", "копії знімка немає ні в ceph_pending/, ні в спільній теці")
    here = copy_p.parent
    in_pending = _is_inside(here, pend)
    view_p, stub_p = here / row["view"], here / row["landmarks"]
    stale = []
    if in_pending:
        if not stub_p.exists() and (dst / row["landmarks"]).exists():
            stub_p = dst / row["landmarks"]
    else:
        # переміщення перервано: копія вже в спільній теці, а вид чи заготовка — ще в ceph_pending/
        if not stub_p.exists() and (pend / row["landmarks"]).exists():
            stub_p = pend / row["landmarks"]
        if (pend / row["view"]).exists():
            stale.append(pend / row["view"])
    stub = json.loads(stub_p.read_text(encoding="utf-8")) if stub_p.exists() else None
    own_stub = stub is not None and (stub_p.parent == here or not in_pending)
    copy_sha = hashlib.sha256(copy_p.read_bytes()).hexdigest()
    if own_stub and (stub.get("image") or {}).get("sha256") not in (None, copy_sha):
        raise DeidError("stub_copy_mismatch", "заготовка файлу точок — не від цієї копії (sha256 інший): видаліть файли "
                                              "цього знімка з ceph_pending/ і запустіть import знову")
    img = read_image(copy_p)
    regs = _regions(regions_doc, img.width_px, img.height_px, m.group(1), m.group(2)) if regions_doc is not None else []
    if in_pending and (dst / copy_p.name).exists():
        raise DeidError("target_exists", "у спільній теці вже є копія з такою назвою — перевірте вручну")
    # нові версії — під тимчасовими назвами поруч зі старими; прочитано назад; потім перейменовано разом
    data = _checked_dicom(copy_p, regs) if row["format"] == "dicom" else \
        (_checked_raster(copy_p, regs) if regs else None)
    writes = []
    try:
        if data is not None:
            writes.append((copy_p.with_name(copy_p.name + ".tmp"), copy_p))
            writes[-1][0].write_bytes(data)
            new = read_image(writes[-1][0])
        else:
            new = img
        if (new.width_px, new.height_px) != (img.width_px, img.height_px):
            raise DeidError("redaction_check_failed", "копія після перевірки іншого розміру — перевірте вручну")
        if regs:
            dark = float(np.min(new.display))
            for x0, y0, x1, y1 in regs:
                if not np.allclose(new.display[y0:y1, x0:x1], dark, atol=1e-6):
                    raise DeidError("redaction_check_failed", "область не зафарбовано — перевірте копію вручну")
        writes.append((view_p.with_name(view_p.name + ".tmp"), view_p))
        writes[-1][0].write_bytes(png_bytes(np.round(np.clip(new.display, 0.0, 1.0) * 255.0).astype(np.uint8)))
        if stub is not None:
            stub.setdefault("image", {})["sha256"] = new.sha256
            writes.append((stub_p.with_name(stub_p.name + ".tmp"), stub_p))
            writes[-1][0].write_bytes((json.dumps(stub, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        for tmp_, final in writes:
            FT.replace(tmp_, final)                     # аудит 17.11, P3-07
        fix_times(*{f_.parent for _t, f_ in writes})
    except BaseException:
        for tmp_, _final in writes:
            if tmp_.exists():
                tmp_.unlink()
        raise
    if regs:
        row["burned_in_text"] = "redacted"
        row["redacted_regions"] = str(int(row.get("redacted_regions") or 0) + len(regs))
    elif row.get("burned_in_text") != "redacted":
        row["burned_in_text"] = "none_confirmed"
    row["checked_by"] = by or ""
    dst.mkdir(parents=True, exist_ok=True)
    if in_pending:
        FT.replace(copy_p, dst / copy_p.name)                  # час — пізніший за замінений файл (огляд 25.11, № 3, № 12)
        FT.replace(view_p, dst / view_p.name)                  # вид — похідний: старий у спільній теці замінено
    for p in stale:
        p.unlink()
    if stub is not None and _is_inside(stub_p.parent, pend):
        target = dst / stub_p.name
        old = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
        if old is not None and old.get("landmarks"):
            # у спільній теці — файл точок з уже поставленими точками: лишити його, з sha256 нової копії
            old.setdefault("image", {})["sha256"] = new.sha256
            _write_json(target, old)
            stub_p.unlink()
        else:
            FT.replace(stub_p, target)
    _write_manifest(dst, manifest, None)
    log(f"[ok] {name}: вшитий текст — {row['burned_in_text']}"
        + (f", зафарбовано областей: {row['redacted_regions']}" if regs else "")
        + ("; файли — у спільній теці" if in_pending or stale or _is_inside(stub_p.parent, pend) else ""))
    return row
