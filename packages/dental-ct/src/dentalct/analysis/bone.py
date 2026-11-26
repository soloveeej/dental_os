"""Alveolar bone around the roots.

Thickness is measured on rays that leave the root surface perpendicular to the tooth axis, buccally
and lingually, at fixed distances below the alveolar crest (``bone_levels_mm``).  At each level every
root seen in the cross-section sends its own ray; a ray that meets another root before leaving the bone
does not face an outer surface and is dropped.  Membership of bone and tooth along a ray is read from the
label map with linear interpolation, so the thickness has sub-voxel resolution - but bone thinner than the
resolution limit (at least 0.6 mm, two voxels; ``resolution_limit_mm``) is not reliably visible on CBCT,
so such a thickness, and a ray that finds no bone at all, is "not determined" (``below_resolution``), never
0 mm (R-MIG-03, R-MEAS-02).

The verdicts of this module - thin bone, dehiscence, fenestration, the movement envelope for the planner,
the papilla risk - are given only when their parameters are approved (Q8 a); the measurements behind them
are always computed.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage

from .. import labels as L
from ..geometry import unit
from .context import Case
from .frame import JawFrame
from .status import distance, set_limited, set_na, set_verdict
from .teeth import closest_pairs, local_dirs, lowest_place

# the sampling of rays, cross-sections and levels: configs/thresholds.yaml (bone_rays, bone_cross_section,
# bone_profile, interdental_crest_search; dental-ct audit of 17.11.2026, P1-11)


def _ray(case: Case, start: np.ndarray, d: np.ndarray, fdi: int) -> dict:
    """Walk from inside a root outwards: root exit, bone entry, bone exit.  ``thickness_mm`` is the raw
    value (0.0 when no bone was found); the caller decides whether it is determined."""
    P = case.P
    rays = P["bone_rays"]
    r = np.arange(0.0, rays["length_mm"], rays["step_mm"])
    pts = start[None] + r[:, None] * d[None]
    tooth = case.sample_mask([fdi], pts)
    bone = case.sample_mask(L.JAWBONES, pts)
    other_teeth = case.sample_mask([f for f in case.teeth if f != fdi], pts)
    inside = tooth >= case.inside
    if not inside[0]:
        return {"valid": False, "why": "start outside the root"}
    exit_i = int(np.argmax(~inside)) if (~inside).any() else None
    if exit_i is None:
        return {"valid": False, "why": "ray never leaves the root"}
    r_root = r[exit_i]
    after = slice(exit_i, None)
    b_in = bone[after] >= case.inside
    if not b_in.any():
        return {"valid": True, "root_exit_mm": r_root, "thickness_mm": 0.0, "gap_mm": None,
                "bone": False}
    j = int(np.argmax(b_in))
    r_b1 = r[exit_i + j]
    gap = r_b1 - r_root
    if other_teeth[exit_i: exit_i + j + 1].max() >= case.inside:
        return {"valid": False, "why": "another tooth before the bone"}
    if gap > case.P["pdl_gap_max_mm"]:
        return {"valid": True, "root_exit_mm": r_root, "thickness_mm": 0.0, "gap_mm": round(gap, 2),
                "bone": False}
    rest = bone[exit_i + j:] < case.inside
    k = int(np.argmax(rest)) if rest.any() else len(rest)
    r_b2 = r[min(len(r) - 1, exit_i + j + k)]
    seg = slice(exit_i + j, exit_i + j + k)
    if other_teeth[seg].max(initial=0) >= case.inside or tooth[seg].max(initial=0) >= case.inside:
        return {"valid": False, "why": "ray reaches another root inside the bone"}
    # bone up to the end of the ray: the thickness is at least this much, not this much (audit 17.11.2026, P3-01)
    return {"valid": True, "root_exit_mm": r_root, "thickness_mm": round(float(r_b2 - r_b1), 2),
            "gap_mm": round(float(gap), 2), "bone": True, "at_least": not rest.any(),
            "outer_point": (start + d * r_b2).round(2).tolist()}


def _root_centres(case: Case, fdi: int, apex: np.ndarray, a: np.ndarray, h: float,
                  m: np.ndarray, b: np.ndarray, slab: float | None = None):
    """Centres of the root cross-sections at height h above the apex (one per root)."""
    P = case.P
    cut = P["bone_cross_section"]
    slab = cut["slab_half_mm"] if slab is None else slab
    pts = case.tooth_points(fdi)
    if not len(pts):
        return []
    t = (pts - apex) @ a
    sel = np.abs(t - h) <= slab
    if sel.sum() < cut["min_points"]:
        return []
    Q = pts[sel]
    uv = np.c_[(Q - apex) @ m, (Q - apex) @ b]
    # 2-D connected pieces on a coarse grid
    g = np.floor((uv - uv.min(0)) / cut["grid_mm"]).astype(int)
    grid = np.zeros(g.max(0) + 1, dtype=bool)
    grid[g[:, 0], g[:, 1]] = True
    lab, n = ndimage.label(grid, structure=np.ones((3, 3)))  # numeric: the 8-neighbourhood of a grid (connectivity)
    centres = []
    for c in range(1, n + 1):
        sel_c = lab[g[:, 0], g[:, 1]] == c
        if sel_c.sum() < cut["min_points"]:
            continue
        centres.append(Q[sel_c].mean(0))
    return centres


def thickness_at(case: Case, t: dict, fr: JawFrame, depth: float) -> dict:
    """Buccal / lingual bone thickness ``depth`` mm below the crest (worst root per side).  A thickness
    below the resolution limit - or no bone found on the ray - is not determined."""
    fdi = t["fdi"]
    a, apex = np.array(t["axis"]), np.array(t["apex"])
    crest_t = t.get("_crest_t")
    if crest_t is None:
        return {}
    h = crest_t - depth
    P = case.P
    if h < P["bone_profile"]["min_level_above_apex_mm"]:
        return {}
    geo = {"axis": a, "crown_center": np.array(t["crown_center"])}
    _, _, m, b, _ = local_dirs(geo, fr)
    out = {}
    centres = _root_centres(case, fdi, apex, a, h, m, b)
    for side, d in (("buccal", b), ("lingual", -b)):
        vals = []
        for c in centres:
            res = _ray(case, c, d, fdi)
            if res.get("valid"):
                vals.append(res)
        if vals:
            worst = min(vals, key=lambda v: v["thickness_mm"])
            # the root -> bone gap (periodontal space) is far below the resolution limit: internal only
            entry = {"_gap_mm": worst.get("gap_mm"), "bone_present": worst["bone"]}
            distance(entry, "thickness_mm", worst["thickness_mm"], case.res)
            if worst.get("at_least") and entry.get("thickness_mm") is not None:
                set_limited(entry, "thickness_mm", "ray_limit")
        else:
            # no root section at this level, or no ray that reaches bone without another tooth: the side is not
            # assessed - never left out, which would read as nothing to say (audit 17.11.2026, P1-06)
            entry = {"bone_present": None}
            set_na(entry, "thickness_mm", "dependency:roots_at_level")
        out[side] = entry
    return out


def thickness_profile(case: Case, t: dict, fr: JawFrame, step: float | None = None) -> dict:
    """Raw thickness every ``step`` mm (``bone_profile``) from below the CEJ to above the apex, per side - internal
    input of the dehiscence / fenestration rule (0.0 = no bone found on the ray)."""
    P = case.P
    lv = P["bone_profile"]
    step = lv["step_mm"] if step is None else step
    a, apex = np.array(t["axis"]), np.array(t["apex"])
    cej_t = t.get("_cej_t")
    if cej_t is None:
        return {}
    geo = {"axis": a, "crown_center": np.array(t["crown_center"])}
    _, _, m, b, _ = local_dirs(geo, fr)
    hs = np.arange(cej_t - lv["start_below_cej_mm"], lv["end_above_apex_mm"], -step)
    prof = {"buccal": [], "lingual": [], "height_mm": [round(float(h), 2) for h in hs]}
    for h in hs:
        centres = _root_centres(case, t["fdi"], apex, a, float(h), m, b)
        for side, d in (("buccal", b), ("lingual", -b)):
            vals = [r for r in (_ray(case, c, d, t["fdi"]) for c in centres) if r.get("valid")]
            prof[side].append(None if not vals else min(v["thickness_mm"] for v in vals))
    return prof


def dehiscence_fenestration(case: Case, prof: dict, cej_t: float, cej_estimated: bool,
                            crest_below_cej: float | None = None, step: float | None = None) -> dict:
    """Bone margin below the CEJ per side and the dehiscence / fenestration verdicts.

    Measurement: the margin (first level covered by bone for ``bone_margin_min_run_mm``) below the CEJ.  It
    needs a CEJ found from the enamel; with the fallback CEJ it is not assessed (``cej_not_found``).
    Dehiscence (verdict): the margin more than ``dehiscence_cej_margin_mm`` below the CEJ AND more than
    ``dehiscence_below_crest_mm`` below the interproximal crest.  Fenestration (verdict): below a covered
    margin, a stretch without bone, with bone again further apically - longer than ``fenestration_min_mm``
    it is a fenestration, from ``fenestration_suspect_min_mm`` a suspicion (OQ8 a).

    A level where no ray reached bone without meeting another tooth stays unknown - it never takes a neighbour's value
    (dental-ct audit of 17.11.2026, P1-06): the margin is the first covered run below which, and above which, nothing
    is unknown; with an unknown level above it, or no covered run and an unknown level, the side is not assessed; a
    side with fewer than three known levels is not assessed (``dependency:bone_thickness``) - never left out.
    ``step``: the profile's (``bone_profile``)."""
    P = case.P
    step = P["bone_profile"]["step_mm"] if step is None else step
    out = {}
    if not prof:
        return out
    hs = prof["height_mm"]
    run = max(1, int(round(P["bone_margin_min_run_mm"] / step)))
    fen_run = max(1, int(round(P["fenestration_suspect_min_mm"] / step)))
    for side in ("buccal", "lingual"):
        v = list(prof[side])
        res: dict = {}
        if cej_estimated:
            for key in ("margin_below_cej_mm", "dehiscence", "fenestrations"):
                set_na(res, key, "cej_not_found")
            out[side] = res
            continue
        known = [x is not None for x in v]
        if sum(known) < P["bone_profile"]["min_known_samples"]:
            _side_not_assessed(res, P, "dependency:bone_thickness")
            out[side] = res
            continue
        covered = [x is not None and x > 0.0 for x in v]
        margin_i = None
        for i in range(len(v)):
            win = covered[i:i + run]
            if len(win) == run and all(win):
                margin_i = i
                break
        if (margin_i is not None and not all(known[:margin_i])) or (margin_i is None and not all(known)):
            # the bone may begin at a level that could not be measured
            _side_not_assessed(res, P, "dependency:bone_thickness")
            out[side] = res
            continue
        if margin_i is None:
            set_na(res, "margin_below_cej_mm", *case.res.reasons)
            set_verdict(res, "dehiscence", P, ("dehiscence_cej_margin_mm", "dehiscence_below_crest_mm"),
                        "suspected: no bone over the root on this side")
            if set_verdict(res, "fenestrations", P, ("fenestration_min_mm", "fenestration_suspect_min_mm"), None):
                set_na(res, "fenestrations", "dependency:margin_below_cej_mm")
            out[side] = res
            continue
        depth = cej_t - hs[margin_i]
        res["margin_below_cej_mm"] = round(float(depth), 1)
        if crest_below_cej is not None:
            res["below_interproximal_crest_mm"] = round(float(depth - crest_below_cej), 1)
        rel_ok = crest_below_cej is None or depth - crest_below_cej > P["dehiscence_below_crest_mm"]
        met = depth > P["dehiscence_cej_margin_mm"] and rel_ok
        set_verdict(res, "dehiscence", P, ("dehiscence_cej_margin_mm", "dehiscence_below_crest_mm"),
                    "suspected" if met else None)
        # fenestration: below the margin, a run of uncovered levels followed by bone again
        fen = []
        bounded_by_unknown = False
        i = margin_i + run
        while i < len(v):
            if known[i] and not covered[i]:
                j = i
                while j < len(v) and known[j] and not covered[j]:
                    j += 1
                if j - i >= fen_run and j < len(v) and any(covered[j:]):
                    length = (j - i) * step
                    fen.append({"from_below_cej_mm": round(float(cej_t - hs[i]), 1),
                                "to_below_cej_mm": round(float(cej_t - hs[j - 1]), 1),
                                "length_mm": round(float(length), 1),
                                "class": "fenestration" if length > P["fenestration_min_mm"] else "suspected"})
                    # a stretch next to an unknown level may be longer than measured
                    bounded_by_unknown |= not known[j] or not known[i - 1]
                i = j
            else:
                i += 1
        if set_verdict(res, "fenestrations", P, ("fenestration_min_mm", "fenestration_suspect_min_mm"), fen) and \
                (bounded_by_unknown or not all(known[margin_i:])):
            set_limited(res, "fenestrations", "dependency:bone_thickness")
        out[side] = res
    return out


def _side_not_assessed(res: dict, P, why: str) -> None:
    """The margin, the dehiscence and the fenestrations of a side that cannot be judged: not assessed with ``why``
    (an enabled verdict too - a disabled one keeps its disabled status)."""
    set_na(res, "margin_below_cej_mm", why)
    if set_verdict(res, "dehiscence", P, ("dehiscence_cej_margin_mm", "dehiscence_below_crest_mm"), None):
        set_na(res, "dehiscence", why)
    if set_verdict(res, "fenestrations", P, ("fenestration_min_mm", "fenestration_suspect_min_mm"), None):
        set_na(res, "fenestrations", why)


def envelope(case: Case, levels: dict, apical: dict, reviewed: bool = False) -> dict:
    """How far the root can move towards each cortex: thickness - ``envelope_margin_mm`` per side at the
    cervical (first level), middle (second level) and apical level - a limit for the planner.

    Given only when the margin is approved AND the tooth was reviewed by the clinician (R-FUS-04); before
    that every value is null with ``param_pending:envelope_margin_mm`` or ``awaiting_review`` (R-MIG-01), and
    the verdict is disabled.  A level whose thickness is not determined stays null with its reasons - never 0."""
    P = case.P
    lv = [f"{x:.1f}" for x in P["bone_levels_mm"]]
    names = {"cervical": lv[0], "middle": lv[1] if len(lv) > 1 else None}  # numeric: index guard
    out: dict = {"buccal": {}, "lingual": {}}
    why = P.verdict("envelope_margin_mm").get("reasons", []) or ([] if reviewed else ["awaiting_review"])
    margin = P["envelope_margin_mm"]
    for side in ("buccal", "lingual"):
        for name, src in (("cervical", levels.get(names["cervical"])), ("middle", levels.get(names["middle"] or "")),
                          ("apical", apical)):
            entry = (src or {}).get(side)
            if why:
                set_na(out[side], name, *why)
            elif entry is None:
                set_na(out[side], name, "dependency:bone_thickness")
            elif entry.get("thickness_mm") is None:
                set_na(out[side], name, *(entry.get("not_assessed", {}).get("thickness_mm") or
                                          ["dependency:bone_thickness"]))
            else:
                out[side][name] = round(max(0.0, entry["thickness_mm"] - margin), 2)
    out["margin_mm"] = None if why else margin
    out["verdict"] = {"status": "disabled" if why else "enabled", "params": ["envelope_margin_mm"]}
    if why:
        out["verdict"]["reasons"] = list(why)
    else:
        out["verdict"]["reviewed"] = True
    return out


def interdental(case: Case, a: dict, b: dict, fr: JawFrame) -> dict | None:
    """Contact between neighbouring crowns and the interdental bone crest below it.  The vertical
    distance contact -> crest predicts the papilla (Tarnow 1992: <= 5 mm almost always filled): up to
    ``black_triangle_risk_mm`` low, from ``black_triangle_high_mm`` high, between them moderate (OQ8 a).

    The gap is the smallest distance between the two crowns' surface voxels (each crown: its tooth above its CEJ and
    its own crest - the contact lies on the crowns, never on roots whose labels touch below them: the recheck of stage
    6, N1), the contact point the lower edge of where it is reached (:func:`~.teeth.lowest_place` along the walk's
    direction - Tarnow measured from the lower edge of the contact point): the same for either order of the two teeth
    and on either side of the patient (dental-ct audit of 17.11.2026, P2-03 - v0 took tooth ``a``'s crown against all
    of ``b`` and the first closest voxel in the array's order; the review of its stage 6, S1).  A contact point inside
    another tooth (a retained one between the two) is no contact of this pair: its gap and everything from it are not
    assessed.  A gap that is measured - not below the resolution limit - is no contact either: a gap is seen at this
    resolution, and the contact-to-crest distance (Tarnow's, for teeth in contact) and the papilla risk are not
    assessed (``no_contact``; the recheck of stage 6, N1: 41-31 on the phantom, 0.8 mm apart, read 0.3 mm from the
    lowest of their tied places, on the roots); the crest under the place where such crowns come closest is the
    pair's all the same, kept for the TAD sites (``_place_to_crest_mm``, internal; the second recheck, R-a).  With
    either tooth's CEJ estimated, where the crowns are cut is an estimate: the gap and the distance to the crest are
    limited (``cej_not_found``; the second recheck, N-c), and so is the papilla risk read from that distance."""
    P = case.P
    fa, fb = a["fdi"], b["fdi"]
    walk = P["interdental_crest_search"]
    box = case.union_bbox([fa, fb], pad_mm=walk["pair_pad_mm"])
    if box is None:
        return None
    sub = case.lbl[box]
    off = np.array([s.start for s in box])

    def crown_surface(t: dict, f: int) -> np.ndarray:
        m = sub == f
        idx = np.argwhere(m & ~ndimage.binary_erosion(m))
        h = (case.to_world(idx + off) - np.array(t["apex"])) @ np.array(t["axis"])
        floor = max((v for v in (t.get("_cej_t"), t.get("_crest_t")) if v is not None), default=0.0)
        return idx[h >= floor]

    ia, ib = crown_surface(a, fa), crown_surface(b, fb)
    if not len(ia) or not len(ib):
        return None
    gap_mm, mids = closest_pairs(ia, ib, case.spacing_zyx)
    o = fr.occlusal
    p_contact = lowest_place(case.to_world(mids + off), -o, case.spacing_zyx)
    # walk from the contact towards the roots until bone
    r = np.arange(0.0, walk["walk_mm"], walk["walk_step_mm"])
    pts = p_contact[None] - r[:, None] * o[None]
    bone = case.sample_mask(L.JAWBONES, pts)
    hit = np.where(bone >= case.inside)[0]
    res = {"pair": [fa, fb], "contact_point": p_contact.round(2).tolist()}
    others = [v for v in case.teeth if v not in (fa, fb)]
    if others and case.sample_mask(others, p_contact[None])[0] >= case.inside:
        # another tooth lies between the two crowns (a retained one): they have no contact, and the walk would cross it
        for k in ("contact_gap_mm", "contact_to_crest_mm"):
            set_na(res, k, "other_tooth_between")
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")
        return res
    gap = distance(res, "contact_gap_mm", gap_mm, case.res)
    # the walk leaves the crowns and runs through the gum to the septum; one that never leaves a tooth before the bone,
    # or enters one again, runs along a root (the teeth tilted against the occlusal normal), and the bone it meets
    # there is no crest of this pair (review of stage 6, M4: 14.8 mm for 13-12 on the phantom, inside the canine).
    # Inside a tooth is past its surface: a walk along a crown's wall, at the inside fraction itself, is in the gum
    in_tooth = case.sample_mask(case.teeth, pts) > case.inside
    first = hit[0] if len(hit) else len(r)
    left = np.flatnonzero(~in_tooth[:first])          # the walk's places out of every tooth before the bone
    through_root = not len(left) or bool(in_tooth[left[0]:first].any())
    crest_mm = round(float(r[hit[0]]), 1) if len(hit) and hit[0] > 0 and not through_root else None
    estimated = bool(a.get("_cej_estimated") or b.get("_cej_estimated"))
    if gap is not None:
        # a gap seen at this resolution: no contact point - neither a distance from it to the crest nor the papilla's
        # risk (the recheck of stage 6, N1); the crest under the place where the crowns come closest stays the
        # pair's, for the TAD sites (its second recheck, R-a)
        res["space_mm"] = round(gap, 1)
        set_na(res, "contact_to_crest_mm", "no_contact")
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")
        if crest_mm is not None:
            res["_place_to_crest_mm"] = crest_mm
        if estimated:
            set_limited(res, "contact_gap_mm", "cej_not_found")
            set_limited(res, "space_mm", "cej_not_found")          # the same gap, rounded (its delta check)
        return res
    if crest_mm is not None:
        res["contact_to_crest_mm"] = crest_mm
        if estimated:                       # the crowns cut at an estimated CEJ (second recheck, N-c)
            set_limited(res, "contact_to_crest_mm", "cej_not_found")
        dist = res["contact_to_crest_mm"]
        risk = "low" if dist <= P["black_triangle_risk_mm"] else \
            "high" if dist >= P["black_triangle_high_mm"] else "moderate"
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), risk)
        if estimated and res["papilla_risk"] is not None:   # from that distance: limited alike
            set_limited(res, "papilla_risk", "cej_not_found")
    else:
        # the contact lies in bone (no crest below it), the walk runs through a root, or no bone within walk_mm
        # towards the roots: not assessed, never 0 mm nor silence (the full run of stage 6 of the audit of 17.11.2026:
        # the symmetric contact put the contact of a third molar below its crest at 0.0 mm; v0 left a pair whose walk
        # met no bone without a word); the verdict's record stays, as thin bone's does (review of stage 6, M3)
        why = "contact_in_bone" if len(hit) and hit[0] == 0 else "walk_in_root" if through_root else "crest_not_found"
        set_na(res, "contact_to_crest_mm", why)
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")
    return res


def analyse_bone(case: Case, t: dict, fr: JawFrame) -> dict:
    P = case.P
    out: dict = {}
    levels = {}
    for dep in P["bone_levels_mm"]:
        r = thickness_at(case, t, fr, dep)
        if r:
            levels[f"{dep:.1f}"] = r
    out["thickness_below_crest"] = levels
    apical = {}
    lv = P["apical_bone_level_mm"]
    if t.get("_crest_t") is not None and t["_crest_t"] > lv["min_crest_height_mm"]:
        apical = thickness_at(case, t, fr, t["_crest_t"] - lv["above_apex_mm"])
    out["thickness_apical"] = apical
    prof = thickness_profile(case, t, fr)
    out["_profile"] = prof              # raw (0.0 = no bone on the ray): internal input of the rule below
    cej_t, crest_t = t.get("_cej_t"), t.get("_crest_t")
    out["dehiscence_fenestration"] = dehiscence_fenestration(
        case, prof, cej_t or 0.0, bool(t.get("_cej_estimated")),
        crest_below_cej=(cej_t - crest_t) if (cej_t is not None and crest_t is not None) else None)
    out["envelope"] = envelope(case, levels, apical)
    # thin bone: a measured value under the approved threshold raises the flag; a level whose thickness is not
    # determined (below the resolution limit) can be thinner still, so then the verdict is not assessed, never "no"
    thin, undetermined = [], []
    for dep, sides in levels.items():
        for side, v in sides.items():
            x = v.get("thickness_mm")
            if x is not None and x < P["thin_bone_flag_mm"]:
                thin.append((side, float(dep), x))
            elif x is None:
                undetermined.extend((v.get("not_assessed") or {}).get("thickness_mm") or [])
    if set_verdict(out, "thin_bone", P, ("thin_bone_flag_mm",), thin) and not thin and undetermined:
        set_na(out, "thin_bone", *undetermined)
    flags = []
    for side, dep, x in out.get("thin_bone") or []:
        flags.append(f"{side} bone {x} mm at {dep:.0f} mm below the crest")
    for side, v in out["dehiscence_fenestration"].items():
        if v.get("dehiscence"):
            flags.append(f"{side} dehiscence {v['dehiscence']}"
                         + (f" (margin {v['margin_below_cej_mm']} mm below CEJ)"
                            if v.get("margin_below_cej_mm") is not None else ""))
        for fz in v.get("fenestrations") or []:
            flags.append(f"{side} {'fenestration' if fz['class'] == 'fenestration' else 'suspected fenestration'} "
                         f"{fz['from_below_cej_mm']}-{fz['to_below_cej_mm']} mm below CEJ")
    out["flags"] = flags
    return out


def unit_vec(v):
    return unit(v)
