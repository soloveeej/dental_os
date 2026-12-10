#!/bin/bash
# usage: files.sh <tree> <log> [test files...]   (no files: every tests/test_*.py of the package)
#
# One pytest process per test file of packages/$PKG of that tree (a clone or a worktree), under the shared lock: one
# run at a time, two parallel runs do not fit a small machine's memory.  The code under test is the tree's own - every
# package's src of that tree is first on PYTHONPATH, the package under test first of all - and never the editable
# install of the clone the Python comes from.
#
# A log belongs to ONE state of the tree.  Its first line names that state: a hash of the content of every file git
# tracks or would add (a commit of the same content does not change it; an edit, a rebase onto other commits or a new
# file does).  A call with the same log on the same state continues it: a file the log shows with rc=0 or rc=5 is not
# run again (a restart of the container stops background runs).  A call on a CHANGED tree is refused with exit 3:
# name a new log, so a log never mixes two states of the code.
#
# Environment: AUDIT_DIR (required: the session's working folder for this work; the lock is $AUDIT_DIR/pytest.lock),
#   PKG (default dental-ct), REPO (the clone whose .venv is used; default: the clone this script lies in, else
#   /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python), FILE_TIMEOUT (seconds per file, default 1800),
#   MARK (pytest -m, default "not slow"), EXTRA_ENV="K=V K2=V2" (more environment for the tests, e.g.
#   DENTALCT_DCMJS=<node_modules with dcmjs>).
# Exit status: 0 every file of this call passed (rc=5 in the log: nothing was selected in the file); 1 a file failed -
#   "FAILED: <files>" and the last lines of its output in <log>.<file>.fail; 2 wrong arguments, no such tree or no
#   Python; 3 the log is of another state of the tree.
: "${AUDIT_DIR:?set AUDIT_DIR to the working folder of this session}"
[ $# -ge 2 ] || { sed -n '2,3p' "$0"; exit 2; }
WT=$1; LOG=$2; shift 2
PKG=${PKG:-dental-ct}
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || echo /home/claude/dental_os)}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
[ -x "$VENV_PY" ] || { echo "no Python at $VENV_PY: run 'uv sync --all-packages' in $REPO, or set REPO or VENV_PY" >&2; exit 2; }
mkdir -p "$AUDIT_DIR" && AUDIT_DIR=$(cd "$AUDIT_DIR" && pwd) || exit 2
LOCK=$AUDIT_DIR/pytest.lock
case "$LOG" in /*) ;; *) LOG="$PWD/$LOG" ;; esac
ASKED=$WT
WT=$(cd "$WT" 2>/dev/null && pwd) || { echo "no such tree: $ASKED" >&2; exit 2; }
cd "$WT/packages/$PKG" 2>/dev/null || { echo "no packages/$PKG in $WT" >&2; exit 2; }

tree_id() {   # a hash of the content of every file git tracks or would add; "no-git" for a tree git does not know
  git -C "$WT" rev-parse --git-dir >/dev/null 2>&1 || { echo no-git; return; }
  (cd "$WT" && git ls-files -z --cached --others --exclude-standard | xargs -0 -r sha256sum 2>/dev/null) | sha256sum | cut -c1-12
}
ID=$(tree_id)
[ "$ID" = no-git ] && echo "note: $WT is not a git tree - a change of it is not seen: take a new log after every change" >&2
if [ -s "$LOG" ]; then
  was=$(sed -n '1s/^# tree \([^ ]*\).*/\1/p' "$LOG")
  if [ "$was" != "$ID" ]; then
    echo "the log is of another state of the tree (${was:-no tree line}; now $ID): name a new log - $LOG" >&2
    exit 3
  fi
else
  echo "# tree $ID packages/$PKG at $(git -C "$WT" rev-parse --short HEAD 2>/dev/null || echo no-commit)" > "$LOG"
fi

PP="$WT/packages/$PKG/src:$(ls -d "$WT"/packages/*/src 2>/dev/null | grep -v dental-photo | paste -sd:)"
CFG=()
[ -d "$WT/packages/dental-ct/configs" ] && CFG=("DENTALCT_CONFIG=$WT/packages/dental-ct/configs")
files=("$@"); [ ${#files[@]} -eq 0 ] && files=(tests/test_*.py)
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
  if [ $rc -ne 0 ] && [ $rc -ne 5 ]; then printf '%s\n' "$out" | tail -80 > "$LOG.$(basename "$f").fail"; bad="$bad $f"; fi
done
echo "DONE $(date -u +%FT%TZ) asked ${#files[@]}, run now $ran" >> "$LOG"
[ -z "$bad" ] || { echo "FAILED:$bad" >&2; exit 1; }
