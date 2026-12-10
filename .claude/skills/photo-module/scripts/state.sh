#!/usr/bin/env bash
# The state of the photo module, read from the files and from git - not from memory and not from this skill.
# Run from anywhere inside a clone of dental_os:   bash .claude/skills/photo-module/scripts/state.sh
set -euo pipefail
ROOT=$(git rev-parse --show-toplevel)
P="$ROOT/packages/dental-photo"
cd "$ROOT"
git fetch -q origin 2>/dev/null || echo "(no fetch: offline or no remote - origin/main below is the last one fetched)"
echo "HEAD $(git rev-parse --short HEAD) on $(git rev-parse --abbrev-ref HEAD);  origin/main $(git rev-parse --verify -q --short origin/main || echo '?')"
echo "commits ahead / behind origin/main: $(git rev-list --left-right --count HEAD...origin/main 2>/dev/null | tr '\t' ' ' || echo '?')"
echo "uncommitted files: $(git status --porcelain | wc -l);  stash entries: $(git stash list | wc -l)"
if [ "$(git rev-parse --is-shallow-repository)" = true ]; then
  echo "SHALLOW CLONE: 'git log -- <path>' may show the oldest fetched commit as the one that added everything"
fi
echo "--- last commits that touched the package"
git log --oneline -5 -- packages/dental-photo
echo "--- last change of code, tests, config or contract (docs and tools left out)"
git log --oneline -1 -- packages/dental-photo/src packages/dental-photo/tests packages/dental-photo/config \
    packages/dental-photo/schemas packages/dental-photo/api packages/dental-photo/pyproject.toml
echo "--- versions"
# a line that moved must not end the script (set -e): say that it was not found and go on
grep -m1 '^version' "$P/pyproject.toml" || echo "(no version line in pyproject.toml)"
{ grep -m1 'SCHEMA_VERSION *=' "$P/src/photoanalysis/pipeline/run.py" || echo "(SCHEMA_VERSION not found in src/photoanalysis/pipeline/run.py)"; } | sed 's/^ *//'
{ grep -m1 '^  version' "$P/api/openapi.yaml" || echo "  version not found in api/openapi.yaml"; } | sed 's/^ */openapi /'
echo "--- break catalogue: $(python3 - "$P/tests/mutations/catalog.py" <<'PYEOF' || echo "? (catalog.py could not be read)"
import ast, sys
tree = ast.parse(open(sys.argv[1], encoding="utf-8").read())
lists = {t.id: n.value for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
print(f"{len(lists['MUT'].elts)} entries, {len(lists['COMBINATIONS'].elts)} combinations")
PYEOF
)"
echo "--- state section of the package README (first lines)"
awk '/^## Стан/{f=1; print; next} f && /^## /{exit} f' "$P/README.md" | sed -n '1,6p' | cut -c1-220
echo "--- evidence kept in the package"
ls "$P/docs/evidence" 2>/dev/null || echo "(none)"
