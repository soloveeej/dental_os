"""Fill the run sections of the stage 2-3 record (wt_s2) and the stage 4 record (wt_s3) with the landing tree's runs.
usage: fill_runs23_4.py "<summary of test_audit_17_11_outputs.py on the stage 5 tip>" """
import sys
from pathlib import Path

OUT = sys.argv[1]
E = "`docs/reviews/evidence/2026-11-25-landing-stages2-5/`"
RUNS23 = f"""Етапи 2–5 сідають у `main` одним комітом, тож повні прогони — на дереві посадки: `main` (`b0ef552`) і зміна
пакета етапів 2–5; журнали — {E}.

- Повний набір пакета, кожен файл тестів окремим процесом, `-m "not slow"`: 26 файлів — 879 passed, 3 skipped,
  0 failed (≈32 хв часу тестів на двох ядрах). Пропущені — два тести ядра й сторінки браузерного знеособлювача (без
  `DENTALCT_DCMJS`) і `test_predict_slabs.py` (у venv немає torch; з torch, узятим із системного Python, — 1 passed).
  `test_audit_17_11_outputs.py` разом із тестами, дописаними після цього прогону, — на гілці етапу 5: {OUT}.
- dental-case на тому ж дереві (його контракт 0.2.0 і фікстури dental-ct, перероблені модулем): 9 файлів — 153 passed;
  тести кореня: 4 файли — 61 passed (`test_case_contracts.py` — 14, `test_seg_ct_fusion.py` — 1).
- Повільний `test_nnunet_smoke.py` — у записі етапу 5.
- **Не запускались:** справжні знімки й скани (лише фантоми); тести ядра й сторінки браузерного знеособлювача з Node
  і dcmjs (етапи 2–5 його не змінювали)."""
RUNS4 = f"""Повні прогони — на дереві посадки етапів 2–5 (вони сідають у `main` одним комітом), докладно — у розділі «Прогони»
запису етапів 2–3: повний набір пакета — 26 файлів, 879 passed, 3 skipped, 0 failed; dental-case — 153 passed;
тести кореня — 61 passed; журнали — {E}. Тести цього етапу з дописаними після того прогону
(`test_audit_17_11_outputs.py`, на гілці етапу 5): {OUT}."""
for wt, name, text in (("wt_s2", "2026-11-18-audit-stages2-3.md", RUNS23), ("wt_s3", "2026-11-18-audit-stage4.md", RUNS4)):
    p = Path(f"/home/claude/{wt}/packages/dental-ct/docs/reviews/{name}")
    s = p.read_text(encoding="utf-8")
    assert s.count("<<RUNS>>") == 1, name
    p.write_text(s.replace("<<RUNS>>", text), encoding="utf-8")
    long = [i for i, l in enumerate(text.splitlines(), 1) if len(l) > 120]
    print("ok", name, "long lines:", long)
