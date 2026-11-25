"""Deliberate breaks of the safety rules (audit of 17.11.2026, P1-14; process rule 9.5 of the audit).

Each entry switches one rule off in a temporary copy of the package; `run.py` then runs the whole test suite,
which must fail ("caught"). An entry marked `redundant` names the neighbouring check that holds the same
behaviour, so a passing suite is expected for it alone (the audit's V2, V6, V6b); its pair is in COMBINATIONS
and must be caught together.

Identifiers A1-V8 are the audit's (78 breaks, 17.11.2026; old strings updated where the code changed since; N3 -
Clopper-Pearson on 10x the decisions - is replaced by X19, the code it broke is gone); X01-X.. hold the rules added
after the audit. `tests/test_mutation_catalog.py` checks that every entry still
applies to the code exactly once, so the catalog cannot silently fall behind the code.

Entry: (id, file relative to the package, old text, new text, what the break removes[, "redundant: why"])
"""
S = "src/photoanalysis/"
MUT = [
    # --- Q5 condition of L1 (calibration/l1.py) ---------------------------------------------------------------
    ("A1", S + "calibration/l1.py", "    elif abs(photo_day - widths.scan_day) > st.max_date_gap_days:", "    elif False:", "Q5: photo and scan more than 30 days apart"),
    ("A2", S + "calibration/l1.py", "        if not doctor_same_timepoint:", "        if False:", "Q5: unknown photo date"),
    ("A3", S + "calibration/l1.py", "        if ev.kind in WIDTH_CHANGING and touched and lo <= ev.day <= hi:", "        if False:", "Q5: IPR / veneer on 11/21 between scan and photo"),
    ("A4", S + "calibration/l1.py", "    if abs(s11 - s21) > st.consistency_k * combined:", "    if False:", "Q5: scales from 11 and 21 disagree"),
    ("A5", S + "calibration/l1.py", "    max_date_gap_days: int = 30", "    max_date_gap_days: int = 45", "Q5: the 30-day limit itself"),
    # --- millimetres only through a calibration (core/units.py) -----------------------------------------------
    ("B1", S + "core/units.py", "    if not calibration.usable:", "    if False:", "mm from a failed / poor calibration"),
    ("B2", S + "core/units.py", "    if calibration.valid_region != region:", "    if False:", "mm outside the calibration region"),
    ("B3", S + "core/units.py", "    if calibration.image_id != image_id:", "    if False:", "mm with the calibration of another image"),
    ("T5", S + "core/units.py", "    if calibration is None:", "    if False:", "mm without any calibration"),
    # --- parity -----------------------------------------------------------------------------------------------
    ("C1", S + "analyzers/parity/fusion.py", "        if p_mirror >= threshold and p_free > 0.5:", "        if p_mirror >= threshold:", "parity: uploader prior may decide 'mirrored' alone"),
    ("C2", S + "analyzers/parity/fusion.py", "        elif 1 - p_mirror >= threshold and p_free < 0.5:", "        elif 1 - p_mirror >= threshold:", "parity: uploader prior may decide 'direct' alone"),
    ("C3", S + "analyzers/parity/fusion.py", "THRESHOLD = 0.98", "THRESHOLD = 0.90", "parity threshold 0.98 -> 0.90"),
    # --- norms ------------------------------------------------------------------------------------------------
    ("D1", S + "norms/lookup.py", '    if not entry.get("verified", False) or entry["unit"] != unit or value is None:', '    if entry["unit"] != unit or value is None:', "norm flag from an unverified norm"),
    ("D2", S + "norms/lookup.py", '    if not entry.get("verified", False) or entry["unit"] != unit or value is None:', '    if not entry.get("verified", False) or value is None:', "norm flag across different units"),
    # --- planner inputs (planner_bridge/inputs.py) ------------------------------------------------------------
    ("E1", S + "planner_bridge/inputs.py", '        if p.side_dependent and any(s.parity is None or s.parity.value == "undetermined" for s in sources):', "        if False:", "planner input usable with undetermined parity"),
    ("E2", S + "planner_bridge/inputs.py", '        if pin.get("requires_mm") and p.status == "determined" and p.unit != "mm":', "        if False:", "planner input usable without mm"),
    ("E3", S + "planner_bridge/inputs.py", '                if "max_abs_yaw_deg" in pose and abs(hp.yaw_deg) > pose["max_abs_yaw_deg"]:', "                if False:", "planner input usable beyond the yaw limit"),
    ("E4", S + "planner_bridge/inputs.py", '                if "max_abs_pitch_deg" in pose and abs(hp.pitch_deg) > pose["max_abs_pitch_deg"]:', "                if False:", "planner input usable beyond the pitch limit"),
    ("E5", S + "planner_bridge/inputs.py", '        if pin["role"] == "target" and p.norm_range and not p.norm_range.get("verified"):', "        if False:", "target from an unverified norm (ADR-0003)"),
    ("E6", S + "planner_bridge/inputs.py", '                if hp is None:\n                    reasons.append("HEAD_POSE")\n                    break', "                if hp is None:\n                    continue", "planner input usable when the head pose is unknown"),
    ("T1", S + "planner_bridge/inputs.py", "        usable = not reasons and p.value is not None", "        usable = True", "planner input always usable"),
    # --- API roles, review, uploads (api/app.py) ----------------------------------------------------------------
    ("F1", S + "api/app.py", '"review": {"doctor"},', '"review": {"doctor", "assistant"},', "API: an assistant may approve"),
    ("F2", S + "api/app.py", '"image.correct": {"doctor"},', '"image.correct": {"doctor", "assistant"},', "API: an assistant may correct view / side / parity"),
    ("F3", S + "api/app.py", "        if if_match.strip('\"') != str(doc[\"revision\"]):", "        if False:", "API: review of a stale revision"),
    ("F4", S + "api/app.py", '            img = normalize_image(data, image_id, f"{image_id}{ext}")', "            img = normalize_image(data, image_id, file.filename)", "API: uploaded file name kept"),
    ("F5", S + "api/app.py", '"planner.read": {"doctor", "service"},', '"planner.read": {"doctor", "service", "assistant", "auditor"},', "API: planner inputs readable by other roles"),
    ("P1", S + "api/app.py", '        if analyses_of(m["case_id"], m["timepoint"]):', "        if False:", "API: image corrected outside the review after a result exists"),
    ("P2", S + "api/app.py", '"image.delete": {"doctor", "admin"},', '"image.delete": {"doctor", "admin", "assistant"},', "API: an assistant may delete images"),
    ("P3", S + "api/app.py", '"analysis.read": {"doctor", "assistant", "service"},', '"analysis.read": {"doctor", "assistant", "service", "admin", "auditor"},', "API: admin and auditor read clinical results"),
    ("P4", S + "api/app.py", '        if not who or who.get("role") not in ROLES:\n            raise ApiError(401, "invalid token")', '        if not who:\n            who = {"user_id": "anonymous", "role": "doctor"}', "API: an unknown token is accepted as a doctor"),
    ("P5", S + "api/app.py", '                pi["blocking_reasons"] = [r for r in pi["blocking_reasons"] if r not in RESOLVED_BY_DOCTOR]', '                pi["blocking_reasons"] = []', "API: a typed value clears every blocking reason (calibration, parity, pose, norm)"),
    ("P6", S + "api/app.py", '        if status == "approved_with_changes" and not overrides:', "        if False:", "API: approved_with_changes without a change"),
    ("P7", S + "api/app.py", '        actor_doc = {"user_id": who["user_id"], "role": "doctor"}', '        actor_doc = {"user_id": "someone", "role": "doctor"}', "API: the reviewer identity in the record"),
    ("V4b", S + "api/app.py", '                    m["landmark_overrides"][ref] = [float(value[0]), float(value[1]), flipped.get(iid, False)]', '                    m["landmark_overrides"][ref] = [float(value[0]), float(value[1])]', "fix 4: the frame of a correction is not stored"),
    ("V5", S + "api/app.py", '        scope = f"upload|{case_id}|{timepoint}"', '        scope = "upload"', "fix 5: idempotency key shared between cases"),
    ("V6", S + "api/app.py", "        for o in overrides:  # everything is checked before anything changes\n            _validate_override(o, doc)", "        pass", "fix 6: review not validated before anything changes",
     "redundant: the contract check of the reviewed result (V6b) refuses the same reviews"),
    ("V6b", S + "api/app.py", '        problems = validate_result(new_doc, cfg)\n        if problems:\n            raise ApiError(422, "the review does not give a valid result", detail="; ".join(problems[:5]))', "        problems = []", "fix 6: reviewed result stored without the contract check",
     "redundant: the validation of each override before anything changes (V6) refuses the same reviews"),
    ("V7", S + "api/app.py", '        check_body("CaseCreate", body)  # patient: age and sex only - no names, contacts or dates (spec 13.2)', "        pass", "fix 7: case body with names / contacts accepted"),
    ("V8", S + "api/app.py", "        problems = res.problems or validate_result(doc, cfg)  # again, with the API's ids and URIs\n        if problems:\n            raise AnalysisFailed(\"; \".join(problems[:5]))", "        problems = []", "API: analysis stored without the contract check"),
    # --- frontal parameters (analyzers/smile/frontal.py) --------------------------------------------------------
    ("G1", S + "analyzers/smile/frontal.py", '        e_r, src = _unit(mc.p("pu_r") - mc.p("pu_l")), "interpupillary"', '        e_r, src = _unit(mc.p("pu_l") - mc.p("pu_r")), "interpupillary"', "lateral sign flipped (patient right <-> left)"),
    ("G2", S + "analyzers/smile/frontal.py", "    vals = np.degrees(np.arctan2(_dot(v, e_d), _dot(v, e_r)))  # + when the patient's right end is lower", "    vals = np.degrees(np.arctan2(-_dot(v, e_d), _dot(v, e_r)))", "cant sign flipped"),
    ("G3", S + "analyzers/smile/frontal.py", '    if ctx.cfg.param(key).get("side_dependent") and (state.parity is None or state.parity.value == "undetermined"):\n        raise Undetermined("PARITY_UNDETERMINED")', '    if False:\n        raise Undetermined("PARITY_UNDETERMINED")', "side-dependent value computed with undetermined parity"),
    ("T3", S + "analyzers/smile/frontal.py", '        r.undetermined_reason = "LOW_CONFIDENCE"\n        r.extras["rejected_value"] = _r(summ.estimate, unit)', "        pass", "low-confidence value reported as determined"),
    ("V1", S + "analyzers/smile/frontal.py", '    if mc.has(f"gz_{tooth}", VISIBLE):  # an "estimated" zenith is hidden under the lip (spec 12.2)\n        top = mc.p(f"gz_{tooth}", VISIBLE)', '    if mc.has(f"gz_{tooth}", POSITIONED):\n        top = mc.p(f"gz_{tooth}", POSITIONED)', "fix 1: an 'estimated' zenith under the lip counted as a visible crown"),
    ("V2", S + "analyzers/smile/frontal.py", '    if state.mask_of("lip_upper") is None:  # without the lip a gingival band cannot be told from "average"', "    if False:", "fix 2: lip line without the upper-lip mask",
     "redundant: without the lip mask the lip-line points are missing, and the landmark check gives LANDMARK_OCCLUDED (audit E18)"),
    # --- mirror, ingest -----------------------------------------------------------------------------------------
    ("H1", S + "core/mirror.py", "        out[new] = Landmark(new, (width - 1) - lm.x, lm.y, lm.confidence, lm.sigma_px, lm.visibility, lm.source)", "        out[new] = Landmark(new, lm.x, lm.y, lm.confidence, lm.sigma_px, lm.visibility, lm.source)", "flip-back without mirroring x"),
    ("H2", S + "core/mirror.py", "        new = mirror_name(name)\n        out[new]", "        new = name\n        out[new]", "flip-back without swapping right/left names"),
    ("I1", S + "ingest/normalize.py", 'TECHNICAL_TAGS = {"Make", "Model",', 'TECHNICAL_TAGS = {"BodySerialNumber", "DateTimeOriginal", "Artist", "Make", "Model",', "serial number, date and artist kept in the master copy"),
    # --- result contract (contracts.py) -------------------------------------------------------------------------
    ("J1", S + "contracts.py", '            if pr["confidence"] < pr.get("threshold", 0.98):', "            if False:", "contract: parity below its threshold"),
    ("J2", S + "contracts.py", '            if set(pr["evidence"]) <= {"uploader_prior"}:', "            if False:", "contract: parity on the uploader prior alone"),
    ("J3", S + "contracts.py", '            if pi["calibration_id"] and cals.get(pi["calibration_id"], {}).get("status") != "ok":', "            if False:", "contract: usable input with a failed calibration"),
    ("J4", S + "contracts.py", '            if p["reliability_class"] != "reliable" and pi["role"] != "info":', "            if False:", "contract: indicative value used as target / constraint"),
    ("J5", S + "contracts.py", '            if p["norm_range"] and not p["norm_range"]["verified"] and pi["role"] == "target":', "            if False:", "contract: target from an unverified norm"),
    ("J6", S + "contracts.py", '            if pi["side_dependent"]:\n                for iid in p["source_image_ids"]:', '            if False:\n                for iid in p["source_image_ids"]:', "contract: side-dependent input with undetermined parity"),
    ("J7", S + "contracts.py", '            if pi[field] != p.get(field, False if field == "side_dependent" else None):', "            if False:", "contract: planner input differs from its parameter"),
    # --- pipeline (pipeline/run.py) ------------------------------------------------------------------------------
    ("K1", S + "pipeline/run.py", "    problems = validate_result(doc, cfg)   # schema, references, and the texts against the numbers", "    problems = []", "pipeline: result not validated before it is returned"),
    ("V3", S + "calibration/l1.py", "        lo, hi = known[0] - st.max_date_gap_days, known[0] + st.max_date_gap_days", "        lo, hi = 1, 0", "fix 3: Q5 with an unknown photo date ignores treatment events"),
    ("V4", S + "pipeline/run.py", '        (same if flipped == s.flip_applied else other)[name] = Landmark(name, x, y, 1.0, 1.5, "visible", "doctor")', '        same[name] = Landmark(name, x, y, 1.0, 1.5, "visible", "doctor")', "fix 4: points placed before a parity change are not mirrored (wrong sign)"),
    ("V4c", S + "pipeline/run.py", "            s.landmarks = mirror_landmarks(s.landmarks, w)\n            s.masks = mirror_masks(s.masks)", "            pass", "fix 4: flip from evidence without mirroring the points"),
    ("T4", S + "pipeline/case_file.py", "    old = _old_day_fields(spec)", "    old = []", "P2-01 (was: photo day from EXIF with the wrong sign - that code is gone): case.yaml fields that counted from the first scan read with the anchor's meaning"),
    ("T2", S + "calibration/l1.py", "    elif any(abs(p.yaw_deg) >= st.max_abs_yaw_deg for p in poses):", "    elif False:", "scale transfer (L1b) beyond the yaw limit"),
    # --- configuration -------------------------------------------------------------------------------------------
    ("L1", "config/parameter_catalog.yaml", "  target.upper_midline_shift: {role: target, semantics: measured_deviation, frame: patient_ras, requires_mm: true, pose: {max_abs_yaw_deg: 3.0}}", "  target.upper_midline_shift: {role: target, semantics: measured_deviation, frame: patient_ras, requires_mm: true, pose: {max_abs_yaw_deg: 30.0}}", "config: yaw limit 3 -> 30 deg"),
    ("L2", "config/parameter_catalog.yaml", "  min_confidence: 0.5", "  min_confidence: 0.0", "config: 'undetermined' threshold 0.5 -> 0"),
    ("L3", "config/norms/profiles.yaml", "source_id: johnston_1999, verified: false,", "source_id: johnston_1999, verified: true,", "config: a norm switched to verified without a decision"),
    ("L4", "config/norms/profiles.yaml", "low: -2.0, high: 2.0, unit: mm, source_id: johnston_1999", "low: -3.0, high: 3.0, unit: mm, source_id: johnston_1999", "config: norm limits changed"),
    # --- access log ---------------------------------------------------------------------------------------------
    ("M1", S + "audit/log.py", '            if e.get("prev") != prev:', "            if False:", "audit log: broken chain not reported"),
    ("Q1", S + "audit/log.py", '            if hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest() != e.get("hash"):', "            if False:", "audit log: an altered record not reported"),
    # --- evaluation harness ---------------------------------------------------------------------------------------
    ("N1", S + "evaluation/io.py", "            where[pid].setdefault(split, name)", "            pass", "evaluation: a patient in both validation and test split"),
    ("N2", S + "evaluation/manifest.py", '        if digest != f["sha256"]:', "        if False:", "evaluation: a changed test image (SHA-256) not reported"),
    # --- scan (stl, pipeline/scan_facts.py) ----------------------------------------------------------------------
    ("O1", S + "stl/io.py", '    if bad:\n        raise ValueError(f"{source}: label values {bad[:12]} are not valid for the {jaw} jaw "', '    if False:\n        raise ValueError(f"{source}: label values {bad[:12]} are not valid for the {jaw} jaw "', "scan labels: codes outside FDI accepted"),
    ("O2", S + "stl/frame.py", "    side_ok = not violations", "    side_ok = True", "scan frame: side check always passes"),
    ("O3", S + "pipeline/scan_facts.py", "        if occ.ok and frame.side_check:", "        if occ.ok:", "scan midline used although the side check failed"),
    ("O4", S + "analyzers/crosscheck/checks.py", "    if scan.occlusion_verified is not True or scan.lower_to_upper_midline_mm is None:", "    if scan.lower_to_upper_midline_mm is None:", "photo-vs-scan midline compared without verified occlusion"),
    ("O5", S + "stl/teeth.py", "float(abs(pm[0] - pd[0]))", "float(np.linalg.norm(pm - pd))", "tooth width: 3-D distance instead of the frontal projection"),
    # --- report text ----------------------------------------------------------------------------------------------
    ("R1", S + "report/summary.py", '        direction = cfg.text("dir.toward_patient_right" if p.value >= 0 else "dir.toward_patient_left", lang)', '        direction = cfg.text("dir.toward_patient_left" if p.value >= 0 else "dir.toward_patient_right", lang)', "report text: right and left swapped in the code"),
    ("R2", "config/i18n/uk.yaml", 'toward_patient_right: "до правого боку пацієнта"', 'toward_patient_right: "до лівого боку пацієнта"', "report text: Ukrainian words for the patient's right replaced by 'left'"),
    ("R3", "config/i18n/en.yaml", "toward_patient_right: \"to the patient's right\"", "toward_patient_right: \"to the patient's left\"", "report text: English wording for the right replaced by 'left'"),
    # --- added after the audit (17.11.2026) ------------------------------------------------------------------------
    ("X01", S + "api/app.py", "        rebuild_parameter_texts(new_doc, cfg)   # the approved text says the numbers block 3 gets (audit P0-01)", "        pass", "P0-01: texts not written again after a typed value"),
    ("X02", S + "contracts.py", "        problems += check_texts(doc, cfg)", "        pass", "P0-01: texts not held to the numbers"),
    ("X03", S + "api/app.py", "            if bounds is None or not bounds[0] <= value <= bounds[1]:", "            if False:", "P0-01: a typed value outside the parameter's range accepted"),
    ("X04", S + "api/app.py", "            if unit is None:\n", "            if False:\n", "P0-01: a typed number without its unit"),
    ("X05", S + "api/app.py", '            if unit != p["unit"]:', "            if False:", "P0-01: a typed number in another unit than the parameter's"),
    ("X06", S + "api/app.py", '        p.update(value=ov["new_value"], status="determined", undetermined_reason=None, confidence=None,', '        p.update(value=ov["new_value"], status="determined", undetermined_reason=None, confidence=1.0,', "P0-01: a typed value with confidence 1.0"),
    ("X07", S + "api/app.py", '                pi.update(value=p["value"], confidence=None, value_ci95=None, value_source="doctor_typed")', '                pi.update(value=p["value"], confidence=1.0, value_ci95=None, value_source="computed")', "P0-01: block 3 gets a typed value as a measurement with confidence 1.0"),
    ("X08", S + "api/app.py", "        _apply_review_status(new_doc, status)\n", "", "P2-13: a rejected result keeps usable inputs"),
    ("X09", S + "api/app.py", '                "contradictions": [c for c in doc["contradictions"] if set(c["parameter_ids"]) & inputs_of]}', '                "contradictions": []}', "P2-13: block 3 does not see the contradictions about its inputs"),
    ("X10", S + "api/app.py", '        if ov.get("unit") is not None and ov["unit"] != p["unit"]:', "        if False:", "P3-11: a typed value carried into another unit"),
    ("X11", S + "api/app.py", '                         "source": "doctor" if who["role"] == "doctor" else "assistant"} if view_hint else None,', '                         "source": "doctor"} if view_hint else None,', "P1-13: the assistant's view recorded as the doctor's"),
    ("X12", S + "pipeline/run.py", '        if s.view and s.view.source == "assistant":', "        if False:", "P1-13: the assistant's view does not wait for the doctor"),
    ("X13", S + "pipeline/scan_facts.py", "    if frame.side_check:\n        w = incisor_widths(upper, frame)", "    if True:\n        w = incisor_widths(upper, frame)", "P1-12: widths and crowns measured from a scan whose labels contradict its geometry"),
    ("X14", S + "analyzers/crosscheck/checks.py", "    if scan.side_check is False:", "    if False:", "P1-12: the failed side check of the scan is dropped silently"),
    ("X15", S + "contracts.py", "        if any(number not in text or INTERVAL.search(text) for text in texts):", "        if False:", "contract: a text that does not state the typed value"),
    ("X16", S + "contracts.py", '    if ov["new_value"] != p["value"] or ov.get("unit") not in (None, p["unit"]):', "    if False:", "contract: a typed value that differs from its override"),
    ("X17", S + "core/config.py", "                problems.append(f\"parameter {key}: typed_range for {unit} must be [low, high] with low < high\")", "                pass", "config: a numeric parameter without the range of a typed value"),
    ("X18", S + "core/config.py", "                problems.append(f\"parameter {key}: field {field!r} is not a name (YAML read it as {type(field).__name__})\")", "                pass", "config: a field YAML reads as a boolean (P3-08)"),
    # --- costly-error rule per case (audit P1-01); replaces the audit's N3, whose code is gone -------------------
    ("X19", S + "evaluation/gates.py", "            n, k = len(case_wrong), sum(case_wrong.values())", '            n, k = len(units), int(np.sum(units["y_true"] != units["y_pred"]))', "P1-01: the costly-error rule counts rows (and copies) instead of cases"),
    ("X20", S + "evaluation/gates.py", '            originals = units.filter(~(units["mirrored"] == 1)) if "mirrored" in units else units', "            originals = units", "P1-01: mirrored copies counted as decisions"),
    ("X21", S + "evaluation/gates.py", "        broken = _mirror_equivariance(rows)", "        broken = []", "P1-01: a copy decided unlike the mirror of its original passes"),
    ("X22", S + "evaluation/gates.py", "            if min_cases is not None:   # the minimum of the protocol on the subset the gate is computed on", "            if False:", "P1-01: the protocol minimum not checked on the gate's subset"),
    # --- contract and command line after the audit --------------------------------------------------------------
    ("X23", S + "pipeline/run.py", '                skipped.append((f"#{k + 1}", str(exc)))', "                skipped.append((inp.filename, str(exc)))", "P3-07: a skipped image named by its file name"),
    ("X24", S + "cli.py", '        print(f"the case folder cannot be analysed: {_without_paths(str(exc), Path(args.case_dir))}", file=sys.stderr)', '        print(f"the case folder cannot be analysed: {exc}", file=sys.stderr)', "P3-12: a refused case folder reported with its paths"),
    ("X25", S + "contracts.py", "            problems += _q5_problems(c, gap_images)", "            pass", "P1-02: L1 'ok' outside the Q5 condition accepted by the contract"),
    ("X26", S + "contracts.py", '        if c["status"] == "ok" and c.get("failure_reasons"):', "        if False:", "contract: a calibration 'ok' with failure reasons"),
    ("X27", S + "pipeline/case_file.py", "        usable = not (measured and not measured.facts.usable)", "        usable = True", "P1-12, P2-02: numbers written for a scan that failed the side check or that dental-seg withheld are used"),
    ("X28", S + "report/overlays.py", '        body = _side_marks(s, lang) + _landmark_marks(s, slot["points"])', '        body = _landmark_marks(s, slot["points"])', "P1-10: the overlay does not name the patient's sides"),
    ("X29", S + "report/overlays.py", '    if state.view_type not in FRONTAL_VIEWS or state.parity is None or state.parity.value == "undetermined":', "    if state.view_type not in FRONTAL_VIEWS:", "P1-10: sides marked on an image whose parity is not known"),
    # --- dental-seg 2.0 (audit P2-02; ЗК-11) ------------------------------------------------------------------
    ("X30", S + "stl/seg2.py", '    reasons = [f"refused: {c}" for c in _flags(quality, "refuse")]', "    reasons = []", "P2-02: a scan dental-seg refused is measured"),
    ("X31", S + "stl/seg2.py", '    if meta.get("deferred_reason"):', "    if False:", "P2-02: a scan whose labelling dental-seg deferred is measured"),
    ("X32", S + "stl/seg2.py", '    if mesh.get("scale_to_mm") is None and not reasons:', "    if False:", "P2-02: a scan without units is measured"),
    ("X33", S + "stl/seg2.py", '    if hashlib.sha256(raw).hexdigest() == (doc.get("provenance") or {}).get("input_sha256"):', "    if True:", "P2-02: the labels of one mesh are put on another"),
    ("X34", S + "stl/seg2.py", "    if unknown:", "    if False:", "P2-02: a code the table does not know is not refused"),
    ("X35", S + "stl/seg2.py", '    if doc.get("schema_draft") not in DRAFTS:', "    if False:", "P2-02: a document of an unknown draft is read"),
    ("X36", S + "stl/io.py", "        return [k for k in sorted(self._label_index) if k not in (0, OTHER)]", "        return [k for k in sorted(self._label_index) if k != 0]", "P2-02: an object (99) counted as a tooth"),
    ("X37", S + "stl/io.py", "        diff = (la != lb) & (la != OTHER) & (lb != OTHER)", "        diff = la != lb", "P2-02: the edge of an object on a crown taken for its margin"),
    ("X38", S + "stl/teeth.py", "    if len(covered) and (not labial_only or ((covered - centroid) @ labial > 0).any()):", "    if False:", "P2-02: a margin under an object is not flagged"),
    ("X39", S + "pipeline/scan_facts.py", 'CROWN_NOT_USED = {"ZENITH_NOT_APICAL_TO_INCISAL", "MARGIN_COVERED_BY_OBJECT"}', 'CROWN_NOT_USED = {"ZENITH_NOT_APICAL_TO_INCISAL"}', "P2-02: a crown height with its margin under an object is used"),
    ("X40", S + "pipeline/scan_facts.py", '                          not_usable=[f"upper {r}" for r in exc.reasons])', "                          not_usable=[])", "P2-02: a withheld scan is not recorded as such"),
    ("X41", S + "analyzers/crosscheck/checks.py", "    if scan.not_usable:", "    if False:", "P2-02: a withheld scan without a warning"),
    # --- a scan mirrored before its segmentation (audit P2-03; ЗК-12) -----------------------------------------
    ("X42", S + "calibration/l1.py", "        if abs(t11 - t21) <= st.consistency_k * math.hypot(t11 * r11, t21 * r21):", "        if False:", "P2-03: widths that agree only when swapped are not said so"),
    ("X43", S + "analyzers/crosscheck/checks.py", "    return abs(photo - stl) > tol and abs(photo + stl) <= tol and abs(photo - stl) - abs(photo + stl) >= tol", "    return abs(photo - stl) > tol and abs(photo + stl) <= tol", "P2-03: a flip that changes less than the tolerance taken as evidence"),
    ("X44", S + "analyzers/crosscheck/checks.py", "    if pair is not None and mirror_fits(pair[0].value, pair[1], pair[2]):", "    if False:", "P2-03: the midline evidence of a mirrored scan ignored"),
    ("X45", S + "analyzers/crosscheck/checks.py", '        if c.kind == "stl_tooth_scale" and "widths_swapped" in (c.failure_reasons or []):', "        if False:", "P2-03: the width evidence of a mirrored scan ignored"),
    ("X46", S + "pipeline/run.py", "    if facts.possibly_mirrored:          # audit P2-03: the doctor checks the scan export and the photos' parity", "    if False:", "P2-03: a possibly mirrored scan without a review"),
    ("X47", S + "pipeline/run.py", '        if not sources or any(s.parity is None or "doctor" not in s.parity.evidence for s in sources):', "        if False:", "P2-03: side-dependent inputs of an unconfirmed parity stay usable"),
    ("X48", S + "analyzers/parity/fusion.py", "                if self.scan_side_verified or k not in SCAN_KINDS}", "                if True}", "P2-03: the scan vouches for a photo's parity with its own labels"),
    # --- days from the patient's anchor and the clinic-side import (audit P2-01, P2-04; ЗК-10) ------------------
    ("Y01", S + "deid.py", "            if keep is None or not seg[4:].startswith(keep):", "            if False:", "P2-04: EXIF, XMP and IPTC segments stay in the copy"),
    ("Y02", S + "deid.py", "        if m == 0xFE:                                    # COM", "        if False:", "P2-04: a JPEG comment stays in the copy"),
    ("Y03", S + "deid.py", "    for name in TECHNICAL_TAGS:", "    for name in [ExifTags.TAGS.get(t, '') for t in merged]:", "P2-04: every EXIF tag (dates, serial, owner) copied, not only the technical ones"),
    ("Y04", S + "deid.py", "        if not same:", "        if False:", "P2-04: a copy that does not read back as the original is kept"),
    ("Y05", S + "deid.py", "    return (day - anchor).days", "    return (anchor - day).days", "P2-01: days from the anchor with the wrong sign"),
    ("Y06", S + "deid.py", "        day0 = min(known_days)", "        day0 = max(known_days)", "P2-01: the anchor is not the earliest date known"),
    ("Y07", S + "deid.py", "        if held is not None:", "        if False:", "P2-01: an anchor set meanwhile is doubled instead of adopted"),
    ("Y08", S + "deid.py", "        check_written(_read_csv(ids_csv), anon, day0)        # anchor_race: stops the whole run", "        pass", "P2-01: a race for the anchor goes unnoticed"),
    ("Y09", S + "deid.py", "        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)", "        fd = os.open(lock, os.O_CREAT | os.O_WRONLY)", "P2-01: two runs write the ID table at once"),
    ("Y10", S + "deid.py", "        ids = known.get(norm_key(case.key), set())", "        ids = set()", "P2-01: a known patient gets a second ID"),
    ("Y11", S + "deid.py", "        if len(ids) > 1:", "        if False:", "P2-01: a case name with two IDs is imported under one of them"),
    ("Y12", S + "deid.py", "            if sha in by_sha:", "            if False:", "P2-01: an original imported before is copied again"),
    ("Y13", S + "deid.py", "        if _is_inside(p, dst):", "        if False:", "P2-04: the clinic's tables inside the folder that is shared"),
    ("Y14", S + "pipeline/case_file.py", '        day = _day(item["day"], "images[].day") if "day" in item else manifest.get(item["file"])', '        day = _day(item["day"], "images[].day") if "day" in item else None', "P2-01: the import's manifest gives the case no days"),
    ("Y15", S + "calibration/l1.py", "    if photo_day is None or widths.scan_day is None:", "    if photo_day is None:", "P2-01: an undated scan passes Q5"),
    ("Y16", S + "contracts.py", '    if q5["photo_day"] is None or q5["scan_day"] is None:', '    if q5["photo_day"] is None:', "P2-01: the contract lets an undated scan's L1 be ok"),
    ("Y17", S + "pipeline/run.py", "        s = ImageState(image=img, view=view, days_from_anchor=inp.capture_day, arch=view.arch, side=view.visible_side)", "        s = ImageState(image=img, view=view, days_from_anchor=None, arch=view.arch, side=view.visible_side)", "P2-01: the photo's day is dropped"),
    # --- the access log, the leak check, the config (audit P2-16, P1-11, P3-10) ----------------------------------
    ("Z01", S + "api/app.py", '        for value, pattern, what in ((case_id, CASE_ID_PATTERN, "case_id"), (timepoint, TIMEPOINT_PATTERN, "timepoint"),', '        for value, pattern, what in ((case_id, ID_PATTERN, "case_id"), (timepoint, TIMEPOINT_PATTERN, "timepoint"),', "P2-16: a case id that may carry a name reaches the store and the log"),
    ("Z02", S + "audit/log.py", '            if head.get("count") != len(entries) or head.get("hash") != last:', "            if False:", "P2-16: records cut off the end of the log go unnoticed"),
    ("Z03", S + "audit/log.py", "            if self._key is not None and not hmac.compare_digest(str(head.get(\"mac\")),", "            if False and not hmac.compare_digest(str(head.get(\"mac\")),", "P2-16: a head rewritten without the key is believed"),
    ("Z04", S + "audit/log.py", '                problems.append("the head is missing: the end of the log cannot be checked")', "                pass", "P2-16: a deleted head goes unnoticed"),
    ("Z05", S + "audit/log.py", "            if count > len(entries) or (entries[count - 1].get(\"hash\") if count else GENESIS) != digest:", "            if False:", "P2-16: the head kept elsewhere is not compared"),
    ("Z06", S + "api/app.py", '    audit = AuditLog(root / "audit" / "audit.jsonl", key=head_key(master))', '    audit = AuditLog(root / "audit" / "audit.jsonl")', "P2-16: the API writes its log's head without the key"),
    ("Z07", S + "evaluation/leakage.py", "    if d <= max_hamming:", "    if False:", "P1-11: a re-encoded or resized copy of a test photo in training goes unnoticed"),
    ("Z08", S + "evaluation/leakage.py", "    if d <= MAX_HAMMING_MIRROR:", "    if False:", "P1-11: a mirrored copy of a test photo in training goes unnoticed"),
    ("Z09", S + "evaluation/leakage.py", '               "pairs_by_sha": [{"kind": p["kind"], "hamming": p["hamming"], "test": p["test_sha256"][:12],', '               "pairs_by_sha": [{"kind": p["kind"], "hamming": p["hamming"], "test": p["test_path"],', "P1-11: the summary names the files (patients' names)"),
    ("Z10", S + "core/config.py", """            if f'"{key}"' not in src and f"'{key}'" not in src:""", "            if False:", "P3-10: a config number no code reads passes check-config"),
]

# Redundant layers must still be caught together.
COMBINATIONS = [("V6", "V6b"), ("K1", "V8"), ("J3", "J4", "J5")]
