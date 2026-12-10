#!/usr/bin/env bash
# The move of the two dental-ct skills to .claude/skills/ (step 4 of the request of 10.12.2026) - PREPARED, NOT APPLIED.
# It changes tests/test_ct_skills.py and the root README.md, which that request leaves to the consolidated step.
# Tried on a throwaway worktree of main @ 8766beb (trial-log.txt beside this file).  Run from the root of a clean clone:
#     bash docs/handoff/dental-ct/lift-2026-12-10/prepared/prepared-skill-move.sh
# It stages the renames, rewrites the names and paths, applies the diff of the test and stops before any commit.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
test -z "$(git status --porcelain)" || { echo "the tree is not clean: commit or stash first" >&2; exit 2; }
test -d skills/dental-os-ct-module -a -d skills/dental-os-stage-gate || { echo "the two skills are not in skills/ any more" >&2; exit 2; }

mkdir -p .claude/skills
git mv skills/dental-os-ct-module .claude/skills/ct-module
git mv skills/dental-os-stage-gate .claude/skills/ct-stage-gate

# names and paths: inside the two skills, in the dental-ct rows of the shared review skill, in the package's two
# READMEs and in the root README's table of skills.  Logs and records of earlier runs keep the old names on purpose.
mapfile -t files < <(git ls-files .claude/skills/ct-module .claude/skills/ct-stage-gate)
files+=(skills/dental-os-independent-review/SKILL.md skills/dental-os-independent-review/references/recheck-templates.md
        packages/dental-ct/README.md packages/dental-ct/docs/history/README.md README.md)
sed -i -e 's#skills/dental-os-ct-module#.claude/skills/ct-module#g' \
       -e 's#skills/dental-os-stage-gate#.claude/skills/ct-stage-gate#g' \
       -e 's#dental-os-ct-module#ct-module#g' \
       -e 's#dental-os-stage-gate#ct-stage-gate#g' "${files[@]}"
# two sentences that name the folder of the skills, not a skill
sed -i 's#(`skills/` у корені репозиторію)#(`.claude/skills/` у корені репозиторію)#' packages/dental-ct/README.md

git apply "$here/tests-test_ct_skills.py.diff"
git add -A .claude/skills/ct-module .claude/skills/ct-stage-gate skills/dental-os-independent-review packages/dental-ct/README.md \
        packages/dental-ct/docs/history/README.md README.md tests/test_ct_skills.py
echo "staged; nothing committed.  Read by hand before committing (README.md beside this script, section «Що лишається зробити руками»)."
