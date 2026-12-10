#!/usr/bin/env bash
# A TRIAL of step 4 of the owner's request of 10.12.2026 for the two skills that belong to dental-seg alone:
#   skills/dental-os-seg -> .claude/skills/seg-module,  skills/dental-os-pod-run -> .claude/skills/seg-pod-run.
# It shows what the move takes; it commits nothing and pushes nothing.
# usage: bash skills_move_trial.sh <a clean work tree of dental_os made for the trial> <python that has pytest>
#   e.g. git worktree add <folder outside the clone> origin/main, then this script with that folder.
# Never run it in the clone you commit from: it leaves the tree changed.
set -u
TREE="${1:?give a work tree made for the trial}"; PY="${2:?give a python with pytest}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$TREE" || exit 2
[ -z "$(git status --porcelain)" ] || { echo "the tree is not clean - the trial wants its own work tree"; exit 2; }
T="tests/test_seg_skills.py tests/test_photo_skills.py tests/test_ct_skills.py"
run() { "$PY" -m pytest -q -p no:cacheprovider $T 2>&1 | grep -E "^FAILED|passed|failed|error" ; }
echo "== 1. before any change, at $(git rev-parse --short HEAD): the three skills tests"; run
echo "== 2. the bare move the request describes: git mv, and name = the folder's name"
mkdir -p .claude/skills
git mv skills/dental-os-seg .claude/skills/seg-module && git mv skills/dental-os-pod-run .claude/skills/seg-pod-run || exit 1
sed -i '0,/^name: dental-os-seg$/s//name: seg-module/' .claude/skills/seg-module/SKILL.md
sed -i '0,/^name: dental-os-pod-run$/s//name: seg-pod-run/' .claude/skills/seg-pod-run/SKILL.md
run
echo "== 3. what else the move takes: the paths and names in every live file that names the two skills"
FILES=$(git grep -l -E 'dental-os-seg\b|dental-os-pod-run' -- .claude/skills skills README.md packages/dental-seg/docs/STATUS.md)
echo "$FILES" | sed 's/^/   /'
sed -i -E 's#skills/dental-os-seg\b#.claude/skills/seg-module#g; s#skills/dental-os-pod-run\b#.claude/skills/seg-pod-run#g; s#\bdental-os-seg\b#seg-module#g; s#\bdental-os-pod-run\b#seg-pod-run#g' $FILES
echo "   left in those places: $(git grep -n -E 'dental-os-seg\b|dental-os-pod-run' -- .claude/skills skills README.md packages/dental-seg/docs/STATUS.md | wc -l) lines"
echo "== 4. ... and the test itself"
"$PY" -I "$HERE/skills_move_test_edit.py" tests/test_seg_skills.py || exit 1
run
echo "== 5. the shared lint (skills/dental-os-handover/scripts/skill_lint.py) on the two moved skills"
"$PY" -I skills/dental-os-handover/scripts/skill_lint.py .claude/skills/seg-module .claude/skills/seg-pod-run; echo "   lint exit $?"
echo "== 6. the guard on every file the trial touched"
git add -A
python3 scripts/guard_private_files.py $(git status --porcelain | awk '{print $NF}'); echo "   guard exit $?"
echo "== 7. what the trial changed"
git status --porcelain | awk '{print $1}' | sort | uniq -c | sed 's/^/   /'
git status --porcelain | grep -v '^R  ' | sed 's/^/   /'
echo "TRIAL DONE - nothing committed, nothing pushed"
