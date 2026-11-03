#!/usr/bin/env bash
# First training run on a RunPod GPU pod - one command, safe to re-run.
#
#   cd /workspace && bash aligner-seg/scripts/runpod_first_run.sh          # start, or re-attach
#   bash aligner-seg/scripts/runpod_first_run.sh status                    # short status
#   bash aligner-seg/scripts/runpod_first_run.sh stop                      # stop (resumable)
#   bash aligner-seg/scripts/runpod_first_run.sh restart                   # new run with new code;
#        the downloaded dataset is kept, the previous run folder is moved aside (aligner-run.prev-*)
#
# The run continues in the background when the browser or terminal is closed. Steps that are
# done are skipped on a re-run, and training resumes from its last checkpoint.
#   1 environment  2 self-tests  3 Poseidon3D download (1 GB, md5 checked)  4 import + checks
#   5 preprocessing  6 training (time budget)  7 evaluation  8 results archive
#
# Settings (environment variables): BUDGET_MIN=70 (training minutes), FACES=16000,
# MIN_ACCEPT=0.8 (stop after the import if fewer scans pass its checks),
# WORKSPACE=/workspace, SMOKE=1 (local test on synthetic data; CPU is fine).
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_first_run.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/aligner-run}"
DATA="${DATA_DIR:-$WS/aligner-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
BUDGET_MIN="${BUDGET_MIN:-70}"
FACES="${FACES:-16000}"
MIN_ACCEPT="${MIN_ACCEPT:-0.8}"
ZIP_URL="${ZIP_URL:-https://zenodo.org/records/15608906/files/poseidon3d.zip?download=1}"
ZIP_URL2="${ZIP_URL2:-https://zenodo.org/api/records/15608906/files/poseidon3d.zip/content}"
ZIP_MD5="${ZIP_MD5:-44904dbb8d55ba6b48380eeca89933d6}"
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
mkdir -p "$RUN" "$DATA"

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null && echo "$pid"
}

show_log() {
  local pid="$1"
  echo "--- журнал запуску (Ctrl+C закриває лише перегляд, навчання продовжиться) ---"
  tail -n 40 --pid="$pid" -f "$LOG" || true
}

cmd_start() {
  if pid="$(running_pid)"; then
    echo "Запуск уже йде (процес $pid). Показую журнал."
    show_log "$pid"
    return
  fi
  if ls "$WS"/results_aligner_seg_*.zip >/dev/null 2>&1 && [ -f "$RUN/.done_8" ]; then
    echo "Попередній запуск уже завершено: $(ls -t "$WS"/results_aligner_seg_*.zip | head -1)"
    echo "Щоб почати знову (дані збережуться): bash $SELF restart"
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
    grep -E '^\[(step|epoch|budget|gpu)' "$LOG" | tail -n 4 || true
  elif [ -f "$RUN/.done_8" ]; then
    echo "Завершено. Результати: $(ls -t "$WS"/results_aligner_seg_*.zip 2>/dev/null | head -1)"
  else
    echo "Не запущено. Останні рядки журналу:"
    tail -n 8 "$LOG" 2>/dev/null || echo "(журналу ще немає)"
  fi
}

cmd_stop() {
  if pid="$(running_pid)"; then
    kill -TERM -- "-$(ps -o pgid= "$pid" | tr -d ' ')" 2>/dev/null || kill -TERM "$pid"
    echo "Зупинено. Повторний запуск продовжить з останнього чекпоінта."
  else
    echo "Нічого не запущено."
  fi
}

cmd_restart() {  # new run from step 1 with the current code; the downloaded dataset is kept
  if pid="$(running_pid)"; then
    cmd_stop
    for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  fi
  if [ -d "$RUN" ]; then
    local old="$RUN.prev-$(date +%Y%m%d_%H%M%S)"
    mv "$RUN" "$old"
    echo "Попередній запуск перенесено в $old"
  fi
  mkdir -p "$RUN"
  cmd_start
}

# ------------------------------------------------------------------ pipeline (background)

step() { echo "$1" >"$RUN/.current_step"; echo; echo "[step $1] $2   ($(date '+%H:%M:%S'))"; }
is_done() { [ -f "$RUN/.done_$1" ]; }
mark_done() { touch "$RUN/.done_$1"; }

package() {  # $1 = suffix ("" or "_FAILED")
  local out="$WS/results_aligner_seg_$(date +%Y%m%d_%H%M)$1.zip"
  "$PY" - "$RUN" "$out" <<'PYEOF'
import sys, zipfile
from pathlib import Path
run, out = Path(sys.argv[1]), Path(sys.argv[2])
skip_dirs = {"predictions", "__pycache__"}
skip_names = {"last.pt", "best.pt", "run.pid"}
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(run.rglob("*")):
        rel = p.relative_to(run)
        if p.is_dir() or rel.name in skip_names or rel.name.startswith(".") or skip_dirs & set(rel.parts):
            continue
        if p.suffix == ".pt" and rel.name != "model.pt":
            continue
        z.write(p, Path("results") / rel)
print(f"{out} ({out.stat().st_size / 1e6:.1f} MB)")
PYEOF
}

on_error() {
  local line="$1"
  trap - ERR
  echo
  echo "=================================================================="
  echo "ПОМИЛКА на кроці $(cat "$RUN/.current_step" 2>/dev/null || echo '?') (рядок $line скрипта)."
  echo -n "Звіт для діагностики: "
  package "_FAILED" || true
  echo "Завантажте цей файл (JupyterLab: права кнопка -> Download) і надішліть у чат."
  echo "Под можна зупинити: виправлений запуск продовжить з того ж місця."
  echo "=================================================================="
  exit 1
}

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0 nw
  t0=$(date +%s)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 12 ] && nw=12
  echo "=================================================================="
  echo "aligner-seg: перший запуск $(date '+%Y-%m-%d %H:%M')  (SMOKE=$SMOKE, бюджет навчання $BUDGET_MIN хв)"
  echo "=================================================================="

  step 1 "Середовище"
  # checked on every run: a pod restart wipes the container disk where packages live
  if ! "$PY" -c "import alignerseg, torch, scipy, trimesh, fast_simplification, pytest" 2>/dev/null; then
    "$PY" -m pip install -q -e "$CODE[dev]" 2>&1 | grep -v -i "warning" || true
    "$PY" -c "import alignerseg" 2>/dev/null \
      || "$PY" -m pip install -q --break-system-packages -e "$CODE[dev]"
    "$PY" -c "import alignerseg, torch, scipy, trimesh, fast_simplification, pytest"
  fi
  {
    date
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
    "$PY" -c "import sys, torch; print('python', sys.version.split()[0], '| torch', torch.__version__, '| cuda', torch.cuda.is_available(), '| gpu', torch.cuda.get_device_name(0) if torch.cuda.is_available() else '-')"
    echo "cpus $(nproc) | workers $nw"
    free -g | head -2
    df -h "$WS" | tail -1
  } | tee "$RUN/env.txt"
  if [ "$SMOKE" != 1 ]; then
    "$PY" -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" \
      || { echo "GPU не знайдено: оберіть под з GPU (наприклад RTX 4090)."; false; }
  fi
  local avail_kb; avail_kb=$(df -Pk "$WS" | awk 'NR==2{print $4}')
  if [ "$avail_kb" -lt 6000000 ]; then
    echo "Замало місця в $WS: потрібно щонайменше 6 ГБ (є $((avail_kb / 1000000)) ГБ). Збільшіть Volume Disk."
    false
  fi

  step 2 "Самоперевірка коду (автотести)"
  if ! is_done 2; then
    OMP_NUM_THREADS="${OMP_NUM_THREADS:-8}" MKL_NUM_THREADS="${MKL_NUM_THREADS:-8}" \
      "$PY" -m pytest -q -m "not slow" -p no:cacheprovider "$CODE/tests" | tail -n 3
    mark_done 2
  fi

  step 3 "Дані Poseidon3D"
  if ! is_done 3; then
    if [ "$SMOKE" = 1 ]; then
      $AS synth --format poseidon3d --encoding "${SMOKE_ENCODING:-arch-int16}" --patients 14 \
        --spacing 0.7 --seed 5 --out "$DATA/poseidon3d.zip"
    else
      # parallel chunks, resumable across runs, checksum-verified; a finished file is reused
      if ! $AS download --url "$ZIP_URL" --url "$ZIP_URL2" --out "$DATA/poseidon3d.zip" \
          --md5 "$ZIP_MD5" --workers 6 --deadline-min 120; then
        trap - ERR
        echo
        echo "=================================================================="
        echo "Датасет не встиг завантажитися: сервер Zenodo зараз відповідає повільно."
        echo "Уже скачане збережено. Запустіть ту саму команду ще раз, і завантаження"
        echo "продовжиться з того ж місця:"
        echo "  bash $SELF"
        echo "=================================================================="
        exit 1
      fi
    fi
    mark_done 3
  fi

  step 4 "Імпорт Poseidon3D і перевірка розмітки"
  if ! is_done 4; then
    rm -rf "$DATA/raw_poseidon3d"
    $AS import-poseidon3d --src "$DATA/poseidon3d.zip" --out "$DATA/raw_poseidon3d" \
      --report "$RUN/import" --workers "$nw" --min-accept "$MIN_ACCEPT"
    mark_done 4
  fi

  local faces="$FACES"; [ "$SMOKE" = 1 ] && faces=3000
  step 5 "Підготовка сканів (орієнтація, спрощення до $faces граней)"
  if ! is_done 5; then
    rm -rf "$DATA/processed_poseidon3d"
    $AS preprocess --data-root "$DATA/raw_poseidon3d" --out "$DATA/processed_poseidon3d" \
      --faces "$faces" --workers "$nw"
    mkdir -p "$RUN/preprocess"
    cp "$DATA/processed_poseidon3d/index.csv" "$RUN/preprocess/"
    [ -f "$DATA/processed_poseidon3d/errors.csv" ] && cp "$DATA/processed_poseidon3d/errors.csv" "$RUN/preprocess/"
    mark_done 5
  fi

  step 6 "Навчання MeshSegNet (бюджет $BUDGET_MIN хв)"
  if ! is_done 6; then
    local extra=()
    if [ "$SMOKE" = 1 ]; then
      extra=("train.epochs=${SMOKE_EPOCHS:-4}" train.batch_size=2 train.amp=none data.target_faces=3000
             features.k_large=64 train.log_every=0 train.warmup_epochs=1)
    fi
    $AS train --config "$CODE/configs/meshsegnet_pretrain.yaml" \
      "data.processed_dirs=['$DATA/processed_poseidon3d']" "data.split_file=$RUN/import/split.json" \
      "train.out_dir=$RUN/train" "train.num_workers=$nw" "train.time_budget_minutes=$BUDGET_MIN" \
      "train.max_minutes=$((BUDGET_MIN + 30))" "${extra[@]}"
    $AS export-model --checkpoint "$RUN/train/best.pt" --out "$RUN/model.pt"
    mark_done 6
  fi

  step 7 "Оцінка на тестових сканах"
  if ! is_done 7; then
    $AS evaluate --checkpoint "$RUN/model.pt" --processed "$DATA/processed_poseidon3d" \
      --split "$RUN/import/split.json" --subset test --out "$RUN/eval"
    mark_done 7
  fi

  step 8 "Архів результатів"
  local result
  result="$(package "")"
  mark_done 8
  trap - ERR
  local mins=$(( ($(date +%s) - t0) / 60 ))
  echo
  echo "=================================================================="
  echo "ГОТОВО за $mins хв. Результати: $result"
  grep -E "^\| mIoU|^\| Tooth identification|^\| Tooth/gingiva" "$RUN/eval/summary.md" 2>/dev/null || true
  echo
  echo "1) JupyterLab, панель зліва: права кнопка на файлі results_aligner_seg_... -> Download"
  echo "2) Надішліть цей файл у чат."
  echo "3) Зупиніть под (Pods -> Stop), щоб він не тарифікувався."
  echo "=================================================================="
}

case "${1:-start}" in
  start) cmd_start ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  restart) cmd_restart ;;
  _pipeline) cmd_pipeline ;;
  *) echo "usage: $0 [start|status|stop|restart]"; exit 2 ;;
esac
