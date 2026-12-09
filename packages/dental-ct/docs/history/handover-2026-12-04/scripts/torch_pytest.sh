#!/bin/bash
# The venv's Python with torch borrowed from the system site-packages, appended last (its .pth files - the editable
# dental-ct install among them - are not run): the worktree's own src is the dentalct imported.  usage: <pkg dir> <args>
PKG="$1"; shift
cd "$PKG" || exit 2
exec env PYTHONPATH="$PKG/src" DENTALCT_CONFIG="$PKG/configs" MALLOC_ARENA_MAX=2 /home/claude/dental_os/.venv/bin/python -c "
import sys
sys.path.append('/usr/local/lib/python3.13/dist-packages')
import dentalct, torch, pytest
print('dentalct from', list(dentalct.__path__), '| torch', torch.__version__, flush=True)
sys.exit(pytest.main(sys.argv[1:]))" "$@"
