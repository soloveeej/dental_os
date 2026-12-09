#!/usr/bin/env bash
# Run dental-photo's deliberate breaks from a clean copy of the package at one commit, after a baseline run.
#
#   bash skills/dental-os-photo/scripts/breaks_clean_run.sh OUT_DIR [COMMIT] [IDS|all] [JOBS]
#
#   OUT_DIR  where baseline.log, breaks.log, breaks.json and breaks.meta.txt go (outside the repository;
#            copy them into packages/dental-photo/docs/evidence/ with the commit that they belong to)
#   COMMIT   default HEAD - the package tree of that commit is what runs, whatever the working tree holds
#   IDS      comma-separated ids of tests/mutations/catalog.py, or "all" (default): every entry and the combinations
#   JOBS     parallel copies, default 2
#
# Why a copy: run.py copies the package for every break, so files edited meanwhile make the copies differ.
# Why a baseline: with one red test before any break, every break would count as caught.
set -euo pipefail
OUT=${1:?usage: breaks_clean_run.sh OUT_DIR [COMMIT] [IDS|all] [JOBS]}
COMMIT=${2:-HEAD}; IDS=${3:-all}; JOBS=${4:-2}
ROOT=$(git rev-parse --show-toplevel)
PY="$ROOT/packages/dental-photo/.venv/bin/python"
[ -x "$PY" ] || { echo "no environment: cd packages/dental-photo && uv venv && uv pip install -e '.[dev,api]'"; exit 2; }
git -C "$ROOT" rev-parse --verify --quiet "$COMMIT^{commit}" >/dev/null || { echo "no such commit: $COMMIT"; exit 2; }
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
case "$OUT/" in "$ROOT"/*) echo "OUT_DIR must lie outside the repository"; exit 2;; esac
TMP=$(mktemp -d); WT="$TMP/copy"
git -C "$ROOT" worktree add --detach "$WT" "$COMMIT" >/dev/null 2>&1 || { echo "cannot make a clean copy of $COMMIT (git worktree add failed)"; exit 2; }
trap 'cd "$ROOT"; git -C "$ROOT" worktree remove --force "$WT" >/dev/null 2>&1 || true; rm -rf "$TMP"' EXIT
cd "$WT/packages/dental-photo"
{ echo "commit: $(git -C "$ROOT" rev-parse "$COMMIT")"
  echo "package tree: $(git -C "$ROOT" rev-parse "$COMMIT":packages/dental-photo)"
  echo "python: $("$PY" -V 2>&1);  jobs: $JOBS;  ids: $IDS"
  echo "started: $(date -u +%FT%TZ)"; } | tee "$OUT/breaks.meta.txt"
set +e
"$PY" - "$OUT/baseline.log" <<'PYEOF'
import importlib.util, subprocess, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("mutrun", "tests/mutations/run.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)                      # the runner's own environment and its list of timing tests
work = Path.cwd()
order = [d for d in ("tests/unit", "tests/contract", "tests/stl", "tests/evaluation", "tests/integration", "tests/api")
         if (work / d).is_dir()]
r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=",
                    "--ignore=tests/test_mutation_catalog.py", *(f"--deselect={t}" for t in m.TIMING_TESTS),
                    "--no-header", *order], cwd=work, env=m._env(work), capture_output=True, text=True)
Path(sys.argv[1]).write_text(r.stdout + r.stderr, encoding="utf-8")
sys.exit(r.returncode)
PYEOF
BASE=$?
set -e
echo "baseline: $(tail -1 "$OUT/baseline.log")" | tee -a "$OUT/breaks.meta.txt"
[ $BASE -eq 0 ] || { echo "BASELINE FAILED: nothing was run - see $OUT/baseline.log"; exit 3; }
if [ "$IDS" = all ]; then ARGS=(); else ARGS=(--only "$IDS"); fi
set +e
"$PY" tests/mutations/run.py "${ARGS[@]}" -j "$JOBS" --python "$PY" --out "$OUT/breaks.json" > "$OUT/breaks.log" 2>&1
RC=$?
set -e
tail -1 "$OUT/breaks.log"
{ echo "finished: $(date -u +%FT%TZ)"; echo "run.py exit: $RC"; } | tee -a "$OUT/breaks.meta.txt"
exit $RC
