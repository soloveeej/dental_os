#!/usr/bin/env bash
# The checks a dental-seg change passes before its commit, each to its own log, with a summary at the end:
#   notorch  uv run pytest packages/dental-seg/tests -m "not slow"        (the monorepo's default environment)
#   torch    python3 -m pytest -m "not slow" tests, from the package      (only if this Python has torch)
#   root     uv run pytest tests                                          (the repository's contracts and the guard)
#   docs     build_docs.py ("all checks passed") and the schema self-test
# Usage, from the repository root:
#   bash skills/dental-os-seg/scripts/seg_tests.sh <log-folder> [notorch|torch|root|docs ...]
# Without names it runs all four. The suites take tens of minutes on two CPUs: start it in the background and wait
# for the line "SEG_TESTS_DONE" in <log-folder>/summary.txt; never report a suite that has not finished as passed.
set -u
REPO="$(git rev-parse --show-toplevel)" || exit 1
cd "$REPO" || exit 1
PKG=packages/dental-seg
LOG="${1:?give a log folder outside the repository, for example the scratch folder of the session}"; shift || true
case "$(realpath -m "$LOG")/" in "$REPO"/*) echo "the log folder must be outside the repository"; exit 2;; esac
mkdir -p "$LOG"
WANT="${*:-notorch torch root docs}"
: > "$LOG/summary.txt"
note() { echo "$*" | tee -a "$LOG/summary.txt"; }
last() { grep -E "passed|failed|error|no tests ran" "$1" | tail -1; }

for s in $WANT; do
  case "$s" in
    notorch)
      uv run pytest -q -p no:cacheprovider "$PKG/tests" -m "not slow" > "$LOG/notorch.log" 2>&1
      rc=$?
      uv run python -c "import torch" 2>/dev/null \
        && uvt="  [WARNING: the uv environment HAS torch - this run is not the one without torch]" || uvt=""
      note "notorch  exit $rc  $(last "$LOG/notorch.log")$uvt";;
    torch)
      if python3 -c "import torch" 2>/dev/null; then
        (cd "$PKG" && python3 -m pytest -q -p no:cacheprovider -m "not slow" tests) > "$LOG/torch.log" 2>&1
        note "torch    exit $?  $(last "$LOG/torch.log")  [models: $(ls "$PKG/models"/*.pt 2>/dev/null | wc -l) file(s)]"
      else
        note "torch    NOT RUN: python3 has no torch (python3 -m pip install --break-system-packages -e \"$PKG[train,dev]\")"
      fi;;
    root)
      uv run pytest -q -p no:cacheprovider tests > "$LOG/root.log" 2>&1
      note "root     exit $?  $(last "$LOG/root.log")";;
    docs)
      (cd "$PKG" && python3 -I docs/phase0/tools/build_docs.py) > "$LOG/docs.log" 2>&1
      note "docs     exit $?  $(tail -1 "$LOG/docs.log")"
      (cd "$PKG" && uv run python -m dentalseg.validate --self-test tests/data/schema) > "$LOG/schema.log" 2>&1
      note "schema   exit $?  $(tail -1 "$LOG/schema.log")";;
    *) note "unknown suite: $s";;
  esac
done
note "SEG_TESTS_DONE $(git rev-parse --short HEAD)$([ -z "$(git status --porcelain)" ] || echo ' + uncommitted changes')"
