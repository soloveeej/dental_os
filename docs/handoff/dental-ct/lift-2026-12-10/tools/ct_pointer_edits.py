#!/usr/bin/env python3
"""Point three documents of packages/dental-ct at docs/handoff/dental-ct/ (what the chat's handoff package and rescue
archive held is in the repository from 10.12.2026).  Every replacement must match exactly once; nothing else changes.

usage: ct_pointer_edits.py <clone>
"""
import pathlib, sys

root = pathlib.Path(sys.argv[1]) / "packages/dental-ct"
EDITS = {
    "README.md": [
        ("09.12 і що не запускалось — `docs/history/README.md`. Як працювати з модулем далі — скіли `dental-os-ct-module` і\n"
         "`dental-os-stage-gate` (`skills/` у корені репозиторію).\n",
         "09.12 і що не запускалось — `docs/history/README.md`. Як працювати з модулем далі — скіли `dental-os-ct-module` і\n"
         "`dental-os-stage-gate` (`skills/` у корені репозиторію). 10.12 решту напрацювань чату піднято поза пакет, у\n"
         "`docs/handoff/dental-ct/` кореня репозиторію: пакет перенесення від 04.12 цілком, файли архіву порятунку, два\n"
         "документи Claude Docs (план від 28.10 і чернетка DPIA); спершу читати його `MANIFEST.md`.\n"),
    ],
    "docs/history/README.md": [
        ("насправді чат почався 30.10 і історія читається цілком |\n",
         "насправді чат почався 30.10 і історія читається цілком. Решта пакета — блоки 00, 01, 04, 06, вісім скілів "
         "від 04.12 і матеріали — з 10.12 лежить поза пакетом репозиторію, у `docs/handoff/dental-ct/` (спершу його "
         "`MANIFEST.md`) |\n"),
        ("Проєкту `claude/index.md`, розділ «Що лежить поза репозиторієм і проєктом».\n",
         "Проєкту `claude/index.md`, розділ «Що лежить поза репозиторієм і проєктом». Решту того архіву розібрано 10.12:\n"
         "що з нього піднято, що вже лежало тут і що лишилось поза git — `docs/handoff/dental-ct/MANIFEST.md` у корені\n"
         "репозиторію, розділ «Архів порятунку».\n"),
        ("або як збіги зі словами переліку. Тест не змінено, тому цих файлів у репозиторії немає; вони в архіві, надісланому\n"
         "користувачу (`claude/index.md`, там само):\n",
         "або як збіги зі словами переліку. Тест не змінено, тому цих файлів немає в теці пакета. З 10.12 вони лежать поза\n"
         "нею, у `docs/handoff/dental-ct/` кореня репозиторію: тест читає лише теку пакета, а що це історичні тексти, а не\n"
         "правило даних, каже `MANIFEST.md` тієї теки (чинне правило — `../data-protocol.md`). Це:\n"),
        ("- два файли збірки таблиць — `../ct-analysis/build/README.md`, «Чого тут немає».\n",
         "- два файли збірки таблиць — `../ct-analysis/build/README.md`, «Чого тут немає».\n\n"
         "Блоки й звіт лежать у самій `docs/handoff/dental-ct/` (звіт — у `05-materialy/reports/`), решта — у її теці\n"
         "`rescue-2026-12-10/held-back-from-repository/`.\n"),
    ],
    "docs/ct-analysis/build/README.md": [
        ("`claude/index.md`, «Що лежить поза репозиторієм і проєктом»). Щоб завершити:",
         "`claude/index.md`, «Що лежить поза репозиторієм і проєктом»), а з 10.12 він лежить і в репозиторії, поза пакетом:\n"
         "`docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-ct-analysis-build/p2/requirements.py`\n"
         "(шлях від кореня репозиторію). Щоб завершити:"),
        ("потрібен, тому його тут теж немає — він у тому ж архіві.\n",
         "потрібен, тому його тут теж немає — він у тому ж архіві й у тій самій теці `docs/handoff/dental-ct/`\n"
         "(`…/docs-ct-analysis-build/p4/_need.md`).\n"),
    ],
}
for rel, pairs in EDITS.items():
    path = root / rel
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, (rel, text.count(old), old[:60])
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print("edited", rel, len(pairs))
