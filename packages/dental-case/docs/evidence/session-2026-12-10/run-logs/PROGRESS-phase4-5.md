# Phase 4 gate - progress of the final runs (scratch; for resuming after a context compaction)

Commit of the final runs: 0b34a71 (pushed; working tree clean at it before the breakage rewrite below).

## Suites (fresh copy /tmp/fa, fresh cache /tmp/facache) - DONE
- dental-case: 806 passed in 1211.55s (0:20:11)        (/tmp/p4scratch/final/case.txt)
- dental-face + tests/test_anchor_contract.py: 253 passed in 263.21s (0:04:23)
- viewer: 27 passed in 521.31s (0:08:41)
- repository tests -rs: 122 passed, 2 skipped (not a git checkout; dental-photo env), 128 warnings in 157.72s
- where.txt: dentalcase/dentalface imported from /tmp/fa
- STILL TO DO: repository tests in the working tree (expect 124 passed).

## Measurement (copy /tmp/fmeas + test_zz_measure_gate4.py) - DONE (/tmp/p4scratch/final/measure.txt)
teeth: scale 0.999971, median 0.033860, p95 0.096681; planted teeth points file->scan max 0.0077 mm;
through fusion vs CBCT max 0.3898 mm; upper face placed vs CBCT: retractor 0.7062, rest 0.7671, smile 0.6053 mm;
head x1.05: 0.952353 vs 0.952381 (0.003 %); cm: 9.999710 vs 10 (0.003 %).

## Breakages (outputs in /tmp/p4scratch/bkfinal/)
- 1a: 12 of 12 caught (A/breakages_phase1a.py.txt, copy /tmp/bkA, own cache)
- 1b: 3 caught, then interrupted with SIGINT (copy verified identical); resume:
  resume_bk.py COPY breakages_phase1b.py 0b34a71 OUT --done A/breakages_phase1b.py.txt -- ""
- phase 4 half b (^faces: ^scene: ^queue: ^review:, 116): runner B, copy /tmp/bkB, out B/phase4_b.txt
- phase 4 half a (the other 15 groups, 170): runner A2, copy /tmp/bkA2, out B/phase4_a.txt
- phase 3 (206), phase 2 (190): not started yet
- NOT CAUGHT so far: "faces: a scale read from the teeth of a scan of another state" - an equivalent breakage
  since Д-133 (the state stop holds the scale too). Rewritten in the working tree with its twin "...whose inputs do
  not hold" (both now take away the condition AND the stop); run of the two rewritten: bkfinal/rewritten.txt
  (copy /tmp/fcheck = 0b34a71 + new script). To commit as `case:` with the gate record.

## Then
gate record (draft /tmp/p4scratch/gate4.md, limits4.md), decisions (draft decisions_gate4.md: Д-138, Д-139),
STATUS.md, phase4.md pointer, commit+push, Project notes claude/patient-avatar.md + claude/index.md, clean temp,
report in Ukrainian; then phase 5.

## Update 01:30
- The two rewritten scale entries: 2 of 2 caught on 0b34a71 + new script (bkfinal/rewritten.txt).
- "faces: a pair stopped by one of its registrations only" NOT CAUGHT (probe245.txt) - a genuine gap: new test
  `test_a_pair_its_own_fit_stops_confirms_no_declaration_whatever_its_other_registrations` added to test_faces.py in
  the working tree (passes on 0b34a71: 1 passed); the breakage rerun against it: bkfinal/probe245b.txt.
- Working tree now: scripts/breakages_phase4.py (two entries rewritten) + tests/test_faces.py (one test) - uncommitted.

## Update 02:05
- probe245b: with the new test the pair-wide breakage is caught (1 failed, 145 passed).
- probe_more: 9 of 9 caught (stops in faces/review/queue).
- Three "caught" lines end in "1 error", not "failed": checked with why.py - the case schema refuses `consistent`
  identity / `geometric` level of a face registration (CaseError at the face_case fixture): legitimate catches.
- Disk: keep at most two runners (test_faces sessions ~7 GB each in --basetemp); removed bkA_pt, fmeascache,
  p4cache, ptrun, fcheck_pt. Check every "caught" line without "failed" with why.py.

## Phase 5 groundwork (sources found while waiting)
- Lenses: brief section 6 (rules: a view of the case document only; three parts - seen with evidence, not assessed
  and why, a draft problem list only of module verdicts enabled by approved thresholds, norms the user verified, the
  user's entries; else «немає затверджених правил»; a one-page spec per lens; IDs PLT-*; separate plugins).
  Order Р-5: general orthodontics (+ the teeth inventory across modalities) → aligners → brackets → implantology and
  augmentation → prosthodontics → endodontics and restorative → the rest.
- What the case document carries today is what the adapters take (adapters.py): seg - jaw, teeth (FDI), centroids;
  ct analysis - teeth, numbering withheld, teeth below plane, missing not assessed, occlusal planes, centroids, jaws;
  ceph - only `reference_3d` (its measurements are NOT carried: ceph.schema.json $defs.measurement has value, unit,
  status, norm{set, selection, status, z, deviation, threshold, threshold_confirmed}).
- dental-ct coverage map: packages/dental-ct/docs/ct-analysis/coverage-map.csv (280 items; status код/є/нові дані/
  донавчання/поза межами; tier; confidence; specialties; json_field).
- capabilities.yaml rows: teeth_inventory_across_modalities (phase 2, reads links and the tooth map),
  occlusion_values (dental-seg phases 3-4 not built), ceph_profile_measurements, ...
- dental-ct analysis (tests/data/modules/dental-ct/research/analysis.json): per tooth - angulation_deg,
  inclination_deg, tilt_from_plane_normal_deg, root_length_mm, crown_root_ratio, bone_support_pct, bone
  (thickness_below_crest by level 3.0/6.0 mm, buccal/lingual, bone_present, thickness_mm, not_assessed), bone_loss,
  cej_to_crest_mm, center_of_resistance, verdicts {short_root, bone_loss: status disabled, reasons
  param_pending:*}, limited; structures - airway (volume_cm3, min_area_mm2, length_mm, complete_in_fov, verdicts
  small_mcsa disabled), transverse (intermolar_crown_width_mm, alveolar widths, molar inclinations), eruption
  (tip_below_plane_mm, verdicts disabled: impacted_depth_mm, winter, pell_gregory), implant_sites, sinus_canal,
  tad_sites; restorations; inventory.
- dental-ceph adult fixture: 42 measurements (groups dental 11, vertical 9, service 8, reference_3d 6, sagittal 4,
  soft_tissue 4); norm.status normal/reference_only/not_compared/in_range; threshold 2.0 threshold_confirmed false;
  interpretation rules sagittal_class / vertical_type / incisors disabled «Правило вимкнене до затвердження
  лікарем».
- Case document has NO `findings` section yet (brief 5.5 defines the finding record). Phase 5 likely: case 0.8.0
  with findings from each module (as given: value, unit, frame, uncertainty kind, source, source_status verbatim,
  display status via status_map.yaml, mode, validation state, date, link level, review, reason of absence).
- Gate criterion of phase 5 (step0b.md line 267): each lens - an approved spec; each question - a finding or «не
  оцінено» with a reason; no thresholds of its own.

## Update 03:10
- Committed and pushed 7035873 `case:` (test_faces.py new test + the two rewritten breakages); working tree
  face tests 162 passed in 233.84s before it. Fresh copy /tmp/fA of 7035873 running the three entries:
  bkfinal/on_7035873.txt.
- Runners were resumed after their 7000-s limits (B at 02:58 with 33 to run; A2 at 03:04 with 93 to run). A
  SIGINT by timeout can leave a file of the copy half-written (bkB faces.py was empty) - resume_bk restores the
  copy from the commit before each run, so nothing carries over; still compare copies after the runs.
- The user interrupted once at ~03:08 and said "Continue from where you left off" - the runners survived.
- dental-seg 2.0 example (scan_lower_ortho.json): teeth fdi, centroid, gingival_margin points, eruption,
  dentition; mesiodistal_width_mm / crown_height_mm {value null, unit, definition MP-..., null_reasons
  requires_landmarks / not_calibrated}; landmarks [], contacts []; arch widths/curve/midline/planes null
  (requires_landmarks); occlusion null («single_arch_document»); meta.status auto.
- dental-photo parameters: e.g. smile.midline.upper_to_facial_offset value 1.55 mm, ci95, reliability_class,
  method id/version, calibration_id, evidence landmarks; status determined.
- dental-tmj-mri 0.12.0: joints[] with disc_closed/disc_open, effusion, osseous, condyle_mobility,
  wilkes_imaging_estimate, dc_tmd_candidates, red_flags, needs_review, laterality_confirmed; red_flags_assessed.

## Update 04:07
- On 7035873 (fresh /tmp/fA): the three entries 3 of 3 caught (bkfinal/on_7035873.txt).
- Phase 3 breakages started at 03:17 on 7035873 (runner C, /tmp/bkC, out C/phase3.txt).
- 4th NOT CAUGHT on 0b34a71: "queue: a pair of two face scans keyed in the order registered" - no test had a
  face-to-face pair registered the other way round reaching the queue. New test (working tree, uncommitted):
  `test_the_queue_names_a_pair_of_two_face_scans_in_one_order_however_it_was_registered` (passes on 7035873 code);
  the breakage rerun against it: bkfinal/probe_queue_order.txt (in /tmp/fA with the new test_faces.py copied in -
  /tmp/fA is NOT a pure 7035873 copy now).

## Update 04:28
- Phase 4 on 0b34a71 complete: half a 170 of 170; half b 112 of 116 (+4 NOT: 2 equivalent, rewritten in 7035873;
  pair-wide stop - test in 7035873; queue order - test in 5fbd444). Sum of pytest times 22459 s = 6.24 h.
- Committed and pushed 5fbd444 `case:` (the queue-order test); working tree 163 passed before it.
- The four entries on a fresh copy of 5fbd444: bkfinal/on_5fbd444.txt (/tmp/fB).
- Phase 3 (C/phase3.txt) and phase 2 (C/phase2.txt) run on 7035873 (the code is the same in 5fbd444: only
  test_faces.py differs, which no phase 2/3 entry runs? - CHECK: grep the scripts for test_faces).
- 04:37: the four entries on 5fbd444: 4 of 4 caught (bkfinal/on_5fbd444.txt) -> phase 4: 286 of 286 on the final code.
- Next: phase 1b (+1a) on 5fbd444 (they run the WHOLE package suite per entry: temp up to ~17 GB - run only
  beside one other runner, watch the disk). Then compare copies with archives; gate docs.
- 04:44: repository tests in the working tree at 5fbd444: 124 passed, 128 warnings in 180.33s.
- Gate assembly: /tmp/p4scratch/assemble_gate2.py [out] (fill.json; remaining placeholders P3_LINE, P2_LINE,
  P1B_LINE, P1A_LINE, P3_RESULT, P2_RESULT, P1B_RESULT, P1A_RESULT). Status patch: status_patch.py (fill keys
  repo_wt, bk). Decisions: decisions_gate4.md (PHASES_LINE to fill). Note: note_avatar.md (MAIN_AT, GATE_COMMITS,
  REPO_WT, BK_SUMMARY).
- dental-photo example: 25 parameters (24 determined, 1 undetermined; reliable 19, indicative 6): smile midlines
  (upper/lower to facial offset, lower to upper, angulation), occlusal cant, commissure cant, incisor display at rest
  and ratio in smile, lip line, gingival display (per tooth), smile arc (+sag ratio), incisal-lower lip contact, face
  thirds, middle/lower third, lower third proportion, symmetry index, chin deviation, upper lip length, interlabial
  gap; each with value, unit, ci95, reliability_class, method, calibration, evidence; its own Ukrainian summary
  («ймовірно ...»).
- dental-ct per tooth bone: thickness_below_crest {3.0, 6.0, 9.0} buccal/lingual {bone_present, thickness_mm,
  not_assessed {thickness_mm: [below_resolution, param_pending:resolution_limit_mm]}}, thickness_apical,
  dehiscence_fenestration {buccal/lingual: margin_below_cej_mm, below_interproximal_crest_mm, verdicts {dehiscence,
  fenestration...: disabled param_pending}}; coverage map rows F08 dehiscence / F09 fenestration «є, підозрює»,
  M30 bone thickness 3/6/9 mm «є», M37 transverse «код», M42-M44 impacted canine «код», M84/M85 airway «є».
- Phase 1a NOT rerun on 5fbd444 (ran on 0b34a71: 12 of 12; only test_faces.py differs - a test added can make no
  breakage pass). Phase 1b runs on 5fbd444 (C/phase1b.txt, /tmp/bkE); phase 3 and 2 on 7035873.

## Update 05:05
- docs/phase5.md drafted in the working tree (UNCOMMITTED; commit after the gate commit, with decisions Д-140…Д-146
  - the header says Д-140…Д-147: fix to the decisions actually written). Decisions: Д-140 approval of each lens
  spec recorded under the instruction + order Р-5; Д-141 findings (case 0.8.0, findings.yaml contract); Д-142 lens
  framework (spec yaml + pure function, computed on request, isolated); Д-143 draft problems' three sources +
  `lens_entry`; Д-144 lens 1 spec docs/lenses/orthodontics.md; Д-145 teeth inventory; Д-146 page panel.
- MRI facts checked: red_flags_assessed false; rules_provisional_params list; Wilkes `not_in_v1`; disc_closed
  status assessed, validation_status research; review pending; laterality_confirmed false.

## Update 05:20 - phase 5 step 1 started in the working tree (UNCOMMITTED)
- src/dentalcase/findings.py: extract(module, kind, doc) for ceph/ct/seg/photo/tmj - codes only (adapters.code),
  values numbers/bools/code-safe categories, `_nulls` for the builder to move into null_reasons. On the fixtures:
  ceph 45 (42 values), ct 409 (392), seg 12 (0), photo 25 (24), tmj 26 (26); all safe. CT ~143 KB compact.
- Still to do in step 1: findings.yaml contract; case schema 0.8.0 `findings` (+ parser rules); builder (finding_id,
  result_id, null pointers, withheld by contradictions -> display); tests/test_findings.py; capabilities/glossary.
- Copy of the file: /tmp/p4scratch/findings_v2.py.

## Update 05:22 - runners and their 7000-s limits
- Phase 3 (C, /tmp/bkC, 7035873) hit its limit at ~05:14 with 184 of 206 (0 not caught); resumed 05:21 (22 to run).
- Phase 2 (D, /tmp/bkD, 7035873) started 04:10:55 -> limit ~06:07: resume with
  `PYTEST_ADDOPTS=--basetemp=/tmp/bkD_pt timeout -s INT 7000 python3 -I /tmp/p4scratch/resume_bk.py /tmp/bkD breakages_phase2.py 7035873 /tmp/p4scratch/bkfinal/C/phase2.txt -- ""`
- Phase 1b (E, /tmp/bkE, 5fbd444) started 04:51:53 -> limit ~06:48: resume likewise with breakages_phase1b.py 5fbd444
  C/phase1b.txt.
- Phase 5 step 1 in the working tree (uncommitted): vocab 0.8.0 + FINDING_* vocabularies; case.schema.json findings;
  build.py findings (+ EARLIER_SCHEMAS 0.7); case.py _finding_problems; findings.py; findings.yaml; tests/test_findings.py
  (19 passed); test_build.py versions updated; test_faces.py comment. Fast group 113 passed. Full suite NOT run yet.
- 05:25: lenses/__init__.py (engine: view/views, isolation, reasons list, inventory, problems none) +
  lenses/orthodontics.yaml (O-1…O-16) + pyproject package-data lenses/*.yaml; tests/test_lenses.py 12 passed.
  Next: CLI `dentalcase lens`, server route /api/lenses/<id>, glossary terms (lens_q_*, reasons), page panel,
  `lens_entry` decision (review.py + schema + server + page), breakages_phase5.py, docs (requirements, hazards).
- 05:30: server route GET /api/lenses (serve.py, role view_case) + test_serve (44 passed); CLI `dentalcase lens`;
  glossary 0.7.0 draft (+35 proposed: lens_*; 530 terms, 254 proposed); test_lenses 13 passed; vocab/page tests pass.
- 05:32: viewer lens tab + pane (index.html, viewer.js renderLens/findingText), browser_check --lens, browser test
  test_a_lens_shows_its_three_parts_in_glossary_words_and_judges_nothing (running: /tmp/p4scratch/p5_browser.txt);
  test_page 11 passed.
- 05:40: lens_entry: review.py (KINDS, subject_key, _subject_ok, basis via lenses.question_results, asked, states,
  pair_decisions skips it), schema decision kind/subject/answer, vocab DECISION_KINDS/ANSWERS (+glossary
  decision_lens_entry, answer_entry), serve.py (GET /api/lenses records evidence per question with results; GET
  /api/evidence refuses lens_entry), lenses._problems lists entries with state; viewer lens pane: entries + form
  (answerForm lens_entry); browser_check --lens-entry; tests: test_lenses (+2), test_serve (+1 lens entry test).
  Running: /tmp/p4scratch/p5_browser.txt, /tmp/p4scratch/p5_serve.txt.
- 05:50: phase 5 working tree: + requirements rows (PLT-LENS-01 built, PLT-LENS-02, -03, PLT-INV-01, PLT-FIND-01),
  hazard PLT-H17 in test; tests added (ceph interval status, refused/extra-part parser cases, bite=False,
  numbering withheld, damaged->refused, inventory without withheld); inventory fixed (teeth of non-withheld results
  only); scripts/breakages_phase5.py (41, --check OK in the working tree). Browser lens test passed (1 passed,
  257 s) incl. the entry through the form. NOT YET: full suites on the working tree, the breakages of phase 5 run,
  phase5.md "as built", decisions Д-140…Д-146 into decisions.md, STATUS phase 5 paragraph, review agent.
- COMMIT ORDER: first the phase 4 gate commit (only: docs/gates/phase-4.md, decisions.md [phase 4 section],
  STATUS.md [phase 4], breakages headers), THEN phase 5 commits (case:, viewer:).
- 05:53: phase 5 breakages first run in /tmp/p5bk (copy of 5fbd444 + /tmp/p5backup patch/untracked), cache /tmp/p5bkcache, out /tmp/p4scratch/p5bk_run1.txt
- 06:08: phase 2 resumed (limit ~08:05) with 5 left (185 of 190)
- 06:15 PHASE 1b SPLIT PLAN: names in /tmp/p4scratch/p1b_first.txt (21, runner E) and p1b_second.txt (20, runner E2).
  When phase 2 ends: `cp -a /tmp/facache /tmp/bkE2cache && python3 /tmp/p4scratch/launch_split.py /tmp/bkE2 5fbd444
  /tmp/p4scratch/bkfinal/C/phase1b_2.txt /tmp/p4scratch/p1b_second.txt --done /tmp/p4scratch/bkfinal/C/phase1b.txt`.
  When E hits its limit (~06:48): `python3 /tmp/p4scratch/launch_split.py /tmp/bkE 5fbd444
  /tmp/p4scratch/bkfinal/C/phase1b.txt /tmp/p4scratch/p1b_first.txt --done /tmp/p4scratch/bkfinal/C/phase1b_2.txt`.
  poll: /tmp/p4scratch/poll.sh C/phase1b_2.txt
- 06:15 phase 5 working tree since 05:50: adapter reads findings with the file (refuses schema_invalid/findings);
  values only where the module's status says (ceph ok, seg measured/estimated, photo determined, MRI assessed);
  photo flag as verdict + value_source; seg edentulous:state + arch's own null reason; lens: module_cannot lists null
  findings also beside values; view "studies" (dated/undated/withheld); view "layers" [teeth, bone, airway] applied
  by the page; server records lens evidence also for a question with an entry in force (revocable); page: results
  section (day, resultTags, notices), findings grouped by result with source_status, values not given, decisions
  pane names/revokes lens entries; glossary + lens_results, lens_date_withheld, lens_values_not_given,
  module_cannot wording; breakages_phase5.py 61 (--check OK); phase5.md section 8 as built; orthodontics.md as
  built (ЗК-24 to dental-seg: reason of an empty contacts list). Backup /tmp/p5backup is OLDER: refresh.
- 06:20 PHASE 2 FINAL: 190 of 190 caught (7035873), exit 0. Two caught by "1 error": checked with why.py - the parser
  (case.validate) refuses the built document ("links differ from what the registrations and results give") and the
  stored one: legitimate. Copy /tmp/bkD intact (diff with archive: only __pycache__).
- 06:31 PHASE 3 FINAL: 206 of 206 caught (7035873), exit 0, none by error only; copy /tmp/bkC intact.
- 06:31 phase 5 page bug found by the new source_status assertion: findingText passed arrays of arrays to el()
  (flat() one level) -> "[object HTMLElement]" text for codes AND for the verdict tags (pre-existing in my lens code).
  Fixed with flatMap; verdict numbers (ceph z, deviation, threshold) now `values` (numbers; codes screened long
  decimals as "redacted"); schema verdict.values required; tests + 4 breakages (66 total, --check OK).
- 06:38 review agent of phase 5 launched (copy /tmp/review5, before /tmp/review5_before, cache /tmp/review5_cache, report /tmp/review5_scratch/REPORT.md). Phase 5 breakages: run AFTER the review's fixes (fresh copy).
- 06:42 phase 1a final run on 5fbd444 started (/tmp/bkF, C/phase1a.txt): the gate text claims it ran there
- 06:43 DISK: a full-suite runner's basetemp reaches ~9 GB (phantoms); with E, E2 and phase 1a's runner the disk
  fell to 6 GB free -> phase 1a's runner STOPPED (SIGINT) and /tmp/bkF_pt deleted (25 GB free again). Run phase 1a
  on 5fbd444 AFTER phase 1b ends (resume: same command with /tmp/bkF; C/phase1a.txt has only "resumed").
  NEVER more than two full-suite runners at once.
- 06:49 runner E resumed with the first half (limit ~08:46)
- 06:55 OWN FINDING for the phase 5 fixes (with the review's): O-16 does not show dental-ct's explicit
  `inventory.missing` ([46, 36] in its fixture) nor `third_molars_absent` - add CT findings inventory:missing /
  inventory:third_molar_absent (contract rows, O-16 rows `missing_in`), tests + breakages.
- LENS FACTS (for lenses 2+): dental-ct analysis has pairs.root_proximity (min_root_distance_mm, verdict proximity
  disabled param_pending:root_proximity_*), structures.tad_sites (inter_radicular_mm by depth, verdict suitability
  disabled), structures.implant_sites (fdi, mesiodistal_space_mm, crest_to_canal_mm, bone_height_mm, ridge_width_mm by
  depth, verdict available_length_mm disabled param_pending:implant_canal_margin_mm, status site|implant present),
  structures.sinus_canal per tooth (structure sinus|canal, min_root_distance_mm, apex_distance_mm, verdict relation
  disabled), restorations {crowns, bridges, implants (length_mm, diameter_mm)}, inventory {present, missing,
  third_molars_absent, jaws_in_view}; teeth: bone_loss, bone_margin_height_mm, bone_support_pct, cej_to_crest_mm,
  crown_root_ratio, root_length_mm, short_root, root_in_bone_mm, verdicts. Planner files (cbct_planner_lps,
  cbct_planner_scan_frame): per tooth center_of_resistance (limited param_pending:cres_root_fraction_single_root),
  envelope_mm null (not_assessed param_pending:envelope_margin_mm), axis, apex, cej, crest, crown_tip, files.
  dental-seg: crown_mesh file ref, surfaces null, landmarks [], contacts [] (no reason: ЗК-24), long_axis_crown null.
  dental-ceph planner_limits.rules {enabled false, advice_uk FREE TEXT (never shown), triggered null}.
  docs/planner-parameters-pending.md: predictability/velocity pending (Д-3).
- 07:00 phase 5 fixes in the working tree (after the review copy was made, before its report): CT extractor rewritten
  with dental-ct's own marks (_ct_marks: not_assessed / limited along the path incl. the file's dotted keys; values
  null when marked not assessed; `limited.<key>=<reason>` codes; tooth numbering marks on each value; absent parts as
  one finding: bone, eruption, transverse, airway - schema entity name enum + contract rows + O-9..O-13 patterns);
  contract test reads all module examples + MADE_BY_A_TEST {airway}; CT inventory missing/third molars -> O-16
  `missing_in` + page tag lens_inventory_missing; UNCERTAINTY_KINDS = schema's (ci95, none) + test; 74 breakages.
  205 tests passed (build, adapters, case, vocab, findings, lenses). Backup refreshed.
- 07:09 runner E CRASHED at 07:0x: TimeoutExpired (the script's 900 s per entry) on its first resumed entry under load (E, E2, the reviewer's browser tests); copy intact; restarted 07:09 (limit ~09:06). If again: run it alone when E2 ends.
- 07:22 REVIEW OF PHASE 5 RECEIVED: 20 findings (1 crit, 12 major, 7 minor) -> /tmp/p4scratch/review5_report.md. Next: fix all, tests + breakages for each, then re-check by a separate agent.
- 07:27 PHASE 1b: second half 20 of 20 caught (E2, exit 0). Runner E crashed twice on "PLT-RUN-01: every step runs
  again": the script's 900 s per entry (the suite grew since phase 1b's gate: 185 -> 500+ tests). That entry now runs
  alone in /tmp/bkE2 by /tmp/p4scratch/run_one.py (no per-entry limit) -> C/phase1b_slow.txt; the other 14 of the
  first half run in /tmp/bkE (C/phase1b.txt, limit ~09:24). Gate text must say this. Consider raising the script's
  timeout (900 -> 2400) in the gate commit, with its reason.
- 07:50 copies /tmp/bkA2 and /tmp/bkB identical to 0b34a71 (diff -rq without __pycache__); caches of finished
  runners deleted (A2, B, C, D, fB). Phase 1b first half: 3 of 14 done in the resumed run (5 min each).
- 07:50 phase 5 page fixed for the review (lazy lens: /api/lenses?ids=1 at load, full lens on choice; uncertainty
  kinds, verdict text, evidence, side_not_confirmed, threshold tag, not-validated per result group, results with
  mandible state + reports, inventory rows/placed/missing_not_assessed/contradictions, draft list by source with
  withheld/blocked stop tags, revoke via the lens tab); glossary +12 proposed; serve test ?ids=1 (20 passed);
  browser lens tests running (/tmp/p4scratch/p5_browser5.txt).
- DECISIONS to record (phase 5): stale lens entry not in the queue (the queue = what modules wait for + platform
  stops; an entry stops nothing; shown stale in its lens and the decisions pane); float noise verbatim (the module's
  number as given); MRI key images not served by the page yet (codes only).
- 08:15 phase 1b slow entry caught (1651 s alone; bkE2 identical to 5fbd444, its temp deleted); phase 1a started on 5fbd444 in /tmp/bkF (C/phase1a.txt, limit ~10:12); phase 1b first half 9 of 14 done
- 08:22 PHASE 5 review fixes done in the working tree; browser lens tests: undated + verdict passed (run 7), three-parts
  passed after the threshold mark fix (run 8: [object text from an array inside the verdicts' flatMap). Unit: findings
  37, lenses 29, serve lens 6, vocab/page pass. breakages_phase5.py: 159 (--check OK). Docs: phase5.md §8 rewritten,
  orthodontics.md rows, requirements/hazards rows, decisions draft /tmp/p4scratch/decisions_phase5.md (Д-140…Д-162).
  RE-CHECK agent launched 08:22 on /tmp/recheck5 (clone of 5fbd444 + working changes; cache /tmp/recheck5_cache;
  report /tmp/recheck5_scratch/REPORT.md). DO NOT change code in the working tree while it runs (note any change).
- 08:22 phase 1a running in /tmp/bkF (5fbd444); phase 1b first half 9 of 14 in /tmp/bkE.
- 08:24 PHASE 1a FINAL on 5fbd444: 12 of 12 caught (all failed), exit 0; /tmp/bkF identical to 5fbd444; its temp deleted
- 08:40 case.schema.json rebuilt in its own hand layout (content identical; diff now small). NOTE for the re-check: the reviewer's copy has the json.dump layout - same content.
- 08:50 PHASE 4 GATE COMMITTED AND PUSHED: ad75924 (gate record, decisions Д-138/139, STATUS, phase 1 scripts 3600 s).
  Project notes claude/patient-avatar.md and claude/index.md written (phase 4 closed; phase 5 started, not in main).
  Temp of phase 4 runs deleted. Phase 1b final 51/51, 1a 12/12 on 5fbd444.
- NEXT: wait for the re-check report (/tmp/recheck5_scratch/REPORT.md); fix; then full suites + phase 5 breakages
  (fresh copy), decisions Д-140…Д-162 into decisions.md (+ re-check ones), STATUS phase 5 paragraph, commits case:/viewer:.
- 08:40 working-tree change during the re-check: viewer.js inventory placement identity/side tags neutral (was ok/warn with a wrong state 'passed'); test_page.py lens word families
- 08:55 breakages_phase5.py: page entries each on its own browser test (BU/BV/BT), the demo case made once per run (DENTAL_CASE_DEMO_CASE; fixture in test_in_browser.py copies it)
- 05.12 (after compaction) RC5 fixes in progress: _inventory blocks/edentulous/missing-held DONE; orthodontics.yaml
  ceph occlusal all measurements+rules (Д-174) + verdict patterns DONE; synthetic + demo ceph habitual DONE;
  approved counted before any gate DONE; lens tests updated (124 passed: lenses, findings, case, vocab, build).
  NEXT: page (held counts, verdict items with result, case_version reload, decisions-tab neutral, lens error),
  new tests, breakages, docs, runs, commits.
- 09:58 RC5 code fixes done (lens: held counts, approved before gates, inventory blocks/edentulous/segment hold
  (quadrant = dental-ct's qa.dentition.segments, not jaw), contradictions in case order; findings: table ->
  value_not_taken; page: case_version reload, lens error, held count, verdict items byResult, decisions neutral,
  refused-values word lens_values_not_taken). Tests added (lenses 35, findings 46+). breakages_phase5.py 219 (--check
  OK). Docs: phase5.md §8, orthodontics.md, requirements/hazards (text replacements only), decisions draft Д-163…Д-175.
  Unit 221 passed; page 11 passed; browser lens run 2 started 09:57 (/tmp/p4scratch/p5_browser_rc2.txt); full
  dental-case suite started 09:58 (/tmp/p4scratch/p5_full_case_rc.txt, basetemp /tmp/p5full_pt).
- 11:05 COMMITTED AND PUSHED case: 10b7ec1 (phase 5 lens 1 + re-check fixes; full suite 896 passed; then 131 after the
  links change; repository 124; viewer page 11 + four lens browser tests). Viewer NOT yet committed: its full suite
  runs on a fresh demo (/tmp/p5demo, /tmp/p4scratch/p5_viewer_full.txt). Breakages runner A (177 python entries) on
  10b7ec1 in /tmp/bk5A (cache /tmp/bk5Acache), output /tmp/p4scratch/bk5/phase5_py.txt (log .log), started 11:06,
  stop only with SIGINT. Runner B (51 page entries) after the viewer commit.
- 11:12 runner A found 2 NOT CAUGHT on 10b7ec1 ("value its contract does not take passes the check": no test -> test
  case added; "number not finite passes the check": made empty by value_ok -> merged into one check, entry removed).
  Committed c6e9ec1 (case:, not pushed yet). Rerun these on the next commit. CAUTION: the pre-commit hook stashes
  unstaged files for a few seconds - never commit while a browser run reads the working tree (it happened at 11:12
  during the viewer suite: check its result for a failure from that window).
- Lens 2 (aligners) spec written: packages/dental-case/docs/lenses/aligners.md (untracked). Plan: case document 0.9.0
  (tooth_pair entity, fdi2; EARLIER_SCHEMAS += 0.8), findings rows (dental-seg crown/surfaces/objects; dental-ct
  pairs.interdental; cbct_planner_scan_frame, frame scan), lens gates (pairs by numbers; link_not_ready via the scan
  jaw's link of the registration whose pairing.scan_frame_result is the result; numbering_withheld from the study's
  cbct_analysis), page (fdi=a-b), tests, breakages, review + re-check.
- 11:33 PUSHED c6e9ec1 (case: breakage-run fixes) and a0b264b (viewer: the lens tab; whole viewer suite 31 passed on
  a fresh demo). Runner A done: 175 of 177 on 10b7ec1 (the 2 misses fixed in c6e9ec1; the reworked entry 1 of 1
  caught on c6e9ec1; copy identical to its commit). Runner B started 11:33: the 51 page entries on a0b264b in /tmp/bk5B
  (cache /tmp/bk5Bcache), output /tmp/p4scratch/bk5/phase5_page.txt. Lens 2 work continues in the working tree
  (uncommitted): case doc 0.9.0, findings rows/extractors, lens aligners, tests (lenses 39 pass, findings 53 pass).
- 11:50 lens 2 work (uncommitted): page patch applied (test_page 11 passed); browser test restored and now confirms a
  pair (review.decide) and checks the links line; dental-seg objects by relation (attached/covered, absent), contacts
  per pair (contact:gap_mm), interdental entry naming no two teeth said, _pair refuses one tooth twice, planner teeth
  in a quadrant the fusion does not number held (registrations' withheld_segments); tests added (lens: contact gap,
  quadrants, clinician confirmation end-to-end); lens+findings+serve 141 passed; breakage entries now 274 (texts ok).
  Docs: Д-177…Д-179 appended (Д-178 updated), phase5.md §9 + header, PLT-LENS-04 + PLT-FIND-01 (0.9.0).
  Review agent R5A launched (report /tmp/p4scratch/review5a.md). Viewer lens tests running on /tmp/p5demo2
  (/tmp/p4scratch/p5_viewer_lens2.txt). Runner B running (page breakages, 3/51 caught so far).
- 12:33 the package suite started 11:56 stopped (the tree changed under it with the review's fixes); rerun at the end
- 12:55 review R5A (15 findings: 1 critical, 6 major, 8 minor) fixed: Д-180…Д-185 (gate on the planner's own
  registration and its teeth, placements; one lens at a time ?lens=, schema lens enum incl. aligners (an aligner entry
  broke the case!); dental-seg objects/flags/unnumbered; dental-ct marks (verdict limits, planner tooth-wide,
  root_boundary, envelope levels), jaw no_entry, pair checks; tests + 318 breakage entries (--check ok)); docs:
  decisions, phase5 §9, aligners.md, PLT-LENS-02/04, hazards H02/H13/H14, STATUS (requests ЗК-27, next step).
  Units (findings, lenses, serve, build, vocab_schema, case, review) 248 passed. Re-check agent RC5A launched
  (/tmp/p4scratch/recheck5a.md). Fresh demo /tmp/p5demo3 + viewer lens tests running (/tmp/p4scratch/p5_viewer_lens3.txt).
- 13:16 viewer lens tests 5 passed on /tmp/p5demo3 (fixes); package suite started 13:16 (/tmp/p4scratch/p5_pkg_r5a.txt)
- 13:35 re-check RC5A: 11 fixed, 4 partly; 8 new (2 major, 6 minor). Package suite of 13:16 stopped (tree changes again).
- 13:42 RC5A fixed (Д-186…Д-190): nulls pass scan-frame gates (held counts values only), named planner teeth with
  not_assessed.numbering held by number, numbers_withheld stop, scan_frames per jaw on page, late lens failure dropped,
  unnumbered tooth crown at arch, object flags/absent relations, words; 335 breakage entries (--check ok). Units 250
  passed; page 11 passed. Third check agent RC5B launched (/tmp/p4scratch/recheck5b.md). Fresh demo /tmp/p5demo4 +
  viewer lens tests running (/tmp/p4scratch/p5_viewer_lens4.txt).
- 14:35 RC5B fixed (Д-191…Д-195): breakage entries 346 (--check ok; the 27 moved entries rewritten, new: held_not_given
  lens+page, stops rows/level/page, not_requested, relations nearest/absent/other/covers, neighbour=absent, unnumbered
  absent object). LU browser test now holds held_not_given (photo fixture copy: one tooth's value undetermined).
  Units+page 262 passed. Runner B 42/51 (1 NOT CAUGHT, known). Next: LU test, fresh demo /tmp/p5demo5, whole viewer
  suite, package suite, repo tests, commits, lens-2 breakages: all Python entries + 17 new/changed page entries
  (/tmp/p4scratch/lens2_page_entries.txt) in /tmp/bk6.
- 16:45 COMMITTED AND PUSHED lens 2: case b862305, viewer 33e7646 (package 926 passed, viewer 32 on fresh demo
  /tmp/p5demo5 after the pristine fix, repo 124). Notes patient-avatar.md + index.md written. Report sent.
  Runners: /tmp/bk6A (Python 281, out bk6/lens2_py.txt), /tmp/bk6B (page 17, out bk6/lens2_page.txt).
  Lens 3 applied to the working tree from /tmp/l3repo (380 entries --check ok; 269 affected tests passed in scratch).
  Review agent R5C running -> /tmp/p4scratch/review5c.md.
