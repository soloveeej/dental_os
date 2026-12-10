#!/bin/bash
# Тести dental-ceph так, як їх запускали в чаті «ТРГ». Запускати в клоні dental_os (з будь-якої його теки).
# Журнал закінчується рядком exit=<код>; сам скрипт повертає той самий код. Журнал попереднього прогону
# стирається на старті (рядка exit= у ньому немає, доки прогін іде); повний вивід — поруч, у *.full.log.
# LOG_DIR — тека поза клоном, абсолютним шляхом (відносний рахується від кореня клону); типово /tmp.
# usage: run_tests.sh package|root|guard|config [LOG_DIR]
#        run_tests.sh quick <файл тестів> [LOG_DIR]
#   package — увесь набір пакета (хвилини: запускай у фоні й чекай на рядок exit= у журналі)
#   root    — тести репозиторію (контракти між пакетами, сторож)
#   guard   — сторож приватності на змінених і нових файлах (ще не закомічених)
#   config  — dentalceph check-config
#   quick F — один файл тестів
set -u
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) && cd "$ROOT" || { echo "не в репозиторії"; exit 2; }
what=${1:-package}
if [ "$what" = quick ]; then file=${2:?назви файл тестів}; LOG=${3:-/tmp}; else LOG=${2:-/tmp}; fi
mkdir -p "$LOG"; log="$LOG/dental_ceph_${what}.log"
full="${log%.log}.full.log"
{ date; echo "працює: $what (повний вивід - $full)"; } > "$log"          # no exit= line while the run goes
run() { "$@" > "$full" 2>&1; rc=$?; { date; grep -v UV_NATIVE_TLS "$full" | tail -15; echo "exit=$rc"; } > "$log"; }
case "$what" in
  package) run uv run pytest packages/dental-ceph -p no:cacheprovider -o addopts="" -q;;
  root)    run uv run pytest tests -p no:cacheprovider -o addopts="" -q;;
  quick)   run uv run pytest "$file" -p no:cacheprovider -o addopts="" -q;;
  config)  run bash -c 'cd packages/dental-ceph && uv run dentalceph check-config';;
  guard)   files=()
           while IFS= read -r -d '' f; do [ -e "$f" ] && files+=("$f"); done < <( { git diff --name-only -z; git diff --name-only --cached -z; git ls-files -o --exclude-standard -z; } | sort -zu )
           if [ ${#files[@]} -eq 0 ]; then { date; echo "змінених файлів немає"; echo "exit=0"; } > "$log"
           else run uv run python scripts/guard_private_files.py "${files[@]}"; sed -i "1a перевірено файлів: ${#files[@]}" "$log"; fi;;
  *) echo "usage: run_tests.sh package|root|guard|config [LOG_DIR]  |  run_tests.sh quick <файл> [LOG_DIR]"; exit 2;;
esac
tail -6 "$log"; echo "журнал: $log"
exit "$(sed -n 's/^exit=//p' "$log" | tail -1)"
