"""Orientation of a scan, checked by anatomy (R-QA-04, R-MIG-06; phase 2, section 2.2).

* **Up-down and front-back** from the label map: the upper teeth and the maxilla above the lower teeth and the
  mandible, the incisors in front of the molars.  The model is trained with mirroring on these two axes, so its
  labels follow the anatomy, not the header: a header flipped on one of them shows as a contradiction.
* **Left-right** cannot be checked that way: the model is trained without left-right mirroring, so its "left"
  labels follow the image as the header lays it out.  The header is trusted for left-right only for a device and
  export path whose profile (``configs/devices/``) records a passed asymmetric-phantom test (the decision of
  06.11.2026: Axeos and Orthophos S 3D, once verified); any other clinic scan needs the doctor's confirmation,
  recorded with role and event (``dentalct confirm-orientation``).  The labels still check left-right where they
  can show a contradiction (left canal, sinus and teeth to the left of the right ones).
* Synthetic phantoms are laid out by construction: the header of a phantom is trusted for left-right when the
  record ``dentalct phantom`` wrote next to it holds for its voxels - never because of its ID (a clinic scan run as
  ``phantom:`` or ``pub:`` is a clinic scan).  Open-dataset IDs get no trust either.

``qa.orientation.status``: ``consistent`` (anatomy agrees and left-right is trusted), ``confirmed`` (the doctor
confirmed the header of this very volume where nothing else vouches for it, or after a contradiction of the
labels the confirmation names in ``acknowledges``; the problems it overrides are listed), ``unconfirmed``
(everything else - a contradiction nobody acknowledged, too little anatomy to judge, or a left-right nobody
vouches for).  ``unconfirmed`` works like rule 3.6 and more: no tooth number, no output
with a side, the ``unnumbered_unsided`` mask, no geometric export.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import SimpleITK as sitk
import yaml

from .. import labels as L
from ..params import config_dir

CONFIRMATION_SCHEMA = "ct_orientation_confirmation.v1"
PHANTOM_SCHEMA = "ct_phantom.v1"
ROLES = ("doctor",)                   # who may confirm (phase 2, 2.2: "лікар підтвердив")
STATUSES = ("consistent", "confirmed", "unconfirmed")
# what a plain confirmation covers - the doctor looked at the volume; a contradiction of the labels needs the
# doctor to have seen it and say so (``acknowledges``)
# (a phantom: ID without the record of ``dentalct phantom`` is not covered: it is a clinic scan in disguise or a
# broken phantom - write the phantom again)
COVERED_BY_LOOKING = ("lr_no_device_profile", "lr_header_not_verified", "anatomy_not_enough:si",
                      "anatomy_not_enough:ap", "check_failed")


# ----------------------------------------------------------------------------------------------
# Device profiles (configs/devices/*.yaml)
# ----------------------------------------------------------------------------------------------

def load_profiles(directory=None) -> list[dict]:
    """Device profiles (``_file`` their file name, ``_dir`` their folder, where the records they name lie); a profile
    whose header strings are still ``verify`` matches nothing."""
    d = config_dir(directory) / "devices"
    out = []
    for p in sorted(d.glob("*.yaml")) if d.is_dir() else []:
        doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if isinstance(doc, dict):
            out.append({**doc, "_file": p.name, "_dir": str(d)})
    return out


def match_profile(device: dict | None, profiles: list[dict]) -> dict | None:
    """The profile of a device (``{"manufacturer", "model"}`` from the sidecar): exact header strings, ignoring
    case and spaces at the ends; ``verify`` never matches."""
    def norm(s):
        return str(s or "").strip().lower()

    man, mod = norm((device or {}).get("manufacturer")), norm((device or {}).get("model"))
    if not man or not mod:
        return None
    for prof in profiles:
        m = prof.get("match") if isinstance(prof, dict) else None
        if not isinstance(m, dict):
            continue                              # no header strings: matches nothing (check-config refuses it)
        pm, pmod = norm(m.get("manufacturer")), norm(m.get("model"))
        if "verify" in (pm, pmod) or not pm or not pmod:
            continue
        sw = norm(m.get("software_versions"))
        if sw == "verify" or (sw and sw != norm((device or {}).get("software_versions"))):
            continue                          # the export path is part of the match when the profile names it
        if (pm, pmod) == (man, mod):
            return prof
    return None


def profiles_digest(directory=None) -> str:
    """sha256 of the device profiles in force (file names and contents): part of a predict record's configuration."""
    import hashlib

    h = hashlib.sha256()
    d = config_dir(directory) / "devices"
    for p in sorted(d.glob("*.yaml")) if d.is_dir() else []:
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def _set(value) -> bool:
    v = str(value or "").strip().lower()
    return bool(v) and v != "verify"


def lr_verified(profile: dict | None) -> bool:
    """True only for a profile with a passed asymmetric-phantom test for left-right: its record, the export path it
    covers, and a ``match`` that pins that path - the software version of the export (the decision of 06.11 names
    the device *and* the export path: a profile without the version would trust every export of the device, S-5);
    ``verify`` is no value."""
    def mapping(v):
        return v if isinstance(v, dict) else {}

    o = mapping(mapping(profile).get("orientation"))
    v = mapping(o.get("lr_phantom_test"))
    m = mapping(mapping(profile).get("match"))
    return bool(o.get("lr_header_verified")) and v.get("result") == "passed" and bool(v.get("record")) and \
        _set(v.get("export_path")) and all(_set(m.get(k)) for k in ("manufacturer", "model", "software_versions"))


def profile_errors(directory=None) -> list[str]:
    """What ``check-config`` refuses in the device profiles: a profile that marks left-right as verified without
    everything ``lr_verified`` needs (a passed test, its record, the export path, and header strings and a software
    version that pin it)."""
    out = []
    for prof in load_profiles(directory):
        m = prof.get("match")
        if not isinstance(m, dict) or not all(v is None or isinstance(v, str) for v in m.values()):
            out.append(f"devices/{prof.get('_file')}: match must be a mapping of header strings (manufacturer, model, "
                       "software_versions)")
        o = prof.get("orientation") if isinstance(prof.get("orientation"), dict) else {}
        if o.get("lr_header_verified") and not lr_verified(prof):
            out.append(f"devices/{prof.get('_file')}: lr_header_verified without a passed phantom test, its record, "
                       "its export path and match strings (manufacturer, model, software_versions) that pin that path")
        if not isinstance(o.get("lr_phantom_test"), dict) or \
                o["lr_phantom_test"].get("result") not in ("passed", "failed", "not_done"):
            out.append(f"devices/{prof.get('_file')}: lr_phantom_test.result must be passed, failed or not_done")
    return out


# ----------------------------------------------------------------------------------------------
# The doctor's confirmation
# ----------------------------------------------------------------------------------------------

def confirmation_path(image_path) -> Path:
    """``<ID>_orientation.json`` next to the volume (also for predict's ``<ID>_image``)."""
    from ..ids import strip_volume_name
    from ..io import strip_volume_ext

    p = Path(image_path)
    return p.with_name(strip_volume_name(strip_volume_ext(p.name)) + "_orientation.json")


def read_confirmation(image_path) -> dict | None:
    p = confirmation_path(image_path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
    except (ValueError, UnicodeDecodeError):
        return None                           # a broken record confirms nothing
    return doc if isinstance(doc, dict) and doc.get("schema_version") == CONFIRMATION_SCHEMA else None


def confirmation(study_id: str, volume_sha256: str, user: str, role: str, event_id: str,
                 contradictions: list[str] | tuple = ()) -> dict:
    """The record ``confirm-orientation`` writes: who (a clinician's ID and role), the event, the volume it holds
    for (its voxel digest, so that it never carries over to another volume) and the contradictions of the labels
    the doctor saw and accepts (``acknowledges``: axes ``si``, ``ap``, ``lr``); a contradiction found later and not
    acknowledged needs a new confirmation.  ``predict`` adds the digest of the volume it derives from it
    (``derived``).  No date: the day of a review can be the day of the visit (PS3.15 counts dates as identifying).
    The event is an ID, not yet an entry of the review journal (R-REV-03)."""
    return {"schema_version": CONFIRMATION_SCHEMA, "study_id": study_id, "volume_sha256": volume_sha256,
            "statement": "the patient's orientation in this volume, on all three axes, is as its header gives it",
            "acknowledges": {"contradictions": sorted(set(contradictions))},
            "by": {"user": user, "role": role}, "event": {"id": event_id}, "derived": []}


def with_derived(doc: dict, volume_sha256: str, by: str) -> dict:
    """The confirmation (or phantom record) extended to a volume made from its volume (resampled, the same
    orientation)."""
    derived = [d for d in doc.get("derived") or [] if d.get("volume_sha256") != volume_sha256]
    return {**doc, "derived": derived + [{"volume_sha256": volume_sha256, "by": by}]}


def holds_for(doc: dict | None, volume_sha256s, study_id: str | None = None) -> bool:
    """A complete confirmation of this study for one of these volume digests."""
    d = doc or {}
    digests = {d.get("volume_sha256")} | {x.get("volume_sha256") for x in d.get("derived") or []}
    wanted = {volume_sha256s} if isinstance(volume_sha256s, str) else set(volume_sha256s or ())
    return d.get("schema_version") == CONFIRMATION_SCHEMA and bool(wanted & (digests - {None})) and \
        (study_id is None or d.get("study_id") == study_id) and (d.get("by") or {}).get("role") in ROLES and \
        bool((d.get("by") or {}).get("user")) and bool((d.get("event") or {}).get("id"))


def covers(doc: dict, problems: list[str]) -> bool:
    """Every problem is one a doctor's look settles, or a contradiction the doctor acknowledged."""
    acked = set(((doc or {}).get("acknowledges") or {}).get("contradictions") or [])
    for p in problems:
        if p in COVERED_BY_LOOKING:
            continue
        if p.startswith("anatomy_contradicts_header:") and p.split(":", 1)[1] in acked:
            continue
        return False
    return True


# ----------------------------------------------------------------------------------------------
# Phantoms: trusted by their record, not by their ID
# ----------------------------------------------------------------------------------------------

def phantom_record_path(image_path) -> Path:
    from ..ids import strip_volume_name
    from ..io import strip_volume_ext

    p = Path(image_path)
    return p.with_name(strip_volume_name(strip_volume_ext(p.name)) + "_phantom.json")


def phantom_record(study_id: str, volume_sha256: str, labels_sha256: str) -> dict:
    """What ``dentalct phantom`` writes next to a phantom: the digests of the volume and the label map it made."""
    return {"schema_version": PHANTOM_SCHEMA, "study_id": study_id, "volume_sha256": volume_sha256,
            "labels_sha256": labels_sha256, "derived": []}


def read_phantom_record(image_path) -> dict | None:
    p = phantom_record_path(image_path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
    except (ValueError, UnicodeDecodeError):
        return None
    return doc if isinstance(doc, dict) and doc.get("schema_version") == PHANTOM_SCHEMA else None


def phantom_holds(doc: dict | None, digests, study_id: str | None = None) -> bool:
    """The record holds for one of these volume digests: the phantom's volume or a volume ``predict`` made from it
    (``derived``).  The voxels bind it, not the ID (``study_id`` is not compared: the same phantom may run as
    ``phantom:<name>`` or under its file name).  ``labels_sha256`` only says which label map came with it."""
    d = doc or {}
    wanted = {digests} if isinstance(digests, str) else set(digests or ())
    have = {d.get("volume_sha256")} | {x.get("volume_sha256") for x in d.get("derived") or [] if isinstance(x, dict)}
    return d.get("schema_version") == PHANTOM_SCHEMA and bool(wanted & (have - {None}))


# ----------------------------------------------------------------------------------------------
# The check
# ----------------------------------------------------------------------------------------------

def anatomy(labels: sitk.Image, image: sitk.Image | None = None, P=None, basis: dict | None = None) -> dict:
    """Which axes the labels contradict: ``{"lr": bool|None, "si": ..., "ap": ...}`` (True = flipped, None = not
    enough anatomy to tell).  ``image``: the grey volume on the same grid - a volume of one jaw is judged up-down
    by where the enamel lies, which only the grey values show; without it that axis is not judged.  ``basis`` (a
    dict, filled when given): ``si: "enamel"`` when the enamel vote decided up-down."""
    from ..preprocess import check_label_orientation

    lbl = L.to_v1(sitk.GetArrayFromImage(labels))
    if image is not None and image.GetSize() != labels.GetSize():
        image = None
    why: dict = {}
    f = check_label_orientation(lbl, image if image is not None else labels, P, why)
    out = {"lr": f.get("lr_flipped"), "si": f.get("si_flipped"), "ap": f.get("ap_flipped")}
    present = set(np.unique(lbl).tolist())
    upper = {L.MAXILLA} | {v for v in L.PERMANENT_FDI if L.jaw_of(v) == "upper"}
    lower = {L.MANDIBLE} | {v for v in L.PERMANENT_FDI if L.jaw_of(v) == "lower"}
    if image is None and not (present & upper and present & lower):
        out["si"] = None                      # one jaw and no grey values: the enamel vote would read label values
        why["si"] = None
    if basis is not None:
        basis.update(why)
    return out


def assess(labels: sitk.Image, *, study_kind: str, device: dict | None = None, confirmation_doc: dict | None = None,
           volume_sha256=None, study_id: str | None = None, profiles: list[dict] | None = None,
           config=None, image: sitk.Image | None = None, phantom_doc: dict | None = None,
           trust_phantom_id: bool = False) -> dict:
    """``qa.orientation`` of a study (see the module docstring).  ``volume_sha256``: the digest (or digests) of
    the volume analysed, which a confirmation or a phantom record must hold for.  A phantom is trusted for
    left-right by the record ``dentalct phantom`` wrote for this very volume (``phantom_doc``); a library call may
    vouch for its own phantom (``trust_phantom_id``) - the CLI never does.  Open-dataset IDs are not trusted."""
    from ..params import load_params

    P = load_params(config)
    basis: dict = {}
    try:
        flips = anatomy(labels, image, P, basis)
        failed = None
    except Exception as exc:  # noqa: BLE001 - a check that cannot run must not let the sides through
        flips, failed = {"lr": None, "si": None, "ap": None}, type(exc).__name__
    problems = []
    if failed:
        problems.append("check_failed")
    for ax in ("si", "ap"):
        if flips[ax] is True:
            problems.append(f"anatomy_contradicts_header:{ax}")
        elif flips[ax] is None:
            problems.append(f"anatomy_not_enough:{ax}")
    if flips["lr"] is True:
        problems.append("anatomy_contradicts_header:lr")
    if study_kind == "phantom" and (trust_phantom_id or phantom_holds(phantom_doc, volume_sha256, study_id)):
        lr = {"source": "header", "trusted_because": "synthetic phantom, laid out by construction" +
              (" (library call)" if trust_phantom_id else " (its record)")}
    elif study_kind == "phantom":
        lr = {"source": None, "trusted_because": None}
        problems.append("lr_phantom_without_record")
    else:
        profiles = load_profiles(config) if profiles is None else profiles
        prof = match_profile(device, profiles)
        if lr_verified(prof):
            lr = {"source": "header", "trusted_because": f"device profile {prof.get('name') or prof['_file']}"}
        else:
            lr = {"source": None, "trusted_because": None,
                  "device_profile": (prof or {}).get("name") or (prof or {}).get("_file")}
            problems.append("lr_header_not_verified" if prof else "lr_no_device_profile")
    out = {"anatomy": {k: (None if v is None else not v) for k, v in flips.items()},   # True = agrees with header
           "lr": lr, "problems": problems}
    if failed:
        out["error"] = failed
    conf = confirmation_doc or {}
    valid = holds_for(conf, volume_sha256, study_id)
    if not problems:
        out["status"] = "consistent"
    elif valid and covers(conf, problems):
        # the doctor vouches for the header after a contradiction they saw, or where the anatomy cannot tell
        out["status"] = "confirmed"
        out["confirmed_by"] = {"role": conf["by"]["role"], "event": conf["event"]["id"]}
        out["overrides"] = list(problems)
    else:
        out["status"] = "unconfirmed"
        # up-down undecided or contradicted by the enamel vote, whose numbers are protective and pending: the reason
        # says so (dental-ct audit of 17.11.2026, P1-11)
        vote = P.pending("orientation_enamel_vote") if basis.get("si") == "enamel" and flips["si"] is not False else []
        out["reasons"] = ["orientation_unconfirmed", *vote]
        if valid:
            out["confirmation_does_not_cover"] = [p for p in problems if not covers(conf, [p])]
    return out


def unconfirmed(orientation: dict | None) -> bool:
    """True unless the check ran and found the orientation consistent or confirmed (fail-safe)."""
    return (orientation or {}).get("status") not in ("consistent", "confirmed")
