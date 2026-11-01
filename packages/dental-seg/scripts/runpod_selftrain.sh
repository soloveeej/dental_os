#!/usr/bin/env bash
# Intraoral model v2 by self-training on a RunPod GPU pod, while the Tsinghua data is pending:
# the teacher models/teeth3ds_v1.pt labels scans that have no tooth labels where it is sure
# (ProsthoObjects3D boxes of scan bodies / crowns check it), and the student is fine-tuned from the
# teacher on Teeth3DS+ (real labels) + those pseudo-labels. One command, safe to re-run.
#
#   cd /workspace && bash aligner-seg/scripts/runpod_selftrain.sh          # start, or re-attach
#   bash aligner-seg/scripts/runpod_selftrain.sh status | stop | restart
#
# Sources (each optional; at least one is needed):
#   ProsthoObjects3D   downloaded from Zenodo by itself (open, CC BY 4.0); PO3D=0 skips it
#   Bite2Text          /workspace/ext-data/bite2text/*.zip ... or B2T_URL='<link>'  (ditto.ing.unimore.it)
#   Bits2Bites         /workspace/ext-data/bits2bites/*.zip ... or B2B_URL='<link>' (ditto.ing.unimore.it)
#   STSR 2025          /workspace/ext-data/stsr/*.zip ...       or STSR_URL='<link>'
# Without a link or archive the start asks for the link (Enter skips that source). Extracted folders
# can also be put in /workspace/ext-data/<source>/src/.
#
# Steps: 1 environment  2 self-tests  3 Teeth3DS+ (reused from /workspace/teeth3ds-data when a previous
# run left it)  4 external scans: download, extract (meshes only), import  5 pseudo-labels by the
# teacher + preparation  6 merged split (pseudo-labelled scans only in training)  7 student training
# (time budget)  8 evaluation teacher vs student: Teeth3DS+ test, held-out scans of every source
# 9 results archive.
#
# Settings: BUDGET_MIN=300, T3_REPEAT= (default: 2, or more so that Teeth3DS+ is at least half of every
# epoch), PSEUDO_REPEAT=1, CONF_MIN=0.9, TOOTH_CONF_MIN=0.8, MIN_TEETH=8, MAX_IGNORED=0.15, TTA=2,
# PSEUDO_WORKERS=8 (model copies on the GPU), EVAL_LIMIT= (Teeth3DS+ test scans; empty = all; with a
# limit the teacher is evaluated on the same scans), INIT_MODEL= (default models/teeth3ds_v1.pt),
# DELETE_ARCHIVES=0, WORKSPACE=/workspace, SMOKE=1 (local test on synthetic data; CPU is fine).
set -Eeuo pipefail

CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$CODE/scripts/runpod_selftrain.sh"
WS="${WORKSPACE:-/workspace}"
RUN="${RUN_DIR:-$WS/selftrain-run}"
T3="${T3_DATA:-$WS/teeth3ds-data}"
EXT="${EXT_DATA:-$WS/ext-data}"
LOG="$RUN/run.log"
PIDF="$RUN/run.pid"
LINKS="$RUN/links.env"
COOKIES="$RUN/ditto_cookies.txt"   # signed-in session for ditto.ing.unimore.it (no password)
SMOKE="${SMOKE:-0}"
BUDGET_MIN="${BUDGET_MIN:-300}"
FACES="${FACES:-16000}"
T3_REPEAT="${T3_REPEAT:-}"
PSEUDO_REPEAT="${PSEUDO_REPEAT:-1}"
CONF_MIN="${CONF_MIN:-0.9}"
TOOTH_CONF_MIN="${TOOTH_CONF_MIN:-0.8}"
MIN_TEETH="${MIN_TEETH:-8}"
MAX_IGNORED="${MAX_IGNORED:-0.15}"
TTA="${TTA:-2}"
PSEUDO_WORKERS="${PSEUDO_WORKERS:-8}"
EVAL_LIMIT="${EVAL_LIMIT:-}"
DELETE_ARCHIVES="${DELETE_ARCHIVES:-0}"
PO3D="${PO3D:-1}"
PO3D_RECORD="${PO3D_RECORD:-18488594}"
INIT_MODEL="${INIT_MODEL:-$CODE/models/teeth3ds_v1.pt}"
OSF_NODE="${OSF_NODE:-xctdy}"
SPLIT_URL="${SPLIT_URL:-https://raw.githubusercontent.com/abenhamadou/3DTeethSeg22_challenge/main/dataset/Teeth3DS_split}"
PY="${PYTHON:-python3}"
AS="$PY -m alignerseg.cli"
SOURCES=(prostho bite2text bits2bites stsr)          # import order (duplicates checked against earlier ones)
mkdir -p "$RUN" "$T3" "$EXT"
# shellcheck disable=SC1090
[ -f "$LINKS" ] && source "$LINKS"
B2T_URL="${B2T_URL:-}"; B2B_URL="${B2B_URL:-}"; STSR_URL="${STSR_URL:-}"

prefix_of() { case "$1" in prostho) echo P3D ;; bite2text) echo B2T ;; bits2bites) echo B2B ;; stsr) echo STS ;; esac; }
title_of() { case "$1" in prostho) echo ProsthoObjects3D ;; bite2text) echo Bite2Text ;; bits2bites) echo Bits2Bites ;; stsr) echo "STSR 2025" ;; esac; }
url_of() { case "$1" in bite2text) echo "$B2T_URL" ;; bits2bites) echo "$B2B_URL" ;; stsr) echo "$STSR_URL" ;; esac; }
var_of() { case "$1" in bite2text) echo B2T_URL ;; bits2bites) echo B2B_URL ;; stsr) echo STSR_URL ;; esac; }

archives_in() {  # $1 = folder: archives directly inside
  find "$1" -maxdepth 1 -type f \( -iname '*.zip' -o -iname '*.rar' -o -iname '*.7z' -o -iname '*.tar' \
    -o -iname '*.tar.gz' -o -iname '*.tgz' -o -iname '*.tar.xz' \) 2>/dev/null | sort
}

has_meshes() {  # $1 = folder: any mesh file inside it
  # find -print -quit, not `find | grep -q .`: under pipefail grep's early exit kills find (SIGPIPE)
  # and the test fails exactly when there are many files (30.10.2026: 2000 Bite2Text scans unseen)
  [ -d "$1" ] && [ -n "$(find "$1" -type f \( -iname '*.stl' -o -iname '*.ply' -o -iname '*.obj' \
    -o -iname '*.off' \) -print -quit 2>/dev/null)" ]
}

partial_in() {  # $1 = folder: an unfinished ranged download (<archive>.part with its .part.json)
  local p
  for p in "$1"/*.part; do
    if [ -f "$p" ] && [ -f "$p.json" ]; then echo "$p"; return 0; fi
  done
  return 0
}

part_pct() {  # $1 = <archive>.part: how much of it is downloaded, percent
  "$PY" - "$1" <<'PYEOF' 2>/dev/null || echo 0
import json, sys
st = json.load(open(sys.argv[1] + ".json"))
size, chunk = int(st["size"]), int(st["chunk"])
have = sum(min(size, (i + 1) * chunk) - i * chunk for i in set(st["done"]) if 0 <= i * chunk < size)
print(f"{int(1000 * have / size) / 10:.1f}")    # rounded down: 99.96 % is not "100.0"
PYEOF
}

has_data() {  # $1 = source: something to work with already on the pod
  local d="$EXT/$1" p
  if [ -f "$d/.imported" ] || [ -f "$d/.extracted" ] || [ -n "$(archives_in "$d")" ] || has_meshes "$d/src"; then
    return 0
  fi
  p="$(partial_in "$d")"                       # 90 % of an archive: its files can be taken out
  [ -n "$p" ] && awk -v x="$(part_pct "$p")" 'BEGIN { exit !(x >= 90) }'
}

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

is_link() { [[ "$1" =~ ^https?://[^[:space:]]+$ ]]; }

clean_links() {  # anything saved that is not a link (a command pasted into the question) is dropped
  local var val
  for var in B2T_URL B2B_URL STSR_URL; do
    val="${!var}"
    [ -z "$val" ] && continue
    is_link "$val" && continue
    echo "Прибираю збережене «посилання» $var: це не посилання (${val:0:40}…)."
    printf -v "$var" '%s' ""
    [ -f "$LINKS" ] && sed -i "/^$var=/d" "$LINKS"
  done
}

ask_links() {  # before the background start: links for the sources that have no data yet
  [ "$SMOKE" = 1 ] && return 0
  [ -t 0 ] || return 0
  local s var cur link try
  for s in bite2text bits2bites stsr; do
    has_data "$s" && continue
    var="$(var_of "$s")"; cur="$(url_of "$s")"
    [ -n "$cur" ] && continue
    echo
    echo "$(title_of "$s"): немає ні архіву в $EXT/$s, ні посилання."
    for try in 1 2 3; do
      read -r -p "Вставте посилання на архів $(title_of "$s") (Enter — пропустити цей набір): " link || link=""
      link="$(echo "$link" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
      [ -z "$link" ] && break
      is_link "$link" && break
      echo "  Це не посилання: потрібна адреса, що починається з https://, без пробілів. Спробуйте ще раз."
      link=""
    done
    if [ -n "$link" ]; then
      printf "%s=%q\n" "$var" "$link" >>"$LINKS"
      chmod 600 "$LINKS"
      printf -v "$var" '%s' "$link"
    fi
  done
}

show_plan() {  # what this start will use, before it goes to the background
  [ "$SMOKE" = 1 ] && return 0
  local s u p line
  echo
  echo "Набори для цього запуску:"
  for s in "${SOURCES[@]}"; do
    p="$(partial_in "$EXT/$s")"
    if [ -f "$EXT/$s/.imported" ]; then line="уже імпортовано"
    elif [ "$s" = prostho ]; then
      if [ "$PO3D" = 1 ]; then line="з Zenodo (відкритий)"; else line="вимкнено (PO3D=0)"; fi
    elif [ -f "$EXT/$s/.extracted" ]; then line="розпаковано, буде імпортовано"
    elif [ -n "$p" ] && [ -z "$(archives_in "$EXT/$s")" ]; then
      u="$(url_of "$s")"
      if [ -n "$u" ] && { [[ "$u" != *ditto.ing.unimore.it* ]] || [ -s "$COOKIES" ]; }; then
        line="скачано $(part_pct "$p") % архіву: спробую докачати, інакше візьму скани з уже скачаного"
      else
        line="скачано $(part_pct "$p") % архіву: беру скани з уже скачаного"
      fi
    elif has_data "$s"; then line="архів або теки вже на диску"
    else
      u="$(url_of "$s")"
      if [ -z "$u" ]; then line="пропускається (немає посилання)"
      elif [[ "$u" == *ditto.ing.unimore.it* ]]; then
        if [ -s "$COOKIES" ]; then line="посилання ditto, вхід виконано"; else line="посилання ditto, але БЕЗ ВХОДУ — буде пропущено"; fi
      else line="посилання є"
      fi
    fi
    printf "  %-17s %s\n" "$(title_of "$s")" "$line"
  done
  echo
}

ensure_ditto() {  # Bite2Text / Bits2Bites links of ditto.ing.unimore.it need a signed-in session
  [ "$SMOKE" = 1 ] && return 0
  local s u urls=()
  for s in bite2text bits2bites stsr; do
    u="$(url_of "$s")"
    [[ "$u" == *ditto.ing.unimore.it* ]] || continue
    has_data "$s" && continue
    urls+=("$u")
  done
  [ "${#urls[@]}" -eq 0 ] && return 0
  if [ -s "$COOKIES" ] && [ -z "$(find "$COOKIES" -mmin +4320 2>/dev/null)" ]; then
    return 0                                              # signed in during the last 3 days
  fi
  if [ ! -t 0 ]; then
    echo "Для Bite2Text / Bits2Bites потрібен вхід на ditto: запустіть скрипт у терміналі."
    return 0
  fi
  echo
  echo "Bite2Text / Bits2Bites сайт віддає лише після входу на ditto.ing.unimore.it."
  echo "Логін і пароль потрібні один раз; на поді лишається тільки cookie сесії, пароль ніде не зберігається."
  # standard library only: runs before the environment step has installed anything
  PYTHONPATH="$CODE/src${PYTHONPATH:+:$PYTHONPATH}" "$PY" -m alignerseg.ditto --out "$COOKIES" --check "${urls[@]}" \
    || echo "Без входу ці набори буде пропущено (решта навчиться)."
}

cmd_start() {
  if pid="$(running_pid)"; then
    echo "Запуск уже йде (процес $pid). Показую журнал."
    show_log "$pid"
    return
  fi
  if ls "$WS"/results_selftrain_*.zip >/dev/null 2>&1 && [ -f "$RUN/.done_9" ]; then
    echo "Попередній запуск уже завершено: $(ls -t "$WS"/results_selftrain_*.zip | head -1)"
    echo "Щоб почати знову (дані збережуться): bash $SELF restart"
    return
  fi
  clean_links
  ask_links
  ensure_ditto
  show_plan
  echo "Стартую у фоні. Журнал: $LOG"
  rm -f "$PIDF"
  setsid nohup bash "$SELF" _pipeline >>"$LOG" 2>&1 </dev/null &
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$PIDF" ] && break; sleep 1; done
  show_log "$(cat "$PIDF")"
}

cmd_status() {
  if pid="$(running_pid)"; then
    echo "Працює (процес $pid), крок: $(cat "$RUN/.current_step" 2>/dev/null || echo '?')"
    grep -E '^\[(step|epoch|budget|gpu|w[0-9]+)|^  [0-9.]+%|^pseudo-labels' "$LOG" | tail -n 4 || true
  elif [ -f "$RUN/.done_9" ]; then
    echo "Завершено. Результати: $(ls -t "$WS"/results_selftrain_*.zip 2>/dev/null | head -1)"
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
    mkdir -p "$RUN"
    [ -f "$old/links.env" ] && cp "$old/links.env" "$LINKS"
    [ -f "$old/ditto_cookies.txt" ] && cp -p "$old/ditto_cookies.txt" "$COOKIES"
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
  local out="$WS/results_selftrain_$(date +%Y%m%d_%H%M)$1.zip"
  "$PY" - "$RUN" "$out" <<'PYEOF'
import sys, zipfile
from pathlib import Path
run, out = Path(sys.argv[1]), Path(sys.argv[2])
skip_dirs = {"predictions", "__pycache__"}
skip_names = {"last.pt", "best.pt", "run.pid", "links.env", "ditto_cookies.txt"}
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(run.rglob("*")):
        rel = p.relative_to(run)
        if p.is_dir() or rel.name in skip_names or rel.name.startswith(".") or skip_dirs & set(rel.parts):
            continue
        if p.suffix == ".pt" and rel.name != "model.pt":
            continue
        z.write(p, Path("results_selftrain") / rel)
print(f"{out} ({out.stat().st_size / 1e6:.1f} MB)")
PYEOF
}

on_error() {
  local line="$1"
  trap - ERR
  copy_reports || true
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

copy_reports() {  # reports of the external sources into the run folder (they go into the archive)
  local s d
  for s in "${SOURCES[@]}"; do
    d="$RUN/sources/$s"
    mkdir -p "$d"
    for f in import/import_summary.json import/index.csv import/prostho_index.csv pseudo/pseudo_report.json \
             pseudo/pseudo_summary.csv pseudo/holdout.txt processed/skipped.csv extract.txt salvage.json; do
      [ -f "$EXT/$s/$f" ] && cp "$EXT/$s/$f" "$d/$(basename "$f")"
    done
    rmdir "$d" 2>/dev/null || true
  done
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

archive_kind() {  # $1 = file: zip | 7z | rar | gz | tar | html | other
  "$PY" - "$1" <<'PYEOF'
import sys
b = open(sys.argv[1], "rb").read(512)
if b[:4] == b"PK\x03\x04": print("zip")
elif b[:6] == b"7z\xbc\xaf\x27\x1c": print("7z")
elif b[:4] == b"Rar!": print("rar")
elif b[:2] == b"\x1f\x8b": print("gz")
elif b[:6] == b"\xfd7zXZ\x00": print("xz")
elif b[257:262] == b"ustar": print("tar")
elif b.lstrip()[:1] == b"<": print("html")
else: print("other")
PYEOF
}

extract() {  # $1 = archive, $2 = destination, $3 = regex of the files to keep
  local a="$1" dst="$2" keep="$3" kind
  mkdir -p "$dst"
  kind="$(archive_kind "$a")"
  case "$kind" in
    zip)
      "$PY" - "$a" "$dst" "$keep" <<'PYEOF'
import re, sys, zipfile
from pathlib import Path
src, dst, keep = Path(sys.argv[1]), Path(sys.argv[2]), re.compile(sys.argv[3], re.I)
n = 0
with zipfile.ZipFile(src) as z:
    for info in z.infolist():
        parts = Path(info.filename).parts
        if info.filename.startswith("/") or ".." in parts:
            raise SystemExit(f"{src.name}: unsafe path in the archive: {info.filename!r}")
        if info.is_dir() or "__MACOSX" in parts or Path(info.filename).name.startswith("._"):
            continue
        if not keep.search(info.filename) and not info.filename.lower().endswith((".zip", ".rar", ".7z")):
            continue
        z.extract(info, dst / src.stem)
        n += 1
print(f"  {src.name}: {n} files extracted")
PYEOF
      ;;
    7z|rar|gz|xz|tar)
      if [ "$kind" = gz ] || [ "$kind" = xz ] || [ "$kind" = tar ]; then
        mkdir -p "$dst/$(basename "${a%%.*}")"
        tar -xf "$a" -C "$dst/$(basename "${a%%.*}")"
      else
        if ! command -v 7z >/dev/null 2>&1; then
          echo "  ставлю 7-Zip (для .rar/.7z)"
          (apt-get update -qq && apt-get install -y -qq p7zip-full p7zip-rar >/dev/null) \
            || (apt-get install -y -qq p7zip-full >/dev/null) || true
        fi
        7z x -y -bd -ssc- -o"$dst/$(basename "${a%.*}")" "$a" -r '*.stl' '*.ply' '*.obj' '*.off' '*.json' \
          '*.csv' '*.zip' '*.rar' '*.7z' >/dev/null
      fi
      echo "  $(basename "$a"): розпаковано"
      ;;
    html)
      echo "  $(basename "$a"): це вебсторінка, а не архів (посилання веде на вхід або вже не діє)."
      return 1
      ;;
    *)
      echo "  $(basename "$a"): невідомий формат архіву."
      return 1
      ;;
  esac
  if [ "$DELETE_ARCHIVES" = 1 ]; then rm -f "$a"; fi
}

salvage_source() {  # $1 = source, $2 = <archive>.part: the scans out of the part already downloaded
  local s="$1" d="$EXT/$1" p="$2" stem n
  stem="$(basename "${p%.part}")"; stem="${stem%.*}"
  echo "  $(title_of "$s"): архів скачано на $(part_pct "$p") %; дістаю скани з уже скачаного"
  echo "  (зміст архіву записаний у його кінці; втрачаються лише файли з нескачаних шматків)"
  $AS salvage-zip --part "$p" --out "$d/src/$stem" --report "$d/salvage.json" --workers 8 || return 1
  n="$(find "$d/src" -type f \( -iname '*.stl' -o -iname '*.ply' -o -iname '*.obj' -o -iname '*.off' \) | wc -l)"
  echo "  $(title_of "$s"): $n файлів сітки (з недокачаного архіву)" | tee "$d/extract.txt"
  touch "$d/.extracted"
}

prepare_source() {  # $1 = source: archives / link / unfinished download -> $EXT/<source>/src
  local s="$1" d="$EXT/$1" url a f keep part="" archives=()
  mkdir -p "$d"
  [ -f "$d/.extracted" ] && return 0
  if [ "$s" != prostho ]; then
    part="$(partial_in "$d")"
    if [ -z "$(archives_in "$d")" ] && [ -z "$part" ] && has_meshes "$d/src"; then
      touch "$d/.extracted"                           # folders put there by hand
      return 0
    fi
  fi
  if [ "$s" = prostho ]; then
    if [ "$PO3D" != 1 ]; then echo "  ProsthoObjects3D вимкнено (PO3D=0)"; return 1; fi
    if [ "$SMOKE" = 1 ]; then
      [ -f "$d/zips/MetaData.csv" ] || $AS synth --format prostho --patients 8 --spacing 0.8 --seed 21 --out "$d/zips"
    elif [ ! -f "$d/zips/.complete" ]; then
      $AS zenodo-download --record "$PO3D_RECORD" --out "$d/zips" --max-gb 20 --workers 6 || return 1
    fi
    while IFS= read -r a; do archives+=("$a"); done < <(archives_in "$d/zips")
    keep='\.(stl|json)$'
  else
    if [ "$SMOKE" = 1 ] && [ -z "$(archives_in "$d")" ] && [ -z "$part" ]; then
      case "$s" in
        bite2text) $AS synth --format unlabeled-bite2text --patients 6 --spacing 0.8 --seed 22 --out "$d/tmp" ;;
        bits2bites) $AS synth --format unlabeled-bits2bites --patients 4 --spacing 0.8 --seed 23 --out "$d/tmp" ;;
        stsr) $AS synth --format unlabeled-nojaw --patients 4 --spacing 0.8 --seed 24 --out "$d/tmp" ;;
      esac
      (cd "$d/tmp" && "$PY" -m zipfile -c "$d/${s}_smoke.zip" .)
      rm -rf "$d/tmp"
    fi
    while IFS= read -r a; do archives+=("$a"); done < <(archives_in "$d")
    url="$(url_of "$s")"
    if [ "${#archives[@]}" -eq 0 ] && [ -n "$url" ]; then
      f="$(basename "${url%%\?*}")"
      [[ "$f" =~ \.(zip|rar|7z|tar|tgz|gz|xz)$ ]] || f="${s}_download.zip"
      local ck=() fetch=1
      if [[ "$url" == *ditto.ing.unimore.it* ]]; then
        if [ -s "$COOKIES" ]; then
          ck=(--cookies "$COOKIES")
        elif [ -n "$part" ]; then
          fetch=0
          echo "  $(title_of "$s"): входу на ditto немає, тож не докачую."
        else
          echo "  $(title_of "$s"): потрібен вхід на ditto. Зупиніть скрипт (stop) і запустіть знову в терміналі:"
          echo "  він спитає логін і пароль."
          return 1
        fi
      fi
      if [ "$fetch" = 1 ]; then
        if $AS download --url "$url" --out "$d/$f" --workers 4 --deadline-min 240 "${ck[@]}" 2>&1 \
            | tee "$d/download.log"; then
          if [ "$(archive_kind "$d/$f")" = html ]; then
            rm -f "$d/$f"
            echo "  $(title_of "$s"): за посиланням вебсторінка, а не архів (вхід на сайт або посилання вже не діє)."
            echo "  Запросіть нове посилання і запустіть знову з $(var_of "$s")='<посилання>'."
            return 1
          fi
          archives+=("$d/$f")
          part=""
        else
          # a refusal by the site leaves only the part already downloaded; any other failure (slow
          # server, deadline) is continued by the next start, so nothing is taken out half-done
          if ! { grep -q "web page" "$d/download.log" && [ "${#ck[@]}" -gt 0 ]; }; then
            echo "  $(title_of "$s") не завантажився повністю; уже скачане збережено (повторний запуск продовжить)."
            return 1
          fi
          echo "  $(title_of "$s"): сайт ditto не віддав файл (вхід більше не діє або доступ закрито)."
          part="$(partial_in "$d")"
          if [ -z "$part" ]; then
            rm -f "$COOKIES"                  # the next start asks for the login again
            echo "  Зупиніть скрипт і запустіть знову: він спитає логін і пароль ще раз."
            return 1
          fi                                  # the session may still serve the next set: kept
        fi
      fi
    fi
    if [ "${#archives[@]}" -eq 0 ] && [ -n "$part" ]; then
      salvage_source "$s" "$part"
      return
    fi
    if [ "${#archives[@]}" -eq 0 ]; then
      echo "  $(title_of "$s"): немає даних (ні архіву в $d, ні посилання $(var_of "$s")) — пропускаю."
      return 1
    fi
    keep='\.(stl|ply|obj|off)$'
  fi
  local total_kb avail_kb
  total_kb=$(du -ck "${archives[@]}" | tail -1 | cut -f1)
  avail_kb=$(df -Pk "$WS" | awk 'NR==2{print $4}')
  if [ "$avail_kb" -lt $(( total_kb * 2 )) ]; then
    echo "  замало місця для розпакування $(title_of "$s"): архіви $((total_kb / 1000000)) ГБ, вільно $((avail_kb / 1000000)) ГБ"
    return 1
  fi
  for a in "${archives[@]}"; do extract "$a" "$d/src" "$keep" || return 1; done
  local inner=()                                       # archives inside archives
  while IFS= read -r a; do inner+=("$a"); done < <(find "$d/src" -type f \( -iname '*.zip' -o -iname '*.rar' -o -iname '*.7z' \) | sort)
  for a in "${inner[@]}"; do extract "$a" "$(dirname "$a")" "$keep" && rm -f "$a"; done
  find "$d/src" -type f \( -iname '*.stl' -o -iname '*.ply' -o -iname '*.obj' -o -iname '*.off' \) | wc -l \
    | xargs -I{} echo "  $(title_of "$s"): {} файлів сітки" | tee "$d/extract.txt"
  touch "$d/.extracted"
}

import_source() {  # $1 = source
  local s="$1" d="$EXT/$1" known=() k
  rm -rf "$d/import"
  if [ "$s" = prostho ]; then
    local meta; meta="$(find "$d/zips" "$d/src" -iname 'MetaData.csv' 2>/dev/null | head -1 || true)"
    [ -n "$meta" ] || { echo "  ProsthoObjects3D: немає MetaData.csv"; return 1; }
    $AS import-prostho --src "$d/src" --metadata "$meta" --out "$d/import" --min-accept 0.7 || return 1
  else
    for k in "${SOURCES[@]}"; do
      [ "$k" = "$s" ] && break
      [ -f "$EXT/$k/import/index.csv" ] && known+=("$EXT/$k/import")
    done
    local kn=(); [ "${#known[@]}" -gt 0 ] && kn=(--known "${known[@]}")
    $AS import-unlabeled --src "$d/src" --out "$d/import" --prefix "$(prefix_of "$s")" --source "$s" \
      --workers "$nw" "${kn[@]}" || return 1
  fi
  touch "$d/.imported"
}

pseudo_source() {  # $1 = source
  local s="$1" d="$EXT/$1" extra=() k
  local mt="$MIN_TEETH"; [ "$s" = prostho ] && mt=$(( MIN_TEETH > 6 ? 6 : MIN_TEETH ))
  if [ "$s" = stsr ]; then                     # jaws from crown widths, calibrated on the other sources
    local cal=()
    for k in prostho bite2text bits2bites; do
      [ -f "$EXT/$k/pseudo/pseudo_report.json" ] && cal+=("$EXT/$k/pseudo/pseudo_report.json")
    done
    [ "${#cal[@]}" -gt 0 ] && extra=(--jaw-calibration "${cal[@]}")
  fi
  local pw="$PSEUDO_WORKERS"; [ "$SMOKE" = 1 ] && pw=2
  $AS pseudo-label --import "$d/import" --checkpoint "$INIT_MODEL" --out "$d/pseudo" --workers "$pw" \
    --conf-min "$CONF_MIN" --tooth-conf-min "$TOOTH_CONF_MIN" --min-teeth "$mt" --max-ignored "$MAX_IGNORED" \
    --tta "$TTA" "${extra[@]}" || return 1
  local n
  n=$("$PY" -c "import json,sys; print(len(json.load(open(sys.argv[1]))['train']))" "$d/pseudo/split.json") || return 1
  if [ "$n" -gt 0 ]; then
    rm -rf "$d/processed"
    $AS preprocess --data-root "$d/pseudo" --out "$d/processed" --faces "$faces" --workers "$nw" \
      --include-unreviewed || return 1
  fi
  touch "$d/.pseudo_done"
}

cmd_pipeline() {
  echo $$ >"$PIDF"
  trap 'on_error $LINENO' ERR
  # until training starts, the data steps run again on every start: a source that was missing
  # before (no link, no sign-in) gets its chance; finished sources are skipped by their own markers
  if [ ! -f "$RUN/train/last.pt" ] && ! is_done 7; then rm -f "$RUN/.done_4" "$RUN/.done_5" "$RUN/.done_6"; fi
  local t0 s
  t0=$(date +%s)
  nw=$(( $(nproc) > 2 ? $(nproc) - 1 : 1 )); [ "$nw" -gt 24 ] && nw=24
  faces="$FACES"; [ "$SMOKE" = 1 ] && faces=3000
  if [ "$SMOKE" = 1 ]; then CONF_MIN=0.3; TOOTH_CONF_MIN=0.3; MIN_TEETH=2; MAX_IGNORED=0.95; TTA=1; fi
  echo "=================================================================="
  echo "aligner-seg: модель v2 самонавчанням $(date '+%Y-%m-%d %H:%M')  (SMOKE=$SMOKE, бюджет $BUDGET_MIN хв)"
  echo "вчитель і старт учня: $(basename "$INIT_MODEL"); псевдомітки: впевненість >= $CONF_MIN, TTA $TTA + дзеркало"
  echo "=================================================================="

  step 1 "Середовище"
  if ! "$PY" -c "import alignerseg, torch, scipy, trimesh, fast_simplification, pytest" 2>/dev/null; then
    "$PY" -m pip install -q -e "${CODE}[dev]" 2>&1 | grep -v -i "warning" || true
    "$PY" -c "import alignerseg" 2>/dev/null \
      || "$PY" -m pip install -q --break-system-packages -e "${CODE}[dev]"
    "$PY" -c "import alignerseg, torch, scipy, trimesh, fast_simplification, pytest"
  fi
  {
    date
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null || echo "no nvidia-smi"
    "$PY" -c "import sys, torch; print('python', sys.version.split()[0], '| torch', torch.__version__, '| cuda', torch.cuda.is_available(), '| gpu', torch.cuda.get_device_name(0) if torch.cuda.is_available() else '-')"
    echo "cpus $(nproc) | workers $nw | pseudo-label workers $PSEUDO_WORKERS"
    free -g | head -2
    df -h "$WS" | tail -1
  } | tee "$RUN/env.txt"
  if [ ! -f "$INIT_MODEL" ]; then
    echo "Немає моделі-вчителя $INIT_MODEL (вона є в архіві коду, models/teeth3ds_v1.pt)."
    false
  fi
  if [ "$SMOKE" != 1 ]; then
    "$PY" -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" \
      || { echo "GPU не знайдено: оберіть под з GPU (наприклад RTX A6000 або RTX 4090)."; false; }
  fi

  step 2 "Самоперевірка коду (автотести)"
  if ! is_done 2; then
    # a few threads per test process: torch's default (every core of a 192-CPU pod) made the
    # suite 4x slower there than on a laptop
    OMP_NUM_THREADS="${OMP_NUM_THREADS:-8}" MKL_NUM_THREADS="${MKL_NUM_THREADS:-8}" \
      "$PY" -m pytest -q -m "not slow" -p no:cacheprovider "$CODE/tests" | tail -n 3
    mark_done 2
  fi

  step 3 "Дані Teeth3DS+"
  if ! is_done 3; then
    mkdir -p "$RUN/import_teeth3ds"
    local old_split=""
    for s in "$WS/teeth3ds-run/import/split.json" "$WS/main-run/import_teeth3ds/split.json" \
             "$WS/clinic-run/import_teeth3ds/split.json" "$WS/tsinghua-run/import_teeth3ds/split.json"; do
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

  step 4 "Зовнішні скани без розмітки: завантаження, розпакування, імпорт"
  if ! is_done 4; then
    local got=0
    for s in "${SOURCES[@]}"; do
      echo "--- $(title_of "$s")"
      if [ -f "$EXT/$s/.imported" ]; then echo "  уже імпортовано"; got=$((got + 1)); continue; fi
      if prepare_source "$s" && import_source "$s"; then
        got=$((got + 1))
      else
        echo "  $(title_of "$s"): пропущено (див. рядки вище)"
      fi
    done
    copy_reports
    if [ "$got" -eq 0 ]; then
      echo "Жодного зовнішнього набору немає: нема на чому самонавчатися."
      false
    fi
    mark_done 4
  fi

  step 5 "Псевдомітки вчителя ($(basename "$INIT_MODEL")) і підготовка"
  if ! is_done 5; then
    for s in "${SOURCES[@]}"; do
      [ -f "$EXT/$s/.imported" ] || continue
      [ -f "$EXT/$s/.pseudo_done" ] && { echo "--- $(title_of "$s"): уже зроблено"; continue; }
      echo "--- $(title_of "$s")"
      pseudo_source "$s" || echo "  $(title_of "$s"): псевдомітки не вдалися, набір пропущено"
    done
    copy_reports
    mark_done 5
  fi

  step 6 "Спільний розподіл"
  if ! is_done 6; then
    local parts=() dirs=("'$T3/processed'") n_ps=0 n_t3 rep
    for s in "${SOURCES[@]}"; do
      [ -f "$EXT/$s/processed/index.csv" ] || continue
      local n; n=$("$PY" -c "import json,sys; print(len(json.load(open(sys.argv[1]))['train']))" "$EXT/$s/pseudo/split.json")
      [ "$n" -gt 0 ] || continue
      parts+=(--split "$EXT/$s/pseudo/split.json:$PSEUDO_REPEAT")
      dirs+=("'$EXT/$s/processed'")
      n_ps=$((n_ps + n * PSEUDO_REPEAT))
      echo "  $(title_of "$s"): $n сканів з псевдомітками"
    done
    if [ "$n_ps" -eq 0 ]; then
      echo "Вчитель не дав жодної прийнятої псевдомітки: навчати учня немає на чому (див. sources/*/pseudo_report)."
      false
    fi
    n_t3=$("$PY" -c "import json,sys; print(len(json.load(open(sys.argv[1]))['train']))" "$RUN/import_teeth3ds/split.json")
    [ "$n_t3" -gt 0 ] || { echo "У розподілі Teeth3DS+ немає навчальних сканів."; false; }
    rep="$T3_REPEAT"
    if [ -z "$rep" ]; then rep=$(( (n_ps + n_t3 - 1) / n_t3 )); [ "$rep" -lt 2 ] && rep=2; fi
    echo "  Teeth3DS+: $n_t3 навчальних x$rep; псевдомітки: $n_ps (x$PSEUDO_REPEAT)"
    $AS merge-splits --split "$RUN/import_teeth3ds/split.json:$rep" "${parts[@]}" --out "$RUN/split.json"
    (IFS=,; echo "[${dirs[*]}]") >"$RUN/processed_dirs.txt"
    mark_done 6
  fi

  step 7 "Навчання учня (бюджет $BUDGET_MIN хв)"
  if ! is_done 7; then
    local extra=()
    if [ "$SMOKE" = 1 ]; then
      extra=("train.epochs=${SMOKE_EPOCHS:-2}" train.batch_size=2 train.amp=none data.target_faces=3000
             features.k_large=64 train.log_every=0 train.warmup_epochs=1 "train.init_checkpoint=null")
    else
      extra=("train.init_checkpoint=$INIT_MODEL")
    fi
    $AS train --config "$CODE/configs/meshsegnet_selftrain.yaml" \
      "data.processed_dirs=$(cat "$RUN/processed_dirs.txt")" "data.split_file=$RUN/split.json" \
      "train.out_dir=$RUN/train" "train.num_workers=$nw" "train.time_budget_minutes=$BUDGET_MIN" \
      "train.max_minutes=$((BUDGET_MIN + 80))" "${extra[@]}"
    $AS export-model --checkpoint "$RUN/train/best.pt" --out "$RUN/model.pt"
    mark_done 7
  fi

  step 8 "Оцінка: вчитель і учень"
  if ! is_done 8; then
    local lim=() ew="$PSEUDO_WORKERS"; [ "$SMOKE" = 1 ] && ew=2
    [ -n "$EVAL_LIMIT" ] && lim=(--limit "$EVAL_LIMIT")
    # the teacher on the same scans, at the same time: the comparison never rests on numbers from
    # another run (30.10.2026: a different test set made the student look better than it was)
    $AS evaluate --checkpoint "$INIT_MODEL" --processed "$T3/processed" \
      --split "$RUN/split.json" --subset test --out "$RUN/eval_teeth3ds_teacher" "${lim[@]}" \
      >"$RUN/eval_teeth3ds_teacher.log" 2>&1 &
    local tpid=$!
    $AS evaluate --checkpoint "$RUN/model.pt" --processed "$T3/processed" \
      --split "$RUN/split.json" --subset test --out "$RUN/eval_teeth3ds" "${lim[@]}"
    echo "чекаю на оцінку вчителя (вона йшла паралельно)…"
    if ! wait "$tpid"; then
      echo "Оцінка вчителя не вдалася:"; tail -n 20 "$RUN/eval_teeth3ds_teacher.log"; false
    fi
    for s in "${SOURCES[@]}"; do
      local h="$EXT/$s/pseudo/holdout.txt"
      [ -s "$h" ] || continue
      $AS eval-holdout --import "$EXT/$s/import" --checkpoint "$INIT_MODEL" --names "$h" \
        --out "$RUN/eval_holdout/${s}_teacher.json" --workers "$ew" >/dev/null
      $AS eval-holdout --import "$EXT/$s/import" --checkpoint "$RUN/model.pt" --names "$h" \
        --out "$RUN/eval_holdout/${s}_student.json" --workers "$ew" >/dev/null
    done
    copy_reports
    "$PY" - "$RUN" "$EXT" <<'PYEOF'
import json, sys
from pathlib import Path
run, ext = Path(sys.argv[1]), Path(sys.argv[2])
titles = {"prostho": "ProsthoObjects3D", "bite2text": "Bite2Text", "bits2bites": "Bits2Bites", "stsr": "STSR 2025"}
L = ["# Учень проти вчителя", ""]
def load(p):
    return json.loads(p.read_text()) if p.exists() else None
t3 = load(run / "eval_teeth3ds" / "summary.json")
t3t = load(run / "eval_teeth3ds_teacher" / "summary.json")
L += ["## Тест Teeth3DS+ (справжні мітки)", "", "| Модель | скани | mIoU | ідентифікація зубів | межа ASSD, мм |",
      "| --- | --- | --- | --- | --- |"]
if t3t:
    L.append(f"| вчитель (teeth3ds_v1) | {t3t.get('n_scans')} | {t3t.get('miou', float('nan')):.3f} | "
             f"{t3t.get('tooth_identification', float('nan')):.3f} | {t3t.get('boundary_assd_mm', float('nan')):.3f} |")
else:
    L.append("| вчитель (teeth3ds_v1, повний тест 28.10) | 591 | 0.885 | 0.965 | 0.163 |")
if t3:
    L.append(f"| учень | {t3.get('n_scans')} | {t3.get('miou', float('nan')):.3f} | "
             f"{t3.get('tooth_identification', float('nan')):.3f} | {t3.get('boundary_assd_mm', float('nan')):.3f} |")
pa, pb = run / "eval_teeth3ds_teacher" / "per_scan.csv", run / "eval_teeth3ds" / "per_scan.csv"
if pa.exists() and pb.exists():
    from alignerseg.paired import describe, paired
    L += ["", "Ті самі скани попарно (учень проти вчителя; додатне — учень кращий):", ""]
    for metric, label in (("miou", "mIoU"), ("tooth_identification", "ідентифікація зубів"),
                          ("boundary_assd_mm", "межа ASSD")):
        L.append("- " + describe(paired(pa, pb, metric, eps=0.01 if metric != "boundary_assd_mm" else 0.005), label))
elif t3 and t3.get("n_scans") != 591:
    L += ["", f"**Увага:** учня оцінено на {t3.get('n_scans')} сканах, а вчителя — на 591: порівняння некоректне."]
L += ["", "## Відкладені скани зовнішніх наборів (без міток)", "",
      "Геометричні позначки: номери не по дузі, зуб не на своєму боці, мітка в кількох місцях, сумнівна нумерація, "
      "орієнтація. Менше — краще, але це не точність. Конструкції й коронки ProsthoObjects3D звірено з рамками "
      "та номерами з MetaData.csv: це справжня перевірка.", "",
      "| Набір | модель | скани | геом. позначки | зубів у середньому | впевненість | скан-боді/формувачі не як зуб | коронки з правильним номером |",
      "| --- | --- | --- | --- | --- | --- | --- | --- |"]
fmt = lambda v, p=False: "—" if v is None else (f"{100 * v:.1f}%" if p else f"{v}")
for s, title in titles.items():
    for who, label in (("teacher", "вчитель"), ("student", "учень")):
        d = load(run / "eval_holdout" / f"{s}_{who}.json")
        if not d:
            continue
        x = d["summary"]
        num = lambda v, f: "—" if v is None else format(v, f)  # noqa: E731
        L.append(f"| {title} | {label} | {x.get('scans')} | {fmt(x.get('geometric_flag_share'), True)} | "
                 f"{num(x.get('mean_teeth'), '.1f')} | {num(x.get('mean_conf'), '.3f')} | "
                 f"{fmt(x.get('constructions_not_teeth'), True)} | {fmt(x.get('crown_numbers_right'), True)} |")
L += ["", "## Псевдомітки", "", "| Набір | сканів | прийнято | відкладено | головні причини відмови |", "| --- | --- | --- | --- | --- |"]
for s, title in titles.items():
    r = load(ext / s / "pseudo" / "pseudo_report.json")
    if not r:
        continue
    reasons = "; ".join(f"{k} ({v})" for k, v in list(r.get("reasons", {}).items())[:3])
    L.append(f"| {title} | {r['scans']} | {r['accepted']} ({fmt(r.get('accepted_share'), True)}) | {r['held_out']} | {reasons} |")
(run / "compare.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
PYEOF
    mark_done 8
  fi

  step 9 "Архів результатів"
  local result
  result="$(package "")"
  mark_done 9
  trap - ERR
  local mins=$(( ($(date +%s) - t0) / 60 ))
  echo
  echo "=================================================================="
  echo "ГОТОВО за $mins хв. Результати: $result"
  echo
  echo "1) JupyterLab, панель зліва: права кнопка на файлі results_selftrain_... -> Download"
  echo "2) Надішліть цей файл у чат."
  echo "3) Зупиніть под (Pods -> Stop), щоб він не тарифікувався. Дані лишаться на диску /workspace."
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
