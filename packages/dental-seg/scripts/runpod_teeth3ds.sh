#!/usr/bin/env bash
# Training run on Teeth3DS+ alone - one command, safe to re-run. Teeth3DS+ (public licence
# CC BY-NC-ND 4.0) is used under the permission Udini gave the project owner on 28.10.2026.
# Its model (models/teeth3ds_v1.pt) is the start model of scripts/runpod_main.sh.
#
#   cd /workspace && bash aligner-seg/scripts/runpod_teeth3ds.sh            # start, or re-attach
#   bash aligner-seg/scripts/runpod_teeth3ds.sh status                      # short status
#   bash aligner-seg/scripts/runpod_teeth3ds.sh stop                        # stop (resumable)
#   bash aligner-seg/scripts/runpod_teeth3ds.sh restart                     # new run, data kept
#
# Steps: 1 environment  2 self-tests  3 Teeth3DS+ download from OSF (7 zip parts by their OSF ids,
# md5 checked) and the official split files (OSF, GitHub copy as fallback)  4 import + checks
# 5 preprocessing  6 training (time budget)  7 evaluation on the official test scans  8 results archive.
# Separate folders from the Poseidon3D run: /workspace/teeth3ds-run, /workspace/teeth3ds-data.
#
# Settings (environment variables): BUDGET_MIN=240 (training minutes), FACES=16000,
# MIN_ACCEPT=0.85, EVAL_LIMIT= (test scans to evaluate; empty = all 600), OSF=0 (do not download:
# use the zip parts already put in /workspace/teeth3ds-data/zips), WORKSPACE=/workspace,
# SMOKE=1 (local test on synthetic data; CPU is fine).
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_teeth3ds.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/teeth3ds-run}"
DATA="${DATA_DIR:-$WS/teeth3ds-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
BUDGET_MIN="${BUDGET_MIN:-240}"
FACES="${FACES:-16000}"
MIN_ACCEPT="${MIN_ACCEPT:-0.85}"
EVAL_LIMIT="${EVAL_LIMIT:-}"
OSF="${OSF:-1}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg22_challenge/main/dataset/Teeth3DS_split}"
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
  if ls "$WS"/results_teeth3ds_personal_*.zip >/dev/null 2>&1 && [ -f "$RUN/.done_8" ]; then
    echo "Попередній запуск уже завершено: $(ls -t "$WS"/results_teeth3ds_personal_*.zip | head -1)"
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
    grep -E '^\[(step|epoch|budget|gpu)|^  [0-9.]+%' "$LOG" | tail -n 4 || true
  elif [ -f "$RUN/.done_8" ]; then
    echo "Завершено. Результати: $(ls -t "$WS"/results_teeth3ds_personal_*.zip 2>/dev/null | head -1)"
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
  local out="$WS/results_teeth3ds_personal_$(date +%Y%m%d_%H%M)$1.zip"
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
        if p.suffix == ".pt" and not rel.name.startswith("model"):
            continue
        z.write(p, Path("results_teeth3ds_personal") / rel)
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

fetch_split() {  # official Teeth3DS split files -> $DATA/split (optional: random split otherwise)
  mkdir -p "$DATA/split"
  "$PY" - "$SPLIT_URL" "$DATA/split" <<'PYEOF' || echo "  офіційний розподіл не завантажено: буде випадковий за пацієнтами"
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
print("  split files:", ", ".join(sorted(p.name for p in out.glob("*.txt"))))
PYEOF
}

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0 nw
  t0=$(date +%s)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 24 ] && nw=24
  echo "=================================================================="
  echo "Teeth3DS+ $(date '+%Y-%m-%d %H:%M')  (SMOKE=$SMOKE, бюджет навчання $BUDGET_MIN хв)"
  echo "Ліцензія CC BY-NC-ND 4.0; використання для розробки продукту — за дозволом Udini (28.10.2026)."
  echo "=================================================================="

  step 1 "Середовище"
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
      || { echo "GPU не знайдено: оберіть под з GPU (наприклад RTX A6000)."; false; }
    local avail_kb; avail_kb=$(df -Pk "$WS" | awk 'NR==2{print $4}')
    if [ "$avail_kb" -lt 30000000 ] && [ ! -f "$DATA/raw/.complete" ]; then
      echo "Замало місця в $WS: для Teeth3DS+ потрібно щонайменше 30 ГБ вільного місця (є $((avail_kb / 1000000)) ГБ)."
      echo "Збільшіть Volume Disk пода або звільніть місце."
      false
    fi
  fi

  step 2 "Самоперевірка коду (автотести)"
  if ! is_done 2; then
    OMP_NUM_THREADS="${OMP_NUM_THREADS:-8}" MKL_NUM_THREADS="${MKL_NUM_THREADS:-8}" \
      "$PY" -m pytest -q -m "not slow" -p no:cacheprovider "$CODE/tests" | tail -n 3
    mark_done 2
  fi

  step 3 "Дані Teeth3DS+"
  if ! is_done 3; then
    if [ "$SMOKE" = 1 ]; then
      $AS synth --format teeth3ds-zip --patients 8 --spacing 0.7 --seed 5 --out "$DATA"
    elif [ "$OSF" = 1 ] && [ ! -f "$DATA/zips/.complete" ]; then
      if ! $AS teeth3ds-download --out "$DATA/zips" --split-out "$DATA/split" --node "$OSF_NODE" \
          --max-gb "${OSF_MAX_GB:-30}"; then
        trap - ERR
        echo
        echo "=================================================================="
        echo "Teeth3DS+ не вдалося скачати з OSF повністю. Уже скачане збережено:"
        echo "запустіть ту саму команду ще раз, і завантаження продовжиться."
        echo "Якщо OSF недоступний: завантажте data_part_1.zip ... data_part_7.zip у $DATA/zips (JupyterLab)"
        echo "і запустіть:  OSF=0 bash $SELF"
        echo "=================================================================="
        exit 1
      fi
      touch "$DATA/zips/.complete"
    else
      ls "$DATA"/zips/*.zip >/dev/null 2>&1 || { echo "У $DATA/zips немає zip-частин Teeth3DS+."; false; }
      echo "використовую zip-частини з $DATA/zips: $(ls "$DATA"/zips/*.zip | wc -l) файлів"
    fi
    [ "$SMOKE" = 1 ] || fetch_split
    mark_done 3
  fi

  step 4 "Імпорт Teeth3DS+ і перевірка розмітки"
  if ! is_done 4; then
    rm -rf "$DATA/raw"
    $AS import-teeth3ds --src "$DATA"/zips/*.zip --out "$DATA/raw" --report "$RUN/import" \
      --split-dir "$DATA/split" --workers "$nw" --min-accept "$MIN_ACCEPT"
    touch "$DATA/raw/.complete"
    mark_done 4
  fi

  local faces="$FACES"; [ "$SMOKE" = 1 ] && faces=3000
  step 5 "Підготовка сканів (орієнтація, спрощення до $faces граней)"
  if ! is_done 5; then
    rm -rf "$DATA/processed"
    $AS preprocess --data-root "$DATA/raw" --out "$DATA/processed" --faces "$faces" --workers "$nw"
    mkdir -p "$RUN/preprocess"
    cp "$DATA/processed/index.csv" "$RUN/preprocess/"
    [ -f "$DATA/processed/errors.csv" ] && cp "$DATA/processed/errors.csv" "$RUN/preprocess/"
    mark_done 5
  fi

  step 6 "Навчання MeshSegNet на Teeth3DS+ (бюджет $BUDGET_MIN хв)"
  if ! is_done 6; then
    local extra=()
    if [ "$SMOKE" = 1 ]; then
      extra=("train.epochs=${SMOKE_EPOCHS:-3}" train.batch_size=2 train.amp=none data.target_faces=3000
             features.k_large=64 train.log_every=0 train.warmup_epochs=1)
    fi
    $AS train --config "$CODE/configs/meshsegnet_teeth3ds_personal.yaml" \
      "data.processed_dirs=['$DATA/processed']" "data.split_file=$RUN/import/split.json" \
      "train.out_dir=$RUN/train" "train.num_workers=$nw" "train.time_budget_minutes=$BUDGET_MIN" \
      "train.max_minutes=$((BUDGET_MIN + 60))" "${extra[@]}"
    $AS export-model --checkpoint "$RUN/train/best.pt" --out "$RUN/model_teeth3ds_personal.pt"
    mark_done 6
  fi

  step 7 "Оцінка на тестових сканах (офіційний розподіл)"
  if ! is_done 7; then
    local lim=()
    [ -n "$EVAL_LIMIT" ] && lim=(--limit "$EVAL_LIMIT")
    $AS evaluate --checkpoint "$RUN/model_teeth3ds_personal.pt" --processed "$DATA/processed" \
      --split "$RUN/import/split.json" --subset test --out "$RUN/eval" "${lim[@]}"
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
  echo "1) JupyterLab, панель зліва: права кнопка на файлі results_teeth3ds_personal_... -> Download"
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
