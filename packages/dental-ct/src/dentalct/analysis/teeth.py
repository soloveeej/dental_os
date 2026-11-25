"""Per-tooth geometry: axis, apices, crown tip, alveolar crest, CEJ estimate, lengths and angles.

Heights ``t`` are measured along the tooth axis from the (mean) apex, in mm.  The axis runs from
the apex (mid-point of the apices of multi-rooted teeth) to the centre of the coronal part of the
tooth - the usual radiographic long axis.  Every number of the method is a parameter of
``configs/thresholds.yaml`` (``axis_definition``, ``crest_rule``, ``cej_enamel_rule``, ...).

CEJ (R-MIG-02, R-LMK-01): only a CEJ found from the enamel is a landmark to measure from.  When it is not
found (low contrast, or a crown covers it) the fallback (crest + 1.5 mm, else a typical crown height) is kept
as an internal crown/root split for the bone profile and the fusion, the CEJ point is ``limited`` with
``cej_not_found``, and every measurement from it - root and crown length, their ratio, CEJ -> crest, bone
support - is not assessed.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from .. import labels as L
from ..geometry import principal_axes, unit
from .context import Case
from .frame import JawFrame
from .status import distance, set_limited, set_na, set_verdict

SECTORS = ("buccal", "mesial", "lingual", "distal")
STRUCT26 = np.ones((3, 3, 3), dtype=bool)
# the surface profile's bins and the boxes' pads: tooth_sampling in configs/thresholds.yaml (dental-ct audit of
# 17.11.2026, P1-11)
FROM_CEJ = ("root_length_mm", "crown_length_mm", "crown_root_ratio", "cej_to_crest_mm", "bone_support_pct")
FROM_FRAME = ("angulation_deg", "inclination_deg", "tilt_from_plane_normal_deg", "arc_mm", "tip_to_occlusal_plane_mm",
              "bone_margin_height_mm", "cej", "crest", "center_of_resistance") + FROM_CEJ


def _occlusal_guess(fdi: int) -> np.ndarray:
    return np.array([0, 0, -1.0]) if L.jaw_of(fdi) == "upper" else np.array([0, 0, 1.0])  # numeric: unit vectors


def raw_geometry(case: Case, fdi: int) -> dict | None:
    """Geometry that needs no reference frame (used to build the frame)."""
    P = case.P
    ax = P["axis_definition"]
    box = case.bbox(fdi, pad_mm=P["tooth_sampling"]["crown_pad_mm"])
    if box is None:
        return None
    sub = case.lbl[box] == fdi
    idx = np.argwhere(sub)
    if len(idx) < P["min_tooth_voxels"]:
        return None
    off = np.array([s.start for s in box])
    pts = case.to_world(idx + off)
    c, w, V = principal_axes(pts)
    a = V[:, 0]
    o = _occlusal_guess(fdi)
    t = (pts - c) @ a
    if abs(a @ o) > ax["upright_cos"]:
        if a @ o < 0:
            a, t = -a, -t
        how = "jaw"
    else:
        # sideways tooth (impacted): the crown end is the bulkier one
        lo, hi = np.percentile(t, ax["bulk_percentiles"])
        if (t >= hi).sum() < (t <= lo).sum():
            a, t = -a, -t
        how = "bulk"
    L_len = t.max() - t.min()
    # roots: connected pieces of the apical part
    apical = idx[t < t.min() + ax["apical_root_fraction"] * L_len]
    apices, n_roots = [], 0
    if len(apical):
        m = np.zeros(sub.shape, dtype=bool)
        m[tuple(apical.T)] = True
        lab, n = ndimage.label(m, structure=STRUCT26)
        sizes = np.bincount(lab.ravel())[1:]
        min_vox = max(int(ax["root_piece_min_voxels"]), int(ax["root_piece_min_mm3"] / case.voxel_mm3))
        for ci in range(n):
            if sizes[ci] < min_vox:
                continue
            q = case.to_world(np.argwhere(lab == ci + 1) + off)
            tt = (q - c) @ a
            apices.append(q[tt <= tt.min() + ax["apex_cap_mm"]].mean(0))
            n_roots += 1
    if not apices:
        apices = [pts[t <= t.min() + ax["apex_cap_mm"]].mean(0)]
        n_roots = 1
    apex = np.mean(apices, axis=0)
    crown_center = pts[t >= t.max() - ax["coronal_fraction"] * L_len].mean(0)
    axis = unit(crown_center - apex)
    t2 = (pts - apex) @ axis
    tip_mask = t2 >= t2.max() - ax["tip_cap_mm"]
    crown_tip = pts[tip_mask].mean(0)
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


def surface_profile(case: Case, g: dict, fr: JawFrame, step: float | None = None) -> dict:
    """Per-sector bone contact along the root and the grey level just under the tooth surface.

    Returns bins of height t (mm from the apex) with, per sector, the fraction of surface voxels
    touching bone, plus the median grey value of the second voxel layer (enamel vs dentine); ``step``: the bins'
    height (``tooth_sampling``)."""
    P = case.P
    ts = P["tooth_sampling"]
    step = ts["profile_step_mm"] if step is None else step
    fdi = g["fdi"]
    box = case.bbox(fdi, pad_mm=ts["surface_pad_mm"])
    sub = case.lbl[box]
    tooth = sub == fdi
    bone = np.isin(sub, L.JAWBONES)
    off = np.array([s.start for s in box])
    if bone.any():
        dbone = ndimage.distance_transform_edt(~bone, sampling=case.spacing_zyx)
    else:
        dbone = np.full(sub.shape, np.inf)
    er1 = ndimage.binary_erosion(tooth)
    surf = tooth & ~er1
    layer2 = er1 & ~ndimage.binary_erosion(er1)
    a = g["axis"]
    apex = g["apex"]
    _, _, m, b, _ = local_dirs(g, fr)
    # mesial/distal/buccal/lingual sector of each surface voxel
    si = np.argwhere(surf)
    pts = case.to_world(si + off)
    t = (pts - apex) @ a
    r = pts - apex - np.outer(t, a)
    comp = np.c_[r @ b, r @ m, -(r @ b), -(r @ m)]
    sector = np.argmax(comp, axis=1)
    contact = dbone[tuple(si.T)] <= case.P["crest_contact_tolerance_mm"]
    l2 = np.argwhere(layer2)
    P2 = case.to_world(l2 + off)
    t_l2 = (P2 - apex) @ a
    hu2 = case.hu[box][tuple(l2.T)]
    t_lo, t_hi = float(min(t.min(), 0.0)), float(t.max())
    edges = np.arange(t_lo, t_hi + step, step)
    centers = 0.5 * (edges[:-1] + edges[1:])  # numeric: bin centres
    k = np.clip(np.digitize(t, edges) - 1, 0, len(centers) - 1)
    frac = np.full((4, len(centers)), np.nan)  # numeric: the four sectors (buccal, mesial, lingual, distal)
    for s in range(4):
        sel = sector == s
        cnt = np.bincount(k[sel], minlength=len(centers))
        hit = np.bincount(k[sel], weights=contact[sel].astype(float), minlength=len(centers))
        with np.errstate(invalid="ignore", divide="ignore"):
            frac[s] = np.where(cnt >= ts["min_bin_samples"], hit / np.maximum(cnt, 1), np.nan)
    k2 = np.clip(np.digitize(t_l2, edges) - 1, 0, len(centers) - 1)
    grey = np.full(len(centers), np.nan)
    for i in np.unique(k2):
        v = hu2[k2 == i]
        if len(v) >= ts["min_grey_points"]:
            grey[i] = float(np.median(v))
    with np.errstate(invalid="ignore"):
        valid = ~np.isnan(frac)
        any_frac = np.where(valid.any(0), np.nansum(frac, 0) / np.maximum(valid.sum(0), 1), np.nan)
    return {"t": centers, "frac": frac, "any": any_frac, "grey": grey, "tip_t": t_hi, "step": step}


def crest_heights(prof: dict, rule: dict) -> dict:
    """Height (mm from apex) of the bone margin per sector: scanning from the crown down, the first
    level where contact >= ``contact_fraction`` holds for ``min_run_mm``."""
    t = prof["t"]
    thr, agree = rule["contact_fraction"], rule["run_agreement"]
    step = float(t[1] - t[0]) if len(t) > 1 else float(prof["step"])  # numeric: index guard
    run = max(1, int(round(rule["min_run_mm"] / step)))
    known = max(1, int(run * rule["run_known_share"]))      # the run's measured bins needed
    out = {}
    for s, name in enumerate(SECTORS):
        f = prof["frac"][s]
        h = None
        for i in range(len(t) - 1, -1, -1):
            seg = f[max(0, i - run + 1): i + 1]
            seg = seg[~np.isnan(seg)]
            if len(seg) >= known and (seg >= thr).mean() >= agree and \
                    not np.isnan(f[i]) and f[i] >= thr:
                h = float(t[i])
                break
        out[name] = h
    return out


def cej_from_enamel(prof: dict, length: float, crown_guess: float, rule: dict) -> dict:
    """CEJ height from the drop of the sub-surface grey level (enamel -> root dentine)."""
    t, g = prof["t"], prof["grey"]
    tip = prof["tip_t"]
    ok = ~np.isnan(g)
    if ok.sum() < rule["min_bins"]:
        return {"t": None, "confidence": "none"}
    start = tip - rule["crown_start_below_tip_mm"]
    crown_sel = ok & (t <= start) & (t >= tip - rule["crown_span_fraction"] * crown_guess)
    lo, hi = rule["root_window_fraction"]
    root_sel = ok & (t >= lo * length) & (t <= hi * length)
    if crown_sel.sum() < rule["min_window_bins"] or root_sel.sum() < rule["min_window_bins"]:
        return {"t": None, "confidence": "none"}
    enamel = float(np.median(g[crown_sel]))
    dentin = float(np.median(g[root_sel]))
    contrast = enamel - dentin
    noise = float(np.median(np.abs(np.diff(g[ok])))) + 1e-6
    if contrast <= 0:
        return {"t": None, "confidence": "none", "enamel": enamel, "dentin": dentin}
    thr = dentin + rule["edge_fraction"] * contrast
    idx = np.where(ok)[0]
    cej = None
    run_needed = int(rule["run_bins"])
    below = 0
    for i in idx[::-1]:
        if t[i] > start:
            continue
        if g[i] < thr:
            below += 1
            if below >= run_needed:
                cej = float(t[i + run_needed - 1]) if i + run_needed - 1 < len(t) else float(t[i])
                break
        else:
            below = 0
    high = max(rule["high_grey"], rule["high_noise_k"] * noise)
    medium = max(rule["medium_grey"], rule["medium_noise_k"] * noise)
    conf = "high" if contrast > high else "medium" if contrast > medium else "low"
    return {"t": cej, "confidence": conf if cej is not None else "none",
            "enamel": round(enamel, 0), "dentin": round(dentin, 0), "contrast": round(contrast, 0)}


def measure_tooth(case: Case, g: dict, fr: JawFrame | None, restored: bool = False) -> dict:
    """All per-tooth measurements that need the jaw frame."""
    P = case.P
    out: dict = {"fdi": g["fdi"], "name": L.fdi_name(g["fdi"]), "volume_mm3": g["volume_mm3"],
                 "n_roots": g["n_roots"], "length_mm": round(g["length_mm"], 2),
                 "axis": g["axis"].round(4).tolist(), "apex": g["apex"].round(2).tolist(),
                 "apices": [p.round(2).tolist() for p in g["apices"]],
                 "crown_tip": g["crown_tip"].round(2).tolist(),
                 "crown_center": g["crown_center"].round(2).tolist(), "flags": []}
    if fr is None:
        out["flags"].append("no reference plane for this jaw")
        for key in FROM_FRAME:
            set_na(out, key, "dependency:occlusal_plane", *P.pending("min_teeth_plane"))
        return out
    borrowed = not fr.tips_used            # the jaw has too few teeth for its own plane: the opposing one is used
    out.update(angles(g, fr))
    gap = float(fr.height(g["crown_tip"])[0])
    out["tip_to_occlusal_plane_mm"] = round(gap, 2)
    prof = surface_profile(case, g, fr)
    crest = crest_heights(prof, P["crest_rule"])
    out["bone_margin_height_mm"] = {k: (None if v is None else round(v, 2)) for k, v in crest.items()}
    inter = [crest[s] for s in ("mesial", "distal") if crest[s] is not None]
    all_c = [v for v in crest.values() if v is not None]
    crest_t = float(np.mean(inter)) if inter else (float(np.median(all_c)) if all_c else None)
    L_len = g["length_mm"]
    crown_guess = P["typical_crown_height_mm"][L.position(g["fdi"])]
    cej = cej_from_enamel(prof, L_len, crown_guess, P["cej_enamel_rule"]) if not restored else \
        {"t": None, "confidence": "none"}
    cej_t, cej_method = cej["t"], "enamel"
    fb = P["fallback_cej"]
    if cej_t is None or cej["confidence"] in ("low", "none"):
        if crest_t is not None and crest_t < L_len - fb["below_tip_min_mm"]:
            # the method names the value in force, not the start value (dental-ct audit 17.11.2026, P3-07)
            cej_t, cej_method = min(L_len - fb["cap_below_tip_mm"], crest_t + fb["above_crest_mm"]), \
                f"crest+{fb['above_crest_mm']:g}mm"
        else:
            cej_t, cej_method = max(0.0, L_len - crown_guess), "typical crown height"
    a, apex = g["axis"], g["apex"]
    out["cej"] = {"height_mm": round(cej_t, 2), "point": (apex + a * cej_t).round(2).tolist(),
                  "method": cej_method, "confidence": cej.get("confidence"),
                  # grey values depend on the device and are not reported (R-QA-16)
                  "_grey": {k: cej[k] for k in ("enamel", "dentin", "contrast") if k in cej}}
    estimated = cej_method != "enamel"
    if estimated:
        # the point stays for the viewer; nothing is measured from it (R-LMK-01)
        why = ["cej_not_found"] + (["restoration_covers_cej"] if restored else [])
        out["cej"]["status"] = "limited"
        out["cej"]["reasons"] = why
    else:
        out["cej"]["status"] = "ok"
    out["crest"] = None if crest_t is None else {
        "height_mm": round(crest_t, 2), "point": (apex + a * crest_t).round(2).tolist()}
    root_cej = cej_t
    out["root_length_mm"] = round(root_cej, 2)
    out["crown_length_mm"] = round(L_len - cej_t, 2)
    shortest = P["tooth_sampling"]["ratio_min_root_mm"]
    out["crown_root_ratio"] = round((L_len - cej_t) / root_cej, 2) if root_cej > shortest else None
    if crest_t is not None:
        out["root_in_bone_mm"] = round(min(crest_t, L_len), 2)
        out["cej_to_crest_mm"] = round(cej_t - crest_t, 2)
        out["bone_support_pct"] = round(100.0 * min(crest_t, cej_t) / max(cej_t, 1e-6), 1)  # numeric: a percent (unit)
    if estimated:
        for key in FROM_CEJ:
            set_na(out, key, *out["cej"]["reasons"])
    else:
        ratio, c2c = out.get("crown_root_ratio"), out.get("cej_to_crest_mm")
        if ratio is not None:
            set_verdict(out, "short_root", P, ("short_root_ratio",), ratio > P["short_root_ratio"])
        if c2c is not None:
            set_verdict(out, "bone_loss", P, ("bone_loss_flag_mm",), c2c > P["bone_loss_flag_mm"])
    # centre of resistance: a fraction of the root in bone from the crest - a model estimate, limited until
    # its parameter is approved (kind `model`)
    if crest_t is not None:
        if g["n_roots"] == 1:  # numeric: root count
            name, frac = "cres_root_fraction_single_root", P["cres_root_fraction_single_root"]
        else:
            name, frac = "cres_root_fraction_multi_root", P["cres_root_fraction_multi_root"]
        cr_t = crest_t - frac * crest_t
        out["center_of_resistance"] = (apex + a * cr_t).round(2).tolist()
        pend = P.pending(name)
        if pend:
            set_limited(out, "center_of_resistance", *pend)
    if restored:
        out["flags"].append("restored crown: crown height not measured")
    if borrowed:
        why = [f"dependency:frame_{L.jaw_of(g['fdi'])}"] + P.pending("min_teeth_plane")
        for key in FROM_FRAME:
            if out.get(key) is not None:
                set_limited(out, key, *why)
        out["frame_borrowed"] = True
    out["_profile"] = prof
    out["_crest_t"] = crest_t
    out["_cej_t"] = cej_t
    out["_cej_estimated"] = estimated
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
            if adjacent_only and abs(full.index(a) - full.index(b)) != 1:  # numeric: adjacent positions
                continue
            pairs.append((a, b))
    return pairs


def closest_pairs(ia: np.ndarray, ib: np.ndarray, spacing_zyx) -> tuple[float, np.ndarray]:
    """The smallest distance between two sets of voxels (``(N, 3)`` indices) and the midpoints of every pair at that
    distance (fractional indices, ``(M, 3)``).  Distances come from the voxel steps, as a distance transform takes
    them, so a tie - and its mirror image - is exact; the result is the same for either order of the two sets
    (dental-ct audit of 17.11.2026, P2-03: v0 took the first closest voxel of the first set in the array's order).
    Where the distance is placed is :func:`lowest_place`'s."""
    sp = np.asarray(spacing_zyx, dtype=float)
    tree = cKDTree(ib * sp)
    d, _ = tree.query(ia * sp)
    reach = float(d.min()) + 1e-6                       # the candidates; the exact distances decide
    near = ia[d <= reach]
    pairs = [(x, ib[k]) for x, ks in zip(near, tree.query_ball_point(near * sp, reach)) for k in ks]
    exact = [float(np.sqrt((((x - y) * sp) ** 2).sum())) for x, y in pairs]
    gap = min(exact)
    ends = np.array([x + y for (x, y), e in zip(pairs, exact) if e == gap], dtype=float)
    return gap, ends / 2.0  # numeric: midpoints (definition)


def _pieces(pts: np.ndarray, link_mm: float) -> list[np.ndarray]:
    """``pts`` (world, mm) in connected pieces: two points within ``link_mm`` of each other are in one piece."""
    if len(pts) < 2:  # numeric: one point is one piece
        return [pts]
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    ij = np.array(sorted(cKDTree(pts).query_pairs(link_mm)), dtype=int).reshape(-1, 2)
    g = coo_matrix((np.ones(len(ij)), (ij[:, 0], ij[:, 1])), shape=(len(pts), len(pts)))
    n, lab = connected_components(g, directed=False)
    return [pts[lab == k] for k in range(n)]


def lowest_place(pts: np.ndarray, down: np.ndarray, spacing_zyx, fr: JawFrame | None = None) -> np.ndarray:
    """Where a smallest distance reached at several points ``pts`` (world, mm) is placed: in the row of them farthest
    along ``down`` - the points within half a voxel of the farthest, one row of the grid - the lower edge of a
    crowns' contact (Tarnow 1992 measured from the lower edge of the contact point; phase 1, M56), the apical end of
    a root's closest part.  That row's mean; given the jaw's frame ``fr``, of separate pieces in the row (two roots
    alike) the one first in the arch's own order - the mesial one (nearer the midline along the arch), then the buccal
    one - so that the place is a place of the closest part, not the gap between two.  The same on either side of the
    patient: nothing depends on the array's order or on a side (the review of stage 6 of the dental-ct audit of
    17.11.2026, S1 - the mean of every tied point lay up to 4.9 mm off the contact's lower edge, and in a molar's
    furcation)."""
    sp = np.asarray(spacing_zyx, dtype=float)
    half = 0.5 * float(sp.min())  # numeric: half a voxel - one row of the grid (definition)
    h = np.asarray(pts, dtype=float) @ np.asarray(down, dtype=float)
    row = np.asarray(pts, dtype=float)[h >= h.max() - half]
    if fr is None or len(row) < 2:  # numeric: one point is its own place
        return row.mean(0)
    pieces = _pieces(row, float(np.sqrt((sp ** 2).sum())) * (1 + 1e-6))  # numeric: the grid's diagonal links neighbours
    if len(pieces) < 2:  # numeric: one piece is the row
        return row.mean(0)
    arc = [fr.arc(p.mean(0)) for p in pieces]
    s = np.array([abs(x[0]) for x in arc])
    mesial = [k for k in range(len(pieces)) if s[k] <= s.min() + half]
    off = np.array([arc[k][1] for k in mesial])
    first = [k for k, o in zip(mesial, off) if o >= off.max() - half]
    return np.concatenate([pieces[k] for k in first]).mean(0)


def root_proximity(case: Case, a: dict, b: dict, fr: JawFrame | None = None) -> dict | None:
    """Closest distance between the root parts (below each tooth's crest) of two teeth.

    The distance is between the centres of the closest surface voxels, as measured - no voxel is
    subtracted and nothing is clipped to 0 (R-MIG-12); below the resolution limit it is not determined and
    the pair gets ``suspicion: possible_contact``.  The verdict ``proximity`` (critical / attention / none, OQ8 a)
    needs approved thresholds; on a distance that is not determined it is not assessed, never "none".  The place
    (``point``, ``at_height_above_apex_mm``) is :func:`lowest_place`'s: the apical end of the closest part, along the
    pair's axis."""
    P = case.P
    fa, fb = a["fdi"], b["fdi"]
    box = case.union_bbox([fa, fb], pad_mm=P["tooth_sampling"]["pair_pad_mm"])
    if box is None:
        return None
    sub = case.lbl[box]
    off = np.array([s.start for s in box])

    def root_mask(t, f):
        m = sub == f
        if t.get("_crest_t") is None:
            return m
        idx = np.argwhere(m)
        q = case.to_world(idx + off)
        h = (q - np.array(t["apex"])) @ np.array(t["axis"])
        keep = idx[h <= t["_crest_t"]]
        out = np.zeros_like(m)
        out[tuple(keep.T)] = True
        return out

    ra, rb = root_mask(a, fa), root_mask(b, fb)
    if not ra.any() or not rb.any():
        return None
    gap, mids = closest_pairs(np.argwhere(ra & ~ndimage.binary_erosion(ra)),
                              np.argwhere(rb & ~ndimage.binary_erosion(rb)), case.spacing_zyx)
    # the place above the pair's own apical level, along the pair's axis: the same for either order of the two teeth
    axis = unit(np.array(a["axis"]) + np.array(b["axis"]))
    p = lowest_place(case.to_world(mids + off), -axis, case.spacing_zyx, fr)
    h = float((p - 0.5 * (np.array(a["apex"]) + np.array(b["apex"]))) @ axis)  # numeric: the apices' mean
    out = {"pair": [fa, fb], "at_height_above_apex_mm": round(h, 1), "point": p.round(2).tolist()}
    v = distance(out, "min_root_distance_mm", gap, case.res, contact=True)
    level = None if v is None else "critical" if v < P["root_proximity_critical_mm"] else \
        "attention" if v < P["root_proximity_attention_mm"] else "none"
    if set_verdict(out, "proximity", P, ("root_proximity_attention_mm", "root_proximity_critical_mm"), level) \
            and level is None:
        set_na(out, "proximity", *out["not_assessed"]["min_root_distance_mm"])
    return out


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
