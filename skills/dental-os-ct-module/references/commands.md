# Команди модуля КПКТ з прикладом виводу

Знімок на 10.12.2026, `main` @ `f4c2ab6`; правду кажуть файли. Вивід — із прогонів 09–10.12.2026 у хмарній сесії
(Python 3.13, CPU, 8 ГБ пам'яті, без torch). Числа у виводі — приклад вигляду, а не стан: стан каже свіжий прогін.

Усі команди — з кореня клону. `AUDIT_DIR` — підтека робочої теки сесії для журналів цієї роботи (абсолютний шлях,
поза клоном). Замок прогонів один на клон — `.venv/pytest.lock`; скрипти беруть його самі (`state.sh` друкує шлях).

## 1. Стан і середовище

```bash
bash skills/dental-os-ct-module/scripts/state.sh
uv sync --all-packages
uv run --no-sync dentalct check-config
```

```text
== clone
uncommitted files: 0
commits no branch on origin has: 0
worktrees: 1 (git worktree list)
== package
version = "0.2.0.dev11"
== gate records (the heading «Відкрите після етапу»)
packages/dental-ct/docs/reviews/2026-11-25-audit-stage6.md: 454 lines, open section at line 400
== thresholds
pending: 110  approved: 0
== environment
torch in the venv: none (torch tests skip; the slow dry run cannot run)
lock of the test runners: /home/claude/dental_os/.venv/pytest.lock
```

`check-config` друкує чотири попередження про пороги нижче межі розрізнення (P2-09) і рядок `ok: …/configs`; код 0.

## 2. Тести

```bash
export AUDIT_DIR=<робоча тека сесії>/ct && mkdir -p "$AUDIT_DIR"
bash skills/dental-os-stage-gate/scripts/files.sh "$PWD" "$AUDIT_DIR/part-1.log" tests/test_report.py  # названі файли
bash skills/dental-os-stage-gate/scripts/files.sh "$PWD" "$AUDIT_DIR/ct-full-1.log"                    # увесь набір
bash skills/dental-os-stage-gate/scripts/root_tests.sh "$PWD" "$AUDIT_DIR/root-1.log"                  # тести репозиторію
python3 -I skills/dental-os-stage-gate/scripts/sum_log.py "$AUDIT_DIR/ct-full-1.log" "$AUDIT_DIR/root-1.log"
```

Журнал: перший рядок — стан дерева й налаштування, `# asked` — що просив кожен виклик, далі рядок на файл,
наприкінці `DONE`; підсумок друкує `sum_log.py`:

```text
# tree f7e0bc24cb31 packages/dental-ct mark=[not slow] env=[] python=[/home/claude/dental_os/.venv/bin/python] at f4c2ab6
# asked 2: tests/test_data_transfer_texts.py tests/test_numbers_registered.py
tests/test_data_transfer_texts.py rc=0 11s maxrss_mb=54 :: 237 passed, 2 skipped in 10.44s
tests/test_numbers_registered.py rc=0 4s maxrss_mb=209 :: 8 passed in 3.55s
DONE 2026-12-10T02:54:42Z asked 2, run now 2
f.log [tree f7e0bc24cb31 packages/dental-ct mark=[not slow] … at f4c2ab6] files=3 {'passed': 247, 'skipped': 2} test time 0.2 min bad: []
```

- Журнал належить одному станові дерева (хеш вмісту всіх файлів, які git веде або додав би) й одним налаштуванням
  (пакет, `MARK`, `EXTRA_ENV`, Python). Після правки, ребейзу на чужі коміти, нового файла чи з іншим `MARK` той
  самий журнал скрипт не продовжить: `the log is of another state of the tree or of other settings: name a new log`,
  код 3. Бери нову назву (`…-2.log`).
- На тому самому стані та сама команда продовжує обірваний прогін: файли з `rc=0` і `rc=5` не повторюються.
- Дерево змінилось під час прогону — скрипт пише в журнал `TREE CHANGED`, зупиняється з кодом 3, і цей журнал
  більше не продовжується: він уже не описує одного стану.
- `rc=5` — у файлі нічого не відібрано (`test_nnunet_smoke.py` під `-m "not slow"`): не падіння.
- Файл, що впав, лишає `<журнал>.<файл>.fail` з останніми рядками виводу; `files.sh` і `root_tests.sh` тоді друкують
  `FAILED: <файли>` і повертають код 1. Пройшов наступного разу на тому самому стані — файл перейменовано на
  `.fail.then-passed`: тест нестійкий або заважало середовище.
- Код 2 — хибний виклик: немає такого дерева чи файла тестів (файли називай від теки пакета: `tests/test_x.py`),
  немає Python у `.venv`, журнал лежить у самому дереві або в кореневій теці (не задано `AUDIT_DIR`).
- `sum_log.py` повертає 1, коли в журналі є файл, що впав (і `rc=0` без підсумкового рядка), і 2, коли журнал не
  закінчено: немає `DONE`, якийсь із запитаних файлів не має рядка результату, є `TREE CHANGED` або журналу немає.
  Файл, запущений у журналі двічі, рахується раз, за останнім рядком.
- Код тестів береться з дерева, названого першим аргументом (усі його пакети — першими в `PYTHONPATH`), а Python —
  із `.venv` клону, де лежать скрипти (`REPO=` або `VENV_PY=` — інший).
- Увесь набір — близько 45 хв; тести репозиторію — близько 4 хв. Запускай у фоні; після обриву — та сама команда.
- Голий `uv run pytest packages/dental-ct/tests` (`CLAUDE.md`, п. 9) дає той самий результат одним процесом, якщо
  вистачає пам'яті; на 8 ГБ поруч з іншим прогоном процес знімає система.

Тести, яким потрібен torch, коли у venv його немає, а в системному Python є:

```bash
bash skills/dental-os-stage-gate/scripts/torch_pytest.sh packages/dental-ct tests/test_predict_slabs.py -q -p no:cacheprovider -o addopts=
```

```text
no torch in the system Python (python3 -c 'import torch' fails): the tests were NOT run          ← код 13
the venv Python cannot load torch from <тека> - … - the tests were NOT run                       ← код 13
dentalct from ['…/packages/dental-ct/src/dentalct'] | torch <версія>                            ← коли torch є
```

09–10.12.2026 зі справжнім torch **не запускалось**: у сесії його не було (перевірено лише хід скрипта з
підставним модулем замість torch). Код 13 — це «не запускалось», а не падіння тесту; 12 — хибний виклик; решта —
коди самого pytest.

Повільний сухий прогін пода — лише коли torch і nnU-Net стоять у самому venv (`state.sh`, «environment»), у новий
журнал і з більшим часом на файл (прогін іде близько 35 хв):

```bash
MARK=slow FILE_TIMEOUT=5400 bash skills/dental-os-stage-gate/scripts/files.sh "$PWD" "$AUDIT_DIR/slow-1.log" tests/test_nnunet_smoke.py
```

Без torch цей виклик дає `rc=0 … 1 skipped, 2 deselected`: тест пропущено, тобто «не запускалось» (так було 10.12.2026).

## 3. Виходи фантома

```bash
bash skills/dental-os-ct-module/scripts/phantom_outputs.sh "$PWD" "$AUDIT_DIR/out_a"
python3 -I skills/dental-os-ct-module/scripts/outputs_compare.py "$AUDIT_DIR/out_a" "$AUDIT_DIR/out_b"
python3 -I skills/dental-os-ct-module/scripts/outputs_compare.py <до> <після> --by-key --show 10
python3 -I skills/dental-os-ct-module/scripts/what_changed.py <до> <після>
```

```text
every committed dental-ct fixture was made: 13
phantom outputs rc=0 <час UTC>
same                dental-ct/research/fusion.json
files that differ or are missing: 0
```

- Виходи — лише JSON, з яких складено фікстури платформи (аналіз, планувальник, злиття); звіт, малюнки й сітки
  цими скриптами не порівнюються.
- Тека виходів має бути новою або порожньою: у непорожню скрипт не пише й нічого не видаляє (код 1). Код 2 —
  хибний виклик (невідома опція, немає дерева чи генератора).
- Код 3 і рядок `NOT MADE …` або `NOT THE GENERATOR'S COMMANDS …` — генератор платформи
  (`packages/dental-case/scripts/make_module_fixtures.py`) змінився, і `scripts/ct_fixtures.py` за ним уже не йде:
  спершу зведи скрипт із генератором; `--update` у такому стані відмовлено.
- `outputs_compare.py`: ключ, якого немає з одного боку, відрізняється від будь-якого значення, також від `null`;
  порожній список і порожня таблиця — теж значення. Код 0 — усе однакове, 1 — є різниця, 2 — нічого не порівняно.

Закомічені фікстури платформи проти свіжого прогону того самого коду (інше середовище):

```bash
python3 -I skills/dental-os-ct-module/scripts/outputs_compare.py packages/dental-case/tests/data/modules/dental-ct "$AUDIT_DIR/out_a/dental-ct" --by-key
```

```text
only in the second  clinical/fusion.json
DIFFERS             research/fusion.json   49 of 462 leaves; by key: {'tooth_transform_scan_to_cbct': 36, 'rotated_deg': 9, …}
DIFFERS             research/planner_scan_frame.json   124 of 942 leaves; by key: {'transform_cbct_to_scan': 36, …}
files that differ or are missing: 5
```

- `only in the second` — виходи клінічного режиму, яких платформа фікстурами не тримає (три файли): так і має бути.
- `DIFFERS` у цих двох файлах — четвертий знак чисел злиття, залежить від середовища. Тому «до» й «після» генеруй
  тут, в одному середовищі, а не порівнюй із закоміченими.
- Оновити фікстури платформи: той самий `phantom_outputs.sh` з `--update` (переписує фікстури dental-ct у названому
  дереві та їхні sha256 у `fixtures.json`), далі коміт `case:` і тести `packages/dental-case/tests`. На незміненому
  коді в цьому середовищі `--update` змінив чотири фікстури (ті два файли, `-0.0` на `0.0` і номер події
  підтвердження): без зміни контракту фікстур не оновлюй.
- `what_changed.py` друкує для кожного `analysis.json` обох наборів, які записи в частинах `pairs` і `structures`
  (пари, ділянки мінігвинтів, місця імплантів …) і які зуби змінились; частину чи файл, що є лише з одного боку,
  називає окремо. Під файлом лише `teeth changed: []` — у цих частинах змін немає.

## 4. План, простежуваність, приватність

```bash
python3 -I packages/dental-ct/docs/ct-analysis/build/verify_build.py
.venv/bin/python -I packages/dental-ct/scripts/traceability.py --check
git diff --cached --name-only -z | xargs -0 -r python3 scripts/guard_private_files.py || echo "сторож відмовив"
uv run --no-sync ruff check --select F,E9 packages/dental-ct
```

```text
validator of p3: 3 errors - the known ones (README, «Відкрите»)
OK: 12 of 12 files that must match are identical to the committed ones; 1 more are not built: …
requirements v1: 22 of 171 named in a test (13 %), …
```

- `traceability.py` без `--check` переписує `packages/dental-ct/docs/ct-analysis/traceability-state.csv`; на незміненому дереві файл лишається тим самим.
- Сторож мовчить, коли все чисто; відмова — його рядки про файл і слова `сторож відмовив` (код тоді дає `xargs`).
- `ruff` на `main` 10.12.2026 має 15 відомих зауважень у двох файлах тестів і доказів; нових бути не повинно.

## 5. Коміт

```bash
git add packages/dental-ct
git diff --cached --name-only -z | xargs -0 -r python3 scripts/guard_private_files.py || echo "сторож відмовив: не коміть"
git commit -q -F "$AUDIT_DIR/msg.txt" || { git add -A packages/dental-ct; git commit -q -F "$AUDIT_DIR/msg.txt"; }
git fetch -q origin main && git log --oneline HEAD..origin/main      # що запушили інші чати
git rebase -q origin/main
bash skills/dental-os-stage-gate/scripts/root_tests.sh "$PWD" "$AUDIT_DIR/root-2.log"    # якщо ребейз приніс чужі коміти
git push -q origin main && git fetch -q origin main && git log --oneline -1 origin/main
```

- Перша спроба коміту може впасти на гуку кінця файла: він сам дописує рядок, друга спроба проходить.
- Гуків у клоні немає (`state.sh`: «commit hooks: not installed») — `uv run --no-sync pre-commit install`; разово без
  встановлення: `git diff --cached --name-only -z | xargs -0 uv run --no-sync pre-commit run --files`.
- Повідомлення — англійською, з префіксом `ct:`; останні два рядки — ті, які вимагає сесія (співавтор і адреса сесії).
- Останній рядок має показати твій коміт. Пуш відхилено — хтось запушив раніше: `fetch`, `rebase`, тести, пуш ще раз.
