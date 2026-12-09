#!/bin/bash
# usage: phantom_outputs.sh <tree> <out dir> [--update]      (<out dir>: a new or empty folder)
# The dental-ct outputs the platform's fixtures are made of, generated with the code of <tree> (a clone or a
# worktree): ct_fixtures.py next to this script, under the shared lock, with that tree's src and configs.
# Compare two trees with outputs_compare.py; both sets must be generated in the SAME environment.
# Exit status: the generator's (0 made; 1 the out dir is not empty or a step failed).
# Environment: AUDIT_DIR (required: the scratch folder with the lock pytest.lock), REPO (default
#   /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python), GENERATOR_WT (a tree with packages/dental-case
#   when <tree> has none).
: "${AUDIT_DIR:?set AUDIT_DIR to the scratch folder of this session}"
WT=$1; OUT=$2; shift 2
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-/home/claude/dental_os}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
touch "$AUDIT_DIR/pytest.lock"
flock "$AUDIT_DIR/pytest.lock" env MALLOC_ARENA_MAX=2 PYTHONPATH="$WT/packages/dental-ct/src" \
  DENTALCT_CONFIG="$WT/packages/dental-ct/configs" nice -n 5 "$VENV_PY" "$HERE/ct_fixtures.py" "$WT" "$OUT" "$@"
rc=$?
echo "phantom outputs rc=$rc $(date -u +%FT%TZ)"
exit $rc
