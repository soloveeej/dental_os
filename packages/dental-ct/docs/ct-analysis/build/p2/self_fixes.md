# Own fixes to apply after the independent review (found while it ran)

1. s03_04 §4.6: "Перенумерація з КПКТ на скан" → numbering of CBCT teeth is taken from the scan (v0 `renumber_from_scan`).
2. s03_04 §4.6: "Кожен ключ v0 зберігає ім'я й зміст" → name and units kept; content changes only where v0 broke prompt rules (`envelope_mm`, `root_length_mm` → null).
3. s05 §5.2 qa row: "`accepted` ⇒ усі перевірки `ok`" → `ok` or `not_requested`.
4. s03_04 §4.4: LABELMAP SEG is new (2024); older PACS may not read it → BINARY fallback option, decided at 5(g).
5. s03_04 §4.1 deface: (0028,0302) only for DICOM outputs.
6. Rule 3.4 for findings: findings have no calibrated probability field. Rule-based findings → calibrated intervals of their measurements; model-derived detections (F01, F05, F06, S-class presence) → need calibrated probability or not assessable in clinical mode. Consider adding `probability` to the finding schema + clinical rule.
7. Rule 3.6 defence in depth: FDI numbers can hide in free strings (landmark ids, target.site, not_assessed.item_key). Consider forbidding `site` under the block and a test-level check.
