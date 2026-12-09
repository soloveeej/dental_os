#!/usr/bin/env bash
# A deliberate breakage in a throw-away copy of a package: does a test fail when the fix is taken out?
# The working tree is never touched. The package is copied to a temporary folder (its models/ linked, not copied),
# exactly one occurrence of <old text> in <file> is replaced by <new text>, and pytest runs there on the copy.
#   bash skills/dental-os-audit-fix/scripts/break_and_test.sh <package dir> <file inside it> '<old text>' '<new text>' <pytest args...>
# Example (audit breakage B12: an artifact mapped to gingiva instead of "ignore"):
#   bash skills/dental-os-audit-fix/scripts/break_and_test.sh packages/dental-seg src/dentalseg/v1map.py \
#        '103: V1_IGNORE' '103: 0' tests/dentalseg/test_ds_v1map.py
# Prints CAUGHT (pytest failed on the broken copy: the test holds the fix) or NOT CAUGHT (it passed: write the test).
# Exit code: 0 caught, 1 not caught, 2 the breakage could not be applied or pytest did not run. <file> and the
# pytest arguments are relative to <package dir>. PY picks the interpreter: default python3; PY=uv is the
# repository's uv environment (<clone>/.venv/bin/python - the one without torch); or a path to a python.
# ("uv run python" does not work here: in the temporary copy uv would build a new, empty environment.)
set -u
[ $# -ge 5 ] || { sed -n '2,14p' "$0"; exit 2; }
PKG="$(cd "$1" 2>/dev/null && pwd)" || { echo "no such package directory: $1 (give it as packages/<name>, from the clone's root)"; exit 2; }
PKGARG="$1"; FILE="$2"; OLD="$3"; NEW="$4"; shift 4
[ -f "$PKG/$FILE" ] || { echo "no such file in the package: $FILE (give it relative to $PKGARG)"; exit 2; }
PY="${PY:-python3}"
if [ "$PY" = "uv" ]; then
  PY="$(git -C "$PKG" rev-parse --show-toplevel 2>/dev/null)/.venv/bin/python"
  [ -x "$PY" ] || { echo "no uv environment at $PY: run 'uv sync --all-packages' in the clone first"; exit 2; }
fi
TMP="$(mktemp -d "${TMPDIR:-/tmp}/breakage.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
mkdir "$TMP/pkg"
(cd "$PKG" && tar -cf - --exclude=./models --exclude=__pycache__ --exclude=.pytest_cache --exclude=.venv .) | tar -xf - -C "$TMP/pkg"
[ -d "$PKG/models" ] && ln -s "$PKG/models" "$TMP/pkg/models"
python3 - "$TMP/pkg/$FILE" "$OLD" "$NEW" <<'PYEOF' || exit 2
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text(encoding="utf-8")
n = s.count(sys.argv[2])
if n != 1:
    sys.exit(f"the old text occurs {n} times in {p.name}: it must occur exactly once")
p.write_text(s.replace(sys.argv[2], sys.argv[3]), encoding="utf-8")
PYEOF
cd "$TMP/pkg" || exit 2
SRC="$TMP/pkg/src"; [ -d "$SRC" ] || SRC="$TMP/pkg"
where=$(PYTHONPATH="$SRC" $PY -c "import importlib, sys; m = sys.argv[1].split('/')[1] if sys.argv[1].startswith('src/') else None; print(importlib.import_module(m).__file__ if m else 'n/a')" "$FILE" 2>/dev/null)
case "$where" in "$TMP"/*|n/a) ;; *) echo "the copy is not what Python imports ($where): result would say nothing"; exit 2;; esac
PYTHONPATH="$SRC" $PY -m pytest -q -p no:cacheprovider "$@" > "$TMP/out.txt" 2>&1
rc=$?
tail -n 3 "$TMP/out.txt" | cut -c1-200
if [ $rc -ne 0 ] && grep -qE "[0-9]+ failed|[0-9]+ error" "$TMP/out.txt"; then
  echo "CAUGHT: with '$OLD' -> '$NEW' in $FILE, pytest fails"; exit 0
elif [ $rc -eq 0 ]; then
  echo "NOT CAUGHT: with '$OLD' -> '$NEW' in $FILE, pytest still passes - no test holds this"; exit 1
else
  echo "pytest did not run cleanly (exit $rc): neither caught nor not caught"; exit 2
fi
