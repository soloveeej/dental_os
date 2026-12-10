#!/bin/bash
# The venv's Python with torch borrowed from the system site-packages, appended last (its .pth files - an editable
# install of the package among them - are not run): the worktree's own src is the package imported.
# usage: torch_pytest.sh <package dir> <pytest args>      e.g. torch_pytest.sh /home/claude/wt_s6/packages/dental-ct
#        tests/test_predict_slabs.py -q -o addopts= -p no:cacheprovider
# Environment: REPO (default /home/claude/dental_os), VENV_PY (default $REPO/.venv/bin/python), TORCH_SITE (default
# /usr/local/lib/python3.13/dist-packages - where `python3 -c "import torch"` finds torch), PKG_IMPORT (default dentalct).
PKG="$1"; shift
cd "$PKG" || exit 2
REPO=${REPO:-/home/claude/dental_os}
VENV_PY=${VENV_PY:-$REPO/.venv/bin/python}
exec env PYTHONPATH="$PKG/src" DENTALCT_CONFIG="$PKG/configs" MALLOC_ARENA_MAX=2 \
  TORCH_SITE="${TORCH_SITE:-/usr/local/lib/python3.13/dist-packages}" PKG_IMPORT="${PKG_IMPORT:-dentalct}" \
  "$VENV_PY" -c "
import importlib, os, sys
sys.path.append(os.environ['TORCH_SITE'])
m = importlib.import_module(os.environ['PKG_IMPORT'])
import torch, pytest
print(os.environ['PKG_IMPORT'], 'from', list(m.__path__), '| torch', torch.__version__, flush=True)
sys.exit(pytest.main(sys.argv[1:]))" "$@"
