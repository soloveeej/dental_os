# Gate record — phase 4 (the face scan)

Status: **closed on the synthetic head on 2026-12-05 under the user's standing instruction of 2026-11-30; the user's own test
scans wait for the user's decision** (Д-139; brief 8: «реальні скани — мої власні тестові, за моїм рішенням»): not
run, no scan of a person was read, and nothing in this record speaks for them. Under the instruction a gate closes on
its criteria, the independent review and its re-check with their findings fixed; a check only the user can make is not
replaced - it waits, as the formative check of phase 3 does (Д-87). Written 2026-12-05, after the first run of the
phase's breakages, the independent review, its fixes, the re-check of the fixes by another separate agent, its fixes
and the final runs.

## Criteria (step 0b, section 8; `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Scale: a wrong scale of the synthetic head is caught | dental-face finds the planted factor (its own tests: ×1.05, centimetres, inches); the platform: a head exported ×1.05 and one in centimetres - `face_scale` failed (`scale_mismatch`), the scale `mismatch`, the frame not in millimetres; the head in centimetres with the calibration declared in millimetres in all three states - `declared` with the tolerance unset, `mismatch` with it set, the three alike (one unit), and never millimetres after any stop of its pair: a side that disagrees, a cause named, the registration set aside, the surface said to be another state (Д-113, Д-131; `test_faces.py`) | done |
| Registration on synthetic data with a known transform ≤ [PARAM] mm | answered under the instruction of 30.11 (Д-138, as the like number of phase 2 was): the registration is dental-face's, its error at the synthetic head's known transform measured and held by the tests' own bounds - on the final code the planted points of the teeth land within 0.0077 mm of the scan's own (the tests' bound 0.15 mm; the head's surface noise is 0.05 mm) and, through dental-ct's fusion, within 0.39 mm of the CBCT's (bound 0.5 mm; a 0.7 mm grid); with a floor of the fit's stability a forehead clears (0.005), the planted points of the upper face of the retractor, rest and smile scans, each placed, within 0.71, 0.77 and 0.61 mm of the CBCT's (bound 2 mm); the teeth's fit: scale 0.999971, residual median 0.034 / p95 0.097 mm; the factor of a head exported ×1.05 and of one in centimetres found within 0.003 %. No number bounds dental-face's accuracy on people: every bound of a fit stays pending (eleven face parameters, none set) | done (the synthetic head; the tests' bounds) |
| The user's own test scans — on the user's decision | not run: no decision; rule 9 | open, the user's |
| Independent review by a separate agent | 17 findings (one critical once any bound is set, five major, ten minor, one nit), every one confirmed with its own reproduction and fixed - Д-112…Д-125, `docs/phase4.md` section 10 | done |
| Re-check of the fixes | another separate agent, its own copy of `c0e79da`: 13 of the 17 fixed, 4 partly (R4-02, R4-03, R4-05, R4-16); one new major finding (RC4-01) and ten minor ones (RC4-02…RC4-11); no path to a geometric face edge or a «consistent» face pair. Every finding reproduced on the working tree and fixed, with a test and a deliberate breakage - Д-126…Д-137 (dental-face's: Д-128, Д-129) | done |
| The list of deliberate breakages "N of N" | `scripts/breakages_phase4.py`: 286 of 286 caught on the final code - 282 on `0b34a71`; of the four it did not catch, two had come to change nothing after Д-133 and were rewritten, two were controls no test held and each has its test; the four caught on `5fbd444` (below; the decision log, 2026-12-05). The earlier phases' on the same code: phase 3 206 of 206, phase 2 190 of 190, phase 1b 51 of 51, phase 1a 12 of 12 | done |

Commands and results (2026-12-05; each run in a fresh copy of its commit made by `git archive`, the repository's
environment importing the copy's code through `PYTHONPATH` - `dentalcase.__file__` and `dentalface.__file__` checked in
the copy, and the tests that start `dentalface` as a command run the copy's code through the same `PYTHONPATH`; the
package suite with a fresh `DENTAL_CASE_PHASE2_CACHE`; each breakage runner in its own copy, with a copy of the cache
that suite made (phase 1a's with a cache of its own) and a pytest folder of its own; up to three runs at once on a
machine of two cores):

```
on 0b34a71 (the code of the phase, with every fix of the re-check):
DENTAL_CASE_PHASE2_CACHE=<fresh folder> python -m pytest packages/dental-case/tests -q      ->  806 passed in 1211.55s (0:20:11)
python -m pytest packages/dental-face/tests tests/test_anchor_contract.py -q               ->  253 passed in 263.21s (0:04:23)
python -m pytest apps/patient-viewer/tests -q                                              ->  27 passed in 521.31s (0:08:41)
python -m pytest tests -q -rs                                                              ->  122 passed, 2 skipped, 128 warnings in 157.72s (0:02:37)
python3 -I packages/dental-case/scripts/breakages_phase4.py <copy>                         ->  282 of 286 caught (the four not caught: below)
python3 -I packages/dental-case/scripts/breakages_phase1a.py <other copy>                  ->  12 of 12 caught

on 7035873 (0b34a71, the test of the pair-wide stop and the two entries rewritten):
python -m pytest packages/dental-case/tests/test_faces.py -q        (the working tree)    ->  162 passed in 233.84s (0:03:53)
python3 -I packages/dental-case/scripts/breakages_phase4.py <copy> <the three>            ->  3 of 3 caught
python3 -I packages/dental-case/scripts/breakages_phase3.py <copy>                         ->  206 of 206 caught (in two runs: a time limit stopped the first; its copy made anew from its commit)
python3 -I packages/dental-case/scripts/breakages_phase2.py <other copy>                   ->  190 of 190 caught (in two runs, likewise)

on 5fbd444 (7035873 and the test of the queue's pair order):
python -m pytest packages/dental-case/tests/test_faces.py -q        (the working tree)    ->  163 passed in 218.50s (0:03:38)
python3 -I packages/dental-case/scripts/breakages_phase4.py <copy> <the four>             ->  4 of 4 caught
python3 -I packages/dental-case/scripts/breakages_phase1b.py <copy>                        ->  51 of 51 caught (in six runs on two copies, each made anew from its commit: a time limit stopped the first; the script's own limit of 900 s per entry stopped two on «PLT-RUN-01: every step runs again», which then ran alone without it - 1651 s; the limit is 3600 s from the gate's commit)
python3 -I packages/dental-case/scripts/breakages_phase1a.py <copy>                        ->  12 of 12 caught
python -m pytest tests -q                    (the working tree at 5fbd444)                ->  124 passed, 128 warnings in 180.33s (0:03:00)
```

`7035873` and `5fbd444` add to `0b34a71` two tests and rewrite two entries of `breakages_phase4.py`; the code is the
same in the three (`git diff 0b34a71 5fbd444` touches `tests/test_faces.py` and the script alone), so the suites run
on `0b34a71` hold for `5fbd444` - a test added can make no breakage pass - and `test_faces.py`, the one test file they
change, ran in full on the working tree at each. The breakages of phases 3 and 2 ran on `7035873`: none of their
entries runs `test_faces.py`, the one file `5fbd444` changes; those of phases 1b and 1a run the whole package suite
and ran on `5fbd444` (1a on `0b34a71` too). The suite has grown from 251 tests at phase 1b's gate to 806: one entry of
phase 1b («PLT-RUN-01: every step runs again») outlasts the script's own limit of 900 s per entry on this machine of
two cores, so it ran alone without that limit (1651 s), and both phase 1 scripts take 3600 s per entry from the gate's
commit - a limit, not a check: what each entry breaks and the tests it runs are unchanged. The four entries of phase 4
not caught on `0b34a71`: "faces: a scale read from the teeth of a scan of another state" and "... from a registration
whose inputs do not hold" took away a condition of the scale that, since Д-133, the pair's stop makes as well - each
changed nothing, and each now takes away the condition and the stop; "faces: a pair stopped by one of its
registrations only" and "queue: a pair of two face scans keyed in the order registered" were controls no test held -
the tests `test_a_pair_its_own_fit_stops_confirms_no_declaration_whatever_its_other_registrations` and
`test_the_queue_names_a_pair_of_two_face_scans_in_one_order_however_it_was_registered` hold them now. Three entries of
phase 4 were caught by an error, not a failed assertion: the case document's schema refuses a face registration's
`consistent` identity and its `geometric` level, so the builder's own validation stops the fixture that builds the
face case; two of phase 2 likewise - the parser refuses the built document (its links) and the stored one (its
registrations) (each looked at). The 128 warnings come from the repository's other tests, as at the earlier gates; in
a copy made by `git archive` two repository tests skip (`tests/test_guard_private_files.py`: not a git checkout;
`tests/test_seg_photo_contract.py`: dental-photo has no environment there), and in the working tree both pass. Other
packages' tests were not run: no package but dental-case and dental-face changed in phase 4 (`git diff --stat 19903a0
5fbd444 -- packages/ ':!packages/dental-case' ':!packages/dental-face'` is empty; the lock gained dental-face alone).
Every copy was compared with a fresh archive of its commit after the runs (no breakage left behind; a copy a time
limit stopped half-way was made anew from its commit before it went on), and the working tree was at its commit,
without a change, at each run on it (phase 5's work began in it after them; none of it is in the gate's commit).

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
the viewer and the page comes from the glossary (`test_page.py`: a word the glossary lacks is an error).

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
| The `product` profile holds no non-commercial module or weights | `tests/test_profiles.py`: the `product` profile takes no face scan (a study of one is refused by the builder, decision Р-6) and holds no module until the user assembles it; dental-face writes `research_use_only: true` | done |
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

- Not in this phase (`docs/phase4.md`, section 7): a landmark, the facial midline, a plane or any measurement on a
  face scan (Д-98: their definitions need sources and the user's approval; phase 6); a marker of known size or a scan
  body (Р-7 names none); the lower jaw's position in a face scan; the skin of a CBCT (dental-ct writes none);
  textures; a tool to pick the pairs and the region (they come as files); the comparison of the teeth a face scan
  shows with the scan's, tooth by tooth - which is why no face scan is geometric in v1 and the clinician confirms
  every face pair (Д-112); the comparison of a result's pseudonym with the case's for the modules other than
  dental-face (phase 7, Д-117).
- With the shipped parameters every check of a face pair that needs a number is «не оцінено» (eleven face parameters
  pending, none set): no scale is verified by the teeth, the side of every face pair is asked, nothing is merged
  before the clinician's answers; after them a face scan is placed at the approximate level, shown on request,
  «наближено — не для вимірів», and its scale is «масштаб не перевірено» until the user's tolerance is set.
- The forehead's fit is ill-conditioned: its stability on the synthetic head is about 0.04, so with the tests' floor
  of 0.2 the rest and smile scans are stopped once the retractor scan's millimetres are verified; with a floor a
  forehead clears (0.005) they are placed, within 2 mm on the synthetic head (Д-133). Which floor is right is the
  user's, with a source.
- What the platform cannot check from dental-face's file and reads as written: the region's share of the face (its
  spheres are not in the file), dental-face's own ratio of the mirror's costs, the transform itself; module outputs
  are not signed in v1, for any module (Д-135). A scan whose two surfaces sit in one study, and a face result an
  unresolved contradiction withholds, are said on the page and set aside by the clinician; no item of the queue names
  the former (Д-137).
- Known and left as they are (Д-137): an open loop through a face edge is not weighed for levels; a cycle longer
  than eight edges is not measured (`frames.Graph.paths`).
- The guard does not catch a binary STL or an OBJ saved under a name that is no mesh's (Д-136); what an archive
  holds is not read (every archive is refused).
- dental-face's import and its ID table: the requests ЗК-22 (refuse a table whose first line is not its header) and
  ЗК-23 (append a row on a line of its own) to the other modules are not sent (Р-8); ЗК-01…ЗК-21 neither.
- The review journal and the access log still have no secret key (where the clinic keeps keys: the user's).
- The accuracy of dental-face's fits on people is not validated; no person's face scan was read anywhere in this work
  (brief, rule 9; section 10). The page is tested in a headless Chrome only. Glossary 0.6.0 is a draft: its 219
  `proposed` terms (those of phases 3 and 4) wait for the formative check of phase 3 (Д-87).
