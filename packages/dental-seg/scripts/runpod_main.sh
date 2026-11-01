#!/usr/bin/env bash
# Main model on a RunPod GPU pod: Teeth3DS+ (intraoral scans) + Poseidon3D (printed models with a
# base), fine-tuned from the Teeth3DS+ model in models/teeth3ds_v1.pt. One command, safe to re-run.
# Teeth3DS+ is used under the permission Udini gave the project owner on 28.10.2026.
#
#   cd /workspace && bash aligner-seg/scripts/runpod_main.sh                # start, or re-attach
#   bash aligner-seg/scripts/runpod_main.sh status                          # short status
#   bash aligner-seg/scripts/runpod_main.sh stop                            # stop (resumable)
#   bash aligner-seg/scripts/runpod_main.sh restart                         # new run, data kept
#
# Steps: 1 environment  2 self-tests  3 Teeth3DS+ data (reused from /workspace/teeth3ds-data if a
# previous run left it, else downloaded from OSF, imported and prepared)  4 Poseidon3D data
# (Zenodo, md5 checked, imported and prepared)  5 merged split (Poseidon3D training scans x3)
# 6 fine-tuning (time budget)  7 evaluation on both test sets, with and without the renumbering
# step  8 results archive.
#
# Settings (environment variables): BUDGET_MIN=150 (training minutes), P3_REPEAT=3,
# EVAL_LIMIT= (Teeth3DS+ test scans to evaluate; empty = all), INIT_MODEL= (start model; default
# models/teeth3ds_v1.pt from the code archive), WORKSPACE=/workspace, SMOKE=1 (local test on
# synthetic data; CPU is fine).
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_main.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/main-run}"
T3="${T3_DATA:-$WS/teeth3ds-data}"
P3="${P3_DATA:-$WS/poseidon-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
BUDGET_MIN="${BUDGET_MIN:-150}"
FACES="${FACES:-16000}"
P3_REPEAT="${P3_REPEAT:-3}"
EVAL_LIMIT="${EVAL_LIMIT:-}"
INIT_MODEL="${INIT_MODEL:-$CODE/models/teeth3ds_v1.pt}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg22_challenge/main/dataset/Teeth3DS_split}"
ZIP_URL="${ZIP_URL:-https://zenodo.org/records/15608906/files/poseidon3d.zip?download=1}"
ZIP_URL2="${ZIP_URL2:-https://zenodo.org/api/records/15608906/files/poseidon3d.zip/content}"
ZIP_MD5="${ZIP_MD5:-44904dbb8d55ba6b48380eeca89933d6}"
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
mkdir -p "$RUN" "$T3" "$P3"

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
  if ls "$WS"/results_main_*.zip >/dev/null 2>&1 && [ -f "$RUN/.done_8" ]; then
    echo "Попередній запуск уже завершено: $(ls -t "$WS"/results_main_*.zip | head -1)"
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
    echo "Завершено. Результати: $(ls -t "$WS"/results_main_*.zip 2>/dev/null | head -1)"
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
  local out="$WS/results_main_$(date +%Y%m%d_%H%M)$1.zip"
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
        z.write(p, Path("results_main") / rel)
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

fetch_split_github() {  # fills in official Teeth3DS split files that OSF did not give
  mkdir -p "$T3/split"
  "$PY" - "$SPLIT_URL" "$T3/split" <<'PYEOF' || echo "  офіційний розподіл не завантажено: буде випадковий за пацієнтами"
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
  local t0 nw faces
  t0=$(date +%s)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 24 ] && nw=24
  faces="$FACES"; [ "$SMOKE" = 1 ] && faces=3000
  echo "=================================================================="
  echo "aligner-seg: основна модель $(date '+%Y-%m-%d %H:%M')  (SMOKE=$SMOKE, бюджет навчання $BUDGET_MIN хв)"
  echo "Teeth3DS+ + Poseidon3D, донавчання з $(basename "$INIT_MODEL")"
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
    if [ "$avail_kb" -lt 35000000 ] && [ ! -f "$T3/processed/index.csv" ]; then
      echo "Замало місця в $WS: для даних потрібно щонайменше 35 ГБ вільного місця (є $((avail_kb / 1000000)) ГБ)."
      echo "Збільшіть диск пода або звільніть місце."
      false
    fi
    if [ ! -f "$INIT_MODEL" ]; then
      echo "Немає стартової моделі $INIT_MODEL."
      echo "Завантажте model_teeth3ds_personal.pt з архіву результатів у /workspace і запустіть:"
      echo "  INIT_MODEL=/workspace/model_teeth3ds_personal.pt bash $SELF"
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
    local old_split="$WS/teeth3ds-run/import/split.json"
    mkdir -p "$RUN/import_teeth3ds"
    if [ -f "$T3/processed/index.csv" ] && [ -f "$old_split" ]; then
      echo "використовую підготовлені скани з $T3/processed і розподіл з попереднього запуску"
      cp "$old_split" "$RUN/import_teeth3ds/split.json"
      cp "$WS/teeth3ds-run/import/import_summary.json" "$RUN/import_teeth3ds/" 2>/dev/null || true
    else
      if [ "$SMOKE" = 1 ]; then
        $AS synth --format teeth3ds-zip --patients 8 --spacing 0.7 --seed 5 --out "$T3"
      elif [ ! -f "$T3/zips/.complete" ]; then
        if ! $AS teeth3ds-download --out "$T3/zips" --split-out "$T3/split" --node "$OSF_NODE" \
            --max-gb 30; then
          trap - ERR
          echo
          echo "=================================================================="
          echo "Teeth3DS+ не вдалося скачати з OSF повністю. Уже скачане збережено:"
          echo "запустіть ту саму команду ще раз, і завантаження продовжиться."
          echo "=================================================================="
          exit 1
        fi
        touch "$T3/zips/.complete"
      fi
      [ "$SMOKE" = 1 ] || fetch_split_github
      rm -rf "$T3/raw"
      $AS import-teeth3ds --src "$T3"/zips/*.zip --out "$T3/raw" --report "$RUN/import_teeth3ds" \
        --split-dir "$T3/split" --workers "$nw" --min-accept 0.85
      rm -rf "$T3/processed"
      $AS preprocess --data-root "$T3/raw" --out "$T3/processed" --faces "$faces" --workers "$nw"
    fi
    mark_done 3
  fi

  step 4 "Дані Poseidon3D (гіпсові моделі з цоколем)"
  if ! is_done 4; then
    if [ "$SMOKE" = 1 ]; then
      $AS synth --format poseidon3d --encoding arch-int16 --patients 14 --spacing 0.7 --seed 6 \
        --out "$P3/poseidon3d.zip"
    elif ! $AS download --url "$ZIP_URL" --url "$ZIP_URL2" --out "$P3/poseidon3d.zip" \
        --md5 "$ZIP_MD5" --workers 6 --deadline-min 120; then
      trap - ERR
      echo
      echo "=================================================================="
      echo "Poseidon3D не встиг завантажитися: сервер Zenodo зараз відповідає повільно."
      echo "Уже скачане збережено. Запустіть ту саму команду ще раз:  bash $SELF"
      echo "=================================================================="
      exit 1
    fi
    rm -rf "$P3/raw"
    $AS import-poseidon3d --src "$P3/poseidon3d.zip" --out "$P3/raw" --report "$RUN/import_poseidon3d" \
      --workers "$nw" --min-accept 0.8
    rm -rf "$P3/processed"
    $AS preprocess --data-root "$P3/raw" --out "$P3/processed" --faces "$faces" --workers "$nw"
    mark_done 4
  fi

  step 5 "Спільний розподіл (Poseidon3D у навчанні x$P3_REPEAT)"
  if ! is_done 5; then
    $AS merge-splits --split "$RUN/import_teeth3ds/split.json" \
      --split "$RUN/import_poseidon3d/split.json:$P3_REPEAT" --out "$RUN/split.json"
    mark_done 5
  fi

  step 6 "Донавчання MeshSegNet (бюджет $BUDGET_MIN хв)"
  if ! is_done 6; then
    local extra=()
    if [ "$SMOKE" = 1 ]; then
      extra=("train.epochs=${SMOKE_EPOCHS:-3}" train.batch_size=2 train.amp=none data.target_faces=3000
             features.k_large=64 train.log_every=0 train.warmup_epochs=1 "train.init_checkpoint=null")
    else
      extra=("train.init_checkpoint=$INIT_MODEL")
    fi
    $AS train --config "$CODE/configs/meshsegnet_main.yaml" \
      "data.processed_dirs=['$T3/processed','$P3/processed']" "data.split_file=$RUN/split.json" \
      "train.out_dir=$RUN/train" "train.num_workers=$nw" "train.time_budget_minutes=$BUDGET_MIN" \
      "train.max_minutes=$((BUDGET_MIN + 60))" "${extra[@]}"
    $AS export-model --checkpoint "$RUN/train/best.pt" --out "$RUN/model.pt"
    mark_done 6
  fi

  step 7 "Оцінка: тест Teeth3DS+ і тест Poseidon3D (з перенумерацією і без)"
  if ! is_done 7; then
    local lim=()
    [ -n "$EVAL_LIMIT" ] && lim=(--limit "$EVAL_LIMIT")
    $AS evaluate --checkpoint "$RUN/model.pt" --processed "$P3/processed" \
      --split "$RUN/split.json" --subset test --out "$RUN/eval_poseidon3d"
    $AS evaluate --checkpoint "$RUN/model.pt" --processed "$T3/processed" \
      --split "$RUN/split.json" --subset test --out "$RUN/eval_teeth3ds" "${lim[@]}"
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
  for e in eval_teeth3ds eval_poseidon3d; do
    echo "$e:"
    grep -E "^\| mIoU|^\| Tooth identification|^Renumbering" "$RUN/$e/summary.md" 2>/dev/null || true
  done
  echo
  echo "1) JupyterLab, панель зліва: права кнопка на файлі results_main_... -> Download"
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
