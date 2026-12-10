#!/bin/bash
# usage: torch_pytest.sh <package dir> <pytest args>
#   e.g. torch_pytest.sh packages/dental-ct tests/test_predict_slabs.py -q -p no:cacheprovider -o addopts=
#
# For tests that need torch when the repository's .venv has none: the venv's Python with torch borrowed from the
# system Python's site-packages, appended LAST (its .pth files - an editable install among them - are not run), so
# the package imported is the one of <package dir>.  One run at a time, under the shared lock.
# Environment: AUDIT_DIR (required: the lock is $AUDIT_DIR/pytest.lock), REPO (the clone whose .venv is used;
#   default: the clone this script lies in, else /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python),
#   TORCH_SITE (default: where the system `python3 -c "import torch"` finds torch), PKG_IMPORT (default dentalct).
# Exit status: pytest's own; 2 wrong arguments or no Python; 3 no torch in the system Python - the tests were NOT run.
: "${AUDIT_DIR:?set AUDIT_DIR to the working folder of this session}"
[ $# -ge 2 ] || { sed -n '2,3p' "$0"; exit 2; }
ASKED=$1; shift
PKG=$(cd "$ASKED" 2>/dev/null && pwd) || { echo "no such package dir: $ASKED" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || echo /home/claude/dental_os)}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
[ -x "$VENV_PY" ] || { echo "no Python at $VENV_PY: run 'uv sync --all-packages' in $REPO, or set REPO or VENV_PY" >&2; exit 2; }
if [ -z "${TORCH_SITE:-}" ]; then
  TORCH_SITE=$(python3 -c 'import os, torch; print(os.path.dirname(os.path.dirname(torch.__file__)))' 2>/dev/null) \
    || { echo "no torch in the system Python (python3 -c 'import torch' fails): the tests were NOT run" >&2; exit 3; }
fi
mkdir -p "$AUDIT_DIR" && AUDIT_DIR=$(cd "$AUDIT_DIR" && pwd) || exit 2
cd "$PKG" || exit 2
exec flock "$AUDIT_DIR/pytest.lock" env PYTHONPATH="$PKG/src" DENTALCT_CONFIG="$PKG/configs" MALLOC_ARENA_MAX=2 \
  TORCH_SITE="$TORCH_SITE" PKG_IMPORT="${PKG_IMPORT:-dentalct}" \
  "$VENV_PY" -c "
import importlib, os, sys
sys.path.append(os.environ['TORCH_SITE'])
m = importlib.import_module(os.environ['PKG_IMPORT'])
import torch, pytest
print(os.environ['PKG_IMPORT'], 'from', list(m.__path__), '| torch', torch.__version__, flush=True)
sys.exit(pytest.main(sys.argv[1:]))" "$@"
