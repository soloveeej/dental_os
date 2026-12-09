#!/bin/bash
# usage: per_file.sh <worktree> <logname> [extra env assignments...]
# Runs every dental-ct test file in its own pytest process, one at a time, each under the shared lock (one heavy
# process on the machine at a time), and writes one summary line per file with the process's peak memory.
WT=$1; LOG=$2; shift 2
LOCK=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock
cd "$WT/packages/dental-ct" || exit 2
: > "$LOG"
start=$(date +%s)
for f in tests/test_*.py; do
  t0=$(date +%s)
  out=$(flock "$LOCK" env "$@" PYTHONPATH="$WT/packages/dental-ct/src" DENTALCT_CONFIG="$WT/packages/dental-ct/configs" \
        nice -n 5 python3 -c 'import resource, subprocess, sys
r = subprocess.call(sys.argv[1:])
print("maxrss_mb=%d" % (resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024))
sys.exit(r)' /home/claude/dental_os/.venv/bin/python -m pytest "$f" -q -p no:cacheprovider -o addopts= \
        -W ignore -m "not slow" -p no:logging --tb=short 2>&1)
  rc=$?
  summary=$(printf '%s\n' "$out" | grep -E "passed|failed|error|skipped|deselected|no tests ran" | tail -1)
  mem=$(printf '%s\n' "$out" | grep -o "maxrss_mb=[0-9]*" | tail -1)
  echo "$f rc=$rc $(( $(date +%s) - t0 ))s $mem :: $summary" >> "$LOG"
  if [ $rc -ne 0 ] && [ $rc -ne 5 ]; then printf '%s\n' "$out" | tail -60 > "$LOG.$(basename "$f").fail"; fi
done
echo "TOTAL $(( $(date +%s) - start ))s" >> "$LOG"
