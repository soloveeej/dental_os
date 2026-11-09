"""The doctor's age of a study (the user's proposal of 08.11.2026).

Where the header gives no age that reads - the sidecar's ``age_status`` is ``unknown``, ``unreadable`` or
``unverified`` - the doctor may give the age at the study, when confirming the orientation
(``dentalct confirm-orientation <volume> --by <ID> --age 15Y``) or on its own (``dentalct confirm-age``).  The record
``<ID>_age.json`` lies next to the volume and binds to its voxels like the orientation confirmation (``predict``
extends it to the volume it writes, ``derived``, when the doctor's age decided there); it names the doctor's ID,
role and the event, holds no date, and never overrides an age that read from the header.  With it the dentition
check has an age: a minor's blocks the numbering by rule 3.6, an adult's lifts the block of an unreadable or
unverified age (the image signs still decide what they decide for an adult).  A recorded age changes only with
``--replace-age``, and the outputs made before then carry the earlier one until predict / run is made again
(review S2).
"""

from __future__ import annotations

import json
from pathlib import Path

from . import volmeta

SCHEMA = "ct_doctor_age.v1"
ROLES = ("doctor",)


class DoctorAgeError(ValueError):
    pass


def record_path(image_path) -> Path:
    """``<ID>_age.json`` next to the volume (also for predict's ``<ID>_image``)."""
    from .ids import strip_volume_name
    from .io import strip_volume_ext

    p = Path(image_path)
    return p.with_name(strip_volume_name(strip_volume_ext(p.name)) + "_age.json")


def read_record(image_path) -> dict | None:
    p = record_path(image_path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
    except (ValueError, UnicodeDecodeError):
        return None                           # a broken record gives no age
    return doc if isinstance(doc, dict) and doc.get("schema_version") == SCHEMA else None


def parse(text, params=None) -> str:
    """The doctor's age as a DICOM AS string: a number with its unit (``15Y``, ``015Y``, ``150M``, ``15 years``,
    ``36 W``); a number without a unit is refused - also under 18, where a header's would read as a minor's (the
    doctor says which) - and so is an age over the plausible maximum (``age_plausible_max_years``)."""
    max_years, adult = volmeta.age_limits(params)
    age, _warnings, state = volmeta.header_age(text, unitless_years=False, max_years=max_years, adult_years=adult)
    if state == "ok":
        return age
    if state in ("unitless", "unitless_minor"):
        raise DoctorAgeError("give the age with its unit: 15Y (years) or 150M (months)")
    if state == "absent":
        raise DoctorAgeError("--age is empty")
    raise DoctorAgeError(f"--age does not read as an age at the study under {max_years:g} years (15Y, 150M)")


def record(study_id: str, volume_sha256: str, age: str, user: str, role: str, event_id: str) -> dict:
    """The record: whose volume (its voxel digest, so that it never carries over to another volume), the age, who
    gave it (a clinician's ID and role) and the event.  No date: the day of a review can be the day of the visit."""
    return {"schema_version": SCHEMA, "study_id": study_id, "volume_sha256": volume_sha256, "age": age,
            "statement": "the patient's age at this study, which its header does not give in a form that reads",
            "by": {"user": user, "role": role}, "event": {"id": event_id}, "derived": []}


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def _derived(doc: dict) -> list[dict]:
    """The record's ``derived`` entries that are entries (a malformed one is no entry: recheck N3)."""
    d = doc.get("derived")
    return [x for x in d if isinstance(x, dict) and isinstance(x.get("volume_sha256"), str)] if isinstance(d, list) \
        else []


def with_derived(doc: dict, volume_sha256: str, by: str) -> dict:
    derived = [d for d in _derived(doc) if d.get("volume_sha256") != volume_sha256]
    return {**doc, "derived": derived + [{"volume_sha256": volume_sha256, "by": by}]}


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def holds_for(doc: dict | None, volume_sha256s, study_id: str | None = None) -> bool:
    """Does the record hold for one of these volume digests (and this study): its own volume or one predict derived
    from it, given by a doctor named by ID at an event, with a DICOM AS age?  A record with a field of the wrong type
    holds for nothing (it never crashes the command: recheck N3)."""
    d = _mapping(doc)
    by, event = _mapping(d.get("by")), _mapping(d.get("event"))
    digests = {x for x in (d.get("volume_sha256"), *(e["volume_sha256"] for e in _derived(d))) if _text(x)}
    wanted = {volume_sha256s} if isinstance(volume_sha256s, str) else \
        {x for x in (volume_sha256s or ()) if isinstance(x, str)}
    return d.get("schema_version") == SCHEMA and bool(wanted & digests) and \
        (study_id is None or d.get("study_id") == study_id) and by.get("role") in ROLES and \
        _text(by.get("user")) and _text(event.get("id")) and \
        isinstance(d.get("age"), str) and bool(volmeta.AGE.match(d["age"]))


def age_for(paths, volume_sha256s, study_id: str | None = None, params=None) -> str | None:
    """The doctor's age of a record next to one of ``paths`` that holds for one of these volume digests, or None.
    (An age over the plausible maximum, which ``parse`` refuses, the dentition check blocks as implausible.)"""
    for p in paths:
        if p is None:
            continue
        doc = read_record(p)
        if doc is not None and holds_for(doc, volume_sha256s, study_id):
            return doc["age"]
    return None
