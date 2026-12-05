"""Deliberate breakages of the controls of phase 1b (intake, declarations, orchestrator, page): each is applied to
the package source, the fast suite runs (`-k "not every_combination"`, stopping at the first failure), and the file
is restored. Every one must be caught.

    python3 -I packages/dental-case/scripts/breakages_phase1b.py .      # from the repository root, ~40 minutes
    python3 -I packages/dental-case/scripts/breakages_phase1b.py . clinic "runs again"   # only those named
    python3 -I packages/dental-case/scripts/breakages_phase1b.py . --check    # the texts and their syntax only

Run it in a copy of the tree, never in the working tree (docs/STATUS.md). Stop it only with Ctrl-C (SIGINT): the file is restored in `finally`, which a SIGTERM or `timeout` would skip.
"""
import pathlib, subprocess, sys
ROOT = pathlib.Path(sys.argv[1]); SRC = ROOT / "packages/dental-case/src/dentalcase"
M = [
 # PLT-RUN-02: dental-ct in research mode only
 ("PLT-RUN-02: dental-ct commands made without --mode research", "orchestrate.py",
  '        argv += ["--mode", "research"]', '        pass'),
 ("PLT-RUN-02: the guard lets another mode start", "orchestrate.py",
  '        if modes != ["research"]:', '        if False:'),
 ("PLT-RUN-02: the guard lets an option the platform does not use through", "orchestrate.py",
  '    if allowed is None or any(a.startswith("-") and a not in allowed for a in argv[2:]):',
  '    if allowed is None:'),
 # PLT-RUN-03: a CBCT that may be the clinic's
 ("PLT-RUN-03: a study that may be the clinic's is planned to run", "orchestrate.py",
  '    if clinic:      # the study is', '    if False:      # the study is'),
 ("PLT-RUN-03: the anonymiser's sidecar in the study is not looked at", "orchestrate.py",
  '(["anonymiser_sidecar"] if part["cbct_sidecar"] else [])', '([] if part["cbct_sidecar"] else [])'),
 ("PLT-RUN-03: the clinic marks of the case are not looked at", "orchestrate.py",
  '    clinic = [f"{m}_in_case" for m in ctx["marks"]] + \\', '    clinic = [] + \\'),
 ("PLT-RUN-03: a name of the anonymiser is not marked", "intake.py",
  '        marks = ["anonymiser_name"] if ANONYMISER_NAME.search(rel) else []', '        marks = []'),
 ("PLT-RUN-03: the guard lets dental-ct run off a phantom", "orchestrate.py",
  '    if not sid.startswith("phantom:") or not record.is_file():', '    if False:'),
 ("PLT-RUN-03: results of a phantom whose record did not hold are taken", "orchestrate.py",
  '    if step["module"] == "dental-ct" and not step["partner"] and not any(phantom_held(d) for d in docs if "qa" in d):',
  '    if False:'),
 # PLT-RUN-04: numbering only with the declarations, which reach the modules
 ("PLT-RUN-04: dental-ct runs without the declarations", "orchestrate.py",
  '    if missing:\n        return _record(key, "dental-ct", "awaiting_clinician"',
  '    if False:\n        return _record(key, "dental-ct", "awaiting_clinician"'),
 ("PLT-RUN-04: dental-seg runs without the declarations", "orchestrate.py",
  '    if missing:\n        return _record(key, "dental-seg", "awaiting_clinician"',
  '    if False:\n        return _record(key, "dental-seg", "awaiting_clinician"'),
 ("PLT-RUN-04: the stage does not reach dental-seg", "orchestrate.py",
  '"--dentition", decl["dentition_stage"][key]["value"], "--checkpoint"', '"--checkpoint"'),
 ("PLT-RUN-04: the age does not reach dental-ct", "orchestrate.py",
  '    commands = [ct_command("confirm-age", vol, "--by", age["by"], "--age", declare.age_argument(age), "--study-id", sid),\n',
  '    commands = [\n'),
 ("PLT-RUN-04: one dentition stage read for every study", "capabilities.py",
  '        stage = (ci["dentition_stage"].get(r["study_key"]) or {}).get("value")',
  '        stage = next((v["value"] for v in ci["dentition_stage"].values() if v), None)'),
 ("PLT-RUN-04: dental-seg gets a scan name it does not take", "orchestrate.py",
  "seg_scan_name(ctx['case_id'], JAWS[e['role']], visit)", "Path(e['path']).stem"),
 ("PLT-RUN-04: every visit of a case gets the same scan id", "orchestrate.py",
  '    return f"{case_id}_{jaw}" + (str(visit) if visit > 1 else "")', '    return f"{case_id}_{jaw}"'),
 # PLT-RUN-01: states, idempotency, isolation, what no longer holds
 ("PLT-RUN-01: every step runs again", "orchestrate.py",
  'if p is not None and s["state"] == "queued" and _settled(p) and p["key"] == s["key"] \\',
  'if False \\'),
 ("PLT-RUN-01: a step whose input changed after its run is kept", "orchestrate.py",
  'and _holds(case_dir, p["inputs"]) and _holds(case_dir, p["outputs"])',
  'and True and _holds(case_dir, p["outputs"])'),
 ("PLT-RUN-01: a new version of a module does not run its step again", "orchestrate.py",
  '("module", "module_version", "commands", "inputs", "stage", "partner")',
  '("module", "commands", "inputs", "stage", "partner")'),
 ("PLT-RUN-01: one step's failure stops the run", "orchestrate.py",
  '        except Exception as exc:    # noqa', '        except ZeroDivisionError as exc:    # noqa'),
 ("PLT-RUN-01: results of a step that no longer holds stay", "orchestrate.py",
  '            if p is not None:\n                _retire(case_dir, p)', '            if p is not None:\n                pass'),
 ("PLT-RUN-01: results the platform did not accept make a step done", "orchestrate.py",
  '    elif not any(r.accepted for r in reads):', '    elif False:'),
 ("PLT-RUN-01: a kept step is not read again by the platform as it is now", "orchestrate.py",
  '            if p["outputs"]:\n                _judge(case_dir, p, others + out)',
  '            if False:\n                _judge(case_dir, p, others + out)'),
 ("a run made from other inputs counts", "manifest.py",
  '    if state is not None and state["basis"] == basis(case_dir):', '    if state is not None:'),
 ("an input changed since the intake is run", "orchestrate.py", '        if _sha(raw) != recorded[src]:', '        if False:'),
 ("a record beside the result is taken as a result", "orchestrate.py",
  '        if not isinstance(doc, dict) or intake.module_input_role(doc) or intake._module_of(doc) != step["module"]:',
  '        if not isinstance(doc, dict) or intake._module_of(doc) != step["module"]:'),
 ("module messages kept without the privacy screen", "orchestrate.py", '    if adapters.suspect(body):', '    if False:'),
 ("paths of the machine kept in module messages", "orchestrate.py",
  '    body = _PATH.sub("<path>", "\\n".join((text or "").splitlines()[-LOG_LINES:]))',
  '    body = "\\n".join((text or "").splitlines()[-LOG_LINES:])'),
 ("a module outside the profile runs", "orchestrate.py", '        if module not in spec["modules"]:', '        if False:'),
 ("two runs or writes of one case at once", "locks.py",
  '                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)', '                pass'),
 ("a write gives up at once instead of waiting for a short one", "locks.py",
  '                if time.monotonic() >= deadline:', '                if True:'),
 ("any role may run", "orchestrate.py", '    roles.require(actor, "run")', '    pass'),
 ("a damaged intake report is run", "orchestrate.py",
  '        if not good:\n            raise RunError("the intake report holds', '        if False:\n            raise RunError("the intake report holds'),
 ("a damaged run state is read", "manifest.py",
  '            raise StateError("run_state.json holds a step this orchestrator does not write")', '            pass'),
 # PLT-ING-01: intake
 ("PLT-ING-01: module inputs not known by their content", "intake.py",
  'return "module_input" if module_input_role(doc) else "module_output" if _module_of(doc) else "json"',
  'return "module_output" if _module_of(doc) else "json"'),
 ("PLT-ING-01: a second intake starts the case anew", "intake.py",
  '    entries = [dict(e) for e in old["files"]] if old else []', '    entries = []'),
 ("a part of a study joins a study nobody named", "intake.py",
  '        if role is not None and role in NEEDS_STUDY and not answer.get("study"):', '        if False:'),
 ("the first file by name takes a contested study", "intake.py",
  '            if key in contested or studies.get(key, modality) != modality:',
  '            if studies.get(key, modality) != modality:'),
 ("PLT-ING-01: a settled question leaves pending/ before the report is stored", "intake.py",
  '            place(e, e["type"], raw)\n            if e["fate"] != "question":\n'
  '                build._atomic_write(case_dir / e["path"], raw)\n'
  '                moved.append((e["n"], pending, e["path"]))',
  '            place(e, e["type"], raw)\n            if e["fate"] != "question":\n'
  '                build._atomic_write(case_dir / e["path"], raw)\n'
  '                moved.append((e["n"], pending, e["path"])); (case_dir / pending).unlink()'),
 ("an answer that settles nothing is dropped", "intake.py",
  '            not_applied.append({"sha256": digest, "reason": "already_settled"})', '            pass'),
 ("a file of identifiers is taken into the case", "intake.py",
  '        if refusal:                             # never into the case folder',
  '        if False:                               # never into the case folder'),
 ("a result of a clinic study does not mark the case", "intake.py",
  '                marks.append("clinic_result")', '                pass'),
 ("an assistant's answer counts without the clinician", "intake.py",
  '    answered_by = roles.confirmed(actor, confirmed_by, "answer_question") if answers else None',
  '    answered_by = "clinician" if answers else None'),
 # declarations, roles, the case and the page
 ("an assistant's declaration counts without the clinician", "declare.py",
  '    declared_by = roles.declared_by(actor, confirmed_by)', '    declared_by = "clinician"'),
 ("an edited declarations file is read", "declare.py", '    if problems:\n        raise DeclarationError(',
  '    if False:\n        raise DeclarationError('),
 ("a declaration leaves the stored case as it was", "declare.py", '    manifest.refresh(case_dir)\n', ''),
 ("verify trusts a manifest its sources no longer say", "build.py",
  '    if mf.report(case_dir) is not None and mf.compose(case_dir) != manifest:', '    if False:'),
 ("an actor id may be a name", "roles.py", '        if not valid_id(self.id):', '        if False:'),
 ("the page shows a case older than its folder", "page.py",
  '    if outdated and any("-run-" in r["path"] for r in doc["module_results"]):', '    if False:'),
 ("the page shows the case to anyone", "page.py", '    roles.require(actor, "view_case")', '    pass'),
 ("the page shows a case its folder does not stand behind", "page.py",
  '        if problems:\n            raise ValueError("the stored case is not what', '        if False:\n            raise ValueError("the stored case is not what'),
]
CHECK = "--check" in sys.argv[2:]          # the texts and their syntax only: nothing is changed, nothing runs
ONLY = [a for a in sys.argv[2:] if a != "--check"]   # optional: only the breakages whose name holds one of these words
rows = []
for name, f, old, new in [m for m in M if not ONLY or any(w in m[0] for w in ONLY)]:
    p = SRC / f; orig = p.read_text(encoding="utf-8")
    assert orig.count(old) == 1, name
    if f.endswith(".py"):         # a breakage must still be code: an error from its own syntax is no catch
        compile(orig.replace(old, new), f, "exec")
    if CHECK:
        continue
    p.write_text(orig.replace(old, new), encoding="utf-8")
    try:
        r = subprocess.run(["uv", "run", "pytest", "packages/dental-case/tests", "-q", "-x", "-p", "no:cacheprovider",
                            "-k", "not every_combination"], cwd=ROOT, capture_output=True, text=True,
                           # the whole suite per entry: from 251 tests at phase 1b's gate to 806 at phase 4's, one
                           # entry of 1b runs some 28 minutes on two cores (docs/gates/phase-4.md)
                           timeout=3600)
        last = [l for l in r.stdout.splitlines() if " passed" in l or " failed" in l or " error" in l][-1]
    finally:
        p.write_text(orig, encoding="utf-8")
    rows.append((name, "caught" if ("failed" in last or "error" in last) else "NOT CAUGHT", last))
    print(" | ".join(rows[-1]), flush=True)
print(f"{len([m for m in M if not ONLY or any(w in m[0] for w in ONLY)])} breakages: texts found, syntax holds"
      if CHECK else f"{sum(r[1] == 'caught' for r in rows)} of {len(rows)} caught")
