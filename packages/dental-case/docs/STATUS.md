# dental-case — status

Read this first in a new session, after the repository's `CLAUDE.md` and `docs/architecture.md`. Then the brief
(`docs/brief/patient-avatar-prompt-v1.0.md`), `docs/decisions.md` and the latest gate record.

## Phase

- **Phase 0** (study and decisions, no code): closed 25.11.2026 — `docs/gates/phase-0.md`.
- **Phase 1a** (case schema and parser, five read-only adapters, synthetic patient generator, every combination of
  modalities): closed 25.11.2026, confirmed by the user with П-1…П-7 accepted — `docs/gates/phase-1a.md`.
- **Phase 1b** (intake, orchestrator, roles, a page without network): closed 25.11.2026, confirmed by the user with
  П-8…П-15 accepted — `docs/gates/phase-1b.md`, design in `docs/phase1b.md`. Done 25.11: intake and its report
  (`intake.py`), roles (`roles.py`), the page (`page.py`), the clinician's declarations (`declare.py`), the derived
  manifest (`manifest.py`), the orchestrator (`orchestrate.py`), the locks (`locks.py`); the independent review
  (12 findings, 1 critical), its fixes, the re-check (10 new minor findings) and their fixes, among them case
  document 0.2.0 (the dentition stage per study).
- **Phase 2** (one coordinate system; the brief, section 12): closed 01.12.2026 under the user's standing
  instruction of 30.11 (`docs/decisions.md`: a gate closes on its criteria, the independent review and its
  re-checks) — `docs/gates/phase-2.md`; design and "as built" in `docs/phase2.md`; decisions Д-1…Д-45. Done: rigid
  transforms, the graph, the axis conventions and the parameter file (every bound unset); the mandible state and the
  day of each study declared; the registration of dental-ct's fusions (case document 0.4.0; the orchestrator's
  fusion step per scan visit; the tests with the real dental-ct on its own phantoms); the page; the independent
  review (4 critical, 8 major, 12 minor findings) and five rounds of re-checks by separate agents, the last two with
  no critical or major finding, everything fixed and held by a test and a breakage (190 of phase 2); glossary 0.4.0
  approved (276 terms). With the shipped parameters nothing is merged: every pair waits for the clinician (Д-31).
- **Phase 3** (the avatar and the clinician's review; the brief, section 12): design 01.12 (`docs/phase3.md`, decisions
  Д-46…Д-62). Done 01.12 (steps 1-5 of its order of work): the facts of what the modules give for display; case
  document 0.5.0 - the files for display (`views`: dental-ct's reports and the surfaces of its own `meshes`, a new
  command of the study step), the modules' own words (`module_notices`), the review slot; the confirmation queue
  (`confirmations.py`); the platform's review layer with its hash-chained journal (`review.py`) and its effects on the
  pairs and results; the scene of the 3D view (`scene.py`); the server `dentalcase serve` (`serve.py`, `cli.py`) with
  the access log (`access_log.py`); step 6: the viewer page `apps/patient-viewer` (three.js bundled, tested in a
  headless Chrome). Found after it and fixed (01.12, Д-63…Д-65): section 0 of `docs/phase3.md` had missed module words
  the results carry and the on-screen part of PLT-ING-04; case document 0.6.0 (`quality_check`). The scene's own
  tests (`test_scene.py`; Д-66: a CBCT's link names its module's withholding); `scripts/breakages_phase3.py`, 133
  breakages - its first run caught 113, the 20 others were controls no test held, each has its test now (Д-67). The
  independent review by a separate agent (19 findings) and its fixes (Д-68…Д-80): the queue's tools as the modules'
  own documents name them, every inconsistent pair asked its cause, a stale stop still stopping and asked again;
  dental-ct's report banners and disclaimers, its word on its validation and its renumbering proposal as codes (not
  asked); the MRI's red flags not assessed in its own words; the server serving views by their sha256, HEAD on the
  page only, strict bodies, a timeout, an access log of routes for every request; notes and study keys screened;
  the journal holding every stored version's head; the viewer showing the case again after a refusal that says it
  changed, drawing all of a scene or none, every result's mode, the evidence apart from the platform's outcome; 40
  new breakages (173). The re-check of those fixes by a separate agent (1 major, 12 minor findings, 5 nits) and its
  fixes (Д-81…Д-86): the note screen for every common date form, without refusing tooth lists; study keys screened as
  notes; every request answered and logged, a journal cut back refusing decisions; the scene of the day chosen; the
  evidence split into the modules' values and the platform's checks; a stale stop per kind with its answers; 32 new
  breakages (205). The checks before the gate added the viewer's test with dental-ct's output in clinical mode and its
  breakage (206). The final runs, in fresh copies of `5cf941b` and `66350d9`: the package suite 625 passed (every
  combination with it), the viewer's tests 16 passed (8 in headless Chrome), the repository tests 81 passed and 2
  skipped in the copy and 83 passed in the working tree, the breakages of phase 3 206 of 206, of phase 2 190 of 190, of
  1a 12 of 12, of 1b 51 of 51. Gate record `docs/gates/phase-3.md`: built and checked, **open until the formative check
  with the user at the workstation**; glossary 0.5.0 stays a draft until then.
- **Phase 4** (the face scan; the brief, section 12): design 01.12 (`docs/phase4.md`, decisions Д-88…Д-99), before
  any code. The user repeated the standing instruction on 01.12 after the report of phase 3: the formative check of
  phase 3 is deferred, not replaced (Д-87), and the work goes on. Built 01.12-02.12 (`docs/phase4.md`, section 9;
  decisions Д-100…Д-111): the package `packages/dental-face` (geometry-only import, the scale never assumed, counted
  quality facts, the two registrations, the synthetic head); case document 0.7.0 - dental-face's results through the
  adapter and the intake, `faces.py` (the registrations observed and derived: checks, identity, side, level, each
  scan's scale, its link, the contradictions), the review layer's face pairs, the queue, the capability rows, nine
  pending parameters (none set), the scene's placed and alone face scans, a face shown to the clinician and the
  assistant only; the viewer's approximate layer and the scan alone; the guard's rule and the repository test for face
  surfaces; `scripts/breakages_phase4.py` (121). The runs before the commits, on the working tree: the package suite
  722 passed (every combination with it), dental-face 97, the viewer's tests 22 (11 in headless Chrome), the
  repository tests 90; the texts of every earlier breakage script checked (15 moved with the code and were updated;
  every script has `--check` now). **02.12: the first run of the breakages** (116 of 121 caught) **and the
  independent review** by a separate agent: seventeen findings (R4-01…R4-17: one critical once any bound is set,
  five major, ten minor, one nit), every one confirmed and fixed - decisions Д-112…Д-125, `docs/phase4.md`
  section 10. What they changed, in short: no face scan is at the geometric level in this version and no check ever
  calls a face pair consistent (the clinician confirms every face pair); a face scan's scale has four states and
  is millimetres only where verified; dental-face 0.1.0.dev1 registers a patient's scan in the clinic's ID table
  (brief 4.4) and its result is taken only under the case's pseudonym; the size of a marked region is checked; a
  cycle through an approximate edge lowers no other edge; a registration that did not hold weighs nothing; a
  registration file that contradicts itself is refused; ten pending face parameters (none set). The runs on the
  working tree before the commits of the fixes: the package suite 787 passed (every combination with it),
  dental-face 157, the viewer's tests 27 (16 in headless Chrome), the repository tests 98; `breakages_phase4.py`
  holds 199 (texts found; the earlier scripts' texts found too). **02.12-05.12: the re-check of the fixes** by
  another separate agent (its own copy of `c0e79da`): 13 of the 17 fixed, 4 partly (R4-02, R4-03, R4-05, R4-16),
  one new major finding (RC4-01: a head exported in centimetres, declared in millimetres, read «mm, verified» for
  its other states and after any stop of its pair) and ten minor ones (RC4-02…RC4-11), no path to a geometric face
  edge or a «consistent» face pair - each reproduced and fixed, decisions Д-126…Д-137: the scale is its surface's,
  shared by the surfaces of one unit, and no stop raises it; a pair of two face scans is one pair either way round,
  stopped as a whole; a check that failed stops its pair and dental-face is asked again; one surface in two
  studies is a contradiction; dental-face's engineering ratio waives no question (an eleventh pending parameter,
  `face_mirror_max_cost_ratio`); the adapter refuses a cost the fit's numbers do not give and an id that could
  spell a date; dental-face 0.1.0.dev1 imports one scan once and under one patient, reads its tables as written
  and leaves nothing when refused (Д-128, Д-129; ЗК-22, ЗК-23 to the other modules, not sent); the guard refuses
  archives and a face surface touched by hand (Д-136); the source of the region checked against PubMed (Д-130).
  The runs on the working tree before the commits of these fixes: the package suite 801 passed without the slowest test, then the face and adapter tests 264 and that test (every combination) 1 after the last fix, dental-face 253
  with the anchor contract (numeric warnings as errors), the viewer's tests 27 (16 in headless Chrome), the repository tests
  124; `breakages_phase4.py` holds 286 (texts found; phase 3's moved with the code). **05.12: the final runs** in
  fresh copies of `0b34a71`: the package suite 806 passed (a fresh cache, every combination with it), dental-face
  253 with the anchor contract, the viewer's tests 27, the repository tests 122 and 2 skipped in the copy and 124 in the working tree at `5fbd444`; the breakages of phase 4 286 of 286 (282 on `0b34a71`, the four others on `5fbd444`), of phase 3 206 of 206 and of phase 2 190 of 190 (on `7035873`), of 1b 51 of 51 and of 1a 12 of 12 (on `5fbd444`). Gate record `docs/gates/phase-4.md`: **closed on the synthetic head**
  (Д-138: the gate's number is the tests' bounds at the head's known transform, measured; Д-139: the user's own
  test scans wait for the user's decision, not run).
- **Phase 5** (the lenses; the brief, section 12): design 05.12 (`docs/phase5.md`, decisions Д-140…Д-147), written
  beside the final runs of phase 4, before any code. Built 05.12 (steps 1-4 of its order of work): the finding record
  in the case document (0.8.0, `findings`; the contract `findings.yaml` 0.1.0 - the values of dental-ceph, dental-ct,
  dental-seg, dental-photo and dental-tmj-mri that lens 1 asks for, each as its module gave it, a value only where the
  module's own status says it gave one, read by the adapter with the file, which is refused when its findings are any
  the case could not hold); the lens framework (`dentalcase.lenses`: a specification file and a pure function of the
  stored case; `dentalcase lens`, `GET /api/lenses`; three parts, a closed list of reasons, each study's day and
  mandible state, the scene's layers; a lens's error said as its own failure); the draft problem list (a module verdict
  its module enables with approved thresholds and whose result holds - none today, «немає затверджених правил» -, the
  clinician's `lens_entry` decisions with their state and what withholds the results they rest on); lens 1, general
  orthodontics with the inventory of teeth across modalities (`docs/lenses/orthodontics.md`, O-1…O-16); the viewer's
  lens tab; glossary 0.7.0 draft (its lens terms `proposed`); `scripts/breakages_phase5.py`. **05.12: the independent
  review** by a separate agent: twenty findings (R5-01…R5-20: one critical - the inventory and a question showed tooth
  numbers that should be hidden: without the clinician's declarations, of a result its module defers whole, and
  numbers dental-ct withholds -, twelve major, seven minor), every one fixed and held by a test and a deliberate
  breakage - decisions Д-148…Д-162, `docs/phase5.md` section 8. **05.12: the re-check** by another separate agent: of the review's twenty
  findings ten fixed and ten partly; sixteen new ones (RC5-01…RC5-16: one critical - the page drew the values a
  reason holds back, with their tooth numbers, under «значення, яких модуль не дав» -, four major - a lens of a newer
  version of the case drawn against the page's older one, dental-ct's eruption verdicts read by the wrong reader,
  dental-ceph's classes refused, controls no breakage of the review caught - and eleven minor, two of them questions
  for the user answered under the instruction: every value of a cephalogram waits for its study's habitual occlusion
  (Д-174), and a tooth dental-ct says missing in a segment whose numbering it withholds is held back (Д-168)), every
  one fixed and held by a test and a deliberate breakage, and two parts of the brief it noted as not built (each
  finding's link level, a click on a finding opening its evidence) built - decisions Д-163…Д-176;
  `scripts/breakages_phase5.py` holds 228 (texts found, syntax holds: `--check`). The runs on the working tree before the
  commits: the package suite 896 passed (every combination with it), then - after the last change of the lens, each
  study's links - its lens, server, findings and vocabulary tests 131; the viewer's page tests 11 and its four lens
  tests in headless Chrome; the repository tests 124. **05.12: the breakages of lens 1** in fresh copies of its
  commits: of the Python entries 175 of 177 caught on `10b7ec1`, the two not caught fixed in `c6e9ec1` (a test that
  holds the check of a value its contract does not take; one check, not two) and their entry caught there; the page's
  51 on `a0b264b`: 50 caught, the one not caught (an entry offered on a question no result answers - every question
  of the demo has results) caught since by lens 2's browser test. **05.12: lens 2, aligners**
  (`docs/lenses/aligners.md`, A-1…A-5; Д-177…Д-179; `docs/phase5.md`, section 9): case document 0.9.0 (a pair of teeth,
  `tooth_pair`, by its module's two numbers); the findings of dental-seg's crown per tooth (its parts given or not, its
  flags, the objects it relates to a tooth and those it relates to none, a tooth without a number at its arch, its
  contacts), dental-ct's interdental table and its planner file in a scan's frame (a point given or not, never its
  coordinates); a value in a scan's frame shown only where the registration it rests on stands, its scan's jaw placed
  through that registration's own CBCT and its tooth placed - each tooth shown with its registration's marks and move,
  each file's jaws with their links and what stops them; a value counted apart from a finding without one; one lens
  shown at a time (`GET /api/lenses?lens=<id>`); the page's pair of teeth and a file's scan links per jaw. Its
  independent review (R5A-01…R5A-15: one critical - a second CBCT's planner file shown under a scan another CBCT's pair
  placed -, six major, eight minor), the re-check of its fixes (RC5A-01…RC5A-08: two major, six minor) and a third
  check (RC5B-01…RC5B-05: one major, four minor): each finding fixed and held by a test and a deliberate breakage
  (Д-180…Д-195); the server test of an entry on the aligner lens found that the case schema took a lens entry on the
  first lens alone (the entry broke the case) - fixed and held. `scripts/breakages_phase5.py` holds 346 (texts
  found, syntax holds). The runs: on the working tree before the commits, the package suite 926 passed (every
  combination with it), the viewer's 32 in headless Chrome on a fresh demo case, the repository tests 124. Commits
  `case:` b862305, `viewer:` 33e7646. Lens 2's breakage run (fresh copies of 33e7646): Python 279 of 281 caught, the
  page 17 of 17 - the two not caught are held by new tests (Д-207). **05.12: lens 3, brackets** (`docs/lenses/brackets.md`, B-1…B-4; Д-196…Д-210;
  `docs/phase5.md`, section 10), in the working tree: case document 0.10.0 (an entry on the bracket lens); the findings
  of dental-ct's parallelism, root proximity and mini-screw sites per pair of neighbouring teeth (one function reads
  every table per pair, the interdental one as before: each value with the entry's own marks named by table and level,
  its suspicion; its verdicts as they stand), a tooth's axis and crown tip given or not and its envelope in the CBCT's
  frame, dental-seg's zenith and landmarks (an empty list no value: request ЗК-28); a site outside the alveolar process
  not in v1. Its independent review (R5C-01…R5C-14: three major, eleven minor) is fixed in the working tree
  (Д-199…Д-203): a graded verdict enters the draft list only with a result its module flags (`flagged` in the
  contract); a jaw a per-jaw source does not cover is said in every lens (`jaws`: dental-ct's own word that a jaw is
  out of its field, a jaw no scan result of the case covers); a width between a molar whose number dental-ct withholds
  is held back; dental-ct's tables read with the marks above them, a malformed value one finding, the suspicion on the
  values it concerns, a pair one table lists and another leaves out, a bone level left out, a landmark's reasons and a
  signed value's sense said (requests ЗК-29, ЗК-27 extended). Its re-check (RC5C-01…RC5C-09: four major, five minor;
  R5C 13 fixed, 1 partly) - each fix of the code held by a test and a breakage entry, two of them words (Д-204…Д-207):
  a planner file says its jaws by its study's analysis; a
  transverse width left out of a jaw dental-ct gives is said (request ЗК-30); a third molar's class and depth are held
  back with its second molar's number and never enter the draft list by themselves; a dental-ct value with a unit is a
  number or the platform's refusal; the suspicion goes with a value below the resolution alone; the coordinate checks
  can fail. A third check (RC5D-01…RC5D-08: one major, seven minor; RC5C 7 fixed, 2 partly; lens 2's two entries now
  caught) - fixed (Д-208…Д-210): every value of dental-ct's is a number, a point or the platform's refusal, in the
  extractor and the parser; a refused analysis, a jaw no scan covers in O-16 and a third molar without its class said
  (request ЗК-31). The runs on the working tree before its commits: the package's tests 955 passed with the slowest
  left out, the slowest (every combination) passed in a whole run its time limit cut off at 93 % with no failure, the
  viewer's 33, the repository's 124. Commits `case:` e87b317, `viewer:` 24aff6e. Its breakage run (the 113 entries
  new or changed since lens 2, in two fresh copies of 24aff6e): 113 of 113 caught. **05.12: lens 4, implantology and
  augmentation** (`docs/lenses/implants.md`, I-1…I-6; Д-211…Д-214; `docs/phase5.md`, section 11), in the working tree:
  case document 0.11.0 (an entry on the implant lens; the structures `implant_sites`, `sinus_canal`); dental-ct's sites
  of missing teeth by the missing tooth's number and its roots' relation to the sinus and the canal, dental-seg's
  saddles (an empty list no value: request ЗК-34); bone density, a site's neighbours (ЗК-32), the mucosa's thickness,
  the target crown, a defect's geometry and volume and the sinus's septa, membrane and volume not in v1; a site
  dental-ct does not give said (ЗК-33). Its 39 breakage entries tried one by one in a copy: 38 caught at once, the one
  not caught (I-1's declarations: the gate of a tooth's number held the same values) caught after its test was made to
  tell a waiting source from a held tooth; the self-check found three more things, fixed before the review: a root
  dental-ct relates to nothing is said with its relation, the contract's source of a site's flag was untrue (dental-ct
  raises a note for every site with a length: Д-214, every `flagged` list now held to its `collect_flags` by a
  repository test), the specification named a layer of the canal the scene has none of. **The independent review**
  (R5E-01…R5E-14: one critical - a site in a quadrant whose numbering dental-ct withholds shown by its number -, seven
  major, six minor) - fixed (Д-215…Д-219): a site rests on its quadrant's numbering and on its jaw's teeth being
  numbered; I-3's occlusion only from habitual occlusion; a tooth outside dental-ct's roots' scope and an absent third
  molar said; a site's space said as dental-ct's share of the gap; the available length with its unit; dental-seg's
  ridge and its own reasons; saddles by dental-seg's own two numbers; one verdict one item; the words of what each lens
  does not assess in the glossary (all lenses); requests ЗК-35 and ЗК-34 extended. **The re-check** by another agent
  (R5E 13 fixed, 1 partly; RC5E-01…RC5E-07: two major, five minor) - fixed (Д-220, Д-221): a jaw one of whose numbers
  dental-ct's numbering checks limit holds all its sites; the teeth it left unnumbered said in I-1, I-2 and I-6; a
  site's quadrant from its own number; a breakage entry that broke the wrong thing corrected; words; request ЗК-36.
  The new and changed breakage entries tried one by one in a copy of the working tree: all caught (the page's and the
  repository test's left to the run of the copies). The runs on the working tree before its commits: the package's
  tests 971 passed with the slowest left out and the slowest (every combination) passed alone, the viewer's 34 (the
  browser's in headless Chrome, on a demo case made anew), the repository's 125; `breakages_phase5.py` holds 524 (texts
  found, syntax holds). Commits `case:` 1a6a719, `viewer:` 45f0c51, `root:` 52f8445 (the repository test that holds
  each `flagged` list to dental-ct's `collect_flags`). **06.12: its breakage run** (the 90 entries new or changed since
  lens 3, in two fresh copies of 52f8445): 90 of 90 caught, each by its own test. **06.12: lens 5, prosthodontics**
  (`docs/lenses/prosthodontics.md`, P-1…P-6; Д-222…Д-225; `docs/phase5.md`, section 12), in the working tree: case
  document 0.12.0 (an entry on the prosthodontic lens; the structure `restorations`); dental-ct's crowns, bridges and
  implants, its crown, root and bone values per tooth with their definitions as codes and its crown tip's distance to
  its jaw's plane, dental-seg's Kennedy class, surveying, denture landmarks (an empty list no value: ЗК-37), vibrating
  line and preparations; which teeth could bear a prosthesis, the interalveolar distance and the target state not in
  v1; requests ЗК-37, ЗК-38. The self-check: the contract's `lens` column held to the lenses by a test (it was short of
  lens 1's O-14 and lens 3's B-1). Its breakage entries tried one by one in a copy: 68 of 69 caught at once - the one not
  caught (a value under a not-assessed mark) caught after its test planted one, and one caught only by the lens
  failing (P-3 left without a source) rewritten to break what it names. **The independent review**
  (R5F-01…R5F-16: two critical - an absence shown in a segment whose numbering dental-ct withholds; the interalveolar
  distance defined in the page's words without a source -, five major, seven minor, two nits) - fixed (Д-226…Д-230):
  an absence rests on its segment's numbering; a value dental-ct measured against the opposing jaw's plane waits for
  habitual occlusion in every lens; the interalveolar distance defined nowhere (its definition asked of the user); a
  module's `not_requested` is its own word unless it names an option the platform's step does not pass; a tooth's bone
  reason, the Kennedy class's assumptions in dental-seg's words; a restoration whose teeth cannot be read refused, an
  implant's measurements held with it; the definitions held to dental-ct's own numbers; breakage entries for every
  control. **The re-check** by another agent (R5F 13 fixed, 3 partly; RC5F-01…RC5F-07: three major, three minor, a
  nit; lenses 1-4 unchanged on the synthetic case and the phantoms) - fixed (Д-231…Д-233): a number dental-ct marks on
  any of a tooth's values held in every question whichever table names it, read a second time from the findings (the
  adapter already lists such a tooth in `numbering_withheld`, which every question reads: the third check showed the
  defect the re-check saw only on a document the adapter never writes); the inventory of teeth holds as every
  question does; every value of a jaw whose plane dental-ct borrows waits for habitual occlusion but what it takes from
  its segmentation alone (request ЗК-39); a restoration of a partly unnumbered jaw held with the label; the
  definitions test holds each definition's presence and the tip's sign to dental-ct's frames; words. **The third
  check** by another agent (RC5F 5 fixed, 1 partly, RC5F-02's premise unreachable; RC5G-01…RC5G-08: seven minor, a
  nit; lenses 1-4 unchanged as built, O-16 holding more where a numbering check or a label holds an absence) - fixed
  (Д-234): RC5F-02's record corrected and tested as the adapter writes the mark; a tooth in a scan's frame placed only
  beside a value every gate lets through; the apex and a structure's distance at it shown from a borrowed jaw (the
  segmentation's own); a crowned tooth's values held with its held crown; the stored document's parser screens codes
  and a module's words, and repeats nothing in its problems; tests and entries for three untested controls; words.
  Two entries of phases 3 and 4 that no longer found their text (the builder's list of earlier schemas, two lines
  since lens 1) brought to it and tried: caught. **Before the commits**: the package 996 passed without its slowest
  test and the slowest (every combination) passed (1 h 46 min); the viewer 35 passed (its browser tests in headless Chrome on a
  fresh demo case); the repository 125 passed. The new or changed breakage entries (170 of 665 since 71d2c72: 169 of
  the code, 1 of the page) each tried one by one in a copy of the working tree: 169 caught at once, each by its own
  test; one (a crowned tooth's values held without the label that holds its crown) not caught - caught after the
  planner file's test held its crown by a label too. Commits `case:` 7d523e1, `viewer:` 4f2e602. **06.12: its breakage
  run** (the 170 entries new or changed since lens 4, in two fresh copies of 4f2e602, each with a cache of its own):
  170 of 170 caught. **06.12: lens 6, endodontics and restorative dentistry** (`docs/lenses/endodontics.md`, E-1…E-7;
  Д-235…Д-238; `docs/phase5.md`, section 13), in the working tree: case document 0.13.0 (an entry on the endodontic
  lens); dental-ct's root-canal filling finding, its pulp (its volume, the end of the visible canal, whether it was
  found - an experimental sign of research mode) and its darker zone near the apex (research mode alone, experimental),
  its apex given or not; the inventory of teeth as lens 1's O-16; caries, a crown's visible defects, the number of
  canals and the working length not in v1; fixtures of dental-ct's own phantom with its pulp labelled, analysed in both
  modes (`dental-ct/pulp/`); request ЗК-40. The self-check (Д-237). **The independent review (R6-01…R6-13: 0 critical,
  3 major, 10 minor; Д-239…Д-248)**, each fix of the code held by a test and a breakage entry: the pulp fixtures renamed as
  dental-ct's other variants (`pulp/<mode>/analysis.json` - the adapters' test failed on them); a listed value one of
  its words alone and a value said as given or not a truth value alone, at intake and by the parser (`truth: true` on
  34 rows of the contract); dental-ct's experimental signs from a result in research mode alone; the sign near the
  apex waiting as a whole with a borrowed plane, its reason recorded (dental-ct's protective filter); the apex said
  with the count of its apices; dental-ct's own limit - a post not told apart - said with a filling in the root; its
  root-filling kind read among the restorations too; a canal's end past the mean apex said; the pulp's definitions held
  to dental-ct's phantom (a repository test); a page test with a sign and a filling; wording. **The re-check (RC6: 11 of
  R6 fixed, 2 partly; RC6-01…RC6-05: 2 major, 3 minor; Д-249…Д-252)**, fixed: the parser's forms of a value asked before
  dental-ct's units, every row of one form marked; a sign from a jaw with no plane at all shown, said with dental-ct's
  filter not applied; the crown's dense material and a canal's end below the resolution said with what they are, on
  the page too; the records brought to what was done. **The third check (RC6C: 5 fixed, 2 partly; RC6C-01…RC6C-05:
  1 major, 4 minor; Д-253…Д-255)**, fixed: the crown's dense material said with what dental-ct's rule decided and that a
  root filling under its minimum is not excluded - never «no root filling»; three forms of a value (`given: true` - true
  or none - on 40 rows, `truth: true` on whether the pulp was found, `none: true` on 18), every row of the contract
  classed by a test; the no-plane tests planted as dental-ct's teeth.py writes a tooth with no frame (on the whole
  phantom: a state no run of it writes - on its own analysis with no plane since lens 7, Д-268); Д-242 reworded. **Before the commits** (06.12):
  the package 1013 passed without its slowest test and the slowest (every combination) passed (2 h 8 min); the viewer
  37 passed (its browser tests in headless Chrome on a fresh demo case); the repository 126 passed (the fixtures made
  anew by the modules' own commands among them). The new or changed breakage entries (114 of 763 since 35bc1ca), each
  tried one by one in a copy of the working tree: the 112 of the code and the page caught, each by its own test; the 2
  of the fixtures - held by the repository's tests - left to the run after the commits. Commits `case:` 430b436,
  `viewer:` b7ab279, `root:` 5ebf17d. **06.12: its breakage run** (the 114 entries new or changed since lens 5, in two
  fresh copies of 5ebf17d, each with a cache of its own): 114 of 114 caught; the 2 of the fixtures, tried there first,
  seen in a copy to pass unbroken and to fail for their own reason (a pulp's volume against the phantom's labelled
  voxels; the clinical fixture's keys when it is made in research mode).
  **06.12: lens 7, oral surgery** (`docs/lenses/surgery.md`, S-1…S-6; Д-256…Д-259; `docs/phase5.md`, section 14), in the
  working tree - the first of «the rest» of Р-5 (Д-256: oral surgery, preparation for orthognathic surgery,
  periodontology, gnathology and the TMJ, paediatric dentistry; aesthetics with the target state in phase 6): case
  document 0.14.0 (an entry on the oral surgery lens); the inventory of teeth as O-16; dental-ct's eruption table read
  by one function for O-11, S-2 and S-3 - a tooth's depth below its plane and its status, a third molar's angle against
  its second molar (read from now on, its definition held to dental-ct's numbers and its sign to its Winter classes),
  its Winter class and Pell and Gregory depth, every third molar said (one listed without its values, one not listed,
  an entry that is no entry); dental-seg's eruption; each root's distance to the canal or the sinus as lens 4 reads it,
  with the brief's words beside the canal - not for planning surgical guides - on S-4 and on lens 4's I-1 and I-2; the
  roots counted, each tooth's root length and the roots' proximity; the class against the ramus, a root's shape,
  pathology around a tooth and an extraction's difficulty not in v1. The self-check (Д-259). **The independent review
  (R7-01…R7-09: 0 critical, 1 major, 4 minor, 4 nits; Д-260…Д-263)**, each fix of the code held by a test and a breakage
  entry: S-2 reads every tooth's crown tip against its plane (it was silent on the teeth the eruption table does not
  list); a third molar's angle, class and depth - dental-ct's in a jaw's own plane alone - said and standing when a
  borrowed plane leaves them out (its tests planted then in states dental-ct cannot write either: Д-264); the canal's
  uncertainty band said as not given (S-4, I-1, I-2) and each draft list item shown with its question's words; wording
  and records. **The re-check (RC7: R7's fixes but R7-03's, partly; RC7-01…RC7-05; Д-264…Д-267)**, fixed: the tests on
  three analyses dental-ct makes itself of variants of its phantom (`dental-ct/third_molars`, `borrowed`, `no_plane`:
  a third molar without its second molar, a lower jaw that borrows the upper's plane, no plane at all - made anew and
  held to their states by the repository's test), the plants gone; a root's distance dental-ct measures from the whole
  tooth where it has no crest said beside it (request ЗК-41); a jaw whose plane it borrows - no transverse table - said
  with why and standing; the records, an entry's name and the repository's test of the angle's sign (from dental-ct's
  own classes). **The third check (RC7C: the re-check's five fixed; RC7C-01…RC7C-06: 0 critical, 2 major, 4 minor;
  Д-268…Д-271)**, fixed: lens 5's and lens 6's borrowed-plane and no-plane tests on dental-ct's own analyses
  (`dental-ct/borrowed` made anew with the pulp labelled and 26 missing; two tests keep a planted flag, said so - a crown
  in a borrowing jaw, which dental-ct's dentition check blocks as a germ, and a planner file of one), the assertion of a
  borrowing jaw's absences gone; the airway's level named with its plane, the lower jaw's held as an occlusal value
  (lens 1's O-13; request ЗК-41 (c)); the whole tooth said per tooth and a jaw with no plane at all said why, each held
  by its test; the other lenses' specifications and the records. **Before the commits** (07.12): the package 1030
  passed without its slowest test and the slowest (every combination) passed (2 h 5 min); the viewer's 38 tests: 37
  passed in one run (its browser tests in headless Chrome on a fresh demo case) and the three-parts test - which still
  expected a draft list entry without its question's words (R7-04) - passed alone after it was brought to them; the
  repository 127 passed (the fixtures made anew by the modules' own commands among them). The new or changed breakage
  entries (103 of 830 since 172c1db: 93 of the code, 4 of the page, 6 held by the repository's tests), each tried one
  by one in a copy of the working tree: 103 caught, each by its own test (one - a root's closest point read - stopped
  first at another test of its file and was tried again against its own: caught); the 6 of the repository in a copy
  of it, its two tests seen there to pass unbroken. Commits `case:` 8898ec9, `viewer:` ab93fe9, `root:` fe7ebd3.
  **07.12: its breakage run** (the 103 entries new or changed since lens 6, in two fresh copies of fe7ebd3, each with a
  cache of its own): 103 of 103 caught.

## What exists

- The case document: schema, parser, closed vocabularies, builder with a version store (`src/dentalcase/`).
- Adapters of dental-seg, dental-ct, dental-ceph, dental-tmj-mri, dental-photo; copies of their schemas held to the
  originals by `tests/test_case_contracts.py` in the repository.
- The capability matrix in machine form and its evaluation; the status map; validation records (empty); build
  profiles.
- The synthetic patient generator; module-output fixtures made by the modules (`scripts/make_module_fixtures.py`).
- Phase 1b: intake (a type from the content, one fate per file, batches, no original name in the report, the
  assistant's answers only with the clinician's confirmation), declarations (one source of truth, the stage and the
  age per study), the orchestrator (dental-ct `confirm-age` and `analyze --mode research` on phantom studies only,
  dental-ceph `measure`, dental-seg `predict --dentition` with a registered model; explicit states; idempotent;
  every CBCT of a case with a sign of a clinic study stopped), the page with the steps and their states.
- Phase 2: `frames.py`, `conventions.py`, `params.py` with `params.yaml`, `registration.py` (observations, checks,
  side, identity, levels, links, the tooth map, the registrations' contradictions, the layers on a day), the
  orchestrator's fusion step, the page's part for them; `scripts/make_phantom_scans.py` (dental-ct's own phantoms and
  scans of them with dental-seg's own documents).
- Phase 3: `views.py`, `review.py`, `confirmations.py`, `scene.py`, `access_log.py`, `serve.py`, `cli.py`
  (`dentalcase serve`, `dentalcase verify-logs`); glossary 0.5.0 draft (its new terms `proposed`);
  `scripts/make_demo_case.py` (a synthetic case the modules made, to open in the viewer); the viewer
  `apps/patient-viewer` (its own README).
- `docs/hazards-inherited.csv`: the 111 hazards of the module registers with the platform's control for each.
- Phase 4: `packages/dental-face` 0.1.0.dev1 (its own README: the registered import `dentalface import --ids`,
  the two registrations, the synthetic head); `faces.py`; the adapter and the copies of dental-face's two result
  schemas; `tests/phantom_faces.py` (the heads the tests make with dental-face's own commands, among them the scan
  of another visit that fits within every bound); `scripts/breakages_phase4.py`; glossary 0.6.0 draft (its terms
  of phase 4 `proposed`, among them the reworded identity check of a face pair and «масштаб заявлено — зубами не
  підтверджено»); the demo case with three face scans; the viewer's face layers.
- Phase 5: the finding record in the case document (0.11.0, `findings`; `findings.py`, the contract `findings.yaml`);
  the lenses (`lenses/__init__.py`, `lenses/orthodontics.yaml`, `lenses/aligners.yaml`, `lenses/brackets.yaml`,
  `lenses/implants.yaml`;
  `dentalcase lens`,
  `GET /api/lenses?lens=<id>`); the clinician's `lens_entry` decisions; the viewer's lens tab; glossary 0.7.0 draft (its
  lens terms `proposed`); `scripts/breakages_phase5.py`.
- Tests: see the latest gate record (`docs/gates/phase-4.md`, "Commands and results").

## Open questions (all for the user)

- Р-4: who the regulatory consultant is and when. Р-7: phone model; whether a face scan with lip retractors is
  acceptable; the MetiSmile export formats the clinic uses. Р-10: Mac model and year, memory, acceptable time per
  case. Р-13: whether «Цифровий пацієнт» is the final product name.
- Approval to read primary sources with WebFetch (literature of step 0b was checked from abstracts only).
- A secret key for the heads of the review journal and the access log (dental-photo signs its head with an HMAC under
  its store's key): where the clinic keeps keys. Until then the chains show an edit or a cut, not a whole rewrite.
- The numbers [PARAM] of phase 2 (`src/dentalcase/params.yaml`): none is set (no source, brief rule 4); until the
  clinician's confirmations of phase 3 or a set bound, nothing is merged.
- Contract change requests to the modules: ЗК-01…ЗК-41 (`docs/phase0/step0a-report.md`, section 3;
  `docs/decisions.md` for ЗК-17…ЗК-41: ЗК-24 dental-seg's empty contacts, ЗК-25 dental-ct's centre of resistance left
  out without a reason, ЗК-26 dental-seg's relations of objects to teeth, ЗК-27 dental-ct's neighbouring pairs left out
  of its tables - its mini-screw sites' scope and the pairs its root proximity drops included -, ЗК-28 dental-seg's
  empty landmarks, ЗК-29 dental-ct's bone level left out near the apex, ЗК-30 its transverse width left out, ЗК-31 its
  third molar's class and depth left out, ЗК-32 the teeth an implant site lies between, ЗК-33 a missing tooth it gives
  no site and a sinus floor not reached, ЗК-34 dental-seg's empty saddles and what their two numbers are, ЗК-35
  dental-ct's distance to the canal beyond the end of a site's bone, ЗК-36 its teeth outside the scope of its roots'
  relation, ЗК-37 dental-seg's empty denture landmarks, ЗК-38 dental-ct's implant site, a crown-root ratio without a
  reason and a root count that is its default, ЗК-39 its values from a borrowed plane left unmarked and a restoration's
  ring's unnumbered labels, ЗК-40 why a tooth has no root-canal filling or sign near the apex, a root filling's extent
  left unmarked where its kind is limited, the pulp's visibility per tooth in clinical mode, a post not told apart
  written in its output as its R-END-01 asks, and a canal's end past the mean apex written signed, ЗК-41 a distance it
  measures from the whole tooth for want of a crest left unmarked, a borrowed plane among the reasons ЗК-30 and ЗК-31
  ask for, the plane its airway's level is measured against unnamed, and a crowned tooth in a jaw that borrows its
  plane counted a germ by its dentition check, blocking the result without an age). None is sent yet:
  they go to the modules' own chats (Р-8).
- Phase 5, recorded under the standing instruction, each for the user to change: the specification of the general
  orthodontic lens (`docs/lenses/orthodontics.md`, Д-144); which of a cephalogram's measurements do not depend on the
  mandible's position (until named, every value of a cephalogram waits for its study's habitual occlusion, Д-174);
  whether a tooth dental-ct says missing is held back with the segment whose numbering it withholds or with the whole
  jaw (now the segment, Д-168); whether a classification an approved rule gives enters the draft list whatever its
  class (now it does: the platform judges no class, Д-166); the specification of the aligner lens
  (`docs/lenses/aligners.md`, Д-177): its inputs as the modules give them, the planner's coefficients and limits per
  aligner no finding (Д-3, still `pending`, each with the user's source to check); whether the platform's dental-seg step
  should ask for its crown meshes (`--crowns`: meshes from its unreviewed labels; until then A-1's crown mesh is never
  given in a case the platform runs, said as the platform's own `not_requested` - Д-194); the specification of the
  bracket lens (`docs/lenses/brackets.md`, Д-196): its inputs as the modules give them, «опора» read as the mini-screw
  sites between the roots dental-ct measures, a site outside the alveolar process not in v1; which results of a graded
  verdict are a problem (now those its module's own flags raise: proximity attention and critical, the papilla's high,
  no mini-screw site - Д-199); whether a jaw's transverse widths are held back with a molar whose number dental-ct
  withholds (now they are, stricter than the module - Д-201); whether a third molar's Winter class and depth may
  enter the draft list by themselves (now not: dental-ct flags them only inside its «unerupted» flag - Д-204); the
  specification of the implant lens (`docs/lenses/implants.md`, Д-211): one lens for implantology and augmentation,
  its inputs as the modules give them, what it cannot assess named directly; which site's available length is a
  problem (now none: dental-ct's note on every site with a length selects none - Д-214); whether a site is held back
  with its quadrant's numbering, with a jaw dental-ct's numbering checks name and with a jaw it left partly unnumbered
  (now it is - Д-215, Д-220); the words of what
  each lens does not assess in this version (`lens_nv_*`, proposed - Д-217); the specification of the prosthodontic
  lens (`docs/lenses/prosthodontics.md`, Д-222): its inputs as the modules give them, which teeth could bear a
  prosthesis, the interalveolar distance and the target state not in v1; whether the platform should give the
  interalveolar distance at all, and if so its definition, its source and the jaw relation it is measured in (now it is
  defined nowhere - Д-227); whether a value dental-ct measured against the opposing jaw's plane waits for habitual
  occlusion in every lens (now it does, every value of such a jaw but its segmentation's own - Д-226, Д-232); whether
  an absence waits for a numbering check of its jaw and for its jaw's teeth being numbered (now it does, in every
  question and the inventory - Д-231); the specification of the endodontic and restorative lens
  (`docs/lenses/endodontics.md`, Д-235); whether a sign near the apex from a jaw with no plane at all is shown, said
  with dental-ct's filter not applied (now it is - Д-249); the lenses after lens 6 and their order - oral surgery,
  preparation for orthognathic surgery, periodontology, gnathology and the TMJ, paediatric dentistry; aesthetics with
  the target state in phase 6 (Д-256); the specification of the oral surgery lens (`docs/lenses/surgery.md`, Д-257);
  whether the airway's level measured against the lower jaw's plane waits for habitual occlusion (now it does - Д-269).

## Next step

Phase 5, the lenses, in the order of decision Р-5: general orthodontics (with the inventory of teeth across
modalities; built, reviewed and re-checked) → aligners (built, reviewed and checked twice again - section "Phase") →
brackets (built, reviewed and checked twice again, in main; its 113 breakages caught) → implantology and
augmentation (built, reviewed - R5E -, re-checked - RC5E -, in main; its 90 breakages caught) → prosthodontics
(built, reviewed - R5F -, re-checked - RC5F -, checked a third time - RC5G -, in main; its 170 breakages caught) →
endodontics and restorative (built, reviewed - R6 -, re-checked - RC6 -, checked a third time - RC6C -, in main; its
114 breakages caught) → the rest (Д-256): oral surgery (built, reviewed - R7 -, re-checked - RC7 -, checked a third
time - RC7C -, in main; its 103 breakages caught) → preparation for orthognathic surgery (next) → periodontology → gnathology and the TMJ → paediatric dentistry; aesthetics in phase 6. Each: a one-page specification (the questions, the data it needs, its findings, what it cannot assess,
the source of each norm) recorded as a decision under the standing instruction → code → tests; a lens reads the case
document only and has no thresholds of its own (brief, section 6).
For the user to decide, none of it blocking (`docs/decisions.md`, Д-112…Д-117, Д-133, Д-135): whether a face link
may ever be geometric (it needs a tooth-by-tooth comparison no module gives today); who may declare a scanner's
calibration (now the clinician alone) and in which units (now millimetres alone); the largest share of a face that
is still «лоб і глабела», the floor of a fit's stability (a forehead's is 0.037 on the synthetic head), the bound on
the mirror's cost ratio and the other eight face parameters, each with its source; the comparison of every module's
pseudonym with the case's (phase 7).
Open beside it: the user's own test scans of a face (phase 4, Д-139: on the user's decision, on the clinic computer
alone); the formative check of phase 3 with the user at the workstation (`docs/gates/phase-3.md`, "The
formative check"; deferred by the user's instruction of 01.12, Д-87) - each of its findings becomes a decision and a
fix, and glossary 0.5.0 is approved after it. Still open with the module chats: ЗК-01…ЗК-41, none sent (ЗК-22: refuse an ID table whose first line is not its header; ЗК-23: append a row on a line of its own; ЗК-18: a
dental-ct command that checks a phantom record without analysing the volume; ЗК-19: an STL scan's document as dental-ct
can read it; ЗК-20: tell a tooth missing from one out of a partial field of view; ЗК-21: dental-ct's section images
from `analyze`, or a slice export, for the CBCT's 2D view). dental-seg needs model weights to run `predict` (none are
in git): its step is `blocked: no_registered_model` until the user's registered weights are there. The tests run the
real dental-ct: `DENTAL_CASE_PHASE2_CACHE=<folder>` keeps the made scans and cases between runs (the deliberate
breakages need it; a folder made by another `make_phantom_scans.py` is refused); the viewer's browser tests need
Playwright and Chrome (system `python3`): run them with the workspace's interpreter (`.venv/bin/python -m pytest
apps/patient-viewer/tests`) - their browser checks start the system `python3` found on the path, and the face tests
start `dentalface` from beside the interpreter (under the system `python3` they error: 07.12). A whole run keeps every
test's folder until it ends: give it
`-o tmp_path_retention_policy=failed` (a passed test's folder removed) - without it the package's run beside a
breakage trial filled the disk (29 GB, 06.12). Run the breakages in a copy of the tree, never in the working tree, and stop
them only with Ctrl-C (SIGINT); to see whether a script's texts still apply, give it `--check` (it changes and runs
nothing) - a script started without it in the working tree edits the source while it runs. The copy needs its own environment (`uv sync --all-packages` in it) or
`PYTHONPATH=<copy>/packages/dental-case/src:<copy>/packages/dental-face/src`: the working tree's environment
installs `dentalcase` and `dentalface` from the working tree, and the copy's tests would then import code no breakage
touched (the tests of the face scan also start `dentalface` as a command; it inherits the same `PYTHONPATH` and so
runs the copy's code - check `dentalface.__file__` in the copy before a run).

## Session log

- 2026-11-25: package skeleton, brief, phase 0 records (commit `case:`); `docs/architecture.md` (commit `root:`).
- 2026-11-25: phase 1a code and tests (commit `case:`), repository contract test (commit `root:`).
- 2026-11-25: independent review of phase 1a (15 findings); fixes (commit `case:`).
- 2026-11-25: re-check of the fixes (N1–N3 and four partial fixes); fixes (commit `case:`).
- 2026-11-25: phase 1a gate confirmed, П-1…П-7 accepted (`docs/decisions.md`); glossary 0.2.0 approved; hazard
  severities set; phase 1b design (commit `case:`).
- 2026-11-25: phase 1b - intake, roles (commit `case:` 94ff25f); the page, glossary 0.3.0 draft (commit `case:`).
- 2026-11-25: phase 1b - declarations, the derived manifest, the orchestrator; the independent review (12
  findings), its fixes, the re-check (10 findings) and their fixes; case document 0.2.0; 51 deliberate breakages;
  the gate record (commit `case:`); the orchestrator's commands in `docs/architecture.md` (commit `root:`).
- 2026-11-25: phase 1b gate confirmed, П-8…П-15 accepted (`docs/decisions.md`); glossary 0.3.0 approved
  (commit `case:`).
- 2026-11-25: phase 2 design (`docs/phase2.md`), proposals П-16…П-18 (commit `case:`).
- 2026-11-26: dental-ct's audit stages 2-6 changed its outputs; `ct_contract.yaml` 0.2.0 follows them (`validation`,
  `qa`, the fusion's `scan_inputs`, `numbering_proposal`, `numbering_not_assessed` optional where older files lack
  them; the scan-frame file's own format `planner_scan_frame.v1`), the adapter knows the new name, the dental-ct
  fixtures remade by the module (commit `case:` from the dental-ct session, as `tests/test_case_contracts.py` asks).
  The orchestrator reads dental-ct's phantom verdict from its analysis only (the planner files' and fusion.json's
  `qa` carry the orientation's status alone; with them every dental-ct step failed with a platform error). Not read
  yet: the new `validation` and `qa` blocks and the scan-frame file's `not_assessed` (its teeth without a scan crown
  or with another number) - the platform's to map.
- 2026-11-30: the user's standing instruction (finish to the end without asking; answer the open questions as is
  best; check everything): recorded with the answers to П-16…П-18 (`docs/decisions.md`, commit `case:` c5758fe);
  the root `CLAUDE.md` names dental-case (commit `root:` 03b2d6d); the phase 2 design revised after dental-ct's
  landing of 26.11.
- 2026-11-30: phase 2, step 1 - `frames.py`, `conventions.py`, `params.py` with `params.yaml` (commit `case:` 1bbccde).
- 2026-11-30: phase 2, step 2 - declarations 0.3 (the mandible state and the day of each study), case document
  0.3.0, the photo's own days (`module_dates`) and the `date` contradiction; glossary 0.4.0 draft (commit `case:`
  d5150ff).
- 2026-11-30: phase 2, steps 3 and 4 - the registration (observed, then derived), case document 0.4.0, the
  orchestrator's fusion step and run state 0.3, the intake's answer for a module result, the capability matrix in
  phase 2; the tests with the modules' own phantom scans (commit `case:` 3497c0b); step 5, the page, and 62
  breakages (commit `case:` 0a1aa39).
- 2026-12-01: phase 2, the independent review's fixes (Д-9…Д-20): pairs contradicted or waiting are not merged; the
  teeth dental-ct flags or limits capped, its withheld numbers neither placed nor compared; the time check; a
  below-plane tooth not assessed; one PLY per jaw; contract 0.3.0; the merge and the tooth inventory read the links;
  a stale case not shown; what a run starts from; the germ case and the visit of one jaw; the breakages remade for
  the new code (commit `case:`).
- 2026-12-01: phase 2, the re-check of the fixes (4 major, 8 minor findings) and the variants of section 11 not yet
  planted (a small field of view, a tooth moved between the studies), fixed (Д-21…Д-30; commit `case:` e5482b3).
- 2026-12-01: phase 2, the second re-check (1 major, 6 minor findings) and its fixes (Д-31…Д-33): the identity waits
  for its crown fit; a registration's numbers withheld in the comparison, the common teeth, the tooth map, the page
  and the registrations' contradictions alike; «жоден зуб не суміщено»; 11 new breakages (commit `case:`).
- 2026-12-01: phase 2, the check of the second re-check's fixes (7 minor findings, 4 nits) and its fixes (Д-34…Д-40):
  a withheld registration's checks name no tooth; a side contradiction found whatever withholds the numbers; a jaw
  dental-ct could not register stays a cause; «суміщено» and «не розміщено в 3D» in the tooth map, the inventory names
  what the map leaves out; a toothless jaw's level; the intake test's archives deterministic; 15 new breakages (commit
  `case:`).
- 2026-12-01: phase 2, the re-check of Д-34…Д-40 (2 minor problems, 1 minor gap, 4 nits) and its fixes (Д-41…Д-44):
  a toothless jaw's level in the merge's notices; the inventory alone reads the tooth map (matrix 0.3.0); the side
  contradiction needs no analysis of the CBCT; a registration with no tooth is nothing of the tooth map; 4 new
  breakages (commit `case:`).
- 2026-12-01: phase 2, the targeted re-check of Д-41…Д-44 (a nit, a gap of the tests) and its fixes (Д-45: the side
  contradiction of a registered jaw; tests and 3 breakages for the paths no test held) (commit `case:`).
- 2026-12-01: phase 2 gate: glossary 0.4.0 approved (commit `case:` 463217d); the final run on it found one breakage
  no test held any more, a test added (commit `case:` 54501b7); every run again on that commit, in fresh copies: the
  package suite 442 passed (every combination with it), the repository tests 80 passed and 2 skipped in the copy and
  82 passed in the working tree, the breakages of phase 2 190 of 190, of 1a 12 of 12, of 1b 51 of 51; the gate record
  `docs/gates/phase-2.md` (commit `case:`). Phase 2 closed.
- 2026-12-01: phase 3 design (`docs/phase3.md`), before any code (commit `case:`).
- 2026-12-01: phase 3 steps 2-5 - case 0.5.0 (views, module notices, review), the queue, the review layer, the scene,
  the server and its access log, `dentalcase` CLI; tests (commit `case:`).
- 2026-12-01: phase 3, the modules' words and quality checks read again (Д-63…Д-65): case document 0.6.0, the
  adapters, the viewer's caveats panel; the server sends the bytes it checked (commits `case:`, `viewer:`).
- 2026-12-01: phase 3, the scene's tests (Д-66), `scripts/breakages_phase3.py` and the tests of the 20 controls its first
  run found unheld (Д-67); the browser test holds the patient's sides on the screen (commits `case:`, `viewer:`).
- 2026-12-01: phase 3 step 6 - the viewer `apps/patient-viewer` (commit `viewer:`) and the root rules naming it
  (commit `root:`); the demo case script; the runs before the commits: the package suite 559 passed (every
  combination with it), the viewer's tests 10 passed (its two browser tests in headless Chrome), the repository tests
  82 passed; the texts of the breakages of 1a, 1b and 2 checked (one text of 1b moved with the orchestrator's code and
  was updated).
- 2026-12-01: phase 3, the independent review (19 findings) and its fixes, Д-68…Д-80: the queue, the review layer,
  the modules' words, the scene, the server and its access log, the viewer; the tests of every fix (the package
  suite 600 passed, the viewer's tests 13 passed - five in headless Chrome); 40 new breakages (173).
- 2026-12-01: phase 3, the re-check of the fixes (1 major, 12 minor findings, 5 nits) and its fixes, Д-81…Д-86; the
  first full run of the 173 breakages and the tests of the two it did not catch; 32 new breakages (205).
- 2026-12-01: phase 3, the checks before the gate: the viewer's test with dental-ct's output in clinical mode and its
  breakage (commits `viewer:` edc0c36, `case:` 796401d); the phase in `docs/architecture.md` (commit `root:` 66350d9);
  the final runs in fresh copies (above, "Phase"); the gate record `docs/gates/phase-3.md` - open until the formative
  check with the user (commit `case:`).
- 2026-12-01: the user's instruction repeated after the report of phase 3 (Д-87: the formative check deferred, not
  replaced); the open facts of Р-7 answered (Д-88); phase 4 design (`docs/phase4.md`, Д-89…Д-99), before any code
  (commit `case:`).
- 2026-12-01…02: phase 4 built - `packages/dental-face` (commits `face:` dd98171, 6e08757), the workspace and the
  rules (commit `root:` 9b4e67c), the platform's part (case document 0.7.0, `faces.py`, the face's permission, the
  docs as built, Д-100…Д-111; commit `case:`), the viewer's (commit `viewer:`), the guard and the repository tests
  (commit `root:`). The breakages run, the independent review and the gate follow.
- 2026-12-02: phase 4, the first run of its breakages (116 of 121) and the independent review (17 findings); every
  finding confirmed and fixed, Д-112…Д-125: dental-face 0.1.0.dev1 (commit `face:`), the platform's rules of a face
  pair's identity, scale, region, cycles, contradictions and attempts that did not hold, the adapter's consistency
  rules, the docs (commit `case:`), the viewer's words (commit `viewer:`), the ID contract and the guard's pins
  (commit `root:`); 78 new breakages (199). The re-check, the final runs and the gate record follow.
- 2026-12-02…05: phase 4, the re-check of the fixes by another separate agent (RC4-01…RC4-11) and their fixes,
  Д-126…Д-137 (commits `case:` 3a5b85b, `face:` 5eccc41, `viewer:` b0abf52, `root:` 0b34a71); 05.12: the final
  runs in fresh copies - two tests and two breakage entries rewritten on the way (`case:` 7035873, 5fbd444) - and
  the gate record, closed on the synthetic head (Д-138, Д-139; commit `case:`).
- 2026-12-05: phase 5 - the design (Д-140…Д-147), the finding record and the lens framework, lens 1 with the
  inventory of teeth, the page's lens tab; the independent review (R5-01…R5-20) and its fixes (Д-148…Д-162); the
  re-check (RC5-01…RC5-16) and its fixes (Д-163…Д-176). Commits `case:` and `viewer:`.
- 2026-12-05: phase 5 - the breakages of lens 1 in fresh copies of its commits (`case:` c6e9ec1 for the two not
  caught); lens 2, aligners (Д-177…Д-179): its specification, case document 0.9.0, the findings of dental-seg's crown
  and objects, dental-ct's interdental table and planner file in a scan's frame, the gate on the registration a value
  rests on, one lens asked for at a time; its review (R5A-01…R5A-15), re-check (RC5A-01…RC5A-08) and third check
  (RC5B-01…RC5B-05), each fixed (Д-180…Д-195). Commits `case:` and `viewer:`.
- 2026-12-06: phase 5 - lens 4's breakage run (90 of 90; `case:` 71d2c72); lens 5, prosthodontics (Д-222…Д-225): its
  specification, case document 0.12.0, dental-ct's restorations and per-tooth crown, root and bone values, dental-seg's
  prosthetic blocks and preparations, the contract's lens column held by a test; its review (R5F-01…R5F-16) fixed
  (Д-226…Д-230), its re-check (RC5F-01…RC5F-07) fixed (Д-231…Д-233), its third check (RC5G-01…RC5G-08) fixed
  (Д-234); its new and changed breakage entries tried one by one; commits `case:` 7d523e1, `viewer:` 4f2e602; its
  breakage run in fresh copies (170 of 170; commit `case:`).
- 2026-12-06: phase 5 - lens 5's breakage run (170 of 170; `case:` 35bc1ca); lens 6, endodontics and restorative
  dentistry (Д-235…Д-238): its specification, case document 0.13.0, dental-ct's root-canal filling, pulp and sign near
  the apex, the pulp fixtures, in the working tree.
- 2026-12-06: phase 5 - lens 6's independent review (R6-01…R6-13) and its fixes (Д-239…Д-248), in the working tree.
- 2026-12-06: phase 5 - lens 6's re-check (RC6-01…RC6-05) and its fixes (Д-249…Д-252), in the working tree.
- 2026-12-06: phase 5 - lens 6's third check (RC6C-01…RC6C-05) and its fixes (Д-253…Д-255), in the working tree.
- 2026-12-06: phase 5 - lens 6's full runs (the package 1013 passed and its slowest test, the viewer 37, the
  repository 126); commits `case:` 430b436, `viewer:` b7ab279, `root:` 5ebf17d; its breakage run in fresh copies
  (114 of 114; commit `case:`).
- 2026-12-06: phase 5 - «the rest» of Р-5 ordered (Д-256); lens 7, oral surgery (Д-257…Д-259): its specification,
  case document 0.14.0, a third molar's angle read, every third molar said, the canal's words, in the working tree.
- 2026-12-06: phase 5 - lens 7's independent review (R7-01…R7-09) and its fixes (Д-260…Д-263), in the working tree.
- 2026-12-06: phase 5 - lens 7's re-check (RC7-01…RC7-05) and its fixes (Д-264…Д-267): three analyses of variants of
  dental-ct's phantom made by its own commands, a distance from the whole tooth said, a borrowed jaw's transverse
  table said and standing, in the working tree.
- 2026-12-06: phase 5 - lens 7's third check (RC7C-01…RC7C-06) and its fixes (Д-268…Д-271): lenses 5's and 6's
  borrowed-plane and no-plane tests on dental-ct's own analyses, the airway's level and its plane (O-13), in the working
  tree.
- 2026-12-07: phase 5 - lens 7's full runs (the package 1030 passed and its slowest test, the viewer's 38, the
  repository 127); commits `case:` 8898ec9, `viewer:` ab93fe9, `root:` fe7ebd3; its breakage run in fresh copies (103 of
  103; commit `case:`).
