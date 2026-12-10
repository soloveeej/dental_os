#!/bin/bash
# run pytest on the working copy once no other pytest runs (one at a time)
F=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/fix10/dental-ct
while pgrep -x pytest >/dev/null; do sleep 7; done
cd /home/claude/dental_os
PYTHONPATH=$F/src PYTHONDONTWRITEBYTECODE=1 uv run --no-sync python -c "import importlib.util as u; print(u.find_spec('dentalct').origin)"
PYTHONPATH=$F/src PYTHONDONTWRITEBYTECODE=1 timeout 1500 uv run --no-sync pytest "$@" -p no:cacheprovider -q -W ignore -o addopts= -m "not slow" -p no:logging --rootdir $F/tests 2>&1 | tail -40
