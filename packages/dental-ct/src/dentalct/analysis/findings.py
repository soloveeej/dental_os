"""Inventory, restorations, root-canal fillings, bone level and the review flags of a case.

Every flag carries a machine code, a severity ("attention" / "note" / "experimental"), the tooth
or site, and a short Ukrainian text for the report.  Flags are decision support for the doctor,
never a diagnosis.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage

from .. import labels as L
from .context import Case

STRUCT26 = np.ones((3, 3, 3), dtype=bool)


def flag(code: str, text: str, severity: str = "note", fdi: int | None = None, **data) -> dict:
    out = {"code": code, "severity": severity, "text": text}
    if fdi is not None:
        out["fdi"] = int(fdi)
    if data:
        out["data"] = data
    return out


def restorations(case: Case, teeth: dict[int, dict]) -> dict:
    """Crowns, bridges and implants, each assigned to the tooth (or site) it sits on."""
    out = {"crowns": [], "bridges": [], "implants": []}
    lbl = case.lbl
    for v, key in ((L.CROWN, "crowns"), (L.BRIDGE, "bridges"), (L.IMPLANT, "implants")):
        if v not in case.present:
            continue
        box = case.bbox(v, pad_mm=1.0)
        sub = lbl[box]
        lab, n = ndimage.label(sub == v, structure=STRUCT26)
        off = np.array([s.start for s in box])
        for c in range(1, n + 1):
            comp = lab == c
            vol = float(comp.sum() * case.voxel_mm3)
            if vol < 5.0:
                continue
            ring = ndimage.binary_dilation(comp, STRUCT26, iterations=2) & ~comp
            neigh = sub[ring]
            teeth_n = neigh[np.isin(neigh, L.PERMANENT_FDI + L.DECIDUOUS_FDI)]
            counts = np.bincount(teeth_n, minlength=1) if teeth_n.size else np.zeros(1)
            touch = sorted({int(x) for x in np.unique(teeth_n)})
            pts = case.to_world(np.argwhere(comp) + off)
            item = {"volume_mm3": round(vol, 1), "centroid": pts.mean(0).round(1).tolist(),
                    "touches_teeth": touch}
            if touch:
                # the tooth it sits on shares by far the largest surface; bridges sit on several
                top = int(np.argmax(counts))
                item["on_tooth"] = top
                if key == "bridges":
                    item["abutments"] = [f for f in touch if counts[f] >= 0.25 * counts[top]]
            if key == "implants":
                c0 = pts.mean(0)
                w, V = np.linalg.eigh(np.cov((pts - c0).T))
                ax = V[:, -1]
                h = (pts - c0) @ ax
                item["length_mm"] = round(float(h.max() - h.min()), 1)
                area = len(pts) * case.voxel_mm3 / max(item["length_mm"], 1e-3)
                item["diameter_mm"] = round(float(2 * np.sqrt(area / np.pi)), 1)
            out[key].append(item)
    return out


def inventory(case: Case, teeth: dict[int, dict]) -> dict:
    present = sorted(teeth)
    jaws_in_fov = {"upper": L.MAXILLA in case.present or any(L.jaw_of(f) == "upper" for f in present),
                   "lower": L.MANDIBLE in case.present or any(L.jaw_of(f) == "lower" for f in present)}
    missing, third_absent = [], []
    for jaw in ("upper", "lower"):
        n_jaw = sum(1 for f in present if L.jaw_of(f) == jaw)
        if not jaws_in_fov[jaw] or n_jaw < 4:
            continue
        for f in L.arch_order(jaw):
            if f in teeth:
                continue
            (third_absent if L.position(f) == 8 else missing).append(f)
    return {"present": present, "n_present": len(present), "missing": missing,
            "third_molars_absent": third_absent, "jaws_in_view": jaws_in_fov,
            "unnumbered_teeth_left": [L.label_name(v) for v in L.UNNUMBERED_TEETH if v in case.present]}


def root_filling(case: Case, t: dict, thr: float) -> dict | None:
    """Very dense material inside the root core (root-canal filling / post)."""
    fdi = t["fdi"]
    box = case.bbox(fdi, pad_mm=0.5)
    m = case.lbl[box] == fdi
    core = ndimage.binary_erosion(m, iterations=2)
    if not core.any():
        return None
    hu = case.hu[box]
    dense = core & (hu > thr)
    if dense.sum() * case.voxel_mm3 < 1.5:
        return None
    off = np.array([s.start for s in box])
    P = case.to_world(np.argwhere(dense) + off)
    h = (P - np.array(t["apex"])) @ np.array(t["axis"])
    cej = t.get("_cej_t") or t["length_mm"] * 0.6
    in_root = h < cej
    if in_root.sum() * case.voxel_mm3 < 1.0:
        return {"kind": "dense material in the crown (restoration)",
                "volume_mm3": round(float(dense.sum() * case.voxel_mm3), 1)}
    extent = float(np.ptp(h[in_root]))
    if extent < 3.0:
        return None
    return {"kind": "root canal filling suspected", "extent_mm": round(extent, 1),
            "closest_to_apex_mm": round(float(h[in_root].min()), 1)}


def pulp_info(case: Case, t: dict) -> dict:
    """Pulp of a tooth from a v2 label map: volume and how far the canal reaches towards the apex."""
    fdi = t["fdi"]
    vol = case.pulp_mm3.get(fdi, 0.0)
    out = {"volume_mm3": vol, "detected": vol >= 1.0}
    if out["detected"] and t.get("apex") is not None and t.get("axis") is not None:
        box = case.bbox(fdi, pad_mm=0.5)
        if box is not None:
            m = case.raw_lbl[box] == L.PULP_OFFSET + fdi
            if m.any():
                off = np.array([s.start for s in box])
                P = case.to_world(np.argwhere(m) + off)
                h = (P - np.array(t["apex"])) @ np.array(t["axis"])
                out["canal_end_to_apex_mm"] = round(float(max(h.min(), 0.0)), 1)
    return out


def periapical_lucency(case: Case, t: dict, r_in: float = 2.0, r_out=(3.5, 5.5)) -> dict | None:
    """EXPERIMENTAL: a darker zone around the apex than the surrounding bone."""
    apex = np.array(t["apex"])
    g = case.grey
    soft = g.get("soft", 0.0)
    pad = r_out[1] + 1.0
    zyx = case.to_index(apex[None])[0]
    rad = np.ceil(pad / case.spacing_zyx).astype(int)
    lo = np.maximum(np.floor(zyx).astype(int) - rad, 0)
    hi = np.minimum(np.ceil(zyx).astype(int) + rad + 1, np.array(case.lbl.shape))
    if np.any(hi <= lo):
        return None
    box = tuple(slice(a, b) for a, b in zip(lo, hi))
    idx = np.argwhere(np.ones(tuple(hi - lo), dtype=bool))
    P = case.to_world(idx + lo)
    d = np.linalg.norm(P - apex, axis=1)
    lab = case.lbl[box].reshape(-1)
    hu = case.hu[box].reshape(-1)
    near_other = np.isin(lab, [L.CANAL_LEFT, L.CANAL_RIGHT, L.SINUS_LEFT, L.SINUS_RIGHT])
    if near_other[d <= r_in + 1.0].any():
        return None
    inner = (d <= r_in) & ~np.isin(lab, L.PERMANENT_FDI + L.DECIDUOUS_FDI)
    shell = (d >= r_out[0]) & (d <= r_out[1]) & np.isin(lab, L.JAWBONES)
    if inner.sum() < 10 or shell.sum() < 30:
        return None
    hin, hb = float(np.mean(hu[inner])), float(np.median(hu[shell]))
    if hb - soft < 150:
        return None
    rel = (hb - hin) / (hb - soft)
    if rel < 0.5:
        return None
    return {"inner_mean": round(hin), "bone_median": round(hb), "relative_drop": round(rel, 2)}


def collect_flags(result: dict) -> list[dict]:
    flags = []
    teeth = result["teeth"]
    for f, t in sorted(teeth.items()):
        b = t.get("bone", {})
        for side, v in (b.get("dehiscence_fenestration") or {}).items():
            side_uk = "вестибулярно" if side == "buccal" else "орально"
            if v.get("dehiscence"):
                depth = v.get("margin_below_cej_mm")
                txt = f"{f}: підозра на дегісценцію {side_uk}" + (
                    f" (край кістки на {uk(depth)} мм нижче ЕЦМ)" if depth is not None else "")
                if "estimated" in str(v["dehiscence"]):
                    txt += "; ЕЦМ оцінено непрямо"
                flags.append(flag("dehiscence", txt, "attention", f, side=side, margin_mm=depth))
            for fz in v.get("fenestrations", []):
                flags.append(flag("fenestration", f"{f}: підозра на фенестрацію {side_uk} "
                                  f"({uk(fz['from_below_cej_mm'])}–{uk(fz['to_below_cej_mm'])} мм "
                                  "нижче ЕЦМ)", "attention", f, side=side))
        thin = []
        for dep, sides in (b.get("thickness_below_crest") or {}).items():
            for side, v in sides.items():
                x = v.get("thickness_mm")
                if x is not None and x < 0.5:
                    thin.append((side, float(dep), x))
        if thin:
            sides = sorted({s for s, _, _ in thin})
            txt = f"{f}: тонка кістка (< 0,5 мм) " + ", ".join(
                "вестибулярно" if s == "buccal" else "орально" for s in sides) + \
                  " — обмежити переміщення коренів у цей бік"
            flags.append(flag("thin_bone", txt, "attention", f, levels=thin))
        if t.get("crown_root_ratio") and t["crown_root_ratio"] > 1.0 and \
                t.get("cej", {}).get("method") == "enamel":
            flags.append(flag("short_root", f"{f}: коронково-кореневе співвідношення "
                              f"{uk(t['crown_root_ratio'], 2)} (корінь коротший за коронку)", "attention", f))
        if t.get("cej_to_crest_mm") is not None and t["cej_to_crest_mm"] > 2.5 and \
                t.get("cej", {}).get("method") == "enamel":
            flags.append(flag("bone_level", f"{f}: міжзубний гребінь на {uk(t['cej_to_crest_mm'])} мм нижче "
                              "ЕЦМ (норма до ~2 мм) — можлива втрата кістки", "attention", f,
                              value=t["cej_to_crest_mm"]))
        rf = t.get("root_filling")
        filled = bool(rf and rf.get("kind", "").startswith("root canal"))
        if filled:
            flags.append(flag("root_filling", f"{f}: схоже на пломбування кореневих каналів", "note", f))
        pulp = t.get("pulp")
        if pulp is not None and not pulp.get("detected") and not filled:
            flags.append(flag("no_pulp", f"{f}: пульпу не видно — можливі ендолікування, облітерація "
                              "каналу або помилка сегментації; перевірити", "experimental", f))
        if t.get("periapical"):
            flags.append(flag("periapical_lucency", f"{f}: темніша зона біля верхівки — перевірити "
                              "(експериментальна ознака)", "experimental", f, **t["periapical"]))
    close = [p for p in result.get("pairs", {}).get("root_proximity", [])
             if p["min_root_distance_mm"] < 0.3]
    for p in close:
        a, b = p["pair"]
        flags.append(flag("root_proximity", f"{a}/{b}: корені майже торкаються "
                          f"({uk(p['min_root_distance_mm'])} мм) — не зближувати їх під час лікування",
                          "attention", a, pair=p["pair"]))
    high = [p for p in result.get("pairs", {}).get("interdental", []) if p.get("papilla_risk") == "high"]
    if high:
        flags.append(flag("black_triangle", "Ризик «чорного трикутника» (від контакту до гребеня > 6 мм): "
                          + ", ".join(f"{p['pair'][0]}/{p['pair'][1]} ({uk(p['contact_to_crest_mm'])} мм)"
                                      for p in high), "note", pairs=[p["pair"] for p in high]))
    for f, r in result.get("structures", {}).get("sinus_canal", {}).items():
        if r["relation"].startswith("root projects") or r["relation"] == "contact":
            what = "пазухою" if r["structure"] == "sinus" else "каналом нижньощелепного нерва"
            rel = "корінь заходить у пазуху" if r["relation"].startswith("root") and \
                r["structure"] == "sinus" else "контакт кореня"
            flags.append(flag(f"{r['structure']}_contact", f"{f}: {rel} — зв'язок із {what}",
                              "attention", int(f)))
    for f, e in result.get("structures", {}).get("eruption", {}).items():
        if e.get("status"):
            txt = f"{f}: нижче оклюзійної площини на {uk(e.get('tip_below_plane_mm'))} мм"
            if e.get("winter"):
                txt += f"; положення {WINTER_UK.get(e['winter'], e['winter'])}, глибина " \
                       f"{e.get('pell_gregory_depth')} за Pell–Gregory"
            if e.get("canal", {}).get("relation") in ("contact", "root projects into the canal"):
                txt += "; корені контактують з каналом"
            flags.append(flag("unerupted", txt, "attention", int(f)))
    inv = result.get("inventory", {})
    if inv.get("missing"):
        flags.append(flag("missing", "Відсутні зуби: " + ", ".join(str(f) for f in inv["missing"]),
                          "note"))
    for s in result.get("structures", {}).get("implant_sites", []):
        if s.get("status") == "site" and s.get("available_length_mm") is not None:
            flags.append(flag("implant_site", f"Ділянка {s['fdi']}: доступна довжина імпланта "
                              f"{uk(s['available_length_mm'])} мм (обмеження — "
                              f"{LIMIT_UK.get(s['limited_by'], s['limited_by'])}), ширина гребеня на 3 мм — "
                              f"{uk(s['ridge_width_mm'].get('3'))} мм", "note", s["fdi"]))
    aw = result.get("structures", {}).get("airway")
    if aw and aw.get("min_area_mm2") is not None and aw["min_area_mm2"] < 80:
        flags.append(flag("airway", f"Найменша площа перерізу глотки {aw['min_area_mm2']:.0f} мм² "
                          "(залежить від положення голови й фази дихання)", "note"))
    order = {"attention": 0, "note": 1, "experimental": 2}
    flags.sort(key=lambda x: (order.get(x["severity"], 3), x.get("fdi", 0)))
    return flags


WINTER_UK = {"vertical": "вертикальне", "mesioangular": "мезіоангулярне", "horizontal": "горизонтальне",
             "distoangular": "дистоангулярне", "inverted / bucco-lingual": "інвертоване"}
LIMIT_UK = {"canal": "канал, запас 2 мм", "sinus floor": "дно пазухи, запас 1 мм",
            "end of bone": "межа кістки"}


def uk(x, nd: int = 1) -> str:
    """Number with a decimal comma (Ukrainian)."""
    if x is None:
        return "—"
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    return f"{float(x):.{nd}f}".replace(".", ",")
