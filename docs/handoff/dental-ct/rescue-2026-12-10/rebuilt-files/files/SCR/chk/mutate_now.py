"""Mutation run of the stage-5.0 safeguards against the CURRENT package (the review's mutants adapted to the
fixed code, plus mutants for the review fixes).  Each mutant: a fresh copy of the snapshot, exact edits, the
copy's src first on PYTHONPATH, pytest -x on the copy's tests.  Never edits the repository.

usage: python mutate_now.py <snapshot dir> <work dir> [--check] [ids... | all]
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

CLEAN = Path(sys.argv[1])
WORK = Path(sys.argv[2])
CHECK = "--check" in sys.argv
IDS = [a for a in sys.argv[3:] if a != "--check"]
REPO = Path("/home/claude/dental_os")
A = "src/dentalct/analysis/"
V = "tests/test_v0_fixes.py"
TA = "tests/test_analysis.py"
TF = "tests/test_fusion.py"
TR = "tests/test_report.py"
VT = [V, TA]

MUTANTS = {
    # ------------------------------------------------ the review's mutants that survived (S5, S6)
    "M06_tad_verdict": ("structures.tad_sites: suitability given while pending",
        [(A + "structures.py",
          '            set_verdict(res, "suitability", P, ("tad_min_space_mm", "tad_borderline_mm", "tad_suitability_levels_mm"),\n'
          '                        verdict)\n',
          '            set_verdict(res, "suitability", P, ("tad_min_space_mm", "tad_borderline_mm", "tad_suitability_levels_mm"),\n'
          '                        verdict)\n'
          '            res["suitability"] = verdict\n')], VT),
    "M09_bone_loss_verdict": ("teeth.measure_tooth: short_root / bone_loss given while pending",
        [(A + "teeth.py",
          '            set_verdict(out, "bone_loss", P, ("bone_loss_flag_mm",), c2c > P["bone_loss_flag_mm"])\n',
          '            set_verdict(out, "bone_loss", P, ("bone_loss_flag_mm",), c2c > P["bone_loss_flag_mm"])\n'
          '            out["bone_loss"] = c2c > P["bone_loss_flag_mm"]\n'
          '            out["short_root"] = bool(ratio and ratio > P["short_root_ratio"])\n')], VT),
    "M11_require_no_labels_hash": ("provenance.require: labels_sha256 not checked",
        [("src/dentalct/provenance.py", '    for k in ("image_sha256", "labels_sha256"):\n',
          '    for k in ("image_sha256",):\n')], [V]),
    "M12_require_no_model_hash": ("provenance.require: model sha256 not checked for a model's label map",
        [("src/dentalct/provenance.py",
          '    if prov.get("labels_source") in ("model", "edited_after_model") and not (prov.get("model") or {}).get("sha256"):\n'
          '        missing.append("provenance.model.sha256")\n', '')], [V]),
    "M14_apex_half_voxel": ("structures.relation_to: apex - half a voxel (v0), resolution check kept",
        [(A + "structures.py",
          '    distance(out, "apex_distance_mm", float(case.sample(dist, np.array(t["apex"])[None], order=1)[0]),\n',
          '    distance(out, "apex_distance_mm", float(case.sample(dist, np.array(t["apex"])[None], order=1)[0])\n'
          '             - float(case.spacing_zyx.mean()) / 2,\n')], VT),
    "M15_tad_subtract": ("structures.tad_sites: - 1 voxel (v0), resolution check kept",
        [(A + "structures.py",
          'res["inter_radicular_mm"][key] = distance(level, "v", float(dist.min()), case.res, contact=True, nd=1)',
          'res["inter_radicular_mm"][key] = distance(level, "v", float(dist.min()) - float(case.spacing_zyx.mean()), '
          'case.res, contact=True, nd=1)')], VT),
    "M16_contact_gap_subtract": ("bone.interdental: crown contact gap - 1 voxel (v0), resolution check kept",
        [(A + "bone.py",
          '    gap = distance(res, "contact_gap_mm", float(d[j]), case.res)\n',
          '    gap = distance(res, "contact_gap_mm", float(d[j]) - float(case.spacing_zyx.mean()), case.res)\n')], VT),
    "M18_pell_gregory_est_cej": ("structures.eruption_status: Pell-Gregory B/C from an estimated CEJ of 7 (v0)",
        [(A + "structures.py",
          '                cej7_ok = bool(t7.get("cej")) and not t7.get("_cej_estimated")\n',
          '                cej7_ok = bool(t7.get("cej"))\n')], VT),
    "M19_periapical_clinical": ("pipeline: periapical sign computed in clinical mode",
        [(A + "pipeline.py",
          '        if mode == "research" and (t.get("tip_to_occlusal_plane_mm") or 0) > -P["below_plane_skip_mm"]:\n',
          '        if (t.get("tip_to_occlusal_plane_mm") or 0) > -P["below_plane_skip_mm"]:\n')], VT),
    "M20_periapical_flag_clinical": ("findings.collect_flags: periapical flag in clinical mode",
        [(A + "findings.py",
          '        if research and t.get("periapical") is not None:\n',
          '        if t.get("periapical") is not None:\n')], VT),
    "M22_scale_bar_removed": ("report.tooth_section_png: no 5 mm scale bar in the image",
        [("src/dentalct/report.py",
          '    ax.plot([x0, x0 + SCALE_BAR_MM], [y0, y0], color="white", lw=2.0, solid_capstyle="butt")\n'
          '    ax.text(x0 + SCALE_BAR_MM / 2, y0 + 0.4, f"{SCALE_BAR_MM:.0f} мм", color="white", fontsize=6, ha="center")\n',
          '')], [V, TR]),
    "M23_side_title_removed": ("report.tooth_section_png: no patient side in the image title",
        [("src/dentalct/report.py",
          "    ax.set_title(f\"{t['fdi']} · {patient_side(t['fdi'])}\", fontsize=7, color=SIDE_COLOUR[L.side_of(t['fdi'])])\n",
          "    ax.set_title(f\"{t['fdi']}\", fontsize=7, color=SIDE_COLOUR[L.side_of(t['fdi'])])\n")], [V, TR]),
    "M25_magic_0_5": ("numbers: thin-bone 0.5 mm back as a literal",
        [(A + "bone.py", '            if x is not None and x < P["thin_bone_flag_mm"]:\n',
          '            if x is not None and x < 0.5:\n')], [V]),
    "M26_magic_margin_literal": ("numbers: envelope margin 0.5 mm back as a literal",
        [(A + "bone.py", '                out[side][name] = round(max(0.0, entry["thickness_mm"] - margin), 2)\n',
          '                out[side][name] = round(max(0.0, entry["thickness_mm"] - 0.5), 2)\n')], [V]),
    "M27_magic_int": ("numbers: an integer threshold (TAD judged only with >= 2 measured levels)",
        [(A + "structures.py", '        if measured or undetermined:\n',
          '        if len(measured) >= 2 or undetermined:\n')], [V]),
    "M33_below_plane_bone": ("pipeline: bone measured for teeth deep below the plane (protective skip off)",
        [(A + "pipeline.py",
          '        if (t.get("tip_to_occlusal_plane_mm") or 0.0) < -P["below_plane_skip_mm"]:\n',
          '        if False:\n')], VT),
    "M37_report_na_section": ("report: not-assessed rows dropped, count kept",
        [("src/dentalct/report.py",
          '    for what, why, where in rows:\n',
          '    for what, why, where in rows[:1]:\n')], [V, TR]),
    "M39_review_status_dropped": ("pipeline: review status dropped from the result",
        [(A + "pipeline.py", '        "review": {"status": "auto_unreviewed"},\n', '')], VT),
    # ------------------------------------------------ the review fixes (C, S, m)
    "N01_C1_raw_profile_in_json": ("bone.analyse_bone: the raw thickness profile written to the JSON (C1)",
        [(A + "bone.py", '    out["_profile"] = prof ', '    out["profile"] = prof ')], VT),
    "N02_C4_sinus_height_raw": ("structures.implant_sites: sinus floor depth without the resolution limit (C4)",
        [(A + "structures.py",
          '                            distance(entry, "crest_to_sinus_floor_mm", float(depth[into[0]]), case.res,\n'
          '                                     contact=True, nd=1)\n',
          '                            entry["crest_to_sinus_floor_mm"] = round(float(depth[into[0]]), 1)\n')], VT),
    "N19_S4_canal_min_distance": ("structures.implant_sites: crest-to-canal as the smallest distance on the column (S4)",
        [(A + "structures.py",
          '                            distance(entry, "crest_to_canal_mm", float(depth[reach[0]]), case.res, contact=True,\n',
          '                            distance(entry, "crest_to_canal_mm", float(np.min(dc[: max(1, end_bone)])), case.res,'
          ' contact=True,\n')], VT),
    "N03_C5_pulp_clinical": ("pipeline: pulp visibility computed in clinical mode (C5)",
        [(A + "pipeline.py", 'FD.pulp_info(case, t, research=mode == "research")', 'FD.pulp_info(case, t, research=True)')],
        VT),
    "N04_C6_protective_off": ("params: a protective parameter may be switched off (C6)",
        [("src/dentalct/params.py",
          '    if rec.get("kind") == "protective" and any(x <= 0 for x in _numbers(rec.get("value"))):\n',
          '    if False:\n')], [V]),
    "N05_C6_pending_value": ("params: a pending value may differ from its start value (C6)",
        [("src/dentalct/params.py",
          '        if "start_value" in rec and rec.get("value") != rec.get("start_value"):\n',
          '        if False:\n')], [V]),
    "N06_C6_kind_binding": ("params: the protective kind is not bound to the name (C6)",
        [("src/dentalct/params.py",
          '    if name in PROTECTIVE and rec.get("kind") != "protective":\n', '    if False:\n')], [V]),
    "N07_S1_date": ("params: an unquoted approval date stays a date object (S1)",
        [("src/dentalct/params.py", '    if isinstance(v, (dt.date, dt.datetime)):\n        return v.isoformat()[:10]\n',
          '    if isinstance(v, (dt.date, dt.datetime)):\n        return v\n')], [V]),
    "N08_S2_native_unknown": ("status.distance: no limitation when the native voxel is unknown (S2)",
        [(A + "status.py", '    if not res.native_known:\n        set_limited(obj, key, "dependency:native_voxel")\n', '')],
        [V]),
    "N09_S3_undetermined_none": ("teeth.root_proximity: an undetermined distance becomes 'none' (S3)",
        [(A + "teeth.py", '    level = None if v is None else "critical"', '    level = "none" if v is None else "critical"')],
        VT),
    "N10_S7_borrowed_frame": ("teeth.measure_tooth: a borrowed plane limits nothing (S7)",
        [(A + "teeth.py", '    if borrowed:\n', '    if False:\n')], VT),
    "N11_S10_grey_values": ("teeth.measure_tooth: grey values of the CEJ search in the output (S10)",
        [(A + "teeth.py", '                  "_grey": {k: cej[k]', '                  "grey": {k: cej[k]')], VT),
    "N12_m7_research_planner": ("cli: planner file written in research mode for a clinic study (m7)",
        [("src/dentalct/cli.py", '    planner_ok = not (mode == "research" and sid.kind == "clinic")\n',
          '    planner_ok = True\n')], [V]),
    "N13_C2_digest_unrounded": ("provenance.image_digest: geometry not rounded (C2)",
        [("src/dentalct/provenance.py",
          '        h.update((np.asarray(v, dtype=np.float64).round(GEOMETRY_DECIMALS) + 0.0).tobytes())\n',
          '        h.update(np.asarray(v, dtype=np.float64).tobytes())\n')], [V]),
    "N14_m13_pub_pseudonym": ("ids: an open-dataset ID may look like a clinic pseudonym (m13)",
        [("src/dentalct/ids.py", '        if re.match(r"^[A-Z0-9]{8}(_cbct[0-9]*)?$", m.group(2)):\n', '        if False:\n')],
        [V]),
    "N15_m10_clinical_na": ("pipeline: clinical mode does not say the experimental signs are not assessed (m10)",
        [(A + "pipeline.py",
          '        result["not_assessed"] = {"periapical_lucency": ["research_only"], "pulp_visibility": ["research_only"]}\n',
          '        pass\n')], VT),
    "N16_m14_root_filling": ("findings.root_filling: not limited by an estimated CEJ (m14)",
        [(A + "findings.py", '        set_limited(out, "kind", "cej_not_found")\n', '        pass\n')], VT),
    "N17_m17_envelope_enabled": ("bone.envelope: verdict enabled while awaiting review (m17)",
        [(A + "bone.py", '    why = P.pending("envelope_margin_mm") or ([] if reviewed else ["awaiting_review"])\n',
          '    why = P.pending("envelope_margin_mm")\n')], VT),
    "N18_M08_papilla_verdict": ("bone.interdental: papilla risk given while pending (M08, new parameter names)",
        [(A + "bone.py",
          '        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), risk)\n',
          '        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), risk)\n'
          '        res["papilla_risk"] = risk\n')], VT),
    # ------------------------------------------------ the review's mutants that were killed (regression check)
    "M01_root_prox_v0": ("teeth.root_proximity: v0 minus one voxel, clipped to 0, no resolution check",
        [(A + "teeth.py",
          '    v = distance(out, "min_root_distance_mm", float(d[j]), case.res, contact=True)\n',
          '    out["min_root_distance_mm"] = round(max(0.0, float(d[j]) - float(case.spacing_zyx.mean())), 2)\n'
          '    v = out["min_root_distance_mm"]\n')], VT),
    "M02_root_prox_subtract": ("teeth.root_proximity: minus one voxel, resolution check kept",
        [(A + "teeth.py",
          'distance(out, "min_root_distance_mm", float(d[j]), case.res, contact=True)',
          'distance(out, "min_root_distance_mm", float(d[j]) - float(case.spacing_zyx.mean()), case.res, contact=True)')],
        VT),
    "M03_thickness_no_res_check": ("bone.thickness_at: no resolution check",
        [(A + "bone.py", '            distance(entry, "thickness_mm", worst["thickness_mm"], case.res)\n',
          '            entry["thickness_mm"] = worst["thickness_mm"]\n')], VT),
    "M04_verdict_always": ("status.set_verdict: verdict value given while pending",
        [(A + "status.py", '    obj[key] = value if v["status"] == "enabled" else None\n', '    obj[key] = value\n')], VT),
    "M05_airway_verdict": ("structures.airway: small_mcsa regardless of the verdict",
        [(A + "structures.py",
          '    set_verdict(res, "small_mcsa", P, ("airway_mcsa_flag_mm2",), res["min_area_mm2"] < P["airway_mcsa_flag_mm2"])\n',
          '    set_verdict(res, "small_mcsa", P, ("airway_mcsa_flag_mm2",), res["min_area_mm2"] < P["airway_mcsa_flag_mm2"])\n'
          '    res["small_mcsa"] = res["min_area_mm2"] < P["airway_mcsa_flag_mm2"]\n')], VT),
    "M07_implant_verdict": ("structures.implant_sites: limited_by / available length while pending",
        [(A + "structures.py", '                entry["limited_by"] = limit_what if given else None\n',
          '                entry["limited_by"] = limit_what\n')], VT),
    "M10_planner_no_require": ("planner_export: both require calls removed",
        [(A + "pipeline.py", '    PV.require(result, "analysis result")\n', ''),
         (A + "pipeline.py", '    PV.require(out, "planner export")\n', '')], [V]),
    "M13_canal_v0": ("structures.relation_to: v0 minus one voxel, clipped to 0",
        [(A + "structures.py",
          '    v = distance(out, "min_root_distance_mm", float(d_root[j]), case.res, contact=True)\n',
          '    out["min_root_distance_mm"] = round(max(0.0, float(d_root[j]) - float(case.spacing_zyx.mean())), 2)\n'
          '    v = out["min_root_distance_mm"]\n')], VT),
    "M17_cej_measures": ("teeth.measure_tooth: measurements kept from an estimated CEJ",
        [(A + "teeth.py", '        for key in FROM_CEJ:\n            set_na(out, key, *out["cej"]["reasons"])\n',
          '        pass\n')], VT),
    "M21_envelope_pending": ("bone.envelope: computed while the margin is pending",
        [(A + "bone.py", '    why = P.pending("envelope_margin_mm") or ([] if reviewed else ["awaiting_review"])\n',
          '    why = []\n')], VT),
    "M24_magic_0_7": ("numbers: a new 0.7 mm threshold",
        [(A + "bone.py", '            if x is not None and x < P["thin_bone_flag_mm"]:\n',
          '            if x is not None and x < 0.7:\n')], [V]),
    "M28_boundary_never_estimated": ("fusion.cbct_teeth: boundary never marked estimated",
        [("src/dentalct/fusion.py", 'boundary_estimated=cej_method != "enamel",', 'boundary_estimated=False,')], [TF]),
    "M29_dehiscence_est_cej": ("bone.dehiscence_fenestration: margin from an estimated CEJ",
        [(A + "bone.py",
          '        if cej_estimated:\n'
          '            for key in ("margin_below_cej_mm", "dehiscence", "fenestrations"):\n'
          '                set_na(res, key, "cej_not_found")\n'
          '            out[side] = res\n'
          '            continue\n', '')], VT),
    "M30_res_reason_dropped": ("status.resolution: no param_pending:resolution_limit_mm",
        [(A + "status.py", '                      tuple(["below_resolution"] + P.pending("resolution_limit_mm")))\n',
          '                      tuple(["below_resolution"]))\n')], [V]),
    "M31_res_floor_dropped": ("status.resolution: no 0.6 mm floor",
        [(A + "status.py", '    cand = {"voxels": float(v["voxels"]) * vox, "floor": float(v["floor_mm"])}\n',
          '    cand = {"voxels": float(v["voxels"]) * vox}\n')], [V]),
    "M32_res_native_ignored": ("status.resolution: native voxel ignored",
        [(A + "status.py", '    vox = max(float(analysis_voxel_mm), float(native_voxel_mm or 0.0))\n',
          '    vox = float(analysis_voxel_mm)\n')], [V]),
    "M34_planner_no_ruo": ("planner_export: no Research use only marker",
        [(A + "pipeline.py",
          '    if result.get("research_use_only"):\n        out["research_use_only"] = result["research_use_only"]\n',
          '')], [V]),
    "M35_check_config_reads": ("check_config: names the code reads but the YAML lacks not reported",
        [("src/dentalct/params.py",
          '            if n not in P:\n'
          '                errors.append(f"code reads \'{n}\' ({\', \'.join(where[:3])}) but thresholds.yaml has no such parameter")\n',
          '            pass\n')], [V]),
    "M36_study_id_v0": ("ids.StudyId.file_stem: back to the patient ID",
        [("src/dentalct/ids.py",
          '        if self.kind in ("clinic", "unvalidated"):\n            return self.study_id\n',
          '        if self.kind == "clinic":\n            return self.patient_pseudo_id\n'
          '        if self.kind == "unvalidated":\n            return self.study_id\n')], [V]),
    "M38_no_pulp_clinical": ("findings.collect_flags: no_pulp flag in clinical mode",
        [(A + "findings.py",
          '        if research and pulp is not None and not pulp.get("detected") and not filled:\n',
          '        if pulp is not None and not pulp.get("detected") and not filled:\n')], VT),
}


def apply(dst: Path, edits):
    for rel, old, new in edits:
        p = dst / rel
        s = p.read_text(encoding="utf-8")
        n = s.count(old)
        if n != 1:
            raise ValueError(f"{rel}: the text to replace occurs {n} times")
        p.write_text(s.replace(old, new), encoding="utf-8")


def run(mid: str):
    desc, edits, args = MUTANTS[mid]
    dst = WORK / mid
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(CLEAN, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".ruff_cache", "docs"))
    try:
        apply(dst, edits)
    except ValueError as exc:
        print(f"{mid}\tNOT-APPLIED\t{exc}", flush=True)
        shutil.rmtree(dst)
        return
    if CHECK:
        print(f"{mid}\tapplies", flush=True)
        shutil.rmtree(dst)
        return
    env_cmd = ["uv", "run", "--project", str(REPO), "--no-sync", "env", f"PYTHONPATH={dst / 'src'}"]
    mod = edits[0][0].replace("src/", "").replace("/", ".").removesuffix(".py")
    who = subprocess.run(env_cmd + ["python", "-c", f"import {mod} as m; print(m.__file__)"],
                         capture_output=True, text=True, cwd=REPO).stdout.strip()
    if not who.startswith(str(dst)):
        print(f"{mid}\tERROR\t{mod} imported from {who!r}", flush=True)
        return
    targs = [str(dst / a) for a in args]
    t0 = time.time()
    r = subprocess.run(env_cmd + ["python", "-m", "pytest", *targs, "-q", "-p", "no:cacheprovider", "-x",
                                  "--no-header", "-W", "ignore::DeprecationWarning"],
                       capture_output=True, text=True, cwd=REPO)
    dt = time.time() - t0
    out = r.stdout + r.stderr
    (WORK / f"{mid}.log").write_text(f"{desc}\nimported: {who}\nargs: {args}\n\n{out}", encoding="utf-8")
    verdict = "KILLED" if r.returncode == 1 else "SURVIVED" if r.returncode == 0 else f"rc={r.returncode}"
    failed = [ln.split(" ")[1].split("::")[-1] for ln in out.splitlines() if ln.startswith("FAILED ")]
    line = f"{mid}\t{verdict}\t{dt:.0f}s\t{';'.join(failed)[:160]}\t{desc}"
    with open(WORK / "results.tsv", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)
    shutil.rmtree(dst)


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    ids = list(MUTANTS) if IDS in ([], ["all"]) else IDS
    for mid in ids:
        run(mid)
