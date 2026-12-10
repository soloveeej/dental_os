#!/usr/bin/env bash
# A deliberate breakage in a throw-away copy of a package: does a test fail when the fix is taken out?
# The working tree is never changed. The package is copied to a temporary folder (its models/ linked, not copied:
# the tests only read them), pytest runs there once on the unbroken copy, then exactly one occurrence of <old text>
# in <file> is replaced by <new text> and pytest runs again.
#   bash skills/dental-os-audit-fix/scripts/break_and_test.sh <package dir> <file inside it> '<old text>' '<new text>' <pytest args...>
# Example (audit breakage B12: an artifact mapped to gingiva instead of "ignore"):
#   bash skills/dental-os-audit-fix/scripts/break_and_test.sh packages/dental-seg src/dentalseg/v1map.py \
#        '103: V1_IGNORE' '103: 0' tests/dentalseg/test_ds_v1map.py
# Prints CAUGHT (the tests pass on the unbroken copy and fail on the broken one: a test holds the fix) or
# NOT CAUGHT (they pass on both: write the test).
# Exit code: 0 caught, 1 not caught, 2 nothing can be concluded - the breakage could not be applied, the tests do not
# pass or are all skipped before the breakage (no torch, no weights), or pytest broke down instead of failing.
# <file> and the pytest arguments are relative to <package dir>. Only the package is copied: a test that needs
# files of the repository root (the model registry) skips in the copy. PY picks the interpreter: default python3;
# PY=uv is the repository's uv environment (<clone>/.venv/bin/python - the one without torch); or a path to a
# python. ("uv run python" does not work here: in the temporary copy uv would build a new, empty environment.)
set -u
[ $# -ge 5 ] || { sed -n '2,17p' "$0"; exit 2; }
PKG="$(cd "$1" 2>/dev/null && pwd)" || { echo "no such package directory: $1 (give it as packages/<name>, from the clone's root)"; exit 2; }
PKGARG="$1"; FILE="$2"; OLD="$3"; NEW="$4"; shift 4
[ -f "$PKG/$FILE" ] || { echo "no such file in the package: $FILE (give it relative to $PKGARG)"; exit 2; }
PY="${PY:-python3}"
if [ "$PY" = "uv" ]; then
  PY="$(git -C "$PKG" rev-parse --show-toplevel 2>/dev/null)/.venv/bin/python"
  [ -x "$PY" ] || { echo "no uv environment at $PY: run 'uv sync --all-packages' in the clone first"; exit 2; }
fi
case "$PY" in */*) [ -x "$PY" ] && PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")";; esac    # a relative path survives the cd below
TMP="$(mktemp -d "${TMPDIR:-/tmp}/breakage.XXXXXX")"
TMP="$(cd "$TMP" && pwd -P)"        # the real path: Python reports modules by it (macOS: /var is a link)
trap 'rm -rf "$TMP"' EXIT
mkdir "$TMP/pkg"
(cd "$PKG" && tar -cf - --exclude=./models --exclude=__pycache__ --exclude=.pytest_cache --exclude=.venv .) | tar -xf - -C "$TMP/pkg"
[ -d "$PKG/models" ] && ln -s "$PKG/models" "$TMP/pkg/models"
cd "$TMP/pkg" || exit 2
SRC="$TMP/pkg/src"; [ -d "$SRC" ] || SRC="$TMP/pkg"
where=$(PYTHONPATH="$SRC" $PY -c "import importlib, sys; m = sys.argv[1].split('/')[1] if sys.argv[1].startswith('src/') else None; print(importlib.import_module(m).__file__ if m else 'n/a')" "$FILE" 2> "$TMP/import.txt")
case "$where" in "$TMP"/*|n/a) ;; *) echo "the copy is not what Python imports (${where:-import failed: $(tail -n 1 "$TMP/import.txt")}): the result would say nothing"; exit 2;; esac

PYTHONPATH="$SRC" $PY -m pytest -q -p no:cacheprovider "$@" > "$TMP/before.txt" 2>&1
rc=$?
if [ $rc -ne 0 ] || ! grep -qE "[0-9]+ passed" "$TMP/before.txt"; then
  tail -n 3 "$TMP/before.txt" | cut -c1-200
  echo "BEFORE the breakage these tests do not pass, or none of them ran (exit $rc): nothing can be concluded"
  exit 2
fi
echo "before the breakage: $(tail -n 1 "$TMP/before.txt" | cut -c1-120)"

$PY - "$TMP/pkg/$FILE" "$OLD" "$NEW" <<'PYEOF' || exit 2
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text(encoding="utf-8")
n = s.count(sys.argv[2])
if n != 1:
    sys.exit(f"the old text occurs {n} times in {p.name}: it must occur exactly once")
p.write_text(s.replace(sys.argv[2], sys.argv[3]), encoding="utf-8")
PYEOF
PYTHONPATH="$SRC" $PY -m pytest -q -p no:cacheprovider "$@" > "$TMP/out.txt" 2>&1
rc=$?
tail -n 3 "$TMP/out.txt" | cut -c1-200
if [ $rc -ne 0 ] && grep -qE "[0-9]+ failed" "$TMP/out.txt"; then
  echo "CAUGHT: with '$OLD' -> '$NEW' in $FILE, pytest fails"; exit 0
elif [ $rc -eq 0 ]; then
  echo "NOT CAUGHT: with '$OLD' -> '$NEW' in $FILE, pytest still passes - no test holds this"; exit 1
else
  echo "pytest broke down on the broken copy without a failed test (exit $rc): neither caught nor not caught - read the lines above"; exit 2
fi
