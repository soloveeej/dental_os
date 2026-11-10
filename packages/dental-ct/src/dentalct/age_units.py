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

Which children it endangers (the user's decision of 09.11.2026): the rule reads a child's age written in months
without a unit as years, and only a number from ``dentition_adult_age_years`` to ``age_plausible_max_years`` (18 to
100) would then read as an adult's - a child of 18-100 months (1.5 to 8.3 years).  Younger, the number is under 18:
a minor's age; older, it is over 100: implausible, unreadable.  ``dentalct age-units <export>`` counts per device
the studies whose PatientAge is a number without a unit and whose dates give an age, in three groups by those dates -
adults, the children of 18-100 months (counted as patients, not studies) and the other children - and how many of
the numbers equal the age in whole years, in whole months, or neither ("neither" may be an age counted at another
date, the export's: a 15-year-old exported three years later becomes 18).  Its verdict lets a profile record the
check as passed only with at least ``age_device_rule_min_children`` (36) different children of 18-100 months, every
number of theirs equal to the whole years, and no number of any group equal to the months or to neither.  It prints
counts only - no name, ID or date.  Few devices will have that many small children in an archive: the rule then
stays ``not_done`` and such studies go through the doctor's age.  And the rule decides only where the header has no
birth date that reads - where the number may have been typed in by hand, while on the dated studies it checks the
software computed it - so even a passed check does not wholly cover the studies it acts on.  A study read by the
rule says so: ``age_source`` ``header_patient_age_device_rule`` in its sidecar, a warning in the manifest.  For a
single study, the doctor's age (``confirm-age``, ``confirm-orientation --age``) lifts the block instead.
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


GROUPS = ("adults", "band", "other_children")       # band: the children of 18-100 months


def _group() -> dict:
    return {"with_dates": 0, "years": 0, "months": 0, "neither": 0, "patients": [], "no_patient_id": 0}


def _keys(pid: str, name: str, birth: str) -> frozenset:
    """What names a patient in an export: the PatientID (spaces and case aside) and the name with the birth date -
    either one shared makes two studies one patient (recheck m2: counting fewer patients is the safe side)."""
    import re

    keys = set()
    if pid.strip():
        keys.add(("id", re.sub(r"\s+", "", pid).casefold()))
    day = volmeta.birth_day(birth)
    if name.strip() and day is not None:
        keys.add(("name", re.sub(r"[\s^]+", " ", name).strip().casefold(), day.isoformat()))
    return frozenset(keys)


def patient_count(group: dict) -> int:
    """How many patients a group's studies belong to: studies linked by any shared key are one patient."""
    parent: dict = {}

    def root(k):
        while parent.setdefault(k, k) != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for keys in group["patients"]:
        first, *rest = sorted(keys)
        for k in rest:
            parent[root(k)] = root(first)
    return len({root(sorted(keys)[0]) for keys in group["patients"]})


def band_label(params=None) -> str:
    """The band in the configuration in force (recheck m4): from the adult age to the plausible maximum, as months."""
    max_years, adult = volmeta.age_limits(params)
    return f"{adult:g}-{max_years:g} months"


def _group_of(whole: tuple[int, int], adult: float, max_years: float) -> str:
    """adults by the whole years; ``band`` - the children whose age in whole months the rule would read as an
    adult's years (from the adult age to the plausible maximum, both as numbers of months); other children."""
    years, months = whole
    if years >= adult:
        return "adults"
    return "band" if adult <= months <= max_years else "other_children"


def verdict(counts: dict, params=None) -> tuple[bool, list[str]]:
    """May a device profile record the check of its rule as passed (the user's decision of 09.11.2026)?  At least
    ``age_device_rule_min_children`` different children of 18-100 months, and no number of any group equal to the
    months or to neither.  Returns ``(passed, why not)``."""
    from .params import load_params

    P = params if params is not None else load_params()
    need = P["age_device_rule_min_children"]
    why = []
    off = sum(counts[g]["months"] + counts[g]["neither"] for g in GROUPS)
    if off:
        why.append(f"{off} number(s) equal to the whole months or to neither (none may be)")
    children = patient_count(counts["band"])
    if children < need:
        why.append(f"{children} child(ren) of {band_label(P)} by their dates ({need:g} needed)")
    return not why, why


def check_export(src, params=None) -> tuple[dict, int]:
    """Counts per device of the studies under ``src`` (a folder - zips in it read too - or a zip) whose PatientAge
    is a number without a unit, and how many zips did not read (counted nowhere: recheck N5):
    ``({device: {"unitless", "with_dates", "adults": {...}, "band": {...}, "other_children": {...}}}, zips)``, each
    group ``{"with_dates", "years", "months", "neither", "patients", "no_patient_id"}`` - ``patients`` the keys of
    each study's patient (PatientID, name with the birth date; kept in memory only, never printed; ``patient_count``
    counts them), ``no_patient_id`` its studies with neither - and ``deidentified``, the studies of exports
    de-identified elsewhere, not counted (their IDs and dates may be altered: recheck m3).  A study counts once (its
    StudyInstanceUID: a study in a folder and in its zip, or with several series); its dates as the anonymiser reads
    them (the study's date, else the series' or the acquisition's); dates that give no age, or one over the plausible
    maximum (a placeholder), give none.  The device is ``manufacturer | model | software versions`` as the header
    writes them (no patient data)."""
    from .anonymize import _safe_extract, deidentified_elsewhere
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
                c = out.setdefault(dev, {"unitless": 0, "with_dates": 0, "deidentified": 0,
                                         **{k: _group() for k in GROUPS}})
                if deidentified_elsewhere(h):
                    c["deidentified"] += 1
                    continue
                c["unitless"] += 1
                whole = _whole(g("PatientBirthDate"), dates.get("StudyDate", ""))
                if whole is None or whole[0] > max_years:
                    continue
                c["with_dates"] += 1
                grp = c[_group_of(whole, adult, max_years)]
                grp["with_dates"] += 1
                keys = _keys(g("PatientID"), g("PatientName"), g("PatientBirthDate"))
                if keys:
                    grp["patients"].append(keys)
                else:
                    grp["no_patient_id"] += 1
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
