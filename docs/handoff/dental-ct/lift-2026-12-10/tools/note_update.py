#!/usr/bin/env python3
"""Add to the Project note claude/ct-segmentation.md where the handoff package and the skills lie (10.12.2026).

usage: note_update.py <note as read> <note to write> <root commit> <ct commit> <main after the push>
Every replacement must match exactly once; the rest of the note is not touched.
"""
import pathlib, sys

src, dst, h_root, h_ct, main = sys.argv[1:6]
text = pathlib.Path(src).read_text(encoding="utf-8")
PAIRS = [
    ("# Сегментація й аналіз КПКТ: стан (26.11.2026; 10.12.2026 — архів чату розробки й скіли, коду не змінено)",
     "# Сегментація й аналіз КПКТ: стан (26.11.2026; 10.12.2026 — архів чату розробки, скіли й пакет перенесення в репозиторії, коду не змінено)"),
    ("розробки `docs/history/`, вихідники таблиць фаз 1–4 `docs/ct-analysis/build/`. Ця нотатка —",
     "розробки `docs/history/`, вихідники таблиць фаз 1–4 `docs/ct-analysis/build/`. Пакет перенесення чату й решта\n"
     "його напрацювань — `docs/handoff/dental-ct/` у корені репозиторію (спершу `MANIFEST.md`). Ця нотатка —"),
    ("- **Поза репозиторієм** — 12 дослівних файлів архіву і 2 файли збірки: тест текстів пакета\n"
     "  (`tests/test_data_transfer_texts.py`, правило даних) їх не пропускає, а тест не змінювався. Вони в архіві\n"
     "  `kt-chat-rescue-2026-12-10-v2.zip` (`claude/index.md`, «Що лежить поза репозиторієм і проєктом»).\n",
     "- **Поза пакетом** — 12 дослівних файлів архіву і 2 файли збірки: тест текстів пакета\n"
     "  (`tests/test_data_transfer_texts.py`, правило даних) їх не пропускає, а тест не змінювався. З 10.12 вони лежать у\n"
     "  репозиторії поза пакетом — `docs/handoff/dental-ct/` (нижче); у теці збірки таблиць фази 2 їх і далі немає.\n"),
    ("  `docs/handoff/<тема>/` (він лежить у репозиторії як запит до чату «мрт») чат «кт» не отримував.\n",
     "  `docs/handoff/<тема>/` (він лежить у репозиторії як запит до чату «мрт») чат «кт» не отримував. Пункт (5)\n"
     "  закрито 10.12 — розділ нижче.\n"
     "\n"
     "## 10.12.2026: результати чату підняті в репозиторій (коду не змінено)\n"
     f"- Запит від 10.12 (`docs/handoff/dental-tmj-mri/request-2026-12-10.md`) чат «кт» отримав і виконав: `root:` `{h_root}`,\n"
     f"  `ct:` `{h_ct}`; `main` після пушу — `{main}`.\n"
     "- **Пакет перенесення й решта напрацювань — `docs/handoff/dental-ct/`** (корінь репозиторію; спершу `MANIFEST.md`):\n"
     "  пакет від 04.12 (33 файли піднято, решта вже лежала в `packages/dental-ct/docs/history/` і `docs/reviews/`), 326\n"
     "  файлів архіву порятунку (`rescue-2026-12-10/`: 12 дослівних текстів і 2 файли збірки, робочі скрипти й завдання\n"
     "  етапів, нотатки порятунку, відповіді асистента за всі ходи), експорти двох документів Claude Docs — план від\n"
     "  28.10 (ревізія 67, застарів) і чернетка DPIA (ревізія 65) — у `claude-docs/`, звіт і робочі файли підняття.\n"
     "  Тест текстів пакета тієї теки не читає: частина її файлів має старі формулювання про дані — це записи, а не\n"
     "  правило (перелік — у `MANIFEST.md`); чинне правило — розділ «Правило даних» вище.\n"
     "- **Скіли модуля лишились у `skills/dental-os-ct-module` і `skills/dental-os-stage-gate`.** У\n"
     "  `.claude/skills/ct-module` і `.claude/skills/ct-stage-gate` їх не перенесено: їх тримає `tests/test_ct_skills.py`,\n"
     "  а запит не дає змінювати `tests/`. Підготовлений і випробуваний перенос —\n"
     "  `docs/handoff/dental-ct/lift-2026-12-10/prepared/`; застосувати — на слово користувача або зведеним кроком.\n"
     "- **Поза git:** сира історія чату (749 файлів, 34 МБ) і проміжні версії файлів репозиторію — в архіві\n"
     "  `kt-chat-rescue-2026-12-10-v2.zip` (вкладення чату «кт»); ходи 60, 67, 69, 74 — лише в самому чаті; sha256 —\n"
     "  `docs/handoff/dental-ct/MANIFEST.md` і `manifest-rescue-archive.tsv`.\n"),
    ("  `dental-os-handover` — передача чату. Стан одним викликом — `bash skills/dental-os-ct-module/scripts/state.sh`.\n",
     "  `dental-os-handover` — передача чату. Стан одним викликом — `bash skills/dental-os-ct-module/scripts/state.sh`.\n"
     "  Пакет перенесення чату — `docs/handoff/dental-ct/MANIFEST.md` (чинне стартове повідомлення — в його кінці).\n"),
]
for old, new in PAIRS:
    assert text.count(old) == 1, (text.count(old), old[:70])
    text = text.replace(old, new)
pathlib.Path(dst).write_text(text, encoding="utf-8")
print("written", dst, len(text), "chars")
