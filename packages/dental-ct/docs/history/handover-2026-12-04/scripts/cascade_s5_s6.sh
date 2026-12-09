#!/bin/bash
# Merge stage 5 (with stages 2-4) into stage 6 in the scratch worktree wt_s6c, detached at stage 6's tip: rerere gives
# the recorded resolutions of fusion.py and mesh.py; the traceability table is regenerated and the hazard counts of the
# README and the stage 6 record follow it.  Nothing is pushed; the merge commit is made only when no conflict is left.
# usage: cascade_s5_s6.sh <stage 6 tip>
set -euo pipefail
TIP=$1
PY=/home/claude/dental_os/.venv/bin/python
cd /home/claude/wt_s6c
test -z "$(git status --porcelain)" || { echo "wt_s6c not clean" >&2; exit 2; }
git checkout -q --detach "$TIP"
git merge --no-commit --no-ff wip/dental-ct-stage5 || true
left=$(git diff --name-only --diff-filter=U)
for f in $left; do
  if grep -q '^<<<<<<<\|^>>>>>>>' "$f"; then echo "UNRESOLVED $f"; else git add "$f"; echo "rerere-resolved $f"; fi
done
test -z "$(git diff --name-only --diff-filter=U)" || { echo "conflicts left" >&2; exit 3; }
cd packages/dental-ct
$PY scripts/traceability.py | tail -3
git add docs/ct-analysis/traceability-state.csv
git status --short | head -40
