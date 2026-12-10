#!/bin/bash
# usage: phantom_outputs.sh <tree> <out dir> [--update]      (<out dir>: a new or empty folder)
#
# The dental-ct outputs the platform's fixtures are made of - the JSON files only: analysis, planner and fusion; no
# report, no figures, no meshes - generated with the code of <tree> (a clone or a worktree): ct_fixtures.py next to
# this script, under the shared lock, with that tree's src and configs first.
# Compare two trees with outputs_compare.py; both sets must be generated in the SAME environment.
# --update copies the outputs over the committed platform fixtures of <tree> and rewrites their sha256.
# Environment: REPO (the clone whose .venv is used; default: the clone this script lies in, else
#   /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python), PYTEST_LOCK (default: pytest.lock in the venv's
#   folder - the lock the test runners take), GENERATOR_WT (a tree with packages/dental-case when <tree> has none).
# Exit status: 0 made; 1 the out dir is not empty or a step failed; 2 wrong arguments or options, no such tree, no
#   Python, no generator; 3 made, but the platform's generator is no longer the one this script follows (a committed
#   dental-ct fixture was NOT made, or its first commands differ from the copy in ct_fixtures.py): --update is refused.
usage() { sed -n '2,2p' "$0"; exit 2; }
[ $# -ge 2 ] || usage
ASKED=$1; OUT=$2; shift 2
case "$ASKED" in -*) usage ;; esac
case "$OUT" in -*) echo "the second argument is the out dir, not an option: $OUT" >&2; usage ;; esac
for a in "$@"; do [ "$a" = --update ] || { echo "unknown option: $a" >&2; usage; }; done
WT=$(cd "$ASKED" 2>/dev/null && pwd) || { echo "no such tree: $ASKED" >&2; exit 2; }
[ -d "$WT/packages/dental-ct/src" ] || { echo "no packages/dental-ct/src in $WT" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || echo /home/claude/dental_os)}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
case "$VENV_PY" in /*) ;; *) VENV_PY="$PWD/$VENV_PY" ;; esac
[ -x "$VENV_PY" ] || { echo "no Python at $VENV_PY: run 'uv sync --all-packages' in $REPO, or set REPO or VENV_PY" >&2; exit 2; }
LOCK=${PYTEST_LOCK:-$(dirname "$(dirname "$VENV_PY")")/pytest.lock}
case "$LOCK" in /*) ;; *) LOCK="$PWD/$LOCK" ;; esac
case "$OUT" in /*) ;; *) OUT="$PWD/$OUT" ;; esac
: >> "$LOCK" 2>/dev/null || { echo "cannot write the lock $LOCK: set PYTEST_LOCK to a file you can write" >&2; exit 2; }
PP="$WT/packages/dental-ct/src:$(ls -d "$WT"/packages/*/src 2>/dev/null | grep -v dental-photo | paste -sd:)"
flock "$LOCK" env MALLOC_ARENA_MAX=2 PYTHONPATH="$PP" \
  DENTALCT_CONFIG="$WT/packages/dental-ct/configs" nice -n 5 "$VENV_PY" "$HERE/ct_fixtures.py" "$WT" "$OUT" "$@"
rc=$?
echo "phantom outputs rc=$rc $(date -u +%FT%TZ)"
exit $rc
