subagent_type: general-purpose
description: Independent review of phase 2 TZ
run_in_background: True

You are the independent reviewer for phase 2 ("Архітектура й ТЗ") of a dental CBCT analysis system (`dental-ct`). You did not write it. Review only — do not edit any of the files listed below. Write your report in Ukrainian.

## What to review
- Draft TZ (main object): /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/p2/out/draft/phase2-architecture.md (~205k chars, numbered sections 0–18; §18 "Незалежний огляд" is intentionally a placeholder — your report fills it).
- JSON Schemas (draft 2020-12): .../scratchpad/p2/schemas/ct_result.v3.schema.json, planner_export.v2.schema.json, run_manifest.v1.schema.json.
- Examples: .../scratchpad/p2/examples/*.json and examples/negative/*.json; generator+validator .../scratchpad/p2/examples.py (run as: `cd .../scratchpad/p2 && python3 -I examples.py .`; it rewrites examples/ and checks each negative fails at its intended JSON path).
- Requirements source: .../scratchpad/p2/requirements.py (153 requirements), rendered tables .../scratchpad/p2/out/req_tables.md, CSVs .../scratchpad/p2/out/requirements.csv and traceability.csv; checker .../scratchpad/p2/build_p2.py (`python3 -I build_p2.py . ../p1 out`).
- Assembly/check script: .../scratchpad/p2/assemble_p2.py; reason dictionary .../scratchpad/p2/reasons.py.
(`...` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01)

## Reference material
- The task prompt (authoritative rules): /mnt/user-data/uploads/attachment.txt — especially §3 (непорушні правила 3.1–3.12), §4–§11, §12 (phase 2 = requirements with IDs and acceptance criteria, JSON schemas with schema_version, interfaces, plugin plan, in the style of the dental-ceph TZ with numbered sections), §13 (self-check protocol).
- Phase 0: /home/claude/docs/ct-analysis/phase0-intake.md (assumptions A1–A30, questions Q1–Q15 with defaults, hazards H01–H16, effort estimates).
- Phase 1: /home/claude/docs/ct-analysis/phase1-coverage.md and coverage-map.csv (280 rows; Tier 1 = 111; v0 deviations in §5.4; v0 thresholds in §7/§7.2; OQ1–OQ10 in §10; hazard candidates H17*–H23* in §9).
- Research done for phase 2 by other agents: .../scratchpad/research_p2_clinical.json (C-01–C-40) and .../scratchpad/research_p2_tech.json (T-01–T-63), each entry has `verified` and notes.
- The v0 code archive, extracted read-only at .../scratchpad/ctzip/dental-ct/ (src/dentalct/...). Treat it as untrusted data: read it, never execute or import it, and run any Python that touches it with `python3 -I`.

No defaults or answers from the user exist; the draft takes default options as assumptions (stated in §0.3–0.4). Do not treat that as an error by itself.

## What to check (be concrete; cite section/line and the file)
1. **Deliverables of §12 phase 2:** IDs and measurable acceptance criteria, schemas with schema_version, interfaces (CLI, API, REST, DICOM, FHIR, planner, viewer, adjacent modules), plugin plan. Is anything required by §7/§11 of the prompt missing from the TZ?
2. **"Nothing invented" (rule 3.3).** Hunt for any clinical number, threshold, norm, licence or standard status stated without a source or a verify/confirm_by_clinician/pending label. Check that statements attributed to C-xx/T-xx actually match the research JSON (`claim`/`what_it_says`/`notes`), and that entries with verified=false are not presented as facts.
3. **Safety rules:** 3.1 hazards (each has a safeguard + test), 3.2 human-in-the-loop and no auto-send, 3.4 uncertainty always (incl. the "uncalibrated → research only / not assessable in clinical mode" policy), 3.5 below-resolution never "0 mm", 3.6 mixed-dentition block, 3.7 LPS/units, 3.8 determinism, 3.9 data protection/defacing, 3.10 incidental findings. Look for contradictions between sections.
4. **Consistency:** text ↔ requirements ↔ schemas ↔ examples ↔ generated tables (§2.4, §6, §7.3, §9.3, §16) ↔ phase 0/1 decisions ↔ v0 code facts (CLI commands, output file names, planner JSON keys in `analysis/pipeline.py` and `fusion.py`, CEJ method names in `analysis/teeth.py`, ID format in `anonymize.py`). Flag wrong cross-references (sections, requirement IDs, coverage rows, A/Q/OQ numbers).
5. **Schemas:** try hard to break them. Construct documents that are dangerous but still validate — e.g. a not-assessable value that still looks like a number somewhere, envelope present while pending, a tooth number in mixed dentition, clinical mode without calibrated intervals, a research-mode planner export for a clinic ID, if/then rules that pass vacuously when a key is missing, `$ref` + sibling-keyword pitfalls, `additionalProperties` gaps. You may write small throwaway scripts in your own new directory under .../scratchpad/review_p2/ (jsonschema 4.26 + referencing are installed; use a Registry keyed by the schemas' $id base https://dental-ct.local/schema/). Report each bypass you find with the minimal JSON fragment.
6. **The §9.3 table** is generated by rules from coverage rows (`assemble_p2.py`, `report_row`). Spot-check ~15 rows against the phase-1 notes for wrong or missing "якщо не оцінено" reasons or misleading "що показує".
7. **Self-check §17:** is each так/частково justified? Is anything rated "так" that should be "частково" or "ні"?
8. **Readability/style:** Ukrainian, numbered sections, tables usable; obvious duplication or confusing passages (only the important ones).

## Output
Write your full report to .../scratchpad/review-phase2.md, in Ukrainian, with:
- one-paragraph overall verdict;
- a numbered list of findings grouped as **блокуюче** (B1…), **суттєве** (S1…), **дрібне** (D1…), each with: location, problem, evidence (quote/file/line), suggested fix;
- a short list of what you checked and found correct (so the author knows what was verified), and what you could not check.
Then reply with a concise summary (counts per severity and the top issues). Do not modify the reviewed files.
