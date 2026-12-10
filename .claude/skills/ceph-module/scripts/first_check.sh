#!/bin/bash
# Перші дії в новому чаті: стан клону й пакета dental-ceph. Нічого не змінює, крім git fetch.
# usage: first_check.sh [REPO_ROOT]   (без аргументу — корінь репозиторію, у якому запущено)
set -u
ROOT=${1:-$(git rev-parse --show-toplevel 2>/dev/null)}
[ -n "$ROOT" ] && cd "$ROOT" || { echo "не в репозиторії: спершу підключи soloveeej/dental_os"; exit 2; }
P=packages/dental-ceph
[ -d "$P" ] || { echo "немає $P — це не dental_os"; exit 2; }
echo "== репозиторій: $ROOT"
git fetch -q origin || echo "!! git fetch не вдався — стан origin може бути старий"
git status -sb | head -1
n=$(git status --short | wc -l)
if [ "$n" -gt 0 ]; then echo "!! незакомічених чи неслідкованих файлів: $n (показано до 8) — чужих змін не чіпай, спитай"; git status --short | head -8; fi
read -r behind ahead < <(git rev-list --left-right --count origin/main...HEAD 2>/dev/null)
echo "== позаду origin/main: ${behind:-?}; попереду: ${ahead:-?}"
[ "${behind:-0}" -gt 0 ] && echo "   позаду: без своїх комітів — git merge --ff-only origin/main; зі своїми — git rebase origin/main"
[ -x .git/hooks/pre-commit ] || echo "!! хуків pre-commit у клоні немає: uv run pre-commit install (або перед комітом uv run pre-commit run --files <файли>)"
[ -d .venv ] || echo "!! середовища немає: uv sync --all-packages"
[ "$(git rev-parse --is-shallow-repository)" = true ] && echo "!! клон неглибокий: перед merge-base зроби git fetch --deepen=200"
echo "== stash: $(git stash list | wc -l) | worktree: $(git worktree list | wc -l) | гілки: $(git branch | wc -l)"
echo "== версія пакета: $(grep -m1 '^version' $P/pyproject.toml) | $(grep -m1 '__version__' $P/src/dentalceph/__init__.py)"
echo "== останні коміти пакета на origin/main:"
git log --format='%h %ad %s' --date=short -5 origin/main -- $P
echo "== файли стану (читати в такому порядку):"
echo "CLAUDE.md"; echo "docs/architecture.md"
grep -n -m1 '^## Стан' $P/README.md | sed "s#^#$P/README.md:#"
grep -n -m1 '^## Відкриті питання' $P/README.md | sed "s#^#$P/README.md:#"
grep -n -m1 '^## Як продовжити' $P/README.md | sed "s#^#$P/README.md:#"
grep -H -n '^## Що лишилося' $P/docs/audit_*.md
grep -n -m1 '^## Питання до лікаря' $P/docs/stage2.md | cut -c1-60 | sed "s#^#$P/docs/stage2.md:#"
echo "== реєстр рішень ($P/configs/decisions.yaml):"
awk '/^decisions:/{s="d"} /^unnumbered:/{s="u"} /^open:/{s="o"} s!="u"&&/^  [^ #-][^:]*:$/{c[s]++} s=="u"&&/^- /{c[s]++} END{printf "рішень %d, без номера %d, відкритих питань %d\n", c["d"], c["u"], c["o"]}' $P/configs/decisions.yaml
echo "== далі: нотатка Проєкту claude/ceph-analysis.md і claude/index.md (project_read)"
