# Посадка етапів у `main`

Знімок на 10.12.2026, `main` @ `8c36fd3`; правду кажуть файли. Записано з посадки етапів аудиту dental-ct
25–26.11.2026 (скрипти тієї посадки — `packages/dental-ct/docs/history/chat-scripts/` і
`packages/dental-ct/docs/history/handover-2026-12-04/scripts/`); команди розділів 2–4 перевірено 10.12.2026 на
пробному клоні з навмисним конфліктом.

Назви: `wip/<пакет>-<етап>` — гілка етапу (для зміни не з аудиту `<етап>` — коротка назва зміни латиницею);
`../wt_<етап>` — її робоче дерево; `wip/<пакет>-land` і `../wt_land` — гілка й дерево посадки.

## 1. Перед посадкою

1. Кожен етап має висновок рецензента «готово до main» у своєму записі.
2. `git fetch origin` і перегляд того, що з'явилось у `main` від інших чатів:
   `git log --oneline <основа гілок>..origin/main` і `git diff --stat <основа>..origin/main -- packages/<пакет>`.
   Основа гілки — `git merge-base origin/main wip/<пакет>-<етап>`.
3. Гілка етапу лишилась від попереднього чату — її дерево створюється з гілки на GitHub:
   `git fetch -q origin wip/<пакет>-<етап> && git worktree add ../wt_<етап> wip/<пакет>-<етап>`
   (git сам заводить локальну гілку, що стежить за `origin`). Яку гілку брати, каже запис етапу; гілок кілька
   або жодної — спитай користувача.
4. Виправлений ранній етап зливай униз у гілки наступних (2–3 → 4 → 5 → 6): `git -C ../wt_<наступний> merge --no-edit
   wip/<пакет>-<попередній>`; коміту злиття дай префікс пакета й рядки сесії (`git commit --amend -F <файл>`).

## 2. Пробне злиття

```bash
git config rerere.enabled true
git worktree add -q --detach ../wt_trial wip/<пакет>-<останній етап>
git -C ../wt_trial merge --no-edit wip/<пакет>-<попередній етап>          # конфлікти розв'яжи тут
git -C ../wt_trial add -A && git -C ../wt_trial -c core.hooksPath=/dev/null commit -q --no-edit   # лише в пробному дереві, без пушу
git worktree remove --force ../wt_trial && git worktree prune
```

- На пробному дереві одразу проганяй статичні правила пакета й тести, які читають похідні файли.
- Похідні файли після злиття генеруй наново (у dental-ct — `.venv/bin/python -I packages/dental-ct/scripts/traceability.py`
  з кореня дерева).
- Записане розв'язання (`rerere`) повториться при справжньому злитті — git пише `Resolved '<файл>' using previous
  resolution`, але злиття все одно зупиняється: перевір файл, `git add <файл>` і закоміть. Якщо `git merge --abort`
  не спрацював — `git reset --merge`.

## 3. Дерево посадки

Свіжий `main` плюс усі готові етапи, без комітів WIP (у `main` вони не йдуть):

```bash
git fetch -q origin
git worktree add -q ../wt_land -b wip/<пакет>-land origin/main
git -C ../wt_land merge --squash wip/<пакет>-<останній етап>      # останній етап уже містить попередні (розд. 1, п. 4)
git -C ../wt_land reset -q                                       # зняти з індексу: коміти складаються за префіксами
```

На цьому дереві, по черзі під одним замком (нові журнали: дерево нове):

```bash
bash skills/dental-os-stage-gate/scripts/files.sh "$PWD/../wt_land" "$AUDIT_DIR/land-ct.log"                 # повний набір пакета
PKG=dental-case bash skills/dental-os-stage-gate/scripts/files.sh "$PWD/../wt_land" "$AUDIT_DIR/land-case.log"  # споживач виходів
bash skills/dental-os-stage-gate/scripts/root_tests.sh "$PWD/../wt_land" "$AUDIT_DIR/land-root.log"          # тести репозиторію
python3 -I skills/dental-os-stage-gate/scripts/sum_log.py "$AUDIT_DIR"/land-*.log
```

Тести з torch і повільний сухий прогін — якщо середовище має torch; інакше в записі «не запускалось».
Падіння тут — частина гейту: виправлення йде в гілку етапу (з тестом і записом), дерево посадки складається заново.
25–26.11 те саме дерево складали інакше — різницею пакета між основою й останнім етапом
(`git diff --binary <основа> wip/<…> -- packages/<пакет> | git apply --index`): так теж можна, коли `main` за цей час
пакета не чіпав.

## 4. Коміти й пуш

```bash
cd ../wt_land
git add packages/<пакет> && git commit -q -F <повідомлення ct:>           # пакет і докази етапів
git add packages/dental-case && git commit -q -F <повідомлення case:>     # лише якщо змінився контракт чи фікстури
git add -A && git commit -q -F <повідомлення root:>                       # лише якщо є кореневі файли
git status --short                                                        # має бути порожньо
git fetch -q origin && test "$(git rev-parse origin/main)" = "$(git rev-parse HEAD~<кількість твоїх комітів>)" \
    && git push origin HEAD:main
git fetch -q origin && git log --oneline -1 origin/main                   # має показати останній із твоїх комітів
```

- Перевірка `test …` не пускає пуш, якщо `main` тим часом зрушив: тоді `git rebase -q origin/main`, тести репозиторію
  ще раз (новий журнал), і та сама пара команд знову. Примусового пушу в `main` не буває.
- Гук виправив файл і коміт не відбувся — `git add` і той самий коміт ще раз.
- Окремий коміт на префікс: `ct:` — пакет і його докази; `case:` — фікстури й контракт платформи; `root:` —
  `docs/architecture.md` та інше кореневе. Зміна контракту, що зачіпає кілька пакетів, може бути одним комітом
  (`CLAUDE.md`, п. 8).
- Повідомлення англійською: що змінено по знахідках, чим перевірено (команда й число), що не запускалось; останні
  два рядки — ті, яких вимагає сесія.
- Конфлікт у журналі, який дописують обидві сторони (`docs/STATUS.md` іншого пакета): лиши обидва записи, спершу
  рядки `main`.

## 5. Після посадки

1. `git log --oneline -1 origin/main` показує останній із твоїх комітів; у клоні — `git merge -q --ff-only origin/main`.
2. Гілку посадки, що розійшлася зі своєю копією на GitHub (після ребейзу), поверни до стану GitHub
   (`git reset --hard origin/wip/<пакет>-land`, перевіривши, що її коміти вже є в `main`); примусово не пуш.
3. Гілки WIP і дерева лишаються, доки користувач не скаже їх видалити; назви їх у звіті.
4. README пакета («Стан»), нотатка Проєкту, рядок в індексі нотаток.
