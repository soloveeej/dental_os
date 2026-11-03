"""Per-tooth geometry: axis, apices, crown tip, alveolar crest, CEJ estimate, lengths and angles.

Heights ``t`` are measured along the tooth axis from the (mean) apex, in mm.  The axis runs from
the apex (mid-point of the apices of multi-rooted teeth) to the centre of the coronal 30 % of the
tooth - the usual radiographic long axis.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage

from .. import labels as L
from ..geometry import principal_axes, unit
from .context import Case
from .frame import JawFrame

SECTORS = ("buccal", "mesial", "lingual", "distal")
CONTACT_MM = 0.65          # tooth surface voxel this close to bone counts as "in bone"
STRUCT26 = np.ones((3, 3, 3), dtype=bool)


def _occlusal_guess(fdi: int) -> np.ndarray:
    return np.array([0, 0, -1.0]) if L.jaw_of(fdi) == "upper" else np.array([0, 0, 1.0])


def raw_geometry(case: Case, fdi: int) -> dict | None:
    """Geometry that needs no reference frame (used to build the frame)."""
    box = case.bbox(fdi, pad_mm=0.6)
    if box is None:
        return None
    sub = case.lbl[box] == fdi
    idx = np.argwhere(sub)
    if len(idx) < 30:
        return None
    off = np.array([s.start for s in box])
    P = case.to_world(idx + off)
    c, w, V = principal_axes(P)
    a = V[:, 0]
    o = _occlusal_guess(fdi)
    t = (P - c) @ a
    if abs(a @ o) > 0.5:
        if a @ o < 0:
            a, t = -a, -t
        how = "jaw"
    else:
        # sideways tooth (impacted): the crown end is the bulkier one
        lo, hi = np.percentile(t, [15, 85])
        if (t >= hi).sum() < (t <= lo).sum():
            a, t = -a, -t
        how = "bulk"
    L_len = t.max() - t.min()
    # roots: connected pieces of the apical 40 %
    apical = idx[t < t.min() + 0.4 * L_len]
    apices, n_roots = [], 0
    if len(apical):
        m = np.zeros(sub.shape, dtype=bool)
        m[tuple(apical.T)] = True
        lab, n = ndimage.label(m, structure=STRUCT26)
        sizes = np.bincount(lab.ravel())[1:]
        min_vox = max(3, int(2.0 / case.voxel_mm3))
        for ci in range(n):
            if sizes[ci] < min_vox:
                continue
            pts = case.to_world(np.argwhere(lab == ci + 1) + off)
            tt = (pts - c) @ a
            apices.append(pts[tt <= tt.min() + 0.5].mean(0))
            n_roots += 1
    if not apices:
        apices = [P[t <= t.min() + 0.5].mean(0)]
        n_roots = 1
    apex = np.mean(apices, axis=0)
    crown_center = P[t >= t.max() - 0.3 * L_len].mean(0)
    axis = unit(crown_center - apex)
    t2 = (P - apex) @ axis
    tip_mask = t2 >= t2.max() - 0.5
    crown_tip = P[tip_mask].mean(0)
    return {"fdi": fdi, "n_voxels": int(len(idx)), "volume_mm3": round(len(idx) * case.voxel_mm3, 1),
            "centroid": c, "axis": axis, "apex": apex, "apices": apices, "n_roots": n_roots,
            "crown_center": crown_center, "crown_tip": crown_tip,
            "length_mm": float(t2.max() - min(0.0, t2.min())), "orientation_from": how,
            "_box": box}


# ----------------------------------------------------------------------------------------------
# Frame-dependent measurements
# ----------------------------------------------------------------------------------------------

def local_dirs(g: dict, fr: JawFrame):
    """Mesial and buccal unit vectors perpendicular to the tooth axis."""
    a = g["axis"]
    m3, b3, s = fr.directions(g["crown_center"])
    m = unit(m3 - a * (m3 @ a))
    b = unit(b3 - a * (b3 @ a))
    return m3, b3, m, b, s


def angles(g: dict, fr: JawFrame) -> dict:
    a, o = g["axis"], fr.occlusal
    m3, b3, _, _, s = local_dirs(g, fr)
    ang = float(np.degrees(np.arctan2(a @ m3, a @ o)))
    inc = float(np.degrees(np.arctan2(a @ b3, a @ o)))
    tilt = float(np.degrees(np.arccos(np.clip(a @ o, -1, 1))))
    return {"angulation_deg": round(ang, 1), "inclination_deg": round(inc, 1),
            "tilt_from_plane_normal_deg": round(tilt, 1), "arc_mm": round(s, 1)}


def surface_profile(case: Case, g: dict, fr: JawFrame, step: float = 0.3) -> dict:
    """Per-sector bone contact along the root and the grey level just under the tooth surface.

    Returns bins of height t (mm from the apex) with, per sector, the fraction of surface voxels
    touching bone, plus the median grey value of the second voxel layer (enamel vs dentine)."""
    fdi = g["fdi"]
    box = case.bbox(fdi, pad_mm=3.0)
    sub = case.lbl[box]
    tooth = sub == fdi
    bone = np.isin(sub, L.JAWBONES)
    off = np.array([s.start for s in box])
    if bone.any():
        dbone = ndimage.distance_transform_edt(~bone, sampling=case.spacing_zyx)
    else:
        dbone = np.full(sub.shape, 99.0)
    er1 = ndimage.binary_erosion(tooth)
    surf = tooth & ~er1
    layer2 = er1 & ~ndimage.binary_erosion(er1)
    a = g["axis"]
    apex = g["apex"]
    _, _, m, b, _ = local_dirs(g, fr)
    # mesial/distal/buccal/lingual sector of each surface voxel
    si = np.argwhere(surf)
    P = case.to_world(si + off)
    t = (P - apex) @ a
    r = P - apex - np.outer(t, a)
    comp = np.c_[r @ b, r @ m, -(r @ b), -(r @ m)]
    sector = np.argmax(comp, axis=1)
    contact = dbone[tuple(si.T)] <= CONTACT_MM
    l2 = np.argwhere(layer2)
    P2 = case.to_world(l2 + off)
    t_l2 = (P2 - apex) @ a
    hu2 = case.hu[box][tuple(l2.T)]
    t_lo, t_hi = float(min(t.min(), 0.0)), float(t.max())
    edges = np.arange(t_lo, t_hi + step, step)
    centers = 0.5 * (edges[:-1] + edges[1:])
    k = np.clip(np.digitize(t, edges) - 1, 0, len(centers) - 1)
    frac = np.full((4, len(centers)), np.nan)
    for s in range(4):
        sel = sector == s
        cnt = np.bincount(k[sel], minlength=len(centers))
        hit = np.bincount(k[sel], weights=contact[sel].astype(float), minlength=len(centers))
        with np.errstate(invalid="ignore", divide="ignore"):
            frac[s] = np.where(cnt >= 2, hit / np.maximum(cnt, 1), np.nan)
    k2 = np.clip(np.digitize(t_l2, edges) - 1, 0, len(centers) - 1)
    grey = np.full(len(centers), np.nan)
    for i in np.unique(k2):
        v = hu2[k2 == i]
        if len(v) >= 3:
            grey[i] = float(np.median(v))
    with np.errstate(invalid="ignore"):
        valid = ~np.isnan(frac)
        any_frac = np.where(valid.any(0), np.nansum(frac, 0) / np.maximum(valid.sum(0), 1), np.nan)
    return {"t": centers, "frac": frac, "any": any_frac, "grey": grey, "tip_t": t_hi}


def crest_heights(prof: dict, min_run_mm: float = 1.0, thr: float = 0.5) -> dict:
    """Height (mm from apex) of the bone margin per sector: scanning from the crown down, the first
    level where contact >= ``thr`` holds for ``min_run_mm``."""
    t = prof["t"]
    step = float(t[1] - t[0]) if len(t) > 1 else 0.3
    run = max(1, int(round(min_run_mm / step)))
    out = {}
    for s, name in enumerate(SECTORS):
        f = prof["frac"][s]
        h = None
        for i in range(len(t) - 1, -1, -1):
            seg = f[max(0, i - run + 1): i + 1]
            seg = seg[~np.isnan(seg)]
            if len(seg) >= max(1, run // 2) and (seg >= thr).mean() >= 0.75 and \
                    not np.isnan(f[i]) and f[i] >= thr:
                h = float(t[i])
                break
        out[name] = h
    return out


def cej_from_enamel(prof: dict, length: float, crown_guess: float) -> dict:
    """CEJ height from the drop of the sub-surface grey level (enamel -> root dentine)."""
    t, g = prof["t"], prof["grey"]
    tip = prof["tip_t"]
    ok = ~np.isnan(g)
    if ok.sum() < 8:
        return {"t": None, "confidence": "none"}
    crown_sel = ok & (t <= tip - 1.0) & (t >= tip - 0.6 * crown_guess)
    root_sel = ok & (t >= 0.3 * length) & (t <= 0.55 * length)
    if crown_sel.sum() < 2 or root_sel.sum() < 2:
        return {"t": None, "confidence": "none"}
    enamel = float(np.median(g[crown_sel]))
    dentin = float(np.median(g[root_sel]))
    contrast = enamel - dentin
    noise = float(np.median(np.abs(np.diff(g[ok])))) + 1e-6
    if contrast <= 0:
        return {"t": None, "confidence": "none", "enamel": enamel, "dentin": dentin}
    thr = dentin + 0.5 * contrast
    idx = np.where(ok)[0]
    cej = None
    run_needed = 3
    below = 0
    for i in idx[::-1]:
        if t[i] > tip - 1.0:
            continue
        if g[i] < thr:
            below += 1
            if below >= run_needed:
                cej = float(t[i + run_needed - 1]) if i + run_needed - 1 < len(t) else float(t[i])
                break
        else:
            below = 0
    conf = "high" if contrast > max(250.0, 6 * noise) else "medium" if contrast > max(120.0, 3 * noise) \
        else "low"
    return {"t": cej, "confidence": conf if cej is not None else "none",
            "enamel": round(enamel, 0), "dentin": round(dentin, 0), "contrast": round(contrast, 0)}


TYPICAL_CROWN = {1: 10.5, 2: 9.0, 3: 10.0, 4: 8.5, 5: 7.5, 6: 7.0, 7: 6.5, 8: 6.0}


def measure_tooth(case: Case, g: dict, fr: JawFrame | None, restored: bool = False) -> dict:
    """All per-tooth measurements that need the jaw frame."""
    out: dict = {"fdi": g["fdi"], "name": L.fdi_name(g["fdi"]), "volume_mm3": g["volume_mm3"],
                 "n_roots": g["n_roots"], "length_mm": round(g["length_mm"], 2),
                 "axis": g["axis"].round(4).tolist(), "apex": g["apex"].round(2).tolist(),
                 "apices": [p.round(2).tolist() for p in g["apices"]],
                 "crown_tip": g["crown_tip"].round(2).tolist(),
                 "crown_center": g["crown_center"].round(2).tolist(), "flags": []}
    if fr is None:
        out["flags"].append("no reference plane for this jaw")
        return out
    out.update(angles(g, fr))
    gap = float(fr.height(g["crown_tip"])[0])
    out["tip_to_occlusal_plane_mm"] = round(gap, 2)
    prof = surface_profile(case, g, fr)
    crest = crest_heights(prof)
    out["bone_margin_height_mm"] = {k: (None if v is None else round(v, 2)) for k, v in crest.items()}
    inter = [crest[s] for s in ("mesial", "distal") if crest[s] is not None]
    all_c = [v for v in crest.values() if v is not None]
    crest_t = float(np.mean(inter)) if inter else (float(np.median(all_c)) if all_c else None)
    L_len = g["length_mm"]
    crown_guess = TYPICAL_CROWN[L.position(g["fdi"])]
    cej = cej_from_enamel(prof, L_len, crown_guess) if not restored else {"t": None,
                                                                          "confidence": "none"}
    cej_t, cej_method = cej["t"], "enamel"
    if cej_t is None or cej["confidence"] in ("low", "none"):
        if crest_t is not None and crest_t < L_len - 1.0:
            cej_t, cej_method = min(L_len - 0.5, crest_t + 1.5), "crest+1.5mm"
        else:
            cej_t, cej_method = max(0.0, L_len - crown_guess), "typical crown height"
    a, apex = g["axis"], g["apex"]
    out["cej"] = {"height_mm": round(cej_t, 2), "point": (apex + a * cej_t).round(2).tolist(),
                  "method": cej_method, **{k: v for k, v in cej.items() if k != "t"}}
    out["crest"] = None if crest_t is None else {
        "height_mm": round(crest_t, 2), "point": (apex + a * crest_t).round(2).tolist()}
    root_cej = cej_t
    out["root_length_mm"] = round(root_cej, 2)
    out["crown_length_mm"] = round(L_len - cej_t, 2)
    out["crown_root_ratio"] = round((L_len - cej_t) / root_cej, 2) if root_cej > 1 else None
    if crest_t is not None:
        out["root_in_bone_mm"] = round(min(crest_t, L_len), 2)
        out["cej_to_crest_mm"] = round(cej_t - crest_t, 2)
        out["bone_support_pct"] = round(100.0 * min(crest_t, cej_t) / max(cej_t, 1e-6), 1)
    # centre of resistance: ~40 % of the root in bone from the crest (single root), or just
    # apical to the furcation for multi-rooted teeth - an estimate for the planner
    if crest_t is not None:
        frac = 0.35 if g["n_roots"] == 1 else 0.25
        cr_t = crest_t - frac * crest_t
        out["center_of_resistance"] = (apex + a * cr_t).round(2).tolist()
    if restored:
        out["flags"].append("restored crown: crown height not measured")
    out["_profile"] = prof
    out["_crest_t"] = crest_t
    out["_cej_t"] = cej_t
    return out


# ----------------------------------------------------------------------------------------------
# Pairs of neighbouring teeth
# ----------------------------------------------------------------------------------------------

def neighbour_pairs(teeth: list[int], adjacent_only: bool = True) -> list[tuple[int, int]]:
    """Neighbours along each arch.  ``adjacent_only``: only teeth with consecutive FDI positions
    (a pair across a gap of a missing tooth is not an interdental site)."""
    present = set(teeth)
    pairs = []
    for jaw in ("upper", "lower"):
        full = L.arch_order(jaw)
        order = [f for f in full if f in present]
        for a, b in zip(order, order[1:]):
            if adjacent_only and abs(full.index(a) - full.index(b)) != 1:
                continue
            pairs.append((a, b))
    return pairs


def root_proximity(case: Case, a: dict, b: dict) -> dict | None:
    """Closest distance between the root parts (below each tooth's crest) of two teeth."""
    fa, fb = a["fdi"], b["fdi"]
    box = case.union_bbox([fa, fb], pad_mm=1.0)
    if box is None:
        return None
    sub = case.lbl[box]
    off = np.array([s.start for s in box])

    def root_mask(t, f):
        m = sub == f
        if t.get("_crest_t") is None:
            return m
        idx = np.argwhere(m)
        P = case.to_world(idx + off)
        h = (P - np.array(t["apex"])) @ np.array(t["axis"])
        keep = idx[h <= t["_crest_t"]]
        out = np.zeros_like(m)
        out[tuple(keep.T)] = True
        return out

    ra, rb = root_mask(a, fa), root_mask(b, fb)
    if not ra.any() or not rb.any():
        return None
    db = ndimage.distance_transform_edt(~rb, sampling=case.spacing_zyx)
    surf_a = ra & ~ndimage.binary_erosion(ra)
    ia = np.argwhere(surf_a)
    d = db[tuple(ia.T)]
    j = int(np.argmin(d))
    p = case.to_world(ia[j:j + 1] + off)[0]
    # subtract one voxel: centres of touching voxels are one spacing apart
    dist = max(0.0, float(d[j]) - float(case.spacing_zyx.mean()))
    h = float((p - np.array(a["apex"])) @ np.array(a["axis"]))
    return {"pair": [fa, fb], "min_root_distance_mm": round(dist, 2),
            "at_height_above_apex_mm": round(h, 1), "point": p.round(2).tolist()}


def parallelism(a: dict, b: dict, fr: JawFrame) -> dict:
    """Angle between the two axes in the mesio-distal plane (+ = roots diverge apically)."""
    ca, cb = np.array(a["crown_center"]), np.array(b["crown_center"])
    md = unit(cb - ca)
    o = fr.occlusal
    md = unit(md - o * (md @ o))
    aa, ab = np.array(a["axis"]), np.array(b["axis"])
    ang_a = np.degrees(np.arctan2(aa @ md, aa @ o))
    ang_b = np.degrees(np.arctan2(ab @ md, ab @ o))
    # crowns tipped towards each other (a towards b, b away) = roots diverge
    return {"pair": [a["fdi"], b["fdi"]], "md_angle_difference_deg": round(float(ang_a - ang_b), 1)}
