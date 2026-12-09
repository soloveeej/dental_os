#!/bin/bash
# usage: bash skills/dental-os-ct-module/scripts/state.sh      (from the root of the dental_os clone; reads only)
# The state of packages/dental-ct as its files say it: where the clone stands, the package's version and last
# commits, the gate records and their open sections, the plan's state, the service branches, the environment.
P=packages/dental-ct
[ -f "$P/pyproject.toml" ] || { echo "run from the root of the dental_os clone"; exit 2; }
echo "== clone"
git status -sb | head -1
git log -1 --format='%h %ad %s' --date=short | cut -c1-110
git fetch -q origin main 2>/dev/null && echo "behind/ahead of origin/main: $(git rev-list --left-right --count origin/main...HEAD | tr '\t' '/')"
echo "uncommitted files: $(git status --short | wc -l)"
echo "== package"
grep -m1 '^version' $P/pyproject.toml
git log -5 --format='%h %ad %s' --date=short -- $P | cut -c1-120
echo "== state sections"
grep -n '^## Стан' $P/README.md $P/docs/ct-analysis/README.md
echo "== gate records (line of «Відкрите після етапу»)"
for f in $P/docs/reviews/*.md; do
  printf '%s: %s lines, open section at line %s\n' "$f" "$(wc -l < "$f")" "$(grep -n 'Відкрите після етапу' "$f" | head -1 | cut -d: -f1)"
done
echo "== thresholds"
echo "pending: $(grep -c 'status: pending' $P/configs/thresholds.yaml)  approved: $(grep -c 'status: approved' $P/configs/thresholds.yaml)"
echo "== plan sources"
ls $P/docs/ct-analysis/build/p2/requirements.py 2>/dev/null || echo "docs/ct-analysis/build/p2/requirements.py is not in the repository (build/README.md, «Чого тут немає»)"
echo "== service branches on origin"
git ls-remote --heads origin 2>/dev/null | awk '{print $2}' | grep -E 'wip/|ct-audit' | sed 's#refs/heads/##' || echo "none (or no network)"
echo "== environment"
[ -x .venv/bin/python ] && echo "venv: $(.venv/bin/python -V 2>&1)" || echo "venv: none - uv sync --all-packages"
[ -x .venv/bin/python ] && { .venv/bin/python -c 'import torch; print("torch in the venv:", torch.__version__)' 2>/dev/null || echo "torch in the venv: none (torch tests skip; the slow dry run cannot run)"; }
python3 -c 'import torch, nnunetv2; print("torch + nnU-Net in the system Python: yes")' 2>/dev/null || echo "torch + nnU-Net in the system Python: none"
if [ -n "${DENTALCT_DCMJS:-}" ]; then echo "DENTALCT_DCMJS: $DENTALCT_DCMJS"; else echo "DENTALCT_DCMJS: not set (the core and page tests of the browser anonymiser skip)"; fi
df -h / | tail -1 | awk '{print "disk: " $4 " free of " $2}'
