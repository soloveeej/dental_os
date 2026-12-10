# Команди гейту з прикладом виводу

Знімок на 10.12.2026, `main` @ `114b92c`; правду кажуть файли. Вивід — із прогонів 09–10.12.2026 у хмарній сесії
(CPU, 8 ГБ пам'яті, без torch); числа у виводі — приклад вигляду, а не стан. Увесь журнал тих прогонів —
`packages/dental-ct/docs/history/session-2026-12-09/`.

Усі команди — з кореня клону. `AUDIT_DIR` — тека журналів етапу в робочій теці сесії (поза клоном). Замок один на
клон: `.venv/pytest.lock` (інший — `PYTEST_LOCK=<файл>`); його беруть усі скрипти цього скіла й скіла модуля.

## 1. Гілка WIP у власному дереві

```bash
git worktree add --no-track ../wt_<етап> -b wip/<пакет>-<етап> origin/main
git worktree list
git -C ../wt_<етап> push origin HEAD:wip/<пакет>-<етап>          # незавершене — комітом WIP у гілку на GitHub
```

```text
Preparing worktree (new branch 'wip/dental-ct-demo')
…/dental_os  f4c2ab6 [main]
…/wt_demo    f4c2ab6 [wip/dental-ct-demo]
```

Без `--no-track` гілка стежила б за `origin/main` (`## wip/…...origin/main`), і голий `git pull` у її дереві тягнув
би `main`. З ним голий `git push` відповідає `The current branch … has no upstream branch` — пуш завжди з назвою гілки.

Чи тести беруть код саме цього дерева:
`PYTHONPATH=<дерево>/packages/dental-ct/src .venv/bin/python -c 'import dentalct; print(dentalct.__file__)'`
— шлях має вести в дерево етапу, а не в клон.

## 2. Прогони на дереві етапу

```bash
bash .claude/skills/ct-stage-gate/scripts/files.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/full-1.log"                    # увесь набір пакета
bash .claude/skills/ct-stage-gate/scripts/files.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/part-1.log" tests/<файл>.py    # названі файли
PKG=dental-case bash .claude/skills/ct-stage-gate/scripts/files.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/case-1.log"   # споживач виходів
bash .claude/skills/ct-stage-gate/scripts/root_tests.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/root-1.log"              # тести репозиторію
python3 -I .claude/skills/ct-stage-gate/scripts/sum_log.py "$AUDIT_DIR/full-1.log" "$AUDIT_DIR/root-1.log"
```

```text
# tree f7e0bc24cb31 packages/dental-ct mark=[not slow] env=[] python=[/home/claude/dental_os/.venv/bin/python] at f4c2ab6
# asked 2: tests/test_data_transfer_texts.py tests/test_numbers_registered.py
tests/test_data_transfer_texts.py rc=0 11s maxrss_mb=54 :: 237 passed, 2 skipped in 10.44s
tests/test_numbers_registered.py rc=0 4s maxrss_mb=209 :: 8 passed in 3.55s
DONE 2026-12-10T02:54:42Z asked 2, run now 2
f.log [tree f7e0bc24cb31 packages/dental-ct mark=[not slow] … at f4c2ab6] files=3 {'passed': 247, 'skipped': 2} test time 0.2 min bad: []
```

| Що бачиш | Що це означає |
|---|---|
| `# tree <хеш> <пакет> mark=[…] env=[…] python=[…] at <коміт>` | стан дерева (хеш вмісту всіх файлів, які git веде або додав би) і налаштування, яким належить журнал |
| `# asked N: <файли>` | що просив кожен виклик: за цим `sum_log.py` бачить файли без результату |
| `the log is of another state of the tree or of other settings`, код 3 | дерево змінилось після початку журналу (правка, ребейз, новий файл) або інші пакет, `MARK`, `EXTRA_ENV`, Python: назви новий журнал, старий лишається доказом свого стану |
| `TREE CHANGED … during or after <файл>`, код 3 | дерево змінилось під час прогону: журнал не описує одного стану й більше не продовжується — прогін заново, у новий журнал |
| `DONE … asked N, run now M` | виклик закінчився; `run now 0` — усі названі файли вже були в журналі на цьому стані |
| `rc=5` | у файлі нічого не відібрано (усе пропущено чи відсіяно `-m "not slow"`): не падіння |
| `FAILED: <файли>`, код 1 | файл упав; останні рядки його виводу — `<журнал>.<файл>.fail` (пройшов наступного разу на тому самому стані — `.fail.then-passed`: тест нестійкий або заважало середовище) |
| код 2 | хибний виклик: немає такого дерева чи файла тестів (файли — від теки пакета, `tests/test_x.py`; у `root_tests.sh` — від кореня), немає Python у `.venv` клону, журнал у самому дереві або в кореневій теці (не задано `AUDIT_DIR`) |
| `sum_log.py` — код 1 | у журналі є файл, що впав (`bad: [...]`), зокрема `rc=0` без підсумкового рядка; файл, запущений двічі, рахується за останнім рядком |
| `sum_log.py` — код 2, `NOT FINISHED` / `TREE CHANGED` / `NOT READ` | журнал не закінчено: немає `DONE` або запитаний файл не має результату — та сама команда ще раз; дерево змінилось — новий журнал; журналу немає — результату немає |

- Код береться з дерева, названого першим аргументом: `src` усіх його пакетів стоять першими в `PYTHONPATH`, тож і
  споживач (`PKG=dental-case`) імпортує dental-ct того самого дерева. Python — із `.venv` клону, де лежать скрипти;
  інший — `REPO=<клон>` або `VENV_PY=<python>`.
- Решта змінних (час на файл, позначка `-m`, додаткові змінні для тестів) — у шапці `scripts/files.sh`.
- Повільний сухий прогін — лише коли torch і nnU-Net стоять у самому venv, у новий журнал і з більшим часом на
  файл (близько 35 хв): `MARK=slow FILE_TIMEOUT=5400 bash …/files.sh <дерево> <новий журнал> tests/test_nnunet_smoke.py`.
  Без torch він дає `rc=0 … 1 skipped`: тест пропущено, тобто «не запускалось».
- Тести з torch, коли він є лише в системному Python, —
  `bash .claude/skills/ct-stage-gate/scripts/torch_pytest.sh <тека пакета> <аргументи pytest>`: під тим самим замком;
  код 13 і рядок `… the tests were NOT run` — «не запускалось»; 12 — хибний виклик; решта — коди pytest.

## 3. Мутанти автора

```bash
PKG_DIR="$PWD/../wt_<етап>/packages/dental-ct" python3 .claude/skills/ct-stage-gate/scripts/mutants_runner.py \
    .claude/skills/ct-stage-gate/references/mutants-example.py "$AUDIT_DIR/mut1"
PKG_DIR=… python3 .claude/skills/ct-stage-gate/scripts/mutants_runner.py <список.py> "$AUDIT_DIR/mut1" A1 A7      # лише названі
```

```text
K0 SURVIVED 2 passed, 109 deselected in 1.90s (control)
A1 killed 1 failed, 109 deselected in 1.40s
run 2: killed 1, SURVIVED 1 (controls 1), not applied or broke 0
```

- Контрольний мутант — той, чий номер починається з `K0` (або перелік `CONTROL = {…}` у списку). `K0 SURVIVED` —
  так і має бути: він нічого не змінює. Будь-який інший `SURVIVED` — тест або записане пояснення, чому зміна
  рівнозначна. Контрольний не пройшов (`CONTROL DID NOT SURVIVE`) — копії бракує чогось, що читає тест: у копію
  йдуть теки пакета `src`, `tests`, `configs`, `scripts`, `docs`, `tools` і файли його верхнього рівня. Доти жоден
  `killed` нічого не доводить.
- `rc=N` — прогін зламався сам (нічого не зібрано, помилка імпорту; 124 — вийшов час, `MUTANT_TIMEOUT`): це не
  «спіймано», виправ список; кінець виводу — у рядку журналу.
- `NOT APPLIED` — немає такого файла або старий текст трапляється в ньому не рівно раз.
- Коди раннера: 0 — усі запитані мутанти дали `killed` чи `SURVIVED` і контрольні пройшли (вцілілих читай у
  підсумку); 1 — мутант не ліг, прогін зламався або контрольний не пройшов; 2 — хибний виклик, зокрема номер, якого
  немає в списку.
- Журнал — `<тека>/log.jsonl`, рядок на мутант; другий прогін у ту саму теку дописує свої рядки. Копії пакета
  раннер тримає в `<тека>/copies/` і прибирає сам.
- Для іншого пакета: `PKG_DIR` — його тека, `CONFIG_ENV=` (порожньо), якщо пакет не має змінної з текою конфігурації.

## 4. Пробне злиття і справжнє

Команди — `references/landing.md`, розд. 2. Що друкує git:

```text
CONFLICT (content): Merge conflict in packages/dental-ct/docs/licences.md
Recorded preimage for 'packages/dental-ct/docs/licences.md'
Recorded resolution for 'packages/dental-ct/docs/licences.md'.            ← після коміту в пробному дереві
Resolved 'packages/dental-ct/docs/licences.md' using previous resolution.   ← при справжньому злитті
Automatic merge failed; fix conflicts and then commit the result.
```

Після `Resolved … using previous resolution` файл уже розв'язано, але злиття чекає: перевір файл, `git add`, коміт.

## 5. Посадка

Команди — `references/landing.md`, розд. 3–4. Пуш 10.12.2026 на тимчасовий сервер, коли `main` тим часом зрушив:

```text
$ git -C ../wt_land fetch -q origin && test "$(git -C ../wt_land rev-parse origin/main)" = "$(git -C ../wt_land rev-parse HEAD~1)" \
    && git -C ../wt_land push origin HEAD:main; echo "exit of the three: $?"
exit of the three: 1                          ← main зрушив: перевірка не пустила пуш
$ git -C ../wt_land rebase -q origin/main     ← далі тести в нові журнали (які саме — landing.md, розд. 4) і та сама трійка
   fc0cdb2..b412bd3  HEAD -> main
exit of the three: 0
```

Старий журнал на перебазованому дереві скрипт не продовжить (`the log is of another state of the tree …`, код 3).
