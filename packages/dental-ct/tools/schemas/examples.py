"""Build positive and negative examples for the phase-2 schemas and check them.

Every positive example must validate. Every negative example must fail, and fail at the JSON path it was built to
break. The negatives include every bypass found by the independent review (ids c.., p.., r.., qa09 in the review
appendix). Values are synthetic and only show the structure.

Usage: python3 -I examples.py <dir with schemas/>   (writes <dir>/examples/ and <dir>/out/examples_report.json)
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

P2 = Path(sys.argv[1])
SCH, EX, OUTD = P2 / "schemas", P2 / "examples", P2 / "out"
(EX / "negative").mkdir(parents=True, exist_ok=True)
OUTD.mkdir(exist_ok=True)
for old in list((EX / "negative").glob("*.json")) + list(EX.glob("*.json")):
    old.unlink()
BASE = "https://dental-ct.local/schema/"
NAMES = ["ct_result.v3", "planner_export.v2", "run_manifest.v1"]
schemas = {n: json.loads((SCH / f"{n}.schema.json").read_text(encoding="utf-8")) for n in NAMES}
registry = Registry().with_resources([(BASE + f"{n}.schema.json", Resource.from_contents(s)) for n, s in schemas.items()])
V = {}
for n, s in schemas.items():
    Draft202012Validator.check_schema(s)
    V[n] = Draft202012Validator(s, registry=registry, format_checker=FormatChecker())


def h(text):
    return hashlib.sha256(text.encode()).hexdigest()


SID, PID = "Q7K2M9XA_cbct", "Q7K2M9XA"
VOX, AVOX, FOV = [0.16, 0.16, 0.16], [0.3, 0.3, 0.3], [80.0, 80.0, 80.0]
FT = {"system": "LPS", "reference": "tooth_local", "affine_ref": "#/study/geometry/affine_lps"}
UNREV = {"status": "auto_unreviewed", "by_role": None, "event_id": None}
REVD = {"status": "reviewed", "by_role": "doctor", "event_id": "e-0007"}
# LPS: +x = patient's left, +y = posterior, +z = superior. Quadrants 1 and 4 are the patient's right (x < 0).
GEO = {  # crown tip, apex, buccal CEJ, buccal crest, centre of resistance, coronal-third centre
    11: {"tip": [-4.0, -33.0, 0.5], "apex": [-3.5, -25.0, 22.0], "cej": [-4.2, -31.8, 10.0], "crest": [-4.2, -31.2, 11.5],
         "cres": [-3.8, -27.8, 15.5], "coronal": [-4.0, -31.8, 4.0]},
    21: {"tip": [4.0, -33.0, 0.5], "apex": [3.5, -25.0, 22.0], "cej": [4.2, -31.8, 10.0], "crest": [4.2, -31.2, 11.5],
         "cres": [3.8, -27.8, 15.5], "coronal": [4.0, -31.8, 4.0]},
    36: {"tip": [22.0, -8.0, -1.5], "apex": [22.3, -8.0, -19.0], "cej": [24.5, -8.0, -8.0], "crest": [24.5, -8.0, -9.5],
         "cres": [22.2, -8.0, -13.5], "coronal": [22.0, -8.0, -4.0]},
    38: {"tip": [26.0, 9.0, -3.0], "apex": [26.5, 10.0, -20.5], "cej": [27.8, 9.3, -9.0], "crest": [27.8, 9.3, -10.5],
         "cres": [26.3, 9.6, -15.0], "coronal": [26.2, 9.5, -6.0]},
}


def unit(a, b):
    v = [b[i] - a[i] for i in range(3)]
    n = sum(x * x for x in v) ** 0.5
    return [round(x / n, 3) for x in v]


def cal(lo, hi):
    return {"low": lo, "high": hi, "level": 0.95, "method": "conformal", "calibration": "calibrated", "low_censored": None}


UNCAL = {"low": 0.6, "high": 1.2, "level": 0.95, "method": "conformal", "calibration": "uncalibrated", "low_censored": None}
MODEL = {"id": "tf3_resenc_l_f0-4", "sha256": h("weights"), "kind": "nnunet_v2_resenc_l", "folds": [0, 1, 2, 3, 4],
         "label_schema": "v2-tf3", "registry_status": "validated", "validated_on_device": []}
CONFIGS = [{"name": n, "sha256": h(n)} for n in ("thresholds.yaml", "measurements.yaml", "qa.yaml", "orthodontics.yaml")]


def pstate(kind, status="pending"):
    if status == "approved":
        return {"kind": kind, "status": "approved", "approved_by": "u-doctor-01", "approved_at": "2026-11-02T09:00:00Z"}
    return {"kind": kind, "status": "pending", "approved_by": None, "approved_at": None}


PARAMS = {"thin_bone_flag_mm": pstate("verdict"), "envelope_margin_mm": pstate("verdict"),
          "dehiscence_cej_margin_mm": pstate("verdict"), "impacted_depth_mm": pstate("verdict"),
          "canal_contact_mm": pstate("verdict"), "canal_close_mm": pstate("verdict"),
          "cres_root_fraction_single_root": pstate("model"), "resolution_limit_mm": pstate("protective"),
          "metal_threshold": pstate("protective"), "adult_age_years": pstate("protective"),
          "min_teeth_plane": pstate("protective")}
MANDATORY = ["QA01", "QA02", "QA03", "QA04", "QA05", "QA07", "QA08", "QA09", "QA10", "QA11", "QA12", "QA14", "QA15",
             "QA16", "QA17", "QA18"]
OOD_KINDS = ["device", "voxel", "age", "edentulous", "metal", "modality"]
UPPER_USED = [11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27]
LOWER_USED = [31, 32, 33, 34, 35, 36, 37, 41, 42, 43, 44, 45, 46, 47]
TEETH_SEEN = UPPER_USED + LOWER_USED + [38]


def ood(**over):
    return [{"kind": k, "status": over.get(k, "in_distribution")} for k in OOD_KINDS]


def checks(over=None):
    over = over or {}
    return [over.get(q, {"id": q, "status": "ok", "reason": []}) for q in MANDATORY]


def verdict_off(*params):
    return {"status": "disabled", "value": None, "parameters": list(params), "param_status": "pending",
            "reason": [f"param_pending:{p}" for p in params]}


def meas(mid, row, target, value, status, reason, interval, verdict=None, inputs=(), unit_="mm"):
    return {"id": mid, "definition_id": row, "definition_version": "1.0.0", "target": target, "value": value, "unit": unit_,
            "status": status, "reason": reason, "interval": interval, "frame": FT, "voxel_mm": VOX, "analysis_voxel_mm": AVOX,
            "fov_mm": FOV, "inputs": list(inputs), "reference": {"status": "no_reference"}, "verdict": verdict, "review": UNREV}


def jaw_frame(jaw, used):
    return {"jaw": jaw, "status": "ok", "reason": [], "origin_lps": [0.0, -18.0, 1.0] if jaw == "upper" else [0.0, -16.0, -1.0],
            "normal_superior": [0.0, 0.0, 1.0], "left": [1.0, 0.0, 0.0], "posterior": [0.0, 1.0, 0.0],
            "arch": {"model": "parabola_v0", "coefficients": [0.021, 0.0, -33.0]}, "teeth_used": used, "plane_rms_mm": 0.6}


def axes(fdi, limited=False):
    g = GEO[fdi]
    st = ("limited", ["metal_artifact"]) if limited else ("ok", [])
    unc = {"angular_uncertainty_deg": 2.4 if limited else 1.6, "uncertainty_calibration": "calibrated"}
    return {"anatomic": dict({"definition": "apex_mid_to_coronal_third_centre", "from_lps": g["apex"], "to_lps": g["coronal"],
                              "direction": unit(g["apex"], g["coronal"]), "status": st[0], "reason": st[1]}, **unc),
            "ceph": dict({"definition": "incisal_edge_to_apex", "from_lps": g["tip"], "to_lps": g["apex"],
                          "direction": unit(g["tip"], g["apex"]), "status": st[0], "reason": st[1]}, **unc)}


EVID = [{"kind": "cross_section", "file": f"{SID}_ev_f-crown-36_1.png", "sha256": h("png1"), "plane": "arch_perpendicular",
         "rl_labels": True, "scale_bar_mm": 10}]


def ct_result_ok():
    return {
        "schema_version": "3.0.0", "kind": "dentalct.result",
        "study": {"study_id": SID, "patient_pseudo_id": PID, "input_sha256": h("volume"), "modality": "CBCT",
                  "modality_evidence": ["modality_tag", "manufacturer_model", "device_profile"],
                  "device": {"manufacturer": "ExampleVendor", "model": "ExampleModel", "software_versions": None,
                             "profile": "example_profile"},
                  "geometry": {"voxel_mm": VOX, "size_xyz": [500, 500, 500], "fov_mm": FOV,
                               "affine_lps": [[0.16, 0, 0, -40.0], [0, 0.16, 0, -40.0], [0, 0, 0.16, -40.0], [0, 0, 0, 1]]},
                  "acquisition": {"kvp": None, "exposure_mas": None, "dap": None, "patient_position": None},
                  "demographics": {"sex": "F", "age_years": 34, "age_months": None}, "days_from_first_study": 0,
                  "indication": "orthodontic planning",
                  "history": {"antiresorptive": None, "head_neck_radiotherapy": None, "trauma_days_before_study": None}},
        "provenance": {"software": {"name": "dentalct", "version": "1.0.0"}, "models": [copy.deepcopy(MODEL)],
                       "configs": copy.deepcopy(CONFIGS),
                       "parameters": copy.deepcopy(PARAMS), "mode": "clinical", "seed": 1234567, "device": "cuda"},
        "qa": {"decision": "limited",
               "checks": checks({"QA05": {"id": "QA05", "status": "limited", "reason": ["metal_artifact"],
                                          "details": {"affected_teeth_count": 1, "metal_voxels": 1830}}}),
               "dentition": {"type": "permanent", "block_rule_3_6": False},
               "orientation": {"status": "consistent", "reason": []},
               "ood": ood()},
        "segmentation": {"label_schema": "v2-tf3", "mask_variant": "fdi", "mask_file": f"{SID}_labels.nii.gz",
                         "mask_sha256": h("mask"),
                         "classes_present": [1, 2, 3, 4, 5, 6, 7, 9] + TEETH_SEEN + [100 + t for t in TEETH_SEEN],
                         "sirona_validated": False},
        "frames": {"upper": jaw_frame("upper", UPPER_USED), "lower": jaw_frame("lower", LOWER_USED)},
        "teeth": [{"fdi": 11, "present": True, "status": "ok", "reason": [], "numbering_source": "cbct", "axes": axes(11),
                   "review": UNREV},
                  {"fdi": 36, "present": True, "status": "limited", "reason": ["metal_artifact"], "numbering_source": "cbct",
                   "axes": axes(36, limited=True), "review": UNREV},
                  {"fdi": 38, "present": True, "status": "ok", "reason": [], "numbering_source": "cbct", "axes": axes(38),
                   "review": UNREV}],
        "landmarks": [
            {"id": "l-cej-11-buccal", "row_id": "L14", "name": "cej", "fdi": 11, "surface": "buccal",
             "point_lps": GEO[11]["cej"], "method": "enamel", "status": "ok", "reason": [], "sigma_mm": 0.3,
             "sigma_calibration": "calibrated", "review": UNREV},
            {"id": "l-cej-36-buccal", "row_id": "L14", "name": "cej", "fdi": 36, "surface": "buccal",
             "point_lps": GEO[36]["cej"], "method": "estimated", "estimate_rule": "crest_plus_1_5mm", "status": "limited",
             "reason": ["cej_not_found", "metal_artifact"], "sigma_mm": 0.9, "sigma_calibration": "calibrated", "review": UNREV},
            {"id": "l-cres-11", "row_id": "L20", "name": "center_of_resistance", "fdi": 11, "point_lps": GEO[11]["cres"],
             "method": "model_estimate", "model": {"formula_id": "cres_root_fraction_v1",
                                                   "parameters": ["cres_root_fraction_single_root"], "param_status": "pending"},
             "status": "limited", "reason": ["param_pending:cres_root_fraction_single_root"], "sigma_mm": 1.1,
             "sigma_calibration": "calibrated", "review": UNREV}],
        "measurements": [
            meas("m-m30-11-buccal-3mm", "M30", {"fdi": 11, "side": "buccal", "level": "crest-3mm"}, 0.9, "ok", [], cal(0.72, 1.08),
                 verdict=verdict_off("thin_bone_flag_mm"), inputs=["seg:11", "seg:maxilla", "l-cej-11-buccal"]),
            meas("m-m30-11-buccal-6mm", "M30", {"fdi": 11, "side": "buccal", "level": "crest-6mm"}, None, "not_assessable",
                 ["below_resolution", "param_pending:resolution_limit_mm"], None, verdict=verdict_off("thin_bone_flag_mm"),
                 inputs=["seg:11"]),
            meas("m-m27-36", "M27", {"fdi": 36}, None, "not_assessable", ["cej_not_found"], None, inputs=["l-cej-36-buccal"]),
            meas("m-m72-38", "M72", {"fdi": 38, "structure": "mandibular_canal_left"}, 1.4, "limited",
                 ["below_resolution", "param_pending:resolution_limit_mm"],
                 {"low": None, "high": 2.1, "level": 0.95, "method": "conformal", "calibration": "calibrated",
                  "low_censored": "below_resolution"},
                 verdict=verdict_off("canal_contact_mm", "canal_close_mm"), inputs=["seg:38", "seg:canal_left"])],
        "findings": [
            {"id": "f-dehiscence-11-buccal", "row_id": "F08", "type": "dehiscence", "target": {"fdi": 11, "side": "buccal"},
             "basis": "measurement_rule", "confidence_level": "not_assessed", "severity": None, "status": "not_assessable",
             "reason": ["param_pending:dehiscence_cej_margin_mm"], "probability": None,
             "verdict": verdict_off("dehiscence_cej_margin_mm"), "evidence": [], "measurements": ["m-m30-11-buccal-3mm"],
             "recommendation_key": None, "review": UNREV},
            {"id": "f-crown-36", "row_id": "F05", "type": "restoration_crown", "target": {"fdi": 36}, "basis": "model",
             "confidence_level": "detects", "severity": "info", "status": "ok", "reason": [],
             "probability": {"value": 0.97, "calibration": "calibrated", "method": "temperature_scaling"}, "verdict": None,
             "evidence": copy.deepcopy(EVID), "measurements": [], "recommendation_key": "consider_metal_artifact_review",
             "review": UNREV},
            {"id": "f-impacted-38", "row_id": "F02", "type": "impacted_tooth", "target": {"fdi": 38}, "basis": "measurement_rule",
             "confidence_level": "not_assessed", "severity": None, "status": "not_assessable",
             "reason": ["param_pending:impacted_depth_mm"], "probability": None, "verdict": verdict_off("impacted_depth_mm"),
             "evidence": [], "measurements": [], "recommendation_key": None, "review": UNREV}],
        "not_assessed": [{"item_key": "mental_foramen_zone", "row_id": "S60", "reason": ["no_class:mental_foramen"]},
                         {"item_key": "caries", "reason": ["not_in_release"]},
                         {"item_key": "motion_noise", "row_id": "QA06", "reason": ["not_in_release"]}],
        "review": {"status": "auto_unreviewed", "report_version": 1, "audit_log_file": f"{SID}_audit.jsonl",
                   "image_quality_confirmed": False, "signed": None},
        "exports": {"planner": {"file": f"{SID}_planner.json", "sha256": h("planner")},
                    "planner_scan": {"file": f"fusion/{SID}_planner_scan_frame.json", "sha256": h("planner_scan")},
                    "dicom_seg": {"file": f"{SID}_seg.dcm", "sha256": h("seg")}}}


def ct_result_research():
    d = ct_result_ok()
    d["provenance"]["mode"] = "research"
    d["provenance"]["models"][0]["registry_status"] = "research"
    d["ruo_notice"] = "Research use only"
    d["measurements"][0].update(interval=copy.deepcopy(UNCAL), status="limited", reason=["uncertainty_uncalibrated"])
    return d


def airway_measurements():
    """Measurements without a tooth number or a side, with ids in the block format (S17)."""
    return [meas("m-m84-n0001", "M84", {"structure": "pharynx"}, 14250.0, "ok", [], cal(12800.0, 15700.0),
                 inputs=["seg:pharynx"], unit_="mm3")]


def ct_result_margin_approved():
    """The margin is approved and the doctor reviewed tooth 11: M31 shows the room left, computed like the planner limit
    (lower bound of the thickness interval - margin, A46): 0.72 - 0.5 = 0.22 mm (S24)."""
    d = ct_result_ok()
    d["provenance"]["parameters"]["envelope_margin_mm"] = pstate("verdict", "approved")
    d["teeth"][0]["review"] = REVD
    d["measurements"][0]["review"] = REVD
    d["measurements"].append(meas("m-m31-11-buccal-3mm", "M31", {"fdi": 11, "side": "buccal", "level": "crest-3mm"}, 0.22, "ok", [],
                                  cal(0.22, 0.58), inputs=["m-m30-11-buccal-3mm"]))
    d["measurements"][-1]["review"] = REVD
    return d


def ct_result_mixed():
    d = ct_result_ok()
    d["study"]["demographics"] = {"sex": "M", "age_years": 9, "age_months": 115}
    d["qa"]["dentition"] = {"type": "mixed", "block_rule_3_6": True}
    d["qa"]["checks"] = checks({"QA10": {"id": "QA10", "status": "limited", "reason": ["mixed_dentition"],
                                         "details": {"primary_teeth_suspected": True, "teeth_count": 24}}})
    d["qa"]["ood"] = ood(age="out_of_distribution")
    d["segmentation"].update(mask_variant="unnumbered", classes_present=[1, 2, 3, 4, 5, 6, 7, 90, 91])
    d["teeth"], d["landmarks"], d["findings"], d["frames"] = [], [], [], {}
    d["measurements"] = airway_measurements()
    d["not_assessed"] = [{"item_key": "numbering", "row_id": "QA10", "reason": ["mixed_dentition"]},
                         {"item_key": "numbered_measurements", "reason": ["mixed_dentition"]}]
    d["exports"] = {"planner": {"file": f"{SID}_planner.json", "sha256": h("planner_blocked")}}
    return d


def ct_result_rejected():
    d = ct_result_ok()
    d["qa"] = {"decision": "rejected",
               "checks": [{"id": "QA01", "status": "not_assessable", "reason": ["qa_rejected"], "details": {"missing_slices": 12}}],
               "dentition": {"type": "not_assessed", "block_rule_3_6": False},
               "orientation": {"status": "not_assessed", "reason": ["qa_rejected"]}, "ood": []}
    d["segmentation"].update({"mask_file": None, "mask_sha256": None, "classes_present": []})
    for k in ("teeth", "landmarks", "measurements", "findings"):
        d[k] = []
    d["frames"] = {}
    d["not_assessed"] = [{"item_key": "study", "reason": ["qa_rejected"]}]
    d["exports"] = {"report_html": {"file": f"{SID}_report_uk.html", "sha256": h("rep")}}
    return d


def ct_result_orientation_unconfirmed():
    d = ct_result_ok()
    d["qa"]["orientation"] = {"status": "unconfirmed", "reason": ["orientation_unconfirmed"]}
    d["qa"]["checks"] = checks({"QA04": {"id": "QA04", "status": "limited", "reason": ["orientation_unconfirmed"],
                                         "details": {"orientation_lr_ok": False, "orientation_si_ok": True,
                                                     "orientation_ap_ok": True}}})
    d["segmentation"].update(mask_variant="unnumbered_unsided", classes_present=[1, 2, 7, 9, 90, 91, 92])
    d["teeth"], d["landmarks"], d["findings"], d["frames"] = [], [], [], {}
    d["measurements"] = airway_measurements()
    d["not_assessed"] = [{"item_key": "numbering", "row_id": "QA04", "reason": ["orientation_unconfirmed"]},
                         {"item_key": "sided_structures", "row_id": "QA04", "reason": ["orientation_unconfirmed"]}]
    d["exports"] = {"report_pdf": {"file": f"{SID}_report_uk.pdf", "sha256": h("pdf")}}
    return d


def valued(v, status="ok", reason=None, mid="m-m30-x", interval=None):
    if status in ("ok", "limited") and interval is None:
        interval = cal(round(v * 0.8, 2), round(v * 1.2, 2))
    return {"value": v, "status": status, "reason": reason or [], "interval": interval, "measurement_id": mid}


def point_unc(sigma=0.3):
    return {"sigma_mm": sigma, "calibration": "calibrated"}


def planner_tooth(fdi, frame, cej_method="enamel"):
    g, k = GEO[fdi], str(fdi)
    na = {"value": None, "status": "not_assessable", "reason": ["below_resolution"], "interval": None,
          "measurement_id": f"m-m30-{k}-buccal-6mm"}
    t = {"status": "limited", "reason": ["param_pending:cres_root_fraction_single_root"],
         "axis": unit(g["apex"], g["coronal"]), "axis_ceph": unit(g["tip"], g["apex"]), "apex": g["apex"],
         "apices": [g["apex"]], "crown_tip": g["tip"], "cej": g["cej"],
         "cej_method": cej_method, "boundary_estimated": False, "crest": g["crest"],
         "center_of_resistance": g["cres"],
         "center_of_resistance_model": {"kind": "model_estimate", "formula_id": "cres_root_fraction_v1", "param_status": "pending"},
         "root_length_mm": 13.2, "n_roots": 1, "angulation_deg": 4.5 if fdi == 11 else -4.3, "inclination_deg": 18.0,
         "uncertainty": {"root_length_mm": cal(12.6, 13.8), "angulation_deg": cal(3.1, 5.9) if fdi == 11 else cal(-5.7, -2.9),
                         "inclination_deg": cal(16.2, 19.8),
                         "points": {p: point_unc() for p in ("apex", "cej", "crest", "crown_tip", "center_of_resistance")},
                         "axis": {"angular_deg": 1.6, "calibration": "calibrated"},
                         "axis_ceph": {"angular_deg": 1.6, "calibration": "calibrated"},
                         "apices": [point_unc()]},
         "bone_thickness_mm": {"buccal": {"cervical": valued(0.9, mid=f"m-m30-{k}-buccal-3mm"), "middle": na,
                                          "apical": valued(1.8, mid=f"m-m30-{k}-buccal-apex")},
                               "lingual": {"cervical": valued(1.4, mid=f"m-m30-{k}-lingual-3mm"),
                                           "middle": valued(1.9, mid=f"m-m30-{k}-lingual-6mm"),
                                           "apical": valued(3.1, mid=f"m-m30-{k}-lingual-apex")},
                               "levels_ref": "measurements.yaml#M30"},
         "envelope_mm": None,
         "envelope_status": {"status": "disabled", "margin_param": "envelope_margin_mm", "param_status": "pending",
                             "reason": ["param_pending:envelope_margin_mm"]},
         "review": UNREV}
    if frame == "scan":
        t["transform_cbct_to_scan"] = [[1, 0, 0, 0.5], [0, 1, 0, -0.2], [0, 0, 1, 0.1], [0, 0, 0, 1]] if fdi == 11 else \
            [[1, 0, 0, 0.4], [0, 1, 0, -0.1], [0, 0, 1, 0.1], [0, 0, 0, 1]]
        t["files"] = {"root": f"{SID}_{k}_root.stl", "tooth_cbct": f"{SID}_{k}_tooth_cbct.stl", "crown": f"{SID}_{k}_crown.stl"}
        t["qa_flags"] = []
    if cej_method == "estimated":
        t.update({"boundary_estimated": True, "root_length_mm": None,
                  "reason": ["cej_not_found", "param_pending:cres_root_fraction_single_root"]})
        t["uncertainty"]["root_length_mm"] = None
        t["uncertainty"]["points"]["cej"] = {"sigma_mm": None, "calibration": "uncalibrated"}
        t["cej"] = None
        t["cej_method"] = "not_found"
    return t


def planner_frame(jaw, used):
    return {"jaw": jaw, "status": "ok", "reason": [], "origin": [0.0, -18.0, 1.0] if jaw == "upper" else [0.0, -16.0, -1.0],
            "normal_superior": [0.0, 0.0, 1.0], "left": [1.0, 0.0, 0.0], "posterior": [0.0, 1.0, 0.0],
            "arch": {"a": 0.021, "b": 0.0, "c": -33.0}, "teeth_used": used, "plane_rms_mm": 0.6}


def planner(frame):
    d = {"schema_version": "2.0.0", "kind": "dentalct.planner", "frame": frame,
         "coordinate_system": "CBCT, LPS millimetres" if frame == "cbct_lps" else "intra-oral scan (as exported), millimetres",
         "study_id": SID, "case_id": PID,
         "source": {"result_file": f"{SID}_ct.json", "result_sha256": h("result"), "input_sha256": h("volume"),
                    "scans": [] if frame == "cbct_lps" else [{"file": f"{PID}_upper.stl", "sha256": h("upper"), "jaw": "upper"}]},
         "provenance": {"software_version": "1.0.0", "models": [{"id": MODEL["id"], "sha256": MODEL["sha256"],
                                                                 "registry_status": "validated"}],
                        "configs": CONFIGS, "mode": "clinical"},
         "status": "limited", "reason": ["param_pending:envelope_margin_mm"],
         "dentition": {"type": "permanent", "block_rule_3_6": False}, "orientation": {"status": "consistent"},
         "parameters": {"envelope_margin_mm": pstate("verdict"), "resolution_limit_mm": pstate("protective")},
         "usage_note": "null or a status other than ok is never 0 mm; see the reason (OQ2)",
         "teeth": {"11": planner_tooth(11, frame), "21": planner_tooth(21, frame, "estimated")}}
    if frame == "cbct_lps":
        d["frames"] = {"upper": planner_frame("upper", UPPER_USED)}
    else:
        d["note"] = "roots, apices and centres of resistance come from the CBCT and follow the per-tooth registration of each crown"
        d["fusion_qc"] = {"upper": {"median_mm": 0.12, "p95_mm": 0.26, "status": "ok", "reason": [], "numbering_disagreements": []}}
    return d


def planner_approved():
    """Margin approved, tooth 11 reviewed: limits = lower bound of the thickness interval - margin (OQ2, D31)."""
    d = planner("cbct_lps")
    d["parameters"]["envelope_margin_mm"] = pstate("verdict", "approved")
    d["status"], d["reason"] = "limited", ["param_pending:cres_root_fraction_single_root"]
    for t in d["teeth"].values():
        t["envelope_status"] = {"status": "disabled", "margin_param": "envelope_margin_mm", "param_status": "approved",
                                "reason": ["awaiting_review"]}
    t = d["teeth"]["11"]
    t["review"] = REVD
    t["envelope_status"] = {"status": "enabled", "margin_param": "envelope_margin_mm", "param_status": "approved", "reason": []}
    t["envelope_mm"] = {"buccal": {"cervical": 0.22, "middle": None, "apical": 0.94},
                        "lingual": {"cervical": 0.62, "middle": 1.02, "apical": 1.98}, "safety_margin_mm": 0.5}
    t["bone_thickness_map"] = {"levels_param": "bone_map_levels_mm",
                               "buccal": [valued(0.9, mid="m-x05-11-buccal-l1"), valued(1.3, mid="m-x05-11-buccal-l2"),
                                          {"value": None, "status": "not_assessable", "reason": ["below_resolution"],
                                           "interval": None, "measurement_id": "m-x05-11-buccal-l3"}],
                               "lingual": [valued(1.4, mid="m-x05-11-lingual-l1"), valued(1.9, mid="m-x05-11-lingual-l2"),
                                           valued(2.6, mid="m-x05-11-lingual-l3")]}
    d["bone_envelope_files"] = {"upper": {"file": f"{SID}_bone_upper.stl", "sha256": h("bone_upper"), "status": "limited",
                                          "reason": ["metal_artifact"]}}
    return d


def planner_blocked():
    d = planner("scan")
    d.update({"status": "not_assessable", "reason": ["mixed_dentition"], "dentition": {"type": "mixed", "block_rule_3_6": True},
              "teeth": {}, "fusion_qc": {}})
    return d


def planner_orientation():
    d = planner("cbct_lps")
    d.update({"status": "not_assessable", "reason": ["orientation_unconfirmed"], "orientation": {"status": "unconfirmed"},
              "teeth": {}})
    d.pop("frames")
    return d


STAGES = ["ingest", "qa", "deidentify", "normalize", "segment", "landmarks", "measure", "detect", "longitudinal", "fuse",
          "plugins", "report_export", "review"]


def run_manifest():
    st = []
    for i, n in enumerate(STAGES):
        s = {"name": n, "version": "1.0.0", "status": "done", "reason": [],
             "inputs": [{"name": "volume" if i == 0 else f"{STAGES[i - 1]}.out", "sha256": h(f"in{i}")}],
             "outputs": [{"name": f"{n}.out", "sha256": h(f"out{i}")}], "seconds": 1.0 + i, "peak_memory_mb": 512.0}
        if n == "qa":
            s["passes"] = [{"name": "header", "status": "done", "reason": [], "inputs": s["inputs"],
                            "outputs": [{"name": "qa.header", "sha256": h("qa1")}], "seconds": 0.4},
                           {"name": "anatomy", "status": "done", "reason": [],
                            "inputs": [{"name": "segment.out", "sha256": h("out4")}],
                            "outputs": [{"name": "qa.anatomy", "sha256": h("qa2")}], "seconds": 0.6}]
        if n == "longitudinal":
            s.update({"status": "skipped", "reason": ["not_in_release"], "outputs": []})
        if n == "plugins":
            s["plugins"] = [{"name": "orthodontics", "version": "1.0.0", "status": "done", "reason": []},
                            {"name": "endodontics", "version": "1.0.0", "status": "not_requested", "reason": ["not_in_request"]}]
        if n == "review":
            s.update({"status": "skipped", "reason": ["awaiting_review"], "outputs": [], "seconds": None})
        st.append(s)
    return {"schema_version": "1.0.0", "kind": "dentalct.run_manifest", "run_id": h("run")[:32], "study_id": SID,
            "input_sha256": h("volume"), "mode": "clinical",
            "software": {"name": "dentalct", "version": "1.0.0", "lock_sha256": h("lock")},
            "environment": {"python": "3.12.8", "platform": "linux-x86_64", "device": "cuda", "gpu": "example-gpu", "cuda": "12.x",
                            "torch": "2.x", "deterministic": True, "deployment_profile": "A_onprem"},
            "models": [{"id": MODEL["id"], "sha256": MODEL["sha256"], "registry_status": "validated"}], "configs": CONFIGS,
            "seed": 1234567, "started_at": "2026-10-31T10:00:00Z", "finished_at": "2026-10-31T10:04:10Z", "stages": st,
            "outputs": [{"file": f"{SID}_ct.json", "sha256": h("result"), "schema": "ct_result.v3"}],
            "exit_status": "limited", "reason": ["qa_limited:QA05"]}


POSITIVE = {
    "ct_result.clinical.json": ("ct_result.v3", ct_result_ok()),
    "ct_result.research.json": ("ct_result.v3", ct_result_research()),
    "ct_result.margin_approved.json": ("ct_result.v3", ct_result_margin_approved()),
    "ct_result.mixed_dentition.json": ("ct_result.v3", ct_result_mixed()),
    "ct_result.rejected.json": ("ct_result.v3", ct_result_rejected()),
    "ct_result.orientation_unconfirmed.json": ("ct_result.v3", ct_result_orientation_unconfirmed()),
    "planner.cbct_lps.json": ("planner_export.v2", planner("cbct_lps")),
    "planner.scan.json": ("planner_export.v2", planner("scan")),
    "planner.envelope_approved.json": ("planner_export.v2", planner_approved()),
    "planner.blocked_mixed.json": ("planner_export.v2", planner_blocked()),
    "planner.orientation_unconfirmed.json": ("planner_export.v2", planner_orientation()),
    "run_manifest.json": ("run_manifest.v1", run_manifest()),
}
R, RS, MX, RJ = ct_result_ok(), ct_result_research(), ct_result_mixed(), ct_result_rejected()
OU = ct_result_orientation_unconfirmed()
PS, PL, PA, PB, PO, M = planner("scan"), planner("cbct_lps"), planner_approved(), planner_blocked(), planner_orientation(), run_manifest()


def m(d, i):
    return d["measurements"][i]


def seq(*fns):
    def run(d):
        for f in fns:
            f(d)
    return run


def accept_all(d):
    d["qa"]["decision"] = "accepted"
    d["qa"]["checks"] = checks()


def signed(d):
    d["review"] = {"status": "reviewed", "report_version": 2, "audit_log_file": f"{SID}_audit.jsonl", "image_quality_confirmed": True,
                   "signed": {"by_role": "doctor", "at": "2026-10-31T12:00:00Z", "event_id": "e-0100"}}


def approved_cres(d, key):
    d["teeth"][key].update(status="ok", reason=[], center_of_resistance_model={"kind": "model_estimate", "formula_id": "x",
                                                                               "param_status": "approved"})



def new_meas(**kw):
    x = copy.deepcopy(R["measurements"][0])
    x.update(kw)
    return x


def child12_accepted(d):
    d["study"]["demographics"].update(age_years=12, age_months=150)
    accept_all(d)


def stage(d, name):
    return next(s for s in d["stages"] if s["name"] == name)


def dev_id(d, sid, prof="dev"):
    d["mode"] = "research"
    d["environment"]["deployment_profile"] = prof
    d["study_id"] = sid


def all_reviewed_engineer(d):
    for k in ("teeth", "landmarks", "measurements", "findings"):
        for it in d[k]:
            it["review"] = {"status": "reviewed", "by_role": None, "event_id": None}
    d["review"] = {"status": "reviewed", "report_version": 1, "audit_log_file": None, "image_quality_confirmed": True,
                   "signed": {"by_role": "engineer", "at": "2026-10-31T12:00:00Z", "event_id": "e-1"}}


CAL_RES = {"low": None, "high": 1.0, "level": 0.95, "method": "conformal", "calibration": "calibrated",
           "low_censored": "below_resolution"}

NEG = [
    # (name, schema, base, mutation, expected path prefix, rule)
    ("n01_value_when_not_assessable", "ct_result.v3", R, lambda d: m(d, 1).update(value=0.0), "measurements/1/value",
     "R-GEN-02: not_assessable — value null, не 0"),
    ("n02_limited_without_reason", "ct_result.v3", R, lambda d: m(d, 0).update(status="limited", reason=[]),
     "measurements/0/reason", "R-GEN-02: не-ok без причини"),
    ("n03_ok_with_reason", "ct_result.v3", R, lambda d: m(d, 0).update(reason=["low_confidence"]), "measurements/0/reason",
     "R-GEN-02: ok без причин"),
    ("n04_no_voxel", "ct_result.v3", R, lambda d: m(d, 0).pop("voxel_mm"), "measurements/0", "R-GEN-01: крок вокселя"),
    ("n05_unknown_reason", "ct_result.v3", R, lambda d: m(d, 1).update(reason=["too_thin"]), "measurements/1/reason/0",
     "розділ 2.4: лише коди словника"),
    ("n06_clinical_uncalibrated", "ct_result.v3", R, lambda d: m(d, 0)["interval"].update(calibration="uncalibrated"),
     "measurements/0/interval/calibration", "R-MEAS-03, A34"),
    ("n07_research_without_ruo", "ct_result.v3", RS, lambda d: d.pop("ruo_notice"), "", "R-GEN-10"),
    ("n08_mixed_with_fdi_measurement", "ct_result.v3", MX, lambda d: d["measurements"].append(copy.deepcopy(R["measurements"][0])),
     "measurements/1", "R-QA-08: без номера зуба при блоці 3.6"),
    ("n09_mixed_accepted", "ct_result.v3", MX, lambda d: d["qa"].update(decision="accepted"), "qa", "R-QA-08"),
    ("n10_rejected_with_measurement", "ct_result.v3", RJ, lambda d: d["measurements"].append(copy.deepcopy(R["measurements"][1])),
     "measurements", "R-QA-14"),
    ("n11_estimated_cej_ok", "ct_result.v3", R, lambda d: d["landmarks"][1].update(status="ok", reason=[]), "landmarks/1",
     "R-LMK-01"),
    ("n12_cres_pending_ok", "ct_result.v3", R, lambda d: d["landmarks"][2].update(status="ok", reason=[]), "landmarks/2",
     "R-LMK-06"),
    ("n13_finding_without_evidence", "ct_result.v3", R, lambda d: d["findings"][1].update(evidence=[]), "findings/1/evidence",
     "R-FND-03"),
    ("n14_evidence_without_rl", "ct_result.v3", R, lambda d: d["findings"][1]["evidence"][0].update(rl_labels=False),
     "findings/1/evidence/0/rl_labels", "R-REP-06"),
    ("n15_disabled_verdict_with_value", "ct_result.v3", R, lambda d: m(d, 0)["verdict"].update(value="thin"),
     "measurements/0/verdict", "R-GEN-03"),
    ("n16_bad_study_id", "ct_result.v3", R, lambda d: d["study"].update(study_id="Ivanenko_2026"), "study/study_id", "A38"),
    ("n17_child_age_without_months", "ct_result.v3", R,
     lambda d: d["study"].update(demographics={"sex": "F", "age_years": 12, "age_months": None}), "study/demographics/age_months",
     "R-ANON-01"),
    ("n18_no_model_hash", "ct_result.v3", R, lambda d: d["provenance"]["models"][0].pop("sha256"), "provenance/models/0",
     "R-GEN-06"),
    ("n19_signed_while_unreviewed", "ct_result.v3", R,
     lambda d: d["review"].update(signed={"by_role": "doctor", "at": "2026-10-31T12:00:00Z", "event_id": "e1"}), "review",
     "R-REV-09"),
    ("n20_bad_recommendation", "ct_result.v3", R, lambda d: d["findings"][1].update(recommendation_key="replace_crown_36"),
     "findings/1/recommendation_key", "R-FND-04"),
    ("n21_present_tooth_without_axes", "ct_result.v3", R, lambda d: d["teeth"][0].pop("axes"), "teeth/0", "A4"),
    ("n22_mixed_with_frames", "ct_result.v3", MX, lambda d: d.update(frames={"upper": jaw_frame("upper", UPPER_USED)}),
     "frames", "R-QA-08"),
    # ---- reviewer bypasses: ct_result
    ("c01_na_with_numeric_interval", "ct_result.v3", R, lambda d: m(d, 1).update(interval=cal(0.0, 0.3)),
     "measurements/1/interval", "B4"),
    ("c02_na_with_enabled_verdict", "ct_result.v3", R,
     lambda d: m(d, 1).update(verdict={"status": "enabled", "value": "thin_bone", "parameters": [], "param_status": "not_applicable",
                                       "reason": []}), "measurements/1/verdict", "S7"),
    ("c03_clinical_ok_interval_none", "ct_result.v3", R,
     lambda d: m(d, 0).update(interval={"low": None, "high": None, "level": 0.95, "method": "none", "calibration": "calibrated"}),
     "measurements/0/interval", "B3"),
    ("c04_ok_zero_thickness", "ct_result.v3", R, lambda d: m(d, 0).update(value=0.0, interval=cal(0.0, 0.2)),
     "measurements/0/value", "B4: правило 3.5"),
    ("c05_ok_negative_thickness", "ct_result.v3", R, lambda d: m(d, 0).update(value=-0.2), "measurements/0/value", "B4"),
    ("c06_ok_low_null", "ct_result.v3", R, lambda d: m(d, 0)["interval"].update(low=None), "measurements/0/interval", "B3"),
    ("c07_limited_finding_no_evidence", "ct_result.v3", R,
     lambda d: d["findings"][1].update(status="limited", reason=["metal_artifact"], severity="critical", evidence=[]),
     "findings/1/evidence", "S7"),
    ("c08_dehiscence_detects", "ct_result.v3", R,
     lambda d: d["findings"][0].update(status="ok", reason=[], confidence_level="detects", severity="critical",
                                       verdict={"status": "enabled", "value": "dehiscence", "parameters": ["dehiscence_cej_margin_mm"],
                                                "param_status": "approved", "reason": []},
                                       evidence=copy.deepcopy(EVID)), "findings/0/confidence_level", "R-PER-02"),
    ("c09_finding_ok_verdict_disabled", "ct_result.v3", R,
     lambda d: d["findings"][0].update(status="ok", reason=[], confidence_level="suspects", severity="critical",
                                       evidence=copy.deepcopy(EVID)), "findings/0/status", "R-GEN-03"),
    ("c10_child_unknown_dentition", "ct_result.v3", R,
     seq(lambda d: d["study"].update(demographics={"sex": "M", "age_years": 8, "age_months": 100}), accept_all,
         lambda d: d["qa"].update(dentition={"type": "unknown", "block_rule_3_6": False})), "qa", "B2: fail-safe"),
    ("c11_primary_fdi_in_permanent", "ct_result.v3", R, lambda d: d["teeth"].append(dict(copy.deepcopy(d["teeth"][0]), fdi=55)),
     "teeth/3/fdi", "D7"),
    ("c12_invalid_fdi_19", "ct_result.v3", R, lambda d: d["teeth"].append(dict(copy.deepcopy(d["teeth"][0]), fdi=19)),
     "teeth/3/fdi", "D7"),
    ("c13_invalid_fdi_40_target", "ct_result.v3", R, lambda d: m(d, 0).update(target={"fdi": 40, "side": "buccal"}),
     "measurements/0/target/fdi", "D7"),
    ("c14_mixed_fdi_in_site", "ct_result.v3", MX,
     lambda d: d["measurements"].append(dict(copy.deepcopy(R["measurements"][0]), id="m-m30-site-buccal",
                                             target={"site": "36", "side": "buccal"}, inputs=[])),
     "measurements/1/target", "B2"),
    ("c15_mixed_landmark_id_fdi", "ct_result.v3", MX,
     lambda d: d["landmarks"].append({k: v for k, v in copy.deepcopy(R["landmarks"][0]).items() if k != "fdi"} | {"id": "l-cej-36-buccal"}),
     "landmarks/0/id", "B2"),
    ("c16_rejected_with_exports", "ct_result.v3", RJ,
     lambda d: d.update(exports={"planner": {"file": "x_planner.json", "sha256": h("x")}, "dicom_seg": {"file": "x.dcm", "sha256": h("y")}}),
     "exports", "S12"),
    ("c17_rejected_mask_hash", "ct_result.v3", RJ, lambda d: d["segmentation"].update(mask_sha256=h("m"), classes_present=[1, 2]),
     "segmentation", "S12"),
    ("c18_clinical_unvalidated_model", "ct_result.v3", R, lambda d: d["provenance"]["models"][0].update(registry_status="not_validated"),
     "provenance/models/0/registry_status", "S12, R-OPS-02"),
    ("c19_clinical_with_ruo", "ct_result.v3", R, lambda d: d.update(ruo_notice="Research use only"), "", "D8"),
    ("c20_signed_items_unreviewed", "ct_result.v3", R, signed, "teeth/0/review/status", "S5, R-REV-09"),
    ("c21_qa_accepted_no_checks", "ct_result.v3", R, lambda d: d["qa"].update(decision="accepted", checks=[]), "qa/checks", "S12"),
    ("c22_qa_accepted_with_ood", "ct_result.v3", R,
     seq(accept_all, lambda d: d["qa"].update(ood=[{"kind": "device", "status": "out_of_distribution"}])), "qa/ood/0/status", "S12"),
    ("c23_mdct_accepted", "ct_result.v3", R, seq(accept_all, lambda d: d["study"].update(modality="MDCT")), "qa/decision", "S8, S12"),
    ("c24_not_requested_wrong_reason", "ct_result.v3", R, lambda d: m(d, 1).update(status="not_requested", reason=["low_confidence"]),
     "measurements/1/reason", "D6"),
    ("c25_l14_method_image_ok", "ct_result.v3", R, lambda d: d["landmarks"][1].update(method="image", status="ok", reason=[]),
     "landmarks/1/method", "D8"),
    ("c26_review_rejected_still_ok", "ct_result.v3", R,
     lambda d: m(d, 0).update(review={"status": "rejected", "by_role": "doctor", "event_id": "e1"}), "measurements/0", "D8"),
    ("c28_frame_na_keeps_vectors", "ct_result.v3", R,
     lambda d: d["frames"]["upper"].update(status="not_assessable", reason=["low_confidence"], origin_lps=None, normal_superior=None),
     "frames/upper", "D8"),
    ("c29_disguised_clinic_id", "ct_result.v3", R, lambda d: d["study"].update(study_id="pub:toothfairy3:Q7K2M9XA_cbct"),
     "study/study_id", "S10"),
    ("c30_enabled_verdict_pending", "ct_result.v3", R,
     lambda d: m(d, 0).update(verdict={"status": "enabled", "value": "thin_bone", "parameters": ["thin_bone_flag_mm"],
                                       "param_status": "pending", "reason": []}), "measurements/0/verdict", "S7"),
    ("c31_qa_accepted_without_qa04_qa10", "ct_result.v3", R,
     lambda d: d["qa"].update(decision="accepted", checks=[c for c in checks() if c["id"] not in ("QA04", "QA10")]),
     "qa/checks", "S12"),
    ("c32_frame_key_jaw_swapped", "ct_result.v3", R, lambda d: d["frames"]["upper"].update(jaw="lower"), "frames/upper/jaw", "D8"),
    ("c33_affine_not_affine", "ct_result.v3", R,
     lambda d: d["study"]["geometry"].update(affine_lps=[[0.16, 0, 0, -40], [0, 0.16, 0, -40], [0, 0, 0.16, -40], [1, 2, 3, 4]]),
     "study/geometry/affine_lps/3", "D8"),
    ("c34_na_tooth_axes_ok", "ct_result.v3", R, lambda d: d["teeth"][0].update(status="not_assessable", reason=["low_confidence"]),
     "teeth/0/axes", "D8"),
    ("c35_qa_details_phi", "ct_result.v3", R,
     lambda d: d["qa"]["checks"][0].update(details={"patient_name": "Ivanenko Petro", "birth_date": "2015-03-02"}),
     "qa/checks/0/details", "S10"),
    ("qa09_not_requested_pending", "ct_result.v3", R,
     lambda d: d["qa"]["checks"].__setitem__(7, {"id": "QA09", "status": "not_requested", "reason": ["param_pending:endo.voxel_max_mm"]}),
     "qa/checks/7/reason", "B1"),
    # ---- new rules
    ("n23_orientation_unconfirmed_with_teeth", "ct_result.v3", OU, lambda d: d["teeth"].append(copy.deepcopy(R["teeth"][0])),
     "teeth", "B2: R-QA-04"),
    ("n24_orientation_unconfirmed_with_seg", "ct_result.v3", OU,
     lambda d: d["exports"].update(dicom_seg={"file": "x.dcm", "sha256": h("s")}), "exports", "B2"),
    ("n25_mixed_item_key_fdi", "ct_result.v3", MX, lambda d: d["not_assessed"].append({"item_key": "tooth_36", "reason": ["mixed_dentition"]}),
     "not_assessed/2/item_key", "B2"),
    ("n26_model_finding_uncalibrated", "ct_result.v3", R, lambda d: d["findings"][1]["probability"].update(calibration="uncalibrated"),
     "findings/1/probability/calibration", "S7, R-FND-06"),
    ("n27_grey_norm_not_airway", "ct_result.v3", R, lambda d: m(d, 0).update(unit="grey_norm"), "measurements/0/definition_id",
     "S8, R-QA-16"),
    ("n28_signed_quality_unconfirmed", "ct_result.v3", R,
     seq(signed, lambda d: d["review"].update(image_quality_confirmed=False)), "review/image_quality_confirmed", "S12"),
    ("n29_parameter_approved_without_who", "ct_result.v3", R,
     lambda d: d["provenance"]["parameters"]["thin_bone_flag_mm"].update(status="approved"), "provenance/parameters/thin_bone_flag_mm",
     "D13"),
    ("n30_unknown_modality_accepted", "ct_result.v3", R, seq(accept_all, lambda d: d["study"].update(modality="unknown")),
     "qa/decision", "S8"),
    ("n31_dentition_not_assessed_but_limited", "ct_result.v3", R,
     lambda d: d["qa"].update(dentition={"type": "not_assessed", "block_rule_3_6": False}), "qa/decision", "QA"),
    # ---- planner
    ("p01_envelope_while_pending", "planner_export.v2", PS,
     lambda d: d["teeth"]["11"].update(envelope_mm={"buccal": {"cervical": 0.4, "middle": None, "apical": 1.3},
                                                    "lingual": {"cervical": 0.9, "middle": 1.4, "apical": 2.6}, "safety_margin_mm": 0.5}),
     "teeth/11/envelope_mm", "R-FUS-04"),
    ("p02_envelope_enabled_pending", "planner_export.v2", PS,
     lambda d: d["teeth"]["11"]["envelope_status"].update(status="enabled", reason=[]), "teeth/11", "R-FUS-04"),
    ("p03_indirect_cej_root_length", "planner_export.v2", PS, lambda d: d["teeth"]["21"].update(root_length_mm=12.0),
     "teeth/21/root_length_mm", "R-LMK-01"),
    ("p04_indirect_cej_no_flag", "planner_export.v2", PS, lambda d: d["teeth"]["21"].update(boundary_estimated=False),
     "teeth/21/boundary_estimated", "R-FUS-02"),
    ("p05_blocked_with_teeth", "planner_export.v2", PB, lambda d: d["teeth"].update({"11": planner_tooth(11, "scan")}), "teeth", "R-FUS-06"),
    ("p06_scan_without_transform", "planner_export.v2", PS, lambda d: d["teeth"]["11"].pop("transform_cbct_to_scan"), "teeth/11",
     "R-FUS-03"),
    ("p07_research_clinic_id", "planner_export.v2", PS, lambda d: d["provenance"].update(mode="research"), "study_id", "R-FUS-08"),
    ("p08_null_thickness_ok", "planner_export.v2", PS,
     lambda d: d["teeth"]["11"]["bone_thickness_mm"]["buccal"].update(middle={"value": None, "status": "ok", "reason": [],
                                                                               "interval": None, "measurement_id": "m-x"}),
     "teeth/11/bone_thickness_mm/buccal/middle", "R-MEAS-02"),
    ("p09_tooth_number_primary", "planner_export.v2", PS, lambda d: d["teeth"].update({"51": copy.deepcopy(d["teeth"]["11"])}),
     "teeth", "R-SEG-04"),
    ("p11_mixed_type_block_false", "planner_export.v2", PS, lambda d: d["dentition"].update(type="mixed"),
     "dentition/block_rule_3_6", "B2"),
    ("p12_unknown_dentition", "planner_export.v2", PS, lambda d: d["dentition"].update(type="unknown"), "dentition/block_rule_3_6", "B2"),
    ("p13_scan_fusion_qc_empty", "planner_export.v2", PS, lambda d: d.update(fusion_qc={}), "fusion_qc", "S14"),
    ("p14_scan_failed_fusion_teeth", "planner_export.v2", PS,
     lambda d: d["fusion_qc"].update(upper={"median_mm": 0.9, "p95_mm": 2.4, "status": "not_assessable", "reason": ["low_confidence"],
                                            "numbering_disagreements": ["11<->21"]}), "teeth", "S14"),
    ("p15_thickness_ok_zero", "planner_export.v2", PS,
     lambda d: d["teeth"]["11"]["bone_thickness_mm"]["buccal"]["cervical"].update(value=0.0),
     "teeth/11/bone_thickness_mm/buccal/cervical/value", "B4"),
    ("p16_thickness_ok_negative", "planner_export.v2", PS,
     lambda d: d["teeth"]["11"]["bone_thickness_mm"]["buccal"]["cervical"].update(value=-0.4),
     "teeth/11/bone_thickness_mm/buccal/cervical/value", "B4"),
    ("p17_valued_ok_with_reason", "planner_export.v2", PS,
     lambda d: d["teeth"]["11"]["bone_thickness_mm"]["buccal"]["cervical"].update(reason=["low_confidence"]),
     "teeth/11/bone_thickness_mm/buccal/cervical/reason", "D8"),
    ("p18_envelope_zero_where_na", "planner_export.v2", PA,
     lambda d: d["teeth"]["11"]["envelope_mm"]["buccal"].update(middle=0.0), "teeth/11/envelope_mm", "B4, R-FUS-04"),
    ("p19_envelope_param_state_mixed", "planner_export.v2", PA,
     lambda d: d["teeth"]["21"]["envelope_status"].update(param_status="pending", reason=["param_pending:envelope_margin_mm"]),
     "teeth/21/envelope_status/param_status", "D8"),
    ("p20_research_pub_disguise", "planner_export.v2", PS,
     lambda d: (d["provenance"].update(mode="research"), d.update(study_id="pub:toothfairy3:Q7K2M9XA_cbct", case_id="pub:toothfairy3:Q7K2M9XA")),
     "study_id", "S10"),
    ("p21_tooth_ok_no_geometry", "planner_export.v2", PL,
     lambda d: (approved_cres(d, "11"), d["teeth"]["11"].update(axis=None, apex=None, crown_tip=None)), "teeth/11/axis", "D8"),
    ("p22_enamel_cej_null", "planner_export.v2", PL, lambda d: d["teeth"]["11"].update(cej=None), "teeth/11/cej", "D8"),
    ("p23_cbct_frames_empty", "planner_export.v2", PL, lambda d: d.update(frames={}), "frames", "D8"),
    ("p24_env_enabled_with_pending_reason", "planner_export.v2", PA,
     lambda d: d["teeth"]["11"]["envelope_status"].update(reason=["param_pending:envelope_margin_mm"]),
     "teeth/11/envelope_status/reason", "D8"),
    ("p25b_na_tooth_keeps_numbers", "planner_export.v2", PL,
     lambda d: d["teeth"]["11"].update(status="not_assessable", reason=["low_confidence", "param_pending:cres_root_fraction_single_root"],
                                       center_of_resistance=None, root_length_mm=None), "teeth/11", "D8"),
    ("p26_clinical_thickness_uncalibrated", "planner_export.v2", PS,
     lambda d: d["teeth"]["11"]["bone_thickness_mm"]["buccal"]["cervical"]["interval"].update(calibration="uncalibrated"),
     "teeth/11/bone_thickness_mm/buccal/cervical/interval/calibration", "B3"),
    ("p27_clinical_scalar_without_interval", "planner_export.v2", PS, lambda d: d["teeth"]["11"]["uncertainty"].update(angulation_deg=None),
     "teeth/11/uncertainty/angulation_deg", "B3"),
    ("p28_clinical_point_uncalibrated", "planner_export.v2", PS,
     lambda d: d["teeth"]["11"]["uncertainty"]["points"].update(apex={"sigma_mm": None, "calibration": "uncalibrated"}),
     "teeth/11/uncertainty/points/apex", "B3"),
    ("p29_envelope_for_unreviewed_tooth", "planner_export.v2", PA, lambda d: d["teeth"]["11"].update(review=UNREV),
     "teeth/11/review/status", "S5"),
    ("p30_orientation_unconfirmed_with_teeth", "planner_export.v2", PO, lambda d: d["teeth"].update({"11": planner_tooth(11, "cbct_lps")}),
     "teeth", "B2"),
    ("p31_fusion_disagreement_ok", "planner_export.v2", PS, lambda d: d["fusion_qc"]["upper"].update(numbering_disagreements=["11<->21"]),
     "fusion_qc/upper", "S14"),
    ("p32_fusion_limited_tooth_ok", "planner_export.v2", PS,
     seq(lambda d: d["fusion_qc"]["upper"].update(status="limited", reason=["low_confidence"]), lambda d: approved_cres(d, "11")),
     "teeth/11/status", "S14"),
    # ---- run manifest
    ("r01_clinical_unvalidated_model", "run_manifest.v1", M, lambda d: d["models"][0].update(registry_status="not_validated"),
     "models/0/registry_status", "R-OPS-02"),
    ("r02_runpod_clinic_data", "run_manifest.v1", M,
     lambda d: (d.update(mode="research"), d["environment"].update(deployment_profile="runpod_open_data")), "study_id", "R-SEC-06"),
    ("r03_stage_order", "run_manifest.v1", M, lambda d: d["stages"].insert(1, d["stages"].pop(2)), "stages/1/name", "R-GEN-07"),
    ("r04_failed_stage_without_reason", "run_manifest.v1", M, lambda d: d["stages"][4].update(status="failed", outputs=[]),
     "stages/4/reason", "R-GEN-07"),
    ("r05_nondeterministic_clinical", "run_manifest.v1", M, lambda d: d["environment"].update(deterministic=False),
     "environment/deterministic", "R-GEN-05"),
    ("r11_clinical_no_models", "run_manifest.v1", M, lambda d: d.update(models=[]), "models", "S12"),
    ("r12_dev_profile_clinic_id", "run_manifest.v1", M,
     lambda d: (d.update(mode="research"), d["environment"].update(deployment_profile="dev")), "study_id", "S10"),
    ("r13_exit_ok_stage_failed", "run_manifest.v1", M,
     lambda d: (d["stages"][4].update(status="failed", reason=["plugin_error:x"], outputs=[]), d.update(exit_status="ok", reason=[])),
     "exit_status", "S12"),
    ("r14_plugin_failed_no_reason", "run_manifest.v1", M,
     lambda d: d["stages"][10]["plugins"].append({"name": "implant", "version": "1.0.0", "status": "failed", "reason": []}),
     "stages/10/plugins/2/reason", "S12"),
    ("r15_pass_failed_empty_reason", "run_manifest.v1", M, lambda d: d["stages"][1]["passes"][1].update(status="failed", reason=[]),
     "stages/1/passes/1/reason", "S12"),
    ("r16_clinical_profile_b_v1", "run_manifest.v1", M, lambda d: d["environment"].update(deployment_profile="B_eu_server"),
     "environment/deployment_profile", "A31"),
    ("n32_manifest_not_requested_not_in_release", "run_manifest.v1", M,
     lambda d: d["stages"][8].update(status="not_requested", reason=["not_in_release"]), "stages/8/reason", "D6"),
    # ---- second review round (review-phase2-recheck.md, appendix A): every probe the schema can express
    ("b01_block_structure_tooth36", "ct_result.v3", MX,
     lambda d: d["measurements"].append(new_meas(id="m-m30-n0005", inputs=["seg:mandible"], verdict=verdict_off("thin_bone_flag_mm"),
                                                 target={"jaw": "lower", "side": "buccal", "structure": "tooth_36", "level": "crest-3mm"})),
     "measurements/1/target/structure", "S17"),
    ("b02_block_id_dot_token", "ct_result.v3", MX,
     lambda d: d["measurements"].append(new_meas(id="m-m30.36.buccal", inputs=["seg:mandible"], verdict=verdict_off("thin_bone_flag_mm"),
                                                 target={"jaw": "lower", "side": "buccal"})), "measurements/1/id", "S17"),
    ("b03_block_id_letter_token", "ct_result.v3", MX,
     lambda d: d["measurements"].append(new_meas(id="m-m30-t36-buccal", inputs=["seg:tooth36", "l-cej.36.buccal"],
                                                 verdict=verdict_off("thin_bone_flag_mm"), target={"jaw": "lower", "side": "buccal"})),
     "measurements/1/id", "S17"),
    ("b04_block_finding_free_strings", "ct_result.v3", MX,
     lambda d: d["findings"].append(dict(copy.deepcopy(R["findings"][1]), id="f-f05-n0001", type="restoration_crown_36",
                                         target={"jaw": "lower", "side": "left", "structure": "crown_of_36"}, measurements=["m-m27-36"],
                                         evidence=[dict(copy.deepcopy(EVID[0]), file=f"{SID}_ev_36.png")])),
     "findings/0", "S17"),
    ("b05_block_landmark_name", "ct_result.v3", MX,
     lambda d: d["landmarks"].append({k2: v for k2, v in copy.deepcopy(R["landmarks"][0]).items() if k2 not in ("fdi", "surface")}
                                     | {"id": "l-l15-n0001", "row_id": "L15", "name": "apex_36", "method": "image"}),
     "landmarks/0/name", "S17"),
    ("b06_block_reason_suffix", "ct_result.v3", MX,
     lambda d: d["not_assessed"].append({"item_key": "per_tooth_b", "reason": ["mixed_dentition", "dependency:m-m30-36-buccal"]}),
     "not_assessed/2/reason/1", "S17"),
    ("b07_block_qa_details_fdi", "ct_result.v3", MX, lambda d: d["qa"]["checks"][8].update(details={"teeth_fdi": [11, 21, 36]}),
     "qa/checks/8/details", "S17, D26"),
    ("b08_block_level_36", "ct_result.v3", MX,
     lambda d: d["measurements"].append(new_meas(id="m-m30-n0006", inputs=["seg:mandible"], verdict=verdict_off("thin_bone_flag_mm"),
                                                 target={"jaw": "lower", "level": "36"})), "measurements/1/target/level", "S17"),
    ("b09_block_export_name", "ct_result.v3", MX,
     lambda d: d["exports"].update(dicom_sr={"file": f"{SID}_sr_tooth36.dcm", "sha256": h("sr")}), "exports/dicom_sr/file", "S17"),
    ("o01_unconfirmed_side_measurement", "ct_result.v3", OU,
     lambda d: d["measurements"].append(dict(copy.deepcopy(R["measurements"][3]), id="m-m72-n0007", status="ok", value=3.2, reason=[],
                                             interval=cal(2.6, 3.8), inputs=["seg:canal"],
                                             target={"side": "left", "structure": "mandibular_canal"})),
     "measurements/1/status", "B5"),
    ("o02_unconfirmed_side_landmark", "ct_result.v3", OU,
     lambda d: d["landmarks"].append({k2: v for k2, v in copy.deepcopy(R["landmarks"][0]).items() if k2 not in ("fdi", "surface")}
                                     | {"id": "l-l07-n0001", "row_id": "L07", "name": "condylion", "side": "left", "method": "image"}),
     "landmarks/0/status", "B5"),
    ("po01_unconfirmed_planner_frames", "planner_export.v2", PO, lambda d: d.update(frames={"upper": planner_frame("upper", UPPER_USED)}),
     "frames", "S16"),
    ("po02_unconfirmed_planner_bone_stl", "planner_export.v2", PO,
     lambda d: d.update(bone_envelope_files={"upper": {"file": f"{SID}_bone_upper.stl", "sha256": h("b"), "status": "ok", "reason": []}}),
     "", "S16"),
    ("pb01_block_planner_frames", "planner_export.v2", PB,
     lambda d: (d.update(frame="cbct_lps", coordinate_system="CBCT, LPS millimetres", frames={"upper": planner_frame("upper", UPPER_USED)}),
                d.pop("fusion_qc"), d.pop("note"), d["source"].update(scans=[])), "frames", "S16"),
    ("pb02_block_planner_fusion_fdi", "planner_export.v2", PB,
     lambda d: d.update(fusion_qc={"upper": {"median_mm": 0.1, "p95_mm": 0.2, "status": "limited", "reason": ["low_confidence"],
                                             "numbering_disagreements": ["53<->13"]}}), "fusion_qc", "S17"),
    ("pb03_block_planner_note", "planner_export.v2", PB, lambda d: d.update(note="53 and 63 retained, 13 and 23 impacted"), "note", "S17"),
    ("q01_child12_accepted_no_age_ood", "ct_result.v3", R, seq(child12_accepted, lambda d: d["qa"].update(ood=[])), "qa", "S19"),
    ("q02_child12_age_in_distribution", "ct_result.v3", R, seq(child12_accepted, lambda d: d["qa"].update(ood=ood())), "qa", "S19"),
    ("q03_accepted_mandatory_not_requested", "ct_result.v3", R,
     seq(accept_all, lambda d: d["qa"]["checks"].__setitem__(3, {"id": "QA04", "status": "not_requested", "reason": ["not_in_request"]})),
     "qa/checks/3/status", "S18"),
    ("q04_qa04_failed_orientation_consistent", "ct_result.v3", R,
     lambda d: d["qa"]["checks"].__setitem__(3, {"id": "QA04", "status": "not_assessable", "reason": ["low_confidence"]}),
     "qa/checks", "D22"),
    ("q05_qa_details_numeric_phi", "ct_result.v3", R,
     lambda d: d["qa"]["checks"][0].update(details={"patient_birth_date": 19870412}), "qa/checks/0/details", "D26"),
    ("q06_orientation_confirmed_no_who", "ct_result.v3", R, lambda d: d["qa"].update(orientation={"status": "confirmed", "reason": []}),
     "qa/orientation", "D22"),
    ("m01_m72_verdict_not_applicable", "ct_result.v3", R,
     lambda d: m(d, 3).update(verdict={"status": "enabled", "value": "contact", "parameters": [], "param_status": "not_applicable",
                                       "reason": []}), "measurements/3/verdict", "S21"),
    ("m02_verdict_approved_snapshot_pending", "ct_result.v3", R,
     lambda d: m(d, 0).update(verdict={"status": "enabled", "value": "thin_bone", "parameters": ["thin_bone_flag_mm"],
                                       "param_status": "approved", "reason": []}), "measurements/0/verdict/param_status", "S21"),
    ("m03_thickness_signed_negative", "ct_result.v3", R, lambda d: m(d, 0).update(signed=True, value=-0.3, interval=cal(-0.5, -0.1)),
     "measurements/0/signed", "S22"),
    ("m04_thickness_unit_swap_zero", "ct_result.v3", R, lambda d: m(d, 0).update(unit="deg", value=0.0, interval=cal(0.0, 0.2)),
     "measurements/0/unit", "S22"),
    ("m05_ok_below_start_limit", "ct_result.v3", R, lambda d: m(d, 0).update(value=0.3, interval=cal(0.2, 0.4)),
     "measurements/0/value", "S19"),
    ("m06_low_number_and_censored", "ct_result.v3", R, lambda d: m(d, 0)["interval"].update(low_censored="below_resolution"),
     "measurements/0/interval/low", "D20"),
    ("m08_param_snapshot_empty", "ct_result.v3", R, lambda d: d["provenance"].update(parameters={}), "provenance/parameters", "S21"),
    ("m09_protective_declared_verdict", "ct_result.v3", R,
     lambda d: d["provenance"]["parameters"]["resolution_limit_mm"].update(kind="verdict"),
     "provenance/parameters/resolution_limit_mm/kind", "S19"),
    ("m10_research_ok_censored", "ct_result.v3", RS, lambda d: m(d, 0).update(status="ok", reason=[], interval=dict(CAL_RES, calibration="uncalibrated")),
     "measurements/0/interval", "S20"),
    ("m11_m31_room_shown_while_pending", "ct_result.v3", R,
     lambda d: d["measurements"].append(new_meas(id="m-m31-11-buccal-3mm", definition_id="M31", value=0.4, interval=cal(0.22, 0.58),
                                                 verdict=None)), "measurements/4/review/status", "S21"),
    ("t01_tooth_rejected_still_ok", "ct_result.v3", R,
     lambda d: d["teeth"][0].update(review={"status": "rejected", "by_role": "doctor", "event_id": "e-9"}), "teeth/0/status", "D23"),
    ("t02_landmark_rejected_still_ok", "ct_result.v3", R,
     lambda d: d["landmarks"][0].update(review={"status": "rejected", "by_role": "doctor", "event_id": "e-9"}), "landmarks/0/status", "D23"),
    ("f01_f08_shown_verdict_null", "ct_result.v3", R,
     lambda d: d["findings"][0].update(status="ok", reason=[], confidence_level="suspects", severity="attention", verdict=None,
                                       evidence=copy.deepcopy(EVID)), "findings/0/verdict", "S21"),
    ("f02_f05_basis_swapped", "ct_result.v3", R,
     lambda d: d["findings"][1].update(basis="measurement_rule", probability=None, measurements=["m-m27-36"]), "findings/1/basis", "S21"),
    ("f03_f02_impacted_verdict_null", "ct_result.v3", R,
     lambda d: d["findings"][2].update(status="limited", reason=["metal_artifact"], confidence_level="suspects", severity="attention",
                                       verdict=None, evidence=copy.deepcopy(EVID), measurements=["m-m27-36"]), "findings/2/verdict", "S21"),
    ("l01_clinical_landmark_ok_no_sigma", "ct_result.v3", R, lambda d: d["landmarks"][0].update(sigma_mm=None), "landmarks/0/sigma_mm", "S20"),
    ("l02_clinical_axes_no_uncertainty", "ct_result.v3", R,
     lambda d: d["teeth"][0]["axes"]["ceph"].update(angular_uncertainty_deg=None, uncertainty_calibration="uncalibrated"),
     "teeth/0/axes/ceph", "S20, S9"),
    ("s01_signed_selfdeclared", "ct_result.v3", R, all_reviewed_engineer, "review", "D21"),
    ("s02_signed_research", "ct_result.v3", RS, seq(all_reviewed_engineer,
                                                    lambda d: d["review"].update(audit_log_file=f"{SID}_audit.jsonl"),
                                                    lambda d: d["review"]["signed"].update(by_role="doctor")),
     "review/signed", "D21: звіт `research` не підписується"),
    ("pl01_clinical_apices_no_uncertainty", "planner_export.v2", PA,
     lambda d: d["teeth"]["11"].update(apices=[GEO[11]["apex"], [-2.6, -25.0, 21.5]], n_roots=2), "teeth/11/uncertainty/apices", "S20"),
    ("pl02_clinical_thickness_map_uncalibrated", "planner_export.v2", PA,
     lambda d: d["teeth"]["11"]["bone_thickness_map"]["buccal"][0]["interval"].update(calibration="uncalibrated"),
     "teeth/11/bone_thickness_map/buccal/0/interval/calibration", "S20"),
    ("pl03_thickness_ok_censored_envelope", "planner_export.v2", PA,
     lambda d: d["teeth"]["11"]["bone_thickness_mm"]["buccal"]["cervical"].update(value=0.7, interval=copy.deepcopy(CAL_RES)),
     "teeth/11/bone_thickness_mm/buccal/cervical", "S20"),
    ("pl04_envelope_review_selfdeclared", "planner_export.v2", PA,
     lambda d: d["teeth"]["11"].update(review={"status": "reviewed", "by_role": None, "event_id": None}), "teeth/11/review", "D21"),
    ("pl05_scan_fusion_ok_without_lower_scan", "planner_export.v2", PS,
     lambda d: d["fusion_qc"].update(lower={"median_mm": 0.1, "p95_mm": 0.2, "status": "ok", "reason": [], "numbering_disagreements": []}),
     "source/scans", "D27"),
    ("pl07_research_lowercase_clinic_id", "planner_export.v2", PL,
     lambda d: (d["provenance"].update(mode="research"), d.update(study_id="pub:x:q7k2m9xa_cbct", case_id="pub:x:q7k2m9xa")),
     "study_id", "D25"),
    ("pl08_zero_uncertainty", "planner_export.v2", PA, lambda d: d["teeth"]["11"]["uncertainty"]["points"]["apex"].update(sigma_mm=0.0),
     "teeth/11/uncertainty/points/apex/sigma_mm", "S20"),
    ("pl09_frames_unstructured", "planner_export.v2", PL, lambda d: d.update(frames={"upper": {}}), "frames/upper", "S16"),
    ("r21_clinical_qa_not_requested", "run_manifest.v1", M,
     lambda d: (stage(d, "qa").update(status="not_requested", reason=["not_in_request"], outputs=[]), stage(d, "qa").pop("passes")),
     "stages/1", "S18"),
    ("r22_clinical_review_not_requested", "run_manifest.v1", M,
     lambda d: stage(d, "review").update(status="not_requested", reason=["not_in_request"]), "stages/12", "S18"),
    ("r23_rejected_but_analysed", "run_manifest.v1", M, lambda d: d.update(exit_status="rejected", reason=["qa_rejected"]),
     "stages/4/status", "S18"),
    ("r24_ok_with_qa_skipped", "run_manifest.v1", M,
     lambda d: (stage(d, "qa").update(status="skipped", reason=["not_in_release"], outputs=[]), stage(d, "qa").pop("passes"),
                d.update(exit_status="ok", reason=[])), "stages/1", "S18"),
    ("r25_clinical_deidentify_skipped", "run_manifest.v1", M,
     lambda d: stage(d, "deidentify").update(status="skipped", reason=["not_in_release"], outputs=[]), "stages/2/status", "D24"),
    ("r26_qa_without_anatomy_pass", "run_manifest.v1", M,
     lambda d: stage(d, "qa").update(passes=[p for p in stage(d, "qa")["passes"] if p["name"] == "header"]), "stages/1", "D24"),
    ("r27_manifest_no_outputs", "run_manifest.v1", M, lambda d: d.update(outputs=[]), "outputs", "D24"),
    ("r28_dev_lowercase_clinic_id", "run_manifest.v1", M, lambda d: dev_id(d, "pub:x:q7k2m9xa_cbct"), "study_id", "D25"),
    ("r29_runpod_phantom_clinic_id", "run_manifest.v1", M, lambda d: dev_id(d, "phantom:q7k2m9xa_cbct", "runpod_open_data"),
     "study_id", "D25"),
    ("r30_dev_hyphen_clinic_id", "run_manifest.v1", M, lambda d: dev_id(d, "pub:x:Q7K2M9XA-cbct"), "study_id", "D25"),
    # ---- third review round (review-phase2-recheck2.md): every probe the schema can express
    ("k01_block_structure_tooth_words", "ct_result.v3", MX,
     lambda d: d["measurements"].append(new_meas(id="m-m30-n0008", inputs=["seg:mandible"], verdict=verdict_off("thin_bone_flag_mm"),
                                                 target={"jaw": "lower", "side": "buccal", "structure": "lower_left_first_molar"})),
     "measurements/1/target/structure", "S17"),
    ("k02_block_number_words", "ct_result.v3", MX,
     lambda d: d["measurements"].append(new_meas(id="m-m30-n0009", inputs=["seg:mandible"], verdict=verdict_off("thin_bone_flag_mm"),
                                                 target={"jaw": "lower", "structure": "tooth_thirty_six"})),
     "measurements/1/target/structure", "S17, D35"),
    ("k03_block_landmark_tooth_words", "ct_result.v3", MX,
     lambda d: d["landmarks"].append({k2: v for k2, v in copy.deepcopy(R["landmarks"][0]).items() if k2 not in ("fdi", "surface")}
                                     | {"id": "l-l15-n0002", "row_id": "L15", "name": "lower_left_first_molar_apex", "method": "image"}),
     "landmarks/0/name", "S17"),
    ("k04_block_finding_tooth_words", "ct_result.v3", MX,
     lambda d: d["findings"].append(dict(copy.deepcopy(R["findings"][1]), id="f-f05-n0002", type="lower_left_first_molar_crown",
                                         target={"jaw": "lower"}, evidence=[dict(copy.deepcopy(EVID[0]),
                                                                                 file=f"{SID}_ev_f-f05-n0002_1.png")])),
     "findings/0/type", "S17"),
    ("k05_block_export_prefix_digits", "ct_result.v3", MX,
     lambda d: d["exports"].update(dicom_sr={"file": f"{SID}_36_sr.dcm", "sha256": h("sr")}), "exports/dicom_sr/file", "D35"),
    ("k06_block_mask_prefix_digits", "ct_result.v3", MX, lambda d: d["segmentation"].update(mask_file=f"{SID}_36_labels.nii.gz"),
     "segmentation/mask_file", "D35"),
    ("st01_ok_lower_bound_below_floor", "ct_result.v3", R, lambda d: m(d, 0).update(interval=cal(0.4, 1.2)),
     "measurements/0/interval/low", "S19"),
    ("st02_device_without_profile_accepted", "ct_result.v3", R,
     seq(accept_all, lambda d: d["study"]["device"].update(profile=None)), "qa", "D37"),
    ("st03_lower_plane_upper_tooth", "ct_result.v3", R, lambda d: d["frames"]["lower"].update(teeth_used=[31, 41, 11]),
     "frames/lower/teeth_used/2", "D37"),
    ("pn1_planner_lower_bound_below_floor", "planner_export.v2", PA,
     lambda d: d["teeth"]["11"]["bone_thickness_mm"]["buccal"]["cervical"].update(interval=cal(0.4, 1.2)),
     "teeth/11/bone_thickness_mm/buccal/cervical/interval/low", "S19"),
    ("v01_m03_contact_without_threshold", "ct_result.v3", R,
     lambda d: d["measurements"].append(new_meas(id="m-m03-36-site", definition_id="M03", target={"fdi": 36, "structure": "mandibular_canal"},
                                                 value=2.4, interval=cal(2.0, 2.8), inputs=["seg:canal_left"],
                                                 verdict={"status": "enabled", "value": "contact", "parameters": [],
                                                          "param_status": "not_applicable", "reason": []})),
     "measurements/4/verdict", "S21"),
    ("v02_m06_contact_without_threshold", "ct_result.v3", R,
     lambda d: d["measurements"].append(new_meas(id="m-m06-26-site", definition_id="M06", target={"jaw": "upper", "structure": "sinus_floor"},
                                                 value=3.1, interval=cal(2.7, 3.5), inputs=["seg:sinus_left"],
                                                 verdict={"status": "enabled", "value": "contact", "parameters": [],
                                                          "param_status": "not_applicable", "reason": []})),
     "measurements/4/verdict", "S21"),
    ("v03_finding_type_of_another_row", "ct_result.v3", R, lambda d: d["findings"][1].update(type="dehiscence"), "findings/1/type", "D38"),
    ("v04_tier2_row_in_clinical", "ct_result.v3", R,
     lambda d: d["findings"].append(dict(copy.deepcopy(R["findings"][1]), id="f-f12-11", row_id="F12", type="pulp_not_visible")),
     "findings/3/row_id", "D38, R-MIG-04"),
    ("v07_parameter_approved_by_empty", "ct_result.v3", R,
     lambda d: d["provenance"]["parameters"]["thin_bone_flag_mm"].update(status="approved", approved_by="", approved_at="2026-11-02T09:00:00Z"),
     "provenance/parameters/thin_bone_flag_mm/approved_by", "D38"),
    ("x01_tier2_measurement_in_clinical", "ct_result.v3", R,
     lambda d: d["measurements"].append(new_meas(id="m-m04-site", definition_id="M04", unit="deg", value=0.0, interval=cal(0.0, 0.2),
                                                 verdict=None)), "measurements/4/definition_id", "D35"),
    ("u01_unconfirmed_side_in_level", "ct_result.v3", OU,
     lambda d: d["measurements"].append(new_meas(id="m-m30-n0010", inputs=["seg:mandible"], verdict=verdict_off("thin_bone_flag_mm"),
                                                 target={"jaw": "lower", "level": "left"})), "measurements/1", "D33"),
    ("u03_unconfirmed_go_without_side", "ct_result.v3", OU,
     lambda d: d["landmarks"].append({k2: v for k2, v in copy.deepcopy(R["landmarks"][0]).items() if k2 not in ("fdi", "surface")}
                                     | {"id": "l-l05-n0001", "row_id": "L05", "name": "gonion", "method": "image"}),
     "landmarks/0", "D33"),
    ("n01_anatomy_pass_failed_exit_ok", "run_manifest.v1", M,
     lambda d: (stage(d, "qa")["passes"][1].update(status="failed", reason=["plugin_error:anatomy"]), d.update(exit_status="ok", reason=[])),
     "stages/1/status", "D36"),
    ("n02_rejected_without_qa", "run_manifest.v1", M,
     lambda d: (stage(d, "qa").update(status="skipped", reason=["not_in_release"], outputs=[]), stage(d, "qa").pop("passes"),
                [stage(d, n).update(status="skipped", reason=["qa_rejected"], outputs=[])
                 for n in ("segment", "landmarks", "measure", "detect", "fuse", "plugins")],
                d.update(exit_status="rejected", reason=["qa_rejected"])), "stages/1", "D36"),
    ("n03_outputs_without_result", "run_manifest.v1", M,
     lambda d: d.update(outputs=[{"file": "notes.txt", "sha256": h("n"), "schema": None}]), "outputs", "D36"),
]


def path_of(e):
    return "/".join(str(p) for p in e.absolute_path)


def leaves(errs):
    out = []

    def walk(e):
        for c in e.context or []:
            walk(c)
        out.append(e)
    for e in errs:
        walk(e)
    return out


report, fails = [], 0
for fname, (sname, doc) in POSITIVE.items():
    (EX / fname).write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    errs = list(V[sname].iter_errors(doc))
    ok = not errs
    fails += not ok
    report.append({"file": fname, "schema": sname, "expect": "valid", "result": "valid" if ok else "INVALID", "ok": ok,
                   "detail": "; ".join(f"{path_of(e)}: {e.message[:140]}" for e in leaves(errs)[:4])})
for name, sname, base, fn, expect, rule in NEG:
    doc = copy.deepcopy(base)
    fn(doc)
    (EX / "negative" / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    errs = list(V[sname].iter_errors(doc))
    paths = sorted({path_of(e) for e in leaves(errs)})
    hit = ("" in paths) if expect == "" else any(p == expect or p.startswith(expect + "/") for p in paths)
    ok = bool(errs) and hit
    fails += not ok
    report.append({"file": f"negative/{name}.json", "schema": sname, "expect": f"invalid at {expect or '/'}",
                   "result": "invalid" if errs else "VALID", "ok": ok, "rule": rule, "detail": ", ".join(paths[:5])})


def geometry_problems():
    """The synthetic values must still respect LPS and anatomy, because side tests use them as fixtures (D32)."""
    out = []

    def side_ok(fdi, pt, what, where):
        if pt is not None and (pt[0] > 0) != (int(str(fdi)[0]) in (2, 3)):
            out.append(f"{where}: {what} of tooth {fdi} at x={pt[0]} (LPS +x = patient's left)")
    for fname, (sname, doc) in POSITIVE.items():
        if sname == "ct_result.v3":
            for lm in doc["landmarks"]:
                if "fdi" in lm:
                    side_ok(lm["fdi"], lm["point_lps"], lm["id"], fname)
            for t in doc["teeth"]:
                ax = (t.get("axes") or {}).get("anatomic")
                if ax:
                    side_ok(t["fdi"], ax["from_lps"], "apex", fname)
                    upper = int(str(t["fdi"])[0]) in (1, 2)
                    if (ax["direction"][2] > 0) == upper:
                        out.append(f"{fname}: tooth {t['fdi']} apex->crown points the wrong way (z={ax['direction'][2]})")
        elif sname == "planner_export.v2":
            for k, t in doc["teeth"].items():
                side_ok(k, t["apex"], "apex", fname)
                if t["apex"] and t["crown_tip"] and (t["crown_tip"][2] > t["apex"][2]) == (k[0] in "12"):
                    out.append(f"{fname}: tooth {k} crown tip and apex are upside down")
                ids = {v["measurement_id"] for s in ("buccal", "lingual") for v in t["bone_thickness_mm"][s].values() if isinstance(v, dict)}
                if any(f"-{k}-" not in i for i in ids):
                    out.append(f"{fname}: tooth {k} cites measurement ids of another tooth")
                if any(isinstance(v, str) and f"_{k}_" not in v for v in (t.get("files") or {}).values()):
                    out.append(f"{fname}: tooth {k} points to STL files of another tooth")
    return out


for p in geometry_problems():
    fails += 1
    report.append({"file": "geometry", "schema": "-", "expect": "LPS and anatomy", "result": "PROBLEM", "ok": False, "detail": p})
(OUTD / "examples_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
for r in report:
    if not r["ok"]:
        print("FAIL", r["file"], "|", r["result"], "|", r["detail"][:400])
print(f"positive {len(POSITIVE)}, negative {len(NEG)}, failures {fails}")
sys.exit(1 if fails else 0)
