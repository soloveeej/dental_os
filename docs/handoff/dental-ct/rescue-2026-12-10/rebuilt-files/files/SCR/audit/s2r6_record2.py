"""Round 6 of the stages 2-3 record: its mutants and runs.  usage: s2r6_record2.py <package dir>"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "docs/reviews/2026-11-18-audit-stages2-3.md"
s = p.read_text(encoding="utf-8")


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:100], s.count(a))
    s = s.replace(a, b)


rep("""тека відмовленого прогону (D1 — тека до відмов): спіймано всі 11, контрольний пройшов.
""", """тека відмовленого прогону (D1 — тека до відмов): спіймано всі 11, контрольний пройшов.

**Після п'ятої повторної перевірки** — 3 мутанти рецензента, що вижили, на новому тесті ланцюжка з трьох
перенумерацій і контрольний (`author-mutants-after-recheck-5.*`): ME1, ME2, MF2 — спіймано всі, контрольний пройшов.
""")
rep("""  `test_orientation.py` — 25, `test_v0_fixes.py` — 109 passed.
""", """  `test_orientation.py` — 25, `test_v0_fixes.py` — 109 passed.
- Після п'ятої повторної перевірки (змінено тести, тексти, одне повідомлення й коментар у `cli.py`): новий тест
  ланцюжка з трьох перенумерацій і два сусідні — 3 passed (`tests-after-recheck-5.log`).
""")
p.write_text(s, encoding="utf-8")
print("ok")
