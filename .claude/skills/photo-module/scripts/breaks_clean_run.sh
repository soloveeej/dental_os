#!/usr/bin/env bash
# Run dental-photo's deliberate breaks from a clean copy of the package at one commit, after a baseline run.
#
#   bash .claude/skills/photo-module/scripts/breaks_clean_run.sh OUT_DIR [COMMIT] [IDS|all|combos] [JOBS]
#
#   OUT_DIR  a new or empty folder outside the repository for baseline.log, breaks.log, breaks.json and
#            breaks.meta.txt (copy them into packages/dental-photo/docs/evidence/ with the commit they belong to)
#   COMMIT   default HEAD - the package tree of that commit is what runs, whatever the working tree holds
#   IDS      comma-separated ids of tests/mutations/catalog.py; "all" (default): every entry and the combinations;
#            "combos": the combinations alone - run.py runs them only without --only, so a run that had to be
#            split into parts by ids needs one more part with "combos"
#   JOBS     parallel copies, default 2
#
# Why a copy: run.py copies the package for every break, so files edited meanwhile make the copies differ.
# Why a baseline: with one red test before any break, every break would count as caught. The baseline is the set
# of tests run.py judges a break on: the six test folders, without the catalogue's own test and the timing tests.
# The last lines name every break that was caught by an error and not by a test of its own name: read those.
# A run that is killed (a time limit) cannot clean up: `git worktree prune` afterwards, and start again in a new
# OUT_DIR. Exit: run.py's own (0 - every expectation met), 2 - wrong arguments or no environment, 3 - red baseline.
set -euo pipefail
OUT=${1:?usage: breaks_clean_run.sh OUT_DIR [COMMIT] [IDS|all|combos] [JOBS]}
COMMIT=${2:-HEAD}; IDS=${3:-all}; JOBS=${4:-2}
ROOT=$(cd "$(git rev-parse --show-toplevel)" && pwd -P)
PY="$ROOT/packages/dental-photo/.venv/bin/python"
[ -x "$PY" ] || { echo "no environment: cd packages/dental-photo && uv venv && uv pip install -e '.[dev,api]'"; exit 2; }
git -C "$ROOT" rev-parse --verify --quiet "$COMMIT^{commit}" >/dev/null || { echo "no such commit: $COMMIT"; exit 2; }
case "$OUT" in /*) ;; *) OUT="$PWD/$OUT";; esac
PARENT=$(dirname "$OUT"); [ -d "$PARENT" ] || { echo "the folder that should hold OUT_DIR does not exist: $PARENT"; exit 2; }
OUT="$(cd "$PARENT" && pwd -P)/$(basename "$OUT")"
case "$OUT/" in "$ROOT"/*) echo "OUT_DIR must lie outside the repository"; exit 2;; esac
if [ -e "$OUT" ] && [ -n "$(ls -A "$OUT" 2>/dev/null)" ]; then echo "OUT_DIR is not empty: $OUT - give a new folder"; exit 2; fi
mkdir -p "$OUT"
TMP=$(mktemp -d); WT="$TMP/copy"
git -C "$ROOT" worktree add --detach "$WT" "$COMMIT" >/dev/null 2>&1 \
  || { echo "cannot make a clean copy of $COMMIT (git worktree add failed; try: git worktree prune)"; rm -rf "$TMP"; exit 2; }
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
sys.modules[spec.name] = m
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
[ -s "$OUT/baseline.log" ] || { echo "BASELINE DID NOT RUN: no baseline.log was written (did tests/mutations/run.py change?)"; exit 3; }
echo "baseline: $(tail -1 "$OUT/baseline.log")" | tee -a "$OUT/breaks.meta.txt"
[ $BASE -eq 0 ] || { echo "BASELINE FAILED: nothing was run - see $OUT/baseline.log"; exit 3; }
set +e
if [ "$IDS" = combos ]; then
  "$PY" - "$PY" "$OUT/breaks.json" > "$OUT/breaks.log" 2>&1 <<'PYEOF'
import importlib.util, json, shutil, sys, tempfile
from pathlib import Path
spec = importlib.util.spec_from_file_location("mutrun", "tests/mutations/run.py")
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)                      # the runner's own _run: the same copy, the same tests, the same verdict
python, out = sys.argv[1], Path(sys.argv[2])
tmp = Path(tempfile.mkdtemp(prefix="photo-breaks-"))
res = []
try:
    for combo in m.CATALOG.COMBINATIONS:
        r = m._run(python, tuple(combo), tmp)
        r["expected"], r["ok"] = "caught", r["status"] == "caught"
        res.append(r)
        print(json.dumps({"id": "+".join(r["ids"]), "status": r["status"], "ok": r["ok"], "detail": r["detail"]},
                         ensure_ascii=False), flush=True)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
bad = ["+".join(r["ids"]) for r in res if not r["ok"]]
summary = {"total": len(res), "caught": sum(r["ok"] for r in res), "not_caught": len(bad), "failed_expectations": bad}
out.write_text(json.dumps({"summary": summary, "results": res}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("SUMMARY " + json.dumps(summary, ensure_ascii=False))
sys.exit(1 if bad else 0)
PYEOF
  RC=$?
elif [ "$IDS" = all ]; then
  "$PY" tests/mutations/run.py -j "$JOBS" --python "$PY" --out "$OUT/breaks.json" > "$OUT/breaks.log" 2>&1
  RC=$?
else
  "$PY" tests/mutations/run.py --only "$IDS" -j "$JOBS" --python "$PY" --out "$OUT/breaks.json" > "$OUT/breaks.log" 2>&1
  RC=$?
fi
set -e
tail -1 "$OUT/breaks.log"
{ echo "finished: $(date -u +%FT%TZ)"; echo "run.py exit: $RC"
  if [ -s "$OUT/breaks.json" ]; then
    "$PY" - "$OUT/breaks.json" <<'PYEOF'
import json, sys
rows = json.load(open(sys.argv[1], encoding="utf-8")).get("results", [])
odd = ["+".join(r["ids"]) for r in rows if r["status"] == "caught" and "FAILED tests/" not in r["detail"]]
print("caught by an error, not by a test of its own name: " + (", ".join(odd) if odd else "none"))
PYEOF
  else
    echo "no breaks.json was written - see breaks.log"
  fi; } | tee -a "$OUT/breaks.meta.txt"
exit $RC
