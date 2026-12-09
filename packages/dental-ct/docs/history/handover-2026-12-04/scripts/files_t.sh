#!/bin/bash
# usage: files.sh <worktree> <log> [test files...]   (no files: every tests/test_*.py)
# Like per_file.sh, but resumable: a file the log already shows with rc=0 is not run again (a container restart stops
# background runs).  Extra environment for the tests: EXTRA_ENV="K=V K2=V2".
WT=$1; LOG=$2; shift 2
LOCK=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock
cd "$WT/packages/dental-ct" || exit 2
touch "$LOG"
files=("$@"); [ ${#files[@]} -eq 0 ] && files=(tests/test_*.py)
for f in "${files[@]}"; do
  grep -q "^$f rc=0 " "$LOG" && continue
  t0=$(date +%s)
  out=$(flock "$LOCK" env $EXTRA_ENV MALLOC_ARENA_MAX=2 PYTHONPATH="$WT/packages/dental-ct/src" \
        DENTALCT_CONFIG="$WT/packages/dental-ct/configs" nice -n 5 python3 -c 'import resource, subprocess, sys
r = subprocess.call(sys.argv[1:])
print("maxrss_mb=%d" % (resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024))
sys.exit(r)' timeout ${FILE_TIMEOUT:-1800} /home/claude/dental_os/.venv/bin/python -m pytest "$f" -q -p no:cacheprovider -o addopts= \
        -W ignore -m "not slow" -p no:logging --tb=short 2>&1)
  rc=$?
  summary=$(printf '%s\n' "$out" | grep -E "passed|failed|error|skipped|deselected|no tests ran" | tail -1)
  mem=$(printf '%s\n' "$out" | grep -o "maxrss_mb=[0-9]*" | tail -1)
  echo "$f rc=$rc $(( $(date +%s) - t0 ))s $mem :: $summary" >> "$LOG"
  if [ $rc -ne 0 ] && [ $rc -ne 5 ]; then printf '%s\n' "$out" | tail -80 > "$LOG.$(basename "$f").fail"; fi
done
echo "DONE $(date -u +%FT%TZ)" >> "$LOG"
