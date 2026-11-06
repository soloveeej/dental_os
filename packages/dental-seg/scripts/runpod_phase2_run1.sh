#!/usr/bin/env bash
# dental-seg Phase 2, pod run 2-1 (approved 5.11.2026, G-34, about 3.5 h on RTX A6000) - one command, safe to re-run.
# Evaluation and feature export only: no training, no clinic data. Teeth3DS+ (CC BY-NC-ND 4.0) is used under
# Udini's permission of 28.10.2026.
#
#   cd /workspace && bash dental-seg/scripts/runpod_phase2_run1.sh          # start, or re-attach
#   bash dental-seg/scripts/runpod_phase2_run1.sh status | stop | restart
#   SMOKE=1 bash scripts/runpod_phase2_run1.sh _pipeline                    # local test on synthetic data (CPU)
#
# Steps: 1 environment  2 self-tests  3 Teeth3DS+ data + official split (the zips of an earlier run are reused)
# 4 import (reused when the Phase 1 gate's import is on the volume)  5 scan lists  6 leakage index and assertion
# 7 CONV-04: jaw features from the ground truth of the 1165 accepted training scans and of the 600 test scans
# 8 CONV-04: teeth3ds_v1 on all 600 official test scans (bench; jaw features of its predictions)
# 9 CONV-04: the jaw check fitted on the training features and evaluated on the test features (CPU, seconds)
# 10 CONV-05: frame numbers and renders of the 99 listed frame failures (docs/phase2/conv05_scans.csv)
# 11 K-26: the seed-43 and seed-44 replicates scored on the 600 and their margins proposed there, only when their
#    checkpoints are still on the volume (SEED_CKPTS="43=/path 44=/path" to name them)  12 results archive.
# A step that is done is skipped on a re-run.
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_phase2_run1.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/phase2-run1}"
GATE="${GATE_RUN:-$WS/phase1-gate-run}"     # the Phase 1 gate's run folder, when this is its volume
DATA="${DATA_DIR:-$WS/teeth3ds-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
OSF="${OSF:-1}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg_MICCAI_Challenges/main/dataset/Teeth3DS_split}"
SEED_CKPTS="${SEED_CKPTS:-}"
ALLOW=(--allow-patient-overlap "official Teeth3DS+ split is per scan (D-34)"
       --allow-content-duplicates "official Teeth3DS+ split holds the same scan under two IDs (G-25)")
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
DS="$PY -m dentalseg.cli"
CKPT="$CODE/models/teeth3ds_v1.pt"
RESULT="$WS/results_phase2_run1.zip"
mkdir -p "$RUN" "$DATA"

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null || return 1
  grep -qa "runpod_phase2_run1.sh" "/proc/$pid/cmdline" 2>/dev/null && grep -qa "_pipeline" "/proc/$pid/cmdline" \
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
    echo "Запуск 2-1 уже завершено: $RESULT"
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
    grep -E '^\[(step|[0-9]+/[0-9]+)' "$LOG" | tail -n 3 || true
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
  cat "$out"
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
        z.write(p, Path("results_phase2_run1") / rel)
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

seed_ckpt() {  # the checkpoint of replicate seed $1: SEED_CKPTS first, then the gate run folders on this volume
  local s="$1" kv p
  for kv in $SEED_CKPTS; do
    [ "${kv%%=*}" = "$s" ] && [ -f "${kv#*=}" ] && { echo "${kv#*=}"; return 0; }
  done
  for p in "$GATE/model_seed$s.pt" "$GATE".prev*/model_seed"$s".pt; do
    [ -f "$p" ] && { echo "$p"; return 0; }
  done
  return 1
}

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0 nw dev k26_note=""
  t0=$(date +%s)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 24 ] && nw=24
  dev=cuda; [ "$SMOKE" = 1 ] && dev=cpu
  echo "=================================================================="
  echo "dental-seg Phase 2, run 2-1 (SMOKE=$SMOKE)"
  echo "Teeth3DS+: CC BY-NC-ND 4.0; використання — за дозволом Udini (28.10.2026). Даних клініки тут немає."
  echo "=================================================================="

  step 1 "Середовище"
  if ! "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib" 2>/dev/null; then
    "$PY" -m pip install -q -e "$CODE[dev]" 2>&1 | grep -v -i warning || true
    "$PY" -c "import dentalseg" 2>/dev/null || "$PY" -m pip install -q --break-system-packages -e "$CODE[dev]"
    "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib"
  fi
  {
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
    "$PY" -c "import sys, torch, dentalseg; print('python', sys.version.split()[0], '| torch', torch.__version__, '| cuda', torch.cuda.is_available(), '| dental-seg', dentalseg.__version__)"
    echo "cpus $(nproc) | workers $nw"
    sha256sum "$CKPT" 2>/dev/null || true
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
    echo "$code_now" >"$RUN/.done_2"
  fi

  step 3 "Дані Teeth3DS+"
  if ! is_done 3; then
    if [ "$SMOKE" = 1 ]; then
      [ -f "$DATA/.synth" ] || { $AS synth --format teeth3ds-zip --patients 16 --spacing 0.7 --seed 5 --out "$DATA"; touch "$DATA/.synth"; }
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

  step 4 "Імпорт Teeth3DS+ (як у навчанні teeth3ds_v1)"
  if ! is_done 4; then
    if [ -f "$DATA/raw/.complete" ] && [ -f "$GATE/import/split.json" ]; then
      echo "  імпорт гейту фази 1 уже на томі: використовую його ($GATE/import)"
      mkdir -p "$RUN/import"
      cp "$GATE/import/split.json" "$GATE/import/excluded.csv" "$GATE/import/import_summary.json" "$RUN/import/" 2>/dev/null \
        || cp "$GATE/import/split.json" "$RUN/import/"
    else
      rm -rf "$DATA/raw"
      $AS import-teeth3ds --src "$DATA"/zips/*.zip --out "$DATA/raw" --report "$RUN/import" \
        --split-dir "$DATA/split" --workers "$nw" --min-accept 0.85 --val-by scan
      touch "$DATA/raw/.complete"
    fi
    mark_done 4
  fi

  step 5 "Списки сканів"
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
    mark_done 5
  fi

  step 6 "Перевірка витоку і індекс відбитків (NFR-02)"
  if ! is_done 6; then
    mkdir -p "$RUN/leakage"
    [ -f "$RUN/leakage/index.csv" ] || [ ! -f "$GATE/leakage/index.csv" ] || cp "$GATE/leakage/index.csv" "$RUN/leakage/index.csv"
    "$PY" - "$RUN/import/split.json" "$RUN/leakage" <<'PYEOF'
import json, sys
from pathlib import Path
imp, out = json.load(open(sys.argv[1])), Path(sys.argv[2])
json.dump({"train": imp["train"] + imp["val"], "test": imp["test"]}, open(out / "eval_split.json", "w"))
PYEOF
    $DS check-leakage --split "$RUN/leakage/eval_split.json" --subsets train,test --data-root "$DATA/raw" \
      --index "$RUN/leakage/index.csv" "${ALLOW[@]}" | tee "$RUN/leakage/eval_split.txt"
    mark_done 6
  fi

  step 7 "CONV-04: ознаки щелепи з еталонної розмітки (навчальні 1165 і тестові 600)"
  mkdir -p "$RUN/jaw"
  if ! is_done 7; then
    report "$RUN/jaw/features_train_gt.txt" $DS jaw-features --list "$RUN/lists/accepted_train.txt" --checkpoint "$CKPT" \
      --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --workers "$nw" --out "$RUN/jaw/features_train_gt.csv"
    report "$RUN/jaw/features_test_gt.txt" $DS jaw-features --list "$RUN/lists/official_test.txt" --checkpoint "$CKPT" \
      --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --workers "$nw" --out "$RUN/jaw/features_test_gt.csv"
    mark_done 7
  fi

  step 8 "CONV-04: teeth3ds_v1 на всіх 600 офіційних тестових сканах (ознаки прогнозів)"
  if ! is_done 8; then
    $DS bench --checkpoint "$CKPT" --device "$dev" --list "$RUN/lists/official_test.txt" \
      --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --out "$RUN/bench_test_all" \
      --train-split "$RUN/import/split.json" "${ALLOW[@]}" \
      --leakage-index "$RUN/leakage/index.csv" | tail -n 25
    mark_done 8
  fi

  step 9 "CONV-04: перевірка щелепи — навчання на навчальних ознаках, оцінка на тестових"
  if ! is_done 9; then
    # fitted twice: on every accepted training scan, and without the listed frame failures (CONV-05), whose
    # features come from a wrong frame; the thresholds come from the training part only (docs/phase2/conv04.md)
    local fit_rc=0
    # the dataset manifest every fitted model carries (rule 8; docs/licenses.md)
    local note="Teeth3DS+ (CC BY-NC-ND 4.0; Udini permission for product development, user's statement of 28.10.2026, letter to be filed before any release): ground-truth features of the accepted scans of the official training part"
    $DS jaw-fit "$RUN/jaw/features_train_gt.csv" --licence-note "$note" --out "$RUN/jaw/jaw_model_all.json" 2>&1 \
      | tee "$RUN/jaw/fit_all.txt" || fit_rc=$?
    $DS jaw-fit "$RUN/jaw/features_train_gt.csv" --exclude "$CODE/docs/phase2/conv05_scans.csv" --licence-note "$note" \
      --out "$RUN/jaw/jaw_model_noframefail.json" 2>&1 | tee "$RUN/jaw/fit_noframefail.txt" || fit_rc=$?
    if [ "$fit_rc" = 0 ]; then
      local m f
      for m in all noframefail; do
        for f in test_gt:"$RUN/jaw/features_test_gt.csv" test_pred:"$RUN/bench_test_all/jaw_features.csv"; do
          report "$RUN/jaw/eval_${m}_${f%%:*}.txt" $DS jaw-eval --model "$RUN/jaw/jaw_model_$m.json" \
            --features "${f#*:}" --out "$RUN/jaw/eval_${m}_${f%%:*}"
        done
      done
    else
      echo "  перевірку щелепи не навчено (замало сканів?): див. jaw/fit_*.txt"
    fi
    mark_done 9
  fi

  step 10 "CONV-05: рамка й рендери 99 сканів зі списку"
  if ! is_done 10; then
    local c05="$CODE/docs/phase2/conv05_scans.csv"
    if [ "$SMOKE" = 1 ]; then          # the listed Teeth3DS+ scans are not in the synthetic data: three test scans
      { echo "name,reasons"; head -n 3 "$RUN/lists/official_test.txt" | sed 's/$/,smoke test/'; } >"$RUN/conv05_smoke.csv"
      c05="$RUN/conv05_smoke.csv"
    fi
    report "$RUN/conv05.txt" $DS frame-diagnostics --list "$c05" --data-root "$DATA/raw" \
      --zips "$DATA"/zips/*.zip --workers "$nw" --out "$RUN/conv05"
    mark_done 10
  fi

  step 11 "K-26: моделі seed 43 і 44 на 600 сканах і межі T-20 там"
  if ! is_done 11; then
    local s ck props=() found=0
    for s in 43 44; do
      if ! ck="$(seed_ckpt "$s")"; then
        echo "  seed $s: чекпоінта на томі немає"
        continue
      fi
      found=$((found + 1))
      echo "  seed $s: $ck"
      sha256sum "$ck" | tee -a "$RUN/env.txt"
      if [ ! -f "$RUN/bench_test_all_seed$s/summary.json" ]; then
        $DS bench --checkpoint "$ck" --device "$dev" --list "$RUN/lists/official_test.txt" \
          --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --out "$RUN/bench_test_all_seed$s" \
          --train-split "$RUN/import/split.json" "${ALLOW[@]}" \
          --leakage-index "$RUN/leakage/index.csv" | tail -n 8
      fi
      local chk=() d
      for d in "$GATE" "$GATE".prev*; do
        [ -f "$d/replicate_check_seed$s.json" ] && { chk=(--replicate-check "$d/replicate_check_seed$s.json"); break; }
      done
      $DS calibrate-margins "$RUN/bench_test_all/per_scan.csv" "$RUN/bench_test_all_seed$s/per_scan.csv" "${chk[@]}" \
        --env1 "$RUN/bench_test_all/summary.json" --env2 "$RUN/bench_test_all_seed$s/summary.json" \
        --out "$RUN/margins_proposal_600_seed$s.json" | tee "$RUN/margins_proposal_600_seed$s.txt"
      props+=("$RUN/margins_proposal_600_seed$s.json")
    done
    if [ "${#props[@]}" -ge 2 ]; then
      report "$RUN/margins_600.txt" $DS combine-margins "${props[@]}" --out "$RUN/margins_600.json"
    fi
    "$PY" - "$RUN" <<'PYEOF'
import json, sys
from pathlib import Path
from dentalseg.compare import T20_MARGINS
run = Path(sys.argv[1])
props = sorted(run.glob("margins_proposal_600_seed*.json"))
lines = []
for p in props:
    d = json.loads(p.read_text())
    for m, v in d.items():
        if m.startswith("_"):
            continue
        new, old = v.get("proposed_margin"), T20_MARGINS.get(m)
        flag = "" if new is None or old is None or new <= old else "  <-- above the approved T-20 margin"
        lines.append(f"{p.stem}: {m}: on the 600 {new} (approved T-20 {old}){flag}")
(run / "k26_summary.txt").write_text("\n".join(lines) + ("\n" if lines else "no seed checkpoint on this volume\n"))
print("\n".join(lines) if lines else "K-26: no seed checkpoint on this volume")
PYEOF
    [ "$found" = 0 ] && k26_note="K-26 не виконано: чекпоінтів seed 43/44 на цьому томі немає (SEED_CKPTS=\"43=/шлях 44=/шлях\" — якщо вони деінде)."
    mark_done 11
  fi

  step 12 "Архів результатів"
  package "$RESULT"
  mark_done 12
  trap - ERR
  echo
  echo "=================================================================="
  echo "ГОТОВО за $(( ($(date +%s) - t0) / 60 )) хв. Результати: $RESULT"
  local e
  for e in all noframefail; do       # the jaw check on teeth3ds_v1's predictions, the model fitted on all / without frame failures
    [ -f "$RUN/jaw/eval_${e}_test_pred.txt" ] && grep -h -E "^[0-9]+ scans.*Correct names" "$RUN/jaw/eval_${e}_test_pred.txt" \
      | sed "s/^/CONV-04 (прогнози; модель $e): /" || true
  done
  grep -h -E "^Jaw check v1" "$RUN/bench_test_all/summary.md" 2>/dev/null | sed 's/^/CONV-04 у пайплайні: /' || true
  grep -h -E "^Tooth detection" "$RUN/bench_test_all/summary.md" 2>/dev/null | sed 's/^/T-06: /' || true
  tail -n 1 "$RUN/conv05.txt" 2>/dev/null | sed 's/^/CONV-05: /' || true
  [ -z "$k26_note" ] || echo "$k26_note"
  echo "1) JupyterLab: права кнопка на results_phase2_run1.zip -> Download  2) надішліть його в чат  3) зупиніть под."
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
