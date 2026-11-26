"""Type of dentition and the block of rule 3.6 (R-QA-08, R-MIG-05; phase 2, section 2.2).

The model has no classes for primary teeth: in a primary or mixed dentition it gives primary teeth and germs the
numbers of permanent teeth, so every tooth number - and everything keyed by it - may be wrong.  The check decides
the dentition from the age at the study (the anonymiser's sidecar, R-ANON-01) and from signs in the label map;
a primary, mixed or undetermined dentition blocks the numbering (fail-safe):

* a known age under ``dentition_adult_age_years`` (protective; start value 18 years, the decision of 06.11.2026,
  until validation V-03 of the image signs) blocks, whatever the image shows;
* so does age data the header holds from which no unambiguous age follows (``age_status`` ``unreadable`` in the
  anonymiser's sidecar; the user's decisions of 08.11.2026): it may be a minor's, and an export that writes the
  age in a form not read here shows at once on all its studies; an age status ``dentalct migrate`` could not verify
  (``unverified``: a sidecar of an earlier version without an age, its export gone); and an age over
  ``age_plausible_max_years`` (protective, start value 100 years: a placeholder birth date gives 126) - until the
  doctor gives the age (``confirm-age`` or ``confirm-orientation --age``; only where no age read from the header);
* the signs in the image are looked for whatever the age (an unknown age does not cancel them):
  - a primary-tooth class (51-85) in the label map;
  - a germ: a tooth object at positions 1-7 whose crown tip lies deeper than ``dentition_germ_depth_mm``
    (protective, start value 4 mm, v0's depth of "below the occlusal plane") under the occlusal plane of its jaw;
  - more tooth objects in a quadrant than its 8 positions (primary teeth and their successors together); an
    object is a separate piece of a tooth label of at least ``dentition_object_min_mm3`` (protective);
  - not determinable: no tooth at all, no occlusal plane in either jaw (a jaw with too few teeth for its own
    plane is measured against the opposing one, as the analysis does), teeth only without numbers, tooth objects
    without a number next to numbered ones (their position is unknown, so neither the count nor the germ test
    covers them), or the check itself failing;
* age unknown (no age at all): a sign of a mixed dentition or a dentition that cannot be determined blocks;
* adult: a check that failed, or a map without a numbered tooth, blocks too (type ``unknown``: no verdict is no
  clearance); otherwise the dentition is permanent: a germ, extra objects or a primary class in a quadrant (a
  persistent primary tooth next to its retained successor, or a supernumerary tooth) make that quadrant's tooth
  numbers "not assessed" (``no_class:primary_tooth``), unnumbered tooth objects those of their jaw
  (``dependency:numbering``); no occlusal plane at all leaves the germ test not run (``signs_not_checked``),
  which is said, not blocked (the user's decision of 08.11.2026: a small field of view of an adult keeps its
  numbers, with the germs marked not checked); the rest is as usual.

The reasons name only the parameters behind the decision (``param_pending`` of the age when the age decided, of
the germ depth and the object size when a sign did).

The public record (``qa.dentition``) holds words and counts only - never a tooth number - so it can go into the
outputs of a blocked study as it is.
"""

from __future__ import annotations

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from .. import labels as L
from .. import volmeta
from ..params import Params, load_params

STRUCT26 = np.ones((3, 3, 3), dtype=bool)
POSITIONS = 8          # numeric: FDI positions in a quadrant (anatomy, not a threshold)
TYPES_BLOCKED = ("primary", "mixed", "unknown")
PARAMETERS = ("dentition_adult_age_years", "dentition_germ_depth_mm", "dentition_object_min_mm3", "tooth_scope")
MIXED_SIGNS = ("primary_classes", "germs", "extra_objects")


def segment_of(fdi: int) -> str:
    """The quadrant in words (``lower_left``): what a block may show instead of a number."""
    return f"{L.jaw_of(fdi)}_{L.side_of(fdi)}"


def signs(labels: sitk.Image, params: Params | None = None) -> dict:
    """The image signs of the label map.  Needs no grey values: the geometry is the label map's."""
    from ..analysis.context import Case
    from ..analysis.frame import build_frames, frame_for
    from ..analysis.teeth import raw_geometry

    P = params or load_params()
    case = Case(labels, labels, params=P)                    # geometry only: no grey value is read
    teeth = [int(v) for v in np.unique(case.lbl) if L.is_tooth(v)]
    unnumbered = [v for v in L.UNNUMBERED_TEETH if v in case.present]
    geo = {}
    for f in teeth:
        if f in L.PERMANENT_FDI:
            g = raw_geometry(case, f)
            if g is not None:
                geo[f] = g
    frames = build_frames(geo, P)
    min_vox = P["dentition_object_min_mm3"] / case.voxel_mm3
    depth = P["dentition_germ_depth_mm"]
    germ_to = int(P["tooth_scope"]["germ_to_position"])      # a third molar below the plane is common in adults
    objects = []
    unnumbered_objects: dict[str, int] = {}
    for v in unnumbered:                                  # tooth objects without a number (90 upper, 91 lower)
        box = case.bbox(v)
        lab, _ = ndimage.label(case.lbl[box] == v, structure=STRUCT26)
        n = int((np.bincount(lab.ravel())[1:] >= min_vox).sum())
        if n:
            unnumbered_objects["upper" if v == L.UPPER_TEETH_UNNUMBERED else "lower"] = n
    for f in teeth:
        box = case.bbox(f)
        lab, _ = ndimage.label(case.lbl[box] == f, structure=STRUCT26)
        sizes = np.bincount(lab.ravel())[1:]
        off = np.array([s.start for s in box])
        fr = frame_for(frames, f)                         # a jaw with too few teeth takes the opposing plane
        for ci in np.flatnonzero(sizes >= min_vox):
            tip = None
            if fr is not None:
                tip = float(fr.height(case.to_world(np.argwhere(lab == ci + 1) + off)).max())
            objects.append({"segment": segment_of(f), "jaw": L.jaw_of(f), "deciduous": f in L.DECIDUOUS_FDI,
                            "germ": f in L.PERMANENT_FDI and L.position(f) <= germ_to
                            and tip is not None and tip < -depth})
    per_segment: dict[str, int] = {}
    for o in objects:
        per_segment[o["segment"]] = per_segment.get(o["segment"], 0) + 1
    jaws = sorted({o["jaw"] for o in objects})
    return {"objects": len(objects), "all_primary_classes": bool(objects) and all(o["deciduous"] for o in objects),
            "primary_classes": sorted({o["segment"] for o in objects if o["deciduous"]}),
            "germs": sorted({o["segment"] for o in objects if o["germ"]}),
            "germ_objects": sum(o["germ"] for o in objects),
            "extra_objects": sorted(s for s, n in per_segment.items() if n > POSITIONS),
            "objects_per_segment": dict(sorted(per_segment.items())),
            "jaws_without_plane": [j for j in jaws if frame_for(frames, _any_tooth(j)) is None],
            "borrowed_plane": [j for j in jaws if frames.get(j) is None],
            "unnumbered_teeth": bool(unnumbered),
            "unnumbered_objects": dict(sorted(unnumbered_objects.items()))}


def _any_tooth(jaw: str) -> int:
    return L.arch_order(jaw)[0]


# the parameters behind each basis of the decision (m3: only these are named as pending)
BEHIND = {"age_under_adult": ("dentition_adult_age_years",), "adult": ("dentition_adult_age_years",),
          "age_unreadable": ("dentition_adult_age_years",), "age_unverified": ("dentition_adult_age_years",),
          "age_implausible": ("age_plausible_max_years",),
          "germs": ("dentition_germ_depth_mm", "dentition_object_min_mm3"),
          "extra_objects": ("dentition_object_min_mm3",), "primary_classes": ("dentition_object_min_mm3",),
          "no_teeth": ("dentition_object_min_mm3",), "unnumbered_objects": ("dentition_object_min_mm3",),
          "no_plane": ("min_teeth_plane",)}            # a plane needs that many teeth in a jaw (m3)
# what leaves an adult's dentition undetermined and so blocks it too (S1): nothing numbered to judge, or no check
ADULT_BLOCKING = ("check_failed", "no_teeth", "unnumbered_teeth")


def _pending(basis, P: Params) -> list[str]:
    names = [n for b in basis for n in BEHIND.get(b, ())]
    return [r for n in dict.fromkeys(names) for r in P.pending(n)]


def same_age(record: dict | None, age: str | None, age_status: str | None) -> bool:
    """Was this ``qa.dentition`` made with this age and age status (S-4)?  A record without a status (made before
    the status existed) is not."""
    a = (record or {}).get("age") or {}
    return a.get("value") == (age or None) and a.get("status") == age_status and "status" in a


def assess(labels: sitk.Image, age: str | None = None, params: Params | None = None,
           age_source: str | None = None, age_status: str | None = None) -> dict:
    """``qa.dentition`` of a study: the type (``permanent``, ``mixed``, ``primary``, ``unknown``), whether rule 3.6
    blocks the numbering, why, and - in an adult - the quadrants whose numbers are not assessed.  ``age_status``
    is the sidecar's (``known``, ``unknown``, ``unreadable``, ``unverified``; None without a sidecar, ``no_sidecar``
    for a clinic study without it); an age over the plausible maximum, an age given that does not read as DICOM AS
    (review S4), or a clinic study without its sidecar (recheck N2) blocks as a minor's does."""
    P = params or load_params()
    try:
        s = signs(labels, P)
        failed = False
    except Exception as exc:  # noqa: BLE001 - a check that cannot run must not let the numbers through
        s, failed = {"error": type(exc).__name__}, True
    years = volmeta.age_years(age)
    implausible = years is not None and years > P["age_plausible_max_years"]
    malformed = bool(str(age or "").strip()) and years is None     # an age given that does not read: unreadable
    if implausible:
        years = None                  # an age over the plausible maximum reads as no age (08.11.2026)
    mixed = [k for k in MIXED_SIGNS if s.get(k)]
    undetermined = ["check_failed"] if failed else []
    if not failed:
        if not s["objects"]:
            undetermined.append("unnumbered_teeth" if s["unnumbered_teeth"] else "no_teeth")
        elif s.get("unnumbered_objects"):
            undetermined.append("unnumbered_objects")
        if s["jaws_without_plane"]:
            undetermined.append("no_plane")
    if mixed:
        kind = "primary" if s.get("all_primary_classes") else "mixed"
    elif undetermined:
        kind = "unknown"
    else:
        kind = "permanent"
    basis = mixed + undetermined
    segments: dict[str, list[str]] = {}
    extra: dict = {}
    if years is not None and years < P["dentition_adult_age_years"]:
        blocked = True
        basis = ["age_under_adult"] + basis
        if kind == "permanent":
            kind = "unknown"          # the image signs do not clear a minor until V-03 validates them
    elif years is None and (implausible or malformed or age_status in (*volmeta.BLOCKING_AGE_STATUSES,
                                                                        volmeta.NO_SIDECAR)):
        # the header has age data from which no age reads (08.11.2026), a migrated sidecar's age status could not be
        # verified, the age is implausible, an age given does not read, or a clinic study's sidecar is not there: as a
        # minor's
        blocked = True
        basis = ["age_implausible" if implausible else "age_unreadable" if malformed else f"age_{age_status}"] + basis
        if kind == "permanent":
            kind = "unknown"
    elif years is None:
        blocked = kind in TYPES_BLOCKED
        if not blocked:
            basis = ["age_unknown", "no_sign"]
        else:
            basis = ["age_unknown"] + basis
    elif any(u in ADULT_BLOCKING for u in undetermined):
        blocked, kind = True, "unknown"   # an adult, but nothing the numbers could be checked on (S1)
        basis = ["adult"] + basis
    else:
        blocked = False
        kind = "permanent"            # an adult: the signs point at single quadrants, not at a mixed dentition
        for k in MIXED_SIGNS:
            for seg in s.get(k) or []:
                segments.setdefault(seg, ["no_class:primary_tooth"])
                segments[seg] += _pending(["adult", k], P=P)
        for jaw in s.get("unnumbered_objects") or {}:
            for seg in (f"{jaw}_left", f"{jaw}_right"):   # an object without a number may sit in either quadrant
                segments.setdefault(seg, [])
                segments[seg] += ["dependency:numbering", *_pending(["unnumbered_objects"], P=P)]
        if "no_plane" in undetermined:
            extra["signs_not_checked"] = ["germs"]   # no plane to measure a germ against (decision 1 a, 08.11.2026)
        basis = ["adult"] + basis
    out = {"type": kind, "blocked": blocked, "basis": basis,
           "age": {"value": age or None, "source": age_source if age else None, "status": age_status},
           "signs": s, **extra,
           "method": "age at the study and signs in the label map (start values; validation V-03 not done)"}
    if blocked:
        out["reasons"] = ["mixed_dentition", *_pending(basis, P=P)]
    if segments:
        out["segments"] = {k: list(dict.fromkeys(v)) for k, v in sorted(segments.items())}
    return out


def without_sides(dentition: dict) -> dict:
    """The record with jaws instead of quadrants - for a study whose left-right is not confirmed (R-QA-04): a
    quadrant's name is a side."""
    def jaw(seg: str) -> str:
        return str(seg).split("_")[0]

    d = {k: v for k, v in dentition.items() if k != "segments"}
    s = dict(d.get("signs") or {})
    for k in ("primary_classes", "germs", "extra_objects"):
        if isinstance(s.get(k), list):
            s[k] = sorted({jaw(x) for x in s[k]})
    if isinstance(s.get("objects_per_segment"), dict):
        per_jaw: dict[str, int] = {}
        for seg, n in s.pop("objects_per_segment").items():
            per_jaw[jaw(seg)] = per_jaw.get(jaw(seg), 0) + n
        s["objects_per_jaw"] = per_jaw
    d["signs"] = s
    if dentition.get("segments"):
        d["jaws_withheld"] = sorted({jaw(x) for x in dentition["segments"]})
    return d


def blocked(dentition: dict | None) -> bool:
    """True unless the check ran and cleared the numbering (fail-safe: no record is a block)."""
    return not dentition or bool(dentition.get("blocked", True))
