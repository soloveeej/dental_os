#!/usr/bin/env bash
# What already lies in the census folders of the clinic's computer - without printing a patient's name.
# Run ON the clinic's computer through the chat's link, in the Linux shell of device_bash (it uses sha256sum and
# `stat -c`): `bash <the _Q4 folder>/скрипти/mac_probe.sh [MNT_DIR]`, or this file's text as the command.
# MNT_DIR defaults to $HOME/mnt, where the connected folders are mounted.
#
# It looks for folders named _Q4* down to three levels below each connected folder and prints, for each, ONLY the
# files whose exact names are listed below - the names this work itself gave: the doctor's lists and texts, the
# census scripts, their saved outputs and their caches. Code and texts come with size and sha256 (compare with
# packages/dental-photo/tools/archive_census/README.md and with the copies in the repository); data files with
# their size only - their content is never read. Every other file - one that someone put there, a library, a scan -
# is counted, and its name is NOT shown; folders between a connected folder and a _Q4* folder are shown as `*`.
# The list of names is the whole of what may be printed: a new output name is added here first.
set -u
M="${1:-$HOME/mnt}"
SCRIPTS='cards_census\.py|cards_split\.py|cards_views\.py|docx_census\.py|exif_census\.py|extra\.py|flow\.py|keywords\.py|q4_faces\.py|q4_split\.py|q4_views\.py|structure\.py|mac_probe\.sh|names_check\.py|face_detection_yunet_2023mar\.onnx'
OUTPUTS='cards\.out|cviews\.out|views\.out|views2\.out|faces\.out|faces2\.out|faces3\.out|census\.json|census\.err|cards_split\.out|q4_split\.out'
CACHES='cards_cache\.jsonl|cards_views\.jsonl|q4_features\.jsonl|q4_yunet\.jsonl|q4_sessions\.json'
KNOWN="^(ПРОЧИТАЙ\.txt|candidates\.csv|views_by_photo\.csv|STL_для_тесту_і_валідації\.csv|СКАСОВАНО_STL_для_тесту_і_валідації\.csv|скрипти/($SCRIPTS)|підсумки_прогонів/($OUTPUTS)|кеш_підрахунку/($CACHES)|робоча/($SCRIPTS|$OUTPUTS|$CACHES))$"
echo "== connected folders"
ls "$M" 2>/dev/null || { echo "no folders connected: add one in the Claude desktop app"; exit 1; }
found=0
for d in "$M"/*; do
  [ -d "$d" ] || continue
  while IFS= read -r q; do
    q=${q/\/\//\/}
    found=$((found + 1))
    inner=${q#"$d"/}                                  # the folders between the connected folder and the _Q4* one
    echo "--- $(basename "$d")/$(printf '%s' "$inner" | awk -F/ '{for (i = 1; i < NF; i++) printf "*/"; print $NF}')"
    hidden=0
    while IFS= read -r f; do
      rel=${f#"$q"/}
      case "$rel" in */.DS_Store|.DS_Store) continue ;; esac
      if printf '%s\n' "$rel" | grep -Eq "$KNOWN"; then
        case "$rel" in
          *.py|*.sh|*.txt|*.onnx) printf '%s  %9s  %s\n' "$(sha256sum "$f" | cut -c1-16)" "$(stat -c %s "$f")" "$rel" ;;
          *) printf '%s  %9s  %s\n' "(data, not read) " "$(stat -c %s "$f")" "$rel" ;;
        esac
      else
        hidden=$((hidden + 1))
      fi
    done < <(find "$q" -path "$q/STL" -prune -o -type f -print 2>/dev/null | sort)
    [ "$hidden" -gt 0 ] && echo "$hidden other files (names not shown)"
    [ -d "$q/STL" ] && echo "STL/: $(find "$q/STL" -mindepth 1 -maxdepth 1 -type d | wc -l) folders, $(find "$q/STL" -type f | wc -l) files (not listed)"
  done < <(find "$d/" -maxdepth 3 -type d -name '_Q4*' 2>/dev/null | sort)
done
[ "$found" -eq 0 ] && echo "no _Q4* folder within three levels of the connected folders: nothing was counted here, or the folders lie deeper"
echo "== python: $(python3 -V 2>&1); pillow: $(python3 -c 'import PIL; print(PIL.__version__)' 2>&1 | tail -1); cv2: $(python3 -c 'import cv2; print(cv2.__version__, hasattr(cv2, "CascadeClassifier"))' 2>&1 | tail -1)"
