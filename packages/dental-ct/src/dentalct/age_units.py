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
        record: age_units/<file>.json     # written by `dentalct age-units --write`, next to the profiles
        sha256: <the record's sha256, as age-units --write prints it>

and only for the export path the profile pins (manufacturer, model and software version, as for left-right trust).
The record is written by the program, never by hand (the user's decision of 11.11.2026): the device strings, the
patients of each group, their discrepancies, the bounds of the groups and the minimums with the sha256 of the
thresholds, the version of dental-ct and the sha256 of the list of series it counted (no UID, no date).
``check-config`` and every run that reads a header check it again under the configuration in force - its sha256,
its device strings against the profile's, at least ``age_device_rule_min_children`` children, no discrepancy, the
bounds in force and at least ``age_device_rule_min_birthday_studies`` studies with a birthday between the study and
the export - so a larger minimum or other bounds end an old "passed" by themselves, as the records of
``dentalct phantom`` hold only for their voxels.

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

Whether the device writes the age at the study date or at the export date (the user's decision of 11.11.2026): only
studies with a birthday of the patient between the study and the export can show it - the same age otherwise.
``age-units`` takes the export date as the day it runs (the dates of files are kept by copies, so they do not tell):
it is meant for an export made that day, of an archive old enough to hold such studies.  It counts them apart, every
number of theirs must equal the years at the study (a number of the years at the export is a discrepancy), and the
verdict needs at least ``age_device_rule_min_birthday_studies`` (10) of them.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from . import volmeta

CHECK_RESULTS = ("passed", "failed", "not_done")
MATCH_KEYS = ("manufacturer", "model", "software_versions")
RECORD_SCHEMA = "ct_age_units_record.v1"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def export_day() -> dt.date:
    """The export's date: the day age-units runs (it is meant for an export made that day)."""
    return dt.date.today()


def _set(value) -> bool:
    """A text the rule needs: a non-empty string other than ``verify``."""
    return isinstance(value, str) and bool(value.strip()) and value.strip().lower() != "verify"


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def _norm(value) -> str:
    return str(value or "").strip().lower()


def _count(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


_TALLY = ("patients", "studies", "years", "months", "neither")
_VERSION = re.compile(r"^(?:\d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?|unknown)$")


def _incomplete(doc: dict) -> list[str]:
    """What a record lacks or holds against itself, as ``age-units --write`` never writes it (review m4): every field
    it writes, of its type, and counts that add up - each tally's numbers equal to the years, the months or neither
    summing to its studies, no more patients than studies, the groups' studies summing to the studies with dates, no
    more of those than numbers without a unit, the birthday studies some of them; a version and a series digest of
    their form; the minimums and the thresholds' digest it was written under; its verdict."""
    out = []
    groups, since = _mapping(doc.get("groups")), _mapping(doc.get("birthday_since_study"))
    tallies = {g: _mapping(groups.get(g)) for g in GROUPS} | {"birthday": since}
    if set(groups) != set(GROUPS) or any(set(t) != set(_TALLY) for t in tallies.values()):
        return ["its groups are not the ones age-units writes"]
    counts = {g: {k: _count(t.get(k)) for k in _TALLY} for g, t in tallies.items()}
    if any(v is None for c in counts.values() for v in c.values()):
        return ["its counts do not read"]
    st = _mapping(doc.get("studies"))
    n_unit, n_dates, n_deid = (_count(st.get(k)) for k in ("number_without_a_unit", "with_dates",
                                                            "deidentified_elsewhere"))
    if None in (n_unit, n_dates, n_deid):
        return ["its study counts do not read"]
    if any(c["years"] + c["months"] + c["neither"] != c["studies"] or c["patients"] > c["studies"]
           for c in counts.values()):
        out.append("a group's numbers do not add up to its studies")
    if sum(counts[g]["studies"] for g in GROUPS) != n_dates or n_dates > n_unit or \
            counts["birthday"]["studies"] > n_dates:
        out.append("its groups do not add up to the studies with dates")
    lim = _mapping(doc.get("limits"))
    if any(not isinstance(lim.get(k), (int, float)) or isinstance(lim.get(k), bool) for k in (
            "dentition_adult_age_years", "age_plausible_max_years", "age_device_rule_min_children",
            "age_device_rule_min_birthday_studies")) or not (isinstance(lim.get("thresholds_sha256"), str) and
                                                            _HEX64.match(lim["thresholds_sha256"])):
        out.append("its limits do not read")
    if not (isinstance(doc.get("dentalct_version"), str) and _VERSION.match(doc["dentalct_version"])):
        out.append("its version of dental-ct does not read")
    if not (isinstance(doc.get("series_sha256"), str) and _HEX64.match(doc["series_sha256"])):
        out.append("its digest of the series does not read")
    v = _mapping(doc.get("verdict"))
    if not isinstance(v.get("passed"), bool) or not isinstance(v.get("why"), list):
        out.append("its verdict does not read")
    if not all(isinstance(_mapping(doc.get("device")).get(k), str) for k in MATCH_KEYS):
        out.append("its device strings do not read")
    return out


def record_problems(profile, params=None) -> list[str]:
    """Why a (matched) profile's record of the check does not let the rule through under the configuration in force
    (the user's decision of 11.11.2026): none when its file lies next to the profiles, has the sha256 the profile
    names, is a record ``age-units --write`` wrote of the device the profile pins, and its counts pass now - at least
    ``age_device_rule_min_children`` children of the band, no discrepancy in any group, the bounds in force and at
    least ``age_device_rule_min_birthday_studies`` studies with a birthday between the study and the export."""
    from .params import load_params

    P = params if params is not None else load_params()
    prof = _mapping(profile)
    chk = _mapping(_mapping(prof.get("patient_age")).get("unitless_check"))
    rel, want = chk.get("record"), chk.get("sha256")
    if not (isinstance(rel, str) and rel.strip()):
        return ["no record of the check (dentalct age-units --write)"]
    if not (isinstance(want, str) and _HEX64.match(want)):
        return ["no sha256 of the record (as age-units --write prints it)"]
    if not (isinstance(prof.get("_dir"), str) and prof["_dir"].strip()):
        return ["the device profiles' folder is not known (a profile not read from it)"]     # never the cwd (m3)
    folder = Path(prof["_dir"])
    path = folder / rel
    if Path(rel).is_absolute() or ".." in Path(rel).parts or path.is_symlink() or \
            not path.resolve().is_relative_to(folder.resolve()):
        return ["the record must lie in the device profiles' folder"]
    try:
        data = path.read_bytes()
        doc = json.loads(data.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return ["the record is not there or does not read"]
    if hashlib.sha256(data).hexdigest() != want:
        return ["the record's sha256 is not the one the profile names (written again, or edited?)"]
    if not isinstance(doc, dict) or doc.get("schema_version") != RECORD_SCHEMA:
        return [f"the record is not one age-units --write writes ({RECORD_SCHEMA})"]
    out = []
    m, d = _mapping(prof.get("match")), _mapping(doc.get("device"))
    if any(_norm(m.get(k)) != _norm(d.get(k)) for k in MATCH_KEYS):
        out.append("the record's device strings are not the profile's")
    bad = _incomplete(doc)
    if bad:
        return out + [f"the record is not as age-units --write writes it ({'; '.join(bad)})"]
    groups = _mapping(doc.get("groups"))
    tallies = [_mapping(groups.get(g)) for g in GROUPS] + [_mapping(doc.get("birthday_since_study"))]
    # the studies with a birthday since are some of the groups' studies: their discrepancies are the groups' too
    off = max(sum(t["months"] + t["neither"] for t in tallies[:-1]), tallies[-1]["months"] + tallies[-1]["neither"])
    if off:
        out.append(f"{off} number(s) equal to the whole months or to neither (none may be)")
    max_years, adult = volmeta.age_limits(P)
    lim = _mapping(doc.get("limits"))
    if lim.get("dentition_adult_age_years") != adult or lim.get("age_plausible_max_years") != max_years:
        out.append(f"its groups have other bounds than the ones in force ({band_label(P)})")
    children, need = _mapping(groups.get("band"))["patients"], P["age_device_rule_min_children"]
    if children < need:
        out.append(f"{children} child(ren) of {band_label(P)} ({need:g} needed)")
    since, need_b = _mapping(doc.get("birthday_since_study"))["studies"], P["age_device_rule_min_birthday_studies"]
    if since < need_b:
        out.append(f"{since} stud(ies) with a birthday between the study and the export ({need_b:g} needed)")
    return out


def unitless_years(profile, params=None) -> bool:
    """Does this (matched) profile read a PatientAge without a unit as years?  Only with the switch ``true``, a passed
    check whose record (``age-units --write``) passes under the configuration in force (``record_problems``) and
    header strings that pin the export path (manufacturer, model, software version); anything else - also a section
    that is not a mapping - reads as no."""
    prof = _mapping(profile)
    pa, m = _mapping(prof.get("patient_age")), _mapping(prof.get("match"))
    chk = _mapping(pa.get("unitless_check"))
    return pa.get("unitless_number_is_years") is True and chk.get("result") == "passed" \
        and all(_set(m.get(k)) for k in MATCH_KEYS) and not record_problems(prof, params)


def effective_sidecar(meta, params=None, config=None) -> tuple[dict | None, str | None]:
    """The sidecar as the age rules read it in this run (the user's decision of 11.11.2026: check-config and every run
    judge the record; review S5): an age read by a device profile's rule (``age_source``
    ``header_patient_age_device_rule``) holds only while the profile that matches the sidecar's device strings reads
    a number without a unit as years under the configuration in force - its record passing.  Otherwise the age reads
    as the anonymiser would read the header now (recheck N1): a number under the adult age in force is a minor's age
    whatever its unit (08.11.2026) - kept, as read from the header, and the doctor's age does not override it; from
    the adult age on, none that reads (``unreadable``: it blocks the numbering, and the doctor's age may lift it).
    Returns ``(sidecar, why the rule no longer holds where that turned the age into none, or None)``."""
    from .params import load_params
    from .qa.orientation import load_profiles, match_profile

    if not isinstance(meta, dict):
        return meta, None
    pat = _mapping(meta.get("patient"))
    if pat.get("age_source") != "header_patient_age_device_rule":
        return meta, None
    prof = match_profile(_mapping(meta.get("device")), load_profiles(config))
    if prof is not None and unitless_years(prof, params):
        return meta, None
    _max_years, adult = volmeta.age_limits(params if params is not None else load_params(config))
    years = volmeta.age_years(pat.get("age"))
    if years is not None and years < adult:
        return {**meta, "patient": {**pat, "age_source": "header_patient_age"}}, None      # a minor's either way
    if prof is None:
        why = "no device profile matches its device now"
    else:
        why = "; ".join(record_problems(prof, params)) or "its profile no longer reads a number without a unit as years"
    return {**meta, "patient": {**pat, "age": None, "age_source": None, "age_status": "unreadable"}}, why


def profile_errors(profiles, params=None) -> list[str]:
    """What ``check-config`` refuses: a section that is not a mapping, a switch that is not true or false, a check
    result that is none of passed, failed, not_done, or the rule switched on without everything ``unitless_years``
    needs - its record judged under ``params`` (the configuration checked)."""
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
        elif switch and not unitless_years(prof, params):
            why = record_problems(prof, params)
            out.append(f"{name}: unitless_number_is_years without a passed check, match strings (manufacturer, model, "
                       "software_versions) that pin the export path and a record of age-units --write that passes "
                       "under this configuration" + (f" - {'; '.join(why)}" if why else ""))
    return out


def _whole_on(b: dt.date | None, s: dt.date | None) -> tuple[int, int] | None:
    """Whole years and whole months from the birth to a day, or None."""
    if b is None or s is None or s < b:
        return None
    months = (s.year - b.year) * 12 + (s.month - b.month) - (s.day < b.day)
    return months // 12, months


def _whole(birth, study) -> tuple[int, int] | None:
    """Whole years and whole months from the birth to the study date, or None."""
    from .anchor import study_day

    return _whole_on(volmeta.birth_day(birth), study_day(study))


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
    """May a device profile record the check of its rule as passed (the user's decisions of 09.11.2026 and
    11.11.2026)?  At least ``age_device_rule_min_children`` different children of 18-100 months, at least
    ``age_device_rule_min_birthday_studies`` studies with a birthday between the study and the export, and no number
    of any group equal to the months or to neither.  Returns ``(passed, why not)``."""
    from .params import load_params

    P = params if params is not None else load_params()
    need, need_b = P["age_device_rule_min_children"], P["age_device_rule_min_birthday_studies"]
    why = []
    off = sum(counts[g]["months"] + counts[g]["neither"] for g in GROUPS)
    if off:
        why.append(f"{off} number(s) equal to the whole months or to neither (none may be)")
    children = patient_count(counts["band"])
    if children < need:
        why.append(f"{children} child(ren) of {band_label(P)} by their dates ({need:g} needed)")
    since = counts.get("birthday_since", _group())["with_dates"]
    if since < need_b:
        why.append(f"{since} stud(ies) with a birthday between the study and the export ({need_b:g} needed: the "
                   "export date is the day age-units runs - a fresh export of an archive)")
    return not why, why


def record(counts: dict, params=None) -> dict:
    """The record of the check ``age-units --write`` writes for one device (the user's decision of 11.11.2026):
    counts only - the device strings, the patients and studies of each group with their numbers equal to the years,
    to the months or to neither, the bounds and minimums in force with the sha256 of the thresholds, the version of
    dental-ct, the sha256 of the list of series counted and the verdict.  No UID, name, ID or date."""
    from importlib import metadata

    from .params import load_params

    P = params if params is not None else load_params()
    max_years, adult = volmeta.age_limits(P)

    def tally(g):
        return {"patients": patient_count(g), "studies": g["with_dates"], "years": g["years"], "months": g["months"],
                "neither": g["neither"]}

    try:
        version = metadata.version("dental-ct")
    except metadata.PackageNotFoundError:
        version = "unknown"
    passed, why = verdict(counts, P)
    return {"schema_version": RECORD_SCHEMA,
            "device": dict(counts["device"]),
            "groups": {g: tally(counts[g]) for g in GROUPS},
            "birthday_since_study": tally(counts["birthday_since"]),
            "studies": {"number_without_a_unit": counts["unitless"], "with_dates": counts["with_dates"],
                        "deidentified_elsewhere": counts["deidentified"]},
            "limits": {"dentition_adult_age_years": adult, "age_plausible_max_years": max_years,
                       "age_device_rule_min_children": P["age_device_rule_min_children"],
                       "age_device_rule_min_birthday_studies": P["age_device_rule_min_birthday_studies"],
                       "thresholds_sha256": P.sha256},
            "dentalct_version": version,
            "series_sha256": hashlib.sha256("\n".join(sorted(counts["series"])).encode()).hexdigest(),
            "verdict": {"passed": passed, "why": why}}


def record_name(device: dict) -> str:
    """A file name for a device's record: its strings in plain letters and digits, and a digest of them."""
    text = " ".join(str(device.get(k) or "") for k in MATCH_KEYS)
    plain = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60] or "device"
    return f"age_units_{plain}_{hashlib.sha256(text.encode()).hexdigest()[:8]}.json"


def check_export(src, params=None) -> tuple[dict, int]:
    """Counts per device of the studies under ``src`` (a folder - zips in it read too - or a zip) whose PatientAge
    is a number without a unit, and how many zips did not read (counted nowhere: recheck N5):
    ``({device: {"device", "unitless", "with_dates", "series", "adults": {...}, "band": {...}, "other_children": {...},
    "birthday_since": {...}}}, zips)`` - ``device`` the header strings, ``series`` the series counted (in memory
    only), ``birthday_since`` the studies (of any group) with a birthday between the study and the export date, the
    day age-units runs (the user's decision of 11.11.2026) - each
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
    today = export_day()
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
                strings = {"manufacturer": g("Manufacturer"), "model": g("ManufacturerModelName"),
                           "software_versions": volmeta._text(getattr(h, "SoftwareVersions", "")) or ""}
                dev = " | ".join(strings.values())
                c = out.setdefault(dev, {"device": strings, "unitless": 0, "with_dates": 0, "deidentified": 0,
                                         "series": set(), "birthday_since": _group(),
                                         **{k: _group() for k in GROUPS}})
                if deidentified_elsewhere(h):
                    c["deidentified"] += 1
                    continue
                c["unitless"] += 1
                c["series"].add(str(s.series_uid))             # in memory only: the record keeps their digest
                whole = _whole(g("PatientBirthDate"), dates.get("StudyDate", ""))
                if whole is None or whole[0] > max_years:
                    continue
                c["with_dates"] += 1
                at_export = _whole_on(volmeta.birth_day(g("PatientBirthDate")), today)
                tallies = [c[_group_of(whole, adult, max_years)]]
                if at_export is not None and at_export[0] > whole[0]:
                    tallies.append(c["birthday_since"])          # older at the export than at the study (11.11)
                keys = _keys(g("PatientID"), g("PatientName"), g("PatientBirthDate"))
                n = volmeta._loose(g("PatientAge"))[0]
                for grp in tallies:
                    grp["with_dates"] += 1
                    if keys:
                        grp["patients"].append(keys)
                    else:
                        grp["no_patient_id"] += 1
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
