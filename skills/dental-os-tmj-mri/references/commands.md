# Команди модуля МРТ СНЩС з прикладом виводу

Знімок на 09.12.2026, `main` @ `93e0ab0` (код пакета не змінювався з `5bf9c96` від 25.11.2026); правду кажуть файли.

Кожну команду запущено 09.12.2026 у клоні `main` (на `a2b0697`, до коміту `93e0ab0`, який додав лише документи); вивід нижче — справжній, скорочений до суттєвого. Числа (кількість тестів, поломок, версії) — того дня: чинні дає `scripts/state.sh` і самі команди. Усі команди — з кореня клону.

## 1. Стан із файлів

```console
$ bash skills/dental-os-tmj-mri/scripts/state.sh
== repository
HEAD          a2b0697 2026-12-07 case: record lens 7's breakage run - 103 of 103 caught
origin/main   a2b0697 2026-12-07 (as last fetched: run git fetch origin main)
ahead/behind  0 ahead, 0 behind origin/main
last commit of the package: 5bf9c96 2026-11-25 tmj: audit of 2026-11-18, section 10 - …

== versions (from the files)
package       0.24.1
rules         rules_version: 0.6.0 ; approval: status: approved_with_provisional_items
tmj_findings  0.12.0
tmj_flags     0.5.0
glossary      glossary_version: 0.3.0; proposed terms: 43
definitions   v2.11
newest ADR    0024-key-images-enhanced-mr.md
assumptions   last number: 42

== mutation set (journal of the last recorded run)
summary: caught: 610;date_utc: 2026-11-25;error: 0;last_command: run.py --jobs 2;not_caught: 0;of: 611;open: 1
open break: 'P12'
```

Чи змінювався пакет після коміту з нотатки:

```console
$ git log --oneline 5bf9c96..origin/main -- packages/dental-tmj-mri
$                                   # порожньо: не змінювався
```

## 2. Середовище

```console
$ bash skills/dental-os-tmj-mri/scripts/checks.sh env
 - playwright==1.63.0                # uv sync прибирає Playwright: його немає в uv.lock
 - pyee==13.0.1
Python 3.11.18
dcm2niix: v1.0.20261029
tesseract: /usr/local/bin/tesseract
node: /opt/node22/bin/node
playwright: importable               # скрипт поставив його знову, версії системного
```

Що робить скрипт: `uv sync --all-packages --python 3.11 --extra data` (extra `data` ставить зафіксований dcm2niix), потім `uv pip install playwright==<версія системного>`. Після цього — лише `uv run --no-sync …`: без `--no-sync` uv синхронізує знову й Playwright зникає.

## 3. Тести

```console
$ bash skills/dental-os-tmj-mri/scripts/checks.sh tests
656 passed in 128.06s (0:02:08)
```

Те саме без скрипта: `uv run --no-sync pytest packages/dental-tmj-mri/tests -q -p no:cacheprovider -rs`.

Пастка — запуск без `.venv/bin` у PATH:

```console
$ .venv/bin/python -m pytest packages/dental-tmj-mri/tests -q -p no:cacheprovider -rs
SKIPPED [1] packages/dental-tmj-mri/tests/test_decisions_1110.py:191: dcm2niix not installed
SKIPPED [3] packages/dental-tmj-mri/tests/test_review_1118.py:171: needs the dcm2niix binary
640 passed, 16 skipped in 135.49s (0:02:15)
```

Один файл або один тест: `bash skills/dental-os-tmj-mri/scripts/checks.sh tests -k <слово>`.

Тести репозиторію (сторож, контракти між пакетами):

```console
$ bash skills/dental-os-tmj-mri/scripts/checks.sh root
126 passed, 1 skipped in 251.98s (0:04:11)
```

## 4. Правила, lock, сторож

```console
$ bash skills/dental-os-tmj-mri/scripts/checks.sh gate
provisional values: pb_line_landmark, angle_uncertainty_deg, angle_uncertainty_deg_aspect_assumed, cross_series_margin_min, …
provisional rules: DCS-04, DCS-05, PD-01
disabled rules: jma_comparison
sha256: 2867381774d3ae118e7149f778a3efe03cca2ca7343c5f44a6300ad85203c84b
Resolved 150 packages in 7ms
privacy guard on the package: exit 0
```

Сторож на тому, що зараз змінено, додано або підготовлено до коміту:

```console
$ bash skills/dental-os-tmj-mri/scripts/checks.sh guard
privacy guard on 50 files: exit 0
```

Сторож мовчить, коли все дозволено; інакше друкує рядок на файл: шлях, вид порушення, номери рядків — без самого тексту.

## 5. Мутаційний набір

Кожен запуск спершу проганяє весь набір тестів на незміненій копії пакета (рядок `baseline`, 2–3 хв); потім — поломки. Журнал `tests/mutation/journal.jsonl` оновлюється, і його коміт іде разом зі зміною коду. Пробний прогін, який не має чіпати журнал, — з `--journal <інший файл>` (так запущено 09.12 усі три команди нижче).

Названі поломки:

```console
$ bash skills/dental-os-tmj-mri/scripts/checks.sh only P11
  baseline  the suite passes on the untouched copy  [141 s]
    caught  P11       review1 #2: the salt is a random secret, not recomputable  [2 s]

caught 610 of 611 (open 1, not caught 0, errors 0, not run 0)
```

Лише ті, чий рядок журналу застарів:

```console
$ bash skills/dental-os-tmj-mri/scripts/checks.sh stale
nothing to run: caught 610 of 611, open 1
```

Увесь набір (перед gate-записом; 09.12 — близько 25 хв на двох ядрах разом з іншими прогонами). Зі скрипта: `bash skills/dental-os-tmj-mri/scripts/checks.sh mutation`. Те саме напряму, з журналом поза репозиторієм:

```console
$ TMPDIR=<робоча тека>/mut_tmp uv run --no-sync python packages/dental-tmj-mri/tests/mutation/run.py --jobs 2 --journal <робоча тека>/journal.jsonl
    caught  r2-34     a perpendicular that meets only the lower half of the condyle places no   [0 s]
    caught  r2-35     a condylar radius of zero is unknown  [0 s]

caught 610 of 611 (open 1, not caught 0, errors 0, not run 0)
```

Поломки, які першим ловить широкий тест:

```console
$ python3 skills/dental-os-tmj-mri/scripts/weak_catches.py
journal: …/packages/dental-tmj-mri/tests/mutation/journal.jsonl
breaks: 611; caught first by a broad test: 8 (candidates: read what each protects); not caught: 1
  broad C24        test_the_committed_examples_are_the_generated_ones
        protects: translation category below the apex
  …
  open  P12        protects: the OCR of an import reads more than the first slice of a volume
```

Gate-запис від 25.11 називає шість слабких ловель (`C24`, `A52`, `H66`, `adr20-17`, `adr20-18`, `adr22-52`); скрипт показує ширший перелік кандидатів — що з них справді слабке, вирішуй за колонкою `protects`.

## 6. Команди модуля

```console
$ uv run --no-sync tmjmri rules-check
…
sha256: 2867381774d3ae118e7149f778a3efe03cca2ca7343c5f44a6300ad85203c84b

$ uv run --no-sync tmjmri dataset list
ixi: IXI — brain MRI of healthy subjects [unverified_layout, open, face policy crop_to_joints]
template_dicom_cohort: TEMPLATE — DICOM cohort with joint-level labels [template, dua, face policy check]
template_image2d_cohort: TEMPLATE — 2D image cohort with image-level labels [template, dua, face policy check]
template_nifti_masks: TEMPLATE — NIfTI volumes with segmentation masks [template, dua, face policy check]

$ uv run --no-sync tmjmri validate findings packages/dental-tmj-mri/examples/tmj_findings.synthetic.json
valid
```

Решта команд (`inventory`, `phi-audit`, `convert`, `report`, `review-page`, `review-apply`, `review-verify`, `key-images`, `dataset import / verify / export`) з кодами виходу — `packages/dental-tmj-mri/README.md`, розділ «Use». 09.12 вони окремо не запускались: їх тримають тести пакета.

## 7. Коміт і пуш

```console
$ git add packages/dental-tmj-mri
$ bash skills/dental-os-tmj-mri/scripts/checks.sh guard
$ git commit -q -F <файл з повідомленням>
$ git fetch -q origin main && git rebase -q origin/main && git -c push.negotiate=true push -q origin main
$ git log --oneline -1 origin/main
93e0ab0 tmj: what lived only in the development chat - the auditor's evidence, the reviewers' prompts, …
```

Право запису можна перевірити, нічого не надсилаючи:

```console
$ git push --dry-run origin main
Everything up-to-date
```

Один раз на клон — хуки перед комітом (сторож, великі файли, кінець файла):

```console
$ uv run --no-sync pre-commit install
pre-commit installed at .git/hooks/pre-commit

$ uv run --no-sync pre-commit run --files $(git ls-files -mo --exclude-standard)
check for added large files.......................................................Passed
check for merge conflicts.........................................................Passed
fix end of files..................................................................Passed
block patient data, datasets, weights and identifier tables.......................Passed
```

Перший запуск качає хуки з GitHub; якщо мережі немає, запускай сторож вручну: `checks.sh guard`.

## 8. Нотатка

```console
$ python3 skills/dental-os-tmj-mri/scripts/note_edit.py note.md pairs.json
1 replacement(s) written to note.md (12 characters)

$ python3 skills/dental-os-tmj-mri/scripts/note_edit.py note.md pairs.json      # пара не збігається рівно раз
nothing written:
  pair 1: matches 4 times: 'a'
```
