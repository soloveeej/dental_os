---
name: dental-os-ct-module
description: Вмикай, коли я пишу «продовжуй модуль КПКТ», «роби далі dental-ct», «кт», «аналіз КПКТ», надсилаю відповіді на питання модуля чи рішення Л-1…Л-8 або прошу щось змінити, перевірити чи пояснити в packages/dental-ct.
---

# Робота з модулем КПКТ (`packages/dental-ct`, імпорт `dentalct`)

Модуль сегментує й аналізує КПКТ для ортодонтичної клініки: знеособлення, передбачення, аналіз, злиття зі сканом,
звіт, файли для планувальника. Модель не навчена; виходи v0 для клінічних рішень не використовуються.

Цей файл каже, **як працювати**. Що зроблено й що відкрито, кажуть файли стану (розділ 6) і `state.sh`.

Усі команди — з кореня клону `dental_os`. Скрипти й довідники скіла лежать і в репозиторії,
`skills/dental-os-ct-module/`; якщо в клоні цієї теки немає, візьми їх із теки самого скіла.

## 1. Коли вмикати й коли ні

Вмикай для будь-якої роботи з `packages/dental-ct`: код, тести, пороги, звіт, злиття, знеособлення, скрипт пода,
документи фаз 0–4 (`packages/dental-ct/docs/ct-analysis/`), відповіді лікаря, нотатка `claude/ct-segmentation.md`.

Не вмикай:
- для інших пакетів — у кожного свої правила й файли стану (`CLAUDE.md`, п. 1);
- щоб провести зміну через гейт (гілка WIP, мутанти, огляд, посадка) — `dental-os-stage-gate`;
- для знахідок аудиту списком — `dental-os-audit-fix`;
- для пода dental-seg — `dental-os-pod-run`; под dental-ct зараз не запускають (розд. 4), його кроки — README
  пакета, «Тренування на RunPod»;
- для огляду окремим агентом — `dental-os-independent-review`;
- щоб урятувати кеш сесії чи передати чат — `dental-os-handover`.

## 2. Перші дії в новому чаті

1. **Підключи `soloveeej/dental_os` з правом запису.** Клон у сесії вже є (`ls -d /home/claude/dental_os`) — бери
   його. Немає — інструмент сесії для репозиторіїв (у хмарній сесії `add_repo`: owner `soloveeej`, repo `dental_os`,
   access `push`), далі клон за командою з його відповіді. Потім:
   ```bash
   git switch -q main && git fetch -q origin main && git merge -q --ff-only origin/main
   git push --dry-run origin main          # чи є право запису
   ```
   Права немає — зупинись і передай користувачу причину дослівно з відповіді інструмента.
2. **Прочитай правила:** кореневі `CLAUDE.md` і `docs/architecture.md`; «Правила для нотаток» у нотатці Проєкту
   `claude/index.md` (інструмент `Projects`: `project_read`).
3. **Прочитай стан:** нотатка `claude/ct-segmentation.md` (`project_read`), потім
   ```bash
   bash skills/dental-os-ct-module/scripts/state.sh
   ```
   і те, на що він вказує: розділ «Стан» у `packages/dental-ct/README.md`, розділи «Відкрите після етапу» в
   `packages/dental-ct/docs/reviews/*.md`. Інструмента `Projects` немає — скажи це користувачу; стан кажуть ті самі
   файли й `packages/dental-ct/docs/history/README.md`.
4. **Підніми середовище й перевір конфігурацію:**
   ```bash
   uv sync --all-packages
   uv run --no-sync pre-commit install     # раз на клон (`CLAUDE.md`, п. 9)
   uv run --no-sync dentalct check-config
   ```
   Чи зелене дерево, швидко кажуть статичні правила (розд. 3, крок 2; близько 5 хв). Повний набір на машині з 8 ГБ
   іде близько 45 хв: його запускай перед комітом, у фоні.
5. **Скажи користувачу одним повідомленням:** що змінилось у пакеті після нотатки
   (`git log --oneline <коміт з нотатки>..origin/main -- packages/dental-ct`); які питання чекають на нього (Л-…,
   питання етапів); що можна робити без його рішень.
6. **Далі працюй у тому самому ході:** у повідомленні названо роботу або є рішення — виконуй (розд. 3). Лише
   «продовжуй» — нового етапу сам не відкривай: наступні кроки й хто їх вирішує називають README («Стан», «Ще за
   аудитом») і `packages/dental-ct/docs/history/handover-2026-12-04/07-vidkryti-pytannia.md`, розд. 7.5. Крок, що
   чекає рішення користувача, не починай: дай питання з варіантами й рекомендацією й зупинись.

## 3. Робочий цикл зміни

1. **Код і тест разом.** Кожна відмова, блок чи перевірка отримує тест, що падає без неї. Число, яке впливає на
   результат, — у `packages/dental-ct/configs/thresholds.yaml` (стан `pending`, джерело або `verify`, стартове
   значення закріплене в `packages/dental-ct/src/dentalct/params.py`); причина «не оцінено» — у
   `packages/dental-ct/configs/reasons.yaml`, потім `packages/dental-ct/tools/schemas/make_schemas.py`.
2. **Статичні правила — після будь-якої зміни коду,** навіть якщо файл не твій:
   ```bash
   export AUDIT_DIR=<робоча тека сесії>            # там замок pytest.lock
   bash skills/dental-os-stage-gate/scripts/files.sh "$PWD" "$AUDIT_DIR/static.log" \
        tests/test_v0_fixes.py tests/test_numbers_registered.py tests/test_data_transfer_texts.py tests/test_traceability.py
   ```
3. **Зачеплені файли тестів — по одному, під замком** (той самий `files.sh` з назвами файлів). Два pytest одночасно
   не вміщаються в пам'ять.
4. **Перед комітом — увесь набір і тести репозиторію,** у фоні, з журналом, який продовжується після обриву:
   ```bash
   bash skills/dental-os-stage-gate/scripts/files.sh "$PWD" "$AUDIT_DIR/ct-full.log"
   bash skills/dental-os-stage-gate/scripts/root_tests.sh "$PWD" "$AUDIT_DIR/root.log"
   python3 -I skills/dental-os-stage-gate/scripts/sum_log.py "$AUDIT_DIR/ct-full.log"
   ```
   Поки набір іде, дерева не змінюй (ні правок, ні `git stash`, ні перемикання гілок).
5. **Якщо зміна може змінити виходи** — порівняй виходи фантома до і після, в одному середовищі:
   ```bash
   bash skills/dental-os-ct-module/scripts/phantom_outputs.sh <дерево до> "$AUDIT_DIR/out_before"
   bash skills/dental-os-ct-module/scripts/phantom_outputs.sh "$PWD" "$AUDIT_DIR/out_after"
   python3 -I skills/dental-os-ct-module/scripts/outputs_compare.py "$AUDIT_DIR/out_before" "$AUDIT_DIR/out_after" --by-key
   ```
   Рефакторинг — жодної різниці. Навмисна зміна — різняться лише очікувані ключі; запиши їх у запис зміни.
   `phantom_outputs.sh` запускає `scripts/ct_fixtures.py` (кроки генератора платформи з кодом названого дерева) і
   каже, якщо зроблено не всі закомічені фікстури; які саме ключі змінились — `scripts/what_changed.py <до> <після>`.
   Змінився контракт чи фікстури платформи — `phantom_outputs.sh "$PWD" <тека> --update`, окремий коміт `case:` і
   тести `packages/dental-case/tests`.
6. **Зміна, що стосується безпеки пацієнта, приватності чи висновків,** іде через гейт: `dental-os-stage-gate`.
7. **Коміт і пуш:**
   ```bash
   git add packages/dental-ct && python3 scripts/guard_private_files.py $(git diff --cached --name-only)
   git commit -q -F <файл з повідомленням>     # префікс ct:, англійською; впав гук кінця файла — git add і ще раз
   # гуків у клоні немає (не було pre-commit install): uv run --no-sync pre-commit run --files $(git diff --cached --name-only)
   git fetch -q origin main && git rebase -q origin/main && git push -q origin main && git log --oneline -1 origin/main
   ```
   Після ребейзу на чужі коміти — ще раз `root_tests.sh`.
8. **Запиши зроблене** — розділ 7.

Команди з прикладом виводу — `references/commands.md`. Рішення з причинами — `references/decisions.md`.

## 4. Правила й заборони

Чинні правила — у файлах; тут вказівники й те, чого там немає.

| Правило | Де записано |
|---|---|
| Приватність, синтетичні назви, архіви поза git, префікси комітів, «не запущено — не пройдено», под лише з дозволу | `CLAUDE.md`; `docs/architecture.md` |
| Знімки клініки не виходять за її межі; на RunPod — лише відкриті набори; у чат — лише агреговані числа | `packages/dental-ct/docs/data-protocol.md`; README пакета |
| Пороги: `pending` вимикає вердикт, вимір лишається; м'якше стартового — лише з валідацією фази 4 | README, «Пороги й статуси»; `packages/dental-ct/configs/thresholds.yaml` |
| Правило 3.6 (змінний прикус), орієнтація, правила віку, якір дат | README, однойменні розділи; `references/decisions.md` |
| Нотатки: спершу прочитати чинну версію; про збій запису сказати одразу | `claude/index.md`, «Правила для нотаток» |

Чого у файлах немає:
- **Не обирай за лікаря.** Клінічний вибір, поріг, норма — питання з варіантами (а)/(б)/(в), наслідком кожного й
  рекомендацією. Коротке «так» затверджує лише те, на що в ньому є відповідь.
- **Продуктовий под не запускати:** немає списку S-INT, фаза 4 не затверджена, запис про дозвіл набору не заповнено.
  Чи це ще так — `state.sh` і README, «Стан».
- **Тест текстів пакета не послаблюй.** `packages/dental-ct/tests/test_data_transfer_texts.py` читає кожен текст
  пакета. Якщо новий документ його не проходить — виправ текст або не клади документ у пакет; виняток у тесті —
  рішення користувача.
- **Таблиці плану змінюй у `packages/dental-ct/docs/ct-analysis/build/`,** а не в CSV; план ризиків — лише окремим
  кроком.
- **Скрипт від користувача, якого в чаті немає** (напр. `export_check.py`), не вигадуй: попроси файл або вивід.

## 5. Пастки цього модуля

| Симптом | Причина | Що робити |
|---|---|---|
| pytest зник без підсумку, «Killed» | 8 ГБ пам'яті; один файл тестів бере до 4,6 ГБ | один pytest за раз: `files.sh` (замок, `MALLOC_ARENA_MAX=2`) |
| Фонова задача зупинилась посеред набору | ліміт фону 2 години, також коли вона лише чекає замка | той самий `files.sh` з тим самим журналом: пройдені файли не повторюються |
| «No space left», тести падають миттєво | тимчасові теки pytest; самоперевірка сухого прогону — 4,6 ГБ за раз | `df -h /`; видали власні тимчасові теки; `--basetemp` у теку, яку чистиш |
| pytest не друкує підсумку | `-q` двічі: `addopts` пакета вже має `-q` | завжди `-o addopts=` |
| Тест проходить, а зміни «не видно» | імпортується інше дерево (editable-інсталяція) | `PYTHONPATH=<дерево>/packages/dental-ct/src DENTALCT_CONFIG=<дерево>/packages/dental-ct/configs`; перевір `dentalct.__file__` |
| `test_predict_slabs.py` skipped, `test_nnunet_smoke.py` rc=5 | у venv немає torch; повільний тест відібрано `-m "not slow"` | це не падіння; з torch — `torch_pytest.sh` (stage-gate); у звіті «не запускалось», якщо torch немає |
| Фікстури платформи «змінились» без зміни коду | числа злиття залежать від середовища (4-й знак) | порівнюй «до» і «після» в одному середовищі, не із закоміченими |
| `test_data_transfer_texts.py` падає після нового документа | формулювання про дані клініки; тест читає кожен текст пакета | розділ 4; `packages/dental-ct/docs/history/README.md`, «Чого тут немає» |
| `test_v0_fixes.py` падає на новому рядку | число в порівнянні чи коді аналізу поза реєстром | реєстр порогів або `# numeric: <правдива причина>` |
| `test_traceability.py` падає | у тесті названо новий ID вимоги чи небезпеки | `python packages/dental-ct/scripts/traceability.py` (без `--check` переписує CSV) |
| Хеш із нотатки чи запису не знаходиться | історію `main` переписано 13.11.2026; або клон мілкий | `docs/history-rewrite-map.txt`; `git fetch --unshallow` |
| Пуш відхилено | інші чати пушать у `main` | `git fetch`, `git rebase origin/main`, тести репозиторію ще раз |

## 6. Де лежить стан

| Що | Де |
|---|---|
| Версія, останні коміти, записи гейтів, службові гілки, чи є torch | `bash skills/dental-os-ct-module/scripts/state.sh` |
| Що зроблено й що далі | `packages/dental-ct/README.md`, розділ «Стан» |
| Етапи аудиту: огляд, мутанти, прогони, «Відкрите після етапу» | `packages/dental-ct/docs/reviews/*.md`, докази — `packages/dental-ct/docs/reviews/evidence/` |
| Специфікація фаз 0–4, її стан і відкриті питання OQ | `packages/dental-ct/docs/ct-analysis/README.md` і документи фаз |
| Рішення лікаря Л-1…Л-8 | нотатка Проєкту `claude/audit-dental-ct-2026-11-17-part3.md`, розділ 9 |
| Що було в чаті розробки: рішення, відповіді, завдання рецензентам | `packages/dental-ct/docs/history/` |
| Коротко для нового чату | нотатки Проєкту `claude/ct-segmentation.md`, `claude/ct-analysis.md`; рядок у `claude/index.md` |
| Карта файлів, словник, рішення | `references/file-map.md`, `references/glossary.md`, `references/decisions.md` |

## 7. Як завершувати роботу

1. `git status` чистий; `git log --oneline -1 origin/main` показує твій коміт.
2. Розділ «Стан» README каже те саме, що зроблено: команди, числа, «не запускалось» там, де не запускалось.
3. Нотатка `claude/ct-segmentation.md`: прочитай чинну версію з Проєкту, зміни потрібні рядки, запиши назад тим
   самим шляхом, перечитай. Нотатка коротка: стан, що чекає користувача, як продовжити.
4. Рядок про неї в `claude/index.md` — так само через чинну версію.
5. Відповідь користувачу: що змінилось → перевірки (команда й число) → чого не зроблено й чому → питання.
