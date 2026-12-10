# Карта файлів модуля МРТ СНЩС

Знімок на 10.12.2026, `main` @ `a67450f` (код пакета не змінювався з `5bf9c96` від 25.11.2026); правду кажуть файли.

Шляхи — від `packages/dental-tmj-mri/`, якщо не сказано інше. Розкладку коду докладно дає `README.md` пакета, розділ «Layout».

## Що читати і в якому порядку

| Порядок | Файл | Що в ньому |
|---|---|---|
| 1 | `CLAUDE.md` (корінь) | правила роботи в монорепо |
| 2 | `docs/architecture.md` (корінь) | пакети, контракти між ними, дані й ваги, середовища |
| 3 | `docs/plan.md` | етапи, критерії gate, метрики, розміри вибірок |
| 4 | `docs/gates/stage-0.md`, `stage-1.md`, `stage-R.md` | що зроблено на кожному етапі й чим доведено |
| 5 | `docs/gates/audit-2026-11-18.md` | кроки за аудитом: критерій → доказ → статус |
| 6 | `docs/gates/review-2026-11-18.md` | незалежний огляд: знахідка → виправлення → тест; питання до лікаря англійською |
| 7 | `docs/open-questions.uk.md` | усе, що чекає лікаря, українською |
| 8 | `README.md` | що вміє модуль, команди `tmjmri`, коди виходу |

## Слова лікаря й рішення

| Файл | Що |
|---|---|
| `docs/inputs/prompt-v1.md` | початковий промпт, §0–§15, дослівно |
| `docs/inputs/answers-2026-11-03.md` | «Відповіді на 7 питань» станом на 03.11 — текст, на який посилаються ADR і реєстр припущень; `answers-2026-10-29*.md` — ранні версії |
| `docs/inputs/answers-claude-docs-rev56-2026-12-10.md` | той самий документ Claude Docs, ревізія 56, експорт 10.12.2026: «Уточнення 4–11» у повнішому викладі, ніж у `decisions-*.md` |
| `docs/answers-vs-module-2026-12-10.uk.md` | звірка цього документа з модулем пункт за пунктом (10.12.2026): 135 тверджень, різниці — питання А-4…А-17 у `docs/open-questions.uk.md`, розд. 2 |
| `docs/inputs/plan-claude-docs-rev12-2026-12-10.md` | план від 29.10 з Claude Docs, застарів 31.10; лише як запис — чинний план `docs/plan.md` |
| `docs/inputs/decisions-*.md` | рішення по датах, дослівно |
| `docs/adr/0001…` | рішення з обґрунтуванням; `NNNN-decisions-<дата>` застосовує рішення лікаря |
| `docs/clinical-definitions.md` | клінічні визначення (розділ 4) з версією й журналом змін |
| `docs/assumptions.md` | реєстр припущень |
| `docs/risk-analysis.md` | небезпеки H, ризики R, матриця |
| `docs/data-licenses.md`, `docs/data-requests.md` | умови наборів, PMID і DOI когорт; що просити в авторів |
| `docs/label-mapping.md`, `docs/literature-check-2026-10-30.md` | зіставлення міток; звірка джерел |

## Код

| Тека | Що |
|---|---|
| `src/tmjmri/rules/tmj_rules.yaml` | таблиці рішень і параметри з джерелами; `rules/` — рушій |
| `src/tmjmri/schemas/*.schema.json` | схеми висновків, прапорців, перегляду, інвентаря, data card, model card, маніфесту |
| `src/tmjmri/ingest/`, `src/tmjmri/deid/` | DICOM: інвентар серій, бік, якість; PHI-аудит і знеособлення |
| `src/tmjmri/assemble.py`, `src/tmjmri/validation.py` | збирач висновку суглоба; метрики й безпековий gate моделі |
| `src/tmjmri/localize/` | локалізація суглоба в томах усієї голови (заблокована: немає порогів і шаблона) |
| `src/tmjmri/datasets/` | імпорт наборів, поділи, обличчя, OCR, хмарна тека; `manifests/*.yaml` — шаблони |
| `src/tmjmri/report/` | звіт, сторінка перегляду, журнал аудиту, ключові зображення; `glossary.yaml` — слова звіту |
| `src/tmjmri/cli.py` | команди `tmjmri` |
| `examples/` | синтетичні приклади: висновки, прапорці, звіт, сторінка перегляду, ключові зображення |
| `tests/` | тести; `tests/mutation/` — мутаційний набір (`README.md`, `safeguards.py`, `run.py`, `journal.jsonl`) |

## Докази

| Файл | Що |
|---|---|
| `docs/evidence/README.md` | покажчик доказів, які жили лише в чатах |
| `docs/evidence/audit-2026-11-18/` | скрипти й журнали аудитора |
| `docs/evidence/review-prompts/` | промпти рецензентам і бриф огляду 18.11 |
| `docs/evidence/project-note-2026-11-25.uk.md` | довга нотатка стану до скорочення: історія етапів українською |
| `docs/evidence/session-2026-12-09/` | опис чату й кешу на день передачі, sha256 файлів, звірки |

## Поза пакетом

| Де | Що |
|---|---|
| `packages/dental-case/tests/data/modules/dental-tmj-mri/`, `packages/dental-case/src/dentalcase/module_schemas/dental-tmj-mri/` | копії прикладів і схем модуля для платформи; оновлюються комітом `case:` (`workflows.md`, розд. 7) |
| `tests/test_case_contracts.py` (корінь) | тримає копії схем і прикладів однаковими з модулем |
| `scripts/guard_private_files.py` (корінь) | сторож приватності |
| `.claude/skills/tmj-module/` (корінь) | цей скіл; до 10.12.2026 лежав у `skills/dental-os-tmj-mri/` |
| `skills/` (корінь) | вихідники скілів `dental-os-*`, серед них спільні `dental-os-independent-review` і `dental-os-handover`; перелік — кореневий `README.md`, «Скіли Claude» |
| `docs/handoff/dental-tmj-mri/` (корінь) | пакет перенесення чату розробки від 04.12.2026, розгорнутий у файли; `MANIFEST.md` каже, де лежить кожен файл пакета і що з того часу змінилося |
| `docs/history-rewrite-map.txt` (корінь) | старі хеші комітів → нові |
| Проєкт: `claude/tmj-mri.md` | коротка нотатка стану |
| Проєкт: `claude/audit-dental-tmj-mri-2026-11-18.md` і `-part2`…`-part4` | звіт аудиту; рішення Л-1…Л-7 — розділ 9.3, питання юристу — 9.4 |
| Проєкт: `claude/patient-avatar-step0a.md` | запити платформи до модуля (ЗК-08, ЗК-09) |
| Проєкт: `claude/index.md` | карта нотаток, правила для нотаток, що лежить поза репозиторієм |
