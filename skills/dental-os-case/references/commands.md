# Команди платформи з прикладом виводу

Знімок на 10.12.2026, `main` @ `bc268aa`; правду кажуть файли. Команди запущено 10.12.2026 у клоні
`/home/claude/dental_os` хмарної сесії (2 процесори, 7 ГБ пам'яті) — крім двох, про які так і сказано: прогін
`slow` (розд. 2) і генератор фікстур (розд. 4). Числа у виводі — того дня, не «чинні».
Усі команди — з кореня клону. `<робоча тека>` — тека сесії поза клоном.

## 1. Стан

```bash
bash skills/dental-os-case/scripts/state.sh
```
Уривок виводу (по рядку-два з кожного блоку; блоків більше — рішення, ворота, запити ЗК):
```text
== git (/home/claude/dental_os)
branch: main   HEAD: <коміт і його перший рядок>
ahead of it: 0   behind it: 2   (run 'git fetch origin' first for today's truth)
uncommitted files: 0   stashes: 0   worktrees: 1
== versions
case document: 0.14.0   glossary: 0.7.0 (draft)
lens surgery 0.1.0: 6 questions, spec packages/dental-case/docs/lenses/surgery.md
== where the work stands (packages/dental-case/docs/STATUS.md)
-- the start of 'Next step': …
== breakage scripts
-- the breakage runs the state file records (the commit each was made on):
STATUS.md line 304:fresh copies of <коміт>
== environment
venv python 3.13.18
  dentalcase: /home/claude/dental_os/packages/dental-case/src/dentalcase/__init__.py
system python3 (/usr/local/bin/python3, 3.13.18): playwright importable (…)
dental-photo environment: packages/dental-photo/.venv
free disk for temporary folders: 27G   memory: 7 GB   processors: 2
```
Файлів дерева не змінює й не робить `git fetch`. З `--breakages` запускає `--check` кожного скрипта поломок,
який його має (`breakages_phase5.py: … breakages: texts found, syntax holds`); це ще близько хвилини. Чого бракує
середовищу (немає `uv`, Playwright, середовища dental-photo), він каже словами в останньому блоці.

## 2. Тести

```bash
bash skills/dental-os-case/scripts/run_tests.sh quick packages/dental-case/tests/test_privacy.py <робоча тека>
```
```text
....                                                                     [100%]
4 passed in 2.69s
exit=0
log: <робоча тека>/dental_case_quick.log
```

| Виклик | Що запускає | Скільки йшло 10.12 |
|---|---|---|
| `run_tests.sh case` | `packages/dental-case/tests` без `every_combination` | 38 хв із готовим кешем (поруч ішли короткі прогони); у чаті розробки — 40–60 хв |
| `run_tests.sh slow` | лише `every_combination` | 10.12 не запускався; 07.12 — 2 год 5 хв |
| `run_tests.sh face` | `packages/dental-face/tests` | 3 хв |
| `run_tests.sh viewer` | `apps/patient-viewer/tests` | 40 хв і більше, коли поруч ідуть інші прогони |
| `run_tests.sh repo` | `tests/` у корені | 4 хв |
| `run_tests.sh contracts` | `tests/test_case_contracts.py` | 3,5 хв (один його тест наново робить усі фікстури модулів) |
| `run_tests.sh guard` | сторож приватності на змінених і нових файлах | секунди |

Журнал — `<робоча тека>/dental_case_<що>.log`; рядок `exit=<код>` з'являється, коли прогін скінчився. Повний
вивід — поруч, `*.full.log`: у ньому рядки `SKIPPED` з назвою й причиною кожного пропущеного тесту. Коди: pytest
як є (0 — пройшло, 1 — тест упав, 2 — обірвано чи помилка збирання, 5 — нічого не зібрано); 64 — хибний виклик,
немає середовища або прогін цього виду вже йде в цій теці журналів; 65 — код під тестом був би не з дерева.
Другий прогін того самого виду в тій самій теці скрипт не починає: дай йому іншу теку журналів.

**Як запускати довгий прогін.** Передній план сесії обриває команду через десять хвилин. Фонова команда
інструмента сесії (10.12: `run_in_background` з `timeout`) живе, скільки задано — типово пів години, щонайбільше
дві; `case` і `viewer` — так, із часом із запасом. Прогін, довший за стелю (`slow`), запускай від'єднаним
(так ішли двогодинні прогони в чаті розробки) і опитуй журнал; хід не закінчуй, доки потрібен результат:
```bash
(nohup bash skills/dental-os-case/scripts/run_tests.sh slow <робоча тека> > /dev/null 2>&1 &)
sleep 240; tail -2 <робоча тека>/dental_case_slow.log      # повторюй, доки не з'явиться exit=
```
Зупиняти прогін тестів — `kill <pid процесу pytest>` (його показує `pgrep -af pytest`), а не скрипт: тоді скрипт
сам дописує в журнал `exit=` з кодом сигналу. Прогін навмисних поломок так не зупиняй (його pytest теж є в тому
переліку): сигналь його інструменту — скіл `dental-os-case-breakages`, розд. 4. Перерваний прогін не продовжується — лише наново.

**Кеш зроблених сканів і кейсів** — змінна `DENTAL_CASE_PHASE2_CACHE` (типово `<робоча тека>/phase2-cache`).
Перший прогін, якому потрібні скани (`case`, `slow`, `viewer`; не `contracts` і не `repo`), робить його й тому
повільніший; «заповнений» кеш — той, з яким набір пакета (`case`) пройшов до кінця. Кеш, який тримає прогін
поломок, скрипт не бере (код 64). Заповнений кеш двом прогонам тестів, що йдуть водночас, спільний: вони лише копіюють із нього.
Порожній — заповни одним прогоном, перш ніж пускати другий: двоє, що пишуть його разом, зіпсують один одному
теки. Прогонам навмисних поломок — завжди своя копія (`cp -a`): вони переписують кеш на ходу
(`skills/dental-os-case-breakages/SKILL.md`, розд. 2). Чим кеш тримається: скани — хешем
`packages/dental-case/scripts/make_phantom_scans.py`, збережені кейси — хешем оркестратора (і код під тестом
збирає їх наново), голови — хешем пакета dental-face; чужий кеш тести відкидають самі.

Тести копії дерева (не клону):
```bash
TREE=<копія> bash skills/dental-os-case/scripts/run_tests.sh quick packages/dental-case/tests/test_lenses.py <робоча тека>
```
Скрипт ставить код копії першим і зупиняється з кодом 65, якщо `dentalcase` імпортується не з неї. Модулі
(`dentalct`, `dentalseg` та інші) і в цьому разі імпортуються з клону.

Те саме без скрипта, одним рядком (так запускались прогони в чаті):
```bash
DENTAL_CASE_PHASE2_CACHE=<кеш> .venv/bin/python -m pytest packages/dental-case/tests -q -k "not every_combination" \
  -p no:cacheprovider --basetemp=<робоча тека>/pt -o tmp_path_retention_policy=failed
```

## 3. Демо-кейс, сервер, лінзи

```bash
DENTAL_CASE_PHASE2_CACHE=<кеш> .venv/bin/python packages/dental-case/scripts/make_demo_case.py <робоча тека>/demo --scans <кеш>/scans
```
Хвилина з готовими сканами в кеші; без `--scans` робить їх сам (довше). Друкує команду сервера. Результат —
`<робоча тека>/demo/case`.

```bash
.venv/bin/dentalcase serve <робоча тека>/demo/case --viewer apps/patient-viewer/web --actor clinician:dr-demo
```
```text
dentalcase serve: 127.0.0.1:35749 (research use only)
  clinician:dr-demo  http://127.0.0.1:35749/#token=…
  open the link of your role in a browser on this computer; Ctrl-C stops the server
```
Зупиняти — Ctrl-C; сервер, запущений у фоні через `&`, на `kill -INT` не зважає — його зупиняє `kill <pid>`
(`references/pitfalls.md`). Для формативної перевірки з користувачем: ті самі дві команди на його Mac через
`uv run` (`packages/dental-case/docs/gates/phase-3.md`, «The formative check»).

```bash
.venv/bin/dentalcase lens <робоча тека>/demo/case --lens surgery
```
```text
[
 {
  "lens": "surgery",
  "state": "shown",
  "spec_version": "0.1.0",
  "case_id": "SYNTHPT1",
  "questions": [
   {"id": "S-1", "term": "lens_q_inventory", "state": "seen", …
```
Без `--lens` — усі лінзи. `.venv/bin/dentalcase verify-logs <тека кейсу>` друкує JSON із `problems` журналу
рішень і журналу доступу (порожні списки — журнали цілі).

Демо-кейс для браузерних тестів, зроблений заздалегідь: `DENTAL_CASE_DEMO_CASE=<робоча тека>/demo/case` перед
`run_tests.sh viewer` — тести беруть його копію й не роблять власного.

## 4. Фікстури модулів

```bash
.venv/bin/python packages/dental-case/scripts/make_module_fixtures.py
```
Аргументів не має (і `--help` теж: будь-який виклик одразу працює). Робить усю теку
`packages/dental-case/tests/data/modules/` наново кодом самих модулів — у тому дереві, де лежить сам скрипт, — і
записує в `fixtures.json`, з чого й чим зроблено кожен файл. Тому перед запуском: у теці фікстур немає
незакомічених змін (у самому генераторі вони можуть бути — новий варіант фантома додають саме там); жоден прогін
тестів не йде; середовище dental-photo є (`ls packages/dental-photo/.venv`; немає — команда з `CLAUDE.md`, п. 9).
Без нього генератор зупиняється словами «dental-photo has no environment» посеред роботи — коли фікстури КПКТ уже
переписано. Після запуску `git status --short packages/dental-case/tests/data` показує, що змінилось. 10.12.2026
генератор не запускався: востаннє — 06.12.2026, для лінзи 7; тест контрактів (розд. 2) того дня зробив усі фікстури
наново в тимчасовій теці й звірив.

## 5. Коміт і пуш

```bash
bash skills/dental-os-case/scripts/run_tests.sh guard <робоча тека>
git add packages/dental-case && git commit -q -F <робоча тека>/msg_case.txt
git fetch -q origin && git rebase -q origin/main
git -c push.negotiate=true push -q origin HEAD:main && git fetch -q origin && git log --oneline -1 origin/main
```
Кілька пакетів — спершу всі їхні коміти (кожен своїм `git add` і повідомленням), тоді один `fetch`, `rebase` і
пуш: ребейз із незакоміченими змінами git не починає. Рядки, якими закінчується повідомлення коміту, каже сесія
(нагадування про атрибуцію); якщо не каже — лише текст. Хеші своїх комітів у документах пакета пиши після пушу,
наступним комітом: ребейз їх змінює.

## 6. Нотатки Проєкту

Інструмент `Projects`: `project_read` з `path: claude/patient-avatar.md` → правка → `project_write` з тим самим
`path` і повним текстом у `content` (або з `local_path` — шляхом файла в робочій директорії сесії, який ти в цій
сесії щойно записав чи прочитав) → `project_read` ще раз. Те саме для `claude/index.md`. Копії для читання без
інструмента лежать у `/mnt/project/` (`claude_patient-avatar.md`, `claude_index.md`), якщо сесія їх дає; вони
можуть відставати від Проєкту.
