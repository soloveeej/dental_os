"""Deliberate breakages of the controls of phase 4 (the face scan; docs/phase4.md, section 8): each is applied to the
source - dental-face's, the platform's, the viewer's (`apps/patient-viewer`) or the repository's guard - the tests
that hold that control run (stopping at the first failure), and the file is restored. Every one must be caught.

    python3 -I packages/dental-case/scripts/breakages_phase4.py .            # from the repository root, ~1.5 hours
    python3 -I packages/dental-case/scripts/breakages_phase4.py . faces      # only those whose name holds a word
    python3 -I packages/dental-case/scripts/breakages_phase4.py . --check    # the texts and their syntax only

Run it in a copy of the tree, never in the working tree (docs/STATUS.md): the copy needs its own environment or
`PYTHONPATH=<copy>/packages/dental-case/src:<copy>/packages/dental-face/src`. A breakage of the intake runs the tests
on cases made anew; any other reuses the made scans, cases and heads of `DENTAL_CASE_PHASE2_CACHE` (copied and built
again by the code under test; the heads are made again whenever dental-face's own source differs), which the first
run makes. The viewer's browser tests need Playwright and Chrome: where they skip, a breakage they alone hold is NOT
CAUGHT. Stop it only with Ctrl-C (SIGINT): the file is restored in `finally`, which a SIGTERM or `timeout` would skip.
"""
import os, pathlib, shutil, subprocess, sys, tempfile
ROOT = pathlib.Path(sys.argv[1]); SRC = ROOT / "packages/dental-case/src/dentalcase"
DF = "packages/dental-face/src/dentalface/"
T = "packages/dental-case/tests/"
F = "packages/dental-face/tests/"
A = "apps/patient-viewer/tests/"
FACES, FRAMES, ROLES = (T + "test_faces.py",), (T + "test_frames.py",), (T + "test_roles.py",)
PAGE, BROWSER = (A + "test_page.py",), (A + "test_in_browser.py",)
CONTRACTS, SURFACES, GUARD = ("tests/test_case_contracts.py",), ("tests/test_face_surfaces.py",), \
    ("tests/test_guard_private_files.py",)
MESHIO, SCAN, REGISTER, CLI = (F + "test_meshio.py",), (F + "test_scan.py",), (F + "test_register.py",), \
    (F + "test_cli.py",)
VIEWER = "apps/patient-viewer/web/viewer.js"
FRESH = ("intake.py",)          # these need cases made anew
M = [
 # ---------------------------------------------------------------------------------------------- dental-face
 ("face: a coordinate that is not a finite number read", DF + "meshio.py",
  '    if not np.all(np.isfinite(V)):\n        raise MeshError("not_finite")',
  '    if False:\n        raise MeshError("not_finite")', MESHIO + SCAN),
 ("face: an index that is no vertex read", DF + "meshio.py",
  '    if F.min() < 0 or F.max() >= len(V):\n        raise MeshError("index_out_of_range")',
  '    if False:\n        raise MeshError("index_out_of_range")', MESHIO),
 ("face: a file above the limits read", DF + "meshio.py",
  '        raise MeshError("too_large")', '        pass', MESHIO),
 ("face: a file of another size taken as the package's own", DF + "meshio.py",
  '    return (n, k) if len(raw) == m.end() + 24 * n + _FACE.itemsize * k else None', '    return (n, k)', MESHIO),
 ("face: an own surface whose face is no triangle read", DF + "meshio.py",
  '    if not np.all(faces["n"] == 3) or not np.all(np.isfinite(V)) or F.min() < 0 or F.max() >= n:',
  '    if not np.all(np.isfinite(V)) or F.min() < 0 or F.max() >= n:', MESHIO),
 ("face: the scale declared without a declaration", DF + "scan.py",
  '        "scale": {"status": "declared_calibration" if declared else "unverified", "declared_by": declared,\n'
  '                  "factor_to_mm": 1.0 if declared else None},',
  '        "scale": {"status": "declared_calibration", "declared_by": declared,\n'
  '                  "factor_to_mm": 1.0},', SCAN),
 ("face: a study id that holds a date taken", DF + "scan.py",
  '    if not isinstance(study_id, str) or STUDY_ID.fullmatch(study_id) is None or identifier_like(study_id):',
  '    if not isinstance(study_id, str) or STUDY_ID.fullmatch(study_id) is None:', SCAN),
 ("face: a declaring id that holds a date taken", DF + "scan.py",
  '    if m is None or identifier_like(m.group(2)):', '    if m is None:', SCAN),
 ("face: a state not one of the three taken", DF + "scan.py",
  '    if state not in STATES:\n        raise ImportRefused("state", "one of " + ", ".join(STATES))',
  '    if False:\n        raise ImportRefused("state", "one of " + ", ".join(STATES))', SCAN),
 ("face: a surface that is not the document's loaded", DF + "scan.py",
  '    if hashlib.sha256(ply).hexdigest() != doc["surface"]["sha256"] or meshio.own_counts(ply) is None:',
  '    if meshio.own_counts(ply) is None:', SCAN + REGISTER),
 ("face: teeth registered on a scan that shows none", DF + "register.py",
  '    if face_doc["state"] != "retractor":\n        raise RegistrationRefused("state_without_teeth", face_doc["state"])',
  '    if False:\n        raise RegistrationRefused("state_without_teeth", face_doc["state"])', REGISTER),
 ("face: a region not named from a source taken", DF + "register.py",
  '    if doc["name"] not in REGIONS:\n        raise RegistrationRefused("region_not_named_from_a_source", str(doc["name"])[:40])',
  '    if False:\n        raise RegistrationRefused("region_not_named_from_a_source", str(doc["name"])[:40])', REGISTER),
 ("face: the surface outside the region enters the fit", DF + "register.py",
  '    F_region = Ff[inside[Ff].all(axis=1)]            # nothing of the surface outside the region enters the fit',
  '    F_region = Ff            # nothing of the surface outside the region enters the fit', REGISTER),
 ("face: a region marked on another surface taken", DF + "register.py",
  '    if doc["surface_sha256"] != fixed_sha:\n        raise RegistrationRefused("region_of_another_surface")',
  '    if False:\n        raise RegistrationRefused("region_of_another_surface")', REGISTER),
 ("face: pairs picked on other files taken", DF + "register.py",
  '    if doc["moving_sha256"] != moving_sha or doc["fixed_sha256"] != fixed_sha:\n'
  '        raise RegistrationRefused("pairs_of_other_files")',
  '    if False:\n        raise RegistrationRefused("pairs_of_other_files")', REGISTER),
 ("face: the mirrored copy's fit not weighed", DF + "register.py",
  '    return given, mirrored, FIT.verdict(given, mirrored, params.mirror_ratio)',
  '    return given, mirrored, "given_fits_better"', REGISTER),
 ("face: a scale fitted between two face scans", DF + "register.py",
  '    given, mirrored, how = _run(_used(Vm, Fm), surface, start, params, with_scale=False)',
  '    given, mirrored, how = _run(_used(Vm, Fm), surface, start, params, with_scale=True)', REGISTER),
 ("face: scans of two cases joined", DF + "register.py",
  '    if m_doc["case_id"] != f_doc["case_id"]:\n        raise RegistrationRefused("scans_of_two_cases")',
  '    if False:\n        raise RegistrationRefused("scans_of_two_cases")', REGISTER),
 ("face: a refusal prints its detail", DF + "cli.py",
  '        print(f"refused: {e.code}", file=sys.stderr)', '        print(f"refused: {e}", file=sys.stderr)', CLI),
 ("face: a copy whose fit did not settle loses", DF + "fit.py",
  '    if a is None and given.get("reason") != "too_few_points":\n        return "undetermined"',
  '    if False:\n        return "undetermined"', (F + "test_fit.py",) + REGISTER),
 # ---------------------------------------------------------------------------------------------- the adapter
 ("adapter: the id of who declared the calibration kept", "adapters.py",
  '            contents.append(code("scale.declared_by.role", scale["declared_by"].get("role")))',
  '            contents.append(code("scale.declared_by.id", scale["declared_by"].get("id")))', FACES),
 ("adapter: a rigid fit read with a scale", "adapters.py",
  '        if out["scale"] <= 0 or (not out["scale_estimated"] and out["scale"] != 1.0):',
  '        if out["scale"] <= 0:', FACES),
 ("adapter: a matrix that is not rigid read", "adapters.py",
  '        out["matrix"] = _rigid(doc["transform_moving_to_fixed"], "transform_moving_to_fixed")',
  '        out["matrix"] = doc["transform_moving_to_fixed"]', FACES),
 ("adapter: dental-face's advice on its quality left out", "adapters.py",
  '              + _notice("quality_advice", uk=[a["uk"] for a in q["advice"]], en=[a["en"] for a in q["advice"]]))',
  '              )', FACES),
 ("adapter: an unverified scale not among the module's limits", "adapters.py",
  '        if scale["status"] != "declared_calibration":\n            blocks.append(code("scale.status", scale["status"]))',
  '        if False:\n            blocks.append(code("scale.status", scale["status"]))', FACES),
 ("adapter: a face scan's result taken as reviewed", "adapters.py",
  '    o.set("review", "unreviewed")\n    o.set("mode", "research")                   # `research_use_only: true`',
  '    o.set("review", "confirmed")\n    o.set("mode", "research")                   # `research_use_only: true`', FACES),
 # ---------------------------------------------------------------------------------------------- the surface
 ("views: a face surface with a number that is not finite taken", "views.py",
  '    if not math.isfinite(sum(coords)):\n        return "content"', '    if False:\n        return "content"', FACES),
 ("views: a face surface with a face that is no triangle taken", "views.py",
  '    if set(faces[0::_TRIANGLE]) != {3}:\n        return "content"', '    if False:\n        return "content"', FACES),
 ("views: a face surface of other counts than its result's taken", "views.py",
  '    if len(raw) != m.end() + _VERTEX * n + _TRIANGLE * k or (vertices is not None and n != vertices) \\\n'
  '            or (triangles is not None and k != triangles):',
  '    if len(raw) != m.end() + _VERTEX * n + _TRIANGLE * k:', FACES),
 ("views: the face header not dental-face's own", "views.py",
  'rb"property double x\\nproperty double y\\nproperty double z\\n"\n'
  '                         rb"element face ([1-9][0-9]{0,9})\\nproperty list uchar int vertex_indices\\nend_header\\n")\n'
  'FACE_STRUCTURE',
  'rb"property float x\\nproperty float y\\nproperty float z\\n"\n'
  '                         rb"element face ([1-9][0-9]{0,9})\\nproperty list uchar int vertex_indices\\nend_header\\n")\n'
  'FACE_STRUCTURE', SURFACES),
 ("build: a face surface shown whatever its problem", "build.py",
  '                              "frame_id": f"face:{key}", "accepted": problem is None, "problem": problem})',
  '                              "frame_id": f"face:{key}", "accepted": True, "problem": problem})', FACES),
 ("build: a face study's state not its result's", "build.py",
  '            face_state = faces.study_state(results, key)     # the accepted result\'s own (Д-95), never the manifest\'s',
  '            face_state = "retractor"', FACES),
 ("build: the stage and the age awaited of a face scan", "build.py",
  'NOT_AWAITED = {"face_scan": ("dentition_stage", "age_at_study", "mandible_state")}', 'NOT_AWAITED = {}', FACES),
 ("build: the product profile takes a face scan", "build.py",
  '        if s["modality"] == "face_scan" and not spec["face_scan"]:', '        if False:', FACES),
 # ---------------------------------------------------------------------------------------------- the intake
 ("intake: a raw mesh answered as a face scan taken", "intake.py",
  '        if answer.get("role") == "face_scan" and kind in ("stl", "ply", "obj"):\n'
  '            reason = "face_scan_not_imported"',
  '        if False:\n            reason = "face_scan_not_imported"', FACES),
 ("intake: a face surface taken without the result that names it", "intake.py",
  '        e.update(fate="question", candidates=CANDIDATES["face_surface"], path=f"pending/p-{e[\'n\']}.ply",\n'
  '                 reason="face_result_missing")',
  '        e.update(fate="attachment", role="face_scan", study_key=study_for("face_scan", None),\n'
  '                 path=f"attachments/x-{e[\'n\']}.ply")', FACES),
 ("intake: any PLY taken as dental-face's surface", "intake.py",
  '        return "face_surface" if views.face_counts(raw) is not None else "ply"',
  '        return "face_surface"', FACES + (T + "test_intake.py",)),
 # ---------------------------------------------------------------------------------------------- the rules
 ("faces: a scale with no tolerance set confirmed", "faces.py",
  '        out.append(_check("face_scale", "not_assessed", "param_not_set:face_scale_tolerance", factor))',
  '        out.append(_check("face_scale", "passed", "param_not_set:face_scale_tolerance", factor))', FACES),
 ("faces: a scale outside the tolerance not a mismatch", "faces.py",
  '        out.append(_check("face_scale", "failed", "scale_mismatch", factor))',
  '        out.append(_check("face_scale", "not_assessed", "scale_mismatch", factor))', FACES),
 ("faces: a scale not estimated confirmed", "faces.py",
  '        out.append(_check("face_scale", "not_assessed", "scale_not_estimated", factor))',
  '        out.append(_check("face_scale", "passed", "scale_not_estimated", factor))', FACES),
 ("faces: a declaration overrides the teeth's mismatch", "faces.py",
  '        out[key] = "mismatch" if mismatch else ("verified" if declared or by_teeth else "unverified")',
  '        out[key] = "verified" if declared or by_teeth else ("mismatch" if mismatch else "unverified")', FACES),
 ("faces: a scale confirmed by the teeth whatever their fit", "faces.py",
  '            if all(by[k] == "passed" for k in ("face_inputs", "face_state", "face_scale", "face_fit")):',
  '            if all(by[k] == "passed" for k in ("face_inputs", "face_state", "face_scale")):', FACES),
 ("faces: a scale confirmed by the teeth of another state's scan", "faces.py",
  '            if all(by[k] == "passed" for k in ("face_inputs", "face_state", "face_scale", "face_fit")):',
  '            if all(by[k] == "passed" for k in ("face_inputs", "face_scale", "face_fit")):', FACES),
 ("faces: every face scan's scale verified", "faces.py",
  '        scale = scales.get(key, "unverified")\n        out.append({"frame_id": f"face:{key}"',
  '        scale = "verified"\n        out.append({"frame_id": f"face:{key}"', FACES),
 ("faces: the identity of two faces concluded from their fit", "faces.py",
  '    out.append(_check("face_identity", "not_assessed", "faces_are_not_compared_for_identity"))',
  '    out.append(_check("face_identity", "passed", "faces_are_not_compared_for_identity"))', FACES),
 ("faces: a fit beyond its bounds no inconsistency", "faces.py",
  '    elif fit["state"] == "failed" and set(fit["codes"]) & set(INCONSISTENT):', '    elif False:', FACES),
 ("faces: a pair consistent whatever its scale", "faces.py",
  '    elif all(c["state"] == "passed" for c in (out[0], out[1], scale, fit)):',
  '    elif all(c["state"] == "passed" for c in (out[0], out[1], fit)):', FACES),
 ("faces: a face edge geometric whatever its checks", "faces.py",
  '                     "level": "geometric" if all(c["state"] == "passed" for c in checks) else "approximate"})\n'
  '    return {"registrations": regs, "platform": platform, "scales": scales}',
  '                     "level": "geometric"})\n'
  '    return {"registrations": regs, "platform": platform, "scales": scales}', FACES),
 ("faces: a mirror that cannot tell agrees", "faces.py",
  '    if mirror["state"] != "passed":\n        return "laterality_not_cross_checked", marks',
  '    if False:\n        return "laterality_not_cross_checked", marks', FACES),
 ("faces: a mirrored copy that fits better is no conflict", "faces.py",
  '    if mirror["state"] == "failed" and "laterality_conflict" in mirror["codes"]:\n        return "laterality_conflict", marks',
  '    if False:\n        return "laterality_conflict", marks', FACES),
 ("faces: a mirrored copy that fits better passes the mirror check", "faces.py",
  '        return _check("face_mirror", "failed", "laterality_conflict", "mirror=mirrored_copy_fits_better")',
  '        return _check("face_mirror", "passed", "mirror=mirrored_copy_fits_better")', FACES),
 ("faces: a mirrored copy that fits better is no contradiction", "faces.py",
  '        if not mv["registered"] or mv["mirror"]["verdict"] != "mirrored_copy_fits_better":\n            continue',
  '        if True:\n            continue', FACES),
 ("faces: a pair that waits for the clinician placed", "faces.py",
  '                ("awaiting_clinician", any(d["identity"] == "not_assessed"\n'
  '                                           or d["side"] == "laterality_not_cross_checked" for _, d in weighed)),',
  '                ("awaiting_clinician", False),', FACES),
 ("faces: an inconsistent pair placed", "faces.py",
  '                ("pair_inconsistent", any(d["identity"] == "pair_inconsistent" for _, d in weighed)),',
  '                ("pair_inconsistent", False),', FACES),
 ("faces: a pair whose sides conflict placed", "faces.py",
  '                ("laterality_conflict", any(d["side"] == "laterality_conflict" for _, d in weighed)),',
  '                ("laterality_conflict", False),', FACES),
 ("faces: a pair a contradiction withholds placed", "faces.py",
  '                ("contradiction_unresolved", any(stopped_by_contradiction(doc, g) for g, _ in weighed)),',
  '                ("contradiction_unresolved", False),', FACES),
 ("faces: a face link above its scan's level", "faces.py",
  '        link.update(level=_worst([levels[i] for i in ids] + [scan["level"]]), path=ids, side=side, identity=ident)',
  '        link.update(level=levels[ids[0]], path=ids, side=side, identity=ident)', FACES),
 ("faces: a face link that forgets its scan's side", "faces.py",
  '            sides = [d["side"] for _, d in weighed] + ([scan["side"]] if scan["path"] and scan["side"] in SIDE_WORST\n'
  '                                                      else [])',
  '            sides = [d["side"] for _, d in weighed]', FACES),
 ("faces: the lower jaw's scan taken as the teeth", "faces.py",
  '    elif with_study is not None and all((r["observations"] or {}).get("jaw") == JAW for r in fixed):',
  '    elif with_study is not None:', FACES),
 ("faces: a scan mesh of two studies taken", "faces.py",
  '    with_study = studies[0] if len(studies) == 1 else None', '    with_study = studies[0] if studies else None', FACES),
 ("faces: a fit read in units that are not millimetres", "faces.py",
  '    if not units_mm:\n        return _check("face_fit", "not_assessed", "units_not_millimetres", *values)',
  '    if False:\n        return _check("face_fit", "not_assessed", "units_not_millimetres", *values)', FACES),
 ("faces: a fit that did not converge passes", "faces.py",
  '    if not fit["converged"]:\n        return _check("face_fit", "failed", "converged=false", *values)',
  '    if False:\n        return _check("face_fit", "failed", "converged=false", *values)', FACES),
 ("faces: a fit whose region lets the surfaces slide passes", "faces.py",
  '        ("stability_below_bound", fit["stability"] < params.value("face_fit_min_stability"))) if hit]',
  '        ("stability_below_bound", False)) if hit]', FACES),
 ("faces: a fit that used few of its near points passes", "faces.py",
  '        ("used_fraction_below_bound", fit["used_fraction"] < params.value("face_fit_min_used_fraction")),',
  '        ("used_fraction_below_bound", False),', FACES),
 ("faces: a fit with a bound unset passes", "faces.py",
  '    if unset:\n        return _check("face_fit", "not_assessed", *(f"param_not_set:{k}" for k in unset), *values)',
  '    if unset:\n        return _check("face_fit", "passed", *(f"param_not_set:{k}" for k in unset), *values)', FACES),
 ("faces: a region not known with its source passes", "faces.py",
  '    if region["name"] not in vocab.FACE_REGIONS:\n'
  '        return _check("face_region", "failed", "region_not_known", f"region={region[\'name\']}")',
  '    if False:\n'
  '        return _check("face_region", "failed", "region_not_known", f"region={region[\'name\']}")', FACES),
 ("faces: a scan that is no retractor scan passes its state", "faces.py",
  '    if state == "retractor" and said == "retractor":', '    if True:', FACES),
 ("faces: the days between a face scan and its scan not weighed", "faces.py",
  '    return _check("time", "passed" if gap <= bound else "failed", f"gap_days={gap}")',
  '    return _check("time", "passed", f"gap_days={gap}")', FACES),
 ("faces: a study without a day passes the time check", "faces.py",
  '    if unknown:\n        return _check("time", "not_assessed", *unknown)',
  '    if unknown:\n        return _check("time", "passed", *unknown)', FACES),
 ("faces: a scan document the module withholds taken", "faces.py",
  '            if all(d["whole_result_blocked"] for d in docs):\n                codes.append("scan_document_withheld")',
  '            if False:\n                codes.append("scan_document_withheld")', FACES),
 ("faces: a scan whose units are not millimetres taken", "faces.py",
  '            if any((d["observations"] or {}).get("units_mm") is not True for d in docs):\n'
  '                codes.append("scan_units_not_mm")',
  '            if False:\n                codes.append("scan_units_not_mm")', FACES),
 ("faces: an edge of a registration that did not converge", "faces.py",
  '        tid = f"t-{f[\'result_id\']}" if mv["registered"] and p["moving_result"] and p["to"] else None',
  '        tid = f"t-{f[\'result_id\']}" if p["moving_result"] and p["to"] else None', FACES),
 ("faces: the parser takes a face edge that is not its registration's", "faces.py",
  '            out.append(f"transform {tid}: not the edge of its face registration")', '            pass', FACES),
 ("faces: the parser takes a registration paired by hand", "faces.py",
  '            out.append(f"face registration {rid}: its pairing is not what the case\'s results give")',
  '            pass', FACES),
 ("registration: a derived part of a face registration not checked", "registration.py",
  '                out.append(f"face registration {reg[\'face_registration_id\']}: its {k} is not the derived one")',
  '                pass', FACES),
 # ---------------------------------------------------------------------------------------------- the graph
 ("frames: an edge's scale not applied along a path", "frames.py",
  '                step = similarity(e.matrix, e.scale) if fwd else inverse_similarity(e.matrix, e.scale)',
  '                step = e.matrix if fwd else inverse(e.matrix)', FRAMES + FACES),
 ("frames: an edge with a scale that is no positive number taken", "frames.py",
  '        if not _number(self.scale) or not math.isfinite(self.scale) or self.scale <= 0:',
  '        if False:', FRAMES),
 ("frames: an edge with a scale walked back by its rigid inverse", "frames.py",
  '    Rt = [[R[j][i] / scale for j in range(3)] for i in range(3)]',
  '    Rt = [[R[j][i] for j in range(3)] for i in range(3)]', FRAMES),
 ("registration: a cycle through a face frame not measured", "frames.py",
  '                                at, pts, err = self._closure_round(ps[x], ps[y], a, points_of)',
  '                                at, pts, err = a, [], None', FRAMES),
 ("registration: a cycle does not lower a face registration", "registration.py",
  '    for reg, d in zip(doc["face_registrations"], face["registrations"]):\n        if reg["transform_id"] in levels:\n'
  '            d["level"] = FR.worst([d["level"], levels[reg["transform_id"]]])',
  '    for reg, d in zip(doc["face_registrations"], face["registrations"]):\n        if reg["transform_id"] in levels:\n'
  '            pass', FACES),
 ("registration: an edge of an open cycle left geometric", "registration.py",
  '        levels[t["transform_id"]] = "approximate" if t["transform_id"] in in_open_cycle else lv',
  '        levels[t["transform_id"]] = lv', FACES + (T + "test_registration.py",)),
 # ---------------------------------------------------------------------------------------------- the scene, the server
 ("scene: a face scan placed wherever its path ends", "scene.py",
  '        if end != f"study:{drawn_key}":\n            continue', '        if False:\n            continue', FACES),
 ("scene: a face scan of another day placed", "scene.py",
  '        if of_day is not None and key not in of_day:\n            not_of_day.add(key)\n            continue',
  '        if False:\n            not_of_day.add(key)\n            continue', FACES),
 ("scene: the scale left out of a placed face", "scene.py",
  '            step, at = FR.similarity(t["matrix"], t["scale"]), t["to"]',
  '            step, at = FR.similarity(t["matrix"], 1.0), t["to"]', FACES),
 ("scene: an approximate face scan not named as shown on request", "scene.py",
  '        why = ["shown_on_request"] if key in on_request else (',
  '        why = [] if key in on_request else (', FACES),
 ("scene: a face offered to a role that is shown none", "scene.py",
  '    placed, alone, face_not_of_day = _faces(doc, drawn_key if drawn else None, day, params) if faces else (',
  '    placed, alone, face_not_of_day = _faces(doc, drawn_key if drawn else None, day, params) if True else (', FACES),
 ("serve: a face surface given to a role that is shown none", "serve.py",
  '                roles.require(actor, "view_face")', '                pass', FACES),
 ("serve: the scene of a role that is shown no face holds the faces", "serve.py",
  '                                        faces=roles.may(actor, "view_face")), "scene"',
  '                                        faces=True), "scene"', FACES),
 ("serve: a face pair's surfaces named to a role that is shown none", "serve.py",
  '            surfaces = [v["view_id"] for v in doc["views"] if faces and v["role"] == "surface" and v["accepted"]',
  '            surfaces = [v["view_id"] for v in doc["views"] if v["role"] == "surface" and v["accepted"]', FACES),
 ("roles: an auditor is shown a face", "roles.py",
  '    "view_face": ("clinician", "assistant"),', '    "view_face": ("clinician", "assistant", "auditor"),', ROLES + FACES),
 # ---------------------------------------------------------------------------------------------- the queue, the outputs
 ("queue: a face pair asked before its scan is placed", "confirmations.py",
  '            wanted = placed[f"scan:{with_study}:upper"] and not here', '            wanted = not here', FACES),
 ("queue: a stopped face pair asked for a confirmation", "confirmations.py",
  '        if stopped or not any(g["transform_id"] for g in regs) or not wanted:',
  '        if not any(g["transform_id"] for g in regs) or not wanted:', FACES),
 ("queue: a registration nobody made not asked of dental-face", "confirmations.py",
  '        if state == "retractor" and upper_scans and not any(g["kind"] == "face_to_scan" for g in mine):',
  '        if False:', FACES),
 ("queue: a face pair's identity not asked", "confirmations.py",
  '        if any(g["identity"] == "not_assessed" for g in regs):\n'
  '            out.append(_item("platform", "face_pair_identity", study_key=face_study, detail=with_study,',
  '        if False:\n'
  '            out.append(_item("platform", "face_pair_identity", study_key=face_study, detail=with_study,', FACES),
 ("queue: a face pair's side not asked", "confirmations.py",
  '        if any(g["side"] == "laterality_not_cross_checked" for g in regs):\n'
  '            codes = sorted({c for g in regs for ch in g["checks"] if ch["check"] == "face_mirror"',
  '        if False:\n'
  '            codes = sorted({c for g in regs for ch in g["checks"] if ch["check"] == "face_mirror"', FACES),
 ("queue: two stale stops of one face pair under one id", "confirmations.py",
  """                     detail=f"{s_['with_study']}:{d['kind']}" if face else""",
  """                     detail=f"{s_['with_study']}" if face else""", FACES),
 ("queue: an inconsistent face pair's cause not asked", "confirmations.py",
  '                ("pair_identity", tuple(sorted(subject.items()))) not in applied:\n'
  '            out.append(_item("platform", "face_pair_cause", study_key=face_study, detail=with_study,',
  '                False:\n'
  '            out.append(_item("platform", "face_pair_cause", study_key=face_study, detail=with_study,', FACES),
 ("outputs: a face shown at an approximate link without its notice", "capabilities.py",
  '        if "approximate" in levels:\n            notices.append("approximate_link")',
  '        if False:\n            notices.append("approximate_link")', FACES + (T + "test_capabilities.py",)),
 ("outputs: a face whose scale is not verified without its notice", "capabilities.py",
  '            notices.append("scale_unverified")          # brief 8: display only, no measurement in millimetres',
  '            pass', FACES),
 ("outputs: the face with the teeth read without the link contradictions", "capabilities.py",
  '        if row.get("reads_links") or row.get("reads_face_links"):', '        if row.get("reads_links"):', FACES),
 ("outputs: a face output shown with nothing of it to show", "capabilities.py",
  '            limits, levels, unscaled, why_not = _face_limits(doc, links_read=bool(row.get("reads_face_links")))\n'
  '            if why_not is not None:',
  '            limits, levels, unscaled, why_not = _face_limits(doc, links_read=bool(row.get("reads_face_links")))\n'
  '            if False:', FACES),
 ("build: a stored 0.6 version refused instead of kept", "build.py",
  'EARLIER_SCHEMAS = ("dental-case/0.4", "dental-case/0.5", "dental-case/0.6")',
  'EARLIER_SCHEMAS = ("dental-case/0.4", "dental-case/0.5")', (T + "test_build.py",)),
 ("outputs: the face with the teeth available with no face placed", "capabilities.py",
  '    if "contradiction_unresolved" in stopped:\n        return codes, levels, unscaled, "contradiction_unresolved"',
  '    if "contradiction_unresolved" in stopped:\n        return codes, levels, unscaled, None', FACES),
 ("review: a confirmation taken on a face pair that is stopped", "review.py",
  '    if answer == "same_patient":\n        return not stopped and any(s not in ("passed", "failed") for s in idents)',
  '    if answer == "same_patient":\n        return any(s not in ("passed", "failed") for s in idents)',
  FACES + (T + "test_review.py",)),
 ("review: a face pair of one study with itself taken", "review.py",
  '            and subject["face_study"] != subject["with_study"]', '            and True', FACES),
 ("params: a face bound shipped with a value and no source", "params.yaml",
  '  face_scale_tolerance:\n    status: pending\n    value: null',
  '  face_scale_tolerance:\n    status: pending\n    value: 0.02', FACES + FRAMES),
 # ---------------------------------------------------------------------------------------------- the page
 ("page: an approximate face layer drawn from the start", VIEWER,
  '  const geometric = sc.placed.filter((p) => p.level === "geometric");', '  const geometric = sc.placed;', BROWSER),
 ("page: no caption with an approximate layer on", VIEWER,
  '    if (shown.length) words.push(t("approximate_not_for_measurement"));', '    void 0;', PAGE + BROWSER),
 ("page: the section stays with an approximate layer on", VIEWER,
  '  const blocked = Boolean(state.alone) || (state.scene && approximateOn().length > 0);',
  '  const blocked = Boolean(state.alone);', PAGE + BROWSER),
 ("page: the section stays with a scan shown alone", VIEWER,
  '  const blocked = Boolean(state.alone) || (state.scene && approximateOn().length > 0);',
  '  const blocked = Boolean(state.scene && approximateOn().length > 0);', PAGE + BROWSER),
 ("page: an approximate layer drawn opaque", VIEWER,
  '      const mesh = faceMesh(buf, p.matrix, APPROXIMATE_OPACITY);', '      const mesh = faceMesh(buf, p.matrix, 1.0);',
  PAGE),
 ("page: the sides marked on a scan shown alone", VIEWER,
  '    && !state.alone;                     // a scan alone stands in the scanner\'s own axes: no side is marked',
  '    ;', BROWSER),
 ("page: an approximate layer kept through a new drawing", VIEWER,
  '  view.approx = {};                   // every new drawing starts with the approximate layers off', '  void 0;',
  PAGE + BROWSER),
 ("page: a file of another size drawn as a face", VIEWER,
  '  if (buf.byteLength !== start + 24 * n + 13 * k) throw refuse();', '  void 0;', PAGE + BROWSER),
 ("page: the scale not said with a face on the screen", VIEWER,
  '  if (shown.some((x) => x.scale === "unverified")) words.push(t("scale_unverified"));', '  void 0;',
  PAGE + BROWSER),
 ("page: a scan alone without its caption", VIEWER,
  '    words.push(t("viewer_alone_caption"));\n    shown = state.scene.alone.filter((a) => a.study_key === state.alone);',
  '    shown = state.scene.alone.filter((a) => a.study_key === state.alone);', BROWSER),
 ("page: an approximate layer's refusal not said", VIEWER,
  '      setStatus(`${t("viewer_layer_failed")}: ${errorText(e)}`, true);', '      void 0;', BROWSER),
 ("page: the section's reason kept in the first language", VIEWER,
  '  if (state.scene) { renderLeft(); renderCaveats(); renderSchema(); applySection(); applyCaption(); }',
  '  if (state.scene) { renderLeft(); renderCaveats(); renderSchema(); applyCaption(); }', BROWSER),
 # ---------------------------------------------------------------------------------------------- the repository
 ("guard: a face surface that is not the synthetic head's let into git", "scripts/guard_private_files.py",
  '    if digest in synthetic_face_surfaces(root):\n        return None', '    if True:\n        return None', GUARD),
 ("guard: a face surface known only by its name", "scripts/guard_private_files.py",
  '    if read_contents:\n        face = check_face_surface(path_str)\n        if face:\n            return face',
  '    if False:\n        face = check_face_surface(path_str)\n        if face:\n            return face', GUARD),
 ("contract: the orchestrator's queue names a command dental-face lacks", "confirmations.py",
  '"dentalface register-teeth"', '"dentalface join-teeth"', CONTRACTS),
]
ARGS = [a for a in sys.argv[2:] if a != "--check"]
CHECK = "--check" in sys.argv[2:]
cache = os.environ.get("DENTAL_CASE_PHASE2_CACHE") or tempfile.mkdtemp(prefix="phase2-cache-")
rows = []
for name, f, old, new, tests in [m for m in M if not ARGS or any(w in m[0] for w in ARGS)]:
    p = ROOT / f if "/" in f else SRC / f
    orig = p.read_text(encoding="utf-8")
    assert orig.count(old) == 1, name
    if f.endswith(".py"):             # a breakage must still be code: its own syntax error is no catch
        compile(orig.replace(old, new), f, "exec")
    elif f.endswith(".js") and "/vendor/" not in f and shutil.which("node"):     # the page's script: node parses it
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "x.mjs").write_text(orig.replace(old, new), encoding="utf-8")
            assert subprocess.run(["node", "--check", str(pathlib.Path(d) / "x.mjs")], capture_output=True).returncode == 0, name
    if CHECK:
        continue
    env = dict(os.environ)
    env.pop("DENTAL_CASE_PHASE2_CACHE", None)
    if f not in FRESH:
        env["DENTAL_CASE_PHASE2_CACHE"] = cache
    p.write_text(orig.replace(old, new), encoding="utf-8")
    try:
        r = subprocess.run(["uv", "run", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider"], cwd=ROOT,
                           capture_output=True, text=True, timeout=2400, env=env)
        tail = [l for l in r.stdout.splitlines() if " passed" in l or " failed" in l or " error" in l]
        last = tail[-1] if tail else (r.stdout + r.stderr)[-200:]
    finally:
        p.write_text(orig, encoding="utf-8")
    caught = r.returncode != 0 and ("failed" in last or "error" in last)
    rows.append((name, "caught" if caught else "NOT CAUGHT", last.strip()))
    print(" | ".join(rows[-1]), flush=True)
if CHECK:
    print(f"{len([m for m in M if not ARGS or any(w in m[0] for w in ARGS)])} breakages: texts found, syntax holds")
else:
    print(f"{sum(r[1] == 'caught' for r in rows)} of {len(rows)} caught")
