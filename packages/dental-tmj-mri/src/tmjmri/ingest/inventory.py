"""`tmjmri inventory`: scan a folder of DICOM files and describe every series without PHI."""

from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import secrets
from collections import defaultdict
from pathlib import Path
from typing import Any

from .. import __version__
from . import classify as C
from . import laterality as L
from . import tokens as T
from .dicomio import FileHeader, iter_candidate_files, read_header
from .gates import joint_availability, series_gates

SCHEMA_VERSION = "0.3.0"   # 0.3.0: mm_scale per series (H5; decision 2026-11-06, item 1)


def make_ref(prefix: str, value: str, salt: str) -> str:
    return f"{prefix}_{hashlib.sha256((salt + '|' + value).encode('utf-8')).hexdigest()[:12]}"


def _stack_groups(headers: list[FileHeader]) -> list[tuple[str | None, list[FileHeader]]]:
    """Split one series into stacks by echo time and Dixon component.

    A dual-echo TSE (e.g. PD TE 17 ms + T2 TE 102 ms, the Validation Project protocol) or a
    Dixon series (water / fat / in / opposed phase) holds several image sets in one series;
    each is classified on its own. Enhanced MR objects with per-frame echo times are not split
    yet (known limitation).
    """
    groups: dict[tuple, list[FileHeader]] = defaultdict(list)
    for h in headers:
        toks = T.tokenize(h.series_description)
        te = None if h.te is None else int(round(h.te))
        groups[(te, C.dixon_component(h.image_type, toks))].append(h)
    if len(groups) <= 1:
        return [(None, headers)]
    out = []
    for (te, dixon), hs in sorted(groups.items(), key=lambda kv: (kv[0][0] is None, kv[0][0] or 0, kv[0][1] or "")):
        parts = ([f"te{te}"] if te is not None else []) + ([f"dixon_{dixon}"] if dixon else [])
        out.append(("_".join(parts) or "stack", hs))
    return out


def _series_record(key: tuple, headers: list[FileHeader], salt: str, stack_key: str | None = None) -> dict[str, Any]:
    headers = sorted(headers, key=lambda h: (h.instance_number is None, h.instance_number or 0, str(h.path)))
    h0 = headers[0]
    frames = [f for h in headers for f in h.frames]
    toks = T.tokenize(h0.series_description, h0.protocol_name, h0.sequence_name, h0.pulse_sequence_name)
    vendor = C.normalize_vendor(h0.manufacturer)
    field_T, field_ok, field_flags = C.field_info(h0.field_strength)
    seq = C.classify_sequence(h0, toks)
    fs = C.classify_fat_suppression(h0, toks, seq["class"])
    plane = C.classify_plane(frames)
    loc, loc_ev = C.is_localizer(h0, toks, plane["label"], len(frames))
    geom = C.geometry(frames, h0)
    failed, flags = series_gates(geom, seq, plane, field_flags, vendor)

    # side evidence available at series level
    strong: list[tuple[str, str]] = []
    tag = L.tag_side(h0.laterality)
    if tag:
        strong.append((tag, "tag"))
    desc_side, _ = T.side_from_tokens(toks)
    if desc_side:
        strong.append((desc_side, "description"))
    centers = [C.frame_center(f) for f in frames]
    with_center = [i for i, c in enumerate(centers) if c is not None]    # indices of xs into frames
    xs = [float(centers[i][0]) for i in with_center]
    extents = [e for e in (C.frame_x_extent(f) for f in frames) if e is not None]
    x_extent = (min(e[0] for e in extents), max(e[1] for e in extents)) if extents else None
    subseries: list[dict[str, Any]] = []
    split = L.split_by_gap(xs, min_size=2) if not loc else None
    if split:
        for idx, side in ((split[0], "R"), (split[1], "L")):  # larger x = patient left
            pts = [centers[with_center[i]] for i in idx]
            mean = [round(float(sum(p[k] for p in pts) / len(pts)), 2) for k in range(3)]
            subseries.append({"side": side, "n_slices": len(idx), "center_lps_mm": mean})
        strong.append(("bilateral", "geometry_relative"))

    mouth_state, mouth_ev = T.mouth_from_tokens(toks)
    mouth = {"state": mouth_state or "unknown",
             "method": "description_tokens" if mouth_state else "none",
             "evidence": mouth_ev,
             "confidence": "high" if mouth_state else "low"}

    # Repeated slice positions: pseudo-dynamic / cine (few positions, many frames) or a repeat.
    n_pos = geom["n_slices"]
    extra_confirm: list[str] = []
    if not loc and plane["label"] != "mixed" and n_pos and len(frames) > n_pos:
        flags = sorted(set(flags + ["repeated_positions"]))
        # ours (ADR-0004): <= 3 positions repeated >= 2 times looks like a pseudo-dynamic series
        if n_pos <= 3 and len(frames) >= 2 * n_pos:
            if mouth["state"] == "unknown":
                mouth = {"state": "cine", "method": "repeated_positions",
                         "evidence": [f"frames={len(frames)}", f"positions={n_pos}"], "confidence": "low"}
            extra_confirm.append("dynamic_series")
        else:
            extra_confirm.append("repeated_acquisition")

    study_uid, series_uid = key
    base = series_uid or f"{study_uid}|{h0.series_number}|{h0.series_description}"
    return {
        "_internal": {"headers": headers, "strong_side": strong, "xs": xs, "x_extent": x_extent,
                      "acq_key": h0.acquisition_key, "series_uid": series_uid, "study_uid": study_uid,
                      "age": h0.patient_age_years},
        "series_ref": make_ref("se", base + (f"|{stack_key}" if stack_key else ""), salt),
        "parent_series_ref": make_ref("se", base, salt) if stack_key else None,
        "stack_key": stack_key,
        "series_number": h0.series_number,
        # Never the description itself: free text may hold a name or a date (PS3.15 Clean
        # Descriptors is the data owner's job, and can fail). Only vocabulary tokens are kept.
        "description_tokens": T.recognised_tokens(toks),
        "sop_class": C.sop_kind(h0),
        "n_files": len(headers),
        "n_frames": len(frames),
        "scanner": {"vendor": vendor, "manufacturer_raw": h0.manufacturer, "model": h0.model,
                    "field_T": field_T, "field_validated": field_ok},
        "image_type": list(h0.image_type),
        "is_localizer": loc,
        "is_derived": "DERIVED" in h0.image_type,
        "acquisition_order": None,
        "acquisition_type": (h0.mr_acquisition_type.upper() if h0.mr_acquisition_type
                             and h0.mr_acquisition_type.upper() in ("2D", "3D") else None),
        "sequence": seq,
        "fat_suppression": fs,
        "plane": plane,
        "side": {"value": "unknown", "method": "none", "evidence": [], "conflict": False},
        "mouth": mouth,
        "geometry": geom,
        "mm_scale": C.mm_scale(headers, frames, stacks=[[with_center[k] for k in part] for part in split]
                               if split else None),
        "subseries": subseries,
        "qc": {"gates_failed": failed, "flags": flags + (["localizer"] if loc else [])},
        "needs_confirmation": extra_confirm,
        "_loc_ev": loc_ev,
    }


def _relative_split(items: list[dict[str, Any]], relative: dict[str, str]) -> dict[str, float]:
    """Larger x = patient left. Returns the mean x of each side's group (reference centres)."""
    split = L.split_by_gap([r["geometry"]["center_lps_mm"][0] for r in items])
    refs: dict[str, float] = {}
    if split:
        for idx, side in ((split[0], "R"), (split[1], "L")):
            xs = [items[i]["geometry"]["center_lps_mm"][0] for i in idx]
            for i in idx:
                relative[items[i]["series_ref"]] = side
            refs[side] = sum(xs) / len(xs)
    return refs


def _assign_sides(records: list[dict[str, Any]]) -> None:
    """Relative geometry across the study, then resolve every series.

    Sagittal series are compared with each other (each slab sits over one joint). A coronal
    series is NOT put into that comparison: its slices are perpendicular to the left-right
    axis, so one image can contain both joints. It is placed against the sagittal reference
    centres instead: covering both centres -> usable for both joints (flag
    `both_joints_in_plane`); otherwise the nearer joint, if clearly nearer.
    """
    joint_series = [r for r in records if not r["is_localizer"] and not r["subseries"]
                    and r["plane"]["label"] not in ("axial", "oblique_axial", "mixed", "unknown")
                    and r["geometry"]["center_lps_mm"] is not None]
    sag = [r for r in joint_series if r["plane"]["label"] in ("sagittal", "oblique_sagittal")]
    other = [r for r in joint_series if r["plane"]["label"] not in ("sagittal", "oblique_sagittal")]
    relative: dict[str, str] = {}
    refs = _relative_split(sag, relative)
    for r in records:  # slabs of bilateral sagittal series are references too
        for ss in r["subseries"]:
            if ss["side"] in ("R", "L") and ss["side"] not in refs:
                refs[ss["side"]] = ss["center_lps_mm"][0]
    if len(refs) == 2 and refs["R"] < refs["L"]:
        for r in other:
            ext = r["_internal"]["x_extent"]
            if ext and ext[0] <= refs["R"] and ext[1] >= refs["L"]:
                r["qc"]["flags"] = sorted(set(r["qc"]["flags"] + ["both_joints_in_plane"]))
                if not r["_internal"]["strong_side"]:   # tag/description name a side: keep it
                    relative[r["series_ref"]] = "bilateral"
                continue
            x = r["geometry"]["center_lps_mm"][0]
            d_right, d_left = abs(x - refs["R"]), abs(x - refs["L"])
            if abs(d_right - d_left) >= L.BILATERAL_GAP_MM / 2:
                relative[r["series_ref"]] = "R" if d_right < d_left else "L"
    else:
        _relative_split(other, relative)   # no sagittal reference: coronal series among themselves
    for r in records:
        cands = list(r["_internal"]["strong_side"])
        if r["series_ref"] in relative:
            cands.append((relative[r["series_ref"]], "geometry_relative"))
        center = r["geometry"]["center_lps_mm"]
        weak_side = L.absolute_side(center[0]) if center and not r["subseries"] else None
        weak = (weak_side, "geometry_absolute") if weak_side else None
        r["side"] = L.resolve(cands, weak)
        if r["is_localizer"] or r["plane"]["label"] in ("axial", "oblique_axial", "mixed"):
            continue
        if r["side"]["conflict"]:
            r["needs_confirmation"].append("side_conflict")
        elif r["side"]["method"] == "geometry_absolute":
            r["needs_confirmation"].append("side_from_absolute_position")
        elif r["side"]["value"] == "unknown":
            r["needs_confirmation"].append("side_unknown")


def _order_and_mouth(records: list[dict[str, Any]]) -> None:
    keyed = sorted(records, key=lambda r: (r["_internal"]["acq_key"] is None, r["_internal"]["acq_key"] or 0.0,
                                           r["series_number"] if r["series_number"] is not None else 10 ** 9))
    have_time = any(r["_internal"]["acq_key"] is not None for r in records)
    have_number = any(r["series_number"] is not None for r in records)
    if have_time or have_number:
        for rank, r in enumerate(keyed, start=1):
            r["acquisition_order"] = rank
    # mouth-state fallback: within (side, sequence class) on sagittal joint series with all states
    # unknown, the earliest is "closed" and the latest "open" (low confidence, needs confirmation).
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        if r["is_localizer"] or r["plane"]["label"] not in ("sagittal", "oblique_sagittal"):
            continue
        groups[(r["side"]["value"], r["sequence"]["class"])].append(r)
    for (side, _cls), items in groups.items():
        if side not in ("R", "L", "bilateral"):
            continue  # never pair series across an unresolved side
        if len(items) < 2 or any(i["mouth"]["state"] != "unknown" for i in items):
            continue
        if any(i["acquisition_order"] is None for i in items):
            continue
        items.sort(key=lambda i: i["acquisition_order"])
        for item, state in ((items[0], "closed"), (items[-1], "open")):
            item["mouth"] = {"state": state, "method": "acquisition_order",
                             "evidence": [f"acquisition_order:{item['acquisition_order']}"], "confidence": "low"}
    for r in records:
        if r["is_localizer"] or r["plane"]["label"] not in ("sagittal", "oblique_sagittal"):
            continue
        if r["mouth"]["method"] == "acquisition_order":
            r["needs_confirmation"].append("mouth_state_inferred_from_order")
        elif r["mouth"]["state"] == "unknown":
            r["needs_confirmation"].append("mouth_state_unknown")


def _study_summary(study_uid: str, records: list[dict[str, Any]], salt: str) -> dict[str, Any]:
    _assign_sides(records)
    _order_and_mouth(records)
    for r in records:
        if r["sequence"]["agreement"] == "conflict":
            r["needs_confirmation"].append("sequence_class_conflict")
        r["needs_confirmation"] = sorted(set(r["needs_confirmation"]))
    joints = [joint_availability(side, records) for side in ("R", "L")]
    joints = [j for j in joints if j["series"]["present"]]
    conflict = any(r["side"]["conflict"] for r in records)
    sides_found = {j["side"] for j in joints}
    notes = []
    if conflict:
        notes.append("side_conflict_blocks_report")
    if len(sides_found) < 2:
        notes.append("single_joint_or_side_unresolved")
    disc_ok = [j for j in joints if j["gates"]["disc_closed"]["status"] == "ok"]
    if not disc_ok:
        quality = {"status": "nondiagnostic", "reasons": ["no_joint_with_closed_pd_t1_sagittal"]}
    elif all(all(g["status"] == "ok" for k, g in j["gates"].items() if k not in ("osseous", "translation"))
             for j in joints) and len(joints) == 2:
        quality = {"status": "diagnostic", "reasons": []}
    else:
        # one "gate:reason" pair per code; a nested code ("series_gate:x") keeps a dot instead
        reasons = sorted({f"{j['side'].lower()}_{k}:{r.replace(':', '.')}" for j in joints
                          for k, g in j["gates"].items()
                          if g["status"] != "ok" and k not in ("osseous", "translation") for r in g["reasons"]})
        quality = {"status": "limited", "reasons": reasons or ["single_joint"]}
    scanners = {(r["scanner"]["vendor"], r["scanner"]["model"], r["scanner"]["field_T"]) for r in records
                if r["sop_class"] in ("mr", "enhanced_mr")}
    first = next((r for r in records if r["sop_class"] in ("mr", "enhanced_mr")), records[0])
    ood = set()
    if len(scanners) > 1:
        ood.add("multiple_scanners_in_study")
    for r in records:
        ood.update(f for f in r["qc"]["flags"] if f in ("field_strength_unvalidated", "vendor_unvalidated",
                                                         "field_strength_unknown"))
    ages = [r["_internal"]["age"] for r in records if r["_internal"]["age"] is not None]
    # Section 4.14: under 18 -> paediatric mode; no age -> unknown (never assumed adult).
    pediatric = "unknown" if not ages else ("yes" if ages[0] < 18 else "no")
    needs = sorted({f"{r['series_ref']}:{n}" for r in records for n in r["needs_confirmation"]})
    return {
        "study_ref": make_ref("st", study_uid, salt),
        "scanner": dict(first["scanner"]),
        "patient_age_years": round(ages[0], 1) if ages else None,
        "pediatric_mode": pediatric,
        "series": records,
        "joints": joints,
        "laterality": {"conflict": conflict, "blocks_report": conflict, "notes": notes},
        "quality": quality,
        "ood_flags": sorted(ood),
        "needs_confirmation": needs,
    }


def build_inventory(root: str | Path, salt: str | None = None) -> tuple[dict[str, Any], list[dict[str, str]]]:
    root = Path(root)
    salt = salt or secrets.token_hex(16)
    groups: dict[tuple, list[FileHeader]] = defaultdict(list)
    scanned = dicom = skipped = n_err = 0
    errors: list[dict[str, str]] = []
    private: list[dict[str, str]] = []
    for path in iter_candidate_files(root):
        scanned += 1
        try:
            h = read_header(path)
        except Exception as exc:  # pragma: no cover - defensive; message has no path
            n_err += 1
            if len(errors) < 50:
                errors.append({"ref": make_ref("fi", str(path.relative_to(root)), salt), "error": type(exc).__name__})
            continue
        if h is None:
            skipped += 1
            continue
        dicom += 1
        study = h.study_uid or "no_study_uid"
        series = h.series_uid or f"{study}|{h.series_number}|{h.series_description}"
        groups[(study, series)].append(h)

    by_study: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for key, headers in sorted(groups.items(), key=lambda kv: kv[0]):
        for stack_key, stack_headers in _stack_groups(headers):
            rec = _series_record(key, stack_headers, salt, stack_key)
            by_study[key[0]].append(rec)
            private.append({"ref": rec["series_ref"], "kind": "series" if not stack_key else f"stack:{stack_key}",
                            "uid": key[1], "first_file": str(stack_headers[0].path.relative_to(root)),
                            "files": [str(h.path.relative_to(root)) for h in stack_headers]})

    studies = []
    for study_uid, records in sorted(by_study.items()):
        st = _study_summary(study_uid, records, salt)
        private.append({"ref": st["study_ref"], "kind": "study", "uid": study_uid, "first_file": ""})
        for r in records:
            r.pop("_internal", None)
            loc_ev = r.pop("_loc_ev", [])
            if r["is_localizer"]:
                r["sequence"]["evidence"] = r["sequence"]["evidence"] + [f"localizer:{e}" for e in loc_ev]
            if not r["subseries"]:
                r.pop("subseries")
        studies.append(st)

    doc = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "software": {"name": "dental-tmj-mri", "version": __version__},
        "files": {"scanned": scanned, "dicom": dicom, "skipped": skipped, "errors": n_err},
        "studies": studies,
        "errors": errors,
    }
    return doc, private


def write_private_map(rows: list[dict[str, str]], path: str | Path, salt_note: str = "") -> None:
    """Identifiers (UIDs, relative paths). Keep on the clinic machine; never upload or commit."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["ref", "kind", "uid", "first_file"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
