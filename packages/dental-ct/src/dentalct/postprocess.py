"""Post-processing of predicted label maps (FDI-coded, analysis grid).

Every number that changes the map comes from ``configs/thresholds.yaml`` (dental-ct audit of 17.11.2026, P1-11): the
island cut-offs (``postprocess_island_min_mm3``; the canals' - ``postprocess_canal_island_min_mm3`` - protective, so an
approval that removes more canal needs a phase-4 validation), the tooth and pulp pieces (``dentition_object_min_mm3``,
``pulp_min_mm3``, ``postprocess_loose_pulp_max_mm3``, ``postprocess_tooth_pieces_examined_max``), the split and the
numbering of unnumbered teeth (``postprocess_tooth_split``, ``postprocess_arch_numbering``, ``typical_md_width_mm``)
and the numbering checks (``numbering_checks``, protective).  A function given no ``P`` reads the configuration found
as everywhere else (``load_params``).

* small islands removed per class (cut-offs in mm3, from the registry);
* a tooth label split into pieces keeps its largest piece; a piece touching another tooth goes to
  that tooth, a loose small piece is removed;
* the single DentalSegmentator canal class is split into left and right;
* DentalSegmentator's unnumbered upper/lower teeth are split into teeth and numbered by arch order
  (marked in the report: numbering from the scan, when available, wins - see fusion.py);
* numbered teeth are checked for side and arch order; contradictions become review flags;
* schema v2 (ToothFairy3 classes): every pulp piece is given to the tooth around it (pulp 100 + FDI
  of that tooth), small canal pieces are kept, a loose small pulp piece is dropped.
"""

from __future__ import annotations

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from . import labels as L
from .geometry import Arch, fit_plane, mask_points, unit
from .params import Params, load_params

STRUCT26 = np.ones((3, 3, 3), dtype=bool)

# Islands smaller than a cut-off (mm3) are removed; the largest component of a class is always kept.  The field of
# ``postprocess_island_min_mm3`` (or, for the canals and foramina, of ``postprocess_canal_island_min_mm3``) that holds
# each class's cut-off; another class (none of these, no tooth, no pulp) takes ``postprocess_island_min_mm3.other``.
ISLAND_FIELD = {L.MANDIBLE: "jaw_bone", L.MAXILLA: "jaw_bone", L.SINUS_LEFT: "sinus", L.SINUS_RIGHT: "sinus",
                L.PHARYNX: "pharynx", L.BRIDGE: "restoration", L.CROWN: "restoration", L.IMPLANT: "restoration"}
CANAL_ISLAND_FIELD = {L.CANAL_LEFT: "mandibular_canal", L.CANAL_RIGHT: "mandibular_canal",
                      L.CANAL_UNSIDED: "mandibular_canal", L.INCISIVE_CANAL_LEFT: "incisive_canal",
                      L.INCISIVE_CANAL_RIGHT: "incisive_canal", L.LINGUAL_CANAL: "lingual_canal",
                      L.NASOPALATINE_CANAL: "nasopalatine_canal", L.MENTAL_FORAMEN: "mental_foramen"}
KEEP_LARGEST_ONLY = {L.SINUS_LEFT, L.SINUS_RIGHT}


def island_cutoffs(P: Params) -> dict[int, float]:
    """The island cut-off (mm3) of each class the registry names (``ISLAND_FIELD``, ``CANAL_ISLAND_FIELD``)."""
    isl, can = P["postprocess_island_min_mm3"], P["postprocess_canal_island_min_mm3"]
    return {**{v: float(isl[k]) for v, k in ISLAND_FIELD.items()},
            **{v: float(can[k]) for v, k in CANAL_ISLAND_FIELD.items()}}


def _components(mask: np.ndarray):
    lab, n = ndimage.label(mask, structure=STRUCT26)
    if n == 0:
        return lab, np.zeros(0, dtype=np.int64)
    sizes = np.bincount(lab.ravel())[1:]
    return lab, sizes


def clean_components(lbl: np.ndarray, spacing_zyx, P: Params | None = None) -> tuple[np.ndarray, dict]:
    """Per class: keep the largest component; drop small islands in bulk; examine the larger extra
    pieces of teeth one by one (on their own bounding boxes) - fast even for noisy maps.  A separate piece of a tooth
    label from ``dentition_object_min_mm3`` on is a tooth object (the same size from which the dentition check counts
    one); ``postprocess_tooth_pieces_examined_max`` such pieces of a label are examined, the rest are dropped."""
    P = P or load_params()
    vox = float(np.prod(spacing_zyx))
    cut = island_cutoffs(P)
    piece_min, pulp_min = float(P["dentition_object_min_mm3"]), float(P["pulp_min_mm3"])
    other_min = float(P["postprocess_island_min_mm3"]["other"])
    max_examined = int(P["postprocess_tooth_pieces_examined_max"])
    out = lbl.copy()
    rep = {"removed_mm3": {}, "tooth_pieces_moved": [], "tooth_pieces_removed": 0,
           "tooth_split": []}
    objs = ndimage.find_objects(out)
    for v in [int(x) for x in np.unique(out) if x]:
        sl = objs[v - 1] if v - 1 < len(objs) else None
        if sl is None:
            continue
        sl = tuple(slice(max(0, s.start - 1), min(n, s.stop + 1)) for s, n in zip(sl, out.shape))
        sub = out[sl]
        lab, sizes = _components(sub == v)
        n = len(sizes)
        if n <= 1:
            continue
        order = np.argsort(sizes)[::-1]
        drop = np.zeros(n + 1, dtype=bool)
        is_tooth = L.is_tooth(v)
        threshold = piece_min if is_tooth else cut.get(v, pulp_min if L.is_pulp(v) else other_min)
        examine = []
        for rank, ci in enumerate(order[1:], start=1):
            mm3 = sizes[ci] * vox
            if is_tooth:
                if mm3 < threshold or rank > max_examined:
                    drop[ci + 1] = True
                else:
                    examine.append(ci + 1)
            elif v in KEEP_LARGEST_ONLY or mm3 < threshold:
                drop[ci + 1] = True
        removed = float(sizes[drop[1:]].sum() * vox)
        if is_tooth and drop.any():
            # small loose pieces of a tooth label: give each to the tooth it touches most, in one
            # vectorised pass (noisy maps can have thousands of them), else drop it
            pieces = np.where(drop[lab], lab, 0)
            grown = ndimage.grey_dilation(pieces, footprint=STRUCT26)
            ring = (grown > 0) & (pieces == 0)
            nb = sub[ring].astype(np.int64)
            pid = grown[ring]
            ok = np.isin(nb, L.PERMANENT_FDI + L.DECIDUOUS_FDI) & (nb != v)
            target = np.zeros(n + 1, dtype=np.int64)
            if ok.any():
                counts = np.zeros((n + 1, 256), dtype=np.int32)  # numeric: one count per uint8 label value
                np.add.at(counts, (pid[ok], nb[ok]), 1)
                has = counts.max(1) > 0
                target[has] = counts[has].argmax(1)
            moved = drop & (target > 0)
            sub[drop[lab]] = target[lab][drop[lab]]
            rep["tooth_pieces_removed"] += int((drop & ~moved).sum())
            for c in np.where(moved)[0][:20]:  # numeric: the record lists the first 20
                rep["tooth_pieces_moved"].append([v, int(target[c]), round(float(sizes[c - 1] * vox), 1)])
        elif removed:
            rep["removed_mm3"][L.label_name(v)] = round(rep["removed_mm3"].get(L.label_name(v), 0)
                                                         + removed, 1)
            sub[drop[lab]] = 0
            if v in CANAL_ISLAND_FIELD:
                # canal removed by a protective cut-off still pending: the record says so (review of stage 6, M3)
                for why in P.pending("postprocess_canal_island_min_mm3"):
                    if why not in rep.setdefault("params_pending", []):
                        rep["params_pending"].append(why)
        if examine:
            boxes = ndimage.find_objects(lab)
            for c in examine:
                b = boxes[c - 1]
                b = tuple(slice(max(0, s.start - 1), min(nn, s.stop + 1)) for s, nn in zip(b, sub.shape))
                comp = lab[b] == c
                ring = ndimage.binary_dilation(comp, STRUCT26) & ~comp
                neigh = sub[b][ring]
                neigh = neigh[(neigh != v) & np.isin(neigh, L.PERMANENT_FDI + L.DECIDUOUS_FDI)]
                mm3 = round(float(comp.sum() * vox), 1)
                if neigh.size:
                    tgt = int(np.bincount(neigh).argmax())
                    sub[b][comp] = tgt
                    rep["tooth_pieces_moved"].append([v, tgt, mm3])
                else:
                    rep["tooth_split"].append([v, mm3])
        out[sl] = sub
    return out, rep


def assign_pulp(lbl: np.ndarray, spacing_zyx, P: Params | None = None) -> tuple[np.ndarray, dict]:
    """Every pulp piece belongs to the tooth around it: its label becomes 100 + that tooth's FDI
    (a wrong pulp number cannot survive next to a correct tooth number); a piece with no tooth around it is dropped
    below ``postprocess_loose_pulp_max_mm3``.  Vectorised per pulp class - noisy maps have thousands of specks."""
    P = P or load_params()
    loose_max = float(P["postprocess_loose_pulp_max_mm3"])
    vox = float(np.prod(spacing_zyx))
    out = lbl.copy()
    rep = {"pulp_relabelled": [], "pulp_dropped_mm3": 0.0}
    tooth_lut = np.zeros(256, dtype=bool)
    tooth_lut[list(L.PERMANENT_FDI + L.DECIDUOUS_FDI)] = True
    objs = ndimage.find_objects(out)
    for v in [int(x) for x in np.unique(out) if L.is_pulp(x)]:
        sl = objs[v - 1] if v - 1 < len(objs) else None
        if sl is None:
            continue
        sl = tuple(slice(max(0, s.start - 1), min(n, s.stop + 1)) for s, n in zip(sl, out.shape))
        sub = out[sl]
        lab, n = ndimage.label(sub == v, structure=STRUCT26)
        if n == 0:
            continue
        sizes = np.bincount(lab.ravel(), minlength=n + 1)
        grown = ndimage.grey_dilation(lab, footprint=STRUCT26)
        ring = (grown > 0) & (lab == 0)
        nb = sub[ring].astype(np.int64)
        cid = grown[ring].astype(np.int64)
        ok = tooth_lut[nb]
        host = np.zeros(n + 1, dtype=np.int64)
        if ok.any():
            # most frequent tooth label around each piece, without an (n x 256) table
            keys, counts = np.unique(cid[ok] * 256 + nb[ok], return_counts=True)  # numeric: encoding
            comp, tooth = keys // 256, keys % 256  # numeric: encoding
            order = np.lexsort((-counts, comp))
            comp, tooth = comp[order], tooth[order]
            first = np.r_[True, comp[1:] != comp[:-1]]
            host[comp[first]] = tooth[first]
        target = np.full(n + 1, v, dtype=np.int64)
        has = host > 0
        target[has] = L.PULP_OFFSET + host[has]
        loose = ~has & (sizes * vox < loose_max)
        loose[0] = False
        target[loose] = 0
        target[0] = 0
        change = target != v
        change[0] = False
        if change.any():
            m = change[lab]
            sub[m] = target[lab][m].astype(sub.dtype)
            moved = np.where(has & change)[0]
            for c in moved[: max(0, 40 - len(rep["pulp_relabelled"]))]:  # numeric: the record lists the first 40
                rep["pulp_relabelled"].append([v - L.PULP_OFFSET, int(host[c]), round(float(sizes[c] * vox), 1)])
            rep["pulp_dropped_mm3"] += float(sizes[loose].sum() * vox)
        out[sl] = sub
    rep["pulp_dropped_mm3"] = round(rep["pulp_dropped_mm3"], 1)
    return out, rep


# ----------------------------------------------------------------------------------------------
# Midline and sides
# ----------------------------------------------------------------------------------------------

def midline_x(lbl: np.ndarray, img: sitk.Image, P: Params | None = None) -> float | None:
    """x (LPS) of the dental midline: between the central incisors, else mean of paired teeth,
    else the mandible centre."""
    P = P or load_params()
    most = int(P["postprocess_sampling"]["midline_points"])

    def cx(values):
        m = np.isin(lbl, values)
        if not m.any():
            return None
        return float(mask_points(m, img, max_points=most)[:, 0].mean())
    for a, b in ((11, 21), (31, 41)):  # numeric: FDI codes of the central incisors
        xa, xb = cx([a]), cx([b])
        if xa is not None and xb is not None:
            return 0.5 * (xa + xb)  # numeric: midpoint
    pairs = []
    for f in L.PERMANENT_FDI:
        g = L.mirror_fdi(f)
        if f < g:
            xa, xb = cx([f]), cx([g])
            if xa is not None and xb is not None:
                pairs.append(0.5 * (xa + xb))  # numeric: midpoint
    if pairs:
        return float(np.median(pairs))
    for v in (L.MANDIBLE, L.LOWER_TEETH_UNNUMBERED, L.UPPER_TEETH_UNNUMBERED, L.MAXILLA):
        x = cx([v])
        if x is not None:
            return x
    return None


def split_unsided_canal(lbl: np.ndarray, img: sitk.Image, P: Params | None = None) -> tuple[np.ndarray, dict]:
    """A canal class without a side (DentalSegmentator) split into left and right at the midline.  With no midline
    found the pieces keep no side (92) and the record says so - never all "left" (dental-ct audit of 17.11.2026,
    P3-02); the analysis then measures to the canal without a side and limits that."""
    m = lbl == L.CANAL_UNSIDED
    if not m.any():
        return lbl, {}
    P = P or load_params()
    x0 = midline_x(lbl, img, P)
    lab, n = ndimage.label(m, structure=STRUCT26)
    if x0 is None:
        return lbl, {"canal_split_midline_x": None, "canal_components": int(n), "canal_unsided": int(n)}
    out = lbl.copy()
    for c in range(1, n + 1):
        comp = lab == c
        x = mask_points(comp, img, max_points=int(P["postprocess_sampling"]["canal_side_points"]))[:, 0].mean()
        out[comp] = L.CANAL_LEFT if x > x0 else L.CANAL_RIGHT
    return out, {"canal_split_midline_x": x0, "canal_components": int(n)}


# ----------------------------------------------------------------------------------------------
# Unnumbered teeth (DentalSegmentator): instances + arch-order numbering
# ----------------------------------------------------------------------------------------------

def split_teeth_instances(mask: np.ndarray, spacing_zyx, P: Params | None = None) -> np.ndarray:
    """Touching teeth -> instances: cores where the mask is thicker than ``core_mm`` from its
    surface, grown back by watershed on the distance map; tiny pieces merged into neighbours
    (``postprocess_tooth_split``)."""
    from skimage.segmentation import watershed

    P = P or load_params()
    split = P["postprocess_tooth_split"]
    core_mm, min_core_mm3, min_tooth_mm3 = (float(split[k]) for k in ("core_mm", "min_core_mm3", "min_tooth_mm3"))
    if not mask.any():
        return np.zeros(mask.shape, dtype=np.int32)
    vox = float(np.prod(spacing_zyx))
    dist = ndimage.distance_transform_edt(mask, sampling=spacing_zyx)
    cores, n = ndimage.label(dist > core_mm, structure=STRUCT26)
    if n == 0:
        cores, n = ndimage.label(mask, structure=STRUCT26)
    sizes = np.bincount(cores.ravel())
    for c in range(1, n + 1):
        if sizes[c] * vox < min_core_mm3:
            cores[cores == c] = 0
    inst = watershed(-dist, cores, mask=mask)
    # merge small instances into the neighbour they share most boundary with (smallest first,
    # each examined on its own bounding box)
    for _ in range(int(split["merge_rounds_max"])):
        counts = np.bincount(inst.ravel())
        small = [i for i in np.argsort(counts) if i > 0 and 0 < counts[i] and counts[i] * vox < min_tooth_mm3]
        if not small:
            break
        i = int(small[0])
        b = ndimage.find_objects((inst == i).astype(np.uint8))[0]
        b = tuple(slice(max(0, s.start - 1), min(n, s.stop + 1)) for s, n in zip(b, inst.shape))
        sub = inst[b]
        comp = sub == i
        ring = ndimage.binary_dilation(comp, STRUCT26) & ~comp
        neigh = sub[ring]
        neigh = neigh[(neigh > 0) & (neigh != i)]
        sub[comp] = int(np.bincount(neigh).argmax()) if neigh.size else 0
    return inst


def _dental_plane(points_by_tooth: dict, jaw: str, P: Params):
    """Approximate occlusal frame for one jaw: normal (towards the occlusal side), left, posterior."""
    tips = np.array([p for p in points_by_tooth.values()])
    refit = P["plane_fit_refit"]
    c, n = fit_plane(tips, iters=int(refit["iterations"]), trim=float(P["postprocess_arch_numbering"]["plane_trim_mm"]),
                     keep_percentile=float(refit["keep_percentile"])) \
        if len(tips) >= 3 else (tips.mean(0), np.array([0, 0, 1.0]))  # numeric: a plane needs 3 points; unit vector
    if n[2] < 0:
        n = -n
    post = np.array([0, 1.0, 0])  # numeric: unit vector
    post = unit(post - n * (post @ n))
    left = unit(np.cross(post, n))
    occlusal = -n if jaw == "upper" else n
    return c, n, left, post, occlusal


def number_by_arch(inst: np.ndarray, img: sitk.Image, jaw: str,
                   P: Params | None = None) -> tuple[dict[int, int], list[str]]:
    """Instance id -> FDI by arch order: positions from the midline outwards on each side, fitted
    to typical crown widths (``typical_md_width_mm``; dynamic programming, missing teeth allowed; the costs and the
    scales tried - ``postprocess_arch_numbering``)."""
    P = P or load_params()
    a = P["postprocess_arch_numbering"]
    flags = []
    ids = [int(i) for i in np.unique(inst) if i]
    if not ids:
        return {}, flags
    sp = np.array(img.GetSpacing())[::-1]
    vox = float(np.prod(sp))
    cent, vol = {}, {}
    for i in ids:
        pts = mask_points(inst == i, img, max_points=int(P["postprocess_sampling"]["arch_points"]))
        cent[i] = pts.mean(0)
        vol[i] = float((inst == i).sum() * vox)
    c, n, left, post, _ = _dental_plane(cent, jaw, P)
    xy = {i: np.array([(cent[i] - c) @ left, (cent[i] - c) @ post]) for i in ids}
    if len(ids) < 3:  # numeric: an arch needs three points
        flags.append("fewer than 3 teeth: numbering by side only")
        out = {}
        for i in ids:
            q = (2 if jaw == "upper" else 3) if xy[i][0] > 0 else (1 if jaw == "upper" else 4)  # numeric: quadrant
            out[i] = q * 10 + 1  # numeric: an FDI code (quadrant x 10 + position)
        return out, flags
    arch = Arch(np.array([xy[i] for i in ids]), weights=[vol[i] for i in ids], sampling=P["arch_curve_sampling"])
    s_of = {i: float(arch.project(xy[i][None])[0][0]) for i in ids}
    widths = {int(k): float(w) for k, w in P["typical_md_width_mm"][jaw].items()}
    expected = {}
    acc = 0.0
    for p in range(1, 9):
        expected[p] = acc + widths[p] / 2
        acc += widths[p]
    big = np.median([v for v in vol.values()]) if vol else 1.0  # numeric: no volume to compare with
    out: dict[int, int] = {}
    for side in ("right", "left"):
        members = sorted([i for i in ids if (s_of[i] > 0) == (side == "left")], key=lambda i: abs(s_of[i]))
        if not members:
            continue
        q = {"upper": {"right": 1, "left": 2}, "lower": {"right": 4, "left": 3}}[jaw][side]  # numeric: FDI quadrants
        best = None
        for scale in np.linspace(float(a["scale_min"]), float(a["scale_max"]), int(a["scale_steps"])):
            # DP over (member k, position p): cost of assigning member k to position p
            m = len(members)
            if m > 8:  # numeric: 8 positions in a quadrant
                break
            INF = 1e18  # numeric: infinity of the dynamic programme
            cost = np.full((m + 1, 9), INF)  # numeric: positions 0-8 of a quadrant (0: none yet)
            back = np.zeros((m + 1, 9), dtype=int)  # numeric: positions 0-8 of a quadrant
            cost[0, 0] = 0.0
            for k in range(1, m + 1):
                i = members[k - 1]
                s = abs(s_of[i])
                for p in range(1, 9):
                    e = expected[p] * scale
                    c_pos = ((s - e) / float(a["position_sd_mm"])) ** 2
                    molar_like = vol[i] > float(a["large_volume_ratio"]) * big
                    # a molar-sized tooth at a canine's place or before it, a small one at a molar's
                    small = vol[i] < float(a["small_volume_ratio"]) * big
                    canine_or_before, molar = p <= 3, p >= 6  # numeric: FDI positions
                    c_vol = float(a["volume_cost"]) if (molar_like and canine_or_before) or \
                        (not molar_like and molar and small) else 0.0
                    prev = cost[k - 1, :p]
                    j = int(np.argmin(prev))
                    if prev[j] < INF:
                        cost[k, p] = prev[j] + c_pos + c_vol
                        back[k, p] = j
            p_end = int(np.argmin(cost[m, 1:])) + 1
            total = cost[m, p_end]
            if best is None or total < best[0]:
                pos = []
                p = p_end
                for k in range(m, 0, -1):
                    pos.append(p)
                    p = back[k, p]
                best = (total, list(reversed(pos)), scale)
        if best is None:
            flags.append(f"{side} {jaw}: more than 8 tooth pieces, numbering skipped")
            continue
        for i, p in zip(members, best[1]):
            out[i] = q * 10 + p  # numeric: an FDI code (quadrant x 10 + position)
    flags.append(f"{jaw} teeth numbered by arch order (verify, or number from the scan)")
    return out, flags


def number_unnumbered_teeth(lbl: np.ndarray, img: sitk.Image, P: Params | None = None) -> tuple[np.ndarray, dict]:
    P = P or load_params()
    out = lbl.copy()
    rep = {"flags": [], "numbered": {}}
    sp = np.array(img.GetSpacing())[::-1]
    for value, jaw in ((L.UPPER_TEETH_UNNUMBERED, "upper"), (L.LOWER_TEETH_UNNUMBERED, "lower")):
        m = lbl == value
        if not m.any():
            continue
        inst = split_teeth_instances(m, sp, P)
        mapping, flags = number_by_arch(inst, img, jaw, P)
        rep["flags"] += flags
        used = set()
        for i, fdi in mapping.items():
            if fdi in used:
                rep["flags"].append(f"duplicate number {fdi}: left unnumbered")
                continue
            used.add(fdi)
            out[inst == i] = fdi
        rep["numbered"][jaw] = sorted(used)
    return out, rep


# ----------------------------------------------------------------------------------------------
# Checks on numbered teeth
# ----------------------------------------------------------------------------------------------

def numbering_checks(lbl: np.ndarray, img: sitk.Image, P: Params | None = None) -> list[dict]:
    """Where the numbers contradict the anatomy: ``{"kind": "side", "tooth", "side"}`` - a tooth on the other side of
    the midline; ``{"kind": "order", "teeth": [a, b]}`` - the arch order reversed; ``{"kind": "jaws"}`` - the upper
    teeth below the lower ones.  Signs of a wrong numbering or of a mirror (P1-12); ``check_numbering`` words them.
    Their tolerances and the fewest teeth they need: ``numbering_checks`` (protective: a smaller number finds more)."""
    P = P or load_params()
    chk = P["numbering_checks"]
    side_tol_mm, order_tol_mm = float(chk["side_tol_mm"]), float(chk["order_tol_mm"])
    out: list[dict] = []
    teeth = [int(v) for v in np.unique(lbl) if L.is_tooth(v)]
    if len(teeth) < int(chk["min_teeth"]):
        return out
    x0 = midline_x(lbl, img, P)
    most = int(P["postprocess_sampling"]["check_points"])
    cent = {f: mask_points(lbl == f, img, max_points=most).mean(0) for f in teeth}
    if x0 is not None:
        for f in teeth:
            dx = cent[f][0] - x0
            want_left = L.side_of(f) == "left"
            if (want_left and dx < -side_tol_mm) or (not want_left and dx > side_tol_mm):
                out.append({"kind": "side", "tooth": f, "side": "right" if dx < 0 else "left"})
    scope = P["numbering_order_scope"]           # the teeth the order check covers (FDI positions)
    for jaw in ("upper", "lower"):
        js = [f for f in teeth if L.jaw_of(f) == jaw and L.position(f) <= scope["to_position"]]
        for side in ("left", "right"):
            ss = sorted([f for f in js if L.side_of(f) == side], key=L.position)
            if len(ss) < int(chk["min_teeth_side"]) or x0 is None:
                continue
            # posterior teeth sit further back (+y in LPS) than anterior ones
            ys = [cent[f][1] for f in ss]
            for a, b, ya, yb in zip(ss, ss[1:], ys, ys[1:]):
                if yb < ya - order_tol_mm and L.position(b) >= scope["from_position"]:
                    out.append({"kind": "order", "teeth": [a, b]})
    upper = [cent[f][2] for f in teeth if L.jaw_of(f) == "upper"]
    lower = [cent[f][2] for f in teeth if L.jaw_of(f) == "lower"]
    if upper and lower and np.median(upper) < np.median(lower):
        out.append({"kind": "jaws"})
    return out


def numbering_check_text(c: dict, lang: str = "en") -> str:
    if lang == "uk":
        side = {"right": "праворуч", "left": "ліворуч"}.get(c.get("side"), "")
        return {"side": lambda: f"{c['tooth']} — {side} від середньої лінії пацієнта",
                "order": lambda: f"{c['teeth'][0]}/{c['teeth'][1]} — порядок у дузі зворотний",
                "jaws": lambda: "верхні зуби нижче за нижні"}.get(c.get("kind"), lambda: str(c))()
    return {"side": lambda: f"{c['tooth']}: on the patient's {c['side']} side of the midline",
            "order": lambda: f"{c['teeth'][0]}/{c['teeth'][1]}: arch order looks reversed",
            "jaws": lambda: "upper teeth lie below lower teeth: check orientation or numbering"}.get(
        c.get("kind"), lambda: str(c))()


def check_numbering(lbl: np.ndarray, img: sitk.Image, P: Params | None = None) -> list[str]:
    return [numbering_check_text(c) for c in numbering_checks(lbl, img, P)]


def postprocess_labels(lbl_img: sitk.Image, image: sitk.Image | None = None, log=print,
                       P: Params | None = None) -> tuple[sitk.Image, dict]:
    P = P or load_params()
    ref = image if image is not None else lbl_img
    arr = sitk.GetArrayFromImage(lbl_img).astype(np.uint8)
    sp = np.array(lbl_img.GetSpacing())[::-1]
    rep: dict = {}
    arr, rep["components"] = clean_components(arr, sp, P)
    if np.any(arr > L.PULP_OFFSET):
        arr, rep["pulp"] = assign_pulp(arr, sp, P)
    arr, rep["canal"] = split_unsided_canal(arr, ref, P)
    if np.isin(arr, L.UNNUMBERED_TEETH).any():
        arr, rep["numbering"] = number_unnumbered_teeth(arr, ref, P)
        arr, more = clean_components(arr, sp, P)
        rep["components_after_numbering"] = more
    rep["numbering_flags"] = check_numbering(arr, ref, P)
    for f in rep["numbering_flags"]:
        log(f"[check] {f}")
    if (rep.get("canal") or {}).get("canal_unsided"):
        log("[check] the midline was not found: the canal keeps no side (the analysis measures to it, limited)")
    out = sitk.GetImageFromArray(arr)
    out.CopyInformation(lbl_img)
    return out, rep
