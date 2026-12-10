# Команди модуля МРТ СНЩС з прикладом виводу

Знімок на 10.12.2026, `main` @ `a67450f` (код пакета не змінювався з `5bf9c96` від 25.11.2026); правду кажуть файли.

10.12.2026 скіл перенесено з `skills/dental-os-tmj-mri/` у `.claude/skills/tmj-module/`: у командах нижче змінено лише цей шлях, вивід лишився тим, що записано раніше.

Кожну команду запущено 09–10.12.2026 у клоні `main`; вивід нижче — справжній, скорочений до суттєвого. Числа (кількість тестів, поломок, версії) — того дня: чинні дає `scripts/state.sh` і самі команди. Усі команди — з кореня клону.

`checks.sh` друкує спершу команду, яку запускає (рядок `$ …`), потім кінець її виводу, і завершується кодом цієї команди: 0 — пройдено. Потрібен увесь вивід — запусти надруковану команду сам.

## 1. Стан із файлів

```console
$ bash .claude/skills/tmj-module/scripts/state.sh
== repository
branch        main   (the work is committed on main and pushed from it)
HEAD          a67450f 2026-12-09 root: the sources of the project's Claude skills - …
origin/main   a67450f 2026-12-09 (as last fetched: run git fetch origin main)
ahead/behind  0 ahead, 0 behind origin/main
working tree  11 changed or untracked files; stash: 0
last commit of the package: 93e0ab0 2026-12-09 tmj: what lived only in the development chat - …

== versions (from the files)
package       0.24.1
rules         rules_version: 0.6.0 ; approval: status: approved_with_provisional_items
clinical_input    0.2.0
…
tmj_findings      0.12.0
tmj_flags         0.5.0
tmj_review        0.1.0
glossary      glossary_version: 0.3.0; proposed terms: 43
definitions   v2.11
newest ADR    0024-key-images-enhanced-mr.md
assumptions   last number: 42

== mutation set (journal of the last recorded run)
caught: 610; of: 611; open: 1; not_caught: 0; error: 0; not_run: 0; date_utc: 2026-11-25; last_command: run.py --jobs 2
open: P12   (what it protects, and why it is open: python3 .claude/skills/tmj-module/scripts/weak_catches.py)

== records to read (newest change first)
2026-12-09 packages/dental-tmj-mri/docs/open-questions.uk.md
2026-12-09 packages/dental-tmj-mri/docs/gates/review-2026-11-18.md
2026-12-09 packages/dental-tmj-mri/docs/gates/audit-2026-11-18.md
2026-11-25 packages/dental-tmj-mri/docs/plan.md
…
```

Скрипт завершується кодом 1, якщо файла, який він читає, немає (рядок `MISSING: …`) або журнал не має підсумку; у мілкому клоні він друкує `SHALLOW CLONE`.

Чи змінювався код пакета після коміту з нотатки (тут — після `5bf9c96`):

```console
$ git log --oneline 5bf9c96..origin/main -- packages/dental-tmj-mri
93e0ab0 tmj: what lived only in the development chat - the auditor's evidence, the reviewers' prompts, …
```

## 2. Середовище

```console
$ bash .claude/skills/tmj-module/scripts/checks.sh env
$ uv sync --all-packages --python 3.11 --extra data --locked
 - greenlet==3.5.6
 - playwright==1.63.0                # uv sync прибирає Playwright: його немає в uv.lock
 - pyee==13.0.1
$ uv pip install -q playwright==1.63.0
Python 3.11.18
dcm2niix: v1.0.20261029
tesseract: /usr/local/bin/tesseract
node: /opt/node22/bin/node
playwright: importable               # скрипт поставив його знову, версії системного
```

Що робить скрипт: `uv sync … --extra data --locked` (extra `data` ставить зафіксований dcm2niix; `--locked` не дає переписати `uv.lock`), потім `uv pip install playwright==<версія системного>`. Після цього — лише `uv run --no-sync …`: без `--no-sync` uv синхронізує знову й Playwright зникає. Рядок `MISSING` означає, що відповідні тести пропустяться.

## 3. Тести

```console
$ bash .claude/skills/tmj-module/scripts/checks.sh tests
$ uv run --no-sync pytest packages/dental-tmj-mri/tests -q -p no:cacheprovider -rfEs
656 passed in 150.25s (0:02:30)
$ echo $?
0
```

Команда йде 2–3 хв, `root` нижче — 4–5 хв: дай їй стільки часу або запусти у фоні. Код виходу — той, що дав pytest. Приклад ненульового: вибір, якому не відповідає жоден тест.

```console
$ bash .claude/skills/tmj-module/scripts/checks.sh tests -k no_such_test_name_xyz
656 deselected in 2.04s
$ echo $?
5
```

Пастка — запуск без `.venv/bin` у PATH:

```console
$ .venv/bin/python -m pytest packages/dental-tmj-mri/tests -q -p no:cacheprovider -rs
SKIPPED [1] packages/dental-tmj-mri/tests/test_decisions_1110.py:191: dcm2niix not installed
SKIPPED [3] packages/dental-tmj-mri/tests/test_review_1118.py:171: needs the dcm2niix binary
640 passed, 16 skipped in 135.49s (0:02:15)
```

Один файл або один тест: `bash .claude/skills/tmj-module/scripts/checks.sh tests -k <слово>`.

Тести репозиторію (сторож, контракти між пакетами):

```console
$ bash .claude/skills/tmj-module/scripts/checks.sh root
$ uv run --no-sync pytest tests -q -p no:cacheprovider -rfEs
SKIPPED [1] tests/test_seg_photo_contract.py:128: dental-photo has no environment (CLAUDE.md rule 9)
126 passed, 1 skipped in 263.23s (0:04:23)
```

## 4. Правила, lock, сторож

```console
$ bash .claude/skills/tmj-module/scripts/checks.sh gate
$ uv run --no-sync tmjmri rules-check
provisional values: pb_line_landmark, angle_uncertainty_deg, angle_uncertainty_deg_aspect_assumed, cross_series_margin_min, …
provisional rules: DCS-04, DCS-05, PD-01
disabled rules: jma_comparison
sha256: 2867381774d3ae118e7149f778a3efe03cca2ca7343c5f44a6300ad85203c84b
$ uv lock --check
Resolved 150 packages in 2ms
privacy guard on the package (212 files): exit 0
```

Сторож на тому, що зараз змінено, додано або підготовлено до коміту:

```console
$ bash .claude/skills/tmj-module/scripts/checks.sh guard
privacy guard on 11 files: exit 0
```

Сторож мовчить, коли все дозволено; інакше друкує рядок на файл: шлях, вид порушення, номери рядків — без самого тексту.

## 5. Мутаційний набір

Кожен запуск спершу проганяє весь набір тестів на незміненій копії пакета (рядок `baseline`, 2–3 хв); потім — поломки. Журнал `tests/mutation/journal.jsonl` оновлюється, і його коміт іде разом зі зміною коду. Пробний прогін, який не має чіпати журнал, — з `--journal <файл поза клоном>` (так запущено 09–10.12 усі команди нижче; скрипт передає зайві аргументи в `run.py`).

Названі поломки:

```console
$ bash .claude/skills/tmj-module/scripts/checks.sh only P11 adr22-52
$ uv run --no-sync python packages/dental-tmj-mri/tests/mutation/run.py --only P11 adr22-52
  baseline  the suite passes on the untouched copy  [139 s]
    caught  adr22-52  page: the data cannot close its element  [2 s]
    caught  P11       review1 #2: the salt is a random secret, not recomputable  [3 s]

caught 610 of 611 (open 1, not caught 0, errors 0, not run 0)
```

Лише ті, чий рядок журналу застарів:

```console
$ bash .claude/skills/tmj-module/scripts/checks.sh stale
nothing to run: caught 610 of 611, open 1
```

Увесь набір (перед gate-записом; 09.12 — близько 25 хв на двох ядрах разом з іншими прогонами). Зі скрипта: `bash .claude/skills/tmj-module/scripts/checks.sh mutation`; він друкує останні 15 рядків, а підсумок лишається в журналі. Те саме напряму, з журналом поза репозиторієм:

```console
$ TMPDIR=<робоча тека>/mut_tmp uv run --no-sync python packages/dental-tmj-mri/tests/mutation/run.py --jobs 2 --journal <робоча тека>/journal.jsonl
    caught  r2-34     a perpendicular that meets only the lower half of the condyle places no   [0 s]
    caught  r2-35     a condylar radius of zero is unknown  [0 s]

caught 610 of 611 (open 1, not caught 0, errors 0, not run 0)
```

Поломки, які першим ловить широкий тест, і ті, що не зловлені:

```console
$ python3 .claude/skills/tmj-module/scripts/weak_catches.py
journal: …/packages/dental-tmj-mri/tests/mutation/journal.jsonl
what each protects: …/packages/dental-tmj-mri/tests/mutation/safeguards.py
breaks: 611; caught first by a broad test: 8 (candidates: read what each protects); not caught - open: 1
  broad C24        test_the_committed_examples_are_the_generated_ones
        protects: translation category below the apex
  …
  open       P12        protects: the OCR of an import reads more than the first slice of a volume
        open because: audit finding P1-02: how many slices the OCR must read is the clinician's decision L-3 (audit section 9.3), not taken yet; …
```

Інший журнал — першим аргументом: `python3 .claude/skills/tmj-module/scripts/weak_catches.py <робоча тека>/journal.jsonl`. Gate-запис від 25.11 називає шість слабких ловель (`C24`, `A52`, `H66`, `adr20-17`, `adr20-18`, `adr22-52`); скрипт показує ширший перелік кандидатів. Що з них справді слабке, вирішуй за рядком `protects`: якщо там правило, відмова чи перевірка — потрібен прямий тест; якщо сам вигляд сторінки чи прикладу — порівняння з прикладом і є його тестом. Для відкритої поломки скрипт друкує ще й причину (`open because: …`).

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

$ uv run --no-sync tmjmri examples --out <нова тека поза клоном>      # потім: diff -rq <ця тека> packages/dental-tmj-mri/examples
…/tmj_review.synthetic.en.html
$ diff -rq <ця тека> packages/dental-tmj-mri/examples; echo $?
0
```

Решта команд — `inventory`, `phi-audit`, `convert`, `report`, `review-page`, `review-apply`, `review-verify`, `key-images`, `localize`, `dataset lint / import / verify / cloud-init / export` — з кодами виходу описані в `packages/dental-tmj-mri/README.md`, розділ «Use». 09–10.12 вони окремо **не запускались**: їх тримають тести пакета.

## 7. Коміт і пуш

```console
$ git add packages/dental-tmj-mri
$ bash .claude/skills/tmj-module/scripts/checks.sh guard
$ git commit -q -F <файл з повідомленням>
$ git fetch -q origin main && git log --oneline HEAD..origin/main
68c23ca ceph: docs/history - the development chat's archive (brief, decisions verbatim, prompts, scripts)
$ git rebase -q origin/main
$ bash .claude/skills/tmj-module/scripts/checks.sh root          # бо були чужі коміти
126 passed, 1 skipped in 239.80s (0:03:59)
$ git -c push.negotiate=true push -q origin main && git log --oneline -1 origin/main
a67450f root: the sources of the project's Claude skills - skills/dental-os-tmj-mri, …
```

Доступ на запис можна перевірити, нічого не надсилаючи (захист гілки так не перевіряється):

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

Кожна пара шукається в тексті, яким він був до замін; пари не можуть зачіпати те саме місце.

```console
$ python3 .claude/skills/tmj-module/scripts/note_edit.py note.md pairs.json out.md
2 replacement(s) written to out.md (30 characters)

$ python3 .claude/skills/tmj-module/scripts/note_edit.py note.md pairs.json      # пара збігається не рівно раз
nothing written:
  pair 1: matches 2 times: 'alpha'

$ python3 .claude/skills/tmj-module/scripts/note_edit.py note.md pairs.json      # дві пари зачіпають одне місце
nothing written:
  pairs 1 and 2 touch the same place in the note: join them into one pair
```
