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
* Synthetic phantoms are laid out by construction and open-dataset cases were checked by anatomy when imported
  (``datasets``): for them the header is trusted for left-right.

``qa.orientation.status``: ``consistent`` (anatomy agrees and left-right is trusted), ``confirmed`` (the doctor
confirmed the header of this very volume after a contradiction or where nothing else vouches for it; the
problems it overrides are listed), ``unconfirmed`` (everything else - a contradiction, too little anatomy to
judge, or a left-right nobody vouches for).  ``unconfirmed`` works like rule 3.6 and more: no tooth number, no output
with a side, the ``unnumbered_unsided`` mask, no geometric export.
"""

from __future__ import annotations

import json
from pathlib import Path

import SimpleITK as sitk
import yaml

from .. import labels as L
from ..params import config_dir

CONFIRMATION_SCHEMA = "ct_orientation_confirmation.v1"
TRUSTED_KINDS = {"phantom": "synthetic phantom (laid out by construction)",
                 "public": "open dataset (orientation checked by anatomy at import)"}
STATUSES = ("consistent", "confirmed", "unconfirmed")


# ----------------------------------------------------------------------------------------------
# Device profiles (configs/devices/*.yaml)
# ----------------------------------------------------------------------------------------------

def load_profiles(directory=None) -> list[dict]:
    """Device profiles; a profile whose header strings are still ``verify`` matches nothing."""
    d = config_dir(directory) / "devices"
    out = []
    for p in sorted(d.glob("*.yaml")) if d.is_dir() else []:
        doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if isinstance(doc, dict):
            out.append({**doc, "_file": p.name})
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
        m = prof.get("match") or {}
        pm, pmod = norm(m.get("manufacturer")), norm(m.get("model"))
        if "verify" in (pm, pmod) or not pm or not pmod:
            continue
        if (pm, pmod) == (man, mod):
            return prof
    return None


def lr_verified(profile: dict | None) -> bool:
    """True only for a profile with a passed asymmetric-phantom test for left-right (who and which record)."""
    o = (profile or {}).get("orientation") or {}
    v = o.get("lr_phantom_test") or {}
    return bool(o.get("lr_header_verified")) and v.get("result") == "passed" and bool(v.get("record"))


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
    if not p.is_file():
        return None
    doc = json.loads(p.read_text(encoding="utf-8"))
    return doc if isinstance(doc, dict) and doc.get("schema_version") == CONFIRMATION_SCHEMA else None


def confirmation(study_id: str, volume_sha256: str, user: str, role: str, event_id: str) -> dict:
    """The record ``confirm-orientation`` writes: who (a clinician's ID and role), the event, and the volume it
    holds for (its voxel digest), so that it never carries over to another volume.  ``predict`` adds the digest of
    the volume it derives from it (``derived``), so the confirmation also holds for that one.  No date: the day
    of a review can be the day of the visit (PS3.15 counts dates as identifying)."""
    return {"schema_version": CONFIRMATION_SCHEMA, "study_id": study_id, "volume_sha256": volume_sha256,
            "statement": "the patient's left, right, up and front in this volume are as its header gives them",
            "by": {"user": user, "role": role}, "event": {"id": event_id}, "derived": []}


def with_derived(doc: dict, volume_sha256: str, by: str) -> dict:
    """The confirmation extended to a volume made from the confirmed one (resampled, the same orientation)."""
    derived = [d for d in doc.get("derived") or [] if d.get("volume_sha256") != volume_sha256]
    return {**doc, "derived": derived + [{"volume_sha256": volume_sha256, "by": by}]}


def holds_for(doc: dict | None, volume_sha256s, study_id: str | None = None) -> bool:
    """A complete confirmation of this study for one of these volume digests."""
    d = doc or {}
    digests = {d.get("volume_sha256")} | {x.get("volume_sha256") for x in d.get("derived") or []}
    wanted = {volume_sha256s} if isinstance(volume_sha256s, str) else set(volume_sha256s or ())
    return d.get("schema_version") == CONFIRMATION_SCHEMA and bool(wanted & (digests - {None})) and \
        (study_id is None or d.get("study_id") == study_id) and bool((d.get("by") or {}).get("role")) and \
        bool((d.get("by") or {}).get("user")) and bool((d.get("event") or {}).get("id"))


# ----------------------------------------------------------------------------------------------
# The check
# ----------------------------------------------------------------------------------------------

def anatomy(labels: sitk.Image) -> dict:
    """Which axes the labels contradict: ``{"lr": bool|None, "si": ..., "ap": ...}`` (True = flipped, None = not
    enough anatomy to tell)."""
    from ..preprocess import check_label_orientation

    lbl = L.to_v1(sitk.GetArrayFromImage(labels))
    f = check_label_orientation(lbl, labels)
    return {"lr": f.get("lr_flipped"), "si": f.get("si_flipped"), "ap": f.get("ap_flipped")}


def assess(labels: sitk.Image, *, study_kind: str, device: dict | None = None, confirmation_doc: dict | None = None,
           volume_sha256=None, study_id: str | None = None, profiles: list[dict] | None = None,
           config=None) -> dict:
    """``qa.orientation`` of a study (see the module docstring).  ``volume_sha256``: the digest (or digests) of
    the volume analysed, which a confirmation must hold for."""
    try:
        flips = anatomy(labels)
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
    if study_kind in TRUSTED_KINDS:
        lr = {"source": "header", "trusted_because": TRUSTED_KINDS[study_kind]}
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
    elif valid:
        # the doctor vouches for the header after a contradiction or where the anatomy cannot tell (phase 2, 2.2)
        out["status"] = "confirmed"
        out["confirmed_by"] = {"role": conf["by"]["role"], "event": conf["event"]["id"]}
        out["overrides"] = list(problems)
    else:
        out["status"] = "unconfirmed"
        out["reasons"] = ["orientation_unconfirmed"]
    return out


def unconfirmed(orientation: dict | None) -> bool:
    """True unless the check ran and found the orientation consistent or confirmed (fail-safe)."""
    return (orientation or {}).get("status") not in ("consistent", "confirmed")
