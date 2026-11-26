#!/usr/bin/env bash
# CBCT segmentation model on RunPod: ToothFairy3 (77 classes, pulp of every tooth) -> nnU-Net ResEnc L
# without left-right mirroring.
#
#   cd /workspace && bash dental-ct/scripts/runpod_ct.sh            # start, or re-attach to the log
#   bash dental-ct/scripts/runpod_ct.sh status                      # short status (of the run started last)
#   bash dental-ct/scripts/runpod_ct.sh stop                        # stop (resumable)
#   PURPOSE=product TEST_LIST=s_int.txt TEST_LIST_SHA256=... bash dental-ct/scripts/runpod_ct.sh check   # may it start?
#   bash dental-ct/scripts/runpod_ct.sh vars                        # the dataset ID, run folder and file names
#   One pipeline per workspace: a second start while one runs re-attaches to it (or refuses if another was asked).
#
# The run continues in the background when the browser or terminal is closed.  Finished steps are
# skipped on a re-run, and training resumes from its last checkpoint.
#   1 environment  2 self-tests  3 data (downloaded from ditto.ing.unimore.it with your account:
#     the portal e-mails the download link - the script requests it and asks you to paste it)
#   4 import + checks (orientation fixed by anatomy)  5 nnU-Net planning and preprocessing
#   6 training (time budget)  7 validation metrics  8 model + results archive
#
# Settings (environment variables):
#   DATASET=toothfairy3  532 CBCT, 77 classes with pulp (CC BY-NC-SA 4.0); dataset 602 / 502  [default]
#   DATASET=toothfairy2  480 CBCT, 42 classes (CC BY-SA); dataset 601 / 501
#   PURPOSE=personal  research weights (separate dataset ID 602/601, folders and file names)  [default]
#   PURPOSE=product   product weights, ToothFairy3 only (phase 4, section 3.2: ToothFairy2's volumes are ToothFairy3's
#                     sets P and F under other IDs): only with TEST_LIST, its TEST_LIST_SHA256 and the record of the
#                     owners' written permission filled in docs/licences.md; trained from scratch (no
#                     DENTALCT_INIT_CHECKPOINT) - dental-ct audit of 17.11.2026, P1-09, P2-07
#   TEST_LIST=        file with the case IDs held out for testing (S-INT of phase 4): they leave the training data
#                     (imagesTs), nnU-Net's planning included; TEST_LIST_SHA256= the sha256 the list was sealed with
#                     (required for product, checked whenever given). A run keeps the list it was split with: another
#                     list needs a new run (the script refuses to mix them)
#   BUDGET_H=36       training hours (epochs are fitted to the budget; 1000 epochs at most)
#   SESSION_H=        stop this session after N hours (resume later with the same command)
#   DITTO_USER= DITTO_PASSWORD=   your account on ditto.ing.unimore.it; asked in the terminal when
#                     the dataset is not on the volume yet, used only to sign in, never saved
#   DITTO_FILE_URL=   the download link from ditto's e-mail (asked in the terminal when needed;
#                     several links separated by spaces), or the address of the archive
#   DL_CONNECTIONS=4  parallel connections of the download (resumable)
#   DATA_URL=         direct download link of the dataset zip (if the site gives one)
#   PLANNER=nnUNetPlannerResEncL   nnU-Net planner (ResEnc L needs a GPU with >= 24 GB)
#   N_VAL= N_VAL_FULL=             validation cases (full field of view among them); default: training_split of
#                                  configs/thresholds.yaml (20 and 6)
#   nnUNet_n_proc_DA=   data-augmentation processes (default: free cores, 12..24, ~5 GB RAM each)
#   WORKSPACE=/workspace   SMOKE=1 (dry run on synthetic phantoms, CPU is fine; personal only; it installs nothing
#                     unless SMOKE_INSTALL=1 - the Python it runs with must have dentalct, nnunetv2, torch and pytest)
#   ALLOW_EPHEMERAL=1   run even when /workspace is not a separate volume (Stop then wipes it all)
#
# The pod needs a Volume Disk (>= 150 GB, mounted at /workspace), not just a big Container Disk:
# Stop clears the container disk, and with it the dataset, the model and the results.  The script
# refuses to start otherwise.  Download results_*.zip and model_*.zip before stopping the pod.
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_ct.sh"
WS="${WORKSPACE:-/workspace}"
DATASET="${DATASET:-toothfairy3}"
SMOKE="${SMOKE:-0}"
case "$DATASET" in
  toothfairy3)
    SOURCE=toothfairy3; SCHEMA=v2-tf3; ID_PRODUCT=502; ID_PERSONAL=602; TAG=ct_tf3
    DITTO_PAGE="${DITTO_PAGE:-https://ditto.ing.unimore.it/toothfairy3/}"; DITTO_NAME="${DITTO_NAME:-}" ;;
  toothfairy2)
    SOURCE=toothfairy2; SCHEMA=v1; ID_PRODUCT=501; ID_PERSONAL=601; TAG=ct_tf2
    DITTO_PAGE="${DITTO_PAGE:-https://ditto.ing.unimore.it/toothfairy2/}"
    DITTO_NAME="${DITTO_NAME:-ToothFairy2_Dataset.zip}" ;;
  *) echo "DATASET має бути toothfairy3 або toothfairy2 (зараз: $DATASET)"; exit 2 ;;
esac
PURPOSE_GIVEN="${PURPOSE:+yes}"
PURPOSE="${PURPOSE:-personal}"
TEST_LIST="${TEST_LIST:-}"
case "$PURPOSE" in
  product) want_id="$ID_PRODUCT" ;;
  personal) want_id="$ID_PERSONAL"; TAG="${TAG}_personal" ;;
  *) echo "PURPOSE має бути personal або product (зараз: $PURPOSE)"; exit 2 ;;
esac
# the dataset ID follows the purpose: product and personal weights never share a dataset, folder or file name
if [ -n "${DATASET_ID:-}" ] && [ "$DATASET_ID" != "$want_id" ]; then
  echo "DATASET_ID=$DATASET_ID не для PURPOSE=$PURPOSE ($SOURCE: $want_id); ID задає призначення - не змінюйте його"
  exit 2
fi
DATASET_ID="$want_id"
RUN="${RUN_DIR:-$WS/ct-run-$SOURCE-$PURPOSE}"
ACTIVE="$WS/ct-run-active"       # the run started last: status, stop and re-attach find it without PURPOSE
DATA="${DATA_DIR:-$WS/ct-data}"
SRC_DIR="$DATA/$SOURCE"
ZIPS="$DATA/zips/$SOURCE"
NN="$DATA/nnunet"
export nnUNet_raw="$NN/raw" nnUNet_preprocessed="$NN/preprocessed" nnUNet_results="$NN/results"
PLANNER="${PLANNER:-nnUNetPlannerResEncL}"
CONFIG="${CONFIG:-3d_fullres}"
FOLD="${FOLD:-0}"
TRAINER="${TRAINER:-nnUNetTrainer_DentalNoLR}"
BUDGET_H="${BUDGET_H:-36}"
N_VAL="${N_VAL:-}"            # empty: import-dataset takes training_split of configs/thresholds.yaml
N_VAL_FULL="${N_VAL_FULL:-}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
PY="${PYTHON:-python3}"
case "$PY" in
  /*) ;;
  */*) # a relative path: made absolute, refused when its folder is missing (recheck of stage 5 of the audit, R6)
    [ -d "$(dirname "$PY")" ] || { echo "PYTHON=$PY: теки $(dirname "$PY") немає (шлях рахується від $(pwd))"; exit 2; }
    PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")" ;;
  *) PY="$(command -v "$PY" 2>/dev/null || echo "$PY")" ;;
esac
# a Python that is not there stops every command here - not later, with an error that blames the test list (recheck 2
# of stage 5 of the audit)
[ -f "$PY" ] && [ -x "$PY" ] || { echo "PYTHON=$PY: такого виконуваного файлу немає"; exit 2; }
path_without() {   # $PATH without the folder $1
  local out="" p IFS=:
  for p in $PATH; do [ -n "$p" ] && [ "$p" != "$1" ] && out="${out:+$out:}$p"; done
  printf '%s' "$out"
}
# nnU-Net's commands of the same environment as $PY, before any other (audit P3-06: with PYTHON= outside PATH, step 5
# found none, or another environment's)
PY_BIN="$(dirname "$PY")"
case "$PY_BIN" in /*) PATH="$PY_BIN:$(path_without "$PY_BIN")"; export PATH ;; esac
DC="$PY -m dentalct.cli"
FETCH="$CODE/src/dentalct/fetch.py"     # standard library only: works before the install
TESTLIST="$CODE/src/dentalct/testlist.py"   # the test list's reader of import-dataset (standard library only)
if [ "$SMOKE" = "1" ]; then
  PLANNER="${SMOKE_PLANNER:-nnUNetPlannerResEncM}"; BUDGET_H=0; N_VAL=1; N_VAL_FULL=1
  export DENTALCT_MAX_EPOCHS="${DENTALCT_MAX_EPOCHS:-2}" DENTALCT_ITERS_PER_EPOCH=2 DENTALCT_VAL_ITERS=1
  export nnUNet_n_proc_DA="${nnUNet_n_proc_DA:-1}" nnUNet_def_n_proc="${nnUNet_def_n_proc:-1}"
fi
mkdir -p "$RUN" "$DATA" "$NN/raw" "$NN/preprocessed" "$NN/results"

plans_name() {   # planner -> plans identifier
  case "$1" in
    nnUNetPlannerResEncM) echo nnUNetResEncUNetMPlans ;;
    nnUNetPlannerResEncL) echo nnUNetResEncUNetLPlans ;;
    nnUNetPlannerResEncXL) echo nnUNetResEncUNetXLPlans ;;
    *) echo nnUNetPlans ;;
  esac
}
PLANS="$(plans_name "$PLANNER")"

is_pipeline() {   # is process $1 a pipeline of this script?  A pod restart reuses PIDs: the PID of an old run.pid may
                  # belong to Jupyter or sshd by now (recheck of stage 5 of the audit, R1)
  local args=""
  if [ -r "/proc/$1/cmdline" ]; then
    args="$(tr '\0' ' ' <"/proc/$1/cmdline" 2>/dev/null || true)"
  else
    args="$(ps -p "$1" -o args= 2>/dev/null || true)"
  fi
  case "$args" in *"${SELF##*/} _pipeline"*) return 0 ;; esac
  return 1
}

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF" 2>/dev/null || true)"
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && is_pipeline "$pid" && echo "$pid"
}

show_log() {
  echo "--- журнал (Ctrl+C закриває лише перегляд, робота продовжиться) ---"
  tail -n 40 --pid="$1" -f "$LOG" || true
}

check_volume() {   # results must survive a Stop: /workspace has to be a volume of its own
  [ "$SMOKE" = "1" ] && return 0
  [ "${ALLOW_EPHEMERAL:-0}" = "1" ] && return 0
  if command -v mountpoint >/dev/null 2>&1 && mountpoint -q "$WS"; then return 0; fi
  [ "$(stat -c %d "$WS")" != "$(stat -c %d "${ROOT_FS:-/}")" ] && return 0
  echo "УВАГА: $WS лежить на диску контейнера (Container Disk), а не на окремому томі."
  echo "Stop або перезапуск пода зітре все: скачаний набір, натреновану модель і результати."
  echo "Створіть под із Volume Disk >= 150 ГБ (змонтований у /workspace); Container Disk вистачить 30-50 ГБ."
  echo "Якщо все ж хочете тренувати так (і скачаєте результати до зупинки пода):"
  echo "  ALLOW_EPHEMERAL=1 bash $SELF"
  exit 4
}

check_purpose() {   # product weights: the sealed test list (S-INT) and the permission's record first (audit P1-09, P2-07)
  local sha="" n=0
  if [ "$SMOKE" = "1" ] && [ "$PURPOSE" = "product" ]; then
    echo "SMOKE=1 - сухий прогін на фантомах, лише PURPOSE=personal: гейтів продукту він не перевіряє"; exit 2
  fi
  if [ -n "$TEST_LIST" ]; then
    { [ -f "$TEST_LIST" ] && [ -r "$TEST_LIST" ]; } || { echo "TEST_LIST: файла $TEST_LIST немає або його не прочитати"; exit 2; }
    sha="$(sha256sum "$TEST_LIST" | cut -d' ' -f1)"
    # the IDs as import-dataset reads them (a byte-order mark alone is no ID, whatever the locale; recheck R2)
    n="$("$PY" -I "$TESTLIST" count "$TEST_LIST")" || { echo "TEST_LIST: список не прочитати як текст UTF-8"; exit 2; }
    if [ -n "${TEST_LIST_SHA256:-}" ] && [ "$sha" != "$(printf '%s' "$TEST_LIST_SHA256" | tr 'A-F' 'a-f')" ]; then
      echo "TEST_LIST: sha256 $sha, а список запечатано з $TEST_LIST_SHA256 - це не той список"; exit 2
    fi
    echo "[purpose] тестовий список: $n ID, sha256 $sha"
  fi
  [ "$PURPOSE" = "product" ] || { echo "[purpose] personal: дослідницькі ваги (датасет $DATASET_ID)"; return 0; }
  if [ "$SOURCE" != "toothfairy3" ]; then
    echo "PURPOSE=product - лише на ToothFairy3. Публічні томи ToothFairy2 є в ToothFairy3 (набори P і F) під іншими ID,"
    echo "тож відкладений тест S-INT, обраний з ToothFairy3, у ToothFairy2 знову потрапив би в навчання (фаза 4,"
    echo "розділ 3.2: ToothFairy2 окремо не використовуємо). На $SOURCE - PURPOSE=personal."; exit 2
  fi
  if [ -z "$TEST_LIST" ] || [ "$n" -lt 1 ]; then
    echo "PURPOSE=product: потрібен TEST_LIST - файл з ID випадків S-INT, хоч один (фаза 4, A55: продуктову модель"
    echo "навчають без них; список складають і запечатують до навчання). Без нього - PURPOSE=personal."; exit 2
  fi
  if [ -z "${TEST_LIST_SHA256:-}" ]; then
    echo "PURPOSE=product: потрібен TEST_LIST_SHA256 - sha256, з яким список запечатали до навчання (фаза 4, A52)."
    echo "sha256 цього файла: $sha - звірте його із записом печатки, а не копіюйте звідси."; exit 2
  fi
  if [ -n "${DENTALCT_INIT_CHECKPOINT:-}" ]; then
    echo "PURPOSE=product навчається з нуля: початкова модель (DENTALCT_INIT_CHECKPOINT) могла бачити S-INT."; exit 2
  fi
  if ! "$PY" -I "$CODE/scripts/licence_record.py" "$CODE/docs/licences.md" "$SOURCE"; then
    echo "PURPOSE=product: запис про письмовий дозвіл власників $SOURCE у docs/licences.md не заповнено (дата,"
    echo "від кого, що дозволено, «так» у полі «Лист дозволяє навчати модель для комерційного продукту», кого"
    echo "покриває, де оригінал). Доти - PURPOSE=personal."; exit 2
  fi
  echo "[purpose] product: датасет $DATASET_ID"
}

live_runs() {   # every pipeline of this workspace that is still running: "<run folder> <pid>" per line
  local f pid
  for f in "$WS"/ct-run-*/run.pid; do
    [ -f "$f" ] || continue
    pid="$(cat "$f" 2>/dev/null || true)"
    [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && is_pipeline "$pid" && echo "$(dirname "$f") $pid"
  done
  return 0
}

active_run() {   # the folder of the run started last, when neither PURPOSE nor RUN_DIR names another
  [ -z "$PURPOSE_GIVEN" ] && [ -z "${RUN_DIR:-}" ] && [ -f "$ACTIVE" ] || return 0
  local r; r="$(head -n 1 "$ACTIVE")"
  [ -d "$r" ] && echo "$r"
  return 0
}

switch_run() {   # status, stop and re-attach of the run started last (review of stage 5 of the audit, F5)
  RUN="$1"; LOG="$RUN/run.log"; PIDF="$RUN/run.pid"; TAG="$(sed -n 2p "$ACTIVE")"
}

cmd_start() {
  local r other
  r="$(active_run)"
  if [ -n "$r" ] && [ "$r" != "$RUN" ] && [ -n "$(live_runs | grep -F "$r " || true)" ]; then switch_run "$r"; fi
  if pid="$(running_pid)"; then
    echo "Запуск уже йде ($RUN, процес $pid). Показую журнал."
    show_log "$pid"; return
  fi
  other="$(live_runs | head -n 1)"
  if [ -n "$other" ]; then
    echo "У $WS уже йде інший запуск: ${other% *} (процес ${other##* }). Один под - один запуск."
    echo "Статус: bash $SELF status; зупинити: bash $SELF stop"; exit 2
  fi
  check_purpose
  if [ -f "$RUN/.done_8" ]; then
    echo "Попередній запуск завершено: $(ls -t "$WS"/results_${TAG}_[0-9]*.zip 2>/dev/null | head -1)"
    echo "Щоб почати з нуля: rm -rf $RUN  (дані в $DATA збережуться)"; return
  fi
  check_volume
  ask_ditto_login
  ask_ditto_link
  echo "Стартую у фоні. Журнал: $LOG"
  rm -f "$PIDF"
  printf '%s\n%s\n' "$RUN" "$TAG" >"$ACTIVE"
  setsid nohup bash "$SELF" _pipeline >>"$LOG" 2>&1 </dev/null &
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$PIDF" ] && break; sleep 1; done
  pid="$(cat "$PIDF" 2>/dev/null || true)"
  if [ -n "$pid" ]; then
    show_log "$pid"
  else      # it ended already (a refusal, or a finished step): run.pid goes with it
    echo "Запуск уже завершився. Останні рядки журналу:"; tail -n 20 "$LOG" 2>/dev/null || true
  fi
}

cmd_status() {
  local r; r="$(active_run)"
  [ -n "$r" ] && switch_run "$r"
  if pid="$(running_pid)"; then
    echo "Працює ($RUN, процес $pid), крок: $(cat "$RUN/.current_step" 2>/dev/null || echo '?')"
    grep -E '^\[(step|dataset|budget|download)\]|dentalct:|Epoch [0-9]+$|Pseudo dice|Current learning rate' "$LOG" | tail -n 6 || true
  elif [ -f "$RUN/.done_8" ]; then
    echo "Завершено ($RUN). Результати: $(ls -t "$WS"/results_${TAG}_[0-9]*.zip 2>/dev/null | head -1)"
  else
    echo "Не запущено ($RUN). Останні рядки журналу:"; tail -n 8 "$LOG" 2>/dev/null || echo "(журналу ще немає)"
  fi
}

cmd_stop() {
  local r; r="$(active_run)"
  [ -n "$r" ] && switch_run "$r"
  if pid="$(running_pid)"; then
    kill -TERM -- "-$(ps -o pgid= "$pid" | tr -d ' ')" 2>/dev/null || kill -TERM "$pid"
    echo "Зупинено ($RUN). Повторний запуск продовжить з останнього чекпоінта."
  else
    echo "Нічого не запущено ($RUN)."
  fi
}

cmd_vars() {   # what this run would be: the purpose decides the dataset ID, the folder and the file names
  echo "PURPOSE=$PURPOSE SOURCE=$SOURCE DATASET_ID=$DATASET_ID TAG=$TAG"
  echo "RUN=$RUN"
  echo "PY=$PY"
  echo "PATH_FIRST=${PATH%%:*}"
}

da_workers() {   # nnU-Net's data augmentation runs on the CPU: as many processes as cores and RAM allow
  [ -n "${nnUNet_n_proc_DA:-}" ] && return 0
  local ncpu q p mem_gb lim da
  ncpu="$(nproc 2>/dev/null || echo 12)"
  if [ -r /sys/fs/cgroup/cpu.max ]; then
    read -r q p < /sys/fs/cgroup/cpu.max || true
  elif [ -r /sys/fs/cgroup/cpu/cpu.cfs_quota_us ]; then
    q="$(cat /sys/fs/cgroup/cpu/cpu.cfs_quota_us)"; p="$(cat /sys/fs/cgroup/cpu/cpu.cfs_period_us 2>/dev/null || echo 100000)"
  fi
  case "${q:-max}" in max|-1|"") ;; *) [ "${p:-0}" -gt 0 ] && [ $(( q / p )) -ge 1 ] && [ $(( q / p )) -lt "$ncpu" ] && ncpu=$(( q / p )) ;; esac
  mem_gb="$(awk '/MemAvailable/ {printf "%d", $2 / 1048576}' /proc/meminfo 2>/dev/null || echo 60)"
  lim="$(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo max)"
  case "$lim" in max|"") ;; *) [ $(( lim / 1073741824 )) -lt "$mem_gb" ] && mem_gb=$(( lim / 1073741824 )) ;; esac
  da=$(( ncpu - 4 ))
  [ "$da" -gt 24 ] && da=24
  [ $(( mem_gb / 5 )) -lt "$da" ] && da=$(( mem_gb / 5 ))
  [ "$da" -lt 12 ] && da=12        # nnU-Net's own default; it never takes more than the CPU count
  export nnUNet_n_proc_DA="$da"
  echo "[train] процесів підготовки даних: $da (ядер $ncpu, вільної пам'яті ${mem_gb} ГБ)"
}

step() { echo "$1" >"$RUN/.current_step"; echo; echo "[step] $1 — $2  ($(date '+%H:%M'))"; }
is_done() { [ -f "$RUN/.done_$1" ]; }
mark_done() { touch "$RUN/.done_$1"; }

on_error() {
  local line="$1" now f
  now="$(cat "$RUN/.current_step" 2>/dev/null || true)"
  echo "[error] крок $now, рядок $line"
  local z="$WS/results_${TAG}_$(date +%Y%m%d_%H%M)_FAILED.zip"
  # selftest.txt too: a self-test that fails or prints no summary sends the user to it (recheck 2 of stage 5)
  "$PY" "$CODE/scripts/zipfiles.py" "$z" "$RUN" run.log import_report.txt selftest.txt metrics ditto || true
  echo "Архів для діагностики: $z — надішліть його в чат."
  if [ "$now" = 8 ]; then
    # a step 8 that failed leaves no archives without their checksums beside the next attempt's (recheck 2 of stage 5)
    for f in "${model_zip:-}" "${res:-}" "${stamp:+$WS/SHA256SUMS_${TAG}_$stamp.txt}"; do
      if [ -n "$f" ] && [ -f "$f" ]; then rm -f -- "$f"; echo "Неповний архів кроку 8 прибрано: $(basename "$f")"; fi
    done
  fi
  # background run (own process group): take nnU-Net's worker processes down with us
  if [ "$(ps -o pgid= $$ | tr -d ' ')" = "$$" ]; then kill -TERM -- "-$$" 2>/dev/null || true; fi
  exit 1
}

find_dataset_zips() {   # this dataset's archives: everything in zips/<dataset>/, or zips/*<dataset>*.zip
  local f
  for f in "$ZIPS"/*.zip "$DATA"/zips/*.zip; do
    [ -f "$f" ] || continue
    case "$f" in
      "$ZIPS"/*) echo "$f" ;;
      *) case "$(basename "$f" | tr 'A-Z' 'a-z')" in *"$SOURCE"*) echo "$f" ;; esac ;;
    esac
  done
}

find_dataset_zip() {
  find_dataset_zips | head -n 1 || true
}

have_dataset() {   # extracted on the volume, or an archive waiting to be extracted
  [ -n "$(find "$SRC_DIR" -maxdepth 4 -name dataset.json 2>/dev/null | head -1)" ] || [ -n "$(find_dataset_zip)" ]
}

ditto_check() { "$PY" -I "$FETCH" ditto-check --page "$DITTO_PAGE"; }

link_instructions() {   # ditto e-mails the download link
  echo
  echo "[data] ===== Потрібне посилання з листа ====="
  echo "[data] ditto надсилає посилання на скачування листом на пошту акаунта${DITTO_USER:+ ($DITTO_USER)}."
  echo "[data] 1) Відкрийте лист від ditto.ing.unimore.it (якщо його немає, перевірте «Спам»)."
  echo "[data] 2) Скопіюйте з нього посилання на скачування (можна й правою кнопкою в Gmail:"
  echo "[data]    обгортку google.com/url скрипт зніме сам)."
  echo "[data] 3) Запустіть у терміналі пода (лапки навколо посилання потрібні):"
  echo "[data]    DITTO_FILE_URL='посилання' bash $SELF"
}

link_ok() {   # a pasted link, checked without opening it: Gmail/Outlook wrapper removed,
              # links that are not downloads (unsubscribe, logout...) refused
  "$PY" -I "$FETCH" link-check --url "$1"
}

ask_ditto_link() {   # ditto e-mails the download link: request it now and have it pasted here
  [ "$SMOKE" = "1" ] && return 0
  have_dataset && return 0
  [ -n "${DATA_URL:-}" ] && return 0
  if [ -n "${DITTO_FILE_URL:-}" ]; then
    link_ok "$DITTO_FILE_URL" && return 0
    echo "Перевірте DITTO_FILE_URL: потрібне посилання на скачування з листа ditto."
    exit 3
  fi
  { [ -n "${DITTO_USER:-}" ] && [ -n "${DITTO_PASSWORD:-}" ]; } || return 0
  [ -t 0 ] || return 0      # no terminal: step 3 requests the e-mail and stops with instructions
  local rc=0 link attempt f
  for f in "$ZIPS"/.*.link.part.json; do
    if [ -f "$f" ] && grep -q '"url"' "$f"; then
      echo "Є незавершене скачування: продовжу за попереднім посиланням з листа."
      return 0
    fi
  done
  echo "Шукаю архів на сторінці датасету..."
  "$PY" -I "$FETCH" ditto-prepare --page "$DITTO_PAGE" ${DITTO_NAME:+--name "$DITTO_NAME"} \
      --debug-dir "$RUN/ditto" || rc=$?
  case $rc in
    0) return 0 ;;          # the archive is on the page: step 3 downloads it
    5) echo "[data] сайт зараз недоступний: скачування спробує ще раз у фоні."; return 0 ;;
    6) echo
       echo "ditto надіслав посилання на скачування листом на пошту акаунта ($DITTO_USER)."
       echo "Лист зазвичай приходить за кілька хвилин; якщо його немає, перевірте «Спам»." ;;
    *) echo
       echo "Скрипт не знайшов архіву. Відкрийте $DITTO_PAGE у браузері, увійдіть і натисніть"
       echo "кнопку завантаження: прийде лист із посиланням (або почнеться скачування - тоді"
       echo "скопіюйте адресу файлу зі списку завантажень браузера)." ;;
  esac
  echo "Скопіюйте посилання з листа і вставте його сюди (Enter без посилання - вийти)."
  echo "Копіювати можна й правою кнопкою в Gmail: обгортку google.com/url скрипт зніме сам."
  for attempt in 1 2 3; do
    read -r -p "Посилання з листа: " link || link=""
    link="$(printf '%s' "$link" | tr -d '\r' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
    if [ -z "$link" ]; then
      echo "Вихід, нічого не запущено. Коли матимете посилання:"
      echo "  DITTO_FILE_URL='посилання' bash $SELF"
      exit 3
    fi
    if link_ok "$link"; then
      DITTO_FILE_URL="$link"; export DITTO_FILE_URL; return 0
    fi
    echo "Спробуйте ще раз."
  done
  exit 3
}

ask_ditto_login() {   # the download in step 3 runs in the background: get the account now
  [ "$SMOKE" = "1" ] && return 0
  have_dataset && return 0
  [ -n "${DATA_URL:-}" ] && return 0
  local rc attempt
  if [ -n "${DITTO_USER:-}" ] && [ -n "${DITTO_PASSWORD:-}" ]; then
    export DITTO_USER DITTO_PASSWORD
    rc=0; ditto_check || rc=$?
    case $rc in
      0) return 0 ;;
      5) echo "[data] сайт зараз недоступний: скачування спробує ще раз у фоні."; return 0 ;;
    esac
    unset DITTO_PASSWORD
  fi
  if [ ! -t 0 ]; then
    echo "Датасету ще немає на томі. Задайте DITTO_USER і DITTO_PASSWORD (акаунт на"
    echo "ditto.ing.unimore.it) або покладіть архів у $ZIPS/."
    exit 3
  fi
  echo "Датасету $SOURCE ще немає на томі: скрипт скачає його сам з ditto.ing.unimore.it."
  echo "Потрібен ваш акаунт там (реєстрація: https://ditto.ing.unimore.it/register/)."
  echo "Пароль ніде не зберігається: він потрібен лише для входу на сайт під час скачування."
  echo "Після входу сайт надішле посилання на скачування листом - його треба буде вставити сюди."
  for attempt in 1 2 3; do
    read -r -p "Логін: " DITTO_USER
    read -r -s -p "Пароль (не відображається): " DITTO_PASSWORD; echo
    export DITTO_USER DITTO_PASSWORD
    rc=0; ditto_check || rc=$?
    case $rc in
      0) return 0 ;;
      5) echo "[data] сайт зараз недоступний: скачування спробує ще раз у фоні."; return 0 ;;
    esac
  done
  echo "Не вдалося увійти. Перевірте логін і пароль на https://ditto.ing.unimore.it/login/"
  echo "(і що акаунт активовано листом із сайту), потім запустіть скрипт ще раз."
  exit 2
}

import_dataset() {   # step 4: the import, with the test list (S-INT) when the run has one (audit P1-09)
  local workers=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 ))
  [ "$workers" -gt 16 ] && workers=16
  # the dry run's phantoms are stored like the real set (TF3: RPI).  The CLI asks the permission's record again: this
  # checkout's docs/licences.md, the file check_purpose read, whatever DENTALCT_LICENCES_MD says (recheck R7)
  env -u DENTALCT_LICENCES_MD $DC import-dataset --source "$SOURCE" --src "$SRC_DIR" --raw "$nnUNet_raw" \
      --purpose "$PURPOSE" --dataset-id "$DATASET_ID" --schema "$SCHEMA" --workers "$workers" \
      ${N_VAL:+--n-val "$N_VAL"} ${N_VAL_FULL:+--n-val-full "$N_VAL_FULL"} --fix-flips ${TEST_LIST:+--test-list "$TEST_LIST"}
}

check_applied_test_list() {   # the dataset was split with this run's test list (review of stage 5 of the audit, F3)
  local want=none have
  [ -n "$TEST_LIST" ] && want="$(sha256sum "$TEST_LIST" | cut -d' ' -f1)"
  have="$("$PY" -c 'import json, sys; print(json.load(open(sys.argv[1])).get("test_list_sha256") or "none")' \
      "$DS_DIR/splits.json")"
  if [ "$have" != "$want" ]; then
    echo "[error] набір $DS_NAME поділено з іншим тестовим списком (sha256 $have), а в цього запуску - $want."
    echo "        Інший список - новий запуск: rm -rf $RUN, тоді крок 4 поділить набір наново (дані в $DATA лишаться)."
    exit 2
  fi
}

check_training_split() {   # a training folder belongs to the split it began on: a checkpoint of another split is never
                           # continued (review of stage 5 of the audit, F3)
  local want have f="$OUT/dentalct_splits_sha256.txt"
  want="$(sha256sum "$DS_DIR/splits.json" | cut -d' ' -f1)"
  mkdir -p "$OUT"
  if [ -f "$f" ]; then
    have="$(cat "$f")"
    if [ "$have" != "$want" ]; then
      echo "[error] у $OUT - тренування на іншому поділі (splits.json $have, зараз $want): його не продовжую."
      echo "        Новий поділ - нове тренування: rm -rf $OUT"; exit 2
    fi
  elif compgen -G "$OUT/checkpoint_*.pth" >/dev/null; then
    echo "[error] у $OUT є чекпоінт без запису поділу: невідомо, на чому він навчався. Нове тренування: rm -rf $OUT"
    exit 2
  else
    echo "$want" >"$f"
  fi
}

finish_outputs() {   # the sha256 of both archives and the registry entry (audit P1-09; review of stage 5, F4)
  local model_zip="$1" res="$2" stamp="$3" sums
  sums="$WS/SHA256SUMS_${TAG}_${stamp}.txt"
  "$PY" "$CODE/scripts/pod_finish.py" sums --out "$sums" "$res" "$model_zip"
  echo
  echo "=================================================================="
  echo "Готово."
  echo "1) Результати (метрики, журнал): $res"
  echo "2) Модель для передбачень: $model_zip ($(du -h "$model_zip" | cut -f1))"
  echo "3) Контрольні суми обох архівів: $sums"
  sed 's/^/     /' "$sums"
  echo "   СПЕРШУ завантажте всі три файли (Jupyter: правою кнопкою -> Download) і на своєму комп'ютері"
  echo "   перевірте: sha256sum -c $(basename "$sums")  (на Mac: shasum -a 256 -c ...) - кожен рядок має сказати OK."
  echo "   Модель і результати на відкритих наборах можна надіслати в чат."
  if [ "$SMOKE" = "1" ]; then
    echo "4) Сухий прогін на фантомах: це не модель, у models/registry.yaml нічого не записують."
  else
    echo "4) Запис для models/registry.yaml (lives_at - де лежить копія; role - як ви її назвете):"
    "$PY" "$CODE/scripts/pod_finish.py" registry --model "$model_zip" --meta "$RUN/model_meta.json" \
        --id "dental-ct/${TAG}_${stamp}" | sed 's/^/  /'
  fi
  echo "5) Лише потім зупиніть под (Pods -> Stop), щоб він не тарифікувався. На томі файли"
  echo "   переживуть Stop (доступні після Start), але Terminate видаляє їх назавжди."
  echo "=================================================================="
}

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'rm -f "$PIDF"' EXIT      # a run.pid outlives no run: its PID may be another process's later (recheck R1)
  trap 'on_error $LINENO' ERR
  echo "===== $(date '+%Y-%m-%d %H:%M') $SOURCE -> датасет $DATASET_ID (схема $SCHEMA, $PURPOSE), SMOKE=$SMOKE ====="
  check_purpose

  step 1 "Середовище"
  if ! "$PY" -c "import dentalct, nnunetv2, torch, SimpleITK, pytest" 2>/dev/null; then
    if [ "$SMOKE" = "1" ] && [ "${SMOKE_INSTALL:-0}" != "1" ]; then
      # a dry run on a workstation must not change its Python (review of stage 5 of the audit, F7)
      echo "[env] сухий прогін нічого не ставить: у $PY немає dentalct, nnunetv2, torch, SimpleITK чи pytest"
      echo "      (поставте їх у це середовище самі або запустіть із SMOKE_INSTALL=1)"; exit 2
    fi
    "$PY" -m pip install -q -e "$CODE[train,mesh,dev]" 2>&1 | grep -v -i "warning" || true
    if ! "$PY" -c "import dentalct" 2>/dev/null; then
      echo "[env] pip відмовив (Python керує система): ставлю з --break-system-packages у $PY"
      "$PY" -m pip install -q --break-system-packages -e "$CODE[train,mesh,dev]"
    fi
    "$PY" -c "import dentalct, nnunetv2, torch, SimpleITK"
  fi
  $DC install-trainers
  "$PY" -c "import torch; print('[gpu]', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU only', '| torch', torch.__version__)"
  free_gb=$(df -BG --output=avail "$WS" | tail -1 | tr -dc '0-9')
  echo "[disk] вільно ${free_gb} ГБ на $WS"
  if [ "$SMOKE" != "1" ] && [ "${free_gb:-0}" -lt 80 ]; then
    echo "[warn] для ToothFairy потрібно близько 80-100 ГБ: збільште том пода (Volume Disk)"
  fi

  step 2 "Самоперевірка коду"
  if ! is_done 2; then
    # without this run's settings: the package's tests set their own (review of stage 5 of the audit, F1); nor the
    # caller's pytest options - a -k or -q in PYTEST_ADDOPTS shrinks the self-test or silences its summary (recheck 2
    # of stage 5) - and its temporary files in the run's folder, removed once it passed.  One -q only: the package's
    # addopts carry another, and pytest -qq prints no summary line (the slow dry run found it: the empty grep below
    # raised the error trap and a FAILED archive while the run went on).  No plugin of the caller's or the pod
    # image's either (recheck 3 of stage 5, nit 1): the package's tests need none but pytest's own
    st_tmp="$RUN/selftest-tmp"
    if ! env -u PURPOSE -u TEST_LIST -u TEST_LIST_SHA256 -u DATASET -u DATASET_ID -u RUN_DIR -u DATA_DIR -u SMOKE \
        -u SMOKE_INSTALL -u WORKSPACE -u DENTALCT_INIT_CHECKPOINT -u DENTALCT_LICENCES_MD -u PYTEST_ADDOPTS \
        -u PYTEST_PLUGINS PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
        "$PY" -m pytest -q -o addopts= -m "not slow" -p no:cacheprovider --basetemp="$st_tmp" "$CODE/tests" \
        >"$RUN/selftest.txt" 2>&1; then
      tail -n 30 "$RUN/selftest.txt"; false
    fi
    selftest="$(grep -E '[0-9]+ (passed|failed|error)' "$RUN/selftest.txt" | tail -n 1 || true)"
    if [ -z "$selftest" ]; then
      echo "[selftest] pytest не надрукував підсумку - перевірте $RUN/selftest.txt"; false
    fi
    echo "[selftest] $selftest"
    rm -rf -- "$st_tmp"
    mark_done 2
  fi

  step 3 "Дані"
  if [ "$SMOKE" = "1" ]; then
    [ -f "$SRC_DIR/dataset.json" ] || $DC phantom-dataset "$SRC_DIR" --n 4 --spacing 1.2 --like "$SOURCE"
  elif [ -z "$(find "$SRC_DIR" -maxdepth 4 -name dataset.json 2>/dev/null | head -1)" ]; then
    mkdir -p "$ZIPS" "$SRC_DIR"
    z="$(find_dataset_zip)"
    if [ -z "$z" ] && [ -n "${DATA_URL:-}" ]; then
      echo "[data] завантажую $DATA_URL"
      z="$ZIPS/${SOURCE}.zip"
      curl -L --fail --retry 10 --retry-delay 5 -C - -o "$z" "$DATA_URL"
      if ! "$PY" -c 'import sys, zipfile; sys.exit(0 if zipfile.is_zipfile(sys.argv[1]) else 1)' "$z"; then
        rm -f "$z"
        echo "[data] Посилання віддало не архів, а веб-сторінку: сайт дає файл лише після входу."
        echo "       Скачайте архів набору в браузері й покладіть у $ZIPS/ або скопіюйте запит як cURL і запустіть на поді."
        exit 3
      fi
    fi
    if [ -z "$z" ] && [ -n "${DITTO_USER:-}" ] && [ -n "${DITTO_PASSWORD:-}" ]; then
      echo "[data] скачую $SOURCE з ditto.ing.unimore.it (акаунт $DITTO_USER$([ -n "${DITTO_FILE_URL:-}" ] && echo ', за посиланням з листа'))"
      rc=0
      "$PY" -I "$FETCH" ditto --page "$DITTO_PAGE" --out "$ZIPS" --connections "${DL_CONNECTIONS:-4}" \
          --debug-dir "$RUN/ditto" ${DITTO_NAME:+--name "$DITTO_NAME"} \
          ${DITTO_FILE_URL:+--url "$DITTO_FILE_URL"} || rc=$?
      if [ "$rc" = 6 ]; then          # the portal e-mailed the link: the run continues with it
        link_instructions
        unset DITTO_USER DITTO_PASSWORD
        rm -f "$PIDF"
        exit 0
      fi
      [ "$rc" = 0 ] || on_error "$LINENO"
      z="$(find_dataset_zip)"
    fi
    unset DITTO_PASSWORD
    if [ -z "$z" ]; then
      echo "[data] Не знайдено датасет. Запустіть скрипт у терміналі: він спитає логін і пароль від"
      echo "       ditto.ing.unimore.it і скачає архів сам. Або покладіть архів у $ZIPS/"
      echo "       чи розпакований датасет у $SRC_DIR."
      exit 3
    fi
    mapfile -t zips < <(find_dataset_zips)
    for z in "${zips[@]}"; do
      echo "[data] перевіряю й розпаковую $(basename "$z") ($(du -h "$z" | cut -f1))"
      "$PY" -I - "$z" <<'EOF'
import sys, zipfile
p = sys.argv[1]
if not zipfile.is_zipfile(p):
    head = open(p, 'rb').read(512).lower()
    page = b'<html' in head or b'<!doctype' in head
    raise SystemExit(f"[data] {p} - не цілий zip-архів"
                     + (" (це веб-сторінка: мабуть, сайт вимагав входу)" if page else "")
                     + ". Видаліть файл і завантажте архів ще раз.")
z = zipfile.ZipFile(p)
bad = z.testzip()
if bad:
    raise SystemExit(f"archive damaged at {bad}: download it again")
names = z.namelist()
if any(n.startswith('/') or '..' in n.split('/') for n in names):
    raise SystemExit("unsafe paths in the archive")
print(f"[data] {len(names)} files, archive OK")
EOF
      "$PY" -I - "$z" "$SRC_DIR" <<'EOF2'
import sys, zipfile, pathlib
def extract(zp, out):
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            if n.startswith('/') or '..' in n.split('/'):
                raise SystemExit(f"unsafe path {n}")
        z.extractall(out)
extract(sys.argv[1], sys.argv[2])
# nested zips (some releases pack images and labels separately)
for inner in list(pathlib.Path(sys.argv[2]).rglob('*.zip')):
    extract(inner, inner.parent)
    inner.unlink()
print("[data] extracted")
EOF2
    done
  fi
  unset DITTO_USER DITTO_PASSWORD DITTO_FILE_URL
  echo "[data] dataset.json: $(find "$SRC_DIR" -maxdepth 4 -name dataset.json | head -1)"

  step 4 "Імпорт і перевірка анатомії"
  if ! is_done 4; then
    import_dataset | tee "$RUN/import_report.txt"
    mark_done 4
  fi
  DS_DIR="$(ls -d "$nnUNet_raw"/Dataset${DATASET_ID}_* | head -1)"
  DS_NAME="$(basename "$DS_DIR")"
  check_applied_test_list
  echo "[dataset] $DS_NAME: $(grep -c ',True,' "$DS_DIR/manifest.csv" || true) cases ok"

  step 5 "Планування й препроцесинг nnU-Net ($PLANNER)"
  case "$(command -v nnUNetv2_plan_and_preprocess || true)" in
    "$PY_BIN"/*) ;;
    *) echo "[warn] nnUNetv2_plan_and_preprocess не з середовища $PY ($(command -v nnUNetv2_plan_and_preprocess || echo 'не знайдено'))" ;;
  esac
  if ! is_done 5; then
    np_=$(( $(nproc) > 2 ? $(nproc) / 2 : 1 )); [ "$np_" -gt 12 ] && np_=12
    # --clean: nnU-Net otherwise reuses an existing dataset_fingerprint.json - the intensity statistics of an earlier
    # import, test cases included (review of stage 5 of the audit, F2)
    nnUNetv2_plan_and_preprocess -d "$DATASET_ID" -c "$CONFIG" -pl "$PLANNER" -np "$np_" \
        --verify_dataset_integrity --clean 2>&1 | grep -v -E "^\s*$" | tail -n 25
    $DC write-splits --dataset "$DS_DIR" --preprocessed "$nnUNet_preprocessed/$DS_NAME"
    if [ "$SMOKE" = "1" ]; then   # keep the dry run inside a few GB of RAM on CPU
      "$PY" - "$nnUNet_preprocessed/$DS_NAME/$PLANS.json" "$CONFIG" <<'EOF'
import json, sys
p, c = sys.argv[1], sys.argv[2]
plans = json.load(open(p))
cfg = plans["configurations"][c]
cfg["batch_size"] = 1
cfg["patch_size"] = [48, 64, 64]
json.dump(plans, open(p, "w"), indent=1)
print("[smoke] plans reduced: batch 1, patch 48x64x64")
EOF
    fi
    mark_done 5
  fi

  step 6 "Тренування (бюджет ${BUDGET_H} год)"
  OUT="$nnUNet_results/$DS_NAME/${TRAINER}__${PLANS}__${CONFIG}/fold_${FOLD}"
  if ! is_done 6; then
    check_training_split
    export DENTALCT_TIME_BUDGET_H="$BUDGET_H"
    [ -n "${SESSION_H:-}" ] && export DENTALCT_SESSION_HOURS="$SESSION_H"
    dev=cuda; "$PY" -c "import torch,sys; sys.exit(0 if torch.cuda.is_available() else 1)" || dev=cpu
    cont=""; [ -f "$OUT/checkpoint_latest.pth" ] || [ -f "$OUT/checkpoint_final.pth" ] && cont="--c"
    if [ -f "$OUT/checkpoint_final.pth" ] && [ -f "$OUT/validation/summary.json" ]; then
      echo "[train] уже натреновано"
    else
      da_workers
      nnUNetv2_train "$DATASET_ID" "$CONFIG" "$FOLD" -tr "$TRAINER" -p "$PLANS" -device "$dev" $cont
    fi
    if [ ! -f "$OUT/checkpoint_final.pth" ]; then
      echo "[train] сесію зупинено за часом; повторний запуск продовжить тренування"; exit 0
    fi
    mark_done 6
  fi

  step 7 "Метрики на валідаційних КПКТ"
  if ! is_done 7; then
    mkdir -p "$RUN/metrics"
    cp -f "$OUT/validation/summary.json" "$RUN/metrics/nnunet_summary.json" 2>/dev/null || true
    $DC evaluate --pred "$OUT/validation" --gt "$DS_DIR/labelsTr" --out "$RUN/metrics" \
        --index-coded --schema "$SCHEMA" | tee "$RUN/metrics/summary.txt"
    mark_done 7
  fi

  step 8 "Модель і архів результатів"
  stamp="$(date +%Y%m%d_%H%M)"
  # the model carries its data: the cases of every part with their voxel hashes; the sha256 of the manifest, of
  # splits.json, of nnU-Net's splits and fingerprint and of the test list; the purpose and the starting checkpoint
  # (root CLAUDE.md, item 5; audit P2-08) - and a licence note that says no more than is recorded (P2-07)
  "$PY" "$CODE/scripts/pod_finish.py" meta --metrics "$RUN/metrics/metrics.json" --out "$RUN/model_meta.json" \
      --schema "$SCHEMA" --source "$SOURCE" --plans "$PLANS" --purpose "$PURPOSE" --dataset "$DS_DIR" \
      --preprocessed "$nnUNet_preprocessed/$DS_NAME" \
      ${DENTALCT_INIT_CHECKPOINT:+--init-checkpoint "$DENTALCT_INIT_CHECKPOINT"} $([ "$SMOKE" = "1" ] && echo --dry-run)
  model_zip="$WS/model_${TAG}_${stamp}.zip"
  $DC export-model --results "$(dirname "$OUT")" --folds "$FOLD" --out "$model_zip" --meta "$RUN/model_meta.json"
  res="$WS/results_${TAG}_${stamp}.zip"
  cp -f "$OUT"/training_log_*.txt "$OUT/progress.png" "$DS_DIR/manifest.csv" "$DS_DIR/splits.json" \
      "$nnUNet_preprocessed/$DS_NAME/splits_final.json" "$RUN/" 2>/dev/null || true
  rm -f "$RUN/test_list.txt"
  # the list the split applied (import-dataset keeps it, byte for byte, next to splits.json)
  [ -f "$DS_DIR/test_list.txt" ] && cp -f "$DS_DIR/test_list.txt" "$RUN/test_list.txt"
  # the training logs, if any: without "|| true" the error trap would fire inside the substitution and remove this
  # attempt's archives there (recheck 3 of stage 5, nit 2)
  "$PY" "$CODE/scripts/zipfiles.py" "$res" "$RUN" run.log import_report.txt selftest.txt metrics model_meta.json \
      manifest.csv splits.json splits_final.json progress.png test_list.txt \
      $(cd "$RUN" && { ls training_log_*.txt 2>/dev/null || true; })
  finish_outputs "$model_zip" "$res" "$stamp"
  mark_done 8                    # after the checksums and the registry entry (recheck of stage 5, R5)
}

case "${1:-start}" in
  start) cmd_start ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  check) check_purpose ;;
  vars) cmd_vars ;;
  _pipeline) cmd_pipeline ;;
  _da_workers) da_workers >/dev/null; echo "$nnUNet_n_proc_DA" ;;
  # parts of the pipeline on their own, for tests/test_pod_script.py
  _import) import_dataset ;;
  _check_applied) DS_DIR="$2"; DS_NAME="$(basename "$2")"; check_applied_test_list ;;
  _check_split) DS_DIR="$2"; OUT="$3"; check_training_split ;;
  _finish) finish_outputs "$2" "$3" "$4" ;;
  *) echo "usage: $0 [start|status|stop|check|vars]"; exit 2 ;;
esac
