#!/bin/bash
# Checks of mutants_runner.py, torch_pytest.sh, phantom_outputs.sh + ct_fixtures.py, outputs_compare.py and
# what_changed.py after the second agent's findings (10.12.2026).   usage: bash runner_checks_3.sh <rescue dir>
R=$1
G=/home/claude/dental_os/skills/dental-os-stage-gate
C=/home/claude/dental_os/skills/dental-os-ct-module/scripts
W=$R/gitdemo/wt_nt
L=$R/gate-check5
cd /home/claude/dental_os || exit 2
step() { echo; echo "### $*"; }
run() { echo "\$ $*" | sed "s#$R#<scratch>#g"; "$@" 2>&1 | sed "s#$R#<scratch>#g"; echo "exit ${PIPESTATUS[0]}"; }
export PKG_DIR=$W/packages/dental-ct

step "M1 the example list: the control survives, the mutant is killed"
run python3 $G/scripts/mutants_runner.py $G/references/mutants-example.py $L/mut-a
cat $L/mut-a/log.jsonl
step "M2 an id that is not in the list"
run python3 $G/scripts/mutants_runner.py $G/references/mutants-example.py $L/mut-a ZZ9
step "M3 a wrong file name and an old text that is not there"
run python3 $G/scripts/mutants_runner.py $L/lists/broken.py $L/mut-b
step "M4 a control that does not survive"
run python3 $G/scripts/mutants_runner.py $L/lists/dead_control.py $L/mut-c
step "M5 the out dir inside the package; no such list; the time limit"
run python3 $G/scripts/mutants_runner.py $G/references/mutants-example.py $W/packages/dental-ct/mut-out
run python3 $G/scripts/mutants_runner.py $L/lists/no_such_list.py $L/mut-d
MUTANT_TIMEOUT=1 run python3 $G/scripts/mutants_runner.py $G/references/mutants-example.py $L/mut-e K0
tail -1 $L/mut-e/log.jsonl | cut -c1-400
ls $L/mut-a $L/mut-e | sed "s#$R#<scratch>#g"
git -C $W status --short | wc -l

step "P1 torch_pytest.sh without torch"
run bash $G/scripts/torch_pytest.sh $W/packages/dental-ct tests/test_predict_slabs.py -q -p no:cacheprovider -o addopts=
step "P2 a TORCH_SITE without torch: the venv's Python cannot load it"
mkdir -p $L/empty-site
TORCH_SITE=$L/empty-site run bash $G/scripts/torch_pytest.sh $W/packages/dental-ct tests/test_traceability.py -q -p no:cacheprovider -o addopts=
step "P3 the mechanics with a stand-in module named torch (NOT a run with the real torch)"
TORCH_SITE=$R/fake_site run bash $G/scripts/torch_pytest.sh $W/packages/dental-ct tests/test_traceability.py -q -p no:cacheprovider -o addopts=
step "P4 wrong arguments"
run bash $G/scripts/torch_pytest.sh $W/packages/no-such tests/test_traceability.py
run bash $G/scripts/torch_pytest.sh
TORCH_SITE=$R/fake_site PKG_IMPORT=nosuchpkg run bash $G/scripts/torch_pytest.sh $W/packages/dental-ct tests/test_traceability.py -q
step "P5 the slow mark without torch in the venv: the slow test is skipped, which is 'not run'"
MARK=slow FILE_TIMEOUT=5400 run bash $G/scripts/files.sh $W $L/slow.log tests/test_nnunet_smoke.py
sed "s#$R#<scratch>#g" $L/slow.log

step "F1 phantom_outputs.sh: wrong arguments and options"
run bash $C/phantom_outputs.sh $W --update
run bash $C/phantom_outputs.sh $W $L/out-x --upadte
run bash $C/phantom_outputs.sh $R/no-such-tree $L/out-x
GENERATOR_WT=$W run bash $C/phantom_outputs.sh $R/gitdemo/wt_s6 $L/out-x --update
ls $L | grep out-x
step "F2 a normal run"
run bash $C/phantom_outputs.sh $W $L/out-1
step "F3 the same folder again: refused"
run bash $C/phantom_outputs.sh $W $L/out-1
step "F4 the generator's first commands changed: said, exit 3, --update refused"
sed -i 's/dentalct phantom --scan; dentalct analyze --scan/dentalct phantom --scan, then dentalct analyze --scan/' $W/packages/dental-case/scripts/make_module_fixtures.py
git -C $W status --short
run bash $C/phantom_outputs.sh $W $L/out-2 --update
git -C $W checkout -- packages/dental-case/scripts/make_module_fixtures.py
git -C $W status --short | wc -l
step "F5 --update on an unchanged tree (a trial tree; restored afterwards)"
run bash $C/phantom_outputs.sh $W $L/out-3 --update
git -C $W status --short
git -C $W checkout -- packages/dental-case/tests/data/modules
git -C $W status --short | wc -l

step "O1 outputs_compare.py: two runs of the same code in the same environment"
run python3 -I $C/outputs_compare.py $L/out-1 $L/out-3
step "O2 a key present on one side only, null, an empty list and an empty table"
mkdir -p $L/cmp-a/dental-ct $L/cmp-b/dental-ct
echo '{"x": null, "l": [], "d": {}, "n": [1, 2], "same": 1}' > $L/cmp-a/dental-ct/demo.json
echo '{"l": ["a"], "d": {"k": 1}, "n": [1, 2], "same": 1, "y": null}' > $L/cmp-b/dental-ct/demo.json
run python3 -I $C/outputs_compare.py $L/cmp-a $L/cmp-b --show 10
run python3 -I $C/outputs_compare.py $L/cmp-a $L/cmp-a
run python3 -I $C/outputs_compare.py $L/cmp-a $L/empty-site
run python3 -I $C/outputs_compare.py $L/cmp-a $L/cmp-b --nonsense
step "O3 what_changed.py: the same outputs; then one site changed, one part removed, one file on one side only"
run python3 -I $C/what_changed.py $L/out-1 $L/out-3
cp -r $L/out-1 $L/out-1-edited
python3 -I - $L/out-1-edited <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
p = root / "dental-ct/research/analysis.json"
d = json.loads(p.read_text(encoding="utf-8"))
d["structures"]["tad_sites"][0]["suitability"] = "changed-for-the-check"
del d["pairs"]["parallelism"]
d["structures"]["airway"]["demo_key"] = 1
first = sorted(d["teeth"])[0]
d["teeth"][first]["demo"] = True
p.write_text(json.dumps(d), encoding="utf-8")
(root / "dental-ct/small_field/analysis.json").rename(root / "dental-ct/small_field/analysis.json.moved")
PY
run python3 -I $C/what_changed.py $L/out-1 $L/out-1-edited
run python3 -I $C/what_changed.py $L/out-1
run python3 -I $C/what_changed.py $L/cmp-a $L/cmp-b
echo; echo "ALL STEPS DONE $(date -u +%FT%TZ)"
