"""`tmjmri phi-audit`: automatic PHI audit of a DICOM folder before any cloud upload.

Checks are modelled on DICOM PS3.15 Annex E (Basic Application Level Confidentiality
Profile): in the basic profile names, IDs and birth dates are emptied or replaced, private
attributes are removed, descriptors are removed unless the Clean Descriptors option is used,
and burned-in identifying text must not be present in pixel data.

Severity:
  leak  - must be fixed before upload (stage-1 gate: zero leaks)
  check - may be a legitimate dummy or a retained option; verify once per dataset
  info  - expected under the options we request from data owners (age, sex)

Since 2026-11-18 (independent audit, finding P2-01) the whole dataset is walked, nested
sequences included, and every attribute of PS3.15 Table E.1-1 (``ps3_15_table_e1_1.json``,
edition 2024b) is screened, not only the lists below:
  - the attributes of the lists keep their severity; inside a sequence their code ends in
    ``_in_sequence`` (a manifest that acknowledges the pseudonymous top-level PatientID does not
    acknowledge another ID nested in OtherPatientIDsSequence);
  - a person's name (VR PN) anywhere is classified like PatientName: a real-looking name is a leak;
  - any other attribute of the table that is present and not empty is a ``check`` - the profile
    removes, empties or replaces it - unless it is a UID the profile replaces (action U), or an
    option the manifest declares retains it (dates, institution, device);
  - the overlay planes (60xx) and curves (50xx) of the table are a ``check`` as well.

The report never contains the offending values, only codes, counts and hashed file refs.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import pydicom
from pydicom.datadict import keyword_for_tag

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
_LISTED = {kw: sev for kws, sev in ((DIRECT, "leak"), (PEOPLE, "leak"), (FREE_TEXT, "leak"), (IDS, "check"))
           for kw in kws}


def _table_e1_1() -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    """Rows of PS3.15 Table E.1-1 by tag, and the repeating groups (50xx, 60xx) by (mask, element)."""
    rows = json.loads((Path(__file__).with_name("ps3_15_table_e1_1.json")).read_text(encoding="utf-8"))["rows"]
    exact, groups = {}, {}
    for r in rows:
        t = r["tag"]
        if t[2:4] == "XX":                       # 50XX,XXXX and 60XX,eeee
            groups[(int(t[:2], 16), None if t[4:] == "XXXX" else int(t[4:], 16))] = r
        else:
            exact[int(t, 16)] = r
    return exact, groups


E1_1, E1_1_GROUPS = _table_e1_1()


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


def _filled(elem) -> bool:
    v = elem.value
    if v is None:
        return False
    if elem.VR == "SQ":
        return len(v) > 0
    if isinstance(v, (bytes, bytearray)):
        return len(v.strip(b"\x00 ")) > 0
    if hasattr(v, "__len__") and not isinstance(v, str):
        return any(str(x).strip() for x in v)
    return str(v).strip() != ""


def _walk(ds, nested: bool = False):
    """(element, inside a sequence) for every element of the dataset and of its sequences."""
    for elem in ds:
        yield elem, nested
        if elem.VR == "SQ" and elem.value:
            for item in elem.value:
                yield from _walk(item, True)


def _table_row(tag) -> dict[str, Any] | None:
    row = E1_1.get(int(tag))
    if row is None and tag.group >> 8 in (0x50, 0x60) and tag.group % 2 == 0:
        row = E1_1_GROUPS.get((tag.group >> 8, tag.element)) or E1_1_GROUPS.get((tag.group >> 8, None))
    return row


def _table_severity(row: dict[str, Any], allow: set[str]) -> str | None:
    """None when the profile keeps the attribute: a UID it replaces, or an option retained."""
    if set(row["basic"].replace("*", "").split("/")) <= {"U"} or "U*" in row["basic"]:
        return None
    for option in ("dates", "institution", "device"):
        if row["options"].get(option) == "K" and option in allow:
            return "info"
    return "check"


def _deep_findings(ds, allow: set[str]) -> set[tuple[str, str]]:
    """Findings of the whole walk that the top-level checks of ``audit_dataset`` do not make."""
    out: set[tuple[str, str]] = set()
    covered = set(DIRECT + PEOPLE + FREE_TEXT + IDS + INSTITUTION + DEVICE + DATES + CHARACTERISTICS + DESCRIPTORS)
    for elem, nested in _walk(ds):
        if elem.tag.is_private or not _filled(elem):
            continue
        kw = keyword_for_tag(elem.tag) or ""
        suffix = "_in_sequence" if nested else ""
        if elem.VR == "PN" and (nested or kw != "PatientName"):
            for name in (elem.value if elem.VM > 1 else [elem.value]):
                code = classify_patient_name(name)
                if code == "patient_name_looks_real":
                    out.add(("leak", f"person_name_looks_real{suffix}"))
                elif code:
                    out.add(("check", f"person_name_present{suffix}"))
        if not nested and kw in covered | {"PatientName"}:
            continue                             # the top-level checks below decide these
        if kw in _LISTED:
            out.add((_LISTED[kw], f"{kw.lower()}_present{suffix}"))
            continue
        if kw in INSTITUTION or kw in DEVICE:
            group = "institution" if kw in INSTITUTION else "device"
            out.add(("info" if group in allow else "leak", f"{kw.lower()}_present{suffix}"))
            continue
        if kw in DATES:
            out.add(("info" if "dates" in allow else "check", f"{kw.lower()}_present{suffix}"))
            continue
        if kw in CHARACTERISTICS:
            out.add(("info", f"{kw.lower()}_present{suffix}"))
            continue
        row = _table_row(elem.tag)
        if row is None or elem.VR == "PN":
            continue
        sev = _table_severity(row, allow)
        if sev:
            name = (kw or row["keyword"]).lower().replace(" ", "_")
            out.add((sev, f"{name}_present{suffix}"))
    return out


def audit_dataset(ds, allow: set[str]) -> list[tuple[str, str]]:
    """(severity, code) findings for one dataset (the whole dataset, nested sequences included)."""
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
    out += sorted(_deep_findings(ds, allow) - set(out))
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
