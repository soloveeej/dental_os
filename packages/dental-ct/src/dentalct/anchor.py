"""The patient's anchor date in the shared ID table (R-ANON-07; the user's decision of 08.11.2026).

Every module that writes the shared ID table ``ids.csv`` (aligner-seg, dental-ct, dental-ceph) counts a study's
days from one date per patient, so that the interval between a scan and a CBCT is right whichever module wrote them
and in whatever order the archives arrive (scans from Drive or the NAS, discs, Sidexis):

* the anchor is one row of the ID table per patient: ``jaw`` = ``anchor``, the date in ``anchor_date`` (ISO
  ``YYYY-MM-DD``), ``anonymized_at`` when it was set and ``source`` which tool set it; no case, no file, no sha256;
* it is set once - by the first tool that needs the days of a patient who has none and knows a dated study of that
  patient: the earliest study date that tool knows (for a new patient, the date of its first registered dated
  study) - and never changes.  A study found later that is older than the anchor gets negative days;
* ``days_from_anchor`` = the study's date - the anchor, in whole days; without a date (or an anchor), no days;
* an anchor row without a readable date or patient ID, two anchor rows of one patient with different dates, or an
  anchor date on a row that is not an anchor row stop every tool (``AnchorError``): no day could be trusted;
* one run at a time writes the table: each tool holds ``<table>.lock`` next to it for its whole run (``table_lock``;
  a second run stops instead of setting a second anchor), and after appending an anchor it reads the table again
  and stops if the table holds another one (``check_written``) - the review's S2.

Each package keeps its own copy of these rules (the packages exchange files only, docs/architecture.md); the
repository test ``tests/test_anchor_contract.py`` holds the copies to the same results.  The anchor date is a study
date: it stays in the ID table, in the clinic, and no output carries it.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import os
import re
import secrets
from pathlib import Path

ANCHOR_TAG = "anchor"
ANCHOR_FIELD = "anchor_date"
MAPPING_FIELDS = ["anon_id", "jaw", "case", "source", "sha256", "anonymized_at", ANCHOR_FIELD]
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DA = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


class AnchorError(RuntimeError):
    """The ID table's anchors cannot be trusted; the text names no patient data (pseudonyms only)."""


def iso_day(text) -> dt.date | None:
    """A date written ``YYYY-MM-DD`` (the anchor, aligner-seg's scan dates); None otherwise."""
    m = _ISO.match(str(text or "").strip())
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def study_day(text) -> dt.date | None:
    """A study date as DICOM writes it (``YYYYMMDD``, DA) or as ISO; None when it does not read as a date."""
    s = str(text or "").strip()
    m = _DA.match(s[:8]) if len(s) >= 8 and s[:8].isdigit() else None  # numeric: the date's eight digits
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return iso_day(s)


def read_anchors(rows) -> dict[str, dt.date]:
    """``{anon_id: anchor date}`` of the ID table's rows; a table whose anchors cannot be trusted raises."""
    out: dict[str, dt.date] = {}
    for r in rows:
        jaw = str(r.get("jaw") or "").strip()
        value = str(r.get(ANCHOR_FIELD) or "").strip()
        if jaw != ANCHOR_TAG:
            if value:
                raise AnchorError("the ID table has an anchor date on a row that is not an anchor row: fix the table "
                                  "by hand (nothing was written)")
            continue
        anon = str(r.get("anon_id") or "").strip()
        day = iso_day(value)
        if not anon or day is None:
            raise AnchorError("the ID table has an anchor row without a patient ID or without a readable date "
                              "(YYYY-MM-DD): fix the table by hand (nothing was written)")
        if anon in out and out[anon] != day:
            raise AnchorError(f"the ID table has two different anchor dates for {anon}: every module would count "
                              "this patient's days from another day - fix the table by hand (nothing was written)")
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
    except AnchorError:
        raise AnchorError(f"the ID table now holds two anchors for {anon} (a run at the same time?): fix the table by "
                          "hand - nothing more of this run counts from either") from None
    if held != day:
        raise AnchorError(f"another run set the anchor of {anon} at the same time: nothing more of this run counts "
                          "from it - run again (one run at a time)")


def held_anchor(path: Path, anon: str) -> dt.date | None:
    """The patient's anchor as the table holds it right now (another tool may have set it since this run read the
    table): read just before appending one, so that an anchor is adopted instead of written twice."""
    path = Path(path)
    if not path.is_file():
        return None
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    try:
        return read_anchors(rows).get(anon)
    except AnchorError:
        raise AnchorError("the ID table changed during this run and its anchors cannot be trusted any more (a run at "
                          "the same time?): fix the table by hand - nothing more of this run counts from it") from None


LOCK_SUFFIX = ".lock"


def real_path(path) -> Path:
    """The table's own path: a symbolic link to it is followed, so that a rewrite replaces the table, not the link."""
    p = Path(path)
    return p.resolve() if p.is_symlink() else p


@contextlib.contextmanager
def table_lock(mapping_csv, tool: str):
    """Hold ``<table>.lock`` next to the ID table for a whole run: two runs at once could each set an anchor (or a
    new ID) for the same patient.  The lock holds the tool, its process and a token of its own, never a patient;
    it is removed only while it is still this run's (a lock deleted by hand and taken by another run stays)."""
    p = real_path(mapping_csv)
    lock = p.with_name(p.name + LOCK_SUFFIX)
    if not lock.parent.is_dir():
        lock.parent.mkdir(parents=True, exist_ok=True)          # a first table: the run makes its folder anyway
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise AnchorError(f"another run is writing the ID table ({lock.name} next to it): wait until it ends - if none "
                          f"is running (one was killed), delete {lock.name}") from None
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
    """Whole days from the anchor to the study (negative before the anchor); None without either."""
    if anchor is None or day is None:
        return None
    return (day - anchor).days


def earliest(days) -> dt.date | None:
    known = [d for d in days if d is not None]
    return min(known) if known else None


def table_header(path: Path) -> list[str] | None:
    """The header of a CSV table, or None when the file is missing or empty."""
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        return None
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return next(csv.reader(fh), None)


def add_columns(path: Path, fields: list[str]) -> list[str]:
    """Add the columns of ``fields`` a table lacks at its end (a column added by a newer version), rewriting the
    file once through a temporary file; returns the header now in force.  A missing file is left alone; a symbolic
    link is followed (the table it points to is rewritten, the link stays)."""
    path = real_path(path)
    header = table_header(path)
    if header is None:
        return list(fields)
    missing = [f for f in fields if f not in header]
    if not missing:
        return header
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    new = header + missing
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=new, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)
    return new
