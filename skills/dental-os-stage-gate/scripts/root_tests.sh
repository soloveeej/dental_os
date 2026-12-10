#!/bin/bash
# usage: root_tests.sh <tree> <log> [root test files...]
#   <tree>  a clone or a worktree of the repository; <log> a file OUTSIDE the tree
#   files   named from the root of the tree, e.g. tests/test_ct_skills.py; none: every tests/test_*.py of the root
#
# The repository's own tests (tests/ at the root of <tree>), one file at a time under the shared lock, with every
# package's src of that tree first on PYTHONPATH (dental-photo has its own environment and is left out).
# The log belongs to ONE state of the tree and ONE set of settings, exactly as in files.sh: its first line names them,
# a call on the same state continues the log (rc=0 and rc=5 files are not run again), a call on a changed tree or with
# other settings is refused with exit 3, and a change of the tree during the run ends it with "TREE CHANGED", exit 3.
#
# Environment: REPO (the clone whose .venv is used; default: the clone this script lies in, else
#   /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python), PYTEST_LOCK (default: pytest.lock in the venv's
#   folder - the lock files.sh takes), FILE_TIMEOUT (seconds per file, default 3000), EXTRA_ENV="K=V" (more
#   environment for the tests).
# Exit status: 0 every file of this call passed; 1 a file failed - "FAILED: <files>" and <log>.<file>.fail;
#   2 wrong arguments, no such tree or test file, no Python, the log inside the tree; 3 the log is of another state
#   or of other settings, or the tree changed during the run.
[ $# -ge 2 ] || { sed -n '2,4p' "$0"; exit 2; }
WT=$1; LOG=$2; shift 2
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || echo /home/claude/dental_os)}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
case "$VENV_PY" in /*) ;; *) VENV_PY="$PWD/$VENV_PY" ;; esac
[ -x "$VENV_PY" ] || { echo "no Python at $VENV_PY: run 'uv sync --all-packages' in $REPO, or set REPO or VENV_PY" >&2; exit 2; }
LOCK=${PYTEST_LOCK:-$(dirname "$(dirname "$VENV_PY")")/pytest.lock}
case "$LOCK" in /*) ;; *) LOCK="$PWD/$LOCK" ;; esac
case "$LOG" in /*) ;; *) LOG="$PWD/$LOG" ;; esac
[ "$(dirname "$LOG")" != / ] || { echo "the log would lie in the root folder ($LOG): is the variable naming its folder unset?" >&2; exit 2; }
ASKED=$WT
WT=$(cd "$WT" 2>/dev/null && pwd) || { echo "no such tree: $ASKED" >&2; exit 2; }
case "$LOG" in "$WT"/*) echo "the log must lie outside the tree it describes (a log inside it changes the tree): $LOG" >&2; exit 2 ;; esac
cd "$WT" || exit 2
[ -d tests ] || { echo "no tests/ in $WT" >&2; exit 2; }
files=("$@"); [ ${#files[@]} -eq 0 ] && files=(tests/test_*.py)
for f in "${files[@]}"; do
  case "$f" in tests/*) ;; *) echo "not a test of the repository's root: $f (a package's tests run with files.sh)" >&2; exit 2 ;; esac
  [ -f "$f" ] || { echo "no test file $f in $WT (name files from the root of the tree: tests/test_x.py)" >&2; exit 2; }
done
mkdir -p "$(dirname "$LOG")" || exit 2
: >> "$LOCK" 2>/dev/null || { echo "cannot write the lock $LOCK: set PYTEST_LOCK to a file you can write" >&2; exit 2; }

tree_id() {   # a hash of the content of every file git tracks or would add; "no-git" for a tree git does not know
  git -C "$WT" rev-parse --git-dir >/dev/null 2>&1 || { echo no-git; return; }
  # sorted by path: the same files give the same hash whether git tracks them already or would only add them
  (cd "$WT" && git ls-files -z --cached --others --exclude-standard | LC_ALL=C sort -zu | xargs -0 -r sha256sum 2>/dev/null) | sha256sum | cut -c1-12
}
ID=$(tree_id)
SET="tests of the repository env=[${EXTRA_ENV:-}] python=[$VENV_PY]"
[ "$ID" = no-git ] && echo "note: $WT is not a git tree - a change of it is not seen: take a new log after every change" >&2
if [ -s "$LOG" ]; then
  was=$(sed -n '1s/^# tree \(.*\) at [^ ]*$/\1/p' "$LOG")
  if [ "$was" != "$ID $SET" ]; then
    { echo "the log is of another state of the tree or of other settings: name a new log - $LOG"
      echo "  the log: ${was:-$(sed -n 1p "$LOG")}"
      echo "  now:     $ID $SET"; } >&2
    exit 3
  fi
  if grep -q '^TREE CHANGED' "$LOG"; then
    echo "the log is of another state of the tree: it records a change during its own run - name a new log - $LOG" >&2
    exit 3
  fi
else
  echo "# tree $ID $SET at $(git -C "$WT" rev-parse --short HEAD 2>/dev/null || echo no-commit)" > "$LOG"
fi
echo "# asked ${#files[@]}: ${files[*]}" >> "$LOG"

PP=$(ls -d "$WT"/packages/*/src | grep -v dental-photo | paste -sd:)
bad=""; ran=0
for f in "${files[@]}"; do
  grep -qE "^$f rc=(0|5) " "$LOG" && continue
  t0=$(date +%s); ran=$((ran + 1))
  out=$(flock "$LOCK" env $EXTRA_ENV MALLOC_ARENA_MAX=2 PYTHONPATH="$PP" DENTALCT_CONFIG="$WT/packages/dental-ct/configs" \
        nice -n 5 timeout ${FILE_TIMEOUT:-3000} "$VENV_PY" -m pytest "$f" -q -p no:cacheprovider \
        -o addopts= -W ignore -m "not slow" -p no:logging --tb=short 2>&1)
  rc=$?
  summary=$(printf '%s\n' "$out" | grep -E "passed|failed|error|skipped|deselected|no tests ran" | tail -1)
  echo "$f rc=$rc $(( $(date +%s) - t0 ))s :: $summary" >> "$LOG"
  fail="$LOG.$(basename "$f").fail"
  if [ $rc -ne 0 ] && [ $rc -ne 5 ]; then printf '%s\n' "$out" | tail -120 > "$fail"; bad="$bad $f"
  elif [ -f "$fail" ]; then mv -f "$fail" "$fail.then-passed"; fi
  now=$(tree_id)
  if [ "$now" != "$ID" ]; then
    echo "TREE CHANGED $(date -u +%FT%TZ) during or after $f: $ID -> $now; the lines above do not describe one state" >> "$LOG"
    echo "the tree changed during the run ($ID -> $now, seen after $f): this log proves nothing about one state - run again into a new log" >&2
    exit 3
  fi
done
echo "DONE $(date -u +%FT%TZ) asked ${#files[@]}, run now $ran" >> "$LOG"
[ -z "$bad" ] || { echo "FAILED:$bad" >&2; exit 1; }
