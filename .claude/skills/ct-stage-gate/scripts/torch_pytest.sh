#!/bin/bash
# usage: torch_pytest.sh <package dir> <pytest args>
#   e.g. torch_pytest.sh packages/dental-ct tests/test_predict_slabs.py -q -p no:cacheprovider -o addopts=
#
# For tests that need torch when the repository's .venv has none: the venv's Python with torch borrowed from the
# system Python's site-packages, appended LAST (its .pth files - an editable install among them - are not run), so
# the package imported is the one of <package dir>; the src of its sibling packages of the same tree come next.
# One run at a time, under the shared lock.
# Environment: REPO (the clone whose .venv is used; default: the clone this script lies in, else
#   /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python), PYTEST_LOCK (default: pytest.lock in the venv's
#   folder - the lock files.sh takes), TORCH_SITE (default: where the system `python3 -c "import torch"` finds torch),
#   PKG_IMPORT (default dentalct).
# Exit status: pytest's own (0 passed, 1 a test failed, 5 nothing collected ...); 12 wrong arguments, no Python, or
#   the package cannot be imported from <package dir>; 13 no torch - the system Python has none, or the venv's Python
#   cannot load the one found: the tests were NOT run.
[ $# -ge 2 ] || { sed -n '2,3p' "$0"; exit 12; }
ASKED=$1; shift
PKG=$(cd "$ASKED" 2>/dev/null && pwd) || { echo "no such package dir: $ASKED" >&2; exit 12; }
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || echo /home/claude/dental_os)}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
case "$VENV_PY" in /*) ;; *) VENV_PY="$PWD/$VENV_PY" ;; esac
[ -x "$VENV_PY" ] || { echo "no Python at $VENV_PY: run 'uv sync --all-packages' in $REPO, or set REPO or VENV_PY" >&2; exit 12; }
LOCK=${PYTEST_LOCK:-$(dirname "$(dirname "$VENV_PY")")/pytest.lock}
case "$LOCK" in /*) ;; *) LOCK="$PWD/$LOCK" ;; esac
: >> "$LOCK" 2>/dev/null || { echo "cannot write the lock $LOCK: set PYTEST_LOCK to a file you can write" >&2; exit 12; }
if [ -z "${TORCH_SITE:-}" ]; then
  TORCH_SITE=$(python3 -c 'import os, torch; print(os.path.dirname(os.path.dirname(torch.__file__)))' 2>/dev/null) \
    || { echo "no torch in the system Python (python3 -c 'import torch' fails): the tests were NOT run" >&2; exit 13; }
fi
PP="$PKG/src:$(ls -d "$PKG"/../*/src 2>/dev/null | grep -v dental-photo | paste -sd:)"
CFG=()
[ -d "$PKG/../dental-ct/configs" ] && CFG=("DENTALCT_CONFIG=$(cd "$PKG/../dental-ct/configs" && pwd)")
cd "$PKG" || exit 12
exec flock "$LOCK" env PYTHONPATH="$PP" "${CFG[@]}" MALLOC_ARENA_MAX=2 \
  TORCH_SITE="$TORCH_SITE" PKG_IMPORT="${PKG_IMPORT:-dentalct}" \
  "$VENV_PY" -c "
import importlib, os, sys
sys.path.append(os.environ['TORCH_SITE'])
name = os.environ['PKG_IMPORT']
try:
    m = importlib.import_module(name)
except Exception as error:
    print('cannot import', name, 'from the package dir:', type(error).__name__, error, file=sys.stderr)
    sys.exit(12)
try:
    import torch
except Exception as error:
    print('the venv Python cannot load torch from', os.environ['TORCH_SITE'], '-', type(error).__name__, error,
          '- the tests were NOT run', file=sys.stderr)
    sys.exit(13)
import pytest
print(name, 'from', list(m.__path__), '| torch', torch.__version__, flush=True)
sys.exit(pytest.main(sys.argv[1:]))" "$@"
