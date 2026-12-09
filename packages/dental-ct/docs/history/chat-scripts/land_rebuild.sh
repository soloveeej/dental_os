#!/bin/bash
# Rebuild the landing tree (wt_land, branch wip/ct-land-stages2-5) from the stage branches, as working-tree changes
# on the latest main: the stages' change of packages/dental-ct (5de7a00..wip/dental-ct-stage5), the stage 1 record's
# evidence lines and the evidence folders of stages 1-5 and of the landing.  Nothing is committed here: the tests run
# on this tree first.  The case: commit is laid on top by land_commit.sh.
# usage: land_rebuild.sh        (run only when no test runs on wt_land)
set -euo pipefail
S=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit
PY=/home/claude/dental_os/.venv/bin/python
cd /home/claude/wt_land
if pgrep -f "wt_land/packages" >/dev/null; then echo "a test still runs on wt_land" >&2; exit 2; fi
git fetch -q origin
echo "old tip $(git rev-parse --short HEAD); main $(git rev-parse --short origin/main)"
git reset -q --hard origin/main
git diff --binary 5de7a00 wip/dental-ct-stage5 -- packages/dental-ct | git apply --index
$PY "$S/fill_s1_land.py" /home/claude/wt_land
$PY "$S/evidence.py" /home/claude/wt_land 1 2-3 4 5 land
git add -A packages/dental-ct
echo "stage5 $(git rev-parse --short wip/dental-ct-stage5); staged:"
git diff --cached --stat | tail -3
# the tree's dental-ct equals stage 5's except the stage 1 record and the evidence folders
git diff --cached --name-only wip/dental-ct-stage5 -- packages/dental-ct | grep -v "^packages/dental-ct/docs/reviews/" || true
