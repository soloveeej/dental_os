# Команди гейту з прикладом виводу

Знімок на 10.12.2026, `main` @ `8c36fd3`; правду кажуть файли. Вивід — із прогонів 09–10.12.2026 у хмарній сесії
(CPU, 8 ГБ пам'яті, без torch); числа у виводі — приклад вигляду, а не стан. Увесь журнал тих прогонів —
`packages/dental-ct/docs/history/session-2026-12-09/`.

Усі команди — з кореня клону. `AUDIT_DIR` — робоча тека етапу в робочій теці сесії; у ній лежить замок `pytest.lock`.

## 1. Гілка WIP у власному дереві

```bash
git worktree add ../wt_<етап> -b wip/<пакет>-<етап> origin/main
git worktree list
```

```text
branch 'wip/dental-ct-demo' set up to track 'origin/main'.
…/dental_os  08a6ec4 [main]
…/wt_demo    08a6ec4 [wip/dental-ct-demo]
```

Чи тести беруть код саме цього дерева:
`PYTHONPATH=<дерево>/packages/dental-ct/src .venv/bin/python -c 'import dentalct; print(dentalct.__file__)'`
— шлях має вести в дерево етапу, а не в клон.

## 2. Прогони на дереві етапу

```bash
bash skills/dental-os-stage-gate/scripts/files.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/full-1.log"                    # увесь набір пакета
bash skills/dental-os-stage-gate/scripts/files.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/part-1.log" tests/<файл>.py    # названі файли
PKG=dental-case bash skills/dental-os-stage-gate/scripts/files.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/case-1.log"   # споживач виходів
bash skills/dental-os-stage-gate/scripts/root_tests.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/root-1.log"              # тести репозиторію
python3 -I skills/dental-os-stage-gate/scripts/sum_log.py "$AUDIT_DIR/full-1.log" "$AUDIT_DIR/root-1.log"
```

```text
# tree 10fb54426ea2 packages/dental-ct at 31125f8
tests/test_v0_fixes.py rc=0 186s maxrss_mb=3455 :: 111 passed in 185.76s (0:03:05)
tests/test_predict_slabs.py rc=5 0s maxrss_mb=44 :: 1 skipped in 0.01s
DONE 2026-12-10T00:42:45Z asked 4, run now 4
static-1.log [tree 10fb54426ea2 packages/dental-ct at 31125f8] files=4 {'passed': 358, 'skipped': 2} test time 3.3 min bad: []
```

| Що бачиш | Що це означає |
|---|---|
| `# tree <хеш> … at <коміт>` | стан дерева, якому належить журнал: хеш вмісту всіх файлів, які git веде або додав би |
| `the log is of another state of the tree`, код 3 | дерево змінилось після початку журналу (правка, ребейз, новий файл): назви новий журнал, старий лишається доказом свого стану |
| `DONE … asked N, run now M` | виклик закінчився; `run now 0` — усі названі файли вже були в журналі на цьому стані |
| `rc=5` | у файлі нічого не відібрано (усе пропущено чи відсіяно `-m "not slow"`): не падіння |
| `FAILED: <файли>`, код 1 | файл упав; останні рядки його виводу — `<журнал>.<файл>.fail` |
| код 2 | хибні аргументи, немає такого дерева або немає Python у `.venv` клону |
| `sum_log.py` — код 1 | у журналі є файл, що впав (`bad: [...]`); файл, запущений двічі, рахується за останнім рядком |
| `sum_log.py` — код 2, `NOT FINISHED` | журнал без рядка `DONE`: прогін обірвано — та сама команда ще раз, пройдені файли не повторяться |

- Код береться з дерева, названого першим аргументом: `src` усіх його пакетів стоять першими в `PYTHONPATH`, тож і
  споживач (`PKG=dental-case`) імпортує dental-ct того самого дерева. Python — із `.venv` клону, де лежать скрипти;
  інший — `REPO=<клон>` або `VENV_PY=<python>`.
- Решта змінних (час на файл, позначка `-m`, додаткові змінні для тестів) — у шапці `scripts/files.sh`. Повільні
  тести: `MARK=slow`.
- Тести з torch — `bash skills/dental-os-stage-gate/scripts/torch_pytest.sh <тека пакета> <аргументи pytest>`: під
  тим самим замком; код 3 і рядок `no torch in the system Python … NOT run` — «не запускалось».

## 3. Мутанти автора

```bash
PKG_DIR="$PWD/../wt_<етап>/packages/dental-ct" python3 skills/dental-os-stage-gate/scripts/mutants_runner.py \
    skills/dental-os-stage-gate/references/mutants-example.py "$AUDIT_DIR/mut1"
PKG_DIR=… python3 skills/dental-os-stage-gate/scripts/mutants_runner.py <список.py> "$AUDIT_DIR/mut1" A1 A7      # лише названі
```

```text
K0 SURVIVED 2 passed, 109 deselected in 1.49s
A1 killed 1 failed, 109 deselected in 1.13s
```

- `K0 SURVIVED` — так і має бути: контрольний мутант нічого не змінює. Будь-який інший `SURVIVED` — тест або
  записане пояснення, чому зміна рівнозначна. K0 не пройшов — копії бракує чогось, що читає тест (копіюються теки
  пакета й файли його верхнього рівня): доти жоден `killed` нічого не доводить.
- `rc=N` — прогін зламався сам (нічого не зібрано, помилка імпорту): це не «спіймано», виправ список.
- `NOT APPLIED` — старий текст трапляється в файлі не рівно раз.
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

Команди — `references/landing.md`, розд. 3–4. Пробний пуш 10.12.2026 на пробному клоні, коли `main` тим часом зрушив:

```text
$ git fetch -q origin && test "$(git rev-parse origin/main)" = "$(git rev-parse HEAD~2)" && git push origin HEAD:main
                                              ← нічого: перевірка не пустила пуш, код 1
$ git rebase -q origin/main                   ← далі тести репозиторію в новий журнал, і та сама перевірка ще раз
   31125f8..4be7480  HEAD -> main             ← (пробний запуск із --dry-run)
```
