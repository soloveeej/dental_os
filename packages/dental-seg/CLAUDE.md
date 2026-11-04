# dental-seg — working rules for Claude

1. **Start by reading `docs/STATUS.md`** (current phase, open questions, next step). End every session by updating it. Resume from files, not from memory.
2. The brief is the master prompt v1.2: `docs/brief/dental-seg-prompt-v1.2.md` (copy of the project doc `claude/dental-seg-prompt.md`). Work strictly in its phases; never start the next phase without the user's approval of the gate; never let a later phase change an earlier interface without an entry in `docs/decisions.md`.
3. Safety-relevant defaults are never assumed: the side-to-quadrant table (`docs/conventions.md` §3; verified by the user after CONV-02 passed, G-26 — never changed without a new CONV-02 run), label codes (`src/dentalseg/schemas/label_codes.csv`), licence roles (`docs/licenses.md`, D-17).
4. Never invent clinical thresholds, dataset facts or licence terms; mark unknowns `verify`/`open` and ask.
5. Report after every phase in the §11 format; run the §12 checklist at gates, failed checks first; show commands and outputs; a check not run is "not run", never "passed".
6. Requirements, edge cases and risks are data in `docs/phase0/tools/*.py`; regenerate with `python3 -I docs/phase0/tools/build_docs.py` (it must print "all checks passed").
7. Privacy: no raw filenames, card numbers, dates or patient identifiers in logs, reports, previews, archives or model metadata; `ids.csv` and `scans_private.csv` never leave the clinic Mac. Clinic scans stay on the clinic Mac (pre-labelling and test evaluation on CPU) and go to no pod and into no weights, research weights included, until the lawyer confirms (G-06); pods get open datasets only.
8. Licences: non-commercial sources train only separate research weights; every training run writes its dataset manifest into `model_meta.licence_note`.
9. Evaluation: identical scan lists for candidate and baseline, splits by patient, leakage assertion before every job, `compare.md` with per-scan deltas.
10. Keep `KNOWN_ISSUES.md` current. Prefer a smaller verified step over a larger unverified one.
11. Every pod run is approved by the user with an hours estimate (G-01). The official 3DTeethSeg'22 code has no licence: read it, never copy it into the repository.
12. Commands: tests `python3 -m pytest -q -p no:cacheprovider tests` (all must pass; `-m "not slow"` skips the tiny training run); schema self-test `python3 -m dentalseg.validate --self-test tests/data/schema`; requirement docs `python3 -I docs/phase0/tools/build_docs.py`; schemas `python3 -I docs/phase0/tools/build_schema.py`; CLI reference `docs/cli.md`; Phase 1 gate on a pod `scripts/runpod_phase1_gate.sh` (`docs/runpod_phase1_gate.md`).
