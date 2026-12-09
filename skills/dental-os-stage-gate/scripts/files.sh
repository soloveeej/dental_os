#!/bin/bash
# usage: files.sh <worktree> <log> [test files...]   (no files: every tests/test_*.py of the package)
# One pytest process per test file of packages/$PKG of that worktree, under the shared lock (one run at a time: two
# parallel runs do not fit a small machine's memory), resumable: a file the log already shows with rc=0 is not run
# again (a restart of the container stops background runs).  A failing file's last 80 lines go to <log>.<file>.fail.
# Environment: AUDIT_DIR (required: the session's scratch folder, the lock is $AUDIT_DIR/pytest.lock),
#   PKG (default dental-ct), REPO (default /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python),
#   FILE_TIMEOUT (seconds per file, default 1800), MARK (pytest -m, default "not slow"),
#   EXTRA_ENV="K=V K2=V2" (more environment for the tests, e.g. DENTALCT_DCMJS=<node_modules with dcmjs>).
: "${AUDIT_DIR:?set AUDIT_DIR to the scratch folder of this session}"
WT=$1; LOG=$2; shift 2
PKG=${PKG:-dental-ct}
REPO=${REPO:-/home/claude/dental_os}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
LOCK=$AUDIT_DIR/pytest.lock
cd "$WT/packages/$PKG" || exit 2
touch "$LOG"
CFG=()
[ "$PKG" = dental-ct ] && CFG=("DENTALCT_CONFIG=$WT/packages/dental-ct/configs")
files=("$@"); [ ${#files[@]} -eq 0 ] && files=(tests/test_*.py)
bad=""
for f in "${files[@]}"; do
  grep -q "^$f rc=0 " "$LOG" && continue
  t0=$(date +%s)
  out=$(flock "$LOCK" env $EXTRA_ENV "${CFG[@]}" MALLOC_ARENA_MAX=2 PYTHONPATH="$WT/packages/$PKG/src" \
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
echo "DONE $(date -u +%FT%TZ)" >> "$LOG"
# exit status: 0 every file of this call passed (rc=5: nothing selected), 1 a file failed - its name and <log>.<file>.fail
[ -z "$bad" ] || { echo "FAILED:$bad" >&2; exit 1; }
