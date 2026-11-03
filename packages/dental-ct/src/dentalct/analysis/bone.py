"""Alveolar bone around the roots.

Thickness is measured on rays that leave the root surface perpendicular to the tooth axis, buccally
and lingually, at fixed distances below the alveolar crest.  At each level every root seen in the
cross-section sends its own ray; a ray that meets another root before leaving the bone does not face
an outer surface and is dropped.  Membership of bone and tooth along a ray is read from the label
map with linear interpolation, so the thickness has sub-voxel resolution - but bone thinner than
about two voxels (0.6 mm at 0.3 mm voxels) is not reliably visible on CBCT, and every number below
that is reported as "< 0.6 mm (unreliable)" in the report.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage

from .. import labels as L
from ..geometry import unit
from .context import Case
from .frame import JawFrame
from .teeth import local_dirs

LEVELS_MM = (3.0, 6.0, 9.0)       # below the crest (plan: 3, 6 and 9 mm)
RAY_STEP = 0.05
RAY_LEN = 15.0
MAX_PDL_GAP = 0.8                 # root surface -> bone: allowed soft-tissue gap
THIN_MM = 1.0
VERY_THIN_MM = 0.5


def _ray(case: Case, start: np.ndarray, d: np.ndarray, fdi: int) -> dict:
    """Walk from inside a root outwards: root exit, bone entry, bone exit."""
    r = np.arange(0.0, RAY_LEN, RAY_STEP)
    pts = start[None] + r[:, None] * d[None]
    tooth = case.sample_mask([fdi], pts)
    bone = case.sample_mask(L.JAWBONES, pts)
    other_teeth = case.sample_mask([f for f in case.teeth if f != fdi], pts)
    inside = tooth >= 0.5
    if not inside[0]:
        return {"valid": False, "why": "start outside the root"}
    exit_i = int(np.argmax(~inside)) if (~inside).any() else None
    if exit_i is None:
        return {"valid": False, "why": "ray never leaves the root"}
    r_root = r[exit_i]
    after = slice(exit_i, None)
    b_in = bone[after] >= 0.5
    if not b_in.any():
        return {"valid": True, "root_exit_mm": r_root, "thickness_mm": 0.0, "gap_mm": None,
                "bone": False}
    j = int(np.argmax(b_in))
    r_b1 = r[exit_i + j]
    gap = r_b1 - r_root
    if other_teeth[exit_i: exit_i + j + 1].max() >= 0.5:
        return {"valid": False, "why": "another tooth before the bone"}
    if gap > MAX_PDL_GAP:
        return {"valid": True, "root_exit_mm": r_root, "thickness_mm": 0.0, "gap_mm": round(gap, 2),
                "bone": False}
    rest = bone[exit_i + j:] < 0.5
    k = int(np.argmax(rest)) if rest.any() else len(rest)
    r_b2 = r[min(len(r) - 1, exit_i + j + k)]
    seg = slice(exit_i + j, exit_i + j + k)
    if other_teeth[seg].max(initial=0) >= 0.5 or tooth[seg].max(initial=0) >= 0.5:
        return {"valid": False, "why": "ray reaches another root inside the bone"}
    return {"valid": True, "root_exit_mm": r_root, "thickness_mm": round(float(r_b2 - r_b1), 2),
            "gap_mm": round(float(gap), 2), "bone": True,
            "outer_point": (start + d * r_b2).round(2).tolist()}


def _root_centres(case: Case, fdi: int, apex: np.ndarray, a: np.ndarray, h: float,
                  m: np.ndarray, b: np.ndarray, slab: float = 0.3):
    """Centres of the root cross-sections at height h above the apex (one per root)."""
    P = case.tooth_points(fdi)
    if not len(P):
        return []
    t = (P - apex) @ a
    sel = np.abs(t - h) <= slab
    if sel.sum() < 3:
        return []
    Q = P[sel]
    uv = np.c_[(Q - apex) @ m, (Q - apex) @ b]
    # 2-D connected pieces on a 0.3 mm grid
    g = np.floor((uv - uv.min(0)) / 0.3).astype(int)
    grid = np.zeros(g.max(0) + 1, dtype=bool)
    grid[g[:, 0], g[:, 1]] = True
    lab, n = ndimage.label(grid, structure=np.ones((3, 3)))
    centres = []
    for c in range(1, n + 1):
        sel_c = lab[g[:, 0], g[:, 1]] == c
        if sel_c.sum() < 3:
            continue
        centres.append(Q[sel_c].mean(0))
    return centres


def thickness_at(case: Case, t: dict, fr: JawFrame, depth: float) -> dict:
    """Buccal / lingual bone thickness ``depth`` mm below the crest (worst root per side)."""
    fdi = t["fdi"]
    a, apex = np.array(t["axis"]), np.array(t["apex"])
    crest_t = t.get("_crest_t")
    if crest_t is None:
        return {}
    h = crest_t - depth
    if h < 0.5:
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
            out[side] = {"thickness_mm": worst["thickness_mm"], "gap_mm": worst.get("gap_mm"),
                         "bone_present": worst["bone"]}
    return out


def thickness_profile(case: Case, t: dict, fr: JawFrame, step: float = 0.5) -> dict:
    """Thickness every ``step`` mm from the CEJ to 1 mm above the apex, per side (for
    dehiscence / fenestration and the envelope)."""
    a, apex = np.array(t["axis"]), np.array(t["apex"])
    cej_t = t.get("_cej_t")
    if cej_t is None:
        return {}
    geo = {"axis": a, "crown_center": np.array(t["crown_center"])}
    _, _, m, b, _ = local_dirs(geo, fr)
    hs = np.arange(cej_t - 0.5, 1.0, -step)
    prof = {"buccal": [], "lingual": [], "height_mm": [round(float(h), 2) for h in hs]}
    for h in hs:
        centres = _root_centres(case, t["fdi"], apex, a, float(h), m, b)
        for side, d in (("buccal", b), ("lingual", -b)):
            vals = [r for r in (_ray(case, c, d, t["fdi"]) for c in centres) if r.get("valid")]
            prof[side].append(None if not vals else min(v["thickness_mm"] for v in vals))
    return prof


def _fill_unknown(v: list) -> list:
    """Levels where no valid ray was found take the value of the nearest known level."""
    out = list(v)
    known = [i for i, x in enumerate(out) if x is not None]
    if not known:
        return out
    for i, x in enumerate(out):
        if x is None:
            j = min(known, key=lambda k: abs(k - i))
            out[i] = out[j]
    return out


def dehiscence_fenestration(prof: dict, cej_t: float, cej_method: str, step: float = 0.5,
                            dehiscence_mm: float = 2.5, min_run_mm: float = 1.0,
                            crest_below_cej: float | None = None, relative_mm: float = 1.5) -> dict:
    """Bone margin below the CEJ per side.

    Dehiscence: the margin is more than ``dehiscence_mm`` below the CEJ AND more than
    ``relative_mm`` below the interproximal crest - a defect of this side, not general bone loss
    (that one is reported as bone level).  The usual manual CBCT definition is "> 2 mm"; the extra
    0.5 mm absorbs the measurement uncertainty (crest and CEJ are each found to about one voxel).
    Fenestration: below a bone-covered margin, a stretch of at least ``min_run_mm`` without bone,
    with bone again further apically."""
    out = {}
    if not prof:
        return out
    hs = prof["height_mm"]
    run = max(1, int(round(min_run_mm / step)))
    for side in ("buccal", "lingual"):
        raw = prof[side]
        if sum(x is not None for x in raw) < 3:
            continue
        v = _fill_unknown(raw)
        covered = [x is not None and x > 0.0 for x in v]
        known = [x is not None for x in v]
        margin_i = None
        for i in range(len(v)):
            win = covered[i:i + run]
            if len(win) == run and all(win):
                margin_i = i
                break
        res: dict = {}
        if margin_i is None:
            res["margin_below_cej_mm"] = None
            res["dehiscence"] = "suspected: no bone over the root on this side"
        else:
            depth = cej_t - hs[margin_i]
            res["margin_below_cej_mm"] = round(float(depth), 1)
            rel_ok = crest_below_cej is None or depth - crest_below_cej > relative_mm
            if depth > dehiscence_mm and rel_ok:
                res["dehiscence"] = "suspected" if cej_method == "enamel" else "possible (CEJ estimated)"
                if crest_below_cej is not None:
                    res["below_interproximal_crest_mm"] = round(float(depth - crest_below_cej), 1)
            # fenestration: below the margin, a run of uncovered levels followed by bone again
            i = margin_i + run
            while i < len(v):
                if known[i] and not covered[i]:
                    j = i
                    while j < len(v) and known[j] and not covered[j]:
                        j += 1
                    if j - i >= run and j < len(v) and any(covered[j:]):
                        res.setdefault("fenestrations", []).append(
                            {"from_below_cej_mm": round(float(cej_t - hs[i]), 1),
                             "to_below_cej_mm": round(float(cej_t - hs[j - 1]), 1)})
                    i = j
                else:
                    i += 1
        out[side] = res
    return out


def envelope(levels: dict, apical: dict) -> dict:
    """How far the root can move towards each cortex before touching it (thickness - 0.5 mm safety),
    cervical (3 mm), middle (6 mm) and apical."""
    def val(d, side):
        x = (d or {}).get(side, {}).get("thickness_mm")
        return None if x is None else round(max(0.0, x - 0.5), 2)
    return {"buccal": {"cervical": val(levels.get("3.0"), "buccal"),
                       "middle": val(levels.get("6.0"), "buccal"),
                       "apical": val(apical, "buccal")},
            "lingual": {"cervical": val(levels.get("3.0"), "lingual"),
                        "middle": val(levels.get("6.0"), "lingual"),
                        "apical": val(apical, "lingual")},
            "safety_margin_mm": 0.5}


def interdental(case: Case, a: dict, b: dict, fr: JawFrame) -> dict | None:
    """Contact between neighbouring crowns and the interdental bone crest below it.  The vertical
    distance contact -> crest predicts the papilla (Tarnow 1992: <= 5 mm almost always filled)."""
    fa, fb = a["fdi"], b["fdi"]
    box = case.union_bbox([fa, fb], pad_mm=1.0)
    if box is None:
        return None
    sub = case.lbl[box]
    off = np.array([s.start for s in box])
    ma, mb = sub == fa, sub == fb
    db = ndimage.distance_transform_edt(~mb, sampling=case.spacing_zyx)
    sa = ma & ~ndimage.binary_erosion(ma)
    ia = np.argwhere(sa)
    if not len(ia):
        return None
    Pa = case.to_world(ia + off)
    # crown part only: above the crest of tooth a
    ha = (Pa - np.array(a["apex"])) @ np.array(a["axis"])
    crest_a = a.get("_crest_t") or 0.0
    sel = ha >= crest_a
    if not sel.any():
        return None
    d = db[tuple(ia[sel].T)]
    j = int(np.argmin(d))
    p_contact = Pa[sel][j]
    gap = max(0.0, float(d[j]) - float(case.spacing_zyx.mean()))
    o = fr.occlusal
    # walk from the contact towards the roots until bone
    r = np.arange(0.0, 15.0, 0.1)
    pts = p_contact[None] - r[:, None] * o[None]
    bone = case.sample_mask(L.JAWBONES, pts)
    hit = np.where(bone >= 0.5)[0]
    res = {"pair": [fa, fb], "contact_gap_mm": round(gap, 2),
           "contact_point": p_contact.round(2).tolist()}
    if len(hit):
        res["contact_to_crest_mm"] = round(float(r[hit[0]]), 1)
        dist = res["contact_to_crest_mm"]
        res["papilla_risk"] = "low" if dist <= 5.0 else "moderate" if dist <= 6.0 else "high"
    if gap > 0.5:
        res["space_mm"] = round(gap, 1)
    return res


def analyse_bone(case: Case, t: dict, fr: JawFrame) -> dict:
    out: dict = {}
    levels = {}
    for dep in LEVELS_MM:
        r = thickness_at(case, t, fr, dep)
        if r:
            levels[f"{dep:.1f}"] = r
    out["thickness_below_crest"] = levels
    apical = {}
    if t.get("_crest_t") is not None and t["_crest_t"] > 2.0:
        apical = thickness_at(case, t, fr, t["_crest_t"] - 1.5)
    out["thickness_apical"] = apical
    prof = thickness_profile(case, t, fr)
    out["profile"] = prof
    cej_t, crest_t = t.get("_cej_t"), t.get("_crest_t")
    out["dehiscence_fenestration"] = dehiscence_fenestration(
        prof, cej_t or 0.0, t.get("cej", {}).get("method", ""),
        crest_below_cej=(cej_t - crest_t) if (cej_t is not None and crest_t is not None) else None)
    out["envelope"] = envelope(levels, apical)
    flags = []
    for dep, sides in levels.items():
        for side, v in sides.items():
            x = v.get("thickness_mm")
            if x is not None and x < VERY_THIN_MM:
                flags.append(f"{side} bone < {VERY_THIN_MM} mm at {float(dep):.0f} mm below the crest")
    for side, v in out["dehiscence_fenestration"].items():
        if v.get("dehiscence"):
            flags.append(f"{side} dehiscence {v['dehiscence']}"
                         + (f" (margin {v['margin_below_cej_mm']} mm below CEJ)"
                            if v.get("margin_below_cej_mm") is not None else ""))
        for fz in v.get("fenestrations", []):
            flags.append(f"{side} fenestration {fz['from_below_cej_mm']}-{fz['to_below_cej_mm']} mm "
                         "below CEJ")
    out["flags"] = flags
    return out


def unit_vec(v):
    return unit(v)
