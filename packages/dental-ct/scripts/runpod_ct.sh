#!/usr/bin/env bash
# CBCT segmentation model on RunPod: ToothFairy3 (77 classes, pulp of every tooth) -> nnU-Net ResEnc L
# without left-right mirroring.
#
#   cd /workspace && bash dental-ct/scripts/runpod_ct.sh            # start, or re-attach to the log
#   bash dental-ct/scripts/runpod_ct.sh status                      # short status
#   bash dental-ct/scripts/runpod_ct.sh stop                        # stop (resumable)
#
# The run continues in the background when the browser or terminal is closed.  Finished steps are
# skipped on a re-run, and training resumes from its last checkpoint.
#   1 environment  2 self-tests  3 data (downloaded from ditto.ing.unimore.it with your account:
#     the portal e-mails the download link - the script requests it and asks you to paste it)
#   4 import + checks (orientation fixed by anatomy)  5 nnU-Net planning and preprocessing
#   6 training (time budget)  7 validation metrics  8 model + results archive
#
# Settings (environment variables):
#   DATASET=toothfairy3  532 CBCT, 77 classes with pulp; owners' permission; dataset 502  [default]
#   DATASET=toothfairy2  480 CBCT, 42 classes (CC BY-SA); dataset 501
#   BUDGET_H=36       training hours (epochs are fitted to the budget; 1000 epochs at most)
#   SESSION_H=        stop this session after N hours (resume later with the same command)
#   DITTO_USER= DITTO_PASSWORD=   your account on ditto.ing.unimore.it; asked in the terminal when
#                     the dataset is not on the volume yet, used only to sign in, never saved
#   DITTO_FILE_URL=   the download link from ditto's e-mail (asked in the terminal when needed;
#                     several links separated by spaces), or the address of the archive
#   DL_CONNECTIONS=4  parallel connections of the download (resumable)
#   DATA_URL=         direct download link of the dataset zip (if the site gives one)
#   PLANNER=nnUNetPlannerResEncL   nnU-Net planner (ResEnc L needs a GPU with >= 24 GB)
#   N_VAL=20 N_VAL_FULL=6          validation cases (full field of view among them)
#   nnUNet_n_proc_DA=   data-augmentation processes (default: free cores, 12..24, ~5 GB RAM each)
#   WORKSPACE=/workspace   SMOKE=1 (dry run on synthetic phantoms, CPU is fine)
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
    SOURCE=toothfairy3; SCHEMA=v2-tf3; DATASET_ID="${DATASET_ID:-502}"; TAG=ct_tf3
    DITTO_PAGE="${DITTO_PAGE:-https://ditto.ing.unimore.it/toothfairy3/}"; DITTO_NAME="${DITTO_NAME:-}" ;;
  toothfairy2)
    SOURCE=toothfairy2; SCHEMA=v1; DATASET_ID="${DATASET_ID:-501}"; TAG=ct_tf2
    DITTO_PAGE="${DITTO_PAGE:-https://ditto.ing.unimore.it/toothfairy2/}"
    DITTO_NAME="${DITTO_NAME:-ToothFairy2_Dataset.zip}" ;;
  *) echo "DATASET має бути toothfairy3 або toothfairy2 (зараз: $DATASET)"; exit 2 ;;
esac
PURPOSE=product
RUN="${RUN_DIR:-$WS/ct-run-$SOURCE}"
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
N_VAL="${N_VAL:-20}"
N_VAL_FULL="${N_VAL_FULL:-6}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
PY="${PYTHON:-python3}"
DC="$PY -m dentalct.cli"
FETCH="$CODE/src/dentalct/fetch.py"     # standard library only: works before the install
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

running_pid() {
  [ -f "$PIDF" ] || return 1
  local pid; pid="$(cat "$PIDF")"
  kill -0 "$pid" 2>/dev/null && echo "$pid"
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

cmd_start() {
  if pid="$(running_pid)"; then
    echo "Запуск уже йде (процес $pid). Показую журнал."
    show_log "$pid"; return
  fi
  if [ -f "$RUN/.done_8" ]; then
    echo "Попередній запуск завершено: $(ls -t "$WS"/results_${TAG}_*.zip 2>/dev/null | head -1)"
    echo "Щоб почати з нуля: rm -rf $RUN  (дані в $DATA збережуться)"; return
  fi
  check_volume
  ask_ditto_login
  ask_ditto_link
  echo "Стартую у фоні. Журнал: $LOG"
  rm -f "$PIDF"
  setsid nohup bash "$SELF" _pipeline >>"$LOG" 2>&1 </dev/null &
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$PIDF" ] && break; sleep 1; done
  show_log "$(cat "$PIDF")"
}

cmd_status() {
  if pid="$(running_pid)"; then
    echo "Працює (процес $pid), крок: $(cat "$RUN/.current_step" 2>/dev/null || echo '?')"
    grep -E '^\[(step|dataset|budget|download)\]|dentalct:|Epoch [0-9]+$|Pseudo dice|Current learning rate' "$LOG" | tail -n 6 || true
  elif [ -f "$RUN/.done_8" ]; then
    echo "Завершено. Результати: $(ls -t "$WS"/results_${TAG}_*.zip 2>/dev/null | head -1)"
  else
    echo "Не запущено. Останні рядки журналу:"; tail -n 8 "$LOG" 2>/dev/null || echo "(журналу ще немає)"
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
  local line="$1"
  echo "[error] крок $(cat "$RUN/.current_step" 2>/dev/null), рядок $line"
  local z="$WS/results_${TAG}_$(date +%Y%m%d_%H%M)_FAILED.zip"
  "$PY" "$CODE/scripts/zipfiles.py" "$z" "$RUN" run.log import_report.txt metrics ditto || true
  echo "Архів для діагностики: $z — надішліть його в чат."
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

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  echo "===== $(date '+%Y-%m-%d %H:%M') $SOURCE -> датасет $DATASET_ID (схема $SCHEMA), SMOKE=$SMOKE ====="

  step 1 "Середовище"
  if ! "$PY" -c "import dentalct, nnunetv2, torch, SimpleITK, pytest" 2>/dev/null; then
    "$PY" -m pip install -q -e "$CODE[train,mesh,dev]" 2>&1 | grep -v -i "warning" || true
    "$PY" -c "import dentalct" 2>/dev/null || "$PY" -m pip install -q --break-system-packages -e "$CODE[train,mesh,dev]"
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
    "$PY" -m pytest -q -m "not slow" -p no:cacheprovider "$CODE/tests" | tail -n 3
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
    workers=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$workers" -gt 16 ] && workers=16
    src_kind="$SOURCE"      # the dry run's phantoms are stored like the real set (TF3: RPI)
    $DC import-dataset --source "$src_kind" --src "$SRC_DIR" --raw "$nnUNet_raw" --purpose "$PURPOSE" \
        --dataset-id "$DATASET_ID" --schema "$SCHEMA" --workers "$workers" --n-val "$N_VAL" \
        --n-val-full "$N_VAL_FULL" --fix-flips | tee "$RUN/import_report.txt"
    mark_done 4
  fi
  DS_DIR="$(ls -d "$nnUNet_raw"/Dataset${DATASET_ID}_* | head -1)"
  DS_NAME="$(basename "$DS_DIR")"
  echo "[dataset] $DS_NAME: $(grep -c ',True,' "$DS_DIR/manifest.csv" || true) cases ok"

  step 5 "Планування й препроцесинг nnU-Net ($PLANNER)"
  if ! is_done 5; then
    np_=$(( $(nproc) > 2 ? $(nproc) / 2 : 1 )); [ "$np_" -gt 12 ] && np_=12
    nnUNetv2_plan_and_preprocess -d "$DATASET_ID" -c "$CONFIG" -pl "$PLANNER" -np "$np_" \
        --verify_dataset_integrity 2>&1 | grep -v -E "^\s*$" | tail -n 25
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
  "$PY" - "$RUN/metrics/metrics.json" "$RUN/model_meta.json" "$SCHEMA" "$SOURCE" "$PLANS" <<'EOF'
import json, sys
m = json.load(open(sys.argv[1]))["summary"] if sys.argv[1] else {}
meta = {"label_schema": sys.argv[3], "trained_on": sys.argv[4], "plans": sys.argv[5],
        "validation": {k: v for k, v in m.items() if k != "classes"},
        "licence_note": ("ToothFairy2 CC BY-SA; the authors do not object to commercial use as described "
                         "in our letter (reply recorded 2026-10-28) - attribute them; the weights stay on "
                         "our servers, sharing them needs a separate permission"
                         if sys.argv[4] == "toothfairy2" else
                         "ToothFairy3 CC BY-NC-SA 4.0, used with the dataset owners' permission (stated "
                         "2026-10-28; the written permission is kept with the clinic's contracts) - attribute "
                         "the authors; the weights stay on our servers")}
json.dump(meta, open(sys.argv[2], "w"), indent=1)
EOF
  model_zip="$WS/model_${TAG}_${stamp}.zip"
  $DC export-model --results "$(dirname "$OUT")" --folds "$FOLD" --out "$model_zip" --meta "$RUN/model_meta.json"
  res="$WS/results_${TAG}_${stamp}.zip"
  cp -f "$OUT"/training_log_*.txt "$OUT/progress.png" "$DS_DIR/manifest.csv" "$DS_DIR/splits.json" "$RUN/" 2>/dev/null || true
  "$PY" "$CODE/scripts/zipfiles.py" "$res" "$RUN" run.log import_report.txt metrics model_meta.json \
      manifest.csv splits.json progress.png $(cd "$RUN" && ls training_log_*.txt 2>/dev/null)
  mark_done 8
  echo
  echo "=================================================================="
  echo "Готово."
  echo "1) Результати (метрики, журнал): $res"
  echo "2) Модель для передбачень: $model_zip ($(du -h "$model_zip" | cut -f1))"
  echo "   СПЕРШУ завантажте обидва файли (Jupyter: правою кнопкою -> Download) і надішліть у чат."
  echo "3) Лише потім зупиніть под (Pods -> Stop), щоб він не тарифікувався. На томі файли"
  echo "   переживуть Stop (доступні після Start), але Terminate видаляє їх назавжди."
  echo "=================================================================="
}

case "${1:-start}" in
  start) cmd_start ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  _pipeline) cmd_pipeline ;;
  _da_workers) da_workers >/dev/null; echo "$nnUNet_n_proc_DA" ;;
  *) echo "usage: $0 [start|status|stop]"; exit 2 ;;
esac
