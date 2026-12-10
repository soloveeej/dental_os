"""The stage 1 record (main's version, in the landing tree): its scripts and logs now lie in the evidence folder.
usage: fill_s1_land.py <worktree>"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "packages/dental-ct/docs/reviews/2026-11-18-audit-stage1.md"
s = p.read_text(encoding="utf-8")
E = "`docs/reviews/evidence/2026-11-18-stage1/`"
reps = [
    ("34 мутанти — спіймано 34; 2 контрольні (рівнозначні зміни) — тест проходить. Скрипт і повний перелік — поза\n"
     "репозиторієм (робоча тека сесії); перелік змін:",
     "34 мутанти — спіймано 34; 2 контрольні (рівнозначні зміни) — тест проходить. Скрипт —\n"
     f"{E}, `author-mutants.py` (журналу цього прогону не збережено); перелік змін:"),
    ("з тестами ядра й сторінки спіймано 57, без них (типовий прогін) — 39. Скрипт — поза репозиторієм\n"
     "(робоча тека сесії).",
     "з тестами ядра й сторінки спіймано 57, без них (типовий прогін) — 39. Скрипт і журнал —\n"
     f"{E}, `author-mutants-round2.*` (набори небачених формулювань — `heldout-phrases-*.py`)."),
    ("749 passed, 1 skipped (`test_predict_slabs.py` — немає\n  torch);",
     "749 passed, 1 skipped (`test_predict_slabs.py` — немає\n"
     f"  torch; журнал — {E}, `full-suite.log`);"),
]
for a, b in reps:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
p.write_text(s, encoding="utf-8")
print("ok")
