"""Mutants of dental-ct 0.2.0.dev10 (the user's answers of 11.11.2026, uncommitted): one mutant at least for every new
rule - the record of the device rule's check, the birthday studies, the version mark, migrate's withdrawal, the
source record and the refusal, the edited map.  The repository is never modified: each mutant is a copy of
packages/dental-ct/src and configs under mut10/<id>, exact-once replacements, PYTHONPATH at the copy, an import check
(find_spec must point at the copy), then the relevant tests with -x.
Usage: python3 -I mutants_age10.py <results.json> [ids...]"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/claude/dental_os")
PKG = REPO / "packages" / "dental-ct"
WORK = Path(__file__).resolve().parent
MUT = WORK / "mut10"
LOGS = WORK / "logs10"
T = "packages/dental-ct/tests/"
A11 = T + "test_age_rules_11_11.py"
AGE = T + "test_age_rules.py"
DENT = T + "test_dentition.py::test_an_age_that_arrives_after_predict_is_checked"
DEF = T + "test_deface.py"
V0 = T + "test_v0_fixes.py::test_a_softer_protective_value_needs_a_phase4_validation"
VM, DA, AU, CL, MI, PR, PA, DF = ("src/dentalct/volmeta.py", "src/dentalct/doctor_age.py",
                                  "src/dentalct/age_units.py", "src/dentalct/cli.py", "src/dentalct/migrate.py",
                                  "src/dentalct/predict.py", "src/dentalct/params.py", "src/dentalct/deface.py")
M = [
    # canaries
    ("K1", AU, [("def record_problems(profile, params=None) -> list[str]:\n",
                 "def record_problems(profile, params=None) -> list[str]:\n    return []\n")], [A11],
     "canary: every record passes"),
    ("K2", MI, [("    _withdraw(blocking, folders, P, config, dry_run, summary, log)\n", "")], [A11],
     "canary: migrate withdraws nothing"),
    # 1: the record
    ("R1", AU, [("    if hashlib.sha256(data).hexdigest() != want:\n", "    if False:\n")], [A11],
     "the record's sha256 not checked"),
    ("R2", AU, [("    if any(_norm(m.get(k)) != _norm(d.get(k)) for k in MATCH_KEYS):\n", "    if False:\n")], [A11],
     "the record's device strings not held against the profile's"),
    ("R3", AU, [('    off = max(sum(t["months"] + t["neither"] for t in tallies[:-1]), tallies[-1]["months"] + '
                 'tallies[-1]["neither"])\n',
                 '    off = tallies[-1]["months"] + tallies[-1]["neither"]\n')], [A11],
     "the groups' discrepancies not counted"),
    ("R4", AU, [('    if lim.get("dentition_adult_age_years") != adult or lim.get("age_plausible_max_years") != '
                 'max_years:\n', "    if False:\n")], [A11], "the record's bounds not held against the ones in force"),
    ("R5", AU, [('    children, need = _mapping(groups.get("band"))["patients"], P["age_device_rule_min_children"]\n',
                 '    children, need = _mapping(groups.get("band"))["patients"], lim.get("age_device_rule_min_children")\n')],
     [A11], "the minimum of the record, not the one in force"),
    ("R6", AU, [('    since, need_b = _mapping(doc.get("birthday_since_study"))["studies"], '
                 'P["age_device_rule_min_birthday_studies"]\n    if since < need_b:\n',
                 '    since, need_b = _mapping(doc.get("birthday_since_study"))["studies"], '
                 'P["age_device_rule_min_birthday_studies"]\n    if False:\n')], [A11],
     "the record's birthday studies not checked"),
    ("R7", AU, [('    if Path(rel).is_absolute() or ".." in Path(rel).parts or path.is_symlink() or \\\n'
                 '            not path.resolve().is_relative_to(folder.resolve()):\n', "    if False:\n")], [A11, AGE],
     "a record anywhere"),
    ("R8", AU, [('path.is_symlink() or \\\n', '\\\n')], [A11, AGE], "a linked record"),
    ("R9", AU, [('    if not isinstance(doc, dict) or doc.get("schema_version") != RECORD_SCHEMA:\n',
                 '    if not isinstance(doc, dict):\n')], [A11, AGE], "any JSON as the record"),
    ("R10", AU, [("    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None\n",
                  "    return value if isinstance(value, int) and value >= 0 else None\n")], [A11, AGE],
     "true as a count"),
    ("R11", AU, [("        and all(_set(m.get(k)) for k in MATCH_KEYS) and not record_problems(prof, params)\n",
                  "        and all(_set(m.get(k)) for k in MATCH_KEYS)\n")], [A11, AGE],
     "the rule on without its record"),
    ("R12", AU, [("        elif switch and not unitless_years(prof, params):\n",
                  "        elif switch and not unitless_years(prof):\n")], [A11, AGE],
     "check-config judges the record under the package's configuration"),
    ("R13", PA, [("        errors += age_profile_errors(load_profiles(directory), P)      # its record judged under this "
                  "configuration\n", "        errors += age_profile_errors(load_profiles(directory))\n")], [A11, AGE],
     "check-config judges the record under the package's configuration (params)"),
    ("R14", CL, [("            write_json(out, record(c, P))\n", "            pass\n")], [A11], "--write writes nothing"),
    ("R15", AU, [('            "series_sha256": hashlib.sha256("\\n".join(sorted(counts["series"])).encode()).hexdigest(),\n',
                  '            "series_sha256": sorted(counts["series"]),\n')], [A11], "the series' UIDs in the record"),
    ("R16", AU, [('            "studies": {"number_without_a_unit": counts["unitless"], "with_dates": counts["with_dates"],\n',
                  '            "patients": [sorted(map(str, k)) for k in counts["band"]["patients"]],\n'
                  '            "studies": {"number_without_a_unit": counts["unitless"], "with_dates": counts["with_dates"],\n')],
     [A11], "the patients' keys (IDs, names) in the record"),
    ("R17", AU, [('    max_years, adult = volmeta.age_limits(P)\n    lim = _mapping(doc.get("limits"))\n',
                  '    max_years, adult = volmeta.age_limits()\n    lim = _mapping(doc.get("limits"))\n')], [A11, AGE],
     "the bounds in force taken from the package, not the configuration given"),
    # 6: the birthday studies
    ("B1", AU, [("                if at_export is not None and at_export[0] > whole[0]:\n",
                 "                if at_export is not None and at_export[0] >= whole[0]:\n")], [A11],
     "every study counted as having a birthday since"),
    ("B2", AU, [("    today = export_day()\n", "    today = dt.date(2000, 1, 1)\n")], [A11],
     "the export date not the day of the run"),
    ("B3", AU, [('    if since < need_b:\n        why.append(f"{since} stud(ies) with a birthday between the study and the '
                 'export ({need_b:g} needed: the "\n',
                 '    if False:\n        why.append(f"{since} stud(ies) with a birthday between the study and the '
                 'export ({need_b:g} needed: the "\n')], [A11, AGE], "the verdict needs no birthday study"),
    ("B4", AU, [('    since = counts.get("birthday_since", _group())["with_dates"]\n',
                 '    since = len(counts.get("birthday_since", _group())["patients"]) * 10\n')], [A11, AGE],
     "the birthday studies counted ten-fold"),
    ("B5", PA, [('            "age_device_rule_min_birthday_studies": 1}\n', "            }\n")], [V0],
     "the birthday minimum softer without a validation"),
    # 2: the version mark
    ("V1", VM, [('    return isinstance(doc, dict) and isinstance(doc.get("written_by"), str) and \\\n'
                 '        bool(WRITTEN_BY.match(doc["written_by"]))\n', "    return isinstance(doc, dict)\n")],
     [A11], "every sidecar marked"),
    ("V2", VM, [('WRITTEN_BY = re.compile(r"^dental-ct \\d+(?:\\.\\d+)*(?:(?:a|b|rc)\\d+)?(?:\\.post\\d+)?(?:\\.dev\\d+)?$")\n',
                 'WRITTEN_BY = re.compile(r"^dental-ct ")\n')], [A11], "any text after dental-ct as the mark"),
    ("V3", MI, [('            new["written_by"] = volmeta.written_by()\n', "")], [A11],
     "migrate leaves the sidecar unmarked"),
    ("V4", MI, [("                if volmeta.marked(cur):\n", "                if True:\n")], [A11],
     "an unmarked v3 taken as current"),
    ("V5", DF, [('    if not volmeta.marked(doc):\n        # 0.2.0.dev8 / dev9', '    if False:\n        # 0.2.0.dev8 / dev9')],
     [A11, DEF], "the share guard takes an unmarked sidecar"),
    # 3: migrate's withdrawal
    ("W1", MI, [('    return block.get("age_status") == "known" and years is not None and years < '
                 'P["dentition_adult_age_years"]\n', "    return False\n")], [A11], "a minor's age read again withdraws nothing"),
    ("W2", MI, [("                        blocking.setdefault(p.name[: -len(\".json\")], block)     # migrated before: "
                 "finished now\n", "                        pass\n")], [A11],
     "a study migrated before is not finished"),
    ("W3", MI, [("                                folders=segs.get(sid, []), dry_run=dry_run)\n",
                 "                                folders=segs.get(sid, []), dry_run=False)\n")], [A11],
     "the dry run withdraws"),
    ("W4", MI, [("                                folders=segs.get(sid, []), dry_run=dry_run)\n",
                 "                                folders=[], dry_run=dry_run)\n")], [A11],
     "only the folders noted next to the volume"),
    ("W5", MI, [("                    ((side.get(\"deidentification\") or {}).get(\"defaced\") is not True):\n",
                 "                    True:\n")], [A11], "a defaced copy taken as the volume"),
    ("W6", MI, [('                + (f"; {len(outside)} of the folders lie outside the folders given: migrate them too (this run "\n'
                 '                   "does not rewrite their sidecar copies)" if outside else ""))\n', "                )\n")],
     [A11], "the folders outside not said"),
    ("W7", DA, [("                blocks = age_status in volmeta.BLOCKING_AGE_STATUSES or (years is not None and years < adult)\n",
                 "                blocks = age_status in volmeta.BLOCKING_AGE_STATUSES\n")], [A11, AGE],
     "a minor's age from migrate keeps the analysis files of a folder without predict's map"),
    ("W8", DA, [('                                                  age_status="known" if doc is not None else age_status)\n',
                 '                                                  age_status="known")\n')], [A11, AGE],
     "migrate's status judged as known"),
    # 7: the edited map
    ("E1", DA, [("                        withdraw_numbers(labels, new, ori, log=log, who=who, keep_map=not own_map)\n",
                 "                        withdraw_numbers(labels, new, ori, log=log, who=who, keep_map=False)\n")],
     [A11, AGE], "the edited map rewritten"),
    ("E2", DA, [("                    (own_map and bool(L.numbered_values(np.unique(sitk.GetArrayViewFromImage(lbl)))))\n",
                 "                    bool(L.numbered_values(np.unique(sitk.GetArrayViewFromImage(lbl))))\n")], [A11, AGE],
     "an edited map's numbers taken for predict's (withdrawn again on every run)"),
    ("E3", PR, [("        if not keep_map:\n            replace_image(new, labels_path)\n",
                 "        replace_image(new, labels_path)\n")], [A11, AGE], "withdraw_numbers rewrites a kept map"),
    ("E4", PR, [('        info["labels_edited_after_predict"] = True      # kept, with its numbers: the record keeps '
                 "predict's digest\n", "        pass\n")], [A11, AGE], "the record does not mark the edited map"),
    ("E5", PR, [('    else:\n        ((info.setdefault("provenance", {})).setdefault("inputs", {}))["labels_sha256"] = '
                 'PV.image_digest(new)\n',
                 '    ((info.setdefault("provenance", {})).setdefault("inputs", {}))["labels_sha256"] = '
                 'PV.image_digest(new)\n')], [A11, AGE], "the record takes the edited map's place"),
    ("E6", CL, [("        withdraw_numbers(labels_path, dent, ori, log=_log, keep_map=True)\n", "        pass\n")],
     [A11], "analyze leaves predict's numbers next to an edited map"),
    # 4: the source record and the refusal
    ("S1", PR, [("        DA.note_source(out / f\"{case_id}_image.nii.gz\", input_path, input_sha, sid.study_id)\n",
                 "        pass\n")], [A11, DENT], "predict notes no volume"),
    ("S2", CL, [('            raise SystemExit(f"error: {why}: give the age again (confirm-age on the volume: it reaches the folders "\n'
                 '                             "predict noted), or run predict here again - nothing written")\n',
                 '            _log(f"error: {why}")\n')], [A11, DENT], "a differing copy only said"),
    ("S3", CL, [('    _check_source(paths, sid, "meshes")\n', "")], [A11, DENT], "meshes do not check the source"),
    ("S4", CL, [('    _check_source([image_path, labels_path], sid, "analyze")\n', "")], [A11, DENT, AGE],
     "analyze does not check the source"),
    ("S5", DA, [("    if _plain(volmeta.sidecar_path(vol)) != _plain(volmeta.sidecar_path(image_path)) or \\\n"
                 "            _plain(record_path(vol)) != _plain(record_path(image_path)):\n",
                 "    if _plain(volmeta.sidecar_path(vol)) != _plain(volmeta.sidecar_path(image_path)):\n")],
     [A11, DENT, AGE], "the doctor's record not compared"),
    ("S6", DA, [('        found = vol.is_file() and PV.image_digest(read_image(vol)) == rec["volume_sha256"]\n',
                 "        found = vol.is_file()\n")], [A11, DENT, AGE], "other voxels at the noted place taken as the volume"),
    ("S7", DA, [('    return {k: v for k, v in doc.items() if k != "derived"} if isinstance(doc, dict) else doc\n',
                 "    return doc\n")], [A11, DENT, AGE], "the derived part compared (a folder the age reached refused)"),
    ("S8", DA, [('                                         "volume": _relative(Path(volume_path).resolve(), folder),\n',
                 '                                         "volume": Path(volume_path).resolve().as_posix(),\n')],
     [A11, DENT], "the volume noted by its absolute path"),
    ("S9", DA, [('    if not isinstance(rec, dict) or rec.get("schema_version") != SOURCE_SCHEMA or rec.get("study_id") != '
                 'study_id or \\\n', '    if not isinstance(rec, dict) or rec.get("schema_version") != SOURCE_SCHEMA or \\\n')],
     [A11, DENT, AGE], "another study's source record taken"),
    ("S10", CL, [("    out.mkdir(parents=True, exist_ok=True)        # after the refusals: a refused run leaves no folder "
                  "behind\n", "")], [DENT], "canary-ish: analyze writes into a folder never made"),
]


def make(mid, rel, edits):
    root = MUT / mid
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(PKG / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    shutil.copytree(PKG / "configs", root / "configs")
    f = root / rel
    text = f.read_text(encoding="utf-8")
    for old, new in edits:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"{mid}: pattern occurs {n} times in {rel}: {old[:80]!r}")
        text = text.replace(old, new)
    f.write_text(text, encoding="utf-8")
    module = rel[4:-3].replace("/", ".") if rel.startswith("src/") else "dentalct.params"
    return root / "src", module


def run(mid, rel, edits, tests, what):
    src, module = make(mid, rel, edits)
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
    probe = ("import importlib.util as u; print(u.find_spec(%r).origin); print(u.find_spec('dentalct.params').origin)"
             % module)
    chk = subprocess.run(["uv", "run", "--no-sync", "python", "-c", probe], cwd=REPO, env=env, capture_output=True,
                         text=True)
    where = chk.stdout.strip().splitlines()
    if len(where) < 2 or not all(w.startswith(str(src)) for w in where[:2]):
        return {"id": mid, "what": what, "error": f"import check failed: {where} {chk.stderr[-300:]}"}
    while subprocess.run(["pgrep", "-x", "pytest"], capture_output=True).returncode == 0:
        time.sleep(20)                                # one pytest at a time (the reviewer's runs too)
    t0 = time.time()
    p = subprocess.run(["uv", "run", "--no-sync", "pytest", *tests, "-x", "-p", "no:cacheprovider", "-W", "ignore",
                        "-o", "addopts=", "-m", "not slow", "-q", "-rfE", "--tb=line", "-p", "no:logging"], cwd=REPO,
                       env=env, capture_output=True, text=True)
    out = p.stdout + p.stderr
    LOGS.mkdir(exist_ok=True)
    (LOGS / f"mut_{mid}.log").write_text(out)
    failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", out, flags=re.M)
    summary = [ln for ln in out.splitlines() if re.search(r"\d+ (passed|failed|error)", ln)]
    shutil.rmtree(MUT / mid, ignore_errors=True)
    return {"id": mid, "what": what, "rc": p.returncode, "killed_by": failed[0] if failed else None,
            "summary": summary[-1].strip("= ") if summary else out[-300:], "seconds": round(time.time() - t0),
            "import_check": where[:1]}


if __name__ == "__main__":
    out_path = Path(sys.argv[1])
    want = sys.argv[2:]
    if want == ["--check"]:
        bad = 0
        for m in M:
            text = (PKG / m[1]).read_text(encoding="utf-8")
            for old, _new in m[2]:
                if text.count(old) != 1:
                    bad += 1
                    print(f"{m[0]}: pattern occurs {text.count(old)} times in {m[1]}: {old[:90]!r}")
        print(f"{len(M)} mutants, {bad} bad pattern(s)")
        raise SystemExit(1 if bad else 0)
    for m in M:
        if want and m[0] not in want:
            continue
        text = (PKG / m[1]).read_text(encoding="utf-8")
        for old, _new in m[2]:
            if text.count(old) != 1:
                raise SystemExit(f"{m[0]}: pattern occurs {text.count(old)} times in {m[1]}: {old[:80]!r}")
    results = json.loads(out_path.read_text()) if out_path.exists() else {}
    for m in M:
        if want and m[0] not in want:
            continue
        r = run(*m)
        results[m[0]] = r
        out_path.write_text(json.dumps(results, indent=1, ensure_ascii=False))
        status = "SURVIVED" if r.get("rc") == 0 else ("ERROR " + r["error"][:80] if "error" in r else
                                                      f"killed by {r['killed_by']}")
        print(f"{m[0]:5} {status:100.100} ({r.get('seconds')} s)", flush=True)
