# Карта файлів платформи «Цифровий пацієнт»

Знімок на 10.12.2026, `main` @ `bc268aa`; правду кажуть файли. Перший рядок кожного файла коду — його власний опис:
`head -5 <файл>` скаже точніше, ніж ця таблиця.

## 1. Три теки й одна за ними

| Тека | Що це | Префікс коміту |
|---|---|---|
| `packages/dental-case` (імпорт і команда `dentalcase`) | документ кейсу, прийом, адаптери модулів, одна система координат, черга підтверджень, рішення лікаря, сцена, лінзи, локальний сервер | `case:` |
| `packages/dental-face` (імпорт і команда `dentalface`) | скан обличчя: геометрія, масштаб, якість, суміщення із зубами; пакет-листок, платформа читає його файли | `face:` |
| `apps/patient-viewer` | сторінка переглядача: `web/index.html`, `web/viewer.js`, `web/style.css`, three.js у `web/vendor/`; її віддає `dentalcase serve` | `viewer:` |
| `tests/test_case_contracts.py`, `tests/test_face_surfaces.py`, `tests/test_anchor_contract.py` | тести репозиторію, що тримають платформу проти модулів і сторожа | `root:` |

## 2. `packages/dental-case/src/dentalcase/` — що в якому файлі

| Файл | Що робить |
|---|---|
| `vocab.py`, `glossary.yaml` | закриті словники документа кейсу й версія схеми (`SCHEMA_VERSION`); глосарій uk/en — кожне слово екрана звідси |
| `schemas/case.schema.json`, `case.py` | схема документа кейсу й еталонний парсер: виводить похідні частини наново, вручну змінений документ не проходить |
| `build.py`, `manifest.py`, `capabilities.py`, `capabilities.yaml` | збирання документа з маніфесту; сховище версій (`EARLIER_SCHEMAS`); що кейс може показати |
| `adapters.py`, `ct_contract.yaml`, `module_schemas/`, `status_map.yaml` | адаптери модулів, лише читання; контракт виходів dental-ct; копії схем модулів; статус модуля → статус показу |
| `findings.py`, `findings.yaml` | запис знахідки: що з виходу модуля стає знахідкою і якими кодами (контракт знахідок) |
| `lenses/__init__.py`, `lenses/*.yaml` | рушій лінз і по файлу на лінзу: питання, джерела, шаблони величин |
| `intake.py`, `declare.py`, `orchestrate.py`, `locks.py` | прийом файлів, заяви лікаря, запуск модулів кроками, замок запису |
| `frames.py`, `conventions.py`, `registration.py`, `params.py`, `params.yaml` | перетворення й граф систем координат, осі модулів, перевірки ідентичності, боку й часу, рівні зв'язку; числа перевірок |
| `faces.py` | скан обличчя в системі координат кейсу |
| `confirmations.py`, `review.py`, `access_log.py`, `roles.py` | черга підтверджень; рішення лікаря з хеш-ланцюгом; журнал доступу; ролі |
| `scene.py`, `views.py`, `page.py`, `serve.py`, `cli.py` | що малює 3D-сцена; файли для показу; сторінка без мережі; сервер на 127.0.0.1; команди `serve`, `verify-logs`, `lens` |
| `synthetic.py`, `profiles.yaml`, `validation_records.yaml` | генератор синтетичного пацієнта; профілі збірки; записи валідації (порожні) |

## 3. Тести й фікстури

| Де | Що |
|---|---|
| `packages/dental-case/tests/test_*.py` | по файлу на частину коду; `test_combinations.py` — найповільніший (`every_combination`) |
| `packages/dental-case/tests/conftest.py`, `phantom_cases.py`, `phantom_faces.py` | спільні фікстури: кейси зі справжніх прогонів dental-ct і dental-face на фантомах; кеш `DENTAL_CASE_PHASE2_CACHE` |
| `packages/dental-case/tests/data/modules/` | виходи модулів, зроблені самими модулями; `fixtures.json` — з чого й чим зроблено кожен; варіанти dental-ct: `research`, `clinical`, `blocked`, `small_field`, `pulp`, `third_molars`, `borrowed`, `no_plane` |
| `apps/patient-viewer/tests/test_page.py` | сторінка без браузера |
| `apps/patient-viewer/tests/test_in_browser.py`, `browser_check.py` | сторінка в Chrome без вікна на демо-кейсі |
| `packages/dental-face/tests/` | тести пакета скану обличчя |

## 4. Скрипти пакета (`packages/dental-case/scripts/`)

| Скрипт | Для чого |
|---|---|
| `make_module_fixtures.py` | зробити фікстури модулів наново кодом самих модулів |
| `make_phantom_scans.py` | фантом КПКТ і скани з нього для тестів фази 2 |
| `make_demo_case.py` | синтетичний демо-кейс для переглядача |
| `make_inherited_hazards.py` | таблиця успадкованих небезпек модулів |
| `breakages_phase1a.py` … `breakages_phase5.py` | навмисні поломки фаз (скіл `dental-os-case-breakages`) |

## 5. Документи пакета (`packages/dental-case/docs/`)

| Файл | Що |
|---|---|
| `STATUS.md` | стан: фаза, що є, відкриті питання, наступний крок, журнал сесій |
| `decisions.md` | журнал рішень з причинами: Р-…, Г-…, П-…, Д-… |
| `brief/patient-avatar-prompt-v1.0.md` | бриф користувача, дослівно; не редагувати |
| `phase0/`, `phase1b.md`, `phase2.md`, `phase3.md`, `phase4.md`, `phase5.md` | плани фаз і «як збудовано» |
| `gates/` | записи воріт фаз |
| `lenses/<лінза>.md` | односторінкова специфікація кожної лінзи |
| `requirements.csv`, `hazards.csv`, `hazards-inherited.csv` | вимоги PLT-… і небезпеки PLT-H… з тестами |
| `planner-parameters-pending.md` | коефіцієнти й ліміти елайнерів зі станом `pending` |
| `evidence/session-2026-12-10/` | що жило лише в чаті розробки: повідомлення користувача, завдання й звіти рецензентів, журнали, скрипти |

## 6. Версія документа кейсу

Нове поле, сутність чи значення словника — це нова версія: `SCHEMA_VERSION` у
`packages/dental-case/src/dentalcase/vocab.py` (з рядком-коментарем, що змінилось і за яким рішенням), попередня
версія — в `EARLIER_SCHEMAS` у `packages/dental-case/src/dentalcase/build.py`, схема —
`packages/dental-case/src/dentalcase/schemas/case.schema.json` точною заміною тексту, тест версій —
`packages/dental-case/tests/test_build.py`. Нова лінза має бути в переліку лінз схеми: без цього запис лікаря на
ній ламає збережений кейс (`skills/dental-os-case-lens/scripts/lens_list.py` це перевіряє). Крок версії — наступний
номер посередині (лінза 7: 0.13.0 → 0.14.0); `SCHEMA` і `SCHEMA_VERSION` змінюються разом, і над ними — рядок-коментар
цієї версії.
