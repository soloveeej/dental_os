# Review stage-1 import code

- Given on 2026-11-01 in the development chat to a `general-purpose` agent; the text below is the prompt as sent.
- Cited by: docs/gates/stage-1.md (first review: 11 problems).
- Recovered on 2026-12-09 from the chat history, which keeps the inputs of tool calls and not their results: the agent's report is not kept.

---

You are reviewing new code in a Python repository at /home/claude/dental-tmj-mri (TMJ MRI decision-support research tool; private; package `tmjmri`, sources in src/, tests in tests/). Do NOT edit any files; report findings only.

Scope: the stage-1 "dataset import" code added today (uncommitted; `git status` / `git diff` show it):
- src/tmjmri/datasets/ (manifest.py, sources.py, labels.py, splits.py, importer.py, card.py, qa.py, imageio.py, manifests/*.yaml)
- src/tmjmri/deid/face.py, src/tmjmri/ingest/convert.py, src/tmjmri/ingest/reformat.py
- src/tmjmri/schemas/dataset_manifest.schema.json, data_card.schema.json
- CLI additions in src/tmjmri/cli.py (dataset subcommands, convert changes)
- tests/test_datasets.py
Design intent is in docs/adr/0009-stage1-data-import.md and docs/gates/stage-1.md; label rules in docs/label-mapping.md.

Hard requirements the code must meet (from the project owner):
1. No patient identifiers (names, IDs, dates/times, source file paths, free text) may reach the shareable output folder <out>/<id>/ or the terminal; raw patient keys and paths may only be in <out>/<id>.private/.
2. Every NIfTI written to the shareable folder must have blank header text fields (dcm2niix puts AcquisitionTime into `descrip`).
3. No volume showing the face may be in the shareable folder: volumes are kept, defaced (zeroed anterior to a cut plane) or excluded per deid/face.py.
4. Splits are by patient: no patient may appear in two splits.
5. An unmapped native label/attribute/mask value must stop the import with nothing left in the output folder (no guessing).
6. Geometry conventions: DICOM LPS everywhere; NIfTI stored as RAS (A_ras = diag(-1,-1,1) A_lps).

What to look for: bugs that break these requirements (e.g., a code path that writes an un-scrubbed NIfTI, a source path or patient key leaking into items.jsonl/labels.jsonl/splits.json/data_card or CLI output, a defacing sign error, a face-risk case wrongly classified as safe, split leakage, partial output left after an exception, wrong LPS/RAS handling, wrong 2D orientation affine, mask/image geometry mismatch), plus other correctness defects and missing tests for risky paths. Prefer concrete evidence: you may write and run small scratch scripts (put them in a new temp dir created with `mktemp -d`, never inside the repo) and run the tests with `cd /home/claude/dental-tmj-mri && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_datasets.py`. Synthetic DICOM helpers are in tests/synthetic_dicom.py; dcm2niix is installed.

Report: a numbered list of findings, most severe first. For each: file:line, what is wrong, a concrete failing scenario (ideally the script/command you ran and its output), and severity (blocker / major / minor). Also list what you checked and found fine, briefly. Keep it under ~900 words.
