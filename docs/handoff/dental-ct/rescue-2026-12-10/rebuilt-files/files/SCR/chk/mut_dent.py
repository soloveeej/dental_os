"""Mutants for the dentition block (task 48): copy the package, apply the edits, run test_dentition.py (never the repo)."""
import shutil, subprocess, sys
from pathlib import Path
SRC = Path("/home/claude/dental_os/packages/dental-ct")
WORK = Path(sys.argv[1])
Q, PL, PR, CLI, REP, FU, LB = ("src/dentalct/qa/dentition.py", "src/dentalct/analysis/pipeline.py",
                               "src/dentalct/predict.py", "src/dentalct/cli.py", "src/dentalct/report.py",
                               "src/dentalct/fusion.py", "src/dentalct/labels.py")
MUT = {
 "never_blocked": [(Q, '    return not dentition or bool(dentition.get("blocked", True))\n', '    return False\n')],
 "no_record_clears": [(Q, '    return not dentition or bool(dentition.get("blocked", True))\n',
                       '    return bool((dentition or {}).get("blocked", False))\n')],
 "age_ignored": [(Q, '    if years is not None and years < P["dentition_adult_age_years"]:\n',
                  '    if False:\n')],
 "age_le": [(Q, '    if years is not None and years < P["dentition_adult_age_years"]:\n',
             '    if years is not None and years <= P["dentition_adult_age_years"] - 1:\n')],
 "unknown_age_lets_mixed": [(Q, '        blocked = kind in TYPES_BLOCKED\n', '        blocked = kind == "primary"\n')],
 "undetermined_passes": [(Q, '    TYPES_BLOCKED = ("primary", "mixed", "unknown")\n', '    TYPES_BLOCKED = ("primary", "mixed")\n')],
 "no_germs": [(Q, '                            and tip is not None and tip < -depth})\n',
               '                            and tip is not None and tip < -depth - 100})\n')],
 "germs_any_position": [(Q, 'and L.position(f) <= GERM_POSITIONS\n', 'and L.position(f) <= 8\n')],
 "extra_ge": [(Q, 'if n > POSITIONS),', 'if n > POSITIONS + 1),')],
 "check_failure_clears": [(Q, '        s, failed = {"error": type(exc).__name__}, True\n',
                           '        s, failed = {"objects": 1, "jaws_without_plane": [], "unnumbered_teeth": False}, False\n')],
 "no_borrow": [(Q, '        fr = frame_for(frames, f)                         # a jaw with too few teeth takes the opposing plane\n',
                '        fr = frames.get(L.jaw_of(f))\n')],
 "adult_no_segments": [(Q, '            segments[seg] = ["no_class:primary_tooth", *[r for n in PARAMETERS for r in P.pending(n)]]\n',
                        '            pass\n')],
 "pipeline_ignores_block": [(PL, '    if DQ.blocked(dent):\n        log(f"[analyze] {sid.study_id}: rule 3.6', '    if False:\n        log(f"[analyze] {sid.study_id}: rule 3.6')],
 "planner_ignores_block": [(PL, '    if is_blocked(result):\n', '    if False:\n')],
 "planner_keeps_withheld": [(PL, '            withheld[f"teeth.{f}"] = list(t["not_assessed"]["numbering"])   # its number may be a primary tooth\'s\n            continue\n',
                             '            withheld[f"teeth.{f}"] = list(t["not_assessed"]["numbering"])   # its number may be a primary tooth\'s\n')],
 "predict_numbered_mask": [(PR, '        lbl = _unnumbered_image(lbl)\n', '')],
 "predict_keeps_info": [(PR, '        res.info = _without_numbers(res.info)\n', '')],
 "predict_full_colours": [(PR, '        colours = [v for v in colours if not L.numbered_values([v])]\n', '')],
 "pulp_kept": [(LB, '        if PULP_OFFSET + f < 256:\n            lut[PULP_OFFSET + f] = to\n', '')],
 "cli_fuses_anyway": [(CLI, '    if DQ.blocked(dent) and scans:\n', '    if False:\n')],
 "fusion_ignores_block": [(FU, '    if (analysis is not None and is_blocked(analysis)) or DQ.blocked(dent):\n', '    if False:\n')],
 "run_meshes_anyway": [(CLI, '    if a.meshes and r["blocked"]:\n', '    if False:\n')],
 "meshes_command_open": [(CLI, '    if DQ.blocked(DQ.assess(labels, age)):\n', '    if False:\n')],
 "report_full_under_block": [(REP, '    if result.get("blocked"):\n        return blocked_report(', '    if False:\n        return blocked_report(')],
 "seg_dent_ignored": [(CLI, '    dent = seg_dent if seg_dent and DQ.blocked(seg_dent) and labels_source == "model" else \\\n        DQ.assess(labels, patient.get("age"), P, age_source="sidecar" if patient.get("age") else None)\n',
                       '    dent = DQ.assess(labels, None, P)\n')],
 "sidecar_age_unused": [(CLI, '    patient = (meta or {}).get("patient") or {}\n', '    patient = {}\n')],
}
names = sys.argv[2:] or list(MUT)
for mid in names:
    dst = WORK / mid
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "docs"))
    for rel, old, new in MUT[mid]:
        p = dst / rel
        s = p.read_text(encoding="utf-8")
        assert s.count(old) == 1, (mid, rel, s.count(old))
        p.write_text(s.replace(old, new), encoding="utf-8")
    cmd = ["uv", "run", "--project", "/home/claude/dental_os", "--no-sync", "env", f"PYTHONPATH={dst / 'src'}",
           "python", "-m", "pytest", str(dst / "tests/test_dentition.py"), "-q", "-p", "no:cacheprovider", "-o",
           "addopts=", "-x"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd="/home/claude/dental_os")
    last = [l for l in (r.stdout + r.stderr).splitlines() if " passed" in l or " failed" in l or "error" in l.lower()][-1:]
    print(mid, "KILLED" if r.returncode == 1 else "SURVIVED" if r.returncode == 0 else f"rc={r.returncode}", last, flush=True)
    shutil.rmtree(dst)
