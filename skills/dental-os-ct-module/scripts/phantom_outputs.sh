#!/bin/bash
# usage: phantom_outputs.sh <tree> <out dir> [--update]      (<out dir>: a new or empty folder)
#
# The dental-ct outputs the platform's fixtures are made of, generated with the code of <tree> (a clone or a
# worktree): ct_fixtures.py next to this script, under the shared lock, with that tree's src and configs first.
# Compare two trees with outputs_compare.py; both sets must be generated in the SAME environment.
# --update copies the outputs over the committed platform fixtures of <tree> and rewrites their sha256.
# Environment: AUDIT_DIR (required: the session's working folder with the lock pytest.lock), REPO (the clone whose
#   .venv is used; default: the clone this script lies in, else /home/claude/dental_os), VENV_PY (default
#   $REPO/.venv/bin/python), GENERATOR_WT (a tree with packages/dental-case when <tree> has none).
# Exit status: 0 made; 1 the out dir is not empty or a step failed; 2 wrong arguments, no such tree or no Python;
#   3 made, but some committed dental-ct fixture was NOT made - the platform's generator has changed.
: "${AUDIT_DIR:?set AUDIT_DIR to the working folder of this session}"
[ $# -ge 2 ] || { sed -n '2,2p' "$0"; exit 2; }
ASKED=$1; OUT=$2; shift 2
WT=$(cd "$ASKED" 2>/dev/null && pwd) || { echo "no such tree: $ASKED" >&2; exit 2; }
[ -d "$WT/packages/dental-ct/src" ] || { echo "no packages/dental-ct/src in $WT" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || echo /home/claude/dental_os)}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
[ -x "$VENV_PY" ] || { echo "no Python at $VENV_PY: run 'uv sync --all-packages' in $REPO, or set REPO or VENV_PY" >&2; exit 2; }
mkdir -p "$AUDIT_DIR" && AUDIT_DIR=$(cd "$AUDIT_DIR" && pwd) || exit 2
PP="$WT/packages/dental-ct/src:$(ls -d "$WT"/packages/*/src 2>/dev/null | grep -v dental-photo | paste -sd:)"
flock "$AUDIT_DIR/pytest.lock" env MALLOC_ARENA_MAX=2 PYTHONPATH="$PP" \
  DENTALCT_CONFIG="$WT/packages/dental-ct/configs" nice -n 5 "$VENV_PY" "$HERE/ct_fixtures.py" "$WT" "$OUT" "$@"
rc=$?
echo "phantom outputs rc=$rc $(date -u +%FT%TZ)"
exit $rc
