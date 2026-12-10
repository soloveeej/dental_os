"""Fill the run section of the stage 5 record (wt_s5) and point its mutant lines at the evidence folder.
Replace the <<...>> result slots first."""
from pathlib import Path

p = Path("/home/claude/wt_s5/packages/dental-ct/docs/reviews/2026-11-18-audit-stage5.md")
s = p.read_text(encoding="utf-8")
E = "`docs/reviews/evidence/2026-11-18-stage5/`"
FULL5 = "<<FULL5>>"
SLOW5 = "<<SLOW5>>"
SLOW5_OPEN = "<<SLOW5_OPEN>>"
reps = [
    ("Після виправлень — 28 мутантів автора, спіймано 28 (скрипт поза репозиторієм).",
     f"Після виправлень — 28 мутантів автора, спіймано 28 (скрипт і журнал — {E}, `author-mutants.*`)."),
    ("`test_datasets.py`), під спільним замком; 23 мутанти — спіймано 23 (скрипт поза репозиторієм).",
     "`test_datasets.py`), під спільним замком; 23 мутанти — спіймано 23, і вдруге, після перебазування гілки, — 23\n"
     f"(скрипт і журнали — {E}, `author-mutants-2*`)."),
    ("- Повний набір пакета, файл за файлом: *(заповнюється перед комітом)*.\n"
     "- **Не запускались:** повільний тест сухого прогону (`pytest -m slow tests/test_nnunet_smoke.py`: у спільному venv\n"
     "  немає torch і nnU-Net; P2-11 — механізм є, прогін «не запускався»); планування nnU-Net на справжніх даних;\n"
     "  справжній ToothFairy.",
     FULL5 + "\n" + SLOW5 + "\n- **Не запускались:** планування nnU-Net на справжніх даних; справжній ToothFairy."),
    ("- **P2-11:** повільний тест не запускався.", SLOW5_OPEN),
]
for a, b in reps:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
assert "<<" not in s, "a slot is not filled"
p.write_text(s, encoding="utf-8")
print("ok")
