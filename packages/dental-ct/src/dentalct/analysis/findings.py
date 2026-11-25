"""Inventory, restorations, root-canal fillings, bone level and the review flags of a case.

Every flag carries a machine code, a severity ("attention" / "note" / "experimental"), the tooth
or site, and a short Ukrainian text for the report.  Flags are decision support for the doctor,
never a diagnosis.  A flag that rests on a threshold is raised only when its verdict is enabled, i.e. the
threshold is approved in ``configs/thresholds.yaml`` (Q8 a); until then the report lists the check as
disabled instead.  "Possible contact" (a distance below the resolution limit) is a reason to look at the
scan, not a verdict, so it is always listed.  Experimental signs (darker zone near the apex, pulp not
visible) exist only in research mode (R-MIG-04).
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage

from .. import labels as L
from .context import Case
from .status import POSSIBLE_CONTACT, distance, set_limited, set_na

STRUCT26 = np.ones((3, 3, 3), dtype=bool)
# the ring around a restoration, the core of a root, the boxes' pad: restoration_detection in configs/thresholds.yaml
# (dental-ct audit of 17.11.2026, P1-11)


def flag(code: str, text: str, severity: str = "note", fdi: int | None = None, **data) -> dict:
    out = {"code": code, "severity": severity, "text": text}
    if fdi is not None:
        out["fdi"] = int(fdi)
    if data:
        out["data"] = data
    return out


def restorations(case: Case, teeth: dict[int, dict]) -> dict:
    """Crowns, bridges and implants, each assigned to the tooth (or site) it sits on."""
    rule = case.P["restoration_rule"]
    P = case.P
    det = P["restoration_detection"]
    out = {"crowns": [], "bridges": [], "implants": []}
    lbl = case.lbl
    for v, key in ((L.CROWN, "crowns"), (L.BRIDGE, "bridges"), (L.IMPLANT, "implants")):
        if v not in case.present:
            continue
        box = case.bbox(v, pad_mm=det["box_pad_mm"])
        sub = lbl[box]
        lab, n = ndimage.label(sub == v, structure=STRUCT26)
        off = np.array([s.start for s in box])
        for c in range(1, n + 1):
            comp = lab == c
            vol = float(comp.sum() * case.voxel_mm3)
            if vol < rule["min_mm3"]:
                continue
            ring = ndimage.binary_dilation(comp, STRUCT26, iterations=det["ring_iterations"]) & ~comp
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
                    item["abutments"] = [f for f in touch if counts[f] >= rule["bridge_abutment_fraction"] * counts[top]]
            if key == "implants":
                c0 = pts.mean(0)
                w, V = np.linalg.eigh(np.cov((pts - c0).T))
                ax = V[:, -1]
                h = (pts - c0) @ ax
                item["length_mm"] = round(float(h.max() - h.min()), 1)
                area = len(pts) * case.voxel_mm3 / max(item["length_mm"], 1e-3)
                item["diameter_mm"] = round(float(2 * np.sqrt(area / np.pi)), 1)  # numeric: a diameter from an area
            out[key].append(item)
    return out


def inventory(case: Case, teeth: dict[int, dict]) -> dict:
    present = sorted(teeth)
    jaws_in_fov = {"upper": L.MAXILLA in case.present or any(L.jaw_of(f) == "upper" for f in present),
                   "lower": L.MANDIBLE in case.present or any(L.jaw_of(f) == "lower" for f in present)}
    missing, third_absent, na = [], [], {}
    for jaw in ("upper", "lower"):
        n_jaw = sum(1 for f in present if L.jaw_of(f) == jaw)
        if not jaws_in_fov[jaw]:
            na[f"missing_{jaw}"] = ["out_of_fov"]
            continue
        if n_jaw < case.P["inventory_min_teeth_jaw"]:
            na[f"missing_{jaw}"] = [f"dependency:teeth_{jaw}"]     # too few teeth to tell missing from out of view
            continue
        for f in L.arch_order(jaw):
            if f in teeth:
                continue
            (third_absent if L.position(f) == 8 else missing).append(f)  # numeric: FDI position
    out = {"present": present, "n_present": len(present), "missing": missing,
           "third_molars_absent": third_absent, "jaws_in_view": jaws_in_fov,
           "unnumbered_teeth_left": [L.label_name(v) for v in L.UNNUMBERED_TEETH if v in case.present]}
    if na:
        out["not_assessed"] = na
    return out


def root_filling(case: Case, t: dict) -> dict | None:
    """Very dense material inside the root core (root-canal filling / post)."""
    rule = case.P["root_filling_rule"]
    thr = max(case.grey.get("tooth_p95", rule["grey_min"]) + rule["grey_above_tooth_p95"], rule["grey_min"])
    fdi = t["fdi"]
    box = case.bbox(fdi, pad_mm=0.5)  # numeric: a margin - the box holds the whole tooth for any pad from 0 on
    m = case.lbl[box] == fdi
    P = case.P
    core = ndimage.binary_erosion(m, iterations=P["restoration_detection"]["core_erosion_voxels"])
    if not core.any():
        return None
    hu = case.hu[box]
    dense = core & (hu > thr)
    if dense.sum() * case.voxel_mm3 < rule["min_mm3"]:
        return None
    off = np.array([s.start for s in box])
    pts = case.to_world(np.argwhere(dense) + off)
    h = (pts - np.array(t["apex"])) @ np.array(t["axis"])
    cej = t.get("_cej_t") or t["length_mm"] * case.P["crown_root_split_fraction"]
    in_root = h < cej
    if in_root.sum() * case.voxel_mm3 < rule["root_min_mm3"]:
        out = {"kind": "dense material in the crown (restoration)",
               "volume_mm3": round(float(dense.sum() * case.voxel_mm3), 1)}
    else:
        extent = float(np.ptp(h[in_root]))
        if extent < rule["min_extent_mm"]:
            return None
        out = {"kind": "root canal filling suspected", "extent_mm": round(extent, 1)}
        end = float(h[in_root].min())
        if end < 0:
            # a signed height: past the (mean) apex level - one root of a multi-rooted tooth, or beyond the apex
            out["closest_to_apex_mm"] = round(end, 1)
            out["beyond_mean_apex"] = True
        else:
            distance(out, "closest_to_apex_mm", end, case.res, nd=1)
    if t.get("_cej_estimated") or t.get("_cej_t") is None:
        # crown and root are split at an estimated boundary: the class and the extent are limited
        set_limited(out, "kind", "cej_not_found")
    return out


def pulp_info(case: Case, t: dict, research: bool = False) -> dict:
    """Pulp of a tooth from a v2 label map: volume and how far the canal reaches towards the apex.

    "Pulp not visible" is an experimental sign (F07): only research mode says whether the pulp was found.  A
    pulp below ``pulp_min_mm3`` gives no volume - never 0 mm3: in clinical mode with ``research_only`` (the reason
    would otherwise tell the sign), in research mode as below the resolution."""
    fdi = t["fdi"]
    vol = case.pulp_mm3.get(fdi, 0.0)
    found = vol >= case.P["pulp_min_mm3"]
    out: dict = {"volume_mm3": vol if found else None}
    if not found:
        set_na(out, "volume_mm3", "below_resolution" if research else "research_only")
    if research:
        out["detected"] = found
    if found and t.get("apex") is not None and t.get("axis") is not None:
        box = case.bbox(fdi, pad_mm=0.5)  # numeric: a margin - the tooth's box holds its pulp for any pad from 0 on
        if box is not None:
            m = case.raw_lbl[box] == L.PULP_OFFSET + fdi
            if m.any():
                off = np.array([s.start for s in box])
                pts = case.to_world(np.argwhere(m) + off)
                h = (pts - np.array(t["apex"])) @ np.array(t["axis"])
                distance(out, "canal_end_to_apex_mm", float(h.min()), case.res, nd=1)
    return out


def periapical_lucency(case: Case, t: dict) -> dict | None:
    """EXPERIMENTAL (research mode only): a darker zone around the apex than the surrounding bone."""
    rule = case.P["periapical_rule"]
    r_in, r_out = rule["inner_radius_mm"], rule["shell_mm"]
    apex = np.array(t["apex"])
    g = case.grey
    soft = g.get("soft", 0.0)
    pad = r_out[1] + 1.0  # numeric: a margin - the box holds the shell for any margin from 0 on
    zyx = case.to_index(apex[None])[0]
    rad = np.ceil(pad / case.spacing_zyx).astype(int)
    lo = np.maximum(np.floor(zyx).astype(int) - rad, 0)
    hi = np.minimum(np.ceil(zyx).astype(int) + rad + 1, np.array(case.lbl.shape))
    if np.any(hi <= lo):
        return None
    box = tuple(slice(a, b) for a, b in zip(lo, hi))
    idx = np.argwhere(np.ones(tuple(hi - lo), dtype=bool))
    pts = case.to_world(idx + lo)
    d = np.linalg.norm(pts - apex, axis=1)
    lab = case.lbl[box].reshape(-1)
    hu = case.hu[box].reshape(-1)
    near_other = np.isin(lab, [L.CANAL_LEFT, L.CANAL_RIGHT, L.SINUS_LEFT, L.SINUS_RIGHT])
    if near_other[d <= r_in + rule["exclude_structures_within_mm"]].any():
        return None
    inner = (d <= r_in) & ~np.isin(lab, L.PERMANENT_FDI + L.DECIDUOUS_FDI)
    shell = (d >= r_out[0]) & (d <= r_out[1]) & np.isin(lab, L.JAWBONES)
    if inner.sum() < rule["min_inner_voxels"] or shell.sum() < rule["min_shell_voxels"]:
        return None
    hin, hb = float(np.mean(hu[inner])), float(np.median(hu[shell]))
    if hb - soft < rule["min_bone_soft_grey"]:
        return None
    rel = (hb - hin) / (hb - soft)
    if rel < rule["min_relative_drop"]:
        return None
    # grey values depend on the device and are not reported (R-QA-16): only the relative drop
    return {"relative_drop": round(rel, 2), "_grey": {"inner_mean": round(hin), "bone_median": round(hb)}}


def _side_uk(side: str) -> str:
    return "вестибулярно" if side == "buccal" else "орально"


def collect_flags(result: dict) -> list[dict]:
    flags = []
    teeth = result["teeth"]
    research = result.get("mode") == "research"
    for f, t in sorted(teeth.items()):
        b = t.get("bone") or {}
        for side, v in (b.get("dehiscence_fenestration") or {}).items():
            if v.get("dehiscence"):
                depth = v.get("margin_below_cej_mm")
                txt = f"{f}: підозра на дегісценцію {_side_uk(side)}" + (
                    f" (край кістки на {uk(depth)} мм нижче ЕЦМ)" if depth is not None else "")
                flags.append(flag("dehiscence", txt, "attention", f, side=side, margin_mm=depth))
            for fz in v.get("fenestrations") or []:
                short = fz.get("class") != "fenestration"
                flags.append(flag("fenestration", f"{f}: {'можлива фенестрація (коротка ділянка)' if short else 'підозра на фенестрацію'} "
                                  f"{_side_uk(side)} ({uk(fz['from_below_cej_mm'])}–{uk(fz['to_below_cej_mm'])} мм "
                                  "нижче ЕЦМ)", "note" if short else "attention", f, side=side))
        thin = b.get("thin_bone") or []
        if thin:
            sides = sorted({s for s, _, _ in thin})
            txt = f"{f}: тонка кістка " + ", ".join(_side_uk(s) for s in sides) + \
                " — обмежити переміщення коренів у цей бік"
            flags.append(flag("thin_bone", txt, "attention", f, levels=thin))
        if t.get("short_root"):
            flags.append(flag("short_root", f"{f}: коронково-кореневе співвідношення "
                              f"{uk(t['crown_root_ratio'], 2)} (корінь коротший за коронку)", "attention", f))
        if t.get("bone_loss"):
            flags.append(flag("bone_level", f"{f}: міжзубний гребінь на {uk(t['cej_to_crest_mm'])} мм нижче "
                              "ЕЦМ — можлива втрата кістки", "attention", f, value=t["cej_to_crest_mm"]))
        rf = t.get("root_filling")
        filled = bool(rf and rf.get("kind", "").startswith("root canal"))
        if filled:
            flags.append(flag("root_filling", f"{f}: схоже на пломбування кореневих каналів", "note", f))
        pulp = t.get("pulp")
        if research and pulp is not None and not pulp.get("detected") and not filled:
            flags.append(flag("no_pulp", f"{f}: пульпу не видно — можливі ендолікування, облітерація "
                              "каналу або помилка сегментації; перевірити", "experimental", f))
        if research and t.get("periapical") is not None:
            flags.append(flag("periapical_lucency", f"{f}: темніша зона біля верхівки — перевірити "
                              "(експериментальна ознака)", "experimental", f, **t["periapical"]))
    for p in result.get("pairs", {}).get("root_proximity", []):
        a, b = p["pair"]
        if p.get("suspicion") == POSSIBLE_CONTACT:
            flags.append(flag("root_possible_contact", f"{a}/{b}: відстань між коренями не визначено (нижче межі "
                              "роздільності) — можливий контакт; перевірити на зрізах", "attention", a,
                              pair=p["pair"]))
        elif p.get("proximity") in ("attention", "critical"):
            crit = p["proximity"] == "critical"
            flags.append(flag("root_proximity", f"{a}/{b}: корені {'дуже ' if crit else ''}близько "
                              f"({uk(p['min_root_distance_mm'])} мм) — не зближувати їх під час лікування",
                              "attention", a, pair=p["pair"], level=p["proximity"]))
    high = [p for p in result.get("pairs", {}).get("interdental", []) if p.get("papilla_risk") == "high"]
    if high:
        flags.append(flag("black_triangle", "Ризик «чорного трикутника»: "
                          + ", ".join(f"{p['pair'][0]}/{p['pair'][1]} ({uk(p['contact_to_crest_mm'])} мм)"
                                      for p in high), "note", pairs=[p["pair"] for p in high]))
    checks = (result.get("qa") or {}).get("numbering_checks") or []
    if checks:
        from ..postprocess import numbering_check_text

        flags.append(flag("numbering_check", "Перевірка нумерації: " + "; ".join(numbering_check_text(c, "uk")
                                                                               for c in checks)
                          + " — номери може бути переплутано або зображення віддзеркалено; перевірити (ці зуби — "
                          "«обмежено»)", "attention", checks=checks))
    # a structure the segmentation did not find: the distances of its side's teeth are not assessed (P1-05, H01) -
    # one flag per structure and side, so that no relation in the report reads as "no proximity"
    missing: dict[str, list[int]] = {}
    sc = result.get("structures", {}).get("sinus_canal", {})
    er = result.get("structures", {}).get("eruption", {})
    for f, r in [*sc.items(), *((f, e["canal"]) for f, e in er.items() if e.get("canal"))]:
        for why in (r.get("not_assessed") or {}).get("relation", []):
            if why.startswith("not_found:"):
                missing.setdefault(why.split(":", 1)[1], []).append(int(f))
    sites: dict[str, list[int]] = {}       # implant sites too (review of stages 2-3 of the audit, S5)
    for e in result.get("structures", {}).get("implant_sites") or []:
        for key in ("crest_to_canal_mm", "crest_to_sinus_floor_mm"):
            for why in (e.get("not_assessed") or {}).get(key, []):
                if why.startswith("not_found:"):
                    sites.setdefault(why.split(":", 1)[1], []).append(int(e["fdi"]))
    names = {"canal_right": "канал нижньої щелепи справа", "canal_left": "канал нижньої щелепи зліва",
             "sinus_right": "пазуху справа", "sinus_left": "пазуху зліва"}
    for what in sorted(set(missing) | set(sites)):
        fdis, at = sorted(set(missing.get(what, []))), sorted(set(sites.get(what, [])))
        parts = (["коренів " + ", ".join(str(x) for x in fdis)] if fdis else []) + \
            (["ділянок імплантації " + ", ".join(str(x) for x in at)] if at else [])
        flags.append(flag("structure_not_found", f"{names.get(what, what)} не знайдено в сегментації — відстань "
                          + " і ".join(parts) + " до неї не оцінено; перевірити на зрізах",
                          "attention", structure=what, teeth=fdis, sites=at))
    for f, r in result.get("structures", {}).get("sinus_canal", {}).items():
        what = "пазухою" if r["structure"] == "sinus" else "каналом нижньощелепного нерва"
        if r.get("suspicion") == POSSIBLE_CONTACT:
            flags.append(flag(f"{r['structure']}_possible_contact", f"{f}: відстань кореня до структури не "
                              f"визначено (нижче межі роздільності) — можливий контакт із {what}; перевірити",
                              "attention", int(f)))
        elif r.get("relation") == "contact":
            flags.append(flag(f"{r['structure']}_contact", f"{f}: контакт кореня з {what}", "attention", int(f)))
    for f, e in result.get("structures", {}).get("eruption", {}).items():
        if e.get("status"):
            txt = f"{f}: нижче оклюзійної площини на {uk(e.get('tip_below_plane_mm'))} мм"
            if e.get("winter"):
                txt += f"; положення {WINTER_UK.get(e['winter'], e['winter'])}"
            if e.get("pell_gregory_depth"):
                txt += f", глибина {e['pell_gregory_depth']} за Pell–Gregory"
            canal = e.get("canal") or {}
            if canal.get("suspicion") == POSSIBLE_CONTACT or canal.get("relation") == "contact":
                txt += "; можливий контакт коренів із каналом"
            flags.append(flag("unerupted", txt, "attention", int(f)))
    inv = result.get("inventory", {})
    if inv.get("missing"):
        flags.append(flag("missing", "Відсутні зуби: " + ", ".join(str(f) for f in inv["missing"]),
                          "note"))
    for s in result.get("structures", {}).get("implant_sites", []):
        if s.get("status") == "site" and s.get("available_length_mm") is not None:
            flags.append(flag("implant_site", f"Ділянка {s['fdi']}: доступна довжина імпланта "
                              f"{uk(s['available_length_mm'])} мм (обмеження — "
                              f"{LIMIT_UK.get(s['limited_by'], s['limited_by'])}, запас {uk(s['safety_margin_mm'])} "
                              f"мм), ширина гребеня — {uk((s.get('ridge_width_mm') or {}).get('3'))} мм",
                              "note", s["fdi"]))
    aw = result.get("structures", {}).get("airway")
    if aw and aw.get("small_mcsa"):
        flags.append(flag("airway", f"Найменша площа перерізу глотки {aw['min_area_mm2']:.0f} мм² "
                          "(залежить від положення голови й фази дихання)", "note"))
    order = {"attention": 0, "note": 1, "experimental": 2}  # numeric: the severities' order
    flags.sort(key=lambda x: (order.get(x["severity"], 3), x.get("fdi", 0)))
    return flags


WINTER_UK = {"vertical": "вертикальне", "mesioangular": "мезіоангулярне", "horizontal": "горизонтальне",
             "distoangular": "дистоангулярне", "inverted / bucco-lingual": "інвертоване"}
LIMIT_UK = {"canal": "канал", "sinus floor": "дно пазухи", "end of bone": "межа кістки"}


def uk(x, nd: int = 1) -> str:
    """Number with a decimal comma (Ukrainian)."""
    if x is None:
        return "—"
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    return f"{float(x):.{nd}f}".replace(".", ",")
