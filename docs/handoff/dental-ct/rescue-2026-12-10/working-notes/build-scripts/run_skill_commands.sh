#!/bin/bash
# Step 4 of the rescue: every heavier command of the two new skills and of the additions to the shared ones, run
# once from the clone's copies of the scripts; each command and the tail of its output go to the log.
# The worktree, branch and merge commands run in a scratch clone, so the user's clone gets no demo branch.
R=/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue
REPO=/home/claude/dental_os
LOG=$R/run/skill-commands-heavy.txt
export AUDIT_DIR=$R/gate-check
mkdir -p "$AUDIT_DIR"; touch "$AUDIT_DIR/pytest.lock"
: > "$LOG"
run() {
  echo "\$ $*" >> "$LOG"
  ( eval "$*" ) > "$R/run/.out2" 2>&1; rc=$?
  grep -v "UV_NATIVE_TLS" "$R/run/.out2" | tail -${TAILN:-12} | cut -c1-220 >> "$LOG"
  echo "[exit $rc]" >> "$LOG"; echo >> "$LOG"
}
cd "$REPO" || exit 2
SG=skills/dental-os-stage-gate/scripts
CT=skills/dental-os-ct-module/scripts

# --- ct-module, section 3: static rules after any change of code
rm -f "$AUDIT_DIR/static.log"
run "bash $SG/files.sh \"\$PWD\" \"\$AUDIT_DIR/static.log\" tests/test_v0_fixes.py tests/test_numbers_registered.py tests/test_data_transfer_texts.py tests/test_traceability.py; cat \"\$AUDIT_DIR/static.log\""
run "python3 -I $SG/sum_log.py \"\$AUDIT_DIR/static.log\""

# --- stage-gate: a WIP branch in its own worktree (scratch clone), tests of that tree, the consumer, root tests
rm -rf "$R/gitdemo"; mkdir -p "$R/gitdemo"
run "git clone -q $REPO $R/gitdemo/dental_os && cd $R/gitdemo/dental_os && git worktree add ../wt_demo -b wip/dental-ct-demo origin/main 2>&1 | tail -2 && git worktree list"
rm -f "$AUDIT_DIR"/demo*.log
run "bash $SG/files.sh $R/gitdemo/wt_demo \"\$AUDIT_DIR/demo.log\" tests/test_traceability.py tests/test_numbers_registered.py; cat \"\$AUDIT_DIR/demo.log\""
run "PKG=dental-case bash $SG/files.sh $R/gitdemo/wt_demo \"\$AUDIT_DIR/demo-case.log\" tests/test_vocab_schema.py tests/test_declare.py; cat \"\$AUDIT_DIR/demo-case.log\""
run "bash $SG/root_tests.sh $R/gitdemo/wt_demo \"\$AUDIT_DIR/demo-root.log\" tests/test_anchor_contract.py; cat \"\$AUDIT_DIR/demo-root.log\""
# which tree was imported: the worktree's own src, not the editable install of the clone
run "cd $R/gitdemo/wt_demo/packages/dental-ct && PYTHONPATH=$R/gitdemo/wt_demo/packages/dental-ct/src $REPO/.venv/bin/python -c 'import dentalct; print(dentalct.__file__)'"

# --- stage-gate: the author's mutants on that worktree (control K0 must survive, A1 must be killed)
run "PKG_DIR=$R/gitdemo/wt_demo/packages/dental-ct python3 $SG/mutants_runner.py skills/dental-os-stage-gate/references/mutants-example.py \"\$AUDIT_DIR/mut1\"; cat \"\$AUDIT_DIR/mut1/log.jsonl\" | cut -c1-200; ls \"\$AUDIT_DIR/mut1\""

# --- landing.md, section 2: a trial merge with rerere, then the real merge repeats the recorded resolution
run "cd $R/gitdemo/dental_os && git config user.email demo@example.com && git config user.name demo && git worktree add -q ../wt_demo2 -b wip/dental-ct-demo2 origin/main && printf 'line of demo\n' >> ../wt_demo/packages/dental-ct/docs/licences.md && git -C ../wt_demo commit -q -am 'ct: demo change 1' && printf 'line of demo2\n' >> ../wt_demo2/packages/dental-ct/docs/licences.md && git -C ../wt_demo2 commit -q -am 'ct: demo change 2' && git branch -vv | cut -c1-90"
run "cd $R/gitdemo/dental_os && git config rerere.enabled true && git worktree add -q --detach ../wt_trial wip/dental-ct-demo2 && git -C ../wt_trial merge --no-edit wip/dental-ct-demo; git -C ../wt_trial status --short"
run "cd $R/gitdemo/wt_trial && python3 - <<'EOF'
from pathlib import Path
p = Path('packages/dental-ct/docs/licences.md')
lines = [l for l in p.read_text(encoding='utf-8').splitlines() if not l.startswith(('<<<<<<<', '=======', '>>>>>>>'))]
p.write_text('\n'.join(lines) + '\n', encoding='utf-8')
EOF
git add -A && git -c core.hooksPath=/dev/null commit -q --no-edit && git log --oneline -1 && tail -3 packages/dental-ct/docs/licences.md"
run "cd $R/gitdemo/dental_os && git worktree remove --force ../wt_trial && git worktree prune && git worktree list"
run "cd $R/gitdemo/dental_os && git -C ../wt_demo2 merge --no-edit wip/dental-ct-demo; git -C ../wt_demo2 status --short; tail -3 ../wt_demo2/packages/dental-ct/docs/licences.md"
run "cd $R/gitdemo/wt_demo2 && git merge --abort; git status --short | wc -l; git log --oneline -1"

# --- ct-module, section 3 step 5: phantom outputs of this tree, twice in one environment; --update in the scratch tree
rm -rf "$AUDIT_DIR/out_now" "$AUDIT_DIR/out_upd"
TAILN=4 run "bash $CT/phantom_outputs.sh \"\$PWD\" \"\$AUDIT_DIR/out_now\""
TAILN=4 run "bash $CT/phantom_outputs.sh \"\$PWD\" \"\$AUDIT_DIR/out_now\""
TAILN=6 run "python3 -I $CT/outputs_compare.py $R/casefix/out_a \"\$AUDIT_DIR/out_now\" --by-key"
TAILN=8 run "python3 -I $CT/outputs_compare.py packages/dental-case/tests/data/modules \"\$AUDIT_DIR/out_now\" --by-key --show 3"
TAILN=10 run "python3 -I $CT/what_changed.py packages/dental-case/tests/data/modules \"\$AUDIT_DIR/out_now\""
TAILN=4 run "git -C $R/gitdemo/wt_demo checkout -q -- . ; git -C $R/gitdemo/wt_demo reset -q --hard origin/main; bash $CT/phantom_outputs.sh $R/gitdemo/wt_demo \"\$AUDIT_DIR/out_upd\" --update"
run "git -C $R/gitdemo/wt_demo status --short"

# --- torch: not here
run "bash $SG/torch_pytest.sh \"\$PWD/packages/dental-ct\" tests/test_predict_slabs.py -q -p no:cacheprovider -o addopts="

# --- handover additions
rm -rf "$R/replay4"
run "python3 -I skills/dental-os-handover/scripts/replay_files.py $R/turns $R/replay4"
run "python3 -I skills/dental-os-handover/scripts/replay_files.py $R/turns $R/replay4"
run "python3 -I skills/dental-os-handover/scripts/secret_scan.py $R/replay4/files | cut -c1-150"
run "git status --short | cut -c1-100"
echo "ALL DONE $(date -u +%FT%TZ)" >> "$LOG"
