"""Round 5 of the stages 2-3 record, after its mutants (mut2u) and runs.  usage: s2r5_record2.py <package dir>"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "docs/reviews/2026-11-18-audit-stages2-3.md"
s = p.read_text(encoding="utf-8")


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:100], s.count(a))
    s = s.replace(a, b)


rep("""самим журналом; B5 спіймано (`author-mutants-after-recheck-3-B5.jsonl`).

## Прогони""", """самим журналом; B5 спіймано (`author-mutants-after-recheck-3-B5.jsonl`).

**Після четвертої повторної перевірки** — 11 мутантів і контрольний (`author-mutants-after-recheck-4.*`; кожен pytest
під замком окремо): проміжна карта ланцюжка (E1 — без пошуку в записах `earlier`, E2 — без відмови «пізніша
перенумерація», E3 — ланцюжок до карти з нею самою), консоль мешів (F1 — без «записані деінде мають старі номери»),
вцілілі мутанти рецензента на нових тестах (MA1, MA2, MA4 — по одній з трьох тек прибирання мешів, MB2, MN2, MJ3) і
тека відмовленого прогону (D1 — тека до відмов): спіймано всі 11, контрольний пройшов.

## Прогони""")
rep("""  1 passed (`-b`); після доповнення для мутанта B5 — знову 1 passed (`-c`).
""", """  1 passed (`-b`); після доповнення для мутанта B5 — знову 1 passed (`-c`).
- Після четвертої повторної перевірки, на гілці етапів 2–3: нові й змінені тести — 7 passed
  (`tests-after-recheck-4-new.log`); далі файл за файлом (`tests-after-recheck-4.log`):
  `test_audit_17_11_recheck.py` — 27 passed, `test_audit_17_11.py` — 32, `test_fusion.py` — 3, `test_report.py` — 1,
  `test_dentition.py` — 41, `test_age_rules.py` — 80, `test_age_rules_11_11.py` — 32, `test_age_rules_12_11.py` — 7,
  `test_orientation.py` — 25, `test_v0_fixes.py` — 109 passed.
""")
p.write_text(s, encoding="utf-8")
print("ok")
