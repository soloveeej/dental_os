# Підготовлений перенос двох скілів КПКТ у `.claude/skills/` — не застосовано

Знімок на 10.12.2026, `main` @ `8766beb`; правду кажуть файли.

Крок 4 запиту від 10.12 велить перенести скіли чату зі `skills/` у `.claude/skills/<префікс>-<назва>/`. Для двох
скілів модуля КПКТ цей чат переносу не зробив. Їх тримає `tests/test_ct_skills.py`: шлях `skills/<назва>`, назва
`dental-os-<тема>`, рядок у кореневому `README.md`. Той самий запит забороняє змінювати `tests/` і `README.md`.
Без зміни тесту після переносу падають 11 із 12 його тестів; коли перенос оновлює й рядки кореневого `README.md`,
падає і дванадцятий (`trial-log.txt`, другий прогін).

Тут лежить готовий перенос — для зведеного кроку або на слово користувача.

| Файл | Що це |
|---|---|
| `prepared-skill-move.sh` | скрипт переносу: два `git mv`, заміна назв і шляхів, зміна тесту; нічого не комітить |
| `tests-test_ct_skills.py.diff` | зміна `tests/test_ct_skills.py`, яку застосовує скрипт |
| `trial-log.txt` | проба скрипта на окремому дереві `main` @ `8766beb`: стан дерева, тести скілів, перевірка назв |

## Що робить скрипт

1. `git mv skills/dental-os-ct-module .claude/skills/ct-module` і
   `git mv skills/dental-os-stage-gate .claude/skills/ct-stage-gate`.
2. Замінює `skills/dental-os-ct-module` на `.claude/skills/ct-module`, `skills/dental-os-stage-gate` на
   `.claude/skills/ct-stage-gate`, а назви `dental-os-ct-module` і `dental-os-stage-gate` — на `ct-module` і
   `ct-stage-gate`. Де: файли обох скілів (рядок `name:` теж), рядки про dental-ct у
   `skills/dental-os-independent-review/SKILL.md` і `references/recheck-templates.md`, `packages/dental-ct/README.md`,
   `packages/dental-ct/docs/history/README.md`, таблиця скілів у кореневому `README.md`.
3. Застосовує `tests-test_ct_skills.py.diff`: скіли читаються з `.claude/skills/`, назва має бути `ct-<тема>`, рядок
   README шукається за новим шляхом; правило назви `dental-os-<тема>`, позичене в `tests/test_seg_skills.py`, для
   цих двох скілів не діє; додано поломку для нового правила назви.

Проба (`trial-log.txt`): 22 перейменування і 6 змінених файлів; `tests/test_ct_skills.py`,
`tests/test_seg_skills.py`, `tests/test_photo_skills.py` і `tests/test_guard_private_files.py` разом — 107 passed;
старих назв у переписаних файлах не лишилось; `SKILL.md` — 199 і 172 рядки. Увесь набір `tests` і тести пакета на
пробному дереві не запускались.

## Що лишається зробити руками

1. `packages/dental-ct/docs/history/README.md`, речення «їхні вихідники — `skills/` у корені репозиторію»: два скіли
   модуля — у `.claude/skills/`, два спільні — у `skills/`.
2. `.claude/skills/ct-module/SKILL.md` (перший розділ і перші дії) та `.claude/skills/ct-stage-gate/SKILL.md`
   (перший розділ), а також `references/new-chat.md`, розд. 4: слова про «підключений скіл» і його звірку з копією
   в `main`. Скіл із `.claude/skills/` сесія з підключеним репозиторієм читає прямо з клону, тож звіряти треба
   лише тоді, коли в акаунті ще підключено файл `.skill` під старою назвою.
3. `docs/architecture.md`, розділ «Skills»: місце й назви скілів модулів (готові рядки — `report-2026-12-10.md`
   цієї теки, розділ 5).
4. `tests/test_seg_skills.py`, `REPO_ROOTS`: додати `".claude"`. Без цього шляхи `.claude/skills/…`, названі в
   `SKILL.md`, ніхто не перевіряє на існування (правило читає лише шляхи, що починаються з теки зі списку).
5. `skills/dental-os-handover/scripts/skill_lint.py` вимагає префікс `dental-os-` і на нові назви дає зауваження.
6. Файли `.skill`, зібрані 10.12 під старими назвами, після переносу стають другою копією скілів — якщо їх
   підключено в акаунті, їх треба відключити або зібрати заново.

Журнали й записи попередніх прогонів (`packages/dental-ct/docs/history/session-2026-12-09/`) скрипт не чіпає: старі
назви в них — це те, що було запущено.
