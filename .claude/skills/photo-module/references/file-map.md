# Карта файлів модуля фото

> Знімок на 10.12.2026, `main` @ `d76f6c0`; правду кажуть файли (`git ls-files packages/dental-photo | head -80`).

## У репозиторії `soloveeej/dental_os`

| Шлях | Що там |
| --- | --- |
| `CLAUDE.md`, `docs/architecture.md` | правила роботи й архітектура всього репозиторію — читати першими |
| `packages/dental-photo/README.md` | розділ «Стан» — файл стану модуля; швидкий старт; структура |
| `…/pyproject.toml` | версія пакета, залежності, `addopts` тестів |
| `…/src/photoanalysis/` | код: `core`, `ingest`, `analyzers` (зокрема `parity`), `calibration` (`l1.py`), `norms`, `planner_bridge`, `report`, `pipeline` (`run.py` — `SCHEMA_VERSION`), `api`, `storage`, `audit`, `stl`, `evaluation` (`leakage.py`), `deid.py` |
| `…/config/` | види, правила QC, коди попереджень, каталог параметрів, норми (`norms/`), тексти uk/en, коди міток dental-seg |
| `…/schemas/` | схема результату, приклади (генерує код), схема споживача |
| `…/api/openapi.yaml` | контракт API з ролями (`x-roles`) |
| `…/evaluation/gates.yaml` | ворота прийняття |
| `…/tests/` | `unit`, `contract`, `integration`, `api`, `stl`, `evaluation`; `mutations/catalog.py` і `run.py` — навмисні поломки |
| `…/scripts/` | `make_examples.py`, `make_consumer_schema.py`, `make_sbom.py` |
| `…/requirements/`, `…/docker/` | lock-файл з хешами, SBOM, образ |
| `…/docs/adr/` | рішення в коді, по одному на файл |
| `…/docs/knowledge-base.md` | рішення з причинами, дані клініки, ліцензії, право, версії |
| `…/docs/open-questions.md` | що відкрито й хто вирішує |
| `…/docs/lessons.md` | уроки й пастки |
| `…/docs/history/` | бриф, відповіді лікаря, усі його повідомлення, тексти з чату, завдання агентам |
| `…/docs/evidence/` | журнали прогонів, виходи перепису архіву, опис кешу сесії |
| `…/docs/spec/` | знімок специфікації (живий документ — Claude Doc) |
| `…/docs/data-protocol.md`, `stl-export.md`, `stl-geometry.md`, `licenses.md`, `annotation-guide/` | протокол даних, експорт сканів, геометрія скану, ліцензії, інструкція анотатора |
| `…/tools/archive_census/` | скрипти перепису архіву клініки й тести до них (поза пакетом `photoanalysis`) |
| `packages/dental-case/tests/data/modules/dental-photo/` | копії прикладу й прогонів фото для платформи; їхні sha256 — у `packages/dental-case/tests/data/modules/fixtures.json` |
| `tests/test_anchor_contract.py`, `tests/test_seg_photo_contract.py`, `tests/test_case_contracts.py` | контракти фото з рештою репозиторію |
| `scripts/guard_private_files.py` | сторож приватності |
| `.claude/skills/photo-*/` | скіли модуля фото |
| `skills/dental-os-*/` | спільні скіли й ті скіли інших модулів, яких ще не перенесено |
| `.claude/skills/<тема>-*/` | перенесені скіли інших модулів (`tmj-module`, `ceph-module`) |

## У Проєкті claude.ai «Dental diagnostic and treatment planning OS»

| Нотатка | Що там |
| --- | --- |
| `claude/index.md` | покажчик нотаток, «Правила для нотаток», «Відкриті рішення користувача», «Що лежить поза репозиторієм і проєктом» |
| `claude/photo-analysis.md` | короткий покажчик модуля фото: де стан, головні рішення, що чекає, як продовжити |
| `claude/audit-photo-analysis-2026-11-17.md`, `claude/audit-photo-analysis-code-2026-11-17.md` | звіти аудиту 17.11 (документи й код) |
| `claude/dental-os-repo.md` | хроніка репозиторію по всіх модулях |
| `claude/patient-avatar*.md` | платформа; там запити до модуля фото |

## Поза репозиторієм і Проєктом

| Де | Що |
| --- | --- |
| Claude Doc «Модуль аналізу стоматологічних фото — технічна специфікація» | жива специфікація; посилання — в `claude/photo-analysis.md` |
| Комп'ютер клініки, теки `_Q4_перевірка_архіву` і `_Q4_перевірка_карток` | списки з назвами тек і карток, кеші підрахунку, скани для тесту — ніколи не копіюються |
