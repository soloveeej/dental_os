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
 ("S5", SH, '      --n-val-full "$N_VAL_FULL" --fix-flips ${TEST_LIST:+--test-list "$TEST_LIST"}\n}',
  '      --n-val-full "$N_VAL_FULL" --fix-flips  # ${TEST_LIST:+--test-list "$TEST_LIST"}\n}', [POD]),
 ("S6", SH, 'case "$PY_BIN" in /*) PATH="$PY_BIN:$(path_without "$PY_BIN")"; export PATH ;; esac',
  'case "$PY_BIN" in /*) ;; esac', [POD]),
 ("S7", SH, '  sums="$WS/SHA256SUMS_${TAG}_${stamp}.txt"\n  "$PY"', '  sums="$RUN/SHA256SUMS_${TAG}_${stamp}.txt"\n  "$PY"', [POD]),
 ("S8", SH, '"$PY" "$CODE/scripts/pod_finish.py" registry --model "$model_zip"', '"$PY" "$CODE/scripts/pod_finish.py" registry --model "$res"', [POD]),
 ("S11", SH, '  personal) want_id="$ID_PERSONAL"; TAG="${TAG}_personal" ;;', '  personal) want_id="$ID_PERSONAL" ;;', [POD]),
 ("S12", SH, '  personal) want_id="$ID_PERSONAL"; TAG="${TAG}_personal" ;;', '  personal) want_id="$ID_PRODUCT"; TAG="${TAG}_personal" ;;', [POD]),
 ("G1", SH, '  if [ "$SOURCE" != "toothfairy3" ]; then', '  if false; then', [POD]),
 ("G2", SH, '  if [ -z "${TEST_LIST_SHA256:-}" ]; then', '  if false; then', [POD]),
 ("G3", SH, '  if [ -z "$TEST_LIST" ] || [ "$n" -lt 1 ]; then', '  if [ -z "$TEST_LIST" ]; then', [POD]),
 ("G4", SH, '  if [ -n "${DENTALCT_INIT_CHECKPOINT:-}" ]; then', '  if false; then', [POD]),
 ("G5", SH, 'if [ -n "${DATASET_ID:-}" ] && [ "$DATASET_ID" != "$want_id" ]; then', 'if false; then', [POD]),
 ("G6", SH, '  if [ "$SMOKE" = "1" ] && [ "$PURPOSE" = "product" ]; then', '  if false; then', [POD]),
 ("G7", SH, '  if [ "$have" != "$want" ]; then\n    echo "[error] набір', '  if false; then\n    echo "[error] набір', [POD]),
 ("G8", SH, '    if [ "$have" != "$want" ]; then\n      echo "[error] у $OUT', '    if false; then\n      echo "[error] у $OUT', [POD]),
 ("G9", SH, '  [ -n "$r" ] && switch_run "$r"\n  if pid="$(running_pid)"; then\n    echo "Працює', '  if pid="$(running_pid)"; then\n    echo "Працює', [POD]),
 ("G10", SH, '  other="$(live_runs | head -n 1)"', '  other=""', [POD]),
 ("G11", SH, '-u SMOKE_INSTALL -u WORKSPACE', '-u SMOKE_INSTALL', [POD]),
 ("G12", SH, '--verify_dataset_integrity --clean', '--verify_dataset_integrity', [POD]),
 ("L1", "src/dentalct/licence_record.py", '    return sum(ch.isalpha() for ch in n) >= 3', '    return bool(n)', [POD]),
 ("L2", "src/dentalct/licence_record.py", '        return False\n    n = _norm(v)', '        return True\n    n = _norm(v)', [POD]),
 ("T4", "src/dentalct/nnunet/trainers.py", '        self.inference_allowed_mirroring_axes = axes\n', '', [AX]),
 ("D1", "src/dentalct/datasets.py", '        row["voxel_sha256"], row["voxel_sha256_of"] = lps_voxel_sha256(img), HASH_OF\n', '', [DS]),
 ("D2", "src/dentalct/datasets.py", '    for cid in stray:\n        for a, b in', '    for cid in []:\n        for a, b in', [DS]),
 ("D3", "src/dentalct/datasets.py", '    for d in SPLIT_FOLDERS:\n        if d != dst:\n            for f in _case_files(folder, cid, d):\n                f.unlink(missing_ok=True)\n', '', [DS]),
 ("D4", "src/dentalct/datasets.py", '    for src in sorted({c.source for c in cases} & set(LR.RECORDS)):', '    for src in []:', [DS]),
 ("D5", "src/dentalct/datasets.py", '            if prev.get("voxel_sha256_of") != HASH_OF:', '            if False:', [DS]),
 ("P1", "scripts/pod_finish.py", '            "cases": {"train": part(sp["train"]),', '            "cases": {"train": [],', [POD]),
 ("P2", "scripts/pod_finish.py", '            "fingerprint_sha256": _sha_or_none(pre / "dataset_fingerprint.json"),', '            "fingerprint_sha256": None,', [POD]),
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
