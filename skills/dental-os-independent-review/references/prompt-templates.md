# Промпти рецензентам і формат запису огляду

Знімок на 10.12.2026, `main` @ `a67450f`; правду кажуть файли. Шаблони зроблено з промптів огляду МРТ від 18.11.2026; дослівні промпти — `packages/dental-tmj-mri/docs/evidence/review-prompts/` (09–16), ранні огляди одним агентом — там само (03, 05, 06, 07).

Промпти — англійською. Заміни все в `<…>`.

Як їх запускали 18.11 (історія чату, входи викликів): чотири агенти `general-purpose` в одному ході, без `model`; після зупинки на ліміті — ті самі чотири ще раз із промптом «resume» і `model: opus`.

## 1. Промпт рецензенту (перший запуск)

```text
You are an independent code reviewer. Read your full brief first, then do the review it describes:

  <review dir>/BRIEF.md

Your directory (the only place you may write):
  <review dir>/<letter>
  - `dental_os/`  — your private clone of the repository (commit <commit>)
  - `work/`       — your scripts (`work/scripts/`), outputs, and the report `work/REVIEW.md`
Your finding ids start with the letter <LETTER> (<LETTER>-01, <LETTER>-02, …).

YOUR SCOPE: <the decision records and files of this reviewer, with the earlier records they build
on and the risks they answer>.

Themes of this scope (find the exact items in the records): <what each record promises, in the
words of the records — refusals, stops, checks, formats>.

Code most likely involved (check with `git log --stat`): <files>. <Which test helpers build
synthetic input.>

Things worth real effort here: <the failure modes that would hurt most in this scope — a wrong
side, a leak, a value in the wrong unit or place, a bypassed check, an empty output without a
message — as concrete as you can make them>.

Depth matters more than coverage of every line: for each numbered decision item, at least one
scenario actually run, and the test that holds it actually checked by breaking the line in your
clone. Hand back `work/REVIEW.md` in the structure the brief gives, and return its content as your
final message.
```

## 2. Промпт «resume» (попередник зупинився на ліміті)

```text
You are an independent code reviewer. Read your full brief first, then do the review it describes:

  <review dir>/BRIEF.md

Your directory (the only place you may write):
  <review dir>/<letter>
  - `dental_os/` — your private clone (commit <commit>); `work/` — scripts, outputs, `work/REVIEW.md`.
Finding ids start with <LETTER> (<LETTER>-01, …).

A previous reviewer started this scope and stopped (rate limit) before writing the report. Its
scenario scripts are in `work/scripts/` with outputs in `work/out/`. Re-run them (they may be
unfinished — read each first, fix or finish), judge their results yourself, then continue with what
is not yet covered. Run `git -C dental_os status` first and restore any file a break left changed.

SCOPE: <as in the first prompt, shorter>.

Already known from the developer's mutation run today (do not re-report, but you may note them):
<breaks no test catches yet>.

Depth over breadth: per numbered decision item, at least one scenario run and the holding test
checked by a break in your clone. Write `work/REVIEW.md` in the brief's structure and return its
content as your final message.
```

## 3. Запис огляду в репозиторії

Файл `packages/<пакет>/docs/gates/review-РРРР-ММ-ДД.md`, англійською. Взірець — `packages/dental-tmj-mri/docs/gates/review-2026-11-18.md`.

1. **Заголовок і причина:** що оглядали й чому саме зараз.
2. **How it was made:** скільки рецензентів, на якому коміті, один бриф; таблиця «Reviewer | Scope | Scenarios run | Breaks of holding lines | Findings».
3. **Problem → test:** рядок на кожну знахідку:

   | Колонка | Що в ній |
   |---|---|
   | id | літера рецензента й номер: `B-04` |
   | severity | blocker / major / minor / note |
   | problem | що відбувається, одним реченням |
   | status | **fixed** — з тестом, що падає без виправлення, і поломкою в наборі; **open — question** — вибір для лікаря; **open** — з причиною |
   | test | ідентифікатор тесту; id поломки |

4. **Choices of this pass:** неклінічні вибори розробника під час виправлень; кожен змінюється разом зі своїм тестом.
5. **Questions for the clinician:** кожне з варіантами і з тим, що діє зараз. Українською ті самі питання — у файлі відкритих питань пакета.
6. **Checks:** команди й числа після виправлень: тести, «caught N of N», відкриті поломки поіменно.

## 4. Перевірка виправлень скриптами рецензента

Сценарний скрипт перевіряє те дерево, що стоїть у `PYTHONPATH` (вимога брифу). Тому той самий скрипт, запущений із деревом розробника, перевіряє виправлення. Скрипти зі словом `breaks` у назві ламають рядки коду — проти дерева розробника їх не запускають.

З кореня клону розробника (`<тека огляду>` і `<нова порожня тека>` — абсолютні шляхи; цикл бере лише скрипти Python, яких і просить бриф):

```bash
T=$PWD; PKG=packages/<пакет>
for s in <тека огляду>/<літера>/work/scripts/*.py; do
  case "$s" in *breaks*) continue;; esac
  printf '%s: ' "$(basename "$s")"
  ( cd <нова порожня тека> && PATH="$T/.venv/bin:$PATH" PYTHONPATH="$T/$PKG/src:$T/$PKG/tests" python "$s" 2>&1 | tail -n 1 )
done
```

```console
s01_rules_are_loaded.py: VERDICT: held
```

Кожен сценарій, який у звіті рецензента давав `FAILED`, тепер має дати `held`. Після прогону — `git status` дерева розробника: скрипти не мали нічого змінити.

**Що перевірено:** 10.12.2026 цикл запущено на одному синтетичному сценарії (вивід вище). **На справжніх скриптах рецензентів не запускалось:** 18.11 виправлення звіряли вручну, а теки тих рецензентів не збереглися; їхні скрипти писались без вимог до шляхів і вердикту, які бриф має тепер.
