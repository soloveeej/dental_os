#!/usr/bin/env bash
# dental-seg Phase 1 gate on RunPod - one command, safe to re-run. Evaluation only: no clinic data, no
# training (unless REPLICATE=1). Teeth3DS+ (CC BY-NC-ND 4.0) is used under Udini's permission of 28.10.2026.
#
#   cd /workspace && bash dental-seg/scripts/runpod_phase1_gate.sh          # start, or re-attach
#   a new code archive: extract the newest dental-seg-phase1*.zip first (a browser may rename a second copy)
#   bash dental-seg/scripts/runpod_phase1_gate.sh status | stop | restart
#   SMOKE=1 bash scripts/runpod_phase1_gate.sh _pipeline                    # local test on synthetic data (CPU)
#
# Steps: 1 environment  2 self-tests  3 Teeth3DS+ data + official split  4 import + checks  5 scan lists
# 6 leakage assertion (patient + content)  7 side-to-quadrant table measured (CONV-02, criterion G-26)
# 8 teeth3ds_v1 on all 600 official test scans (baseline harness; official aggregation, T-07)  9 the 591
# accepted scans from the same predictions: reproduction of the published numbers (CONV-09, T-REPRO)  10 the
# same model through the dental-seg pipeline (candidate poses, IN-13) + compare.md  11 label counts (PED-07)
# 12 main_v1 reproduces its published numbers on Teeth3DS+ (591/600) and Poseidon3D (34) (CONV-09, D-40)
# 13 [REPLICATE=1] retrain with another seed and propose margins (T-20); with two or more replicates, the
# largest proposal per metric (G-27)  14 results archive (reports only, no scans).
# A step that is done is skipped on a re-run, so a volume of an earlier run repeats only what is missing (the
# self-tests also run again when the code changed; step 7 is judged again from its measurement under G-26).
#
# Settings: WORKSPACE=/workspace, DATA_DIR=$WORKSPACE/teeth3ds-data (shared with runpod_teeth3ds.sh: the zips
# are reused), OSF=0 (use zips already in $DATA_DIR/zips), PED_ROOTS="dir1 dir2" (more labelled data to count),
# P3_DATA=$WORKSPACE/poseidon-data (Poseidon3D, shared with runpod_main.sh: a zip with the right md5 is reused),
# ORIG_MAIN (main_v1's original run folder; default $WORKSPACE/main-run, then $WORKSPACE/results_main - the extracted
# results_main_*.zip of that run; its split is used only if it is main_v1's run),
# REPLICATE=1 with SEED=43: the config stored in teeth3ds_v1.pt with only the seed changed, a fixed epoch count
# (REPL_EPOCHS=76) instead of the time budget, and the same split (REPL_TRAIN_N=1107, REPL_VAL_N=58); checked
# before training (split; every train/val scan preprocessed; with ORIG_RUN on the volume, the same preprocessed
# data and the original's epoch count) and afterwards (epochs, schedule finished, per-epoch learning rate).
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_phase1_gate.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/phase1-gate-run}"
DATA="${DATA_DIR:-$WS/teeth3ds-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
OSF="${OSF:-1}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg_MICCAI_Challenges/main/dataset/Teeth3DS_split}"
REPLICATE="${REPLICATE:-0}"
SEED="${SEED:-43}"
REPL_EPOCHS="${REPL_EPOCHS:-76}"         # epochs of the teeth3ds_v1 run (G-19); fixed, not a time budget
REPL_TRAIN_N="${REPL_TRAIN_N:-1107}"     # its train / val split (--val-by scan)
REPL_VAL_N="${REPL_VAL_N:-58}"
ORIG_RUN="${ORIG_RUN:-$WS/teeth3ds-run}"  # the original run folder, if still on the volume (exact checks)
[ "$ORIG_RUN" = none ] && ORIG_RUN="$RUN/.no-original-run"   # ORIG_RUN=none: go without it
PED_ROOTS="${PED_ROOTS:-}"
P3="${P3_DATA:-$WS/poseidon-data}"       # Poseidon3D (CC BY 4.0), as runpod_main.sh
P3_URL="${P3_URL:-https://zenodo.org/records/15608906/files/poseidon3d.zip?download=1}"
P3_URL2="${P3_URL2:-https://zenodo.org/api/records/15608906/files/poseidon3d.zip/content}"
P3_MD5="${P3_MD5:-44904dbb8d55ba6b48380eeca89933d6}"
P3_REPEAT=3                              # main_v1 listed the Poseidon3D training scans three times
ORIG_MAIN="${ORIG_MAIN:-}"               # main_v1's original run folder (empty: /workspace/main-run, where main_v1.pt
                                         # says it ran, then the extracted results_main archive of that run)
MAIN_SPLIT_N="${MAIN_SPLIT_N:-1533,68,625}"   # main_v1's train/val/test counts as recorded for its run
# the official Teeth3DS+ split is per scan (D-34) and holds the same scan under two IDs (G-25): both are
# allowed for the benchmark lists only, recorded, and reported next to the official rows
ALLOW=(--allow-patient-overlap "official Teeth3DS+ split is per scan (D-34)"
       --allow-content-duplicates "official Teeth3DS+ split holds the same scan under two IDs (G-25)")
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
DS="$PY -m dentalseg.cli"
CKPT="$CODE/models/teeth3ds_v1.pt"
CKPT_MAIN="$CODE/models/main_v1.pt"
RESULT="$WS/results_phase1_gate.zip"
mkdir -p "$RUN" "$DATA"

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null || return 1
  # after a pod restart the PID of an earlier run can belong to an unrelated process: check what it runs
  grep -qa "runpod_phase1_gate.sh" "/proc/$pid/cmdline" 2>/dev/null && grep -qa "_pipeline" "/proc/$pid/cmdline" \
    2>/dev/null || return 1
  echo "$pid"
}

show_log() {
  echo "--- журнал (Ctrl+C закриває лише перегляд, запуск продовжиться) ---"
  tail -n 40 --pid="$1" -f "$LOG" || true
}

cmd_start() {
  if pid="$(running_pid)"; then
    echo "Запуск уже йде (процес $pid). Показую журнал."
    show_log "$pid"
    return
  fi
  if all_done; then
    echo "Попередній запуск завершено: $RESULT"
    echo "Почати знову (дані збережуться): bash $SELF restart"
    return
  fi
  if is_done 14 || is_done 13; then
    # an earlier run finished (archive step 14; step 13 before D-40): the steps that are done are skipped, so
    # only what is missing runs now (main_v1, step 12; the replicate of this seed, step 13), then a new archive
    echo "Гейт уже виконано раніше: запускаю лише кроки, яких бракує, і нове пакування результатів."
    rm -f "$RUN/.done_14" "$RUN/.done_13"
  fi
  echo "Стартую у фоні. Журнал: $LOG"
  rm -f "$PIDF"
  setsid nohup bash "$SELF" _pipeline >>"$LOG" 2>&1 </dev/null &
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$PIDF" ] && break; sleep 1; done
  show_log "$(cat "$PIDF")"
}

cmd_status() {
  if pid="$(running_pid)"; then
    echo "Працює (процес $pid), крок: $(cat "$RUN/.current_step" 2>/dev/null || echo '?')"
    grep -E '^\[(step|epoch|[0-9]+/[0-9]+)' "$LOG" | tail -n 3 || true     # epoch lines: replicate training
  elif is_done 14; then
    echo "Завершено. Результати: $RESULT"
  else
    echo "Не запущено. Останні рядки журналу:"
    tail -n 8 "$LOG" 2>/dev/null || echo "(журналу ще немає)"
  fi
}

cmd_stop() {
  if pid="$(running_pid)"; then
    kill -TERM -- "-$(ps -o pgid= "$pid" | tr -d ' ')" 2>/dev/null || kill -TERM "$pid"
    echo "Зупинено. Повторний запуск продовжить з того ж місця."
  else
    echo "Нічого не запущено."
  fi
}

cmd_restart() {
  if pid="$(running_pid)"; then
    cmd_stop
    for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  fi
  if [ -d "$RUN" ]; then
    local k=1
    while [ -e "$RUN.prev$k" ]; do k=$((k + 1)); done
    mv "$RUN" "$RUN.prev$k"
    echo "Попередній запуск перенесено в $RUN.prev$k"
  fi
  mkdir -p "$RUN"
  cmd_start
}

step() { echo "$1" >"$RUN/.current_step"; echo; echo "[step $1] $2   ($(date '+%H:%M:%S'))"; }
# report() runs a check whose exit code 2 is a finding to report (leakage found, CONV-02 not passed,
# a metric not "not worse"); its output goes to $1 and the screen; any other failure stops the run.
report() {
  local out="$1" rc=0; shift
  "$@" >"$out" 2>&1 || rc=$?
  cat "$out"
  [ "$rc" = 0 ] || [ "$rc" = 2 ] || { echo "  команда впала (код $rc): $*"; return "$rc"; }
}
is_done() { [ -f "$RUN/.done_$1" ]; }
mark_done() { touch "$RUN/.done_$1"; }
# the replicate of a seed is done (13_seedNN; 12_seedNN when it was step 12, before D-40)
repl_done() { is_done "13_$1" || is_done "12_$1"; }
all_done() { is_done 14 && is_done 12_main_v1 && { [ "$REPLICATE" != 1 ] || repl_done "seed$SEED"; }; }

package() {  # $1 = output zip
  "$PY" - "$RUN" "$1" <<'PYEOF'
import sys, zipfile
from pathlib import Path
run, out = Path(sys.argv[1]), Path(sys.argv[2])
skip_dirs = {"__pycache__"}
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(run.rglob("*")):
        rel = p.relative_to(run)
        if p.is_dir() or rel.name.startswith(".") or rel.name == "run.pid" or skip_dirs & set(rel.parts):
            continue
        if rel.parts[0].startswith("train") and rel.name not in ("metrics.csv", "config.yaml"):
            continue                                    # training folders: only the log and the config
        if p.suffix in (".pt", ".ply", ".obj", ".stl", ".npz"):
            continue                                    # no models or scans in the results
        z.write(p, Path("results_phase1_gate") / rel)
print(f"{out} ({out.stat().st_size / 1e6:.1f} MB)")
PYEOF
}

on_error() {
  trap - ERR
  echo
  echo "=================================================================="
  echo "ПОМИЛКА на кроці $(cat "$RUN/.current_step" 2>/dev/null || echo '?') (рядок $1 скрипта)."
  echo -n "Звіт для діагностики: "
  package "${RESULT%.zip}_FAILED.zip" || true
  echo "Завантажте цей файл (JupyterLab: права кнопка -> Download) і надішліть у чат."
  echo "=================================================================="
  rm -f "$PIDF"
  exit 1
}

fetch_split() {  # official Teeth3DS split files -> $DATA/split (OSF first, then the GitHub copy)
  mkdir -p "$DATA/split"
  local have=0 f
  for f in "$DATA"/split/{training,testing}_{upper,lower}.txt; do [ -s "$f" ] && have=$((have + 1)); done
  [ "$have" = 4 ] && return 0
  "$PY" -c "from alignerseg.teeth3ds import fetch_split_osf; fetch_split_osf('$DATA/split', node='$OSF_NODE')" \
    || "$PY" - "$SPLIT_URL" "$DATA/split" <<'PYEOF'
import sys, urllib.request
from pathlib import Path
base, out = sys.argv[1].rstrip("/"), Path(sys.argv[2])
for name in ("training_upper", "training_lower", "testing_upper", "testing_lower"):
    dest = out / f"{name}.txt"
    if dest.exists() and dest.stat().st_size > 0:
        continue
    with urllib.request.urlopen(f"{base}/{name}.txt", timeout=60) as r:
        text = r.read().decode("utf-8")
    if len(text.split()) < 10:
        raise SystemExit(f"{name}.txt looks empty")
    dest.write_text(text)
PYEOF
}

main_v1_step() {  # CONV-09: main_v1 reproduces its published numbers (Teeth3DS+ 591, Poseidon3D 34); D-40
  local M="$RUN/main_v1" rc
  mkdir -p "$M" "$P3"
  # Poseidon3D (CC BY 4.0) from Zenodo; a zip already on the volume is reused when its md5 matches
  if [ "$SMOKE" = 1 ]; then
    [ -f "$P3/poseidon3d.zip" ] || $AS synth --format poseidon3d --encoding arch-int16 --patients 14 --spacing 0.7 \
      --seed 6 --out "$P3/poseidon3d.zip"
  else
    $AS download --url "$P3_URL" --url "$P3_URL2" --out "$P3/poseidon3d.zip" --md5 "$P3_MD5" --workers 6 \
      --deadline-min 60
  fi
  if ! is_done 12_poseidon3d_import; then
    rm -rf "$P3/raw"
    $AS import-poseidon3d --src "$P3/poseidon3d.zip" --out "$P3/raw" --report "$M/import_poseidon3d" \
      --workers "$nw" --min-accept 0.8
    mark_done 12_poseidon3d_import
  fi
  # main_v1's training split: the original run's when that folder is on the volume and carries main_v1's
  # fingerprint, else rebuilt the way runpod_main.sh made it (Teeth3DS+ import split + Poseidon3D x3)
  $AS merge-splits --split "$RUN/import/split.json" --split "$M/import_poseidon3d/split.json:$P3_REPEAT" \
    --out "$M/split_rebuilt.json"
  local exp=(--expect "$MAIN_SPLIT_N") orig=(--orig-run "$WS/main-run" --orig-run "$WS/results_main") trc=0 split_note=""
  [ "$SMOKE" = 1 ] && exp=()
  [ -n "$ORIG_MAIN" ] && orig=(--orig-run "$ORIG_MAIN")
  $DS training-split --checkpoint "$CKPT_MAIN" "${orig[@]}" --rebuilt "$M/split_rebuilt.json" "${exp[@]}" \
    --out "$M/train_split.json" >"$M/split_check.txt" 2>&1 || trc=$?
  cat "$M/split_check.txt"
  [ "$trc" = 0 ] || [ "$trc" = 2 ] || return "$trc"
  # counts other than main_v1's recorded ones: the benches still run, but the result says so
  [ "$trc" = 2 ] && split_note="УВАГА: розподіл main_v1 не збігся з записаними кількостями $MAIN_SPLIT_N (main_v1/split_check.txt): перевірка витоку й тестовий список можуть бути не ті, з якими оцінювали main_v1"
  "$PY" - "$M/train_split.json" "$RUN/import/split.json" "$M" <<'PYEOF'
import json, sys
from pathlib import Path
sp, t3d, out = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), Path(sys.argv[3])
t3d_names = {n for s in ("train", "val", "test") for n in t3d.get(s, [])}
train = sorted(set(sp["train"] + sp["val"]))
pos = sorted(n for n in sp["test"] if n not in t3d_names)    # the Poseidon3D test models of main_v1's split
json.dump({"train": train, "test": sorted(sp["test"])}, open(out / "eval_split.json", "w"))
# no allowance across the datasets: Teeth3DS+ test scans against main_v1's Poseidon3D training scans, and
# main_v1's Poseidon3D test models against all its training scans
json.dump({"train": [n for n in train if n not in t3d_names], "test": sorted(set(sp["test"]) - set(pos))},
          open(out / "eval_split_t3d_vs_pos.json", "w"))
json.dump({"train": train, "test": pos}, open(out / "eval_split_pos.json", "w"))
(out / "pos_test.txt").write_text("\n".join(pos) + "\n")
print(f"main_v1 test: {len(sp['test']) - len(pos)} Teeth3DS+ + {len(pos)} Poseidon3D")
PYEOF
  # leakage assertion before the benches: main_v1's training scans (train + val) and its test scans share no
  # name; within Teeth3DS+ the official split's own per-scan patients and duplicates are allowed and counted
  # (D-34, G-25); across the datasets and for the Poseidon3D test models nothing is allowed. The fingerprints
  # of step 6 seed the index, so only the Poseidon3D scans are fingerprinted here
  [ -f "$M/index.csv" ] || [ ! -f "$RUN/leakage/index.csv" ] || cp "$RUN/leakage/index.csv" "$M/index.csv"
  # (each check on its own line: inside a { } || list errexit would be ignored and a finding could be lost)
  local lrc=0
  : >"$M/leakage.txt"
  $DS check-leakage --split "$M/eval_split.json" --subsets train,test --data-root "$DATA/raw" \
    --data-root "$P3/raw" --index "$M/index.csv" "${ALLOW[@]}" >>"$M/leakage.txt" 2>&1 || lrc=1
  $DS check-leakage --split "$M/eval_split_t3d_vs_pos.json" --subsets train,test --data-root "$DATA/raw" \
    --data-root "$P3/raw" --index "$M/index.csv" >>"$M/leakage.txt" 2>&1 || lrc=1
  $DS check-leakage --split "$M/eval_split_pos.json" --subsets train,test --data-root "$DATA/raw" \
    --data-root "$P3/raw" --index "$M/index.csv" >>"$M/leakage.txt" 2>&1 || lrc=1
  grep -E "^split|^leakage|LEAK" "$M/leakage.txt" | head -n 30 || true
  if [ "$lrc" != 0 ]; then
    echo "  перевірка витоку для main_v1 знайшла проблему (main_v1/leakage.txt): оцінку main_v1 не запущено"
    return 2
  fi
  # Teeth3DS+: all 600 official test scans, then the 591 the published numbers were measured on
  if [ ! -f "$M/bench_t3d_all/summary.json" ]; then
    $DS bench --checkpoint "$CKPT_MAIN" --device "$dev" --list "$RUN/lists/official_test.txt" \
      --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --out "$M/bench_t3d_all" --train-split "$M/eval_split.json" \
      "${ALLOW[@]}" --leakage-index "$M/index.csv" | tail -n 25
  fi
  local pub=(--published main_v1@t3d-test-591) pubp=(--published main_v1@pos-test-34)
  [ "$SMOKE" = 1 ] && pub=() && pubp=()
  rc=0
  $DS summarize --per-scan "$M/bench_t3d_all/per_scan.csv" --list "$RUN/lists/accepted_test.txt" \
    --out "$M/bench_t3d_accepted" "${pub[@]}" >/dev/null || rc=$?
  [ "$rc" = 0 ] || [ "$rc" = 2 ] || return "$rc"
  # Poseidon3D: the closed models of main_v1's test split; no overlap of any kind is allowed here
  rc=0
  $DS bench --checkpoint "$CKPT_MAIN" --device "$dev" --list "$M/pos_test.txt" --data-root "$P3/raw" \
    --out "$M/bench_pos_test" --train-split "$M/eval_split.json" --leakage-index "$M/index.csv" "${pubp[@]}" \
    >"$M/bench_pos_test.log" 2>&1 || rc=$?
  tail -n 30 "$M/bench_pos_test.log"
  [ "$rc" = 0 ] || [ "$rc" = 2 ] || return "$rc"
  {
    head -n 1 "$M/split_check.txt"
    [ -z "$split_note" ] || echo "$split_note"
    grep -h -E "^## Reproduction|^\*\*The list has|^Reproduced|^3DTeethSeg" "$M/bench_t3d_accepted/summary.md" \
      "$M/bench_pos_test/summary.md" 2>/dev/null || true
  } | tee "$M/summary.txt"
}

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0 nw dev repl_note=""
  t0=$(date +%s)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 24 ] && nw=24
  dev=cuda; [ "$SMOKE" = 1 ] && dev=cpu
  echo "=================================================================="
  echo "dental-seg Phase 1 gate (SMOKE=$SMOKE, REPLICATE=$REPLICATE)"
  echo "Teeth3DS+: CC BY-NC-ND 4.0; використання — за дозволом Udini (28.10.2026). Даних клініки тут немає."
  echo "=================================================================="

  step 1 "Середовище"
  if ! "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema" 2>/dev/null; then
    "$PY" -m pip install -q -e "$CODE[dev]" 2>&1 | grep -v -i warning || true
    "$PY" -c "import dentalseg" 2>/dev/null || "$PY" -m pip install -q --break-system-packages -e "$CODE[dev]"
    "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema"
  fi
  {
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
    "$PY" -c "import sys, torch, dentalseg; print('python', sys.version.split()[0], '| torch', torch.__version__, '| cuda', torch.cuda.is_available(), '| dental-seg', dentalseg.__version__)"
    echo "cpus $(nproc) | workers $nw"
    sha256sum "$CKPT" "$CODE/models/main_v1.pt" 2>/dev/null || true
    # which code runs: compare with the commit named in the chat when the archive was sent
    "$PY" -c "from dentalseg.bench import code_sha256; print('code sha256', code_sha256()[:16])"
    git -C "$CODE" log -1 --format='code commit %h (%cd) %s' --date=short 2>/dev/null || echo "code commit: git not available"
  } | tee "$RUN/env.txt"
  if [ "$SMOKE" != 1 ]; then
    "$PY" -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" \
      || { echo "GPU не знайдено: оберіть под з GPU."; false; }
  fi

  step 2 "Самоперевірка коду (автотести)"
  local code_now
  code_now="$("$PY" -c 'from dentalseg.bench import code_sha256; print(code_sha256())')"
  if ! is_done 2 || [ "$(cat "$RUN/.done_2" 2>/dev/null)" != "$code_now" ]; then
    is_done 2 && echo "  код змінився після попереднього запуску автотестів: запускаю їх знову"
    OMP_NUM_THREADS="${OMP_NUM_THREADS:-8}" "$PY" -m pytest -q -m "not slow" -p no:cacheprovider "$CODE/tests" \
      | tail -n 3 | tee "$RUN/tests.txt"
    (cd "$CODE" && "$PY" -m dentalseg.validate --self-test tests/data/schema | tail -n 1 | tee -a "$RUN/tests.txt")
    echo "$code_now" >"$RUN/.done_2"           # the tests passed for exactly this code
  fi

  step 3 "Дані Teeth3DS+"
  if ! is_done 3; then
    if [ "$SMOKE" = 1 ]; then
      $AS synth --format teeth3ds-zip --patients 6 --spacing 0.7 --seed 5 --out "$DATA"
    elif [ ! -f "$DATA/zips/.complete" ]; then
      if [ "$OSF" = 1 ]; then
        $AS teeth3ds-download --out "$DATA/zips" --split-out "$DATA/split" --node "$OSF_NODE" --max-gb "${OSF_MAX_GB:-30}"
        touch "$DATA/zips/.complete"
      else
        ls "$DATA"/zips/*.zip >/dev/null 2>&1 || { echo "У $DATA/zips немає zip-частин Teeth3DS+."; false; }
      fi
    fi
    [ "$SMOKE" = 1 ] || fetch_split
    sha256sum "$DATA"/zips/*.zip "$DATA"/split/*.txt | sed "s#$DATA/##" >"$RUN/data_sha256.txt"
    mark_done 3
  fi

  step 4 "Імпорт Teeth3DS+ і перевірки (як у навчанні teeth3ds_v1)"
  if ! is_done 4; then
    rm -rf "$DATA/raw"
    # --val-by scan: the split teeth3ds_v1 was trained on (its val may share patients with train; D-34)
    $AS import-teeth3ds --src "$DATA"/zips/*.zip --out "$DATA/raw" --report "$RUN/import" \
      --split-dir "$DATA/split" --workers "$nw" --min-accept 0.85 --val-by scan
    touch "$DATA/raw/.complete"
    mark_done 4
  fi

  step 5 "Списки сканів"
  if ! is_done 5; then
    $DS official-lists --split-dir "$DATA/split" --out "$RUN/lists" --import-split "$RUN/import/split.json"
    cat "$RUN/lists/official_train.txt" "$RUN/lists/official_test.txt" >"$RUN/lists/all.txt"
    mark_done 5
  fi

  step 6 "Перевірка витоку: пацієнти і вміст (NFR-02)"
  if ! is_done 6; then
    mkdir -p "$RUN/leakage"
    "$PY" - "$RUN/lists" "$RUN/import/split.json" "$RUN/leakage" <<'PYEOF'
import json, sys
from pathlib import Path
d, imp, out = Path(sys.argv[1]), json.load(open(sys.argv[2])), Path(sys.argv[3])
json.dump({"train": imp["train"] + imp["val"], "test": imp["test"]}, open(out / "eval_split.json", "w"))
json.dump({"train": d.joinpath("official_train.txt").read_text().split(),
           "test": d.joinpath("official_test.txt").read_text().split()}, open(out / "official_split.json", "w"))
PYEOF
    # hard: the model's training scans (train + val) and the test scans share no name and, apart from the
    # duplicates of the official split itself (G-25: allowed, listed, outside the patient-clean subset), no content
    $DS check-leakage --split "$RUN/leakage/eval_split.json" --subsets train,test --data-root "$DATA/raw" \
      --index "$RUN/leakage/index.csv" "${ALLOW[@]}" --duplicates-out "$RUN/leakage/duplicate_groups.csv" \
      | tee "$RUN/leakage/eval_split.txt"
    # G-25: every group of the same scan under other IDs, its subsets, and how the copies' labels differ
    report "$RUN/leakage/duplicates.txt" $DS duplicate-labels --index "$RUN/leakage/index.csv" \
      --split "$RUN/import/split.json" --data-root "$DATA/raw" --out "$RUN/leakage/duplicates.csv"
    # reported, not blocking: patients across subsets in the official lists and in the training split
    report "$RUN/leakage/official_split.txt" $DS check-leakage --split "$RUN/leakage/official_split.json" \
      --subsets train,test --report-only
    report "$RUN/leakage/import_split.txt" $DS check-leakage --split "$RUN/import/split.json" --report-only
    mark_done 6
  fi

  step 7 "Таблиця сторін на розмічених сканах (CONV-02)"
  if ! is_done 7; then
    mkdir -p "$RUN/handedness"
    report "$RUN/handedness/summary.txt" $DS verify-handedness --list "$RUN/lists/all.txt" --data-root "$DATA/raw" \
      --zips "$DATA"/zips/*.zip --out "$RUN/handedness" --workers "$nw"
    mark_done 7
  elif ! grep -q '"criterion"' "$RUN/handedness/handedness.json" 2>/dev/null; then
    # measured before criterion G-26: the same measurement is judged again (no scan is read)
    report "$RUN/handedness/summary.txt" $DS verify-handedness --from-csv "$RUN/handedness/handedness.csv" \
      --out "$RUN/handedness"
  fi

  step 8 "teeth3ds_v1 на всіх офіційних тестових сканах (як evaluate)"
  if ! is_done 8; then
    $DS bench --checkpoint "$CKPT" --device "$dev" --list "$RUN/lists/official_test.txt" \
      --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --out "$RUN/bench_test_all" \
      --train-split "$RUN/import/split.json" "${ALLOW[@]}" \
      --leakage-index "$RUN/leakage/index.csv" | tail -n 25
    mark_done 8
  fi

  step 9 "Відтворення опублікованих чисел на 591 прийнятому скані (T-REPRO)"
  if ! is_done 9; then
    local pub=(--published teeth3ds_v1@t3d-test-591) rc=0; [ "$SMOKE" = 1 ] && pub=()
    $DS summarize --per-scan "$RUN/bench_test_all/per_scan.csv" --list "$RUN/lists/accepted_test.txt" \
      --out "$RUN/bench_test_accepted" "${pub[@]}" || rc=$?
    if [ "$rc" = 2 ]; then
      echo "  НЕ ВІДТВОРЕНО: див. bench_test_accepted/summary.md (запуск триває, рішення — на гейті)"
    elif [ "$rc" != 0 ]; then
      false
    fi
    mark_done 9
  fi

  step 10 "Та сама модель через конвеєр dental-seg (кандидатні пози) + compare.md"
  if ! is_done 10; then
    $DS bench --checkpoint "$CKPT" --device "$dev" --list "$RUN/lists/official_test.txt" --mode dentalseg \
      --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --out "$RUN/bench_test_all_dentalseg" \
      --train-split "$RUN/import/split.json" "${ALLOW[@]}" \
      --leakage-index "$RUN/leakage/index.csv" | tail -n 8
    local clean=()      # G-22: the patient-clean subset is always compared next to the official list
    [ -s "$RUN/bench_test_all/patient_clean.txt" ] && clean=(--clean-list "$RUN/bench_test_all/patient_clean.txt")
    report "$RUN/compare_dentalseg_vs_baseline.txt" $DS compare "$RUN/bench_test_all/per_scan.csv" \
      "$RUN/bench_test_all_dentalseg/per_scan.csv" --out "$RUN/compare_dentalseg_vs_baseline.md" "${clean[@]}" \
      --baseline-name "teeth3ds_v1 (aligner-seg)" --candidate-name "teeth3ds_v1 (dental-seg candidate poses)" >/dev/null
    head -n 20 "$RUN/compare_dentalseg_vs_baseline.txt"
    mark_done 10
  fi

  step 11 "Підрахунок кодів розмітки (PED-07)"
  if ! is_done 11; then
    mkdir -p "$RUN/label_stats"
    $DS label-stats "$DATA"/zips/*.zip --out "$RUN/label_stats/teeth3ds_codes.csv" | tee "$RUN/label_stats/teeth3ds.txt"
    for r in $PED_ROOTS; do
      [ -e "$r" ] || { echo "  немає $r"; continue; }
      $DS label-stats "$r" --out "$RUN/label_stats/$(basename "$r")_codes.csv" | tee "$RUN/label_stats/$(basename "$r").txt"
    done
    mark_done 11
  fi

  step 12 "main_v1: відтворення опублікованих чисел на Teeth3DS+ (591/600) і Poseidon3D (34)"
  local main_note=""
  if ! is_done 12_main_v1; then
    # run apart from the rest: a failure here (e.g. Zenodo too slow, a leakage finding) is reported and the
    # replicate still runs; the next start repeats only this step
    # errexit stays on inside the subshell; the ERR trap is lifted around it (set +e alone would still fire
    # on_error in this shell when the subshell fails, and stop the run before the replicate)
    local mrc=0
    trap - ERR
    set +e
    ( set -e; main_v1_step )
    mrc=$?
    set -e
    trap 'on_error $LINENO' ERR
    if [ "$mrc" = 0 ]; then
      mark_done 12_main_v1
    else
      main_note="Крок main_v1 НЕ завершився (код $mrc): див. журнал і main_v1/. Наступний запуск повторить лише його: bash $SELF"
      echo "  $main_note"
    fi
  fi

  step 13 "Повтор навчання з іншим seed і пропозиція меж (T-20)"
  # every file of a replicate carries its seed, so a further seed (SEED=44) gets its own training folder -
  # never a resume from another seed's checkpoint - and its own reports
  local S="seed$SEED"
  if [ "$REPLICATE" = 1 ] && ! repl_done "$S"; then
    # G-19: the replicate differs from teeth3ds_v1 only in the seed - same split (--val-by scan, 1107/58),
    # the checkpoint's own config, the same learning-rate schedule and a fixed epoch count (no time budget)
    local epochs="$REPL_EPOCHS" expect=(--expect-train "$REPL_TRAIN_N" --expect-val "$REPL_VAL_N") extra=() faces=16000
    if [ "$SMOKE" = 1 ]; then
      epochs=2; expect=(); faces=3000
      extra=(train.batch_size=2 train.amp=none data.target_faces=3000 features.k_large=64 train.log_every=0
             train.warmup_epochs=1 train.num_workers=1)
    fi
    # training data: the preprocessed files of the original run (or of an earlier replicate) are reused when
    # still on the volume; replicate_inputs_seedNN.txt says which, per seed
    if [ ! -f "$DATA/processed/index.csv" ]; then
      echo "preprocessed training data: made by this run (none on the volume)" >"$RUN/replicate_inputs_$S.txt"
      $AS preprocess --data-root "$DATA/raw" --out "$DATA/processed" --faces "$faces" --workers "$nw"
    elif [ ! -f "$RUN/replicate_inputs_$S.txt" ]; then
      echo "preprocessed training data: reused from the volume" >"$RUN/replicate_inputs_$S.txt"
    fi
    cat "$RUN/replicate_inputs_$S.txt"
    # before training: the split, every train/val scan prepared (training skips missing ones silently); with
    # the original run folder on the volume (identified by the checkpoint's best epoch and val mIoU), the same
    # preprocessed data and an original whose learning rate followed a fixed $epochs-epoch schedule; no earlier
    # attempt of this seed with another plan (a resume would mix two schedules); a seed other than the baseline's
    local rcheck=(--split "$RUN/import/split.json" "${expect[@]}" --orig-split "$ORIG_RUN/import/split.json"
                  --expect-epochs "$epochs" --epoch-tolerance 0 --orig-metrics "$ORIG_RUN/train/metrics.csv"
                  --checkpoint "$CKPT" --processed "$DATA/processed" --orig-index "$ORIG_RUN/preprocess/index.csv"
                  --seed "$SEED")
    local rc=0
    $DS replicate-check "${rcheck[@]}" --previous-attempt "$RUN/train_$S" --out "$RUN/replicate_check_before_$S.json" \
      || rc=$?
    [ "$rc" = 0 ] || [ "$rc" = 2 ] || { echo "  replicate-check впав (код $rc)"; false; }
    if [ "$rc" = 2 ]; then
      # not a pure seed replicate: no training; the gate results (steps 1-12) are packaged as usual, and a
      # re-run with the corrected setting (e.g. REPL_EPOCHS, ORIG_RUN) repeats only this step
      repl_note="Повтор ($S) НЕ запущено: рецепт не той, з яким навчено teeth3ds_v1 (див. replicate_check_before_$S.json; G-19). Результати гейту від цього не залежать."
      echo "  $repl_note"
    else
      if [ ! -f "$RUN/model_$S.pt" ]; then
        $DS replicate-config --checkpoint "$CKPT" --seed "$SEED" --epochs "$epochs" --processed "$DATA/processed" \
          --split "$RUN/import/split.json" --out-dir "$RUN/train_$S" --out "$RUN/replicate_$S.yaml"
        $AS train --config "$RUN/replicate_$S.yaml" "${extra[@]}"
        # the model file marks training as done, so it appears only complete (export, then rename)
        $AS export-model --checkpoint "$RUN/train_$S/best.pt" --out "$RUN/model_$S.pt.part" \
          --licence-note "Teeth3DS+ only (CC BY-NC-ND 4.0; used under Udini's written permission, docs/licenses.md); seed replicate of teeth3ds_v1 for margin calibration (T-20), not a product model"
        mv -f "$RUN/model_$S.pt.part" "$RUN/model_$S.pt"
      fi
      local post=0
      $DS replicate-check "${rcheck[@]}" --run-dir "$RUN/train_$S" --out "$RUN/replicate_check_$S.json" \
        >"$RUN/replicate_check_$S.txt" 2>&1 || post=$?
      cat "$RUN/replicate_check_$S.txt"
      [ "$post" = 0 ] || [ "$post" = 2 ] || { echo "  replicate-check впав (код $post)"; false; }
      $DS bench --checkpoint "$RUN/model_$S.pt" --device "$dev" --list "$RUN/lists/accepted_test.txt" \
        --data-root "$DATA/raw" --out "$RUN/bench_test_accepted_$S" --train-split "$RUN/import/split.json" \
        "${ALLOW[@]}" \
        --leakage-index "$RUN/leakage/index.csv" | tail -n 8
      # run 1 must be scored by the same code, libraries, device and mode as the replicate (step 8 may come
      # from an earlier pod or code version, e.g. for SEED=44): otherwise teeth3ds_v1 is scored again here
      local base="$RUN/bench_test_accepted"
      if ! $DS same-environment "$RUN/bench_test_all/summary.json" "$RUN/bench_test_accepted_$S/summary.json"; then
        echo "  teeth3ds_v1 оцінено іншим кодом або на іншому залізі: оцінюю його ще раз у цьому запуску"
        base="$RUN/bench_test_accepted_baseline_$S"
        [ -f "$base/summary.json" ] && $DS same-environment "$base/summary.json" "$RUN/bench_test_accepted_$S/summary.json" \
          || $DS bench --checkpoint "$CKPT" --device "$dev" --list "$RUN/lists/accepted_test.txt" \
               --data-root "$DATA/raw" --out "$base" --train-split "$RUN/import/split.json" \
               "${ALLOW[@]}" \
               --leakage-index "$RUN/leakage/index.csv" | tail -n 8
      fi
      local env1="$base/summary.json"
      [ "$base" = "$RUN/bench_test_accepted" ] && env1="$RUN/bench_test_all/summary.json"
      $DS calibrate-margins "$base/per_scan.csv" "$RUN/bench_test_accepted_$S/per_scan.csv" \
        --replicate-check "$RUN/replicate_check_$S.json" --env1 "$env1" --env2 "$RUN/bench_test_accepted_$S/summary.json" \
        --out "$RUN/margins_proposal_$S.json"
      # G-27: with two or more replicates T-20 is the largest proposal per metric over the valid ones, and no
      # further seed is run (an invalid replicate is left out and listed by combine-margins)
      local props=() p crc=0
      for p in "$RUN"/margins_proposal_seed*.json; do [ -f "$p" ] && props+=("$p"); done
      if [ "${#props[@]}" -ge 2 ]; then
        $DS combine-margins "${props[@]}" --out "$RUN/margins_t20.json" >"$RUN/margins_t20.txt" 2>&1 || crc=$?
        cat "$RUN/margins_t20.txt"
        [ "$crc" = 0 ] || [ "$crc" = 2 ] || { echo "  combine-margins впав (код $crc)"; false; }
      fi
      if [ "$post" = 2 ]; then
        repl_note="Повтор ($S) не рахується для меж: див. replicate_check_$S.json. Межі T-20 не готові; наступна спроба — з іншим seed і лише після вашого рішення."
      elif [ "${#props[@]}" -ge 2 ] && [ "$crc" = 0 ]; then
        repl_note="T-20 (G-27): межі з ${#props[@]} повторів — margins_t20.json (більша з пропозицій), на ваше затвердження."
      elif [ "${#props[@]}" -ge 2 ]; then
        repl_note="T-20 (G-27): не для всіх метрик є межа (margins_t20.txt) — рішення за вами."
      elif [ "$SEED" != 43 ]; then
        # G-27: a second replicate never asks for a third seed; on a new volume the earlier proposals are elsewhere
        repl_note="T-20 (G-27): на цьому томі лише пропозиція $S; межі — більша з пропозицій усіх повторів (dentalseg combine-margins з margins_proposal_seed*.json обох архівів), ще один seed не запускається."
      elif grep -q '"another_seed_needed": true' "$RUN/margins_proposal_$S.json"; then
        repl_note="Різниця між seed більша за половину межі (margins_proposal_$S.json): перед затвердженням T-20 потрібен ще один seed — SEED=$((SEED + 1)) REPLICATE=1 bash $SELF"
      fi
      [ -z "$repl_note" ] || echo "  $repl_note"
      mark_done "13_$S"
    fi
  fi

  step 14 "Архів результатів"
  package "$RESULT"
  mark_done 14
  trap - ERR
  echo
  echo "=================================================================="
  echo "ГОТОВО за $(( ($(date +%s) - t0) / 60 )) хв. Результати: $RESULT"
  grep -E "^Reproduced|^3DTeethSeg" "$RUN/bench_test_accepted/summary.md" "$RUN/bench_test_all/summary.md" 2>/dev/null || true
  [ -f "$RUN/main_v1/summary.txt" ] && sed 's/^/main_v1: /' "$RUN/main_v1/summary.txt"
  [ -z "$main_note" ] || echo "$main_note"
  [ -z "$repl_note" ] || echo "$repl_note"
  grep -E "^(upper|lower|CONV-02)" "$RUN/handedness/summary.txt" 2>/dev/null || true
  echo "1) JupyterLab: права кнопка на results_phase1_gate.zip -> Download  2) надішліть його в чат  3) зупиніть под."
  echo "=================================================================="
  rm -f "$PIDF"
}

case "${1:-start}" in
  start) cmd_start ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  restart) cmd_restart ;;
  _pipeline) cmd_pipeline ;;
  *) echo "usage: $0 [start|status|stop|restart]"; exit 2 ;;
esac
