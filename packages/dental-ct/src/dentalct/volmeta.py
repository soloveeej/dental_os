"""De-identified metadata of a volume: the sidecar the anonymiser writes next to each NIfTI.

PS3.15 Annex E, Basic Application Level Confidentiality Profile with two options (R-ANON-01):

* **Retain Patient Characteristics** - only sex and the age at the study, never the birth date (the option
  would also allow ethnic group, size, weight, smoking and pregnancy status: they are dropped).  The age is
  in years from 18 years on and in months below (DICOM AS strings: ``034Y``, ``150M``);
* **Retain Longitudinal Temporal Information with Modified Dates** - stricter than shifted dates: the
  shareable files carry no date at all, only the number of days since the patient's first CBCT.  A date
  shift shared with aligner-seg (R-ANON-07, scan-to-CBCT intervals) is not done yet.

The sidecar ``<ID>_<tag>.json`` (``ct_volume.v1``) holds these, the device and the acquisition settings, and
the defacing state (R-ANON-02: a volume leaves the clinic only defaced).  It carries no name, ID, date or UID
of the patient or the study; the in-clinic tables hold those.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from .ids import strip_volume_name
from .io import strip_volume_ext

SCHEMA = "ct_volume.v1"
ADULT_YEARS = 18                       # PS3.15 option as R-ANON-01 states it: months below 18 years
AGE = re.compile(r"^(\d{3})([DWMY])$")
# what exports write besides the AS form: 17Y, 17 Y, 0017Y, 15 years, 17yrs, 1.5Y, 17
LOOSE_AGE = re.compile(r"^(\d{1,4}(?:[.,]\d+)?)\s*(Y|YRS?|YEARS?|M|MOS?|MONTHS?|W|WKS?|WEEKS?|D|DAYS?)?\.?$")
SEXES = ("M", "F", "O")
PROFILE = ("PS3.15 Annex E Basic Application Level Confidentiality Profile; Retain Patient Characteristics "
           "Option; Retain Longitudinal Temporal Information with Modified Dates Option (days since the first "
           "CBCT)")
# the only attributes of PS3.15 Table E.1-1 whose value reaches the shareable files: both are K in the Retain
# Patient Characteristics option (the test reads the table, tests/data/ps3_15_table_e1_1.csv).  The study date
# (C in the Modified Dates option) reaches them only as days since the first CBCT; the birth date is read to
# compute the age and dropped.
KEPT_ATTRIBUTES = {"(0010,0040)": "PatientSex", "(0010,1010)": "PatientAge"}
MINOR_IN_YEARS = "age of a minor in whole years only (header PatientAge): the months are unknown"
AGE_UNKNOWN = "age unknown: the dentition check relies on the image alone"
AGE_NO_UNIT = "header PatientAge without a unit: under 18 read as years (a minor whatever the unit), else unknown"
AGE_UNREADABLE = "header PatientAge present but unreadable: the age is unknown"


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
    """Retain Patient Characteristics for one study: ``{"sex", "age", "age_source", "warnings"}``.  The age is
    computed from the birth and study dates (``age_source`` ``birth_and_study_dates``), else taken from the
    header's PatientAge (``header_patient_age``); a minor's header age in whole years is kept as it is, with a
    warning, since its months are unknown (R-ANON-01 wants months below 18)."""
    def g(k):
        v = getattr(hdr, k, "") if hdr is not None else ""
        return str(v or "").strip()

    sex = sex_code(g("PatientSex"))
    age, source = age_string(g("PatientBirthDate"), study_date), "birth_and_study_dates"
    warnings = []
    if not age:
        (age, warnings), source = header_age(g("PatientAge")), "header_patient_age"
    if not age:
        source = None
        warnings.append(AGE_UNKNOWN)
    elif source == "header_patient_age" and age.endswith("Y") and age_years(age) < ADULT_YEARS:
        warnings.append(MINOR_IN_YEARS)
    return {"sex": sex, "age": age, "age_source": source, "warnings": warnings}


def _text(v) -> str | None:
    if isinstance(v, (list, tuple)):
        v = "\\".join(str(x) for x in v)           # DICOM's multi-value separator
    v = str(v or "").strip()
    return v or None


def sidecar(study_id: str, *, sex: str, age: str, days_from_first: str, tech: dict, info: dict,
            age_source: str | None = None) -> dict:
    return {"schema_version": SCHEMA, "study_id": study_id,
            "patient": {"sex": sex or None, "age": age or None, "age_source": age_source if age else None},
            "days_from_first_cbct": int(days_from_first) if str(days_from_first).isdigit() else None,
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


def read_sidecar(image_path: str | Path) -> dict | None:
    """The sidecar of a volume, or None when there is none."""
    p = sidecar_path(image_path)
    if not p.is_file():
        return None
    doc = json.loads(p.read_text(encoding="utf-8"))
    return doc if isinstance(doc, dict) and doc.get("schema_version") == SCHEMA else None
