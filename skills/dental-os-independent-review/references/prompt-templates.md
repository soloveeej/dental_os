# Промпти рецензентам і формат запису огляду

Знімок на 09.12.2026, `main` @ `93e0ab0`; правду кажуть файли. Шаблони зроблено з промптів огляду МРТ від 18.11.2026; дослівні промпти — `packages/dental-tmj-mri/docs/evidence/review-prompts/` (09–16), ранні огляди одним агентом — там само (03, 05, 06, 07).

Промпти — англійською. Заміни все в `<…>`.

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

Скрипти рецензента імпортують його клон. Щоб запустити їх проти виправленого дерева розробника, скопіюй `work/scripts/` в нову теку й зміни в ній лише шлях до клону; файли, що ламали рядки (`*breaks*.py`), не копіюй. Кожен сценарій, який давав `FAILED`, має дати `HELD`.

**Як окрема команда на цьому клоні не запускалось:** 18.11 це зроблено вручну для чотирьох рецензентів, і їхні теки не збереглися.
