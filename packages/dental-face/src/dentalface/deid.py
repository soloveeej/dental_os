"""Clinic-side registration of a face scan: the shared ID table and the anchor date (``dentalface import --ids``;
the platform's brief 4.4; R-ANON-07).

This is dental-face's copy of the rules every tool that writes the clinic's shared ID table keeps
(``dentalct.anchor``, ``alignerseg.anonymize``, ``dentalceph.deid``, ``photoanalysis.deid``; the packages exchange
files only, docs/architecture.md). The repository test ``tests/test_anchor_contract.py`` holds the copies to the same
results.

**A face scan is not de-identified by this import and cannot be**: a face is the person. The import gives the scan
the patient's pseudonym and keeps nothing of the file but its geometry (scan.py) - and what it writes still never
leaves the clinic computer (PLT-SEC-03 of the platform): the folder it writes into is the clinic's own, no share
folder, and no pod, chat or server ever receives it.

* ID: random 8 characters A-Z and 0-9 (at least one letter). One row of ``ids.csv`` per imported scan (``jaw`` =
  ``face``, ``face2`` ...; the case - the clinic's name of it, often a card number - in ``case``; ``sha256`` of the
  surface written). A case takes the ID that a case of the same name already has in the table (any modality: scans,
  CBCT, cephalograms, photos; names compared without case, spaces, separators and NFC / NFD differences); otherwise
  a new one - said in the run's answer (``new_id``), because a mistyped name would get one too.
* A scan the tables already hold - the file by its sha256 in ``faces_private.csv``, its surface by the sha256 of its
  face row in ``ids.csv`` - is not imported again, and a second run changes nothing. It answers "already imported"
  only when that import is this case's, the folder given holds it and what is said now is what was said then (the
  day, the state, the source, the calibration declaration). Otherwise it stops and says what does not agree: the
  scan registered under another case's ID (one scan is one patient's: a mistyped name, a wrong file, or the earlier
  import was the mistake - the tool does not guess which), the two tables not holding one and the same import, the
  folder not holding the scan, or the scan imported with other words than these.
* The day. A mesh file holds no date, so the person says the day the scan was taken (``--date YYYY-MM-DD``); it
  counts from the patient's anchor - ``days_from_anchor`` in ``face_scan.json`` and in ``manifest_face.csv``. No date
  is written beside the scan: the anchor date stays in ``ids.csv``, the scan's day in ``faces_private.csv`` next to
  it. A patient without an anchor gets one - the earliest face scan day this tool knows of that patient - appended to
  the table before anything counts from it. Without a day the scan has no days and sets no anchor.
* One run at a time writes the table: ``ids.csv.lock`` next to it for the whole run. An anchor another tool set since
  the run read the table is adopted; a race for the anchor, or a table whose anchors cannot be trusted any more, stops
  the run and nothing of the scan is left.
* A run that is refused, or fails, leaves nothing: the scan is written first, into a folder that was not there, and
  only then the table (the patient's anchor, the scan's row); a scan that could not be registered is taken away
  again, and so is a folder the run made for a first table. A table is read as it is written: UTF-8, its first line
  its header, a new row on a line of its own even when the last line was left without its end.
* Messages and outputs name no file, no folder of the machine and no case name (in the clinic they carry patients'
  names and card numbers).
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
import shutil
import string
import unicodedata
from pathlib import Path

from . import scan

TOOL = "dentalface import"
ANCHOR_TAG = "anchor"
ANCHOR_FIELD = "anchor_date"
MAPPING_FIELDS = ["anon_id", "jaw", "case", "source", "sha256", "anonymized_at", ANCHOR_FIELD]
PRIVATE_FIELDS = ["anon_id", "tag", "folder", "status", "case", "source", "sha256", "scan_date", "anonymized_at"]
MANIFEST_FIELDS = ["anon_id", "tag", "folder", "state", "source_class", "days_from_anchor", "sha256"]
MANIFEST = "manifest_face.csv"
PRIVATE = "faces_private.csv"
TAG_RE = re.compile(r"^face([2-9]|[1-9][0-9]+)?$")
MAX_SCANS = 999                 # a tag is a study id: one number of at most three digits (scan.identifier_like)
_ALPHABET = string.ascii_uppercase + string.digits


class DeidError(RuntimeError):
    """The import was not done: ``code`` is a machine code; the message names no file and no patient."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# the refusals over the ID table itself: their messages are this module's own words on what to do with the table
TABLE_CODES = ("anchor_table", "anchor_race", "table_locked", "table_header", "case_with_several_ids",
               "private_inside_dst", "file_inside_dst", "date_far_from_anchor", "date_in_future", "too_many_scans",
               "scan_of_another_case", "tables_disagree", "scan_not_in_folder", "imported_differently",
               "table_encoding", "out_not_a_folder", "folder_exists", "not_written")
# what a second run of a scan must say again, as the folder's document holds it; the day is compared on its own
SAID_AGAIN = (("state", "state"), ("source", "source"), ("scale", "calibration declaration"))
# the columns without which a table's rows cannot be read at all (a legacy ID table may lack `anchor_date`: it is
# added once, as every tool does)
REQUIRED_COLUMNS = {"ids": ("anon_id", "jaw", "case"), "private": ("anon_id", "sha256", "status")}


# ------------------------------------------------------------------------------- the anchor (R-ANON-07)
def iso_day(text) -> dt.date | None:
    """A date written ``YYYY-MM-DD``; None otherwise."""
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
        anon, day = str(r.get("anon_id") or "").strip(), iso_day(value)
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
    made, d = [], lock.parent                       # the folders this run makes for a first table, deepest first
    while not d.exists():
        made.append(d)
        d = d.parent
    lock.parent.mkdir(parents=True, exist_ok=True)

    def tidy():                                     # a run that wrote no table leaves no folder of its own behind
        for d in made:
            with contextlib.suppress(OSError):
                d.rmdir()                           # only an empty one goes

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
        tidy()
        raise
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            if token in lock.read_text(encoding="utf-8"):
                lock.unlink()
        tidy()


def days_from(anchor: dt.date | None, day: dt.date | None) -> int | None:
    """Whole days from the anchor to the scan (negative before the anchor); None without either."""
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
    write Cyrillic decomposed) - as the other modules compare them."""
    return re.sub(r"[\s_\-\.]+", "", unicodedata.normalize("NFC", str(s))).strip().casefold()


def _tag(n: int) -> str:
    return "face" if n <= 1 else f"face{n}"


def _tag_number(tag: str) -> int:
    m = TAG_RE.match(tag or "")
    return (int(m.group(1)) if m.group(1) else 1) if m else 0


def _read_csv(path: Path | None) -> list[dict]:
    """``utf-8-sig``: Excel saves "CSV UTF-8" with a BOM."""
    if path is None or not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def table_header(path) -> list[str] | None:
    """The first line of a CSV table as its header; None when the file is missing or empty."""
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        return None
    with open(p, newline="", encoding="utf-8-sig") as fh:
        return next(csv.reader(fh), None) or []


def check_tables(ids_csv: Path, private_csv: Path) -> None:
    """Both tables are tables this tool can read. A first line that is not the header - a table saved by a
    spreadsheet with another separator («;») or encoding, or another file altogether - makes every row unreadable:
    the case would not be found and would get a second ID, and the rows appended would not fit the table. Checked
    before the lock, so a refused run creates nothing."""
    for path, need in ((ids_csv, REQUIRED_COLUMNS["ids"]), (private_csv, REQUIRED_COLUMNS["private"])):
        try:
            header = table_header(path)
            _read_csv(path)                         # the whole of it, not its first line alone
            if Path(path).exists() and b"\0" in Path(path).read_bytes():
                raise UnicodeError                  # text has no such character: another encoding, or no text
        except UnicodeError:
            raise DeidError("table_encoding", "a table is not UTF-8 text - was it saved by a spreadsheet in another "
                                              "encoding? Save it as CSV UTF-8 (nothing was written)") from None
        except csv.Error:
            header = []                             # no CSV at all: not a table of ours
        if header is not None and any(f not in header for f in need):
            raise DeidError("table_header", "a table's first line is not its header (the ID table: anon_id, jaw, "
                                            "case, ...; the private table: anon_id, sha256, status, ...) - was it "
                                            "saved with another separator or encoding? Fix the table by hand "
                                            "(nothing was written)")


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
    open_line = bool(header) and _last_byte(path) not in (b"\n", b"\r")
    with open(path, "a", newline="", encoding="utf-8") as fh:
        if open_line:               # the last line was left without its end (a table saved by an editor): a row
            fh.write("\r\n")        # appended as it is would join that line and spoil both
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if not header:
            w.writeheader()
        w.writerows(rows)


def _last_byte(path: Path) -> bytes:
    with open(path, "rb") as fh:
        fh.seek(-1, os.SEEK_END)
        return fh.read(1)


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


def check_locations(file: Path, dst: Path, ids_csv: Path, private_csv: Path) -> None:
    """The clinic's tables outside the folder of imported scans, the file to import outside it too (before the lock:
    a refused run creates nothing)."""
    for p in (ids_csv, private_csv):
        if _is_inside(p, dst):
            raise DeidError("private_inside_dst", "the ID table and the private table must lie outside the folder of "
                                                  "imported scans")
    if _is_inside(file, dst):
        raise DeidError("file_inside_dst", "the file to import lies inside the folder of imported scans")
    if dst.exists() and not dst.is_dir():
        raise DeidError("out_not_a_folder", "the folder of imported scans given is a file, not a folder")


# ------------------------------------------------------------------------------------------------- the import
def _check_span(anchor: dt.date | None, day: dt.date | None) -> None:
    """A day further from the patient's anchor than the result may hold is a mistyped day."""
    days = days_from(anchor, day)
    if days is not None and abs(days) > scan.DAYS_SPAN:
        raise DeidError("date_far_from_anchor", "the day lies more than a century from the patient's anchor date: "
                                                "check the day (nothing was written)")


def read_export(file) -> bytes:
    """The bytes of the scan file as the scanner's software exported it."""
    try:
        return Path(file).read_bytes()
    except OSError:
        raise DeidError("file_not_read", "the scan file could not be read") from None


def read_manifest(dst: Path) -> dict[str, dict]:
    return {r["folder"]: r for r in _read_csv(Path(dst) / MANIFEST) if r.get("folder")}


def _write_manifest(dst: Path, rows: dict[str, dict]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=MANIFEST_FIELDS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for name in sorted(rows):
        w.writerow(rows[name])
    _write_atomic(Path(dst) / MANIFEST, buf.getvalue().encode("utf-8"))


def _same_case(anon: str, name: str, mine: str | None, case: str) -> bool:
    """Is an import made under `anon` for the case then named `name` an import of the case asked now? The ID table
    decides when it gives this case's name an ID (`mine`); the name itself when it gives none."""
    return anon == mine if mine is not None else norm_key(name) == norm_key(case)


def _label(anon: str, tag: str) -> str:
    """`<ID>_<tag>` of an import, for a message - only when both are identifiers of this package's own form: a
    message carries no other text of a table (a table edited by hand may hold anything)."""
    return f"{anon}_{tag}" if scan.PSEUDONYM.fullmatch(anon) and TAG_RE.match(tag) else "see the tables"


def held_import(dst: Path, mapping: list[dict], private: list[dict], anchors: dict, *, mine: str | None, case: str,
                sha: str, doc: dict, scan_day: dt.date | None) -> dict | None:
    """What the tables and the folder already hold of this scan (module docstring): None when it is new to them, the
    answer of a scan imported before, or a refusal naming what does not agree. `sha`: of the file; `doc`: the scan
    as it would be imported now. Nothing is written here."""
    surface = doc["surface"]["sha256"]
    files = [r for r in private if r.get("status") == "imported" and r.get("sha256") == sha]
    rows = [r for r in mapping if TAG_RE.match(r.get("jaw") or "") and r.get("sha256") == surface]
    if not files and not rows:
        return None
    known = [(r.get("anon_id") or "", r.get("tag") or "", r.get("case") or "") for r in files] + \
            [(r.get("anon_id") or "", r["jaw"], r.get("case") or "") for r in rows]
    other = next(((a, t) for a, t, name in known if not _same_case(a, name, mine, case)), None)
    if other is not None:
        raise DeidError("scan_of_another_case",
                        f"this scan is already registered under another case's ID ({_label(*other)}): one scan "
                        "is one patient's - check the case's name and the file; if the earlier import was the "
                        "mistake, fix the tables by hand (nothing was written)")
    tags = {t for _, t, _ in known}
    if mine is None or not rows or len(tags) != 1:
        raise DeidError("tables_disagree",
                        "the ID table and the private table do not hold one and the same import of this scan (a "
                        "row of it is in one and not in the other, or it is held under two tags): are these the "
                        "tables it was registered in? Fix the tables by hand (nothing was written)")
    tag = next(iter(tags))
    folder = f"{mine}_{tag}"
    try:
        held, _ = scan.load(Path(dst) / folder)
    except scan.ImportRefused:
        held = None
    if held is None or (held["case_id"], held["study_id"], held["surface"]["sha256"]) != (mine, tag, surface):
        raise DeidError("scan_not_in_folder",
                        f"the ID table holds this scan as imported ({folder}), the folder given does not hold it: "
                        "was it imported into another folder? (nothing was written)")
    said = [word for key, word in SAID_AGAIN if held[key] != doc[key]]
    days = held["days_from_anchor"]
    if files:                                    # the day as it was said then
        same_day = all(iso_day(r.get("scan_date")) == scan_day for r in files)
    elif scan_day is None:                       # no row of the file: the days the folder holds
        same_day = days is None
    else:
        same_day = days is not None and days_from(anchors.get(mine), scan_day) == days
    if not same_day:
        said.insert(0, "day")
    if said:
        raise DeidError("imported_differently",
                        f"this scan was imported before ({folder}) with another {', '.join(said)}: a second run "
                        "changes nothing (nothing was written)")
    return {"imported": 0, "already": 1, "anon_id": mine, "new_id": False, "tag": tag, "folder": folder,
            "days_from_anchor": days}


def import_face(file, dst, ids_csv, *, case: str, state: str, source: str, day: str | None = None,
                calibration_declared_by: str | None = None, declared_unit: str | None = None,
                private_csv=None, params=None) -> dict:
    """Import one face scan file of the clinic's case `case` into `dst/<ID>_<tag>/` (module docstring). `day`: the
    day the scan was taken, ``YYYY-MM-DD``, or None. Returns what was done: imported or already (the same scan
    imported before, with the same words), the ID, whether it is a new one, the tag, the folder and the days from
    the anchor."""
    file, dst, ids_csv = Path(file), Path(dst), Path(ids_csv)
    private_csv = Path(private_csv) if private_csv else ids_csv.with_name(PRIVATE)
    if not isinstance(case, str) or not norm_key(case):
        raise DeidError("case", "the clinic's name of the case, as the ID table holds it")
    scan_day = None
    if day is not None:
        scan_day = iso_day(day)
        if scan_day is None:
            raise DeidError("date", "the day the scan was taken as YYYY-MM-DD")
        if scan_day > dt.date.today():
            raise DeidError("date_in_future", "the day the scan was taken lies after today")
    check_locations(file, dst, ids_csv, private_csv)          # before the lock
    check_tables(ids_csv, private_csv)
    with table_lock(ids_csv, TOOL):
        return _import(file, dst, ids_csv, private_csv, case, scan_day, state, source, calibration_declared_by,
                       declared_unit, params)


def _import(file: Path, dst: Path, ids_csv: Path, private_csv: Path, case: str, scan_day: dt.date | None,
            state: str, source: str, declared_by: str | None, unit: str | None, params) -> dict:
    mapping, private = _read_csv(ids_csv), _read_csv(private_csv)
    anchors = read_anchors(mapping)                          # a table that cannot be trusted stops here
    ids = {r["anon_id"] for r in mapping if r.get("case") and r.get("anon_id")
           and norm_key(r["case"]) == norm_key(case)}
    if len(ids) > 1:
        raise DeidError("case_with_several_ids", f"the ID table gives this case's name {len(ids)} different IDs - "
                                                 "fix the table")
    used = {r["anon_id"] for r in mapping + private if r.get("anon_id")}
    raw = read_export(file)
    sha = hashlib.sha256(raw).hexdigest()
    new = not ids
    anon = new_id(used) if new else next(iter(ids))
    tags = {r["jaw"] for r in mapping if r.get("anon_id") == anon and TAG_RE.match(r.get("jaw") or "")} | \
        {r.get("tag", "") for r in private if r.get("anon_id") == anon and r.get("status") == "imported"}
    n = max([_tag_number(t) for t in tags] or [0]) + 1
    tag = _tag(min(n, MAX_SCANS))                # a tag the reader takes; one too many is refused below
    # the scan is read whole before the table is touched: a file the package refuses registers nothing
    try:
        doc, ply = scan.import_scan(raw, state=state, source=source, case_id=anon, study_id=tag,
                                    calibration_declared_by=declared_by, declared_unit=unit, params=params)
    except scan.ImportRefused as e:
        raise DeidError(e.code, e.code) from None      # the reader's code alone: its detail may quote the file
    again = held_import(dst, mapping, private, anchors, mine=None if new else anon, case=case, sha=sha, doc=doc,
                        scan_day=scan_day)
    if again is not None:                        # held already, said again: nothing is written
        return again
    if n > MAX_SCANS:
        raise DeidError("too_many_scans", "this patient has too many face scans for one more tag")
    now = dt.datetime.now().isoformat(timespec="seconds")
    folder = f"{anon}_{tag}"
    if (dst / folder).exists():                  # never written over: the tables do not hold it, so it is not theirs
        raise DeidError("folder_exists",
                        f"a folder of this import's name ({folder}) is already in the folder given and the tables "
                        "do not hold it - a run that was interrupted, or these are not the tables of that folder: "
                        "look at it and take it away by hand (nothing was written)")
    anchor = anchors.get(anon)
    _check_span(anchor, scan_day)                # before anything is written
    day0 = None                                  # the anchor this run is to set
    if anchor is None and scan_day is not None:
        known = [scan_day]
        for r in private:
            if r.get("anon_id") == anon and r.get("status") == "imported" and iso_day(r.get("scan_date")):
                known.append(iso_day(r["scan_date"]))
        anchor = held_anchor(ids_csv, anon)      # set since this run read the table: adopted, never doubled
        if anchor is None:
            anchor = day0 = min(known)
        _check_span(anchor, scan_day)
    days = days_from(anchor, scan_day)
    doc["days_from_anchor"] = days
    scan.check("face_scan.v1.schema.json", doc)
    out_sha = doc["surface"]["sha256"]
    made_dst = not dst.exists()

    def take_away():                             # the scan this run wrote, and the folder it made for it
        shutil.rmtree(dst / folder, ignore_errors=True)
        if made_dst:
            with contextlib.suppress(OSError):
                dst.rmdir()

    try:                                         # the scan first: one that cannot be written registers nothing
        scan.write(dst / folder, doc, ply)
    except OSError:
        take_away()
        raise DeidError("not_written", "the scan could not be written into the folder given (nothing was "
                                       "registered)") from None
    registered = False
    try:
        if day0 is not None:
            _append_csv(ids_csv, MAPPING_FIELDS, [anchor_row(anon, day0, f"{TOOL}: the earliest face scan day it "
                                                             "knew of the patient", now)], key=("anon_id", "jaw"))
            check_written(_read_csv(ids_csv), anon, day0)        # anchor_race: stops the run
        _append_csv(ids_csv, MAPPING_FIELDS, [{"anon_id": anon, "jaw": tag, "case": case, "source": TOOL,
                                               "sha256": out_sha, "anonymized_at": now, ANCHOR_FIELD: ""}],
                    key=("anon_id", "jaw"))
        registered = True
        _append_csv(private_csv, PRIVATE_FIELDS, [{
            "anon_id": anon, "tag": tag, "folder": folder, "status": "imported", "case": case,
            "source": str(file.resolve()), "sha256": sha, "scan_date": scan_day.isoformat() if scan_day else "",
            "anonymized_at": now}], key=("sha256", "status"))
    except BaseException:
        if not registered:                       # not in the ID table: not left in the folder either
            take_away()
        raise
    manifest = read_manifest(dst)
    manifest[folder] = {"anon_id": anon, "tag": tag, "folder": folder, "state": doc["state"],
                        "source_class": doc["source"]["class"], "days_from_anchor": "" if days is None else days,
                        "sha256": out_sha}
    _write_manifest(dst, manifest)
    return {"imported": 1, "already": 0, "anon_id": anon, "new_id": new, "tag": tag, "folder": folder,
            "days_from_anchor": days}
