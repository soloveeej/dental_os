"""`tmjmri phi-audit`: automatic PHI audit of a DICOM folder before any cloud upload.

Checks are modelled on DICOM PS3.15 Annex E (Basic Application Level Confidentiality
Profile): in the basic profile names, IDs and birth dates are emptied or replaced, private
attributes are removed, descriptors are removed unless the Clean Descriptors option is used,
and burned-in identifying text must not be present in pixel data.

Severity:
  leak  - must be fixed before upload (stage-1 gate: zero leaks)
  check - may be a legitimate dummy or a retained option; verify once per dataset
  info  - expected under the options we request from data owners (age, sex)

The report never contains the offending values, only codes, counts and hashed file refs.
"""

from __future__ import annotations

import datetime as _dt
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import pydicom

from .. import __version__
from ..ingest.dicomio import SECONDARY_CAPTURE_PREFIX, iter_candidate_files, read_dataset
from ..ingest.inventory import make_ref

DIRECT = ["PatientBirthDate", "PatientBirthTime", "PatientAddress", "PatientTelephoneNumbers",
          "OtherPatientNames", "PatientMotherBirthName", "PatientBirthName", "MedicalRecordLocator",
          "ResponsiblePerson", "MilitaryRank", "BranchOfService", "PatientReligiousPreference"]
PEOPLE = ["ReferringPhysicianName", "ReferringPhysicianAddress", "ReferringPhysicianTelephoneNumbers",
          "PerformingPhysicianName", "NameOfPhysiciansReadingStudy", "PhysiciansOfRecord", "OperatorsName",
          "RequestingPhysician", "ScheduledPerformingPhysicianName", "ContentCreatorName"]
FREE_TEXT = ["PatientComments", "AdditionalPatientHistory", "ImageComments", "RequestedProcedureComments",
             "Occupation", "RequestedProcedureDescription"]
IDS = ["PatientID", "OtherPatientIDs", "AccessionNumber", "StudyID", "AdmissionID", "IssuerOfPatientID",
       "RequestedProcedureID", "PerformedProcedureStepID"]
INSTITUTION = ["InstitutionName", "InstitutionAddress", "InstitutionalDepartmentName"]
DEVICE = ["StationName", "DeviceSerialNumber"]
DATES = ["StudyDate", "SeriesDate", "AcquisitionDate", "ContentDate", "AcquisitionDateTime",
         "InstanceCreationDate", "StudyTime", "SeriesTime", "AcquisitionTime", "ContentTime"]
CHARACTERISTICS = ["PatientAge", "PatientSex", "PatientSize", "PatientWeight"]
# Kept only under the PS3.15 "Clean Descriptors" option, which the data owner must apply;
# their text is screened because cleaning can fail.
DESCRIPTORS = ["StudyDescription", "SeriesDescription", "ProtocolName", "PerformedProcedureStepDescription",
               "ScheduledProcedureStepDescription"]
_TEXT_DATE = re.compile(r"(?<!\d)(\d{1,2}[./-]\d{1,2}[./-](\d{4}|\d{2})|(19|20)\d{2}[./-]?[01]\d[./-]?[0-3]\d)(?!\d)")

DUMMY_NAMES = {"", "^", "anonymous", "anon", "anonymized", "anonymised", "deidentified", "de-identified",
               "removed", "unknown", "patient", "x", "xx", "xxx", "none", "n/a"}
PSEUDONYM = re.compile(r"^[A-Za-z0-9_-]*\d[A-Za-z0-9_-]*$")
ALLOWABLE = ("dates", "institution", "device")


def _present(ds, keyword: str) -> bool:
    if keyword not in ds:
        return False
    v = ds.get(keyword)
    if v is None:
        return False
    if hasattr(v, "__len__") and not isinstance(v, (bytes, str)):
        return len(v) > 0
    return str(v).strip() not in ("",)


def classify_patient_name(value: Any) -> str | None:
    """None if fine, else a finding code."""
    s = str(value or "").strip()
    if s.lower() in DUMMY_NAMES:
        return None
    if PSEUDONYM.match(s):
        return None
    parts = [p for p in re.split(r"[\^\s]+", s) if p]
    alpha_parts = [p for p in parts if re.search(r"[A-Za-zА-Яа-яІіЇїЄєҐґ]{2,}", p)]
    if len(alpha_parts) >= 2:
        return "patient_name_looks_real"
    return "patient_name_present"


def _descriptor_findings(ds) -> list[tuple[str, str]]:
    """Identifiers inside retained descriptors (the values are never reported)."""
    out: list[tuple[str, str]] = []
    texts = [str(ds.get(kw) or "") for kw in DESCRIPTORS if _present(ds, kw)]
    if not texts:
        return out
    words = {w.lower() for t in texts for w in re.split(r"[^0-9A-Za-zА-Яа-яІіЇїЄєҐґ]+", t) if w}
    name = str(ds.get("PatientName") or "") if _present(ds, "PatientName") else ""
    if name and classify_patient_name(name) == "patient_name_looks_real":
        parts = {p.lower() for p in re.split(r"[\^\s]+", name) if len(p) >= 3}
        if parts & words:
            out.append(("leak", "descriptor_contains_patient_name"))
    pid = str(ds.get("PatientID") or "").strip().lower() if _present(ds, "PatientID") else ""
    if len(pid) >= 3 and any(pid in t.lower() for t in texts):
        out.append(("check", "descriptor_contains_patient_id"))
    if any(_TEXT_DATE.search(t) for t in texts):
        out.append(("check", "descriptor_contains_date"))
    if any("^" in t for t in texts):
        out.append(("check", "descriptor_contains_person_name_separator"))
    return out


# source codes that concern the pixels: rewriting headers cannot remove them, OCR must run
PIXEL_SOURCE_CODES = {"burned_in_annotation_yes", "secondary_capture_may_contain_burned_in_text"}


def is_identifying(code: str, severity: str, acknowledged: set[str]) -> bool:
    """Decision 2026-11-03, item 7: any identifying finding in the source counts - a leak, and a
    'check' finding (identifiers, dates not retained by agreement, identifiers inside
    descriptors) unless the manifest acknowledges that code for this dataset (e.g. the owner's
    pseudonymous PatientID). A secondary capture only *may* hold text in its pixels: it is
    never imported (not an MR object) and makes OCR a gate condition instead."""
    if severity == "leak":
        return True
    return severity == "check" and code not in acknowledged and code not in PIXEL_SOURCE_CODES


def identifying_codes(ds, allow: set[str], acknowledged: set[str]) -> list[str]:
    """The identifying finding codes of one dataset (``is_identifying``); values never returned."""
    return sorted({code for sev, code in audit_dataset(ds, allow) if is_identifying(code, sev, acknowledged)})


def audit_dataset(ds, allow: set[str]) -> list[tuple[str, str]]:
    """(severity, code) findings for one dataset."""
    out: list[tuple[str, str]] = []
    if _present(ds, "PatientName"):
        code = classify_patient_name(ds.get("PatientName"))
        if code == "patient_name_looks_real":
            out.append(("leak", code))
        elif code:
            out.append(("check", code))
    out += _descriptor_findings(ds)
    for kw in DIRECT:
        if _present(ds, kw):
            out.append(("leak", f"{kw.lower()}_present"))
    for kw in PEOPLE:
        if _present(ds, kw):
            out.append(("leak", f"{kw.lower()}_present"))
    for kw in FREE_TEXT:
        if _present(ds, kw):
            out.append(("leak", f"{kw.lower()}_present"))
    for kw in IDS:
        if _present(ds, kw):
            out.append(("check", f"{kw.lower()}_present"))
    for group, kws in (("institution", INSTITUTION), ("device", DEVICE)):
        for kw in kws:
            if _present(ds, kw):
                out.append(("info" if group in allow else "leak", f"{kw.lower()}_present"))
    for kw in DATES:
        if _present(ds, kw):
            out.append(("info" if "dates" in allow else "check", f"{kw.lower()}_present"))
    for kw in CHARACTERISTICS:
        if _present(ds, kw):
            out.append(("info", f"{kw.lower()}_present"))
    if any(elem.tag.is_private for elem in ds.iterall()):
        out.append(("leak", "private_attributes_present"))
    if str(ds.get("BurnedInAnnotation", "") or "").upper() == "YES":
        out.append(("leak", "burned_in_annotation_yes"))
    if str(ds.get("SOPClassUID", "")).startswith(SECONDARY_CAPTURE_PREFIX):
        out.append(("check", "secondary_capture_may_contain_burned_in_text"))
    return out


# ------------------------------------------------------------------------- OCR
_TOKEN = re.compile(r"[A-Za-zА-Яа-яІіЇїЄєҐґ0-9]{3,}")
_DATE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b")


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


def _to_png(arr, path: Path) -> None:
    import numpy as np
    from PIL import Image

    a = np.asarray(arr, dtype=float)
    lo, hi = np.percentile(a, 1), np.percentile(a, 99.5)
    if hi <= lo:
        hi = lo + 1.0
    a8 = np.clip((a - lo) / (hi - lo) * 255.0, 0, 255).astype("uint8")
    img = Image.fromarray(a8)
    if max(img.size) < 1000:
        scale = int(np.ceil(1000 / max(img.size)))
        img = img.resize((img.size[0] * scale, img.size[1] * scale), Image.Resampling.BICUBIC)
    img.save(path)


def ocr_text_tokens(arr, timeout_s: int = 60) -> list[str]:
    """Suspicious tokens found by tesseract (never returned to the report, only counted)."""
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "frame.png"
        _to_png(arr, png)
        res = subprocess.run(["tesseract", str(png), "stdout", "--psm", "11"], capture_output=True,
                             text=True, timeout=timeout_s, check=False)
    text = res.stdout or ""
    toks = [t for t in _TOKEN.findall(text) if sum(ch.isalpha() for ch in t) >= 3]
    toks += _DATE.findall(text)
    return toks


def _ocr_frames(path: Path, max_frames: int = 3):
    ds = pydicom.dcmread(path)
    arr = ds.pixel_array
    if arr.ndim == 2:
        return [arr]
    n = arr.shape[0]
    idx = sorted({0, n // 2, n - 1})[:max_frames]
    return [arr[i] for i in idx]


# ------------------------------------------------------------------------- audit
def audit_folder(root: str | Path, allow: set[str] | None = None, ocr: bool = False,
                 salt: str = "phi-audit") -> dict[str, Any]:
    root = Path(root)
    allow = set(allow or set())
    unknown = allow - set(ALLOWABLE)
    if unknown:
        raise ValueError(f"unknown --allow values {sorted(unknown)}; allowed: {ALLOWABLE}")
    counts: dict[tuple[str, str], list[str]] = defaultdict(list)
    n_files = 0
    by_series: dict[str, list[Path]] = defaultdict(list)
    for path in iter_candidate_files(root):
        ds = read_dataset(path)
        if ds is None:
            continue
        n_files += 1
        ref = make_ref("fi", str(path.relative_to(root)), salt)
        for sev, code in audit_dataset(ds, allow):
            counts[(sev, code)].append(ref)
        by_series[str(ds.get("SeriesInstanceUID", "") or path.parent)].append(path)

    ocr_report: dict[str, Any] = {"enabled": bool(ocr), "available": ocr_available(),
                                  "series_checked": 0, "suspected": 0, "skipped": 0}
    if ocr and ocr_report["available"]:
        for paths in by_series.values():
            paths = sorted(paths)
            sample = sorted({paths[0], paths[len(paths) // 2], paths[-1]})
            suspected = False
            try:
                for p in sample:
                    for frame in _ocr_frames(p):
                        if ocr_text_tokens(frame):
                            suspected = True
                            break
                    if suspected:
                        break
            except Exception:
                ocr_report["skipped"] += 1
                continue
            ocr_report["series_checked"] += 1
            if suspected:
                ocr_report["suspected"] += 1
                counts[("leak", "burned_in_text_suspected_by_ocr")].append(
                    make_ref("fi", str(sample[0].relative_to(root)), salt))
    findings = [{"severity": sev, "code": code, "count": len(refs), "file_refs": refs[:10]}
                for (sev, code), refs in sorted(counts.items(), key=lambda kv: ({"leak": 0, "check": 1, "info": 2}[kv[0][0]], kv[0][1]))]
    return {
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "software": {"name": "dental-tmj-mri", "version": __version__},
        "profile": "DICOM PS3.15 Annex E basic profile (subset); allowed options: " + (",".join(sorted(allow)) or "none"),
        "files_audited": n_files,
        "leaks": sum(f["count"] for f in findings if f["severity"] == "leak"),
        "checks": sum(f["count"] for f in findings if f["severity"] == "check"),
        "findings": findings,
        "ocr": ocr_report,
    }
