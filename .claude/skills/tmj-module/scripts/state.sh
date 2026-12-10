#!/usr/bin/env bash
# State of packages/dental-tmj-mri, read from the files of the clone. Changes nothing.
# Usage: bash .claude/skills/tmj-module/scripts/state.sh
#   (the path is from the root of the clone; the script itself may be started from any folder inside it)
# Exit 1 when a file it reads is missing or the journal has no summary (a line says which),
# 2 outside a clone that holds the package.
set -u
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "not inside a git clone"; exit 2; }
cd "$ROOT" || exit 2
PKG=packages/dental-tmj-mri
[ -d "$PKG" ] || { echo "$PKG is not in this clone"; exit 2; }
missing=0
have() { [ -f "$1" ] || { echo "MISSING: $1"; missing=1; return 1; }; }

echo "== repository"
branch=$(git branch --show-current 2>/dev/null)
echo "branch        ${branch:-(detached HEAD)}   (the work is committed on main and pushed from it)"
echo "HEAD          $(git log -1 --format='%h %cs %s' | cut -c1-110)"
echo "origin/main   $(git log -1 --format='%h %cs' origin/main 2>/dev/null || echo 'not fetched') (as last fetched: run git fetch origin main)"
echo "ahead/behind  $(git rev-list --left-right --count HEAD...origin/main 2>/dev/null | awk '{print $1" ahead, "$2" behind origin/main"}')"
echo "working tree  $(git status --short | wc -l | tr -d ' ') changed or untracked files; stash: $(git stash list | wc -l | tr -d ' ')"
if [ "$(git rev-parse --is-shallow-repository 2>/dev/null)" = true ]; then
  echo "SHALLOW CLONE: the commits and dates below can be those of the clone's boundary (git fetch --unshallow origin)"
fi
echo "last commit of the package: $(git log -1 --format='%h %cs %s' -- $PKG | cut -c1-120)"

echo; echo "== versions (from the files)"
have $PKG/pyproject.toml && echo "package       $(grep -m1 '^version' $PKG/pyproject.toml | cut -d'"' -f2)"
R=$PKG/src/tmjmri/rules/tmj_rules.yaml
have $R && echo "rules         $(grep -m1 '^rules_version' $R | tr -d '"') ; approval: $(grep -m1 -A3 '^approval' $R | grep -m1 'status' | sed 's/^ *//')"
ls $PKG/src/tmjmri/schemas/*.schema.json >/dev/null 2>&1 || { echo "MISSING: $PKG/src/tmjmri/schemas/*.schema.json"; missing=1; }
for f in $PKG/src/tmjmri/schemas/*.schema.json; do
  [ -f "$f" ] && printf '%-17s %s\n' "$(basename "$f" .schema.json)" "$(grep -o '"const": *"[0-9]*\.[0-9]*\.[0-9]*"' "$f" | head -1 | cut -d'"' -f4)"
done
G=$PKG/src/tmjmri/report/glossary.yaml
have $G && echo "glossary      $(grep -m1 -E '^(glossary_)?version:' $G | tr -d '"'); proposed terms: $(grep -c 'src: proposed' $G)"
have $PKG/docs/clinical-definitions.md && echo "definitions   $(grep -m1 -o -E 'v[0-9]+\.[0-9]+' $PKG/docs/clinical-definitions.md)"
if ls $PKG/docs/adr/[0-9]*.md >/dev/null 2>&1; then echo "newest ADR    $(cd $PKG/docs/adr && ls [0-9]*.md | tail -1)"
else echo "MISSING: $PKG/docs/adr/NNNN-*.md"; missing=1; fi
have $PKG/docs/assumptions.md && echo "assumptions   last number: $(grep -o -E '^[0-9]+\.' $PKG/docs/assumptions.md | tail -1 | tr -d '.')"

echo; echo "== mutation set (journal of the last recorded run)"
J=$PKG/tests/mutation/journal.jsonl
if have $J; then
  python3 - "$J" <<'EOF' || missing=1
import json
import sys

rows = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8") if line.strip()]
summary = next((r["summary"] for r in reversed(rows) if "summary" in r), None)
if summary is None:
    print("NO SUMMARY in the journal: its last run did not finish; run the set again")
    sys.exit(1)
keys = ("caught", "of", "open", "not_caught", "error", "not_run", "date_utc", "last_command")
print("; ".join(f"{k}: {summary[k]}" for k in keys if k in summary))
for r in rows:
    if "id" in r and r.get("status") != "caught":
        print(f"{r.get('status', '?')}: {r['id']}   (what it protects, and why it is open: python3 .claude/skills/tmj-module/scripts/weak_catches.py)")
EOF
fi

echo; echo "== records to read (newest change first)"
have $PKG/docs/plan.md; have $PKG/docs/open-questions.uk.md
for f in $PKG/docs/gates/*.md $PKG/docs/plan.md $PKG/docs/open-questions.uk.md; do
  [ -f "$f" ] && echo "$(git log -1 --format='%cs' -- "$f") $f"
done | sort -r
echo; echo "Project note: claude/tmj-mri.md (Projects tool, project_read); questions for the clinician: $PKG/docs/open-questions.uk.md"
exit $missing
