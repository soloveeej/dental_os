"""Anonymise scanner exports before they leave the clinic (Primescan / Connect SW / DS Core / others).

* one random 8-character ID per PATIENT (not derived from the name, so it cannot be reversed);
  the ID table (``--mapping``) is the very same CSV that dentalct (CBCT) and dentalceph read and
  write, so a patient's scans, CBCT and cephalograms carry the same ID;
* a patient's scans are grouped into visits by the scan date in the name (Primescan / Connect:
  ``<card number>_<YYYYMMDDhhmmss>_UpperJaw.stl``) or in the case folder name. The first visit
  is ``<ID>_upper.ply`` / ``<ID>_lower.ply``, later visits ``<ID>_upper2.ply`` ... (dentalct names
  CBCTs ``<ID>_cbct``, ``<ID>_cbct2`` the same way). Before/after treatment pairs are therefore
  scans of one ID; the shareable manifest has the visit number and the days from the patient's
  anchor date, never dates (R-ANON-07, G-36): one date per patient in the shared ID table - a row
  ``jaw = anchor`` with ``anchor_date`` - set once by the first tool that needs it (the earliest study
  date it knows of the patient; for a new patient its first registered dated scan) and never moved,
  the same for scans, CBCTs and cephalograms; an older scan found later gets negative days;
* meshes are re-written as geometry-only binary PLY: no file names, STL headers, PLY/OBJ
  comments, textures or material files survive (vertex colours only with ``keep_colors``);
* the ID table and ``scans_private.csv`` (card number, scan time, source file) must STAY IN THE
  CLINIC; a shareable ``manifest.csv`` (IDs, visit, size and quality checks) is written next to
  the anonymised files;
* repeated runs keep IDs and visit numbers; files already anonymised (same SHA-256) are not
  added to the tables again.

Accepted input, in any mix:
    exports/demo_20930811092448_UpperJaw.stl        flat Primescan / Connect SW export
    exports/Ivanenko_2026-10-01/UpperJaw.stl         one folder per case (date in the name)
    exports/demo/2026-10-01/LowerJaw.ply             patient folder / visit folder
    exports/<download>.zip                           zip archives (DS Core), read without extracting
Patient = the name before the scan time in a Primescan file name; otherwise the innermost case
folder (dates and words like "export" or "scan" removed); for files directly in ``src``, the
file name without jaw words. ``patient_regex`` (a named group ``patient``) overrides this.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import os
import re
import time
import secrets
import string
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .geometry import components, face_areas
from .io import MESH_EXTS, jaw_from_name, load_mesh, load_mesh_bytes, save_ply

# the shared ID table of aligner-seg, dentalct and dentalceph; anchor rows: jaw = anchor (R-ANON-07, G-36)
MAPPING_FIELDS = ["anon_id", "jaw", "case", "source", "sha256", "anonymized_at", "anchor_date"]
ANCHOR_TAG = "anchor"
PRIVATE_FIELDS = ["anon_id", "tag", "file", "case", "visit", "visit_key", "scan_date", "scan_time",
                  "source", "sha256", "anonymized_at", "quick"]
MANIFEST_FIELDS = ["anon_id", "tag", "jaw", "visit", "days_from_anchor", "file", "n_vertices",
                   "n_faces", "size_mm", "extent_mm", "area_cm2", "edge_mm", "pieces",
                   "border_loops", "closed", "colors", "warnings"]

# not a jaw scan of its own: bite registration, buccal bite, the gingiva-mask copy of implant cases
_SKIP = re.compile(r"(bite|occlus|buccal|прикус|bissreg|gingiva\s*_?mask)", re.IGNORECASE)
_INITIALS = re.compile(r"^([^\W\d_]{1,2}\.?\s*){1,3}$")
_ALPHABET = string.ascii_uppercase + string.digits
_JAW_TOKENS = {"upper", "lower", "upperjaw", "lowerjaw", "jaw", "jaws", "maxilla", "maxillary",
               "mandible", "mandibular", "oberkiefer", "unterkiefer", "верх", "верхня", "верхняя",
               "нижня", "нижняя", "низ", "щелепа", "челюсть"}
_GENERIC_TOKENS = {"export", "exports", "exported", "scan", "scans", "model", "models", "case",
                   "cases", "stl", "ply", "obj", "dscore", "ds", "core", "download", "downloads",
                   "primescan", "cerec", "connect", "omnicam", "3d", "data", "files", "file",
                   "patient", "patients", "copy", "new", "visit", "before", "after", "pre", "post",
                   "initial", "final", "progress", "refinement", "start", "end"}
_Y, _M, _D = r"(19[89]\d|20\d\d)", r"(0[1-9]|1[0-2])", r"(0[1-9]|[12]\d|3[01])"
_HH, _MI, _SS = r"([01]\d|2[0-3])", r"([0-5]\d)", r"([0-5]\d)"
_DATE_PATTERNS = [  # (regex, order of the year/month/day groups)
    (re.compile(rf"(?<!\d){_Y}{_M}{_D}(?:{_HH}{_MI}(?:{_SS})?)?(?!\d)"), "ymd"),
    (re.compile(rf"(?<!\d){_Y}[\-_.]{_M}[\-_.]{_D}(?:[T_\-\s]{_HH}[\-_.:h]?{_MI}(?:[\-_.:m]?{_SS})?)?(?!\d)"), "ymd"),
    (re.compile(rf"(?<!\d){_D}[\-_.]{_M}[\-_.]{_Y}(?!\d)"), "dmy"),
]
# Primescan / Connect SW: <patient>_<YYYYMMDDhhmmss>_<UpperJaw|LowerJaw|...>
QUICK_BYTES = 1 << 16
_PRIMESCAN = re.compile(r"^(?P<patient>.+?)[_\-\s]+(?P<ts>(?:19|20)\d{12})(?:[_\-\s]+.*)?$")


class AnonymizeError(RuntimeError):
    pass


# ----------------------------------------------------------------------------------------------
# the patient's anchor date (R-ANON-07, G-36): this package's copy of the rules of dentalct.anchor;
# tests/test_anchor_contract.py of the repository holds the copies to the same results
# ----------------------------------------------------------------------------------------------

def _iso_day(text) -> dt.date | None:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(text or "").strip())
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def read_anchors(rows) -> dict:
    """``{anon_id: anchor date}`` of the ID table; a table whose anchors cannot be trusted raises (an anchor row
    without a readable date or ID, two different anchors of one patient, an anchor date on another row)."""
    out = {}
    for r in rows:
        jaw = str(r.get("jaw") or "").strip()
        value = str(r.get("anchor_date") or "").strip()
        if jaw != ANCHOR_TAG:
            if value:
                raise AnonymizeError("the ID table has an anchor date on a row that is not an anchor row: fix the "
                                     "table by hand (nothing was written)")
            continue
        anon, day = str(r.get("anon_id") or "").strip(), _iso_day(value)
        if not anon or day is None:
            raise AnonymizeError("the ID table has an anchor row without a patient ID or without a readable date "
                                 "(YYYY-MM-DD): fix the table by hand (nothing was written)")
        if anon in out and out[anon] != day:
            raise AnonymizeError(f"the ID table has two different anchor dates for {anon}: every module would count "
                                 "this patient's days from another day - fix the table by hand (nothing was written)")
        out[anon] = day
    return out


def anchor_row(anon: str, day: dt.date, source: str, now: str) -> dict:
    return {"anon_id": anon, "jaw": ANCHOR_TAG, "case": "", "source": source, "sha256": "",
            "anonymized_at": now, "anchor_date": day.isoformat()}


class AnchorStop(AnonymizeError):
    """The ID table's anchors cannot be trusted any more in the middle of a run: the whole run stops."""


def check_written(rows, anon: str, day: dt.date) -> None:
    """After appending a patient's anchor: the table holds exactly that one, else nothing may count from it."""
    try:
        held = read_anchors(rows).get(anon)
    except AnonymizeError:
        raise AnchorStop(f"the ID table now holds two anchors for {anon} (a run at the same time?): fix the table by "
                         "hand - nothing more of this run counts from either") from None
    if held != day:
        raise AnchorStop(f"another run set the anchor of {anon} at the same time: nothing more of this run counts "
                         "from it - run again (one run at a time)")


def held_anchor(path: Path, anon: str) -> dt.date | None:
    """The patient's anchor as the table holds it right now (another tool may have set it since this run read the
    table): read just before appending one, so that an anchor is adopted instead of written twice."""
    try:
        return read_anchors(_read_csv(Path(path))).get(anon)
    except AnonymizeError:
        raise AnchorStop("the ID table changed during this run and its anchors cannot be trusted any more (a run at "
                         "the same time?): fix the table by hand - nothing more of this run counts from it") from None


def real_path(path) -> Path:
    """The table's own path: a symbolic link to it is followed, so that a rewrite replaces the table, not the link."""
    p = Path(path)
    return p.resolve() if p.is_symlink() else p


@contextlib.contextmanager
def table_lock(mapping_csv, tool: str):
    """Hold ``<table>.lock`` next to the ID table for a whole run (two runs at once could each set an anchor, or a
    new ID, for the same patient).  The lock names the tool, its process and a token of its own, never a patient;
    it is removed only while it is still this run's (a lock deleted by hand and taken by another run stays)."""
    p = real_path(mapping_csv)
    lock = p.with_name(p.name + ".lock")
    if not lock.parent.is_dir():
        lock.parent.mkdir(parents=True, exist_ok=True)          # a first table: the run makes its folder anyway
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise AnonymizeError(f"another run is writing the ID table ({lock.name} next to it): wait until it ends - if "
                             f"none is running (one was killed), delete {lock.name}") from None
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


# ----------------------------------------------------------------------------------------------
# small helpers (norm_key and the ID alphabet are the same as in dentalct)
# ----------------------------------------------------------------------------------------------

def new_id(used: set) -> str:
    while True:
        cid = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if cid not in used:
            used.add(cid)
            return cid


_new_id = new_id  # backwards compatible name


def norm_key(s: str) -> str:
    """Case names and patient numbers compared without case, spaces and separators."""
    return re.sub(r"[\s_\-\.]+", "", str(s)).strip().lower()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_date(s: str):
    """First scan date/time in ``s`` -> (date, 'HHMMSS' or '', ``s`` without it), else None."""
    for rx, order in _DATE_PATTERNS:
        for m in rx.finditer(s):
            g = m.groups()
            if order == "ymd":
                y, mo, d = int(g[0]), int(g[1]), int(g[2])
                tm = "".join(x for x in g[3:6] if x) if len(g) > 3 else ""
            else:
                d, mo, y = int(g[0]), int(g[1]), int(g[2])
                tm = ""
            try:
                date = dt.date(y, mo, d)
            except ValueError:
                continue
            return date, tm, (s[:m.start()] + " " + s[m.end():]).strip()
    return None


def _tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[\s_\-\.,;()\[\]{}]+", s) if t]


def identity(s: str) -> str:
    """Patient words of a name: without jaw words, generic export words and dates."""
    d = find_date(s)
    while d is not None:
        s = d[2]
        d = find_date(s)
    toks = [t for t in _tokens(s) if t.lower() not in _JAW_TOKENS and t.lower() not in _GENERIC_TOKENS
            and not re.fullmatch(r"(?i)(upper|lower)jaw\d*|v\d{1,2}|visit\d+", t)]
    return " ".join(toks).strip()


def legacy_case_key(parts: list[str], stem: str) -> str:
    """The case key of the first version of this tool (to keep IDs given back then)."""
    if parts:
        return parts[0]
    words = re.compile(r"(upper|lower|maxill\w*|mandib\w*|jaw|верх\w*|нижн\w*|низ)", re.IGNORECASE)
    return re.sub(r"[\s_\-\.]+", " ", words.sub("", stem)).strip().lower() or stem


@dataclass
class ScanFile:
    source: str                    # private: file path or "<zip>::<member>"
    parts: list[str]               # folders below src (a zip counts as a folder)
    stem: str
    ext: str
    zip_path: Path | None = None
    member: str | None = None
    root: str = ""                 # the export folder it was found in
    jaw: str | None = None
    patient: str = ""
    date: dt.date | None = None
    time: str = ""
    context: str = ""
    legacy_key: str = ""
    sha256: str = ""
    quick: str = ""
    warnings: list[str] = field(default_factory=list)

    def read_bytes(self) -> bytes:
        if self.zip_path is not None:
            with zipfile.ZipFile(self.zip_path) as z:
                return z.read(self.member)
        return Path(self.source).read_bytes()

    def read_mesh(self):
        """Load the mesh with ONE read of the file (the SHA-256 is taken from the same bytes)."""
        data = self.read_bytes()
        self.sha256 = self.sha256 or _sha256_bytes(data)
        self.quick = self.quick or quick_from_bytes(data, self.zip_path is not None)
        if self.ext == ".obj" and self.zip_path is None:
            return load_mesh(self.source)         # order-preserving OBJ reader
        return load_mesh_bytes(data, self.ext)

    def hash(self) -> str:
        if not self.sha256:
            data = self.read_bytes()
            self.sha256 = _sha256_bytes(data)
            self.quick = self.quick or quick_from_bytes(data, self.zip_path is not None)
        return self.sha256

    def quick_key(self) -> str:
        """Cheap fingerprint (size + first/last 64 KB, or size + CRC from a zip's directory):
        finds files met before without reading them whole - dry runs over a NAS stay fast."""
        if not self.quick:
            if self.zip_path is not None:
                with zipfile.ZipFile(self.zip_path) as z:
                    info = z.getinfo(self.member)
                self.quick = f"z{info.file_size}:{info.CRC:08x}"
            else:
                p = Path(self.source)
                size = p.stat().st_size
                with open(p, "rb") as fh:
                    head = fh.read(QUICK_BYTES)
                    tail = b""
                    if size > 2 * QUICK_BYTES:
                        fh.seek(-QUICK_BYTES, 2)
                        tail = fh.read(QUICK_BYTES)
                self.quick = f"f{size}:{hashlib.sha256(head + tail).hexdigest()[:24]}"
        return self.quick


def quick_from_bytes(data: bytes, zipped: bool) -> str:
    """The same fingerprint as ScanFile.quick_key, from bytes already read."""
    if zipped:
        return f"z{len(data)}:{zlib.crc32(data) & 0xFFFFFFFF:08x}"
    head = data[:QUICK_BYTES]
    tail = data[-QUICK_BYTES:] if len(data) > 2 * QUICK_BYTES else b""
    return f"f{len(data)}:{hashlib.sha256(head + tail).hexdigest()[:24]}"


def parse_scan_name(parts: list[str], stem: str, patient_regex: str | None = None) -> dict:
    """Patient, scan date/time and visit context from a file's folders and name."""
    patient, date, tm = "", None, ""
    m = _PRIMESCAN.match(stem)
    if m and find_date(m.group("ts")):
        patient = identity(m.group("patient")) or m.group("patient")
        date, tm, _ = find_date(m.group("ts"))
    if date is None:
        d = find_date(stem)
        if d is not None:
            date, tm = d[0], d[1]
        else:
            for p in reversed(parts):          # innermost folder first
                d = find_date(p)
                if d is not None:
                    date, tm = d[0], d[1]
                    break
    if not patient:
        if parts:
            for p in reversed(parts):
                patient = identity(p)
                if patient:
                    break
            patient = patient or identity(stem)
        else:
            patient = identity(stem)
    if patient_regex:
        rx = re.search(patient_regex, "/".join(parts + [stem]))
        if rx and rx.groupdict().get("patient"):
            patient = rx.group("patient")
    if not patient:   # no patient words at all (e.g. only a scan time): group by the rest of the name
        patient = legacy_case_key([], stem)
    return {"patient": patient, "date": date, "time": tm, "context": "/".join(parts)}


def discover_scans(src, patient_regex: str | None = None, log=print) -> list[ScanFile]:
    """Every mesh under ``src`` (also inside zip archives), with patient / date parsed."""
    src = Path(src)
    if not src.exists():
        raise FileNotFoundError(src)
    found: list[ScanFile] = []
    paths = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file())
    for p in paths:
        if p.name.startswith(".") or "__MACOSX" in p.parts:   # .DS_Store, AppleDouble "._x.stl"
            continue
        if any(".sb-" in part for part in p.parts):          # macOS safe-save leftovers
            continue
        rel_parts = list(p.relative_to(src).parts[:-1]) if src.is_dir() else []
        ext = p.suffix.lower()
        if ext in MESH_EXTS:
            found.append(ScanFile(str(p), rel_parts, p.stem, ext))
        elif ext == ".zip":
            try:
                with zipfile.ZipFile(p) as z:
                    infos = [i for i in z.infolist() if not i.is_dir()]
            except zipfile.BadZipFile:
                log(f"[skip] {p.name}: not a readable zip")
                continue
            for info in infos:
                name = info.filename
                mpath = Path(name)
                if "__MACOSX" in mpath.parts or mpath.name.startswith("."):
                    continue
                if name.startswith("/") or ".." in mpath.parts:
                    log(f"[skip] {p.name}: unsafe path in archive")
                    continue
                mext = mpath.suffix.lower()
                if mext == ".zip":
                    log(f"[skip] {p.name}: archive inside an archive (unpack it first)")
                    continue
                if mext not in MESH_EXTS:
                    continue
                if info.file_size > 2 << 30:
                    log(f"[skip] {p.name}: member larger than 2 GB")
                    continue
                found.append(ScanFile(f"{p}::{name}", rel_parts + [p.stem] + list(mpath.parts[:-1]),
                                      mpath.stem, mext, zip_path=p, member=name))
    for s in found:
        s.root = str(src)
        info = parse_scan_name(s.parts, s.stem, patient_regex)
        s.patient, s.date, s.time, s.context = info["patient"], info["date"], info["time"], info["context"]
        s.jaw = jaw_from_name(s.stem) or (jaw_from_name(s.parts[-1]) if s.parts else None)
        s.legacy_key = legacy_case_key(s.parts, s.stem)
    return found


# ----------------------------------------------------------------------------------------------
# quality checks (cheap: no orientation estimate)
# ----------------------------------------------------------------------------------------------

def _units_check(V: np.ndarray):
    diag = float(np.linalg.norm(V.max(0) - V.min(0)))
    if diag < 1.0:
        return V * 1000.0, diag * 1000.0, "coordinates looked like metres: scaled x1000 to mm"
    if diag > 400.0:
        return V, diag, f"very large model ({diag:.0f} units): check export units"
    return V, diag, ""


def scan_stats(V: np.ndarray, F: np.ndarray) -> dict:
    """Size, resolution, separate pieces and open borders of a scan (for the manifest)."""
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    nv = len(V)
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    key = e[:, 0] * np.int64(nv) + e[:, 1]
    uniq, cnt = np.unique(key, return_counts=True)
    edges = np.stack([uniq // nv, uniq % nv], axis=1)
    border = edges[cnt == 1]
    if len(border):
        lab = components(nv, border)
        loops = len(np.unique(lab[np.unique(border)]))
    else:
        loops = 0
    comp = components(nv, edges)[F[:, 0]] if len(F) else np.zeros(0, dtype=np.int64)
    sizes = np.sort(np.bincount(comp))[::-1] if len(comp) else np.zeros(1)
    sizes = sizes[sizes > 0]
    pieces = int((sizes >= max(50, 0.001 * len(F))).sum())
    rng = np.random.default_rng(0)
    sample = edges if len(edges) <= 200000 else edges[rng.choice(len(edges), 200000, replace=False)]
    edge_mm = float(np.linalg.norm(V[sample[:, 0]] - V[sample[:, 1]], axis=1).mean()) if len(sample) else 0.0
    ext = np.sort(V.max(0) - V.min(0))[::-1] if nv else np.zeros(3)
    return {"n_vertices": nv, "n_faces": int(len(F)), "extent": ext,
            "area_mm2": float(face_areas(V, F).sum()), "edge_mm": edge_mm, "pieces": pieces,
            "second_piece_frac": float(sizes[1] / sizes.sum()) if len(sizes) > 1 else 0.0,
            "border_loops": int(loops), "closed": bool(len(border) == 0 and len(F) > 0)}


def stats_warnings(st: dict) -> list[str]:
    w = []
    if st["n_faces"] < 30000:
        w.append(f"low resolution ({st['n_faces']} faces): decimated export?")
    if st["second_piece_frac"] > 0.05:
        w.append(f"{st['pieces']} separate pieces (two jaws or a bite scan in one file?)")
    if st["extent"][0] < 40:
        w.append(f"small scan ({st['extent'][0]:.0f} mm): quadrant or partial arch?")
    elif st["extent"][0] > 120:
        w.append(f"large scan ({st['extent'][0]:.0f} mm): both jaws or a lot of soft tissue?")
    if st["closed"]:
        w.append("closed mesh: a model with a base (use main_v1), not an open intraoral scan")
    return w


# ----------------------------------------------------------------------------------------------
# tables
# ----------------------------------------------------------------------------------------------

def _read_csv(path: Path) -> list[dict]:
    """``utf-8-sig``: a table saved by Excel ("CSV UTF-8") starts with a BOM, which would hide its first column -
    the patient would get a second ID (the anchor recheck)."""
    if not path.exists() or path.stat().st_size == 0:
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _append_csv(path: Path, fields: list[str], rows: list[dict], key: tuple[str, ...] | None = None) -> None:
    """Append rows; an existing file keeps its own header (it may have more columns).  With ``key``, rows whose key
    columns are already in the file are skipped (the anchor row: one per patient)."""
    if key is not None:
        seen = {tuple(str(r.get(k) or "") for k in key) for r in _read_csv(path)}
        rows = [r for r in rows if tuple(str(r.get(k) or "") for k in key) not in seen]
    if not rows:
        return
    path = real_path(path)               # a link to the table: the table is rewritten, the link stays
    path.parent.mkdir(parents=True, exist_ok=True)
    header = None
    if path.exists() and path.stat().st_size > 0:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            header = next(csv.reader(fh), None)
    if header:
        missing = [f for f in fields if f not in header]
        if missing:                      # a column added by a newer version: rewrite once with it
            old = _read_csv(path)
            header = header + missing
            tmp = path.with_name(f".{path.name}.tmp")     # through a temporary file: a kill never truncates it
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


def _check_private_location(dst: Path, *private: Path) -> None:
    d = dst.resolve()
    for p in private:
        pr = p.resolve()
        if d == pr.parent or d in pr.parents:
            raise ValueError(f"keep {p.name} outside the folder you are going to share ({dst}): "
                             "it links IDs to patients")


def _tag(jaw: str | None, visit: int, unknown_n: int = 0) -> str:
    """upper, lower (first visit), upper2, lower2 ... ; a scan whose jaw is unknown: unknownN."""
    if not jaw:
        return f"unknown{unknown_n}"
    return jaw if visit == 1 else f"{jaw}{visit}"


# ----------------------------------------------------------------------------------------------
# main entry
# ----------------------------------------------------------------------------------------------

def _save_atomic(path: Path, V, F, colors=None) -> None:
    """Write next to the target and rename: an interrupted run never leaves half a PLY."""
    tmp = path.with_name(f".tmp_{path.name}")
    save_ply(tmp, V, F, colors=colors)
    os.replace(tmp, path)


def anonymize_folder(src, dst, mapping_csv, private_csv=None, patient_regex: str | None = None,
                     keep_colors: bool = False, dry_run: bool = False, log=None,
                     max_minutes: float | None = None) -> list[dict]:
    """Anonymise every scan under ``src`` into ``dst``; returns the rows of this run (manifest
    columns; skipped files have an empty ``file`` and the reason in ``warnings``).

    Tables are written file by file, so a run that is stopped (``max_minutes`` reached, or killed)
    loses nothing: the same command continues where it stopped. A run stopped by the time limit
    adds a row with ``_stopped``.  A real run holds the ID table's lock for the whole run (one writer
    of the shared table at a time, R-ANON-07)."""
    args = (src, dst, mapping_csv, private_csv, patient_regex, keep_colors, dry_run, log, max_minutes)
    if dry_run:
        return _anonymize_folder(*args)
    # the private tables outside the share - checked before the lock, so that a refusal creates nothing
    _check_private_location(Path(dst), Path(mapping_csv),
                            Path(private_csv) if private_csv else Path(mapping_csv).with_name("scans_private.csv"))
    with table_lock(mapping_csv, "alignerseg anonymize"):
        return _anonymize_folder(*args)


def _anonymize_folder(src, dst, mapping_csv, private_csv, patient_regex, keep_colors, dry_run, log,
                      max_minutes) -> list[dict]:
    log = log or (lambda *a, **k: None)
    t_start = time.time()
    stopped = False
    srcs = [Path(x) for x in (src if isinstance(src, (list, tuple)) else [src])]
    dst, mapping_csv = Path(dst), Path(mapping_csv)
    private_csv = Path(private_csv) if private_csv else mapping_csv.with_name("scans_private.csv")
    _check_private_location(dst, mapping_csv, private_csv)
    mapping = _read_csv(mapping_csv)
    private = _read_csv(private_csv)
    anchors = read_anchors(mapping)              # before anything is written: a broken table stops here
    if not dry_run:
        dst.mkdir(parents=True, exist_ok=True)

    id_of = {}                                   # norm(case) -> anon_id (scans and CBCT alike)
    for r in mapping:
        if r.get("case") and r.get("anon_id") and r.get("jaw") != ANCHOR_TAG:
            id_of.setdefault(norm_key(r["case"]), r["anon_id"])
    used = {r["anon_id"] for r in mapping if r.get("anon_id")} | {r["anon_id"] for r in private}
    by_sha = {r["sha256"]: r for r in private if r.get("sha256")}
    by_quick = {r["quick"]: r for r in private if r.get("quick")}
    legacy_sha = {r["sha256"]: r for r in mapping if r.get("sha256") and r.get("jaw", "").lower()
                  in ("upper", "lower") and r["sha256"] not in by_sha}
    # visits already numbered: (anon_id, session key) -> visit; tags, days and jaws per visit
    visit_of, tags_used, visit_day, visit_jaws = {}, {}, {}, {}
    for r in private:
        a, v = r["anon_id"], int(r.get("visit") or 1)
        if r.get("visit_key"):
            visit_of[(a, r["visit_key"])] = v
        tags_used.setdefault(a, set()).add(r.get("tag", ""))
        if r.get("scan_date"):
            visit_day[(a, v)] = r["scan_date"]
        jaw = "upper" if r.get("tag", "").startswith("upper") else "lower" if r.get("tag", "").startswith("lower") else ""
        if jaw:
            visit_jaws.setdefault((a, v), set()).add(jaw)

    scans = [s for one in srcs for s in discover_scans(one, patient_regex, log=log)]
    in_manifest = {r["file"] for r in _read_csv(dst / "manifest.csv") if r.get("file")}
    now = dt.datetime.now().isoformat(timespec="seconds")
    rows, map_rows, priv_rows = [], [], []
    fatal: AnchorStop | None = None

    def anchor_of(anon: str, day: str = "") -> dt.date | None:
        """The patient's anchor; one is set (once) when the patient has none and a dated scan is known: the
        earliest scan date known for the patient - for a new patient, the scan being registered.  The row is
        written before anything that counts from it."""
        if anon in anchors:
            return anchors[anon]
        known = [_iso_day(day)] + [_iso_day(p.get("scan_date")) for p in private + priv_rows
                                   if p.get("anon_id") == anon]
        known = [d for d in known if d is not None]
        if not known:
            return None
        day0 = min(known)
        try:
            held = held_anchor(mapping_csv, anon)  # set since this run read the table: adopted, not doubled
            if held is not None:
                anchors[anon] = held
                return held
            _append_csv(mapping_csv, MAPPING_FIELDS, [anchor_row(anon, day0, "alignerseg anonymize: the earliest "
                                                                 "scan date of the patient it knew", now)],
                        key=("anon_id", "jaw"))
            check_written(_read_csv(mapping_csv), anon, day0)
        except AnonymizeError as exc:
            with contextlib.suppress(AnonymizeError):
                held = held_anchor(mapping_csv, anon)
                if held is not None:
                    anchors[anon] = held       # the manifest of the files done counts from the table's anchor
            raise AnchorStop(str(exc)) from None
        anchors[anon] = day0
        return day0

    # ---- group by patient. Names that share an exact scan time (to the second) are one session
    # exported under two spellings (Ivanenko / Іваненко): one patient.
    kept = []
    for s in scans:
        if _SKIP.search(s.stem):
            rows.append({"anon_id": "", "tag": "", "file": "", "warnings": "skipped: not a jaw scan "
                         "(bite / buccal / gingiva mask)"})
            log(f"[skip] {s.source}: bite / buccal / gingiva mask")
            continue
        kept.append(s)
    root: dict[str, str] = {}

    def find(k):
        while root.get(k, k) != k:
            k = root[k]
        return k

    ts_owner: dict[str, str] = {}
    for s in kept:
        k = norm_key(s.patient)
        root.setdefault(k, k)
        if s.date and len(s.time) == 6:
            ts = f"{s.date:%Y%m%d}{s.time}"
            if ts in ts_owner and find(ts_owner[ts]) != find(k):
                a, b = sorted((find(ts_owner[ts]), find(k)))
                root[b] = a
                log(f"[merge] '{ts_owner[ts]}' and '{k}': the same scan session {ts} -> one patient")
            ts_owner.setdefault(ts, k)
    by_patient: dict[str, list[ScanFile]] = {}
    members: dict[str, set] = {}
    for s in kept:
        k = norm_key(s.patient)
        by_patient.setdefault(find(k), []).append(s)
        members.setdefault(find(k), set()).add(k)

    for pkey, files in sorted(by_patient.items()):
        if stopped or fatal:
            break
        # the ID: same patient key, a CBCT case of that name, or an ID from the first tool version
        anon = next((id_of[m] for m in sorted(members[pkey]) if m in id_of), None)
        how = "known patient" if anon else ""
        initials = all(_INITIALS.match(s.patient.strip()) for s in files)
        if anon is None:
            for s in files:
                hit = by_quick.get(s.quick_key())
                if hit is None and (legacy_sha or (by_sha and not by_quick)):
                    hit = by_sha.get(s.hash()) or legacy_sha.get(s.hash())
                if hit is not None:
                    anon, how = hit["anon_id"], "same file as before"
                    break
                lk = norm_key(s.legacy_key)
                if lk in id_of:
                    anon, how = id_of[lk], "case key of the first version"
                    break
        if anon is None:
            anon, how = new_id(used), "new ID"
        for m in members[pkey]:
            id_of[m] = anon
        tags = tags_used.setdefault(anon, set())

        def skey(s: ScanFile) -> str:      # one scan session: the same scan time, or the same folder
            return f"s:{s.date:%Y%m%d}{s.time}" if s.date else f"f:{norm_key(s.context)}"

        files.sort(key=lambda s: (s.date or dt.date(9999, 1, 1), s.time, s.context, s.stem))
        # the same scan exported twice in different formats (UpperJaw.stl + UpperJaw.ply) in one
        # folder: keep one. (Copies with the same name in two folders are compared by content.)
        pref = {".ply": 0, ".stl": 1, ".obj": 2, ".off": 3}
        same: dict[tuple, list[ScanFile]] = {}
        for s in files:
            same.setdefault((s.root, s.context, s.stem.lower()), []).append(s)
        dropped = set()
        for group in same.values():
            if len(group) > 1 and len({s.ext for s in group}) > 1:
                group.sort(key=lambda s: pref.get(s.ext, 9))
                for s in group[1:]:
                    dropped.add(id(s))
                    rows.append({"anon_id": "", "tag": "", "file": "",
                                 "warnings": f"same scan also exported as {group[0].ext}: skipped the {s.ext}"})
                    log(f"[skip] {s.source}: same scan also exported as {group[0].ext}")
        files = [s for s in files if id(s) not in dropped]
        next_visit = max([v for (a, _), v in visit_of.items() if a == anon] + [0]) + 1
        unknown_n = sum(1 for t in tags if t.startswith("unknown"))
        known, dups, fresh, seen_q = [], [], [], {}
        for s in files:
            q = s.quick_key()
            prev = by_quick.get(q)
            if prev is None and by_sha and not by_quick:   # tables of a version without fingerprints
                prev = by_sha.get(s.hash())
            if prev is not None:
                known.append((s, prev))
            elif q in seen_q:
                dups.append(s)                              # same content twice in this export
            else:
                seen_q[q] = s
                fresh.append(s)

        for s, prev in known:                               # anonymised before: same ID, tag, visit
            tag, visit, out_name = prev["tag"], int(prev.get("visit") or 1), prev["file"]
            row = {"anon_id": prev["anon_id"], "tag": tag, "jaw": s.jaw or "", "visit": visit,
                   "file": out_name, "_date": prev.get("scan_date", ""), "_initials": initials}
            if dry_run or ((dst / out_name).exists() and out_name in in_manifest):
                log(f"[known] {s.source} -> {out_name}")
                rows.append({**row, "warnings": "already anonymised", "_known": True})
                continue
            if (dst / out_name).exists():                   # written by a run that was stopped
                out = load_mesh(dst / out_name)
                st = scan_stats(out.vertices, out.faces)
                rows.append(_with_stats(row, st, stats_warnings(st), out.colors is not None))
                continue
            mesh = s.read_mesh()                            # a new output folder: write it again
            V, _, unit_warn = _units_check(mesh.vertices)
            _save_atomic(dst / out_name, V, mesh.faces, colors=mesh.colors if keep_colors else None)
            st = scan_stats(V, mesh.faces)
            rows.append(_with_stats(row, st, [w for w in [unit_warn] if w] + stats_warnings(st),
                                    keep_colors and mesh.colors is not None))

        # new files, session by session; a session joins an earlier visit of the same day when
        # it adds the other jaw (lower at 09:34, upper at 15:07), else it is a visit of its own
        sessions: dict[str, list[ScanFile]] = {}
        for s in fresh:
            sessions.setdefault(skey(s), []).append(s)
        for key, sfiles in sessions.items():
            if not dry_run and max_minutes is not None and (time.time() - t_start) / 60 > max_minutes:
                stopped = True
                break
            day = sfiles[0].date.isoformat() if sfiles[0].date else ""
            jaws = {s.jaw for s in sfiles if s.jaw}
            visit = visit_of.get((anon, key))
            if visit is None and day:
                same_day = [v for (a, v), d in visit_day.items() if a == anon and d == day]
                for v in sorted(same_day, reverse=True):
                    if not (visit_jaws.get((anon, v), set()) & jaws):
                        visit = v
                        break
            if visit is None:
                visit = next_visit
                next_visit += 1
            visit_of[(anon, key)] = visit
            if day:
                visit_day[(anon, visit)] = day
            for s in sfiles:
                fv = visit
                if s.jaw is None:
                    unknown_n += 1
                tag = _tag(s.jaw, fv, unknown_n)
                warnings = list(s.warnings)
                while tag in tags:                  # the same jaw twice in one session: a rescan
                    warnings.append(f"second {s.jaw or 'unknown'} scan of this session: kept as a separate visit")
                    fv = next_visit
                    next_visit += 1
                    tag = _tag(s.jaw, fv, unknown_n)
                    if day:
                        visit_day[(anon, fv)] = day
                tags.add(tag)
                if s.jaw:
                    visit_jaws.setdefault((anon, fv), set()).add(s.jaw)
                out_name = f"{anon}_{tag}.ply"
                if s.jaw is None:
                    warnings.append("jaw not recognised from the file name")
                row = {"anon_id": anon, "tag": tag, "jaw": s.jaw or "", "visit": fv, "file": out_name,
                       "_date": day, "_initials": initials}
                if dry_run:
                    log(f"[plan] {s.source} -> {out_name}  (patient '{s.patient}', "
                        f"{s.date or 'no date'}; {how})")
                    rows.append({**row, "warnings": "; ".join(warnings)})
                    by_quick[s.quick_key()] = {"anon_id": anon, "tag": tag, "visit": fv, "file": out_name,
                                               "scan_date": day, "_dry": True}
                    continue
                try:
                    mesh = s.read_mesh()
                    sha = s.sha256
                except Exception as exc:  # noqa: BLE001 - one bad export must not stop the batch
                    log(f"[error] {s.source}: {exc}")
                    rows.append({"anon_id": "", "tag": "", "file": "",
                                 "warnings": f"error: {type(exc).__name__}"})
                    tags.discard(tag)
                    continue
                V, _, unit_warn = _units_check(mesh.vertices)
                if unit_warn:
                    warnings.append(unit_warn)
                st = scan_stats(V, mesh.faces)
                warnings += stats_warnings(st)
                try:
                    anchor_of(anon, day)                # the first dated scan of a new patient sets it - before
                except AnchorStop as exc:               # the file: a stop leaves nothing of this scan
                    log(f"[stop] {exc}")
                    fatal = exc
                    tags.discard(tag)
                    break
                _save_atomic(dst / out_name, V, mesh.faces, colors=mesh.colors if keep_colors else None)
                log(f"[ok] {s.source} -> {out_name}  ({how})")
                rows.append(_with_stats(row, st, warnings, keep_colors and mesh.colors is not None))
                map_rows.append({"anon_id": anon, "jaw": tag, "case": s.patient, "source": s.source,
                                 "sha256": sha, "anonymized_at": now})
                priv_rows.append({"anon_id": anon, "tag": tag, "file": out_name, "case": s.patient,
                                  "visit": fv, "visit_key": key, "scan_date": day,
                                  "scan_time": s.time, "source": s.source, "sha256": sha,
                                  "anonymized_at": now, "quick": s.quick_key()})
                _append_csv(mapping_csv, MAPPING_FIELDS, map_rows[-1:])     # file by file: a stopped
                _append_csv(private_csv, PRIVATE_FIELDS, priv_rows[-1:])    # run loses nothing
                by_sha[sha] = priv_rows[-1]
                by_quick[priv_rows[-1]["quick"]] = priv_rows[-1]
            if fatal:
                break

        for s in dups:                                      # after the original was written
            prev = by_quick.get(s.quick_key())
            if prev is None:
                continue                                    # the original failed to load
            log(f"[same] {s.source} = {prev['file']}")
            rows.append({"anon_id": prev["anon_id"], "tag": prev["tag"], "jaw": s.jaw or "",
                         "visit": int(prev.get("visit") or 1), "file": prev["file"],
                         "_date": prev.get("scan_date", ""), "_initials": initials, "_known": True,
                         "warnings": "duplicate file (same content as another scan of this export)"})

    if dry_run:
        return rows
    # the files done keep their manifest rows; after a stop nothing sets an anchor any more
    _write_manifest(dst / "manifest.csv", rows, _read_csv(private_csv), anchors.get if fatal else anchor_of)
    if fatal:
        raise fatal
    if stopped:
        rows.append({"file": "", "warnings": "", "_stopped": True})
        log(f"[stop] time limit of {max_minutes} min reached: run the same command again to continue")
    return rows


def _with_stats(row: dict, st: dict, warnings: list[str], colors: bool) -> dict:
    return {**row, "n_vertices": st["n_vertices"], "n_faces": st["n_faces"],
            "size_mm": round(float(np.linalg.norm(st["extent"])), 1),
            "extent_mm": "x".join(f"{x:.0f}" for x in st["extent"]),
            "area_cm2": round(st["area_mm2"] / 100.0, 1), "edge_mm": round(st["edge_mm"], 3),
            "pieces": st["pieces"], "border_loops": st["border_loops"],
            "closed": "yes" if st["closed"] else "", "colors": "yes" if colors else "",
            "warnings": "; ".join(warnings)}


def _write_manifest(path: Path, rows: list[dict], private: list[dict], anchor_of) -> None:
    """Merge this run into the shareable manifest; days from each patient's anchor (``anchor_of``), for every
    row: an earlier manifest's days (``days_from_first_scan``) are never kept, they counted from another day."""
    old = {r["file"]: r for r in _read_csv(path) if r.get("file")}
    for r in rows:
        if not r.get("file"):
            continue
        if r.get("_known") and r["file"] in old:
            continue                                   # keep the quality columns of the first run
        old[r["file"]] = {k: v for k, v in r.items() if not k.startswith("_")}
    date_of_file = {p["file"]: _iso_day(p.get("scan_date")) for p in private if p.get("file")}
    for f, r in old.items():
        d = date_of_file.get(f)
        a = anchor_of(r.get("anon_id", "")) if d is not None else None
        r["days_from_anchor"] = (d - a).days if d is not None and a is not None else ""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(old.values(), key=lambda r: (r.get("anon_id", ""), int(r.get("visit") or 1),
                                                        r.get("tag", ""))))


def summarize(rows: list[dict]) -> dict:
    """Counts for the console: scans, patients, patients with several visits, and how many of
    those span 90+ days between their first and last scan (likely before / after treatment)."""
    rows = [r for r in rows if not r.get("_stopped")]
    seen, done = set(), []
    for r in rows:                     # a file met twice (same content in two folders) counts once
        if r.get("file") and r["file"] not in seen:
            seen.add(r["file"])
            done.append(r)
    pats = {r["anon_id"] for r in done}
    visits, dates = {}, {}
    for r in done:
        visits.setdefault(r["anon_id"], set()).add(int(r.get("visit") or 1))
        if r.get("_date"):
            dates.setdefault(r["anon_id"], set()).add(r["_date"])
    spans = []
    for a, ds in dates.items():
        if len(ds) > 1:
            d = sorted(dt.date.fromisoformat(x) for x in ds)
            spans.append((d[-1] - d[0]).days)
    return {"scans": len(done), "patients": len(pats),
            "patients_with_2plus_visits": sum(1 for v in visits.values() if len(v) > 1),
            "pairs_90_days_plus": sum(1 for x in spans if x >= 90),
            "median_span_days": int(np.median(spans)) if spans else 0,
            "upper": sum(1 for r in done if r.get("jaw") == "upper"),
            "lower": sum(1 for r in done if r.get("jaw") == "lower"),
            "jaw_unknown": sum(1 for r in done if not r.get("jaw")),
            "initials_only": len({r["anon_id"] for r in done if r.get("_initials")}),
            "skipped": len([r for r in rows if not r.get("file")]),
            "with_warnings": len([r for r in done if r.get("warnings")
                                  and r["warnings"] not in ("already anonymised",)])}
