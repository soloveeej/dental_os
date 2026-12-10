# Команди модуля фото з прикладом виводу

> Знімок на 10.12.2026, `main` @ `d76f6c0`; правду кажуть файли. Команди запущено 09–10.12.2026 у клоні сесії; ті, що
> не запускались, позначено словами «не запускалось». Числа у виводі — того дня, вони не є станом: стан дає команда.

Тека запуску названа над кожним блоком: «з кореня» — корінь клону `dental_os`; «у пакеті» — `packages/dental-photo`.

## Стан із файлів (з кореня)

```bash
bash .claude/skills/photo-module/scripts/state.sh
```
```text
HEAD 3fe69c5 on main;  origin/main 3fe69c5
commits ahead / behind origin/main: 0 0
uncommitted files: 3;  stash entries: 0
--- last commits that touched the package
3fe69c5 photo: archive census tools, history, knowledge base and evidence saved from the chat (no code change)
799975a photo: README - every audit finding still open, by who decides
…
--- last change of code, tests, config or contract (docs and tools left out)
015ba80 photo: access log head and pseudonymous case ids (audit P2-16), leak check (P1-11), …
--- versions
version = "0.3.0"
SCHEMA_VERSION = "1.2.0"
openapi version: 1.2.0-draft
--- break catalogue: 152 entries, 3 combinations
--- state section of the package README (first lines)
## Стан (25.11.2026, версія 0.3.0)
…
--- evidence kept in the package
README.md
archive-census-2026-11
breaks-2026-12-09
…
```

Приклад знято 09.12 (номери комітів у ньому — того дня); рядок про перелік поломок — з 10.12.

Чи мінявся код пакета між двома комітами (порожній вивід — ні; документи й `tools/` сюди не входять):

```bash
git diff --stat 799975a HEAD -- packages/dental-photo/src packages/dental-photo/tests packages/dental-photo/config \
    packages/dental-photo/schemas packages/dental-photo/api packages/dental-photo/pyproject.toml
```

Чи те саме дерево пакета цілком (однакові хеші — жоден файл пакета не мінявся):

```bash
git rev-parse 799975a:packages/dental-photo a2b0697:packages/dental-photo
```
```text
615788fe75fdb69a5c3b6847ac0618802a2cc69a
615788fe75fdb69a5c3b6847ac0618802a2cc69a
```

Неповний клон (свіжа сесія часто дає останні 50 комітів):

```bash
git rev-parse --is-shallow-repository      # true
git fetch --unshallow origin               # після цього git log -- <шлях> каже правду
```

Право запису, нічого не пушачи:

```bash
git push --dry-run origin HEAD:refs/heads/zz-access-check
```
```text
To https://github.com/soloveeej/dental_os
 * [new branch]      HEAD -> zz-access-check
```

## Середовище (з кореня)

```bash
cd packages/dental-photo && uv venv && uv pip install -e ".[dev,api]"
.venv/bin/python -V && .venv/bin/photoanalysis --help | head -3
```
```text
Python 3.13.18
usage: photoanalysis [-h] [--config CONFIG]
                     {check-config,import,audit-verify,ingest,analyze,demo,demo-case,validate,register-model,serve,eval} ...
```

Тести 09–10.12 ішли на Python 3.13.18 (`uv venv --python 3.13`); пакет вимагає ≥ 3.12. `CLAUDE.md` (правило 9) дає
`.[dev]`; `api` додає `uvicorn` для `photoanalysis serve`.

Корінь (потрібен для тестів контрактів і платформи): `uv sync --all-packages`, далі `uv run --no-sync …`.

## Перевірки пакета (у пакеті)

```bash
.venv/bin/python -m pytest -p no:cacheprovider        # ≈ 2 хв на двох ядрах
.venv/bin/photoanalysis check-config
```
```text
609 passed, 2 warnings in 103.29s (0:01:43)
config ok: …/packages/dental-photo/config sha256=4bb7b5a1db04…
```

Не дописувати `-q`: у пакеті вже `addopts = "-q"`, з другим `-q` рядок підсумку зникає.

Генератори, у пакеті (після них `git status` має показати лише очікувані зміни; без змін у коді — нічого):

```bash
.venv/bin/python scripts/make_examples.py
.venv/bin/python scripts/make_consumer_schema.py
.venv/bin/python scripts/make_sbom.py requirements/lock-2026-10-30.hashes.txt requirements/sbom-2026-10-30.cdx.json
```
```text
…/schemas/examples/mvp-case-example.json
…/schemas/examples/mvp-case-example.compact.json
…/schemas/consumer/photo-analysis-result.consumer.schema.json
requirements/sbom-2026-10-30.cdx.json: 28 components
```

## Навмисні поломки (з кореня)

З чистої копії пакета на коміті, з базовим прогоном. `OUT` — щоразу нова порожня тека поза клоном (у непорожню
скрипт не пише). Перші два рядки запущено 10.12; третій — увесь перелік однією командою — не запускався: 09.12
перелік пройдено трьома частинами (`packages/dental-photo/docs/evidence/breaks-2026-12-09/`).

```bash
bash .claude/skills/photo-module/scripts/breaks_clean_run.sh "$OUT/a" HEAD X30,Z01 2     # названі поломки
bash .claude/skills/photo-module/scripts/breaks_clean_run.sh "$OUT/c" HEAD combos 2      # лише комбінації надлишкових
bash .claude/skills/photo-module/scripts/breaks_clean_run.sh "$OUT/all" HEAD all 2       # увесь перелік і комбінації
```
```text
commit: a2b069792fedad3e6ab5f5ba48c51277c12b1eb3
package tree: 615788fe75fdb69a5c3b6847ac0618802a2cc69a
python: Python 3.13.18;  jobs: 2;  ids: X30,Z01
started: 2026-12-09T21:54:13Z
baseline: 455 passed, 1 deselected, 2 warnings in 106.15s (0:01:46)
SUMMARY {"total": 2, "caught": 2, "not_caught": 0, "redundant_as_expected": 0, "failed_expectations": []}
finished: 2026-12-09T21:57:12Z
run.py exit: 0
caught by an error, not by a test of its own name: none
```

Останній рядок скрипт друкує з 10.12. Для `A5,X30` він був `… of its own name: A5`; для `combos` —
`SUMMARY {"total": 3, "caught": 3, "not_caught": 0, "failed_expectations": []}`.

Базовий прогін — ті самі тести, на яких `run.py` судить поломку: шість тек тестів без тесту самого переліку
(`tests/test_mutation_catalog.py`, він перевіряє кожен рядок переліку окремо) і без тесту на час. Тому 455, а не
всі тести пакета.

Рядок у `breaks.log` на кожну поломку — дивитись, **чим** її спіймано:

```text
{"id": "X30", "status": "caught", "ok": true, "detail": "FAILED tests/stl/test_seg2.py::test_what_dental_seg_withheld_is_not_used[kw0-refused: primary_permanent_ambiguous]"}
{"id": "E5", "status": "caught", "ok": true, "detail": "1 passed, 1 deselected, 1 warning, 1 error in 5.80s"}
```

Другий рядок — «спіймано» помилкою підготовки тесту, а не тестом із власною назвою: таку поломку перевірити окремо
(09.12 це були A5 і E5: їх ловить звірка з контрактом у спільній фікстурі).
Час: увесь перелік (152 поломки й три комбінації) 09.12 зайняв близько 50 хв на двох ядрах. Фонова команда має
власну межу часу (параметр інструмента оболонки; 10.12 — 30 хв, якщо не задати, і до двох годин, якщо задати):
для всього переліку її треба задати більшою за годину. Якщо так не виходить — ділити перелік на частини за
ідентифікаторами (третій аргумент скрипта) і додати частину `combos`: комбінації `run.py` запускає лише без
`--only`, тож 09.12 їх пройдено окремо, його ж функцією `_run` — тепер це й робить `combos`. Прогін, який убила
межа часу, не прибирає за собою: `git worktree prune` і нова тека `OUT`.

Сам `run.py`, у пакеті (без чистої копії — лише коли робоче дерево чисте й не зміниться до кінця):

```bash
.venv/bin/python tests/mutations/run.py --only C3,E4 -j 1 --out /шлях/поза/клоном/breaks.json
```

Без `--python` копії пакета запускає той самий інтерпретатор, яким запущено `run.py`.

## Контракти з рештою репозиторію (з кореня)

```bash
uv run --no-sync pytest tests -p no:cacheprovider                      # ≈ 7 хв під навантаженням
uv run --no-sync pytest tests/test_anchor_contract.py tests/test_seg_photo_contract.py tests/test_case_contracts.py
```
```text
127 passed, 128 warnings in 391.58s (0:06:31)
```

Фікстури платформи після зміни прикладу фото:

```bash
uv run --no-sync python .claude/skills/photo-module/scripts/refresh_photo_fixtures.py
git diff packages/dental-case/tests/data/modules
uv run --no-sync pytest -q packages/dental-case/tests/test_adapters.py tests/test_case_contracts.py   # швидка перевірка
uv run --no-sync pytest -q packages/dental-case/tests -k "not every_combination"                      # повна, у фоні
```
```text
dental-photo/intraoral_only.json 901366db945d -> de9e7a134f6e
dental-photo/extraoral_only.json d1c4fa40834c -> db01e8681e6e
dental-photo/failed.json 71f7e1d5786f -> 5c560e02c32e
4 fixtures written, 3 changed
131 passed in 270.05s (0:04:30)
1030 passed, 1 deselected in 3062.02s (0:51:02)
```

Тривалість — на двох ядрах 10.12, коли поруч ішли інші прогони; без них швидше. Повний прогін платформи з
найповільнішим тестом (`every_combination`) 09–10.12 не запускався.

Три варіанти — свіжі прогони модуля, тож `run_id` і `duration_ms` у них нові щоразу. Якщо приклад фото не мінявся,
у диффі лише ці два поля — тоді повернути файли: `git checkout -- packages/dental-case/tests/data/modules`.

## Сторож приватності, коміт, пуш (з кореня)

```bash
(git diff --name-only -z --diff-filter=d HEAD; git ls-files --others --exclude-standard -z) \
    | xargs -0 python3 scripts/guard_private_files.py
echo "guard exit $?"            # 0 і порожній вивід — усе дозволено; інакше рядок на кожен файл
git add <названі файли й теки> && git commit -F /шлях/поза/клоном/повідомлення.txt
git fetch origin && git rebase origin/main
git push origin HEAD:main && git fetch origin && git log --oneline -1 origin/main
```

Перша команда бере все змінене проти останнього коміту й усе нове, з будь-якими назвами файлів (роздільник —
нульовий байт). Перед пушем те саме для вже закомічених файлів:
`git diff --name-only -z --diff-filter=d origin/main HEAD | xargs -0 python3 scripts/guard_private_files.py`.

## Команди модуля для роботи з даними (у пакеті)

```bash
.venv/bin/photoanalysis demo --out /шлях/поза/клоном/demo      # синтетичний кейс з відомою правдою
```
```text
Оцінка за 4 знімками; бракує 5 обов'язкових видів. Верхня зубна середня лінія, ймовірно, зміщена відносно лицевої на
1.5 мм (0.5–2.6) до правого боку пацієнта (img_smile). …
```

Без `--out` результат лягає в `demo-output/` поточної теки (`result.json`, `overlays/`): у пакеті це зайва тека в
`git status`.

Не запускалось 09–10.12 (лише `--help`; потрібні дані клініки або сховище; їх тримають тести пакета):

```bash
.venv/bin/photoanalysis import --ids IDS.csv EXPORT SHARE     # у клініці: знеособлені копії, ids.csv з якорем, manifest_photo.csv
.venv/bin/photoanalysis eval leak-check --test ТЕКА --train ТЕКА --out ЗВІТ.json
.venv/bin/photoanalysis audit-verify --expect КІЛЬКІСТЬ:ХЕШ
```

Прапорці — `photoanalysis <команда> --help`; що з них перевірено й на чому — розділ «Стан» у README пакета.
