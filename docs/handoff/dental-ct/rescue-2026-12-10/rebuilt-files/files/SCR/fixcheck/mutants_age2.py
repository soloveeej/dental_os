"""Mutants for the review fixes of the age rules (dental-ct 0.2.0.dev8, uncommitted): the reviewer's 19 survivors on
the new code and mutants of every fix.  The repository is never modified: each mutant is a copy of
packages/dental-ct/src and configs under mut2/<id>, one exact-once replacement (or a few for one change), PYTHONPATH
at the copy, an import check (find_spec must point at the copy), then the relevant tests with -x.
Usage: python3 -I mutants_age2.py <results.json> [ids...]"""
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
MUT = WORK / "mut2"
LOGS = WORK / "logs2"
T = "packages/dental-ct/tests/"
AGE = T + "test_age_rules.py"
ANON_C = T + "test_anonymize.py::test_patient_characteristics"
ANCH = [T + "test_anchor.py::test_an_unreadable_header_age_is_recorded_as_such",
        T + "test_anchor.py::test_earlier_formats_are_refused_until_migrated",
        T + "test_anchor.py::test_without_the_export_the_status_is_only_what_a_record_says",
        T + "test_anchor.py::test_migrate_reads_again_only_the_files_it_anonymised"]
DENT = T + "test_dentition.py::test_an_unreadable_header_age_blocks_like_a_minor"
DEF = T + "test_deface.py::test_guard_takes_this_version_s_age_sources_and_warnings"
V0 = [T + "test_v0_fixes.py::test_check_config_passes_on_the_package_configuration"]
CHAR = [ANON_C, AGE]
MIG = [AGE] + ANCH
VM, DA, AU, AN, CL, MI, DQ, PR, DF = (
    "src/dentalct/volmeta.py", "src/dentalct/doctor_age.py", "src/dentalct/age_units.py", "src/dentalct/anonymize.py",
    "src/dentalct/cli.py", "src/dentalct/migrate.py", "src/dentalct/qa/dentition.py", "src/dentalct/predict.py",
    "src/dentalct/deface.py")
M = [
    ("K1", VM, [('SCHEMA = "ct_volume.v3"\n', 'SCHEMA = "ct_volume.v3"\nraise SystemError("canary")\n')], [AGE],
     "canary: volmeta fails at import"),
    ("K2", CL, [('def cmd_confirm_age(a):\n', 'def cmd_confirm_age(a):\n    raise SystemError("canary")\n')], [AGE],
     "canary: confirm-age fails"),
    # the reviewer's survivors on the new code
    ("C3", VM, [("    if d_state == \"ok\" and age_years(d_age) > max_years:\n",
                 "    if d_state == \"ok\" and age_years(d_age) >= max_years:\n")], CHAR,
     "dates: the maximum itself implausible (> -> >=)"),
    ("C6", VM, [("        minor = age_years(d_age) < adult\n", "        minor = age_years(d_age) < ADULT_YEARS\n")], CHAR,
     "the conflict's side by the constant 18, not dentition_adult_age_years"),
    ("D1", VM, [("    if age is None and doctor_age and AGE.match(str(doctor_age)):\n", "    if doctor_age:\n")],
     [AGE], "the doctor's age overrides the header's age (patient_age)"),
    ("D2", VM, [('        return doctor_age, "doctor", "known"\n', '        return doctor_age, "doctor", status\n')],
     [AGE], "the doctor's age keeps the sidecar's status"),
    ("D4", VM, [("    if age is None and doctor_age and AGE.match(str(doctor_age)):\n",
                 "    if age is None and doctor_age:\n")], [AGE], "patient_age takes a doctor's age that is not AS"),
    ("HF2", DA, [("        (study_id is None or d.get(\"study_id\") == study_id) and ", "        ")], [AGE],
     "holds_for: no study binding"),
    ("HF3", DA, [("(d.get(\"by\") or {}).get(\"role\") in ROLES and \\\n", "\\\n")], [AGE], "holds_for: any role"),
    ("HF4", DA, [("        bool((d.get(\"by\") or {}).get(\"user\")) and ", "        ")], [AGE],
     "holds_for: no doctor's ID"),
    ("HF5", DA, [("bool((d.get(\"event\") or {}).get(\"id\")) and \\\n        bool(volmeta.AGE.match(",
                  "\\\n        bool(volmeta.AGE.match(")], [AGE], "holds_for: no event"),
    ("HF6", DA, [(" and \\\n        bool(volmeta.AGE.match(str(d.get(\"age\") or \"\")))", "")], [AGE],
     "holds_for: any text as the age"),
    ("ME1", CL, [("    age, age_source, age_status = volmeta.patient_age(meta, DA.age_for(paths, digests, sid.study_id, P))\n",
                  "    age, age_source, age_status = volmeta.patient_age(meta)\n")], [AGE], "meshes ignores the doctor's age"),
    ("AU1", AU, [("    return pa.get(\"unitless_number_is_years\") is True and chk.get(\"result\") == \"passed\"",
                  "    return chk.get(\"result\") == \"passed\"")], [AGE], "the rule applies without its switch"),
    ("AU2", AU, [(" and chk.get(\"result\") == \"passed\" and _set(chk.get(\"record\"))", " and _set(chk.get(\"record\"))")],
     [AGE], "the rule applies without a passed check"),
    ("AU4", AU, [(" \\\n        and all(_set(m.get(k)) for k in MATCH_KEYS)", "")], [AGE],
     "the rule applies without pinned header strings"),
    ("AU10", MI, [("                return volmeta.characteristics(s.first_header, day, params=params,\n"
                   "                                               unitless_years=unitless_years(match_profile(device, profiles)))\n",
                   "                return volmeta.characteristics(s.first_header, day, params=params)\n")], MIG,
     "migrate's re-read ignores the device rule"),
    ("AU11", AU, [("                if n == whole[0]:\n                    grp[\"years\"] += 1\n                elif n == whole[1]:\n"
                   "                    grp[\"months\"] += 1\n",
                   "                if n == whole[0]:\n                    grp[\"months\"] += 1\n                elif n == whole[1]:\n"
                   "                    grp[\"years\"] += 1\n")], [AGE], "age-units: years and months swapped"),
    ("MI1", MI, [("        if volmeta.AGE_NO_UNIT in w and years >= adult:", "        if False:")], MIG,
     "migrate: an old adult age from a bare number stays known"),
    ("MI1b", MI, [("        if volmeta.AGE_NO_UNIT in w and years >= adult:", "        if volmeta.AGE_NO_UNIT in w:")],
     MIG, "migrate: an old minor's age from a bare number dropped (S1 undone)"),
    ("MI3", MI, [("    if said or status == \"unreadable\":\n", "    if said:\n")], MIG,
     "migrate: an old 'unreadable' without a manifest record becomes unverified"),
    ("MI10", MI, [("            ([volmeta.MINOR_IN_YEARS] if minor_in_years else [])", "            []")], MIG,
     "migrate: MINOR_IN_YEARS dropped without the export"),
    ("MI12", MI, [("        if years is None:\n            return {**none, \"age_status\": \"unreadable\"}, [volmeta.AGE_UNREADABLE]\n",
                   "")], MIG, "migrate: an old age that is not AS"),
    ("RE1", "src/dentalct/report.py", [("            \"age_implausible\": \"вік неправдоподібний (понад найбільший правдоподібний) — блок, як для дитини\",\n", "")],
     [AGE], "the report has no words for age_implausible"),
    # S1: a number without a unit under 18 is a minor's age
    ("S1a", VM, [("            if n < adult_years:\n", "            if False:\n")], CHAR, "a bare number under 18 unreadable"),
    ("S1b", VM, [("            if n < adult_years:\n", "            if n <= adult_years:\n")], CHAR,
     "a bare 18 read as a minor's"),
    ("S1c", VM, [("        if h_state in (\"ok\", \"device_rule\", \"unitless_minor\"):\n            conflict",
                  "        if h_state in (\"ok\", \"device_rule\"):\n            conflict")], CHAR,
     "no conflict between adult dates and a bare minor's number"),
    ("S1d", VM, [("    if h_state in (\"ok\", \"device_rule\", \"unitless_minor\"):\n        warnings += h_warn",
                  "    if h_state in (\"ok\", \"device_rule\"):\n        warnings += h_warn")], CHAR,
     "a bare minor's number gives no age"),
    ("S1e", VM, [("        warnings += h_warn\n", "")], CHAR, "the header's warnings dropped from a known age"),
    ("S1f", DA, [("    if state in (\"unitless\", \"unitless_minor\"):\n", "    if state == \"unitless\":\n")], [AGE],
     "the doctor's bare number under 18: another message"),
    ("S1g", DA, [("    if state in (\"unitless\", \"unitless_minor\"):\n", "    if state == \"unitless_minor\":\n        return age\n    if state == \"unitless\":\n")],
     [AGE], "the doctor's bare number under 18 taken"),
    # S3: the device rule's trace
    ("S3a", VM, [("        source = \"header_patient_age_device_rule\" if h_state == \"device_rule\" else \"header_patient_age\"\n",
                  "        source = \"header_patient_age\"\n")], [AGE], "the device rule leaves no age source"),
    ("S3b", VM, [("        return age, ([AGE_DEVICE_RULE] if state == \"ok\" else warnings), ",
                  "        return age, ([] if state == \"ok\" else warnings), ")], [AGE],
     "the device rule leaves no warning"),
    ("S3c", AU, [("                grp = c[\"minors\" if whole[0] < adult else \"adults\"]\n",
                  "                grp = c[\"adults\"]\n")], [AGE], "age-units: minors not apart"),
    ("S3d", CL, [("        if c[\"with_dates\"] and not c[\"minors\"][\"with_dates\"]:\n", "        if False:\n")], [AGE],
     "age-units: no note when no minor is dated"),
    ("m5", VM, [("    return sides or {True, False}\n", "    return {True, False}\n")], CHAR,
     "a bare number: both sides always (no conflict)"),
    # S2: the doctor's age changes only with --replace-age; predict carries only what decided
    ("S2a", PR, [("    if age_source == \"doctor\":\n", "    if age_doc is not None:\n")], [AGE],
     "predict carries a record the header's age overrode"),
    ("S2b", CL, [("    if old is not None and not getattr(a, \"replace_age\", False):\n", "    if False:\n")], [AGE],
     "a recorded age replaced silently"),
    ("S2c", CL, [("    if old is not None and old.get(\"age\") == age and DA.holds_for(old, digest, sid.study_id):\n",
                  "    if False:\n")], [AGE], "the same age again needs --replace-age"),
    ("S2d", CL, [("    if old is not None:\n        _log(", "    if False:\n        _log(")], [AGE],
     "replacing says nothing of predict / run"),
    ("S2e", CL, [("    if old is not None and old.get(\"age\") == age and DA.holds_for(old, digest, sid.study_id):\n",
                  "    if old is not None and old.get(\"age\") == age:\n")], [AGE],
     "a stale record of the same age kept for other voxels"),
    ("m10", CL, [("    if meta is None and sid.kind == \"clinic\":\n", "    if False:\n")], [AGE],
     "the doctor's age for a clinic volume without a sidecar"),
    # S4: the gate blocks an age given that does not read
    ("S4", DQ, [("    malformed = bool(str(age or \"\").strip()) and years is None", "    malformed = False")], [AGE],
     "the gate takes an age that does not read as no age"),
    # m1: the share guard
    ("m1a", DF, [("_AGE_WARNINGS = [w for w in volmeta.AGE_WARNINGS if w not in volmeta.OLD_AGE_WARNINGS]\n",
                  "_AGE_WARNINGS = list(volmeta.AGE_WARNINGS)\n")], [DEF], "the guard takes the earlier texts"),
    ("m1b", DF, [("            pat.get(\"age_source\") not in (*volmeta.AGE_SOURCES, None) or \\\n",
                  "            pat.get(\"age_source\") not in (\"birth_and_study_dates\", \"header_patient_age\", None) or \\\n")],
     [DEF], "the guard refuses the device rule's source"),
    # m6, m7: the rule's checks
    ("m6", AU, [("    return value if isinstance(value, dict) else {}\n", "    return value or {}\n")], [AGE],
     "a section that is not a mapping crashes"),
    ("m7a", AU, [("        if not isinstance(switch, bool):\n", "        if switch not in (True, False):\n")], [AGE],
     "check-config takes 1 as true"),
    ("m7b", AU, [("    return isinstance(value, str) and bool(value.strip()) and value.strip().lower() != \"verify\"\n",
                  "    return bool(str(value or \"\").strip()) and str(value).strip().lower() != \"verify\"\n")], [AGE],
     "the rule takes list strings"),
    # m8: age-units
    ("m8a", CL, [("    if not Path(a.src).exists():\n", "    if False:\n")], [AGE], "age-units: a missing path is fine"),
    ("m8b", AU, [("                if study in seen:\n                    continue\n", "")], [AGE],
     "age-units: a study counted twice"),
    ("m8c", AU, [("                whole = _whole(g(\"PatientBirthDate\"), dates.get(\"StudyDate\", \"\"))\n",
                  "                whole = _whole(g(\"PatientBirthDate\"), g(\"StudyDate\"))\n")], [AGE],
     "age-units: the study date only"),
    ("m8d", AU, [("                if whole is None or whole[0] > max_years:\n", "                if whole is None:\n")],
     [AGE], "age-units: a placeholder date counted"),
    ("m8e", AU, [("                if state not in (\"unitless\", \"unitless_minor\"):\n",
                  "                if state != \"unitless\":\n")], [AGE], "age-units: a bare number under 18 not counted"),
    ("m8f", CL, [("    except ConfigError:\n        raise\n    except Exception as exc:  # noqa: BLE001 - its text may hold a path with a card number: the type only\n"
                  "        _log(f\"error: age-units stopped: {type(exc).__name__} (no details shown: they may name files)\")\n",
                  "    except ConfigError:\n        raise\n    except Exception as exc:  # noqa: BLE001 - its text may hold a path with a card number: the type only\n"
                  "        _log(f\"error: age-units stopped: {exc}\")\n")], [AGE], "age-units: an error shows its text"),
    # m9, m12
    ("m9", AN, [("    return bool(str(getattr(hdr, \"DeidentificationMethod\", \"\") or \"\").strip()) or \\\n",
                 "    return False or \\\n")], [AGE], "a De-identification Method alone is taken"),
    ("m12a", CL, [("    except (AnonymizeError, ConfigError) as exc:", "    except AnonymizeError as exc:")], [AGE],
     "anonymize hides a configuration error"),
    ("m12b", CL, [("    except (MigrateError, ConfigError) as exc:", "    except MigrateError as exc:")], [AGE],
     "migrate hides a configuration error"),
    # m3: orphan manifest rows
    ("m3a", MI, [("            orphan = bool(sid) and sid not in patients and sid not in current\n",
                  "            orphan = False\n")], MIG, "an orphan manifest row is left as it is"),
    ("m3b", MI, [("                    current.add(p.name[: -len(\".json\")])     # its manifest row stays as it is\n",
                  "                    pass\n")], MIG, "a row of a v3 sidecar treated as an orphan"),
    ("m3c", MI, [("        if not _old_manifest(m) and not (studies & set(patients)):\n",
                  "        if OLD_DAYS not in header and not (studies & set(patients)):\n")], MIG,
     "a manifest with earlier texts only is left as it is"),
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
    t0 = time.time()
    p = subprocess.run(["uv", "run", "--no-sync", "pytest", *tests, "-x", "-p", "no:cacheprovider", "-W", "ignore",
                        "-o", "addopts=", "-m", "not slow", "-q", "-rfE", "--tb=line"], cwd=REPO, env=env,
                       capture_output=True, text=True)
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
    # every pattern first: a mutant whose text is not in the code is a broken mutant, not a survivor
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
