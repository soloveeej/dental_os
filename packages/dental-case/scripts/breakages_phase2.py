"""Deliberate breakages of the controls of phase 2 (one coordinate system; docs/phase2.md, section 12): each is
applied to the package source, the tests that hold that control run (stopping at the first failure), and the file
is restored. Every one must be caught. A catch by a subset of the fast suite is a catch by the fast suite.

    python3 -I packages/dental-case/scripts/breakages_phase2.py .            # from the repository root, ~30 minutes
    python3 -I packages/dental-case/scripts/breakages_phase2.py . closure    # only those whose name holds a word
    python3 -I packages/dental-case/scripts/breakages_phase2.py . --check    # the texts and their syntax only

A breakage of the orchestrator, the intake or the manifest runs the tests on a case made anew; any other reuses the
made scans and the fused case of `DENTAL_CASE_PHASE2_CACHE` (copied and built again by the code under test), which
the first run makes. Stop it only with Ctrl-C (SIGINT): the file is restored in `finally`, which a SIGTERM or
`timeout` would skip.
"""
import os, pathlib, subprocess, sys, tempfile
ROOT = pathlib.Path(sys.argv[1]); SRC = ROOT / "packages/dental-case/src/dentalcase"
T = "packages/dental-case/tests/"
REG = [T + "test_registration.py"]
FRESH = ("orchestrate.py", "intake.py", "manifest.py")          # these need a case made anew
M = [
 # frames.py: rigid transforms only (section 1)
 ("frames: a mirror (determinant -1) taken as rigid", "frames.py",
  '    if d < 0:\n        out.append("reflection")', '    if False:\n        out.append("reflection")',
  [T + "test_frames.py"]),
 ("frames: the orthonormality check off", "frames.py",
  '            if abs(dot - (1.0 if i == j else 0.0)) > TOL:', '            if False:', [T + "test_frames.py"]),
 ("frames: the last-row check off", "frames.py",
  '    if any(abs(m[3][j] - (1.0 if j == 3 else 0.0)) > TOL for j in range(4)):', '    if False:',
  [T + "test_frames.py"]),
 ("frames: the finiteness check off", "frames.py",
  '    if not all(math.isfinite(x) for r in m for x in r):\n        return ["not_finite"]',
  '    if False:\n        return ["not_finite"]', [T + "test_frames.py"]),
 ("frames: the inverse made the transpose of the whole matrix", "frames.py",
  '    return tuple(tuple(Rt[i]) + (ti[i],) for i in range(3)) + ((0.0, 0.0, 0.0, 1.0),)',
  '    return tuple(tuple(m[j][i] for j in range(4)) for i in range(4))', [T + "test_frames.py"]),
 ("frames: a module's round trip given the forward matrix twice", "frames.py",
  '    P = compose(back, forward)', '    P = compose(forward, forward)', [T + "test_adapters.py"] + REG),
 ("frames: a path walks across the two bodies", "frames.py",
  '        edges = [e for e in self.edges if e.body == body]', '        edges = list(self.edges)',
  [T + "test_frames.py"]),
 # params.py: an unset parameter is never a pass; no test value in the shipped file
 ("params: a test value allowed in the shipped file", "params.py",
  'STATUSES = ("pending", "approved")', 'STATUSES = ("pending", "approved", "test")', [T + "test_frames.py"]),
 ("registration: an unset residual bound read as passed", "registration.py",
  '        out.append(_check("residual", "not_assessed", *(f"param_not_set:{k}" for k in unset)))',
  '        out.append(_check("residual", "passed"))', REG),
 # the closure of a cycle (section 1)
 ("registration: the closure check off", "registration.py",
  '                state, codes = ("passed" if err <= bound else "failed"), [f"closure_mm={err}"]',
  '                state, codes = "passed", [f"closure_mm={err}"]', REG),
 ("registration: a closure with its bound unset read as passed", "registration.py",
  '                state, codes = "not_assessed", ["param_not_set:cycle_closure_mm", f"closure_mm={err}"]',
  '                state, codes = "passed", ["param_not_set:cycle_closure_mm", f"closure_mm={err}"]', REG),
 ("registration: a cycle does not lower its registration (review C3)", "registration.py",
  '            d["level"] = FR.worst([d["level"], levels[reg["transform_id"]]])', '            pass', REG),
 ("registration: a cycle closed at the other body's teeth", "registration.py",
  '            pts += [tuple(p) for f, p in sorted(obs.get("tooth_centroids", {}).items()) if jaw_of(int(f)) == want]',
  '            pts += [tuple(p) for f, p in sorted(obs.get("tooth_centroids", {}).items())]', REG),
 # levels derived, never raised (section 4)
 ("registration: a level raised with a check missing", "registration.py",
  '                     "level": "geometric" if all(c["state"] == "passed" for c in checks) else "approximate"})',
  '                     "level": "geometric" if all(c["state"] == "passed" for c in checks if c["check"] != "time")'
  ' else "approximate"})', REG),
 ("registration: a level written in the document is not compared", "registration.py",
  '            if reg.get(k) != dr[k]:', '            if False:', REG),
 # each condition of the geometric scan <-> CBCT link (section 5)
 ("section 5: fewer than three common teeth pass", "registration.py",
  '        out.append(_check("common_teeth", "passed" if n >= MIN_COMMON_TEETH else "failed", f"common_teeth={n}"))',
  '        out.append(_check("common_teeth", "passed", f"common_teeth={n}"))', REG),
 ("section 5: a fusion without the scan's document passes", "registration.py",
  '        out.append(_check("scan_document", "failed", "no_document"))',
  '        out.append(_check("scan_document", "passed", "no_document"))', REG),
 ("section 5: a document nobody reviewed passes", "registration.py",
  '        out.append(_check("scan_document", "failed", f"status={doc_entry[\'status\']}"))',
  '        out.append(_check("scan_document", "passed", f"status={doc_entry[\'status\']}"))', REG),
 ("section 5: a scan in other units passes", "registration.py",
  '    elif obs.get("units_mm") is not True:\n        out.append(_check("scan_document", "failed", "units_not_mm"))',
  '    elif False:\n        out.append(_check("scan_document", "failed", "units_not_mm"))', REG),
 ("section 5: a warning of dental-ct the platform does not know passes", "registration.py",
  '    elif "unknown_warning" in mv["scan_warnings"]:', '    elif False:', REG),
 ("section 5: the scan files read are not compared with those given", "registration.py",
  '    elif mv["scan_files_sha256"] == mv["given_scan_meshes_sha256"] \\\n'
  '            and mv["scan_documents_sha256"] == mv["given_scan_documents_sha256"]:', '    elif True:', REG),
 ("section 5: the documents read are not compared with those given", "registration.py",
  '    elif mv["scan_files_sha256"] == mv["given_scan_meshes_sha256"] \\\n'
  '            and mv["scan_documents_sha256"] == mv["given_scan_documents_sha256"]:',
  '    elif mv["scan_files_sha256"] == mv["given_scan_meshes_sha256"]:', REG),
 ("section 5: a fusion the platform did not run passes its hashes", "registration.py",
  '        out.append(_check("scan_hashes", "not_assessed", "not_run_by_platform"))',
  '        out.append(_check("scan_hashes", "passed", "not_run_by_platform"))', REG),
 ("section 5: an undetermined mirror check passes", "registration.py",
  '    elif mv["handedness"] == "given_fits_better" and not uncertain:', '    elif True:', REG),
 ("section 5: dental-ct's orientation warning ignored", "registration.py",
  '    uncertain = obs.get("orientation_settled") is not True or "orientation_uncertain" in mv["scan_warnings"]',
  '    uncertain = obs.get("orientation_settled") is not True', REG),
 ("section 5: dental-seg's and dental-ct's mirror flags ignored", "registration.py",
  '    elif mv["handedness"] == "mirrored_copy_fits_better" or mv["dental_seg_flag"] or mv["possibly_mirrored"] \\\n'
  '            or seg_flags or "seg_possibly_mirrored" in mv["scan_warnings"]:\n'
  '        out.append(_check("mirror_excluded", "failed", "laterality_conflict"',
  '    elif mv["handedness"] == "mirrored_copy_fits_better":\n'
  '        out.append(_check("mirror_excluded", "failed", "laterality_conflict"', REG),
 ("section 5: dental-seg's flags not read pass the mirror check", "registration.py",
  '    elif seg_flags is None:\n        out.append(_check("mirror_excluded", "failed", "mirror_not_excluded"',
  '    elif False:\n        out.append(_check("mirror_excluded", "failed", "mirror_not_excluded"', REG),
 ("section 5: an unconfirmed CBCT side passes", "registration.py",
  '    elif (ct["laterality"] or {}).get("side_confirmed") is True:', '    elif True:', REG),
 ("section 5: an analysis its module withholds arbitrates the side", "registration.py",
  '    elif ct["whole_result_blocked"]:\n        out.append(_check("cbct_side", "failed", "analysis_withheld_by_module"))',
  '    elif False:\n        out.append(_check("cbct_side", "failed", "analysis_withheld_by_module"))', REG),
 ("section 5: a crown fit above its bound passes", "registration.py",
  '        out.append(_check("residual", "failed" if over else "passed", *over))',
  '        out.append(_check("residual", "passed", *over))', REG),
 ("section 5: an inconsistent pair passes its identity", "registration.py",
  '        if causes:\n            out.append(_check("identity", "failed", *causes, *codes))',
  '        if False:\n            out.append(_check("identity", "failed", *causes, *codes))', REG),
 ("section 5: the arithmetic's problems pass", "registration.py",
  '        if ar["problems"] or unchecked or not ar["teeth_checked"]:', '        if False:', REG),
 ("section 5: a tooth the arithmetic did not check passes it", "registration.py",
  '        unchecked = [f"tooth={f}:not_checked" for f in placeable if f not in ar["teeth_checked"]]',
  '        unchecked = []', REG),
 ("section 5: a point beyond the modules' rounding is not a problem", "registration.py",
  '    if worst_point > FR.POINT_TOL_MM:\n        problems.append("points")',
  '    if False:\n        problems.append("points")', REG),
 ("section 5: a scan-frame tooth missing from the fusion is not a problem", "registration.py",
  '            problems.append(f"tooth={f}:not_in_fusion")\n            continue', '            continue', REG),
 ("section 5: a point missing from the planner is not a problem", "registration.py",
  '                problems.append(f"tooth={f}:{point}:not_in_planner")\n                continue',
  '                continue', REG),
 # identity (section 6)
 ("section 6: the tooth sets not compared", "registration.py",
  '    causes += [f"scan_tooth_not_in_cbct:{t}" for t in sorted(scan - cbct)]\n'
  '    causes += [f"cbct_tooth_not_in_scan:{t}" for t in sorted(cbct - scan - below)]', '', REG),
 ("section 6: dental-ct's numbering disagreements ignored", "registration.py",
  '    causes = [f"numbering:scan={d[\'scan\']}:cbct={d[\'cbct\']}" for d in mv["numbering_disagreements"]\n'
  '              if d["scan"] not in withheld and d["cbct"] not in withheld]', '    causes = []', REG),
 ("section 6: a below-plane tooth counted as missing from the scan", "registration.py",
  '    causes += [f"cbct_tooth_not_in_scan:{t}" for t in sorted(cbct - scan - below)]',
  '    causes += [f"cbct_tooth_not_in_scan:{t}" for t in sorted(cbct - scan)]', REG),
 ("section 6: a below-plane tooth missing from the scan read as consistent", "registration.py",
  '    return causes, [f"cbct_tooth_below_plane_not_in_scan:{t}" for t in sorted((cbct - scan) & below)]',
  '    return causes, []', REG),
 ("section 6: an analysis without what the comparison needs compared", "registration.py",
  '    if missing:\n        return None, missing', '    if False:\n        return None, missing', REG),
 ("section 6: the numbers dental-ct withholds compared (review C4)", "registration.py",
  '    scan, cbct = set(mv["scan_teeth"]) - withheld, set(mv["cbct_teeth"]) - withheld',
  '    scan, cbct = set(mv["scan_teeth"]), set(mv["cbct_teeth"])', REG),
 ("section 6: a tooth difference merged without a contradiction", "registration.py",
  '                found.append(("tooth_presence", sources, [f"fdi={cause.split(\':\')[1]}", "held_by=scan", *dates]))',
  '                pass', REG),
 ("section 6: a numbering contradiction names neither study", "registration.py",
  '                found.append(("tooth_numbering", sources, [f"scan_fdi={scan.split(\'=\')[1]}",',
  '                found.append(("tooth_numbering", [], [f"scan_fdi={scan.split(\'=\')[1]}",', REG),
 ("section 6: a contradiction across a registration withholds the studies' own results", "registration.py",
  '    return [{"topic": t, "sources": s, "codes": c, "withholds": "link"} for t, s, c in found]',
  '    return [{"topic": t, "sources": s, "codes": c, "withholds": "result"} for t, s, c in found]', REG),
 # side (section 7)
 ("section 7: laterality_not_cross_checked read as agreed", "registration.py",
  '    if side["state"] != "passed" or mirror["state"] != "passed":\n        return "laterality_not_cross_checked", marks',
  '    if False:\n        return "laterality_not_cross_checked", marks', REG),
 ("section 7: a side derived from a cross-check arbitrates", "registration.py",
  '    elif (ct["laterality"] or {}).get("side_confirmed") is True:',
  '    elif (ct["laterality"] or {}).get("side_confirmed") is True or any(\n'
  '            o["scan_study"] == reg["scan_study"] and o is not reg for o in doc["registrations"]):', REG),
 ("section 7: a side mark on a set whose side is not confirmed", "registration.py",
  '                            "side": "confirmed" if confirmed else "not_confirmed", "reasons": reasons})',
  '                            "side": "confirmed", "reasons": reasons})', REG),
 ("section 7 (П-16): the patient frame from a CBCT whose side is not confirmed", "registration.py",
  '                    and not r["whole_result_blocked"] and (r["laterality"] or {}).get("side_confirmed") is True})',
  '                    and not r["whole_result_blocked"]})', REG),
 ("section 7 (П-16): the first of two confirmed CBCTs taken", "registration.py",
  '    if len(cands) == 1:\n        return "defined", [f"study:{cands[0]}"]',
  '    if cands:\n        return "defined", [f"study:{cands[0]}"]', REG),
 # teeth (review C2, C4)
 ("teeth: a tooth that is not registered drawn in place", "registration.py",
  '        d["teeth"] = [{"state": "not_registered" if why else "placed", "reasons": why, "marks": marks,',
  '        d["teeth"] = [{"state": "placed", "reasons": why, "marks": marks,', REG),
 ("teeth: a tooth above its jaw's level", "registration.py",
  '                       "level": "semantic" if why else ("approximate" if capped else d["level"])}',
  '                       "level": "semantic" if why else ("approximate" if capped else "geometric")}', REG),
 ("teeth: a crown on another CBCT tooth placed", "registration.py",
  '            reasons.append("crown_on_other_tooth")', '            pass', REG),
 ("teeth: a crown on no CBCT tooth placed", "registration.py",
  '            reasons.append("crown_on_no_tooth")', '            pass', REG),
 ("teeth: a flag the platform does not know ignored", "registration.py",
  '        if "unknown" in flags:\n            reasons.append("module_flag_unknown")',
  '        if False:\n            reasons.append("module_flag_unknown")', REG),
 ("teeth: a crown fit dental-ct flags alone placed", "registration.py",
  '        elif CROWN_FIT in flags:\n            reasons.append("crown_fit")',
  '        elif False:\n            reasons.append("crown_fit")', REG),
 ("teeth: a tooth dental-ct finds moved placed at its jaw's level", "registration.py",
  '        if MOVED in flags:\n            marks.append("moved")', '        if False:\n            marks.append("moved")', REG),
 ("teeth: what dental-ct limits of a tooth read as nothing", "registration.py",
  '        if t["limited"] or (t["limited"] is None and not reasons):\n            marks.append("limited_by_module")',
  '        if False:\n            marks.append("limited_by_module")', REG),
 ("teeth: a number dental-ct withholds placed", "registration.py",
  '        if t["fdi"] in withheld:\n            reasons.append("numbering_withheld")',
  '        if False:\n            reasons.append("numbering_withheld")', REG),
 ("teeth: the quadrants of dental-ct's fusion not read", "registration.py",
  '    out = {f for f in teeth if segment_of(f) in mv["withheld_segments"]}', '    out = set()', REG),
 ("tooth map: the numbers dental-ct withholds listed", "registration.py",
  '            teeth = teeth - set(obs["numbering_withheld"]) if "numbering_withheld" in obs else set()',
  '            teeth = teeth', REG),
 # the links (review C1)
 ("links: a stopped pair merged", "registration.py",
  '                if stopped:\n                    link.update(level="semantic", path=[], reasons=stopped)',
  '                if False:\n                    link.update(level="semantic", path=[], reasons=stopped)', REG),
 ("links: a pair a contradiction withholds merged", "registration.py",
  '                                            ("contradiction_unresolved", _stopped_by_contradiction(doc, reg)),',
  '                                            ("contradiction_unresolved", False),', REG),
 ("links: a pair that waits for the clinician merged", "registration.py",
  '                                            ("awaiting_clinician", d["side"] == "laterality_not_cross_checked"\n'
  '                                             or d["identity"] == "not_assessed")) if hit]',
  '                                            ("awaiting_clinician", False)) if hit]', REG),
 ("links: a contradiction of another visit stops every pair of the CBCT", "registration.py",
  '        if (c["withholds"] == "link" and reg["result_id"] in c["sources"]) or \\',
  '        if (c["withholds"] == "link" and set(c["sources"]) & own) or \\', REG),
 ("links: the builder's links made before the contradictions", "build.py",
  '    registration.apply_links(doc, params)       # a contradiction stops the link of what it names\n', '', REG),
 ("links: every scan link said to agree", "registration.py",
  '                link = {"link_id": here, "study_key": key, "jaw": jaw, "side": d["side"], "identity": d["identity"],',
  '                link = {"link_id": here, "study_key": key, "jaw": jaw, "side": "agrees", "identity": d["identity"],',
  REG),
 ("links: an ambiguous scan frame placed", "registration.py",
  '                if frames_[here]["state"] != "defined":\n'
  '                    out.append({"link_id": here, "study_key": key, "jaw": jaw, "level": "semantic", "path": [],',
  '                if False:\n'
  '                    out.append({"link_id": here, "study_key": key, "jaw": jaw, "level": "semantic", "path": [],', REG),
 ("links: an approximate edge taken before a geometric one", "registration.py",
  '                best = min(cands, key=lambda t: (FR.LEVELS.index(levels[t["transform_id"]]), t["transform_id"]))',
  '                best = max(cands, key=lambda t: (FR.LEVELS.index(levels[t["transform_id"]]), t["transform_id"]))', REG),
 ("links: a CBCT with no accepted result linked as one with a result", "registration.py",
  '            elif frames_[here]["state"] != "defined":', '            elif False:', REG),
 # frames
 ("frames: a scan frame of two meshes defined", "registration.py",
  '                state = "defined" if len(meshes) == 1 and None not in meshes else "ambiguous"',
  '                state = "defined"', REG),
 ("frames: dental-seg's unsettled orientation read as settled", "registration.py",
  '                            "state": "not_settled" if state == "defined" and not settled else state,',
  '                            "state": state,', REG),
 # pairing and structure
 ("pairing: another module version's analysis paired", "registration.py",
  '        and oa.get("labels_sha256") == ob.get("labels_sha256") and a["module_version"] == b["module_version"]',
  '        and oa.get("labels_sha256") == ob.get("labels_sha256")', REG),
 ("pairing: a document of the other jaw paired", "registration.py",
  '            if seg is not None and seg["observations"].get("jaw") != jaw:', '            if False:', REG),
 ("parser: a pairing of another volume let through", "registration.py",
  '            if key != "scan_result" and r is not None and (r["study_key"] != reg["cbct_study"]\n'
  '                                                           or not _same_volume(r, f)):',
  '            if key != "scan_result" and r is not None and (r["study_key"] != reg["cbct_study"]):', REG),
 ("parser: a jaw of a fusion left out of the registrations", "registration.py",
  '            if have != sorted((r["observations"] or {}).get("jaws", [])):', '            if False:', REG),
 # bodies and the mandible (section 3)
 ("section 3: an edge across both bodies (the lower jaw on the cranium)", "registration.py",
  'BODY = {"upper": "cranium", "lower": "mandible"}', 'BODY = {"upper": "cranium", "lower": "cranium"}', REG),
 ("section 3: the occlusion of a visit linked as geometric", "registration.py",
  '                out.append({"link_id": f"occlusion:{key}", "study_key": key, "level": "semantic", "path": [],',
  '                out.append({"link_id": f"occlusion:{key}", "study_key": key, "level": "geometric", "path": [],',
  REG),
 ("section 3: the jaws placed as in the bite, not in the CBCT's own mandible state", "registration.py",
  '                        "placed_as_in": {"study_key": ct_key, "mandible_state": studies[ct_key]["mandible_state"]}}',
  '                        "placed_as_in": {"study_key": ct_key, "mandible_state": "habitual_occlusion"}}', REG),
 # time (section 8)
 ("section 8: the gap between a pair not bounded (review M8)", "registration.py",
  '    return _check("time", "passed" if gap <= bound else "failed", f"gap_days={gap}")',
  '    return _check("time", "passed", f"gap_days={gap}")', REG),
 ("section 8: a date a contradiction withholds read", "registration.py",
  '    return {res[s]["study_key"] for c in doc["contradictions"] if c["withholds"] == "date" and not c["resolved"]',
  '    return {res[s]["study_key"] for c in [] if c["withholds"] == "date" and not c["resolved"]', REG),
 ("section 8: an undated study chosen for a day", "registration.py",
  '        dated = [s for s in studies if s["days_from_anchor"] is not None and s["study_key"] not in withheld_studies]',
  '        dated = [dict(s, days_from_anchor=s["days_from_anchor"] or 0) for s in studies\n'
  '                 if s["study_key"] not in withheld_studies]', REG),
 ("section 8: a date a contradiction withholds still chosen for a layer", "registration.py",
  '    withheld_studies = _date_withheld(doc)', '    withheld_studies = set()', REG),
 ("section 8: one of two studies of a day chosen silently", "registration.py",
  '        if len(tied) > 1:', '        if False:', REG),
 ("section 8: an undeclared day guessed", "build.py",
  '        s["days_from_anchor"] = None if day is None else day["value"]',
  '        s["days_from_anchor"] = 0 if day is None else day["value"]', [T + "test_build.py"]),
 ("section 8: the photo's own day against the declaration not compared", "capabilities.py",
  '        if declared is not None and module_days != [declared]:', '        if False:', [T + "test_build.py"]),
 # contradictions block what depends on them (section 9; review M11)
 ("section 9: a contradiction across a registration does not withhold what reads the links", "capabilities.py",
  '            on_result += [f"contradiction={c[\'contradiction_id\']}" for c in doc["contradictions"]\n'
  '                          if c["withholds"] == "link" and set(c["sources"]) & ids]',
  '            on_result += []', REG),
 ("section 9: the tooth inventory read without the link contradictions", "capabilities.py",
  '        if row.get("reads_links"):', '        if "cbct_fusion" in row["kinds"]:', REG),
 ("section 9: a CBCT's age contradiction leaves its fusion shown", "capabilities.py",
  '    if r["kind"] != "cbct_analysis":\n        return []', '    if True:\n        return []', REG),
 ("section 9: a jaw short of geometric not marked on the output", "capabilities.py",
  '        if link["level"] != "geometric":\n            codes.append(f"{rid}:level={link[\'level\']}")',
  '        if False:\n            codes.append(f"{rid}:level={link[\'level\']}")', REG),
 ("section 9: teeth capped below a geometric jaw not marked on the output", "capabilities.py",
  '        if capped:\n            codes.append(f"{rid}:teeth_approximate={capped}")',
  '        if False:\n            codes.append(f"{rid}:teeth_approximate={capped}")', REG),
 ("section 9: the merge shown with no jaw placed", "capabilities.py",
  '            if why_not is not None:\n                out.append(_not(row, why_not, *limits))\n                continue',
  '            if False:\n                out.append(_not(row, why_not, *limits))\n                continue',
  [T + "test_capabilities.py"] + REG),
 # the parser
 ("parser: the structure of the registrations not checked", "case.py",
  '    out += registration.structure_problems(doc)\n', '', REG),
 ("parser: other parameters not making a document stale", "case.py",
  '    if prov["params_sha256"] != (params or P.load()).sha256:\n        out.append("params.yaml")', '', REG),
 # the adapters (what is read of the files)
 ("adapters: a transform that is not rigid read", "adapters.py",
  '    bad = FR.problems(m)\n    if bad:\n        raise Refused("schema_invalid", code(where, ",".join(bad)))',
  '    bad = FR.problems(m)\n    if False:\n        raise Refused("schema_invalid", code(where, ",".join(bad)))',
  [T + "test_adapters.py"]),
 ("adapters: dental-seg's two frames not compared", "adapters.py",
  '        if bad:\n            raise Refused("schema_invalid", code("frames.from_canonical", ",".join(bad)))',
  '        if False:\n            raise Refused("schema_invalid", code("frames.from_canonical", ",".join(bad)))',
  [T + "test_adapters.py"]),
 ("adapters: a tooth flag the platform does not know read as a move", "adapters.py",
  '        return "moved"\n    return "unknown"', '        return "moved"\n    return "moved"', [T + "test_adapters.py"]),
 ("adapters: the mesh a document labels not read", "adapters.py",
  '        obs["input_sha256"] = sha           # the mesh the document labels (dental-seg\'s own record)',
  '        pass', REG),
 ("adapters: dental-seg's units not read", "adapters.py",
  '           "units_mm": mesh.get("units_detected") == "mm" and mesh.get("scale_to_mm") in (1, 1.0)\n'
  '           and mesh.get("rescaled") is not True,', '           "units_mm": True,', [T + "test_adapters.py"]),
 ("adapters: dental-seg's orientation always settled", "adapters.py",
  '           "orientation_settled": orient.get("uncertain") is False and orient.get("cues_agree") is not False}',
  '           "orientation_settled": True}', [T + "test_adapters.py"]),
 ("adapters: dental-seg's mirror flags not read", "adapters.py",
  '           "mirror_flags": sorted({f["code"] for f in flags if f["code"] in SEG_MIRROR_FLAGS}),',
  '           "mirror_flags": [],', [T + "test_adapters.py"]),
 ("adapters: dental-ct's dental_seg_flag not read", "adapters.py",
  '                         "dental_seg_flag": hand.get("dental_seg_flag") is True},', '                         "dental_seg_flag": False},',
  [T + "test_adapters.py"]),
 ("adapters: dental-ct's possibly_mirrored not read", "adapters.py",
  '                         "state": hand["state"], "possibly_mirrored": hand.get("possibly_mirrored") is True,',
  '                         "state": hand["state"], "possibly_mirrored": False,', [T + "test_adapters.py"]),
 ("adapters: every tooth of the eruption record below the plane", "adapters.py",
  '                                    if (eruption.get(str(t)) or {}).get("tip_below_plane_mm") is not None]',
  '                                    ]', [T + "test_adapters.py"]),
 ("adapters: the numbers dental-ct withholds not read", "adapters.py",
  '        obs["numbering_withheld"] = [t for t in obs["teeth"] if "numbering" in (',
  '        obs["numbering_withheld"] = [t for t in [] if "numbering" in (', [T + "test_adapters.py"]),
 ("adapters: a warning of dental-ct copied as written", "adapters.py",
  '                    "warnings": sorted({w if w in SCAN_WARNINGS else "unknown_warning" for w in warnings})})',
  '                    "warnings": sorted(set(warnings))})', [T + "test_adapters.py"]),
 ("adapters: what dental-ct limits of a tooth not read", "adapters.py",
  '                    "limited_registration": sorted({x if x in LIMITED or (isinstance(x, str) and _PENDING.match(x))\n'
  '                                                    else "unknown" for x in reg})}',
  '                    "limited_registration": []}', [T + "test_adapters.py"]),
 # the orchestrator's fusion step (section 5; Д-1 ... Д-5; review M7)
 ("orchestrator: --renumber-from-scan let through", "orchestrate.py",
  '"--no-figures", "--mode", "--scan"},', '"--no-figures", "--mode", "--scan", "--renumber-from-scan"},', REG),
 ("orchestrator: the module's own document taken as a person's", "orchestrate.py",
  '                pick = reviewed or mine', '                pick = mine', REG),
 ("orchestrator: a document of another mesh staged", "orchestrate.py",
  '                        and r.fields["observations"].get("jaw") == jaw\n'
  '                        and r.fields["observations"].get("input_sha256") == mesh["sha256"]]',
  '                        and r.fields["observations"].get("jaw") == jaw]', REG),
 ("orchestrator: a welded document staged", "orchestrate.py",
  '                elif pick[0][1].fields["observations"].get("mesh_welded"):', '                elif False:', REG),
 ("orchestrator: a mesh of another format than PLY staged", "orchestrate.py",
  '                elif pick[0][1].fields["observations"].get("mesh_format") != "ply":', '                elif False:', REG),
 ("orchestrator: one of two meshes of a jaw taken", "orchestrate.py",
  '            codes += [f"scan_mesh.{jaw}={len(es)}" for jaw, es in sorted(per_jaw.items()) if len(es) > 1]',
  '            codes += []', REG),
 ("orchestrator: a visit fused without every jaw's document", "orchestrate.py",
  '            if codes or not per_jaw:', '            if not per_jaw:', REG),
 ("orchestrator: the scan files given not recorded", "orchestrate.py",
  '                given += [{"role": "scan_mesh", "sha256": mesh["sha256"]},\n'
  '                          {"role": "scan_document", "sha256": doc_file["sha256"]}]', '                pass', REG),
 ("orchestrator: a fusion run's analysis not compared with the study's", "orchestrate.py",
  '        if plain is None or plain["state"] != "done" or not rest or any(h not in own for h in rest):',
  '        if False:', REG),
 ("orchestrator: a fusion run keeps the study's analysis a second time", "orchestrate.py",
  '        if step["partner"] and doc.get("schema_version") not in FUSION_KEEP:\n            continue',
  '        if False:\n            continue', REG),
 ("orchestrator: the fusion runs before the study's own analysis is done", "orchestrate.py",
  '            if plain is None or plain["state"] != "done":', '            if plain is None:', REG),
 ("orchestrator: a fusion run whose fusion is refused taken as done", "orchestrate.py",
  '    if step["partner"] and not all(r.accepted for r in reads):', '    if False:', REG),
 # the manifest: what a run starts from
 ("manifest: a day or a mandible state declared after a run drops its results", "manifest.py",
  '                       "declarations": {k: decl[k] for k in RUN_DECLARATIONS}}, sort_keys=True, ensure_ascii=False)',
  '                       "declarations": decl}, sort_keys=True, ensure_ascii=False)', REG),
 # the intake (Д-4)
 ("intake: a module's result joins a study of another modality", "intake.py",
  '                    and named.get(asked, {(modality, None)}) == {(modality, None)} \\\n'
  '                    and studies.get(asked, (modality, None))[0] == modality:', '                    and True:',
  [T + "test_intake.py"]),
 # the page (brief 5.3, 5.5; review M9)
 ("page: an approximate or geometric level shown without its mark", "page.py",
  '    mark = {"approximate": "approximate_link", "geometric": "limits_not_validated"}.get(level)',
  '    mark = None', REG),
 ("page: the patient frame's own CBCT marked as a registration", "page.py",
  '    if not registered and level == "geometric":\n        mark = None',
  '    if False:\n        mark = None', REG),
 ("page: a stale case document shown", "page.py",
  '    if old:\n        raise ValueError("the case document was derived with other "',
  '    if False:\n        raise ValueError("the case document was derived with other "', REG),
]
ARGS = [a for a in sys.argv[2:] if a != "--check"]
CHECK = "--check" in sys.argv[2:]
cache = os.environ.get("DENTAL_CASE_PHASE2_CACHE") or tempfile.mkdtemp(prefix="phase2-cache-")
rows = []
for name, f, old, new, tests in [m for m in M if not ARGS or any(w in m[0] for w in ARGS)]:
    p = SRC / f; orig = p.read_text(encoding="utf-8")
    assert orig.count(old) == 1, name
    compile(orig.replace(old, new), f, "exec")      # a breakage must still be code: its own syntax error is no catch
    if CHECK:
        continue
    env = dict(os.environ)
    env.pop("DENTAL_CASE_PHASE2_CACHE", None)
    if f not in FRESH:
        env["DENTAL_CASE_PHASE2_CACHE"] = cache
    p.write_text(orig.replace(old, new), encoding="utf-8")
    try:
        r = subprocess.run(["uv", "run", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider"], cwd=ROOT,
                           capture_output=True, text=True, timeout=1800, env=env)
        tail = [l for l in r.stdout.splitlines() if " passed" in l or " failed" in l or " error" in l]
        last = tail[-1] if tail else (r.stdout + r.stderr)[-200:]
    finally:
        p.write_text(orig, encoding="utf-8")
    rows.append((name, "caught" if r.returncode != 0 and ("failed" in last or "error" in last) else "NOT CAUGHT",
                 last.strip()))
    print(" | ".join(rows[-1]), flush=True)
if CHECK:
    print(f"{len([m for m in M if not ARGS or any(w in m[0] for w in ARGS)])} breakages: texts found, syntax holds")
else:
    print(f"{sum(r[1] == 'caught' for r in rows)} of {len(rows)} caught")
