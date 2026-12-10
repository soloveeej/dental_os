# dental_os

Монорепозиторій Dental diagnostic and treatment planning OS — модулі аналізу діагностичних даних і,
згодом, планувальник переміщень зубів. Особисте некомерційне використання.

| Пакет | Що робить | Стан |
| --- | --- | --- |
| `packages/dental-seg` | сегментація інтраоральних і лабораторних сканів, нумерація FDI, анатомічна анотація (`alignerseg`, `dentalseg`) | фаза 1 закрита, фаза 2 почата (гейт 05.11) — `packages/dental-seg/docs/STATUS.md` |
| `packages/dental-ct` | знеособлення КПКТ, навчання nnU-Net (ToothFairy3), аналіз, злиття зі сканами, звіт українською (`dentalct`) | 0.2.0.dev11: виправлення v0 (етап 5.0, частини 1–2: пороги й статуси, правило 3.6, орієнтація, знеособлення й defacing; спільний якір дат пацієнта; правила віку від 08.11.2026 і відповіді від 09.11, 11.11 та 12.11.2026: вік від лікаря й `migrate` доходять до тек predict, тека predict знає свій том і рядки апарата, запис перевірки правила апарата пише `age-units --write`, знімки з одиницею можуть зупинити правило, профіль апарата може не брати PatientAge без дати народження) — стан у `packages/dental-ct/README.md` |
| `packages/dental-ceph` | аналіз бокової ТРГ: точки → аналізи → норми → невизначеність → JSON (`dentalceph`) | 0.11.0.dev30, етап 2 з 5 (кроки 1–5; аудит 17.11 — `packages/dental-ceph/docs/audit_17_11.md`) — стан у `packages/dental-ceph/README.md` |
| `packages/dental-tmj-mri` | МРТ СНЩС, підтримка рішень, research use only (`tmjmri`) | етапи 0 і 1, етап R частини 1–3 (ADR-0024) — `packages/dental-tmj-mri/docs/plan.md`, `docs/gates/` |
| `packages/dental-photo` | аналіз інтра- й екстраоральних фото, підтримка рішень (`photoanalysis`) | MVP, етап 1, 0.3.0 (аудит 17.11: 0.2.0 — P0-01 і P1; 0.3.0 — дні від якоря пацієнта, читання dental-seg 2.0, журнал доступу з головою); на реальних знімках не запускався; власне середовище, Python ≥ 3.12 — стан у `packages/dental-photo/README.md` |
| `packages/dental-case` | платформа «Цифровий пацієнт» (робоча назва): один документ кейсу над виходами модулів — прийом, адаптери, системи координат, перевірки ідентичності, боку й часу, черга підтверджень, шар перегляду лікаря; research use only (`dentalcase`) | фази 0–2 закриті, фаза 3 зроблена (ворота чекають формативної перевірки з користувачем), фаза 4 триває — `packages/dental-case/docs/STATUS.md` |
| `packages/dental-face` | 3D-скан обличчя: прийом лише геометрії, масштаб без припущень, факти якості, суміщення із зубами й між станами; research use only (`dentalface`) | 0.1.0.dev0 (01.12.2026), перевірено лише на синтетичній голові — `packages/dental-face/README.md` |
| `apps/patient-viewer` | переглядач кейсу: статична сторінка й three.js без мережі, яку віддає `dentalcase serve` на 127.0.0.1 | фаза 3 платформи — `apps/patient-viewer/README.md` |
| `dental-core`, `dental-plan`, `apps/` (решта) | спільне ядро, планувальник, веб-інструменти | заплановано |

Архітектура, напрям залежностей, контракти між пакетами й правила для даних — `docs/architecture.md`.
Правила роботи для Claude — `CLAUDE.md`.

## Швидкий старт

```bash
uv sync --all-packages          # без torch; torch і nnU-Net — лише через extras `train` на поді
uv run pre-commit install       # один раз на клон: блокує дані, ваги й таблиці ідентифікаторів
uv run pytest tests             # перевірки репозиторію
uv run pytest packages/dental-seg/tests -m "not slow"   # без torch тести, що його потребують, пропускаються
uv run pytest packages/dental-ct/tests
uv run pytest packages/dental-ceph
uv run pytest packages/dental-tmj-mri/tests
```

## Дані й ваги

У git — лише код, конфігурації, документація, схеми й дрібні синтетичні фікстури. Скани, КПКТ,
набори даних, результати прогонів і ваги моделей лежать поза репозиторієм (`$DENTAL_OS_DATA`) або в
ігнорованих теках пакетів (`packages/dental-seg/models/*.pt`). Реєстр ваг — `models/registry.yaml`.
Таблиці ідентифікаторів клініки (`ids.csv`, `*_private.csv`) не залишають клінічний Mac.

## Скіли Claude

`skills/` — вихідники скілів `dental-os-*`: як працювати в цьому репозиторії, а не що в ньому зроблено.
Кожен скіл — тека з `SKILL.md` (до 200 рядків), `references/` (довідники зі штампом дати й коміту) і
`scripts/` (перевірені скрипти). Стан модуля в скілі не записується: його кажуть файли стану пакета.

| Скіл | Для чого |
| --- | --- |
| `skills/dental-os-tmj-mri` | робота з модулем МРТ СНЩС (`packages/dental-tmj-mri`) |
| `skills/dental-os-ceph` | робота з модулем аналізу бокової ТРГ (`packages/dental-ceph`) |
| `skills/dental-os-seg` | робота з модулем сегментації сканів (`packages/dental-seg`) |
| `skills/dental-os-ct-module` | робота з модулем КПКТ (`packages/dental-ct`): зміна, перевірки, виходи фантома, стан |
| `skills/dental-os-stage-gate` | етап через гейт: гілка WIP, мутанти автора, незалежний огляд, повторні перевірки, посадка в `main` |
| `skills/dental-os-pod-run` | запуск пода dental-seg: пропозиція з годинами, архів коду, розбір архіву, що повернувся |
| `skills/dental-os-audit-fix` | закриття знахідок незалежного аудиту модуля |
| `.claude/skills/photo-module` | робота з модулем аналізу фото (`packages/dental-photo`): зміна, знахідки аудиту, контракт з платформою |
| `.claude/skills/photo-spec` | правка специфікації модуля фото в Claude Docs |
| `.claude/skills/photo-clinic-archive` | перепис архіву клініки на комп'ютері лікаря: назовні лише числа; список пацієнтів для тесту |
| `skills/dental-os-case` | робота з платформою «Цифровий пацієнт» (`packages/dental-case`, `packages/dental-face`, `apps/patient-viewer`): стан, середовище, прогони тестів, зміна, коміти |
| `skills/dental-os-case-lens` | лінза платформи через її цикл: специфікація, код, тести, поломки, кола огляду, прогони, запис |
| `skills/dental-os-case-breakages` | навмисні поломки платформи: запис, проба в копії робочого дерева, прогін у свіжій копії коміту |
| `skills/dental-os-independent-review` | незалежний огляд змін окремими агентами |
| `skills/dental-os-handover` | передача чату: врятувати кеш сесії й зібрати скіли |

Файл для підключення збирає `python3 skills/dental-os-handover/scripts/pack_skill.py skills/<назва> <тека>`;
сам файл `.skill` — архів, тому в git не кладеться (`docs/architecture.md`, «Data and weights»).
Правила трьох скілів dental-seg (назва й опис, до 200 рядків, без стану, шляхи існують, довідники зі штампом,
скрипти розбираються) тримає `tests/test_seg_skills.py`: він читає скіли, але не запускає їх.
Ті самі правила для трьох скілів модуля фото (і ще два: сім розділів у `SKILL.md`, кожен довідник і скрипт названо
в `SKILL.md`) тримає `tests/test_photo_skills.py`.
Для двох скілів dental-ct правила dental-seg і ці два тримає `tests/test_ct_skills.py`.
Для трьох скілів платформи — `tests/test_case_skills.py`, тими самими правилами.
