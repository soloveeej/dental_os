#!/usr/bin/env bash
# State of packages/dental-tmj-mri, read from the files of the clone. Changes nothing.
# Usage: bash skills/dental-os-tmj-mri/scripts/state.sh        (from anywhere inside the clone)
set -u
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "not inside a git clone"; exit 2; }
cd "$ROOT"; PKG=packages/dental-tmj-mri
[ -d "$PKG" ] || { echo "$PKG is not in this clone"; exit 2; }

echo "== repository"
echo "HEAD          $(git log -1 --format='%h %cs %s' | cut -c1-110)"
echo "origin/main   $(git log -1 --format='%h %cs' origin/main 2>/dev/null || echo 'not fetched') (as last fetched: run git fetch origin main)"
echo "ahead/behind  $(git rev-list --left-right --count HEAD...origin/main 2>/dev/null | awk '{print $1" ahead, "$2" behind origin/main"}')"
echo "working tree  $(git status --short | wc -l | tr -d ' ') changed or untracked files; stash: $(git stash list | wc -l | tr -d ' ')"
echo "last commit of the package: $(git log -1 --format='%h %cs %s' -- $PKG | cut -c1-120)"

echo; echo "== versions (from the files)"
echo "package       $(grep -m1 '^version' $PKG/pyproject.toml | cut -d'"' -f2)"
echo "rules         $(grep -m1 '^rules_version' $PKG/src/tmjmri/rules/tmj_rules.yaml | tr -d '"') ; approval: $(grep -m1 -A3 '^approval' $PKG/src/tmjmri/rules/tmj_rules.yaml | grep -m1 'status' | sed 's/^ *//')"
for f in $PKG/src/tmjmri/schemas/*.schema.json; do
  printf '%-13s %s\n' "$(basename "$f" .schema.json)" "$(grep -o '"const": *"[0-9]*\.[0-9]*\.[0-9]*"' "$f" | head -1 | cut -d'"' -f4)"
done
echo "glossary      $(grep -m1 -E '^(glossary_)?version:' $PKG/src/tmjmri/report/glossary.yaml | tr -d '"'); proposed terms: $(grep -c 'src: proposed' $PKG/src/tmjmri/report/glossary.yaml)"
echo "definitions   $(grep -m1 -o -E 'v2\.[0-9]+' $PKG/docs/clinical-definitions.md)"
echo "newest ADR    $(ls $PKG/docs/adr | tail -1)"
echo "assumptions   last number: $(grep -o -E '^[0-9]+\.' $PKG/docs/assumptions.md | tail -1 | tr -d '.')"

echo; echo "== mutation set (journal of the last recorded run)"
tail -n 1 $PKG/tests/mutation/journal.jsonl | tr ',' '\n' | grep -E '"(caught|of|open|not_caught|error|date_utc|last_command)"' | tr -d '{}"' | sed 's/^ *//' | paste -sd';' -
grep -B8 "^  'open':" $PKG/tests/mutation/safeguards.py | grep -o "'id': '[^']*'" | sed "s/'id': /open break: /"

echo; echo "== records to read (newest change first)"
for f in $PKG/docs/gates/*.md $PKG/docs/plan.md $PKG/docs/open-questions.uk.md; do
  [ -f "$f" ] && echo "$(git log -1 --format='%cs' -- "$f") $f"
done | sort -r
echo; echo "Project note: claude/tmj-mri.md (read it with the Projects tool); questions for the clinician: $PKG/docs/open-questions.uk.md"
