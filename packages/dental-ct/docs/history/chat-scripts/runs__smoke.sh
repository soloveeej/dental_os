#!/bin/bash
# The slow dry run of the pod pipeline (P2-11) with the system Python (it has torch and nnU-Net; the venv has not),
# under the shared lock.  usage: smoke.sh <worktree> <log>
# pytest's temporary folder is a fixed one under the session workspace, emptied before and after the run (the
# nnU-Net data of a dry run filled the disk allowance once); the pipeline's own logs are kept next to <log>.
S=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit
LOCK=$S/pytest.lock
WT=$1; LOG=$2
BT="$LOG.tmp"
KEEP="$LOG.pipeline-logs"
rm -rf "$BT" "$KEEP"
t0=$(date +%s)
(cd "$WT/packages/dental-ct" && git -C "$WT" rev-parse --short HEAD > "$LOG" && \
 flock "$LOCK" env MALLOC_ARENA_MAX=2 PYTHONPATH="$WT/packages/dental-ct/src" DENTALCT_CONFIG="$WT/packages/dental-ct/configs" \
   timeout 4500 python3 -m pytest -m slow tests/test_nnunet_smoke.py -q -p no:cacheprovider -o addopts= -W ignore \
   --tb=short --basetemp="$BT" >> "$LOG" 2>&1; echo "rc=$? $(( $(date +%s) - t0 ))s" >> "$LOG")
mkdir -p "$KEEP"
find "$BT" -type f \( -name "*.log" -o -name "*.txt" \) -size -2M -exec cp --backup=numbered -t "$KEEP" {} + 2>/dev/null
rm -rf "$BT"
df -h / | tail -1 >> "$LOG"
tail -3 "$LOG"
