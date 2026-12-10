#!/bin/bash
# The tests of the platform (packages/dental-case, packages/dental-face, apps/patient-viewer, the repository's own)
# started the way that works here: the clone's .venv interpreter, a temporary folder of the run's own, a passed
# test's folder removed, the made scans kept between runs. Run it anywhere inside the clone; long runs - in the
# background, and wait for the line exit=<code> at the end of the log.
#
# usage: run_tests.sh case|slow|face|viewer|repo|contracts|guard [LOG_DIR]
#        run_tests.sh quick <pytest target> [LOG_DIR]
#   case       packages/dental-case/tests without its slowest test (the larger part of an hour)
#   slow       that slowest test alone, `every_combination` (some two hours)
#   face       packages/dental-face/tests (minutes)
#   viewer     apps/patient-viewer/tests: the page and, in headless Chrome, the browser tests (half an hour or more)
#   repo       the repository's tests/ (contracts between the packages, the guard, the skills' rules)
#   contracts  tests/test_case_contracts.py alone: does the platform still read what the modules write
#   guard      scripts/guard_private_files.py over the changed and the new files (not yet committed)
#   quick T    one target, e.g. packages/dental-case/tests/test_lenses.py or <file>::<test>
# LOG_DIR: a folder OUTSIDE the clone (default ${TMPDIR:-/tmp}/dental-case-runs). The log is
#   LOG_DIR/dental_case_<what>.log - a few last lines of the run and `exit=<code>`; the whole output is beside it
#   (*.full.log), with the name and the reason of every skipped test (`-rs`). The log of an earlier run of the
#   same kind is overwritten at the start; while a run of a kind goes, a second one of that kind in the same LOG_DIR
#   is refused (they would delete each other's folders) - give it another LOG_DIR.
# Environment:
#   DENTAL_CASE_PHASE2_CACHE  the folder of the made scans and cases (default LOG_DIR/phase2-cache; the first run
#                             makes it and is slower; a folder made by another make_phantom_scans.py is refused
#                             by the tests - give a new one)
#   DENTAL_CASE_DEMO_CASE     optional, for `viewer`: <dir>/case made beforehand by
#                             packages/dental-case/scripts/make_demo_case.py (the tests copy it; without it they
#                             make their own)
#   TREE                      another tree to test instead of the clone (a copy made by `git archive`): its src
#                             folders go first on PYTHONPATH, and the script stops unless dentalcase is imported
#                             from it
# Exit status: the code of pytest as it is (0 passed, 1 a test failed, 2 interrupted or a collection error, 3 and 4
#   its own errors, 5 nothing collected); of this script: 64 wrong call, no environment or a run of this kind already
#   going in LOG_DIR; 65 the code under test would not be the tree's.
set -u
usage() { sed -n '7,16p' "$0"; exit 64; }
REPO=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "not inside a git clone: cd into the clone of dental_os" >&2; exit 64; }
what=${1:-}
case "$what" in case|slow|face|viewer|repo|contracts|guard|quick) ;; *) usage ;; esac
PY="$REPO/.venv/bin/python"       # `guard` runs with the python3 on the path and needs no environment
[ "$what" = guard ] || [ -x "$PY" ] || { echo "no $PY: run 'uv sync --all-packages' in $REPO" >&2; exit 64; }
if [ "$what" = quick ]; then target=${2:-}; [ -n "$target" ] || usage; LOG=${3:-${TMPDIR:-/tmp}/dental-case-runs}
else LOG=${2:-${TMPDIR:-/tmp}/dental-case-runs}; fi
case "$LOG" in /*) ;; *) LOG="$PWD/$LOG" ;; esac
ASKED=${TREE:-$REPO}; TREE=$(cd "$ASKED" 2>/dev/null && pwd) || { echo "no such tree: $ASKED" >&2; exit 64; }
case "$LOG" in "$TREE"|"$REPO"|"$TREE"/*|"$REPO"/*) echo "LOG_DIR must lie outside the tree (a log inside it changes the tree): $LOG" >&2; exit 64 ;; esac
if [ "$what" = guard ] && [ "$TREE" != "$REPO" ]; then
  echo "guard reads git's list of the changed and the new files: run it in the clone, without TREE" >&2; exit 64
fi
mkdir -p "$LOG" || exit 64
log="$LOG/dental_case_${what}.log"; full="${log%.log}.full.log"; lock="${log%.log}.pid"
if [ -f "$lock" ] && kill -0 "$(cat "$lock" 2>/dev/null)" 2>/dev/null; then
  echo "a '$what' run is going in $LOG (process $(cat "$lock")): wait for its exit= line, or give this one another LOG_DIR" >&2; exit 64
fi
echo $$ > "$lock"; trap 'rm -f "$lock"' EXIT
export DENTAL_CASE_PHASE2_CACHE=${DENTAL_CASE_PHASE2_CACHE:-$LOG/phase2-cache}
held="${DENTAL_CASE_PHASE2_CACHE%/}.lock"     # the mark of a breakage run (the bk tools of dental-os-case-breakages)
if [ "$what" != guard ] && [ -f "$held" ] && kill -0 "$(cat "$held" 2>/dev/null)" 2>/dev/null; then
  echo "the cache $DENTAL_CASE_PHASE2_CACHE is held by a breakage run (process $(cat "$held")), which rewrites it as it goes: give this run another cache" >&2; exit 64
fi
cd "$TREE" || exit 64
if [ "$TREE" != "$REPO" ]; then
  export PYTHONPATH="$TREE/packages/dental-case/src:$TREE/packages/dental-face/src${PYTHONPATH:+:$PYTHONPATH}"
  from=$("$PY" -c "import dentalcase, dentalface; print(dentalcase.__file__); print(dentalface.__file__)" 2>&1)
  case "$from" in "$TREE"/*$'\n'"$TREE"/*) ;; *) echo "the code under test would not be the tree's ($TREE): $from" >&2; exit 65 ;; esac
fi
# -rs: the short summary names every skipped test and its reason (a skip is 'not run', and the report must say which)
common=(-q -rs -p no:cacheprovider "--basetemp=$LOG/pt_$what" -o tmp_path_retention_policy=failed)
NOTE=""
{ date; echo "running: $what in $TREE (the whole output - $full)"; } > "$log"      # no exit= line while it runs
run() { "$@" > "$full" 2>&1; rc=$?; { date; [ -z "$NOTE" ] || echo "$NOTE"; grep -v UV_NATIVE_TLS "$full" | tail -15; echo "exit=$rc"; } > "$log"; }
case "$what" in
  case)      run "$PY" -m pytest packages/dental-case/tests -k "not every_combination" "${common[@]}" ;;
  slow)      run "$PY" -m pytest packages/dental-case/tests -k "every_combination" "${common[@]}" ;;
  face)      run "$PY" -m pytest packages/dental-face/tests "${common[@]}" ;;
  viewer)    python3 -c "import playwright" 2>/dev/null || NOTE="WARNING: the python3 on the path has no Playwright - the browser tests SKIP (a skip is 'not run', never 'passed'); Chrome is not checked here: read the SKIPPED lines of $full"
             [ -z "$NOTE" ] || echo "$NOTE" >&2
             run "$PY" -m pytest apps/patient-viewer/tests "${common[@]}" ;;
  repo)      run "$PY" -m pytest tests "${common[@]}" ;;
  contracts) run "$PY" -m pytest tests/test_case_contracts.py "${common[@]}" ;;
  quick)     run "$PY" -m pytest "$target" "${common[@]}" ;;
  guard)     files=()
             while IFS= read -r -d '' f; do [ -e "$f" ] && files+=("$f"); done < <( { git diff --name-only -z; git diff --name-only --cached -z; git ls-files -o --exclude-standard -z; } | sort -zu )
             if [ ${#files[@]} -eq 0 ]; then { date; echo "no changed or new file"; echo "exit=0"; } > "$log"
             else run python3 scripts/guard_private_files.py "${files[@]}"; sed -i "1a files checked: ${#files[@]}" "$log"; fi ;;
  *) usage ;;
esac
tail -6 "$log"; echo "log: $log"
exit "$(sed -n 's/^exit=//p' "$log" | tail -1)"
