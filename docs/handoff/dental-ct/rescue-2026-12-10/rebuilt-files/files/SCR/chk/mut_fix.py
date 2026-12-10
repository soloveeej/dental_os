"""Mutants for the review fixes of stage 5.0 part 2 (C4-C7, S1-S8, S11, S12, m3-m13) and the reviewer's survivors
M01-M25, against the current code: copy the package, apply one mutant, run the named tests with -k; a failing run =
killed.  Usage: python mut_fix.py WORKDIR [ids...]"""
import shutil, subprocess, sys
from pathlib import Path
SRC = Path("/home/claude/dental_os/packages/dental-ct")
WORK = Path(sys.argv[1])
S = "src/dentalct/"
O, PL, PR, CLI, REP, FU, DQ, VM, AN, DF = (S + "qa/orientation.py", S + "analysis/pipeline.py", S + "predict.py",
                                          S + "cli.py", S + "report.py", S + "fusion.py", S + "qa/dentition.py",
                                          S + "volmeta.py", S + "anonymize.py", S + "deface.py")
TD, TO, TA, TF = "test_dentition", "test_orientation", "test_anonymize", "test_fusion"
MUT = {
 # ---- the reviewer's survivors, adapted to the current code
 "M01": ([(PR, '        res.info["present"] = [int(v) for v in np.unique(arr) if v]\n',
           '        res.info["present"] = [int(v) for v in np.unique(sitk.GetArrayFromImage(res.labels)) if v]\n')],
         TD, "block_leaves"),
 "M02": ([(PL, '        "not_assessed": {k: list(why) for k in BLOCKED_OUTPUTS},\n',
           '        "not_assessed": {**{k: list(why) for k in BLOCKED_OUTPUTS}, **{f"teeth.{f}": list(why) for f in case.teeth}},\n')],
         TD, "block_leaves"),
 "M03": ([(REP, '    H += _airway_html((result.get("structures") or {}).get("airway"))\n    rows, n_na, _ = not_assessed_rows',
           '    H += _airway_html((result.get("structures") or {}).get("airway"))\n'
           '    H.append("<table><tr>" + "".join(f"<td class=\'n\'>{f}</td>" for f in sorted(case.teeth)) + "</tr></table>")\n'
           '    rows, n_na, _ = not_assessed_rows')], TD, "block_leaves"),
 "M04": ([(CLI, '                 + (" and sides" if r.get("unsided") else "") + f", no meshes -> {out}")\n            continue\n',
           '                 + (" and sides" if r.get("unsided") else "") + f", no meshes -> {out}")\n'
           '            if a.meshes:\n                import SimpleITK as sitk\n                from .mesh import export_meshes\n'
           '                export_meshes(sitk.ReadImage(r["labels"]), out / "meshes", sid.file_stem)\n            continue\n')],
         TD, "block_leaves"),
 "M05": ([(FU, '    withheld = {k.split(".", 1)[1] for k in (base.get("not_assessed") or {}) if k.startswith("teeth.")}',
           '    withheld = set()')], TD, "withheld_quadrants"),
 "M06": ([(PL, '    return bool(result) and (bool(result.get("blocked")) or DQ.blocked(qa.get("dentition"))\n'
                '                             or OQ.unconfirmed(qa.get("orientation")))',
           '    return bool(result) and (bool(result.get("blocked")) or DQ.blocked(qa.get("dentition")))')],
         TD, "reads_both"),
 "M08": ([(DQ, "GERM_POSITIONS = 7", "GERM_POSITIONS = 5")], TD, "molar_position"),
 "M13": ([(VM, '    elif source == "header_patient_age" and age.endswith("Y") and age_years(age) < ADULT_YEARS:',
           '    elif source == "header_patient_age" and age.endswith("Y") and age_years(age) < ADULT_YEARS - 1:')],
         TA, "patient_characteristics"),
 "M14": ([(PR, '    if conf is not None and OQ.holds_for(conf, input_sha, sid.study_id):', '    if conf is not None:')],
         TO, "unconfirmed_orientation_leaves"),
 "M25": ([(DQ, '            "unnumbered_objects": dict(sorted(unnumbered_objects.items()))}',
           '            "unnumbered_objects": dict(sorted(unnumbered_objects.items())), "classes": teeth}')],
         TD, "block_leaves"),
 # ---- C4: a phantom by its record, never a clinic volume as one
 "c4_any_record": ([(O, '    return d.get("schema_version") == PHANTOM_SCHEMA and bool(wanted & (have - {None}))',
                     '    return d.get("schema_version") == PHANTOM_SCHEMA')], TO, "verified_profile or trusted_by_its_record"),
 "c4_id_trusted": ([(O, '    if study_kind == "phantom" and (trust_phantom_id or phantom_holds(phantom_doc, volume_sha256, study_id)):',
                     '    if study_kind == "phantom":')], TO, "verified_profile or trusted_by_its_record"),
 "c4_public_trusted": ([(O, '    if study_kind == "phantom" and (trust_phantom_id or phantom_holds(phantom_doc, volume_sha256, study_id)):',
                         '    if study_kind == "public" or study_kind == "phantom" and (trust_phantom_id or phantom_holds(phantom_doc, volume_sha256, study_id)):')],
                       TO, "verified_profile"),
 "c4_no_refusal": ([(CLI, '        if CLINIC.match(strip_volume_name(strip_volume_ext(p.name))) or clinic_sidecar:',
                     '        if False:')], TO, "trusted_by_its_record"),
 "c4_sidecar_ignored": ([(CLI, '        if CLINIC.match(strip_volume_name(strip_volume_ext(p.name))) or clinic_sidecar:',
                          '        if CLINIC.match(strip_volume_name(strip_volume_ext(p.name))):')], TO, "trusted_by_its_record"),
 "c4_no_phantom_record": ([(CLI, '    write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,',
                            '    0 and write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,')],
                          TO, "trusted_by_its_record"),
 "c4_not_carried": ([(PR, '    if phantom is not None and OQ.phantom_holds(phantom, input_sha, sid.study_id):',
                      '    if False:')], TO, "trusted_by_its_record"),
 "c4_doctor_makes_phantom": ([(O, 'COVERED_BY_LOOKING = ("lr_no_device_profile", "lr_header_not_verified", ',
                               'COVERED_BY_LOOKING = ("lr_phantom_without_record", "lr_no_device_profile", "lr_header_not_verified", ')],
                             TO, "verified_profile"),
 # ---- S3-S5: grey image, acknowledgements, roles, export path
 "s3_labels_as_image": ([(O, '    f = check_label_orientation(lbl, image if image is not None else labels)',
                          '    f = check_label_orientation(lbl, labels)')], TO, "one_jaw"),
 "s3_no_null": ([(O, '        out["si"] = None                      # one jaw and no grey values: the enamel vote would read label values',
                  '        pass')], TO, "one_jaw"),
 "s4_covers_all": ([(O, '    acked = set(((doc or {}).get("acknowledges") or {}).get("contradictions") or [])\n',
                     '    return True\n')], TO, "covers_only or contradiction_found or verified_profile"),
 "s4_any_role": ([(O, '(d.get("by") or {}).get("role") in ROLES and', 'bool((d.get("by") or {}).get("role")) and')],
                 TO, "binds_to_the_volume"),
 "s4_ack_ignored": ([(CLI, '                          event_id=uuid.uuid4().hex, contradictions=a.acknowledge or ())',
                      '                          event_id=uuid.uuid4().hex)')], TO, "contradiction_found"),
 "s5_no_export_path": ([(O, ' and \\\n        bool(path) and path != "verify"', '')], TO, "export_path_only"),
 "s5_sw_ignored": ([(O, '        if sw == "verify" or (sw and sw != norm((device or {}).get("software_versions"))):\n            continue',
                     '        pass')], TO, "export_path_only"),
 # ---- S6: fuse() without records
 "s6_dent_assessed": ([(FU, '        dent = dentition                      # None: not checked - DQ.blocked(None) is a block',
                        '        dent = dentition or DQ.assess(labels, None, P)')], TO, "fusion_refuses_an_unconfirmed"),
 "s6_ori_optional": ([(FU, '    unsided = analysis is None and OQ.unconfirmed(orientation)',
                       '    unsided = analysis is None and orientation is not None and OQ.unconfirmed(orientation)')],
                     TO, "fusion_refuses_an_unconfirmed"),
 # ---- C5: meshes gated
 "c5_no_ori_gate": ([(CLI, '    if OQ.unconfirmed(ori):\n        _log("error: the orientation of this label map is not confirmed',
                      '    if False:\n        _log("error: the orientation of this label map is not confirmed')],
                    TO, "unconfirmed_orientation_leaves"),
 "c5_no_dent_gate": ([(CLI, '    if DQ.blocked(dent):\n        _log("error: rule 3.6 - a primary, mixed or undetermined dentition: no meshes',
                       '    if False:\n        _log("error: rule 3.6 - a primary, mixed or undetermined dentition: no meshes')],
                     TD, "analyze_alone_blocks"),
 "c5_gate_open": ([(CLI, '    if DQ.blocked(dentition) or OQ.unconfirmed(orientation):\n        return None\n', '')],
                  TO, "unconfirmed_orientation_leaves"),
 "s7_meshes_all": ([(CLI, '    withheld = set((dentition or {}).get("segments") or {})\n', '    withheld = set()\n')],
                   TD, "withheld_quadrants"),
 "s7_teeth_all": ([(PR, '        withheld = set(dent.get("segments") or {})\n', '        withheld = set()\n')],
                  TD, "withheld_quadrants"),
 # ---- C6: the configuration in force
 "c6_predict_default": ([(PR, '    P = load_params(config)\n    input_path = Path(input_path)', '    P = load_params()\n    input_path = Path(input_path)')],
                        TD, "configuration_in_force"),
 "c6_no_check": ([(PR, '    if not seg_info:\n        return\n    got', '    return\n    got')], TD, "configuration_in_force"),
 # ---- C7: renumbering checked first
 "c7_no_recheck": ([(CLI, '            if DQ.blocked(dent2) or OQ.unconfirmed(ori2):', '            if False:')], TD, "renumbering_from"),
 "c7_first_pass_kept": ([(CLI, '            fusion0 = fuse(labels, scans, Path(tmp), stem, analysis=None, per_tooth=False, log=held.append,',
                          '            fusion0 = fuse(labels, scans, out / "fusion", stem, analysis=None, per_tooth=False, log=held.append,')],
                        TD, "renumbering_from"),
 "c7_lines_shown": ([(CLI, '            fusion0 = fuse(labels, scans, Path(tmp), stem, analysis=None, per_tooth=False, log=held.append,',
                      '            fusion0 = fuse(labels, scans, Path(tmp), stem, analysis=None, per_tooth=False, log=_log,')],
                    TD, "renumbering_from"),
 # ---- S8: console lines wait
 "s8_shown": ([(PR, '        lbl, rep = postprocess_labels(lbl, res.image, log=hold)', '        lbl, rep = postprocess_labels(lbl, res.image, log=log)')],
              TD, "postprocessing_lines"),
 # ---- S1, S2, m3: the dentition check
 "s1_adult_clears": ([(DQ, 'ADULT_BLOCKING = ("check_failed", "no_teeth", "unnumbered_teeth")', 'ADULT_BLOCKING = ()')],
                     TD, "undetermined or check_that_fails"),
 "s2_unnumbered_ignored": ([(DQ, '        elif s.get("unnumbered_objects"):\n            undetermined.append("unnumbered_objects")\n', '')],
                           TD, "unnumbered_tooth_objects"),
 "s2_jaw_kept": ([(DQ, '        for jaw in s.get("unnumbered_objects") or {}:', '        for jaw in ():')], TD, "unnumbered_tooth_objects"),
 "m3_all_params": ([(DQ, '    names = [n for b in basis for n in BEHIND.get(b, ())]', '    names = list(PARAMETERS)')],
                   TD, "reasons_name_only"),
 # ---- m5, m8, m6, m9, m11
 "m5_strict_age": ([(VM, '    m = LOOSE_AGE.match(str(text or "").strip().upper())', '    m = AGE.match(str(text or "").strip().upper())')],
                   TA, "patient_characteristics"),
 "m5_dicom_ok": ([(CLI, '    if any(_looks_like_dicom(x) or x.suffix.lower() == ".dcm" for x in files):', '    if False:')],
                 TD, "anonymised_volumes_only"),
 "m8_outputs_as_studies": ([(CLI, '                        and not strip_volume_ext(p.name).endswith(OUTPUT_SUFFIXES))', ')')],
                           TD, "anonymised_volumes_only"),
 "m6_key_only": ([(REP, '    if is_blocked(result):          # also a result', '    if result.get("blocked"):          # also a result')],
                 TD, "checks_block_gets"),
 "m9_timestamp": ([(REP, '''         f"<div class='meta'>Воксель {_fmt(grid.get('spacing_mm', [0])[0], 2)} мм · межа "''',
                    '''         f"<div class='meta'>Сформовано 06.11.2026 10:00 · воксель {_fmt(grid.get('spacing_mm', [0])[0], 2)} мм · межа "''')],
                  TD, "checks_block_gets"),
 "m11_no_mark": ([(REP, '''font-size="11" fill="#333">{f}{"?" if f in unsure else ""}</text>''', '''font-size="11" fill="#333">{f}</text>''')],
                 TD, "adult_quadrants_are_not_exported"),
 # ---- S11: the anonymiser
 "s11_no_recount": ([(AN, '        _recount_days(private_rows + priv_rows, {r["anon_id"] for r in priv_rows}, dst, keep + manifest, log)\n', '')],
                    TA, "days_are_counted or never_overwrites"),
 "s11_new_tag_always": ([(AN, '                tag = next((r["tag"] for r in rows_of_id if r.get("sha256") == sha and r.get("tag")), None)',
                          '                tag = None')], TA, "never_overwrites or pairs_and_strips"),
 "s11_other_cases_only": ([(AN, '                rows_of_id = [r for r in private_rows + priv_rows if r["anon_id"] == anon]',
                            '                rows_of_id = [r for r in private_rows + priv_rows if r["anon_id"] == anon and r.get("case") != case.key]')],
                          TA, "never_overwrites"),
 # ---- _analyze reuses predict's record for its own map
 "reuse_blocked_only": ([(CLI, '    dent = seg_dent if seg_dent and labels_source == "model" else \\',
                          '    dent = seg_dent if seg_dent and DQ.blocked(seg_dent) and labels_source == "model" else \\')],
                        TO, "unconfirmed_orientation_leaves"),
 # ---- S12: the checkers themselves (a weaker checker must fail the checker's self-test)
 "s12_no_structural": ([("tests/test_dentition.py", '        if not NUMERIC_KEYS & set(keys) and float(obj).is_integer() and int(obj) in FDI_VALUES:',
                         '        if False:')], TD, "leak_checker"),
 "s12_side_names": ([("tests/test_orientation.py", '        out += [f"name {p.name}: {m.group(0)}" for m in SIDE_WORDS.finditer(p.name)]\n', '')],
                    TO, "side_checker"),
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
