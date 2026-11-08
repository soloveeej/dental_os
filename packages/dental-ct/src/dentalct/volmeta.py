"""De-identified metadata of a volume: the sidecar the anonymiser writes next to each NIfTI.

PS3.15 Annex E, Basic Application Level Confidentiality Profile with two options (R-ANON-01):

* **Retain Patient Characteristics** - only sex and the age at the study, never the birth date (the option
  would also allow ethnic group, size, weight, smoking and pregnancy status: they are dropped).  The age is
  in years from 18 years on and in months below (DICOM AS strings: ``034Y``, ``150M``);
* **Retain Longitudinal Temporal Information with Modified Dates** - stricter than shifted dates: the
  shareable files carry no date at all, only the days from the patient's anchor date, which the shared ID table
  keeps in the clinic for every module (R-ANON-07, ``anchor.py``; the user's decision of 08.11.2026): a scan's and
  a CBCT's days give their interval, and an older study found later gets negative days instead of moving the days
  already written.

The sidecar ``<ID>_<tag>.json`` (``ct_volume.v2``) holds these, the device and the acquisition settings, and
the defacing state (R-ANON-02: a volume leaves the clinic only defaced).  It carries no name, ID, date or UID
of the patient or the study; the in-clinic tables hold those.  ``ct_volume.v1`` counted the days from the first
CBCT: every reader refuses it until ``dentalct migrate`` rewrites it in the clinic, so the two counts never mix
unnoticed.  ``patient.age_status`` says whether the age is known, unknown, or present in the header but unreadable
(the user's decision of 08.11.2026: unreadable blocks the numbering as a minor's age does).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from .ids import strip_volume_name
from .io import strip_volume_ext

SCHEMA = "ct_volume.v2"
OLD_SCHEMAS = {"ct_volume.v1": "days since the patient's first CBCT"}
# unverified: written only by ``dentalct migrate`` for a v1 sidecar without an age whose export is gone and whose
# status no record says - versions before 0.2.0.dev5 did not note an unreadable header age; it blocks like unreadable
AGE_STATUSES = ("known", "unknown", "unreadable", "unverified")
BLOCKING_AGE_STATUSES = ("unreadable", "unverified")
ADULT_YEARS = 18                       # PS3.15 option as R-ANON-01 states it: months below 18 years
AGE = re.compile(r"^(\d{3})([DWMY])$")
# what exports write besides the AS form: 17Y, 17 Y, 0017Y, 15 years, 17yrs, 1.5Y, 17
LOOSE_AGE = re.compile(r"^(\d{1,4}(?:[.,]\d+)?)\s*(Y|YRS?|YEARS?|M|MOS?|MONTHS?|W|WKS?|WEEKS?|D|DAYS?)?\.?$")
SEXES = ("M", "F", "O")
PROFILE = ("PS3.15 Annex E Basic Application Level Confidentiality Profile; Retain Patient Characteristics "
           "Option; Retain Longitudinal Temporal Information with Modified Dates Option (days from the patient's "
           "anchor date in the clinic's ID table)")
# the only attributes of PS3.15 Table E.1-1 whose value reaches the shareable files: both are K in the Retain
# Patient Characteristics option (the test reads the table, tests/data/ps3_15_table_e1_1.csv).  The study date
# (C in the Modified Dates option) reaches them only as days from the patient's anchor; the birth date is read to
# compute the age and dropped.
KEPT_ATTRIBUTES = {"(0010,0040)": "PatientSex", "(0010,1010)": "PatientAge"}
MINOR_IN_YEARS = "age of a minor in whole years only (header PatientAge): the months are unknown"
AGE_UNKNOWN = "age unknown: the dentition check relies on the image alone"
AGE_NO_UNIT = "header PatientAge without a unit: under 18 read as years (a minor whatever the unit), else unknown"
AGE_UNREADABLE = "header PatientAge present but unreadable: the age is unknown"     # status 'unreadable'


class SidecarError(ValueError):
    """A file where the anonymiser's sidecar belongs that is not a ct_volume.v2 sidecar; the text names the file
    only when its name is a study ID (a pseudonym)."""


class OldSidecarError(SidecarError):
    """A sidecar of an earlier format (``ct_volume.v1``): ``dentalct migrate`` first."""


class ForeignSidecarError(SidecarError):
    """A JSON file in the sidecar's place that the anonymiser did not write (or that does not read)."""


def _date(s: str) -> dt.date | None:
    try:
        return dt.datetime.strptime(str(s).strip()[:8], "%Y%m%d").date()
    except ValueError:
        return None


def age_string(birth_date: str, study_date: str, dicom_age: str = "") -> str:
    """DICOM AS age at the study: years from 18 on, months below.  From the birth and study dates when both
    are valid, else the header's PatientAge as it is; '' when neither is known."""
    b, s = _date(birth_date), _date(study_date)
    if b and s and s >= b:
        years = s.year - b.year - ((s.month, s.day) < (b.month, b.day))
        if years >= ADULT_YEARS:
            return f"{years:03d}Y"
        months = (s.year - b.year) * 12 + (s.month - b.month) - (s.day < b.day)
        return f"{months:03d}M"
    return header_age(dicom_age)[0]


def header_age(text) -> tuple[str, list[str]]:
    """The header's PatientAge as an AS string, read leniently (m5): ``17Y``, ``17 Y``, ``0017Y``, ``15 years``,
    ``17yrs`` -> ``017Y``; a fraction of a year under 18 in months (``1.5Y`` -> ``018M``).  A number without a unit
    is a minor's age whatever its unit when it is under 18 (kept in years, with a warning) and unknown otherwise
    (34 could be months); text that reads as no age is unknown, with a warning."""
    t = re.sub(r"\s+", " ", str(text or "").strip().upper())
    if not t:
        return "", []
    m = LOOSE_AGE.match(t)
    if not m:
        return "", [AGE_UNREADABLE]
    n, unit = float(m.group(1).replace(",", ".")), (m.group(2) or "")[:1]
    if not unit:
        return (f"{int(n):03d}Y" if n < ADULT_YEARS else ""), [AGE_NO_UNIT]
    if unit == "Y" and n < ADULT_YEARS and not n.is_integer():
        unit, n = "M", n * 12                       # below 18 the months are what the profile keeps
    if int(n) > 999:
        return "", [AGE_UNREADABLE]
    return f"{int(n):03d}{unit}", []


def age_years(age: str | None) -> float | None:
    """Years from a DICOM AS age string; None when unknown."""
    m = AGE.match(str(age or "").strip().upper())
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return {"Y": float(n), "M": n / 12.0, "W": n * 7 / 365.25, "D": n / 365.25}[unit]


def sex_code(sex: str) -> str:
    s = str(sex or "").strip().upper()
    return s if s in SEXES else ""


def characteristics(hdr, study_date: str) -> dict:
    """Retain Patient Characteristics for one study: ``{"sex", "age", "age_source", "age_status", "warnings"}``.
    The age is computed from the birth and study dates (``age_source`` ``birth_and_study_dates``), else taken from
    the header's PatientAge (``header_patient_age``); a minor's header age in whole years is kept as it is, with a
    warning, since its months are unknown (R-ANON-01 wants months below 18).  ``age_status``: ``known``,
    ``unreadable`` (a PatientAge that reads as no age - it blocks the numbering, the decision of 08.11.2026) or
    ``unknown`` (no age at all, or a number without a unit from 18 on, which may be months)."""
    def g(k):
        v = getattr(hdr, k, "") if hdr is not None else ""
        return str(v or "").strip()

    sex = sex_code(g("PatientSex"))
    age, source = age_string(g("PatientBirthDate"), study_date), "birth_and_study_dates"
    warnings = []
    if not age:
        (age, warnings), source = header_age(g("PatientAge")), "header_patient_age"
    status = "known" if age else "unreadable" if AGE_UNREADABLE in warnings else "unknown"
    if not age:
        source = None
        warnings.append(AGE_UNKNOWN)
    elif source == "header_patient_age" and age.endswith("Y") and age_years(age) < ADULT_YEARS:
        warnings.append(MINOR_IN_YEARS)
    return {"sex": sex, "age": age, "age_source": source, "age_status": status, "warnings": warnings}


def _text(v) -> str | None:
    if isinstance(v, (list, tuple)):
        v = "\\".join(str(x) for x in v)           # DICOM's multi-value separator
    v = str(v or "").strip()
    return v or None


def _days(v) -> int | None:
    s = str("" if v is None else v).strip()
    return int(s) if re.fullmatch(r"-?\d+", s) else None


def sidecar(study_id: str, *, sex: str, age: str, days_from_anchor, tech: dict, info: dict,
            age_source: str | None = None, age_status: str | None = None) -> dict:
    status = "known" if age else (age_status if age_status in ("unknown", *BLOCKING_AGE_STATUSES) else "unknown")
    return {"schema_version": SCHEMA, "study_id": study_id,
            "patient": {"sex": sex or None, "age": age or None, "age_source": age_source if age else None,
                        "age_status": status},
            "days_from_anchor": _days(days_from_anchor),
            "device": {"manufacturer": tech.get("Manufacturer") or None,
                       "model": tech.get("ManufacturerModelName") or None,
                       # (0018,1020) Software Versions - not in PS3.15 Table E.1-1; part of the export path a
                       # device profile is verified for (R-QA-04; which fields identify the path: OQ23)
                       "software_versions": _text(tech.get("SoftwareVersions"))},
            "acquisition": {"kvp": tech.get("KVP") or None, "tube_current_ma": tech.get("XRayTubeCurrent") or None,
                            "exposure_time_ms": tech.get("ExposureTime") or None},
            "geometry": {"spacing_mm": info.get("spacing_mm"), "size_xyz": info.get("size_xyz"),
                         "fov_mm": info.get("fov_mm")},
            "deidentification": {"profile": PROFILE, "defaced": False, "recognizable_visual_features": "YES"}}


def sidecar_path(image_path: str | Path) -> Path:
    """Where the sidecar of a volume lies: ``<ID>_<tag>.json`` next to it (also for ``<ID>_<tag>_image``)."""
    p = Path(image_path)
    return p.with_name(strip_volume_name(strip_volume_ext(p.name)) + ".json")


def _shown(p: Path) -> str:
    """The sidecar's file name for a message - only when it is a study ID (privacy rule: no raw file names)."""
    from .ids import CLINIC

    stem = p.name[: -len(".json")] if p.name.endswith(".json") else p.name
    if CLINIC.match(stem) or re.fullmatch(r"phantom-[A-Za-z0-9][A-Za-z0-9_-]{0,63}", stem):
        return p.name
    return "the JSON file next to it"


def read_sidecar(image_path: str | Path, foreign_ok: bool = False) -> dict | None:
    """The sidecar of a volume, or None when there is none.  A file in its place that is not a ct_volume.v2
    sidecar raises instead of reading as no sidecar (its age would be dropped): ``ct_volume.v1`` counted the days
    from the first CBCT and waits for ``dentalct migrate`` (``OldSidecarError``); anything else is not the
    anonymiser's (``ForeignSidecarError``) - read as no sidecar only with ``foreign_ok`` (a phantom's or an open
    dataset's volume, whose neighbours may be a converter's JSON; never a clinic study's)."""
    p = sidecar_path(image_path)
    if not p.is_file():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        if foreign_ok:
            return None
        raise ForeignSidecarError(f"{_shown(p)} does not read as the anonymiser's sidecar") from None
    version = doc.get("schema_version") if isinstance(doc, dict) else None
    if version == SCHEMA:
        return doc
    if version in OLD_SCHEMAS:
        raise OldSidecarError(f"{_shown(p)} is {version} ({OLD_SCHEMAS[version]}): migrate it in the clinic first "
                              "- dentalct migrate --mapping <ids.csv> <its folder>")
    if foreign_ok:
        return None
    raise ForeignSidecarError(f"{_shown(p)} is not a sidecar the anonymiser writes ({SCHEMA})")


def sidecar_version(path: str | Path) -> str | None:
    """``schema_version`` of a JSON file, or None when it does not read as one."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    v = doc.get("schema_version") if isinstance(doc, dict) else None
    return v if isinstance(v, str) else None


def patient_age(meta: dict | None) -> tuple[str | None, str | None, str | None]:
    """``(age, source, status)`` of a study from its sidecar, for the dentition check: the age (DICOM AS) or None,
    ``"sidecar"`` when the age came from it, and ``age_status`` (None without a sidecar)."""
    p = (meta or {}).get("patient") or {}
    age = p.get("age") or None
    status = p.get("age_status") if meta is not None else None
    return age, ("sidecar" if age else None), status
