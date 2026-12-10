# Команди порятунку чату з прикладом виводу

> Знімок на 09.12.2026, main @ `a2b0697`; правду кажуть файли. Вивід — із порятунку чату «кт» (229 ходів,
> 30.10–09.12.2026). Числа тут — приклад того, як вивід виглядає, а не стан.

`<скіл>` — тека цього скіла. Усі скрипти запускаються з `python3 -I` (без шляхів користувача й поточної теки).
Робоча тека — тека порятунку в scratchpad сесії.

## 1. Що вціліло

```bash
ls -la /home/claude                                  # не обрізай вивід
find / -maxdepth 4 -name .git -type d -not -path "/proc/*" 2>/dev/null
cd <клон> && git status --short --ignored && git stash list && git branch -vv && git worktree list
git rev-parse --is-shallow-repository                # true -> git fetch --unshallow
git fetch origin && git log --oneline -1 origin/main && git rev-list --count HEAD..origin/main
git log --oneline <остання відома вершина>..origin/main -- packages/<пакет>      # чи змінювали пакет інші чати
```

Приклад: клон чистий на `c0e79da`, `origin/main` — `a2b0697`, 29 комітів попереду, жодного — у `packages/dental-ct`.

## 2. Історія чату

Виклик інструмента (не оболонка): `read_conversation(conversation_id="current", page_token="t0", max_turns=10)`,
далі `page_token` — значення `next_page_token` з відповіді. Сторінка — один великий хід або кілька малих (разом до
~30 тис. символів). Результат, більший за ~50 тис. символів, у контекст не потрапляє: його зберігає середовище, а в
журналі лишається шлях до файла — екстрактор знає обидва випадки.

```bash
python3 -I <скіл>/scripts/extract_pages.py --out history/raw
```
```text
transcript: /root/.claude/projects/-home-claude/9e9987f4-….jsonl
new files: 8; pages: 60; turns saved: 60/229; bytes: 4756802; calls refused by the hourly budget: 6
missing: 60-228
```

```bash
python3 -I <скіл>/scripts/condense.py --raw history/raw
```
```text
turns: 60 (0..59); gaps: none; user turns: 17; tool calls: 1907; writes: 131; agents: 24; commits: 5; questions: 2
condensed.md: 459387 bytes
```

Що читати: `history/replies.md` (≈2 КБ на хід), `history/user-turns.md`, `history/questions.md`. Шукати:
`grep -n "<слово>" history/condensed.md`, `awk -F'\t' '$1==39' history/tools.tsv` (усі виклики ходу 39),
`history/bash/t039.sh` (усі команди ходу, після `replay.py`).

Чого в історії немає: результатів інструментів — виводу команд, відповідей агентів, прочитаного з файлів і Проєкту.
Тому рішення, яке прийшло в чат із нотатки Проєкту, видно лише як згадку у відповіді: шукай його в самій нотатці.

## 3. Кеш проти репозиторію, секрети

```bash
python3 -I <скіл>/scripts/cache_inventory.py --repo /home/claude/dental_os --rev origin/main \
        --out inventory/cache_vs_repo.tsv <тека кешу> [<тека> ...]
```
```text
files: 324; with the same content in the repository at origin/main (a2b0697): 186; NOT in the repository: 138 (559176 bytes) -> inventory/cache_vs_repo.tsv
```

```bash
python3 -I <скіл>/scripts/secret_scan.py history/raw <теки кешу>; echo "exit=$?"
```
```text
== e-mail: 2 distinct, 4 file hits
   <адреса авторів відкритого набору даних>  | 2 files, e.g. history/raw/turns-056-056.txt
exit=1
```
Кожну знахідку прочитай: адреса авторів набору даних у листі про дозвіл — не секрет; токен — так.

## 4. Файли з тимчасових тек колишніх контейнерів

```bash
python3 -I <скіл>/scripts/replay.py --raw history/raw --out replay
```
```text
files rebuilt: 111 (repository files skipped: 17); with failed edits: 5; named by Bash commands not replayed: 84
```
`replay/index.tsv`: `bash_turns_not_replayed` не порожнє — текст у `replay/files/` може бути не останнім.

```bash
python3 -I <скіл>/scripts/sandbox_replay.py 1 17 sandbox --fresh --raw history/raw     # потім 18 25, 26 45 без --fresh
```
```text
scratchpad of that time: /tmp/claude-0/-home-claude/9e9987f4-…/scratchpad
   19  Bash SKIP
   36  Bash failed
  280  Bash ok
   28  Edit ok
   46  Write ok
```
Невдачі дивись у `sandbox/log.tsv`: `awk -F'\t' '$3=="Bash" && $4!="ok" && $4!="SKIP"' sandbox/log.tsv`. Читання
файлів, які писали агенти, падає завжди — це очікувано. Важить інше: чи зібране дорівнює тому, що в репозиторії:

```bash
git -C <клон> show <перший коміт файла>:<шлях> | cmp - sandbox/home/docs/ct-analysis/<файл> && echo IDENTICAL
```

Так 09.12.2026 відновлено скрипти збірки таблиць фаз 3–4 `dental-ct`: 13 файлів зібрано байт у байт
(`packages/dental-ct/docs/ct-analysis/build/README.md`).

## 5. Збереження

```bash
cd <клон> && git merge --ff-only origin/main            # клон чистий — просто наздогнати
python3 scripts/guard_private_files.py <нові файли>     # сторож: 0 — можна
uv run pre-commit run --files <нові файли>              # ще й розмір (до 1024 КБ) і кінець файла
git add <файли> && git commit -F <файл повідомлення>    # префікс пакета; тести пакета — до коміту
git fetch origin main && git rebase origin/main && git push origin main
git fetch origin && git log origin/main -1 --format='%h %s'                       # пуш дійшов
```

Нотатка Проєкту: `project_read` чинної версії → правки → `project_write` повного тексту → `project_read` ще раз.

## 6. Скіли

```bash
SC=<тека скіла skill-creator>                           # її показано, коли скіл skill-creator завантажено
(cd $SC && python3 -m scripts.quick_validate <тека скіла>)             # «Skill is valid!»
(cd $SC && python3 -m scripts.package_skill <тека скіла> <тека для .skill>)
wc -l <тека скіла>/SKILL.md                             # до 200
```
