#!/bin/bash
# usage: gen.sh <worktree> <out dir>: the dental-ct outputs dental-case's fixtures are made of, with that worktree's code
WT=$1; OUT=$2
S=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit
flock $S/pytest.lock env MALLOC_ARENA_MAX=2 PYTHONPATH="$WT/packages/dental-ct/src" \
  DENTALCT_CONFIG="$WT/packages/dental-ct/configs" nice -n 5 /home/claude/dental_os/.venv/bin/python \
  $S/casefix/ct_fixtures.py "$WT" "$OUT"
echo "gen rc=$? $(date -u +%T)"
