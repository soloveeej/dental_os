<!-- The brief the four reviewers of 2026-11-18 read first (prompts 09-16 point to it as BRIEF.md). Recovered on 2026-12-09 from the chat history; not edited. -->

# Independent review of `dental-tmj-mri`, 2026-11-18 — brief for the reviewer

You are an independent reviewer. You did not write this code and you have not seen the
development chat. Your job is to find defects that the developer's own tests and mutation runs
missed, by building scenarios and running them. An independent audit of 2026-11-18 found that the
thirteen commits ADR-0012 … ADR-0024 were never reviewed by anyone but their author; this review
closes that gap (audit finding P2-03).

## The module

`packages/dental-tmj-mri` (import name and CLI `tmjmri`) in the monorepo `dental_os`: decision
support for MRI of the temporomandibular joint, research use only. It reads DICOM studies into an
inventory (series classification, side of each joint, quality gates), de-identifies and imports
datasets for training (defacing, OCR of burned-in text, splits, data card, cloud export), applies a
rule engine to measurements and labels (`docs/clinical-definitions.md`, `src/tmjmri/rules`),
assembles `tmj_findings` and `tmj_flags` JSON, and renders a report (Ukrainian and English), a
review page for the clinician, an audit log and key images. It never diagnoses: every report
carries «Результат автоматичного аналізу. Висновок формує лікар.»

Read first, in this order (all inside your clone): `CLAUDE.md` (repository rules),
`docs/architecture.md`, `packages/dental-tmj-mri/README.md`, `packages/dental-tmj-mri/docs/plan.md`,
then the ADRs of your scope in `packages/dental-tmj-mri/docs/adr/` with the clinician's verbatim
decisions they cite in `packages/dental-tmj-mri/docs/inputs/`, `docs/assumptions.md` and
`docs/risk-analysis.md` of the package. `git log --stat -- packages/dental-tmj-mri` shows the
commit of each ADR (`948070a` = ADR-0013 … `a566fd5` = ADR-0024; ADR-0012 is in the earlier
history).

## What counts as a defect here (the project's own rules)

- A wrong side (left/right) is a critical defect and must block the report — a warning is not
  enough.
- No patient identifier, raw file name, date or card number may reach a log, a terminal message, a
  file name, a shareable folder, a report or a test. Free text copied from a header is a leak.
- No invented clinical threshold, norm or reference. An unknown value is reported as unknown —
  never replaced by a default that reads as "normal", `false`, `1.0` or "passed".
- A check that was not run is "not run", never "passed".
- For critical and high risks the control is a technical gate (the command stops, a non-zero exit),
  not a warning.
- Every reported category is traceable to its measurements and its rule.
- Whatever an ADR in your scope says "is refused", "stops", "is excluded", "is recorded", "is
  checked" is a guarantee. A realistic input for which it does not hold is a finding. A guarantee
  that no test would notice being removed is a finding too.

## Method — scenarios, not reading alone

1. From each ADR of your scope (and the decision text it applies) list every guarantee.
2. For each guarantee design at least one adversarial scenario and RUN it on synthetic input
   through the public path (the `tmjmri` CLI, or the public function the CLI calls): boundary
   values on both sides of every threshold, missing and contradictory inputs, two conditions at
   once, an unusual but legal DICOM / NIfTI / JSON, a hand-edited intermediate file, a repeated or
   interrupted run, input order, NaN / infinity / wrong type, non-ASCII text, very small and very
   large values. Compare what happens with what the ADR promises.
3. For each guarantee name the existing test that would fail if the guarantee were removed (search
   `packages/dental-tmj-mri/tests`). Check it by breaking the line in YOUR clone, running that one
   test, and restoring the file (`git checkout -- <file>`). "No test fails" is a finding.
4. Look across the code of your scope for: silent fallbacks (`except Exception`, a default of 1.0,
   "normal", `False`, an empty list), comparisons of floats, units (mm against pixels), LPS against
   RAS, row/column order, off-by-one at slice indices, text that reaches the output unescaped,
   paths or header text in error messages, behaviour that depends on file order or on the clock,
   documents (README, ADR, schema descriptions) that say something the code does not do.

Synthetic inputs: the generators in `packages/dental-tmj-mri/tests/` (`synthetic_dicom.py`,
`synthetic_heads.py`, helper functions of the test modules) and anything you build yourself.
Synthetic names carry a word prefix and years 2090–2099 (repository rule). Never use or invent
anything that looks like a real patient's data.

## Already known — do not report these again

The audit of 2026-11-18 found (use them as background; report only a NEW angle on them):

- P1-01 a side tag or description that disagrees with the absolute position of a one-joint slab is
  not a conflict (waits for the clinician's decision);
- P1-02 the OCR of an import reads three slices of a volume (first, middle, last) (waits for a
  decision);
- P1-03 no duplicate check by content across patients / splits / datasets (waits for a decision);
- P1-04 `tmj_flags` gives `false` ("cleared") before the clinician's review and without a confirmed
  side (waits for a decision);
- P1-05 five safeguards no test held: the random salt, the OCR coverage, the sign of the absolute
  side, "the safety metric only from the external test", the gate reason `pixel_spacing_missing`
  (four have tests since 2026-11-18, `tests/test_audit_1118.py`);
- P1-07 the series classifier is tested only on synthetic descriptions; P1-08 consent of cohort
  owners;
- P2-01 the PHI audit looks only at the top level of a DICOM dataset and at about 60 keywords
  (nested sequences such as `OriginalAttributesSequence` are not walked);
- P2-02 the findings schema lets `red_flags_assessed` be `true`, and the report then says the red
  flags were assessed; `study.acquired_at` is a free string;
- P2-05 the glossary approval covers less than the glossary; P2-06 contracts with the other
  packages; P2-07 cloud export of data under agreements;
- P3-04 a corrupted `.nii.gz` ends `dataset verify` / `export` with an unhandled `BadGzipFile`;
- P3-05 NaN / infinity / bool angles in `rules/criteria.py` (`pb_assess`) give "normal" /
  "anterior"; `assemble_joint` with NaN raises;
- P3-06 raw `manufacturer_raw` and scanner model strings reach the shareable folder;
- P3-07 the comment screen of the review page lets through a name, a date in words, a five-digit
  card number after the word «картка», a year of birth;
- P3-10 the audit log's hash chain has no external anchor; the reviewer's name is free text.

## Rules of work

- Work ONLY inside your own directory (given in your task): `dental_os/` is your private clone,
  `work/` is for your scripts and outputs. Never write to `/home/claude/dental_os` (the developer's
  tree, a long test run is in progress there). No `git commit`, no `git push`, no network.
- Python: `/home/claude/dental_os/.venv/bin/python` (3.11, the locked dependencies, Playwright with
  Chromium, `dcm2niix` and `tesseract` on the PATH). Always set
  `PYTHONPATH=<your clone>/packages/dental-tmj-mri/src:<your clone>/packages/dental-tmj-mri/tests`
  and check once that `import tmjmri; print(tmjmri.__file__)` points into YOUR clone. The CLI is
  `python -m tmjmri.cli ...` with the same `PYTHONPATH`.
- Tests: from `<your clone>/packages/dental-tmj-mri`, with
  `-p no:cacheprovider --basetemp=<your work dir>/pytest`. The machine has two cores shared with
  other work: run single tests or single files; the whole suite at most once; never run
  `tests/mutation/run.py`.
- Keep every scenario as a script in `work/scripts/` that can be re-run and prints its verdict.
  Leave your clone clean at the end (`git status` empty).
- Clinical content: you may not judge a clinical rule from your own knowledge. If a rule in the
  code disagrees with `docs/clinical-definitions.md`, cite both lines. If you doubt the document
  itself, write it as a question for the clinician, not as a finding.
- Be exact about what you did: a scenario you did not run is "not checked"; a finding you did not
  reproduce is marked "by reading".

## What to hand back

Write `work/REVIEW.md` (English) and return its content as your final message (if it is longer
than about 200 lines, return the findings table in full and summarise the rest):

1. **Scope and state**: the commit, what you read, what you ran, how long.
2. **Scenarios**: a table — `#` | ADR and item | guarantee | scenario | result (`held` / `FAILED` /
   `not checked`) | evidence (script in `work/scripts/` and the line of its output that decides) |
   test that holds it (node id, or `none`).
3. **Findings**: a table — id (`<letter>-NN`, your letter is given in your task) | severity |
   where (`file:line`) | what happens | why it matters | how to reproduce (script) | proposed fix |
   proposed test (what it asserts).
   Severity: **blocker** — wrong side, identifier leak, a clinically wrong output without a flag, a
   gate that passes without its evidence; **major** — a guarantee of an ADR that does not hold in a
   realistic scenario, or that no test holds; **minor** — robustness, a misleading message, a
   document that disagrees with the code; **note** — an observation.
4. **Not checked** and why.
5. **Questions for the clinician** (if any), each one answerable with a choice.
