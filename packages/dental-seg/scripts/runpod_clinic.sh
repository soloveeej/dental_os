#!/usr/bin/env bash
# The clinic's own scans on a RunPod GPU pod. Only anonymised scans come here (alignerseg anonymize
# runs in the clinic); the ID table never leaves the clinic. One command, safe to re-run.
#
# Fine-tuning on the technician's labels:
#   cd /workspace && bash aligner-seg/scripts/runpod_clinic.sh              # start, or re-attach
#   bash aligner-seg/scripts/runpod_clinic.sh status | stop | restart
#   input: /workspace/clinic_labeled*.zip   (alignerseg collect ... --zip: scans, labels,
#          test_patients.txt)
#   steps: 1 environment  2 self-tests  3 Teeth3DS+ data (reused from an earlier run, else downloaded
#   from OSF, imported and prepared)  4 clinic data (unzip; labels nobody reviewed are skipped; the
#   clinic test patients from 'select' form the test)  5 merged split (clinic training scans x
#   CLINIC_REPEAT + Teeth3DS+)  6 fine-tuning from models/teeth3ds_v1.pt  7 evaluation: clinic test
#   with the new model AND the start model, Teeth3DS+ test  8 results archive.
#
# Pre-labels for a large archive (optional: a few hundred scans are pre-labelled in the clinic or
# in the chat):
#   bash aligner-seg/scripts/runpod_clinic.sh prelabel [status|stop|restart]
#   input: /workspace/anon_share*.zip   (folders written by alignerseg anonymize)
#   steps: 1 environment  2 self-tests  3 unzip  4 pre-labels (parallel)  5 selection  6 batches
#   for the technician (labels only: the clinic has the scans)  7 results archive.
#
# Settings (environment variables): BUDGET_MIN=120 (training minutes), CLINIC_REPEAT=3,
# EVAL_LIMIT= (Teeth3DS+ test scans to evaluate; empty = all), INIT_MODEL= (default
# models/teeth3ds_v1.pt), BASE_MODEL= (pre-labels of closed models with a base; default
# models/main_v1.pt), TRAIN=200 TEST=36 CALIB=10 BATCH=20 (selection), WORKERS= (pre-label
# processes), WORKSPACE=/workspace, SMOKE=1 (local test on synthetic data; CPU is fine).
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_clinic.sh"
WS="${WORKSPACE:-/workspace}"
MODE="train"
if [ "${1:-}" = "prelabel" ]; then MODE="prelabel"; shift; fi
if [ "$MODE" = "train" ]; then RUN="${RUN_DIR:-$WS/clinic-run}"; else RUN="${RUN_DIR:-$WS/clinic-prelabel}"; fi
T3="${T3_DATA:-$WS/teeth3ds-data}"
CL="${CLINIC_DATA:-$WS/clinic-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
BUDGET_MIN="${BUDGET_MIN:-120}"
FACES="${FACES:-16000}"
CLINIC_REPEAT="${CLINIC_REPEAT:-3}"
EVAL_LIMIT="${EVAL_LIMIT:-}"
INIT_MODEL="${INIT_MODEL:-$CODE/models/teeth3ds_v1.pt}"
BASE_MODEL="${BASE_MODEL:-$CODE/models/main_v1.pt}"
TRAIN="${TRAIN:-200}"; TEST="${TEST:-36}"; CALIB="${CALIB:-10}"; BATCH="${BATCH:-20}"
if [ "$SMOKE" = 1 ]; then TRAIN="${TRAIN_SMOKE:-8}"; TEST="${TEST_SMOKE:-4}"; CALIB="${CALIB_SMOKE:-2}"; BATCH=4; fi
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg22_challenge/main/dataset/Teeth3DS_split}"
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
NAME="results_clinic_train"; [ "$MODE" = "prelabel" ] && NAME="results_clinic_prelabel"
LAST_STEP=8; [ "$MODE" = "prelabel" ] && LAST_STEP=7
mkdir -p "$RUN" "$CL"

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null && echo "$pid"
}

show_log() {
  local pid="$1"
  echo "--- журнал запуску (Ctrl+C закриває лише перегляд, робота продовжиться) ---"
  tail -n 40 --pid="$pid" -f "$LOG" || true
}

sub_args() { if [ "$MODE" = "prelabel" ]; then echo "prelabel"; fi; }

cmd_start() {
  if pid="$(running_pid)"; then
    echo "Запуск уже йде (процес $pid). Показую журнал."
    show_log "$pid"
    return
  fi
  if ls "$WS"/${NAME}_*.zip >/dev/null 2>&1 && [ -f "$RUN/.done_$LAST_STEP" ]; then
    echo "Попередній запуск уже завершено: $(ls -t "$WS"/${NAME}_*.zip | head -1)"
    echo "Щоб почати знову (дані збережуться): bash $SELF $(sub_args) restart"
    return
  fi
  echo "Стартую у фоні. Журнал: $LOG"
  rm -f "$PIDF"
  setsid nohup bash "$SELF" $(sub_args) _pipeline >>"$LOG" 2>&1 </dev/null &
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$PIDF" ] && break; sleep 1; done
  show_log "$(cat "$PIDF")"
}

cmd_status() {
  if pid="$(running_pid)"; then
    echo "Працює (процес $pid), крок: $(cat "$RUN/.current_step" 2>/dev/null || echo '?')"
    grep -E '^\[(step|epoch|budget|gpu|w[0-9]+)\]|^\[[0-9]+/[0-9]+\]' "$LOG" | tail -n 4 || true
  elif [ -f "$RUN/.done_$LAST_STEP" ]; then
    echo "Завершено. Результати: $(ls -t "$WS"/${NAME}_*.zip 2>/dev/null | head -1)"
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
  local out="$WS/${NAME}_$(date +%Y%m%d_%H%M)$1.zip"
  "$PY" - "$RUN" "$out" "$NAME" <<'PYEOF'
import sys, zipfile
from pathlib import Path
run, out, name = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
skip_dirs = {"predictions", "__pycache__", "prelabels"}
skip_names = {"last.pt", "best.pt", "run.pid"}
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(run.rglob("*")):
        rel = p.relative_to(run)
        if p.is_dir() or rel.name in skip_names or rel.name.startswith(".") or skip_dirs & set(rel.parts):
            continue
        if p.suffix == ".pt" and rel.name != "model.pt":
            continue
        z.write(p, Path(name) / rel)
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

safe_unzip() {  # $1 = zip, $2 = folder; refuses paths that would leave the folder
  "$PY" - "$1" "$2" <<'PYEOF'
import sys, zipfile
from pathlib import Path
src, dst = Path(sys.argv[1]), Path(sys.argv[2])
dst.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(src) as z:
    for info in z.infolist():
        parts = Path(info.filename).parts
        if info.filename.startswith("/") or ".." in parts:
            raise SystemExit(f"{src.name}: unsafe path in the archive: {info.filename!r}")
        if "__MACOSX" in parts or Path(info.filename).name.startswith("._"):
            continue
        z.extract(info, dst)
print(f"  {src.name}: {sum(1 for _ in dst.rglob('*') if _.is_file())} files in {dst}")
PYEOF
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

setup_env() {  # step 1 + 2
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
    echo "cpus $(nproc) | workers $NW"
    free -g | head -2
    df -h "$WS" | tail -1
  } | tee "$RUN/env.txt"
  if [ "$SMOKE" != 1 ]; then
    "$PY" -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" \
      || { echo "GPU не знайдено: оберіть под з GPU (наприклад RTX A6000)."; false; }
    for m in "$INIT_MODEL" "$BASE_MODEL"; do
      [ -f "$m" ] || { echo "Немає моделі $m (вона є в архіві коду, теці models/)."; false; }
    done
  fi

  step 2 "Самоперевірка коду (автотести)"
  if ! is_done 2; then
    OMP_NUM_THREADS="${OMP_NUM_THREADS:-8}" MKL_NUM_THREADS="${MKL_NUM_THREADS:-8}" \
      "$PY" -m pytest -q -m "not slow" -p no:cacheprovider "$CODE/tests" | tail -n 3
    mark_done 2
  fi
}

smoke_clinic_zip() {  # synthetic stand-in for clinic_labeled.zip (SMOKE=1)
  local src="$CL/smoke_src"
  rm -rf "$src"
  $AS synth --out "$src" --patients 10 --spacing 0.7 --seed 21
  "$PY" - "$src" "$WS/clinic_labeled_smoke.zip" <<'PYEOF'
import json, sys, zipfile
from pathlib import Path
src, out = Path(sys.argv[1]), Path(sys.argv[2])
pids = sorted(p.name for p in src.iterdir() if p.is_dir())
for k, js in enumerate(sorted(src.rglob("*.json"))):
    if js.stem.endswith("_synthetic"):
        js.unlink()
        continue
    d = json.loads(js.read_text())
    d["meta"] = {"status": "auto" if k == 0 else "labeled", "labeler": "SMOKE"}
    js.write_text(json.dumps(d))
(src / "test_patients.txt").write_text("\n".join(pids[:2]) + "\n")
with zipfile.ZipFile(out, "w") as z:
    for p in sorted(src.rglob("*")):
        if p.is_file():
            z.write(p, Path("clinic_labeled") / p.relative_to(src))
print(f"  synthetic clinic data: {out}")
PYEOF
}

smoke_anon_zip() {  # synthetic stand-in for anon_share.zip (SMOKE=1)
  "$PY" - "$WS/anon_share_smoke.zip" <<'PYEOF'
import io, sys, zipfile
import numpy as np
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw, to_scanner_frame
from pathlib import Path
import tempfile
rng = np.random.default_rng(3)
out = Path(sys.argv[1])
with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(out, "w") as z:
    for k in range(8):
        pid = f"SMOKE{k:03d}"
        for jaw in ("upper", "lower"):
            V, F, cls, _ = generate_jaw(jaw, rng, spacing=0.8)
            Vs, _ = to_scanner_frame(V, jaw, rng, "random")
            p = Path(tmp) / f"{pid}_{jaw}.ply"
            save_ply(p, Vs, F)
            z.write(p, f"anon_share/{p.name}")
    z.writestr("anon_share/manifest.csv", "anon_id,tag,file\n")
print(f"  synthetic anonymised scans: {out}")
PYEOF
}

teeth3ds_data() {  # step 3 of training
  step 3 "Дані Teeth3DS+"
  if ! is_done 3; then
    mkdir -p "$RUN/import_teeth3ds"
    local old_split=""
    for s in "$WS/teeth3ds-run/import/split.json" "$WS/main-run/import_teeth3ds/split.json"; do
      [ -f "$s" ] && { old_split="$s"; break; }
    done
    if [ -f "$T3/processed/index.csv" ] && [ -n "$old_split" ]; then
      echo "використовую підготовлені скани з $T3/processed і розподіл $old_split"
      cp "$old_split" "$RUN/import_teeth3ds/split.json"
    elif [ -f "$T3/processed/index.csv" ] && [ -f "$T3/split/testing_upper.txt" ]; then
      echo "використовую підготовлені скани з $T3/processed; розподіл — з офіційних списків $T3/split"
      $AS split --processed "$T3/processed" --out "$RUN/import_teeth3ds/split.json" \
        --teeth3ds-split-dir "$T3/split" --val-frac 0.05
    else
      if [ "$SMOKE" = 1 ]; then
        $AS synth --format teeth3ds-zip --patients 8 --spacing 0.7 --seed 5 --out "$T3"
      elif [ ! -f "$T3/zips/.complete" ]; then
        local avail_kb; avail_kb=$(df -Pk "$WS" | awk 'NR==2{print $4}')
        if [ "$avail_kb" -lt 35000000 ]; then
          echo "Замало місця в $WS: для Teeth3DS+ потрібно щонайменше 35 ГБ (є $((avail_kb / 1000000)) ГБ)."
          false
        fi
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
        --split-dir "$T3/split" --workers "$NW" --min-accept 0.85
      rm -rf "$T3/processed"
      $AS preprocess --data-root "$T3/raw" --out "$T3/processed" --faces "$FACESX" --workers "$NW"
    fi
    mark_done 3
  fi
}

train_pipeline() {
  setup_env
  teeth3ds_data

  step 4 "Дані клініки"
  if ! is_done 4; then
    [ "$SMOKE" = 1 ] && smoke_clinic_zip
    local zips=()
    while IFS= read -r z; do zips+=("$z"); done < <(ls -t "$WS"/clinic_labeled*.zip 2>/dev/null || true)
    if [ "${#zips[@]}" -eq 0 ]; then
      echo "Немає архіву з розміткою клініки: завантажте clinic_labeled*.zip у $WS"
      echo "(у клініці: alignerseg collect ... --zip) і запустіть ту саму команду ще раз."
      false
    fi
    echo "архів: ${zips[0]}"
    rm -rf "$CL/raw" "$CL/processed"
    safe_unzip "${zips[0]}" "$CL/raw"
    local tp; tp="$(find "$CL/raw" -name test_patients.txt | head -1)"
    $AS preprocess --data-root "$CL/raw" --out "$CL/processed" --faces "$FACESX" --workers "$NW"
    if [ -f "$CL/processed/skipped.csv" ]; then
      echo "пропущено (не перевірено техніком або відкладено): $(($(wc -l <"$CL/processed/skipped.csv") - 1))"
      cp "$CL/processed/skipped.csv" "$RUN/clinic_skipped.csv"
    fi
    cp "$CL/processed/index.csv" "$RUN/clinic_index.csv"
    if [ -n "$tp" ]; then
      cp "$tp" "$RUN/test_patients.txt"
      $AS split --processed "$CL/processed" --out "$RUN/clinic_split.json" \
        --test-list "$RUN/test_patients.txt" --val-frac 0.1
    else
      echo "УВАГА: в архіві немає test_patients.txt; тест клініки обрано випадково (15% пацієнтів)"
      $AS split --processed "$CL/processed" --out "$RUN/clinic_split.json" --val-frac 0.1 --test-frac 0.15
    fi
    mark_done 4
  fi

  step 5 "Спільний розподіл (скани клініки в навчанні x$CLINIC_REPEAT + Teeth3DS+)"
  if ! is_done 5; then
    $AS merge-splits --split "$RUN/clinic_split.json:$CLINIC_REPEAT" \
      --split "$RUN/import_teeth3ds/split.json" --out "$RUN/split.json"
    mark_done 5
  fi

  step 6 "Донавчання MeshSegNet на сканах клініки (бюджет $BUDGET_MIN хв)"
  if ! is_done 6; then
    local extra=()
    if [ "$SMOKE" = 1 ]; then
      extra=("train.epochs=${SMOKE_EPOCHS:-2}" train.batch_size=2 train.amp=none data.target_faces=3000
             features.k_large=64 train.log_every=0 train.warmup_epochs=1 "train.init_checkpoint=null")
    else
      extra=("train.init_checkpoint=$INIT_MODEL")
    fi
    $AS train --config "$CODE/configs/meshsegnet_finetune_clinic.yaml" \
      "data.processed_dirs=['$CL/processed','$T3/processed']" "data.split_file=$RUN/split.json" \
      "train.out_dir=$RUN/train" "train.num_workers=$NW" "train.time_budget_minutes=$BUDGET_MIN" \
      "train.max_minutes=$((BUDGET_MIN + 60))" "${extra[@]}"
    $AS export-model --checkpoint "$RUN/train/best.pt" --out "$RUN/model.pt"
    mark_done 6
  fi

  step 7 "Оцінка: тест клініки (нова і стартова модель) і тест Teeth3DS+"
  if ! is_done 7; then
    local lim=()
    [ -n "$EVAL_LIMIT" ] && lim=(--limit "$EVAL_LIMIT")
    $AS evaluate --checkpoint "$RUN/model.pt" --processed "$CL/processed" \
      --split "$RUN/clinic_split.json" --subset test --out "$RUN/eval_clinic"
    $AS evaluate --checkpoint "$INIT_MODEL" --processed "$CL/processed" \
      --split "$RUN/clinic_split.json" --subset test --out "$RUN/eval_clinic_start_model"
    $AS evaluate --checkpoint "$RUN/model.pt" --processed "$T3/processed" \
      --split "$RUN/split.json" --subset test --out "$RUN/eval_teeth3ds" "${lim[@]}"
    mark_done 7
  fi

  step 8 "Архів результатів"
  local result
  result="$(package "")"
  mark_done 8
  trap - ERR
  local mins=$(( ($(date +%s) - T0) / 60 ))
  echo
  echo "=================================================================="
  echo "ГОТОВО за $mins хв. Результати: $result"
  for e in eval_clinic eval_clinic_start_model eval_teeth3ds; do
    echo "$e:"
    grep -E "^\| mIoU|^\| Tooth" "$RUN/$e/summary.md" 2>/dev/null || true
  done
  echo
  echo "1) JupyterLab, панель зліва: права кнопка на файлі ${NAME}_... -> Download"
  echo "2) Надішліть цей файл у чат."
  echo "3) Зупиніть под (Pods -> Stop), щоб він не тарифікувався."
  echo "=================================================================="
}

prelabel_pipeline() {
  setup_env

  step 3 "Знеособлені скани"
  if ! is_done 3; then
    [ "$SMOKE" = 1 ] && smoke_anon_zip
    local zips=()
    while IFS= read -r z; do zips+=("$z"); done < <(ls "$WS"/anon_share*.zip 2>/dev/null || true)
    if [ "${#zips[@]}" -eq 0 ]; then
      echo "Немає знеособлених сканів: завантажте anon_share*.zip у $WS і запустіть ще раз."
      false
    fi
    rm -rf "$CL/anon"
    for z in "${zips[@]}"; do safe_unzip "$z" "$CL/anon"; done
    local priv=( \( -name scans_private.csv -o -name ids.csv -o -name cbct_private.csv -o -iname '*mapping*.csv' \) )
    if [ -n "$(find "$CL/anon" "${priv[@]}" -print -quit)" ]; then   # not `| grep -q` (pipefail)
      echo "УВАГА: в архіві є таблиця ID пацієнтів. Вона не має покидати клініку: видаляю її з пода."
      find "$CL/anon" "${priv[@]}" -delete
    fi
    mark_done 3
  fi

  step 4 "Попередня розмітка ($NW процесів)"
  if ! is_done 4; then
    local extra=()
    [ "$SMOKE" = 1 ] && extra=(--device cpu)
    $AS prelabel --input "$CL/anon" --out "$RUN/prelabels" --checkpoint "$INIT_MODEL" \
      --checkpoint-base "$BASE_MODEL" --workers "$NW" "${extra[@]}"
    cp "$RUN/prelabels/summary.csv" "$RUN/summary.csv"
    mark_done 4
  fi

  step 5 "Відбір сканів (розмітка $TRAIN, тест $TEST, калібрування $CALIB)"
  if ! is_done 5; then
    local prev=()
    [ -f "$WS/selection_previous.csv" ] && prev=(--previous "$WS/selection_previous.csv")
    $AS select --summary "$RUN/prelabels/summary.csv" --out "$RUN/selection" --train "$TRAIN" \
      --test "$TEST" --calib "$CALIB" "${prev[@]}"
    mark_done 5
  fi

  step 6 "Пакети для техніка (лише мітки; скани є в клініці)"
  if ! is_done 6; then
    rm -rf "$RUN/batches"
    $AS pack --selection "$RUN/selection/selection.csv" --prelabels "$RUN/prelabels" \
      --out "$RUN/batches" --batch-size "$BATCH" --labels-only
    mkdir -p "$RUN/previews"
    while IFS= read -r n; do
      [ -f "$RUN/prelabels/${n}_preview.png" ] && cp "$RUN/prelabels/${n}_preview.png" "$RUN/previews/"
    done <"$RUN/selection/to_label.txt"
    mark_done 6
  fi

  step 7 "Архів результатів"
  local result
  result="$(package "")"
  mark_done 7
  trap - ERR
  local mins=$(( ($(date +%s) - T0) / 60 ))
  echo
  echo "=================================================================="
  echo "ГОТОВО за $mins хв. Результати: $result"
  head -n 12 "$RUN/selection/selection.md" 2>/dev/null || true
  echo
  echo "1) JupyterLab: права кнопка на файлі ${NAME}_... -> Download; надішліть його в чат."
  echo "2) Зупиніть под (Pods -> Stop)."
  echo "=================================================================="
}

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  T0=$(date +%s)
  NW=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$NW" -gt 24 ] && NW=24
  if [ "$MODE" = "prelabel" ]; then
    NW="${WORKERS:-$(( $(nproc) / 2 > 1 ? $(nproc) / 2 : 1 ))}"; [ "$NW" -gt 16 ] && NW=16
  fi
  FACESX="$FACES"; [ "$SMOKE" = 1 ] && FACESX=3000
  echo "=================================================================="
  echo "aligner-seg: скани клініки, режим $MODE $(date '+%Y-%m-%d %H:%M')  (SMOKE=$SMOKE)"
  echo "=================================================================="
  if [ "$MODE" = "prelabel" ]; then prelabel_pipeline; else train_pipeline; fi
}

# G-06 (Phase 0 gate, 1.11.2026): clinic scans stay on the clinic Mac and go to no pod, not even for
# research weights, until the lawyer confirms the consents cover it. Synthetic smoke runs are allowed.
case " $* " in *" status "*|*" stop "*) G06_CHECK=0 ;; *) G06_CHECK=1 ;; esac
if [ "$G06_CHECK" = 1 ] && [ "${SMOKE:-0}" != 1 ] && [ "${CLINIC_PODS_APPROVED:-0}" != 1 ]; then
  echo "Скани клініки не передаються на под, доки юрист не підтвердив згоди (рішення G-06)."
  echo "Коли підтвердження буде і користувач його занесе в docs/decisions.md, запуск: CLINIC_PODS_APPROVED=1 bash $0"
  exit 3
fi

case "${1:-start}" in
  start) cmd_start ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  restart) cmd_restart ;;
  _pipeline) cmd_pipeline ;;
  *) echo "usage: $0 [prelabel] [start|status|stop|restart]"; exit 2 ;;
esac
