#!/bin/bash
# The landing tree of stages 2-6 for the push: the rebuild from the stage 6 branch (dental-ct, evidence), the saved
# dental-case and root change (contract, adapter, orchestrator fix, STATUS, architecture), the suite's measured time in
# docs/architecture.md, and the dental-ct fixtures of dental-case remade from the landed dental-ct.  Nothing is
# committed here.
set -euo pipefail
S=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit
PY=/home/claude/dental_os/.venv/bin/python
WT=/home/claude/wt_land
bash "$S/land_rebuild6.sh" wip/dental-ct-stage6 | grep -v "^copied "
cd "$WT"
git apply --index "$S/land6_case_root.patch"
sed -i 's/(synthetic phantoms, ≈32 min on two cores)/(synthetic phantoms, ≈57 min of test time on two cores)/' docs/architecture.md
grep -c "≈57 min of test time on two cores" docs/architecture.md
git add docs/architecture.md
flock "$S/pytest.lock" env MALLOC_ARENA_MAX=2 PYTHONPATH="$WT/packages/dental-ct/src" \
  DENTALCT_CONFIG="$WT/packages/dental-ct/configs" nice -n 5 "$PY" "$S/casefix/ct_fixtures.py" "$WT" \
  "$S/casefix/out_land6b" --update | tail -1
echo "fixtures changed by the regeneration (against the saved patch):"
git diff --stat -- packages/dental-case | tail -2
git add -A packages/dental-case
git status --short | grep -v "^[MAD]  packages/dental-ct/" | head -30
