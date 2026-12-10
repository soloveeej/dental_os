#!/bin/bash
# usage: root_tests.sh <tree> <log> [root test files...]   (no files: every tests/test_*.py of the repository)
#
# The repository's own tests (tests/ at the root of <tree>), one file at a time under the shared lock, with every
# package's src of that tree first on PYTHONPATH (dental-photo has its own environment and is left out).
# The log belongs to ONE state of the tree, exactly as in files.sh: its first line names the state, a call on the same
# state continues the log (rc=0 and rc=5 files are not run again), a call on a changed tree is refused with exit 3.
#
# Environment: AUDIT_DIR (required: the lock is $AUDIT_DIR/pytest.lock), REPO (the clone whose .venv is used; default:
#   the clone this script lies in, else /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python).
# Exit status: 0 every file of this call passed; 1 a file failed - "FAILED: <files>" and <log>.<file>.fail;
#   2 wrong arguments, no such tree or no Python; 3 the log is of another state of the tree.
: "${AUDIT_DIR:?set AUDIT_DIR to the working folder of this session}"
[ $# -ge 2 ] || { sed -n '2,2p' "$0"; exit 2; }
WT=$1; LOG=$2; shift 2
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || echo /home/claude/dental_os)}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
[ -x "$VENV_PY" ] || { echo "no Python at $VENV_PY: run 'uv sync --all-packages' in $REPO, or set REPO or VENV_PY" >&2; exit 2; }
mkdir -p "$AUDIT_DIR" && AUDIT_DIR=$(cd "$AUDIT_DIR" && pwd) || exit 2
LOCK=$AUDIT_DIR/pytest.lock
case "$LOG" in /*) ;; *) LOG="$PWD/$LOG" ;; esac
ASKED=$WT
WT=$(cd "$WT" 2>/dev/null && pwd) || { echo "no such tree: $ASKED" >&2; exit 2; }
cd "$WT" || exit 2
[ -d tests ] || { echo "no tests/ in $WT" >&2; exit 2; }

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
  echo "# tree $ID tests of the repository at $(git -C "$WT" rev-parse --short HEAD 2>/dev/null || echo no-commit)" > "$LOG"
fi

PP=$(ls -d "$WT"/packages/*/src | grep -v dental-photo | paste -sd:)
files=("$@"); [ ${#files[@]} -eq 0 ] && files=(tests/test_*.py)
bad=""; ran=0
for f in "${files[@]}"; do
  grep -qE "^$f rc=(0|5) " "$LOG" && continue
  t0=$(date +%s); ran=$((ran + 1))
  out=$(flock "$LOCK" env MALLOC_ARENA_MAX=2 PYTHONPATH="$PP" DENTALCT_CONFIG="$WT/packages/dental-ct/configs" \
        nice -n 5 timeout 3000 "$VENV_PY" -m pytest "$f" -q -p no:cacheprovider \
        -o addopts= -W ignore -m "not slow" -p no:logging --tb=short 2>&1)
  rc=$?
  summary=$(printf '%s\n' "$out" | grep -E "passed|failed|error|skipped|deselected|no tests ran" | tail -1)
  echo "$f rc=$rc $(( $(date +%s) - t0 ))s :: $summary" >> "$LOG"
  if [ $rc -ne 0 ] && [ $rc -ne 5 ]; then printf '%s\n' "$out" | tail -120 > "$LOG.$(basename "$f").fail"; bad="$bad $f"; fi
done
echo "DONE $(date -u +%FT%TZ) asked ${#files[@]}, run now $ran" >> "$LOG"
[ -z "$bad" ] || { echo "FAILED:$bad" >&2; exit 1; }
