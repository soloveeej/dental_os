# Independent compliance review of stage 0

- Given on 2026-10-30 in the development chat to a `general-purpose` agent; the text below is the prompt as sent.
- Cited by: docs/gates/stage-0.md.
- Recovered on 2026-12-09 from the chat history, which keeps the inputs of tool calls and not their results: the agent's report is not kept.

---

You are an independent reviewer. Do NOT modify any file (read-only review; you may run tests and read code). The repository is at /home/claude/dental-tmj-mri (git, Python package `tmjmri`). Requirements are in two Ukrainian documents inside the repo:
- docs/inputs/prompt-v1.md — the original project prompt (sections 0–15). Section 13 defines stages; section 14 is a self-check list; section 0 has working rules (e.g. section 4 is "clinical truth" and must not be changed without the clinician's approval; every threshold needs a source or a [PARAM] mark; docs/assumptions.md and docs/adr/ must be kept).
- docs/inputs/answers-2026-10-29.md — the clinician's later answers. They REPLACE defaults of the prompt: no customer data, no manual work, external datasets only, personal non-commercial use, multivendor DICOM, stage order (а) disc+reduction → (б) effusion+marrow → (в) bone, plus (в′) CBCT TMJ; they define what stage 0 must contain (ingest + QC on CPU, rules, JSON schemas), list approved amendments to section 4 ("Рішення щодо розбіжностей з джерелами"), a multivendor DICOM table with quality gates, normalization and robustness requirements, clinical_input.json and tmj_flags.json requirements, and the EXACT list of items for docs/assumptions.md.

Task: produce a compliance matrix of the delivered stage 0 against BOTH documents. For every concrete requirement give: requirement (short, with section/answer reference) | status DONE / PARTIAL / MISSING / NOT-APPLICABLE-BY-ANSWERS | evidence (file path and line, or test name) | note. Be concrete and skeptical: check that code actually implements what docs claim. In particular verify:
1. docs/assumptions.md contains exactly the 12 assumption items of the answers (faithful translation).
2. Every approved amendment of the answers is reflected consistently in docs/clinical-definitions.md, src/tmjmri/rules/tmj_rules.yaml, src/tmjmri/schemas/tmj_findings.schema.json and the code (src/tmjmri/assemble.py, src/tmjmri/rules/*.py). List any inconsistency between these four places.
3. The multivendor DICOM table and quality gates of the answers vs src/tmjmri/ingest/* (which rows are implemented, which only documented, which absent — e.g. motion/SNR gate, eminence-in-FOV, 0.55/7 T flag, Enhanced MR handling, laterality, mouth state, normalization, augmentations).
4. clinical_input.json and tmj_flags.json requirements (fields, the four rules for instrument data, 30-day rule, DDwoR subtype).
5. Section 13 requirement "for each stage give goals, deliverables, risks, readiness criteria, effort estimate" vs docs/plan.md (per stage, which of the five are present).
6. Section 14 checklist items: thresholds sourced or [PARAM]; every category has indeterminate/not-assessable; side check; no PHI in code/tests/logs/examples; tests pass and versions pinned (run `cd /home/claude/dental-tmj-mri && python3 -m pytest -q`); limitations block and decision-support marking in reports; no unsupported accuracy claims; section 4 not changed without approval.
7. Anything the prompt or answers ask for that is neither implemented nor explicitly listed as pending/limitation anywhere in the docs (these are the most important findings).

Return: the matrix (markdown table), then a short list "MISSING or PARTIAL and NOT documented as pending" ranked by importance, then "inconsistencies between docs/rules/schema/code". Be concise; no praise; cite file:line.
