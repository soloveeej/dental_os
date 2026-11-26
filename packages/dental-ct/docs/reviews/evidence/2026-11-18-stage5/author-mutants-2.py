"""Author mutants for the stage-5 fixes: one exact change per mutant on a copy of the package; the named tests run."""
import json, os, shutil, subprocess, sys
from pathlib import Path

PKG = Path("/home/claude/wt_s5/packages/dental-ct")
OUT = Path(sys.argv[1])
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
PY = "/home/claude/dental_os/.venv/bin/python"
POD = "tests/test_pod_script.py"
AX = "tests/test_nnunet_axes.py"
DS = "tests/test_datasets.py"
SH = "scripts/runpod_ct.sh"
M = [
 ("N5", SH, """  printf '%s\\n%s\\n' "$RUN" "$TAG" >"$ACTIVE"\n""", "  : no pointer\n", [POD]),
 ("N23", SH, '    if [ "$SMOKE" = "1" ] && [ "${SMOKE_INSTALL:-0}" != "1" ]; then', '    if false; then', [POD]),
 ("N35", SH, '  check_applied_test_list\n  echo "[dataset]', '  echo "[dataset]', [POD]),
 ("N36", SH, '    check_training_split\n    export DENTALCT_TIME_BUDGET_H', '    export DENTALCT_TIME_BUDGET_H', [POD]),
 ("N38", SH, '[ -f "$DS_DIR/test_list.txt" ] && cp -f "$DS_DIR/test_list.txt" "$RUN/test_list.txt"',
  '[ -n "$TEST_LIST" ] && cp -f "$TEST_LIST" "$RUN/test_list.txt"', [POD]),
 ("R5", SH, '  finish_outputs "$model_zip" "$res" "$stamp"\n  mark_done 8', '  mark_done 8\n  finish_outputs "$model_zip" "$res" "$stamp"', [POD]),
 ("R1a", SH, """  trap 'rm -f "$PIDF"' EXIT""", "  :", [POD]),
 ("R1b", SH, '  case "$args" in *"${SELF##*/} _pipeline"*) return 0 ;; esac\n  return 1', '  return 0', [POD]),
 ("R2", SH, '    n="$("$PY" -I "$TESTLIST" count "$TEST_LIST")" ||', """    n="$(tr -d '\\r' < "$TEST_LIST" | wc -w | tr -d ' ')" ||""", [POD]),
 ("R6", SH, '    [ -d "$(dirname "$PY")" ] || {', '    true || {', [POD]),
 ("R7a", SH, '  env -u DENTALCT_LICENCES_MD $DC import-dataset', '  $DC import-dataset', [POD]),
 ("R7b", "src/dentalct/licence_record.py", '        return _norm(v) in YES', '        return bool(_norm(v))', [POD]),
 ("H1", "src/dentalct/datasets.py", '    step = max(1, HASH_SLAB_VOXELS // max(1, int(np.prod(a.shape[1:]))))', '    step = a.shape[0]', [DS]),
 ("H2", "src/dentalct/datasets.py", '        a = np.clip(np.nan_to_num(np.round(a), copy=False, nan=0.0), _INT16.min, _INT16.max)', '        a = np.clip(a, _INT16.min, _INT16.max)', [DS]),
 ("N26", "src/dentalct/datasets.py", '    lps = img if code == "LPS" else sitk.DICOMOrient(img, "LPS")', '    lps = img', [DS]),
 ("E1", "src/dentalct/datasets.py", '    if test_ids is not None and not test_ids:', '    if False:', [DS]),
 ("E2", "src/dentalct/cli.py", '        if not test:\n            raise SystemExit(', '        if False:\n            raise SystemExit(', [DS]),
 ("N10", "src/dentalct/datasets.py", '    if same_in_test:\n        log(', '    if False:\n        log(', [DS]),
 ("N11", "src/dentalct/datasets.py", '            if len({tuple(flips[c]) for c in g}) > 1:', '            if False:', [DS]),
 ("N12", "src/dentalct/datasets.py", '    for r in failed:\n        for d in SPLIT_FOLDERS:', '    for r in failed:\n        for d in ("Tr",):', [DS]),
 ("N13", "src/dentalct/datasets.py", '_case_files(out, cid, case_location(out, cid) or "Tr")', '_case_files(out, cid, "Tr")', [DS]),
 ("N15", "src/dentalct/testlist.py", '        return Path(path).read_text(encoding="utf-8-sig").split()', '        return Path(path).read_text(encoding="utf-8").split()', [DS]),
 ("N37", "src/dentalct/cli.py", '        shutil.copyfile(a.test_list, applied)', '        pass', [DS]),
]
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
done = {json.loads(l)["id"] for l in log.read_text().splitlines()} if log.exists() else set()
for mid, f, a, b, tests in M:
    if mid in done:
        continue
    d = OUT / mid
    if d.exists():
        shutil.rmtree(d)
    for sub in ("src", "scripts", "tests", "configs", "docs"):
        shutil.copytree(PKG / sub, d / sub)
    p = d / f
    s = p.read_text(encoding="utf-8")
    assert s.count(a) == 1, (mid, "anchor")
    p.write_text(s.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"))
    r = subprocess.run(["flock", LOCK, "timeout", "900", "nice", "-n", "10", PY, "-m", "pytest", *tests, "-q", "-x",
                        "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "-m", "not slow", "-p",
                        "no:logging", "--tb=no"], cwd=d, env=env, capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last}) + "\n")
    print(mid, res, last, flush=True)
    shutil.rmtree(d)
