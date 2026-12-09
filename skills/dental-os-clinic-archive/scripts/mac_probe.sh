#!/usr/bin/env bash
# What already lies in the census folders of the clinic's computer - without printing a patient's name.
# Run ON the clinic's computer through the chat's link: pass this file's text as the command of device_bash
# (or `bash mac_probe.sh [MNT_DIR]` there; MNT_DIR defaults to $HOME/mnt, where the connected folders are mounted).
#
# Prints the connected folders and, for every _Q4* folder at their top level, only the names this work itself
# gave: the known lists and texts, and files with plain ASCII names inside the known subfolders (scripts, run
# summaries, caches, a working folder). Code and texts come with size and sha256 (compare with
# packages/dental-photo/tools/archive_census/README.md); data files with their size only - their content is never
# read. Anything else - a file someone put there, a scan folder - is counted, and its name is NOT shown.
set -u
M="${1:-$HOME/mnt}"
KNOWN_TOP='^(ПРОЧИТАЙ\.txt|candidates\.csv|views_by_photo\.csv|STL_для_тесту_і_валідації\.csv|СКАСОВАНО_STL_для_тесту_і_валідації\.csv)$'
KNOWN_SUB='^(скрипти|підсумки_прогонів|кеш_підрахунку|робоча)/[A-Za-z0-9_.-]+$'
echo "== connected folders"
ls "$M" 2>/dev/null || { echo "no folders connected: add one in the Claude desktop app"; exit 1; }
for d in "$M"/*; do
  [ -d "$d" ] || continue
  find "$d/" -maxdepth 1 -name '_Q4*' -type d 2>/dev/null | while read -r q; do
    q=${q/\/\//\/}
    echo "--- ${q#"$M"/}"
    hidden=0
    while read -r f; do
      rel=${f#"$q"/}
      case "$rel" in */.DS_Store|.DS_Store) continue ;; esac
      if printf '%s\n' "$rel" | grep -Eq "$KNOWN_TOP|$KNOWN_SUB"; then
        case "$rel" in
          *.py|*.sh|*.txt|*.md|*.onnx|*.xml) printf '%s  %9s  %s\n' "$(sha256sum "$f" | cut -c1-16)" "$(stat -c %s "$f")" "$rel" ;;
          *) printf '%s  %9s  %s\n' "(data, not read) " "$(stat -c %s "$f")" "$rel" ;;
        esac
      else
        hidden=$((hidden + 1))
      fi
    done < <(find "$q" -path "$q/STL" -prune -o -type f -print 2>/dev/null | sort)
    [ "$hidden" -gt 0 ] && echo "$hidden other files (names not shown)"
    [ -d "$q/STL" ] && echo "STL/: $(find "$q/STL" -mindepth 1 -maxdepth 1 -type d | wc -l) folders, $(find "$q/STL" -type f | wc -l) files (not listed)"
  done
done
echo "== python: $(python3 -V 2>&1); pillow: $(python3 -c 'import PIL; print(PIL.__version__)' 2>&1 | tail -1); cv2: $(python3 -c 'import cv2; print(cv2.__version__, hasattr(cv2, "CascadeClassifier"))' 2>&1 | tail -1)"
