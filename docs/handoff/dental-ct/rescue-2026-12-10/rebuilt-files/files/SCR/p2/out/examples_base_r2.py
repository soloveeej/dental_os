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
                 inputs=["seg:pharynx", "m-m115-n0002"], unit_="mm3"),
            meas("m-m115-n0002", "M115", {"structure": "pharynx"}, 0.42, "ok", [], cal(0.38, 0.46), inputs=["seg:pharynx"],
                 unit_="grey_norm")]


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
                         {"item_key": "per_tooth_measurements", "reason": ["mixed_dentition"]}]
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
