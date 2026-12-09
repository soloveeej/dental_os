#!/bin/bash
# usage: root_tests.sh <worktree> <log> [root test files...]  - the repository's own tests (tests/), with every
# package's src of that worktree first on PYTHONPATH (dental-photo has its own environment and is left out), under the
# shared lock, one file at a time; resumable like files.sh.
WT=$1; LOG=$2; shift 2
LOCK=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock
cd "$WT" || exit 2
PP=$(ls -d "$WT"/packages/*/src | grep -v dental-photo | paste -sd:)
touch "$LOG"
files=("$@"); [ ${#files[@]} -eq 0 ] && files=(tests/test_*.py)
for f in "${files[@]}"; do
  grep -q "^$f rc=0 " "$LOG" && continue
  t0=$(date +%s)
  out=$(flock "$LOCK" env MALLOC_ARENA_MAX=2 PYTHONPATH="$PP" DENTALCT_CONFIG="$WT/packages/dental-ct/configs" \
        nice -n 5 timeout 3000 /home/claude/dental_os/.venv/bin/python -m pytest "$f" -q -p no:cacheprovider \
        -o addopts= -W ignore -m "not slow" -p no:logging --tb=short 2>&1)
  rc=$?
  summary=$(printf '%s\n' "$out" | grep -E "passed|failed|error|skipped|deselected|no tests ran" | tail -1)
  echo "$f rc=$rc $(( $(date +%s) - t0 ))s :: $summary" >> "$LOG"
  if [ $rc -ne 0 ] && [ $rc -ne 5 ]; then printf '%s\n' "$out" | tail -120 > "$LOG.$(basename "$f").fail"; fi
done
echo "DONE $(date -u +%FT%TZ)" >> "$LOG"
