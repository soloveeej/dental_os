"""Build the three phase-2 JSON Schemas (draft 2020-12) from code, so that repetitive if/then rules stay consistent.

Usage: python3 -I make_schemas.py <p2 dir> <p1 dir>
Writes <p2>/schemas/ct_result.v3.schema.json, planner_export.v2.schema.json, run_manifest.v1.schema.json.
"""
import importlib.util
import json
import sys
from pathlib import Path

P2, P1 = Path(sys.argv[1]), Path(sys.argv[2])


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REASONS = load(P2 / "reasons.py", "reasons").REASONS
ROWS = load(P1 / "coverage_rows.py", "coverage_rows").ROWS
CF = ["id", "section", "item", "specialties", "json_field", "metric", "hazards", "status", "tier", "confidence",
      "source", "note"]
rows = [dict(zip(CF, t)) for t in ROWS]
SUSPECT_ONLY = sorted(r["id"] for r in rows if r["id"].startswith("F") and r["confidence"] == "підозрює")
BASE = "https://dental-ct.local/schema/"
CT = "ct_result.v3.schema.json"
FIXED = [k for k in REASONS if not k.endswith(":")]
PREFIX = [k[:-1] for k in REASONS if k.endswith(":")]
REASON_RE = "^(" + "|".join(FIXED) + ")$|^(" + "|".join(PREFIX) + "):[A-Za-z0-9_.\\-]+$"
PERMANENT = [q * 10 + i for q in (1, 2, 3, 4) for i in range(1, 9)]
MANDATORY_QA = ["QA01", "QA02", "QA03", "QA04", "QA05", "QA07", "QA08", "QA09", "QA10", "QA11", "QA12", "QA14",
                "QA15", "QA16", "QA17", "QA18"]
FDI_TOKEN = "(^|[-_:])[1-8][1-8]([-_:]|$)"   # a tooth number hidden in an id or key
NUM = {"type": "number"}
NULL = {"type": "null"}

# --- label codes of the v0/v3 FDI-coded mask (labels.py of v0): teeth = FDI, pulp = 100 + FDI
PRIMARY = [q * 10 + i for q in (5, 6, 7, 8) for i in range(1, 6)]
TOOTH_CODES = PERMANENT + PRIMARY
PULP_CODES = [100 + c for c in TOOTH_CODES]
SIDELESS_CLASSES = [1, 2, 7, 8, 9, 10, 90, 91, 92, 101, 102, 105]   # mandible, maxilla, pharynx, bridge, crown, implant,
# unnumbered upper/lower teeth, canal with undetermined side, nasopalatine canal, mental foramen, lingual canal
SIDE_TOKEN = "(^|[^a-z])(left|right)([^a-z]|$)"
# --- under the block (rule 3.6) and with unconfirmed orientation ids are generated without tooth numbers (S17)
BLOCK_REF = "([mfl]-[a-z]{1,2}[0-9]{2,3}-n[0-9]{4}|seg:[a-z_]+|frame:(upper|lower))"
BLOCK_ID = {p: f"^{p}-[a-z]{{1,2}}[0-9]{{2,3}}-n[0-9]{{4}}$" for p in "mfl"}
WORD = "^[a-z_]+$"
LEVEL_WORD = "^[a-z_]+(-[0-9]{1,2}(\\.[0-9])?mm)?$"
# --- draft of measurements.yaml / findings.yaml / thresholds.yaml for the Tier 1 rows (phase 5 generates these from YAML)
ROW_UNITS = {"M01": ["mm"], "M02": ["mm"], "M03": ["mm"], "M05": ["mm"], "M06": ["mm"], "M08": ["mm"], "M10": ["mm"],
             "M11": ["mm"], "M14": ["mm"], "M19": ["mm", "deg"], "M22": ["ratio"], "M27": ["mm", "ratio"], "M28": ["deg"],
             "M29": ["deg"], "M30": ["mm"], "M31": ["mm"], "M32": ["mm"], "M33": ["mm"], "M35": ["mm"], "M41": ["mm"],
             "M42": ["mm", "deg"], "M51": ["mm"], "M52": ["pct"], "M56": ["mm"], "M63": ["mm3"], "M70": ["deg"],
             "M71": ["mm"], "M72": ["mm"], "M75": ["mm"], "M77": ["mm"], "M80": ["mm"], "M84": ["mm3"], "M85": ["mm2"],
             "M86": ["mm"], "M114": ["count"], "M115": ["grey_norm"], "M116": ["ratio"]}
SIGNED_ROWS = ["M19", "M28", "M29", "M42", "M70", "M71"]          # angles and relative depths may be negative
VERDICT_PARAMS = {"M30": ["thin_bone_flag_mm"], "M32": ["root_proximity_attention_mm", "root_proximity_critical_mm"],
                  "M33": ["tad_min_space_mm"], "M51": ["bone_loss_flag_mm"], "M56": ["black_triangle_risk_mm"],
                  "M70": ["winter_class_deg"], "M71": ["pell_gregory_depth_mm"], "M116": ["pell_gregory_ramus"],
                  "M72": ["canal_contact_mm", "canal_close_mm"], "M80": ["sinus_contact_mm", "sinus_close_mm"],
                  "M10": ["implant_canal_margin_mm", "implant_sinus_margin_mm"], "M85": ["airway_mcsa_flag_mm2"],
                  "F02": ["impacted_depth_mm"], "F08": ["dehiscence_cej_margin_mm"], "F09": ["fenestration_min_mm"],
                  "F10": ["canal_contact_mm"], "F11": ["sinus_contact_mm"], "F21": ["airway_mcsa_flag_mm2"]}
FINDING_BASIS = {"F01": "model", "F05": "model", "F06": "model", "F02": "measurement_rule", "F08": "measurement_rule",
                 "F09": "measurement_rule", "F10": "measurement_rule", "F11": "measurement_rule", "F21": "measurement_rule"}
PARAM_KINDS = {p: "verdict" for ps in VERDICT_PARAMS.values() for p in ps}
PARAM_KINDS.update({"envelope_margin_mm": "verdict", "cres_root_fraction_single_root": "model",
                    "cres_root_fraction_multi_root": "model", "resolution_limit_mm": "protective",
                    "metal_threshold": "protective", "adult_age_years": "protective", "min_teeth_plane": "protective",
                    "low_confidence_threshold": "protective", "qa09_task_table": "protective",
                    "bone_levels_mm": "technical", "crest_contact_tolerance_mm": "technical",
                    "bone_map_levels_mm": "technical", "fusion_crown_margin_mm": "technical"})
PROTECTIVE_REQUIRED = ["resolution_limit_mm", "metal_threshold", "adult_age_years", "min_teeth_plane"]
LEN_ROWS = ["M03", "M05", "M06", "M08", "M14", "M30", "M31", "M32", "M33", "M56", "M72", "M75", "M80"]   # R-MEAS-02
FLOOR_ROWS = [r for r in LEN_ROWS if r != "M31"]   # M31 is a room value derived from M30 (S24)
RESOLUTION_FLOOR_MM = 0.6   # Rédua 2020 (phase 1, section 7, item 11): the floor of the start resolution limit
QA_ALWAYS = [q for q in ["QA01", "QA02", "QA03", "QA04", "QA05", "QA07", "QA08", "QA09", "QA10", "QA11", "QA12", "QA14",
                          "QA15", "QA16", "QA17", "QA18"] if q not in ("QA08", "QA09")]
OOD_KINDS = ["device", "voxel", "age", "edentulous", "metal", "modality"]
QA_DETAIL_KEYS = ["missing_slices", "duplicate_slices", "spacing_mm", "slice_thickness_mm", "spacing_between_slices_mm",
                  "anisotropy", "oblique_deg", "bits_stored", "rescale_slope", "rescale_intercept", "inverted_monochrome1",
                  "metal_voxels", "metal_fraction", "affected_teeth_count", "affected_sites_count", "truncated_count",
                  "fov_x_mm", "fov_y_mm", "fov_z_mm", "voxel_mm", "task_fov_ok", "task_voxel_ok", "teeth_count",
                  "primary_teeth_suspected", "age_morphology_mismatch", "orientation_lr_ok", "orientation_si_ok",
                  "orientation_ap_ok", "tags_removed", "burned_in_annotation", "defaced", "ctdi_vol_mgy", "dap_mgycm2",
                  "grey_air", "grey_soft", "grey_bone", "grey_enamel", "profile_match", "modality_signs"]
REVIEWER_ROLES = ["doctor", "radiologist"]
TIER1 = {r["id"] for r in rows if r["tier"] == "1"}
TIER1_M = sorted(i for i in TIER1 if i.startswith("M") and i not in ("M109", "M110", "M111"))  # M109-M111 are properties of
TIER1_F = sorted(i for i in TIER1 if i.startswith("F") and i != "F24")                       # every measurement / the report
TIER1_L = sorted(i for i in TIER1 if i.startswith("L"))
# tooth names spelt out in words also identify a tooth (third check, S17): banned as tokens under the block
TOOTH_WORDS = ("(^|_)(incisors?|canines?|cuspids?|premolars?|bicuspids?|molars?|wisdom|tooth|teeth|first|second|third|one|two|"
               "three|four|five|six|seven|eight|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|twenty|"
               "thirty|forty|fifty|sixty|seventy|eighty)(_|$)")
CATEGORY_ROWS = ["M42", "M114"]          # categories that need no threshold: verdict with param_status not_applicable
FINDING_TYPES = {"F01": ["missing_tooth", "tooth_inventory"], "F02": ["impacted_tooth"],
                 "F05": ["restoration_crown", "restoration_bridge", "implant"], "F06": ["root_filling"],
                 "F08": ["dehiscence"], "F09": ["fenestration"], "F10": ["canal_contact"], "F11": ["sinus_contact"],
                 "F21": ["airway_risk_signs"]}
STUDY_PREFIX = "([A-Z0-9]{8}_cbct[0-9]*|pub:[a-z0-9]+:[A-Za-z0-9_.\\-]+|phantom:[a-z0-9_\\-]+)"
UPPER_TEETH = [q * 10 + i for q in (1, 2) for i in range(1, 9)]
BLOCK_FILE = f"^(fusion/)?{STUDY_PREFIX}_(planner|planner_scan_frame|sr|kos|report_(uk|en))\\.(json|dcm|html|pdf)$"
BLOCK_EVIDENCE = f"^{STUDY_PREFIX}_ev_f-[a-z]{{1,2}}[0-9]{{2,3}}-n[0-9]{{4}}_[1-9]\\.(png|jpg)$"   # <ID>_ev_<finding id>_<k>.png
MASK_NAME = f"^{STUDY_PREFIX}_labels\\.nii\\.gz$"
LOWER_TEETH = [q * 10 + i for q in (3, 4) for i in range(1, 9)]
BLOCK_REASON_RE = ("^(" + "|".join(FIXED) + ")$|^param_pending:[a-z_.]+$|^dependency:" + BLOCK_REF
                   + "$|^no_class:[a-z_]+$|^qa_limited:QA[0-9]{2}$|^ood:[a-z]+$|^plugin_error:[a-z_]+$")


def ref(name, schema=""):
    return {"$ref": f"{schema}#/$defs/{name}"}


def nullable(s):
    return {"oneOf": [s, NULL]}


def contains_reason(code):
    return {"contains": {"const": code}}


def contains_prefix(prefix):
    return {"contains": {"pattern": f"^{prefix}:"}}


def if_status(statuses, then, key="status"):
    return {"if": {"properties": {key: {"enum": statuses}}, "required": [key]}, "then": then}


# =============================================================================== ct_result.v3
D = {}
D["sha256"] = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
D["vec3"] = {"type": "array", "items": NUM, "minItems": 3, "maxItems": 3}
D["pos3"] = {"type": "array", "items": {"type": "number", "exclusiveMinimum": 0}, "minItems": 3, "maxItems": 3}
D["affine"] = {"type": "array", "minItems": 4, "maxItems": 4,
               "prefixItems": [{"type": "array", "items": NUM, "minItems": 4, "maxItems": 4}] * 3
               + [{"const": [0, 0, 0, 1]}], "items": False}
D["row_id"] = {"type": "string", "pattern": "^(QA|[SLMFPRXV])[0-9]{2,3}$"}
D["fdi"] = {"enum": PERMANENT, "description": "v1: permanent teeth only (ISO 3950). Primary 51-85 arrive with their classes (Tier 2)."}
D["study_id"] = {"type": "string",
                 "pattern": "^([A-Z0-9]{8}_cbct[0-9]*|pub:[a-z0-9]+:[A-Za-z0-9_.\\-]+|phantom:[a-z0-9_\\-]+)$",
                 "not": {"anyOf": [{"pattern": "^pub:[a-z0-9]+:[A-Z0-9]{8}(_cbct[0-9]*)?$"},
                                   {"pattern": "^(pub|phantom):(.*:)?[A-Za-z0-9]{8}[-_.]?[Cc][Bb][Cc][Tt][0-9]*$"}]},
                 "description": "Clinic studies: <8-char pseudonym>_<tag> as in the anonymiser's file name "
                                "(Q7K2M9XA_cbct, Q7K2M9XA_cbct2). The pub:/phantom: prefix is a declaration, "
                                "not a safeguard: the 'not' patterns only catch the obvious disguises of a clinic ID; "
                                "the data guard (R-SEC-06, R-ANON-06) checks the allow-list."}
D["patient_pseudo_id"] = {"type": "string", "pattern": "^([A-Z0-9]{8}|pub:[a-z0-9]+:[A-Za-z0-9_.\\-]+|phantom:[a-z0-9_\\-]+)$",
                          "not": {"pattern": "^pub:[a-z0-9]+:[A-Z0-9]{8}(_cbct[0-9]*)?$"}}
D["status"] = {"enum": ["ok", "limited", "not_assessable", "not_requested"]}
D["reason_code"] = {"type": "string", "pattern": REASON_RE}
D["reasons"] = {"type": "array", "items": ref("reason_code"), "uniqueItems": True}
D["status_block"] = {
    "description": "ok: no reason; limited/not_assessable: at least one; not_requested: exactly not_in_request.",
    "type": "object", "required": ["status", "reason"],
    "properties": {"status": ref("status"), "reason": ref("reasons")},
    "allOf": [if_status(["ok"], {"properties": {"reason": {"maxItems": 0}}}),
              if_status(["limited", "not_assessable"], {"properties": {"reason": {"minItems": 1}}}),
              if_status(["not_requested"], {"properties": {"reason": {"const": ["not_in_request"]}}})]}
D["review_item"] = {"type": "object", "additionalProperties": False, "required": ["status"],
                    "properties": {"status": {"enum": ["auto_unreviewed", "reviewed", "corrected", "rejected"]},
                                   "by_role": {"enum": REVIEWER_ROLES + [None]}, "event_id": {"type": ["string", "null"]}},
                    "allOf": [{"description": "A review decision names who made it and the audit-log event (R-REV-03, D21).",
                               "if": {"properties": {"status": {"enum": ["reviewed", "corrected", "rejected"]}}},
                               "then": {"required": ["by_role", "event_id"],
                                        "properties": {"by_role": {"enum": REVIEWER_ROLES}, "event_id": {"type": "string"}}}}]}
D["frame"] = {"type": "object", "additionalProperties": False, "required": ["system", "reference", "affine_ref"],
              "properties": {"system": {"const": "LPS"},
                             "reference": {"enum": ["occlusal_plane", "tooth_local", "jaw_arch", "FH", "NHP",
                                                    "midsagittal", "image"]},
                             "jaw": {"enum": ["upper", "lower"]},
                             "affine_ref": {"const": "#/study/geometry/affine_lps"}}}
D["interval"] = {
    "type": "object", "additionalProperties": False, "required": ["low", "high", "level", "method", "calibration"],
    "properties": {"low": {"type": ["number", "null"]}, "high": {"type": ["number", "null"]}, "level": {"const": 0.95},
                   "method": {"enum": ["conformal", "ensemble", "monte_carlo", "none"]},
                   "calibration": {"enum": ["calibrated", "uncalibrated"]},
                   "low_censored": {"enum": ["below_resolution", None],
                                    "description": "low = null because the lower bound is below the resolution limit (8.2)"}},
    "allOf": [
        {"if": {"properties": {"method": {"const": "none"}}},
         "then": {"properties": {"low": NULL, "high": NULL, "calibration": {"const": "uncalibrated"}}}},
        {"if": {"properties": {"method": {"enum": ["conformal", "ensemble", "monte_carlo"]}}},
         "then": {"properties": {"high": NUM},
                  "anyOf": [{"properties": {"low": NUM}},
                            {"properties": {"low": NULL, "low_censored": {"const": "below_resolution"}},
                             "required": ["low_censored"]}]}},
        {"description": "A censored lower bound is a missing number, never a number (D20, m06).",
         "if": {"properties": {"low_censored": {"const": "below_resolution"}}, "required": ["low_censored"]},
         "then": {"properties": {"low": NULL}}}]}
D["reference_range"] = {"oneOf": [
    {"type": "object", "additionalProperties": False, "required": ["status"],
     "properties": {"status": {"const": "no_reference"}}},
    {"type": "object", "additionalProperties": False,
     "required": ["status", "source", "low", "high", "population", "sex", "age_years_min", "age_years_max"],
     "properties": {"status": {"const": "available"}, "source": {"type": "string",
                                                                  "pattern": "^(REF-[0-9]{2}|C-[0-9]{2}|doi:.+)$"},
                    "low": NUM, "high": NUM, "population": {"type": "string"}, "sex": {"enum": ["F", "M", "any"]},
                    "age_years_min": {"type": ["integer", "null"], "minimum": 0},
                    "age_years_max": {"type": ["integer", "null"], "minimum": 0}}}]}
D["verdict"] = {
    "description": "A class, relation, flag or limit derived from a measurement. Off while its parameter is pending (Q8 a).",
    "type": "object", "additionalProperties": False, "required": ["status", "value", "parameters", "param_status", "reason"],
    "properties": {"status": {"enum": ["enabled", "disabled"]}, "value": {"type": ["string", "null"]},
                   "parameters": {"type": "array", "items": {"type": "string"}},
                   "param_status": {"enum": ["approved", "pending", "not_applicable"]},
                   "reason": ref("reasons")},
    "allOf": [
        {"if": {"properties": {"status": {"const": "disabled"}}},
         "then": {"properties": {"value": NULL, "reason": {"minItems": 1}}}},
        {"if": {"properties": {"status": {"const": "enabled"}}},
         "then": {"properties": {"value": {"type": "string"}, "param_status": {"enum": ["approved", "not_applicable"]},
                                 "reason": {"maxItems": 0}}}},
        {"if": {"properties": {"param_status": {"const": "pending"}}},
         "then": {"properties": {"status": {"const": "disabled"}, "reason": contains_prefix("param_pending")}}},
        {"if": {"properties": {"param_status": {"const": "not_applicable"}}},
         "then": {"properties": {"parameters": {"maxItems": 0}}}},
        {"if": {"properties": {"param_status": {"enum": ["approved", "pending"]}}},
         "then": {"properties": {"parameters": {"minItems": 1}}}}]}
D["target"] = {"type": "object", "additionalProperties": False,
               "properties": {"fdi": ref("fdi"), "pair": {"type": "array", "items": ref("fdi"), "minItems": 2, "maxItems": 2},
                              "side": {"enum": ["buccal", "lingual", "left", "right"]},
                              "surface": {"enum": ["mesial", "distal", "buccal", "lingual"]},
                              "jaw": {"enum": ["upper", "lower"]},
                              "level": {"type": "string"}, "site": {"type": "string"}, "structure": {"type": "string"}}}
MM_UNITS = ["mm", "mm2", "mm3", "cm3"]
D["measurement"] = {
    "type": "object", "additionalProperties": False,
    "required": ["id", "definition_id", "definition_version", "target", "value", "unit", "status", "reason", "interval",
                 "frame", "voxel_mm", "analysis_voxel_mm", "fov_mm", "inputs", "reference", "verdict", "review"],
    "properties": {"id": {"type": "string", "pattern": "^m-[a-z0-9_.\\-]+$"}, "definition_id": ref("row_id"),
                   "definition_version": {"type": "string"}, "target": ref("target"), "value": {"type": ["number", "null"]},
                   "signed": {"type": "boolean", "description": "true only for signed quantities declared in measurements.yaml"},
                   "unit": {"enum": MM_UNITS + ["deg", "ratio", "pct", "count", "grey_norm"]},
                   "status": ref("status"), "reason": ref("reasons"), "interval": nullable(ref("interval")),
                   "frame": ref("frame"), "voxel_mm": ref("pos3"),
                   "analysis_voxel_mm": {"allOf": [ref("pos3")], "description": "grid on which it was measured (after resampling)"},
                   "fov_mm": ref("pos3"), "inputs": {"type": "array", "items": {"type": "string"}},
                   "reference": ref("reference_range"), "verdict": nullable(ref("verdict")), "review": ref("review_item")},
    "allOf": [
        ref("status_block"),
        if_status(["not_assessable", "not_requested"],
                  {"properties": {"value": NULL, "interval": NULL,
                                  "verdict": {"anyOf": [NULL, {"properties": {"status": {"const": "disabled"}}}]}}}),
        if_status(["ok", "limited"], {"properties": {"value": NUM, "interval": ref("interval")}}),
        {"description": "Lengths, areas and volumes are positive; 'below resolution' is not_assessable, never 0 (rule 3.5). "
                        "M31 is the room left after the margin: it may be 0 ('no room'), never negative (S24).",
         "if": {"properties": {"unit": {"enum": MM_UNITS}, "status": {"enum": ["ok", "limited"]},
                               "signed": {"const": False}, "definition_id": {"not": {"const": "M31"}}},
                "required": ["unit", "status", "definition_id"]},
         "then": {"properties": {"value": {"exclusiveMinimum": 0}}}},
        {"if": {"properties": {"definition_id": {"const": "M31"}, "status": {"enum": ["ok", "limited"]}},
                "required": ["definition_id", "status"]},
         "then": {"properties": {"value": {"minimum": 0}}}},
        {"description": "grey_norm is the normalised grey scale, never HU (R-QA-16).",
         "if": {"properties": {"unit": {"const": "grey_norm"}}}, "then": {"properties": {"definition_id": {"const": "M115"}}}},
        {"if": {"properties": {"review": {"properties": {"status": {"const": "rejected"}}}}},
         "then": {"properties": {"status": {"enum": ["limited", "not_assessable"]}, "reason": contains_reason("review_rejected")}}},
        {"description": "ok means both bounds are numbers, in every mode (8.2, m10).",
         "if": {"properties": {"status": {"const": "ok"}}, "required": ["status"]},
         "then": {"properties": {"interval": {"properties": {"low": NUM, "low_censored": {"const": None}}}}}},
        {"description": "A lower bound below the resolution limit makes the value limited with below_resolution (8.2).",
         "if": {"properties": {"interval": {"type": "object", "properties": {"low_censored": {"const": "below_resolution"}},
                                            "required": ["low_censored"]}}, "required": ["interval"]},
         "then": {"properties": {"status": {"const": "limited"}, "reason": contains_reason("below_resolution")}}},
        {"description": "Room for movement (M31) is shown only for a tooth the doctor reviewed (A45, S21).",
         "if": {"properties": {"definition_id": {"const": "M31"}, "status": {"enum": ["ok", "limited"]}}},
         "then": {"properties": {"review": {"properties": {"status": {"enum": ["reviewed", "corrected"]}}}}}}]
    + [{"description": f"{row}: unit from the measurement registry; " + ("may be signed" if row in SIGNED_ROWS else "never signed"),
        "if": {"properties": {"definition_id": {"const": row}}, "required": ["definition_id"]},
        "then": {"properties": dict({"unit": {"enum": units}},
                                    **({} if row in SIGNED_ROWS else {"signed": {"const": False}}))}}
       for row, units in ROW_UNITS.items()]
    + [{"description": "A row with neither thresholds nor categories has no verdict, so no class can appear on it (S21).",
        "if": {"properties": {"definition_id": {"not": {"enum": sorted(set(VERDICT_PARAMS) | set(CATEGORY_ROWS))}}},
               "required": ["definition_id"]},
        "then": {"properties": {"verdict": NULL}}}]
    + [{"description": f"{row} carries a verdict on its thresholds {params} (Q8 a, S21).",
        "if": {"properties": {"definition_id": {"const": row}}, "required": ["definition_id"]},
        "then": {"properties": {"verdict": {"type": "object", "properties": {
            "param_status": {"enum": ["pending", "approved"]},
            "parameters": {"allOf": [{"contains": {"const": p}} for p in params]}}}}}}
       for row, params in VERDICT_PARAMS.items() if row.startswith("M")]}
D["evidence"] = {"type": "object", "additionalProperties": False,
                 "required": ["kind", "file", "sha256", "rl_labels", "scale_bar_mm"],
                 "properties": {"kind": {"enum": ["slice", "panoramic", "cross_section", "render3d"]}, "file": {"type": "string"},
                                "sha256": ref("sha256"), "plane": {"type": "string"}, "rl_labels": {"const": True},
                                "scale_bar_mm": {"type": "number", "exclusiveMinimum": 0}}}
D["probability"] = {"type": "object", "additionalProperties": False, "required": ["value", "calibration", "method"],
                    "properties": {"value": {"type": "number", "minimum": 0, "maximum": 1},
                                   "calibration": {"enum": ["calibrated", "uncalibrated"]},
                                   "method": {"enum": ["temperature_scaling", "isotonic", "conformal_set"]}}}
D["finding"] = {
    "type": "object", "additionalProperties": False,
    "required": ["id", "row_id", "type", "target", "basis", "confidence_level", "severity", "status", "reason", "probability",
                 "verdict", "evidence", "measurements", "recommendation_key", "review"],
    "properties": {"id": {"type": "string", "pattern": "^f-[a-z0-9_.\\-]+$"}, "row_id": ref("row_id"), "type": {"type": "string"},
                   "target": ref("target"), "basis": {"enum": ["measurement_rule", "model"]},
                   "confidence_level": {"enum": ["detects", "suspects", "not_assessed"]},
                   "severity": {"enum": ["critical", "attention", "info", None]}, "status": ref("status"),
                   "reason": ref("reasons"), "probability": nullable(ref("probability")), "verdict": nullable(ref("verdict")),
                   "evidence": {"type": "array", "items": ref("evidence")},
                   "measurements": {"type": "array", "items": {"type": "string", "pattern": "^m-"}},
                   "recommendation_key": {"type": ["string", "null"], "pattern": "^consider_[a-z0-9_]+$"},
                   "review": ref("review_item")},
    "allOf": [
        ref("status_block"),
        if_status(["ok", "limited"], {"properties": {"evidence": {"minItems": 1},
                                                     "severity": {"enum": ["critical", "attention", "info"]},
                                                     "confidence_level": {"enum": ["detects", "suspects"]}}}),
        if_status(["not_assessable", "not_requested"], {"properties": {"severity": NULL,
                                                                       "confidence_level": {"const": "not_assessed"},
                                                                       "probability": NULL}}),
        {"description": "A finding whose verdict is off is not shown as a finding (R-GEN-03).",
         "if": {"properties": {"verdict": {"type": "object", "properties": {"status": {"const": "disabled"}}}},
                "required": ["verdict"]},
         "then": {"properties": {"status": {"const": "not_assessable"}}}},
        {"description": "Rows that phase 1 rates 'suspects' can never be reported as 'detects' (R-PER-02, R-FND-01).",
         "if": {"properties": {"row_id": {"enum": SUSPECT_ONLY}}},
         "then": {"properties": {"confidence_level": {"enum": ["suspects", "not_assessed"]}}}},
        {"if": {"properties": {"basis": {"const": "measurement_rule"}, "status": {"enum": ["ok", "limited"]}}},
         "then": {"properties": {"measurements": {"minItems": 1}}}},
        {"if": {"properties": {"review": {"properties": {"status": {"const": "rejected"}}}}},
         "then": {"properties": {"status": {"enum": ["limited", "not_assessable"]}, "reason": contains_reason("review_rejected")}}}]
    + [{"description": f"{row}: basis is fixed by the findings registry ({basis}), not declared by the producer (S21).",
        "if": {"properties": {"row_id": {"const": row}}, "required": ["row_id"]},
        "then": {"properties": dict({"basis": {"const": basis}}, **({"verdict": NULL} if basis == "model" else {}))}}
       for row, basis in FINDING_BASIS.items()]
    + [{"description": f"{row}: finding types from the findings registry (D38).",
        "if": {"properties": {"row_id": {"const": row}}, "required": ["row_id"]},
        "then": {"properties": {"type": {"enum": types}}}} for row, types in FINDING_TYPES.items()]
    + [{"description": f"{row} carries a verdict on its thresholds {params}; a missing verdict cannot show it (S21).",
        "if": {"properties": {"row_id": {"const": row}}, "required": ["row_id"]},
        "then": {"properties": {"verdict": {"type": "object", "properties": {
            "param_status": {"enum": ["pending", "approved"]},
            "parameters": {"allOf": [{"contains": {"const": p}} for p in params]}}}}}}
       for row, params in VERDICT_PARAMS.items() if row.startswith("F")]}
D["landmark"] = {
    "type": "object", "additionalProperties": False,
    "required": ["id", "row_id", "name", "point_lps", "method", "status", "reason", "sigma_mm", "review"],
    "properties": {"id": {"type": "string", "pattern": "^l-[a-z0-9_.\\-]+$"}, "row_id": ref("row_id"), "name": {"type": "string"},
                   "fdi": ref("fdi"), "surface": {"enum": ["mesial", "distal", "buccal", "lingual"]},
                   "side": {"enum": ["left", "right"]}, "point_lps": nullable(ref("vec3")),
                   "method": {"enum": ["image", "enamel", "scan_margin", "estimated", "model_estimate", "doctor"]},
                   "estimate_rule": {"enum": ["crest_plus_1_5mm", "typical_crown_height"]},
                   "model": {"type": "object", "additionalProperties": False, "required": ["formula_id", "parameters", "param_status"],
                             "properties": {"formula_id": {"type": "string"},
                                            "parameters": {"type": "array", "items": {"type": "string"}},
                                            "param_status": {"enum": ["pending", "approved"]}}},
                   "status": ref("status"), "reason": ref("reasons"),
                   "sigma_mm": {"type": ["number", "null"], "exclusiveMinimum": 0},
                   "sigma_calibration": {"enum": ["calibrated", "uncalibrated", None]},
                   "review": ref("review_item")},
    "allOf": [
        ref("status_block"),
        if_status(["not_assessable", "not_requested"], {"properties": {"point_lps": NULL}}),
        if_status(["ok", "limited"], {"properties": {"point_lps": ref("vec3")}}),
        {"description": "Fallback CEJ (v0 'crest+1.5mm' / 'typical crown height') is never ok (R-LMK-01).",
         "if": {"properties": {"method": {"const": "estimated"}}, "required": ["method"]},
         "then": {"required": ["estimate_rule"], "properties": {"status": {"enum": ["limited", "not_assessable"]},
                                                               "reason": contains_reason("cej_not_found")}}},
        {"description": "CEJ points come only from enamel, the scan margin, the fallback rule or the doctor.",
         "if": {"properties": {"row_id": {"const": "L14"}}},
         "then": {"properties": {"method": {"enum": ["enamel", "scan_margin", "estimated", "doctor"]}}}},
        {"if": {"properties": {"method": {"const": "model_estimate"}}, "required": ["method"]}, "then": {"required": ["model"]}},
        {"if": {"properties": {"model": {"properties": {"param_status": {"const": "pending"}}}}, "required": ["model"]},
         "then": {"properties": {"status": {"enum": ["limited", "not_assessable"]}, "reason": contains_prefix("param_pending")}}},
        {"if": {"properties": {"method": {"const": "doctor"}}, "required": ["method"]},
         "then": {"properties": {"review": {"properties": {"status": {"const": "corrected"}}}}}},
        {"if": {"properties": {"review": {"properties": {"status": {"const": "rejected"}}}}},
         "then": {"properties": {"status": {"enum": ["limited", "not_assessable"]}, "reason": contains_reason("review_rejected")}}},
        {"description": "Bilateral landmarks (Go, Co) always name their side: dental-ceph needs it, and R-QA-04 blocks it (D33).",
         "if": {"properties": {"row_id": {"enum": ["L05", "L07"]}}, "required": ["row_id"]},
         "then": {"required": ["side"]}}]}
D["axis"] = nullable({"type": "object", "additionalProperties": False,
                      "required": ["definition", "from_lps", "to_lps", "direction", "status", "reason",
                                   "angular_uncertainty_deg", "uncertainty_calibration"],
                      "properties": {"definition": {"enum": ["apex_mid_to_coronal_third_centre", "incisal_edge_to_apex"]},
                                     "from_lps": ref("vec3"), "to_lps": ref("vec3"), "direction": ref("vec3"),
                                     "status": {"enum": ["ok", "limited"]}, "reason": ref("reasons"),
                                     "angular_uncertainty_deg": {"type": ["number", "null"], "exclusiveMinimum": 0,
                                                                 "description": "95 % angular radius of the axis direction "
                                                                                "(Monte-Carlo of the landmark sigma, A4)"},
                                     "uncertainty_calibration": {"enum": ["calibrated", "uncalibrated"]}},
                      "allOf": [ref("status_block")]})
D["tooth"] = {
    "type": "object", "additionalProperties": False, "required": ["fdi", "present", "status", "reason", "numbering_source", "review"],
    "properties": {"fdi": ref("fdi"), "present": {"type": "boolean"}, "status": ref("status"), "reason": ref("reasons"),
                   "numbering_source": {"enum": ["cbct", "scan", "doctor"]}, "truncated": {"type": "boolean"},
                   "axes": {"type": "object", "additionalProperties": False, "required": ["anatomic", "ceph"],
                            "properties": {"anatomic": ref("axis"), "ceph": ref("axis")}},
                   "review": ref("review_item")},
    "allOf": [ref("status_block"),
              {"description": "Every present tooth carries both axes (A4: axis_ceph for dental-ceph).",
               "if": {"properties": {"present": {"const": True}}}, "then": {"required": ["axes"]}},
              if_status(["not_assessable", "not_requested"],
                        {"properties": {"axes": {"properties": {"anatomic": NULL, "ceph": NULL}}}}),
              {"if": {"properties": {"review": {"properties": {"status": {"const": "rejected"}}}}},
               "then": {"properties": {"status": {"enum": ["limited", "not_assessable"]},
                                       "reason": contains_reason("review_rejected")}}}]}
D["jaw_frame"] = {
    "type": "object", "additionalProperties": False,
    "required": ["jaw", "status", "reason", "origin_lps", "normal_superior", "left", "posterior", "arch", "teeth_used", "plane_rms_mm"],
    "properties": {"jaw": {"enum": ["upper", "lower"]}, "status": ref("status"), "reason": ref("reasons"),
                   "origin_lps": nullable(ref("vec3")), "normal_superior": nullable(ref("vec3")), "left": nullable(ref("vec3")),
                   "posterior": nullable(ref("vec3")),
                   "arch": nullable({"type": "object", "additionalProperties": False, "required": ["model", "coefficients"],
                                     "properties": {"model": {"const": "parabola_v0"},
                                                    "coefficients": {"type": "array", "items": NUM}}}),
                   "teeth_used": {"type": "array", "items": ref("fdi")}, "plane_rms_mm": {"type": ["number", "null"], "minimum": 0}},
    "allOf": [ref("status_block"),
              if_status(["not_assessable", "not_requested"],
                        {"properties": {"origin_lps": NULL, "normal_superior": NULL, "left": NULL, "posterior": NULL,
                                        "arch": NULL, "teeth_used": {"maxItems": 0}, "plane_rms_mm": NULL}}),
              if_status(["ok", "limited"], {"properties": {"origin_lps": ref("vec3"), "normal_superior": ref("vec3"),
                                                           "left": ref("vec3"), "posterior": ref("vec3"),
                                                           "teeth_used": {"minItems": 3}}}),
              {"description": "Start value of min_teeth_plane: at least 3 teeth and both sides of the arch (8.3, D31).",
               "if": {"properties": {"status": {"enum": ["ok", "limited"]}, "jaw": {"const": "upper"}}, "required": ["status", "jaw"]},
               "then": {"properties": {"teeth_used": {"items": {"enum": UPPER_TEETH},
                                                      "allOf": [{"contains": {"enum": list(range(11, 19))}},
                                                                {"contains": {"enum": list(range(21, 29))}}]}}}},
              {"if": {"properties": {"status": {"enum": ["ok", "limited"]}, "jaw": {"const": "lower"}}, "required": ["status", "jaw"]},
               "then": {"properties": {"teeth_used": {"items": {"enum": LOWER_TEETH},
                                                      "allOf": [{"contains": {"enum": list(range(31, 39))}},
                                                                {"contains": {"enum": list(range(41, 49))}}]}}}}]}
D["not_assessed_item"] = {"type": "object", "additionalProperties": False, "required": ["item_key", "reason"],
                          "properties": {"item_key": {"type": "string"}, "row_id": ref("row_id"),
                                         "reason": {"allOf": [ref("reasons")], "minItems": 1}}}
D["qa_check"] = {"type": "object", "additionalProperties": False, "required": ["id", "status", "reason"],
                 "properties": {"id": ref("row_id"), "status": ref("status"), "reason": ref("reasons"),
                                "details": {"type": "object", "propertyNames": {"enum": QA_DETAIL_KEYS},
                                            "additionalProperties": {"type": ["number", "integer", "boolean", "null"]},
                                            "description": "Named numbers and flags only (keys from qa.yaml): no free text, "
                                                           "no lists, so neither PHI nor tooth numbers can land here (D26, S17)."}},
                 "allOf": [ref("status_block")]}
D["parameter_state"] = {"type": "object", "additionalProperties": False, "required": ["kind", "status", "approved_by", "approved_at"],
                        "properties": {"kind": {"enum": ["verdict", "protective", "model", "technical"]},
                                       "status": {"enum": ["pending", "approved"]},
                                       "approved_by": {"type": ["string", "null"]},
                                       "approved_at": {"type": ["string", "null"], "format": "date-time"}},
                        "allOf": [{"if": {"properties": {"status": {"const": "approved"}}},
                                   "then": {"properties": {"approved_by": {"type": "string", "minLength": 1}, "approved_at": {"type": "string"}}}},
                                  {"if": {"properties": {"status": {"const": "pending"}}},
                                   "then": {"properties": {"approved_by": NULL, "approved_at": NULL}}}]}
D["study"] = {
    "type": "object", "additionalProperties": False,
    "required": ["study_id", "patient_pseudo_id", "input_sha256", "modality", "device", "geometry", "demographics",
                 "days_from_anchor", "indication", "history"],
    "properties": {
        "study_id": ref("study_id"), "patient_pseudo_id": ref("patient_pseudo_id"), "input_sha256": ref("sha256"),
        "modality": {"enum": ["CBCT", "MDCT", "unknown"]},
        "modality_evidence": {"type": "array", "items": {"enum": ["modality_tag", "manufacturer_model", "ctdi", "gantry_geometry",
                                                                  "fov_shape", "device_profile"]}},
        "device": {"type": "object", "additionalProperties": False, "required": ["manufacturer", "model"],
                   "properties": {"manufacturer": {"type": ["string", "null"]}, "model": {"type": ["string", "null"]},
                                  "software_versions": {"type": ["string", "null"]}, "profile": {"type": ["string", "null"]}}},
        "geometry": {"type": "object", "additionalProperties": False, "required": ["voxel_mm", "size_xyz", "fov_mm", "affine_lps"],
                     "properties": {"voxel_mm": ref("pos3"),
                                    "size_xyz": {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 3, "maxItems": 3},
                                    "fov_mm": ref("pos3"), "affine_lps": ref("affine")}},
        "acquisition": {"type": "object", "additionalProperties": False,
                        "properties": {"kvp": {"type": ["number", "null"]}, "exposure_mas": {"type": ["number", "null"]},
                                       "dap": {"type": ["number", "null"]}, "patient_position": {"type": ["string", "null"]}}},
        "demographics": {"type": "object", "additionalProperties": False, "required": ["sex", "age_years"],
                         "properties": {"sex": {"enum": ["F", "M", "O", "unknown"]},
                                        "age_years": {"type": ["integer", "null"], "minimum": 0},
                                        "age_months": {"type": ["integer", "null"], "minimum": 0}},
                         "allOf": [{"description": "PS3.15 Retain Patient Characteristics: under 18 the age is kept in months.",
                                    "if": {"required": ["age_years"], "properties": {"age_years": {"type": "integer", "maximum": 17}}},
                                    "then": {"required": ["age_months"], "properties": {"age_months": {"type": "integer"}}}}]},
        # days from the patient's anchor date in the clinic's ID table (R-ANON-07, the user's decision of 08.11.2026):
        # negative for a study older than the anchor; the anchor date itself never leaves the clinic
        "days_from_anchor": {"type": ["integer", "null"],
                             "description": "Days from the patient's anchor date (R-ANON-07); negative before it."},
        "indication": {"type": ["string", "null"]},
        "history": {"type": "object", "additionalProperties": False,
                    "required": ["antiresorptive", "head_neck_radiotherapy", "trauma_days_before_study"],
                    "properties": {"antiresorptive": {"type": ["boolean", "null"]}, "head_neck_radiotherapy": {"type": ["boolean", "null"]},
                                   "trauma_days_before_study": {"type": ["integer", "null"], "minimum": 0}}}}}
D["provenance"] = {
    "type": "object", "additionalProperties": False, "required": ["software", "models", "configs", "parameters", "mode", "seed", "device"],
    "properties": {
        "software": {"type": "object", "additionalProperties": False, "required": ["name", "version"],
                     "properties": {"name": {"const": "dentalct"}, "version": {"type": "string"}, "git": {"type": "string"}}},
        "models": {"type": "array", "minItems": 1, "items": {
            "type": "object", "additionalProperties": False, "required": ["id", "sha256", "kind", "label_schema", "registry_status"],
            "properties": {"id": {"type": "string"}, "sha256": ref("sha256"), "kind": {"type": "string"},
                           "folds": {"type": "array", "items": {"type": "integer"}}, "label_schema": {"enum": ["v1", "v2-tf3"]},
                           "registry_status": {"enum": ["validated", "not_validated", "research"]},
                           "validated_on_device": {"type": "array", "items": {"type": "string"}}}}},
        "configs": {"type": "array", "minItems": 1, "items": {"type": "object", "additionalProperties": False, "required": ["name", "sha256"],
                                                              "properties": {"name": {"type": "string"}, "sha256": ref("sha256")}}},
        "parameters": {"type": "object", "propertyNames": {"pattern": "^[a-z0-9_.]+$"}, "additionalProperties": ref("parameter_state"),
                       "required": PROTECTIVE_REQUIRED,
                       "properties": {name: {"allOf": [ref("parameter_state")], "properties": {"kind": {"const": kind}}}
                                      for name, kind in PARAM_KINDS.items()},
                       "description": "Snapshot of every parameter the run read, with its approval state (D13). The kind of a "
                                      "known parameter is fixed by its name (thresholds.yaml), not declared by the run (m09)."},
        "mode": {"enum": ["clinical", "research"]}, "seed": {"type": "integer"},
        "device": {"enum": ["cpu", "cuda"], "description": "compute device of the segmentation; CPU-GPU agreement is a test (R-GEN-05)"}}}
D["qa"] = {
    "type": "object", "additionalProperties": False, "required": ["decision", "checks", "dentition", "orientation", "ood"],
    "properties": {
        "decision": {"enum": ["accepted", "limited", "rejected"]}, "checks": {"type": "array", "items": ref("qa_check")},
        "dentition": {"type": "object", "additionalProperties": False, "required": ["type", "block_rule_3_6"],
                      "properties": {"type": {"enum": ["permanent", "mixed", "primary", "edentulous", "unknown", "not_assessed"]},
                                     "block_rule_3_6": {"type": "boolean"}},
                      "allOf": [{"description": "Fail-safe: mixed, primary and unknown dentition all switch the block on.",
                                 "if": {"properties": {"type": {"enum": ["mixed", "primary", "unknown"]}}},
                                 "then": {"properties": {"block_rule_3_6": {"const": True}}}}]},
        "orientation": {"type": "object", "additionalProperties": False, "required": ["status", "reason"],
                        "properties": {"status": {"enum": ["consistent", "confirmed", "unconfirmed", "not_assessed"]},
                                       "reason": ref("reasons"), "by_role": {"enum": REVIEWER_ROLES + [None]},
                                       "event_id": {"type": ["string", "null"]}},
                        "allOf": [{"description": "A confirmation names who confirmed and the audit-log event (D22).",
                                   "if": {"properties": {"status": {"const": "confirmed"}}},
                                   "then": {"required": ["by_role", "event_id"],
                                            "properties": {"by_role": {"enum": REVIEWER_ROLES}, "event_id": {"type": "string"}}}},
                                  {"if": {"properties": {"status": {"const": "not_assessed"}}},
                                   "then": {"properties": {"reason": {"minItems": 1}}}},
                                  {"if": {"properties": {"status": {"const": "unconfirmed"}}},
                                   "then": {"properties": {"reason": contains_reason("orientation_unconfirmed")}}},
                                  {"if": {"properties": {"status": {"enum": ["consistent", "confirmed"]}}},
                                   "then": {"properties": {"reason": {"maxItems": 0}}}}]},
        "ood": {"type": "array", "uniqueItems": True, "items": {"type": "object", "additionalProperties": False, "required": ["kind", "status"],
                                           "properties": {"kind": {"enum": ["device", "voxel", "age", "edentulous", "metal", "modality"]},
                                                          "status": {"enum": ["in_distribution", "out_of_distribution", "unknown"]}}}}},
    "allOf": [
        {"description": "Dentition and orientation are 'not_assessed' only when the gate stopped early (rejected).",
         "if": {"anyOf": [{"properties": {"dentition": {"properties": {"type": {"const": "not_assessed"}}}}, "required": ["dentition"]},
                          {"properties": {"orientation": {"properties": {"status": {"const": "not_assessed"}}}}, "required": ["orientation"]}]},
         "then": {"properties": {"decision": {"const": "rejected"}}}},
        {"if": {"properties": {"decision": {"const": "rejected"}}},
         "then": {"properties": {"checks": {"contains": {"properties": {"status": {"const": "not_assessable"}}}}}}},
        {"if": {"properties": {"decision": {"const": "limited"}}},
         "then": {"properties": {"checks": {"contains": {"properties": {"status": {"enum": ["limited", "not_assessable"]}}}}}}},
        {"if": {"properties": {"decision": {"enum": ["accepted", "limited"]}}},
         "then": {"properties": {"checks": {"allOf": [{"contains": {"properties": {"id": {"const": q}}}} for q in MANDATORY_QA]}}}},
        {"description": "Accepted means every mandatory check ran and passed, nothing is out of distribution, no block. Only the "
                         "task checks QA08 and QA09 may be not_requested, when no task needs them (S18).",
         "if": {"properties": {"decision": {"const": "accepted"}}},
         "then": {"properties": {"checks": {"items": {"if": {"properties": {"id": {"enum": ["QA08", "QA09"]}}},
                                                      "then": {"properties": {"status": {"enum": ["ok", "not_requested"]}}},
                                                      "else": {"properties": {"status": {"const": "ok"}}}}},
                                 "dentition": {"properties": {"block_rule_3_6": {"const": False}}},
                                 "orientation": {"properties": {"status": {"enum": ["consistent", "confirmed"]}}},
                                 "ood": {"items": {"properties": {"status": {"const": "in_distribution"}}}}}}},
        {"description": "A gate decision needs the always-run checks to have run, and every out-of-distribution detector (8.3).",
         "if": {"properties": {"decision": {"enum": ["accepted", "limited"]}}},
         "then": {"properties": {"checks": {"items": {"if": {"properties": {"id": {"enum": QA_ALWAYS}}},
                                                      "then": {"properties": {"status": {"not": {"const": "not_requested"}}}}}},
                                 "ood": {"allOf": [{"contains": {"properties": {"kind": {"const": k}}}, "minContains": 1,
                                                    "maxContains": 1} for k in OOD_KINDS]}}}},
        {"description": "QA04 that did not pass cannot sit with a consistent or confirmed orientation (D22).",
         "if": {"properties": {"orientation": {"properties": {"status": {"enum": ["consistent", "confirmed"]}}}}},
         "then": {"properties": {"checks": {"not": {"contains": {"properties": {"id": {"const": "QA04"},
                                                                               "status": {"enum": ["limited", "not_assessable"]}}}}}}}}]}
D["segmentation"] = {"type": "object", "additionalProperties": False,
                     "required": ["label_schema", "mask_variant", "mask_file", "mask_sha256", "classes_present", "sirona_validated"],
                     "properties": {"label_schema": {"enum": ["v1", "v2-tf3"]},
                                    "mask_variant": {"enum": ["fdi", "unnumbered", "unnumbered_unsided"],
                                                     "description": "fdi: teeth by FDI number; unnumbered: block 3.6, teeth as classes "
                                                                    "90/91 and pulp folded into them; unnumbered_unsided: also no "
                                                                    "left/right classes (orientation unconfirmed)"},
                                    "mask_file": {"type": ["string", "null"]},
                                    "mask_sha256": nullable(ref("sha256")), "classes_present": {"type": "array", "items": {"type": "integer", "minimum": 0}},
                                    "sirona_validated": {"type": "boolean"}}}
D["study_review"] = {
    "type": "object", "additionalProperties": False, "required": ["status", "report_version", "audit_log_file", "image_quality_confirmed", "signed"],
    "properties": {"status": {"enum": ["auto_unreviewed", "reviewed", "corrected", "rejected"]},
                   "report_version": {"type": "integer", "minimum": 1},
                   "audit_log_file": {"type": ["string", "null"], "pattern": "^[A-Za-z0-9:._\\-]+_audit\\.jsonl$"},
                   "image_quality_confirmed": {"type": "boolean",
                                               "description": "the doctor confirmed motion/noise acceptable: v1 does not assess them (QA06)"},
                   "signed": nullable({"type": "object", "additionalProperties": False, "required": ["by_role", "at", "event_id"],
                                       "properties": {"by_role": {"enum": REVIEWER_ROLES}, "at": {"type": "string", "format": "date-time"},
                                                      "event_id": {"type": "string"}}})},
    "allOf": [{"if": {"properties": {"status": {"const": "auto_unreviewed"}}}, "then": {"properties": {"signed": NULL}}},
              {"if": {"properties": {"signed": {"type": "object"}}, "required": ["signed"]},
               "then": {"properties": {"image_quality_confirmed": {"const": True}, "audit_log_file": {"type": "string"},
                                       "status": {"enum": ["reviewed", "corrected"]}}}}]}
D["exports"] = {"type": "object", "additionalProperties": False,
                "patternProperties": {"^(planner|planner_scan|dicom_seg|dicom_sr|key_objects|derived_series|report_html|report_pdf|meshes|bone_envelope)$": {
                    "type": "object", "additionalProperties": False, "required": ["file", "sha256"],
                    "properties": {"file": {"type": "string"}, "sha256": ref("sha256")}}}}

NOT_TOOTH_TARGET = {"not": {"anyOf": [{"required": ["fdi"]}, {"required": ["pair"]}, {"required": ["site"]}]}}
BLOCK_REASONS = {"items": {"pattern": BLOCK_REASON_RE}}
SAFE_WORD = {"pattern": WORD, "not": {"pattern": TOOTH_WORDS}}
SAFE_TARGET = {"properties": {"structure": SAFE_WORD, "level": {"pattern": LEVEL_WORD, "not": {"pattern": TOOTH_WORDS}}}}
SAFE_VERDICT = {"anyOf": [NULL, {"properties": {"reason": BLOCK_REASONS, "value": {"anyOf": [NULL, {"pattern": WORD}]},
                                                "parameters": {"items": {"pattern": "^[a-z_.]+$"}}}}]}
MASK_FILE = {"anyOf": [NULL, {"pattern": MASK_NAME}]}
NO_TOOTH_OUTPUT = {
    "teeth": {"maxItems": 0}, "frames": {"maxProperties": 0},
    "measurements": {"items": {"properties": {
        "target": {"allOf": [NOT_TOOTH_TARGET, SAFE_TARGET]}, "id": {"pattern": BLOCK_ID["m"]},
        "inputs": {"items": {"pattern": f"^{BLOCK_REF}$"}}, "reason": BLOCK_REASONS, "verdict": SAFE_VERDICT}}},
    "findings": {"items": {"properties": {
        "target": {"allOf": [NOT_TOOTH_TARGET, SAFE_TARGET]}, "id": {"pattern": BLOCK_ID["f"]}, "type": SAFE_WORD,
        "measurements": {"items": {"pattern": BLOCK_ID["m"]}}, "reason": BLOCK_REASONS, "verdict": SAFE_VERDICT,
        "recommendation_key": {"anyOf": [NULL, {"pattern": "^consider_[a-z_]+$"}]},
        "evidence": {"items": {"properties": {"file": {"pattern": BLOCK_EVIDENCE}, "plane": {"pattern": WORD}}}}}}},
    "landmarks": {"items": {"not": {"required": ["fdi"]},
                            "properties": {"id": {"pattern": BLOCK_ID["l"]}, "name": SAFE_WORD, "reason": BLOCK_REASONS}}},
    "qa": {"properties": {"decision": {"enum": ["limited", "rejected"]},
                          "checks": {"items": {"properties": {"reason": BLOCK_REASONS}}},
                          "orientation": {"properties": {"reason": BLOCK_REASONS}}}},
    "exports": {"patternProperties": {"^.*$": {"properties": {"file": {"pattern": BLOCK_FILE}}}}}}
SIDED_ITEM = {"anyOf": [
    {"required": ["target"], "properties": {"target": {"required": ["side"], "properties": {"side": {"enum": ["left", "right"]}}}}},
    {"required": ["target"], "properties": {"target": {"required": ["structure"], "properties": {"structure": {"pattern": SIDE_TOKEN}}}}},
    {"required": ["target"], "properties": {"target": {"required": ["level"], "properties": {"level": {"pattern": SIDE_TOKEN}}}}},
    {"required": ["side"], "properties": {"side": {"enum": ["left", "right"]}}},
    {"required": ["id"], "properties": {"id": {"pattern": SIDE_TOKEN}}},
    {"required": ["name"], "properties": {"name": {"pattern": SIDE_TOKEN}}},
    {"required": ["type"], "properties": {"type": {"pattern": SIDE_TOKEN}}},
    {"required": ["inputs"], "properties": {"inputs": {"contains": {"pattern": SIDE_TOKEN}}}}]}
SIDE_BLOCKED = {"items": {"if": SIDED_ITEM, "then": {"properties": {"status": {"const": "not_assessable"},
                                                                       "reason": contains_reason("orientation_unconfirmed")}}}}


def snapshot_param(name, cond):
    return {"properties": {"provenance": {"properties": {"parameters": {"required": [name], "properties": {name: cond}}}}},
            "required": ["provenance"]}


BLOCK_ON = {"required": ["qa"], "properties": {"qa": {"required": ["dentition"], "properties": {"dentition": {
    "required": ["block_rule_3_6"], "properties": {"block_rule_3_6": {"const": True}}}}}}}
UNCONFIRMED = {"required": ["qa"], "properties": {"qa": {"required": ["orientation"], "properties": {"orientation": {
    "required": ["status"], "properties": {"status": {"const": "unconfirmed"}}}}}}}
CLINICAL = {"required": ["provenance"], "properties": {"provenance": {"required": ["mode"], "properties": {"mode": {"const": "clinical"}}}}}
RESEARCH = {"required": ["provenance"], "properties": {"provenance": {"required": ["mode"], "properties": {"mode": {"const": "research"}}}}}
CAL_AXIS = {"anyOf": [NULL, {"if": {"properties": {"status": {"enum": ["ok", "limited"]}}},
                             "then": {"properties": {"angular_uncertainty_deg": NUM, "uncertainty_calibration": {"const": "calibrated"}}}}]}

ct_rules = [
    {"description": "Rule 3.6 (R-QA-08): with primary, mixed or unknown dentition no output carries a tooth number: no FDI targets, "
                    "ids without numbers, words-only free strings, an unnumbered mask (S15, S17).",
     "if": BLOCK_ON,
     "then": {"properties": dict(NO_TOOTH_OUTPUT,
                                 not_assessed={"items": {"properties": {"item_key": SAFE_WORD, "reason": BLOCK_REASONS}},
                                               "contains": {"required": ["item_key", "reason"], "properties": {
                                                   "item_key": {"const": "numbering"}, "reason": contains_reason("mixed_dentition")}}},
                                 segmentation={"properties": {"mask_variant": {"enum": ["unnumbered", "unnumbered_unsided"]},
                                                              "mask_file": MASK_FILE,
                                                              "classes_present": {"items": {"not": {"enum": TOOTH_CODES + PULP_CODES}}}}},
                                 exports={"allOf": [NO_TOOTH_OUTPUT["exports"], {"propertyNames": {"enum": [
                                     "planner", "planner_scan", "dicom_sr", "key_objects", "report_html", "report_pdf"]}}]})}},
    {"description": "Orientation contradicts the header and nobody confirmed it (R-QA-04): no tooth numbers, no geometric export, "
                    "every output with a side (left/right) is not assessable, and the mask has no numbered or sided classes (B5, S15).",
     "if": UNCONFIRMED,
     "then": {"properties": dict(NO_TOOTH_OUTPUT,
                                 measurements={"allOf": [NO_TOOTH_OUTPUT["measurements"], SIDE_BLOCKED]},
                                 findings={"allOf": [NO_TOOTH_OUTPUT["findings"], SIDE_BLOCKED]},
                                 landmarks={"allOf": [NO_TOOTH_OUTPUT["landmarks"], SIDE_BLOCKED]},
                                 not_assessed={"items": {"properties": {"item_key": SAFE_WORD, "reason": BLOCK_REASONS}},
                                               "contains": {"required": ["reason"], "properties": {
                                                   "reason": contains_reason("orientation_unconfirmed")}}},
                                 segmentation={"properties": {"mask_variant": {"const": "unnumbered_unsided"}, "mask_file": MASK_FILE,
                                                              "classes_present": {"items": {"enum": SIDELESS_CLASSES}}}},
                                 exports={"allOf": [NO_TOOTH_OUTPUT["exports"], {"propertyNames": {"enum": [
                                     "planner", "planner_scan", "report_html", "report_pdf"]}}]})}},
    {"description": "A rejected study is not analysed and nothing but the report leaves (R-QA-14).",
     "if": {"required": ["qa"], "properties": {"qa": {"required": ["decision"], "properties": {"decision": {"const": "rejected"}}}}},
     "then": {"properties": {"teeth": {"maxItems": 0}, "landmarks": {"maxItems": 0}, "measurements": {"maxItems": 0},
                             "findings": {"maxItems": 0}, "frames": {"maxProperties": 0},
                             "segmentation": {"properties": {"mask_file": NULL, "mask_sha256": NULL, "classes_present": {"maxItems": 0}}},
                             "exports": {"propertyNames": {"enum": ["report_html", "report_pdf"]}}}}},
    {"description": "MDCT and unknown modality are never 'accepted' (R-QA-13).",
     "if": {"required": ["study"], "properties": {"study": {"required": ["modality"], "properties": {"modality": {"enum": ["MDCT", "unknown"]}}}}},
     "then": {"properties": {"qa": {"properties": {"decision": {"enum": ["limited", "rejected"]}}}}}},
    {"description": "Clinical mode: validated models, calibrated uncertainty for every reported value, point, axis and model finding, "
                    "no RUO notice (A34, S20).",
     "if": CLINICAL,
     "then": {"not": {"required": ["ruo_notice"]},
              "properties": {
                  "provenance": {"properties": {"models": {"items": {"properties": {"registry_status": {"const": "validated"}}}}}},
                  "measurements": {"items": {"properties": {"definition_id": {"enum": TIER1_M}}, "allOf": [
                      if_status(["ok"], {"properties": {"interval": {"properties": {
                          "method": {"enum": ["conformal", "ensemble", "monte_carlo"]}, "calibration": {"const": "calibrated"},
                          "low": NUM, "high": NUM}}}}),
                      if_status(["limited"], {"properties": {"interval": {"properties": {
                          "method": {"enum": ["conformal", "ensemble", "monte_carlo"]}, "calibration": {"const": "calibrated"},
                          "high": NUM}}},
                          "anyOf": [{"properties": {"interval": {"properties": {"low": NUM}}}},
                                    {"properties": {"reason": contains_reason("below_resolution")}}]})]}},
                  "landmarks": {"items": {"properties": {"row_id": {"enum": TIER1_L}},
                                          "allOf": [if_status(["ok", "limited"], {"properties": {
                                              "sigma_mm": NUM, "sigma_calibration": {"const": "calibrated"}},
                                              "required": ["sigma_calibration"]})]}},
                  "teeth": {"items": {"properties": {"axes": {"properties": {"anatomic": CAL_AXIS, "ceph": CAL_AXIS}}}}},
                  "findings": {"items": {
                      "properties": {"row_id": {"enum": TIER1_F}},
                      "if": {"properties": {"basis": {"const": "model"}, "status": {"enum": ["ok", "limited"]}}},
                      "then": {"properties": {"probability": {"type": "object", "properties": {"calibration": {"const": "calibrated"}}}}}}}}}},
    {"description": "Research mode marks every output Research Use Only and is never signed as a clinical report (R-GEN-10, s02).",
     "if": RESEARCH,
     "then": {"required": ["ruo_notice"], "properties": {"review": {"properties": {"signed": NULL}}}}},
    {"description": "Signing needs every item reviewed (rule 3.2, R-REV-09).",
     "if": {"required": ["review"], "properties": {"review": {"required": ["signed"], "properties": {"signed": {"type": "object"}}}}},
     "then": {"properties": {k: {"items": {"properties": {"review": {"properties": {"status": {"not": {"const": "auto_unreviewed"}}}}}}}
                             for k in ("teeth", "landmarks", "measurements", "findings")}}},
    {"description": "Start value of adult_age_years (8.3, R-QA-15): under 18 the age detector is out of distribution and nothing is "
                    "accepted until the child subgroup is validated (S19).",
     "if": {"required": ["study"], "properties": {"study": {"required": ["demographics"], "properties": {"demographics": {
         "required": ["age_years"], "properties": {"age_years": {"type": "integer", "maximum": 17}}}}}},
            "allOf": [snapshot_param("adult_age_years", {"properties": {"status": {"const": "pending"}}})]},
     "then": {"properties": {"qa": {"properties": {"decision": {"enum": ["limited", "rejected"]}},
                                    "if": {"properties": {"decision": {"const": "rejected"}}},
                                    "else": {"properties": {"ood": {"contains": {"properties": {
                                        "kind": {"const": "age"}, "status": {"const": "out_of_distribution"}}}}}}}}}},
    {"description": "Unknown age is never 'in distribution' (8.3).",
     "if": {"required": ["study"], "properties": {"study": {"required": ["demographics"], "properties": {"demographics": {
         "required": ["age_years"], "properties": {"age_years": NULL}}}}}},
     "then": {"properties": {"qa": {"if": {"properties": {"decision": {"const": "rejected"}}},
                                    "else": {"properties": {"ood": {"contains": {"properties": {
                                        "kind": {"const": "age"}, "status": {"enum": ["unknown", "out_of_distribution"]}}}}}}}}}},
    {"description": "Start value of the device detector (8.3): a scanner without a checked profile is never in distribution (D37).",
     "if": {"required": ["study"], "properties": {"study": {"required": ["device"], "properties": {"device": {
         "required": ["profile"], "properties": {"profile": NULL}}}}}},
     "then": {"properties": {"qa": {"if": {"properties": {"decision": {"const": "rejected"}}},
                                    "else": {"properties": {"ood": {"contains": {"properties": {
                                        "kind": {"const": "device"}, "status": {"enum": ["unknown", "out_of_distribution"]}}}}}}}}}},
    {"description": f"Start value of resolution_limit_mm (R-MEAS-02): while pending, no thickness or distance below the "
                    f"{RESOLUTION_FLOOR_MM} mm floor is reported as a number (S19).",
     "if": snapshot_param("resolution_limit_mm", {"properties": {"status": {"const": "pending"}}}),
     "then": {"properties": {"measurements": {"items": {"allOf": [
         {"if": {"properties": {"definition_id": {"enum": FLOOR_ROWS}, "status": {"enum": ["ok", "limited"]}},
                 "required": ["definition_id", "status"]},
          "then": {"properties": {"value": {"minimum": RESOLUTION_FLOOR_MM}}}},
         {"description": "a lower bound below the floor is censored: limited with below_resolution, never ok (8.2, S19)",
          "if": {"properties": {"definition_id": {"enum": FLOOR_ROWS}, "status": {"enum": ["ok", "limited"]}},
                 "required": ["definition_id", "status"]},
          "then": {"properties": {"interval": {"properties": {"low": {"anyOf": [NULL, {"minimum": RESOLUTION_FLOOR_MM}]}}}}}}]}}}}},
    {"description": "Room for movement (M31) needs the approved margin (A45, S21).",
     "if": {"required": ["measurements"], "properties": {"measurements": {"contains": {
         "properties": {"definition_id": {"const": "M31"}, "status": {"enum": ["ok", "limited"]}}, "required": ["definition_id", "status"]}}}},
     "then": snapshot_param("envelope_margin_mm", {"properties": {"status": {"const": "approved"}}})},
]
for P in sorted({p for ps in VERDICT_PARAMS.values() for p in ps}):
    cites = {"required": ["verdict"], "properties": {"verdict": {"type": "object", "required": ["parameters"],
                                                                 "properties": {"parameters": {"contains": {"const": P}}}}}}
    ct_rules.append({"description": f"{P}: a verdict that cites it needs it in the snapshot (S21).",
                     "if": {"anyOf": [{"required": ["measurements"], "properties": {"measurements": {"contains": cites}}},
                                      {"required": ["findings"], "properties": {"findings": {"contains": cites}}}]},
                     "then": {"properties": {"provenance": {"properties": {"parameters": {"required": [P]}}}}}})
    ct_rules.append({"description": f"{P} pending in the snapshot keeps every verdict on it off (Q8 a, S21).",
                     "if": snapshot_param(P, {"properties": {"status": {"const": "pending"}}}),
                     "then": {"properties": {k: {"items": {"if": cites, "then": {"properties": {"verdict": {"properties": {
                         "param_status": {"const": "pending"}}}}}}} for k in ("measurements", "findings")}}})
ct = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + CT,
    "title": "dental-ct analysis result, schema v3",
    "description": "Main output <ID>_ct.json. LPS millimetres of the input volume. Byte-identical for the same input, configs and "
                   "versions before review (R-GEN-04); timestamps only in review.signed.at and parameter approvals. "
                   "Needs a draft 2020-12 validator: older validators silently skip prefixItems and $ref siblings.",
    "type": "object", "additionalProperties": False,
    "required": ["schema_version", "kind", "study", "provenance", "qa", "segmentation", "frames", "teeth", "landmarks",
                 "measurements", "findings", "not_assessed", "review"],
    "properties": {"schema_version": {"type": "string", "pattern": "^3\\.[0-9]+\\.[0-9]+$"}, "kind": {"const": "dentalct.result"},
                   "study": ref("study"), "provenance": ref("provenance"), "qa": ref("qa"), "segmentation": ref("segmentation"),
                   "frames": {"type": "object", "additionalProperties": False,
                              "properties": {"upper": {"allOf": [ref("jaw_frame")], "properties": {"jaw": {"const": "upper"}}},
                                             "lower": {"allOf": [ref("jaw_frame")], "properties": {"jaw": {"const": "lower"}}}}},
                   "teeth": {"type": "array", "items": ref("tooth")}, "landmarks": {"type": "array", "items": ref("landmark")},
                   "measurements": {"type": "array", "items": ref("measurement")}, "findings": {"type": "array", "items": ref("finding")},
                   "not_assessed": {"type": "array", "items": ref("not_assessed_item")}, "review": ref("study_review"),
                   "exports": ref("exports"), "ruo_notice": {"const": "Research use only"}},
    "$defs": D, "allOf": ct_rules}

# =============================================================================== planner_export.v2
X = lambda n: {"$ref": f"{CT}#/$defs/{n}"}
PD = {}
PD["pt"] = nullable(X("vec3"))
PD["num"] = {"type": ["number", "null"]}
PD["valued"] = {
    "type": "object", "additionalProperties": False, "required": ["value", "status", "reason", "interval", "measurement_id"],
    "properties": {"value": {"type": ["number", "null"]}, "status": X("status"), "reason": X("reasons"),
                   "interval": nullable(X("interval")), "measurement_id": {"type": "string", "pattern": "^m-"}},
    "allOf": [X("status_block"),
              if_status(["not_assessable", "not_requested"], {"properties": {"value": NULL, "interval": NULL}}),
              if_status(["ok", "limited"], {"properties": {"value": {"type": "number", "exclusiveMinimum": 0}, "interval": X("interval")}}),
              if_status(["ok"], {"properties": {"interval": {"properties": {"low": NUM, "low_censored": {"const": None}}}}}),
              {"description": "A censored lower bound makes the thickness limited with below_resolution: no movement limit on it (pl03).",
               "if": {"properties": {"interval": {"type": "object", "required": ["low_censored"],
                                                  "properties": {"low_censored": {"const": "below_resolution"}}}}, "required": ["interval"]},
               "then": {"properties": {"status": {"const": "limited"}, "reason": contains_reason("below_resolution")}}}]}
PD["side_levels"] = {"type": "object", "additionalProperties": False, "required": ["cervical", "middle", "apical"],
                     "properties": {"cervical": {"$ref": "#/$defs/valued"}, "middle": {"$ref": "#/$defs/valued"},
                                    "apical": {"$ref": "#/$defs/valued"}}}
PD["env_side"] = {"type": "object", "additionalProperties": False, "required": ["cervical", "middle", "apical"],
                  "properties": {k: {"type": ["number", "null"], "minimum": 0} for k in ("cervical", "middle", "apical")}}
PD["point_unc"] = nullable({"type": "object", "additionalProperties": False, "required": ["sigma_mm", "calibration"],
                            "properties": {"sigma_mm": {"type": ["number", "null"], "exclusiveMinimum": 0},
                                           "calibration": {"enum": ["calibrated", "uncalibrated"]}}})
PD["axis_unc"] = nullable({"type": "object", "additionalProperties": False, "required": ["angular_deg", "calibration"],
                           "properties": {"angular_deg": {"type": ["number", "null"], "exclusiveMinimum": 0},
                                          "calibration": {"enum": ["calibrated", "uncalibrated"]}}})
PD["planner_frame"] = {
    "description": "v0 frame keys (pipeline.planner_export) with a status; teeth_used are FDI numbers, so the block forbids frames.",
    "type": "object", "additionalProperties": False,
    "required": ["jaw", "status", "reason", "origin", "normal_superior", "left", "posterior", "teeth_used", "plane_rms_mm"],
    "properties": {"jaw": {"enum": ["upper", "lower"]}, "status": X("status"), "reason": X("reasons"),
                   "origin": {"$ref": "#/$defs/pt"}, "normal_superior": {"$ref": "#/$defs/pt"}, "left": {"$ref": "#/$defs/pt"},
                   "posterior": {"$ref": "#/$defs/pt"},
                   "arch": nullable({"type": "object", "additionalProperties": False, "required": ["a", "b", "c"],
                                     "properties": {"a": NUM, "b": NUM, "c": NUM}}),
                   "teeth_used": {"type": "array", "items": X("fdi")}, "plane_rms_mm": {"type": ["number", "null"], "minimum": 0}},
    "allOf": [X("status_block"),
              if_status(["not_assessable", "not_requested"],
                        {"properties": {"origin": NULL, "normal_superior": NULL, "left": NULL, "posterior": NULL,
                                        "teeth_used": {"maxItems": 0}, "plane_rms_mm": NULL}}),
              if_status(["ok", "limited"], {"properties": {"origin": X("vec3"), "normal_superior": X("vec3"), "left": X("vec3"),
                                                           "posterior": X("vec3"), "teeth_used": {"minItems": 3}}}),
              {"if": {"properties": {"jaw": {"const": "upper"}}}, "then": {"properties": {"teeth_used": {"items": {"enum": UPPER_TEETH}}}}},
              {"if": {"properties": {"jaw": {"const": "lower"}}}, "then": {"properties": {"teeth_used": {"items": {"enum": LOWER_TEETH}}}}}]}
POINTS = ["apex", "cej", "crest", "crown_tip", "center_of_resistance"]
SCALARS = ["root_length_mm", "angulation_deg", "inclination_deg"]
PD["uncertainty"] = {"type": "object", "additionalProperties": False, "required": SCALARS + ["points", "axis", "axis_ceph", "apices"],
                     "properties": dict({k: nullable(X("interval")) for k in SCALARS},
                                        points={"type": "object", "additionalProperties": False, "required": POINTS,
                                                "properties": {p: {"$ref": "#/$defs/point_unc"} for p in POINTS}},
                                        axis={"$ref": "#/$defs/axis_unc"}, axis_ceph={"$ref": "#/$defs/axis_unc"},
                                        apices=nullable({"type": "array", "items": {"$ref": "#/$defs/point_unc"}}))}
SIDES, LEVELS = ("buccal", "lingual"), ("cervical", "middle", "apical")
env_cross = []
for s in SIDES:
    for lv in LEVELS:
        env_cross.append({
            "description": f"No room is reported where the {s} {lv} thickness is not ok (R-FUS-04).",
            "if": {"properties": {"bone_thickness_mm": {"properties": {s: {"properties": {lv: {"properties": {
                "status": {"enum": ["limited", "not_assessable", "not_requested"]}}}}}}}}},
            "then": {"properties": {"envelope_mm": {"anyOf": [NULL, {"properties": {s: {"properties": {lv: NULL}}}}]}}}})
PD["tooth"] = {
    "type": "object", "additionalProperties": False,
    "required": ["status", "reason", "axis", "apex", "apices", "crown_tip", "cej", "cej_method", "boundary_estimated", "crest",
                 "center_of_resistance", "center_of_resistance_model", "root_length_mm", "n_roots", "angulation_deg",
                 "inclination_deg", "uncertainty", "bone_thickness_mm", "envelope_mm", "envelope_status", "review"],
    "properties": {
        "status": {"enum": ["ok", "limited", "not_assessable"]}, "reason": X("reasons"),
        "axis": {"$ref": "#/$defs/pt"}, "axis_ceph": {"$ref": "#/$defs/pt"}, "apex": {"$ref": "#/$defs/pt"},
        "apices": nullable({"type": "array", "items": X("vec3")}), "crown_tip": {"$ref": "#/$defs/pt"},
        "cej": {"$ref": "#/$defs/pt"}, "cej_method": {"enum": ["enamel", "scan_margin", "estimated", "not_found", "doctor"]},
        "cej_estimate_rule": {"enum": ["crest_plus_1_5mm", "typical_crown_height"]}, "boundary_estimated": {"type": "boolean"},
        "crest": {"$ref": "#/$defs/pt"}, "center_of_resistance": {"$ref": "#/$defs/pt"},
        "center_of_resistance_model": {"type": "object", "additionalProperties": False, "required": ["kind", "formula_id", "param_status"],
                                       "properties": {"kind": {"const": "model_estimate"}, "formula_id": {"type": "string"},
                                                      "param_status": {"enum": ["pending", "approved"]}}},
        "root_length_mm": {"type": ["number", "null"], "exclusiveMinimum": 0}, "n_roots": {"type": ["integer", "null"], "minimum": 1},
        "angulation_deg": {"$ref": "#/$defs/num"}, "inclination_deg": {"$ref": "#/$defs/num"},
        "uncertainty": {"$ref": "#/$defs/uncertainty"},
        "bone_thickness_mm": {"type": "object", "additionalProperties": False, "required": ["buccal", "lingual", "levels_ref"],
                              "properties": {"buccal": {"$ref": "#/$defs/side_levels"}, "lingual": {"$ref": "#/$defs/side_levels"},
                                             "levels_ref": {"type": "string"}}},
        "bone_thickness_map": {"type": "object", "additionalProperties": False, "required": ["levels_param", "buccal", "lingual"],
                               "description": "Thickness profile along the root at the levels of parameter levels_param (R-FUS-09).",
                               "properties": {"levels_param": {"type": "string"},
                                              "buccal": {"type": "array", "items": {"$ref": "#/$defs/valued"}},
                                              "lingual": {"type": "array", "items": {"$ref": "#/$defs/valued"}}}},
        "envelope_mm": nullable({"type": "object", "additionalProperties": False, "required": ["buccal", "lingual", "safety_margin_mm"],
                                 "properties": {"buccal": {"$ref": "#/$defs/env_side"}, "lingual": {"$ref": "#/$defs/env_side"},
                                                "safety_margin_mm": {"type": "number", "minimum": 0}}}),
        "envelope_status": {"type": "object", "additionalProperties": False, "required": ["status", "margin_param", "param_status", "reason"],
                            "properties": {"status": {"enum": ["enabled", "disabled"]}, "margin_param": {"const": "envelope_margin_mm"},
                                           "param_status": {"enum": ["pending", "approved"]}, "reason": X("reasons")},
                            "allOf": [{"if": {"properties": {"param_status": {"const": "pending"}}},
                                       "then": {"properties": {"status": {"const": "disabled"},
                                                               "reason": contains_reason("param_pending:envelope_margin_mm")}}},
                                      {"if": {"properties": {"status": {"const": "disabled"}}}, "then": {"properties": {"reason": {"minItems": 1}}}},
                                      {"if": {"properties": {"status": {"const": "enabled"}}}, "then": {"properties": {"reason": {"maxItems": 0}}}}]},
        "transform_cbct_to_scan": X("affine"),
        "files": {"type": "object", "additionalProperties": False, "required": ["root", "tooth_cbct", "crown"],
                  "properties": {"root": {"type": ["string", "null"]}, "tooth_cbct": {"type": ["string", "null"]},
                                 "crown": {"type": ["string", "null"]},
                                 "sha256": {"type": "object", "additionalProperties": X("sha256")}}},
        "qa_flags": {"type": "array", "items": {"type": "string"}}, "review": X("review_item")},
    "allOf": [
        {"if": {"properties": {"envelope_status": {"properties": {"status": {"const": "disabled"}}}}},
         "then": {"properties": {"envelope_mm": NULL}}},
        {"if": {"properties": {"envelope_status": {"properties": {"status": {"const": "enabled"}}}}},
         "then": {"properties": {"envelope_status": {"properties": {"param_status": {"const": "approved"}}},
                                 "envelope_mm": {"type": "object"}}}},
        {"description": "Indirect CEJ: values that hang on it are not passed (R-LMK-01, R-FUS-02, R-MIG-02).",
         "if": {"properties": {"cej_method": {"enum": ["estimated", "not_found"]}}},
         "then": {"properties": {"root_length_mm": NULL, "boundary_estimated": {"const": True},
                                 "status": {"enum": ["limited", "not_assessable"]}, "reason": contains_reason("cej_not_found")}}},
        {"if": {"properties": {"cej_method": {"const": "estimated"}}}, "then": {"required": ["cej_estimate_rule"]}},
        {"if": {"properties": {"cej_method": {"const": "not_found"}}}, "then": {"properties": {"cej": NULL}}},
        {"if": {"properties": {"cej_method": {"enum": ["enamel", "scan_margin", "doctor"]}}},
         "then": {"properties": {"boundary_estimated": {"const": False}, "cej": X("vec3")}}},
        {"if": {"properties": {"center_of_resistance_model": {"properties": {"param_status": {"const": "pending"}}}}},
         "then": {"properties": {"status": {"enum": ["limited", "not_assessable"]}, "reason": contains_prefix("param_pending")}}},
        {"description": "A tooth that is not assessable carries no geometry and no thickness for planning.",
         "if": {"properties": {"status": {"const": "not_assessable"}}},
         "then": {"properties": dict({k: NULL for k in ["envelope_mm", "center_of_resistance", "root_length_mm", "angulation_deg",
                                                         "inclination_deg", "apex", "axis", "axis_ceph", "crown_tip", "crest", "apices"]},
                                     reason={"minItems": 1},
                                     bone_thickness_mm={"properties": {s: {"properties": {lv: {"properties": {
                                         "status": {"enum": ["not_assessable", "not_requested"]}}} for lv in LEVELS}} for s in SIDES}})}},
        {"if": {"properties": {"status": {"const": "limited"}}}, "then": {"properties": {"reason": {"minItems": 1}}}},
        {"if": {"properties": {"status": {"const": "ok"}}},
         "then": {"properties": {"reason": {"maxItems": 0}, "axis": X("vec3"), "apex": X("vec3"), "crown_tip": X("vec3")}}},
        {"if": {"properties": {"review": {"properties": {"status": {"const": "rejected"}}}}},
         "then": {"properties": {"status": {"const": "not_assessable"}, "reason": contains_reason("review_rejected")}}}]
    + env_cross}
UPPER, LOWER = "^[12][1-8]$", "^[34][1-8]$"


def has_key(pattern):
    return {"not": {"propertyNames": {"not": {"pattern": pattern}}}, "minProperties": 1}


def no_key(pattern):
    return {"propertyNames": {"not": {"pattern": pattern}}}


fusion_jaw = {"type": "object", "additionalProperties": False, "required": ["median_mm", "p95_mm", "status", "reason", "numbering_disagreements"],
              "properties": {"median_mm": {"type": ["number", "null"], "minimum": 0}, "p95_mm": {"type": ["number", "null"], "minimum": 0},
                             "status": {"enum": ["ok", "limited", "not_assessable"]}, "reason": X("reasons"),
                             "numbering_disagreements": {"type": "array", "items": {"type": "string"}}},
              "allOf": [{"if": {"properties": {"status": {"const": "ok"}}},
                         "then": {"properties": {"reason": {"maxItems": 0}, "numbering_disagreements": {"maxItems": 0},
                                                 "median_mm": NUM, "p95_mm": NUM}}},
                        {"if": {"properties": {"status": {"enum": ["limited", "not_assessable"]}}},
                         "then": {"properties": {"reason": {"minItems": 1}}}},
                        {"if": {"properties": {"numbering_disagreements": {"minItems": 1}}},
                         "then": {"properties": {"status": {"enum": ["limited", "not_assessable"]}}}}]}
clinical_tooth = {"allOf": [
    {"description": f"clinical: {k} only with a calibrated interval",
     "if": {"properties": {k: NUM}, "required": [k]},
     "then": {"properties": {"uncertainty": {"properties": {k: {"type": "object", "properties": {
         "calibration": {"const": "calibrated"}, "method": {"enum": ["conformal", "ensemble", "monte_carlo"]}}}}}}}} for k in SCALARS]
    + [{"description": f"clinical: point {p} only with a calibrated sigma",
        "if": {"properties": {p: X("vec3")}, "required": [p]},
        "then": {"properties": {"uncertainty": {"properties": {"points": {"properties": {p: {"type": "object", "properties": {
            "calibration": {"const": "calibrated"}, "sigma_mm": NUM}}}}}}}}} for p in POINTS]
    + [{"properties": {"bone_thickness_mm": {"properties": {s: {"properties": {lv: {
        "if": {"properties": {"status": {"enum": ["ok", "limited"]}}},
        "then": {"properties": {"interval": {"type": "object", "properties": {"calibration": {"const": "calibrated"},
                                                                              "method": {"enum": ["conformal", "ensemble", "monte_carlo"]}}}}}}
        for lv in LEVELS}} for s in SIDES}}}},
       {"description": "clinical: movement limits only for teeth the doctor reviewed (rule 3.2, S5)",
        "if": {"properties": {"envelope_status": {"properties": {"status": {"const": "enabled"}}}}},
        "then": {"properties": {"review": {"properties": {"status": {"enum": ["reviewed", "corrected"]}}}}}}]
    + [{"description": f"clinical: {ax} only with a calibrated angular uncertainty (A34, S20)",
        "if": {"properties": {ax: X("vec3")}, "required": [ax]},
        "then": {"properties": {"uncertainty": {"properties": {ax: {"type": "object", "properties": {
            "calibration": {"const": "calibrated"}, "angular_deg": NUM}}}}}}} for ax in ("axis", "axis_ceph")]
    + [{"description": "clinical: every apex only with a calibrated sigma (A34, S20)",
        "if": {"properties": {"apices": {"type": "array", "minItems": 1}}, "required": ["apices"]},
        "then": {"properties": {"uncertainty": {"properties": {"apices": {"type": "array", "minItems": 1, "items": {
            "type": "object", "properties": {"calibration": {"const": "calibrated"}, "sigma_mm": NUM}}}}}}}}]
    + [{"description": f"clinical: {n} apices need {n} sigmas (pl01)",
        "if": {"properties": {"apices": {"type": "array", "minItems": n}}, "required": ["apices"]},
        "then": {"properties": {"uncertainty": {"properties": {"apices": {"type": "array", "minItems": n}}}}}} for n in (2, 3, 4)]
    + [{"description": "clinical: every value of the thickness map only with a calibrated interval (R-FUS-09, S20)",
        "properties": {"bone_thickness_map": {"properties": {s: {"items": {
            "if": {"properties": {"status": {"enum": ["ok", "limited"]}}},
            "then": {"properties": {"interval": {"type": "object", "properties": {
                "calibration": {"const": "calibrated"}, "method": {"enum": ["conformal", "ensemble", "monte_carlo"]}}}}}}}
            for s in SIDES}}}}]}
FLOOR_VALUED = {"properties": {"value": {"minimum": RESOLUTION_FLOOR_MM},
                                "interval": {"properties": {"low": {"anyOf": [NULL, {"minimum": RESOLUTION_FLOOR_MM}]}}}}}
V0_NOTE = "roots, apices and centres of resistance come from the CBCT and follow the per-tooth registration of each crown"
USAGE_NOTE = "null or a status other than ok is never 0 mm; see the reason (OQ2)"
planner = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + "planner_export.v2.schema.json",
    "title": "dental-ct export for the aligner planner, schema v2",
    "description": "Both files: <study_id>_planner.json (frame cbct_lps) and fusion/<study_id>_planner_scan_frame.json (frame scan). "
                   "v0 keys keep their names and units; their content changes only where v0 broke the prompt rules "
                   "(envelope_mm, root_length_mm, case_id). Not-assessable values are null, never 0. Needs a draft 2020-12 validator.",
    "type": "object", "additionalProperties": False,
    "required": ["schema_version", "kind", "frame", "coordinate_system", "study_id", "case_id", "source", "provenance", "status",
                 "reason", "dentition", "orientation", "parameters", "teeth"],
    "properties": {
        "schema_version": {"type": "string", "pattern": "^2\\.[0-9]+\\.[0-9]+$"}, "kind": {"const": "dentalct.planner"},
        "frame": {"enum": ["cbct_lps", "scan"]},
        "coordinate_system": {"enum": ["CBCT, LPS millimetres", "intra-oral scan (as exported), millimetres"]},
        "study_id": X("study_id"), "case_id": X("patient_pseudo_id"),
        "source": {"type": "object", "additionalProperties": False, "required": ["result_file", "result_sha256", "input_sha256", "scans"],
                   "properties": {"result_file": {"type": "string"}, "result_sha256": X("sha256"), "input_sha256": X("sha256"),
                                  "scans": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                                       "required": ["file", "sha256", "jaw"],
                                                                       "properties": {"file": {"type": "string"}, "sha256": X("sha256"),
                                                                                      "jaw": {"enum": ["upper", "lower"]}}}}}},
        "provenance": {"type": "object", "additionalProperties": False, "required": ["software_version", "models", "configs", "mode"],
                       "properties": {"software_version": {"type": "string"},
                                      "models": {"type": "array", "minItems": 1, "items": {"type": "object", "additionalProperties": False,
                                                                                           "required": ["id", "sha256", "registry_status"],
                                                                                           "properties": {"id": {"type": "string"}, "sha256": X("sha256"),
                                                                                                          "registry_status": {"enum": ["validated", "not_validated", "research"]}}}},
                                      "configs": {"type": "array", "minItems": 1, "items": {"type": "object", "additionalProperties": False,
                                                                                            "required": ["name", "sha256"],
                                                                                            "properties": {"name": {"type": "string"}, "sha256": X("sha256")}}},
                                      "mode": {"enum": ["clinical", "research"]}}},
        "status": {"enum": ["ok", "limited", "not_assessable"]}, "reason": X("reasons"),
        "dentition": {"type": "object", "additionalProperties": False, "required": ["type", "block_rule_3_6"],
                      "properties": {"type": {"enum": ["permanent", "mixed", "primary", "edentulous", "unknown"]},
                                     "block_rule_3_6": {"type": "boolean"}},
                      "allOf": [{"if": {"properties": {"type": {"enum": ["mixed", "primary", "unknown"]}}},
                                 "then": {"properties": {"block_rule_3_6": {"const": True}}}}]},
        "orientation": {"type": "object", "additionalProperties": False, "required": ["status"],
                        "properties": {"status": {"enum": ["consistent", "confirmed", "unconfirmed"]}}},
        "parameters": {"type": "object", "additionalProperties": False, "required": ["envelope_margin_mm", "resolution_limit_mm"],
                       "properties": {k: {"allOf": [X("parameter_state")], "properties": {"kind": {"const": PARAM_KINDS[k]}}}
                                      for k in ("envelope_margin_mm", "resolution_limit_mm")}},
        "frames": {"type": "object", "additionalProperties": False,
                   "properties": {j: {"allOf": [{"$ref": "#/$defs/planner_frame"}], "properties": {"jaw": {"const": j}}}
                                  for j in ("upper", "lower")}},
        "note": {"const": V0_NOTE},
        "fusion_qc": {"type": "object", "additionalProperties": False, "properties": {"upper": fusion_jaw, "lower": fusion_jaw}},
        "bone_envelope_files": {"type": "object", "additionalProperties": False,
                                "description": "STL of the alveolar bone surface per jaw, in the file's frame (R-FUS-09).",
                                "patternProperties": {"^(upper|lower)$": {"type": "object", "additionalProperties": False,
                                                                           "required": ["file", "sha256", "status", "reason"],
                                                                           "properties": {"file": {"type": ["string", "null"]},
                                                                                          "sha256": nullable(X("sha256")),
                                                                                          "status": {"enum": ["ok", "limited", "not_assessable"]},
                                                                                          "reason": X("reasons")}}}},
        "usage_note": {"const": USAGE_NOTE},
        "teeth": {"type": "object", "additionalProperties": False,
                  "patternProperties": {"^[1-4][1-8]$": {"$ref": "#/$defs/tooth"}}}},
    "$defs": PD,
    "allOf": [
        {"description": "Scan-frame file: transform and STL names per tooth, fusion check per jaw that has teeth.",
         "if": {"properties": {"frame": {"const": "scan"}}},
         "then": {"properties": {"coordinate_system": {"const": "intra-oral scan (as exported), millimetres"},
                                 "source": {"properties": {"scans": {"minItems": 1}}},
                                 "teeth": {"patternProperties": {"^[1-4][1-8]$": {"required": ["transform_cbct_to_scan", "files", "qa_flags"]}}}},
                  "required": ["fusion_qc"],
                  "allOf": [
                      {"if": {"properties": {"fusion_qc": {"required": ["upper"]}}},
                       "then": {"properties": {"source": {"properties": {"scans": {"contains": {"properties": {"jaw": {"const": "upper"}}}}}}}}},
                      {"if": {"properties": {"fusion_qc": {"required": ["lower"]}}},
                       "then": {"properties": {"source": {"properties": {"scans": {"contains": {"properties": {"jaw": {"const": "lower"}}}}}}}}},
                      {"if": {"properties": {"teeth": has_key(UPPER)}}, "then": {"properties": {"fusion_qc": {"required": ["upper"]}}}},
                      {"if": {"properties": {"teeth": has_key(LOWER)}}, "then": {"properties": {"fusion_qc": {"required": ["lower"]}}}},
                      {"if": {"properties": {"fusion_qc": {"properties": {"upper": {"properties": {"status": {"const": "not_assessable"}}}},
                                                           "required": ["upper"]}}},
                       "then": {"properties": {"teeth": no_key(UPPER)}}},
                      {"if": {"properties": {"fusion_qc": {"properties": {"lower": {"properties": {"status": {"const": "not_assessable"}}}},
                                                           "required": ["lower"]}}},
                       "then": {"properties": {"teeth": no_key(LOWER)}}},
                      {"if": {"properties": {"fusion_qc": {"properties": {"upper": {"properties": {"status": {"const": "limited"}}}},
                                                           "required": ["upper"]}}},
                       "then": {"properties": {"teeth": {"patternProperties": {UPPER: {"properties": {"status": {"enum": ["limited", "not_assessable"]}}}}}}}},
                      {"if": {"properties": {"fusion_qc": {"properties": {"lower": {"properties": {"status": {"const": "limited"}}}},
                                                           "required": ["lower"]}}},
                       "then": {"properties": {"teeth": {"patternProperties": {LOWER: {"properties": {"status": {"enum": ["limited", "not_assessable"]}}}}}}}}]},
         "else": {"properties": {"coordinate_system": {"const": "CBCT, LPS millimetres"},
                                 "teeth": {"patternProperties": {"^[1-4][1-8]$": {"not": {"required": ["transform_cbct_to_scan"]}}}}}}},
        {"description": "A CBCT-frame file with teeth carries the jaw frames they were measured in (5.3).",
         "if": {"properties": {"frame": {"const": "cbct_lps"}, "teeth": {"minProperties": 1}}, "required": ["frame", "teeth"]},
         "then": {"required": ["frames"], "properties": {"frames": {"minProperties": 1}}}},
        {"description": "Rule 3.6 (R-FUS-06): the file only states the block - no teeth, frames (teeth_used are FDI numbers), "
                         "bone surfaces or fusion results (S16).",
         "if": {"properties": {"dentition": {"properties": {"block_rule_3_6": {"const": True}}}}},
         "then": {"properties": {"status": {"const": "not_assessable"}, "reason": {"allOf": [contains_reason("mixed_dentition"), BLOCK_REASONS]},
                                 "teeth": {"maxProperties": 0}, "frames": {"maxProperties": 0}, "fusion_qc": {"maxProperties": 0}},
                  "not": {"required": ["bone_envelope_files"]}}},
        {"description": "Unconfirmed orientation (R-QA-04): the file only states it - no geometry at all (B5, S16).",
         "if": {"properties": {"orientation": {"properties": {"status": {"const": "unconfirmed"}}}}},
         "then": {"properties": {"status": {"const": "not_assessable"},
                                 "reason": {"allOf": [contains_reason("orientation_unconfirmed"), BLOCK_REASONS]},
                                 "teeth": {"maxProperties": 0}, "frames": {"maxProperties": 0}, "fusion_qc": {"maxProperties": 0}},
                  "not": {"required": ["bone_envelope_files"]}}},
        {"description": f"Start value of resolution_limit_mm: while pending no thickness below {RESOLUTION_FLOOR_MM} mm is a number (S19).",
         "if": {"properties": {"parameters": {"properties": {"resolution_limit_mm": {"properties": {"status": {"const": "pending"}}}}}}},
         "then": {"properties": {"teeth": {"patternProperties": {"^[1-4][1-8]$": {"properties": {
             "bone_thickness_mm": {"properties": {s: {"properties": {lv: {
                 "if": {"properties": {"status": {"enum": ["ok", "limited"]}}},
                 "then": FLOOR_VALUED} for lv in LEVELS}} for s in SIDES}},
             "bone_thickness_map": {"properties": {s: {"items": {
                 "if": {"properties": {"status": {"enum": ["ok", "limited"]}}},
                 "then": FLOOR_VALUED}} for s in SIDES}}}}}}}}},
        {"if": {"properties": {"status": {"const": "not_assessable"}}}, "then": {"properties": {"reason": {"minItems": 1}, "teeth": {"maxProperties": 0}}}},
        {"if": {"properties": {"status": {"const": "limited"}}}, "then": {"properties": {"reason": {"minItems": 1}}}},
        {"if": {"properties": {"status": {"const": "ok"}}}, "then": {"properties": {"reason": {"maxItems": 0}}}},
        {"description": "One state of the margin parameter for the whole file.",
         "if": {"properties": {"parameters": {"properties": {"envelope_margin_mm": {"properties": {"status": {"const": "pending"}}}}}}},
         "then": {"properties": {"teeth": {"patternProperties": {"^[1-4][1-8]$": {"properties": {"envelope_status": {"properties": {"param_status": {"const": "pending"}}}}}}}}},
         "else": {"properties": {"teeth": {"patternProperties": {"^[1-4][1-8]$": {"properties": {"envelope_status": {"properties": {"param_status": {"const": "approved"}}}}}}}}}},
        {"description": "Clinical mode: validated models; calibrated uncertainty for every number and point; limits only after review (A34, S5).",
         "if": {"properties": {"provenance": {"properties": {"mode": {"const": "clinical"}}}}},
         "then": {"properties": {"provenance": {"properties": {"models": {"items": {"properties": {"registry_status": {"const": "validated"}}}}}},
                                 "teeth": {"patternProperties": {"^[1-4][1-8]$": clinical_tooth}}}}},
        {"description": "Research-mode output never goes to the planner of a real patient (R-FUS-08).",
         "if": {"properties": {"provenance": {"properties": {"mode": {"const": "research"}}}}},
         "then": {"properties": {"study_id": {"pattern": "^(pub|phantom):"}, "case_id": {"pattern": "^(pub|phantom):"}}}}]}

# =============================================================================== run_manifest.v1
STAGES = ["ingest", "qa", "deidentify", "normalize", "segment", "landmarks", "measure", "detect", "longitudinal", "fuse",
          "plugins", "report_export", "review"]
MD = {}
MD["artefact"] = {"type": "object", "additionalProperties": False, "required": ["name", "sha256"],
                  "properties": {"name": {"type": "string"}, "sha256": X("sha256")}}
sub_status = {"done": None}
MD["stage"] = {
    "type": "object", "additionalProperties": False, "required": ["name", "version", "status", "reason", "inputs", "outputs", "seconds"],
    "properties": {"name": {"enum": STAGES}, "version": {"type": "string"},
                   "status": {"enum": ["done", "skipped", "failed", "not_requested"]}, "reason": X("reasons"),
                   "inputs": {"type": "array", "items": {"$ref": "#/$defs/artefact"}},
                   "outputs": {"type": "array", "items": {"$ref": "#/$defs/artefact"}},
                   "seconds": {"type": ["number", "null"], "minimum": 0}, "peak_memory_mb": {"type": ["number", "null"], "minimum": 0},
                   "warnings": {"type": "array", "items": {"type": "string"}},
                   "passes": {"type": "array", "items": {
                       "type": "object", "additionalProperties": False, "required": ["name", "status", "reason", "inputs", "outputs"],
                       "properties": {"name": {"enum": ["header", "anatomy"]}, "status": {"enum": ["done", "skipped", "failed", "not_requested"]},
                                      "reason": X("reasons"), "inputs": {"type": "array", "items": {"$ref": "#/$defs/artefact"}},
                                      "outputs": {"type": "array", "items": {"$ref": "#/$defs/artefact"}},
                                      "seconds": {"type": ["number", "null"], "minimum": 0}},
                       "allOf": [{"if": {"properties": {"status": {"not": {"const": "done"}}}}, "then": {"properties": {"reason": {"minItems": 1}}}},
                                 if_status(["not_requested"], {"properties": {"reason": {"const": ["not_in_request"]}}})]}},
                   "plugins": {"type": "array", "items": {
                       "type": "object", "additionalProperties": False, "required": ["name", "version", "status", "reason"],
                       "properties": {"name": {"type": "string"}, "version": {"type": "string"},
                                      "status": {"enum": ["done", "failed", "not_requested"]}, "reason": X("reasons")},
                       "allOf": [{"if": {"properties": {"status": {"not": {"const": "done"}}}}, "then": {"properties": {"reason": {"minItems": 1}}}},
                                 {"if": {"properties": {"status": {"const": "done"}}}, "then": {"properties": {"reason": {"maxItems": 0}}}},
                                 if_status(["not_requested"], {"properties": {"reason": {"const": ["not_in_request"]}}})]}}},
    "allOf": [{"if": {"properties": {"status": {"const": "done"}}}, "then": {"properties": {"outputs": {"minItems": 1}}}},
              {"if": {"properties": {"status": {"enum": ["skipped", "failed", "not_requested"]}}}, "then": {"properties": {"reason": {"minItems": 1}}}},
              {"description": "A failed pass fails its stage (D36).",
               "if": {"properties": {"passes": {"contains": {"properties": {"status": {"const": "failed"}}}}}, "required": ["passes"]},
               "then": {"properties": {"status": {"const": "failed"}}}},
              {"description": "not_requested means 'not asked by the clinical question' (section 2.3); a stage missing from the release "
                              "is skipped with not_in_release.",
               **if_status(["not_requested"], {"properties": {"reason": {"const": ["not_in_request"]}}})}]}
manifest = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + "run_manifest.v1.schema.json",
    "title": "dental-ct run manifest, schema v1",
    "description": "One per run: <study_id>_run_manifest.json. Holds wall-clock times and the hashes of all outputs; outputs do not "
                   "point back at the manifest, so they stay byte-identical between runs (R-GEN-04, R-GEN-07).",
    "type": "object", "additionalProperties": False,
    "required": ["schema_version", "kind", "run_id", "study_id", "input_sha256", "mode", "software", "environment", "models", "configs",
                 "seed", "started_at", "finished_at", "stages", "outputs", "exit_status", "reason"],
    "properties": {
        "schema_version": {"type": "string", "pattern": "^1\\.[0-9]+\\.[0-9]+$"}, "kind": {"const": "dentalct.run_manifest"},
        "run_id": {"type": "string", "pattern": "^[0-9a-f]{32}$"}, "study_id": X("study_id"), "input_sha256": X("sha256"),
        "mode": {"enum": ["clinical", "research"]},
        "software": {"type": "object", "additionalProperties": False, "required": ["name", "version", "lock_sha256"],
                     "properties": {"name": {"const": "dentalct"}, "version": {"type": "string"}, "git": {"type": "string"},
                                    "lock_sha256": X("sha256")}},
        "environment": {"type": "object", "additionalProperties": False,
                        "required": ["python", "platform", "device", "deterministic", "deployment_profile"],
                        "properties": {"python": {"type": "string"}, "platform": {"type": "string"}, "device": {"enum": ["cpu", "cuda"]},
                                       "gpu": {"type": ["string", "null"]}, "cuda": {"type": ["string", "null"]}, "torch": {"type": ["string", "null"]},
                                       "deterministic": {"type": "boolean"},
                                       "deployment_profile": {"enum": ["A_onprem", "B_eu_server", "dev", "runpod_open_data"]}}},
        "models": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["id", "sha256", "registry_status"],
                                              "properties": {"id": {"type": "string"}, "sha256": X("sha256"),
                                                             "registry_status": {"enum": ["validated", "not_validated", "research"]}}}},
        "configs": {"type": "array", "minItems": 1, "items": {"type": "object", "additionalProperties": False, "required": ["name", "sha256"],
                                                              "properties": {"name": {"type": "string"}, "sha256": X("sha256")}}},
        "seed": {"type": "integer"}, "started_at": {"type": "string", "format": "date-time"},
        "finished_at": {"type": "string", "format": "date-time"},
        "stages": {"type": "array", "minItems": 13, "maxItems": 13,
                   "prefixItems": [{"$ref": "#/$defs/stage", "properties": {"name": {"const": n}}} for n in STAGES], "items": False},
        "outputs": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["file", "sha256", "schema"],
                                               "properties": {"file": {"type": "string"}, "sha256": X("sha256"),
                                                              "schema": {"type": ["string", "null"]}}}},
        "exit_status": {"enum": ["ok", "limited", "rejected", "failed"]}, "reason": X("reasons"),
        "warnings": {"type": "array", "items": {"type": "string"}}},
    "$defs": MD,
    "allOf": [
        {"description": "A clinical run: profile A (v1, A31), deterministic, at least one model and only validated ones.",
         "if": {"properties": {"mode": {"const": "clinical"}}},
         "then": {"properties": {"models": {"minItems": 1, "items": {"properties": {"registry_status": {"const": "validated"}}}},
                                 "environment": {"properties": {"deterministic": {"const": True},
                                                                "deployment_profile": {"const": "A_onprem"}}}}}},
        {"description": "Developer machines and RunPod only see open data and phantoms (Q5 a, 3.7).",
         "if": {"properties": {"environment": {"properties": {"deployment_profile": {"enum": ["runpod_open_data", "dev"]}}}}},
         "then": {"properties": {"study_id": {"pattern": "^(pub|phantom):"}, "mode": {"const": "research"}}}},
        {"if": {"properties": {"stages": {"prefixItems": [True] * 4 + [{"properties": {"status": {"const": "done"}}}]}}},
         "then": {"properties": {"models": {"minItems": 1}}}},
        {"description": "Any failed stage makes the run failed.",
         "if": {"properties": {"stages": {"contains": {"properties": {"status": {"const": "failed"}}}}}},
         "then": {"properties": {"exit_status": {"const": "failed"}}}},
        {"if": {"properties": {"exit_status": {"enum": ["limited", "rejected", "failed"]}}}, "then": {"properties": {"reason": {"minItems": 1}}}},
        {"if": {"properties": {"exit_status": {"const": "ok"}}}, "then": {"properties": {"reason": {"maxItems": 0}}}},
        {"description": "The doctor's review is never 'not requested' (rule 3.2): done, or skipped while awaiting review or in research.",
         "properties": {"stages": {"prefixItems": [True] * 12 + [{"anyOf": [
             {"properties": {"status": {"const": "done"}}},
             {"properties": {"status": {"const": "skipped"}, "reason": {"contains": {"enum": ["awaiting_review", "research_only"]}}}},
             {"properties": {"status": {"const": "failed"}}}]}]}}},
        {"description": "A clinical run ran QA with both passes, de-identified the volume and awaits or has the review (S18, D24).",
         "if": {"properties": {"mode": {"const": "clinical"}}},
         "then": {"properties": {"stages": {"prefixItems": [
             True,
             {"anyOf": [{"properties": {"status": {"const": "failed"}}},
                        {"required": ["passes"], "properties": {"status": {"const": "done"}, "passes": {"allOf": [
                            {"contains": {"properties": {"name": {"const": "header"}, "status": {"const": "done"}}}},
                            {"contains": {"properties": {"name": {"const": "anatomy"}, "status": {"enum": ["done", "failed"]}}}}]}}}]},
             {"properties": {"status": {"enum": ["done", "failed"]}}}] + [True] * 9 + [
             {"properties": {"status": {"enum": ["done", "skipped", "failed"]}}, "if": {"properties": {"status": {"const": "skipped"}}},
              "then": {"properties": {"reason": {"contains": {"const": "awaiting_review"}}}}}]}}}},
        {"description": "A rejected study is not analysed: no stage from segment to plugins is done (R-QA-14, S18).",
         "if": {"properties": {"exit_status": {"const": "rejected"}}},
         "then": {"properties": {"stages": {"prefixItems": [True] * 4 + [{"properties": {"status": {"not": {"const": "done"}}}}] * 7}}}},
        {"description": "ok, limited and rejected runs went through the QA stage; ok and limited runs list the result file (S18, D36).",
         "if": {"properties": {"exit_status": {"enum": ["ok", "limited", "rejected"]}}},
         "then": {"properties": {"stages": {"prefixItems": [True, {"properties": {"status": {"const": "done"}}}]}}}},
        {"if": {"properties": {"exit_status": {"enum": ["ok", "limited"]}}},
         "then": {"properties": {"outputs": {"contains": {"properties": {"schema": {"const": "ct_result.v3"}}}}}}},
        {"description": "Every run that is not failed lists the hashes of its outputs (11, D24).",
         "if": {"properties": {"exit_status": {"enum": ["ok", "limited", "rejected"]}}},
         "then": {"properties": {"outputs": {"minItems": 1}}}}]}

out = P2 / "schemas"
out.mkdir(exist_ok=True)
for name, s in (("ct_result.v3", ct), ("planner_export.v2", planner), ("run_manifest.v1", manifest)):
    (out / f"{name}.schema.json").write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("schemas written; suspect-only finding rows:", SUSPECT_ONLY)
