"""A PatientAge without a unit, per device (the user's decision of 08.11.2026).

``34`` in PatientAge may be years or months (34 months is a child of almost three).  Under 18 such a number is a
minor's age whatever its unit (kept in whole years, ``volmeta.header_age``); from 18 on the anonymiser reads it as no
age that reads (``age_status`` ``unreadable``: it blocks the numbering as a minor's age does).  A device that writes
its ages that way shows at once, on all its studies.  The block is lifted for the whole device by its profile
(``configs/devices/<name>.yaml``) - "a number without a unit is years" - once that was checked on the device's own
studies that also carry the birth and study dates:

    patient_age:
      unitless_number_is_years: true
      unitless_check:
        result: passed            # passed | failed | not_done
        record: <where the counts of `dentalct age-units` are recorded: the export, how many studies, who>

and only for the export path the profile pins (manufacturer, model and software version, as for left-right trust).
The rule would read a child's age written in months without a unit (24 for a two-year-old) as years - an adult's -
so the check has to hold on minors' studies too (review S3): ``dentalct age-units <export>`` gives the counts for the
record per device, adults and minors (by their dates) apart - the studies whose PatientAge is a number without a unit
and whose dates give an age, and how many of those numbers equal the age in whole years, in whole months, or
neither.  It prints counts only - no name, ID or date.  How many dated studies, and how many minors among them, a
passed check needs is the user's to set (an open question).  A study read by the rule says so: ``age_source``
``header_patient_age_device_rule`` in its sidecar, a warning in the manifest.  For a single study, the doctor's age
(``confirm-age``, ``confirm-orientation --age``) lifts the block instead.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from . import volmeta

CHECK_RESULTS = ("passed", "failed", "not_done")
MATCH_KEYS = ("manufacturer", "model", "software_versions")


def _set(value) -> bool:
    """A text the rule needs: a non-empty string other than ``verify``."""
    return isinstance(value, str) and bool(value.strip()) and value.strip().lower() != "verify"


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def unitless_years(profile) -> bool:
    """Does this (matched) profile read a PatientAge without a unit as years?  Only with the switch ``true``, a passed
    check on record and header strings that pin the export path (manufacturer, model, software version); anything
    else - also a section that is not a mapping - reads as no."""
    prof = _mapping(profile)
    pa, m = _mapping(prof.get("patient_age")), _mapping(prof.get("match"))
    chk = _mapping(pa.get("unitless_check"))
    return pa.get("unitless_number_is_years") is True and chk.get("result") == "passed" and _set(chk.get("record")) \
        and all(_set(m.get(k)) for k in MATCH_KEYS)


def profile_errors(profiles) -> list[str]:
    """What ``check-config`` refuses: a section that is not a mapping, a switch that is not true or false, a check
    result that is none of passed, failed, not_done, or the rule switched on without everything ``unitless_years``
    needs."""
    out = []
    for prof in profiles:
        pa = prof.get("patient_age")
        if pa is None:
            continue                       # no rule: a number without a unit from 18 on stays unreadable
        name = f"devices/{prof.get('_file')}"
        if not isinstance(pa, dict):
            out.append(f"{name}: patient_age must be a mapping")
            continue
        chk = pa.get("unitless_check")
        if not isinstance(chk, dict):
            out.append(f"{name}: patient_age.unitless_check must be a mapping (result, record)")
            continue
        if chk.get("result") not in CHECK_RESULTS:
            out.append(f"{name}: patient_age.unitless_check.result must be passed, failed or not_done")
        switch = pa.get("unitless_number_is_years")
        if not isinstance(switch, bool):
            out.append(f"{name}: patient_age.unitless_number_is_years must be true or false")
        elif switch and not unitless_years(prof):
            out.append(f"{name}: unitless_number_is_years without a passed check, its record and match strings "
                       "(manufacturer, model, software_versions) that pin the export path")
    return out


def _whole(birth, study) -> tuple[int, int] | None:
    """Whole years and whole months from the birth to the study date, or None."""
    from .anchor import study_day

    b, s = volmeta.birth_day(birth), study_day(study)
    if b is None or s is None or s < b:
        return None
    months = (s.year - b.year) * 12 + (s.month - b.month) - (s.day < b.day)
    return months // 12, months


def _group() -> dict:
    return {"with_dates": 0, "years": 0, "months": 0, "neither": 0}


def check_export(src, params=None) -> tuple[dict, int]:
    """Counts per device of the studies under ``src`` (a folder - zips in it read too - or a zip) whose PatientAge
    is a number without a unit, and how many zips did not read (counted nowhere: recheck N5):
    ``({device: {"unitless", "with_dates", "adults": {...}, "minors": {...}}}, zips)``, each group
    ``{"with_dates", "years", "months", "neither"}``.  A study counts once (its StudyInstanceUID: a study in a
    folder and in its zip, or with several series); its dates as the anonymiser reads them (the study's date, else
    the series' or the acquisition's); dates that give no age, or one over the plausible maximum (a placeholder),
    give none.  The device is ``manufacturer | model | software versions`` as the header writes them (no patient
    data)."""
    from .anonymize import _safe_extract
    from .io import dicom_dates, find_dicom_series

    max_years, adult = volmeta.age_limits(params)
    src = Path(src)
    roots, tmps, unread = [src], [], 0
    for z in sorted(src.rglob("*.zip")) if src.is_dir() else ([src] if src.suffix.lower() == ".zip" else []):
        t = Path(tempfile.mkdtemp(prefix="dentalct_age_units_"))
        tmps.append(t)
        try:
            _safe_extract(z, t)
            roots.append(t)
        except Exception:  # noqa: BLE001 - a zip that does not read is counted nowhere, and said so
            unread += 1
    out: dict[str, dict] = {}
    seen: set[str] = set()
    try:
        for root in roots:
            if not root.is_dir():
                continue
            for s in find_dicom_series(root):
                h = s.first_header
                if h is None:
                    continue

                def g(k, h=h):
                    return str(getattr(h, k, "") or "").strip()

                dates = dicom_dates(h)
                study = dates.get("StudyInstanceUID") or f"series {s.series_uid} in {s.folder}"
                if study in seen:
                    continue
                seen.add(study)
                _age, _w, state = volmeta.header_age(g("PatientAge"), max_years=max_years, adult_years=adult)
                if state not in ("unitless", "unitless_minor"):
                    continue
                dev = " | ".join([g("Manufacturer"), g("ManufacturerModelName"),
                                  volmeta._text(getattr(h, "SoftwareVersions", "")) or ""])
                c = out.setdefault(dev, {"unitless": 0, "with_dates": 0, "adults": _group(), "minors": _group()})
                c["unitless"] += 1
                whole = _whole(g("PatientBirthDate"), dates.get("StudyDate", ""))
                if whole is None or whole[0] > max_years:
                    continue
                c["with_dates"] += 1
                grp = c["minors" if whole[0] < adult else "adults"]
                grp["with_dates"] += 1
                n = volmeta._loose(g("PatientAge"))[0]
                if n == whole[0]:
                    grp["years"] += 1
                elif n == whole[1]:
                    grp["months"] += 1
                else:
                    grp["neither"] += 1
    finally:
        for t in tmps:
            shutil.rmtree(t, ignore_errors=True)
    return out, unread
