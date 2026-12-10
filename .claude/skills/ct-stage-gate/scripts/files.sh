#!/bin/bash
# usage: files.sh <tree> <log> [test files...]
#   <tree>  a clone or a worktree of the repository; the tests run are those of <tree>/packages/$PKG
#   <log>   a file OUTSIDE the tree (its folder is made if it is not there)
#   files   named from the package folder, e.g. tests/test_report.py; none: every tests/test_*.py of the package
#           (the top level of tests/ only)
#
# One pytest process per test file, under the shared lock: one run at a time, two parallel runs do not fit a small
# machine's memory.  The code under test is the tree's own - every package's src of that tree is first on PYTHONPATH,
# the package under test first of all - and never the editable install of the clone the Python comes from (a package
# that keeps its code elsewhere than src/ would still come from that install).
#
# A log belongs to ONE state of the tree and ONE set of settings.  Its first line names them: a hash of the content
# of every file git tracks or would add (a commit of the same content does not change it; an edit, a rebase onto other
# commits or a new file does), the package, MARK, EXTRA_ENV and the Python (its path: a re-synced .venv is not seen).
# A call with the same log on the same state and settings continues it: a file the log shows with rc=0 or rc=5 is not
# run again (a restart of the container stops background runs).  Anything else is refused with exit 3: name a new
# log, so a log never mixes two states.  The tree is hashed again after every file: a change DURING the run ends the
# run with a "TREE CHANGED" line and exit 3.
#
# Environment: PKG (default dental-ct), REPO (the clone whose .venv is used; default: the clone this script lies in,
#   else /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python), PYTEST_LOCK (the lock every runner of
#   these skills takes; default: pytest.lock in the venv's folder, so all runs with this Python wait for one another),
#   FILE_TIMEOUT (seconds per file, default 1800), MARK (pytest -m, default "not slow"), EXTRA_ENV="K=V K2=V2" (more
#   environment for the tests, e.g. DENTALCT_DCMJS=<node_modules with dcmjs> or TMPDIR=<a folder with room>).
# Exit status: 0 every file of this call passed (rc=5 in the log: nothing was selected in the file); 1 a file failed -
#   "FAILED: <files>" and the last lines of its output in <log>.<file>.fail (renamed to .fail.then-passed if a later
#   call passes it); 2 wrong arguments, no such tree or test file, no Python, the log inside the tree; 3 the log is
#   of another state or of other settings, or the tree changed during the run.
[ $# -ge 2 ] || { sed -n '2,6p' "$0"; exit 2; }
WT=$1; LOG=$2; shift 2
PKG=${PKG:-dental-ct}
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
cd "$WT/packages/$PKG" 2>/dev/null || { echo "no packages/$PKG in $WT" >&2; exit 2; }
files=("$@"); [ ${#files[@]} -eq 0 ] && files=(tests/test_*.py)
for f in "${files[@]}"; do
  [ -f "$f" ] || { echo "no test file $f in packages/$PKG of $WT (name files from the package folder: tests/test_x.py)" >&2; exit 2; }
done
mkdir -p "$(dirname "$LOG")" || exit 2
: >> "$LOCK" 2>/dev/null || { echo "cannot write the lock $LOCK: set PYTEST_LOCK to a file you can write" >&2; exit 2; }

tree_id() {   # a hash of the content of every file git tracks or would add; "no-git" for a tree git does not know
  git -C "$WT" rev-parse --git-dir >/dev/null 2>&1 || { echo no-git; return; }
  # sorted by path: the same files give the same hash whether git tracks them already or would only add them
  (cd "$WT" && git ls-files -z --cached --others --exclude-standard | LC_ALL=C sort -zu | xargs -0 -r sha256sum 2>/dev/null) | sha256sum | cut -c1-12
}
ID=$(tree_id)
SET="packages/$PKG mark=[${MARK:-not slow}] env=[${EXTRA_ENV:-}] python=[$VENV_PY]"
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

PP="$WT/packages/$PKG/src:$(ls -d "$WT"/packages/*/src 2>/dev/null | grep -v dental-photo | paste -sd:)"
CFG=()
[ -d "$WT/packages/dental-ct/configs" ] && CFG=("DENTALCT_CONFIG=$WT/packages/dental-ct/configs")
bad=""; ran=0
for f in "${files[@]}"; do
  grep -qE "^$f rc=(0|5) " "$LOG" && continue
  t0=$(date +%s); ran=$((ran + 1))
  out=$(flock "$LOCK" env $EXTRA_ENV "${CFG[@]}" MALLOC_ARENA_MAX=2 PYTHONPATH="$PP" \
        nice -n 5 python3 -c 'import resource, subprocess, sys
r = subprocess.call(sys.argv[1:])
print("maxrss_mb=%d" % (resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024))
sys.exit(r)' timeout ${FILE_TIMEOUT:-1800} "$VENV_PY" -m pytest "$f" -q -p no:cacheprovider -o addopts= \
        -W ignore -m "${MARK:-not slow}" -p no:logging --tb=short 2>&1)
  rc=$?
  summary=$(printf '%s\n' "$out" | grep -E "passed|failed|error|skipped|deselected|no tests ran" | tail -1)
  mem=$(printf '%s\n' "$out" | grep -o "maxrss_mb=[0-9]*" | tail -1)
  echo "$f rc=$rc $(( $(date +%s) - t0 ))s $mem :: $summary" >> "$LOG"
  fail="$LOG.$(basename "$f").fail"
  if [ $rc -ne 0 ] && [ $rc -ne 5 ]; then printf '%s\n' "$out" | tail -80 > "$fail"; bad="$bad $f"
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
