#!/usr/bin/env bash
# The state of the photo module, read from the files and from git - not from memory and not from this skill.
# Run from anywhere inside a clone of dental_os:   bash skills/dental-os-photo/scripts/state.sh
set -euo pipefail
ROOT=$(git rev-parse --show-toplevel)
P="$ROOT/packages/dental-photo"
cd "$ROOT"
git fetch -q origin 2>/dev/null || echo "(no fetch: offline or no remote - origin/main below is the last one fetched)"
echo "HEAD $(git rev-parse --short HEAD) on $(git rev-parse --abbrev-ref HEAD);  origin/main $(git rev-parse --short origin/main 2>/dev/null || echo '?')"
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
grep -m1 '^version' "$P/pyproject.toml"
grep -m1 'SCHEMA_VERSION *=' "$P/src/photoanalysis/pipeline/run.py" | sed 's/^ *//'
grep -m1 '^  version' "$P/api/openapi.yaml" | sed 's/^ */openapi /'
echo "--- break catalogue: $(grep -c '^    ("' "$P/tests/mutations/catalog.py") entries"
echo "--- state section of the package README (first lines)"
awk '/^## Стан/{f=1; print; next} f && /^## /{exit} f' "$P/README.md" | sed -n '1,6p' | cut -c1-220
echo "--- evidence kept in the package"
ls "$P/docs/evidence" 2>/dev/null || echo "(none)"
