#!/bin/bash
# One more check of files.sh and root_tests.sh (10.12.2026): the hash of the tree must not depend on whether git
# already tracks a file - a new file that is only added, and then committed, is the same state.
# usage: bash runner_checks_4.sh <rescue dir>
R=$1
S=/home/claude/dental_os/skills/dental-os-stage-gate/scripts
C=$R/gitdemo/dental_os
W=$R/gitdemo/wt_t15
L=$R/gate-check9
mkdir -p $L
cd /home/claude/dental_os || exit 2
step() { echo; echo "### $*"; }
run() { echo "\$ $*" | sed "s#$R#<scratch>#g"; "$@" 2>&1 | sed "s#$R#<scratch>#g"; echo "exit ${PIPESTATUS[0]}"; }
git -C $C fetch -q origin && git -C $C worktree add -q --no-track $W -b wip/dental-ct-t15 origin/main
git -C $W config user.email trial@example.com; git -C $W config user.name trial
step "T15a a clean tree: a fresh log"
run bash $S/files.sh $W $L/a.log tests/test_traceability.py
sed -n 1p $L/a.log | cut -c1-40
step "T15b a new file that git does not track yet: the content of the tree changed, the old log is refused; a new log"
printf 'a trial note\n' > $W/packages/dental-ct/docs/zz-trial-note.md
run bash $S/files.sh $W $L/a.log tests/test_traceability.py
run bash $S/files.sh $W $L/b.log tests/test_traceability.py
sed -n 1p $L/b.log | cut -c1-40
step "T15c the same file after git add: the same state, the log goes on and runs nothing"
git -C $W add packages/dental-ct/docs/zz-trial-note.md
run bash $S/files.sh $W $L/b.log tests/test_traceability.py
step "T15d the same file after the commit: still the same state"
git -C $W commit -q -m "ct: a trial note (never pushed)"
run bash $S/files.sh $W $L/b.log tests/test_traceability.py
tail -3 $L/b.log
step "T15e a fresh checkout of that commit has the same hash"
git -C $C worktree add -q --detach $R/gitdemo/wt_t15b wip/dental-ct-t15
run bash $S/files.sh $R/gitdemo/wt_t15b $L/c.log tests/test_traceability.py
sed -n 1p $L/b.log | cut -c1-40; sed -n 1p $L/c.log | cut -c1-40
step "T15f root_tests.sh: the same four states"
printf 'another trial note\n' > $W/docs/zz-trial-note.md
run bash $S/root_tests.sh $W $L/r.log tests/test_ct_skills.py
git -C $W add docs/zz-trial-note.md
run bash $S/root_tests.sh $W $L/r.log tests/test_ct_skills.py
git -C $W commit -q -m "root: a trial note (never pushed)"
run bash $S/root_tests.sh $W $L/r.log tests/test_ct_skills.py
cat $L/r.log | sed "s#$R#<scratch>#g"
step "T15g the earlier steps that depend on the hash, once more: a change during the run; other settings"
( sleep 2; echo x > $W/zz_untracked_during_run.txt ) &
run bash $S/files.sh $W $L/d.log tests/test_data_transfer_texts.py tests/test_traceability.py
wait
mv $W/zz_untracked_during_run.txt $L/zz_untracked_during_run.txt.moved-out
MARK=slow run bash $S/files.sh $W $L/b.log tests/test_traceability.py
echo; echo "ALL STEPS DONE $(date -u +%FT%TZ)"
