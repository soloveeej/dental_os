#!/bin/bash
# usage: gen.sh <worktree> <out dir>: the dental-ct outputs dental-case's fixtures are made of, with that worktree's
# code (ct_fixtures.py next to this script; a worktree without packages/dental-case needs GENERATOR_WT=<a tree with it>).
# Environment: AUDIT_DIR (required: the shared lock), REPO (default /home/claude/dental_os), VENV_PY (default
# $REPO/.venv/bin/python).
: "${AUDIT_DIR:?set AUDIT_DIR to the scratch folder of this session}"
WT=$1; OUT=$2
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-/home/claude/dental_os}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
flock "$AUDIT_DIR/pytest.lock" env MALLOC_ARENA_MAX=2 PYTHONPATH="$WT/packages/dental-ct/src" \
  DENTALCT_CONFIG="$WT/packages/dental-ct/configs" nice -n 5 "$VENV_PY" "$HERE/ct_fixtures.py" "$WT" "$OUT"
echo "gen rc=$? $(date -u +%T)"
