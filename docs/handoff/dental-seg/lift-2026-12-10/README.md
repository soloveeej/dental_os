# Робочі файли підняття 10.12.2026

Тут лежить те, чим чат «stl» піднімав свої результати в репозиторій 10.12.2026: програми, що склали `../MANIFEST.md`, порівняння документів Claude Docs із файлами пакета, проба перенесення скілів і журнали прогонів. Це запис. Програми з `tools/`, крім двох названих нижче, читають теку пакета, його zip і кеш сесії, яких у репозиторії немає; шляхи в них — шляхи тієї сесії.

| Файл | Що це |
|---|---|
| `tools/make_manifest.py` | програма, що записала `../MANIFEST.md`: кожен sha256 у ньому порахувала вона |
| `tools/pkg_compare.py` | порівняння 30 файлів пакета з деревом `origin/main` за вмістом (`git hash-object` проти `git ls-tree -r`) |
| `tools/make_cache_list.py` | програма, що записала `../cache-files-2026-12-10.sha256.txt` |
| `tools/compare_claude_docs.py` | порівняння трьох експортів Claude Docs із документами пакета. Читає лише файли репозиторію, тож її можна запустити знову: `python3 -I docs/handoff/dental-seg/lift-2026-12-10/tools/compare_claude_docs.py . > <файл поза репозиторієм>` |
| `logs/claude-docs-compare.txt` | її вивід від 10.12: рядки, що різняться, числа й номери рішень. З нього взято знахідку про G-36 і G-37 (`packages/dental-seg/docs/history/claude-docs/README.md`) |
| `tools/skills_move_trial.sh`, `tools/skills_move_test_edit.py` | **проба** кроку 4 запиту для двох скілів, що належать лише dental-seg: `skills/dental-os-seg` → `.claude/skills/seg-module`, `skills/dental-os-pod-run` → `.claude/skills/seg-pod-run`. Запускається лише в окремому робочому дереві; нічого не комітить і не пушить |
| `logs/skills-move-trial.txt` | вивід проби на `main` @ `8766beb` |
| `logs/package-checks.txt` | тести пакета без torch, `build_docs.py` і самоперевірка схеми перед комітом `seg:` |

## Що показала проба перенесення скілів

Пробу зроблено, щоб назвати ціну кроку 4, а не щоб його виконати: у репозиторії скіли лежать, як лежали.

1. До змін три тести скілів (`tests/test_seg_skills.py`, `tests/test_photo_skills.py`, `tests/test_ct_skills.py`) — 54 passed.
2. Після самого `git mv` із новою назвою в `SKILL.md` — 17 failed, 37 passed. Падає `tests/test_seg_skills.py`: він шукає скіли в `skills/` і вимагає назву `dental-os-<тема>`.
3. Щоб тести пройшли знову (54 passed), проба змінила ще сім файлів:
   - `tests/test_seg_skills.py` — місця, назви й правило назви (вісім фрагментів, `tools/skills_move_test_edit.py`);
   - `README.md` — два рядки таблиці скілів;
   - `packages/dental-seg/docs/STATUS.md` — три шляхи;
   - `skills/dental-os-audit-fix/SKILL.md`, `skills/dental-os-ct-module/SKILL.md`, `skills/dental-os-independent-review/SKILL.md`, `skills/dental-os-stage-gate/SKILL.md` — назви й шляхи двох скілів.
4. `skills/dental-os-handover/scripts/skill_lint.py` на перенесених скілах дає зауваження «назва не починається з dental-os-» і код 1 — те саме, що й на `tmj-module`.
5. Проба не чіпала `docs/architecture.md` (розділ Skills каже `skills/<name>/`), нотатки Проєкту, стартового повідомлення в `../MANIFEST.md` і файлів `.skill`: після справжнього перенесення їх теж треба оновити.

Скіл `dental-os-audit-fix` проба лишила в `skills/`: у ньому розділ і файли чату «ТРГ», тобто він спільний для двох модулів.

## Чого тут немає

Журналу тестів кореня: його вивід — у звіті `../report-2026-12-10.md`. Сирих експортів Claude Docs: ті самі байти лежать після коментаря в кожному файлі `packages/dental-seg/docs/history/claude-docs/`.
