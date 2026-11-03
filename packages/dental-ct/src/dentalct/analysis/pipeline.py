"""analyze_case: segmentation + volume -> all measurements, flags and the planner export."""

from __future__ import annotations

import time

import numpy as np
import SimpleITK as sitk

from .. import labels as L
from . import bone as B
from . import findings as FD
from . import structures as S
from . import teeth as T
from .context import Case
from .frame import build_frames, frame_for


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return obj.round(4).tolist()
    if isinstance(obj, (np.floating,)):
        return None if not np.isfinite(obj) else round(float(obj), 4)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def analyze_case(image: sitk.Image, labels: sitk.Image, case_id: str = "case",
                 options: dict | None = None, log=print) -> dict:
    opt = {"bone_profile": True, "experimental": True, "canal_margin_mm": 2.0,
           "sinus_margin_mm": 1.0}
    opt.update(options or {})
    t0 = time.time()
    case = Case(image, labels, case_id)
    unnumbered = [v for v in L.UNNUMBERED_TEETH if v in case.present]
    if unnumbered:
        log("[analyze] unnumbered teeth in the label map: run post-processing or fusion first; "
            "they are left out of per-tooth measurements")
    log(f"[analyze] {case_id}: {len(case.teeth)} teeth, grid {list(image.GetSize())}, "
        f"spacing {image.GetSpacing()[0]:.2f} mm")

    # 1) raw tooth geometry and the reference frames
    geo = {}
    for f in case.teeth:
        g = T.raw_geometry(case, f)
        if g is not None:
            geo[f] = g
    frames = build_frames(geo)

    # 2) restorations first (a crowned tooth has no enamel to find the CEJ)
    rest = FD.restorations(case, {})
    crowned = {c["on_tooth"] for c in rest["crowns"] if c.get("on_tooth")}
    crowned |= {f for c in rest["bridges"] for f in c.get("abutments", [])}

    # 3) per-tooth measurements
    teeth: dict[int, dict] = {}
    for f, g in geo.items():
        fr = frame_for(frames, f)
        teeth[f] = T.measure_tooth(case, g, fr, restored=f in crowned)
    t1 = time.time()
    log(f"[analyze] teeth measured in {t1 - t0:.0f} s")

    # 4) bone around each erupted tooth
    for f, t in teeth.items():
        fr = frame_for(frames, f)
        if fr is None or t.get("_crest_t") is None:
            continue
        if (t.get("tip_to_occlusal_plane_mm") or 0.0) < -4.0:
            t["bone_note"] = "below the occlusal plane: bone envelope not measured"
            continue
        if opt["bone_profile"]:
            t["bone"] = B.analyse_bone(case, t, fr)
    t2 = time.time()
    log(f"[analyze] bone measured in {t2 - t1:.0f} s")

    # 5) neighbouring teeth
    pairs = T.neighbour_pairs(list(teeth))
    prox, par, inter = [], [], {}
    for a, b in pairs:
        fr = frame_for(frames, a)
        r = T.root_proximity(case, teeth[a], teeth[b])
        if r:
            prox.append(r)
        if fr is not None:
            par.append(T.parallelism(teeth[a], teeth[b], fr))
            d = B.interdental(case, teeth[a], teeth[b], fr)
            if d:
                inter[f"{a}-{b}"] = d

    # 6) structures and sites
    structures = {
        "sinus_canal": S.sinus_and_canal(case, teeth),
        "eruption": S.eruption_status(case, teeth, frames),
        "implant_sites": S.implant_sites(case, teeth, frames, canal_margin=opt["canal_margin_mm"],
                                         sinus_margin=opt["sinus_margin_mm"]),
        "tad_sites": S.tad_sites(case, teeth, pairs, inter),
        "transverse": S.transverse(case, teeth, frames),
        "airway": S.airway(case, frames),
    }

    # 7) findings
    thr = max(case.grey.get("tooth_p95", 2000.0) + 400.0, 2500.0)
    for f, t in teeth.items():
        rf = FD.root_filling(case, t, thr)
        if rf:
            t["root_filling"] = rf
        if case.has_pulp_labels:
            t["pulp"] = FD.pulp_info(case, t)
        if opt["experimental"] and (t.get("tip_to_occlusal_plane_mm") or 0) > -4.0:
            pa = FD.periapical_lucency(case, t)
            if pa:
                t["periapical"] = pa
    result = {
        "case_id": case_id,
        "grid": {"size_xyz": list(image.GetSize()), "spacing_mm": list(image.GetSpacing())},
        "frames": {k: (v.as_dict() if hasattr(v, "as_dict") else v) for k, v in frames.items()},
        "teeth": teeth,
        "pairs": {"root_proximity": prox, "parallelism": par, "interdental": list(inter.values())},
        "structures": structures,
        "restorations": rest,
        "inventory": FD.inventory(case, teeth),
        "label_schema": "v2" if L.has_v2_classes(case.raw_lbl) else "v1",
        "grey_levels": case.grey,
        "options": opt,
    }
    result["flags"] = FD.collect_flags(result)
    result["seconds"] = round(time.time() - t0, 1)
    log(f"[analyze] done in {result['seconds']} s: {len(result['flags'])} flags")
    result["_case"] = case
    result["_frames"] = frames
    return result


def planner_export(result: dict) -> dict:
    """What the aligner planner needs per tooth (CBCT LPS mm; fusion.py adds the scan frame)."""
    out = {"coordinate_system": "CBCT, LPS millimetres", "case_id": result["case_id"],
           "frames": result["frames"], "teeth": {}}
    for f, t in result["teeth"].items():
        b = t.get("bone", {})
        out["teeth"][str(f)] = {
            "axis": t.get("axis"), "apex": t.get("apex"), "apices": t.get("apices"),
            "crown_tip": t.get("crown_tip"), "cej": (t.get("cej") or {}).get("point"),
            "crest": (t.get("crest") or {}).get("point"),
            "center_of_resistance": t.get("center_of_resistance"),
            "root_length_mm": t.get("root_length_mm"), "n_roots": t.get("n_roots"),
            "angulation_deg": t.get("angulation_deg"), "inclination_deg": t.get("inclination_deg"),
            "envelope_mm": b.get("envelope"),
        }
    return out


def to_json(result: dict) -> dict:
    return _jsonable(result)
