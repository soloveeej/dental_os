#!/bin/bash
# Checks of files.sh, root_tests.sh and sum_log.py after the second agent's findings (10.12.2026).
# usage: bash runner_checks_2.sh <rescue dir>     Writes logs into <rescue dir>/gate-check4 (a new folder).
R=$1
S=/home/claude/dental_os/skills/dental-os-stage-gate/scripts
W=$R/gitdemo/wt_nt            # a trial worktree (branch wip/dental-ct-notrack of the trial clone), clean
L=$R/gate-check4
cd /home/claude/dental_os || exit 2
step() { echo; echo "### $*"; }
run() { echo "\$ $*" | sed "s#$R#<scratch>#g"; "$@" 2>&1 | sed "s#$R#<scratch>#g"; echo "exit ${PIPESTATUS[0]}"; }

step "T1 a fresh log, one file"
run bash $S/files.sh $W $L/a.log tests/test_numbers_registered.py
sed "s#$R#<scratch>#g" $L/a.log
step "T2 the same call again: nothing is run"
run bash $S/files.sh $W $L/a.log tests/test_numbers_registered.py
tail -2 $L/a.log
step "T3 the same log with MARK=slow: refused (the rc=5 of a normal run must not stand for a slow run)"
MARK=slow run bash $S/files.sh $W $L/a.log tests/test_numbers_registered.py
step "T4 the same log for another package: refused"
PKG=dental-case run bash $S/files.sh $W $L/a.log
step "T5 the same log with other EXTRA_ENV: refused"
EXTRA_ENV="DEMO=1" run bash $S/files.sh $W $L/a.log tests/test_numbers_registered.py
step "T6 wrong arguments"
run bash $S/files.sh $W $W/in-tree.log tests/test_numbers_registered.py
run bash $S/files.sh $W "$UNSET_FOLDER/x.log" tests/test_numbers_registered.py
run bash $S/files.sh $W $L/b.log tests/test_no_such_file.py
run bash $S/files.sh $W $L/b.log packages/dental-ct/tests/test_numbers_registered.py
run bash $S/files.sh $R/no-such-tree $L/b.log
run bash $S/files.sh
ls $L/b.log 2>&1 | sed "s#$R#<scratch>#g"
step "T7 a log in a folder that is not there yet; a relative VENV_PY; a lock of one's own"
VENV_PY=.venv/bin/python PYTEST_LOCK=$L/own.lock run bash $S/files.sh $W $L/new-folder/c.log tests/test_traceability.py
ls $L/own.lock $L/new-folder/c.log | sed "s#$R#<scratch>#g"
step "T8 a file that fails (the time limit of 1 s), then passes on the same state: .fail is kept under another name"
FILE_TIMEOUT=1 run bash $S/files.sh $W $L/d.log tests/test_data_transfer_texts.py
ls $L | grep '^d.log' ; run python3 -I $S/sum_log.py $L/d.log
run bash $S/files.sh $W $L/d.log tests/test_data_transfer_texts.py
ls $L | grep '^d.log' ; run python3 -I $S/sum_log.py $L/d.log
step "T9 the tree changes during the run: TREE CHANGED, exit 3; the log is not continued even on the old state"
( sleep 3; echo x > $W/zz_untracked_during_run.txt ) &
run bash $S/files.sh $W $L/e.log tests/test_data_transfer_texts.py tests/test_numbers_registered.py
wait
tail -2 $L/e.log | sed "s#$R#<scratch>#g"
run python3 -I $S/sum_log.py $L/e.log
mv $W/zz_untracked_during_run.txt $L/zz_untracked_during_run.txt.moved-out
git -C $W status --short | wc -l
run bash $S/files.sh $W $L/e.log tests/test_numbers_registered.py
step "T10 a run cut off (its shell is stopped by its process id), then a call for another file into the same log: not finished"
bash $S/files.sh $W $L/f.log tests/test_data_transfer_texts.py tests/test_numbers_registered.py > $L/f.out 2>&1 &
pid=$!; sleep 3; kill $pid; wait $pid 2>/dev/null; echo "stopped process $pid"
run bash $S/files.sh $W $L/f.log tests/test_traceability.py
sed "s#$R#<scratch>#g" $L/f.log
run python3 -I $S/sum_log.py $L/f.log
run bash $S/files.sh $W $L/f.log tests/test_data_transfer_texts.py tests/test_numbers_registered.py
run python3 -I $S/sum_log.py $L/f.log
step "T11 sum_log: no such log; no argument; rc=0 without a summary line"
run python3 -I $S/sum_log.py $L/no-such.log
python3 -I $S/sum_log.py > /dev/null; echo "exit $? (no argument)"
printf '# tree 000000000000 packages/dental-ct mark=[not slow] env=[] python=[x] at 0000000\n# asked 1: tests/test_x.py\ntests/test_x.py rc=0 1s maxrss_mb=1 :: \nDONE 2026-12-10T00:00:00Z asked 1, run now 1\n' > $L/g.log
run python3 -I $S/sum_log.py $L/g.log
step "T12 root_tests.sh: a fresh log, again, other settings, wrong file"
run bash $S/root_tests.sh $W $L/r.log tests/test_ct_skills.py
run bash $S/root_tests.sh $W $L/r.log tests/test_ct_skills.py
sed "s#$R#<scratch>#g" $L/r.log
EXTRA_ENV="DEMO=1" run bash $S/root_tests.sh $W $L/r.log tests/test_ct_skills.py
run bash $S/root_tests.sh $W $L/r2.log packages/dental-ct/tests/test_traceability.py
run bash $S/root_tests.sh $W $W/in-tree.log
step "T13 two runs at once wait for one another (the default lock: pytest.lock in the venv's folder)"
bash $S/files.sh $W $L/h1.log tests/test_data_transfer_texts.py > /dev/null 2>&1 &
sleep 1
run bash $S/files.sh $W $L/h2.log tests/test_traceability.py
wait
grep ' rc=' $L/h1.log $L/h2.log | sed "s#$R#<scratch>#g"
ls -la /home/claude/dental_os/.venv/pytest.lock
step "T14 a package that imports another: dental-case sees the dental-ct of the same tree"
PKG=dental-case run bash $S/files.sh $W $L/k.log tests/test_package.py
sed -n 1p $L/k.log | sed "s#$R#<scratch>#g"
echo; echo "ALL STEPS DONE $(date -u +%FT%TZ)"
