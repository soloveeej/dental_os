"""Anonymise clinic CBCT exports (Sidexis or any DICOM export) into NIfTI volumes.

The rules match aligner-seg's scan anonymiser, so that a patient's CBCT and Primescan scans carry the
same ID:

* every case gets a random 8-character ID (not derived from the name, so it cannot be reversed);
  the shared ID table - the very same mapping CSV aligner-seg writes - must STAY IN THE CLINIC;
* a CBCT reuses the ID of a scan case when (a) its case folder has the same name as the scan case,
  (b) its DICOM PatientID equals a scan case name (patient number), or (c) a manual pairs CSV says so;
* only voxels and geometry are written: the NIfTI has no DICOM header; device and acquisition parameters
  go to a manifest; names, dates and UIDs go to a private CSV that stays in the clinic.  The volumes themselves
  still show the face and stay in the clinic: to the chat only defaced (``dentalct deface``, the folder guard
  ``dentalct phi-audit``), validated (V-07) and with the patient's consent (R-ANON-02, OQ10 a); to RunPod never
  (Q5 a, R-ANON-06);
* PS3.15 Annex E with the Retain Patient Characteristics and Retain Longitudinal Temporal Information
  options (R-ANON-01): the de-identified files keep sex and the age at the study (years from 18 on, months
  below; never the birth date) and, instead of the study date, the days from the patient's anchor date - one
  date per patient in the shared ID table, set once and never moved, the same for scans, CBCTs and
  cephalograms (R-ANON-07, ``anchor.py``; the user's decision of 08.11.2026).  An older study found later gets
  negative days; nothing already written changes;
* next to each NIfTI a de-identified sidecar ``<ID>_<tag>.json`` (``volmeta``) carries these, the device,
  the acquisition and the defacing state for the analysis;
* the console names cases only by their number in the run (``case 3``); which case that is, and why a case
  was skipped or failed, is in ``cbct_cases_private.csv`` next to the ID table, in the clinic (privacy rule:
  no card numbers or file names in logs).  Errors show their type only: their text may hold a path.

Expected input: one folder (or zip) per patient/case with the DICOM export inside, e.g.
    export/<card>/<any DICOM layout>    export/<card>.zip
A folder that itself holds the DICOM files is treated as one case named after the folder.
NIfTI / NRRD / MHA files already converted elsewhere (e.g. in 3D Slicer) are accepted as well.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import json
import re
import secrets
import shutil
import string
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import SimpleITK as sitk

from . import volmeta
from .age_units import age_needs_birth_date, record_problems, unitless_years
from .anchor import (ANCHOR_TAG, MAPPING_FIELDS, AnchorError, add_columns, anchor_row, check_written, days_from,
                     earliest, held_anchor, read_anchors, study_day, table_lock)
from .io import (DicomSeries, dicom_dates, dicom_tech_info, find_dicom_series, image_info,
                 is_volume_file, read_dicom_volume, strip_volume_ext, write_image, write_json)
from .qa.orientation import match_profile

_ALPHABET = string.ascii_uppercase + string.digits
# MAPPING_FIELDS (anchor.py): the shared ID table of aligner-seg, dental-ct and dental-ceph, with the anchor rows
PRIVATE_FIELDS = ["anon_id", "tag", "file", "case", "patient_id", "patient_name", "study_date",
                  "study_uid", "series_uid", "source", "sha256", "anonymized_at"]
MANIFEST_FIELDS = ["anon_id", "tag", "file", "sex", "age", "manufacturer", "model", "kvp", "tube_current_ma",
                   "exposure_time_ms", "spacing_mm", "size_xyz", "fov_mm", "pixel_type",
                   "days_from_anchor", "paired_with_scans", "warnings"]
CASES_FIELDS = ["case_no", "case", "status", "reason", "files", "at"]        # rewritten by every run
CASES_CSV = "cbct_cases_private.csv"
# slices read at a time by the check whether a float volume holds integers: the answer is the same for any piece
INT_CHECK_SLICES = 16


class AnonymizeError(RuntimeError):
    """Our own refusals: their text names no case, file or patient, so the console may show it.  ``fatal``: the
    whole run stops (the ID table cannot be trusted), not just the case."""

    def __init__(self, message: str, fatal: bool = False):
        super().__init__(message)
        self.fatal = fatal


def _error_code(exc: BaseException) -> str:
    """What the console may show of an error: our own message, else the exception type only."""
    return f"{type(exc).__name__}: {exc}" if isinstance(exc, AnonymizeError) else type(exc).__name__


def cases_table(mapping_csv, private_csv=None) -> Path:
    """``cbct_cases_private.csv``: case numbers of the last run -> case names, next to the private table."""
    base = Path(private_csv) if private_csv else Path(mapping_csv).with_name("cbct_private.csv")
    return base.with_name(CASES_CSV)


def _write_cases(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CASES_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def new_id(used: set) -> str:
    """A new pseudonym: 8 capitals or digits, at least one capital (eight digits would read as a card number)."""
    while True:
        cid = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if cid not in used and not cid.isdigit():
            used.add(cid)
            return cid


def norm_key(s: str) -> str:
    """Case names and patient numbers compared without case, spaces and separators."""
    return re.sub(r"[\s_\-\.]+", "", str(s)).strip().lower()


# ----------------------------------------------------------------------------------------------
# Finding cases
# ----------------------------------------------------------------------------------------------

@dataclass
class CaseSource:
    key: str                  # case name (folder / zip / file stem) - private
    path: Path
    kind: str                 # "dicom_dir" | "zip" | "volume"


def _looks_like_dicom(p: Path) -> bool:
    try:
        with open(p, "rb") as fh:
            head = fh.read(132)
        return len(head) >= 132 and head[128:132] == b"DICM"  # numeric: the DICOM preamble (128 bytes and DICM)
    except OSError:
        return False


def discover_cases(src: str | Path) -> list[CaseSource]:
    src = Path(src)
    if not src.exists():
        raise AnonymizeError("the export path does not exist")
    if src.is_file():
        if src.suffix.lower() == ".zip":
            return [CaseSource(src.stem, src, "zip")]
        if is_volume_file(src):
            return [CaseSource(strip_volume_ext(src.name), src, "volume")]
        raise AnonymizeError("the export path must be a folder, a zip or a NIfTI/NRRD/MHA file")
    top_files = [p for p in src.iterdir() if p.is_file()]
    top_dirs = sorted(p for p in src.iterdir() if p.is_dir() and not p.name.startswith("."))
    direct_dicom = [p for p in top_files if p.name.upper() == "DICOMDIR" or _looks_like_dicom(p)]
    cases: list[CaseSource] = []
    if direct_dicom:
        # DICOM files directly in the folder: the folder is one case (sub-folders belong to it)
        return [CaseSource(src.name, src, "dicom_dir")]
    for p in sorted(top_files):
        if p.suffix.lower() == ".zip":
            cases.append(CaseSource(p.stem, p, "zip"))
        elif is_volume_file(p):
            cases.append(CaseSource(strip_volume_ext(p.name), p, "volume"))
    for d in top_dirs:
        cases.append(CaseSource(d.name, d, "dicom_dir"))
    return cases


def _safe_extract(zpath: Path, out: Path) -> None:
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = info.filename
            if name.startswith("/") or ".." in Path(name).parts:
                raise AnonymizeError("unsafe path in the archive (absolute or with '..')")
        z.extractall(out)


# ----------------------------------------------------------------------------------------------
# Volumes inside one case
# ----------------------------------------------------------------------------------------------

@dataclass
class FoundVolume:
    series: DicomSeries | None
    path: Path | None                        # for already-converted volumes
    header: object = None
    study_uid: str = ""
    study_date: str = ""
    warnings: list[str] = field(default_factory=list)


def _volume_series(series: list[DicomSeries], P=None) -> list[DicomSeries]:
    """The volume series of a case: many slices, or one multi-frame file (``dicom_volume_series``)."""
    from .params import load_params

    P = P or load_params()
    n = int(P["dicom_volume_series"]["min_slices_or_frames"])
    out = []
    for s in series:
        hdr = s.first_header
        frames = int(getattr(hdr, "NumberOfFrames", 1) or 1) if hdr is not None else 1
        modality = str(getattr(hdr, "Modality", "")).upper() if hdr is not None else ""
        burned = str(getattr(hdr, "BurnedInAnnotation", "")).upper() if hdr is not None else ""
        if modality in ("SR", "PR", "KO", "DOC", "OT") and frames <= 1:
            continue
        if burned == "YES":
            continue                          # screenshots / reports with text in the pixels
        if s.n_files >= n or frames >= n:
            out.append(s)
    return out


def _series_size(s: DicomSeries) -> int:
    hdr = s.first_header
    frames = int(getattr(hdr, "NumberOfFrames", 1) or 1) if hdr is not None else 1
    rows = int(getattr(hdr, "Rows", 0) or 0) if hdr is not None else 0
    cols = int(getattr(hdr, "Columns", 0) or 0) if hdr is not None else 0
    return max(s.n_files, frames) * max(rows * cols, 1)


def volumes_in_folder(folder: Path, P=None) -> list[FoundVolume]:
    """One volume per study: the largest 3D series of each StudyInstanceUID, oldest study first."""
    series = _volume_series(find_dicom_series(folder), P)
    by_study: dict[str, list[DicomSeries]] = {}
    for s in series:
        uid = str(getattr(s.first_header, "StudyInstanceUID", "") or "") if s.first_header else ""
        by_study.setdefault(uid or s.series_uid, []).append(s)
    found = []
    for uid, lst in by_study.items():
        best = max(lst, key=_series_size)
        dates = dicom_dates(best.first_header)
        fv = FoundVolume(best, None, best.first_header, uid, dates.get("StudyDate", ""))
        if len(lst) > 1:
            fv.warnings.append(f"{len(lst)} 3D series in one study; the largest was taken")
        found.append(fv)
    found.sort(key=lambda f: (f.study_date or "99999999", f.study_uid))
    return found


def _to_storage_type(img: sitk.Image) -> sitk.Image:
    """Integer volumes are stored as int16 when they fit (half the size of float)."""
    arr_min, arr_max = _min_max(img)
    pid = img.GetPixelID()
    is_int = pid in (sitk.sitkInt8, sitk.sitkUInt8, sitk.sitkInt16, sitk.sitkUInt16,
                     sitk.sitkInt32, sitk.sitkUInt32, sitk.sitkInt64, sitk.sitkUInt64)
    if not is_int:
        # every slice, a few at a time: a voxel that is no integer anywhere keeps the volume float (the review of stage
        # 6 of the dental-ct audit of 17.11.2026, S3 - about eight sampled slices decided, and the rest was cast)
        arr = sitk.GetArrayViewFromImage(img)
        is_int = all(np.allclose(arr[i:i + INT_CHECK_SLICES], np.round(arr[i:i + INT_CHECK_SLICES]))
                     for i in range(0, arr.shape[0], INT_CHECK_SLICES))
    if is_int and -32768 <= arr_min and arr_max <= 32767:  # numeric: the int16 range
        return sitk.Cast(img, sitk.sitkInt16)
    return sitk.Cast(img, sitk.sitkFloat32)


def _min_max(img: sitk.Image) -> tuple[float, float]:
    f = sitk.MinimumMaximumImageFilter()
    f.Execute(img)
    return f.GetMinimum(), f.GetMaximum()


def _voxels(img) -> str:
    """sha256 of a volume's voxels and geometry (the same digest the outputs record)."""
    from .provenance import image_digest

    return image_digest(img)


def _hash_files(files: list[str]) -> str:
    h = hashlib.sha256()
    for f in sorted(files):
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):  # numeric: read buffer
                h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------------------------
# Tables
# ----------------------------------------------------------------------------------------------

def _read_csv(path: Path) -> list[dict]:
    """``utf-8-sig``: a table saved by Excel ("CSV UTF-8") starts with a BOM, which would hide its first column."""
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _append_csv(path: Path, fields: list[str], rows: list[dict],
                key: tuple[str, ...] = ("anon_id", "sha256")) -> None:
    """Append rows, skipping rows whose ``key`` columns are already in the file (re-runs).  A table written by an
    older version gets the columns it lacks, once (the ID table's ``anchor_date``, R-ANON-07)."""
    seen = {tuple(r.get(k, "") for k in key) for r in _read_csv(path)}
    rows = [r for r in rows if tuple(str(r.get(k, "")) for k in key) not in seen]
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_header = None
    if path.exists() and path.stat().st_size > 0:
        existing_header = add_columns(path, fields)
    if existing_header:
        fields = existing_header
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if not existing_header:
            w.writeheader()
        w.writerows(rows)


def _check_private_location(dst: Path, *private: Path) -> None:
    d = dst.resolve()
    for p in private:
        if p is None:
            continue
        pr = p.resolve()
        if d == pr.parent or d in pr.parents:
            raise AnonymizeError(f"keep {p.name} outside the folder of de-identified volumes ({dst}): it stays "
                                 "next to the ID table, on the clinic's computer")


# ----------------------------------------------------------------------------------------------
# Main entry
# ----------------------------------------------------------------------------------------------

def _say_rule_refused(prof, rule: bool, P, said: set, log) -> None:
    """Once per run and profile: its rule "a number without a unit is years" is switched on, but its record of the
    check does not pass under this configuration - the number reads as no age (review m11; the user's decision of
    11.11.2026: every run judges the record).  The profile's file name and the reasons only."""
    pa = (prof or {}).get("patient_age") if isinstance(prof, dict) else None
    if rule or not isinstance(pa, dict) or pa.get("unitless_number_is_years") is not True:
        return
    name = str(prof.get("_file") or "a device profile")
    if name in said:
        return
    said.add(name)
    why = "; ".join(record_problems(prof, P)) or "its check is not recorded as passed, or its match strings do not " \
                                                  "pin the export path"
    log(f"note: devices/{name} reads a PatientAge without a unit as years, but not under this configuration ({why}) "
        "- such numbers from 18 on read as no age (unreadable): dentalct check-config says why")


def old_sidecars(folder: Path) -> list[str]:
    """Names of the sidecars of an earlier format (``ct_volume.v1``: days since the first CBCT; ``ct_volume.v2``:
    the age statuses before 08.11.2026 evening; a ``ct_volume.v3`` without the version mark: 0.2.0.dev8-dev9,
    11.11.2026) in a folder."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    out = []
    for p in sorted(folder.glob("*.json")):
        version = volmeta.sidecar_version(p)
        if version in volmeta.OLD_SCHEMAS:
            out.append(p.name)
        elif version == volmeta.SCHEMA:
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, UnicodeDecodeError, RecursionError):
                doc = None
            if not volmeta.marked(doc):
                out.append(p.name)
    return out


def _refuse_old_sidecars(dst: Path) -> None:
    old = old_sidecars(dst)
    if old:
        # the folder's days and age statuses would follow two different rules: its earlier sidecars go first
        raise AnonymizeError(f"the output folder holds {len(old)} sidecar(s) of an earlier format (ct_volume.v1, "
                             "v2, or v3 without the version mark): rewrite them first - dentalct migrate --mapping "
                             "<ids.csv> <the folder>")


def anonymize_cbct(src, dst, mapping_csv, pairs_csv=None, private_csv=None,
                   dry_run: bool = False, log=print, config=None) -> list[dict]:
    """Anonymise every CBCT case under ``src`` into ``dst``.  Returns the manifest rows.  A dry run writes
    only ``cbct_cases_private.csv`` (in the clinic), so that its console lines can be read.  A real run holds the
    ID table's lock for the whole run (one writer at a time, R-ANON-07)."""
    if dry_run:
        return _anonymize_cbct(src, dst, mapping_csv, pairs_csv, private_csv, True, log, config)
    # the private tables outside the folder of de-identified volumes and no sidecar of an earlier format - checked
    # before the lock, so that a refusal creates nothing
    _check_private_location(Path(dst), Path(mapping_csv),
                            Path(private_csv) if private_csv else Path(mapping_csv).with_name("cbct_private.csv"),
                            cases_table(mapping_csv, private_csv))
    _refuse_old_sidecars(Path(dst))
    try:
        with table_lock(mapping_csv, "dentalct anonymize"):
            return _anonymize_cbct(src, dst, mapping_csv, pairs_csv, private_csv, False, log, config)
    except AnchorError as exc:
        raise AnonymizeError(str(exc)) from None


def deidentified_elsewhere(hdr) -> bool:
    """Was this export de-identified before it came here (the user's decision of 08.11.2026: not taken)?  Patient
    Identity Removed (0012,0062) is YES, or the header names a De-identification Method (0012,0063) or its code
    sequence (0012,0064).  The browser page writes a De-identification Method with Patient Identity Removed = NO (it
    de-identifies only in part: dental-ct audit of 17.11.2026, P0-01), so the method alone refuses its archive."""
    if str(getattr(hdr, "PatientIdentityRemoved", "") or "").strip().upper() == "YES":
        return True
    return bool(str(getattr(hdr, "DeidentificationMethod", "") or "").strip()) or \
        bool(getattr(hdr, "DeidentificationMethodCodeSequence", None))


def _anonymize_cbct(src, dst, mapping_csv, pairs_csv, private_csv, dry_run: bool, log, config=None) -> list[dict]:
    from .params import load_params
    from .qa.orientation import load_profiles

    P = load_params(config)                 # the age rules' limits (age_plausible_max_years, the adult age)
    profiles = load_profiles(config)        # a device profile may read a PatientAge without a unit as years
    said: set[str] = set()                  # the profiles whose rule the run said it does not apply
    src, dst, mapping_csv = Path(src), Path(dst), Path(mapping_csv)
    cases_csv = cases_table(mapping_csv, private_csv)
    private_csv = Path(private_csv) if private_csv else mapping_csv.with_name("cbct_private.csv")
    _check_private_location(dst, mapping_csv, private_csv, cases_csv)
    _refuse_old_sidecars(dst)
    mapping = _read_csv(mapping_csv)
    try:
        anchors = read_anchors(mapping)
    except AnchorError as exc:
        raise AnonymizeError(str(exc)) from None
    if not dry_run:
        dst.mkdir(parents=True, exist_ok=True)

    known = {r["case"]: r["anon_id"] for r in mapping if r.get("case") and r.get("jaw") != ANCHOR_TAG}
    known_norm = {norm_key(r["case"]): r["anon_id"] for r in mapping if r.get("case") and r.get("jaw") != ANCHOR_TAG}
    scan_cases = {norm_key(r["case"]) for r in mapping if r.get("jaw", "").lower() in
                  ("upper", "lower") or r.get("jaw", "").lower().startswith("unknown")}
    used = {r["anon_id"] for r in mapping}
    pairs = {}
    if pairs_csv:
        for r in _read_csv(Path(pairs_csv)):
            a = r.get("cbct_case") or r.get("cbct") or ""
            b = r.get("scan_case") or r.get("case") or ""
            if a and b:
                pairs[norm_key(a)] = b
    private_rows = _read_csv(private_csv)
    now = dt.datetime.now().isoformat(timespec="seconds")

    def anchor_of(anon: str, day: dt.date | None) -> dt.date | None:
        """The patient's anchor; one is set (once, R-ANON-07) when the patient has none and a dated study is
        known: the earliest CBCT date known for the patient - for a new patient, the study being registered."""
        if anon in anchors or day is None:
            return anchors.get(anon)
        day0 = earliest([day] + [study_day(r.get("study_date")) for r in private_rows + priv_rows
                                 if r.get("anon_id") == anon])
        if dry_run:
            anchors[anon] = day0
            return day0
        try:
            held = held_anchor(mapping_csv, anon)      # set since this run read the table: adopted, not doubled
            if held is not None:
                anchors[anon] = held
                return held
            # written before any file that counts from it (a stopped run leaves no days without their anchor)
            _append_csv(mapping_csv, MAPPING_FIELDS, [anchor_row(anon, day0, "dentalct anonymize: the earliest CBCT "
                                                                 "date of the patient it knew", now)],
                        key=("anon_id", "jaw"))
            check_written(_read_csv(mapping_csv), anon, day0)
        except AnchorError as exc:
            with contextlib.suppress(AnchorError):       # what the table holds now, for the rows already written
                anchors[anon] = held_anchor(mapping_csv, anon)
            raise AnonymizeError(str(exc), fatal=True) from None
        anchors[anon] = day0
        return day0

    manifest, map_rows, priv_rows, case_rows = [], [], [], []
    stopped: AnonymizeError | None = None
    for ci, case in enumerate(discover_cases(src), 1):
        tmp = None
        where = f"case {ci}"
        crow = {"case_no": ci, "case": case.key, "status": "", "reason": "", "files": "", "at": now}
        case_rows.append(crow)
        try:
            root = case.path
            if case.kind == "zip":
                tmp = Path(tempfile.mkdtemp(prefix="dentalct_zip_"))
                _safe_extract(case.path, tmp)
                root = tmp
            if case.kind == "volume":
                vols = [FoundVolume(None, case.path)]
            else:
                vols = volumes_in_folder(root, P)
                vol_files = [p for p in root.rglob("*") if p.is_file() and is_volume_file(p)]
                if not vols and vol_files:
                    vols = [FoundVolume(None, p) for p in sorted(vol_files)]
            if not vols:
                log(f"[skip] {where}: no 3D volume found (only 2D images, reports or nothing)")
                crow.update(status="skipped", reason="no 3D volume found")
                manifest.append({"anon_id": "", "tag": "", "file": "",
                                 "warnings": "no 3D volume found"})
                continue

            # ----- which ID?
            pid = ""
            if vols[0].header is not None:
                pid = dicom_dates(vols[0].header).get("PatientID", "")
            how = ""
            if case.key in known:
                anon, how = known[case.key], "same case name"
            elif norm_key(case.key) in known_norm:
                anon, how = known_norm[norm_key(case.key)], "same case name"
            elif norm_key(case.key) in pairs and norm_key(pairs[norm_key(case.key)]) in known_norm:
                anon, how = known_norm[norm_key(pairs[norm_key(case.key)])], "pairs table"
            elif pid and norm_key(pid) in scan_cases:
                anon, how = known_norm[norm_key(pid)], "DICOM PatientID = scan case"
            else:
                anon = new_id(used)
            known[case.key] = anon
            known_norm[norm_key(case.key)] = anon
            paired = norm_key(case.key) in scan_cases or how in ("pairs table",
                                                                 "DICOM PatientID = scan case")

            for fv in vols:
                warnings = list(fv.warnings)
                if fv.header is not None and deidentified_elsewhere(fv.header):
                    # de-identified elsewhere (the browser anonymiser, another tool): its age, sex and dates are
                    # gone, so neither the age check nor the days could hold - the original export comes here
                    raise AnonymizeError("this export was de-identified already (Patient Identity Removed = YES, or "
                                         "a De-identification Method in its header): its age, sex and dates are gone "
                                         "- anonymise the original export instead (the browser page's archive stays "
                                         "in the clinic and is no input of this pipeline)")
                if fv.series is not None:
                    img = read_dicom_volume(fv.series)
                    tech = dicom_tech_info(fv.header)
                    dates = dicom_dates(fv.header)
                    sha = _hash_files(fv.series.files)
                    source = str(fv.series.folder if tmp is None else case.path)
                    series_uid = fv.series.series_uid
                else:
                    img = sitk.ReadImage(str(fv.path))
                    tech, dates = {}, {}
                    sha = _hash_files([str(fv.path)])
                    source = str(fv.path)
                    series_uid = ""
                # the study's tag: the one it already has (the same source files), else the next free one among
                # every study of this ID - never another study's (S11: a later export of the same case folder
                # would overwrite the earlier study)
                rows_of_id = [r for r in private_rows + priv_rows if r["anon_id"] == anon]
                tag = next((r["tag"] for r in rows_of_id if r.get("sha256") == sha and r.get("tag")), None)
                study_uid = dates.get("StudyInstanceUID", "")
                same = None if tag or not (study_uid and series_uid) else next(
                    (r for r in rows_of_id if r.get("tag") and r.get("study_uid") == study_uid
                     and r.get("series_uid") == series_uid), None)
                if same is not None:
                    # the same study and series exported again (other file bytes): its own tag (m-3), unless its
                    # voxels differ from the volume already written - then nothing is overwritten
                    prev = dst / f"{anon}_{same['tag']}.nii.gz"
                    if prev.is_file():
                        try:
                            before = _voxels(sitk.ReadImage(str(prev)))
                        except RuntimeError:
                            raise AnonymizeError("the volume written earlier for this study does not read (a run "
                                                 "stopped while writing it?): anonymise it again from the export it "
                                                 "came from (nothing overwritten)") from None
                        if before != _voxels(_to_storage_type(img)):
                            raise AnonymizeError("the same study and series again, with other voxels: check the "
                                                 "export (nothing overwritten)")
                    tag = same["tag"]
                if tag is None:
                    taken = {r.get("tag") for r in rows_of_id}
                    n = 1
                    while (f"cbct{n}" if n > 1 else "cbct") in taken or \
                            (dst / f"{anon}_{'cbct' + str(n) if n > 1 else 'cbct'}.nii.gz").exists():
                        n += 1
                    tag = f"cbct{n}" if n > 1 else "cbct"
                out_name = f"{anon}_{tag}.nii.gz"
                device = {"manufacturer": tech.get("Manufacturer"), "model": tech.get("ManufacturerModelName"),
                          "software_versions": volmeta._text(tech.get("SoftwareVersions"))}
                prof = match_profile(device, profiles)
                rule = unitless_years(prof, P)
                _say_rule_refused(prof, rule, P, said, log)
                # a device whose PatientAge may be counted at another date than the study's: without a birth date
                # it is no age from the adult age on (the user's advice of 12.11.2026; a minor's stays a minor's)
                needs = age_needs_birth_date(device, profiles)
                pc = volmeta.characteristics(fv.header, dates.get("StudyDate", ""), params=P, unitless_years=rule,
                                             age_without_birth_date=needs is None)
                if needs and volmeta.AGE_NEEDS_BIRTH_DATE in pc["warnings"] and f"birth:{needs}" not in said:
                    said.add(f"birth:{needs}")
                    log(f"note: PatientAge without a birth date reads as no age from the adult age on ({needs}) - "
                        "such studies read as unreadable, and the doctor gives the age (confirm-age); under the adult "
                        "age it stays a minor's")
                if img.GetDimension() != 3:  # numeric: three dimensions
                    raise AnonymizeError("expected a 3D volume")
                img = _to_storage_type(img)
                info = image_info(img)
                sane = P["volume_sanity_warnings"]
                if min(info["spacing_mm"]) < float(sane["voxel_min_mm"]) or \
                        max(info["spacing_mm"]) > float(sane["voxel_max_mm"]):
                    warnings.append(f"unusual voxel size {info['spacing_mm']} mm")
                if max(info["fov_mm"]) > float(sane["face_in_fov_mm"]):
                    warnings.append("large field of view: the face is in the volume, "
                                    "never publish it")
                study_date = dates.get("StudyDate", "")
                day = study_day(study_date)
                d = days_from(anchor_of(anon, day), day)
                days = "" if d is None else str(d)
                warnings += pc["warnings"]
                map_rows.append({"anon_id": anon, "jaw": tag, "case": case.key, "source": source,
                                 "sha256": sha, "anonymized_at": now})
                priv_rows.append({"anon_id": anon, "tag": tag, "file": out_name, "case": case.key,
                                  "patient_id": dates.get("PatientID", ""),
                                  "patient_name": dates.get("PatientName", ""),
                                  "study_date": study_date,
                                  "study_uid": dates.get("StudyInstanceUID", ""),
                                  "series_uid": series_uid, "source": source, "sha256": sha,
                                  "anonymized_at": now})
                if not dry_run:
                    # the study is registered before its files are written (as the anchor before them): a run
                    # stopped in between leaves no file whose ID, tag or days the tables do not know
                    _append_csv(mapping_csv, MAPPING_FIELDS, map_rows[-1:])
                    _append_csv(private_csv, PRIVATE_FIELDS, priv_rows[-1:])
                    write_image(img, dst / out_name)
                    write_json(dst / f"{anon}_{tag}.json",
                               volmeta.sidecar(f"{anon}_{tag}", sex=pc["sex"], age=pc["age"], days_from_anchor=days,
                                               tech=tech, info=info, age_source=pc["age_source"],
                                               age_status=pc["age_status"]))
                log(f"[{'plan' if dry_run else 'ok'}] {where} -> {out_name}  ({how or 'new ID'}; "
                    f"{info['size_xyz']} vox, {info['spacing_mm']} mm)")
                crow.update(status="planned" if dry_run else "ok",
                            files=";".join(x for x in (crow["files"], out_name) if x))
                manifest.append({
                    "anon_id": anon, "tag": tag, "file": out_name, "sex": pc["sex"], "age": pc["age"],
                    "manufacturer": tech.get("Manufacturer", ""),
                    "model": tech.get("ManufacturerModelName", ""),
                    "kvp": tech.get("KVP", ""), "tube_current_ma": tech.get("XRayTubeCurrent", ""),
                    "exposure_time_ms": tech.get("ExposureTime", ""),
                    "spacing_mm": ";".join(f"{s:g}" for s in info["spacing_mm"]),
                    "size_xyz": ";".join(str(s) for s in info["size_xyz"]),
                    "fov_mm": ";".join(f"{s:g}" for s in info["fov_mm"]),
                    "pixel_type": img.GetPixelIDTypeAsString(),
                    "days_from_anchor": days, "paired_with_scans": "yes" if paired else "",
                    "warnings": "; ".join(warnings)})
        except Exception as exc:  # noqa: BLE001 - one bad export must not stop the batch
            if getattr(exc, "fatal", False):
                # the ID table cannot be trusted: the run stops - after the cases table and the manifest of what it
                # has written (review N4)
                log(f"[error] {where}: {_error_code(exc)}")
                crow.update(status="error", reason=f"{type(exc).__name__}: {exc}")
                stopped = exc
                break
            code = _error_code(exc)
            log(f"[error] {where}: {code}")
            crow.update(status="error", reason=f"{type(exc).__name__}: {exc}")     # full text: in the clinic only
            manifest.append({"anon_id": "", "tag": "", "file": "", "warnings": f"error: {code}"})
        finally:
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)

    _write_cases(cases_csv, case_rows)
    log(f"case numbers -> case names: {cases_csv.name} next to {mapping_csv.name} (keep it in the clinic)")
    if not dry_run:
        old = _read_csv(dst / "manifest_cbct.csv")
        new = {m["file"]: m for m in manifest if m.get("file")}     # a case twice in an export (a folder and its
        keep = [r for r in old if r.get("file") and r["file"] not in new]          # zip): one row per file
        rows = keep + list(new.values())
        manifest_days(rows, private_rows + priv_rows,
                      (lambda anon, day: anchors.get(anon)) if stopped is not None else anchor_of)
        with open(dst / "manifest_cbct.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    if stopped is not None:
        raise stopped
    return manifest


def manifest_days(rows: list[dict], private_rows: list[dict], anchor_of) -> None:
    """``days_from_anchor`` of every manifest row from the study dates of the private table and the anchors: an
    older manifest's days are never kept, they may count from another day (R-ANON-07)."""
    date_of = {r["file"]: study_day(r.get("study_date")) for r in private_rows if r.get("file")}
    for r in rows:
        day = date_of.get(r.get("file", ""))
        d = days_from(anchor_of(r.get("anon_id", ""), day), day)
        r["days_from_anchor"] = "" if d is None else str(d)


def list_series(src, log=print, cases_csv=None) -> None:
    """Print what an export contains, without patient fields and without case names; ``cases_csv`` (in the
    clinic) gets the case numbers -> names table, the only file written."""
    now = dt.datetime.now().isoformat(timespec="seconds")
    rows = []
    for ci, case in enumerate(discover_cases(src), 1):
        root, tmp = case.path, None
        row = {"case_no": ci, "case": case.key, "status": "listed", "reason": "", "files": "", "at": now}
        rows.append(row)
        try:
            if case.kind == "zip":
                tmp = Path(tempfile.mkdtemp(prefix="dentalct_zip_"))
                _safe_extract(case.path, tmp)
                root = tmp
            if case.kind == "volume":
                img = sitk.ReadImage(str(case.path))
                log(f"case {ci}: volume file {image_info(img)['size_xyz']}")
                continue
            all_series = find_dicom_series(root)
            vols = _volume_series(all_series)
            log(f"case {ci}: {len(all_series)} DICOM series, {len(vols)} 3D")
            row["reason"] = f"{len(all_series)} DICOM series, {len(vols)} 3D"
            for s in all_series:
                t = dicom_tech_info(s.first_header)
                mark = "3D" if s in vols else "--"
                log(f"   [{mark}] {s.n_files} files, {t.get('Modality', '?')}, "
                    f"{t.get('Manufacturer', '')} {t.get('ManufacturerModelName', '')}")
        except Exception as exc:  # noqa: BLE001 - one bad export must not stop the listing
            log(f"[error] case {ci}: {_error_code(exc)}")
            row.update(status="error", reason=f"{type(exc).__name__}: {exc}")
        finally:
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)
    if cases_csv is not None:
        _write_cases(Path(cases_csv), rows)
        log(f"case numbers -> case names: {Path(cases_csv).name} (keep it in the clinic)")
