#!/bin/bash
# Rebuild the landing tree (wt_land) for stages 2-6 from the stage branches, as working-tree changes on the latest
# main: the stages' change of packages/dental-ct (5de7a00..wip/dental-ct-stage6), the stage 1 record's evidence lines
# and the evidence folders of stages 1-6 and of the landing.  Nothing is committed here: the tests run on this tree
# first.
# usage: land_rebuild6.sh [ref]   (default wip/dental-ct-stage6; run only when no test runs on wt_land)
set -euo pipefail
S=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit
PY=/home/claude/dental_os/.venv/bin/python
REF=${1:-wip/dental-ct-stage6}
cd /home/claude/wt_land
if pgrep -f "wt_land/packages" >/dev/null; then echo "a test still runs on wt_land" >&2; exit 2; fi
git fetch -q origin
echo "old tip $(git rev-parse --short HEAD); main $(git rev-parse --short origin/main)"
git reset -q --hard origin/main
git diff --binary 5de7a00 "$REF" -- packages/dental-ct | git apply --index
$PY "$S/fill_s1_land.py" /home/claude/wt_land
$PY "$S/evidence.py" /home/claude/wt_land 1 2-3 4 5 6 land land6
git add -A packages/dental-ct
echo "stage6 $(git rev-parse --short "$REF"); staged:"
git diff --cached --stat | tail -3
# the tree's dental-ct equals stage 6's except the stage 1 record and the evidence folders
git diff --cached --name-only "$REF" -- packages/dental-ct | grep -v "^packages/dental-ct/docs/reviews/" || true
