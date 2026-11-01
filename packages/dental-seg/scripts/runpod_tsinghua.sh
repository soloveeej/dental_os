#!/usr/bin/env bash
# Intraoral model v2 on a RunPod GPU pod: Teeth3DS+ + Tsinghua pre-treatment scans (orthodontic cases,
# FDI labels), fine-tuned from models/teeth3ds_v1.pt. One command, safe to re-run.
# Teeth3DS+ is used under Udini's permission (28.10.2026), Tsinghua under the authors' permission
# (29.10.2026; public terms: academic research only).
#
#   cd /workspace && bash aligner-seg/scripts/runpod_tsinghua.sh          # start, or re-attach
#   bash aligner-seg/scripts/runpod_tsinghua.sh status | stop | restart
#
# Tsinghua data, one of (checked in this order):
#   /workspace/tsinghua-data/src/<case>/ori/U_Ori.stl ...   folders already extracted
#   /workspace/tsinghua-data/*.zip | *.rar | *.7z | *.tar*   the archives as the authors sent them
#   TS_URL='<link> [<link> ...]'                            download links (e.g. Zenodo with a token)
#
# Steps: 1 environment  2 self-tests  3 Teeth3DS+ (reused from /workspace/teeth3ds-data when a
# previous run left it)  4 Tsinghua (extract, import with checks, prepare)  5 merged split
# 6 fine-tuning (time budget)  7 evaluation: Teeth3DS+ test and Tsinghua test with the new model,
# Tsinghua test with the start model  8 results archive.
#
# Settings: BUDGET_MIN=300, T3_REPEAT=2 and TS_REPEAT=1 (training scans listed that many times),
# INCLUDE_FINAL=0 (1: also the planned post-treatment setups), EVAL_LIMIT= (Teeth3DS+ test scans;
# empty = all), INIT_MODEL= (default models/teeth3ds_v1.pt), DELETE_ARCHIVES=0, WORKSPACE=/workspace,
# SMOKE=1 (local test on synthetic data; CPU is fine).
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_tsinghua.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/tsinghua-run}"
T3="${T3_DATA:-$WS/teeth3ds-data}"
TS="${TS_DATA:-$WS/tsinghua-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
BUDGET_MIN="${BUDGET_MIN:-300}"
FACES="${FACES:-16000}"
T3_REPEAT="${T3_REPEAT:-2}"
TS_REPEAT="${TS_REPEAT:-1}"
INCLUDE_FINAL="${INCLUDE_FINAL:-0}"
EVAL_LIMIT="${EVAL_LIMIT:-}"
DELETE_ARCHIVES="${DELETE_ARCHIVES:-0}"
TS_URL="${TS_URL:-}"
INIT_MODEL="${INIT_MODEL:-$CODE/models/teeth3ds_v1.pt}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg22_challenge/main/dataset/Teeth3DS_split}"
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
mkdir -p "$RUN" "$T3" "$TS"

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
  if ls "$WS"/results_tsinghua_*.zip >/dev/null 2>&1 && [ -f "$RUN/.done_8" ]; then
    echo "Попередній запуск уже завершено: $(ls -t "$WS"/results_tsinghua_*.zip | head -1)"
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
    echo "Завершено. Результати: $(ls -t "$WS"/results_tsinghua_*.zip 2>/dev/null | head -1)"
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
  local out="$WS/results_tsinghua_$(date +%Y%m%d_%H%M)$1.zip"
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
        z.write(p, Path("results_tsinghua") / rel)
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

fetch_split_github() {  # official Teeth3DS split files when OSF did not give them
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

ts_has_cases() {  # find -print -quit: `find | grep -q .` fails under pipefail when there are many folders
  [ -n "$(find "$TS/src" -type d \( -iname ori -o -iname final \) -print -quit 2>/dev/null)" ]
}

ts_extract() {  # $1 = archive; only the ori folders (and final ones with INCLUDE_FINAL=1)
  local a="$1"
  case "$a" in
    *.zip)
      "$PY" - "$a" "$TS/src" "$INCLUDE_FINAL" <<'PYEOF'
import sys, zipfile
from pathlib import Path
src, dst, with_final = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] == "1"
keep = {"ori", "pre", "before"} | ({"final", "post", "after"} if with_final else set())
n = 0
with zipfile.ZipFile(src) as z:
    for info in z.infolist():
        parts = Path(info.filename).parts
        if info.filename.startswith("/") or ".." in parts:
            raise SystemExit(f"{src.name}: unsafe path in the archive: {info.filename!r}")
        if info.is_dir() or "__MACOSX" in parts or Path(info.filename).name.startswith("._"):
            continue
        low = [p.lower() for p in parts[:-1]]
        if not keep & set(low) and not info.filename.lower().endswith((".zip", ".rar", ".7z")):
            continue
        z.extract(info, dst)
        n += 1
print(f"  {src.name}: {n} files extracted")
PYEOF
      ;;
    *.rar|*.7z|*.tar|*.tar.gz|*.tgz|*.tar.xz)
      if ! command -v 7z >/dev/null 2>&1; then
        echo "  ставлю 7-Zip (для .rar/.7z)"
        (apt-get update -qq && apt-get install -y -qq p7zip-full p7zip-rar >/dev/null) \
          || (apt-get install -y -qq p7zip-full >/dev/null) || true
      fi
      if [[ "$a" == *.tar* || "$a" == *.tgz ]]; then
        tar -xf "$a" -C "$TS/src"
      else
        7z x -y -bd -o"$TS/src" "$a" >/dev/null
      fi
      if [ "$INCLUDE_FINAL" != 1 ]; then
        find "$TS/src" -type d \( -iname final -o -iname post -o -iname after \) -prune -exec rm -rf {} +
      fi
      echo "  $(basename "$a"): розпаковано"
      ;;
  esac
  if [ "$DELETE_ARCHIVES" = 1 ]; then rm -f "$a"; fi
}

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0 nw faces
  t0=$(date +%s)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 24 ] && nw=24
  faces="$FACES"; [ "$SMOKE" = 1 ] && faces=3000
  echo "=================================================================="
  echo "aligner-seg: модель v2 (Teeth3DS+ + Tsinghua) $(date '+%Y-%m-%d %H:%M')  (SMOKE=$SMOKE, бюджет $BUDGET_MIN хв)"
  echo "донавчання з $(basename "$INIT_MODEL"); Teeth3DS+ x$T3_REPEAT, Tsinghua x$TS_REPEAT; планові сетапи: $INCLUDE_FINAL"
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
      || { echo "GPU не знайдено: оберіть под з GPU (наприклад RTX A6000 або RTX 4090)."; false; }
    if [ ! -f "$INIT_MODEL" ]; then
      echo "Немає стартової моделі $INIT_MODEL (вона є в архіві коду, models/teeth3ds_v1.pt)."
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
    mkdir -p "$RUN/import_teeth3ds"
    local old_split=""
    for s in "$WS/teeth3ds-run/import/split.json" "$WS/main-run/import_teeth3ds/split.json" \
             "$WS/clinic-run/import_teeth3ds/split.json"; do
      [ -f "$s" ] && { old_split="$s"; break; }
    done
    if [ -f "$T3/processed/index.csv" ] && [ -n "$old_split" ]; then
      echo "використовую підготовлені скани з $T3/processed і розподіл $old_split"
      cp "$old_split" "$RUN/import_teeth3ds/split.json"
    elif [ -f "$T3/processed/index.csv" ] && [ -f "$T3/split/testing_upper.txt" ]; then
      echo "використовую підготовлені скани з $T3/processed; розподіл — з офіційних списків"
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
        --split-dir "$T3/split" --workers "$nw" --min-accept 0.85
      rm -rf "$T3/processed"
      $AS preprocess --data-root "$T3/raw" --out "$T3/processed" --faces "$faces" --workers "$nw"
    fi
    mark_done 3
  fi

  step 4 "Дані Tsinghua (ортодонтичні скани до лікування)"
  if ! is_done 4; then
    mkdir -p "$TS/src"
    if [ "$SMOKE" = 1 ] && ! ts_has_cases; then
      $AS synth --format tsinghua --patients "${SMOKE_CASES:-10}" --spacing 0.7 --seed 7 --out "$TS/src"
    fi
    if ! ts_has_cases; then
      local archives=()
      while IFS= read -r a; do archives+=("$a"); done < <(find "$TS" -maxdepth 1 -type f \
        \( -iname '*.zip' -o -iname '*.rar' -o -iname '*.7z' -o -iname '*.tar' -o -iname '*.tar.gz' \
           -o -iname '*.tgz' -o -iname '*.tar.xz' \) | sort)
      if [ "${#archives[@]}" -eq 0 ] && [ -n "$TS_URL" ]; then
        for u in $TS_URL; do
          local f; f="$(basename "${u%%\?*}")"; [ -n "$f" ] || f="tsinghua_$RANDOM.zip"
          if ! $AS download --url "$u" --out "$TS/$f" --workers 6 --deadline-min 240; then
            trap - ERR
            echo "Tsinghua не встиг завантажитися; уже скачане збережено. Запустіть ту саму команду ще раз."
            exit 1
          fi
          archives+=("$TS/$f")
        done
      fi
      if [ "${#archives[@]}" -eq 0 ]; then
        echo "Немає даних Tsinghua. Покладіть архіви, які надіслали автори, у $TS"
        echo "(JupyterLab: Upload, або wget з посиланням), або розпаковані теки випадків у $TS/src,"
        echo "або запустіть з посиланнями:  TS_URL='<посилання> <посилання>' bash $SELF"
        false
      fi
      local total_kb avail_kb
      total_kb=$(du -ck "${archives[@]}" | tail -1 | cut -f1)
      avail_kb=$(df -Pk "$WS" | awk 'NR==2{print $4}')
      if [ "$avail_kb" -lt $(( total_kb * 2 )) ]; then
        echo "Замало місця: архіви $((total_kb / 1000000)) ГБ, вільно $((avail_kb / 1000000)) ГБ"
        echo "(для розпакування потрібно приблизно вдвічі більше за архіви). Збільште диск пода."
        false
      fi
      for a in "${archives[@]}"; do ts_extract "$a"; done
      # archives inside archives (one per case or per part)
      local inner=()
      while IFS= read -r a; do inner+=("$a"); done < <(find "$TS/src" -type f \( -iname '*.zip' -o -iname '*.rar' -o -iname '*.7z' \) | sort)
      for a in "${inner[@]}"; do ts_extract "$a"; rm -f "$a"; done
      ts_has_cases || { echo "У розпакованих архівах немає тек ori/final: перевірте, що це набір Tsinghua."; false; }
    fi
    local fin=(); [ "$INCLUDE_FINAL" = 1 ] && fin=(--include-final)
    rm -rf "$TS/raw"
    $AS import-tsinghua --src "$TS/src" --out "$TS/raw" --report "$RUN/import_tsinghua" \
      --workers "$nw" --link "${fin[@]}" --min-accept 0.7
    rm -rf "$TS/processed"
    $AS preprocess --data-root "$TS/raw" --out "$TS/processed" --faces "$faces" --workers "$nw"
    mark_done 4
  fi

  step 5 "Спільний розподіл (Teeth3DS+ x$T3_REPEAT, Tsinghua x$TS_REPEAT)"
  if ! is_done 5; then
    $AS merge-splits --split "$RUN/import_teeth3ds/split.json:$T3_REPEAT" \
      --split "$RUN/import_tsinghua/split.json:$TS_REPEAT" --out "$RUN/split.json"
    mark_done 5
  fi

  step 6 "Донавчання MeshSegNet (бюджет $BUDGET_MIN хв)"
  if ! is_done 6; then
    local extra=()
    if [ "$SMOKE" = 1 ]; then
      extra=("train.epochs=${SMOKE_EPOCHS:-2}" train.batch_size=2 train.amp=none data.target_faces=3000
             features.k_large=64 train.log_every=0 train.warmup_epochs=1 "train.init_checkpoint=null")
    else
      extra=("train.init_checkpoint=$INIT_MODEL")
    fi
    $AS train --config "$CODE/configs/meshsegnet_finetune_tsinghua.yaml" \
      "data.processed_dirs=['$T3/processed','$TS/processed']" "data.split_file=$RUN/split.json" \
      "train.out_dir=$RUN/train" "train.num_workers=$nw" "train.time_budget_minutes=$BUDGET_MIN" \
      "train.max_minutes=$((BUDGET_MIN + 80))" "${extra[@]}"
    $AS export-model --checkpoint "$RUN/train/best.pt" --out "$RUN/model.pt"
    mark_done 6
  fi

  step 7 "Оцінка: тест Tsinghua і тест Teeth3DS+, нова і стартова модель"
  if ! is_done 7; then
    local lim=() base="$INIT_MODEL" bpid
    [ -n "$EVAL_LIMIT" ] && lim=(--limit "$EVAL_LIMIT")
    [ "$SMOKE" = 1 ] && base="$RUN/model.pt"
    # the start model on the same scans, in parallel: no comparison with numbers from another run
    { $AS evaluate --checkpoint "$base" --processed "$TS/processed" \
        --split "$RUN/split.json" --subset test --out "$RUN/eval_tsinghua_start_model" &&
      $AS evaluate --checkpoint "$base" --processed "$T3/processed" \
        --split "$RUN/split.json" --subset test --out "$RUN/eval_teeth3ds_start_model" "${lim[@]}"
    } >"$RUN/eval_start_model.log" 2>&1 &
    bpid=$!
    $AS evaluate --checkpoint "$RUN/model.pt" --processed "$TS/processed" \
      --split "$RUN/split.json" --subset test --out "$RUN/eval_tsinghua"
    $AS evaluate --checkpoint "$RUN/model.pt" --processed "$T3/processed" \
      --split "$RUN/split.json" --subset test --out "$RUN/eval_teeth3ds" "${lim[@]}"
    echo "чекаю на оцінку стартової моделі (вона йшла паралельно)…"
    if ! wait "$bpid"; then
      echo "Оцінка стартової моделі не вдалася:"; tail -n 20 "$RUN/eval_start_model.log"; false
    fi
    "$PY" - "$RUN" <<'PYEOF'
import json, sys
from pathlib import Path
run = Path(sys.argv[1])
rows = [("Tsinghua test, start model (teeth3ds_v1)", "eval_tsinghua_start_model"),
        ("Tsinghua test, new model", "eval_tsinghua"),
        ("Teeth3DS+ test, start model (teeth3ds_v1)", "eval_teeth3ds_start_model"),
        ("Teeth3DS+ test, new model", "eval_teeth3ds")]
out = ["| Test | scans | mIoU | tooth identification | boundary ASSD, mm |", "| --- | --- | --- | --- | --- |"]
for title, d in rows:
    p = run / d / "summary.json"
    if not p.exists():
        continue
    s = json.loads(p.read_text())
    out.append(f"| {title} | {s.get('n_scans')} | {s.get('miou', float('nan')):.3f} | "
               f"{s.get('tooth_identification', float('nan')):.3f} | {s.get('boundary_assd_mm', float('nan')):.3f} |")
from alignerseg.paired import describe, paired
out += ["", "Same scans, per scan (new model vs start model; positive = new model better):", ""]
for test, a, b in (("Tsinghua", "eval_tsinghua_start_model", "eval_tsinghua"),
                   ("Teeth3DS+", "eval_teeth3ds_start_model", "eval_teeth3ds")):
    pa, pb = run / a / "per_scan.csv", run / b / "per_scan.csv"
    if pa.exists() and pb.exists():
        for metric, label in (("miou", "mIoU"), ("tooth_identification", "tooth identification")):
            out.append(f"- {test}, " + describe(paired(pa, pb, metric), label))
(run / "compare.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
PYEOF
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
  cat "$RUN/compare.md" 2>/dev/null || true
  echo
  echo "1) JupyterLab, панель зліва: права кнопка на файлі results_tsinghua_... -> Download"
  echo "2) Надішліть цей файл у чат."
  echo "3) Зупиніть под (Pods -> Stop), щоб він не тарифікувався. Дані Tsinghua лишаться на диску"
  echo "   /workspace для наступних запусків."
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
