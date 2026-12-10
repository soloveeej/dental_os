"""Mutants for the fixes after the recheck (S-1..S-5, m-1..m-9, X7, M12): one exact change per mutant in a copy of
the package; the named tests run with -x -k; a failing run = killed.  Usage: python mut_r2.py WORKDIR [ids...]"""
import shutil, subprocess, sys
from pathlib import Path
SRC = Path("/home/claude/dental_os/packages/dental-ct")
WORK = Path(sys.argv[1])
S = "src/dentalct/"
O, PR, CLI, FU, DQ, VM, AN, DF, IDS, PV, PL = (S + "qa/orientation.py", S + "predict.py", S + "cli.py", S + "fusion.py",
                                              S + "qa/dentition.py", S + "volmeta.py", S + "anonymize.py",
                                              S + "deface.py", S + "ids.py", S + "provenance.py",
                                              S + "analysis/pipeline.py")
TD, TO, TA, TDF = "test_dentition", "test_orientation", "test_anonymize", "test_deface"
MUT = {
 # S-1: withdrawal and superseded maps
 "s1_no_withdraw": ([(CLI, '        if withdraw_numbers(labels_path, dent, ori, log=_log):', '        if False:')], TD, "renumbering_from"),
 "s1_meshes_kept": ([(PR, '    for m in gone:\n        m.unlink()\n', '')], TD, "renumbering_from"),
 "s1_superseded_ok": ([(CLI, '    if own_map and seg_info.get("superseded_by"):', '    if False:')], TD, "superseded"),
 # S-2, S-3: one study per command
 "s2_unnamed_map_ok": ([(CLI, '        if named is None and k > 0 and not study_id:', '        if False:')], TO, "bound_to_its_study"),
 "s2_other_study_map_ok": ([(CLI, '        if named is not None and named.study_id != sid.study_id:', '        if named is not None and named.study_id != sid.study_id and k == 0:')], TO, "bound_to_its_study"),
 "s2_phantom_any_map": ([(CLI, '    if phantom is not None and not (PV.image_digest(raw_labels) == phantom.get("labels_sha256") or',
                          '    if phantom is not None and False and not (PV.image_digest(raw_labels) == phantom.get("labels_sha256") or'),
                         (CLI, '        if phantom is not None and not (lab_sha == phantom.get("labels_sha256") or',
                          '        if phantom is not None and False and not (lab_sha == phantom.get("labels_sha256") or')], TO, "bound_to_its_study"),
 "s3_study_id_wins": ([(CLI, '        if named is not None and named.study_id != sid.study_id:', '        if named is not None and named.study_id != sid.study_id and not study_id:')], TO, "bound_to_its_study"),
 "s3_sidecar_ignored": ([(CLI, '        if meta is not None and meta.get("study_id") != sid.study_id:\n            raise SystemExit',
                          '        if False:\n            raise SystemExit')], TO, "bound_to_its_study"),
 # S-4: the age predict had
 "s4_analyze_any_age": ([(CLI, '    dent = seg_dent if seg_dent and own_map and same_age else \\', '    dent = seg_dent if seg_dent and own_map else \\')], TD, "arrives_after_predict"),
 "s4_meshes_any_age": ([(CLI, '    if own_map and same_age:', '    if own_map:')], TD, "arrives_after_predict"),
 # S-5: device trust
 "s5_sw_optional": ([(O, '_set(v.get("export_path")) and all(_set(m.get(k)) for k in ("manufacturer", "model", "software_versions"))',
                      '_set(v.get("export_path")) and all(_set(m.get(k)) for k in ("manufacturer", "model"))')], TO, "export_path_only"),
 "s5_no_profile_check": ([(O, '        if o.get("lr_header_verified") and not lr_verified(prof):', '        if False:')], TO, "export_path_only"),
 # m-1, m-2: the guard
 "m1_dirs_ok": ([(DF, '            problems.append(f"{rel}: a folder - the share holds the defaced files at its top level only")\n            continue',
                  '            continue')], TDF, "refuses_whatever"),
 "m2_policy_from_field": ([(DF, '    if not VALIDATION.startswith("V-07 passed"):', '    if False:')], TDF, "refuses_whatever or command_and_guard"),
 "m2_labels_from_any": ([(DF, '                f.get("labels_from") != "predict" or f.get("validation") != VALIDATION or \\',
                          '                f.get("validation") != VALIDATION or \\')], TDF, "refuses_whatever"),
 "m2_validation_any": ([(DF, '                f.get("labels_from") != "predict" or f.get("validation") != VALIDATION or \\',
                         '                f.get("labels_from") != "predict" or \\')], TDF, "refuses_whatever"),
 "m2_device_free": ([(DF, '            not all(_known(v, known) for v in dev.values()):',
                      '            not all(v is None or isinstance(v, str) for v in dev.values()):')], TDF, "refuses_whatever"),
 "m2_manifest_device_free": ([(DF, '            all(v == "" or _known(v, known) for v in (d["manufacturer"], d["model"])) and \\',
                               '            True and \\')], TDF, "refuses_whatever"),
 # m-3: re-exports
 "m3_no_uid_reuse": ([(AN, '                if same is not None:\n', '                if same is not None and False:\n')], TA, "re_export"),
 "m3_no_voxel_check": ([(AN, '                    if prev.is_file() and _voxels(sitk.ReadImage(str(prev))) != _voxels(_to_storage_type(img)):',
                         '                    if False:')], TA, "re_export"),
 # m-5, m-6, m-7
 "m5_out_in_place": ([(CLI, '    if out.resolve() in {Path(a.image).resolve().parent, Path(a.labels).resolve().parent}:', '    if False:')],
                     TDF, "only_predict_s_own"),
 "m6_no_devices": ([(PV, '    if devices_sha256:\n        out["configs"]["devices"] = devices_sha256\n', '')], TD, "withheld_quadrants"),
 "m7_no_mark": ([(FU, '        if withheld:\n            # the registration used every crown', '        if False:\n            # the registration used every crown')],
                TD, "withheld_quadrants"),
 # m3 (no_plane reason), m5 (ages), m7 (IDs)
 "mm3_no_plane_unnamed": ([(DQ, '          "no_plane": ("min_teeth_plane",)}', '          }')], TD, "reasons_name_only"),
 "mm5_decimal_years": ([(VM, '    if unit == "Y" and n < ADULT_YEARS and not n.is_integer():', '    if False:')], TA, "patient_characteristics"),
 "mm5_unreadable_silent": ([(VM, '        return "", [AGE_UNREADABLE]\n    n, unit', '        return "", []\n    n, unit')], TA, "patient_characteristics"),
 "mm7_digits_ok": ([(IDS, 'CLINIC = re.compile(r"^((?=[0-9]{0,7}[A-Z])[A-Z0-9]{8})_(cbct[0-9]*)$")', 'CLINIC = re.compile(r"^([A-Z0-9]{8})_(cbct[0-9]*)$")')],
                   "test_v0_fixes", "study_id"),
 # m-9: the statement, X7 and M12
 "m9_statement_sides": ([(O, '"the patient\'s orientation in this volume, on all three axes, is as its header gives it"',
                          '"the patient\'s left, right, up and front in this volume are as its header gives them"')], TO, "contradiction_found"),
 "x7_flags_kept": ([(PR, '    out = {k: v for k, v in info.items() if k not in ("present", "postprocess", "teeth", "pulp", "volumes_mm3")}',
                     '    out = {k: v for k, v in info.items() if k not in ("present", "teeth", "pulp", "volumes_mm3")}')], TD, "flags_stay_out"),
 "m12_meshes_unnumbered_ok": ([(CLI, '    if present & {*L.UNNUMBERED_TEETH, L.CANAL_UNSIDED}:\n        _log("error: a mask without tooth numbers or sides',
                                '    if False:\n        _log("error: a mask without tooth numbers or sides')], TD, "partly_numbered_map"),
}
names = sys.argv[2:] or list(MUT)
for mid in names:
    edits, tfile, kexpr = MUT[mid]
    dst = WORK / mid
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "docs"))
    for rel, old, new in edits:
        p = dst / rel
        s = p.read_text(encoding="utf-8")
        assert s.count(old) == 1, (mid, rel, s.count(old))
        p.write_text(s.replace(old, new), encoding="utf-8")
    cmd = ["uv", "run", "--project", "/home/claude/dental_os", "--no-sync", "env", f"PYTHONPATH={dst / 'src'}",
           "python", "-m", "pytest", str(dst / f"tests/{tfile}.py"), "-q", "-p", "no:cacheprovider", "-o",
           "addopts=", "-x", "-k", kexpr]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd="/home/claude/dental_os")
    out = r.stdout + r.stderr
    last = [l for l in out.splitlines() if " passed" in l or " failed" in l or "no tests ran" in l or " deselected" in l][-1:]
    print(mid, "KILLED" if r.returncode == 1 else "SURVIVED" if r.returncode == 0 else f"rc={r.returncode}", last, flush=True)
    shutil.rmtree(dst)
