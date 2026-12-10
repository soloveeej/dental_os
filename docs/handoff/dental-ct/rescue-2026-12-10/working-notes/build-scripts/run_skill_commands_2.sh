#!/bin/bash
# Step 4 of the rescue, second pass (10.12.2026): the commands of the two dental-ct skills and of the additions to the
# shared ones, as their SKILL.md and references now give them, each run once.  Read-only commands run in the user's
# clone; everything that makes a branch, a worktree, a commit or a push runs against a throwaway bare "server" and a
# clone of it, so the user's clone and GitHub get nothing.  Full suites are replaced by a few named files here (said
# at each place); the full suite itself is a separate run.
# usage: bash run_skill_commands_2.sh <rescue dir> <new folder for this run>
R=$1; D=$2
[ -n "$R" ] && [ -n "$D" ] && [ ! -e "$D" ] || { echo "usage: run_skill_commands_2.sh <rescue dir> <new folder>"; exit 2; }
REPO=/home/claude/dental_os
SG=$REPO/skills/dental-os-stage-gate
CT=$REPO/skills/dental-os-ct-module
HO=$REPO/skills/dental-os-handover
mkdir -p "$D/audit" || exit 2
export AUDIT_DIR=$D/audit
step() { echo; echo "## $*"; }
run() {   # run "<where>" "<command line as the skill gives it>"
  local where=$1; shift
  echo "\$ $*" | sed "s#$R#<scratch>#g"
  ( cd "$where" && eval "$*" ) 2>&1 | grep -v UV_NATIVE_TLS | tail -${TAILN:-14} | cut -c1-230 | sed "s#$R#<scratch>#g"
  echo "[exit ${PIPESTATUS[0]}]"
}

step "A. ct-module, SKILL.md section 2 - the first actions (the user's clone, read-only)"
run $REPO 'git -C /home/claude/dental_os rev-parse --show-toplevel'
run $REPO 'git status --short | wc -l; git log --oneline --branches --not --remotes | wc -l; git worktree list'
run $REPO 'git push --dry-run origin main'
TAILN=60 run $REPO 'bash skills/dental-os-ct-module/scripts/state.sh'
TAILN=3 run $REPO 'uv sync --all-packages'
run $REPO 'uv run --no-sync pre-commit install'
TAILN=6 run $REPO 'uv run --no-sync dentalct check-config'
run $REPO 'git log --oneline c2643df..origin/main -- packages/dental-ct'
run $REPO 'git ls-remote --heads origin | grep -E "wip/|audit"'

step "the throwaway server and its clone"
git clone -q --bare $REPO $D/server.git && git -C $R/gitdemo/dental_os push -q $D/server.git wip/dental-ct-stage6:wip/dental-ct-stage6 \
  && git clone -q $D/server.git $D/work && cd $D/work && git config user.email trial@example.com && git config user.name trial && git config rerere.enabled true
W=$D/work
run $W 'git status --short; git log --oneline --branches --not --remotes; git worktree list'
run $W 'git switch -q main && git fetch -q origin main && git merge -q --ff-only origin/main'

step "B. ct-module, section 3 - the cycle of a change (in the clone of the throwaway server)"
run $W "bash $SG/scripts/files.sh \"\$PWD\" \"\$AUDIT_DIR/static-1.log\" tests/test_v0_fixes.py tests/test_numbers_registered.py tests/test_data_transfer_texts.py tests/test_traceability.py"
run $W "bash $SG/scripts/files.sh \"\$PWD\" \"\$AUDIT_DIR/part-1.log\" tests/test_report.py"
echo "(the pitfall 'No space left': another place for pytest's temporary folders)"
run $W "mkdir -p \"\$AUDIT_DIR/tmp\" && EXTRA_ENV=\"TMPDIR=\$AUDIT_DIR/tmp\" bash $SG/scripts/files.sh \"\$PWD\" \"\$AUDIT_DIR/tmp-1.log\" tests/test_report.py; ls \"\$AUDIT_DIR/tmp\""
echo "(the whole suite - files.sh with no file named - is a separate 50-minute run; here one root test stands for root_tests.sh)"
run $W "bash $SG/scripts/root_tests.sh \"\$PWD\" \"\$AUDIT_DIR/root-1.log\" tests/test_anchor_contract.py"
run $W "python3 -I $SG/scripts/sum_log.py \"\$AUDIT_DIR/static-1.log\" \"\$AUDIT_DIR/part-1.log\" \"\$AUDIT_DIR/root-1.log\""
TAILN=3 run $W 'git worktree add --detach ../wt_before origin/main'
TAILN=3 run $W "bash $CT/scripts/phantom_outputs.sh ../wt_before \"\$AUDIT_DIR/out_before\""
TAILN=3 run $W "bash $CT/scripts/phantom_outputs.sh \"\$PWD\" \"\$AUDIT_DIR/out_after\""
TAILN=4 run $W "python3 -I $CT/scripts/outputs_compare.py \"\$AUDIT_DIR/out_before\" \"\$AUDIT_DIR/out_after\" --by-key"
TAILN=6 run $W "python3 -I $CT/scripts/what_changed.py \"\$AUDIT_DIR/out_before\" \"\$AUDIT_DIR/out_after\""
TAILN=6 run $W "python3 -I $CT/scripts/outputs_compare.py packages/dental-case/tests/data/modules/dental-ct \"\$AUDIT_DIR/out_after/dental-ct\" --by-key"
echo "(commands.md, section 4)"
TAILN=4 run $REPO 'python3 -I packages/dental-ct/docs/ct-analysis/build/verify_build.py'
TAILN=3 run $REPO '.venv/bin/python -I packages/dental-ct/scripts/traceability.py --check'
TAILN=2 run $REPO 'uv run --no-sync ruff check --select F,E9 packages/dental-ct'
echo "(the guard line of the commit step: a clean index, then a file with a forbidden name - added with -f past .gitignore, to see the guard itself refuse)"
run $W 'printf "note\n" >> packages/dental-ct/docs/licences.md && git add packages/dental-ct && git diff --cached --name-only -z | xargs -0 -r python3 scripts/guard_private_files.py || echo "сторож відмовив: не коміть"'
run $W 'printf "id,card\n" > packages/dental-ct/docs/demo_private.csv && git add -f packages/dental-ct && git diff --cached --name-only -z | xargs -0 -r python3 scripts/guard_private_files.py || echo "сторож відмовив: не коміть"'
run $W 'git reset -q && git checkout -- packages/dental-ct/docs/licences.md && mv packages/dental-ct/docs/demo_private.csv ../demo_private.csv.moved-out && git status --short | wc -l'

step "C. stage-gate, section 3 - a WIP branch in its own tree, mutants, runs"
run $W 'git worktree add --no-track ../wt_s1 -b wip/dental-ct-s1 origin/main && git worktree list'
F=packages/dental-ct/docs/licences.md
run $W "sed -i '1s/.*/# Licences - the heading as stage ONE words it/' ../wt_s1/$F && git -C ../wt_s1 commit -q -am 'ct: WIP - stage one (trial; not for main)' && git -C ../wt_s1 push -q origin HEAD:wip/dental-ct-s1 && git -C ../wt_s1 status -sb | head -1"
run $W "PKG_DIR=\"\$PWD/../wt_s1/packages/dental-ct\" python3 $SG/scripts/mutants_runner.py $SG/references/mutants-example.py \"\$AUDIT_DIR/mut1\""
echo "(named files stand for the full suite of the stage tree)"
run $W "bash $SG/scripts/files.sh \"\$PWD/../wt_s1\" \"\$AUDIT_DIR/full-1.log\" tests/test_data_transfer_texts.py tests/test_traceability.py"
run $W "PKG=dental-case bash $SG/scripts/files.sh \"\$PWD/../wt_s1\" \"\$AUDIT_DIR/case-1.log\" tests/test_package.py"
run $W "bash $SG/scripts/root_tests.sh \"\$PWD/../wt_s1\" \"\$AUDIT_DIR/root-s1.log\" tests/test_anchor_contract.py"
run $W "python3 -I $SG/scripts/sum_log.py \"\$AUDIT_DIR/full-1.log\" \"\$AUDIT_DIR/case-1.log\" \"\$AUDIT_DIR/root-s1.log\""
run $W "bash $SG/scripts/torch_pytest.sh ../wt_s1/packages/dental-ct tests/test_predict_slabs.py -q -p no:cacheprovider -o addopts="
run $W "PYTHONPATH=\$PWD/../wt_s1/packages/dental-ct/src $REPO/.venv/bin/python -c 'import dentalct; print(dentalct.__file__)'"

step "landing.md, section 1 - a stage branch that lies only on the server; an earlier stage merged down into the next"
run $W 'git fetch -q origin "+refs/heads/wip/dental-ct-stage6:refs/remotes/origin/wip/dental-ct-stage6" && git worktree add --no-track -b wip/dental-ct-stage6 ../wt_stage6 origin/wip/dental-ct-stage6 2>&1 | head -1; git -C ../wt_stage6 status -sb | head -1'
run $W 'git merge-base origin/main wip/dental-ct-s1 | cut -c1-7; git log --oneline -1 origin/main | cut -c1-7'
run $W "git worktree add -q --no-track ../wt_s2 -b wip/dental-ct-s2 origin/main && sed -i '1s/.*/# Licences - the heading as stage TWO words it/' ../wt_s2/$F && git -C ../wt_s2 commit -q -am 'ct: WIP - stage two (trial; not for main)' && git -C ../wt_s2 log --oneline -1 | cut -c9-"

step "landing.md, section 2 - the trial merge records its resolution, the real merge repeats it"
run $W 'git worktree add -q --detach ../wt_trial wip/dental-ct-s2 && git -C ../wt_trial merge --no-edit wip/dental-ct-s1; git -C ../wt_trial status --short'
run $W "sed -i '/^<<<<<<<\\|^=======\\|^>>>>>>>/d' ../wt_trial/$F && sed -i '2d' ../wt_trial/$F && sed -n 1,2p ../wt_trial/$F"
run $W 'git -C ../wt_trial add -A && git -C ../wt_trial commit -q --no-edit; git -C ../wt_trial log --oneline -1 | cut -c9-'
run $W 'git worktree remove --force ../wt_trial && git worktree prune && git worktree list | wc -l'
run $W "git -C ../wt_s2 merge --no-edit wip/dental-ct-s1; git -C ../wt_s2 status --short; grep -c '^<<<<<<<' ../wt_s2/$F"
printf 'ct: merge stage one into stage two (trial)\n' > $D/msg-merge.txt
run $W "git -C ../wt_s2 add $F && git -C ../wt_s2 commit -q -F $D/msg-merge.txt && git -C ../wt_s2 log --oneline -1 | cut -c9-"

step "landing.md, section 3 - the landing tree: fresh main plus the last stage, squashed; main moved meanwhile, so the squash stops"
run $W "sed -i '1s/.*/# Licences - the heading as ANOTHER CHAT words it/' $F && git commit -q -am 'ct: another chat (trial)' && git push -q origin main && git log --oneline -1 | cut -c9-"
run $W 'git fetch -q origin && git worktree add -q --no-track ../wt_land -b wip/dental-ct-land origin/main && git -C ../wt_land merge --squash wip/dental-ct-s2 && git -C ../wt_land reset -q; echo "exit of the pair: $?"; git -C ../wt_land status --short'
run $W "git -C ../wt_land checkout --theirs -- $F && grep -rn '^<<<<<<<' ../wt_land/packages | wc -l && git -C ../wt_land add -A && git -C ../wt_land reset -q && git -C ../wt_land status --short"
echo "(named files stand for the three full runs on the landing tree)"
run $W "bash $SG/scripts/files.sh \"\$PWD/../wt_land\" \"\$AUDIT_DIR/land-ct.log\" tests/test_data_transfer_texts.py tests/test_traceability.py"
run $W "PKG=dental-case bash $SG/scripts/files.sh \"\$PWD/../wt_land\" \"\$AUDIT_DIR/land-case.log\" tests/test_package.py"
run $W "bash $SG/scripts/root_tests.sh \"\$PWD/../wt_land\" \"\$AUDIT_DIR/land-root.log\" tests/test_anchor_contract.py"
run $W "python3 -I $SG/scripts/sum_log.py \"\$AUDIT_DIR\"/land-*.log"

step "landing.md, section 4 - commits by prefix and the push that waits for an unmoved main"
printf 'ct: trial landing of stages one and two\n' > $D/msg-ct.txt
run $W "git -C ../wt_land add packages/dental-ct && git -C ../wt_land commit -q -F $D/msg-ct.txt; git -C ../wt_land status --short | wc -l"
echo "(another chat pushes to main before the push)"
( cd $W && printf '\nline of another chat\n' >> docs/architecture.md && git commit -q -am 'root: another chat again (trial)' && git push -q origin main )
run $W 'git -C ../wt_land fetch -q origin && test "$(git -C ../wt_land rev-parse origin/main)" = "$(git -C ../wt_land rev-parse HEAD~1)" && git -C ../wt_land push origin HEAD:main; echo "exit of the three: $?"'
run $W 'git -C ../wt_land rebase -q origin/main && git -C ../wt_land diff --stat ORIG_HEAD HEAD -- packages/dental-ct packages/dental-case | tail -1; echo "(nothing above: the other chat touched neither package - only the repository tests repeat)"'
run $W "bash $SG/scripts/root_tests.sh \"\$PWD/../wt_land\" \"\$AUDIT_DIR/land-root.log\" tests/test_anchor_contract.py"
run $W "bash $SG/scripts/root_tests.sh \"\$PWD/../wt_land\" \"\$AUDIT_DIR/land-root-2.log\" tests/test_anchor_contract.py"
run $W 'git -C ../wt_land fetch -q origin && test "$(git -C ../wt_land rev-parse origin/main)" = "$(git -C ../wt_land rev-parse HEAD~1)" && git -C ../wt_land push origin HEAD:main; echo "exit of the three: $?"'
run $W 'git fetch -q origin && git log --oneline -1 origin/main | cut -c9-'

step "landing.md, section 5 - after the landing"
run $W 'git merge -q --ff-only origin/main && git log --oneline -1 | cut -c9-; git log --oneline origin/main..wip/dental-ct-land | wc -l'

step "D. handover additions - files rebuilt from the history, the scan before anything is copied"
TAILN=4 run $REPO "python3 -I $HO/scripts/replay_files.py $R/turns $D/replay"
TAILN=2 run $REPO "python3 -I $HO/scripts/replay_files.py $R/turns $D/replay"
TAILN=40 run $REPO "python3 -I $HO/scripts/secret_scan.py $R/turns $D/replay"
run $REPO "python3 -I $HO/scripts/secret_scan.py skills/dental-os-ct-module skills/dental-os-stage-gate"
step "the user's clone after all of it"
run $REPO 'git worktree list | wc -l; git branch --list | wc -l; git log --oneline -1 | cut -c1-7'
echo; echo "ALL DONE $(date -u +%FT%TZ)"
