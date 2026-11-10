#!/usr/bin/env bash
# dental-seg Phase 2, pod run 2-3 (D-57; approved 9.11.2026, G-44: about 8.5 h) - one command, safe to re-run.
# Candidate B's full training, B and teeth3ds_v1 on all 600 official test scans with the same code on the same pod,
# their comparison (T-20 margins, frozen slices), the edge-case suite on both, the jaw rule's independent test on
# Poseidon3D (main_v1, its 34 test models) and two renders. No clinic data. Teeth3DS+ (CC BY-NC-ND 4.0) is used
# under Udini's permission; Poseidon3D under CC BY 4.0.
#
#   cd /workspace && bash dental-seg/scripts/runpod_phase2_run3.sh          # start, or re-attach
#   bash dental-seg/scripts/runpod_phase2_run3.sh status | stop | restart
#   SMOKE=1 bash scripts/runpod_phase2_run3.sh _pipeline                    # local test on synthetic data (CPU)
#
# Steps: 1 environment  2 self-tests  3 Teeth3DS+ data  4 import and preprocessing for training
# 5 scan lists; the leakage check on all 600 test scans (those the import excluded fingerprinted from the zips);
#   the K-24 candidate split rebuilt with every fingerprint - it must equal docs/phase2/splits/split.json, or differ
#   only as the fingerprints the frozen split lacked explain (then it replaces it); the frozen slices rebuilt and
#   compared (a report, never a stop)
# 6 candidate B: full training on the candidate split, TRAIN_MIN minutes (default 240; it resumes after a break)
# 7 B on the 600 through the pipeline (leakage assertion against its training split first)
# 8 teeth3ds_v1 on the 600 through the pipeline, same code (leakage assertion first)
# 9 comparison B vs teeth3ds_v1 (600 / 591 / clean / frozen slices, T-20), the 9 added scans per scan (K-26), the
#   packaged jaw check on both models' predictions (correct names and swapped copies)
# 10 edge-case suite on both models: the generated rows and EC-07 (EDGE=0 skips)          | a failure here or in
# 11 Poseidon3D: main_v1 on its 34 test models, the jaw rule's independent test (D-43;     | 10-12 is recorded and
#    POSEIDON=0 skips)                                                                     | the run goes on
# 12 renders of DG27PDD4_upper and 0IU0UV8E_upper (CONV-05 leftovers)                     |
# 13 results archive (with the privacy scan of its files) and B's model. A step that is done is skipped on a re-run.
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_phase2_run3.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/phase2-run3}"
GATE="${GATE_RUN:-$WS/phase1-gate-run}"
DATA="${DATA_DIR:-$WS/teeth3ds-data}"
P3="${P3_DATA:-$WS/poseidon-data}"       # Poseidon3D (CC BY 4.0), as in the Phase 1 gate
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
TRAIN_MIN="${TRAIN_MIN:-240}"
EDGE="${EDGE:-1}"
POSEIDON="${POSEIDON:-1}"
ALLOW=(--allow-patient-overlap "official Teeth3DS+ split is per scan (D-34)"
       --allow-content-duplicates "official Teeth3DS+ split holds the same scan under two IDs (G-25)")
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
DS="$PY -m dentalseg.cli"
CKPT="$CODE/models/teeth3ds_v1.pt"
CKPT_MAIN="$CODE/models/main_v1.pt"
JAWM="$CODE/src/dentalseg/data/jawcheck_v1.json"    # the pipeline's packaged jaw check (G-38, G-42)
RESULT="$WS/results_phase2_run3.zip"
MODELS="$WS/models_phase2_run3.zip"
mkdir -p "$RUN" "$DATA"

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null || return 1
  grep -qa "runpod_phase2_run3.sh" "/proc/$pid/cmdline" 2>/dev/null && grep -qa "_pipeline" "/proc/$pid/cmdline" \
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
  if is_done 13; then
    echo "Запуск 2-3 уже завершено: $RESULT"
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
    grep -E '^\[(step|epoch|[0-9]+/[0-9]+)' "$LOG" | tail -n 3 || true
  elif is_done 13; then
    echo "Завершено. Результати: $RESULT"
  else
    echo "Не запущено. Останні рядки журналу:"
    tail -n 8 "$LOG" 2>/dev/null || echo "(журналу ще немає)"
  fi
}

cmd_stop() {
  if pid="$(running_pid)"; then
    kill -TERM -- "-$(ps -o pgid= "$pid" | tr -d ' ')" 2>/dev/null || kill -TERM "$pid"
    echo "Зупинено. Повторний запуск продовжить з того ж місця (навчання B — з останньої епохи)."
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
        if len(rel.parts) > 2 and rel.parts[0].startswith("edge_") and rel.parts[1] == "docs":
            continue                                    # per-case documents of the edge-case suite (large)
        z.write(p, Path("results_phase2_run3") / rel)
print(f"{out} ({out.stat().st_size / 1e6:.1f} MB)")
PYEOF
}

package_models() {  # B's exported model: the user's pods are erased when they stop (G-41)
  "$PY" - "$RUN" "$MODELS" <<'PYEOF'
import sys, zipfile
from pathlib import Path
run, out = Path(sys.argv[1]), Path(sys.argv[2])
models = sorted(run.glob("cand_b/cand_b.pt"))
if models:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for p in models:
            z.write(p, Path("models_phase2_run3") / p.relative_to(run))
    print(f"{out} ({out.stat().st_size / 1e6:.1f} MB, {len(models)} model)")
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
  echo "Завантажте його (JupyterLab: права кнопка -> Download) і надішліть у чат; models_phase2_run3.zip, якщо є, теж."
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

ctx() {  # shared by the pipeline and the extras (steps 10-12 run as child processes)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 24 ] && nw=24
  faces=16000; budget="$TRAIN_MIN"
  SL="$CODE/docs/phase2/slices"                  # the frozen slices (D-47)
  lst="$RUN/lists/official_test.txt"             # the benchmark list: all 600
  if [ "$SMOKE" = 1 ]; then
    faces=3000; budget=1
    SL="$RUN/slices_rebuilt"                     # synthetic names: the slices rebuilt from this run's import
    lst="$RUN/lists/smoke_test.txt"
  fi
  src=(--data-root "$DATA/raw" --zips "$DATA"/zips/*.zip)
  idx="$RUN/leakage/index.csv"
  split="$RUN/split/split.json"                  # the frozen split, or the one with every fingerprint replacing it
}

extra() {  # $1 = sub-command of this script; its failure is recorded and the run goes on
  local rc=0
  bash "$SELF" "$@" || rc=$?
  if [ "$rc" != 0 ]; then
    echo "  НЕ ВДАЛОСЯ ($*, код $rc): решту запуску це не зачіпає; подробиці — вище в журналі"
    echo "$* failed (exit $rc)" >>"$RUN/extras_failed.txt"
  fi
}

cmd_edge() {  # $1 = teeth3ds_v1 | cand_b
  ctx
  local m="$1" ck per=() out="$RUN/edge_$1" rc=0
  ck="$CKPT"; [ "$m" = cand_b ] && ck="$RUN/cand_b/cand_b.pt"
  [ "$SMOKE" = 1 ] && per=(--bases-per-ec 1)
  $DS edge-suite --slices "$SL" --bases test_591 --ec EC-24,EC-25,EC-18,EC-23,EC-20,EC-07 "${per[@]}" \
    --checkpoint "$ck" "${src[@]}" --out "$out" >"$RUN/edge_$m.log" 2>&1 || rc=$?
  # the per-case documents label every vertex (large): they stay on the pod, out of the results archive, whether
  # the suite finished or not (run 2-3: a crash left 2 GB of them in the archive)
  if [ -d "$out/docs" ]; then
    mkdir -p "$WS/edge-docs"
    rm -rf "$WS/edge-docs/$m"
    mv "$out/docs" "$WS/edge-docs/$m"
  fi
  rmdir "$out/meshes" 2>/dev/null || true
  if [ "$rc" != 0 ]; then
    tail -n 20 "$RUN/edge_$m.log"
    return "$rc"
  fi
  tail -n 16 "$out/edge_suite.md"
}

cmd_poseidon() {  # the jaw rule's independent test (D-43): main_v1, the pipeline's model for models with a base
  ctx
  local M="$RUN/poseidon3d" trc=0 lrc=0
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
  # main_v1's split rebuilt the way runpod_main.sh made it (Teeth3DS+ import split + Poseidon3D x3), as in the gate
  $AS merge-splits --split "$RUN/import/split.json" --split "$M/import_poseidon3d/split.json:$P3_REPEAT" \
    --out "$M/split_rebuilt.json"
  local exp=(--expect "$MAIN_SPLIT_N")
  [ "$SMOKE" = 1 ] && exp=()
  $DS training-split --checkpoint "$CKPT_MAIN" --rebuilt "$M/split_rebuilt.json" "${exp[@]}" \
    --out "$M/train_split.json" >"$M/split_check.txt" 2>&1 || trc=$?
  cat "$M/split_check.txt"
  [ "$trc" = 0 ] || [ "$trc" = 2 ] || return "$trc"
  [ "$trc" = 2 ] && echo "УВАГА: розподіл main_v1 не збігся з записаними кількостями $MAIN_SPLIT_N: список тестових моделей Poseidon3D може бути не той" | tee -a "$M/split_check.txt"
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
  report "$M/bench_main_v1.txt" $DS bench --list "$M/pos_test.txt" --checkpoint "$CKPT_MAIN" --mode dentalseg \
    --data-root "$P3/raw" --train-split "$M/eval_split.json" --leakage-index "$M/index.csv" --out "$M/bench_main_v1"
  report "$M/jaw_eval.txt" $DS jaw-eval --model "$JAWM" --features "$M/bench_main_v1/jaw_features.csv" \
    --out "$M/jaw_eval"
}

cmd_renders() {  # two scans the run 2-1 analysis asked to see (DG27PDD4_upper contradicts its name even on its ground truth)
  ctx
  if [ "$SMOKE" = 1 ]; then
    { echo "name,reasons"; head -n 2 "$RUN/lists/official_test.txt" | sed 's/$/,smoke test/'; } >"$RUN/renders_list.csv"
  else
    printf '%s\n' "name,reasons" "DG27PDD4_upper,jaw check: contradicts its name on ground-truth features (run 2-1)" \
      "0IU0UV8E_upper,left over from the run 2-1 analysis" >"$RUN/renders_list.csv"
  fi
  report "$RUN/renders.txt" $DS frame-diagnostics --list "$RUN/renders_list.csv" "${src[@]}" --workers 2 \
    --out "$RUN/renders"
}


cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  local t0 dev
  ctx
  t0=$(date +%s)
  dev=cuda
  [ "$SMOKE" = 1 ] && dev=cpu
  local note="Teeth3DS+ only (CC BY-NC-ND 4.0; used under Udini's written permission, docs/licenses.md); K-24 candidate split (docs/phase2/splits/split.json); Phase 2 candidate B, not a product model before the Phase 2 gate"
  echo "=================================================================="
  echo "dental-seg Phase 2, run 2-3: candidate B (SMOKE=$SMOKE, training $budget min, device $dev)"
  echo "Teeth3DS+: CC BY-NC-ND 4.0; використання — за дозволом Udini (docs/licenses.md). Poseidon3D: CC BY 4.0."
  echo "Даних клініки тут немає."
  echo "=================================================================="

  step 1 "Середовище"
  if ! "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib" 2>/dev/null; then
    "$PY" -m pip install -q -e "$CODE[dev]" 2>&1 | grep -v -i warning || true
    "$PY" -c "import dentalseg" 2>/dev/null || "$PY" -m pip install -q --break-system-packages -e "$CODE[dev]"
    "$PY" -c "import dentalseg, alignerseg, torch, scipy, trimesh, jsonschema, matplotlib"
  fi
  [ -f "$CKPT" ] || { echo "немає models/teeth3ds_v1.pt у теці коду (у git ваг немає: їх докладають в архів окремо)"; false; }
  if [ "$POSEIDON" = 1 ] && [ ! -f "$CKPT_MAIN" ]; then
    echo "немає models/main_v1.pt у теці коду: він потрібен для кроку 11 (Poseidon3D). Докладіть його або POSEIDON=0."
    false
  fi
  {
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
    "$PY" -c "import sys, torch, dentalseg; print('python', sys.version.split()[0], '| torch', torch.__version__, '| cuda', torch.cuda.is_available(), '| dental-seg', dentalseg.__version__)"
    echo "cpus $(nproc) | workers $nw"
    sha256sum "$CKPT" "$CKPT_MAIN" 2>/dev/null | sed "s#$CODE/##" || true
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

  step 4 "Імпорт Teeth3DS+ і навчальні дані (16000 граней)"
  if ! is_done 4; then
    local prev=""
    for d in "$WS/phase2-run2/import" "$WS/phase2-run1/import" "$GATE/import"; do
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
      echo "  навчальні дані (preprocess) уже на томі: $DATA/processed"
    fi
    mark_done 4
  fi

  step 5 "Списки, перевірка витоку, розбиття кандидатів (K-24) і заморожені зрізи"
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
    [ -f "$idx" ] || { [ -f "$WS/phase2-run2/leakage/index.csv" ] && cp "$WS/phase2-run2/leakage/index.csv" "$idx"; } || true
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
    # the frozen slices (D-47) rebuilt from this run's import: a report of any drift, never a stop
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

  step 6 "Кандидат B: повне навчання ($budget хв)"
  if ! is_done 6; then
    local out="$RUN/cand_b" smoke=()
    mkdir -p "$out"
    [ "$SMOKE" = 1 ] && smoke=(train.epochs=2 train.batch_size=2 train.amp=none train.num_workers=0 data.target_faces=3000)
    if [ ! -f "$out/cand_b.pt" ] && [ -f "$MODELS" ]; then
      # a new pod after a failure past this step: B's model from the downloaded models_phase2_run3.zip, if put here
      "$PY" - "$MODELS" "$out/cand_b.pt" <<'PYEOF'
import sys, zipfile
from pathlib import Path
name = "models_phase2_run3/cand_b/cand_b.pt"
with zipfile.ZipFile(sys.argv[1]) as z:
    if name in z.namelist():
        Path(sys.argv[2]).write_bytes(z.read(name))
        print(f"модель B узято з {Path(sys.argv[1]).name}: навчання не повторюється")
PYEOF
    fi
    if [ ! -f "$out/cand_b.pt" ]; then
      # a re-run after a break resumes from the last epoch (train/last.pt) with the same budget
      $AS train --config "$CODE/configs/candidate_b_pt.yaml" "data.processed_dirs=['$DATA/processed']" \
        "data.split_file=$split" "train.out_dir=$out/train" "train.time_budget_minutes=$budget" \
        "train.max_minutes=$((budget + 30))" "train.num_workers=$nw" "${smoke[@]}" 2>&1 | tee -a "$out.log"
      $AS export-model --checkpoint "$out/train/best.pt" --out "$out/cand_b.pt.part" --licence-note "$note"
      mv -f "$out/cand_b.pt.part" "$out/cand_b.pt"
    fi
    if [ -f "$out/train/metrics.csv" ]; then
      cp "$out/train/metrics.csv" "$RUN/cand_b_metrics.csv"
    else
      echo "  кривої навчання тут немає: вона в архіві запуску, що навчив цю модель"
    fi
    { grep -E "^\[(gpu|budget|model|data|resume|stop)\]" "$out.log" || true
      echo "model sha256 $(sha256sum "$out/cand_b.pt" | cut -d' ' -f1) bytes $(stat -c %s "$out/cand_b.pt")"
    } | tee "$RUN/cand_b_facts.txt"
    mark_done 6
  fi

  step 7 "B на $(grep -c . "$lst") тестових сканах через конвеєр"
  if ! is_done 7; then
    # B was trained on the candidate split: names and content must be disjoint from the test list (K-24); the
    # official per-scan split keeps patients in both parts (D-34)
    report "$RUN/bench_b.txt" $DS bench --list "$lst" --checkpoint "$RUN/cand_b/cand_b.pt" --mode dentalseg "${src[@]}" \
      --train-split "$split" --allow-patient-overlap "official Teeth3DS+ split is per scan (D-34)" \
      --leakage-index "$idx" --out "$RUN/bench_b"
    report "$RUN/bench_b_slices.txt" $DS slice-report --per-scan "$RUN/bench_b/per_scan.csv" --slices "$SL" \
      --out "$RUN/bench_b/slices.md"
    mark_done 7
  fi

  step 8 "teeth3ds_v1 на тих самих сканах, тим самим кодом"
  if ! is_done 8; then
    report "$RUN/bench_base.txt" $DS bench --list "$lst" --checkpoint "$CKPT" --mode dentalseg "${src[@]}" \
      --train-split "$RUN/import/split.json" "${ALLOW[@]}" --leakage-index "$idx" --out "$RUN/bench_base"
    report "$RUN/bench_base_slices.txt" $DS slice-report --per-scan "$RUN/bench_base/per_scan.csv" --slices "$SL" \
      --out "$RUN/bench_base/slices.md"
    mark_done 8
  fi

  step 9 "Порівняння B з teeth3ds_v1; 9 доданих сканів; перевірка щелепи на прогнозах"
  if ! is_done 9; then
    report "$RUN/compare_b.txt" $DS compare "$RUN/bench_base/per_scan.csv" "$RUN/bench_b/per_scan.csv" \
      --out "$RUN/compare_b.md" --slices "$SL" --baseline-name teeth3ds_v1 --candidate-name cand_b
    "$PY" - "$RUN/lists/official_test.txt" "$RUN/lists/accepted_test.txt" "$RUN/bench_base/per_scan.csv" \
      "$RUN/bench_b/per_scan.csv" "$RUN/added_9.md" <<'PYEOF' | tee "$RUN/added_9.txt"
import csv, sys
from pathlib import Path
off, acc = (set(Path(p).read_text().split()) for p in sys.argv[1:3])
rows = [{r["name"]: r for r in csv.DictReader(open(p, newline=""))} for p in sys.argv[3:5]]
added = sorted(off - acc)
keys = [("miou", "mIoU"), ("tooth_identification", "TIA"), ("all_correct", "all correct"), ("boundary_assd_mm", "ASSD mm")]
def val(r, k):
    try:
        return float(r[k])
    except (KeyError, TypeError, ValueError):
        return float("nan")
L = ["# The test scans the import excluded (K-26): teeth3ds_v1 -> cand_b", "",
     "| scan | " + " | ".join(h for _, h in keys) + " |", "|---|" + "---|" * len(keys)]
shown = 0
for n in added:
    a, b = rows[0].get(n), rows[1].get(n)
    if a is None or b is None:
        L.append(f"| {n} | not in this run's list |" + " |" * (len(keys) - 1))
        continue
    shown += 1
    L.append(f"| {n} | " + " | ".join(f"{val(a, k):.3f} -> {val(b, k):.3f}" for k, _ in keys) + " |")
Path(sys.argv[5]).write_text("\n".join(L) + "\n", encoding="utf-8")
print(f"test scans excluded by the import: {len(added)}; scored by both models: {shown} (added_9.md)")
PYEOF
    local m
    for m in base b; do
      report "$RUN/jaw_eval_$m.txt" $DS jaw-eval --model "$JAWM" --features "$RUN/bench_$m/jaw_features.csv" \
        --out "$RUN/jaw_eval_$m"
    done
    mark_done 9
  fi

  step 10 "Граничні випадки на обох моделях (згенеровані рядки й EC-07)"
  if ! is_done 10; then
    if [ "$EDGE" = 1 ]; then
      extra _edge teeth3ds_v1
      extra _edge cand_b
    else
      echo "  пропущено (EDGE=0)"
    fi
    mark_done 10
  fi

  step 11 "Poseidon3D: main_v1 на тестових моделях і правило щелепи (D-43)"
  if ! is_done 11; then
    if [ "$POSEIDON" = 1 ]; then
      extra _poseidon
    else
      echo "  пропущено (POSEIDON=0)"
    fi
    mark_done 11
  fi

  step 12 "Рендери двох сканів (CONV-05)"
  if ! is_done 12; then
    extra _renders
    mark_done 12
  fi

  step 13 "Архів результатів"
  $DS privacy-scan "$RUN" --out "$RUN/privacy_scan.md" >/dev/null 2>&1 || true
  head -n 3 "$RUN/privacy_scan.md" | tail -n 1 || true
  package "$RESULT"
  package_models
  mark_done 13
  trap - ERR
  echo
  echo "=================================================================="
  echo "ГОТОВО за $(( ($(date +%s) - t0) / 60 )) хв. Результати: $RESULT"
  [ -f "$RUN/cand_b_metrics.csv" ] && echo "B, остання епоха: $(tail -n 1 "$RUN/cand_b_metrics.csv" | cut -d, -f1,5)"
  grep -m 1 -E "Not worse failed on|No metric failed its not-worse test" "$RUN/compare_b.md" 2>/dev/null || true
  if [ -s "$RUN/extras_failed.txt" ]; then
    echo "Не вдалося (решта результатів є):"; sed 's/^/  /' "$RUN/extras_failed.txt"
  fi
  echo "1) JupyterLab: права кнопка -> Download на results_phase2_run3.zip і models_phase2_run3.zip"
  echo "2) results_phase2_run3.zip надішліть у чат; models_phase2_run3.zip (модель B) збережіть на Mac"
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
  _edge) cmd_edge "$2" ;;
  _poseidon) cmd_poseidon ;;
  _renders) cmd_renders ;;
  *) echo "usage: $0 [start|status|stop|restart]"; exit 2 ;;
esac
