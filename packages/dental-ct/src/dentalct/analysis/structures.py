"""Relations to neighbouring structures and site measurements.

* maxillary sinus and mandibular canal: distance from roots and apices;
* teeth outside the occlusal plane (unerupted / impacted), third molars: Winter angulation and
  Pell & Gregory depth relative to the second molar, roots to canal;
* implant sites at missing teeth: ridge height to the canal / sinus with a safety margin, ridge
  width 1, 3 and 5 mm below the crest, the longest implant that keeps the margin;
* mini-screw (TAD) sites: inter-radicular distance 2-8 mm below the interdental crest;
* transverse: alveolar width at the first molars, molar inclinations;
* airway: pharynx volume and the smallest axial cross-section.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from .. import labels as L
from ..geometry import TYPICAL_MD, unit
from .context import Case
from .frame import JawFrame


# ----------------------------------------------------------------------------------------------
# Sinus and canal
# ----------------------------------------------------------------------------------------------

def _root_points(case: Case, t: dict) -> np.ndarray:
    P = case.tooth_points(t["fdi"])
    crest = t.get("_crest_t")
    if crest is None or not len(P):
        return P
    h = (P - np.array(t["apex"])) @ np.array(t["axis"])
    return P[h <= crest]


def relation_to(case: Case, t: dict, values, name: str) -> dict | None:
    dist = case.dist_to(values)
    if dist is None:
        return None
    R = _root_points(case, t)
    if not len(R):
        return None
    d_root = case.sample(dist, R, order=0)
    inside = case.sample_mask(values, R) >= 0.5
    j = int(np.argmin(d_root))
    vox = float(case.spacing_zyx.mean())
    min_d = max(0.0, float(d_root[j]) - vox)
    apex_d = max(0.0, float(case.sample(dist, np.array(t["apex"])[None], order=1)[0]) - vox / 2)
    if inside.any():
        rel = "root projects into the " + name
    elif min_d <= 0.3:
        rel = "contact"
    elif min_d <= 2.0:
        rel = "close (<= 2 mm)"
    else:
        rel = "separate"
    return {"structure": name, "min_root_distance_mm": round(min_d, 2),
            "apex_distance_mm": round(apex_d, 2), "relation": rel,
            "closest_point": R[j].round(2).tolist()}


def sinus_and_canal(case: Case, teeth: dict[int, dict]) -> dict:
    out = {}
    for f, t in teeth.items():
        p = L.position(f)
        if L.jaw_of(f) == "upper" and p >= 3:
            v = L.SINUS_RIGHT if L.side_of(f) == "right" else L.SINUS_LEFT
            r = relation_to(case, t, [v], "sinus")
            if r is not None:
                out[f] = r
        elif L.jaw_of(f) == "lower" and p >= 4:
            v = L.CANAL_RIGHT if L.side_of(f) == "right" else L.CANAL_LEFT
            r = relation_to(case, t, [v], "canal")
            if r is not None:
                out[f] = r
    return out


# ----------------------------------------------------------------------------------------------
# Unerupted / impacted teeth and third molars
# ----------------------------------------------------------------------------------------------

def winter_class(angle: float) -> str:
    if -10 <= angle <= 10:
        return "vertical"
    if 10 < angle < 80:
        return "mesioangular"
    if 80 <= angle <= 100:
        return "horizontal"
    if angle > 100:
        return "inverted / bucco-lingual"
    return "distoangular"


def eruption_status(case: Case, teeth: dict[int, dict], frames: dict,
                    below_plane_mm: float = 4.0) -> dict:
    out = {}
    for f, t in teeth.items():
        gap = t.get("tip_to_occlusal_plane_mm")
        if gap is None:
            continue
        entry = {}
        if gap < -below_plane_mm:
            entry["status"] = "below the occlusal plane (unerupted, impacted or infra-occluded)"
            entry["tip_below_plane_mm"] = round(-gap, 1)
        if L.position(f) == 8:
            q = L.quadrant(f)
            f7 = q * 10 + 7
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
                entry["winter"] = winter_class(angle)
                tip8 = float(fr.height(np.array(t["crown_tip"]))[0])
                tip7 = float(fr.height(np.array(t7["crown_tip"]))[0])
                cej7 = float(fr.height(np.array(t7["cej"]["point"]))[0]) if t7.get("cej") else None
                if tip8 >= tip7 - 1.0:
                    depth = "A"
                elif cej7 is not None and tip8 >= cej7:
                    depth = "B"
                else:
                    depth = "C"
                entry["pell_gregory_depth"] = depth
            if L.jaw_of(f) == "lower":
                v = L.CANAL_RIGHT if L.side_of(f) == "right" else L.CANAL_LEFT
                r = relation_to(case, t, [v], "canal")
                if r is not None:
                    entry["canal"] = r
        if entry:
            out[f] = entry
    return out


# ----------------------------------------------------------------------------------------------
# Implant sites
# ----------------------------------------------------------------------------------------------

def _bone_segment(case: Case, centre: np.ndarray, d: np.ndarray, half: float = 12.0):
    r = np.arange(-half, half, 0.05)
    pts = centre[None] + r[:, None] * d[None]
    b = case.sample_mask(L.JAWBONES, pts) >= 0.5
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
    c0 = len(r) // 2
    best = min(runs, key=lambda se: 0 if se[0] <= c0 < se[1] else min(abs(se[0] - c0), abs(se[1] - c0)))
    return float((best[1] - best[0]) * 0.05), pts[best[0]], pts[best[1] - 1]


def _arch_point(fr: JawFrame, s_rel: float) -> np.ndarray:
    p2 = fr.arch.point(s_rel + fr.s_mid)
    return fr.origin + fr.left * p2[0] + fr.post * p2[1]


def implant_sites(case: Case, teeth: dict[int, dict], frames: dict, canal_margin: float = 2.0,
                  sinus_margin: float = 1.0, min_space_mm: float = 4.5) -> list[dict]:
    out = []
    implants = case.mask([L.IMPLANT]) if L.IMPLANT in case.present else None
    for jaw in ("upper", "lower"):
        fr = frames.get(jaw)
        if fr is None or fr.arch is None:
            continue
        widths = TYPICAL_MD[jaw]
        for side in ("right", "left"):
            q = {"upper": {"right": 1, "left": 2}, "lower": {"right": 4, "left": 3}}[jaw][side]
            sign = 1.0 if side == "left" else -1.0
            present = {p: q * 10 + p for p in range(1, 8) if q * 10 + p in teeth}
            for p in range(1, 8):
                fdi = q * 10 + p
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
                    if space < min_space_mm:
                        continue
                    scale = space / need if need > 0 else 1.0
                    before = sum(widths[k] for k in range(mes + 1, p)) * scale
                    s_abs = gap_start + before + widths[p] * scale / 2
                    space_here = widths[p] * scale
                elif mes is not None:
                    if p > 7:
                        continue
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
                # crest: from 6 mm above the plane towards the roots, first bone
                r = np.arange(-6.0, 45.0, 0.1)
                line = site_top[None] - r[:, None] * o[None]
                bone = case.sample_mask(L.JAWBONES, line)
                hit = np.where(bone >= 0.5)[0]
                entry = {"fdi": fdi, "site_point": site_top.round(2).tolist(),
                         "mesiodistal_space_mm": None if space_here is None else round(space_here, 1)}
                if implants is not None:
                    dimp = case.dist_to([L.IMPLANT])
                    probe = site_top[None] - np.arange(0.0, 30.0, 0.5)[:, None] * o[None]
                    if dimp is not None and case.sample(dimp, probe, order=1).min() < 2.0:
                        entry["status"] = "implant present"
                        out.append(entry)
                        continue
                if not len(hit):
                    entry["status"] = "no bone found under the site"
                    out.append(entry)
                    continue
                crest = line[hit[0]]
                entry["crest_point"] = crest.round(2).tolist()
                depth = np.arange(0.0, 40.0, 0.1)
                col = crest[None] - depth[:, None] * o[None]
                inb = case.sample_mask(L.JAWBONES, col) >= 0.5
                end_bone = int(np.argmin(inb)) if (~inb).any() else len(inb)
                limit, limit_what, margin = depth[min(end_bone, len(depth) - 1)], "end of bone", 0.0
                if jaw == "lower":
                    v = L.CANAL_RIGHT if side == "right" else L.CANAL_LEFT
                    dist = case.dist_to([v])
                    if dist is not None:
                        dc = case.sample(dist, col, order=1)
                        close = np.where(dc <= canal_margin)[0]
                        if len(close) and depth[close[0]] < limit:
                            limit, limit_what, margin = depth[close[0]], "canal", canal_margin
                        entry["crest_to_canal_mm"] = round(float(np.min(dc[: max(1, end_bone)])), 1) \
                            if end_bone else None
                else:
                    v = L.SINUS_RIGHT if side == "right" else L.SINUS_LEFT
                    dist = case.dist_to([v])
                    if dist is not None:
                        ds = case.sample(dist, col, order=1)
                        close = np.where(ds <= sinus_margin)[0]
                        if len(close) and depth[close[0]] < limit:
                            limit, limit_what, margin = depth[close[0]], "sinus floor", sinus_margin
                        into = np.where(ds <= 0.3)[0]
                        if len(into):
                            entry["crest_to_sinus_floor_mm"] = round(float(depth[into[0]]), 1)
                entry["bone_height_mm"] = round(float(depth[min(end_bone, len(depth) - 1)]), 1)
                entry["available_length_mm"] = round(float(limit), 1)
                entry["limited_by"] = limit_what
                entry["safety_margin_mm"] = margin
                widths_at = {}
                for dd in (1.0, 3.0, 5.0):
                    seg = _bone_segment(case, crest - dd * o, b3)
                    widths_at[f"{dd:.0f}"] = None if seg is None else round(seg[0], 1)
                entry["ridge_width_mm"] = widths_at
                entry["status"] = "site"
                out.append(entry)
    return out


# ----------------------------------------------------------------------------------------------
# Mini-screw (TAD) sites
# ----------------------------------------------------------------------------------------------

def tad_sites(case: Case, teeth: dict[int, dict], pairs: list[tuple[int, int]],
              interdental: dict, depths=(2.0, 4.0, 6.0, 8.0), min_ok: float = 3.0) -> list[dict]:
    out = []
    for a, b in pairs:
        if L.position(a) < 2 and L.position(b) < 2:
            continue
        ta, tb = teeth[a], teeth[b]
        idd = interdental.get(f"{a}-{b}") or {}
        if "contact_point" not in idd:
            continue
        axis = unit(np.array(ta["axis"]) + np.array(tb["axis"]))
        start = np.array(idd["contact_point"]) - axis * float(idd.get("contact_to_crest_mm") or 0.0)
        Pa, Pb = case.tooth_points(a), case.tooth_points(b)
        res = {"pair": [a, b], "inter_radicular_mm": {}}
        for d in depths:
            q = start - axis * d
            sa = Pa[np.abs((Pa - q) @ axis) <= 0.3]
            sb = Pb[np.abs((Pb - q) @ axis) <= 0.3]
            if len(sa) < 3 or len(sb) < 3:
                res["inter_radicular_mm"][f"{d:.0f}"] = None
                continue
            dist, _ = cKDTree(sb).query(sa)
            res["inter_radicular_mm"][f"{d:.0f}"] = round(max(0.0, float(dist.min()) -
                                                              float(case.spacing_zyx.mean())), 1)
        vals = [v for k, v in res["inter_radicular_mm"].items() if v is not None and k in ("4", "6")]
        if vals:
            m = min(vals)
            res["suitability"] = "suitable" if m >= min_ok else "borderline" if m >= min_ok - 0.5 \
                else "not suitable"
        out.append(res)
    return out


# ----------------------------------------------------------------------------------------------
# Transverse and airway
# ----------------------------------------------------------------------------------------------

def _end_of_run(inside: np.ndarray, step: float, max_gap_mm: float = 0.8) -> int | None:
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
    out = {}
    for jaw, (fr_r, fr_l) in (("upper", (16, 26)), ("lower", (46, 36))):
        fr = frames.get(jaw)
        if fr is None or fr_r not in teeth or fr_l not in teeth:
            continue
        tr, tl = teeth[fr_r], teeth[fr_l]
        res = {"molars": [fr_r, fr_l],
               "inclination_deg": {fr_r: tr.get("inclination_deg"), fr_l: tl.get("inclination_deg")}}
        cr, cl = np.array(tr["crown_center"]), np.array(tl["crown_center"])
        res["intermolar_crown_width_mm"] = round(float(abs((cl - cr) @ fr.left)), 1)
        for name, frac in (("furcation", 0.75), ("apical", 0.15)):
            pts = []
            for t, sgn in ((tr, -1.0), (tl, 1.0)):
                crest = t.get("_crest_t")
                if crest is None:
                    break
                p = np.array(t["apex"]) + np.array(t["axis"]) * (frac * crest)
                d = unit(fr.left * sgn)
                r = np.arange(0.0, 25.0, 0.05)
                ray = p[None] + r[:, None] * d[None]
                inb = case.sample_mask(L.JAWBONES + tuple(L.PERMANENT_FDI), ray) >= 0.5
                last = _end_of_run(inb, 0.05, max_gap_mm=0.8)
                if last is None:
                    break
                pts.append(ray[last])
            if len(pts) == 2:
                res[f"alveolar_width_{name}_mm"] = round(float(abs((pts[1] - pts[0]) @ fr.left)), 1)
        out[jaw] = res
    if "upper" in out and "lower" in out:
        for name in ("furcation", "apical"):
            u = out["upper"].get(f"alveolar_width_{name}_mm")
            lo = out["lower"].get(f"alveolar_width_{name}_mm")
            if u is not None and lo is not None:
                out[f"upper_minus_lower_{name}_mm"] = round(u - lo, 1)
    return out


def airway(case: Case, frames: dict) -> dict | None:
    m = case.mask([L.PHARYNX])
    if not m.any():
        return None
    vol = float(m.sum() * case.voxel_mm3)
    sp = case.spacing_zyx
    # axial slices along the volume z axis (LPS superior)
    counts = m.sum(axis=(1, 2)).astype(float)
    zs = np.where(counts > 0)[0]
    if len(zs) < 5:
        return {"volume_cm3": round(vol / 1000, 1)}
    lo, hi = zs[0], zs[-1]
    trim = max(1, int(0.05 * (hi - lo)))
    sel = np.arange(lo + trim, hi - trim + 1)
    areas = counts[sel] * sp[1] * sp[2]
    k = int(np.argmin(areas))
    zi = sel[k]
    yx = np.argwhere(m[zi])
    p = case.to_world(np.c_[np.full(len(yx), zi), yx]).mean(0)
    res = {"volume_cm3": round(vol / 1000, 1), "min_area_mm2": round(float(areas[k]), 0),
           "min_area_point": p.round(1).tolist(), "length_mm": round(float((hi - lo) * sp[0]), 0),
           "complete_in_fov": bool(lo > 0 and hi < m.shape[0] - 1)}
    fr = frames.get("upper") or frames.get("lower")
    if fr is not None:
        res["min_area_level_vs_occlusal_plane_mm"] = round(float((p - fr.origin) @ fr.n_sup), 1)
    return res
