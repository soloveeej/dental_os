"""``dentalct migrate``: files of earlier versions rewritten to the current format, in the clinic.

Now: the anonymiser's volume sidecars ``ct_volume.v1`` and ``manifest_cbct.csv`` with ``days_from_first_cbct``
(days since the patient's first CBCT) become ``ct_volume.v2`` and ``days_from_anchor`` (days from the patient's
anchor date in the shared ID table, R-ANON-07, the user's decision of 08.11.2026):

* the days are counted again from the study dates of the private table (``cbct_private.csv``) and the anchors of
  the ID table; a CBCT patient without an anchor gets one here, as the anonymiser would set it (the earliest CBCT
  date of the patient in the private table, ``anchor.py``), and it never moves afterwards;
* the patient block (sex, age, its source and ``age_status``, new in v2) is read again from the export the private
  table names, with this version's rules, when the export is still there and holds the same files (sha256 of the
  series): versions before 0.2.0.dev5 neither noted an unreadable header age nor read ages such as ``15 years``.
  Without the export: a sidecar with an age keeps it (``known``); one without an age is ``unreadable`` when the
  anonymiser's manifest row says so, ``unknown`` when it says the age had no unit, and otherwise ``unverified`` -
  nothing is guessed: ``unverified`` blocks the numbering as an unreadable age does, until the study is anonymised
  again from its export (the decision of 08.11.2026, 2 a);
* copies of a sidecar (``predict``'s output folder, a defaced share) are rewritten the same way; the defacing
  record of a defaced share is kept as it is (it seals the volume and label files, which do not change);
* a sidecar whose study has no row in the private table, or whose name is not its study ID, is not rewritten (a
  problem); a study without a date gets no days; a manifest row without a private row gets empty days (a problem).

Folders are searched with their sub-folders (``cases/`` with predict's ``cases/<ID>/``).  The console names study IDs
(pseudonyms) and counts only.  The ID table is changed only by appending anchor rows (and once by adding its
``anchor_date`` column), under its lock.  The outputs of the analysis (``ct_analysis.v0.2``, ``planner_export.v1``)
come with the v3 formats (phase 2, section 13, item 1).
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
import shutil
import tempfile
from pathlib import Path

from . import volmeta
from .anchor import (ANCHOR_FIELD, ANCHOR_TAG, MAPPING_FIELDS, AnchorError, add_columns, anchor_row, check_written,
                     days_from, earliest, held_anchor, read_anchors, study_day, table_header, table_lock)
from .ids import CLINIC
from .io import write_json

MANIFEST = "manifest_cbct.csv"
AGE_WARNINGS = (volmeta.AGE_UNKNOWN, volmeta.MINOR_IN_YEARS, volmeta.AGE_NO_UNIT, volmeta.AGE_UNREADABLE)
OLD_DAYS = "days_from_first_cbct"
NEW_DAYS = "days_from_anchor"


class MigrateError(RuntimeError):
    """The migration cannot start; the text names no patient data."""


def _read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _write_csv_atomic(path: Path, fields: list[str], rows: list[dict]) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def _append_row(path: Path, row: dict) -> None:
    """One row appended under the table's own header (the columns it lacks added first, review M3); an anchor row of
    a patient the table already holds one for is not appended (``check_written`` then says whose it is)."""
    if row.get("jaw") == ANCHOR_TAG and any(r.get("anon_id") == row.get("anon_id") and r.get("jaw") == ANCHOR_TAG
                                            for r in _read_csv(path)):
        return
    header = add_columns(path, MAPPING_FIELDS)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        csv.DictWriter(fh, fieldnames=header, extrasaction="ignore").writerow(row)


def _status_without_export(row: dict | None) -> str:
    """The age status of a v1 sidecar without an age whose export cannot be read again: only what a record says."""
    w = (row or {}).get("warnings") or ""
    if volmeta.AGE_UNREADABLE in w:
        return "unreadable"
    if volmeta.AGE_NO_UNIT in w:
        return "unknown"            # a number without a unit from 18 on: unknown by the rule of 0.2.0.dev5 on
    return "unverified"             # before 0.2.0.dev5 an unreadable header age was not noted


def patient_from_export(row: dict) -> dict | None:
    """The patient block this version's anonymiser writes for a study, read again from the export its private row
    names (in the clinic); None when the export is not there or holds other files than the ones anonymised."""
    from .anonymize import _hash_files, _safe_extract
    from .io import find_dicom_series, is_volume_file

    uid, sha, day = row.get("series_uid") or "", row.get("sha256") or "", row.get("study_date") or ""
    src = Path(row.get("source") or "")
    if not uid:
        # a volume converted elsewhere (NIfTI, NRRD, MHA): it never had a DICOM header, so no age to read again
        return volmeta.characteristics(None, day) if is_volume_file(src) else None
    if not src.exists():
        return None
    tmp = None
    try:
        root = src
        if src.is_file() and src.suffix.lower() == ".zip":
            tmp = Path(tempfile.mkdtemp(prefix="dentalct_migrate_"))
            _safe_extract(src, tmp)
            root = tmp
        for s in find_dicom_series(root):
            if s.series_uid == uid and _hash_files(s.files) == sha:
                return volmeta.characteristics(s.first_header, day)
        return None
    except Exception:  # noqa: BLE001 - an export that does not read is an export that is not there
        return None
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def migrate(mapping_csv, folders, private_csv=None, dry_run: bool = False, log=print) -> dict:
    """Rewrite the v1 sidecars and old manifests of ``folders``; returns counts, notes and the problems found."""
    mapping_csv = Path(mapping_csv)
    _preconditions(mapping_csv, folders, private_csv)        # before the lock: a refusal creates nothing (review N3)
    if dry_run:
        return _migrate(mapping_csv, folders, private_csv, True, log)
    try:
        with table_lock(mapping_csv, "dentalct migrate"):
            return _migrate(mapping_csv, folders, private_csv, False, log)
    except AnchorError as exc:
        raise MigrateError(str(exc)) from None


def _preconditions(mapping_csv: Path, folders, private_csv) -> None:
    private_csv = Path(private_csv) if private_csv else mapping_csv.with_name("cbct_private.csv")
    folders = [Path(f) for f in folders]
    if not mapping_csv.is_file():
        raise MigrateError("the ID table (--mapping) is not there: the migration needs the clinic's ids.csv")
    if not private_csv.is_file():
        raise MigrateError("cbct_private.csv is not next to the ID table: pass --private (the days need the study "
                           "dates, which only the clinic's private table holds)")
    for k, f in enumerate(folders, 1):
        if not f.is_dir():
            raise MigrateError(f"folder {k} of the command is not a folder")
        res = f.resolve()
        for t in (mapping_csv, private_csv):
            if res == t.resolve().parent or res in t.resolve().parents:
                raise MigrateError(f"folder {k} of the command holds the clinic's tables: point the migration at the "
                                   "output folders")


def _migrate(mapping_csv: Path, folders, private_csv, dry_run: bool, log) -> dict:
    private_csv = Path(private_csv) if private_csv else mapping_csv.with_name("cbct_private.csv")
    folders = [Path(f) for f in folders]
    _preconditions(mapping_csv, folders, private_csv)
    try:
        anchors = read_anchors(_read_csv(mapping_csv))
    except AnchorError as exc:
        raise MigrateError(str(exc)) from None
    private = _read_csv(private_csv)
    rows_of: dict[tuple[str, str], dict] = {}
    for r in private:
        if r.get("anon_id") and r.get("tag"):
            rows_of.setdefault((r["anon_id"], r["tag"]), r)
    now = dt.datetime.now().isoformat(timespec="seconds")
    summary = {"sidecars": 0, "manifests": 0, "manifest_rows": 0, "anchors_set": 0, "column_added": False,
               "reread": 0, "notes": [], "problems": []}
    if ANCHOR_FIELD not in (table_header(mapping_csv) or []):
        summary["column_added"] = True
        if not dry_run:
            add_columns(mapping_csv, MAPPING_FIELDS)

    def anchor_of(anon: str) -> dt.date | None:
        if anon in anchors:
            return anchors[anon]
        day0 = earliest(study_day(r.get("study_date")) for r in private if r.get("anon_id") == anon)
        if day0 is None:
            return None
        if not dry_run:
            try:
                held = held_anchor(mapping_csv, anon)  # set by another tool since this run read the table: adopted
                if held is not None:
                    anchors[anon] = held
                    return held
                _append_row(mapping_csv, anchor_row(anon, day0, "dentalct migrate: the earliest CBCT date of the "
                                                    "patient", now))
                check_written(_read_csv(mapping_csv), anon, day0)
            except AnchorError as exc:
                raise MigrateError(str(exc)) from None
        anchors[anon] = day0
        summary["anchors_set"] += 1
        return day0

    def days_of(study_id: str) -> tuple[dict | None, int | None]:
        anon, _, tag = study_id.partition("_")
        row = rows_of.get((anon, tag))
        if row is None:
            return None, None
        day = study_day(row.get("study_date"))
        return row, days_from(anchor_of(anon) if day is not None else None, day)

    # every manifest and every JSON file of the folders and their sub-folders
    manifests = [m for f in folders for m in sorted(f.rglob(MANIFEST)) if m.is_file()]
    jsons = {f: sorted(p for p in f.rglob("*.json") if p.is_file() and not p.name.startswith(".")) for f in folders}
    manifest_row: dict[str, dict] = {}
    for m in manifests:
        for r in _read_csv(m):
            if r.get("file"):
                manifest_row.setdefault(r["file"], r)

    patients: dict[str, dict] = {}        # the patient block of each study, once (a share and its copies agree)
    reread: dict[str, dict] = {}          # the anonymiser's characteristics read again from the export (manifests)
    for k, f in enumerate(folders, 1):
        found = 0
        for n, p in enumerate(jsons[f], 1):
            version = volmeta.sidecar_version(p)
            if version is None:
                if not _parses(p):
                    summary["problems"].append(f"folder {k}, JSON file {n}: does not read - not migrated")
                continue
            if version not in volmeta.OLD_SCHEMAS:
                continue
            found += 1
            doc = json.loads(p.read_text(encoding="utf-8"))
            sid = str(doc.get("study_id") or "")
            if not CLINIC.match(sid) or p.name != f"{sid}.json":
                summary["problems"].append(f"folder {k}, JSON file {n}: its name and study ID differ - not migrated")
                continue
            row, days = days_of(sid)
            if row is None:
                summary["problems"].append(f"{sid}: no row in cbct_private.csv (another private table? --private) - "
                                           "not migrated")
                continue
            if sid not in patients:
                pc = patient_from_export(row)
                old = dict(doc.get("patient") or {})
                if pc is not None:
                    summary["reread"] += 1
                    reread[sid] = pc
                    patients[sid] = {"sex": pc["sex"] or None, "age": pc["age"] or None,
                                     "age_source": pc["age_source"] if pc["age"] else None,
                                     "age_status": pc["age_status"]}
                elif old.get("age"):
                    patients[sid] = {**old, "age_status": "known"}
                else:
                    status = _status_without_export(manifest_row.get(f"{sid}.nii.gz"))
                    patients[sid] = {**old, "age": None, "age_source": None, "age_status": status}
                    if status == "unverified":
                        summary["notes"].append(f"{sid}: no age, its export is not there to read again and no record "
                                                "says why - written as unverified, which blocks the numbering until "
                                                "the study is anonymised again from its export")
            new = {k2: v for k2, v in doc.items() if k2 != OLD_DAYS}
            new["schema_version"] = volmeta.SCHEMA
            new["patient"] = dict(patients[sid])
            new[NEW_DAYS] = days
            deid = dict(new.get("deidentification") or {})
            deid["profile"] = volmeta.PROFILE
            new["deidentification"] = deid
            order = ["schema_version", "study_id", "patient", NEW_DAYS]
            new = {**{k2: new[k2] for k2 in order if k2 in new}, **{k2: v for k2, v in new.items() if k2 not in order}}
            summary["sidecars"] += 1
            if not dry_run:
                write_json(p, new)
            log(f"[{'plan' if dry_run else 'ok'}] {sid}: sidecar ct_volume.v1 -> {volmeta.SCHEMA}")
        olds = [m for m in manifests if f in (m.parent, *m.parents) and OLD_DAYS in (table_header(m) or [])]
        if not found and not olds:
            summary["notes"].append(f"folder {k}: nothing of an earlier format in it")

    for k, m in enumerate(manifests, 1):
        header = table_header(m) or []
        if OLD_DAYS not in header:
            continue                                 # written by this version: its days already count from the anchor
        rows = _read_csv(m)
        fields = [NEW_DAYS if h == OLD_DAYS else h for h in header]
        for r in rows:
            sid = str(r.get("file") or "").removesuffix(".nii.gz")
            row, days = days_of(sid)
            r.pop(OLD_DAYS, None)
            r[NEW_DAYS] = "" if days is None else str(days)
            pc = reread.get(sid)
            if pc is None and row is not None and sid not in patients:
                pc = patient_from_export(row)       # a manifest row whose sidecar is not in the folders given
            if pc is not None:
                # the row says what the sidecar now says (review N1): sex, age and the age warnings of this version
                r["sex"], r["age"] = pc["sex"], pc["age"]
                kept = [w for w in (r.get("warnings") or "").split("; ") if w and w not in AGE_WARNINGS]
                r["warnings"] = "; ".join(kept + list(pc["warnings"]))
            if row is None and sid:
                summary["problems"].append(f"{sid}: no row in cbct_private.csv - its days in the manifest are empty")
        summary["manifests"] += 1
        summary["manifest_rows"] += len(rows)
        if not dry_run:
            _write_csv_atomic(m, fields, rows)
        log(f"[{'plan' if dry_run else 'ok'}] {MANIFEST} {k}: {len(rows)} row(s) -> {NEW_DAYS}")
    return summary


def _parses(p: Path) -> bool:
    try:
        json.loads(p.read_text(encoding="utf-8"))
        return True
    except (OSError, ValueError, UnicodeDecodeError):
        return False
