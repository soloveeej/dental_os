"""Relations to neighbouring structures and site measurements.

* maxillary sinus and mandibular canal: distance from roots and apices;
* teeth outside the occlusal plane (unerupted / impacted), third molars: Winter angulation and
  Pell & Gregory depth relative to the second molar, roots to canal;
* implant sites at missing teeth: ridge height to the canal / sinus, ridge width below the crest, the
  longest implant that keeps the margin;
* mini-screw (TAD) sites: inter-radicular distance below the interdental crest;
* transverse: alveolar width at the first molars, molar inclinations;
* airway: pharynx volume and the smallest axial cross-section.

Smallest distances are reported as measured between voxel centres - no voxel subtracted, nothing clipped to
0 mm (R-MIG-12).  Below the resolution limit a distance is "not determined" and a distance to the canal or
the sinus gets ``suspicion: possible_contact``.  Classes and relations (contact / close, Winter, Pell &
Gregory, unerupted, implant margins, TAD suitability, small airway) are verdicts: given only when their
parameters are approved.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from .. import labels as L
from ..geometry import unit
from .context import Case
from .frame import JawFrame, frame_for
from .status import add_na_reasons, distance, set_limited, set_na, set_verdict
from .teeth import lowest_place

# the sampling of sites, columns, probes and rays: structure_sampling in configs/thresholds.yaml (dental-ct audit
# of 17.11.2026, P1-11)


# ----------------------------------------------------------------------------------------------
# Sinus and canal
# ----------------------------------------------------------------------------------------------

def _root_points(case: Case, t: dict) -> np.ndarray:
    pts = case.tooth_points(t["fdi"])
    crest = t.get("_crest_t")
    if crest is None or not len(pts):
        return pts
    h = (pts - np.array(t["apex"])) @ np.array(t["axis"])
    return pts[h <= crest]


def relation_to(case: Case, t: dict, values, name: str, fr: JawFrame | None = None) -> dict | None:
    """Smallest root -> structure and apex -> structure distances, and the relation verdict.  The closest point is
    a root voxel's at the smallest distance - on the voxel grid several often are, and the first in the array's order,
    v0's, moves under a left-right reflection (dental-ct audit of 17.11.2026, P2-03) - placed by
    :func:`~.teeth.lowest_place` along the tooth's axis: the apical end of the closest part, of two roots alike the
    mesial one (the review of its stage 6, S1: the mean of them all lay in a molar's furcation)."""
    P = case.P
    dist = case.dist_to(values)
    if dist is None:
        return None
    R = _root_points(case, t)
    if not len(R):
        return None
    d_root = case.sample(dist, R, order=0)
    nearest = float(d_root.min())
    place = lowest_place(R[d_root == nearest], -np.array(t["axis"]), case.spacing_zyx, fr)
    out = {"structure": name, "closest_point": place.round(2).tolist()}
    v = distance(out, "min_root_distance_mm", nearest, case.res, contact=True)
    distance(out, "apex_distance_mm", float(case.sample(dist, np.array(t["apex"])[None], order=1)[0]),
             case.res, contact=True)
    if name == "canal":
        contact_mm, close_mm = P["canal_contact_mm"], P["canal_close_mm"]
    else:
        contact_mm, close_mm = P["sinus_contact_mm"], P["sinus_close_mm"]
    if v is None:
        rel = "possible contact (below the resolution limit)"
    elif v <= contact_mm:
        rel = "contact"
    elif v <= close_mm:
        rel = "close"
    else:
        rel = "separate"
    # literal names, so that check-config binds their kind (verdict)
    if name == "canal":
        set_verdict(out, "relation", P, ("canal_contact_mm", "canal_close_mm"), rel)
    else:
        set_verdict(out, "relation", P, ("sinus_contact_mm", "sinus_close_mm"), rel)
    return out


STRUCTURE_LABEL = {L.SINUS_RIGHT: "sinus_right", L.SINUS_LEFT: "sinus_left",
                   L.CANAL_RIGHT: "canal_right", L.CANAL_LEFT: "canal_left"}
RELATION_KEYS = ("min_root_distance_mm", "apex_distance_mm", "relation")


def relation_or_not_assessed(case: Case, t: dict, value: int, name: str, fr: JawFrame | None = None) -> dict:
    """:func:`relation_to`, or - when the structure is not in the segmentation, or the tooth gives no root points -
    the same record with every value not assessed and the reason: never a missing record, which a reader would take
    for "no proximity" (dental-ct audit of 17.11.2026, P1-05; hazard H01)."""
    r = relation_to(case, t, [value], name, fr)
    if r is not None:
        return r
    if value in L.CANALS and case.dist_to([L.CANAL_UNSIDED]) is not None:
        # the canal without a side (no midline to split it, P3-02): the distance to the nearest canal, limited
        r = relation_to(case, t, [L.CANAL_UNSIDED], name, fr)
        if r is not None:
            for k in RELATION_KEYS:
                if r.get(k) is not None:
                    set_limited(r, k, "dependency:canal_side")
            return r
    out = {"structure": name, "side": L.side_of(t["fdi"])}
    why = f"not_found:{STRUCTURE_LABEL[value]}" if case.dist_to([value]) is None else "dependency:crest"
    for k in RELATION_KEYS:
        set_na(out, k, why)
    return out


def sinus_and_canal(case: Case, teeth: dict[int, dict], frames: dict | None = None) -> dict:
    """Each root's relation to the sinus (upper teeth) or the canal (lower teeth) of its side, from the FDI positions
    ``tooth_scope`` names."""
    scope = case.P["tooth_scope"]
    out = {}
    for f, t in teeth.items():
        p = L.position(f)
        fr = frame_for(frames, f) if frames else None
        if L.jaw_of(f) == "upper" and p >= scope["sinus_from_position"]:
            v = L.SINUS_RIGHT if L.side_of(f) == "right" else L.SINUS_LEFT
            out[f] = relation_or_not_assessed(case, t, v, "sinus", fr)
        elif L.jaw_of(f) == "lower" and p >= scope["canal_from_position"]:
            v = L.CANAL_RIGHT if L.side_of(f) == "right" else L.CANAL_LEFT
            out[f] = relation_or_not_assessed(case, t, v, "canal", fr)
    return out


# ----------------------------------------------------------------------------------------------
# Unerupted / impacted teeth and third molars
# ----------------------------------------------------------------------------------------------

def winter_class(angle: float, w: dict) -> str:
    if -w["vertical_max"] <= angle <= w["vertical_max"]:
        return "vertical"
    if w["vertical_max"] < angle < w["mesioangular_max"]:
        return "mesioangular"
    if w["mesioangular_max"] <= angle <= w["horizontal_max"]:
        return "horizontal"
    if angle > w["horizontal_max"]:
        return "inverted / bucco-lingual"
    return "distoangular"


def eruption_status(case: Case, teeth: dict[int, dict], frames: dict) -> dict:
    """Teeth whose crown tip lies deeper than ``below_plane_skip_mm`` under the occlusal plane, and every
    third molar.  Measurements: depth below the plane, Winter angle; verdicts: unerupted, Winter class,
    Pell & Gregory depth."""
    P = case.P
    out = {}
    for f, t in teeth.items():
        gap = t.get("tip_to_occlusal_plane_mm")
        if gap is None:
            continue
        entry = {}
        # candidates: deeper than either the protective skip depth or the class threshold, so that an approved
        # class threshold below the skip depth still takes effect
        if gap < -min(P["below_plane_skip_mm"], P["impacted_depth_mm"]):
            entry["tip_below_plane_mm"] = round(-gap, 1)
            set_verdict(entry, "status", P, ("impacted_depth_mm",),
                        "below the occlusal plane (unerupted, impacted or infra-occluded)"
                        if -gap > P["impacted_depth_mm"] else None)
        if L.position(f) == 8:  # numeric: FDI position
            q = L.quadrant(f)
            f7 = q * 10 + 7  # numeric: an FDI code (quadrant x 10 + position)
            fr = frames.get(L.jaw_of(f))
            if f7 in teeth and fr is not None:
                t7 = teeth[f7]
                a8, a7 = np.array(t["axis"]), np.array(t7["axis"])
                c8, c7 = np.array(t["crown_center"]), np.array(t7["crown_center"])
                o = fr.occlusal
                md = unit(c7 - c8)                      # from 8 towards 7 = mesial for the 8
                md = unit(md - o * (md @ o))
                ang8 = np.degrees(np.arctan2(a8 @ md, a8 @ o))
                ang7 = np.degrees(np.arctan2(a7 @ md, a7 @ o))
                angle = float(ang8 - ang7)
                entry["winter_angle_deg"] = round(angle, 0)
                set_verdict(entry, "winter", P, ("winter_class_deg",), winter_class(angle, P["winter_class_deg"]))
                tip8 = float(fr.height(np.array(t["crown_tip"]))[0])
                tip7 = float(fr.height(np.array(t7["crown_tip"]))[0])
                cej7_ok = bool(t7.get("cej")) and not t7.get("_cej_estimated")
                cej7 = float(fr.height(np.array(t7["cej"]["point"]))[0]) if cej7_ok else None
                if tip8 >= tip7 - P["pell_gregory_depth_mm"]:
                    depth = "A"
                elif cej7 is None:
                    depth = None                        # A excluded, B or C needs the CEJ of 7 from enamel
                elif tip8 >= cej7:
                    depth = "B"
                else:
                    depth = "C"
                given = set_verdict(entry, "pell_gregory_depth", P, ("pell_gregory_depth_mm",), depth)
                if given and depth is None:
                    set_na(entry, "pell_gregory_depth", f"dependency:cej_{f7}")
            if L.jaw_of(f) == "lower":
                v = L.CANAL_RIGHT if L.side_of(f) == "right" else L.CANAL_LEFT
                entry["canal"] = relation_or_not_assessed(case, t, v, "canal")
        if entry:
            out[f] = entry
    return out


# ----------------------------------------------------------------------------------------------
# Implant sites
# ----------------------------------------------------------------------------------------------

def _bone_segment(case: Case, centre: np.ndarray, d: np.ndarray, half: float | None = None):
    P = case.P
    smp = P["structure_sampling"]
    half = smp["segment_half_mm"] if half is None else half
    r = np.arange(-half, half, smp["segment_step_mm"])
    pts = centre[None] + r[:, None] * d[None]
    b = case.sample_mask(L.JAWBONES, pts) >= case.inside
    if not b.any():
        return None
    # the bone run closest to the centre
    runs, start = [], None
    for i, v in enumerate(b):
        if v and start is None:
            start = i
        if (not v or i == len(b) - 1) and start is not None:
            end = i if not v else i + 1
            runs.append((start, end))
            start = None
    c0 = len(r) // 2  # numeric: the middle sample
    best = min(runs, key=lambda se: 0 if se[0] <= c0 < se[1] else min(abs(se[0] - c0), abs(se[1] - c0)))
    return float((best[1] - best[0]) * smp["segment_step_mm"]), pts[best[0]], pts[best[1] - 1]


def _arch_point(fr: JawFrame, s_rel: float) -> np.ndarray:
    p2 = fr.arch.point(s_rel + fr.s_mid)
    return fr.origin + fr.left * p2[0] + fr.post * p2[1]


def implant_sites(case: Case, teeth: dict[int, dict], frames: dict) -> list[dict]:
    """Sites of missing teeth up to ``tooth_scope.implant_site_to_position`` (1-7): crest, bone height, distance to
    the canal or the sinus floor, ridge width (measurements) and the available implant length with the margin (verdict
    on the margin)."""
    P = case.P
    smp = P["structure_sampling"]
    to = int(P["tooth_scope"]["implant_site_to_position"])
    out = []
    implants = case.mask([L.IMPLANT]) if L.IMPLANT in case.present else None
    for jaw in ("upper", "lower"):
        fr = frames.get(jaw)
        if fr is None or fr.arch is None:
            continue
        widths = P["typical_md_width_mm"][jaw]
        for side in ("right", "left"):
            q = {"upper": {"right": 1, "left": 2}, "lower": {"right": 4, "left": 3}}[jaw][side]  # numeric: quadrants
            sign = 1.0 if side == "left" else -1.0  # numeric: sign
            present = {p: q * 10 + p for p in range(1, to + 1) if q * 10 + p in teeth}  # numeric: FDI code
            for p in range(1, to + 1):
                fdi = q * 10 + p  # numeric: an FDI code (quadrant x 10 + position)
                if fdi in teeth:
                    continue
                mes = max([k for k in present if k < p], default=None)
                dis = min([k for k in present if k > p], default=None)
                if mes is None and dis is None:
                    continue
                s_of = {k: fr.arc(np.array(teeth[present[k]]["crown_center"]))[0] for k in present}
                if mes is not None and dis is not None:
                    gap_start = abs(s_of[mes]) + widths[mes] / 2
                    gap_end = abs(s_of[dis]) - widths[dis] / 2
                    missing = list(range(mes + 1, dis))
                    need = sum(widths[k] for k in missing)
                    space = gap_end - gap_start
                    if space < P["implant_min_space_mm"]:
                        continue
                    scale = space / need if need > 0 else 1.0  # numeric: no scaling
                    before = sum(widths[k] for k in range(mes + 1, p)) * scale
                    s_abs = gap_start + before + widths[p] * scale / 2
                    space_here = widths[p] * scale
                elif mes is not None:
                    s_abs = abs(s_of[mes]) + widths[mes] / 2 + sum(widths[k] for k in range(mes + 1, p)) \
                        + widths[p] / 2
                    space_here = None
                else:
                    s_abs = abs(s_of[dis]) - widths[dis] / 2 - sum(widths[k] for k in range(p + 1, dis)) \
                        - widths[p] / 2
                    space_here = None
                    if s_abs < 0:
                        continue
                site_top = _arch_point(fr, sign * s_abs)
                o = fr.occlusal
                _, b3, _ = fr.directions(site_top)
                # crest: from above the plane towards the roots, first bone
                r = np.arange(smp["site_search_mm"][0], smp["site_search_mm"][1], smp["site_step_mm"])
                line = site_top[None] - r[:, None] * o[None]
                bone = case.sample_mask(L.JAWBONES, line)
                hit = np.where(bone >= case.inside)[0]
                entry = {"fdi": fdi, "site_point": site_top.round(2).tolist(),
                         "mesiodistal_space_mm": None if space_here is None else round(space_here, 1)}
                if implants is not None:
                    dimp = case.dist_to([L.IMPLANT])
                    along = np.arange(0.0, smp["implant_probe_mm"], smp["implant_probe_step_mm"])
                    probe = site_top[None] - along[:, None] * o[None]
                    if dimp is not None and case.sample(dimp, probe, order=1).min() < P["implant_presence_mm"]:
                        entry["status"] = "implant present"
                        out.append(entry)
                        continue
                if not len(hit):
                    entry["status"] = "no bone found under the site"
                    out.append(entry)
                    continue
                crest = line[hit[0]]
                entry["crest_point"] = crest.round(2).tolist()
                depth = np.arange(0.0, smp["depth_max_mm"], smp["site_step_mm"])
                col = crest[None] - depth[:, None] * o[None]
                inb = case.sample_mask(L.JAWBONES, col) >= case.inside
                end_bone = int(np.argmin(inb)) if (~inb).any() else len(inb)
                limit, limit_what, margin_p = depth[min(end_bone, len(depth) - 1)], "end of bone", None
                missing = None
                if jaw == "lower":
                    v = L.CANAL_RIGHT if side == "right" else L.CANAL_LEFT
                    dist = case.dist_to([v])
                    if dist is None:
                        # the canal the segmentation did not find (or found without a side): no distance and no
                        # available length - never the length to the end of the bone, read as "no canal in the way"
                        # (review of stages 2-3 of the audit, S5)
                        missing = ("dependency:canal_side" if case.dist_to([L.CANAL_UNSIDED]) is not None
                                   else f"not_found:{STRUCTURE_LABEL[v]}")
                        set_na(entry, "crest_to_canal_mm", missing)
                    else:
                        dc = case.sample(dist, col, order=1)
                        close = np.where(dc <= P["implant_canal_margin_mm"])[0]
                        if len(close) and depth[close[0]] < limit:
                            limit, limit_what, margin_p = depth[close[0]], "canal", "implant_canal_margin_mm"
                        # M03: depth along the column from the crest to the coronal edge of the canal
                        reach = np.where(dc <= P["column_reach_mm"])[0]
                        if len(reach):
                            distance(entry, "crest_to_canal_mm", float(depth[reach[0]]), case.res, contact=True,
                                     nd=1)
                        else:
                            set_na(entry, "crest_to_canal_mm", "dependency:canal_below_site")
                else:
                    v = L.SINUS_RIGHT if side == "right" else L.SINUS_LEFT
                    dist = case.dist_to([v])
                    if dist is None:
                        missing = f"not_found:{STRUCTURE_LABEL[v]}"
                        set_na(entry, "crest_to_sinus_floor_mm", missing)
                    else:
                        ds = case.sample(dist, col, order=1)
                        close = np.where(ds <= P["implant_sinus_margin_mm"])[0]
                        if len(close) and depth[close[0]] < limit:
                            limit, limit_what, margin_p = depth[close[0]], "sinus floor", "implant_sinus_margin_mm"
                        # M06: depth along the column from the crest to the sinus floor (residual bone height)
                        into = np.where(ds <= P["column_reach_mm"])[0]
                        if len(into):
                            distance(entry, "crest_to_sinus_floor_mm", float(depth[into[0]]), case.res,
                                     contact=True, nd=1)
                entry["bone_height_mm"] = round(float(depth[min(end_bone, len(depth) - 1)]), 1)
                if jaw == "lower":
                    given = set_verdict(entry, "available_length_mm", P, ("implant_canal_margin_mm",),
                                        round(float(limit), 1))
                else:
                    given = set_verdict(entry, "available_length_mm", P, ("implant_sinus_margin_mm",),
                                        round(float(limit), 1))
                entry["limited_by"] = limit_what if given else None
                entry["safety_margin_mm"] = P[margin_p] if (given and margin_p) else None
                if missing:
                    set_na(entry, "available_length_mm", missing)
                    entry["limited_by"] = entry["safety_margin_mm"] = None
                widths_at = {}
                for dd in P["ridge_width_levels_mm"]:
                    seg = _bone_segment(case, crest - dd * o, b3)
                    widths_at[f"{dd:.0f}"] = None if seg is None else round(seg[0], 1)
                entry["ridge_width_mm"] = widths_at
                entry["status"] = "site"
                out.append(entry)
    return out


# ----------------------------------------------------------------------------------------------
# Mini-screw (TAD) sites
# ----------------------------------------------------------------------------------------------

def tad_sites(case: Case, teeth: dict[int, dict], pairs: list[tuple[int, int]], interdental: dict) -> list[dict]:
    """Inter-radicular distance at ``tad_levels_mm`` below the interdental crest (measurements, as measured
    between root voxel centres) and the suitability (verdict)."""
    P = case.P
    smp = P["structure_sampling"]
    slab = smp["tad_slab_half_mm"]
    out = []
    for a, b in pairs:
        if max(L.position(a), L.position(b)) < P["tooth_scope"]["tad_pair_from_position"]:
            continue
        ta, tb = teeth[a], teeth[b]
        idd = interdental.get(f"{a}-{b}") or {}
        res = {"pair": [a, b], "inter_radicular_mm": {}}
        # the crest: under the contact, or - crowns a gap apart (no contact, recheck of stage 6, N1) - under the place
        # where they come closest (its second recheck, R-a)
        crest_mm = idd.get("contact_to_crest_mm")
        if crest_mm is None:
            crest_mm = idd.get("_place_to_crest_mm")
        if crest_mm is None or "contact_point" not in idd:
            # the levels are depths below the crest: with no crest found under the contact there are none - never
            # depths below the contact point instead (review of stage 6 of the audit of 17.11.2026, B1); a pair
            # without its interdental record says so too, never a silent gap (its second recheck, N-e)
            for d in P["tad_levels_mm"]:
                res["inter_radicular_mm"][f"{d:.0f}"] = None
                add_na_reasons(res, f"inter_radicular_mm.{d:.0f}", "dependency:contact_to_crest_mm")
            set_verdict(res, "suitability", P, ("tad_min_space_mm", "tad_borderline_mm", "tad_suitability_levels_mm"),
                        None)
            set_na(res, "suitability", "dependency:contact_to_crest_mm")
            out.append(res)
            continue
        axis = unit(np.array(ta["axis"]) + np.array(tb["axis"]))
        start = np.array(idd["contact_point"]) - axis * float(crest_mm)
        Pa, Pb = case.tooth_points(a), case.tooth_points(b)
        for d in P["tad_levels_mm"]:
            key = f"{d:.0f}"
            q = start - axis * d
            sa = Pa[np.abs((Pa - q) @ axis) <= slab]
            sb = Pb[np.abs((Pb - q) @ axis) <= slab]
            if len(sa) < smp["tad_min_root_points"] or len(sb) < smp["tad_min_root_points"]:
                res["inter_radicular_mm"][key] = None
                add_na_reasons(res, f"inter_radicular_mm.{key}", "dependency:roots_at_level")
                continue
            dist, _ = cKDTree(sb).query(sa)
            # values in inter_radicular_mm, their statuses one level up (keys inter_radicular_mm.<level>)
            level: dict = {}
            res["inter_radicular_mm"][key] = distance(level, "v", float(dist.min()), case.res, contact=True, nd=1)
            if "v" in (level.get("not_assessed") or {}):
                add_na_reasons(res, f"inter_radicular_mm.{key}", *level["not_assessed"]["v"])
                res["inter_radicular_mm"][key] = None
            if "v" in (level.get("limited") or {}):
                # the native voxel unknown: limited, as every other distance is (it was lost with ``level`` - found
                # while fixing the second recheck of stage 6)
                set_limited(res, f"inter_radicular_mm.{key}", *level["limited"]["v"])
            if level.get("suspicion"):
                res["suspicion"] = level["suspicion"]
        judged = [f"{x:.0f}" for x in P["tad_suitability_levels_mm"]]
        vals = [res["inter_radicular_mm"].get(k) for k in judged]
        undetermined = any(f"inter_radicular_mm.{k}" in (res.get("not_assessed") or {}) and
                           "below_resolution" in res["not_assessed"][f"inter_radicular_mm.{k}"] for k in judged)
        measured = [v for v in vals if v is not None]
        if measured or undetermined:
            m = min(measured) if measured and not undetermined else None
            ok, border = P["tad_min_space_mm"], P["tad_borderline_mm"]
            verdict = "not suitable" if m is None else "suitable" if m >= ok else "borderline" if m >= border \
                else "not suitable"
            set_verdict(res, "suitability", P, ("tad_min_space_mm", "tad_borderline_mm", "tad_suitability_levels_mm"),
                        verdict)
        if ta.get("_cej_estimated") or tb.get("_cej_estimated"):
            # the crest was found from crowns cut at an estimated CEJ: the depths and the verdict are limited, as the
            # pair's distance to the crest is (the second recheck of stage 6, N-c)
            if any(v is not None for v in res["inter_radicular_mm"].values()):
                set_limited(res, "inter_radicular_mm", "cej_not_found")
            if res.get("suitability") is not None:
                set_limited(res, "suitability", "cej_not_found")
        out.append(res)
    return out


# ----------------------------------------------------------------------------------------------
# Transverse and airway
# ----------------------------------------------------------------------------------------------

def _end_of_run(inside: np.ndarray, step: float, max_gap_mm: float) -> int | None:
    """Index of the last 'inside' sample of the run that starts at index 0, bridging gaps up to
    ``max_gap_mm`` (periodontal ligament between root and bone)."""
    if not len(inside) or not inside[0]:
        return None
    gap_allow = int(round(max_gap_mm / step))
    last, gap = 0, 0
    for i in range(1, len(inside)):
        if inside[i]:
            last, gap = i, 0
        else:
            gap += 1
            if gap > gap_allow:
                break
    return last


def transverse(case: Case, teeth: dict[int, dict], frames: dict) -> dict:
    P = case.P
    smp = P["structure_sampling"]
    out = {}
    # the width is measured between the first molars
    for jaw, (fr_r, fr_l) in (("upper", (16, 26)), ("lower", (46, 36))):  # numeric: FDI codes
        fr = frames.get(jaw)
        if fr is None or fr_r not in teeth or fr_l not in teeth:
            continue
        tr, tl = teeth[fr_r], teeth[fr_l]
        res = {"molars": [fr_r, fr_l],
               "inclination_deg": {fr_r: tr.get("inclination_deg"), fr_l: tl.get("inclination_deg")}}
        cr, cl = np.array(tr["crown_center"]), np.array(tl["crown_center"])
        res["intermolar_crown_width_mm"] = round(float(abs((cl - cr) @ fr.left)), 1)
        for name, frac in P["transverse_levels"].items():
            pts = []
            for t, sgn in ((tr, -1.0), (tl, 1.0)):  # numeric: signs
                crest = t.get("_crest_t")
                if crest is None:
                    break
                p = np.array(t["apex"]) + np.array(t["axis"]) * (frac * crest)
                d = unit(fr.left * sgn)
                r = np.arange(0.0, smp["transverse_ray_mm"], smp["transverse_step_mm"])
                ray = p[None] + r[:, None] * d[None]
                inb = case.sample_mask(L.JAWBONES + tuple(L.PERMANENT_FDI), ray) >= case.inside
                last = _end_of_run(inb, smp["transverse_step_mm"], max_gap_mm=P["pdl_gap_max_mm"])
                if last is None:
                    break
                pts.append(ray[last])
            if len(pts) == 2:  # numeric: two sides
                res[f"alveolar_width_{name}_mm"] = round(float(abs((pts[1] - pts[0]) @ fr.left)), 1)
        out[jaw] = res
    if "upper" in out and "lower" in out:
        for name in P["transverse_levels"]:
            u = out["upper"].get(f"alveolar_width_{name}_mm")
            lo = out["lower"].get(f"alveolar_width_{name}_mm")
            if u is not None and lo is not None:
                out[f"upper_minus_lower_{name}_mm"] = round(u - lo, 1)
    return out


def airway(case: Case, frames: dict) -> dict | None:
    """Pharynx volume and smallest axial cross-section from the segmentation class (no grey threshold in
    v0: R-AIR-01's explicit threshold is not in this release).  The "small cross-section" flag is a verdict."""
    P = case.P
    m = case.mask([L.PHARYNX])
    if not m.any():
        return None
    vol = float(m.sum() * case.voxel_mm3)
    sp = case.spacing_zyx
    # the volume is the segmentation class, not a grey threshold: the method descriptor says so (R-MIG-11)
    res = {"method": {"kind": "segmentation_class", "grey_threshold": None}}
    # axial slices along the volume z axis (LPS superior)
    counts = m.sum(axis=(1, 2)).astype(float)  # numeric: the axes of a slice
    zs = np.where(counts > 0)[0]
    res["volume_cm3"] = round(vol / 1000, 1)  # numeric: mm3 -> cm3 (unit)
    if len(zs) < P["structure_sampling"]["airway_min_slices"]:
        set_na(res, "min_area_mm2", "truncated")
        return res
    lo, hi = zs[0], zs[-1]
    trim = max(1, int(P["airway_trim_fraction"] * (hi - lo)))
    sel = np.arange(lo + trim, hi - trim + 1)
    areas = counts[sel] * sp[1] * sp[2]
    k = int(np.argmin(areas))
    zi = sel[k]
    yx = np.argwhere(m[zi])
    p = case.to_world(np.c_[np.full(len(yx), zi), yx]).mean(0)
    res.update({"min_area_mm2": round(float(areas[k]), 0), "min_area_point": p.round(1).tolist(),
                "length_mm": round(float((hi - lo) * sp[0]), 0), "trim_fraction": P["airway_trim_fraction"],
                "complete_in_fov": bool(lo > 0 and hi < m.shape[0] - 1)})
    if not res["complete_in_fov"]:
        for key in ("volume_cm3", "min_area_mm2", "length_mm"):
            set_limited(res, key, "truncated")
    fr = frames.get("upper") or frames.get("lower")
    if fr is not None:
        res["min_area_level_vs_occlusal_plane_mm"] = round(float((p - fr.origin) @ fr.n_sup), 1)
    set_verdict(res, "small_mcsa", P, ("airway_mcsa_flag_mm2",), res["min_area_mm2"] < P["airway_mcsa_flag_mm2"])
    return res
