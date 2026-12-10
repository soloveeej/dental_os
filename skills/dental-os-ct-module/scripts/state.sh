#!/bin/bash
# usage: bash skills/dental-os-ct-module/scripts/state.sh      (from the root of the dental_os clone or of a worktree)
# The state of packages/dental-ct as its files say it: where the clone stands, the package's version and last
# commits, the gate records and their open sections, the plan's sources, the service branches, the environment,
# and where the open questions are written.  It changes no file of the tree; `git fetch` only refreshes what the
# clone knows about origin/main.
P=packages/dental-ct
[ -f "$P/pyproject.toml" ] || { echo "run from the root of the dental_os clone"; exit 2; }
echo "== clone"
git status -sb | head -1
git log -1 --format='%h %ad %s' --date=short | cut -c1-110
if git fetch -q origin main 2>/dev/null; then
  echo "behind/ahead of origin/main: $(git rev-list --left-right --count origin/main...HEAD | tr '\t' '/')"
else
  echo "git fetch failed (no network or no access): the lines below describe the clone as it is"
fi
echo "uncommitted files: $(git status --short | wc -l)"
echo "commits no branch on origin has: $(git log --oneline --branches --not --remotes | wc -l)"
echo "worktrees: $(git worktree list | wc -l) (git worktree list)"
echo "== package"
grep -m1 '^version' $P/pyproject.toml || echo "no version line in $P/pyproject.toml"
git log -5 --format='%h %ad %s' --date=short -- $P | cut -c1-120
echo "== state sections"
grep -n '^## Стан' $P/README.md $P/docs/ct-analysis/README.md || echo "no '## Стан' heading found - read the READMEs themselves"
echo "== gate records (the heading «Відкрите після етапу»)"
found=0
for f in $P/docs/reviews/*.md; do
  [ -f "$f" ] || continue
  found=1
  line=$(grep -n '^#.*Відкрите після етапу' "$f" | head -1 | cut -d: -f1)
  printf '%s: %s lines, open section at line %s\n' "$f" "$(wc -l < "$f")" "${line:-not found (no such heading)}"
done
[ $found -eq 1 ] || echo "no gate record in $P/docs/reviews"
echo "== thresholds"
echo "pending: $(grep -cE '^[[:space:]]*status:[[:space:]]*pending' $P/configs/thresholds.yaml)  approved: $(grep -cE '^[[:space:]]*status:[[:space:]]*approved' $P/configs/thresholds.yaml)"
echo "== plan sources"
ls $P/docs/ct-analysis/build/p2/requirements.py 2>/dev/null || echo "docs/ct-analysis/build/p2/requirements.py is not in the repository (build/README.md, «Чого тут немає»)"
echo "== service branches on origin"
if heads=$(git ls-remote --heads origin 2>/dev/null); then
  printf '%s\n' "$heads" | awk '{print $2}' | sed 's#refs/heads/##' | grep -E '^wip/|audit' || echo "none"
else
  echo "git ls-remote failed (no network or no access): not known"
fi
echo "== environment"
VENV=.venv
if [ ! -x "$VENV/bin/python" ]; then          # a worktree has no .venv of its own: the clone's is the one used
  main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)")
  [ -x "$main/.venv/bin/python" ] && VENV=$main/.venv
fi
if [ -x "$VENV/bin/python" ]; then
  echo "venv: $("$VENV/bin/python" -V 2>&1) at $VENV"
  "$VENV/bin/python" -c 'import torch; print("torch in the venv:", torch.__version__)' 2>/dev/null || echo "torch in the venv: none (torch tests skip; the slow dry run cannot run)"
  echo "lock of the test runners: $(cd "$VENV" && pwd)/pytest.lock"
else
  echo "venv: none - uv sync --all-packages"
fi
python3 -c 'import torch, nnunetv2; print("torch + nnU-Net in the system Python: yes")' 2>/dev/null || echo "torch + nnU-Net in the system Python: none"
if [ -n "${DENTALCT_DCMJS:-}" ]; then echo "DENTALCT_DCMJS: $DENTALCT_DCMJS"; else echo "DENTALCT_DCMJS: not set (the core and page tests of the browser anonymiser skip)"; fi
[ -f "$(git rev-parse --git-path hooks/pre-commit)" ] && echo "commit hooks: installed" || echo "commit hooks: not installed - uv run --no-sync pre-commit install"
df -h / | tail -1 | awk '{print "disk: " $4 " free of " $2}'
echo "== where the open questions are written (this script does not list them)"
echo "$P/README.md: «Стан», «Ще за аудитом»"
echo "$P/docs/reviews/*.md: «Відкрите після етапу» (lines above)"
echo "$P/docs/history/README.md: «Відкрите»; $P/docs/history/handover-2026-12-04/07-vidkryti-pytannia.md: Л-1…Л-8 with options (as of 04.12.2026)"
echo "Project notes: claude/ct-segmentation.md; claude/audit-dental-ct-2026-11-17-part3.md, section 9"
