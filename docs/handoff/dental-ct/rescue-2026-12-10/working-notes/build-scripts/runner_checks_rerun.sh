#!/bin/bash
# The steps of the two batteries whose scripts changed after their first run (10.12.2026): root_tests.sh (a package's
# test file is refused) and mutants_runner.py (two messages).   usage: bash runner_checks_rerun.sh <rescue dir>
R=$1
G=/home/claude/dental_os/skills/dental-os-stage-gate
W=$R/gitdemo/wt_nt
L=$R/gate-check8
mkdir -p $L
cd /home/claude/dental_os || exit 2
step() { echo; echo "### $*"; }
run() { echo "\$ $*" | sed "s#$R#<scratch>#g"; "$@" 2>&1 | sed "s#$R#<scratch>#g"; echo "exit ${PIPESTATUS[0]}"; }
export PKG_DIR=$W/packages/dental-ct

step "T12 root_tests.sh: a fresh log, again, other settings, a package's test file, a log inside the tree"
run bash $G/scripts/root_tests.sh $W $L/r.log tests/test_ct_skills.py
run bash $G/scripts/root_tests.sh $W $L/r.log tests/test_ct_skills.py
sed "s#$R#<scratch>#g" $L/r.log
EXTRA_ENV="DEMO=1" run bash $G/scripts/root_tests.sh $W $L/r.log tests/test_ct_skills.py
run bash $G/scripts/root_tests.sh $W $L/r2.log packages/dental-ct/tests/test_traceability.py
run bash $G/scripts/root_tests.sh $W $L/r2.log tests/test_no_such.py
run bash $G/scripts/root_tests.sh $W $W/in-tree.log
step "M1 the example list: the control survives, the mutant is killed"
run python3 $G/scripts/mutants_runner.py $G/references/mutants-example.py $L/mut-a
cat $L/mut-a/log.jsonl
step "M2 an id that is not in the list"
run python3 $G/scripts/mutants_runner.py $G/references/mutants-example.py $L/mut-a ZZ9
step "M3 a wrong file name and an old text that is not there"
run python3 $G/scripts/mutants_runner.py $R/gate-check5/lists/broken.py $L/mut-b
step "M4 a control that does not survive"
run python3 $G/scripts/mutants_runner.py $R/gate-check5/lists/dead_control.py $L/mut-c
step "M5 the out dir inside the package; no such list; the time limit"
run python3 $G/scripts/mutants_runner.py $G/references/mutants-example.py $W/packages/dental-ct/mut-out
run python3 $G/scripts/mutants_runner.py $R/gate-check5/lists/no_such_list.py $L/mut-d
MUTANT_TIMEOUT=1 run python3 $G/scripts/mutants_runner.py $G/references/mutants-example.py $L/mut-e K0
tail -1 $L/mut-e/log.jsonl | cut -c1-300
git -C $W status --short | wc -l
echo; echo "ALL STEPS DONE $(date -u +%FT%TZ)"
