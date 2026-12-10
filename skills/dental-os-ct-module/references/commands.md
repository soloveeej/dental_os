# Команди модуля КПКТ з прикладом виводу

Знімок на 10.12.2026, `main` @ `8c36fd3`; правду кажуть файли. Вивід — із прогонів 09–10.12.2026 у хмарній сесії
(Python 3.13, CPU, 8 ГБ пам'яті, без torch). Числа у виводі — приклад вигляду, а не стан: стан каже свіжий прогін.

Усі команди — з кореня клону. `AUDIT_DIR` — підтека робочої теки сесії для цієї роботи (абсолютний шлях); у ній
лежать замок `pytest.lock` і журнали.

## 1. Стан і середовище

```bash
bash skills/dental-os-ct-module/scripts/state.sh
uv sync --all-packages
uv run --no-sync dentalct check-config
```

```text
== package
version = "0.2.0.dev11"
== gate records (line of «Відкрите після етапу»)
packages/dental-ct/docs/reviews/2026-11-25-audit-stage6.md: 454 lines, open section at line 400
== thresholds
pending: 110  approved: 0
== environment
torch in the venv: none (torch tests skip; the slow dry run cannot run)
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

Журнал: перший рядок — стан дерева, далі рядок на файл, наприкінці `DONE`; підсумок друкує `sum_log.py`:

```text
# tree 10fb54426ea2 packages/dental-ct at 31125f8
tests/test_v0_fixes.py rc=0 186s maxrss_mb=3455 :: 111 passed in 185.76s (0:03:05)
tests/test_data_transfer_texts.py rc=0 8s maxrss_mb=53 :: 237 passed, 2 skipped in 7.77s
DONE 2026-12-10T00:42:45Z asked 4, run now 4
static-1.log [tree 10fb54426ea2 packages/dental-ct at 31125f8] files=4 {'passed': 358, 'skipped': 2} test time 3.3 min bad: []
```

- Журнал належить одному станові дерева (хеш вмісту всіх файлів, які git веде або додав би). Після правки, ребейзу
  на чужі коміти чи нового файла той самий журнал скрипт не продовжить:
  `the log is of another state of the tree (…): name a new log`, код 3. Бери нову назву (`…-2.log`).
- На тому самому стані та сама команда продовжує обірваний прогін: файли з `rc=0` і `rc=5` не повторюються.

- `rc=5` — у файлі нічого не відібрано (`test_nnunet_smoke.py` під `-m "not slow"`): не падіння.
- Файл, що впав, лишає `<журнал>.<файл>.fail` з останніми рядками виводу; `files.sh` і `root_tests.sh` тоді друкують
  `FAILED: <файли>` і повертають код 1 (2 — хибні аргументи чи немає Python у `.venv`).
- `sum_log.py` повертає 1, коли в журналі є файл, що впав, і 2, коли журнал не закінчується рядком `DONE`: прогін
  обірвано — запусти ту саму команду ще раз. Файл, запущений у журналі двічі, рахується раз, за останнім рядком.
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
no torch in the system Python (python3 -c 'import torch' fails): the tests were NOT run          ← код 3
dentalct from ['…/packages/dental-ct/src/dentalct'] | torch <версія>                            ← коли torch є
```

09–10.12.2026 зі справжнім torch **не запускалось**: у сесії його не було (перевірено лише хід скрипта з
підставним модулем замість torch). Код 3 — це «не запускалось», а не падіння тесту.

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

Тека виходів має бути новою або порожньою: у непорожню скрипт не пише й нічого не видаляє (код 1).

Закомічені фікстури платформи проти свіжого прогону того самого коду (інше середовище):

```bash
python3 -I skills/dental-os-ct-module/scripts/outputs_compare.py packages/dental-case/tests/data/modules/dental-ct "$AUDIT_DIR/out_a/dental-ct" --by-key
```

```text
only in the second  clinical/fusion.json
DIFFERS             research/fusion.json   49 of 428 leaves; by key: {'tooth_transform_scan_to_cbct': 36, 'rotated_deg': 9, …}
DIFFERS             research/planner_scan_frame.json   124 of 915 leaves; by key: {'transform_cbct_to_scan': 36, …}
files that differ or are missing: 5
```

- `only in the second` — виходи клінічного режиму, яких платформа фікстурами не тримає (три файли): так і має бути.
- `DIFFERS` у цих двох файлах — четвертий знак чисел злиття, залежить від середовища. Тому «до» й «після» генеруй
  тут, в одному середовищі, а не порівнюй із закоміченими.
- Оновити фікстури платформи: той самий `phantom_outputs.sh` з `--update` (переписує фікстури dental-ct у названому
  дереві та їхні sha256 у `fixtures.json`), далі коміт `case:` і тести `packages/dental-case/tests`. На незміненому
  коді в цьому середовищі `--update` змінив чотири фікстури (ті два файли, `-0.0` на `0.0` і номер події
  підтвердження): без зміни контракту фікстур не оновлюй.
- `what_changed.py` друкує, які зуби й пари в `analysis.json` змінились між двома наборами (ділянки мінігвинтів,
  міжзубні проміжки); порожній список — змін немає.

## 4. План, простежуваність, приватність

```bash
python3 -I packages/dental-ct/docs/ct-analysis/build/verify_build.py
.venv/bin/python -I packages/dental-ct/scripts/traceability.py --check
python3 scripts/guard_private_files.py $(git diff --cached --name-only)
uv run --no-sync ruff check --select F,E9 packages/dental-ct
```

```text
validator of p3: 3 errors - the known ones (README, «Відкрите»)
OK: 12 of 12 files that must match are identical to the committed ones; 1 more are not built: …
requirements v1: 22 of 171 named in a test (13 %), …
```

- `traceability.py` без `--check` переписує `packages/dental-ct/docs/ct-analysis/traceability-state.csv`; на незміненому дереві файл лишається тим самим.
- Сторож мовчить і дає код 0, коли все чисто.
- `ruff` на `main` 10.12.2026 має 15 відомих зауважень у двох файлах тестів і доказів; нових бути не повинно.

## 5. Коміт

```bash
git add packages/dental-ct
git diff --cached --name-only -z | xargs -0 -r python3 scripts/guard_private_files.py; echo "guard exit $?"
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
