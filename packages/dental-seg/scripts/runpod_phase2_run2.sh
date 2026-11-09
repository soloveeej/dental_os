#!/usr/bin/env bash
# dental-seg Phase 2, pod run 2-2 (pilots; to be approved with its hours estimate, G-01) - one command, safe to re-run.
# One-hour pilots of candidates A and B (and of the baseline recipe on the same split), early looks on 72 test scans,
# and the D-44 second pass of teeth3ds_v1 on the 600. No clinic data. Teeth3DS+ (CC BY-NC-ND 4.0) is used under
# Udini's permission of 28.10.2026.
#
#   cd /workspace && bash dental-seg/scripts/runpod_phase2_run2.sh          # start, or re-attach
#   bash dental-seg/scripts/runpod_phase2_run2.sh status | stop | restart
#   SMOKE=1 bash scripts/runpod_phase2_run2.sh _pipeline                    # local test on synthetic data (CPU)
#
# Steps: 1 environment  2 self-tests  3 Teeth3DS+ data (zips of an earlier run reused)  4 import and preprocessing
# for training (reused when on the volume)  5 scan lists, the leakage check on all 600 test scans (those the import
# excluded fingerprinted from the zips); the K-24 candidate split rebuilt with every fingerprint - it must equal
# docs/phase2/splits/split.json, or differ only as the fingerprints the frozen split lacked explain (then it
# replaces it)  6 candidate A: crops around ground-truth teeth (CPU)
# 7 pilot A: the crop refiner, PILOT_MIN minutes  8 pilot B: the point transformer, PILOT_MIN minutes
# 9 pilot of the baseline recipe (MeshSegNet) on the same split, PILOT_MIN minutes (BASELINE_PILOT=0 skips it)
# 10 early look: teeth3ds_v1, A and B on 72 test scans (the 23 CONV-05 frame failures + 49 others) - not a verdict
# 11 D-44: teeth3ds_v1 on all 600 with the second pass re-centred on the incisors (D44=0 skips it)
# 12 results archive (with the privacy scan of its files). A step that is done is skipped on a re-run.
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_phase2_run2.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/phase2-run2}"
GATE="${GATE_RUN:-$WS/phase1-gate-run}"     # the Phase 1 gate's run folder, when this is its volume
DATA="${DATA_DIR:-$WS/teeth3ds-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
SMOKE="${SMOKE:-0}"
OSF="${OSF:-1}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg_MICCAI_Challenges/main/dataset/Teeth3DS_split}"
PILOT_MIN="${PILOT_MIN:-60}"
BASELINE_PILOT="${BASELINE_PILOT:-1}"
D44="${D44:-1}"
ALLOW=(--allow-patient-overlap "official Teeth3DS+ split is per scan (D-34)"
       --allow-content-duplicates "official Teeth3DS+ split holds the same scan under two IDs (G-25)")
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
DS="$PY -m dentalseg.cli"
CKPT="$CODE/models/teeth3ds_v1.pt"
RESULT="$WS/results_phase2_run2.zip"
MODELS="$WS/models_phase2_run2.zip"
mkdir -p "$RUN" "$DATA"

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null || return 1
  grep -qa "runpod_phase2_run2.sh" "/proc/$pid/cmdline" 2>/dev/null && grep -qa "_pipeline" "/proc/$pid/cmdline" \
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
    echo "Запуск 2-2 уже завершено: $RESULT"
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
        z.write(p, Path("results_phase2_run2") / rel)
print(f"{out} ({out.stat().st_size / 1e6:.1f} MB)")
PYEOF
}

package_models() {  # the pilots' exported models: the user's pods are erased when they stop (K-26)
  "$PY" - "$RUN" "$MODELS" <<'PYEOF'
import sys, zipfile
from pathlib import Path
run, out = Path(sys.argv[1]), Path(sys.argv[2])
models = sorted(run.glob("pilot_*/model.pt"))
if models:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for p in models:
            z.write(p, Path("models_phase2_run2") / p.relative_to(run))
    print(f"{out} ({out.stat().st_size / 1e6:.1f} MB, {len(models)} models)")
PYEOF
}

on_error() {
  trap - ERR
  echo
  echo "=================================================================="
  echo "ПОМИЛКА на кроці $(cat "$RUN/.current_step" 2>/dev/null || echo '?') (рядок $1 скрипта)."
  echo -n "Звіт для діагностики: "
  package "${RESULT%.zip}_FAILED.zip" || true
  package_models || true
  echo "Завантажте цей файл (JupyterLab: права кнопка -> Download) і надішліть у чат."
  echo "Под поки не зупиняйте: після зупинки все стирається, а продовжити з цього кроку можна лише на цьому поді."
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


cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0 nw dev faces=16000 budget="$PILOT_MIN"
  t0=$(date +%s)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 24 ] && nw=24
  dev=cuda
  if [ "$SMOKE" = 1 ]; then dev=cpu; faces=3000; budget=1; fi
  local note="Teeth3DS+ only (CC BY-NC-ND 4.0; used under Udini's written permission, docs/licenses.md); K-24 candidate split (docs/phase2/splits/split.json); Phase 2 pilot, not a product model"
  echo "=================================================================="
  echo "dental-seg Phase 2, run 2-2: pilots (SMOKE=$SMOKE, pilots $budget min each)"
  echo "Teeth3DS+: CC BY-NC-ND 4.0; використання — за дозволом Udini (docs/licenses.md). Даних клініки тут немає."
  echo "=================================================================="

  step 1 "Середовище"
  if ! "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib" 2>/dev/null; then
    "$PY" -m pip install -q -e "$CODE[dev]" 2>&1 | grep -v -i warning || true
    "$PY" -c "import dentalseg" 2>/dev/null || "$PY" -m pip install -q --break-system-packages -e "$CODE[dev]"
    "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib"
  fi
  [ -f "$CKPT" ] || { echo "немає models/teeth3ds_v1.pt у теці коду (у git ваг немає: їх докладають в архів окремо)"; false; }
  {
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
    "$PY" -c "import sys, torch, dentalseg; print('python', sys.version.split()[0], '| torch', torch.__version__, '| cuda', torch.cuda.is_available(), '| dental-seg', dentalseg.__version__)"
    echo "cpus $(nproc) | workers $nw"
    sha256sum "$CKPT" 2>/dev/null || true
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

  step 4 "Імпорт Teeth3DS+ і навчальні дані (16000 граней)"
  if ! is_done 4; then
    local prev=""
    for d in "$WS/phase2-run1/import" "$GATE/import"; do [ -f "$d/split.json" ] && { prev="$d"; break; }; done
    if [ -f "$DATA/raw/.complete" ] && [ -n "$prev" ]; then
      echo "  імпорт уже на томі: використовую його ($prev)"
      mkdir -p "$RUN/import"; cp "$prev"/split.json "$RUN/import/"; cp "$prev"/excluded.csv "$RUN/import/" 2>/dev/null || true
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
      echo "  навчальні дані (preprocess) уже на томі: $DATA/processed"
    fi
    mark_done 4
  fi

  step 5 "Списки й розбиття кандидатів (K-24: копії злито до поділу)"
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
    local idx="$RUN/leakage/index.csv"
    [ -f "$idx" ] || { [ -f "$WS/phase2-run1/leakage/index.csv" ] && cp "$WS/phase2-run1/leakage/index.csv" "$idx"; } || true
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
      echo "Розбиття кандидатів відрізняється від замороженого (docs/phase2/splits): зупиняю запуск, нічого не навчено."
      false
    fi
    if [ "$rc" = 4 ]; then   # the frozen split lacked some fingerprints and the difference follows from them alone
      echo "Розбиття з усіма відбитками замінює заморожене (різницю пояснюють відбитки, яких тоді бракувало): $RUN/split"
      touch "$RUN/split/REPLACES_FROZEN"
      rc=0
    fi
    [ "$rc" = 0 ] || { echo "candidate-split: код $rc"; false; }
    mark_done 5
  fi
  local split="$RUN/split/split.json"     # the frozen split, or the one with every fingerprint that replaces it

  step 6 "Кандидат A: кропи навколо зубів еталону (CPU)"
  if ! is_done 6; then
    local cf=8000; [ "$SMOKE" = 1 ] && cf=1500
    rm -rf "$WS/crops-a"
    report "$RUN/crops_a.txt" $DS cand-a-crops --split "$split" --subsets train,val --out "$WS/crops-a" \
      --crop-faces "$cf" --workers "$nw" --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip
    cp "$WS/crops-a/crops_split.json" "$RUN/crops_split.json"
    mark_done 6
  fi

  pilot() {  # $1 name  $2 config  $3.. overrides
    local name="$1" cfgf="$2"; shift 2
    local out="$RUN/pilot_$name"
    if [ ! -f "$out/model.pt" ]; then
      local smoke=()
      [ "$SMOKE" = 1 ] && smoke=(train.epochs=2 train.batch_size=2 train.amp=none train.num_workers=0 data.target_faces=3000)
      $AS train --config "$cfgf" "train.out_dir=$out/train" "train.time_budget_minutes=$budget" \
        "train.max_minutes=$((budget + 15))" "train.num_workers=$nw" "$@" "${smoke[@]}" 2>&1 | tee "$out.log"
      $AS export-model --checkpoint "$out/train/best.pt" --out "$out/model.pt.part" --licence-note "$note"
      mv -f "$out/model.pt.part" "$out/model.pt"
    fi
    cp "$out/train/metrics.csv" "$RUN/pilot_${name}_metrics.csv"
    grep -E "^\[(gpu|budget|model|data)\]" "$out.log" | tee "$RUN/pilot_${name}_facts.txt" || true
  }
  mkdir -p "$RUN"

  step 7 "Пілот A: уточнювач кропів ($budget хв)"
  if ! is_done 7; then
    local over=("data.processed_dirs=['$WS/crops-a']" "data.split_file=$WS/crops-a/crops_split.json")
    [ "$SMOKE" = 1 ] && over+=("model.crop={margin_mm: 2.5, crop_faces: 1500}" data.target_faces=1500)
    pilot a "$CODE/configs/candidate_a_refiner.yaml" "${over[@]}"
    mark_done 7
  fi

  step 8 "Пілот B: point transformer ($budget хв)"
  if ! is_done 8; then
    pilot b "$CODE/configs/candidate_b_pt.yaml" "data.processed_dirs=['$DATA/processed']" "data.split_file=$split"
    mark_done 8
  fi

  step 9 "Пілот базового рецепту на тому ж розбитті ($budget хв)"
  if ! is_done 9; then
    if [ "$BASELINE_PILOT" = 1 ]; then
      pilot base "$CODE/configs/meshsegnet_teeth3ds_personal.yaml" "data.processed_dirs=['$DATA/processed']" \
        "data.split_file=$split" "experiment=baseline_recipe_pilot"
    else
      echo "  пропущено (BASELINE_PILOT=0)"
    fi
    mark_done 9
  fi

  step 10 "Ранній погляд: 72 тестові скани (не вердикт)"
  if ! is_done 10; then
    mkdir -p "$RUN/early"
    if [ "$SMOKE" = 1 ]; then
      head -n 4 "$RUN/lists/official_test.txt" >"$RUN/early/list.txt"
    else
      { cat "$CODE/docs/phase2/slices/frame_failures.txt"; awk 'NR % 12 == 1' "$CODE/docs/phase2/slices/frame_ok.txt"; } \
        | sort -u >"$RUN/early/list.txt"
    fi
    local src=(--data-root "$DATA/raw" --zips "$DATA"/zips/*.zip)
    report "$RUN/early/base.txt" $DS bench --list "$RUN/early/list.txt" --checkpoint "$CKPT" --mode dentalseg "${src[@]}" --out "$RUN/early/teeth3ds_v1"
    report "$RUN/early/a.txt" $DS bench --list "$RUN/early/list.txt" --checkpoint "$CKPT" --refiner "$RUN/pilot_a/model.pt" --mode dentalseg "${src[@]}" --out "$RUN/early/cand_a"
    report "$RUN/early/b.txt" $DS bench --list "$RUN/early/list.txt" --checkpoint "$RUN/pilot_b/model.pt" --mode dentalseg "${src[@]}" --out "$RUN/early/cand_b"
    local m
    for m in cand_a cand_b; do
      report "$RUN/early/compare_$m.txt" $DS compare "$RUN/early/teeth3ds_v1/per_scan.csv" "$RUN/early/$m/per_scan.csv" \
        --out "$RUN/early/compare_$m.md" --slices "$CODE/docs/phase2/slices" --baseline-name teeth3ds_v1 --candidate-name "$m"
    done
    mark_done 10
  fi

  step 11 "D-44: teeth3ds_v1 на всіх 600 з другим проходом по різцях"
  if ! is_done 11; then
    if [ "$D44" = 1 ]; then
      local lst="$RUN/lists/official_test.txt"
      [ "$SMOKE" = 1 ] && lst="$RUN/early/list.txt"
      report "$RUN/d44.txt" $DS bench --list "$lst" --checkpoint "$CKPT" --mode dentalseg --midline-pass central_area_median \
        --data-root "$DATA/raw" --zips "$DATA"/zips/*.zip --out "$RUN/d44_second_pass"
      [ "$SMOKE" = 1 ] || report "$RUN/d44_slices.txt" $DS slice-report --per-scan "$RUN/d44_second_pass/per_scan.csv" \
        --slices "$CODE/docs/phase2/slices" --out "$RUN/d44_second_pass/slices.md"
    else
      echo "  пропущено (D44=0)"
    fi
    mark_done 11
  fi

  step 12 "Архів результатів"
  $DS privacy-scan "$RUN" --out "$RUN/privacy_scan.md" >/dev/null 2>&1 || true
  head -n 3 "$RUN/privacy_scan.md" | tail -n 1 || true
  package "$RESULT"
  package_models
  mark_done 12
  trap - ERR
  echo
  echo "=================================================================="
  echo "ГОТОВО за $(( ($(date +%s) - t0) / 60 )) хв. Результати: $RESULT"
  local f
  for f in a b base; do
    [ -f "$RUN/pilot_${f}_metrics.csv" ] && echo "пілот $f: $(tail -n 1 "$RUN/pilot_${f}_metrics.csv" | cut -d, -f1,5,9)"
  done
  echo "1) JupyterLab: права кнопка -> Download на results_phase2_run2.zip і models_phase2_run2.zip"
  echo "2) results_phase2_run2.zip надішліть у чат; models_phase2_run2.zip збережіть на Mac"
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
  *) echo "usage: $0 [start|status|stop|restart]"; exit 2 ;;
esac
