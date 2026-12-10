#!/usr/bin/env bash
# The checks a dental-seg change passes before its commit, each to its own log, with a summary at the end:
#   notorch  uv run pytest packages/dental-seg/tests -m "not slow"        (the monorepo's default environment)
#   torch    python3 -m pytest -m "not slow" tests, from the package      (only if this Python has torch)
#   root     uv run pytest tests                                          (the repository's contracts and the guard)
#   docs     build_docs.py ("all checks passed"), then the schema self-test (its own line "schema" and schema.log)
# Usage, from the repository root:
#   bash skills/dental-os-seg/scripts/seg_tests.sh <log-folder> [notorch|torch|root|docs ...] > <console file> 2>&1
# Without names it runs all four. The suites take tens of minutes on two CPUs: start it in the background and wait
# for a line with "SEG_TESTS_DONE" in the console file - every way this script ends prints one there (and, once the
# suites ran, in <log-folder>/summary.txt). That line only says the script ended: it names the suites that did not
# pass, and the exit code is 0 only when every suite it ran passed (1 - a suite did not pass or was not run; 2 -
# nothing ran: no log folder, a log folder inside the repository, not a clone). A suite that was not run ("NOT RUN")
# is not a passed one; "notorch" in a uv environment that has torch is not the run without torch and does not pass.
# What it changes: `uv run` first syncs the uv environment to the lock (packages added to it by hand - torch, a
# browser for another package's tests - are removed by that), and "docs" runs a generator that writes the package's
# docs/requirements/, docs/risk_register.* and src/dentalseg/data/edge_cases.json anew from their data files - the
# same bytes when the data did not change, so afterwards `git status` must show no file you did not edit yourself.
# <log-folder>/summary.txt is written anew by each run; the logs of suites not named this time stay from before.
set -u
stop() { echo "SEG_TESTS_DONE - NOT RUN: $*"; exit 2; }
[ $# -ge 1 ] || stop "give a log folder outside the repository, for example the scratch folder of the session"
real() { python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$1"; }
LOG="$(real "$1")" || stop "python3 is needed"          # resolved here, before the cd below: a relative path is the caller's
shift
REPO="$(git rev-parse --show-toplevel 2>/dev/null)" || stop "run it inside the clone of dental_os"
REPO="$(real "$REPO")"
cd "$REPO" || stop "cannot enter $REPO"
PKG=packages/dental-seg
[ -d "$PKG/tests" ] || stop "not a dental_os clone: $REPO"
case "$LOG/" in "$REPO"/*) stop "the log folder must be outside the repository ($LOG is inside $REPO)";; esac
mkdir -p "$LOG" 2>/dev/null || stop "cannot create the log folder $LOG"
WANT="${*:-notorch torch root docs}"
: > "$LOG/summary.txt"
BAD=""
note() { echo "$*" | tee -a "$LOG/summary.txt"; }
last() { grep -E "passed|failed|error|no tests ran" "$1" | tail -1; }
mark() { [ "$2" = 0 ] || BAD="$BAD $1"; }          # mark <suite> <exit code>

for s in $WANT; do
  case "$s" in
    notorch)
      uv run pytest -q -p no:cacheprovider "$PKG/tests" -m "not slow" > "$LOG/notorch.log" 2>&1
      rc=$?; mark notorch $rc
      uvt=""
      if uv run python -c "import torch" 2>/dev/null; then
        uvt="  [the uv environment HAS torch - this run is NOT the one without torch]"
        BAD="$BAD notorch(the-uv-environment-has-torch)"
      fi
      note "notorch  exit $rc  $(last "$LOG/notorch.log")$uvt";;
    torch)
      if python3 -c "import torch" 2>/dev/null; then
        (cd "$PKG" && python3 -m pytest -q -p no:cacheprovider -m "not slow" tests) > "$LOG/torch.log" 2>&1
        rc=$?; mark torch $rc
        note "torch    exit $rc  $(last "$LOG/torch.log")  [models: $(ls "$PKG/models"/*.pt 2>/dev/null | wc -l) file(s)]"
      else
        BAD="$BAD torch(not-run)"
        note "torch    NOT RUN: python3 has no torch (python3 -m pip install --break-system-packages -e \"$PKG[train,dev]\")"
      fi;;
    root)
      uv run pytest -q -p no:cacheprovider tests > "$LOG/root.log" 2>&1
      rc=$?; mark root $rc
      note "root     exit $rc  $(last "$LOG/root.log")";;
    docs)
      (cd "$PKG" && python3 -I docs/phase0/tools/build_docs.py) > "$LOG/docs.log" 2>&1
      rc=$?; mark docs $rc
      note "docs     exit $rc  $(tail -1 "$LOG/docs.log")"
      (cd "$PKG" && uv run python -m dentalseg.validate --self-test tests/data/schema) > "$LOG/schema.log" 2>&1
      rc=$?; mark schema $rc
      note "schema   exit $rc  $(tail -1 "$LOG/schema.log")";;
    *) BAD="$BAD $s(unknown)"; note "unknown suite: $s (the names are notorch, torch, root, docs; the schema self-test runs with docs)";;
  esac
done
state="$(git rev-parse --short HEAD)$([ -z "$(git status --porcelain)" ] || echo ' + uncommitted changes')"
if [ -z "$BAD" ]; then
  note "SEG_TESTS_DONE $state - every suite run here passed: $WANT"
  exit 0
fi
note "SEG_TESTS_DONE $state - NOT PASSED:$BAD"
exit 1
