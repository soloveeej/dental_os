"""Quality gates (prompt section 6; answers 2026-10-29, multivendor table).

A failed gate never produces a guess: the dependent output becomes not_assessable with the
gate's reason code.
"""

from __future__ import annotations

from typing import Any

# Limits from the answers of 2026-10-29 ("Ворота якості").
MAX_INPLANE_PIXEL_MM = 0.7
MAX_SLICE_THICKNESS_MM = 3.5
MIN_SLICES = 3
# Cloud policy (answers, question 4): series with a large FOV may show the face -> deface or
# keep local. 200 mm is an engineering heuristic for "more than a TMJ field of view".
LARGE_FOV_MM = 200.0

DISC_SEQUENCES = ("PD", "T1")          # Mallya et al. 2022: PD or T1, closed and open mouth
EFFUSION_SEQUENCES = ("T2",)           # T2 or T2 FS, closed mouth (Ahmad et al. 2009 protocol)


def series_gates(geom: dict[str, Any], seq: dict[str, Any], plane: dict[str, Any],
                 field_flags: list[str], vendor: str) -> tuple[list[str], list[str]]:
    failed: list[str] = []
    flags: list[str] = list(field_flags)
    ps = geom.get("pixel_spacing_mm")
    if ps is None:
        failed.append("pixel_spacing_missing")
    elif max(ps) > MAX_INPLANE_PIXEL_MM:
        failed.append("inplane_pixel_gt_0_7mm")
    st = geom.get("slice_thickness_mm")
    if st is not None and st > MAX_SLICE_THICKNESS_MM:
        failed.append("slice_thickness_gt_3_5mm")
    if geom.get("n_slices", 0) < MIN_SLICES:
        failed.append("fewer_than_3_slices")
    fov = geom.get("fov_mm")
    if fov and max(fov) > LARGE_FOV_MM:
        flags.append("large_fov_face_risk")
    if seq["agreement"] == "conflict":
        flags.append("sequence_class_conflict")
    if vendor in ("other", "unknown"):
        flags.append("vendor_unvalidated")
    if plane["label"] == "oblique_ambiguous":
        flags.append("plane_obliquity_gt_35deg")
    return sorted(set(failed)), sorted(set(flags))


def _gate(ok: bool, reasons_if_not: list[str], limited: list[str] | None = None) -> dict[str, Any]:
    if not ok:
        return {"status": "not_assessable", "reasons": reasons_if_not}
    if limited:
        return {"status": "limited", "reasons": limited}
    return {"status": "ok", "reasons": []}


def joint_availability(side: str, series: list[dict[str, Any]]) -> dict[str, Any]:
    """Which usable series exist for one joint and which outputs they allow."""

    def side_slices_ok(s: dict) -> bool:
        # A bilateral series must have >= MIN_SLICES on THIS joint, not in total (answers:
        # "fewer than 3 slices through the condyle"; the condyle itself is found in stage (а)).
        return all(ss["n_slices"] >= MIN_SLICES for ss in s.get("subseries", []) if ss["side"] == side)

    def usable(s: dict) -> bool:
        return (not s["is_localizer"] and not s["qc"]["gates_failed"] and s["sop_class"] in ("mr", "enhanced_mr")
                and s["sequence"]["agreement"] != "conflict" and s["fat_suppression"]["dixon_component"] != "fat"
                and side_slices_ok(s))

    def on_side(s: dict) -> bool:
        if s["side"]["value"] == side:
            return True
        if s["side"]["value"] != "bilateral":
            return False
        if s.get("subseries"):
            return any(ss["side"] == side for ss in s["subseries"])
        return "both_joints_in_plane" in s["qc"]["flags"]   # e.g. one coronal image showing both joints

    present = [s for s in series if on_side(s) and not s["is_localizer"] and s["sop_class"] in ("mr", "enhanced_mr")]
    mine = [s for s in present if usable(s)]
    sag = [s for s in mine if s["plane"]["label"] in ("sagittal", "oblique_sagittal")]
    cor = [s for s in mine if s["plane"]["label"] in ("coronal", "oblique_coronal")]
    failed_codes = sorted({f"series_gate:{c}" for s in present for c in s["qc"]["gates_failed"]}
                          | {"series_gate:fewer_than_3_slices_on_this_joint" for s in present if not side_slices_ok(s)})

    def refs(items, cond) -> list[str]:
        return [s["series_ref"] for s in items if cond(s)]

    closed = lambda s: s["mouth"]["state"] == "closed"  # noqa: E731
    cls = lambda s: s["sequence"]["class"]  # noqa: E731
    fs = lambda s: s["fat_suppression"]["value"] is True  # noqa: E731
    groups = {
        "closed_sag_pd_t1": refs(sag, lambda s: closed(s) and cls(s) in DISC_SEQUENCES),
        "closed_sag_t2": refs(sag, lambda s: closed(s) and cls(s) in EFFUSION_SEQUENCES),
        "closed_fluid_fs": refs(mine, lambda s: closed(s) and ((cls(s) == "T2" and fs(s)) or cls(s) == "STIR")),
        "closed_t1_or_pd": refs(mine, lambda s: closed(s) and cls(s) in DISC_SEQUENCES),
        "open_sag": refs(sag, lambda s: s["mouth"]["state"] == "open" and cls(s) in ("PD", "T1", "T2", "GRE")),
        "closed_cor": refs(cor, closed),
        "cine": refs(mine, lambda s: s["mouth"]["state"] == "cine"),
        "mouth_unknown_sag": refs(sag, lambda s: s["mouth"]["state"] == "unknown"),
        "present": refs(present, lambda s: True),
        "failed_gates": refs(present, lambda s: bool(s["qc"]["gates_failed"]) or not side_slices_ok(s)),
    }
    open_confident = [s for s in sag if s["series_ref"] in groups["open_sag"] and s["mouth"]["method"] == "description_tokens"]
    disc_ok = bool(groups["closed_sag_pd_t1"])
    gates = {
        "disc_closed": _gate(disc_ok, ["no_closed_pd_or_t1_sagittal"] + failed_codes),
        "reduction": _gate(disc_ok and bool(groups["open_sag"]),
                           ["no_open_mouth_sagittal"] if disc_ok else ["no_closed_pd_or_t1_sagittal"],
                           None if open_confident else ["mouth_state_inferred_from_order"]),
        "translation": _gate(bool(groups["open_sag"]), ["no_open_mouth_sagittal"],
                             ["eminence_in_fov_not_checked"]),
        "direction_ml": _gate(bool(groups["closed_cor"]), ["no_coronal"]),
        "effusion": _gate(bool(groups["closed_sag_t2"]), ["no_t2_closed"]),
        "marrow": _gate(bool(groups["closed_fluid_fs"]) and bool(groups["closed_t1_or_pd"]),
                        ["no_fluid_sensitive_fs_or_no_t1_pd"]),
        "osseous": _gate(disc_ok, ["no_closed_pd_or_t1_sagittal"], ["mri_screening_only"]),
    }
    return {"side": side, "series": groups, "gates": gates}
