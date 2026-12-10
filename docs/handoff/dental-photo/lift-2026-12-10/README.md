# Робочі файли підняття 10.12.2026

Чим складено цю теку `docs/handoff/dental-photo/` і чим її перевірено. Це запис роботи чату «фото» від 10.12.2026,
а не інструменти модуля: програми читають кеш сесії того чату, якого поза нею немає.

| Файл | Що це |
|---|---|
| `tools/make_manifest.py`, `tools/manifest_template.md`, `tools/outside.tsv` | як складено `MANIFEST.md`: стан кожного файла пакета знайдено за вмістом, а не вписано рукою |
| `tools/make_cache_list.py` | як складено `cache-outside-git-2026-12-10.tsv` |
| `tools/move_photo_skills.sh` | перенесення трьох скілів модуля в `.claude/skills/photo-*`; застосоване 10.12, коміт `918b82f` — див. нижче |
| `logs/checks.txt` | команди перевірок цього підняття і їхній вивід, як вони запускались |

## Перенесення скілів: чому спершу не зроблено і як зроблено

Запит від 10.12 велить перенести скіли чату зі `skills/` у `.claude/skills/<префікс>-<назва>/`. Три скіли модуля фото
тримає кореневий тест `tests/test_photo_skills.py` — їхнє місце, назву `dental-os-<тема>` і рядки в кореневому
`README.md`. Після самого `git mv` падають 22 його тести з 23. Той самий запит забороняє чатові змінювати `tests/` і
`README.md`, тож чат скілів спершу не переносив і спитав користувача. О 10:13 користувач відповів «так». Того ж ранку
скрипт запущено в чистому клоні `main` @ `62eecb6`; результат — коміт `918b82f`, документи пакета фото — `025bd41`.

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

Перевірено 10.12.2026 на двох пробних копіях: `main` @ `bc268aa` з комітом `photo:` цього підняття і, тим самим скриптом, `main` @ `dd6cacd` (уже з цією текою). Результат однаковий:

| Перевірка | Результат |
|---|---|
| три файли тестів скілів: `tests/test_photo_skills.py`, `tests/test_seg_skills.py`, `tests/test_ct_skills.py` | `54 passed` |
| усі кореневі тести, `pytest tests` | `181 passed` |
| сторож приватності на змінених файлах | код 0 |
| `bash .claude/skills/photo-module/scripts/state.sh` | працює з нового місця |
| `pack_skill.py .claude/skills/photo-module ТЕКА` | збирає `photo-module.skill` |
| старих назв у живих файлах після скрипта | немає; лишаються тільки в записах |

На пробних копіях не запускались `breaks_clean_run.sh`, `refresh_photo_fixtures.py` і тести пакета фото. Їх запущено
вже у справжньому клоні, після перенесення й до коміту (`main` @ `62eecb6` зі змінами скрипта):

| Перевірка | Результат |
|---|---|
| усі кореневі тести, `uv run --no-sync pytest tests` | `181 passed` |
| тести пакета фото і `photoanalysis check-config` | `609 passed`; `config ok` |
| `skill_lint.py` на трьох перенесених і двох спільних скілах | п'ять рядків «ок» |
| сторож приватності на 31 зміненому файлі | код 0 |
| `bash .claude/skills/photo-module/scripts/breaks_clean_run.sh ТЕКА HEAD X30 2` | базовий `455 passed`; 1 з 1 спіймано; чиста копія прибрана |
| `uv run --no-sync python .claude/skills/photo-module/scripts/refresh_photo_fixtures.py` | `4 fixtures written, 3 changed` — лише `run_id`, `duration_ms`, sha256; файли повернуто |

Після скрипта рукою дописано один рядок у `references/file-map.md` скіла модуля: де лежать скіли інших модулів.

Чого скрипт не робить і що з цим сталося:

- розділ «Skills» у `docs/architecture.md` каже, що скіли лежать у `skills/<назва>/` і звуться `dental-os-*`. Це
  спільний файл; лишається зведеному кроку (готове речення — `report-2026-12-10.md`, розділи 5.3 і 7);
- перевірку назв у `skills/dental-os-handover/scripts/skill_lint.py` того ж ранку виправив чат «ТРГ»: нові назви
  вона приймає;
- нотатку Проєкту `claude/photo-analysis.md` чат оновив сам; `claude/index.md` лишається зведеному кроку;
- нових файлів `.skill` не збирали: надіслані вночі 10.12 мають старі назви, а сесія з підключеним репозиторієм
  бере скіли з `.claude/skills/` сама.
