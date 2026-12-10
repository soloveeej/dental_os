# Робочі файли підняття 10.12.2026

Чим складено цю теку `docs/handoff/dental-photo/` і чим її перевірено. Це запис роботи чату «фото» від 10.12.2026,
а не інструменти модуля: програми читають кеш сесії того чату, якого поза нею немає.

| Файл | Що це |
|---|---|
| `tools/make_manifest.py`, `tools/manifest_template.md`, `tools/outside.tsv` | як складено `MANIFEST.md`: стан кожного файла пакета знайдено за вмістом, а не вписано рукою |
| `tools/make_cache_list.py` | як складено `cache-outside-git-2026-12-10.tsv` |
| `tools/move_photo_skills.sh` | перенесення трьох скілів модуля в `.claude/skills/photo-*`; **не застосоване** — див. нижче |
| `logs/` | команди перевірок і їхній вивід; порівняння файлів пакета з `main` |

## Перенесення скілів: що готово і чому не зроблено

Запит від 10.12 велить перенести скіли чату зі `skills/` у `.claude/skills/<префікс>-<назва>/`. Три скіли модуля фото
тримає кореневий тест `tests/test_photo_skills.py` — їхнє місце, назву `dental-os-<тема>` і рядки в кореневому
`README.md`. Після самого `git mv` падають 22 його тести з 23. Той самий запит забороняє чатові змінювати `tests/` і
`README.md`, тож чат скілів не переносив і спитав користувача.

`tools/move_photo_skills.sh` робить перенесення цілим, разом із тестом і рядками README:

1. `git mv`: `skills/dental-os-photo` → `.claude/skills/photo-module`, `skills/dental-os-photo-spec` →
   `.claude/skills/photo-spec`, `skills/dental-os-clinic-archive` → `.claude/skills/photo-clinic-archive`.
2. Нові назви й шляхи в живих файлах: у самих скілах, у `tests/test_photo_skills.py`, у трьох рядках кореневого
   `README.md`, у `skills/dental-os-independent-review/references/other-reviews.md`, у README й уроках пакета, у трьох
   README тек доказів, які називають скрипт скіла.
3. У тесті: тека скілів, форма назви `photo-<тема>`, шлях може починатися з `.claude`.
4. У README доказів пакета — одне речення про те, що записи від 09–10.12 називають скіли по-старому. Самих записів
   скрипт не чіпає.

Скрипт запускають з кореня чистого клону; він нічого не комітить і зупиняється, якщо якесь місце заміни не знайдено
рівно один раз.

Перевірено на пробній копії (`main` @ `bc268aa` з комітом `photo:` цього підняття), 10.12.2026:

| Перевірка | Результат |
|---|---|
| три файли тестів скілів: `tests/test_photo_skills.py`, `tests/test_seg_skills.py`, `tests/test_ct_skills.py` | `54 passed` |
| усі кореневі тести, `pytest tests` | `181 passed` |
| сторож приватності на змінених файлах | код 0 |
| `bash .claude/skills/photo-module/scripts/state.sh` | працює з нового місця |
| `pack_skill.py .claude/skills/photo-module ТЕКА` | збирає `photo-module.skill` |
| старих назв у живих файлах після скрипта | немає; лишаються тільки в записах |

Не запускалось на перенесеному дереві: `breaks_clean_run.sh` і `refresh_photo_fixtures.py` (обидва знаходять корінь
через `git rev-parse --show-toplevel`, від свого місця не залежать) і тести пакета фото (скрипт міняє в пакеті лише
документи).

Чого скрипт не робить — це лишається тому, хто його запустить:

- розділ «Skills» у `docs/architecture.md` (каже, що скіли лежать у `skills/<назва>/` і звуться `dental-os-*`);
- перевірка назв у `skills/dental-os-handover/scripts/skill_lint.py`: на нові назви вона дає зауваження
  «назва не починається з dental-os-»;
- нотатки Проєкту `claude/photo-analysis.md` і `claude/index.md`, які називають скіли по-старому;
- нові файли `.skill` для ручного підключення: надіслані 10.12 зібрано під старими назвами.

Після скрипта: `uv run --no-sync pytest tests`, сторож на змінених файлах, один коміт `root:`.
