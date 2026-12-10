#!/usr/bin/env bash
# What is left of a package's audit and whose decision it waits for: finds the package's audit record and prints
# its closing section. Reads only; run it anywhere inside a clone of dental_os.
#   bash skills/dental-os-audit-fix/scripts/audit_left.sh packages/<name>
# dental-ceph keeps the record in docs/audit_<date>.md with a last section "Що лишилося" (what is left: what is
# needed and who decides). Other packages keep it elsewhere (dental-seg: a section of docs/STATUS.md), so when no
# such file is found the script lists the headings of the package's state files that speak of the audit.
# Exit code: 0 a record or a heading was found, 1 nothing found, 2 not a package directory of a clone.
set -u
[ $# -ge 1 ] || { sed -n '2,8p' "$0"; exit 2; }
pkg=${1%/}
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) && cd "$ROOT" || { echo "не в клоні репозиторію"; exit 2; }
[ -d "$pkg" ] || { echo "немає теки $pkg (дай її як packages/<назва>, від кореня клону)"; exit 2; }
files=$(ls "$pkg"/docs/audit_*.md "$pkg"/docs/gates/audit-*.md "$pkg"/docs/reviews/*audit*.md 2>/dev/null | sort)
if [ -z "$files" ]; then
  echo "у $pkg/docs окремого запису аудиту немає; заголовки файлів стану, де згадано аудит:"
  found=1
  for f in "$pkg"/docs/STATUS.md "$pkg"/README.md "$pkg"/docs/plan.md "$pkg"/CLAUDE.md; do
    [ -f "$f" ] || continue
    hits=$(grep -n -i -E '^#+ .*(audit|аудит)' "$f") || continue
    echo "$hits" | sed "s#^#$f:#"; found=0
  done
  [ $found -eq 0 ] || echo "(жодного) - звіт аудиту лежить у Проєкті: claude/audit-<пакет>-<дата>.md"
  exit $found
fi
echo "== записи аудиту в $pkg:"; echo "$files"
# several records: the one committed last (names like audit_<day>_<month> do not sort by date)
f=$(for x in $(echo "$files" | grep '/docs/audit_' || echo "$files"); do echo "$(git log -1 --format=%ct -- "$x" 2>/dev/null || echo 0) $x"; done | sort -n | tail -n 1 | cut -d' ' -f2-)
echo "== розділи $f:"; grep -n '^## ' "$f"
if grep -q '^## Що лишилося' "$f"; then
  echo; echo "== розділ «Що лишилося»:"
  awk '/^## Що лишилося/{p=1; print; next} p&&/^## /{exit} p' "$f"
else
  echo; echo "розділу «Що лишилося» в цьому записі немає: дивись розділи вище й файл стану пакета"
fi
