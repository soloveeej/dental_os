# Gate record — phase 4 (the face scan)

Status: **STATUS_LINE**
Written 2026-12-02, after the first run of the phase's breakages, the independent review, its fixes, the re-check of
the fixes by another separate agent, its fixes and the final runs. The user's own test scans are not part of this
record: the brief keeps them for the user's decision (section 8; rule 9), and no scan of a person was read anywhere
in this work.

## Criteria (step 0b, section 8; `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Scale: a wrong scale of the synthetic head is caught | dental-face finds the planted factor (its own tests: ×1.05, centimetres, inches - within 1e-5 on exact teeth, 0.3 % on the sampled arch); the platform: a head exported at 1.05 and one in centimetres are `face_scale` failed, the scan's scale `mismatch`, its frame not millimetres - with a declared calibration too (`mismatch` with the tolerance set, «масштаб заявлено — зубами не підтверджено» with it unset: never millimetres; Д-113). `tests/test_faces.py` (`test_a_head_exported_at_another_scale_is_a_mismatch`, `test_a_declared_calibration_never_makes_centimetres_millimetres`), `packages/dental-face/tests/test_register.py`; the viewer's browser test holds the words on the screen | done |
| Registration on synthetic data with a known transform ≤ [PARAM] mm | measured, and the number is not the platform's to set (answered under the instruction of 30.11, as at the gate of phase 2): on the synthetic head the planted points of the teeth land within 0.15 mm of the scan's own after dental-face's fit and within 0.5 mm of the CBCT's through dental-ct's fusion (a 0.7 mm grid); the upper-face points of rest and smile within 2 mm of the CBCT's. These are the tests' own bounds on synthetic data - what an error of the code would break - not acceptance bounds for scans of people: every bound a clinician's check uses is a pending parameter (ten, none set), and no face scan is at the geometric level in this version whatever they are (Д-112, Д-126) | done (the bound itself: the user's, unset) |
| The user's own test scans — on the user's decision | not run: no decision; rule 9 | open, the user's |
| Independent review by a separate agent | 17 findings (one critical once a bound is set, five major, ten minor, one nit), every one confirmed with its own reproduction and fixed - Д-112…Д-125, `docs/phase4.md` section 10 | done |
| Re-check of the fixes | RECHECK_LINE | RECHECK_STATUS |
| The list of deliberate breakages "N of N" | BREAKAGES_LINE | BREAKAGES_STATUS |

COMMANDS_BLOCK

## What runs in phase 4

| What | How | On |
| --- | --- | --- |
| dental-face 0.1.0.dev1 | `dentalface import` (the clinic's path with the ID table; the synthetic path), `register-teeth`, `register-states`, `phantom`, `check-config` | its synthetic head only: a parametric surface, not a person's face |
| the platform | reads dental-face's two results through its adapter and the intake; derives the checks, the scale, the side, the links, the contradictions; asks the clinician; serves a face surface to the clinician and the assistant only | the phantom cases of phase 2 with the heads the tests make by dental-face's own commands; the demo case |
| the viewer | an approximate face layer on request, a face scan alone, the words of its scale and of its pair's evidence | headless Chrome (Playwright) in the tests |
| a scan of a person | - | not run: none was read (brief, rule 9; section 10) |

## Glossary 0.6.0

GLOSSARY_BLOCK

## Checks before the gate (brief, section 13)

CHECKS_BLOCK

## Read with the eyes of five specialists (brief, section 13)

SPECIALISTS_BLOCK

## Not in phase 4 and known limits

LIMITS_BLOCK
