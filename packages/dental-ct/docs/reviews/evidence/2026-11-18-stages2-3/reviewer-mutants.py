A = "tests/test_audit_17_11.py::"
T_E2 = A + "test_e2_the_scan_s_wrong_number_changes_nothing_and_merging_is_refused"
T_CLI = A + "test_a_confirmed_renumbering_is_applied_journalled_and_reported"
T_DOC = A + "test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"
T_FREE = A + "test_a_document_s_free_text_never_reaches_the_outputs"
T_MIR = A + "test_a_mirrored_scan_is_flagged_and_its_jaw_limited"
T_KAB = A + "test_the_rigid_fit_of_reflected_points_is_still_a_rotation"
T_SIDE = A + "test_a_lower_tooth_is_measured_to_the_canal_of_its_side"
T_E3 = A + "test_a_canal_the_segmentation_did_not_find_leaves_its_teeth_not_assessed_and_flags_the_study"
T_UNS = A + "test_a_canal_without_a_side_stays_without_one_and_is_measured_limited"
T_PROF = A + "test_an_unknown_level_of_the_bone_profile_is_never_filled_from_a_neighbour"
T_RAY = A + "test_a_ray_that_ends_inside_bone_gives_at_least_its_length"
T_P112 = A + "test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner"
T_OWN = A + "test_the_phantom_s_own_numbering_passes_the_checks"
T_FUS = "tests/test_fusion.py::test_numbering_from_scan"
T_FUS_ALL = "tests/test_fusion.py"
T_C7 = "tests/test_dentition.py::test_renumbering_from_the_scan_is_checked_before_anything_is_written"
T_SUP = "tests/test_dentition.py::test_a_map_renumbered_from_the_scan_supersedes_predict_s"
T_PROFV0 = "tests/test_v0_fixes.py::test_bone_margin_and_fenestration_on_a_drawn_profile"
T_ENV = "tests/test_v0_fixes.py::test_envelope_after_review_never_turns_undetermined_bone_into_zero"
T_LIT = "tests/test_v0_fixes.py::test_no_unregistered_numbers_in_the_analysis_code"
T_POST = "tests/test_postprocess.py"
T_ANA = "tests/test_analysis.py"

FU, CLI, ST, BO, FI, PI, PP, RE, DA = ("fusion.py", "cli.py", "analysis/structures.py", "analysis/bone.py",
                                       "analysis/findings.py", "analysis/pipeline.py", "postprocess.py",
                                       "report.py", "doctor_age.py")
RENUM = [T_E2, T_FUS, T_CLI, T_C7, T_SUP]
M = [
 # ---- controls
 dict(id="K0", f=FU, old='UNREVIEWED_STATUSES = ("auto", "draft")       #', new='UNREVIEWED_STATUSES = ("auto", "draft")        #', t=[T_DOC], note="control: whitespace only (must survive)"),
 dict(id="K1", f=FU, old='def proposed_renumbering(fusion: dict) -> dict[int, int]:\n', new='def proposed_renumbering(fusion: dict) -> dict[int, int]:\n    return {}\n', t=RENUM, note="control: no proposal at all (must be killed)"),
 # ---- P1-01 renumbering
 dict(id="F1", f=FU, old="        if len(src) > 1:  # numeric: two teeth", new="        if len(src) > 2:  # numeric: two teeth", t=RENUM, note="merge check needs three teeth"),
 dict(id="F2", f=FU, old="    for v in present:\n        ends.setdefault(mapping.get(v, v), []).append(v)", new="    for v in sorted(mapping):\n        ends.setdefault(mapping.get(v, v), []).append(v)", t=RENUM, note="merge check ignores unmapped teeth (E2)"),
 dict(id="F3", f=FU, old="        if len(claims.get(old, [])) > 1:  # numeric: two scan crowns", new="        if len(claims.get(old, [])) > 2:  # numeric: two scan crowns", t=[T_C7] + RENUM, note="'shared' needs three crowns"),
 dict(id="F4", f=FU, old='            if e.get("cbct_tooth") is not None:\n                claims', new='            if e.get("cbct_tooth") is not None and not e.get("numbering_agrees"):\n                claims', t=[T_C7] + RENUM, note="'shared' counts only disagreeing crowns"),
 dict(id="F5", f=FU, old='        if old not in present:\n            out.append({"kind": "not_in_map"', new='        if old not in present and False:\n            out.append({"kind": "not_in_map"', t=RENUM, note="not_in_map never raised"),
 dict(id="F6", f=FU, old="L.jaw_of(old) != L.jaw_of(new):", new="L.jaw_of(old) == L.jaw_of(new):", t=RENUM, note="other_jaw inverted"),
 dict(id="F6b", f=FU, old='        elif L.is_tooth(old) and L.jaw_of(old) != L.jaw_of(new):', new='        elif False:', t=RENUM, note="other_jaw never raised"),
 dict(id="F7", f=FU, old="if proposal.get(o) != n)", new="if o not in proposal)", t=RENUM, note="a confirmed value that differs from the proposal's is taken"),
 dict(id="F8", f=FU, old='    if not confirmed:\n        raise RenumberingError("no confirmed change")', new='    if not confirmed and False:\n        raise RenumberingError("no confirmed change")', t=RENUM, note="empty confirmation accepted"),
 dict(id="F9", f=FU, old="    if problems:\n        raise RenumberingError(", new="    if problems and False:\n        raise RenumberingError(", t=RENUM, note="problems ignored (merges applied)"),
 dict(id="F10", f=FU, old='return {int(d["cbct"]): int(d["scan"]) for jaw', new='return {int(d["scan"]): int(d["cbct"]) for jaw', t=RENUM, note="proposal direction reversed"),
 dict(id="F11", f=FU, old='"problems": renumbering_problems(values, mapping, fusion) if mapping else []}', new='"problems": []}', t=RENUM, note="proposal hides why it cannot apply"),
 # ---- P1-03 handedness
 dict(id="H1", f=FU, old="np.asarray(F)[:, ::-1].copy()) for f, (V, F) in scan_j.items()}", new="np.asarray(F).copy()) for f, (V, F) in scan_j.items()}", t=[T_MIR], note="mirror copy keeps the faces (normals inward)"),
 dict(id="H2", f=FU, old="return {L.mirror_fdi(f): (np.asarray(V) * flip", new="return {f: (np.asarray(V) * flip", t=[T_MIR], note="mirror copy keeps its numbers"),
 dict(id="H3", f=FU, old="flip = np.array([-1.0, 1.0, 1.0])            # numeric", new="flip = np.array([1.0, -1.0, 1.0])            # numeric", t=[T_MIR], note="reflects front-back instead of left-right"),
 dict(id="H4", f=FU, old="possibly_mirrored=bool(copy <= given))", new="possibly_mirrored=bool(copy < given))", t=[T_MIR], note="ties no longer flag"),
 dict(id="H5", f=FU, old="possibly_mirrored=bool(copy <= given))", new="possibly_mirrored=bool(copy <= given - 0.1))", t=[T_MIR], note="0.1 mm margin before flagging"),
 dict(id="H6", f=FU, old="            if mirrored:      # the jaw's scan may be mirrored", new="            if False:      # the jaw's scan may be mirrored", t=[T_MIR], note="planner not limited"),
 dict(id="H7", f=RE, old='        if h.get("possibly_mirrored"):\n            H.append(f"<p class=\'warn\'><b>Скан', new='        if h.get("checked"):\n            H.append(f"<p class=\'warn\'><b>Скан', t=[T_MIR, T_DOC], note="report warns on every checked jaw"),
 dict(id="H8", f=FU, old="    D[2, 2] = np.sign(np.linalg.det(Vt.T @ U.T))", new="    D[2, 2] = 1.0", t=[T_KAB, T_MIR], note="audit M10: no determinant correction"),
 dict(id="H9", f=FU, old="    return float(np.mean([np.median(tree.query(apply(T, V))[0]) for V, F in scan_j.values()]))", new="    return float(np.mean([np.median(tree.query(V)[0]) for V, F in scan_j.values()]))", t=[T_MIR], note="fit measured without the registration"),
 # ---- P1-02 scan input
 dict(id="D1", f=FU, old='    if "deferred" in tags or reason:', new='    if "deferred" in tags:', t=[T_DOC, T_FREE], note="deferred_reason alone not refused"),
 dict(id="D2", f=FU, old='    if units not in (None, "mm") or (scale is not None and not _is_one(scale)):', new='    if (scale is not None and not _is_one(scale)):', t=[T_DOC, T_FREE], note="units not checked"),
 dict(id="D3", f=FU, old='    if units not in (None, "mm") or (scale is not None and not _is_one(scale)):', new='    if units not in (None, "mm"):', t=[T_DOC, T_FREE], note="scale not checked"),
 dict(id="D4", f=FU, old='UNREVIEWED_STATUSES = ("auto", "draft")', new='UNREVIEWED_STATUSES = ("auto",)', t=[T_DOC, T_FREE], note="draft not reported as unreviewed"),
 dict(id="D5", f=FU, old='    if "orientation_uncertain" in tags or "orientation_uncertain" in codes:', new='    if "orientation_uncertain" in tags:', t=[T_DOC], note="quality flag ignored"),
 dict(id="D6", f=FU, old='    if not docs:\n        entry["warnings"].append("no_document")', new='    if not docs and False:\n        entry["warnings"].append("no_document")', t=[T_DOC], note="no warning without a document"),
 dict(id="D7", f=FU, old='for d in (crowns_dir.parent / f"{name}.json", crowns_dir / f"{name}.json"):', new='for d in (crowns_dir.parent / f"{name}.json",):', t=[T_DOC], note="document inside the crowns folder not read"),
 dict(id="D8", f=FU, old="        if problems:      # by its place on the command line", new="        if problems and False:      # by its place on the command line", t=[T_DOC], note="refusal disabled"),
 dict(id="D9", f=FU, old='"provenance": with_scans(base.get("provenance"), fusion.get("scan_inputs"))}', new='"provenance": base.get("provenance")}', t=[T_DOC], note="scan-frame planner names no scan"),
 dict(id="D10", f=FU, old="    out = dict(provenance)\n    out[\"inputs\"]", new="    out = provenance\n    out[\"inputs\"]", t=[T_DOC], note="the analysis' own provenance mutated"),
 dict(id="D11", f=FU, old='    status = meta.get("status") if isinstance(meta.get("status"), str) and _CODE.match(meta["status"]) else None', new='    status = meta.get("status")', t=[T_FREE, T_DOC], note="status free text kept"),
 dict(id="D12", f=FU, old='    entry: dict = {"files_sha256": sorted(PV.file_digest(f) for f in files), "documents": [], "warnings": []}', new='    entry: dict = {"files_sha256": [], "documents": [], "warnings": []}', t=[T_DOC], note="no file hashes"),
 # ---- P1-04/P1-05 structures and flags
 dict(id="S1", f=ST, old='            v = L.CANAL_RIGHT if L.side_of(f) == "right" else L.CANAL_LEFT\n            out[f] = relation_or_not_assessed(case, t, v, "canal")', new='            v = L.CANAL_LEFT if L.side_of(f) == "right" else L.CANAL_RIGHT\n            out[f] = relation_or_not_assessed(case, t, v, "canal")', t=[T_SIDE, T_E3], note="audit M8: lower tooth to the other side's canal"),
 dict(id="S2", f=ST, old='                v = L.CANAL_RIGHT if L.side_of(f) == "right" else L.CANAL_LEFT\n                entry["canal"]', new='                v = L.CANAL_LEFT if L.side_of(f) == "right" else L.CANAL_RIGHT\n                entry["canal"]', t=[T_SIDE, T_E3], note="eruption record: other side's canal"),
 dict(id="S3", f=ST, old='    why = f"not_found:{STRUCTURE_LABEL[value]}" if case.dist_to([value]) is None else "dependency:crest"', new='    why = "dependency:crest"', t=[T_E3], note="not_found reason lost"),
 dict(id="S4", f=ST, old='                    set_limited(r, k, "dependency:canal_side")', new='                    pass', t=[T_UNS], note="unsided canal distance not limited"),
 dict(id="S5", f=ST, old="    if value in L.CANALS and case.dist_to([L.CANAL_UNSIDED]) is not None:", new="    if value in L.SINUSES and case.dist_to([L.CANAL_UNSIDED]) is not None:", t=[T_UNS], note="unsided canal not used"),
 dict(id="S6", f=FI, old='            if why.startswith("not_found:"):', new='            if why.startswith("not_found:canal"):', t=[T_E3], note="a missing sinus raises no flag"),
 dict(id="S7", f=FI, old='"attention", structure=what, teeth=fdis))', new='"note", structure=what, teeth=fdis))', t=[T_E3], note="flag severity lowered"),
 # ---- P1-06/P3-01 bone
 dict(id="B1", f=BO, old="        if sum(known) < 3:  # numeric: fewest profile samples", new="        if sum(known) < 2:  # numeric: fewest profile samples", t=[T_PROF, T_PROFV0], note="two known levels judged"),
 dict(id="B2", f=BO, old="        if (margin_i is not None and not all(known[:margin_i])) or (margin_i is None and not all(known)):", new="        if (margin_i is None and not all(known)):", t=[T_PROF, T_PROFV0], note="unknown level above the margin accepted"),
 dict(id="B3", f=BO, old="        if (margin_i is not None and not all(known[:margin_i])) or (margin_i is None and not all(known)):", new="        if (margin_i is not None and not all(known[:margin_i])):", t=[T_PROF, T_PROFV0], note="no margin + unknown levels judged"),
 dict(id="B4", f=BO, old="                    bounded_by_unknown |= not known[j] or not known[i - 1]", new="                    bounded_by_unknown |= False", t=[T_PROF, T_PROFV0], note="fenestration next to an unknown level not limited"),
 dict(id="B5", f=BO, old="                (bounded_by_unknown or not all(known[margin_i:])):", new="                bounded_by_unknown:", t=[T_PROF, T_PROFV0], note="fenestrations with unknown levels below the margin not limited"),
 dict(id="B6", f=BO, old='            set_na(entry, "thickness_mm", "dependency:roots_at_level")', new='            continue', t=[T_RAY, T_PROF, T_ENV], note="side without a ray left out again (main behaviour)"),
 dict(id="B7", f=BO, old='"bone": True, "at_least": not rest.any(),', new='"bone": True, "at_least": False,', t=[T_RAY], note="ray limit never marked"),
 dict(id="B8", f=BO, old='    set_na(res, "margin_below_cej_mm", why)', new='    set_na(res, "margin_below_cej_mm")', t=[T_PROF], note="margin not assessed without reason"),
 dict(id="B9", f=BO, old='("dehiscence_cej_margin_mm", "dehiscence_below_crest_mm"), None):\n        set_na(res, "dehiscence", why)', new='("dehiscence_cej_margin_mm", "dehiscence_below_crest_mm"), None):\n        pass', t=[T_PROF, T_PROFV0], note="enabled dehiscence verdict of an unjudgeable side left None without reason"),
 # ---- P1-12 / P3-02
 dict(id="P1", f=PP, old='"canal_components": int(n), "canal_unsided": int(n)}', new='"canal_components": int(n), "canal_unsided": 0}', t=[T_UNS], note="record does not say the canal kept no side"),
 dict(id="P3", f=PP, old='out.append({"kind": "side", "tooth": f, "side": "right" if dx < 0 else "left"})', new='out.append({"kind": "side", "tooth": f, "side": "left" if dx < 0 else "right"})', t=[T_P112], note="side named in the check reversed"),
 dict(id="P4", f=PI, old='            {f for c in checks if c["kind"] == "order" for f in c["teeth"]}', new='            set()', t=[T_P112, T_OWN], note="reversed arch order limits no tooth"),
 dict(id="P5", f=PI, old='            named |= set(teeth)', new='            named |= set()', t=[T_P112, T_OWN], note="upper-below-lower limits no tooth"),
 dict(id="P6", f=PI, old='        if (t.get("limited") or {}).get("numbering"):       # the tooth', new='        if False:       # the tooth', t=[T_P112], note="planner not limited"),
 dict(id="P7", f=FI, old='    checks = (result.get("qa") or {}).get("numbering_checks") or []', new='    checks = []', t=[T_P112], note="no numbering flag"),
 dict(id="P8", f=PI, old='            set_limited(teeth[f], "numbering", "qa_limited:numbering_check")', new='            pass', t=[T_P112], note="tooth not limited"),
 # ---- CLI and report
 dict(id="C1", f=CLI, old='    if not (a.by or "").strip():\n        raise SystemExit("error: --confirm-renumbering needs --by', new='    if False:\n        raise SystemExit("error: --confirm-renumbering needs --by', t=[T_CLI], note="--by not required"),
 dict(id="C2", f=CLI, old='    if not a.scan:\n        raise SystemExit("error: --confirm-renumbering needs the scan', new='    if False:\n        raise SystemExit("error: --confirm-renumbering needs the scan', t=[T_CLI, T_C7, T_SUP], note="confirmation without --scan silently ignored"),
 dict(id="C3", f=CLI, old="        if old in out and out[old] != new:", new="        if False:", t=[T_CLI], note="a number named twice: last one wins"),
 dict(id="C4", f=CLI, old='"labels_sha256": PV.image_digest(labels),\n', new='"labels_sha256": PV.image_digest(new_labels),\n', t=[T_CLI], note="journal hashes the wrong map"),
 dict(id="C5", f=CLI, old='    if renumbering:\n        prov["inputs"]["renumbering"] = renumbering', new='    if False:\n        prov["inputs"]["renumbering"] = renumbering', t=[T_CLI], note="provenance without the renumbering"),
 dict(id="C6", f=CLI, old="        if DQ.blocked(dent2) or OQ.unconfirmed(ori2):", new="        if DQ.blocked(dent2):", t=[T_C7, T_SUP, T_CLI], note="C7: orientation not rechecked after a renumbering"),
 dict(id="C7", f=CLI, old="        if DQ.blocked(dent2) or OQ.unconfirmed(ori2):", new="        if False:", t=[T_C7, T_SUP, T_CLI], note="C7: renumbered map never rechecked"),
 dict(id="C8", f=DA, old='"{stem}_labels_scan_numbering.nii.gz", "{stem}_renumbering.json")', new='"{stem}_labels_scan_numbering.nii.gz")', t=[T_CLI, T_C7, T_SUP], note="journal survives a blocked rerun"),
 dict(id="C9", f=CLI, old='"confirmed_by": by, "role": role,', new='"confirmed_by": role, "role": role,', t=[T_CLI], note="journal names the role, not the doctor"),
 dict(id="R1", f=RE, old='    if ren:\n        H.append("<p>Номери зубів КПКТ змінено', new='    if False:\n        H.append("<p>Номери зубів КПКТ змінено', t=[T_CLI], note="report omits the confirmed changes"),
 dict(id="R2", f=RE, old='    if prop.get("changes"):\n        pairs = ", ".join(f"{int(o)} → {int(n)}"', new='    if prop.get("problems"):\n        pairs = ", ".join(f"{int(o)} → {int(n)}"', t=[T_CLI, T_E2], note="report shows the proposal only when it cannot apply"),
 dict(id="R3", f=RE, old='        if e.get("warnings"):\n            H.append(f"<p>Скан {i}: "', new='        if False:\n            H.append(f"<p>Скан {i}: "', t=[T_DOC], note="report omits the scan warnings"),
]
