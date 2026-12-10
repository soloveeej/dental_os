# Команди навмисних поломок з прикладом виводу

Знімок на 10.12.2026, `main` @ `bc268aa`; правду кажуть файли. Кожну команду запущено 10.12.2026 у клоні
хмарної сесії (2 процесори, 7 ГБ; водночас ішли набори тестів, тож час — верхня межа), вивід — із запусків після
останніх правок інструментів того дня. Не запускались: `bk_fresh_run.py … --all` (години) і його код 5 (потрібен
коміт із застарілим записом). Числа у виводі — того дня. Команди — з кореня клону; `<робоча тека>` — тека поза
клоном. Інструменти йдуть системним `python3` (того дня 3.13; потрібен 3.9 чи новіший), тести — Python із `.venv`.

## 1. Чи чинні тексти

```bash
grep -c '^CHECK = ' packages/dental-case/scripts/breakages_phase5.py     # 1 — скрипт має --check; 0 — НЕ запускай його в клоні
python3 -I packages/dental-case/scripts/breakages_phase5.py . --check
```
```text
830 breakages: texts found, syntax holds
```
9 с. Нічого не змінює й не запускає. Перший застарілий запис зупиняє його рядком `AssertionError: <назва>`.
`--check` 10.12 мали всі шість скриптів; скрипт без нього той самий виклик прийняв би за справжній прогін і правив
би робоче дерево — тому спершу `grep`. Усі скрипти разом, із цією перевіркою:
`bash skills/dental-os-case/scripts/state.sh --breakages`.

```bash
python3 -I skills/dental-os-case-breakages/scripts/bk_stale.py breakages_phase5.py
```
```text
0 of 830 stale
```
Код 0. Якщо є застарілі — по рядку `<скільки разів знайдено> | <назва>` на кожен і код 1. Другий аргумент — інше
дерево (копія). Поза клоном: `not inside a git clone: cd into the clone of dental_os, or set DENTAL_OS_REPO`, код 2.

## 2. Які записи запускати

Коміт, від якого рахувати, — той, на якому зроблено останній записаний прогін: файл стану називає його словами
`fresh copies of <коміт>` (останній такий рядок друкує `state.sh`). Коміт-запис, що йде за ним, скрипта не міняє.

```bash
python3 -I skills/dental-os-case-breakages/scripts/bk_changed.py 172c1db a2b0697 breakages_phase5.py > <робоча тека>/names.txt
```
```text
103 of 830 selected (103 new or changed); 1 removed since 172c1db          ← на стандартну помилку
```
У файлі — 103 назви, по одній на рядок (це записи лінзи 7; число збігається із записом її прогону у файлі стану).
`-` замість другого коміту — робоче дерево. `--page` — лише записи сторінки (тут 3), `--code` — решта.

Це записи, які **самі** нові чи змінені. Якщо змінився код або тести, а записи — ні, список порожній (файл
порожній, і наступні інструменти відмовляють кодом 2: «nothing to try»). Тоді питання інше — чи ловляться старі
записи, що стережуть змінене:
```bash
python3 -I skills/dental-os-case-breakages/scripts/bk_changed.py 172c1db a2b0697 breakages_phase5.py --touched > <робоча тека>/names.txt
```
```text
821 of 830 selected (103 new or changed, 718 guarding what changed); 1 removed since 172c1db
```
`--touched` додає кожен запис, чий файл або файл його тестів змінився між двома деревами. Рахує файлами, тож
після великої роботи (лінза зачіпає спільні файли тестів) це майже весь список — години; після правки одного
файла — десятки. Між `fe7ebd3` і робочим деревом 10.12 обидва виклики дали нуль.

```bash
split -n l/2 <робоча тека>/names.txt <робоча тека>/half_     # half_aa (56 назв) і half_ab (47)
```

## 3. Проба в копії робочого дерева

Кеш: заповнений прогоном без поломки (набір пакета або `--baseline` нижче з тестами, яким потрібні скани) лежить
недоторканим; пробам — його копія: `cp -a <заповнений кеш> <робоча тека>/cache-try` (у прикладах нижче вона
зветься `<робоча тека>/cache`). Без `BK_SCRATCH` і без кешу інструмент попереджає, робить скани наново під
поломкою й прибирає все за собою — повільно й нічого не лишає.

```bash
BK_SCRATCH=<робоча тека> DENTAL_CASE_PHASE2_CACHE=<робоча тека>/cache python3 -I skills/dental-os-case-breakages/scripts/bk_try.py \
    breakages_phase5.py "lens spec: dental-seg's eruption not in S-2"
```
```text
lens spec: dental-seg's eruption not in S-2 | caught | 1 failed, 83 passed in 86.92s (0:01:26)
    FAILED packages/dental-case/tests/test_lenses.py::test_each_row_of_the_findings_contract_names_every_question_that_reads_it_and_no_other
    E   AssertionError: assert [('dental-seg...2'], ['A-1'])] == []
```
Півтори хвилини; код 0. Робоче дерево не змінилось (`git status --short` той самий). Копія й теки pytest
(`tree-<pid>`, `pt-<pid>` у `BK_SCRATCH`) прибираються після кожного запису; кеш лишається.

Запис сторінки (браузерний тест), з готовим демо-кейсом:
```bash
BK_SCRATCH=<робоча тека> DENTAL_CASE_PHASE2_CACHE=<робоча тека>/cache DENTAL_CASE_DEMO_CASE=<робоча тека>/demo/case \
    python3 -I skills/dental-os-case-breakages/scripts/bk_try.py breakages_phase5.py "page: a module verdict in the draft list without its question's words"
```
```text
page: a module verdict in the draft list without its question's words | caught | 1 failed in 188.35s (0:03:08)
    FAILED apps/patient-viewer/tests/test_in_browser.py::test_a_lens_shows_a_verdict_its_module_enables_a_withheld_date_an_unassessed_jaw_and_a_withheld_entry
    E   AssertionError: assert 'O-13 Дихальні шляхи' in 'O-13 вердикт модуля, увімкнений затвердженими порогами …
```
Три хвилини. Демо-кейс — `make_demo_case.py` (скіл `dental-os-case`, `references/commands.md`, розд. 3); без змінної
кожен браузерний тест робить власний, і проба довша.

Багато записів, із продовженням після обриву:
```bash
BK_SCRATCH=<робоча тека> DENTAL_CASE_PHASE2_CACHE=<робоча тека>/cache python3 -I skills/dental-os-case-breakages/scripts/bk_try.py \
    breakages_phase5.py --names <робоча тека>/names.txt --out <робоча тека>/try.txt
```
```text
lens spec: dental-seg's eruption not in S-2 | caught | 1 failed, 83 passed in 89.59s (0:01:29)
findings: a jaw dental-ct leaves out of its transverse table not said | caught | 1 failed, 11 passed in 4.99s
2 of 2 caught
```
Рядки дописуються в `try.txt`; назва, яку файл уже має, не запускається вдруге, а підсумок і код — за всім
списком (код 1 — хоч один `NOT CAUGHT` чи `NO RESULT`). Перший рядок файла — відбиток робочого дерева
(`# bk_try: the working tree <відбиток> <скрипт>`): **після будь-якої зміни в дереві бери новий файл `--out`** —
старий інструмент відхиляє (`… was made for another state of the working tree …`, код 2), бо його рядки про інший
код. Тому й дерева під час проб не змінюй.

| Що сталося | Що друкує | Код |
|---|---|---|
| поломка — вже не код (Python не компілюється; скрипт сторінки не приймає `node`) | `… \| NOT CAUGHT \| the breakage is not valid Python …` | 1 |
| тести запису не скінчились за `BK_TIMEOUT` секунд (типово 3600) | `… \| NO RESULT \| no result within … s` — у файл як спробуване не йде | 1 |
| старий текст запису знайдено не один раз | `… \| STALE \| its old text is found N times in <файл>` | 2 |
| список назв порожній | `… holds no name: nothing to try …` | 2 |
| кеш тримає інший прогін поломок | `the cache … is in use by process … give this run a cache of its own` | 2 |
| `--out` всередині клону | `--out must lie outside the clone …` | 2 |
| `BK_SCRATCH` відносний або всередині клону | `BK_SCRATCH must be an absolute folder outside the clone` | 2 |

Без поломки (тест має проходити сам):
```bash
BK_SCRATCH=<робоча тека> python3 -I skills/dental-os-case-breakages/scripts/bk_try.py breakages_phase5.py --baseline -- packages/dental-case/tests/test_vocab_schema.py
```
```text
baseline | passes | 4 passed in 0.03s
```
Ціль, якої немає, дає `baseline | FAILS | no tests ran … file or directory not found` і код 1; ціль, усі тести якої
пропущено, — `baseline | NOT RUN | 1 skipped …` з рядком `SKIPPED` і причиною, код 1: пропущений тест нічого не
доводить.

Свій тест замість тестів запису (коли через `-x` першим падає сусідній):
```bash
BK_SCRATCH=<робоча тека> python3 -I skills/dental-os-case-breakages/scripts/bk_try.py breakages_phase5.py "<назва>" -- "packages/dental-case/tests/test_findings.py::<тест>"
```

Запис файла, який скрипт називає у `FRESH` (у скриптах фаз 2–4 — оркестратор, прийом, маніфест), іде без кешу,
як і в самому скрипті: його кейси робляться наново, і проба довга.

## 4. Прогін у свіжій копії коміту

Кожному прогонові — своя копія заповненого кешу; коміт — той, на якому стоїть клон (модулі імпортуються з клону).
```bash
cp -a <заповнений кеш> <робоча тека>/cacheA
DENTAL_CASE_PHASE2_CACHE=<робоча тека>/cacheA python3 -I skills/dental-os-case-breakages/scripts/bk_fresh_run.py \
    breakages_phase5.py HEAD <робоча тека>/bkA <робоча тека>/run_a.txt --names <робоча тека>/half_aa
```
```text
2 named, 0 already reported in run_a.txt, 2 to run
2 of 2 caught; NOT CAUGHT: 0; not reported yet: 0
comparisons of the copy with its commit: 1 made, 0 with a difference
```
Дві хвилини на два записи; код 0. У `run_a.txt`:
```text
# bk_fresh_run: commit bc268aa65892c10d4a1413f5474bb328630e7a8f script breakages_phase5.py
a call on bc268aa65892: 2 to run, the cache <робоча тека>/cacheA
findings: a jaw dental-ct leaves out of its transverse table not said | caught | 1 failed, 11 passed in 4.94s
lens spec: dental-seg's eruption not in S-2 | caught | 1 failed, 83 passed in 91.31s (0:01:31)
2 of 2 caught
the breakage script's exit 0
the copy against its commit: identical (bc268aa65892)
```
Той самий виклик ще раз: `2 named, 2 already reported in run_a.txt, 0 to run` — нічого не запускає. Рядок
`the copy against its commit: identical` — доказ, що в копії не лишилось поломки; рядок `DIFFERS` у файлі робить
кожен наступний виклик із цим файлом кодом 1.

| Варіант | Що робить |
|---|---|
| `… --dry` | друкує назви, які запустив би, і зупиняється (код 3, доки є незапущені) |
| `… "^lens spec: dental-seg" --tally` | підсумок за словом (`^` — початок назви) без запуску; на цілому прогоні — ті самі три рядки, що вище |
| `… --all` | усі записи скрипта: години; лише для запису воріт фази (10.12 не запускався) |
| без `DENTAL_CASE_PHASE2_CACHE` | кеш — `<копія>cache`, порожній: перший запис робить його під поломкою — краще дай копію заповненого |

| Відмова | Що друкує | Код |
|---|---|---|
| файл `<out>` — іншого коміту чи скрипта | `… belongs to another run (…), this call is for commit …: take a new output file` | 2 |
| жодної назви | `no entry is named: nothing to run …` | 2 |
| тека копії або `<out>` всередині клону | `<copy> must be a scratch folder outside the clone` | 2 |
| тека копії вже є, і зробив її не цей інструмент (поруч немає `<копія>.made_by_bk_fresh_run`) | `… exists and was not made by this tool: it would be deleted - name a new folder` | 2 |
| кеш тримає інший прогін | `the cache … is in use by process …` | 2 |
| пакети модулів клону відрізняються від коміту (документи не рахуються) | `the clone's module packages differ from … so this would not be a run of the commit's code` | 4 |
| скрипт поломок сам упав (застарілий запис, його власний ліміт часу) | `the breakage script itself ended with code …: read the end of <out>` | 5 |

Потрібен `uv` на шляху (скрипт поломок запускає тести через `uv run`): без нього інструмент відмовляє кодом 2.
Довгий прогін — у фоні засобом сесії з заданим часом (скіл `dental-os-case`, `references/commands.md`, розд. 2), з
журналом; довший за стелю фону (сотня записів — до трьох годин) — від'єднаним, як перевірено 10.12:
```bash
(nohup python3 -I skills/dental-os-case-breakages/scripts/bk_fresh_run.py breakages_phase5.py HEAD <робоча тека>/bkA \
    <робоча тека>/run_a.txt --names <робоча тека>/half_aa > <робоча тека>/run_a.stdout 2>&1 &)
```
і опитуй `tail -2 <робоча тека>/run_a.txt`, доки не з'явиться рядок `the copy against its commit`. Зупинка — `kill <pid процесу bk_fresh_run.py>` (або `kill -INT`): перевірено 10.12 на прогоні,
запущеному через `&`:
```text
stopped by a signal: the entries not reported yet run at the next call
0 of 1 caught; NOT CAUGHT: 0; not reported yet: 1
comparisons of the copy with its commit: 1 made, 0 with a difference
```
Код 3. У журналі — слід зупиненого скрипта (`KeyboardInterrupt`), `the breakage script's exit -2 (stopped by a
signal)` і `the copy against its commit: identical`: файл, який був зламаний у мить сигналу, повернуто. Так ішли
прогони лінз у чаті розробки: дві копії водночас, по половині назв кожна.

Звірити множини (крок 9 циклу) — назви з обох журналів проти списку:
```bash
grep -h ' | caught | ' <робоча тека>/run_a.txt <робоча тека>/run_b.txt | sed 's/ | caught | .*//' | sort -u > <робоча тека>/caught.txt
sort -u <робоча тека>/names.txt | diff - <робоча тека>/caught.txt && echo "the sets are the same"
```
Запис, який скрипт запустив «заодно» (його назва містить назву іншого — рядок `also selected by`), дасть тут
зайвий рядок: його теж назви в записі прогону.

## 5. Що лишається після прогону

| Що | Де | Що з ним робити |
|---|---|---|
| журнал `назва \| caught \| …` з комітом і звіркою копії | файл, названий у виклику | у теку доказів пакета разом із записом у файлі стану |
| копія дерева, теки pytest | `<копія>`, `<копія>_pt` | видалити, коли прогін звірено |
| кеш сканів | названий змінною або `<копія>cache` | копію прогону поломок видали; заповнений оригінал лиши наступній роботі |
