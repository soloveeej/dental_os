---
name: dental-os-ct-module
description: Вмикай, коли я пишу «продовжуй модуль КПКТ», «роби далі dental-ct», «кт», «аналіз КПКТ», надсилаю відповіді на питання модуля чи рішення Л-1…Л-8 або прошу щось змінити, перевірити чи пояснити в packages/dental-ct.
---

# Робота з модулем КПКТ (`packages/dental-ct`, імпорт `dentalct`)

Модуль сегментує й аналізує КПКТ для ортодонтичної клініки: знеособлення, передбачення, аналіз, злиття зі сканом,
звіт, файли для планувальника. Чи навчена модель і чи можна користуватись виходами, каже README пакета («Стан»).

Цей файл каже, **як працювати**. Що зроблено й що відкрито, кажуть файли стану (розділ 6) і `state.sh`.

Домовленості цього файла:
- Команди — з кореня клону `dental_os`. Скрипти й довідники скіла лежать у репозиторії, `skills/dental-os-ct-module/`:
  чинна та копія, що в `main` (як звірити з підключеним скілом — `references/new-chat.md`, розд. 4). Інші скіли
  `dental-os-*`, названі тут, лежать там само: не підключено — читай `skills/<назва>/SKILL.md` у клоні.
- «Робоча тека сесії» — тимчасова тека поза клоном, яку дає сесія; `AUDIT_DIR` — її підтека для журналів цієї
  роботи (абсолютний шлях; сесія без стану оболонки — `references/new-chat.md`, розд. 5). Скрипти беруть Python із
  `.venv` клону, код — з дерева, названого першим аргументом, а замок у них один на клон: `.venv/pytest.lock`.

## 1. Коли вмикати й коли ні

Вмикай для будь-якої роботи з `packages/dental-ct`: код, тести, пороги, звіт, злиття, знеособлення, скрипт пода,
документи фаз 0–4 (`packages/dental-ct/docs/ct-analysis/`), відповіді лікаря, нотатка `claude/ct-segmentation.md`.

Не вмикай:
- для інших пакетів — у кожного свої правила й файли стану (`CLAUDE.md`, п. 1);
- щоб провести зміну через гейт (гілка WIP, мутанти, огляд, посадка) — `dental-os-stage-gate`;
- для знахідок аудиту списком — `dental-os-audit-fix`;
- для пода dental-seg — `dental-os-pod-run`; чи можна запускати под dental-ct — розд. 4, його кроки — README
  пакета, «Тренування на RunPod»;
- для огляду окремим агентом — `dental-os-independent-review`;
- щоб урятувати кеш сесії чи передати чат — `dental-os-handover`.

## 2. Перші дії в новому чаті

1. **Клон із правом запису.** Спершу — чи не лишилось у клоні роботи попередньої сесії:
   ```bash
   git -C /home/claude/dental_os rev-parse --show-toplevel       # клону немає — `references/new-chat.md`, розд. 1
   git status --short; git log --oneline --branches --not --remotes; git worktree list
   ```
   Перші два переліки порожні й дерево одне — тоді:
   ```bash
   git switch -q main && git fetch -q origin main && git merge -q --ff-only origin/main
   git push --dry-run origin main                                # чи є право запису
   diff -rq -x __pycache__ <тека підключеного скіла> skills/dental-os-ct-module   # різняться — `references/new-chat.md`, розд. 4
   ```
   Інакше, або коли права немає, — нічого не зливай, не перемикай і зупинись: `references/new-chat.md`, розд. 1.
2. **Правила:** кореневі `CLAUDE.md` і `docs/architecture.md`; «Правила для нотаток» у нотатці Проєкту
   `claude/index.md` (інструмент `Projects`: `project_read`, `path: claude/index.md`).
3. **Стан:** нотатка `claude/ct-segmentation.md` (`project_read`), потім
   ```bash
   bash skills/dental-os-ct-module/scripts/state.sh
   ```
   і те, на що він вказує: розділ «Стан» у `packages/dental-ct/README.md`, розділи «Відкрите після етапу» в
   `packages/dental-ct/docs/reviews/*.md`. Інструмента `Projects` немає або `state.sh` показав службову гілку
   етапу, якого README не називає посадженим, — `references/new-chat.md`, розд. 2 і 3.
4. **Середовище й конфігурація:**
   ```bash
   uv sync --all-packages
   uv run --no-sync pre-commit install     # раз на клон (`CLAUDE.md`, п. 9)
   uv run --no-sync dentalct check-config
   ```
   Статичні правила (розд. 3, крок 2; близько 5 хв) запусти перед першою зміною коду: вони кажуть, чи зелене
   дерево. Повний набір на машині з 8 ГБ іде близько 45 хв: він — перед комітом, у фоні.
5. **Одне повідомлення користувачу:** що змінилось у пакеті після коміту, який називає нотатка
   (`git log --oneline <той коміт>..origin/main -- packages/dental-ct`); які питання чекають на нього (Л-…,
   питання етапів); що можна робити без його рішень.
6. **Далі — у тому самому ході.** У повідомленні названо роботу або є рішення — виконуй (розд. 3; рішення лікаря —
   спершу `references/new-chat.md`, розд. 6). Лише «продовжуй» — нічого нового не починай і нічого не відновлюй:
   наступні кроки й хто їх вирішує називає README («Стан», «Ще за аудитом»); дай питання з варіантами й
   рекомендацією й зупинись.

## 3. Робочий цикл зміни

1. **Код і тест разом.** Кожна відмова, блок чи перевірка отримує тест, що падає без неї. Число, яке впливає на
   результат, — у `packages/dental-ct/configs/thresholds.yaml` (стан `pending`, джерело або `verify`, стартове
   значення закріплене в `packages/dental-ct/src/dentalct/params.py`); причина «не оцінено» — у
   `packages/dental-ct/configs/reasons.yaml` і `packages/dental-ct/tools/schemas/reasons.py` (тест тримає їх
   однаковими), потім схеми наново — за `packages/dental-ct/tools/schemas/README.md`.
2. **Статичні правила — після будь-якої зміни коду,** навіть якщо файл не твій:
   ```bash
   export AUDIT_DIR=<робоча тека сесії>/ct && mkdir -p "$AUDIT_DIR"
   bash skills/dental-os-stage-gate/scripts/files.sh "$PWD" "$AUDIT_DIR/static-1.log" \
        tests/test_v0_fixes.py tests/test_numbers_registered.py tests/test_data_transfer_texts.py tests/test_traceability.py
   ```
   Журнал належить одному станові дерева й одним налаштуванням: після кожної зміни бери нову назву
   (`static-2.log` …). Той самий журнал на зміненому дереві скрипт не продовжить (код 3); на незміненому —
   продовжить обірваний прогін.
3. **Зачеплені файли тестів — по одному, під замком:** той самий `files.sh` з назвами файлів, у новий журнал
   (`part-1.log`). Два pytest одночасно не вміщаються в пам'ять.
4. **Перед комітом — увесь набір і тести репозиторію,** у фоні, з журналом, який продовжується після обриву:
   ```bash
   bash skills/dental-os-stage-gate/scripts/files.sh "$PWD" "$AUDIT_DIR/ct-full-1.log"
   bash skills/dental-os-stage-gate/scripts/root_tests.sh "$PWD" "$AUDIT_DIR/root-1.log"
   python3 -I skills/dental-os-stage-gate/scripts/sum_log.py "$AUDIT_DIR/ct-full-1.log" "$AUDIT_DIR/root-1.log"
   ```
   Поки набір іде, дерева не змінюй (ні правок, ні `git stash`, ні перемикання гілок): скрипт це помітить і
   зупиниться. Коди: 0 — пройшло, 1 — файл упав, 2 — хибний виклик, 3 — інший стан дерева чи інші налаштування;
   `sum_log.py`: 2 — журнал не закінчено.
5. **Якщо зміна може змінити виходи** — порівняй JSON-виходи фантома (аналіз, планувальник, злиття; звіт і малюнки
   тут не порівнюються) до і після, в одному середовищі:
   ```bash
   bash skills/dental-os-ct-module/scripts/phantom_outputs.sh <дерево до> "$AUDIT_DIR/out_before"
   bash skills/dental-os-ct-module/scripts/phantom_outputs.sh "$PWD" "$AUDIT_DIR/out_after"
   python3 -I skills/dental-os-ct-module/scripts/outputs_compare.py "$AUDIT_DIR/out_before" "$AUDIT_DIR/out_after" --by-key
   ```
   `<дерево до>` — дерево базового коміту: `git worktree add --detach ../wt_before origin/main`. Теки виходів — нові.
   Рефакторинг — жодної різниці. Навмисна зміна — різняться лише очікувані ключі; запиши їх у запис зміни.
   `phantom_outputs.sh` запускає `scripts/ct_fixtures.py` (кроки генератора платформи з кодом названого дерева);
   код 3 — скрипт більше не йде за генератором (решта кодів — у його шапці). Які зуби й пари змінились в аналізі —
   `python3 -I skills/dental-os-ct-module/scripts/what_changed.py "$AUDIT_DIR/out_before" "$AUDIT_DIR/out_after"`.
   Змінився контракт чи фікстури платформи — `phantom_outputs.sh "$PWD" <тека> --update`, окремий коміт `case:` і
   тести `packages/dental-case/tests`.
6. **Зміна, що стосується безпеки пацієнта, приватності чи висновків,** іде через гейт: `dental-os-stage-gate`.
7. **Коміт і пуш:**
   ```bash
   git add packages/dental-ct
   git diff --cached --name-only -z | xargs -0 -r python3 scripts/guard_private_files.py || echo "сторож відмовив: не коміть"
   git commit -q -F <файл з повідомленням>     # префікс ct:, англійською; гук виправив файл — git add і ще раз
   git fetch -q origin main && git log --oneline HEAD..origin/main      # що запушили інші чати
   git rebase -q origin/main
   bash skills/dental-os-stage-gate/scripts/root_tests.sh "$PWD" "$AUDIT_DIR/root-2.log"   # якщо ребейз приніс чужі коміти: новий журнал
   git push -q origin main && git fetch -q origin main && git log --oneline -1 origin/main
   ```
   Останній рядок має показати твій коміт. Пуш відхилено — хтось запушив раніше: `fetch`, `rebase`, тести, пуш ще раз.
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
- **Питання лікареві — з варіантами** (саме правило «не вигадуй» — `CLAUDE.md`, п. 6): варіанти (а)/(б)/(в),
  наслідок кожного, рекомендація. Коротке «так» затверджує лише те, на що в ньому є відповідь.
- **Рішення користувача записуй дослівно, з датою:** у записі зміни, яка його виконує
  (`packages/dental-ct/docs/reviews/`, «Що треба було зробити»), у README («Стан») і в нотатці Проєкту. Поріг стає `approved` лише за правилами README
  («Пороги й статуси»).
- **Продуктовий под не запускати,** доки README («Стан»: етап 5 і «Ще за аудитом») називає відкритими його умови
  (P1-09: список S-INT, затвердження фази 4, запис про дозвіл набору в `packages/dental-ct/docs/licences.md`);
  дозвіл на кожен запуск — `CLAUDE.md`, п. 7.
- **Тест текстів пакета не послаблюй.** `packages/dental-ct/tests/test_data_transfer_texts.py` читає кожен текст
  пакета. Якщо новий документ його не проходить — виправ текст або не клади документ у пакет; виняток у тесті —
  рішення користувача.
- **Таблиці плану змінюй у `packages/dental-ct/docs/ct-analysis/build/`,** а не в CSV; план ризиків — лише окремим
  кроком. Таблиці, вхід яких лежить поза репозиторієм (каже `state.sh`, «plan sources»), без рішення користувача
  про цей вхід не чіпай.
- **Скрипт від користувача, якого в чаті немає** (напр. `export_check.py`), не вигадуй: попроси файл або вивід.

## 5. Пастки цього модуля

| Симптом | Причина | Що робити |
|---|---|---|
| pytest зник без підсумку, «Killed» | 8 ГБ пам'яті; один файл тестів бере до 4,6 ГБ | один pytest за раз: `files.sh` (замок, `MALLOC_ARENA_MAX=2`) |
| Фонова задача зупинилась посеред набору | ліміт фону 2 години, також коли вона лише чекає замка | той самий `files.sh` з тим самим журналом: пройдені файли не повторюються |
| «No space left», тести падають миттєво | тимчасові теки pytest (він тримає три останні прогони); самоперевірка сухого прогону — 4,6 ГБ за раз | `df -h /`; інше місце для них — `EXTRA_ENV="TMPDIR=<тека>"` перед `files.sh`; видаляй лише своє |
| pytest не друкує підсумку | `-q` двічі: `addopts` пакета вже має `-q` | завжди `-o addopts=` |
| `files.sh` відмовив: `the log is of another state of the tree` | дерево змінилось після початку журналу, або інші `MARK`, `EXTRA_ENV` чи пакет | нова назва журналу; на незміненому дереві та сама команда продовжує обірваний прогін |
| Тест проходить, а зміни «не видно» | імпортується інше дерево (editable-інсталяція) | `PYTHONPATH=<дерево>/packages/dental-ct/src DENTALCT_CONFIG=<дерево>/packages/dental-ct/configs`; перевір `dentalct.__file__` |
| `test_predict_slabs.py` skipped; `test_nnunet_smoke.py` rc=5 або теж skipped | у venv немає torch; повільний тест відібрано `-m "not slow"` | це не падіння й не прогін: у звіті «не запускалось»; з torch — `references/new-chat.md`, розд. 7 |
| Фікстури платформи «змінились» без зміни коду | числа злиття залежать від середовища (4-й знак) | порівнюй «до» і «після» в одному середовищі, не із закоміченими |
| `test_data_transfer_texts.py` падає після нового документа | формулювання про дані клініки; тест читає кожен текст пакета | розділ 4; `packages/dental-ct/docs/history/README.md`, «Чого тут немає» |
| `test_v0_fixes.py` падає на новому рядку | число в порівнянні чи коді аналізу поза реєстром | реєстр порогів або `# numeric: <правдива причина>` |
| `test_traceability.py` падає | у тесті названо новий ID вимоги чи небезпеки, а таблицю не оновлено | `.venv/bin/python -I packages/dental-ct/scripts/traceability.py` — переписує таблицю; з `--check` лише порівнює |
| Хеш із нотатки чи запису не знаходиться | історію `main` переписано 13.11.2026; або клон мілкий | `docs/history-rewrite-map.txt`; `git fetch --unshallow` |
| Пуш відхилено | інші чати пушать у `main` | `git fetch`, `git rebase origin/main`, тести репозиторію ще раз |

## 6. Де лежить стан

| Що | Де |
|---|---|
| Версія, останні коміти, записи гейтів, службові гілки, чи є torch | `bash skills/dental-os-ct-module/scripts/state.sh` |
| Що зроблено й що далі | `packages/dental-ct/README.md`, розділ «Стан» |
| Етапи аудиту: огляд, мутанти, прогони, «Відкрите після етапу» | `packages/dental-ct/docs/reviews/*.md`, докази — `packages/dental-ct/docs/reviews/evidence/` |
| Специфікація фаз 0–4, її стан і відкриті питання OQ | `packages/dental-ct/docs/ct-analysis/README.md` і документи фаз |
| Рішення лікаря Л-1…Л-8 з варіантами | нотатка Проєкту `claude/audit-dental-ct-2026-11-17-part3.md`, розділ 9; у репозиторії — `packages/dental-ct/docs/history/handover-2026-12-04/07-vidkryti-pytannia.md`, розд. 7.1 (знімок на 04.12) |
| Що було в чаті розробки: рішення, відповіді, завдання рецензентам | `packages/dental-ct/docs/history/` |
| Коротко для нового чату | нотатка Проєкту `claude/ct-segmentation.md` і рядок про неї в `claude/index.md`; `claude/ct-analysis.md` — про фази 0–4, читай, коли робота стосується специфікації |
| Карта файлів, словник, рішення, випадки нового чату | `references/file-map.md`, `references/glossary.md`, `references/decisions.md`, `references/new-chat.md` |

## 7. Як завершувати роботу

1. `git status` чистий; `git log --oneline -1 origin/main` показує твій коміт.
2. Розділ «Стан» README каже те саме, що зроблено: команди, числа, «не запускалось» там, де не запускалось.
3. Нотатка `claude/ct-segmentation.md`: прочитай чинну версію з Проєкту, зміни потрібні рядки, запиши назад тим
   самим шляхом (`project_write`, повний текст), перечитай. Нотатка коротка: стан, коміт `main` після твоєї роботи,
   що чекає користувача, як продовжити.
4. Рядок про неї в `claude/index.md` — так само через чинну версію.
5. Відповідь користувачу: що змінилось → перевірки (команда й число) → чого не зроблено й чому → питання.
