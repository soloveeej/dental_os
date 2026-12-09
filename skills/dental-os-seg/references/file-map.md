# Карта файлів dental-seg

> Знімок на 10.12.2026, main @ 3b40db2; правду кажуть файли. Шляхи — від кореня репозиторію
> `soloveeej/dental_os`. Перелік модулів показує `ls packages/dental-seg/src/dentalseg`.

## Корінь репозиторію
| Шлях | Що там |
|---|---|
| `CLAUDE.md` | правила роботи для всіх пакетів: що читати першим, приватність, ліцензії, поди, коміти, команди |
| `docs/architecture.md` | пакети, напрям залежностей, контракти між пакетами, дані й ваги, середовища |
| `docs/history-rewrite-map.txt` | старі й нові хеші комітів після переписування історії 13.11.2026 |
| `models/registry.yaml` | `models:` — кожна модель з sha256 і роллю; `archives:` — архіви результатів подів |
| `scripts/guard_private_files.py` | хук приватності: шляхи й уміст файлів; працює і з командного рядка |
| `tests/` | контракти між пакетами й тести хука; серед них `test_case_contracts.py` тримає копію схеми dental-seg у dental-case |
| `skills/` | вихідники скілів Claude. Для dental-seg: `dental-os-seg`, `dental-os-pod-run`, `dental-os-audit-fix`; спільні: `dental-os-independent-review`, `dental-os-handover`; скіли інших модулів — поруч. Перелік — кореневий `README.md`, правила — `docs/architecture.md`, «Skills» |
| `tests/test_seg_skills.py` | тримає правила трьох скілів dental-seg: назва й опис, до 200 рядків, без стану, шляхи існують, довідники зі штампом, скрипти розбираються |
| `skills/dental-os-handover/scripts/pack_skill.py` | пакує теку скіла в `<назва>.skill` |

## Пакет `packages/dental-seg`
| Шлях | Що там |
|---|---|
| `CLAUDE.md` | правила пакета: 12 пунктів, зокрема команди перевірок |
| `docs/STATUS.md` | **стан**: фаза, що є, відкрите, рішення, «Next step»; читати першим, оновлювати останнім |
| `docs/decisions.md` | журнал рішень G-, D-, U- |
| `KNOWN_ISSUES.md`, `CHANGELOG.md` | відомі проблеми K-; зміни за версіями |
| `docs/thresholds.md` | цілі й пороги T- з оцінювачами |
| `docs/brief/dental-seg-prompt-v1.2.md` | бриф (майстер-промпт): фази, гейти, §9 цілі, §11 формат звіту, §12 чекліст |
| `docs/conventions.md` | системи координат, таблиця сторін, знаки |
| `docs/cli.md` | довідник команд `dentalseg` і `alignerseg` |
| `docs/data-protocol.md`, `docs/labeling-guidelines.md` | протокол даних клініки й інструкція техніка |
| `docs/licenses.md` | ліцензії наборів даних і ролі |
| `docs/phase0/` | звіт і відповіді гейту фази 0; `tools/reqdata.py`, `riskdata.py` — вимоги й ризики як дані; `build_docs.py`, `build_schema.py` — генератори |
| `docs/requirements/`, `docs/risk_register.*`, `docs/engineering_constants.csv` | згенеровані вимоги, реєстр ризиків, реєстр констант |
| `docs/phase1/` | звіт фази 1, порівняння з офіційним скриптом челенджу, запис прогону тестів |
| `docs/phase2/PLAN_uk.md` | план фази 2: етапи 0–7, кандидати, запуски подів |
| `docs/phase2/run1…4_results_uk.md` | розбори запусків подів |
| `docs/phase2/stage4_*.md`, `conv04.md`, `conv05*` | етап 4, перевірка щелепи, рамки |
| `docs/phase2/clinic_test_uk.md`, `side_check_clinic_uk.md` | інструкції для Mac клініки: тест клініки, перевірка сторін |
| `docs/phase2/splits`, `slices` | заморожене розбиття кандидатів і зрізи тесту |
| `docs/phase2/test_run.txt` | записи прогонів тестів і пробних запусків скриптів пода |
| `docs/phase2/analysis_scripts/` | одноразові скрипти розборів, відновлені з чату (докази; не підтримуються) |
| `docs/history/` | що було в чаті розробки до 09.12.2026: `chat-inventory-2026-12-09_uk.md` (кеш сесії, файли з sha256, дослівні відповіді користувача, що куди перенесено), `project-note-2026-11-25_uk.md` (довга нотатка Проєкту станом на 25.11), `review-prompts.md` (завдання рецензентам фаз 0 і 1) |
| `docs/runpod_*.md` | інструкції запусків подів для користувача (українською) |
| `scripts/runpod_*.sh` | скрипти подів; запускаються з теки пакета |
| `scripts/build_pod_archive.py` | збирає й перевіряє архів коду для пода |
| `src/dentalseg/` | продукт: `pipeline.py` (конвеєр), `cli.py`, `document.py` і `validate.py` (документ і схема), `conventions.py`, `units.py`, `jawcheck.py`, `leakage.py`, `bench.py`, `compare.py`, `edgesuite.py`, `numbering2.py`, `partial.py`, `privacy.py`, `clinic.py`, `podseal.py`, `v1map.py`, `schemas/`, `data/jawcheck_v1.json` |
| `src/alignerseg/` | ядро й конвеєр клініки: `infer.py`, `postprocess.py`, `numbering.py`, `canonical.py`, `train.py`, `models/`, `anonymize.py`, `collect.py`, `prelabel.py`, `selection.py`, `synth.py` |
| `tests/` | тести ядра; `tests/dentalseg/` — тести продукту; `tests/data/` — синтетичні фікстури |
| `tools/labeler.html` | розмітник для техніка |
| `models/` | ваги `*.pt`; у git їх немає, копії — у власника, sha256 — у реєстрі |
| `configs/` | конфіги навчання |

## Проєкт claude.ai
| Нотатка | Що там |
|---|---|
| `claude/index.md` | карта проєкту, що змінилося, «Що лежить поза репозиторієм і проєктом», «Правила для нотаток» |
| `claude/dental-seg.md` | стан dental-seg коротко, що чекає користувача, як продовжити |
| `claude/dental-os-repo.md` | монорепо: правила, переписана історія, що й коли імпортовано |
| `claude/dental-seg-prompt.md` | бриф v1.2 (копія — у репозиторії) |
| `claude/audit-dental-seg-2026-11-08.md` | звіт незалежного аудиту dental-seg |

## Поза репозиторієм і Проєктом
| Що | Де |
|---|---|
| ваги `teeth3ds_v1.pt`, `main_v1.pt`, `cand_b.pt`, пілоти | комп'ютер користувача (тека завантажень); sha256 — у реєстрі |
| архіви результатів подів | комп'ютер користувача; sha256 — у `models/registry.yaml`, `archives:` |
| скани клініки, `ids.csv`, `scans_private.csv`, `dentition.csv` | лише Mac клініки |
| план фази 2 і інструкції подів як документи Claude Docs | посилання — у `packages/dental-seg/docs/history/project-note-2026-11-25_uk.md` |
