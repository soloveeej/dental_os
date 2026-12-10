"""Mutants for the orientation check (task 49): copy the package, apply the edits, run test_orientation.py."""
import shutil, subprocess, sys
from pathlib import Path
SRC = Path("/home/claude/dental_os/packages/dental-ct")
WORK = Path(sys.argv[1])
O, PL, PR, CLI, REP, FU, LB = ("src/dentalct/qa/orientation.py", "src/dentalct/analysis/pipeline.py",
                               "src/dentalct/predict.py", "src/dentalct/cli.py", "src/dentalct/report.py",
                               "src/dentalct/fusion.py", "src/dentalct/labels.py")
MUT = {
 "never_unconfirmed": [(O, '    return (orientation or {}).get("status") not in ("consistent", "confirmed")\n', '    return False\n')],
 "no_record_passes": [(O, '    return (orientation or {}).get("status") not in ("consistent", "confirmed")\n',
                       '    return (orientation or {}).get("status", "consistent") not in ("consistent", "confirmed")\n')],
 "clinic_trusted": [(O, 'TRUSTED_KINDS = {"phantom": ', 'TRUSTED_KINDS = {"clinic": "x", "phantom": ')],
 "unvalidated_trusted": [(O, 'TRUSTED_KINDS = {"phantom": ', 'TRUSTED_KINDS = {"unvalidated": "x", "phantom": ')],
 "any_profile_verified": [(O, '    return bool(o.get("lr_header_verified")) and v.get("result") == "passed" and bool(v.get("record"))\n',
                           '    return profile is not None\n')],
 "record_not_needed": [(O, ' and v.get("result") == "passed" and bool(v.get("record"))\n', ' and v.get("result") == "passed"\n')],
 "verify_matches": [(O, '        if "verify" in (pm, pmod) or not pm or not pmod:\n            continue\n', '')],
 "si_ignored": [(O, '    for ax in ("si", "ap"):\n', '    for ax in ("ap",):\n')],
 "ap_ignored": [(O, '    for ax in ("si", "ap"):\n', '    for ax in ("si",):\n')],
 "not_enough_passes": [(O, '        elif flips[ax] is None:\n            problems.append(f"anatomy_not_enough:{ax}")\n', '')],
 "lr_anatomy_ignored": [(O, '    if flips["lr"] is True:\n        problems.append("anatomy_contradicts_header:lr")\n', '')],
 "any_volume": [(O, 'bool(wanted & (digests - {None}))', 'True')],
 "any_study": [(O, '(study_id is None or d.get("study_id") == study_id)', 'True')],
 "no_user_needed": [(O, '        bool((d.get("by") or {}).get("user")) and ', '        ')],
 "failure_passes": [(O, '        flips, failed = {"lr": None, "si": None, "ap": None}, type(exc).__name__\n',
                     '        flips, failed = {"lr": False, "si": False, "ap": False}, None\n')],
 "unsided_kept_sides": [(LB, '    for v, to in SIDED_CLASSES.items():\n        lut[v] = to\n', '')],
 "predict_not_unsided": [(PR, '        lbl = _unnumbered_image(lbl, unsided)\n', '        lbl = _unnumbered_image(lbl)\n')],
 "predict_ignores": [(PR, '    unsided = OQ.unconfirmed(ori)\n', '    unsided = False\n')],
 "predict_no_derived": [(PR, '        write_json(OQ.confirmation_path(out / f"{case_id}_image.nii.gz"),\n                   OQ.with_derived(conf, PV.image_digest(res.image), "predict"))\n',
                         '        pass\n')],
 "predict_colours_sided": [(PR, ' and not (unsided and L.sided_values([v]))]', ']')],
 "pipeline_ignores": [(PL, '    if DQ.blocked(dent) or OQ.unconfirmed(ori):\n', '    if DQ.blocked(dent):\n')],
 "sides_in_dentition": [(PL, '        dent = DQ.without_sides(dent)              # a quadrant\'s name is a side\n', '')],
 "cli_fuses": [(CLI, '    if (DQ.blocked(dent) or OQ.unconfirmed(ori)) and scans:\n', '    if DQ.blocked(dent) and scans:\n')],
 "fusion_ignores": [(FU, '    unsided = analysis is None and orientation is not None and OQ.unconfirmed(orientation)\n', '    unsided = False\n')],
 "meshes_unsided_open": [(CLI, '    if present & {*L.UNNUMBERED_TEETH, L.CANAL_UNSIDED}:\n', '    if False:\n')],
 "report_no_orientation": [(REP, '    if "orientation_unconfirmed" in why:\n', '    if False:\n')],
 "confirm_ignored": [(CLI, '    conf = OQ.read_confirmation(image_path) or OQ.read_confirmation(labels_path)\n', '    conf = None\n')],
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
           "python", "-m", "pytest", str(dst / "tests/test_orientation.py"), "-q", "-p", "no:cacheprovider", "-o",
           "addopts=", "-x"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd="/home/claude/dental_os")
    last = [l for l in (r.stdout + r.stderr).splitlines() if " passed" in l or " failed" in l or "error" in l.lower()][-1:]
    print(mid, "KILLED" if r.returncode == 1 else "SURVIVED" if r.returncode == 0 else f"rc={r.returncode}", last, flush=True)
    shutil.rmtree(dst)
