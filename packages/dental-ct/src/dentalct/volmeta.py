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

The sidecar ``<ID>_<tag>.json`` (``ct_volume.v3``) holds these, the device and the acquisition settings, and
the defacing state (R-ANON-02: a volume leaves the clinic only defaced).  It carries no name, ID, date or UID
of the patient or the study; the in-clinic tables hold those.  ``patient.age_status`` (the user's decisions of
08.11.2026): ``known``; ``unknown`` only when the header holds no age data at all (no birth date, no PatientAge);
``unreadable`` when it holds some but no unambiguous age at the study follows from them - a PatientAge that does
not read, a number without a unit from 18 on (years or months?  under 18 it is a minor's age whatever its unit; a
device profile verified for it reads it as years), a birth date in another form or after the study, a birth date and
a PatientAge on different sides of 18, an age over the plausible maximum (protective parameter
``age_plausible_max_years``); it blocks the numbering as a minor's age does.  Earlier formats are refused by every
reader until ``dentalct migrate`` rewrites them in the clinic, so nothing of theirs mixes in unnoticed:
``ct_volume.v1`` counted the days from the first CBCT, ``ct_volume.v2`` wrote ``unknown`` for some ages ``v3`` calls
unreadable.  From 0.2.0.dev10 on a sidecar says which version wrote or rewrote it (``written_by``, the user's decision
of 11.11.2026): ``ct_volume.v3`` without that mark was written by 0.2.0.dev8 or dev9, and ``dentalct migrate`` reads
it again as it reads ``v2``.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from .ids import strip_volume_name
from .io import strip_volume_ext

SCHEMA = "ct_volume.v3"
OLD_SCHEMAS = {"ct_volume.v1": "days since the patient's first CBCT",
               "ct_volume.v2": "age statuses of the rules before the decisions of 08.11.2026 evening: a number "
                               "without a unit from 18 on or a birth date that did not read was 'unknown'"}
# unverified: written only by ``dentalct migrate`` for a sidecar of an earlier format (v1, v2) whose export is gone
# or was de-identified elsewhere - without an age when no record says why, or with an adult's age it cannot check
# again (the user's decision of 09.11.2026); versions before 0.2.0.dev5 did not note an unreadable header age, and
# the earlier formats did not check the birth date against PatientAge; it blocks like unreadable
AGE_STATUSES = ("known", "unknown", "unreadable", "unverified")
BLOCKING_AGE_STATUSES = ("unreadable", "unverified")
# not a sidecar's status (never written into one): a clinic study whose anonymiser's sidecar is not next to it -
# nothing shows whether its header had an age, so it blocks as unverified does (recheck N2)
NO_SIDECAR = "no_sidecar"
# the AS form of R-ANON-01 (the PS3.15 option it states): an age in months below 18 years - a format of the
# requirement, not the dentition rule's adult age, which is dentition_adult_age_years of configs/thresholds.yaml (the
# warnings about a minor's age read that one: dental-ct audit of 17.11.2026, P3-05)
ADULT_YEARS = 18
AGE = re.compile(r"^(\d{3})([DWMY])$")
# what exports write besides the AS form: 17Y, 17 Y, 0017Y, 15 years, 17yrs, 1.5Y, 17
LOOSE_AGE = re.compile(r"^(\d{1,4}(?:[.,]\d+)?)\s*(Y|YRS?|YEARS?|M|MOS?|MONTHS?|W|WKS?|WEEKS?|D|DAYS?)?\.?$")
SEXES = ("M", "F", "O")
WRITTEN_BY = re.compile(r"^dental-ct \d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?$")
# a ct_volume.v3 without the version mark: written by 0.2.0.dev8 or dev9, whose migrate kept an adult's age of an
# earlier sidecar without its export ``known`` - read by no command until ``dentalct migrate`` rewrites it, as v1 and
# v2 are (the user's decision of 11.11.2026: not to rely on memory whether that migrate ran; review S3)
UNMARKED = "written by 0.2.0.dev8 or dev9 without the version mark, whose migrate kept an adult's age without its " \
           "export known"


def written_by() -> str:
    """The version mark of a sidecar this version writes or rewrites (the user's decision of 11.11.2026)."""
    from importlib import metadata

    try:
        return f"dental-ct {metadata.version('dental-ct')}"
    except metadata.PackageNotFoundError:
        return "dental-ct unknown"


def marked(doc) -> bool:
    """A sidecar that says which version wrote it (from 0.2.0.dev10 on; dev8 and dev9 wrote ``v3`` without it)."""
    return isinstance(doc, dict) and isinstance(doc.get("written_by"), str) and \
        bool(WRITTEN_BY.match(doc["written_by"]))


PROFILE = ("PS3.15 Annex E Basic Application Level Confidentiality Profile; Retain Patient Characteristics "
           "Option; Retain Longitudinal Temporal Information with Modified Dates Option (days from the patient's "
           "anchor date in the clinic's ID table)")
# the only attributes of PS3.15 Table E.1-1 whose value reaches the shareable files: both are K in the Retain
# Patient Characteristics option (the test reads the table, tests/data/ps3_15_table_e1_1.csv).  The study date
# (C in the Modified Dates option) reaches them only as days from the patient's anchor; the birth date is read to
# compute the age and dropped.
KEPT_ATTRIBUTES = {"(0010,0040)": "PatientSex", "(0010,1010)": "PatientAge"}
MINOR_IN_YEARS = "age of a minor in whole years only (header PatientAge): the months are unknown"
AGE_UNKNOWN = "age unknown: the dentition check relies on the image alone"          # no age data at all
AGE_NO_UNIT = ("header PatientAge without a unit (years or months?): under the adult age (dentition_adult_age_years) "
               "a minor's age whatever the unit, from it on unreadable - a device profile verified for it reads it as "
               "years")
AGE_DEVICE_RULE = ("header PatientAge without a unit read as years by a device profile "
                   "(patient_age.unitless_number_is_years)")
AGE_UNREADABLE = "header PatientAge present but unreadable"                         # status 'unreadable'
AGE_BIRTH_UNREADABLE = ("header birth date present but no age at the study follows from it (only YYYYMMDD, "
                        "YYYY-MM-DD and YYYY.MM.DD read, not after the study, and the study's date is needed)")
AGE_BIRTH_IMPLAUSIBLE = ("header birth date gives an age over the plausible maximum (age_plausible_max_years - a "
                         "placeholder date?): not used")
AGE_CONFLICT = ("the birth date and PatientAge give ages on different sides of the adult age "
                "(dentition_adult_age_years): unreadable")
AGE_IMPLAUSIBLE = "age over the plausible maximum (age_plausible_max_years): read as unreadable"
AGE_UNVERIFIED = ("age not recorded by an earlier version and its export is not there to read again: unverified - it "
                  "blocks the numbering until the study is anonymised again or the doctor gives the age")
AGE_ADULT_UNVERIFIED = ("an adult's age written by an earlier version, whose export is not there to check it again "
                        "(the birth date against PatientAge): unverified - it blocks the numbering until the study is "
                        "anonymised again or the doctor gives the age")
AGE_DEIDENTIFIED = ("the export was de-identified elsewhere (Patient Identity Removed or a De-identification Method): "
                    "its age is gone - unverified, it blocks the numbering until the original export is anonymised or "
                    "the doctor gives the age")
# the user's advice of 12.11.2026: a device that counts PatientAge at another date than the study's (the export's);
# an age under the adult age stays a minor's (review S1)
AGE_NEEDS_BIRTH_DATE = ("header PatientAge without a birth date that reads, from the adult age on: a device profile "
                        "takes it as no age at the study (patient_age.without_birth_date: unreadable - the device may "
                        "count it at a later date) - unreadable")
# the texts earlier versions wrote into manifests (dentalct migrate reads old manifests by them)
OLD_AGE_WARNINGS = {"header PatientAge without a unit: under 18 read as years (a minor whatever the unit), else "
                    "unknown": AGE_NO_UNIT,
                    "header PatientAge present but unreadable: the age is unknown": AGE_UNREADABLE}
AGE_WARNINGS = (AGE_UNKNOWN, MINOR_IN_YEARS, AGE_NO_UNIT, AGE_UNREADABLE, AGE_BIRTH_UNREADABLE, AGE_BIRTH_IMPLAUSIBLE,
                AGE_CONFLICT, AGE_IMPLAUSIBLE, AGE_UNVERIFIED, AGE_DEVICE_RULE, AGE_DEIDENTIFIED,
                AGE_ADULT_UNVERIFIED, AGE_NEEDS_BIRTH_DATE, *OLD_AGE_WARNINGS)
# where the sidecar's age came from (the share guard accepts these and nothing else)
AGE_SOURCES = ("birth_and_study_dates", "header_patient_age", "header_patient_age_device_rule")


class SidecarError(ValueError):
    """A file where the anonymiser's sidecar belongs that is not a ct_volume.v3 sidecar; the text names the file
    only when its name is a study ID (a pseudonym)."""


class OldSidecarError(SidecarError):
    """A sidecar of an earlier format (``ct_volume.v1``, ``ct_volume.v2``, a ``ct_volume.v3`` without the version
    mark): ``dentalct migrate`` first."""


class ForeignSidecarError(SidecarError):
    """A JSON file in the sidecar's place that the anonymiser did not write (or that does not read)."""


# the birth date forms read (the decision of 08.11.2026): DICOM's DA and the unambiguous forms with the four-digit year
# first; 12.03.1985 and the like are not guessed
_BIRTH_FORMS = (re.compile(r"^(\d{4})(\d{2})(\d{2})$"), re.compile(r"^(\d{4})-(\d{2})-(\d{2})$"),
                re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})$"))


def birth_day(text) -> dt.date | None:
    """A birth date as the header may write it: ``YYYYMMDD``, ``YYYY-MM-DD`` or ``YYYY.MM.DD``; None otherwise."""
    s = str(text or "").strip()
    for rx in _BIRTH_FORMS:
        m = rx.match(s)
        if m:
            try:
                return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
    return None


def age_string(birth_date: str, study_date: str) -> str:
    """DICOM AS age at the study from the birth and study dates: years from 18 on, months below; '' when the dates
    do not give one (either missing or unreadable, or the birth after the study)."""
    from .anchor import study_day

    b, s = birth_day(birth_date), study_day(study_date)
    if b is None or s is None or s < b:
        return ""
    years = s.year - b.year - ((s.month, s.day) < (b.month, b.day))
    if years >= ADULT_YEARS:
        return f"{years:03d}Y"
    months = (s.year - b.year) * 12 + (s.month - b.month) - (s.day < b.day)  # numeric: months per year (unit)
    return f"{months:03d}M"


def _loose(text) -> tuple[float, str] | None:
    t = re.sub(r"\s+", " ", str(text or "").strip().upper())
    m = LOOSE_AGE.match(t)
    return (float(m.group(1).replace(",", ".")), (m.group(2) or "")[:1]) if m else None


def header_age(text, unitless_years: bool = False, max_years: float | None = None,
               adult_years: float | None = None) -> tuple[str, list[str], str]:
    """The header's PatientAge as an AS string, read leniently (m5): ``17Y``, ``17 Y``, ``0017Y``, ``15 years``,
    ``17yrs`` -> ``017Y``; a fraction of a year under 18 in months (``1.5Y`` -> ``018M``).  Returns ``(age,
    warnings, state)``, state ``absent`` (no PatientAge), ``ok``, ``unreadable`` (text that reads as no age, or an age
    over ``max_years``) or, for a number without a unit (the user's decision of 08.11.2026): ``unitless_minor`` under
    ``adult_years`` - a minor's age whatever its unit, kept in whole years - and ``unitless`` from it on (34 may be
    months: unreadable); ``unitless_years`` (a device profile verified for it) reads it as years (``device_rule``)."""
    if adult_years is None:                         # the dentition rule's adult age (configs/thresholds.yaml)
        adult_years = age_limits()[1]
    if not str(text or "").strip():
        return "", [], "absent"
    lo = _loose(text)
    if lo is None:
        return "", [AGE_UNREADABLE], "unreadable"
    n, unit = lo
    if not unit:
        if not unitless_years:
            if n < adult_years:
                return f"{int(n):03d}Y", [AGE_NO_UNIT], "unitless_minor"
            return "", [AGE_NO_UNIT], "unitless"
        age, warnings, state = header_age(f"{lo[0]:g}Y", max_years=max_years, adult_years=adult_years)
        return age, ([AGE_DEVICE_RULE] if state == "ok" else warnings), ("device_rule" if state == "ok" else state)
    if unit == "Y" and n < ADULT_YEARS and not n.is_integer():
        unit, n = "M", n * 12                       # below 18 the months are what the profile keeps  # numeric: unit
    if int(n) > 999:  # numeric: the AS form has three digits
        return "", [AGE_UNREADABLE], "unreadable"
    age = f"{int(n):03d}{unit}"
    if max_years is not None and age_years(age) > max_years:
        return "", [AGE_IMPLAUSIBLE], "unreadable"
    return age, [], "ok"


def _unitless_sides(n: float, adult: float, max_years: float) -> set[bool]:
    """Which sides of the adult age (True = a minor) a number without a unit may stand for: ``n`` years and ``n``
    months, each if it is plausible; both sides when neither is (then nothing contradicts the dates)."""
    sides = {r < adult for r in (n, n / 12) if r <= max_years}  # numeric: months per year (unit)
    return sides or {True, False}


def age_limits(params=None) -> tuple[float, float]:
    """``(plausible maximum, adult age)`` in years from the parameters (the package's configuration by default)."""
    from .params import load_params

    P = params or load_params()
    return float(P["age_plausible_max_years"]), float(P["dentition_adult_age_years"])


def age_years(age: str | None) -> float | None:
    """Years from a DICOM AS age string; None when unknown."""
    m = AGE.match(str(age or "").strip().upper())
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return {"Y": float(n), "M": n / 12.0, "W": n * 7 / 365.25, "D": n / 365.25}[unit]  # numeric: units of time


def sex_code(sex: str) -> str:
    s = str(sex or "").strip().upper()
    return s if s in SEXES else ""


def characteristics(hdr, study_date: str, params=None, unitless_years: bool = False,
                    age_without_birth_date: bool = True) -> dict:
    """Retain Patient Characteristics for one study: ``{"sex", "age", "age_source", "age_status", "warnings"}``
    (the user's decisions of 08.11.2026).  The age comes from the birth and study dates (``age_source``
    ``birth_and_study_dates``), else from the header's PatientAge (``header_patient_age``); a minor's header age in
    whole years is kept, with a warning, since its months are unknown (R-ANON-01 wants months below 18).
    ``age_status`` ``unknown`` only when the header has neither a birth date nor a PatientAge; with either and no
    unambiguous age at the study, ``unreadable``: a PatientAge that does not read, a number without a unit from 18
    on (under 18 it is a minor's age whatever its unit, kept in whole years with both warnings; ``unitless_years``: a
    device profile verified that this device writes years - ``age_source`` ``header_patient_age_device_rule``), a
    birth date that does not read or lies after the study (then PatientAge decides, if it reads), the two on
    different sides of 18 (``dentition_adult_age_years``; a number without a unit stands for each side its years and
    its months may be), an age over ``age_plausible_max_years`` (a placeholder birth date like 1900-01-01 gives 126
    years), and - with ``age_without_birth_date`` False, where a device profile says the device's PatientAge may be
    counted at another date than the study's (``patient_age.without_birth_date: unreadable``, the user's advice of
    12.11.2026) - a PatientAge without a birth date that reads from the adult age on (one under it stays a minor's:
    counted at a later date, it was a minor's at the study too - review S1)."""
    def g(k):
        v = getattr(hdr, k, "") if hdr is not None else ""
        return str(v or "").strip()

    max_years, adult = age_limits(params)
    sex = sex_code(g("PatientSex"))
    birth = g("PatientBirthDate")
    d_age = age_string(birth, study_date) if birth else ""
    d_state = "absent" if not birth else "ok" if d_age else "unreadable"
    if d_state == "ok" and age_years(d_age) > max_years:
        d_age, d_state = "", "implausible"
    h_age, h_warn, h_state = header_age(g("PatientAge"), unitless_years=unitless_years, max_years=max_years,
                                        adult_years=adult)

    def out(age, source, status, warnings):
        return {"sex": sex, "age": age, "age_source": source, "age_status": status, "warnings": warnings}

    if d_state == "ok":
        minor = age_years(d_age) < adult
        if h_state in ("ok", "device_rule", "unitless_minor"):
            conflict = minor != (age_years(h_age) < adult)      # a number without a unit under 18: a minor's
        elif h_state == "unitless":
            conflict = minor not in _unitless_sides(_loose(g("PatientAge"))[0], adult, max_years)
        else:
            conflict = False
        if conflict:
            return out("", None, "unreadable", [AGE_CONFLICT])
        return out(d_age, "birth_and_study_dates", "known", [])
    warnings = {"unreadable": [AGE_BIRTH_UNREADABLE], "implausible": [AGE_BIRTH_IMPLAUSIBLE]}.get(d_state, [])
    if h_state in ("ok", "device_rule", "unitless_minor") and not age_without_birth_date and \
            age_years(h_age) >= adult:
        return out("", None, "unreadable", warnings + [AGE_NEEDS_BIRTH_DATE])
    if h_state in ("ok", "device_rule", "unitless_minor"):
        warnings += h_warn
        if h_age.endswith("Y") and age_years(h_age) < adult:
            warnings.append(MINOR_IN_YEARS)
        source = "header_patient_age_device_rule" if h_state == "device_rule" else "header_patient_age"
        return out(h_age, source, "known", warnings)
    if d_state == "absent" and h_state == "absent":
        return out("", None, "unknown", [AGE_UNKNOWN])
    return out("", None, "unreadable", warnings + h_warn)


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
    return {"schema_version": SCHEMA, "written_by": written_by(), "study_id": study_id,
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
    """The sidecar of a volume, or None when there is none.  A file in its place that is not a ct_volume.v3
    sidecar of this version raises instead of reading as no sidecar (its age would be dropped): an earlier format
    waits for ``dentalct migrate`` (``OldSidecarError``: v1 days, v2 age statuses, a v3 without the version mark -
    11.11.2026); anything else is not the anonymiser's (``ForeignSidecarError``) - read as no sidecar only with
    ``foreign_ok`` (a phantom's or an open dataset's volume, whose neighbours may be a converter's JSON; never a
    clinic study's)."""
    p = sidecar_path(image_path)
    if not p.is_file():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        if foreign_ok:
            return None
        raise ForeignSidecarError(f"{_shown(p)} does not read as the anonymiser's sidecar") from None
    version = doc.get("schema_version") if isinstance(doc, dict) else None
    if version == SCHEMA and marked(doc):
        return doc
    if version == SCHEMA:
        raise OldSidecarError(f"{_shown(p)} is {SCHEMA} {UNMARKED}: migrate it in the clinic first - dentalct "
                              "migrate --mapping <ids.csv> <its folder>")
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
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return None
    v = doc.get("schema_version") if isinstance(doc, dict) else None
    return v if isinstance(v, str) else None


def patient_age(meta: dict | None, doctor_age: str | None = None,
                clinic: bool = False) -> tuple[str | None, str | None, str | None]:
    """``(age, source, status)`` of a study for the dentition check: the sidecar's age (DICOM AS, source
    ``"sidecar"``) and ``age_status`` (None without a sidecar); where the sidecar has no age, the doctor's age
    (``doctor_age``, a record that holds for this volume: source ``"doctor"``, status ``known``) - it never
    overrides an age that read from the header.  A clinic study (``clinic``) without its sidecar: status
    ``no_sidecar``, which blocks the numbering - nothing shows whether its header had an age, and the doctor's age is
    for a study whose sidecar says it has none (recheck N2)."""
    if meta is None and clinic:
        return None, None, NO_SIDECAR
    p = (meta or {}).get("patient") or {}
    age = p.get("age") or None
    status = p.get("age_status") if meta is not None else None
    if age is None and doctor_age and AGE.match(str(doctor_age)):
        return doctor_age, "doctor", "known"
    return age, ("sidecar" if age else None), status
