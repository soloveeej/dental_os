#!/usr/bin/env bash
# The read-only checks of the lift on the files staged or changed in the clone: the privacy guard, the commit hooks,
# the ignore rules, the two scanners.  Prints every command and its output; changes nothing.
# usage: run_checks.sh <clone> <folder with the tools> <file with the personal patterns>
set -u
clone="$1"; tools="$2"; patterns="$3"
cd "$clone" || exit 2
list="$(mktemp -p "${TMPDIR:-/tmp}" lift-files.XXXXXX)"
{ git diff --cached --name-only -z; git diff --name-only -z; } > "$list"
echo "\$ git rev-parse --short HEAD"; git rev-parse --short HEAD
echo "\$ { git diff --cached --name-only -z; git diff --name-only -z; } | tr '\\0' '\\n' | wc -l   # files staged or changed"
tr '\0' '\n' < "$list" | wc -l
echo "\$ <those files> | xargs -0 python3 scripts/guard_private_files.py"
xargs -0 python3 scripts/guard_private_files.py < "$list"; echo "exit: $?"
echo "\$ <those files> | xargs -0 uv run --no-sync pre-commit run --files"
xargs -0 uv run --no-sync pre-commit run --files < "$list" 2>&1 | grep -v UV_NATIVE_TLS; echo "exit: ${PIPESTATUS[0]}"
echo "\$ git diff --cached --name-only | git check-ignore --no-index --stdin | wc -l   # staged paths the ignore rules refuse"
git diff --cached --name-only | git check-ignore --no-index --stdin | wc -l
echo "\$ python3 -I skills/dental-os-handover/scripts/secret_scan.py docs/handoff/dental-ct"
python3 -I skills/dental-os-handover/scripts/secret_scan.py docs/handoff/dental-ct; echo "exit: $?   (1 = something was found: read the two lines above)"
echo "\$ python3 personal_scan.py <patterns outside the repository> docs/handoff/dental-ct | <kinds: lines, files>"
python3 "$tools/personal_scan.py" "$patterns" docs/handoff/dental-ct 2>/dev/null | awk -F'\t' 'NF==3{k[$2]+=$3; f[$2]++} END{for(x in k) print "   " x ": lines " k[x] ", files " f[x]}' | sort
rm -f "$list"
