"""Result contract: JSON Schema validation plus the cross-reference rules JSON Schema cannot express.

`validate_result` is what the service runs before it stores a result (and what the contract tests use).
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

SIDE_DEPENDENT_VIEWS = {"eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile", "eo_smile_closeup",
                        "io_frontal_occlusion", "io_frontal_open", "io_buccal", "io_occlusal", "io_overjet"}


def schema_path() -> Path:
    env = os.environ.get("PHOTOANALYSIS_SCHEMAS")
    if env:
        return Path(env) / "photo-analysis-result.schema.json"
    for parent in Path(__file__).resolve().parents:
        p = parent / "schemas" / "photo-analysis-result.schema.json"
        if p.exists():
            return p
    raise FileNotFoundError("schemas/photo-analysis-result.schema.json not found")


@lru_cache(maxsize=1)
def validator() -> Draft202012Validator:
    schema = json.loads(schema_path().read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def schema_errors(doc: dict[str, Any]) -> list[str]:
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in validator().iter_errors(doc)]


def check_references(doc):
    """Cross-reference rules; returns a list of problems (empty = ok)."""
    problems = []
    images = {i["image_id"]: i for i in doc["images"]}
    landmarks = {i["image_id"]: {l["name"] for l in i["landmarks"]} for i in doc["images"]}
    segments = {(i["image_id"], s["segment_id"]) for i in doc["images"] for s in i["segments"]}
    cals = {c["calibration_id"]: c for c in doc["calibrations"]}
    params = {p["parameter_id"]: p for p in doc["parameters"]}
    overlays = {o["overlay_id"] for o in doc.get("overlays", [])}

    for i in doc["images"]:
        pr = i["parity"]
        if pr["value"] != "undetermined" and "doctor" not in pr["evidence"]:
            if pr["confidence"] < pr.get("threshold", 0.98):
                problems.append(f"{i['image_id']}: parity decided below its threshold")
            if set(pr["evidence"]) <= {"uploader_prior"}:
                problems.append(f"{i['image_id']}: parity decided on the uploader prior alone")
    for c in doc["calibrations"]:
        src = c.get("reference", {}).get("source_calibration_id")
        if src and (src not in cals or cals[src]["kind"] == "scale_transfer"):
            problems.append(f"{c['calibration_id']}: bad source calibration")
        for name in c.get("reference", {}).get("width_landmarks", []):
            if name not in landmarks.get(c["image_id"], set()):
                problems.append(f"{c['calibration_id']}: width landmark {name} missing")
    for p in doc["parameters"]:
        if not set(p["source_image_ids"]) <= set(images):
            problems.append(f"{p['parameter_id']}: unknown source image")
        if p["calibration_id"] and p["calibration_id"] not in cals:
            problems.append(f"{p['parameter_id']}: unknown calibration")
        for lm in p["evidence"]["landmarks"]:
            if lm["name"] not in landmarks.get(lm["image_id"], set()):
                problems.append(f"{p['parameter_id']}: evidence landmark {lm} missing")
        for s in p["evidence"]["segments"]:
            if (s["image_id"], s["segment_id"]) not in segments:
                problems.append(f"{p['parameter_id']}: evidence segment {s} missing")
    for pi in doc["planner_inputs"]:
        p = params.get(pi["parameter_id"])
        if p is None:
            problems.append(f"{pi['key']}: unknown parameter")
            continue
        for field in ("value", "unit", "calibration_id", "fdi", "side_dependent"):
            if pi[field] != p.get(field, False if field == "side_dependent" else None):
                problems.append(f"{pi['key']}: {field} differs from {p['parameter_id']}")
        if pi["calibration_id"] and pi["calibration_id"] not in cals:
            problems.append(f"{pi['key']}: unknown calibration {pi['calibration_id']}")
        if pi["usable"]:
            if pi["calibration_id"] and cals.get(pi["calibration_id"], {}).get("status") != "ok":
                problems.append(f"{pi['key']}: usable with a calibration that is not ok")
            if p["status"] != "determined":
                problems.append(f"{pi['key']}: usable from an undetermined parameter")
            if p["reliability_class"] != "reliable" and pi["role"] != "info":
                problems.append(f"{pi['key']}: indicative value used as {pi['role']}")
            if p["norm_range"] and not p["norm_range"]["verified"] and pi["role"] == "target":
                problems.append(f"{pi['key']}: target from an unverified norm")
            if pi["side_dependent"]:
                for iid in p["source_image_ids"]:
                    if images[iid]["view_type"] in SIDE_DEPENDENT_VIEWS and images[iid]["parity"]["value"] == "undetermined":
                        problems.append(f"{pi['key']}: side-dependent input from {iid} with undetermined parity")
    for c in doc["contradictions"]:
        for s in c["sources"]:
            if s.get("calibration_id") and s["calibration_id"] not in cals:
                problems.append(f"{c['contradiction_id']}: unknown calibration")
    for s in doc["summary"]["sentences"]:
        if not (set(s["parameter_ids"]) <= set(params) and set(s["image_ids"]) <= set(images) and set(s.get("overlay_ids", [])) <= overlays):
            problems.append(f"summary sentence points at unknown evidence: {s['text'][:40]}")
    if doc["summary"]["text"] != " ".join(s["text"] for s in doc["summary"]["sentences"]):
        problems.append("summary text differs from its sentences")
    return problems


def validate_result(doc: dict[str, Any]) -> list[str]:
    """Schema errors first; the reference rules run only on a schema-valid document."""
    errs = schema_errors(doc)
    return errs if errs else check_references(doc)
