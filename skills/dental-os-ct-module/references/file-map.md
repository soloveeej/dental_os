# Карта файлів модуля КПКТ

Знімок на 10.12.2026, `main` @ `8c36fd3`; правду кажуть файли: перевір командою `ls`, перш ніж посилатися.
Шляхи — від `packages/dental-ct/`, якщо не сказано інакше.

## Код (`src/dentalct/`)

| Файл | Що в ньому |
|---|---|
| `cli.py` | усі команди `dentalct` (`anonymize`, `migrate`, `age-units`, `predict`, `analyze`, `run`, `confirm-orientation`, `confirm-age`, `deface`, `phi-audit`, `check-config`, `meshes`, `colors`, набори й под) |
| `anonymize.py`, `anchor.py`, `ids.py`, `volmeta.py`, `migrate.py`, `doctor_age.py`, `age_units.py` | знеособлення, якір і таблиця ID, бічний файл, правила віку |
| `deface.py`, `qa/` | defacing із перевіркою теки перед передачею (`phi-audit`); перевірки входу: прикус (`qa/dentition.py`), орієнтація (`qa/orientation.py`) |
| `predict.py`, `preprocess.py`, `postprocess.py`, `nnunet/` | передбачення шарами, запис моделі, тренування |
| `analysis/` (`pipeline.py`, `teeth.py`, `bone.py`, `structures.py`, `findings.py`, `status.py`, `frame.py`, `context.py`) | виміри, вердикти, стани «не оцінено» |
| `fusion.py` | злиття зі сканом dental-seg, перевірка дзеркальності, перенумерація |
| `mesh.py`, `report.py`, `provenance.py` | меші, звіт, походження виходів |
| `params.py` | реєстр порогів у коді: стартові значення, жорсткі мінімуми, вердикти, `check_config` |
| `datasets.py`, `fetch.py`, `licence_record.py`, `testlist.py`, `evaluate.py` | відкриті набори, ліцензії, запечатаний тестовий список, оцінювання |
| `synthetic.py`, `labels.py`, `geometry.py`, `io.py`, `schemas/` | фантом, класи міток, геометрія, читання й запис, схеми JSON |

## Конфігурація, скрипти, інструменти

| Шлях | Що це |
|---|---|
| `configs/thresholds.yaml`, `configs/reasons.yaml`, `configs/devices/` | пороги зі станами й джерелами; словник причин; профілі апаратів |
| `scripts/runpod_ct.sh`, `scripts/pod_finish.py`, `scripts/train_check.py`, `scripts/zipfiles.py`, `scripts/licence_record.py` | конвеєр пода і його кроки |
| `scripts/traceability.py` | таблиця «який ID плану названо в тесті» |
| `tools/schemas/` | генератор схем JSON, приклади, рядки карти покриття |
| `tools/anon-core.js`, `tools/anonymizer_page.html`, `tools/build_anonymizer.py`, `tools/dicom-anonymizer.html` | браузерний знеособлювач (лише для роботи всередині клініки; рішення Л-1 відкрите) |

## Тести (`tests/`)

| Файли | Що тримають |
|---|---|
| `test_v0_fixes.py`, `test_numbers_registered.py` | числа в коді аналізу лише з реєстру; правила v0 |
| `test_data_transfer_texts.py` | жоден текст пакета не виводить знімки клініки за її межі (P0-01) |
| `test_traceability.py`, `test_schemas.py`, `test_packaging.py` | таблиця простежуваності, схеми, встановлення пакета |
| `test_audit_17_11*.py` | виправлення аудиту 17.11.2026 по етапах |
| `test_age_rules*.py`, `test_anchor.py`, `test_anonymize.py`, `test_deface.py` | вік, якір, знеособлення, defacing |
| `test_dentition.py`, `test_orientation.py`, `test_fusion.py`, `test_metamorphic.py`, `test_analysis.py`, `test_report.py` | прикус, орієнтація, злиття, дзеркальні тести, аналіз, звіт |
| `test_pod_script.py`, `test_runpod_script.py`, `test_datasets.py`, `test_fetch.py` | скрипт пода на підставному поді, набори |
| `test_predict_slabs.py`, `test_nnunet_axes.py` | передбачення шарами, осі nnU-Net (частина — лише з torch) |
| `test_nnunet_smoke.py` | повільний сухий прогін пода (`-m slow`, потрібні torch і nnU-Net) |

## Документи (`docs/`)

| Шлях | Що це |
|---|---|
| `ct-analysis/` | специфікація фаз 0–4: документи, таблиці, `traceability-state.csv`; `README.md` — стан фаз |
| `ct-analysis/build/` | вихідники таблиць фаз 1–4, `verify_build.py`, журнали перевірки |
| `reviews/*.md` | записи гейтів етапів аудиту |
| `reviews/evidence/` | докази етапів: скрипти й журнали мутантів, журнали прогонів, звіти рецензентів |
| `history/` | архів чату розробки: таблиця чату, повідомлення користувача, завдання рецензентам, скрипти, пакет 04.12 |
| `data-protocol.md`, `licences.md`, `letter_toothfairy.md` | протокол даних, ліцензії наборів і запис про дозвіл, лист авторам набору |

## Поза пакетом

| Шлях від кореня | Що це |
|---|---|
| `packages/dental-case/scripts/make_module_fixtures.py`, `packages/dental-case/tests/data/modules/dental-ct/` | генератор і фікстури платформи з виходів цього модуля |
| `tests/` | тести репозиторію: контракт якоря, сторож приватності, злиття справжніх dental-seg і dental-ct |
| `docs/architecture.md`, `docs/history-rewrite-map.txt`, `models/registry.yaml` | контракти між пакетами, карта старих хешів, реєстр моделей |
| `skills/dental-os-ct-module/`, `skills/dental-os-stage-gate/` | вихідники цих скілів |
