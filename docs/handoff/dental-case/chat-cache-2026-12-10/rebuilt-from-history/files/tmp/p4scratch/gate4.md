# Gate record — phase 4 (the face scan)

Status: **STATUS_LINE**
Written 2026-12-05, after the first run of the phase's breakages, the independent review, its fixes, the re-check of
the fixes by another separate agent, its fixes and the final runs. The user's own test scans are not part of this
record: the brief keeps them for the user's decision (section 8; rule 9), and no scan of a person was read anywhere
in this work.

## Criteria (step 0b, section 8; `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Scale: a wrong scale of the synthetic head is caught | dental-face finds the planted factor (its own tests: ×1.05, centimetres, inches); the platform: a head exported ×1.05 and one in centimetres - `face_scale` failed (`scale_mismatch`), the scale `mismatch`, the frame not in millimetres; the head in centimetres with the calibration declared in millimetres in all three states - `declared` with the tolerance unset, `mismatch` with it set, the three alike (one unit), and never millimetres after any stop of its pair: a side that disagrees, a cause named, the registration set aside, the surface said to be another state (Д-113, Д-131; `test_faces.py`) | done |
| Registration on synthetic data with a known transform ≤ [PARAM] mm | measured, and the number is not the platform's to set (answered under the instruction of 30.11, as at the gates of phases 2 and 3): MEASURED_LINE. Every bound of the fit is a pending parameter (eleven face parameters, none set); the tests set theirs | measured; the bound is the user's |
| The user's own test scans — on the user's decision | not run: no decision; rule 9 | open, the user's |
| Independent review by a separate agent | 17 findings (one critical once any bound is set, five major, ten minor, one nit), every one confirmed with its own reproduction and fixed - Д-112…Д-125, `docs/phase4.md` section 10 | done |
| Re-check of the fixes | another separate agent, its own copy of `c0e79da`: 13 of the 17 fixed, 4 partly (R4-02, R4-03, R4-05, R4-16); one new major finding (RC4-01) and ten minor ones (RC4-02…RC4-11); no path to a geometric face edge or a «consistent» face pair. Every finding reproduced on the working tree and fixed, with a test and a deliberate breakage - Д-126…Д-137 (dental-face's: Д-128, Д-129) | done |
| The list of deliberate breakages "N of N" | BREAKAGES_LINE | BREAKAGES_STATUS |

COMMANDS_BLOCK

## What runs in phase 4

| What | How | On |
| --- | --- | --- |
| dental-face 0.1.0.dev1 | `dentalface import` (the clinic's path with the ID table; the synthetic path), `register-teeth`, `register-states`, `phantom`, `check-config` | its synthetic head only: a parametric surface, not a person's face |
| the platform | reads dental-face's two results through its adapter and the intake; derives the checks, the scale, the side, the links, the contradictions; asks the clinician; serves a face surface to the clinician and the assistant only | the synthetic cases of the tests and the demo case |
| the viewer | an approximate face layer on request, a face scan alone, the words of its scale and of its pair's evidence | headless Chrome (Playwright) in the tests |
| a scan of a person | - | not run: none was read (brief, rule 9; section 10) |

## Glossary 0.6.0

Draft: 495 terms, 219 of them `proposed` (the terms of phases 3 and 4 not yet approved: glossary 0.5.0 waits for the
formative check of phase 3, Д-87). Phase 4's own words are those of the face scan and its scale, its pair's evidence
and checks, the reasons a face scan is not placed or not drawn, and the dental-face module's requests; every UI word of
the viewer and the page comes from the glossary (`test_page.py`, `test_glossary.py`).

## Checks before the gate (brief, section 13)

| Check | Evidence | Status |
| --- | --- | --- |
| Every requirement has an ID, a test and a status; none «done by assumption» | `docs/requirements.csv`: PLT-FACE-01, PLT-FACE-02 tested on the synthetic head; PLT-SEC-03 tested for what the code can hold (where the clinic keeps its case folders is the user's - DPIA, phase 7); PLT-ID-01, PLT-REG-01 with phase 4's rows | done |
| All tests of the platform and the packages touched passed; the repository's too | above, "Commands and results": dental-case, dental-face, the viewer, the repository; no other package changed in phase 4 (`git diff --stat` below) | done |
| No number without its source and status; no clinical threshold the user did not approve | `params.yaml`: every face bound `pending`, `value: null` (eleven: the two fits' residuals, the used share, the stability, the scale's tolerance, the region's share, the mirror's cost ratio, the two gaps in days); dental-face's own numbers are engineering numbers of its algorithm, each in its `params.yaml` with what it does, written into every result by the parameters' sha256, and none waives a question of the clinician's (Д-135); the region's source checked against its PubMed record (Д-125, Д-130) | done |
| Blocks and refusals of the modules reach the screen unchanged; no `null` shown as normal | dental-face's blocks, notices and quality facts with its result on the caveats panel; a registration that did not hold worded as such, with the module's reason; every check the platform did not assess «не оцінено» with its code; a face study not drawn says why (`face_surface_not_held`, `face_frames_ambiguous`, `face_result_withheld`) | done |
| No `not_validated` value without its mark; a test with dental-ct in `clinical` mode | dental-face is `research` and `not_validated`: «не валідовано — не для клінічних рішень» with every result; the clinical-mode test of phase 3 unchanged and run | done |
| Side: right and left only on confirmed sets; a mirrored input and a CBCT with unconfirmed orientation tested; no automatic mirroring | a mirrored head planted: a conflict and a contradiction of dental-face's own results, the face link stopped, nothing of the teeth changed (Д-116); a symmetric arch and a forehead leave the side not cross-checked, for the clinician, and so does a copy as given that fits better by dental-face's ratio alone (Д-135); a pair registered both ways stopped as a whole (Д-132); a face scan shown alone carries no side mark; nothing mirrored by the platform | done |
| Identity and time: a substitution, a stale and an undated study caught on synthetic data | a face scan under another pseudonym is not taken (`subject_of_another_case`); the teeth of another anatomy the control can see - `pair_inconsistent`; one it cannot see - every check passes and still the clinician confirms (no face pair is ever «consistent»: Д-112); one surface in two studies a contradiction (Д-134); the days of two scans compared with their gap, an undated one not assessed; dental-face imports one scan once and under one patient (Д-129) | done |
| Every layer in 3D is a reference set or geometric with its residual recorded; approximate only marked and without measurements | no face scan is geometric in v1 (Д-112, Д-126): a placed face is drawn only on request, semi-transparent, captioned «наближено — не для вимірів», without a section and without a measurement; a face scan alone in the scanner's own frame, «не суміщено» | done |
| No identifiers in logs, reports and previews; pages work without network | dental-face reads geometry only (no texture, comment or name reaches an output); its ids hold one number of at most three digits, held by the adapter too; the patient's name, the day and the export's path only in the clinic's tables, never in what the import writes; the access log names a face surface by its view id alone; the guard: no face surface in git but the synthetic head's three, a header touched by hand or gzipped too, no archive (Д-123, Д-136) | done |
| The `product` profile holds no non-commercial module or weights | `tests/test_profiles.py`: the `product` profile takes no face scan and no dental-face result (dental-face is research-only) | done |
| `docs/STATUS.md`, the decision log, `docs/architecture.md`, the project note and `claude/index.md` updated | this gate's commits; the Project notes `claude/patient-avatar.md` and `claude/index.md` | done |
| Read with the eyes of five specialists | below | done |

## Read with the eyes of five specialists (brief, section 13)

| Who | Would object to | What changed | What stays |
| --- | --- | --- | --- |
| Orthodontist | a face placed on the teeth of another visit or another patient; a smile or rest scan placed as if its teeth were seen; a face shown in millimetres that are not | only a retractor scan is registered with the teeth; the clinician confirms every face pair's identity (and its side, until the user's bound on the mirror's cost ratio); a registration whose state, region, inputs or fit failed places nothing; the scale is millimetres only where an independent reference verifies it, and no stop raises it | approximate only: no measurement on a face in v1; the face's soft tissue is shown, not analysed (phase 6) |
| Implant surgeon | a face layer read as a guide's reference; a face scan's frame taken for the CBCT's | a face is never geometric, never drawn with the scene, only on request and captioned; the frame of a face scan alone is the scanner's own, «не суміщено» | the face plays no part in a surgical plan in v1 |
| Prosthodontist | a smile line or a facial midline measured on an unverified face; a declared calibration taken for a verified one | no measurement on a face; `declared` is said as «масштаб заявлено — зубами не підтверджено» and is display only; a mismatch is said as such | the aesthetic analysis (phase 6) needs a verified scale and the user's norms with their sources |
| 3D registration engineer | a scale assumed from a file's numbers; a region that is not the stable one; a fit that slides; a mirror image; a cycle that lowers good edges | the scale only by the teeth (a confirmed pair, the tolerance) or a declared passport calibration nothing contradicts, shared by the surfaces of one unit; the region named from a source and no larger than its bound; the fit's used share and stability read; the mirrored copy fitted every time; a cycle through a face edge measured and weighed on nothing (Д-118); a registration file that contradicts dental-face's own arithmetic refused | the forehead's fit is ill-conditioned (stability 0.037 on the synthetic head: with the tests' floor of 0.2 the other states are stopped); the floors and bounds are the user's, with sources |
| Regulatory specialist | a face - a biometric identifier - leaving the clinic or entering git; a face compared between cases; the platform naming a cause or confirming a pair in the clinician's place | the face stays on the clinic computer (no network code, no pod script, the server on 127.0.0.1, the role rules); no person's face in git; faces never compared for identity; every confirmation the clinician's, after the evidence, journaled | the DPIA, the lawyer's conclusion and the patient's consent before any real face scan (brief, section 10); where the clinic keeps its case folders and keys |

## Not in phase 4 and known limits

LIMITS_BLOCK
