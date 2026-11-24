"""Build the draft dental-seg 2.0 schemas, the label-code table and the examples (Phase 0).

Run from the repository root:  python3 -I docs/phase0/tools/build_schema.py
Outputs (overwritten):
  src/dentalseg/schemas/dental-seg-2.0.schema.json            (package data)
  src/dentalseg/schemas/dental-seg-occlusion-2.0.schema.json
  src/dentalseg/schemas/dental-seg-longitudinal-2.0.schema.json
  src/dentalseg/schemas/side_table.json
  src/dentalseg/schemas/label_codes.csv
  tests/data/schema/valid/*.json
  tests/data/schema/invalid/*.json   (each named <id>__<expected rule>.json)
"""
import copy
import csv
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from dentalseg.v1map import v1_code  # noqa: E402 - the one v1 table, shared with the code (OUT-06, audit P1-07)

SCHEMA_DIR = ROOT / "src" / "dentalseg" / "schemas"
EXAMPLE_DIR = ROOT / "tests" / "data" / "schema"
DRAFT = "2.0.0-draft.5"

# ------------------------------------------------------------------ label codes
PERM = [q * 10 + t for q in (1, 2, 3, 4) for t in range(1, 9)]
PRIM = [q * 10 + t for q in (5, 6, 7, 8) for t in range(1, 6)]
SUPER = [200 + c for c in PERM]
REGIONS = {100: "base", 101: "palate", 102: "soft_tissue", 103: "artifact", 104: "torus_exostosis"}
TOOTH_CODES = PERM + PRIM + SUPER
ALL_CODES = [0] + PERM + PRIM + [99] + sorted(REGIONS) + SUPER + [255]


def label_rows():
    rows = []
    for c in ALL_CODES:
        if c == 0:
            kind, name, role = "gingiva", "gingiva", "class 0"
        elif c in PERM:
            kind, name, role = "tooth", f"permanent {c}", "positional class (jaw-dependent; side table conv-1, verified at the Phase 1 gate, G-26)"
        elif c in PRIM:
            kind, name, role = "tooth", f"primary {c}", "IGNORE (fdi_to_class, deciduous='ignore'); no class in labeler 1.1"
        elif c == 99:
            kind, name, role = "object", "object (umbrella; type in objects[])", "IGNORE"
        elif c in REGIONS:
            kind, name = "region", REGIONS[c]
            role = "IGNORE (via 99)" if c == 103 else "class 0 (gingiva)"
        elif c in SUPER:
            kind, name, role = "tooth", f"supernumerary near {c - 200}", "IGNORE (via 99)"
        else:
            kind, name, role = "unknown", "unknown", "IGNORE (via 99)"
        rows.append({"code": c, "kind": kind, "name": name, "v1_code": v1_code(c), "v1_training_role": role})
    return rows


# ------------------------------------------------------------------ shared vocabularies
NULL_REASONS = [
    "not_applicable", "single_arch_document", "no_bite_transform", "lower_arch_only", "upper_arch_only",
    "not_visible", "not_detected", "not_reliable_from_geometry", "not_derivable_from_scan", "requires_cbct",
    "requires_both_arches", "requires_colour_model", "requires_landmarks", "definition_pending",
    "not_implemented_in_this_version", "low_confidence", "partial_scan", "edentulous_site", "no_data_for_dentition",
    "not_calibrated", "not_requested", "scan_deferred", "no_previous_visit", "no_objects_of_this_type",
    "supernumerary",
]
FLAG_CODES = [
    "numbering_uncertain", "orientation_uncertain", "possibly_mirrored", "jaw_label_conflict", "jaw_label_unverified",
    "face_count_out_of_range", "partial_scan", "palatal_reference_low_confidence", "processed_scan",
    "low_tooth_confidence", "low_scan_confidence", "split_label", "arch_order_violation", "rescaled_units",
    "impression_detected", "both_arches_in_file", "chart_conflict", "chirality_conflict", "no_teeth_detected",
    "prosthesis_covers_arch", "repair_applied", "component_dropped", "supernumerary_suspected",
    "transposition_suspected", "ectopic_tooth", "primary_permanent_ambiguous", "fused_or_geminated",
    "margin_interpolated", "object_on_tooth", "scan_deferred", "possible_artifact", "low_object_confidence",
    "stable_tooth_moved", "unusual_arch_size", "arch_asymmetric", "few_teeth", "unmapped_v1_flag",
    "weld_ambiguous", "units_declared",
    "second_route_disagrees",                   # draft 5: the optional second network did not agree (G-49, D-88)
]
# Verified by the user at the Phase 1 gate (G-26): CONV-02 passed on 1709 labelled Teeth3DS+ scans
# (upper 888/888, lower 821/821 under criterion G-26; no mirror pattern among 1786 cue-checked scans). The
# content is that of conv-draft-0; the version changed with the status, so documents made under the
# unverified table say so (W06 warning on the version).
SIDE_TABLE = {"version": "conv-1", "verified": True,
              "source": "labeler 1.1 QUAD (comment: mirrors fdi.py); same content as conv-draft-0; verified on "
                        "labelled Teeth3DS+ scans (CONV-02, criterion G-26)",
              "lower": {"+x": 4, "-x": 3}, "upper": {"+x": 2, "-x": 1}}
RESTORATION = ["none", "filling_estimated", "inlay_onlay", "veneer", "full_crown", "implant_crown", "pontic",
               "temporary_crown", "prepared", "endocrown", "access_cavity", "root_remnant", "fragment"]
OBJECT_TYPES = ["scan_body", "healing_abutment", "implant_abutment", "bracket", "wire", "band", "button",
                "attachment", "bonded_retainer", "tad", "fixed_appliance", "removable_prosthesis",
                "removable_appliance", "retraction_cord", "bite_material", "other"]
FIXED_SUBTYPES = ["rpe_hyrax", "transpalatal_arch", "lingual_arch", "nance", "quad_helix",
                  "fixed_space_maintainer", "other"]
LANDMARK_FAMILIES = ["mesial", "distal", "inner", "outer", "facial_axis", "cusp", "incisal_edge_mid",
                     "central_fossa", "marginal_ridge_mesial", "marginal_ridge_distal", "cervical_zenith"]
CUSP_NAMES = ["mesio_buccal", "disto_buccal", "mesio_lingual", "disto_lingual", "buccal", "lingual", "canine_tip"]
DENTURE_LANDMARKS = ["incisive_papilla", "midpalatal_raphe", "rugae_region", "foveae_palatinae", "tuberosity_left",
                     "tuberosity_right", "hamular_notch_left", "hamular_notch_right", "retromolar_pad_left",
                     "retromolar_pad_right", "buccal_shelf_left", "buccal_shelf_right", "mylohyoid_ridge_left",
                     "mylohyoid_ridge_right", "vestibular_depth", "frenal_attachments"]
SCENE_TYPES = ["open_scan", "closed_model", "impression", "both_arches", "bite_scan", "partial", "edentulous", "mixed"]
TAGS = ["bridge", "implant", "denture", "partial", "attachments", "retainer", "deferred"]
UNITS = ["mm", "deg", "mm2", "mm3", "ratio", "percent"]


def nullable(schema):
    return {"anyOf": [schema, {"type": "null"}]}


def obj(props, required=None, extra=False):
    return {"type": "object", "properties": props, "required": list(required if required is not None else props),
            "additionalProperties": extra}


D = {
    "vec3": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
    "mat3": {"type": "array", "items": {"$ref": "#/$defs/vec3"}, "minItems": 3, "maxItems": 3},
    "mat4": {"type": "array", "minItems": 4, "maxItems": 4,
             "items": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}},
    "prob": {"type": "number", "minimum": 0, "maximum": 1},
    "label_code": {"enum": ALL_CODES},
    "scan_id": {"type": "string", "pattern": "^(?=[A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*_)[A-Za-z0-9]{4,40}_(upper|lower)[0-9]*$"},
    "tooth_code": {"enum": TOOTH_CODES},
    "fdi": {"enum": PERM + PRIM},
    "null_reasons": {"type": "object", "propertyNames": {"pattern": "^[a-z0-9_.]+$"},
                     "additionalProperties": {"enum": NULL_REASONS}},
    "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "rel_path": {"type": "string", "pattern": "^(?!/)(?!.*\\.\\.)[A-Za-z0-9_./-]+$"},
    "file_ref": obj({"file": {"$ref": "#/$defs/rel_path"}, "sha256": {"$ref": "#/$defs/sha256"}}),
    "int_array": {"type": "array", "items": {"type": "integer", "minimum": 0}},
    "array_store": {"oneOf": [
        obj({"encoding": {"const": "inline"}, "data": {"type": "array"}}),
        obj({"encoding": {"const": "sidecar"}, "file": {"$ref": "#/$defs/rel_path"}, "key": {"type": "string"},
             "sha256": {"$ref": "#/$defs/sha256"}}),
    ]},
    "metric": obj({
        "value": nullable({"type": "number"}),
        "unit": {"enum": UNITS},
        "status": nullable({"enum": ["measured", "estimated"]}),
        "definition": {"type": "string", "pattern": "^MP-[A-Z0-9-]+$"},
        "landmarks": {"type": "array", "items": {"type": "string"}},
        "ci95": nullable({"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}),
        "null_reasons": {"$ref": "#/$defs/null_reasons"},
    }),
    "confidence": obj({"value": nullable({"$ref": "#/$defs/prob"}), "calibrated": {"type": "boolean"},
                       "null_reasons": {"$ref": "#/$defs/null_reasons"}}),
    "polyline": obj({"points": {"type": "array", "items": {"$ref": "#/$defs/vec3"}, "minItems": 2},
                     "closed": {"type": "boolean"}}),
    "axis": obj({"point": {"$ref": "#/$defs/vec3"}, "direction": {"$ref": "#/$defs/vec3"}}),
    "landmark": obj({
        "id": {"type": "string", "pattern": "^L[0-9]+$"},
        "family": {"enum": LANDMARK_FAMILIES},
        "name": nullable({"enum": CUSP_NAMES}),
        "position": nullable({"$ref": "#/$defs/vec3"}),
        "confidence": nullable({"$ref": "#/$defs/prob"}),
        "provenance": nullable({"enum": ["measured", "estimated"]}),
        "null_reasons": {"$ref": "#/$defs/null_reasons"},
    }),
    "flag": obj({
        "code": {"enum": FLAG_CODES},
        "target": {"oneOf": [{"const": "scan"},
                             obj({"tooth": {"type": "integer", "minimum": 1}}),
                             obj({"object": {"type": "integer", "minimum": 1}})]},
        "severity": {"enum": ["info", "review", "refuse"]},
        "reason": {"type": "string", "maxLength": 300},
    }),
    "margin_segment": obj({"points": {"type": "array", "items": {"$ref": "#/$defs/vec3"}, "minItems": 2},
                           "visibility": {"enum": ["visible", "obscured", "interpolated"]}}),
}

D["tooth"] = obj({
    "instance_id": {"type": "integer", "minimum": 1},
    "code": {"$ref": "#/$defs/tooth_code"},
    "fdi": nullable({"$ref": "#/$defs/fdi"}),
    "nearest_fdi": nullable({"$ref": "#/$defs/fdi"}),
    "position": {"type": "integer", "minimum": 1, "maximum": 16},
    "dentition": {"enum": ["permanent", "primary"]},
    "eruption": nullable({"enum": ["erupted", "partially_erupted", "unerupted_visible"]}),
    "restoration": nullable({"enum": RESTORATION}),
    "supernumerary": {"type": "boolean"},
    "mesial_direction": {"enum": ["+x", "-x"]},
    "confidence": {"$ref": "#/$defs/confidence"},
    "centroid": {"$ref": "#/$defs/vec3"},
    "obb": obj({"center": {"$ref": "#/$defs/vec3"}, "axes": {"$ref": "#/$defs/mat3"},
                "half_extents": {"$ref": "#/$defs/vec3"}}),
    "crown_mesh": nullable({"$ref": "#/$defs/file_ref"}),
    "closed_crown": nullable({"$ref": "#/$defs/file_ref"}),
    "mesiodistal_width_mm": {"$ref": "#/$defs/metric"},
    "crown_height_mm": {"$ref": "#/$defs/metric"},
    "frame": nullable(obj({"origin": {"$ref": "#/$defs/vec3"}, "axes": {"$ref": "#/$defs/mat3"},
                           "method": {"type": "string"}, "crown_based": {"const": True}})),
    "surfaces": nullable({"$ref": "#/$defs/array_store"}),
    "gingival_margin": nullable({"$ref": "#/$defs/polyline"}),
    "zenith": nullable({"$ref": "#/$defs/vec3"}),
    "contacts": {"type": "array", "items": obj({
        "neighbour_instance_id": {"type": "integer", "minimum": 1},
        "points": {"type": "array", "items": {"$ref": "#/$defs/vec3"}},
        "gap_mm": {"$ref": "#/$defs/metric"}})},
    "landmarks": {"type": "array", "items": {"$ref": "#/$defs/landmark"}},
    "long_axis_crown": nullable(obj({"point": {"$ref": "#/$defs/vec3"}, "direction": {"$ref": "#/$defs/vec3"},
                                     "crown_based": {"const": True}})),
    "preparation": nullable(obj({
        "margin": {"type": "array", "items": {"$ref": "#/$defs/margin_segment"}, "minItems": 1},
        "insertion_axis": nullable({"$ref": "#/$defs/vec3"}),
        "undercut_map": nullable({"$ref": "#/$defs/file_ref"}),
        "reduction_map": nullable({"$ref": "#/$defs/file_ref"}),
        "null_reasons": {"$ref": "#/$defs/null_reasons"}})),
    "covered_by_objects": {"type": "array", "items": {"type": "integer", "minimum": 1}},
    "flags": {"type": "array", "items": {"enum": FLAG_CODES}},
    "null_reasons": {"$ref": "#/$defs/null_reasons"},
})

D["object"] = obj({
    "object_id": {"type": "integer", "minimum": 1},
    "type": {"enum": OBJECT_TYPES},
    "subtype": nullable({"enum": FIXED_SUBTYPES}),
    "attached_to_teeth": {"type": "array", "items": {"type": "integer", "minimum": 1}},
    "bbox": obj({"min": {"$ref": "#/$defs/vec3"}, "max": {"$ref": "#/$defs/vec3"}}),
    "axis": nullable({"$ref": "#/$defs/axis"}),
    "confidence": {"$ref": "#/$defs/confidence"},
    "mesh": nullable({"$ref": "#/$defs/file_ref"}),
    "null_reasons": {"$ref": "#/$defs/null_reasons"},
})

D["arch"] = obj({
    "protocol_version": {"type": "string"},
    "occlusal_plane_functional": nullable(obj({"point": {"$ref": "#/$defs/vec3"}, "normal": {"$ref": "#/$defs/vec3"},
                                               "landmarks": {"type": "array", "items": {"type": "string"}}})),
    "occlusal_plane_anatomical": nullable(obj({"point": {"$ref": "#/$defs/vec3"}, "normal": {"$ref": "#/$defs/vec3"},
                                               "landmarks": {"type": "array", "items": {"type": "string"}}})),
    "arch_curve": nullable(obj({"fit": {"type": "string"},
                                "points": {"type": "array", "items": {"$ref": "#/$defs/vec3"}, "minItems": 2}})),
    "dental_midline": nullable({"$ref": "#/$defs/vec3"}),
    "widths": obj({"intercanine": {"$ref": "#/$defs/metric"}, "interpremolar": {"$ref": "#/$defs/metric"},
                   "intermolar": {"$ref": "#/$defs/metric"}}),
    "arch_depth": {"$ref": "#/$defs/metric"},
    "arch_perimeter": {"$ref": "#/$defs/metric"},
    "sum_md_widths": {"$ref": "#/$defs/metric"},
    "space_analysis": {"type": "array", "items": obj({
        "segment": {"enum": ["right_posterior", "anterior", "left_posterior"]},
        "available": {"$ref": "#/$defs/metric"}, "required": {"$ref": "#/$defs/metric"},
        "discrepancy": {"$ref": "#/$defs/metric"}})},
    "crowding_mm": {"$ref": "#/$defs/metric"},
    "spacing_mm": {"$ref": "#/$defs/metric"},
    "little_irregularity_mm": {"$ref": "#/$defs/metric"},
    "curve_of_spee": nullable(obj({"left": {"$ref": "#/$defs/metric"}, "right": {"$ref": "#/$defs/metric"},
                                   "mean": {"$ref": "#/$defs/metric"},
                                   "molars_used": {"type": "array", "items": {"$ref": "#/$defs/fdi"}},
                                   "incisor_point": nullable({"$ref": "#/$defs/vec3"}),
                                   "null_reasons": {"$ref": "#/$defs/null_reasons"}})),
    "curve_of_wilson": {"$ref": "#/$defs/metric"},
    "tooth_angles": {"type": "array", "items": obj({
        "instance_id": {"type": "integer", "minimum": 1},
        "rotation_deg": {"$ref": "#/$defs/metric"}, "tip_deg": {"$ref": "#/$defs/metric"},
        "torque_deg": {"$ref": "#/$defs/metric"}})},
    "symmetry": {"type": "array", "items": obj({
        "pair": {"type": "array", "items": {"$ref": "#/$defs/fdi"}, "minItems": 2, "maxItems": 2},
        "difference_mm": {"$ref": "#/$defs/metric"}})},
    "leeway_inputs": nullable({"type": "object"}),
    "null_reasons": {"$ref": "#/$defs/null_reasons"},
})

D["edentulous"] = obj({
    "state": nullable({"enum": ["none", "partial", "complete"]}),
    "ridge_crest": nullable({"$ref": "#/$defs/polyline"}),
    "ridge_profile": nullable({"$ref": "#/$defs/file_ref"}),
    "saddles": {"type": "array", "items": obj({"from_site": {"$ref": "#/$defs/fdi"}, "to_site": {"$ref": "#/$defs/fdi"},
                                                "length_mm": {"$ref": "#/$defs/metric"}})},
    "kennedy": nullable(obj({"class": nullable({"enum": ["I", "II", "III", "IV"]}),
                             "modifications": nullable({"type": "integer", "minimum": 0}),
                             "status": {"const": "estimated"},
                             "assumptions": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                             "override": nullable({"enum": ["I", "II", "III", "IV"]}),
                             "null_reasons": {"$ref": "#/$defs/null_reasons"}})),
    "surveying": nullable(obj({"path_of_insertion": {"$ref": "#/$defs/vec3"},
                               "survey_line": nullable({"$ref": "#/$defs/file_ref"}),
                               "undercut_maps": obj({"0.25": nullable({"$ref": "#/$defs/file_ref"}),
                                                     "0.5": nullable({"$ref": "#/$defs/file_ref"}),
                                                     "0.75": nullable({"$ref": "#/$defs/file_ref"})}),
                               "guide_plane_candidates": {"type": "array", "items": {"type": "object"}},
                               "null_reasons": {"$ref": "#/$defs/null_reasons"}})),
    "denture_landmarks": {"type": "array", "items": obj({
        "name": {"enum": DENTURE_LANDMARKS},
        "geometry": {"oneOf": [{"$ref": "#/$defs/vec3"}, {"$ref": "#/$defs/polyline"}]},
        "confidence": {"$ref": "#/$defs/prob"},
        "provenance": {"enum": ["measured", "estimated"]}})},
    "vibrating_line": {"type": "null"},
    "null_reasons": {"$ref": "#/$defs/null_reasons"},
})

SCAN_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "dental-seg-2.0.schema.json",
    "title": "dental-seg per-scan result 2.0 (Phase 0 draft)",
    "description": "One document per arch scan. v1 keys labels, instances, face_labels, meta.status, "
                   "meta.prosthesis_code keep their v1 meaning (D-01..D-03). Geometry in the input frame, mm. "
                   "Semantic rules beyond JSON Schema are enforced by validate.py (rules R01..R18).",
    "type": "object",
    "additionalProperties": False,
    "required": ["schema", "schema_draft", "scan_id", "id_patient", "jaw", "labels", "instances", "face_labels",
                 "object_instances", "face_instances", "face_object_instances", "tags", "meta", "mesh", "frames",
                 "scene", "per_vertex", "teeth", "objects", "regions", "arch", "edentulous", "occlusion",
                 "longitudinal", "quality", "provenance", "null_reasons"],
    "properties": {
        "schema": {"const": "dental-seg/2.0"},
        "schema_draft": {"type": "string"},
        "scan_id": {"$ref": "#/$defs/scan_id"},
        "id_patient": {"type": "string", "pattern": "^(?=.*[A-Za-z])[A-Za-z0-9]{4,40}$"},
        "jaw": {"enum": ["upper", "lower"]},
        "labels": {"type": "array", "items": {"$ref": "#/$defs/label_code"}},
        "instances": {"$ref": "#/$defs/int_array"},
        "face_labels": {"type": "array", "items": {"$ref": "#/$defs/label_code"}},
        "object_instances": {"$ref": "#/$defs/int_array"},
        "face_instances": {"$ref": "#/$defs/int_array"},
        "face_object_instances": {"$ref": "#/$defs/int_array"},
        "tags": {"type": "array", "items": {"enum": TAGS}, "uniqueItems": True},
        "meta": obj({
            "status": {"enum": ["auto", "draft", "labeled", "reviewed"]},
            "prosthesis_code": {"const": 99},
            "producer": obj({"tool": {"type": "string"}, "version": {"type": "string"}}),
            "deferred_reason": nullable({"enum": ["primary_or_supernumerary", "prosthesis_covers_arch",
                                                  "orientation_uncertain", "other"]}),
            "annotation": nullable(obj({"labeler": nullable({"type": "string", "maxLength": 24}),
                                        "active_seconds": nullable({"type": "number", "minimum": 0}),
                                        "edited_vertices": nullable({"type": "integer", "minimum": 0}),
                                        "tool_version": nullable({"type": "string", "maxLength": 16}),
                                        "null_reasons": {"$ref": "#/$defs/null_reasons"}})),
            "null_reasons": {"$ref": "#/$defs/null_reasons"},
        }),
        "mesh": obj({
            "format": {"enum": ["stl", "ply", "obj", "off", "3mf"]},
            "units_detected": nullable({"enum": ["mm", "cm", "inch", "um", "m"]}),
            "scale_to_mm": nullable({"type": "number", "exclusiveMinimum": 0}),
            "rescaled": {"type": "boolean"},
            "n_vertices": {"type": "integer", "minimum": 0},
            "n_faces": {"type": "integer", "minimum": 0},
            "welded": {"type": "boolean"},
            "vertex_map": nullable({"$ref": "#/$defs/array_store"}),
            "components": nullable(obj({"count": {"type": "integer", "minimum": 1},     # null: not measured (draft 4)
                                        "dropped": {"type": "array", "items": obj({"faces": {"type": "integer"},
                                                                                   "reason": {"type": "string"}})}})),
            "added_geometry": obj({"faces": {"type": "integer", "minimum": 0},
                                   "file": nullable({"$ref": "#/$defs/file_ref"})}),
            "colour_present": {"type": "boolean"},
            "null_reasons": {"$ref": "#/$defs/null_reasons"},
        }),
        "frames": obj({
            "to_canonical": {"$ref": "#/$defs/mat4"},
            "from_canonical": {"$ref": "#/$defs/mat4"},
            "side_table_version": {"type": "string"},
            "orientation": obj({
                "method": {"type": "string"},
                "cues": {"type": "array", "minItems": 2, "items": obj({"name": {"type": "string"},
                                                                         "agrees": {"type": "boolean"}})},
                "cues_agree": {"type": "boolean"},
                "candidate_poses": {"type": "integer", "minimum": 1},
                "uncertain": {"type": "boolean"}}),
        }),
        "scene": obj({
            "scene_type": nullable({"enum": SCENE_TYPES}),                  # null: not classified (draft 4)
            "edentulous": nullable({"enum": ["none", "partial", "complete"]}),
            "partial": nullable({"type": "boolean"}),                       # null: not classified (draft 4)
            "processed_by_software": nullable({"type": "boolean"}),
            "null_reasons": {"$ref": "#/$defs/null_reasons"},
        }),
        "per_vertex": obj({"probability": nullable({"$ref": "#/$defs/array_store"}),
                           "uncertain": nullable({"$ref": "#/$defs/array_store"}),
                           "null_reasons": {"$ref": "#/$defs/null_reasons"}}),
        "teeth": {"type": "array", "items": {"$ref": "#/$defs/tooth"}},
        "objects": {"type": "array", "items": {"$ref": "#/$defs/object"}},
        "regions": {"type": "array", "items": obj({"code": {"enum": sorted(REGIONS)},
                                                    "name": {"enum": list(REGIONS.values())},
                                                    "face_count": {"type": "integer", "minimum": 0}})},
        "arch": nullable({"$ref": "#/$defs/arch"}),
        "edentulous": {"$ref": "#/$defs/edentulous"},
        "occlusion": nullable({"type": "array", "items": {"$ref": "#/$defs/file_ref"}, "minItems": 1}),
        "longitudinal": nullable({"type": "array", "items": {"$ref": "#/$defs/file_ref"}, "minItems": 1}),
        "quality": obj({
            "confidence_scan": {"$ref": "#/$defs/confidence"},
            "bad_scan_definition": obj({"spill_gingival_mm": {"type": "number", "exclusiveMinimum": 0},
                                        "spill_interproximal_mm": {"type": "number", "exclusiveMinimum": 0},
                                        "provisional": {"type": "boolean"}}),
            "flags": {"type": "array", "items": {"$ref": "#/$defs/flag"}},
            "repairs": nullable({"type": "array",                           # null: the mesh was not inspected (draft 4)
                                 "items": obj({"op": {"type": "string"}, "count": {"type": "integer"}})}),
            "auto_fixes": {"type": "array", "items": obj({"op": {"type": "string"}, "detail": {"type": "string"}})},
        }),
        "provenance": obj({
            "input_sha256": {"$ref": "#/$defs/sha256"},
            "code_version": {"type": "string"},
            "model": nullable(obj({"name": {"type": "string"}, "sha256": {"$ref": "#/$defs/sha256"},
                                   "licence_note": {"type": "string"}})),
            "config_sha256": {"$ref": "#/$defs/sha256"},
            "second_route": nullable(obj({"name": {"type": "string"}, "sha256": {"$ref": "#/$defs/sha256"},   # draft 5
                                          "licence_note": {"type": "string"}, "agrees": {"type": "boolean"}})),
            "runtime_s": {"type": "number", "minimum": 0},
            "device": {"enum": ["cpu", "gpu"]},
            "seed": nullable({"type": "integer"}),
            "null_reasons": {"$ref": "#/$defs/null_reasons"},
        }),
        "null_reasons": {"$ref": "#/$defs/null_reasons"},
    },
    "$defs": D,
}

PAIR_DEFS = {k: D[k] for k in ("vec3", "mat4", "prob", "fdi", "tooth_code", "scan_id", "null_reasons", "sha256",
                               "rel_path", "file_ref", "metric")}
SCAN_REF = obj({"scan_id": {"$ref": "#/$defs/scan_id"},
                "sha256": {"$ref": "#/$defs/sha256"}})
SIDE = obj({"angle_class": nullable({"enum": ["I", "II", "III"]}), "offset_mm": {"$ref": "#/$defs/metric"},
            "null_reasons": {"$ref": "#/$defs/null_reasons"}})

OCCLUSION_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "dental-seg-occlusion-2.0.schema.json",
    "title": "dental-seg both-arch result 2.0 (Phase 0 draft)",
    "type": "object", "additionalProperties": False,
    "required": ["schema", "schema_draft", "pair_id", "upper", "lower", "bite_transform", "contact_threshold_mm",
                 "contacts", "overjet_mm", "overbite_mm", "overbite_percent", "midline_deviation_mm",
                 "molar_relationship", "canine_relationship", "crossbite_teeth", "open_bite", "bolton_anterior",
                 "bolton_overall", "clearance_map", "edentulous_interarch", "null_reasons"],
    "properties": {
        "schema": {"const": "dental-seg-occlusion/2.0"},
        "schema_draft": {"type": "string"},
        "pair_id": {"type": "string", "pattern": "^[A-Za-z0-9_]+$"},
        "upper": SCAN_REF, "lower": SCAN_REF,
        "bite_transform": nullable(obj({"lower_to_upper": {"$ref": "#/$defs/mat4"},
                                        "source": {"enum": ["scanner_export", "shared_frame", "buccal_bite_scan",
                                                            "manual", "articulator"]}})),
        "contact_threshold_mm": {"type": "number", "exclusiveMinimum": 0},
        "contacts": {"type": "array", "items": obj({"upper_code": {"$ref": "#/$defs/tooth_code"},
                                                     "lower_code": {"$ref": "#/$defs/tooth_code"},
                                                     "points": {"type": "array", "items": {"$ref": "#/$defs/vec3"}},
                                                     "min_distance_mm": {"type": "number"}})},
        "overjet_mm": {"$ref": "#/$defs/metric"},
        "overbite_mm": {"$ref": "#/$defs/metric"},
        "overbite_percent": {"$ref": "#/$defs/metric"},
        "midline_deviation_mm": {"$ref": "#/$defs/metric"},
        "molar_relationship": obj({"left": SIDE, "right": SIDE}),
        "canine_relationship": obj({"left": SIDE, "right": SIDE}),
        "crossbite_teeth": {"type": "array", "items": {"$ref": "#/$defs/fdi"}},
        "open_bite": nullable({"type": "boolean"}),
        "bolton_anterior": {"$ref": "#/$defs/metric"},
        "bolton_overall": {"$ref": "#/$defs/metric"},
        "clearance_map": nullable({"$ref": "#/$defs/file_ref"}),
        "edentulous_interarch": nullable({"$ref": "#/$defs/file_ref"}),
        "null_reasons": {"$ref": "#/$defs/null_reasons"},
    },
    "$defs": PAIR_DEFS,
}

MOVE = obj({"mesial": {"$ref": "#/$defs/metric"}, "buccal": {"$ref": "#/$defs/metric"},
            "extrusion": {"$ref": "#/$defs/metric"}})
ROT = obj({"tip": {"$ref": "#/$defs/metric"}, "torque": {"$ref": "#/$defs/metric"},
           "rotation": {"$ref": "#/$defs/metric"}})
LONG_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "dental-seg-longitudinal-2.0.schema.json",
    "title": "dental-seg two-visit result 2.0 (Phase 0 draft)",
    "type": "object", "additionalProperties": False,
    "required": ["schema", "schema_draft", "pair_id", "jaw", "earlier", "later", "identity", "reference",
                 "movements", "wear_maps", "recession_maps", "null_reasons"],
    "properties": {
        "schema": {"const": "dental-seg-longitudinal/2.0"},
        "schema_draft": {"type": "string"},
        "pair_id": {"type": "string", "pattern": "^[A-Za-z0-9_]+$"},
        "jaw": {"enum": ["upper", "lower"]},
        "earlier": SCAN_REF, "later": SCAN_REF,
        "identity": {"type": "array", "items": obj({"code": {"$ref": "#/$defs/tooth_code"},
                                                     "earlier_instance_id": {"type": "integer", "minimum": 1},
                                                     "later_instance_id": {"type": "integer", "minimum": 1}})},
        "reference": obj({
            "relative_to": {"enum": ["palatal", "stable_teeth", "bone"]},
            "region": nullable({"$ref": "#/$defs/file_ref"}),
            "stable_teeth": {"type": "array", "items": {"$ref": "#/$defs/fdi"}},
            "residual_mad_mm": nullable({"type": "number", "minimum": 0}),
            "threshold_mm": nullable({"type": "number", "exclusiveMinimum": 0}),
            "spans_expansion": nullable({"type": "boolean"}),
            "palatal_reference_low_confidence": {"type": "boolean"},
            "null_reasons": {"$ref": "#/$defs/null_reasons"}}),
        "movements": {"type": "array", "items": obj({"code": {"$ref": "#/$defs/tooth_code"},
                                                      "translation_mm": MOVE, "rotation_deg": ROT,
                                                      "tooth_residual_rms_mm": {"type": "number", "minimum": 0}})},
        "wear_maps": nullable({"$ref": "#/$defs/file_ref"}),
        "recession_maps": nullable({"$ref": "#/$defs/file_ref"}),
        "null_reasons": {"$ref": "#/$defs/null_reasons"},
    },
    "$defs": PAIR_DEFS,
}

# ------------------------------------------------------------------ examples
H = "0" * 63 + "1"   # placeholder hashes (not real files)
I4 = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
I3 = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def metric(value, unit="mm", status="measured", definition="MP-TBD", landmarks=(), reason=None):
    m = {"value": value, "unit": unit, "status": status if value is not None else None, "definition": definition,
         "landmarks": list(landmarks), "ci95": None, "null_reasons": {"ci95": "not_calibrated"}}
    if value is None:
        m["null_reasons"]["value"] = reason or "not_implemented_in_this_version"
        m["null_reasons"]["status"] = reason or "not_implemented_in_this_version"
    return m


def tooth(iid, code, fdi, position, mesial, centroid, dentition="permanent", restoration="none",
          supernumerary=False, eruption="erupted", preparation=None, covered=()):
    t = {
        "instance_id": iid, "code": code, "fdi": None if supernumerary else fdi,
        "nearest_fdi": fdi if supernumerary else None, "position": position, "dentition": dentition,
        "eruption": eruption, "restoration": restoration, "supernumerary": supernumerary,
        "mesial_direction": mesial,
        "confidence": {"value": 0.93, "calibrated": False, "null_reasons": {}},
        "centroid": centroid,
        "obb": {"center": centroid, "axes": I3, "half_extents": [3.5, 3.0, 4.5]},
        "crown_mesh": {"file": f"teeth/EXAMPLE_i{iid}.ply", "sha256": H},
        "closed_crown": None,
        "mesiodistal_width_mm": metric(None, definition="MP-TOOTH-MD-WIDTH", reason="requires_landmarks"),
        "crown_height_mm": metric(None, definition="MP-TOOTH-CROWN-HEIGHT", reason="requires_landmarks"),
        "frame": None, "surfaces": None,
        "gingival_margin": {"points": [[centroid[0] - 1, centroid[1], centroid[2] - 4],
                                       [centroid[0] + 1, centroid[1], centroid[2] - 4]], "closed": False},
        "zenith": None, "contacts": [], "landmarks": [], "long_axis_crown": None,
        "preparation": preparation, "covered_by_objects": list(covered), "flags": [],
        "null_reasons": {"closed_crown": "not_implemented_in_this_version", "frame": "requires_landmarks",
                         "surfaces": "not_implemented_in_this_version", "zenith": "requires_landmarks",
                         "long_axis_crown": "requires_landmarks"},
    }
    t["null_reasons"]["fdi" if supernumerary else "nearest_fdi"] = "supernumerary" if supernumerary else "not_applicable"
    if preparation is None:
        t["null_reasons"]["preparation"] = "not_applicable"
    return t


def empty_arch(jaw):
    a = {
        "protocol_version": "MP-draft-0",
        "occlusal_plane_functional": None, "occlusal_plane_anatomical": None, "arch_curve": None,
        "dental_midline": None,
        "widths": {k: metric(None, definition=f"MP-ARCH-W-{k.upper()}", reason="requires_landmarks")
                   for k in ("intercanine", "interpremolar", "intermolar")},
        "arch_depth": metric(None, definition="MP-ARCH-DEPTH", reason="requires_landmarks"),
        "arch_perimeter": metric(None, definition="MP-ARCH-PERIMETER", reason="requires_landmarks"),
        "sum_md_widths": metric(None, definition="MP-ARCH-SUM-MD", reason="requires_landmarks"),
        "space_analysis": [],
        "crowding_mm": metric(None, definition="MP-ARCH-CROWDING", reason="requires_landmarks"),
        "spacing_mm": metric(None, definition="MP-ARCH-SPACING", reason="requires_landmarks"),
        "little_irregularity_mm": metric(None, definition="MP-ARCH-LII", reason="requires_landmarks"),
        "curve_of_spee": None,
        "curve_of_wilson": metric(None, definition="MP-ARCH-WILSON", reason="definition_pending"),
        "tooth_angles": [], "symmetry": [], "leeway_inputs": None,
        "null_reasons": {"occlusal_plane_functional": "requires_landmarks",
                         "occlusal_plane_anatomical": "requires_landmarks", "arch_curve": "requires_landmarks",
                         "dental_midline": "requires_landmarks", "leeway_inputs": "no_data_for_dentition",
                         "curve_of_spee": "lower_arch_only" if jaw == "upper" else "requires_landmarks"},
    }
    return a


def no_edentulous():
    return {"state": "none", "ridge_crest": None, "ridge_profile": None, "saddles": [], "kennedy": None,
            "surveying": None, "denture_landmarks": [], "vibrating_line": None,
            "null_reasons": {"ridge_crest": "not_applicable", "ridge_profile": "not_applicable",
                             "kennedy": "not_applicable", "surveying": "not_requested",
                             "vibrating_line": "not_derivable_from_scan"}}


def base_doc(scan_id, jaw, labels, instances, face_labels, face_instances, obj_inst, face_obj_inst):
    return {
        "schema": "dental-seg/2.0", "schema_draft": DRAFT, "scan_id": scan_id, "id_patient": scan_id.split("_")[0],
        "jaw": jaw, "labels": labels, "instances": instances, "face_labels": face_labels,
        "object_instances": obj_inst, "face_instances": face_instances, "face_object_instances": face_obj_inst,
        "tags": [],
        "meta": {"status": "auto", "prosthesis_code": 99, "producer": {"tool": "dental-seg", "version": "0.0.0"},
                 "deferred_reason": None, "annotation": None,
                 "null_reasons": {"deferred_reason": "not_applicable", "annotation": "not_applicable"}},
        "mesh": {"format": "ply", "units_detected": "mm", "scale_to_mm": 1.0, "rescaled": False,
                 "n_vertices": len(labels), "n_faces": len(face_labels), "welded": False, "vertex_map": None,
                 "components": {"count": 1, "dropped": []}, "added_geometry": {"faces": 0, "file": None},
                 "colour_present": False,
                 "null_reasons": {"vertex_map": "not_applicable", "added_geometry.file": "not_applicable"}},
        "frames": {"to_canonical": I4, "from_canonical": I4, "side_table_version": SIDE_TABLE["version"],
                   "orientation": {"method": "normal_sum+curvature", "cues": [{"name": "normal_sum", "agrees": True},
                                                                            {"name": "cusp_curvature", "agrees": True}],
                                   "cues_agree": True, "candidate_poses": 1, "uncertain": False}},
        "scene": {"scene_type": "open_scan", "edentulous": "none", "partial": False, "processed_by_software": None,
                  "null_reasons": {"processed_by_software": "not_implemented_in_this_version"}},
        "per_vertex": {"probability": {"encoding": "inline", "data": [0.99] * len(labels)},
                       "uncertain": {"encoding": "inline", "data": [0] * len(labels)}, "null_reasons": {}},
        "teeth": [], "objects": [], "regions": [],
        "arch": empty_arch(jaw), "edentulous": no_edentulous(),
        "occlusion": None, "longitudinal": None,
        "quality": {"confidence_scan": {"value": None, "calibrated": False, "null_reasons": {"value": "not_calibrated"}},
                    "bad_scan_definition": {"spill_gingival_mm": 1.0, "spill_interproximal_mm": 0.5,
                                            "provisional": True},
                    "flags": [], "repairs": [], "auto_fixes": []},
        "provenance": {"input_sha256": H, "code_version": "0.0.0", "model": {"name": "teeth3ds_v1", "sha256": H,
                                                                              "licence_note": "see docs/licenses.md"},
                       "config_sha256": H, "second_route": None, "runtime_s": 9.5, "device": "cpu", "seed": 0,
                       "null_reasons": {"second_route": "not_requested"}},
        "null_reasons": {"occlusion": "single_arch_document", "longitudinal": "no_previous_visit"},
    }


def example_lower():
    # vertices: 0-3 gingiva, 4-6 tooth 41, 7-9 tooth 31, 10-11 attachment on 41, 12 soft tissue, 13 artifact
    labels = [0, 0, 0, 0, 41, 41, 41, 31, 31, 31, 99, 99, 102, 103]
    inst = [0, 0, 0, 0, 1, 1, 1, 2, 2, 2, 0, 0, 0, 0]
    oinst = [0] * 10 + [1, 1, 0, 0]
    face_labels = [0, 0, 41, 41, 31, 31, 99, 102]
    finst = [0, 0, 1, 1, 2, 2, 0, 0]
    foinst = [0, 0, 0, 0, 0, 0, 1, 0]
    d = base_doc("EXAMPLE1_lower", "lower", labels, inst, face_labels, finst, oinst, foinst)
    d["tags"] = ["attachments"]
    d["teeth"] = [tooth(1, 41, 41, 1, "-x", [2.7, 20.0, 8.0], covered=[1]),
                  tooth(2, 31, 31, 9, "+x", [-2.7, 20.0, 8.0])]
    d["objects"] = [{"object_id": 1, "type": "attachment", "subtype": None, "attached_to_teeth": [1],
                     "bbox": {"min": [2.0, 21.0, 7.0], "max": [3.5, 22.0, 9.0]}, "axis": None,
                     "confidence": {"value": 0.8, "calibrated": False, "null_reasons": {}}, "mesh": None,
                     "null_reasons": {"subtype": "not_applicable", "axis": "not_applicable",
                                      "mesh": "not_requested"}}]
    d["regions"] = [{"code": 102, "name": "soft_tissue", "face_count": 1}]
    d["arch"]["curve_of_spee"] = {
        "left": metric(1.6, definition="MP-ARCH-SPEE"), "right": metric(1.9, definition="MP-ARCH-SPEE"),
        "mean": metric(1.75, definition="MP-ARCH-SPEE"), "molars_used": [37, 47], "incisor_point": [0.0, 22.0, 9.5],
        "null_reasons": {}}
    del d["arch"]["null_reasons"]["curve_of_spee"]
    d["quality"]["flags"] = [{"code": "low_tooth_confidence", "target": {"tooth": 2}, "severity": "review",
                              "reason": "tooth 31 below the review threshold"}]
    return d


def example_upper_mixed():
    # 11, mesiodens 211, 21, primary 55, prepared 16
    labels = [0, 0, 11, 11, 211, 211, 21, 21, 55, 55, 16, 16, 101]
    inst = [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 0]
    face_labels = [0, 11, 211, 21, 55, 16, 101]
    finst = [0, 1, 2, 3, 4, 5, 0]
    d = base_doc("EXAMPLE2_upper", "upper", labels, inst, face_labels, finst, [0] * len(labels),
                 [0] * len(face_labels))
    d["tags"] = ["deferred"]
    d["meta"]["deferred_reason"] = "primary_or_supernumerary"
    d["meta"]["null_reasons"] = {"annotation": "not_applicable"}
    prep = {"margin": [{"points": [[-20.0, 0.0, -6.0], [-21.0, 2.0, -6.0]], "visibility": "visible"},
                       {"points": [[-21.0, 2.0, -6.0], [-22.0, 0.0, -6.5]], "visibility": "interpolated"}],
            "insertion_axis": [0.0, 0.0, -1.0], "undercut_map": None, "reduction_map": None,
            "null_reasons": {"undercut_map": "not_implemented_in_this_version", "reduction_map": "no_bite_transform"}}
    d["teeth"] = [
        tooth(1, 11, 11, 9, "+x", [-4.3, 22.0, -8.0]),
        tooth(2, 211, 11, 9, "+x", [0.0, 23.0, -6.0], supernumerary=True, eruption="partially_erupted"),
        tooth(3, 21, 21, 1, "-x", [4.3, 22.0, -8.0]),
        tooth(4, 55, 55, 13, "+x", [-19.0, 5.0, -7.0], dentition="primary"),
        tooth(5, 16, 16, 14, "+x", [-21.0, 1.0, -7.0], restoration="prepared", preparation=prep),
    ]
    d["regions"] = [{"code": 101, "name": "palate", "face_count": 1}]
    d["quality"]["flags"] = [{"code": "numbering_uncertain", "target": "scan", "severity": "review",
                              "reason": "primary 55 coexists with 16; mixed dentition"},
                             {"code": "second_route_disagrees", "target": "scan", "severity": "review",
                              "reason": "the second route (cand_b) numbers differently: 55/15"}]
    d["provenance"]["second_route"] = {"name": "cand_b", "sha256": H, "licence_note": "see docs/licenses.md",
                                       "agrees": False}                     # draft 5 (G-49, D-88)
    d["provenance"]["null_reasons"].pop("second_route")
    return d


def example_upper_edentulous():
    labels = [0, 0, 0, 0, 101, 101]
    face_labels = [0, 0, 101]
    d = base_doc("EXAMPLE3_upper", "upper", labels, [0] * 6, face_labels, [0] * 3, [0] * 6, [0] * 3)
    d["scene"]["scene_type"] = "edentulous"
    d["scene"]["edentulous"] = "complete"
    d["regions"] = [{"code": 101, "name": "palate", "face_count": 1}]
    d["arch"] = None
    d["null_reasons"]["arch"] = "edentulous_site"
    d["edentulous"] = {
        "state": "complete",
        "ridge_crest": {"points": [[-22.0, 0.0, -5.0], [0.0, 25.0, -5.0], [22.0, 0.0, -5.0]], "closed": False},
        "ridge_profile": None, "saddles": [], "kennedy": None, "surveying": None,
        "denture_landmarks": [{"name": "incisive_papilla", "geometry": [0.0, 20.0, -9.0], "confidence": 0.7,
                               "provenance": "estimated"}],
        "vibrating_line": None,
        "null_reasons": {"ridge_profile": "not_implemented_in_this_version", "kennedy": "not_applicable",
                         "surveying": "not_requested", "vibrating_line": "not_derivable_from_scan"},
    }
    return d


def example_occlusion():
    m = lambda v, d: metric(v, definition=d)
    side = lambda c: {"angle_class": c, "offset_mm": m(0.5, "MP-OCC-MOLAR-OFFSET"), "null_reasons": {}}
    return {
        "schema": "dental-seg-occlusion/2.0", "schema_draft": DRAFT, "pair_id": "EXAMPLE1_bite",
        "upper": {"scan_id": "EXAMPLE1_upper", "sha256": H}, "lower": {"scan_id": "EXAMPLE1_lower", "sha256": H},
        "bite_transform": {"lower_to_upper": I4, "source": "shared_frame"},
        "contact_threshold_mm": 0.1,
        "contacts": [{"upper_code": 16, "lower_code": 46, "points": [[-21.0, 1.0, 0.0]], "min_distance_mm": 0.02}],
        "overjet_mm": m(2.5, "MP-OCC-OVERJET"), "overbite_mm": m(2.0, "MP-OCC-OVERBITE"),
        "overbite_percent": metric(25.0, unit="percent", definition="MP-OCC-OVERBITE-PCT"),
        "midline_deviation_mm": m(0.4, "MP-OCC-MIDLINE"),
        "molar_relationship": {"left": side("I"), "right": side("II")},
        "canine_relationship": {"left": side("I"), "right": side("I")},
        "crossbite_teeth": [], "open_bite": False,
        "bolton_anterior": metric(77.2, unit="percent", definition="MP-BOLTON-ANT"),
        "bolton_overall": metric(91.3, unit="percent", definition="MP-BOLTON-ALL"),
        "clearance_map": None, "edentulous_interarch": None,
        "null_reasons": {"clearance_map": "not_requested", "edentulous_interarch": "not_applicable"},
    }


def example_longitudinal(jaw="upper"):
    z = lambda d: metric(0.0, definition=d)
    return {
        "schema": "dental-seg-longitudinal/2.0", "schema_draft": DRAFT, "pair_id": "EXAMPLE2_visits_1_2",
        "jaw": jaw, "earlier": {"scan_id": f"EXAMPLE2_{jaw}", "sha256": H},
        "later": {"scan_id": f"EXAMPLE2_{jaw}2", "sha256": H},
        "identity": [{"code": 11, "earlier_instance_id": 1, "later_instance_id": 1}],
        "reference": {"relative_to": "palatal", "region": {"file": "regions/EXAMPLE2_palatal.ply", "sha256": H},
                      "stable_teeth": [], "residual_mad_mm": 0.21, "threshold_mm": 0.4, "spans_expansion": False,
                      "palatal_reference_low_confidence": False, "null_reasons": {}},
        "movements": [{"code": 11,
                       "translation_mm": {"mesial": z("MP-MOVE-MESIAL"), "buccal": z("MP-MOVE-BUCCAL"),
                                          "extrusion": z("MP-MOVE-EXTRUSION")},
                       "rotation_deg": {"tip": metric(1.0, unit="deg", definition="MP-MOVE-TIP"),
                                        "torque": metric(0.0, unit="deg", definition="MP-MOVE-TORQUE"),
                                        "rotation": metric(None, unit="deg", definition="MP-MOVE-ROTATION",
                                                           reason="definition_pending")},
                       "tooth_residual_rms_mm": 0.05}],
        "wear_maps": None, "recession_maps": None,
        "null_reasons": {"wear_maps": "not_requested", "recession_maps": "not_requested"},
    }


def invalid_examples(lower, upper, edent, occl, longi):
    """(name, expected rule, document)."""
    out = []

    def mut(name, rule, base, fn):
        d = copy.deepcopy(base)
        fn(d)
        out.append((name, rule, d))

    mut("I01_fdi19_in_labels", "SCHEMA", lower, lambda d: d["labels"].__setitem__(4, 19))
    mut("I02_supernumerary_255_as_tooth", "SCHEMA", upper,
        lambda d: (d["teeth"][1].__setitem__("code", 255)))
    mut("I03_wrong_mesial_direction", "R05", lower, lambda d: d["teeth"][0].__setitem__("mesial_direction", "+x"))
    mut("I04_null_without_reason", "R09", lower,
        lambda d: d["teeth"][0]["null_reasons"].pop("frame"))
    mut("I05_reason_without_null", "R09", lower,
        lambda d: d["teeth"][0]["null_reasons"].__setitem__("centroid", "not_visible"))
    mut("I06_mirror_in_transform", "R10", lower,
        lambda d: d["frames"].__setitem__("to_canonical", [[-1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]))
    mut("I07_position_vs_side_table", "W06", lower, lambda d: d["teeth"][0].__setitem__("position", 9))
    mut("I08_tooth_from_other_jaw", "R04", lower, lambda d: (
        d["teeth"][1].update({"code": 21, "fdi": 21, "mesial_direction": "-x"}),
        [d["labels"].__setitem__(i, 21) for i in (7, 8, 9)],
        [d["face_labels"].__setitem__(i, 21) for i in (4, 5)]))
    mut("I09_date_in_output", "R12", lower,
        lambda d: d["quality"]["flags"][0].__setitem__("reason", "scanned 2099-01-15, low confidence"))
    mut("I10_label_count_mismatch", "R01", lower, lambda d: d["labels"].append(0))
    mut("I11_tooth_on_complete_edentulous", "R14", edent, lambda d: (
        d["teeth"].append(tooth(1, 11, 11, 9, "+x", [0.0, 20.0, -6.0])),
        [d["labels"].__setitem__(i, 11) for i in (0, 1)], [d["instances"].__setitem__(i, 1) for i in (0, 1)]))
    mut("I12_spee_on_upper_arch", "R16", upper, lambda d: (
        d["arch"].__setitem__("curve_of_spee", copy.deepcopy(lower["arch"]["curve_of_spee"])),
        d["arch"]["null_reasons"].pop("curve_of_spee")))
    mut("I13_vibrating_line_claimed", "SCHEMA", edent,
        lambda d: (d["edentulous"].__setitem__("vibrating_line", {"points": [[0, 0, 0], [1, 0, 0]], "closed": False}),
                   d["edentulous"]["null_reasons"].pop("vibrating_line")))
    mut("I14_primary_marked_permanent", "R07", upper, lambda d: d["teeth"][3].__setitem__("dentition", "permanent"))
    mut("I15_v1_key_missing", "SCHEMA", lower, lambda d: d.pop("face_labels"))
    mut("I16_tooth_id_not_in_instances", "R03", lower, lambda d: d["teeth"][1].__setitem__("instance_id", 7))
    mut("I17_tooth_labels_disagree", "R03", lower, lambda d: d["labels"].__setitem__(5, 31))
    mut("I18_supernumerary_flag_missing", "R08", upper, lambda d: d["teeth"][1].__setitem__("supernumerary", False))
    mut("I19_object_vertices_not_99", "R13", lower, lambda d: d["labels"].__setitem__(10, 41))
    mut("I20_absolute_path_reference", "SCHEMA", lower,
        lambda d: d["teeth"][0]["crown_mesh"].__setitem__("file", "/Users/clinic/scans/t41.ply"))
    mut("I21_duplicate_tooth_code", "R19", lower, lambda d: (
        d["teeth"][1].update({"code": 41, "fdi": 41, "position": 1, "mesial_direction": "-x"}),
        [d["labels"].__setitem__(i, 41) for i in (7, 8, 9)], [d["face_labels"].__setitem__(i, 41) for i in (4, 5)]))
    mut("I22_scale_folded_into_rotation", "R10", lower, lambda d: (
        d["frames"].__setitem__("to_canonical", [[2.0, 0, 0, 0], [0, 2.0, 0, 0], [0, 0, 2.0, 0], [0, 0, 0, 1.0]]),
        d["frames"].__setitem__("from_canonical", [[0.5, 0, 0, 0], [0, 0.5, 0, 0], [0, 0, 0.5, 0], [0, 0, 0, 1.0]])))
    mut("I23_shear_with_det_one", "R10", lower, lambda d: (
        d["frames"].__setitem__("to_canonical", [[1.0, 0.5, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]),
        d["frames"].__setitem__("from_canonical", [[1.0, -0.5, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]])))
    mut("I24_face_label_disagrees", "R03", lower, lambda d: d["face_labels"].__setitem__(2, 31))
    mut("I25_deferred_without_reason", "R20", lower, lambda d: d["tags"].append("deferred"))
    mut("I26_scan_id_jaw_mismatch", "R21", lower, lambda d: d.__setitem__("scan_id", "EXAMPLE1_upper"))
    mut("I27_uncertain_orientation_unflagged", "R22", lower,
        lambda d: d["frames"]["orientation"].__setitem__("uncertain", True))
    mut("I28_compact_date_in_output", "R12", lower,
        lambda d: d["quality"]["flags"][0].__setitem__("reason", "export 20990115 low confidence"))
    mut("I29_digit_only_patient_id", "SCHEMA", lower, lambda d: d.__setitem__("id_patient", "1234567"))
    mut("I34_date_after_underscore", "R12", lower,
        lambda d: d["quality"]["flags"][0].__setitem__("reason", "model teeth3ds_v2_2026-11-15 low confidence"))
    mut("I35_scanner_timestamp", "R12", lower,
        lambda d: d["quality"]["flags"][0].__setitem__("reason", "from demo_20901031093000_UpperJaw"))
    mut("I30_kennedy_iv_with_modification", "R23", upper, lambda d: (
        d["scene"].__setitem__("edentulous", "partial"), d["edentulous"].__setitem__("state", "partial"),
        d["edentulous"].__setitem__("kennedy", {"class": "IV", "modifications": 1, "status": "estimated",
                                                "assumptions": ["Applegate rules applied; unreplaced missing third molars ignored"],
                                                "override": None, "null_reasons": {"override": "not_requested"}}),
        d["edentulous"]["null_reasons"].pop("kennedy")))
    mut("I31_no_teeth_without_flag", "R14", edent, lambda d: (
        d["scene"].__setitem__("edentulous", "none"), d["scene"].__setitem__("scene_type", "open_scan"),
        d["edentulous"].__setitem__("state", "none")))
    mut("I32_rescaled_flag_mismatch", "R24", lower, lambda d: d["mesh"].__setitem__("rescaled", True))
    mut("I36_components_null_without_reason", "R09", lower, lambda d: d["mesh"].__setitem__("components", None))
    mut("I37_scene_type_null_without_reason", "R09", lower, lambda d: d["scene"].__setitem__("scene_type", None))
    mut("I38_repairs_null_without_reason", "R09", lower, lambda d: d["quality"].__setitem__("repairs", None))
    route = {"name": "cand_b", "sha256": H, "licence_note": "see docs/licenses.md", "agrees": False}
    mut("I39_second_route_flag_without_route", "R25", lower, lambda d: d["quality"]["flags"].append(
        {"code": "second_route_disagrees", "target": "scan", "severity": "review", "reason": "numbers differ"}))
    mut("I40_second_route_disagrees_unflagged", "R25", lower, lambda d: (
        d["provenance"].__setitem__("second_route", dict(route)), d["provenance"]["null_reasons"].pop("second_route")))
    mut("I41_second_route_agrees_but_flagged", "R25", lower, lambda d: (
        d["provenance"].__setitem__("second_route", dict(route, agrees=True)),
        d["provenance"]["null_reasons"].pop("second_route"),
        d["quality"]["flags"].append({"code": "second_route_disagrees", "target": "scan", "severity": "review",
                                      "reason": "numbers differ"})))
    mut("I42_second_route_null_without_reason", "R09", lower,
        lambda d: d["provenance"]["null_reasons"].pop("second_route"))
    mut("I33_rescale_unflagged", "R24", lower, lambda d: (
        d["mesh"].__setitem__("units_detected", "inch"), d["mesh"].__setitem__("scale_to_mm", 25.4),
        d["mesh"].__setitem__("rescaled", True)))
    out_pairs = []

    def mutp(name, rule, base, fn):
        d = copy.deepcopy(base)
        fn(d)
        out_pairs.append((name, rule, d))

    mutp("P01_lower_palatal_reference", "R18", longi,
         lambda d: (d.__setitem__("jaw", "lower"), d["earlier"].__setitem__("scan_id", "EXAMPLE2_lower"),
                    d["later"].__setitem__("scan_id", "EXAMPLE2_lower2")))
    mutp("P02_residual_over_threshold_not_flagged", "R18", longi,
         lambda d: d["reference"].__setitem__("residual_mad_mm", 0.8))
    mutp("P03_bite_mirror", "R10", occl,
         lambda d: d["bite_transform"].__setitem__("lower_to_upper", [[1.0, 0, 0, 0], [0, -1.0, 0, 0],
                                                                       [0, 0, 1.0, 0], [0, 0, 0, 1.0]]))
    return out, out_pairs


def main():
    SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
    for name, sch in (("dental-seg-2.0.schema.json", SCAN_SCHEMA),
                      ("dental-seg-occlusion-2.0.schema.json", OCCLUSION_SCHEMA),
                      ("dental-seg-longitudinal-2.0.schema.json", LONG_SCHEMA)):
        (SCHEMA_DIR / name).write_text(json.dumps(sch, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (SCHEMA_DIR / "side_table.json").write_text(json.dumps(SIDE_TABLE, indent=1) + "\n", encoding="utf-8")
    with open(SCHEMA_DIR / "label_codes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["code", "kind", "name", "v1_code", "v1_training_role"])
        w.writeheader()
        w.writerows(label_rows())
    valid = EXAMPLE_DIR / "valid"
    invalid = EXAMPLE_DIR / "invalid"
    for p in (valid, invalid):
        p.mkdir(parents=True, exist_ok=True)
        for old in p.glob("*.json"):
            old.unlink()
    lower, upper, edent = example_lower(), example_upper_mixed(), example_upper_edentulous()
    occl, longi = example_occlusion(), example_longitudinal()
    for name, d in (("scan_lower_ortho", lower), ("scan_upper_mixed", upper), ("scan_upper_edentulous", edent),
                    ("occlusion_pair", occl), ("longitudinal_upper", longi)):
        (valid / f"{name}.json").write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
    scans, pairs = invalid_examples(lower, upper, edent, occl, longi)
    for name, rule, d in scans + pairs:
        (invalid / f"{name}__{rule}.json").write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
    print(f"schemas 3, label codes {len(ALL_CODES)}, valid examples 5, invalid examples {len(scans) + len(pairs)}")


if __name__ == "__main__":
    main()
