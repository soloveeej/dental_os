"""Stage 2 mutants: an exact-once replacement in a copy of the package (src, configs, tools, tests); the named tests
must fail on it (canaries must pass).  The copy's src goes first on PYTHONPATH."""
import os, shutil, subprocess, sys, time
from pathlib import Path

PKG = Path("/home/claude/dental_os/packages/dental-ct")
OUT = Path(sys.argv[1])
ONLY = set(sys.argv[2:])
PY = "/home/claude/dental_os/.venv/bin/python"
T = "tests/test_audit_17_11.py"

M = [
 ("F1", "src/dentalct/fusion.py", '    if "deferred" in tags or reason:\n', '    if False:\n', [T + "::test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"]),
 ("F2", "src/dentalct/fusion.py", '    if units not in (None, "mm") or (scale is not None and not _is_one(scale)):\n', '    if False:\n', [T + "::test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"]),
 ("F3", "src/dentalct/fusion.py", '    if status in UNREVIEWED_STATUSES:\n        warnings.append(f"status:{status}")\n', '    if False:\n        warnings.append(f"status:{status}")\n', [T + "::test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"]),
 ("F4", "src/dentalct/fusion.py", '    out["inputs"] = {**(provenance.get("inputs") or {}), "intraoral_scans": list(scan_inputs or [])}\n', '    out["inputs"] = dict(provenance.get("inputs") or {})\n', [T + "::test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"]),
 ("F5", "src/dentalct/fusion.py", '(f" ({reason})" if isinstance(reason, str) and _CODE.match(reason) else "")', '(f" ({reason})" if isinstance(reason, str) else "")', [T + "::test_a_document_s_free_text_never_reaches_the_outputs"]),
 ("F6", "src/dentalct/fusion.py", '                          if isinstance(producer.get(k), str) and _CODE_LIKE.match(producer[k])} or None,', '                          if isinstance(producer.get(k), str)} or None,', [T + "::test_a_document_s_free_text_never_reaches_the_outputs"]),
 ("F7", "src/dentalct/fusion.py", '    if not docs:\n        entry["warnings"].append("no_document")\n', '    if False:\n        entry["warnings"].append("no_document")\n', [T + "::test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"]),
 ("R1", "src/dentalct/fusion.py", '        if len(src) > 1:  # numeric: two teeth\n', '        if False:  # numeric: two teeth\n', [T + "::test_e2_the_scan_s_wrong_number_changes_nothing_and_merging_is_refused"]),
 ("R2", "src/dentalct/fusion.py", '    stray = sorted((o, n) for o, n in confirmed.items() if proposal.get(o) != n)\n', '    stray = []\n', [T + "::test_e2_the_scan_s_wrong_number_changes_nothing_and_merging_is_refused"]),
 ("R3", "src/dentalct/fusion.py", '        if len(claims.get(old, [])) > 1:  # numeric: two scan crowns\n', '        if False:  # numeric: two scan crowns\n', ["tests/test_dentition.py::test_renumbering_from_the_scan_is_checked_before_anything_is_written"]),
 ("R4", "src/dentalct/cli.py", '    if scans and confirm:\n', '    if scans and (confirm or renumber):\n        from .fusion import proposed_renumbering\n', [T + "::test_a_confirmed_renumbering_is_applied_journalled_and_reported"]),
 ("R5", "src/dentalct/cli.py", '    if renumbering:\n        # the journal of the change', '    if False:\n        # the journal of the change', [T + "::test_a_confirmed_renumbering_is_applied_journalled_and_reported"]),
 ("R6", "src/dentalct/report.py", '    if ren:\n        H.append("<p>Номери зубів КПКТ змінено', '    if False:\n        H.append("<p>Номери зубів КПКТ змінено', [T + "::test_a_confirmed_renumbering_is_applied_journalled_and_reported"]),
 ("R7", "src/dentalct/cli.py", '    if not (a.by or "").strip():\n        raise SystemExit("error: --confirm-renumbering needs --by', '    if False:\n        raise SystemExit("error: --confirm-renumbering needs --by', [T + "::test_a_confirmed_renumbering_is_applied_journalled_and_reported"]),
 ("R8", "src/dentalct/report.py", '    if prop.get("changes"):\n        pairs = ", ".join(f"{int(o)} → {int(n)}"', '    if False:\n        pairs = ", ".join(f"{int(o)} → {int(n)}"', [T + "::test_e2_the_scan_s_wrong_number_changes_nothing_and_merging_is_refused"]),
 ("H1", "src/dentalct/fusion.py", 'possibly_mirrored=bool(copy <= given))', 'possibly_mirrored=bool(copy < 0))', [T + "::test_a_mirrored_scan_is_flagged_and_its_jaw_limited"]),
 ("H2", "src/dentalct/fusion.py", '    return {L.mirror_fdi(f): (np.asarray(V) * flip', '    return {f: (np.asarray(V) * flip', [T + "::test_a_mirrored_scan_is_flagged_and_its_jaw_limited"]),
 ("H3", "src/dentalct/fusion.py", '                qa += ["possibly_mirrored"]\n', '                pass\n', [T + "::test_a_mirrored_scan_is_flagged_and_its_jaw_limited"]),
 ("H4", "src/dentalct/fusion.py", '    flip = np.array([-1.0, 1.0, 1.0])', '    flip = np.array([1.0, 1.0, 1.0])', [T + "::test_a_mirrored_scan_is_flagged_and_its_jaw_limited"]),
 ("H5", "src/dentalct/report.py", '        if h.get("possibly_mirrored"):\n', '        if False:\n', [T + "::test_a_mirrored_scan_is_flagged_and_its_jaw_limited"]),
 ("B1", "src/dentalct/analysis/bone.py", '        if (margin_i is not None and not all(known[:margin_i])) or (margin_i is None and not all(known)):\n', '        if margin_i is None and not all(known):\n', [T + "::test_an_unknown_level_of_the_bone_profile_is_never_filled_from_a_neighbour"]),
 ("B2", "src/dentalct/analysis/bone.py", '        if sum(known) < 3:  # numeric: fewest profile samples\n            _side_not_assessed(res, P, "dependency:bone_thickness")\n            out[side] = res\n            continue\n', '        if sum(known) < 3:  # numeric: fewest profile samples\n            continue\n', [T + "::test_an_unknown_level_of_the_bone_profile_is_never_filled_from_a_neighbour"]),
 ("B3", "src/dentalct/analysis/bone.py", '"bone": True, "at_least": not rest.any(),', '"bone": True, "at_least": False,', [T + "::test_a_ray_that_ends_inside_bone_gives_at_least_its_length"]),
 ("B4", "src/dentalct/analysis/bone.py", '            entry = {"bone_present": None}\n            set_na(entry, "thickness_mm", "dependency:roots_at_level")\n        out[side] = entry\n', '            continue\n        out[side] = entry\n', [T + "::test_a_ray_that_ends_inside_bone_gives_at_least_its_length"]),
 ("B5", "src/dentalct/analysis/bone.py", '        v = list(prof[side])\n', '        v = list(prof[side])\n        _k = [i for i, x in enumerate(v) if x is not None]\n        v = [x if x is not None or not _k else v[min(_k, key=lambda k: abs(k - i))] for i, x in enumerate(v)]\n', [T + "::test_an_unknown_level_of_the_bone_profile_is_never_filled_from_a_neighbour"]),
 ("S1", "src/dentalct/analysis/structures.py", '            v = L.CANAL_RIGHT if L.side_of(f) == "right" else L.CANAL_LEFT\n            out[f] = relation_or_not_assessed(case, t, v, "canal")\n', '            v = L.CANAL_LEFT if L.side_of(f) == "right" else L.CANAL_RIGHT\n            out[f] = relation_or_not_assessed(case, t, v, "canal")\n', [T + "::test_a_lower_tooth_is_measured_to_the_canal_of_its_side"]),
 ("S2", "src/dentalct/analysis/structures.py", '    why = f"not_found:{STRUCTURE_LABEL[value]}" if case.dist_to([value]) is None else "dependency:crest"\n', '    why = "dependency:crest"\n', [T + "::test_a_canal_the_segmentation_did_not_find_leaves_its_teeth_not_assessed_and_flags_the_study"]),
 ("S3", "src/dentalct/analysis/findings.py", '            if why.startswith("not_found:"):\n', '            if why.startswith("never:"):\n', [T + "::test_a_canal_the_segmentation_did_not_find_leaves_its_teeth_not_assessed_and_flags_the_study"]),
 ("S4", "src/dentalct/analysis/structures.py", '    if value in L.CANALS and case.dist_to([L.CANAL_UNSIDED]) is not None:\n', '    if False:\n', [T + "::test_a_canal_without_a_side_stays_without_one_and_is_measured_limited"]),
 ("S5", "src/dentalct/analysis/structures.py", '                    set_limited(r, k, "dependency:canal_side")\n', '                    pass\n', [T + "::test_a_canal_without_a_side_stays_without_one_and_is_measured_limited"]),
 ("S6", "src/dentalct/analysis/structures.py", '        return r\n    if value in L.CANALS', '        return None if value == L.CANAL_RIGHT else r\n    if value in L.CANALS', [T + "::test_a_lower_tooth_is_measured_to_the_canal_of_its_side"]),
 ("N1", "src/dentalct/analysis/pipeline.py", '            set_limited(teeth[f], "numbering", "qa_limited:numbering_check")\n', '            pass\n', [T + "::test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner"]),
 ("N2", "src/dentalct/analysis/pipeline.py", '            lim["numbering"] = list(t["limited"]["numbering"])\n', '            pass\n', [T + "::test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner"]),
 ("N3", "src/dentalct/analysis/findings.py", '    if checks:\n        from ..postprocess import numbering_check_text\n', '    if False:\n        from ..postprocess import numbering_check_text\n', [T + "::test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner"]),
 ("N4", "src/dentalct/analysis/pipeline.py", '    checks = numbering_checks(case.lbl, image)\n', '    checks = []\n', [T + "::test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner"]),
 ("P1", "src/dentalct/postprocess.py", '    if x0 is None:\n        return lbl, {"canal_split_midline_x": None', '    if False:\n        return lbl, {"canal_split_midline_x": None', [T + "::test_a_canal_without_a_side_stays_without_one_and_is_measured_limited"]),
 ("C1", "src/dentalct/fusion.py", '    """The scan reflected left-right (x -> -x;', '    """The scan reflected left to right (x -> -x;', [T + "::test_a_document_s_free_text_never_reaches_the_outputs"]),
]

def run():
    res = []
    for mid, f, a, b, tests in M:
        if ONLY and mid not in ONLY:
            continue
        d = OUT / mid
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        for k in ("src", "configs", "tools", "tests", "docs", "scripts", "README.md", "pyproject.toml"):
            src = PKG / k
            if src.is_dir():
                shutil.copytree(src, d / k, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
            else:
                shutil.copy2(src, d / k)
        p = d / f
        s = p.read_text(encoding="utf-8")
        if s.count(a) != 1:
            res.append((mid, f"NOT APPLIED ({s.count(a)})"))
            shutil.rmtree(d)
            continue
        p.write_text(s.replace(a, b), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"))
        t0 = time.time()
        r = subprocess.run([PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore",
                            *[str(d / t) for t in tests]], capture_output=True, text=True, cwd=d, env=env)
        canary = mid.startswith("C")
        failed = r.returncode != 0
        v = ("canary passed" if not failed else "CANARY FAILED") if canary else ("killed" if failed else "SURVIVED")
        res.append((mid, f"{v} ({time.time() - t0:.0f} s)"))
        print(mid, res[-1][1], flush=True)
        shutil.rmtree(d)
    print("summary:", sum("killed" in v for _, v in res), "killed of", sum(not m.startswith("C") for m, _ in res),
          "| canaries", sum("canary passed" in v for _, v in res))

run()
