#!/usr/bin/env bash
# dental-seg Phase 2, pod run 2-4 (stage 4, numbering v2; D-63; approved 10.11.2026, G-46: about 3.5-4.5 h) - one
# command, safe to re-run.
# No training and no clinic data. Numbering v2 is fitted and evaluated offline on records exported here:
# - both networks (teeth3ds_v1 and candidate B) through the pipeline on the 600 official test scans and on the
#   validation scans each did not train on, with and without mirror test-time augmentation (TTA=0 leaves it out);
# - the ground-truth tooth regions of the training scans;
# - the edge-case suite: in full on both networks, its mirror and density rows on the augmented ones.
# Teeth3DS+ (CC BY-NC-ND 4.0) is used under Udini's permission.
#
#   cd /workspace && bash dental-seg/scripts/runpod_phase2_run4.sh          # start, or re-attach
#   bash dental-seg/scripts/runpod_phase2_run4.sh status | stop | restart
#   SMOKE=1 bash scripts/runpod_phase2_run4.sh _pipeline                    # local test on synthetic data (CPU)
#
# Steps: 1 environment (both models checked against their registered sha256)  2 self-tests  3 Teeth3DS+ data
# 4 import and preprocessing (16 000 faces; the ground-truth regions come from it)
# 5 scan lists; leakage check; the candidate split rebuilt (= the frozen one); frozen slices; validation lists of
#   both networks (B: the candidate split's 60; teeth3ds_v1: its own 58 of the import split)
# 6 ground-truth records of the accepted training scans (fitting) and of the test scans (only to check the model)
# 7 the network variants through the pipeline, in parallel: per variant its validation list, then the 600, each with
#   the leakage assertion and the numbering records
# 8 comparisons: B vs teeth3ds_v1 (as in run 2-3), each augmented variant vs its plain one; slice reports
# 9 edge-case suite: full on both networks, mirror and density on the augmented ones (EDGE=0 skips) | a failure in
# 10 numbering v2 offline: fit, tune per network, evaluate, compare (minutes of CPU)                 | 9-10 is
#                                                                                                   | recorded, the
# 11 results archive with the privacy scan of its files. A finished step is skipped on a re-run.     | run goes on
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_phase2_run4.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/phase2-run4}"
GATE="${GATE_RUN:-$WS/phase1-gate-run}"
DATA="${DATA_DIR:-$WS/teeth3ds-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
OSF="${OSF:-1}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg_MICCAI_Challenges/main/dataset/Teeth3DS_split}"
TTA="${TTA:-1}"
EDGE="${EDGE:-1}"
ALLOW=(--allow-patient-overlap "official Teeth3DS+ split is per scan (D-34)"
       --allow-content-duplicates "official Teeth3DS+ split holds the same scan under two IDs (G-25)")
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
DS="$PY -m dentalseg.cli"
CKPT="$CODE/models/teeth3ds_v1.pt"
CKPT_B="$CODE/models/cand_b.pt"
SHA_V1=001fe09d8d3135549b66c378ab6398c63d77cac1a116886760c93d0fcaba6436   # models/registry.yaml
SHA_B=2394a93a6496ae4bba07f288668f6ca247b959d19b290811ff04dcf7cad38abd
RESULT="$WS/results_phase2_run4.zip"
mkdir -p "$RUN" "$DATA"

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null || return 1
  grep -qa "runpod_phase2_run4.sh" "/proc/$pid/cmdline" 2>/dev/null && grep -qa "_pipeline" "/proc/$pid/cmdline" \
    2>/dev/null || return 1
  echo "$pid"
}

show_log() {
  echo "--- журнал (Ctrl+C закриває лише перегляд, запуск продовжиться) ---"
  tail -n 40 --pid="$1" -f "$LOG" || true
}

is_done() { [ -f "$RUN/.done_$1" ]; }
mark_done() { touch "$RUN/.done_$1"; }

cmd_start() {
  if pid="$(running_pid)"; then
    echo "Запуск уже йде (процес $pid). Показую журнал."
    show_log "$pid"
    return
  fi
  if is_done 11; then
    echo "Запуск 2-4 уже завершено: $RESULT"
    echo "Почати знову (дані збережуться): bash $SELF restart"
    return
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
    local f
    for f in "$RUN"/bench_*.txt; do
      [ -f "$f" ] || continue
      echo "  $(basename "$f" .txt): $(grep -cE '^\[[0-9]+/[0-9]+\]' "$f" 2>/dev/null || echo 0) сканів"
    done
  elif is_done 11; then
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
# report() runs a check whose exit code 2 is a finding to report; any other failure stops the run
report() {
  local out="$1" rc=0; shift
  "$@" >"$out" 2>&1 || rc=$?
  tail -n 40 "$out"
  [ "$rc" = 0 ] || [ "$rc" = 2 ] || { echo "  команда впала (код $rc): $*"; return "$rc"; }
}

package() {  # $1 = output zip
  "$PY" - "$RUN" "$1" <<'PYEOF'
import sys, zipfile
from pathlib import Path
run, out = Path(sys.argv[1]), Path(sys.argv[2])
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(run.rglob("*")):
        rel = p.relative_to(run)
        if p.is_dir() or rel.name.startswith(".") or rel.name == "run.pid" or "__pycache__" in rel.parts:
            continue
        if p.suffix in (".pt", ".ply", ".obj", ".stl", ".npz"):
            continue                                    # no models or scans in the results
        if len(rel.parts) > 2 and rel.parts[0].startswith("edge_") and rel.parts[1] in ("docs", "meshes"):
            continue                                    # per-case documents of the edge-case suite (large)
        z.write(p, Path("results_phase2_run4") / rel)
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
  echo "Завантажте його (JupyterLab: права кнопка -> Download) і надішліть у чат."
  echo "Продовжити з цього кроку можна лише на цьому поді. Якщо відповідь буде не скоро (довше, ніж повтор уже"
  echo "зроблених кроків на новому поді), под дешевше зупинити: після зупинки все на ньому стирається."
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

ctx() {  # shared by the pipeline and its child processes (chains, edge suites, numbering); never ends on a false test
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 ))
  if [ "$nw" -gt 24 ]; then nw=24; fi
  faces=16000
  SL="$CODE/docs/phase2/slices"                  # the frozen slices (D-47)
  lst="$RUN/lists/official_test.txt"             # the benchmark list: all 600
  dev=cuda
  if [ "$SMOKE" = 1 ]; then
    faces=3000; dev=cpu
    SL="$RUN/slices_rebuilt"                     # synthetic names: the slices rebuilt from this run's import
    lst="$RUN/lists/smoke_test.txt"
  fi
  src=(--data-root "$DATA/raw" --zips "$DATA"/zips/*.zip)
  idx="$RUN/leakage/index.csv"
  split="$RUN/split/split.json"                  # the frozen split, or the one with every fingerprint replacing it
  N="$RUN/numbering"
  VARIANTS=(teeth3ds_v1 cand_b)
  [ "$TTA" = 1 ] && VARIANTS+=(teeth3ds_v1_tta cand_b_tta)
  threads=$(( $(nproc) / ${#VARIANTS[@]} ))
  if [ "$threads" -gt 16 ]; then threads=16; fi
  if [ "$threads" -lt 2 ]; then threads=2; fi
  return 0
}

ckpt_of() { case "$1" in cand_b*) echo "$CKPT_B" ;; *) echo "$CKPT" ;; esac; }
net_of() { case "$1" in cand_b*) echo cand_b ;; *) echo teeth3ds_v1 ;; esac; }

extra() {  # $1 = sub-command of this script; its failure is recorded and the run goes on
  local rc=0
  bash "$SELF" "$@" || rc=$?
  if [ "$rc" != 0 ]; then
    echo "  НЕ ВДАЛОСЯ ($*, код $rc): решту запуску це не зачіпає; подробиці — вище в журналі"
    echo "$* failed (exit $rc)" >>"$RUN/extras_failed.txt"
  fi
}

parallel() {  # $1 = log prefix, then sub-commands of this script as single words "cmd:arg"; returns failures
  local prefix="$1" pids=() names=() k rc fails=0; shift
  for k in "$@"; do
    bash "$SELF" "${k%%:*}" "${k#*:}" >"$RUN/${prefix}_${k#*:}.log" 2>&1 &
    pids+=($!); names+=("$k")
  done
  for k in "${!pids[@]}"; do
    rc=0
    wait "${pids[$k]}" || rc=$?
    echo "  ${names[$k]}: $([ "$rc" = 0 ] && echo готово || echo "ПОМИЛКА (код $rc)")"
    if [ "$rc" != 0 ]; then
      tail -n 15 "$RUN/${prefix}_${names[$k]#*:}.log" | sed 's/^/    /'
      fails=$((fails + 1))
    fi
  done
  return "$fails"
}

cmd_chain() {  # one network variant: its validation list, then the 600 (records exported); runs as a child process
  ctx
  local v="$1" net tta=() ck val trainsplit leak=()
  net="$(net_of "$v")"; ck="$(ckpt_of "$v")"
  case "$v" in *_tta) tta=(--tta-mirror) ;; esac
  export OMP_NUM_THREADS="$threads" MKL_NUM_THREADS="$threads"
  export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
  mkdir -p "$N"
  if [ "$net" = cand_b ]; then
    # B trained on the candidate split: its validation scans are disjoint from its training scans in names,
    # patients and content (K-24); on the official test the per-scan split keeps patients in both parts (D-34)
    val="$RUN/lists/val_cand_b.txt"; trainsplit="$RUN/lists/train_only_cand_b.json"; leak=()
    test_split="$split"; test_leak=(--allow-patient-overlap "official Teeth3DS+ split is per scan (D-34)")
  else
    # teeth3ds_v1 trained on the import split (validation by scan): its 58 validation scans may share a patient
    # or a same-content copy with its training scans; counted, as on the test (D-34, G-25)
    val="$RUN/lists/val_teeth3ds_v1.txt"; trainsplit="$RUN/lists/train_only_teeth3ds_v1.json"; leak=("${ALLOW[@]}")
    test_split="$RUN/import/split.json"; test_leak=("${ALLOW[@]}")
  fi
  if ! is_done "7_${v}_val"; then
    report "$RUN/bench_${v}_val.txt" $DS bench --list "$val" --checkpoint "$ck" "${tta[@]}" --mode dentalseg \
      "${src[@]}" --device "$dev" --train-split "$trainsplit" "${leak[@]}" --leakage-index "$idx" \
      --out "$RUN/bench_${v}_val" --export-numbering "$N/records_${v}_val.jsonl" --route "$v" --subset val
    mark_done "7_${v}_val"
  fi
  if ! is_done "7_${v}_test"; then
    report "$RUN/bench_${v}.txt" $DS bench --list "$lst" --checkpoint "$ck" "${tta[@]}" --mode dentalseg \
      "${src[@]}" --device "$dev" --train-split "$test_split" "${test_leak[@]}" --leakage-index "$idx" \
      --out "$RUN/bench_${v}" --export-numbering "$N/records_${v}_test.jsonl" --route "$v" --subset test
    report "$RUN/bench_${v}_slices.txt" $DS slice-report --per-scan "$RUN/bench_${v}/per_scan.csv" --slices "$SL" \
      --out "$RUN/bench_${v}/slices.md"
    mark_done "7_${v}_test"
  fi
}

cmd_edge() {  # $1 = variant: the full suite on a plain network, mirror and density rows on an augmented one
  ctx
  local v="$1" ck tta=() per=() rows out="$RUN/edge_$1" rc=0 kinds=()
  ck="$(ckpt_of "$v")"
  case "$v" in
    *_tta) tta=(--tta-mirror); rows=EC-24,EC-25; kinds=(--kinds mirror,subdivide,decimate) ;;
    *) rows=EC-24,EC-25,EC-18,EC-23,EC-20,EC-01,EC-02,EC-07,EC-31 ;;
  esac
  [ "$SMOKE" = 1 ] && per=(--bases-per-ec 1)
  export OMP_NUM_THREADS="$threads" MKL_NUM_THREADS="$threads"
  mkdir -p "$N"
  $DS edge-suite --slices "$SL" --bases test_591 --ec "$rows" "${kinds[@]}" "${per[@]}" --checkpoint "$ck" "${tta[@]}" \
    --device "$dev" "${src[@]}" --out "$out" --export-numbering "$N/edge_$v.jsonl" --route "$v" \
    >"$RUN/edge_$v.log" 2>&1 || rc=$?
  # the per-case documents label every vertex (large): they stay on the pod, out of the results archive
  if [ -d "$out/docs" ]; then
    mkdir -p "$WS/edge-docs-run4"
    rm -rf "$WS/edge-docs-run4/$v"
    mv "$out/docs" "$WS/edge-docs-run4/$v"
  fi
  rmdir "$out/meshes" 2>/dev/null || true
  if [ "$rc" != 0 ]; then
    tail -n 20 "$RUN/edge_$v.log"
    return "$rc"
  fi
  tail -n 16 "$out/edge_suite.md"
}

cmd_numbering() {  # numbering v2 offline (D-63): fit, tune per network on its validation scans, evaluate, compare
  ctx
  local v pairs=("teeth3ds_v1 cand_b") p a b models edges recs base cand
  [ "$TTA" = 1 ] && pairs+=("teeth3ds_v1_tta cand_b_tta")
  # the model: ground truth of the training scans without both validation lists (they tune the weights)
  report "$N/fit.txt" $DS numbering-fit --gt "$N/gt_train.jsonl" \
    --exclude "$RUN/lists/val_cand_b.txt" "$RUN/lists/val_teeth3ds_v1.txt" --out "$N/model_fit.json"
  for v in "${VARIANTS[@]}"; do
    report "$N/tune_$v.txt" $DS numbering-tune --model "$N/model_fit.json" --val "$v=$N/records_${v}_val.jsonl" \
      --out "$N/model_$v.json"
  done
  for p in "${pairs[@]}"; do
    read -r a b <<<"$p"
    recs=("$a=$N/records_${a}_test.jsonl" "$b=$N/records_${b}_test.jsonl")
    models=("$a=$N/model_$a.json" "$b=$N/model_$b.json")
    edges=()
    for v in $a $b; do [ -s "$N/edge_$v.jsonl" ] && edges+=("$v=$N/edge_$v.jsonl"); done
    report "$N/eval_${a}.txt" $DS numbering-eval --records "${recs[@]}" --model "${models[@]}" \
      ${edges[@]:+--edge "${edges[@]}"} --gt-check "$N/gt_test.jsonl" --out "$N/eval_$a"
  done
  # against the pipeline as it is (teeth3ds_v1, network numbering, no augmentation), on the same 600 scans
  base="$N/eval_teeth3ds_v1/per_scan_teeth3ds_v1_network.csv"
  for cand in eval_teeth3ds_v1/per_scan_teeth3ds_v1_v2 eval_teeth3ds_v1/per_scan_cand_b_v2 \
      eval_teeth3ds_v1/per_scan_cand_b_network eval_teeth3ds_v1_tta/per_scan_teeth3ds_v1_tta_v2 \
      eval_teeth3ds_v1_tta/per_scan_cand_b_tta_v2 eval_teeth3ds_v1_tta/per_scan_cand_b_tta_network; do
    [ -f "$N/$cand.csv" ] || continue
    report "$N/compare_$(basename "$cand").txt" $DS compare "$base" "$N/$cand.csv" --slices "$SL" \
      --out "$N/compare_$(basename "$cand").md" --baseline-name teeth3ds_v1_network \
      --candidate-name "$(basename "$cand" | sed 's/^per_scan_//')"
  done
}


cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0
  ctx
  t0=$(date +%s)
  echo "=================================================================="
  echo "dental-seg Phase 2, run 2-4: numbering v2 records (SMOKE=$SMOKE, TTA=$TTA, EDGE=$EDGE, device $dev)"
  echo "Teeth3DS+: CC BY-NC-ND 4.0; використання — за дозволом Udini (docs/licenses.md). Навчання немає."
  echo "Даних клініки тут немає."
  echo "=================================================================="

  step 1 "Середовище й моделі"
  if ! "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib" 2>/dev/null; then
    "$PY" -m pip install -q -e "$CODE[dev]" 2>&1 | grep -v -i warning || true
    "$PY" -c "import dentalseg" 2>/dev/null || "$PY" -m pip install -q --break-system-packages -e "$CODE[dev]"
    "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib"
  fi
  if [ ! -f "$CKPT_B" ] && [ -f "$WS/models_phase2_run3.zip" ]; then
    "$PY" - "$WS/models_phase2_run3.zip" "$CKPT_B" <<'PYEOF'
import sys, zipfile
from pathlib import Path
name = "models_phase2_run3/cand_b/cand_b.pt"
with zipfile.ZipFile(sys.argv[1]) as z:
    if name in z.namelist():
        Path(sys.argv[2]).write_bytes(z.read(name))
        print(f"модель B узято з {Path(sys.argv[1]).name}")
PYEOF
  fi
  [ -f "$CKPT" ] || { echo "немає models/teeth3ds_v1.pt у теці коду"; false; }
  [ -f "$CKPT_B" ] || { echo "немає models/cand_b.pt (модель B із запуску 2-3): покладіть models_phase2_run3.zip у $WS"; false; }
  local got
  for got in "$CKPT:$SHA_V1" "$CKPT_B:$SHA_B"; do
    if [ "$(sha256sum "${got%%:*}" | cut -d' ' -f1)" != "${got#*:}" ]; then
      echo "$(basename "${got%%:*}"): sha256 не той, що в models/registry.yaml — це інша модель"; false
    fi
  done
  {
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
    "$PY" -c "import sys, torch, dentalseg; print('python', sys.version.split()[0], '| torch', torch.__version__, '| cuda', torch.cuda.is_available(), '| dental-seg', dentalseg.__version__)"
    echo "cpus $(nproc) | workers $nw | variants ${VARIANTS[*]} | threads per variant $threads"
    sha256sum "$CKPT" "$CKPT_B" | sed "s#$CODE/##"
    "$PY" -c "from dentalseg.bench import code_sha256; print('code sha256', code_sha256()[:16])"
    git -C "$CODE" log -1 --format='code commit %h %s' 2>/dev/null \
      || { [ -f "$CODE/COMMIT" ] && echo "code commit $(cat "$CODE/COMMIT") (archive of the repository)"; } \
      || echo "code commit: git not available"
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
    echo "$code_now" >"$RUN/.done_2"
  fi

  step 3 "Дані Teeth3DS+"
  if ! is_done 3; then
    if [ "$SMOKE" = 1 ]; then
      [ -f "$DATA/.synth" ] || { $AS synth --format teeth3ds-zip --patients 16 --spacing 0.7 --seed 5 --mislabel-test 1 --out "$DATA"; touch "$DATA/.synth"; }
    elif [ ! -f "$DATA/zips/.complete" ]; then
      if [ "$OSF" = 1 ]; then
        $AS teeth3ds-download --out "$DATA/zips" --split-out "$DATA/split" --node "$OSF_NODE" --max-gb "${OSF_MAX_GB:-30}"
        touch "$DATA/zips/.complete"
      else
        ls "$DATA"/zips/*.zip >/dev/null 2>&1 || { echo "У $DATA/zips немає zip-частин Teeth3DS+."; false; }
      fi
    else
      echo "  zip-частини Teeth3DS+ уже на томі: $DATA/zips"
    fi
    [ "$SMOKE" = 1 ] || fetch_split
    sha256sum "$DATA"/zips/*.zip "$DATA"/split/*.txt | sed "s#$DATA/##" >"$RUN/data_sha256.txt"
    mark_done 3
  fi
  src=(--data-root "$DATA/raw" --zips "$DATA"/zips/*.zip)      # the zips exist now

  step 4 "Імпорт Teeth3DS+ і підготовлені сітки (16000 граней)"
  if ! is_done 4; then
    local prev=""
    for d in "$WS/phase2-run3/import" "$WS/phase2-run2/import" "$WS/phase2-run1/import" "$GATE/import"; do
      [ -f "$d/split.json" ] && { prev="$d"; break; }
    done
    if [ -f "$DATA/raw/.complete" ] && [ -n "$prev" ]; then
      echo "  імпорт уже на томі: використовую його ($prev)"
      mkdir -p "$RUN/import"; cp "$prev"/split.json "$RUN/import/"; cp "$prev"/excluded.csv "$RUN/import/" 2>/dev/null || true
      cp "$prev"/import_report.csv "$RUN/import/" 2>/dev/null || true
      echo "import reused from ${prev#$WS/} (its import_summary.json is in that run's results)" >"$RUN/import/reused_from.txt"
    else
      rm -rf "$DATA/raw"
      $AS import-teeth3ds --src "$DATA"/zips/*.zip --out "$DATA/raw" --report "$RUN/import" \
        --split-dir "$DATA/split" --workers "$nw" --min-accept 0.85 --val-by scan
      touch "$DATA/raw/.complete"
    fi
    if [ ! -f "$DATA/processed/index.csv" ] || [ "$SMOKE" = 1 ]; then
      $AS preprocess --data-root "$DATA/raw" --out "$DATA/processed" --faces "$faces" --workers "$nw"
    else
      echo "  підготовлені сітки (preprocess) уже на томі: $DATA/processed"
    fi
    mark_done 4
  fi

  step 5 "Списки, перевірка витоку, розбиття кандидатів, заморожені зрізи, списки валідації"
  if ! is_done 5; then
    $DS official-lists --split-dir "$DATA/split" --out "$RUN/lists" --import-split "$RUN/import/split.json"
    "$PY" - "$RUN/import/split.json" "$RUN/lists" <<'PYEOF'
import json, sys
from pathlib import Path
sp, out = json.load(open(sys.argv[1])), Path(sys.argv[2])
names = sorted(sp.get("train", []) + sp.get("val", []))
(out / "accepted_train.txt").write_text("\n".join(names) + "\n")
print(f"accepted training scans (train + val of the import split): {len(names)}")
PYEOF
    mkdir -p "$RUN/leakage"
    for d in "$WS/phase2-run3/leakage" "$WS/phase2-run2/leakage"; do
      [ -f "$idx" ] || { [ -f "$d/index.csv" ] && cp "$d/index.csv" "$idx"; } || true
    done
    "$PY" - "$RUN/lists/accepted_train.txt" "$RUN/lists/official_test.txt" "$RUN/leakage/all.json" <<'PYEOF'
import json, sys
tr = [x for x in open(sys.argv[1]).read().split() if x]
te = [x for x in open(sys.argv[2]).read().split() if x]
json.dump({"train": tr, "test": te}, open(sys.argv[3], "w"))
PYEOF
    $DS check-leakage --split "$RUN/leakage/all.json" --subsets train,test --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip \
      --index "$idx" "${ALLOW[@]}" | tee "$RUN/leakage/all.txt"
    local expect="$CODE/docs/phase2/splits/split.json" rc=0
    [ "$SMOKE" = 1 ] && expect=""
    $DS candidate-split --train "$RUN/lists/accepted_train.txt" --test "$RUN/lists/official_test.txt" --index "$idx" \
      --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --out "$RUN/split" ${expect:+--expect "$expect"} || rc=$?
    if [ "$rc" = 3 ]; then
      echo "Розбиття кандидатів відрізняється від замороженого (docs/phase2/splits): списки валідації B були б не ті."
      false
    fi
    if [ "$rc" = 4 ]; then
      echo "Розбиття з усіма відбитками замінює заморожене (різницю пояснюють відбитки, яких тоді бракувало): $RUN/split"
      touch "$RUN/split/REPLACES_FROZEN"
      rc=0
    fi
    [ "$rc" = 0 ] || { echo "candidate-split: код $rc"; false; }
    if [ -f "$RUN/import/import_report.csv" ]; then
      $DS slices --report "$RUN/import/import_report.csv" --official-test "$RUN/lists/official_test.txt" \
        --accepted-test "$RUN/lists/accepted_test.txt" --official-train "$RUN/lists/official_train.txt" \
        --index "$idx" --conv05 "$CODE/docs/phase2/conv05_groups.csv" --out "$RUN/slices_rebuilt" >"$RUN/slices_rebuilt.txt"
      "$PY" - "$CODE/docs/phase2/slices/slices.json" "$RUN/slices_rebuilt/slices.json" <<'PYEOF' | tee "$RUN/slices_check.txt"
import json, sys
fz, rb = (json.load(open(p))["slices"] for p in sys.argv[1:3])
same = [k for k in fz if k in rb and fz[k]["sha256"] == rb[k]["sha256"]]
diff = [f"{k} (frozen {fz[k]['n']}, here {rb[k]['n'] if k in rb else 'missing'})" for k in fz if k not in same]
print(f"frozen slices rebuilt from this run's import: {len(same)} of {len(fz)} identical"
      + (f"; different: {', '.join(diff)}" if diff else ""))
PYEOF
    else
      echo "  зрізи не перебудовано: імпорт узято з попереднього запуску без import_report.csv"
    fi
    # validation lists: the scans each network did not train on (model selection only), and its training scans
    "$PY" - "$RUN/import/split.json" "$split" "$RUN/lists" <<'PYEOF'
import json, sys
from pathlib import Path
imp, cand, out = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), Path(sys.argv[3])
for net, sp in (("teeth3ds_v1", imp), ("cand_b", cand)):
    (out / f"val_{net}.txt").write_text("\n".join(sorted(sp["val"])) + "\n")
    json.dump({"train": sorted(sp["train"])}, open(out / f"train_only_{net}.json", "w"))
    print(f"{net}: {len(sp['val'])} validation scans, {len(sp['train'])} training scans")
both = set(imp["val"]) & set(cand["val"])
print(f"validation scans in both lists: {len(both)}")
PYEOF
    if [ "$SMOKE" = 1 ]; then
      head -n 4 "$RUN/lists/official_test.txt" >"$RUN/lists/smoke_test.txt"
      grep -vxF -f "$RUN/lists/accepted_test.txt" "$RUN/lists/official_test.txt" | head -n 1 >>"$RUN/lists/smoke_test.txt" || true
      sort -u -o "$RUN/lists/smoke_test.txt" "$RUN/lists/smoke_test.txt"
    fi
    mark_done 5
  fi

  step 6 "Еталонні ділянки зубів: навчальні скани (підгонка), тестові (лише перевірка моделі)"
  if ! is_done 6; then
    mkdir -p "$N"
    report "$N/gt_train.txt" $DS numbering-gt --prepared "$DATA/processed" --list "$RUN/lists/accepted_train.txt" \
      --allow-missing --out "$N/gt_train.jsonl"
    # the test scans' ground truth never fits anything: it only shows how far the model alone numbers held-out arches
    report "$N/gt_test.txt" $DS numbering-gt --prepared "$DATA/processed" --list "$lst" --subset test \
      --allow-missing --out "$N/gt_test.jsonl"
    mark_done 6
  fi

  step 7 "Мережі через конвеєр, паралельно: ${VARIANTS[*]} (валідація, потім $(grep -c . "$lst") тестових)"
  if ! is_done 7; then
    local chains=() v
    for v in "${VARIANTS[@]}"; do chains+=("_chain:$v"); done
    parallel chain "${chains[@]}" || { echo "  прогони мереж — обов'язкова частина: зупиняю запуск"; false; }
    mark_done 7
  fi

  step 8 "Порівняння: B проти teeth3ds_v1; доповнені варіанти проти звичайних"
  if ! is_done 8; then
    local pair a b
    local pairs=("teeth3ds_v1 cand_b")
    [ "$TTA" = 1 ] && pairs+=("teeth3ds_v1 teeth3ds_v1_tta" "cand_b cand_b_tta" "teeth3ds_v1 cand_b_tta")
    for pair in "${pairs[@]}"; do
      read -r a b <<<"$pair"
      report "$RUN/compare_${b}_vs_${a}.txt" $DS compare "$RUN/bench_$a/per_scan.csv" "$RUN/bench_$b/per_scan.csv" \
        --out "$RUN/compare_${b}_vs_${a}.md" --slices "$SL" --baseline-name "$a" --candidate-name "$b"
    done
    mark_done 8
  fi

  step 9 "Граничні випадки (повний набір на обох мережах; дзеркало й щільність на доповнених)"
  if ! is_done 9; then
    if [ "$EDGE" = 1 ]; then
      local edges=() v
      for v in "${VARIANTS[@]}"; do edges+=("_edge:$v"); done
      local nf=0
      parallel edgerun "${edges[@]}" || nf=$?
      [ "$nf" = 0 ] || echo "граничні випадки: $nf прогон(и) не вдалися (edgerun_*.log, edge_*.log)" >>"$RUN/extras_failed.txt"
    else
      echo "  пропущено (EDGE=0)"
    fi
    mark_done 9
  fi

  step 10 "Нумерація v2 офлайн: модель, налаштування, оцінка, порівняння"
  if ! is_done 10; then
    extra _numbering
    mark_done 10
  fi

  step 11 "Архів результатів"
  $DS privacy-scan "$RUN" --out "$RUN/privacy_scan.md" >/dev/null 2>&1 || true
  head -n 3 "$RUN/privacy_scan.md" | tail -n 1 || true
  package "$RESULT"
  mark_done 11
  trap - ERR
  echo
  echo "=================================================================="
  echo "ГОТОВО за $(( ($(date +%s) - t0) / 60 )) хв. Результати: $RESULT"
  grep -m 1 -E "Not worse failed on|No metric failed its not-worse test" "$RUN/compare_cand_b_vs_teeth3ds_v1.md" 2>/dev/null || true
  if [ -s "$RUN/extras_failed.txt" ]; then
    echo "Не вдалося (решта результатів є):"; sed 's/^/  /' "$RUN/extras_failed.txt"
  fi
  echo "1) JupyterLab: права кнопка -> Download на results_phase2_run4.zip"
  echo "2) надішліть його в чат"
  echo "3) лише тоді зупиніть под: після зупинки все на ньому стирається."
  echo "=================================================================="
  rm -f "$PIDF"
}

case "${1:-start}" in
  start) cmd_start ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  restart) cmd_restart ;;
  _pipeline) cmd_pipeline ;;
  _chain) cmd_chain "$2" ;;
  _edge) cmd_edge "$2" ;;
  _numbering) cmd_numbering ;;
  *) echo "usage: $0 [start|status|stop|restart]"; exit 2 ;;
esac
