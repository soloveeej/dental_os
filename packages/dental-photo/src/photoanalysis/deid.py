"""Clinic-side import of patient photos: de-identified copies, the shared ID table and the anchor date
(``photoanalysis import``; photo audit P2-01 and P2-04; the platform's request ЗК-10; R-ANON-07).

This is the photo module's copy of the rules every tool that writes the clinic's shared ID table keeps
(``dentalct.anchor``, ``alignerseg.anonymize``, ``dentalceph.deid``; the packages exchange files only,
docs/architecture.md). The repository test ``tests/test_anchor_contract.py`` holds the copies to the same results.
The module is standalone on purpose - it imports nothing of ``photoanalysis`` - so that the test can load it by its
path in the repository's environment.

* ID: random 8 characters A-Z and 0-9 (at least one letter). One row of ``ids.csv`` per copy (``jaw`` = ``photo``,
  ``photo2`` ...; the case - the folder's name - in ``case``). A case takes the ID that a case of the same name already
  has in the table (any modality: scans, CBCT, cephalograms; names compared without case, spaces, separators and
  NFC / NFD differences); otherwise a new one. An original imported before (its sha256 in ``photos_private.csv``) is not
  copied again.
* The copy. A JPEG keeps its compressed image data bit for bit; every metadata segment is dropped - EXIF with its
  dates, GPS, serial numbers, owner and maker notes; XMP; IPTC; comments; thumbnails and the further images of an MPO
  - and a new EXIF block holds only the orientation and the technical tags the analysis uses (camera make and model,
  focal lengths, exposure; the module's ``TECHNICAL_TAGS``), which the analysis reads where it always read them. The
  colour profile stays. Any other format (PNG, TIFF, HEIC, WebP) becomes a PNG of its pixels turned upright, with the
  colour profile and the same technical tags. Every copy is read back: its pixels are the original's.
* Dates: a photo's day (EXIF DateTimeOriginal, else DateTimeDigitized, else DateTime) counts from the patient's
  anchor - ``days_from_anchor`` in ``manifest_photo.csv`` of the share folder. No date leaves the clinic: the anchor
  date stays in ``ids.csv``, the capture time in ``photos_private.csv``. A patient without an anchor gets one - the
  earliest photo date this tool knows of that patient - appended to the table before anything counts from it.
* One run at a time writes the table: ``ids.csv.lock`` next to it for the whole run. An anchor another tool set since
  the run read the table is adopted; a race for the anchor, or a table whose anchors cannot be trusted any more, stops
  the whole run before any copy of that patient is written.
* Messages name a case and a photo by their position in the run, never a file or folder name (in the clinic they
  carry patients' names and card numbers).
"""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import io
import os
import re
import secrets
import string
import struct
import unicodedata
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import ExifTags, Image, ImageOps

try:  # HEIC / HEIF, as the analysis reads them (optional extra "heic")
    from pillow_heif import register_heif_opener  # type: ignore

    register_heif_opener()
except Exception:  # pragma: no cover - optional dependency
    pass

TOOL = "dentalphoto import"
ANCHOR_TAG = "anchor"
ANCHOR_FIELD = "anchor_date"
MAPPING_FIELDS = ["anon_id", "jaw", "case", "source", "sha256", "anonymized_at", ANCHOR_FIELD]
PRIVATE_FIELDS = ["anon_id", "tag", "file", "status", "reason", "case", "source", "sha256", "capture_time",
                  "camera_serial", "anonymized_at"]
MANIFEST_FIELDS = ["anon_id", "tag", "file", "format", "width", "height", "orientation", "camera_make", "camera_model",
                   "focal_length_mm", "focal_length_35mm", "days_from_anchor", "sha256"]
MANIFEST = "manifest_photo.csv"
PRIVATE = "photos_private.csv"
TAG_RE = re.compile(r"^photo([2-9]|[1-9][0-9]+)?$")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif", ".webp"}
_ALPHABET = string.ascii_uppercase + string.digits
# the analysis' TECHNICAL_TAGS (photoanalysis.ingest.normalize), copied: this module imports nothing of the package
TECHNICAL_TAGS = ("Make", "Model", "FocalLength", "FocalLengthIn35mmFilm", "ExposureTime", "FNumber",
                  "ISOSpeedRatings", "PhotographicSensitivity", "Flash", "WhiteBalance")
_TAG_IDS = {name: tid for tid, name in ExifTags.TAGS.items()}
ORIENTATION = 0x0112
_DATE_TAGS = (0x9003, 0x9004, 0x0132)        # DateTimeOriginal, DateTimeDigitized, DateTime
_SERIAL_TAGS = (0xA431, 0xC62F)              # BodySerialNumber, CameraSerialNumber (DNG)
_KEEP_APP = {0xE0: b"JFIF\x00", 0xE2: b"ICC_PROFILE\x00", 0xEE: b"Adobe"}


class DeidError(RuntimeError):
    """The import was not done: ``code`` is a machine code; the message names no file and no patient."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


FATAL_CODES = ("anchor_race", "anchor_table")     # the ID table: they stop the whole run, not one photo


# ------------------------------------------------------------------------------- the anchor (R-ANON-07)
def _iso_day(text) -> dt.date | None:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(text or "").strip())
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def read_anchors(rows) -> dict[str, dt.date]:
    """``{anon_id: anchor date}`` of the ID table's rows; a table whose anchors cannot be trusted raises (an anchor
    row without a date or ID, two different anchors of one patient, an anchor date on another row)."""
    out: dict[str, dt.date] = {}
    for r in rows:
        jaw = str(r.get("jaw") or "").strip()
        value = str(r.get(ANCHOR_FIELD) or "").strip()
        if jaw != ANCHOR_TAG:
            if value:
                raise DeidError("anchor_table", "the ID table has an anchor date on a row that is not an anchor row: "
                                                "fix the table by hand (nothing was written)")
            continue
        anon, day = str(r.get("anon_id") or "").strip(), _iso_day(value)
        if not anon or day is None:
            raise DeidError("anchor_table", "the ID table has an anchor row without a patient ID or without a "
                                            "readable date (YYYY-MM-DD): fix the table by hand (nothing was written)")
        if anon in out and out[anon] != day:
            raise DeidError("anchor_table", f"the ID table has two different anchor dates for {anon}: every module "
                                            "would count this patient's days from another day - fix the table by hand "
                                            "(nothing was written)")
        out[anon] = day
    return out


def anchor_row(anon: str, day: dt.date, source: str, now: str) -> dict:
    """The ID table's row that sets a patient's anchor (appended once, never edited)."""
    return {"anon_id": anon, "jaw": ANCHOR_TAG, "case": "", "source": source, "sha256": "", "anonymized_at": now,
            ANCHOR_FIELD: day.isoformat()}


def check_written(rows, anon: str, day: dt.date) -> None:
    """After appending a patient's anchor: the table now holds exactly that one, else nothing may count from it."""
    try:
        held = read_anchors(rows).get(anon)
    except DeidError:
        raise DeidError("anchor_race", f"the ID table now holds two anchors for {anon} (a run at the same time?): "
                                       "fix the table by hand - nothing more of this run counts from either") from None
    if held != day:
        raise DeidError("anchor_race", f"another run set the anchor of {anon} at the same time: nothing more of this "
                                       "run counts from it - run again (one run at a time)")


def held_anchor(path: Path, anon: str) -> dt.date | None:
    """The patient's anchor as the table holds it right now (another tool may have set it since this run read the
    table): read just before appending one, so that an anchor is adopted instead of written twice."""
    try:
        return read_anchors(_read_csv(Path(path))).get(anon)
    except DeidError:
        raise DeidError("anchor_race", "the ID table changed during this run and its anchors cannot be trusted any "
                                       "more (a run at the same time?): fix the table by hand - nothing more of this "
                                       "run counts from it") from None


def real_path(path) -> Path:
    """The table's own path: a symbolic link to it is followed, so that a rewrite replaces the table, not the link."""
    p = Path(path)
    return p.resolve() if p.is_symlink() else p


@contextlib.contextmanager
def table_lock(ids_csv, tool: str):
    """Hold ``<table>.lock`` next to the ID table for a whole run: two runs at once could each set an anchor (or a new
    ID) for the same patient. The lock holds the tool, its process and a token of its own, never a patient; it is
    removed only while it is still this run's (a lock deleted by hand and taken by another run stays)."""
    p = real_path(ids_csv)
    lock = p.with_name(p.name + ".lock")
    if not lock.parent.is_dir():
        lock.parent.mkdir(parents=True, exist_ok=True)          # a first table: the run makes its folder anyway
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise DeidError("table_locked", f"another run is writing the ID table ({lock.name} next to it): wait until it "
                                        f"ends - if none is running (one was killed), delete {lock.name}") from None
    token = secrets.token_hex(8)
    try:
        try:
            os.write(fd, f"{tool} pid {os.getpid()} token {token}\n".encode())
        finally:
            os.close(fd)
    except BaseException:
        with contextlib.suppress(OSError):
            lock.unlink()                           # made a moment ago and not written: it is this run's
        raise
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            if token in lock.read_text(encoding="utf-8"):
                lock.unlink()


def days_from(anchor: dt.date | None, day: dt.date | None) -> int | None:
    """Whole days from the anchor to the photo (negative before the anchor); None without either."""
    if anchor is None or day is None:
        return None
    return (day - anchor).days


# ------------------------------------------------------------------------------------------------- IDs, tables
def new_id(used: set) -> str:
    """8 capital letters and digits, at least one letter: eight digits would read as a card number."""
    while True:
        cid = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if cid not in used and not cid.isdigit():
            used.add(cid)
            return cid


def norm_key(s: str) -> str:
    """Case names compare without case, spaces and separators, and without the NFC / NFD difference (macOS and zip
    write Cyrillic decomposed) - as dental-ceph compares them."""
    return re.sub(r"[\s_\-\.]+", "", unicodedata.normalize("NFC", str(s))).strip().casefold()


def _tag(n: int) -> str:
    return "photo" if n <= 1 else f"photo{n}"


def _tag_number(tag: str) -> int:
    m = TAG_RE.match(tag or "")
    return (int(m.group(1)) if m.group(1) else 1) if m else 0


def _read_csv(path: Path | None) -> list[dict]:
    """``utf-8-sig``: Excel saves "CSV UTF-8" with a BOM."""
    if path is None or not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _append_csv(path: Path, fields: list[str], rows: list[dict], key: tuple[str, ...]) -> None:
    """Append rows, skipping those whose ``key`` columns the file already has (runs repeated); a table of an earlier
    version gets the missing columns once (the ID table's ``anchor_date``). A symbolic link is followed."""
    seen = {tuple(r.get(k, "") for k in key) for r in _read_csv(path)}
    rows = [r for r in rows if tuple(str(r.get(k, "")) for k in key) not in seen]
    if not rows:
        return
    path = real_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = None
    if path.exists() and path.stat().st_size > 0:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            header = next(csv.reader(fh), None)
    if header and header != fields:
        missing = [f for f in fields if f not in header]
        if missing:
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


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


# ------------------------------------------------------------------------------------------------- locations
def _norm_path(p: Path) -> str:
    return unicodedata.normalize("NFC", str(Path(p).resolve())).casefold()


def _is_inside(child, parent) -> bool:
    """``child`` is ``parent`` or lies in it: by file identity where both exist (APFS ignores case and NFC / NFD),
    else by the normalised path."""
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


def check_locations(src: Path, dst: Path, ids_csv: Path, private_csv: Path) -> None:
    """The clinic's tables outside the share folder; the folders not inside one another (before the lock: a refused
    run creates nothing)."""
    for p in (ids_csv, private_csv):
        if _is_inside(p, dst):
            raise DeidError("private_inside_dst", f"{Path(p).name} must lie outside the folder of de-identified copies")
    if not Path(src).is_dir():
        raise DeidError("src_missing", "the export folder does not exist")
    if _is_inside(dst, src):
        raise DeidError("dst_inside_src", "the folder of copies cannot lie inside the export folder")
    if _is_inside(src, dst):
        raise DeidError("src_inside_dst", "the export folder (originals with patients' data) lies inside the folder of "
                                          "copies that will be shared: move it")


# ------------------------------------------------------------------------------------------------- the copies
def _exif_of(img: Image.Image) -> tuple[dict[int, object], dict[int, object]]:
    try:
        exif = img.getexif()
    except Exception:  # noqa: BLE001 - a broken EXIF block: nothing of it is used
        return {}, {}
    try:
        sub = dict(exif.get_ifd(0x8769))
    except Exception:  # noqa: BLE001
        sub = {}
    return dict(exif), sub


def capture_time(ifd0: dict, sub: dict) -> dt.datetime | None:
    for tid in _DATE_TAGS:
        raw = sub.get(tid) if tid != 0x0132 else ifd0.get(tid)
        try:
            return dt.datetime.strptime(str(raw).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
        except (TypeError, ValueError):
            continue
    return None


def technical_exif(ifd0: dict, sub: dict, orientation: int | None) -> bytes:
    """A new EXIF block with the orientation (for a JPEG kept as it is) and the technical tags only."""
    exif = Image.Exif()
    if orientation and orientation != 1:
        exif[ORIENTATION] = int(orientation)
    merged = {**sub, **ifd0}
    for name in TECHNICAL_TAGS:
        tid = _TAG_IDS.get(name)
        if tid is not None and tid in merged and merged[tid] not in (None, ""):
            value = merged[tid]
            exif[tid] = value.strip("\x00 ") if isinstance(value, str) else value
    return exif.tobytes()


def _segments(raw: bytes):
    """The marker segments of a JPEG up to its first EOI: ``(marker, bytes)``; a scan's entropy-coded data travels
    with its SOS segment. Raises DeidError for anything that is not a well-formed JPEG."""
    if not raw.startswith(b"\xff\xd8"):
        raise DeidError("jpeg_broken", "not a JPEG")
    i, n = 2, len(raw)
    while True:
        if i + 2 > n or raw[i] != 0xFF:
            raise DeidError("jpeg_broken", "a JPEG marker was expected")
        while i + 1 < n and raw[i + 1] == 0xFF:          # fill bytes
            i += 1
        m = raw[i + 1]
        if m == 0xD9:
            yield m, raw[i:i + 2]
            return
        if 0xD0 <= m <= 0xD7 or m == 0x01:
            yield m, raw[i:i + 2]
            i += 2
            continue
        if i + 4 > n:
            raise DeidError("jpeg_broken", "a JPEG segment is cut off")
        length = struct.unpack(">H", raw[i + 2:i + 4])[0]
        end = i + 2 + length
        if length < 2 or end > n:
            raise DeidError("jpeg_broken", "a JPEG segment is cut off")
        if m != 0xDA:
            yield m, raw[i:end]
            i = end
            continue
        j = end                                          # entropy-coded data up to the next real marker
        while True:
            k = raw.find(b"\xff", j)
            if k < 0 or k + 1 >= n:
                raise DeidError("jpeg_broken", "the JPEG image data has no end")
            nxt = raw[k + 1]
            if nxt == 0x00 or 0xD0 <= nxt <= 0xD7 or nxt == 0xFF:
                j = k + 1
                continue
            break
        yield m, raw[i:k]
        i = k


def strip_jpeg(raw: bytes, exif: bytes | None) -> bytes:
    """The JPEG with its compressed image data unchanged and no metadata of its own: APP0 JFIF, the ICC profile and
    Adobe's colour segment stay, every other APPn, comments and whatever follows the first EOI (an MPO's further
    images) go; ``exif`` (a block from ``technical_exif``) is written after JFIF."""
    out = [b"\xff\xd8"]
    exif_written = exif is None
    for m, seg in _segments(raw):
        if 0xE0 <= m <= 0xEF:
            keep = _KEEP_APP.get(m)
            if keep is None or not seg[4:].startswith(keep):
                continue
            out.append(seg)
            continue
        if m == 0xFE:                                    # COM
            continue
        if not exif_written:
            out.append(b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif)
            exif_written = True
        out.append(seg)
    return b"".join(out)


class Copy(NamedTuple):
    """One de-identified copy (a NamedTuple, not a dataclass: the module also loads by its path)."""

    data: bytes
    fmt: str                       # "jpg" | "png"
    width: int
    height: int
    orientation: int
    make: str | None
    model: str | None
    focal_mm: float | None
    focal_35mm: float | None
    taken: dt.datetime | None
    serial: str | None


def _float(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return f if np.isfinite(f) and f > 0 else None


def _pixels(data: bytes, transpose: bool = False) -> np.ndarray:
    img = Image.open(io.BytesIO(data))
    img.load()
    return np.asarray(ImageOps.exif_transpose(img) if transpose else img)


def de_identified_copy(raw: bytes) -> Copy:
    """The copy of one original (module docstring), read back; DeidError for anything that cannot be copied."""
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:  # noqa: BLE001 - the text of the exception may name the file
        raise DeidError("not_an_image", "the file cannot be decoded as an image") from None
    ifd0, sub = _exif_of(img)
    orientation = int(ifd0.get(ORIENTATION, 1) or 1)
    orientation = orientation if 1 <= orientation <= 8 else 1
    make = str(ifd0.get(0x010F)).strip("\x00 ") if ifd0.get(0x010F) else None
    model = str(ifd0.get(0x0110)).strip("\x00 ") if ifd0.get(0x0110) else None
    serial = next((str(v).strip("\x00 ") for t in _SERIAL_TAGS for v in [sub.get(t) or ifd0.get(t)] if v), None)
    taken = capture_time(ifd0, sub)
    focal = _float(sub.get(0x920A) or ifd0.get(0x920A))
    focal35 = _float(sub.get(0xA405) or ifd0.get(0xA405))
    if img.format == "JPEG":
        data = strip_jpeg(raw, technical_exif(ifd0, sub, orientation))
        try:
            same = np.array_equal(_pixels(data), np.asarray(img))
        except Exception:  # noqa: BLE001
            same = False
        if not same:
            raise DeidError("readback_differs", "the copy does not read back as the original's pixels")
        w, h = img.size
        return Copy(data, "jpg", w, h, orientation, make, model, focal, focal35, taken, serial)
    upright = ImageOps.exif_transpose(img)
    if upright.mode not in ("1", "L", "LA", "I", "I;16", "RGB", "RGBA", "P"):
        upright = upright.convert("RGB")
    buf = io.BytesIO()
    params = {"exif": technical_exif(ifd0, sub, None)}
    if img.info.get("icc_profile"):
        params["icc_profile"] = img.info["icc_profile"]
    upright.save(buf, "PNG", **params)
    data = buf.getvalue()
    if not np.array_equal(_pixels(data), np.asarray(upright)):
        raise DeidError("readback_differs", "the copy does not read back as the original's pixels")
    w, h = upright.size
    return Copy(data, "png", w, h, 1, make, model, focal, focal35, taken, serial)


# --------------------------------------------------------------------------------------------- the export folder
class Case(NamedTuple):
    key: str                          # the folder's name: the case in ids.csv (often a card number)
    path: Path
    files: list[Path]


def _visible(p: Path) -> bool:
    return not any(part.startswith(".") for part in p.parts)


def discover_cases(src) -> list[Case]:
    """One case per folder directly under the export folder, its photos at any depth (sorted by their path, so the
    tags follow the same order on every run). Loose files and hidden files are not cases."""
    out = []
    for d in sorted(p for p in Path(src).iterdir() if p.is_dir() and not p.name.startswith(".")):
        files = sorted(f for f in d.rglob("*") if f.is_file() and _visible(f.relative_to(d))
                       and f.suffix.lower() in IMAGE_SUFFIXES)
        out.append(Case(d.name, d, files))
    return out


def read_manifest(dst: Path) -> dict[str, dict]:
    return {r["file"]: r for r in _read_csv(Path(dst) / MANIFEST) if r.get("file")}


def _write_manifest(dst: Path, rows: dict[str, dict]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=MANIFEST_FIELDS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for name in sorted(rows):
        w.writerow(rows[name])
    _write_atomic(Path(dst) / MANIFEST, buf.getvalue().encode("utf-8"))


def import_photos(src, dst, ids_csv, private_csv=None, log=print) -> dict:
    """De-identify every photo of every case folder under ``src`` into ``dst`` (module docstring). Returns a summary:
    imported, already (imported before), skipped (not an image), errors."""
    src, dst, ids_csv = Path(src), Path(dst), Path(ids_csv)
    private_csv = Path(private_csv) if private_csv else ids_csv.with_name(PRIVATE)
    check_locations(src, dst, ids_csv, private_csv)          # before the lock
    with table_lock(ids_csv, TOOL):
        return _import(src, dst, ids_csv, private_csv, log)


def _import(src: Path, dst: Path, ids_csv: Path, private_csv: Path, log) -> dict:
    mapping, private = _read_csv(ids_csv), _read_csv(private_csv)
    anchors = read_anchors(mapping)                          # a table that cannot be trusted stops here
    known = {}
    for r in mapping:
        if r.get("case") and r.get("anon_id"):
            known.setdefault(norm_key(r["case"]), set()).add(r["anon_id"])
    used = {r["anon_id"] for r in mapping + private if r.get("anon_id")}
    by_sha = {r["sha256"]: r for r in private if r.get("status") == "imported" and r.get("sha256")}
    tags: dict[str, set[str]] = {}
    dates: dict[str, list[dt.date]] = {}
    for r in mapping:
        if TAG_RE.match(r.get("jaw", "") or "") and r.get("anon_id"):
            tags.setdefault(r["anon_id"], set()).add(r["jaw"])
    for r in private:
        if r.get("status") == "imported" and r.get("anon_id"):
            tags.setdefault(r["anon_id"], set()).add(r.get("tag", ""))
            t = r.get("capture_time") or ""
            if t:
                with contextlib.suppress(ValueError):
                    dates.setdefault(r["anon_id"], []).append(dt.datetime.fromisoformat(t).date())
    manifest = read_manifest(dst)
    now = dt.datetime.now().isoformat(timespec="seconds")
    summary = {"imported": 0, "already": 0, "skipped": 0, "errors": 0, "cases": 0}

    def anchor_of(anon: str, days: list[dt.date]) -> dt.date | None:
        """The patient's anchor; set once when there is none and a dated photo is known: the earliest photo date
        this tool knows of the patient. Its row is in the table before anything counts from it."""
        if anon in anchors:
            return anchors[anon]
        known_days = [d for d in [*days, *dates.get(anon, [])] if d is not None]
        if not known_days:
            return None
        day0 = min(known_days)
        held = held_anchor(ids_csv, anon)        # set since this run read the table: adopted, never doubled
        if held is not None:
            anchors[anon] = held
            return held
        _append_csv(ids_csv, MAPPING_FIELDS, [anchor_row(anon, day0, f"{TOOL}: the earliest photo date it knew of "
                                                         "the patient", now)], key=("anon_id", "jaw"))
        check_written(_read_csv(ids_csv), anon, day0)        # anchor_race: stops the whole run
        anchors[anon] = day0
        return day0

    for ci, case in enumerate(discover_cases(src), 1):
        if not case.files:
            log(f"[skip] case {ci}: no photos")
            continue
        summary["cases"] += 1
        ids = known.get(norm_key(case.key), set())
        if len(ids) > 1:
            summary["errors"] += 1
            log(f"[error] case {ci}: the ID table gives this case's name {len(ids)} different IDs - fix the table")
            continue
        anon = next(iter(ids)) if ids else new_id(used)
        work = []
        for pi, f in enumerate(case.files, 1):
            where = f"photo {pi} of case {ci}"
            raw = f.read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            if sha in by_sha:
                summary["already"] += 1
                continue
            try:
                work.append((f, sha, de_identified_copy(raw)))
            except DeidError as e:
                summary["skipped" if e.code == "not_an_image" else "errors"] += 1
                log(f"[{'skip' if e.code == 'not_an_image' else 'error'}] {where}: {e.code} - {e}")
                _append_csv(private_csv, PRIVATE_FIELDS, [{"status": "skipped" if e.code == "not_an_image" else
                                                           "error", "reason": e.code, "case": case.key,
                                                           "source": str(f.resolve()), "sha256": sha,
                                                           "anonymized_at": now}], key=("source", "sha256", "status"))
        if not work:
            continue
        anchor = anchor_of(anon, [c.taken.date() for _, _, c in work if c.taken is not None])
        n = max([_tag_number(t) for t in tags.get(anon, set())] or [0])
        dst.mkdir(parents=True, exist_ok=True)
        for f, sha, c in work:
            n += 1
            tag = _tag(n)
            name = f"{anon}_{tag}.{c.fmt}"
            _write_atomic(dst / name, c.data)
            out_sha = hashlib.sha256(c.data).hexdigest()
            _append_csv(ids_csv, MAPPING_FIELDS, [{"anon_id": anon, "jaw": tag, "case": case.key, "source": TOOL,
                                                   "sha256": out_sha, "anonymized_at": now, ANCHOR_FIELD: ""}],
                        key=("anon_id", "jaw"))
            _append_csv(private_csv, PRIVATE_FIELDS, [{
                "anon_id": anon, "tag": tag, "file": name, "status": "imported", "reason": "", "case": case.key,
                "source": str(f.resolve()), "sha256": sha,
                "capture_time": c.taken.isoformat() if c.taken else "", "camera_serial": c.serial or "",
                "anonymized_at": now}], key=("sha256", "status"))
            days = days_from(anchor, c.taken.date() if c.taken else None)
            manifest[name] = {"anon_id": anon, "tag": tag, "file": name, "format": c.fmt, "width": c.width,
                              "height": c.height, "orientation": c.orientation, "camera_make": c.make or "",
                              "camera_model": c.model or "",
                              "focal_length_mm": "" if c.focal_mm is None else round(c.focal_mm, 3),
                              "focal_length_35mm": "" if c.focal_35mm is None else round(c.focal_35mm, 3),
                              "days_from_anchor": "" if days is None else days, "sha256": out_sha}
            tags.setdefault(anon, set()).add(tag)
            by_sha[sha] = {"anon_id": anon}
            summary["imported"] += 1
        _write_manifest(dst, manifest)
    return summary
