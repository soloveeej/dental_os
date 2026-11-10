"""``dentalct migrate``: files of earlier versions rewritten to the current format, in the clinic.

Now: the anonymiser's volume sidecars ``ct_volume.v1`` (days since the patient's first CBCT) and ``ct_volume.v2``
(age statuses of the rules before the decisions of 08.11.2026 evening) become ``ct_volume.v3``, and
``manifest_cbct.csv`` with ``days_from_first_cbct`` gets ``days_from_anchor`` (days from the patient's anchor date in
the shared ID table, R-ANON-07, the user's decision of 08.11.2026):

* the days are counted again from the study dates of the private table (``cbct_private.csv``) and the anchors of
  the ID table; a CBCT patient without an anchor gets one here, as the anonymiser would set it (the earliest CBCT
  date of the patient in the private table, ``anchor.py``), and it never moves afterwards;
* the patient block (sex, age, its source and ``age_status``) is read again from the export the private table
  names, with this version's rules (``volmeta.characteristics``: ``unknown`` only without any age data), when the
  export is still there and holds the same files (sha256 of the series) - an export de-identified elsewhere (Patient
  Identity Removed, a De-identification Method: the anonymiser now refuses it) gives ``unverified`` and a problem,
  never ``unknown`` (recheck N1): versions before 0.2.0.dev5 neither noted
  an unreadable header age nor read ages such as ``15 years``, and before 0.2.0.dev8 a number without a unit from 18
  on or a birth date that did not read was ``unknown``.  Without the export only what a record says: a minor's
  age stays ``known`` (it blocks the numbering anyway - also one from a number without a unit, under 18 a minor's
  age whatever its unit); an adult's age becomes ``unverified`` (the user's decision of 09.11.2026: ``known`` means
  an age that passed every check, and without the export its birth date cannot be checked against PatientAge - the
  earlier formats did not, and read the birth date only as YYYYMMDD); an age over the plausible maximum, or one the
  manifest row says was a number without a unit from 18 on, ``unreadable``; without an age, ``unreadable`` when the
  sidecar or the manifest row says the header's age did not read or had no unit, and otherwise ``unverified`` -
  "unknown" no longer tells "no age data" from "data that did not read" (the user's decisions of 08.11.2026).
  ``unverified`` blocks the numbering until the study is anonymised again from its export (a new export of the same
  study and series keeps its tag) or the doctor gives the age; ``--dry-run`` counts them;
* copies of a sidecar (``predict``'s output folder, a defaced share) are rewritten the same way; the defacing
  record of a defaced share is kept as it is (it seals the volume and label files, which do not change);
* a sidecar whose study has no row in the private table, or whose name is not its study ID, is not rewritten (a
  problem); a study without a date gets no days; a manifest row without a private row gets empty days (a problem);
  a manifest row whose sidecar is not in the folders given is read again from the export, else - also without its
  private row - gets the age status of what the row itself records, by the rules above (a problem); the rows of
  studies whose sidecars are of this version stay as they are.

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
AGE_WARNINGS = volmeta.AGE_WARNINGS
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


def _age_warnings(row: dict | None) -> list[str]:
    """The age warnings of a manifest row, the texts of earlier versions read as this version's."""
    w = [x for x in ((row or {}).get("warnings") or "").split("; ") if x]
    return [volmeta.OLD_AGE_WARNINGS.get(x, x) for x in w if x in volmeta.AGE_WARNINGS]


def _old_manifest(m: Path) -> bool:
    """A manifest of an earlier version: the days of v1, or a warning text only earlier versions wrote."""
    if OLD_DAYS in (table_header(m) or []):
        return True
    return any(w in volmeta.OLD_AGE_WARNINGS for r in _read_csv(m) for w in (r.get("warnings") or "").split("; "))


def patient_without_export(old: dict, row: dict | None, params=None) -> tuple[dict, list[str]]:
    """``(patient block, the manifest's age warnings)`` of a sidecar of an earlier format whose export cannot be read
    again: only what a record says (see the module's docstring); ``old`` is the sidecar's patient block, ``row`` its
    manifest row (None without one)."""
    max_years, adult = volmeta.age_limits(params)
    w = _age_warnings(row)
    age, status = old.get("age"), old.get("age_status")
    none = {**old, "age": None, "age_source": None}
    if age:
        years = volmeta.age_years(age)
        if years is None:
            return {**none, "age_status": "unreadable"}, [volmeta.AGE_UNREADABLE]
        if years > max_years:
            return {**none, "age_status": "unreadable"}, [volmeta.AGE_IMPLAUSIBLE]
        if volmeta.AGE_NO_UNIT in w and years >= adult:     # a number without a unit from 18 on: years or months?
            return {**none, "age_status": "unreadable"}, [volmeta.AGE_NO_UNIT]
        if years >= adult:
            # an adult's age that nothing can check again (the user's decision of 09.11.2026): it would let the
            # numbering through, so it blocks until the study is anonymised again or the doctor gives the age
            return {**none, "age_status": "unverified"}, [volmeta.AGE_ADULT_UNVERIFIED]
        # a minor's age stays (it blocks anyway; unverified would let the doctor replace it): under 18 a number without
        # a unit is a minor's age whatever its unit
        minor_in_years = str(age).endswith("Y") and years < volmeta.ADULT_YEARS
        return {**old, "age_status": "known"}, ([volmeta.AGE_NO_UNIT] if volmeta.AGE_NO_UNIT in w else []) + \
            ([volmeta.MINOR_IN_YEARS] if minor_in_years else [])
    said = [x for x in (volmeta.AGE_UNREADABLE, volmeta.AGE_NO_UNIT) if x in w]
    if said or status == "unreadable":
        return {**none, "age_status": "unreadable"}, said or [volmeta.AGE_UNREADABLE]
    return {**none, "age_status": "unverified"}, [volmeta.AGE_UNVERIFIED]


def patient_from_export(row: dict, params=None, profiles=()) -> dict | None:
    """The patient block this version's anonymiser writes for a study, read again from the export its private row
    names (in the clinic); None when the export is not there or holds other files than the ones anonymised."""
    from .age_units import unitless_years
    from .anonymize import _hash_files, _safe_extract, deidentified_elsewhere
    from .io import dicom_tech_info, find_dicom_series, is_volume_file
    from .qa.orientation import match_profile

    uid, sha, day = row.get("series_uid") or "", row.get("sha256") or "", row.get("study_date") or ""
    src = Path(row.get("source") or "")
    if not uid:
        # a volume converted elsewhere (NIfTI, NRRD, MHA): it never had a DICOM header, so no age to read again
        return volmeta.characteristics(None, day, params=params) if is_volume_file(src) else None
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
                if s.first_header is not None and deidentified_elsewhere(s.first_header):
                    # de-identified before an earlier version anonymised it: its age, sex and dates are gone - not
                    # 'unknown' (the user's decision of 08.11.2026: not taken, or at least unverified)
                    return {"sex": "", "age": "", "age_source": None, "age_status": "unverified",
                            "warnings": [volmeta.AGE_DEIDENTIFIED]}
                tech = dicom_tech_info(s.first_header) if s.first_header is not None else {}
                device = {"manufacturer": tech.get("Manufacturer"), "model": tech.get("ManufacturerModelName"),
                          "software_versions": volmeta._text(tech.get("SoftwareVersions"))}
                return volmeta.characteristics(s.first_header, day, params=params,
                                               unitless_years=unitless_years(match_profile(device, profiles)))
        return None
    except Exception:  # noqa: BLE001 - an export that does not read is an export that is not there
        return None
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def migrate(mapping_csv, folders, private_csv=None, dry_run: bool = False, log=print, config=None) -> dict:
    """Rewrite the earlier-format sidecars and manifests of ``folders``; returns counts, notes and the problems
    found."""
    mapping_csv = Path(mapping_csv)
    _preconditions(mapping_csv, folders, private_csv)        # before the lock: a refusal creates nothing (review N3)
    if dry_run:
        return _migrate(mapping_csv, folders, private_csv, True, log, config)
    try:
        with table_lock(mapping_csv, "dentalct migrate"):
            return _migrate(mapping_csv, folders, private_csv, False, log, config)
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


def _migrate(mapping_csv: Path, folders, private_csv, dry_run: bool, log, config=None) -> dict:
    from .params import load_params
    from .qa.orientation import load_profiles

    P, profiles = load_params(config), load_profiles(config)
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
               "unverified": 0, "reread": 0, "notes": [], "problems": []}
    unverified: set[str] = set()          # the studies left unverified, each once (a share and its copies agree)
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

    def read_again(sid: str, row: dict) -> dict | None:
        pc = patient_from_export(row, P, profiles)
        if pc is not None and volmeta.AGE_DEIDENTIFIED in pc["warnings"]:
            summary["problems"].append(f"{sid}: its export was de-identified elsewhere (Patient Identity Removed or a "
                                       "De-identification Method) - " + ("would be written" if dry_run else "written")
                                       + " as unverified: anonymise the original export")
        if pc is not None and pc["age_status"] == "unverified":
            unverified.add(sid)
        return pc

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
    current: set[str] = set()             # studies with a sidecar of this version in the folders
    reread: dict[str, dict] = {}          # the anonymiser's characteristics read again from the export (manifests)
    recorded: dict[str, list[str]] = {}   # the manifest's age warnings of a study not read again
    for k, f in enumerate(folders, 1):
        found = 0
        for n, p in enumerate(jsons[f], 1):
            version = volmeta.sidecar_version(p)
            if version is None:
                if not _parses(p):
                    summary["problems"].append(f"folder {k}, JSON file {n}: does not read - not migrated")
                continue
            if version not in volmeta.OLD_SCHEMAS:
                if version == volmeta.SCHEMA:
                    current.add(p.name[: -len(".json")])     # its manifest row stays as it is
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
                pc = read_again(sid, row)
                old = dict(doc.get("patient") or {})
                if pc is not None:
                    summary["reread"] += 1
                    reread[sid] = pc
                    patients[sid] = {"sex": pc["sex"] or None, "age": pc["age"] or None,
                                     "age_source": pc["age_source"] if pc["age"] else None,
                                     "age_status": pc["age_status"]}
                else:
                    patients[sid], recorded[sid] = patient_without_export(old, manifest_row.get(f"{sid}.nii.gz"), P)
                    if patients[sid]["age_status"] == "unverified":
                        unverified.add(sid)
                        why = ("an adult's age it cannot check again" if volmeta.AGE_ADULT_UNVERIFIED in recorded[sid]
                               else "no age, and no record says why")
                        summary["notes"].append(f"{sid}: {why} (its export is not there to read again) - "
                                                + ("would be written" if dry_run else "written")
                                                + " as unverified, which blocks the numbering until the study is "
                                                "anonymised again from its export or the doctor gives the age "
                                                "(confirm-age, or confirm-orientation --age)")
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
            log(f"[{'plan' if dry_run else 'ok'}] {sid}: sidecar {version} -> {volmeta.SCHEMA}")
        olds = [m for m in manifests if f in (m.parent, *m.parents) and _old_manifest(m)]
        if not found and not olds:
            summary["notes"].append(f"folder {k}: nothing of an earlier format in it")

    for k, m in enumerate(manifests, 1):
        header = table_header(m) or []
        rows = _read_csv(m)
        studies = {str(r.get("file") or "").removesuffix(".nii.gz") for r in rows}
        if not _old_manifest(m) and not (studies & set(patients)):
            continue                                 # written by this version and none of its studies migrated now
        fields = [NEW_DAYS if h == OLD_DAYS else h for h in header]
        for r in rows:
            sid = str(r.get("file") or "").removesuffix(".nii.gz")
            row, days = days_of(sid)
            r.pop(OLD_DAYS, None)
            r[NEW_DAYS] = "" if days is None else str(days)
            pc = reread.get(sid)
            orphan = bool(sid) and sid not in patients and sid not in current
            if pc is None and row is not None and orphan:
                pc = read_again(sid, row)                    # a manifest row whose sidecar is not in the folders given
                if pc is not None:
                    reread[sid] = pc                         # once, also where copies of the manifest list it
            kept = [w for w in (r.get("warnings") or "").split("; ") if w and w not in AGE_WARNINGS]
            if pc is not None:
                # the row says what the sidecar now says (review N1): sex, age and the age warnings of this version
                r["sex"], r["age"] = pc["sex"], pc["age"]
                r["warnings"] = "; ".join(kept + list(pc["warnings"]))
            elif sid in recorded:
                r["age"] = patients[sid].get("age") or ""
                r["warnings"] = "; ".join(kept + recorded[sid])
            elif orphan:
                block, said = patient_without_export({"age": r.get("age") or None, "age_status": None}, r, P)
                r["age"], r["warnings"] = block.get("age") or "", "; ".join(kept + said)
                if block["age_status"] == "unverified":
                    unverified.add(sid)                      # a study too (recheck m10)
                why = "its export is not there" if row is not None else "no private row names its export"
                summary["problems"].append(f"{sid}: its sidecar is not in the folders given and {why} - its manifest "
                                           "row says only what the row itself records")
            if row is None and sid:
                summary["problems"].append(f"{sid}: no row in cbct_private.csv - its days in the manifest are empty")
        summary["manifests"] += 1
        summary["manifest_rows"] += len(rows)
        if not dry_run:
            _write_csv_atomic(m, fields, rows)
        log(f"[{'plan' if dry_run else 'ok'}] {MANIFEST} {k}: {len(rows)} row(s) -> {NEW_DAYS}, age statuses of "
            f"{volmeta.SCHEMA}")
    summary["unverified"] = len(unverified)
    return summary


def _parses(p: Path) -> bool:
    try:
        json.loads(p.read_text(encoding="utf-8"))
        return True
    except (OSError, ValueError, UnicodeDecodeError):
        return False
