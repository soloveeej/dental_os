"""Result contract: JSON Schema validation plus the cross-reference rules JSON Schema cannot express.

`validate_result` is what the service runs before it stores a result (and what the contract tests use).
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

SIDE_DEPENDENT_VIEWS = {"eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile", "eo_smile_closeup",
                        "io_frontal_occlusion", "io_frontal_open", "io_buccal", "io_occlusal", "io_overjet"}
TYPED = "doctor_typed"
Q5_MAX_DAYS = 30   # the doctor's decision Q5 (30.10.2026): L1 only when scan and photos are at most 30 days apart
SUMMARY_DECIMALS = {"mm": 1, "deg": 1, "ratio": 2}   # as report.summary writes numbers
INTERVAL = re.compile(r"\((?:\u2212|-)?\d+(?:\.\d+)?[\u2013\u2026](?:\u2212|-)?\d+(?:\.\d+)?\)")


def _magnitude(value: float, unit: str) -> str:
    return f"{abs(value):.{SUMMARY_DECIMALS.get(unit, 2)}f}"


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
    overrides = {o["override_id"]: o for o in doc["doctor_review"]["overrides"]}

    for i in doc["images"]:
        pr = i["parity"]
        if pr["value"] != "undetermined" and "doctor" not in pr["evidence"]:
            if pr["confidence"] < pr.get("threshold", 0.98):
                problems.append(f"{i['image_id']}: parity decided below its threshold")
            if set(pr["evidence"]) <= {"uploader_prior"}:
                problems.append(f"{i['image_id']}: parity decided on the uploader prior alone")
    gap_images = {s["ref"] for c in doc["contradictions"] if c["code"] == "PHOTO_SCAN_DATE_GAP"
                  for s in c["sources"] if s.get("kind") == "photo"}
    for c in doc["calibrations"]:
        if c["kind"] == "stl_tooth_scale" and c["status"] == "ok":
            problems += _q5_problems(c, gap_images)
        if c["status"] == "ok" and c.get("failure_reasons"):
            problems.append(f"{c['calibration_id']}: ok with failure reasons {c['failure_reasons']}")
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
        problems += _typed_value_problems(p, overrides, doc["summary"]["sentences"])
    for pi in doc["planner_inputs"]:
        p = params.get(pi["parameter_id"])
        if p is None:
            problems.append(f"{pi['key']}: unknown parameter")
            continue
        for field in ("value", "unit", "calibration_id", "fdi", "side_dependent"):
            if pi[field] != p.get(field, False if field == "side_dependent" else None):
                problems.append(f"{pi['key']}: {field} differs from {p['parameter_id']}")
        if pi.get("value_source", "computed") != p.get("value_source", "computed"):
            problems.append(f"{pi['key']}: value_source differs from {p['parameter_id']}")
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


def _q5_problems(c: dict[str, Any], gap_images: set[str]) -> list[str]:
    """An L1 scale (`stl_tooth_scale`) is `ok` only when the Q5 condition holds (audit P1-02): photo and scan are
    dated (days from the patient's anchor) and at most 30 days apart, or one of them is undated and the doctor
    confirmed one time point; never on an image with a PHOTO_SCAN_DATE_GAP contradiction."""
    cid, q5 = c["calibration_id"], (c.get("reference") or {}).get("q5")
    if q5 is None:
        return [f"{cid}: L1 ok without the record of its Q5 condition"]
    out = []
    limit = q5["max_date_gap_days"]
    if limit > Q5_MAX_DAYS:
        out.append(f"{cid}: Q5 date limit {limit} days exceeds {Q5_MAX_DAYS}")
    if q5["photo_day"] is None or q5["scan_day"] is None:
        if not q5["same_timepoint_by_doctor"]:
            out.append(f"{cid}: L1 ok for an undated photo or scan the doctor did not confirm as one time point")
    elif abs(q5["photo_day"] - q5["scan_day"]) > min(limit, Q5_MAX_DAYS):
        out.append(f"{cid}: L1 ok with photo and scan {abs(q5['photo_day'] - q5['scan_day'])} days apart (Q5)")
    if c["image_id"] in gap_images:
        out.append(f"{cid}: L1 ok on an image with a photo-scan date gap (Q5)")
    return out


def _typed_value_problems(p: dict[str, Any], overrides: dict[str, Any], sentences: list[dict[str, Any]]) -> list[str]:
    """A value the doctor typed (audit P0-01): it is the value of its override, in the override's unit, and every
    text about the parameter states that number without an interval (the side is checked by `check_texts`)."""
    pid = p["parameter_id"]
    typed = p.get("value_source") == TYPED
    if p.get("overridden_by") and not typed:
        return [f"{pid}: overridden value not marked as typed by the doctor"]
    if not typed:
        return []
    ov = overrides.get(p.get("overridden_by"))
    if ov is None or ov["target"]["kind"] != "parameter" or ov["target"]["ref"] != pid:
        return [f"{pid}: typed value without its override in the review record"]
    out = []
    if ov["new_value"] != p["value"] or ov.get("unit") not in (None, p["unit"]):
        out.append(f"{pid}: typed value or unit differs from its override {ov['override_id']}")
    if p["unit"] != "category" and isinstance(p["value"], (int, float)) and not isinstance(p["value"], bool):
        number = _magnitude(p["value"], p["unit"])
        texts = [s["text"] for s in sentences if s["parameter_ids"] == [pid]] + [p.get("display_text") or ""]
        if any(number not in text or INTERVAL.search(text) for text in texts):
            out.append(f"{pid}: a text does not state the typed value {number} (or adds an interval)")
    return out


def validate_result(doc: dict[str, Any], cfg: Any = None) -> list[str]:
    """Schema errors first; the reference rules run only on a schema-valid document. With the configuration
    (`core.config.Config`) the texts are also held to the numbers (`report.summary.check_texts`)."""
    errs = schema_errors(doc)
    if errs:
        return errs
    problems = check_references(doc)
    if cfg is not None:
        from .report.summary import check_texts

        problems += check_texts(doc, cfg)
    return problems
