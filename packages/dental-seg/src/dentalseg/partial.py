"""Partial-scan cues from the mesh (stage 4, D-69).

A crop cuts through crowns, while a full intraoral scan's open boundary runs along the gingiva: the length of the
open boundary that runs through a tooth's label, relative to the tooth's size, says how much of it was cut away.
A one-side scan has its teeth on one side of the arch. These cues are measured here and recorded with every
prediction of the benchmark and the edge-case suite; whether they mark a scan partial is decided by thresholds
calibrated on full and cropped training scans (``partial-cues``). None are set until then, so the pipeline's
partial flag is still the U-shape cue alone.
"""

from __future__ import annotations

import numpy as np

# Calibrated thresholds, set by a decision once the calibration on training scans exists (D-69). None: the cues are
# recorded but never mark a scan partial.
PARTIAL_CUE_THRESHOLDS: dict | None = None


def _is_tooth(c: int) -> bool:
    return c // 10 in (1, 2, 3, 4) and 1 <= c % 10 <= 8


def boundary_edges(F) -> np.ndarray:
    """The edges used by exactly one face (the open boundary), as sorted vertex pairs."""
    F = np.asarray(F, dtype=np.int64)
    if len(F) == 0:
        return np.zeros((0, 2), dtype=np.int64)
    E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    n = int(E.max()) + 1
    key, counts = np.unique(E[:, 0] * n + E[:, 1], return_counts=True)
    k = key[counts == 1]
    return np.stack([k // n, k % n], axis=1)


def partial_cues(V, F, labels, Vc=None) -> dict:
    """The cues of one scan with per-vertex FDI codes (0 gingiva; other codes than permanent teeth are ignored).

    - ``cut``: for each tooth, the length of open boundary between two vertices of that tooth (mm) over the square
      root of the tooth's area (faces with all three vertices on it); ``cut_max`` its largest value (0: no tooth on
      the boundary), ``cut_teeth`` the teeth with a cut.
    - ``side_fdi``: teeth on the right (quadrants 1, 4) and on the left (2, 3) by their codes, smaller first.
    - ``side_geom`` (with canonical coordinates ``Vc``): teeth with their centroid at x < 0 and x > 0, smaller first.
    """
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    lab = np.asarray(labels, dtype=np.int64)
    codes = [int(c) for c in np.unique(lab) if _is_tooth(int(c))]
    fl = lab[F] if len(F) else np.zeros((0, 3), dtype=np.int64)
    same = (fl[:, 0] == fl[:, 1]) & (fl[:, 1] == fl[:, 2])
    a = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) if len(F) else []
    B = boundary_edges(F)
    bl = lab[B] if len(B) else np.zeros((0, 2), dtype=np.int64)
    blen = np.linalg.norm(V[B[:, 0]] - V[B[:, 1]], axis=1) if len(B) else np.zeros(0)
    on = bl[:, 0] == bl[:, 1]
    cut = {}
    for c in codes:
        area = float(np.sum(a[same & (fl[:, 0] == c)])) if len(F) else 0.0
        length = float(blen[on & (bl[:, 0] == c)].sum())
        if length > 0 and area > 0:
            cut[c] = float(length / np.sqrt(area))
    right = sum(1 for c in codes if c // 10 in (1, 4))
    out = {"n_teeth": len(codes), "cut_max": round(float(max(cut.values(), default=0.0)), 4),
           "cut_teeth": {str(c): round(r, 4) for c, r in sorted(cut.items())},
           "boundary_mm": round(float(blen.sum()), 2),
           "boundary_tooth_mm": round(float(blen[on & np.isin(bl[:, 0], codes)].sum()), 2) if len(B) else 0.0,
           "side_fdi": sorted([right, len(codes) - right])}
    if Vc is not None and codes:
        Vc = np.asarray(Vc, dtype=np.float64)
        cx = [float(Vc[lab == c, 0].mean()) for c in codes]
        neg = sum(1 for x in cx if x < 0)
        out["side_geom"] = sorted([neg, len(cx) - neg])
    return out


def cue_partial(cues: dict | None, thresholds: dict | None = None) -> tuple[bool, str]:
    """Whether calibrated cues mark the scan partial, and why. Without thresholds (the default until the
    calibration, D-69) never."""
    th = PARTIAL_CUE_THRESHOLDS if thresholds is None else thresholds
    if not th or not cues:
        return False, ""
    if "cut_max" in th and cues.get("cut_max", 0.0) >= th["cut_max"]:
        teeth = ", ".join(c for c, r in cues.get("cut_teeth", {}).items() if r >= th["cut_max"])
        return True, f"the open boundary of the mesh runs through tooth {teeth} (cut away)"
    if "side_min" in th:
        side = cues.get("side_geom") or cues.get("side_fdi") or [0, 0]
        if side[0] <= th["side_min"] and side[1] >= th.get("side_other_min", 1):
            return True, f"teeth on one side only ({side[0]} against {side[1]})"
    return False, ""


CALIBRATION_FIELDS = ["name", "jaw", "variant", "faces", "u_shape", "n_teeth", "cut_max", "cut_teeth", "boundary_mm",
                      "boundary_tooth_mm", "side_fdi_min", "side_fdi_max", "side_geom_min", "side_geom_max", "error"]


def calibration_rows(scan, crops: bool = True) -> list[dict]:
    """The cues of one training scan with its ground truth, whole and cropped as EC-18 crops the test scans
    (``edgesuite.gen_crop``: one side with the incisors, the anterior segment, the distal quarter cut off). The frame
    and the U-shape cue are estimated on each mesh itself, as the pipeline does. What the thresholds of D-69 are
    calibrated on; numbers and Teeth3DS+ names only."""
    from alignerseg.canonical import estimate_frame

    from .edgesuite import gen_crop
    from .units import detect_units

    def one(variant, V, F, gt):
        row = {"name": scan.name, "jaw": scan.jaw, "variant": variant, "faces": int(len(F))}
        try:
            c = partial_cues(V, F, gt, estimate_frame(V, F).apply(V))
            row.update(u_shape=int(bool(detect_units(V).full_arch_like)), n_teeth=c["n_teeth"],
                       cut_max=c["cut_max"], cut_teeth=" ".join(f"{k}:{v}" for k, v in c["cut_teeth"].items()),
                       boundary_mm=c["boundary_mm"], boundary_tooth_mm=c["boundary_tooth_mm"],
                       side_fdi_min=c["side_fdi"][0], side_fdi_max=c["side_fdi"][1],
                       side_geom_min=(c.get("side_geom") or ["", ""])[0],
                       side_geom_max=(c.get("side_geom") or ["", ""])[1])
        except Exception as exc:  # noqa: BLE001 - one bad mesh never stops the calibration
            row["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
        return row

    rows = [one("full", scan.V, scan.F, scan.gt)]
    if crops:
        rows += [one(case.info.get("crop", "crop"), case.V, case.F, case.gt) for case in gen_crop(scan)]
    return rows


def calibration_summary(rows: list[dict]) -> str:
    """Markdown: per variant, how many meshes and the distribution of ``cut_max`` and of the smaller side; and for a
    few candidate levels of ``cut_max``, how often it fires on full scans and on each kind of crop. Candidates for
    the user's choice, not a threshold (D-69)."""
    ok = [r for r in rows if not r.get("error")]
    variants = sorted({r["variant"] for r in ok}, key=lambda v: (v != "full", v))
    L = ["# Partial-scan cues on training scans (D-69)", "",
         f"{len(rows)} meshes, {len(rows) - len(ok)} failed.", "",
         "| variant | n | not U-shaped | cut_max p50 | p90 | p99 | max | one side (geom) ≤ 1 |", "|---|---|---|---|---|---|---|---|"]
    for v in variants:
        rs = [r for r in ok if r["variant"] == v]
        cm = np.array([float(r["cut_max"]) for r in rs])
        sg = [r["side_geom_min"] for r in rs if r.get("side_geom_min") not in ("", None)]
        L.append(f"| {v} | {len(rs)} | {sum(1 for r in rs if not int(r['u_shape']))} | "
                 + " | ".join(f"{np.percentile(cm, q):.3f}" for q in (50, 90, 99)) + f" | {cm.max():.3f} | "
                 + f"{sum(1 for s in sg if int(s) <= 1)} |")
    full = [float(r["cut_max"]) for r in ok if r["variant"] == "full"]
    crop = [float(r["cut_max"]) for r in ok if r["variant"] != "full" and float(r["cut_max"]) > 0]
    levels = {0.0} | {round(float(np.percentile(full, q)), 3) for q in (90, 95, 99, 99.5, 100)} if full else set()
    if full and crop:                       # where the crops lie too, so that the table shows the trade-off
        levels |= {round(float(np.percentile(crop, q)), 3) for q in (10, 25, 50)}
    levels = sorted(levels)
    if levels:
        L += ["", "Fires at cut_max ≥ level (full scans: false alarms; crops: caught), together with \"not U-shaped\":",
              "", "| level | " + " | ".join(variants) + " |", "|---|" + "---|" * len(variants)]
        for lv in levels:
            cells = []
            for v in variants:
                rs = [r for r in ok if r["variant"] == v]
                hit = sum(1 for r in rs if float(r["cut_max"]) >= lv and float(r["cut_max"]) > 0 or not int(r["u_shape"]))
                cells.append(f"{hit} / {len(rs)}")
            L.append(f"| {lv:.3f} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"
