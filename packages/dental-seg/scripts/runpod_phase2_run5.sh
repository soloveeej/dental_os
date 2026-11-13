#!/usr/bin/env bash
# dental-seg Phase 2, pod run 2-5 (stage 4: boundaries, small fragments, partial-scan cues; G-48, G-50, G-51, D-69,
# D-70; approved 12.11.2026, G-52: about 3-4 h) - one command, safe to re-run.
# No training and no clinic data. Only teeth3ds_v1, the pipeline's network, as the pipeline runs it now (mirror
# test-time augmentation, G-48), and main_v1 on Poseidon3D:
# - boundaries: the full-resolution refinement (graph cut in a band, concave edges cheap) in four settings on the 58
#   validation scans; the one with the lowest boundary ASSD there goes to the 600 (chosen by that fixed rule);
# - the small-fragment rule through the pipeline (D-68 / G-51), dropping and merging, on the validation scans and
#   the 600;
# - the partial-scan cues (D-69): calibration data from the training scans (whole and cropped as EC-18 does) and the
#   cues of every prediction in the records;
# - the edge-case suite in full with the augmentation (the rows not run with it yet, G-48);
# - Poseidon3D: main_v1 on its 34 test models without and with the augmentation (G-48 left main_v1 unchanged until
#   measured).
# Teeth3DS+ (CC BY-NC-ND 4.0) is used under Udini's permission; Poseidon3D under CC BY 4.0.
#
#   cd /workspace && bash dental-seg/scripts/runpod_phase2_run5.sh          # start, or re-attach
#   bash dental-seg/scripts/runpod_phase2_run5.sh status | stop | restart
#   SMOKE=1 bash scripts/runpod_phase2_run5.sh _pipeline                    # local test on synthetic data (CPU)
#
# Steps: 1 environment (models checked against their registered sha256)  2 self-tests  3 Teeth3DS+ data  4 import
# 5 scan lists; leakage check; the candidate split rebuilt (= the frozen one); frozen slices; validation list
# 6 partial-scan cues of the training scans, whole and cropped (calibration data, D-69)              | a failure in
# 7 validation scans, in parallel: the pipeline, the fragment rule (drop, merge), four boundary      | 6, 11 is
#   settings; the boundary setting for the 600 chosen by the lowest mean ASSD                        | recorded, the
# 8 the 600, in parallel: the pipeline, drop, merge, the chosen boundary setting (records exported); | run goes on
#   with them the edge-case suite in full (EDGE=0 skips)
# 9 comparisons on the 600 and the validation scans: each variant against the pipeline; slice reports
# 10 offline checks: the records replay the pipeline; the fragment rule offline against the pipeline's own run
# 11 Poseidon3D: main_v1 without and with the augmentation; the jaw rule on both (POSEIDON=0 skips)
# 12 results archive with the privacy scan of its files. A finished step is skipped on a re-run.
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_phase2_run5.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/phase2-run5}"
GATE="${GATE_RUN:-$WS/phase1-gate-run}"
DATA="${DATA_DIR:-$WS/teeth3ds-data}"
P3="${P3_DATA:-$WS/poseidon-data}"       # Poseidon3D (CC BY 4.0), as in the Phase 1 gate and run 2-3
P3_URL="${P3_URL:-https://zenodo.org/records/15608906/files/poseidon3d.zip?download=1}"
P3_URL2="${P3_URL2:-https://zenodo.org/api/records/15608906/files/poseidon3d.zip/content}"
P3_MD5="${P3_MD5:-44904dbb8d55ba6b48380eeca89933d6}"
P3_REPEAT=3                              # main_v1 listed the Poseidon3D training scans three times
MAIN_SPLIT_N="${MAIN_SPLIT_N:-1533,68,625}"   # main_v1's train/val/test counts as recorded for its run
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
OSF="${OSF:-1}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg_MICCAI_Challenges/main/dataset/Teeth3DS_split}"
TTA="${TTA:-1}"                          # kept for the shared ctx test; this run always measures the pipeline as is
EDGE="${EDGE:-1}"
POSEIDON="${POSEIDON:-1}"
FRAG="${FRAG:-0.1}"                      # D-68 / G-51
ALLOW=(--allow-patient-overlap "official Teeth3DS+ split is per scan (D-34)"
       --allow-content-duplicates "official Teeth3DS+ split holds the same scan under two IDs (G-25)")
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
DS="$PY -m dentalseg.cli"
CKPT="$CODE/models/teeth3ds_v1.pt"
CKPT_MAIN="$CODE/models/main_v1.pt"
JAWM="$CODE/src/dentalseg/data/jawcheck_v1.json"
SHA_V1=001fe09d8d3135549b66c378ab6398c63d77cac1a116886760c93d0fcaba6436   # models/registry.yaml
SHA_MAIN=86b78e2ec2a4fa331be8ff794ac7aa721ea47caeaeb13dafbb4ed665d5786cef
RESULT="$WS/results_phase2_run5.zip"
SUMS="$WS/SHA256SUMS_phase2_run5.txt"      # audit P1-04: the archives' sha256, checked on the Mac before the pod stops
mkdir -p "$RUN" "$DATA"

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null || return 1
  grep -qa "runpod_phase2_run5.sh" "/proc/$pid/cmdline" 2>/dev/null && grep -qa "_pipeline" "/proc/$pid/cmdline" \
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
  if is_done 12; then
    echo "Запуск 2-5 уже завершено: $RESULT"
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
  elif is_done 12; then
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
        z.write(p, Path("results_phase2_run5") / rel)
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
  (cd "$WS" && sha256sum "$(basename "${RESULT%.zip}_FAILED.zip")" >"$SUMS") 2>/dev/null && sed 's/^/  sha256 /' "$SUMS" || true
  echo "Завантажте його й $(basename "$SUMS") (JupyterLab: права кнопка -> Download) і надішліть архів у чат."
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

ctx() {  # shared by the pipeline and its child processes (benches, edge suite, cues); never ends on a false test
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 ))
  if [ "$nw" -gt 24 ]; then nw=24; fi
  SL="$CODE/docs/phase2/slices"                  # the frozen slices (D-47)
  lst="$RUN/lists/official_test.txt"             # the benchmark list: all 600
  val="$RUN/lists/val_teeth3ds_v1.txt"           # the 58 scans teeth3ds_v1 did not train on (choices are made here)
  dev=cuda
  if [ "$SMOKE" = 1 ]; then
    dev=cpu
    SL="$RUN/slices_rebuilt"                     # synthetic names: the slices rebuilt from this run's import
    lst="$RUN/lists/smoke_test.txt"
  fi
  src=(--data-root "$DATA/raw" --zips "$DATA"/zips/*.zip)
  idx="$RUN/leakage/index.csv"
  N="$RUN/numbering"
  SWEEP=(pipe drop merge ref_l03_b05 ref_l03_b10 ref_l10_b05 ref_l10_b10)   # on the validation scans
  FINAL=(pipe drop merge refine)                                            # on the 600
  threads=$(( $(nproc) / 7 ))
  if [ "$threads" -gt 16 ]; then threads=16; fi
  if [ "$threads" -lt 2 ]; then threads=2; fi
  return 0
}

args_of() {  # $1 = variant: the pipeline as it runs now (mirror augmentation, G-48) plus the variant's own options
  local v="$1" lam band
  printf '%s\n' --tta-mirror auto
  case "$v" in
    drop) printf '%s\n' --min-tooth-fraction "$FRAG" ;;
    merge) printf '%s\n' --min-tooth-fraction "$FRAG" --min-tooth-merge ;;
    refine) args_of "$(cat "$RUN/refine_choice.txt")" | tail -n +3 ;;
    ref_l*_b*)
      lam="${v#ref_l}"; lam="${lam%%_b*}"; band="${v##*_b}"
      printf '%s\n' --refine-full --refine-lam "${lam:0:1}.${lam:1}" --band-mm "${band:0:1}.${band:1}" ;;
    *) ;;
  esac
  return 0
}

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

cmd_bench() {  # $1 = variant, $2 = val | test: one run through the pipeline, records exported; a child process
  ctx
  local v="$1" sub="$2" opts=() list trainsplit out
  is_done "b_${v}_${sub}" && return 0
  mapfile -t opts < <(args_of "$v")
  export OMP_NUM_THREADS="$threads" MKL_NUM_THREADS="$threads"
  export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
  mkdir -p "$N"
  if [ "$sub" = val ]; then
    # teeth3ds_v1 trained on the import split (validation by scan): its 58 validation scans may share a patient or a
    # same-content copy with its training scans; counted, as on the test (D-34, G-25)
    list="$val"; trainsplit="$RUN/lists/train_only_teeth3ds_v1.json"; out="$RUN/bench_${v}_val"
  else
    list="$lst"; trainsplit="$RUN/import/split.json"; out="$RUN/bench_${v}"
  fi
  report "$out.txt" $DS bench --list "$list" --checkpoint "$CKPT" "${opts[@]}" --mode dentalseg "${src[@]}" \
    --device "$dev" --train-split "$trainsplit" "${ALLOW[@]}" --leakage-index "$idx" --out "$out" \
    --export-numbering "$N/records_${v}_${sub}.jsonl" --route "$v" --subset "$sub"
  if [ "$sub" = test ]; then
    report "$out/slices.txt" $DS slice-report --per-scan "$out/per_scan.csv" --slices "$SL" --out "$out/slices.md"
  fi
  mark_done "b_${v}_${sub}"
}

cmd_edge() {  # the edge-case suite in full on the pipeline as it runs now (G-48: the rows not run with it yet)
  ctx
  local out="$RUN/edge_pipe" rc=0 per=()
  [ "$SMOKE" = 1 ] && per=(--bases-per-ec 1)
  export OMP_NUM_THREADS="$threads" MKL_NUM_THREADS="$threads"
  mkdir -p "$N"
  $DS edge-suite --slices "$SL" --bases test_591 --ec EC-24,EC-25,EC-18,EC-23,EC-20,EC-01,EC-02,EC-07,EC-31 "${per[@]}" \
    --checkpoint "$CKPT" --tta-mirror auto --device "$dev" "${src[@]}" --out "$out" \
    --export-numbering "$N/edge_pipe.jsonl" --route pipe >"$RUN/edge_pipe.log" 2>&1 || rc=$?
  # the per-case documents label every vertex (large): they stay on the pod, out of the results archive
  if [ -d "$out/docs" ]; then
    mkdir -p "$WS/edge-docs-run5"
    rm -rf "$WS/edge-docs-run5/pipe"
    mv "$out/docs" "$WS/edge-docs-run5/pipe"
  fi
  rmdir "$out/meshes" 2>/dev/null || true
  if [ "$rc" != 0 ]; then
    tail -n 20 "$RUN/edge_pipe.log"
    return "$rc"
  fi
  tail -n 16 "$out/edge_suite.md"
}

cmd_cues() {  # D-69: calibration data - the training scans with their ground truth, whole and cropped as EC-18 does
  ctx
  report "$RUN/partial_cues.txt" $DS partial-cues --list "$RUN/lists/accepted_train.txt" "${src[@]}" --allow-missing \
    --workers "$nw" --out "$RUN/partial_cues"
}

cmd_offline() {  # the records replay the pipeline; the fragment rule offline against the pipeline's own run (D-68)
  ctx
  local edges=()
  [ -s "$N/edge_pipe.jsonl" ] && edges=(--edge "pipe=$N/edge_pipe.jsonl")
  report "$N/eval_pipe.txt" $DS numbering-eval --records "pipe=$N/records_pipe_test.jsonl" --modes network \
    --fragments "$FRAG" "${edges[@]}" --out "$N/eval_pipe"
  report "$N/compare_offline_drop.txt" $DS compare "$N/eval_pipe/per_scan_pipe_network+frag.csv" \
    "$RUN/bench_drop/per_scan.csv" --out "$N/compare_offline_drop.md" --baseline-name offline_drop \
    --candidate-name pipeline_drop
}

cmd_poseidon() {  # G-48 left main_v1 unchanged until measured: main_v1 on Poseidon3D's 34 test models, without and
  ctx            # with the mirror augmentation ("on" is explicit: main_v1 is not adopted with it); the jaw rule on both
  local M="$RUN/poseidon3d" trc=0 lrc=0 v
  [ -f "$CKPT_MAIN" ] || { echo "немає models/main_v1.pt у теці коду"; return 1; }
  mkdir -p "$M" "$P3"
  if [ "$SMOKE" = 1 ]; then
    [ -f "$P3/poseidon3d.zip" ] || $AS synth --format poseidon3d --encoding arch-int16 --patients 14 --spacing 0.7 \
      --seed 6 --out "$P3/poseidon3d.zip"
  else
    $AS download --url "$P3_URL" --url "$P3_URL2" --out "$P3/poseidon3d.zip" --md5 "$P3_MD5" --workers 6 \
      --deadline-min 60
  fi
  md5sum "$P3/poseidon3d.zip" | sed "s#$P3/##" >"$M/data_md5.txt"
  if [ ! -f "$P3/raw/.complete" ]; then
    rm -rf "$P3/raw"
    $AS import-poseidon3d --src "$P3/poseidon3d.zip" --out "$P3/raw" --report "$M/import_poseidon3d" \
      --workers "$nw" --min-accept 0.8
    touch "$P3/raw/.complete"
  fi
  # main_v1's split rebuilt the way runpod_main.sh made it (Teeth3DS+ import split + Poseidon3D x3), as in run 2-3
  $AS merge-splits --split "$RUN/import/split.json" --split "$M/import_poseidon3d/split.json:$P3_REPEAT" \
    --out "$M/split_rebuilt.json"
  local exp=(--expect "$MAIN_SPLIT_N")
  [ "$SMOKE" = 1 ] && exp=()
  $DS training-split --checkpoint "$CKPT_MAIN" --rebuilt "$M/split_rebuilt.json" "${exp[@]}" \
    --out "$M/train_split.json" >"$M/split_check.txt" 2>&1 || trc=$?
  cat "$M/split_check.txt"
  [ "$trc" = 0 ] || [ "$trc" = 2 ] || return "$trc"
  if [ "$trc" = 2 ]; then
    echo "УВАГА: розподіл main_v1 не збігся з записаними кількостями $MAIN_SPLIT_N: список тестових моделей Poseidon3D може бути не той" | tee -a "$M/split_check.txt"
  fi
  "$PY" - "$M/train_split.json" "$RUN/import/split.json" "$M" <<'PYEOF'
import json, sys
from pathlib import Path
sp, t3d, out = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), Path(sys.argv[3])
t3d_names = {n for s in ("train", "val", "test") for n in t3d.get(s, [])}
train = sorted(set(sp["train"] + sp["val"]))
pos = sorted(n for n in sp["test"] if n not in t3d_names)    # the Poseidon3D test models of main_v1's split
json.dump({"train": train, "test": sorted(sp["test"])}, open(out / "eval_split.json", "w"))
json.dump({"train": train, "test": pos}, open(out / "eval_split_pos.json", "w"))
(out / "pos_test.txt").write_text("\n".join(pos) + "\n")
print(f"main_v1 test: {len(sp['test']) - len(pos)} Teeth3DS+ + {len(pos)} Poseidon3D")
PYEOF
  # no allowance: main_v1's Poseidon3D test models against all its training scans (names, patients, content)
  [ -f "$M/index.csv" ] || cp "$idx" "$M/index.csv"
  $DS check-leakage --split "$M/eval_split_pos.json" --subsets train,test --data-root "$DATA/raw" \
    --data-root "$P3/raw" --index "$M/index.csv" >"$M/leakage.txt" 2>&1 || lrc=$?
  grep -E "^split|^leakage|LEAK" "$M/leakage.txt" | head -n 20 || true
  if [ "$lrc" != 0 ]; then
    echo "  перевірка витоку для Poseidon3D знайшла проблему (poseidon3d/leakage.txt): оцінку не запущено"
    return 2
  fi
  for v in off on; do
    report "$M/bench_main_v1_$v.txt" $DS bench --list "$M/pos_test.txt" --checkpoint "$CKPT_MAIN" --tta-mirror "$v" \
      --mode dentalseg --data-root "$P3/raw" --device "$dev" --train-split "$M/eval_split.json" \
      --leakage-index "$M/index.csv" --out "$M/bench_main_v1_$v"
    report "$M/jaw_eval_$v.txt" $DS jaw-eval --model "$JAWM" --features "$M/bench_main_v1_$v/jaw_features.csv" \
      --out "$M/jaw_eval_$v"
  done
  report "$M/compare_mirror.txt" $DS compare "$M/bench_main_v1_off/per_scan.csv" "$M/bench_main_v1_on/per_scan.csv" \
    --out "$M/compare_mirror.md" --baseline-name main_v1 --candidate-name main_v1_mirror
}


cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0
  ctx
  t0=$(date +%s)
  echo "=================================================================="
  echo "dental-seg Phase 2, run 2-5: boundaries, fragments, partial cues (SMOKE=$SMOKE, EDGE=$EDGE, POSEIDON=$POSEIDON, device $dev)"
  echo "Teeth3DS+: CC BY-NC-ND 4.0; використання — за дозволом Udini (docs/licenses.md). Poseidon3D: CC BY 4.0."
  echo "Навчання немає. Даних клініки тут немає."
  echo "=================================================================="

  step 1 "Середовище й моделі"
  if ! "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib" 2>/dev/null; then
    "$PY" -m pip install -q -e "$CODE[dev]" 2>&1 | grep -v -i warning || true
    "$PY" -c "import dentalseg" 2>/dev/null || "$PY" -m pip install -q --break-system-packages -e "$CODE[dev]"
    "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib"
  fi
  [ -f "$CKPT" ] || { echo "немає models/teeth3ds_v1.pt у теці коду"; false; }
  local got
  for got in "$CKPT:$SHA_V1" "$CKPT_MAIN:$SHA_MAIN"; do
    [ -f "${got%%:*}" ] || continue                  # main_v1 only for Poseidon3D (step 11 says so if it is missing)
    if [ "$(sha256sum "${got%%:*}" | cut -d' ' -f1)" != "${got#*:}" ]; then
      echo "$(basename "${got%%:*}"): sha256 не той, що в models/registry.yaml — це інша модель"; false
    fi
  done
  {
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
    "$PY" -c "import sys, torch, dentalseg; print('python', sys.version.split()[0], '| torch', torch.__version__, '| cuda', torch.cuda.is_available(), '| dental-seg', dentalseg.__version__)"
    echo "cpus $(nproc) | workers $nw | sweep ${SWEEP[*]} | final ${FINAL[*]} | threads per run $threads | fragments $FRAG"
    sha256sum "$CKPT" | sed "s#$CODE/##"
    [ -f "$CKPT_MAIN" ] && sha256sum "$CKPT_MAIN" | sed "s#$CODE/##"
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

  step 4 "Імпорт Teeth3DS+"
  if ! is_done 4; then
    local prev=""
    for d in "$WS/phase2-run4/import" "$WS/phase2-run3/import" "$WS/phase2-run2/import" "$GATE/import"; do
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
    mark_done 4
  fi

  step 5 "Списки, перевірка витоку, заморожені зрізи, список валідації"
  if ! is_done 5; then
    $DS official-lists --split-dir "$DATA/split" --out "$RUN/lists" --import-split "$RUN/import/split.json"
    "$PY" - "$RUN/import/split.json" "$RUN/lists" <<'PYEOF'
import json, sys
from pathlib import Path
sp, out = json.load(open(sys.argv[1])), Path(sys.argv[2])
names = sorted(sp.get("train", []) + sp.get("val", []))
(out / "accepted_train.txt").write_text("\n".join(names) + "\n")
(out / "val_teeth3ds_v1.txt").write_text("\n".join(sorted(sp["val"])) + "\n")
json.dump({"train": sorted(sp["train"])}, open(out / "train_only_teeth3ds_v1.json", "w"))
print(f"accepted training scans (train + val of the import split): {len(names)}; teeth3ds_v1 validation: {len(sp['val'])}")
PYEOF
    mkdir -p "$RUN/leakage"
    for d in "$WS/phase2-run4/leakage" "$WS/phase2-run3/leakage" "$WS/phase2-run2/leakage"; do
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
    if [ "$SMOKE" = 1 ]; then
      head -n 4 "$RUN/lists/official_test.txt" >"$RUN/lists/smoke_test.txt"
      grep -vxF -f "$RUN/lists/accepted_test.txt" "$RUN/lists/official_test.txt" | head -n 1 >>"$RUN/lists/smoke_test.txt" || true
      sort -u -o "$RUN/lists/smoke_test.txt" "$RUN/lists/smoke_test.txt"
    fi
    mark_done 5
  fi

  step 6 "Ознаки часткового скану на навчальних сканах (цілих і обрізаних; дані для калібрування, D-69)"
  if ! is_done 6; then
    extra _cues
    mark_done 6
  fi

  step 7 "Скани валідації, паралельно: ${SWEEP[*]}; вибір налаштування меж для 600"
  if ! is_done 7; then
    local runs=() v
    for v in "${SWEEP[@]}"; do runs+=("_bench:$v@val"); done
    parallel sweep "${runs[@]}" || { echo "  прогони на валідації — обов'язкова частина: зупиняю запуск"; false; }
    "$PY" - "$RUN" "${SWEEP[@]}" <<'PYEOF' | tee "$RUN/refine_choice_log.txt"
import csv, statistics as st, sys
from pathlib import Path
run, names = Path(sys.argv[1]), sys.argv[2:]
cands = []
for n in names:
    rs = [r for r in csv.DictReader(open(run / f"bench_{n}_val" / "per_scan.csv"))
          if r.get("boundary_assd_mm") not in ("", None) and r.get("boundary_hd95_mm") not in ("", None)]
    a = st.fmean(float(r["boundary_assd_mm"]) for r in rs)
    h = st.fmean(float(r["boundary_hd95_mm"]) for r in rs)
    m = st.fmean(float(r["miou"]) for r in rs)
    print(f"{n}: ASSD {a:.4f} mm, HD95 {h:.4f} mm, mIoU {m:.4f} ({len(rs)} scans)")
    if n.startswith("ref_"):
        cands.append((a, h, n))
best = min(cands)[2]
(run / "refine_choice.txt").write_text(best + "\n")
print(f"for the 600: {best} (the lowest mean ASSD of the four settings on the validation scans; ties by HD95)")
PYEOF
    mark_done 7
  fi

  step 8 "600 тестових, паралельно: ${FINAL[*]} (refine = $(cat "$RUN/refine_choice.txt")); граничні випадки поруч"
  if ! is_done 8; then
    local runs=() v epid="" erc=0
    if [ "$EDGE" = 1 ] && ! is_done edge; then
      bash "$SELF" _edge pipe >"$RUN/edgerun_pipe.log" 2>&1 &
      epid=$!
    fi
    for v in "${FINAL[@]}"; do runs+=("_bench:$v@test"); done
    parallel final "${runs[@]}" || { echo "  прогони на 600 — обов'язкова частина: зупиняю запуск"; false; }
    if [ -n "$epid" ]; then
      wait "$epid" || erc=$?
      if [ "$erc" = 0 ]; then
        mark_done edge
        tail -n 16 "$RUN/edgerun_pipe.log"
      else
        echo "  граничні випадки не вдалися (код $erc): edgerun_pipe.log, edge_pipe.log"
        echo "edge suite failed (exit $erc)" >>"$RUN/extras_failed.txt"
      fi
    elif [ "$EDGE" != 1 ]; then
      echo "  граничні випадки пропущено (EDGE=0)"
    fi
    mark_done 8
  fi

  step 9 "Порівняння з конвеєром як він є (600 і валідація)"
  if ! is_done 9; then
    local v
    for v in drop merge refine; do
      report "$RUN/compare_${v}_vs_pipe.txt" $DS compare "$RUN/bench_pipe/per_scan.csv" "$RUN/bench_$v/per_scan.csv" \
        --out "$RUN/compare_${v}_vs_pipe.md" --slices "$SL" --baseline-name pipe --candidate-name "$v"
    done
    for v in drop merge ref_l03_b05 ref_l03_b10 ref_l10_b05 ref_l10_b10; do
      report "$RUN/compare_${v}_vs_pipe_val.txt" $DS compare "$RUN/bench_pipe_val/per_scan.csv" \
        "$RUN/bench_${v}_val/per_scan.csv" --out "$RUN/compare_${v}_vs_pipe_val.md" --baseline-name pipe \
        --candidate-name "$v"
    done
    mark_done 9
  fi

  step 10 "Офлайн: записи повторюють конвеєр; правило фрагментів офлайн проти прогону конвеєра"
  if ! is_done 10; then
    extra _offline
    mark_done 10
  fi

  step 11 "Poseidon3D: main_v1 без і з дзеркальною аугментацією; правило щелепи"
  if ! is_done 11; then
    if [ "$POSEIDON" = 1 ]; then
      extra _poseidon
    else
      echo "  пропущено (POSEIDON=0)"
    fi
    mark_done 11
  fi

  step 12 "Архів результатів, sha256 і записи реєстру"
  $DS privacy-scan "$RUN" --out "$RUN/privacy_scan.md" >/dev/null 2>&1 || true
  head -n 3 "$RUN/privacy_scan.md" | tail -n 1 || true
  # audit P1-04: registry entries and sha256 of every model file of the run go into the results archive
  report "$RUN/register_models.txt" $DS register-models "$RUN" --run phase2_run5 --out "$RUN"
  package "$RESULT"
  (cd "$WS" && sha256sum "$(basename "$RESULT")" >"$SUMS")
  mark_done 12
  trap - ERR
  echo
  echo "=================================================================="
  echo "ГОТОВО за $(( ($(date +%s) - t0) / 60 )) хв. Результати: $RESULT"
  for v in drop merge refine; do
    echo "  $v: $(grep -m 1 -E "Not worse failed on|No metric failed its not-worse test" "$RUN/compare_${v}_vs_pipe.md" 2>/dev/null || echo '?')"
  done
  if [ -s "$RUN/extras_failed.txt" ]; then
    echo "Не вдалося (решта результатів є):"; sed 's/^/  /' "$RUN/extras_failed.txt"
  fi
  echo "sha256 (те саме у $(basename "$SUMS")):"
  sed 's/^/  /' "$SUMS"
  echo "1) JupyterLab: права кнопка -> Download на results_phase2_run5.zip і $(basename "$SUMS") (в одну теку)"
  echo "2) на Mac у тій теці: shasum -a 256 -c $(basename "$SUMS")   -> має бути «results_phase2_run5.zip: OK»"
  echo "3) надішліть results_phase2_run5.zip у чат"
  echo "4) лише тоді зупиніть под: після зупинки все на ньому стирається."
  echo "=================================================================="
  rm -f "$PIDF"
}

case "${1:-start}" in
  start) cmd_start ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  restart) cmd_restart ;;
  _pipeline) cmd_pipeline ;;
  _bench) cmd_bench "${2%%@*}" "${2#*@}" ;;
  _edge) cmd_edge ;;
  _cues) cmd_cues ;;
  _offline) cmd_offline ;;
  _poseidon) cmd_poseidon ;;
  *) echo "usage: $0 [start|status|stop|restart]"; exit 2 ;;
esac
