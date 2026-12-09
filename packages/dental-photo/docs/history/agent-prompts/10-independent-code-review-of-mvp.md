# Independent code review of MVP

- Тип агента: `general-purpose`
- Хід чату: 18-18

## Промпт (дослівно)

````text
You are reviewing a Python codebase for a dental photo analysis module (clinician decision support for aligner treatment planning). Code: /home/claude/photo-analysis (src layout, package `photoanalysis`; run tests with `cd /home/claude/photo-analysis && python3 -m pytest -q`). The approved technical specification it implements is at /tmp/claude-0/-home-claude/a0f59cb7-746b-5de9-8053-59a81ec65f34/scratchpad/export4/doc_rev110.md (Ukrainian; sections 4.3–4.5 conventions/parity/QC, 5.1–5.2 landmarks and frontal parameters, 6.1–6.5 calibration, mm rule, Monte Carlo confidence, planner inputs, 8 result schema, 13 privacy). Contracts: api/openapi.yaml, schemas/photo-analysis-result.schema.json; config in config/*.yaml.

Your job: find real defects. Do NOT edit any file in the repository; you may write scratch scripts only under /tmp/claude-0/-home-claude/a0f59cb7-746b-5de9-8053-59a81ec65f34/scratchpad/review/ and run them (run Python with the repo's src on the path, e.g. `cd /home/claude/photo-analysis && python3 your_script.py`).

Scope (in priority order):
1. Clinical geometry and sign conventions in src/photoanalysis/analyzers/smile/frontal.py, core/geometry.py, core/mirror.py: frontal views show the patient's right on the image LEFT; lateral "+" = toward the patient's right; occlusal and commissure cant "+" = patient's right side lower; midline angulation "+" = gingival end toward the patient's right; incisor and gingival display "+" = visible. Check every parameter against its definition in spec 5.2 and config/parameter_catalog.yaml (ratio bases, tolerances, units). Look for sign errors, wrong axes, wrong landmark pairs, broken handling of rolled/mirrored images, degenerate inputs (zero widths, collinear points, missing masks) that crash instead of giving "undetermined".
2. The millimetre rule: mm only through core/units.py px_to_mm with a calibration of the same image, status ok, matching valid_region, and of a kind the catalog allows for that parameter. Look for any path that produces mm (or a planner input in mm) without that. Calibration L1/L1b and the Q5 conditions in src/photoanalysis/calibration/l1.py (spec 6.1).
3. Parity and mirroring through the pipeline (src/photoanalysis/pipeline/run.py, analyzers/parity/fusion.py): doctor-confirmed mirrored photos are flipped at ingest and annotations are in the flipped frame with anatomical names (spec 12.2); evidence-decided ones are flipped later with name swapping. Side-dependent values must be undetermined when parity is undetermined. Look for double flips, missed flips, wrong side for buccal views.
4. Monte Carlo confidence (core/confidence.py, frontal.py `_continuous`/`_categorical`): determinism, the reported value (median), CI, confidence definition P(|err| < tolerance), threshold for undetermined.
5. Planner inputs (src/photoanalysis/planner_bridge/inputs.py) vs spec 6.5 and the reference rules in src/photoanalysis/contracts.py.
6. Privacy/security in src/photoanalysis/storage/local.py, audit/log.py, api/app.py: encryption usage (nonce reuse, AAD), path traversal, role checks on every endpoint, anything personal (complaints text, absolute dates, GPS/EXIF) leaking into results, logs or the audit log, idempotency handling, review/If-Match logic.
7. Test gaps: important behaviours above with no test.

Out of scope: src/photoanalysis/stl/ and src/photoanalysis/evaluation/ (reviewed separately), style nits, docs wording.

For each finding give: file:line, what is wrong, a concrete failure scenario (inputs → wrong output or crash), severity (high = wrong clinical value/sign/mm or privacy leak; medium = crash or wrong status on plausible input; low = robustness), and whether you CONFIRMED it by running code (include the snippet/output) or it is PLAUSIBLE from reading. Prefer confirming. Report only findings you believe are real; say explicitly which areas you checked and found no problem. Keep the report under ~1500 words.
````
