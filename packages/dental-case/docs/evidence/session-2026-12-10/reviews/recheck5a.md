# Re-check RC5A — phase 5, lens 2 (aligners): the fixes of review R5A

Re-checker: an independent agent that wrote neither lens 2 nor its review. Scope: the working tree on top of
`a0b264b` (`git diff --stat`: 22 files, 1687+/106−; untracked `docs/lenses/aligners.md`,
`src/dentalcase/lenses/aligners.yaml`), against `/tmp/p4scratch/review5a.md` (R5A-01…R5A-15), Д-177…Д-185 and
`docs/phase5.md` §9. Read first: `CLAUDE.md`, the brief (4.4, 5.2-5.7, 6 - the aligners paragraph -, rules 4, 6, 9),
`phase5.md`. Read-only on the repository (no file under `/home/claude/dental_os` changed, no git command that changes
anything). Experiments ran on copies of the phase 2 cache under `/tmp/recheck5a_pt` (removed afterwards) or in memory;
`/tmp/p5cache` was only read. Not run (the prompt's limits): the full suites, the browser tests, the breakage script.

Counts: of the review's 15 findings **11 fixed, 4 partly, 0 not**; **8 new findings: 0 critical, 2 major, 6 minor**.

## 1. The review's findings

| No. | Status | Why (one line) |
| --- | --- | --- |
| R5A-01 | fixed | `_standing` stops a registration that is itself stopped and a link placed through another CBCT (`placed_as_in`); the review's two-CBCT document, rebuilt in memory, holds the second CBCT's file (`…:placed_through_another_cbct`) whether its own pair is stopped or confirmed, and shows the patient-frame CBCT's own (66) - command 5; test and breakage hold the branch |
| R5A-02 | fixed | per-tooth gate (`tooth_not_registered`, codes `registration=<id>:<reasons>`): fov tooth 33 (`crown_on_no_tooth`) held, 7 values counted; the placed teeth carried in `placements` with marks and `moved_mm`, drawn on the page (command 4) |
| R5A-03 | fixed | `GET /api/lenses?lens=<id>` computes and records that lens alone (400 for an unknown name or two; bare route records nothing); the page asks for `state.lens` and drops a late successful answer; server test passes (command 14) - a late *failed* answer is not dropped (RC5A-04) |
| R5A-04 | partly | objects related to no numbered tooth (`object`, `relation=empty_list` or the unnumbered tooth's `nearest_fdi`) and `tooth:unnumbered` now answer A-1; but the crown parts of a tooth dental-seg gives no number (its crown mesh, closed crown, surfaces… - A-1's own subject, and "(and its crown parts)" of the review's fix) are still never read: `findings.py:527-532` `continue`s before `_seg_crown` |
| R5A-05 | fixed | `test_a_pair_of_teeth_waits_for_the_declarations_even_in_a_source_that_does_not_ask_for_them` runs A-2 from a specification without `needs_declarations` on an undeclared case; with the breakage (`in TEETH` → `== "tooth"`) no `awaiting_clinician` is said and the pairs show - the test fails (reasoned, not run) |
| R5A-06 | fixed | every value of a planner tooth carries `limited.registration/root_boundary/numbering` (keys not in `CT_PLANNER_FILE_VALUES`), the root `root_boundary=cej_enamel|estimated`; `limited.numbering` holds the tooth's number in every lens even without the study's analysis |
| R5A-07 | fixed | `_ct_verdicts` keeps the verdict's own `limited[<name>]` (and the marks above it); test with an enabled papilla risk read where no CEJ was found and an eruption class on a borrowed plane |
| R5A-08 | partly | code: a level holding a number is given, a null one says the file's list; `aligners.md` says «…and the tooth is reviewed (`awaiting_review`)»; but `phase5.md:294` («its envelope (null until its margin is approved, or `dependency:crest`)»), PLT-LENS-04 («the envelope not assessed until its margin is approved») and `glossary.yaml:593` `lens_q_bone_limits` («empty until the user approves its margin») still name the margin alone - dental-ct calls `envelope(case, levels, apical)` without `reviewed` (`bone.py:423`), so every level stays null after the margin is approved (Д-183 says so) |
| R5A-09 | partly | the named-only teeth now pass the link gate with dental-ct's reasons and `registration=<id>:no_scan_study` is its own code; but the bypass moved a problem - a named-only tooth whose number dental-ct withholds is now listed by that number when the study's analysis and fusion are not in the case (RC5A-01) - and every other finding without a value is still counted as a value held back, its own reason hidden (RC5A-02) |
| R5A-10 | fixed | a group of the planner file's values names the scan link(s) of its placed teeth with their level (`scanLinks`), never the CBCT's; marked teeth listed with marks, move and level (residual fallbacks where no tooth is placed: RC5A-05) |
| R5A-11 | fixed | a jaw of the analysis with two teeth or more and no entry is said (`interdental.<jaw>=no_entry`); single pairs dental-ct leaves out go to request ЗК-27 (recorded, not sent), as the review's fix proposed |
| R5A-12 | fixed | the parser and `FD.problems` refuse `fdi == fdi2` and `fdi2` on anything but a pair; `_pair` refuses one tooth twice; parametrized test, breakages |
| R5A-13 | fixed | the quality table's flags on the tooth's instance (`flag.<severity>=`) and its own list (`flag=`) go with every finding of the tooth, `tooth:unnumbered` included (flags dental-seg puts on an object: RC5A-06) |
| R5A-14 | fixed | the browser test's docstring claims what it asserts (its name still says "plans_nothing" - a nit); the coefficient check reads the contract's rows; a breakage drops A-4's `needs_link`; dental-seg's listed values held to its schema copy by a test (its breakage is missing: RC5A-03) |
| R5A-15 | partly | `FINDING_ENTITIES` held to the schema; `lens_tooth_pair` gone; `tooth:root` row names `files.sha256.root`; PLT-LENS-04 reworded; but `docs/STATUS.md` "Next step" (line 185) sends the reader to «section "Phase"» for lens 2, and that section (lines 6-124) has no word of lens 2 - built, reviewed, Д-177…Д-185, its tests and breakages: the state file still does not say what exists (CLAUDE.md rule 1) |

## 2. New findings

### RC5A-01 — major — a tooth dental-ct names only as not assessed bypasses the numbering gate: numbers dental-ct withholds are listed when the study's analysis and fusion are not in the case (introduced by the fix of R5A-09)

- **Where:** `lenses/__init__.py:139-153` (`_withheld_numbers`: a planner file's withheld numbers come only from its study's accepted `cbct_analysis` and the `withheld_segments` of the registrations that hold the file) and `:316-317` (a null `tooth` finding skips the link gate); `findings.py:750-754` (named-only teeth: codes `<n>=<reason>`, no `numbering` key); dental-ct `analysis/pipeline.py:346-347` and `fusion.py:843, 927-929` (a tooth whose number the analysis withholds is written in the scan-frame file only as `not_assessed["teeth.<n>"]`, with its numbering reasons).
- **What is wrong:** the planner file carries no observation of its own withheld numbers; with neither its analysis nor its fusion in the case nothing holds such a tooth. Before the fix it was held, counted, by the link gate (`jaw=<jaw>:no_registration`); now it skips that gate and is listed under `module_cannot` by its number. Claims that do not hold: Д-178 («names it in its table of what it did not assess - `teeth.41` on the germ phantom -, which the platform holds back too»), PLT-LENS-04 («never by a number its study's analysis withholds»), Д-163 / RC5-01 (a tooth by a number dental-ct withholds is never drawn under «значення, яких модуль не дав»).
- **Failure scenario (run through the builder and the review layer, command 7):** germ phantom; the clinician sets aside cbct-g's analysis (`dental-ct:1`) and fusion (`dental-ct:3`) with `result_use: not_used` - the page's own decision; the planner file in the scan's frame (`dental-ct:4`) stays accepted. A-3 and A-4 both say `module_cannot cbct-g ['38=dependency:scan_crown', '41=no_class:primary_tooth', …]` naming the findings of teeth `[38, 41, 42, 43, 44, 45, 47]`: the page draws `fdi=41 tooth —` … `fdi=47` under «значення, яких модуль не дав». dental-ct withholds 41-47 because they may be primary teeth. (RC5-01 rated this drawing critical; major here because no value is shown, dental-ct's own reason stands on the same line, and the path needs two results set aside - or the analysis refused by its adapter and the fusion set aside.)
- **Fix:** hold a named-only tooth unless its study's accepted analysis is in the case and neither withholds nor limits its number (fail closed, Р-14); or read the planner file's own `not_assessed["teeth.<n>"]` and treat any reason other than the fusion's own (`no_scan`, `dependency:scan_registration`, `dependency:scan_crown`, `dependency:scan_numbering` - `fusion.py:849, 865, 926`) as a withheld number. Test: the germ phantom with the analysis and the fusion set aside; a breakage.

### RC5A-02 — major — a finding without a value is still counted as a value held back and its own reason hidden: on the fused phantom A-4 says 636 values wait for the clinician; dental-ct gives none

- **Where:** `lenses/__init__.py:315-348` - only a null `tooth` finding passes (line 316); every other null finding of a planner file (each envelope level, a centre of resistance not given, a root length not assessed) goes to `waiting`/`loose` and into `held=len(...)`.
- **What is wrong:** R5A-09's fix proposed letting every finding without a value pass the gate; only the named-only tooth does. The page writes «значень притримано, не показано: n» for findings that hold no value, and the module's own reason - for A-4 the brief's own words, «у `dental-ct` межі переміщень порожні, доки я не затверджу запас» - is not said until a pair is confirmed. Д-163: `held` is how many *values* a reason holds back; H06, H13.
- **Failure scenario (rebuilt fused phantom, shipped parameters; commands 8, 9):** the five planner files hold 0 values among their 636 envelope findings (all null, `envelope_mm=dependency:crest`); A-4 is `not_assessed` with `link_not_ready` `held` 66 + 132 + 138 + 150 + 150 = 636 and no `envelope_mm=…` code anywhere. Once the clinician confirms scan-right's lower pair, A-4 says `envelope_mm=dependency:crest` and still holds 570. A-3 likewise counts 110 null values among the 742 it holds. The clinician is led to confirm pairs to see envelope values that do not exist.
- **Fix:** let every finding with `value is None` pass the link and tooth gates - said under `module_cannot` (or `value_not_taken`) with its own reasons; its number is its study's analysis's, and the numbering gate runs before (once RC5A-01 is fixed) -; `held` counts values only. `test_the_aligner_lens_gives_the_diagnostic_inputs…`, which now pins the narrow behaviour (A-3/A-4 `module_cannot` findings == the named-only teeth), changes with it; a test on the fused phantom: A-4 says dental-ct's reason before any confirmation and holds 0; a breakage.

### RC5A-03 — minor — Д-185 claims a breakage for dental-seg's listed values that the script does not hold

- **Where:** `scripts/breakages_phase5.py` (the lens 2 block); `docs/decisions.md` Д-185 («A-4's `needs_link`, dental-seg's listed values (held to its schema's copy) and the vocabulary's kinds of entity … each have a test and a breakage»).
- **What is wrong:** no entry changes a `values:` list of dental-seg's rows in `findings.yaml` (`tooth:restoration`, `tooth:eruption`, `tooth:object`, `object`) - command 12. `findings: an object's type not held to its module's list` breaks the code's use of the list and is caught by another test. The test itself (`test_dental_segs_listed_values_are_its_own_schemas`) compares the lists and would catch it, so the control holds; the demonstration the decision claims is missing (Д-167: a control is shown to hold by its breakage).
- **Scenario:** drop `pontic` from `tooth:restoration`'s values - no breakage runs that.
- **Fix:** add e.g. `("contract: dental-seg's restoration values not its schema's", "findings.yaml", "pontic, temporary_crown", "temporary_crown", FINDINGS)`.

### RC5A-04 — minor — a late answer of a lens no longer chosen is dropped only when it succeeds: a late failure replaces the chosen lens with an error

- **Where:** `apps/patient-viewer/web/viewer.js:166-177` (`loadLens`: the check `state.lens !== want` follows a successful `await` only) and `:441-452` (`chooseLens`'s `catch` sets `state.lensError` whichever lens is chosen by then).
- **What is wrong:** Д-181 and PLT-LENS-02: «drops an answer that comes for a lens no longer chosen».
- **Scenario (by reading; the browser was not run):** choose «Ортодонтія», then «Елайнери» before the first answer; the orthodontic request then fails (a 500 - the very failure the page's test of a lens that does not come plants - or a lost connection): `chooseLens("orthodontics")` sets `state.lensError`, and `renderAll()` → `renderLens()` draws «error_server_error» in the aligner lens's pane, whether the aligner answer came before or after (it is stored, never drawn); the aligner lens shows only when chosen again.
- **Fix:** in `chooseLens`'s `catch`, ignore the error when `state.lens !== id` (or catch in `loadLens` and rethrow only for the chosen lens); add a failing first answer to the `--lens-switch` check.

### RC5A-05 — minor — the planner file is still shown with its CBCT study's geometric link where none of its teeth is placed, and its not-given group can name a link its findings do not rest on

- **Where:** `viewer.js:524` (`here.length ? scanLinks(here) : lensLinks(v, r.study_key)`), `:588-594` (the lens's list of results: `lensLinks(v, r.study_key)` for every result, the planner file's too).
- **What is wrong:** `phase5.md` §9: «a group of values in a scan's frame names the scan links it rests on, each with its level, never its CBCT study's own».
- **Scenario (lens output, command 3; page by reading):** rebuilt fused phantom, no confirmation (every case with the shipped parameters): A-3 «не оцінено» → «значення, яких модуль не дав: 14» of `dental-ct:4` (the lower-only visit's upper teeth, `11=no_scan` …) is headed `dental-ct:4 cbct-a … study:cbct-a рівень зв'язку: геометричний`; after the clinician confirms that visit's lower jaw, the same upper teeth (no scan of that jaw at all) are headed «значення в системі скану через зв'язок scan:scan-lower-only:lower рівень зв'язку: наближений». The list of results shows `dental-ct:4 … study:cbct-a рівень зв'язку: геометричний` for a file whose values rest only on semantic or approximate scan links. The browser test checks only the confirmed visit's planner groups.
- **Fix:** head a scan-frame result's groups by the scan links of the registrations that hold the file, per jaw, with level and reasons (never the CBCT's); group not-given findings by jaw; mark a scan-frame result as such in the result list.

### RC5A-06 — minor — dental-seg's objects: their own flags are dropped, and a relation to a tooth the file does not hold is said `relation=empty_list`

- **Where:** `findings.py:507-516` (`_seg_flags` reads `target.tooth` only) and `:562-582` (`_seg_objects` keeps only relations to teeth the file holds, so a dangling instance id falls to `relation=empty_list`).
- **What is wrong:** dental-seg 2.0's `flag.target` may be `{"object": <id>}` (its codes include `low_object_confidence`, `object_on_tooth`, `possible_artifact`); an object's findings carry none - R5A-13's defect for objects (latent: dental-seg's code writes no object-targeted flag today, its schema allows them). `relation=empty_list` «says no absence» (Д-182) while the module's list was not empty.
- **Scenario (command 10):** the dental-seg example with `{"code": "low_object_confidence", "target": {"object": 1}, "severity": "review"}` → `tooth:object attachment ['object_id=1', 'subtype=null', 'relation=attached', 'relation=covered']`, no flag; with `attached_to_teeth: [9]` (no instance 9 in the file) → `object attachment ['object_id=1', 'subtype=null', 'relation=empty_list']`, `FD.problems` `[]`.
- **Fix:** carry `flag.<severity>=<code>` of a flag targeting the object with its finding; say a relation to an instance the file does not hold (`attached_to_teeth=<id>`, `tooth=absent`), as `_seg_crown` does for an object a tooth names that the file does not hold.

### RC5A-07 — minor — the lens places teeth by number through a registration whose numbers phase 2 says nobody may use (Д-32)

- **Where:** `lenses/__init__.py:330-343` (the per-tooth gate reads `t["state"]` alone); phase 2/3 apply `registration.numbers_withheld`: the tooth map (`registration.py:1006`), its limits (`capabilities.py:347`) and the pair's evidence (`serve.py:186-195`) show such a registration's teeth as counts, never by number.
- **What is wrong:** `tooth_reasons` does not include `numbers_withheld`, so the teeth stay `placed`; `_standing` stops an identity `not_assessed`, but the clinician's confirmation turns it to `confirmed_by_clinician` whatever the cause (`review.asked` asks it while the identity check is `not_assessed`).
- **Scenario (in memory, command 11):** a fusion of the patient frame's CBCT study whose analysis is not paired with it (`cbct_result=null`: an analysis of another module version or label map, or two analyses of the study), identity and side confirmed, its jaw placed: `numbers_withheld = ['cbct_result=null']`, the tooth map does not list it, and A-3 places 31, 32, 33, 37, 38, 41-45, 47 through it by number. Reachable only with such an unpaired analysis (with the study's one analysis set aside, that CBCT defines no patient frame: the link is semantic, or placed through another CBCT and held as such); the scan-side causes are not reachable (command 13: removing a scan study's declarations takes every dental-ct result out of the case).
- **Fix:** stop a registration with `registration.numbers_withheld(doc, g)` in `_standing` (`registration=<id>:numbers_withheld`), as phase 2 does; a test.

### RC5A-08 — minor — words that no longer say the code

- `glossary.yaml:595` `lens_reason_link_not_ready` «скан не поставлено в систему пацієнта» / "the scan is not placed in the patient frame" (meaning: "its pair waits for the clinician, or a contradiction") is also the reason Д-180 gives for a stopped registration of a second CBCT's file and for `<link>:placed_through_another_cbct` - where the scan *is* placed (command 5, "B confirmed": `scan:scan-right:lower` is placed, approximate; the reason says it is not). `lens_values_held`'s meaning lists neither `link_not_ready` nor `tooth_not_registered`.
- `lenses/aligners.yaml:5-6`: «`needs_link` (a value in a scan's frame only where that scan's jaw is placed on the patient frame - its link not semantic: phase 2)» - the rule before Д-180.
- `phase5.md:199-201` (§8): «the server's route `GET /api/lenses` gives every lens of the case at once (`?ids=1`: their names alone, nothing computed and no evidence recorded)» - since Д-181 the bare route records nothing and the page uses `?lens=<id>`, which §8 does not name.
- Д-180: «only where every registration whose pairing holds that file stands» - the code weighs the registrations of the value's jaw (`regs.get(jaw)`); a waiting upper pair does not hold lower values (rightly: phase 2's links are per jaw; a contradiction found through either jaw stops both via `_stopped_by_contradiction`).
- **Fix:** give a stopped registration of the file and `placed_through_another_cbct` their own words (or their own reason), and reword the comment, §8 and Д-180.

## 3. Checked and found sound

- **The gate against phase 2.** `STOP_IDENTITY`/`STOP_SIDE` are exactly `links()`'s stops (`pair_inconsistent`, `laterality_conflict`, `awaiting_clinician` for `not_assessed` / `laterality_not_cross_checked`); `_stopped_by_contradiction` is phase 2's own; a placed scan link's `placed_as_in.study_key` is always the patient-frame CBCT (`links()` weighs only edges to it), so a second CBCT's file can never be shown; `_scan_registrations` per jaw matches the scan-frame file's teeth (keyed by the scan's number, `cbct_tooth` equal or none: `fusion.py:858-867`); `placements` carry the registration's derived tooth state, level, marks and `moved_mm`.
- **Extractors against the modules' code and the real phantom files.** `export_scan_frame` (`limited.registration`, `limited.root_boundary`, `files.root_boundary`, `limited.numbering` via `planner_export`, `not_assessed["teeth.<n>"]` for no scan / no crown / withheld numbers, `POINT_KEYS`), the eight real scan-frame files' marks (limited: `cej`, `registration`, `root_boundary`; not assessed: `envelope_mm`, `root_length_mm`) all carried; no `center_of_resistance` key in any (ЗК-25 stands). dental-seg `document.py`: `target.tooth` is the instance id, `teeth[].flags` filled from it, objects' relations never filled, `gingival_margin` a polyline with `closed`; the platform's dental-seg 2.0 schema copy is byte-identical to the module's (`cmp`). dental-ct `neighbour_pairs` (adjacent positions only) and `interdental`'s early `None` returns; `bone.envelope` levels.
- Parser and `FD.problems` on a pair (namespace, both numbers, two different ones, `fdi2` only on a pair); case schema 0.9 (`tooth_pair`, `fdi2`, `interdental`; lens-entry enum = `LENS_IDS`, held by a test); `EARLIER_SCHEMAS` with 0.8.
- Server: `?lens=` one lens, recorded alone; unknown or two names 400 (`error_lens` in the glossary); blank or absent = every lens, recorded for nobody; a `lens_failed` view records nothing.
- Every glossary term the page uses for lens 2 has `uk` and `en`; codes carry study keys and registration ids, no date, no raw name (rule 4).
- The 91 lens 2 breakage entries: each text found exactly once in its file and every broken Python file compiles (command 12); the entries tied to R5A-01…R5A-15 reasoned one by one against the tests they name - each would be caught (the page ones against `test_the_aligner_lens_shows_…`'s assertions: `lens_links` and level text, group headers without `study:<cbct>`, placements, the switch, A-5 offered no entry). Not run.
- `docs/planner-parameters-pending.md` is untouched since `5d430da` and agrees with the user's own stored note on these figures (read from the user's project memory, not from the repository): all `pending`, none a finding.
- Not verifiable here: that the user's standing instruction covers recording this specification as approved (brief 6, «Затверджую я»).

## 4. Commands and outputs

All with `/home/claude/dental_os/.venv/bin/python` (scripts with `-I`), scripts under `/tmp/recheck5a_pt/s` (removed with the folder).

1. `git -C /home/claude/dental_os status --short; git log --oneline -5; git diff --stat` → HEAD `a0b264b`; 22 files changed, 1687 insertions(+), 106 deletions(-); untracked `docs/lenses/aligners.md`, `lenses/aligners.yaml`.

2. `for c in fused germ fov; do cp -a /tmp/p5cache/$c/case /tmp/recheck5a_pt/${c}_case; done` then `manifest.refresh(<copy>)`:
   ```
   fused dental-case/0.9 4 2909 9.7 s
   germ dental-case/0.9 4 734 1.3 s
   fov dental-case/0.9 4 807 1.3 s
   ```

3. The aligner lens on the three rebuilt phantoms (`lenses.view(doc, "aligners")`, excerpt):
   ```
   fused A-2 partly_seen findings 20 verdicts 21
   fused A-3 not_assessed: link_not_ready cbct-a ['registration=dental-ct:3:lower:not_assessed',
         'scan:scan-lower-only:lower=awaiting_clinician'] held= 77 ; module_cannot cbct-a ['11=no_scan', '12=no_scan', …] findings= 14
         … link_not_ready (scan-mirrored) ['registration=dental-ct:5:lower:contradiction_unresolved',
         'registration=dental-ct:5:lower:laterality_conflict', 'registration=dental-ct:5:lower:pair_inconsistent', …] held= 154
   germ A-3 module_blocked cbct-g ['numbering_withheld=41', … '47', 'numbering_not_assessed=lower_right'] held= 6 ;
         link_not_ready … held= 126 ; module_cannot cbct-g ['38=dependency:scan_crown'] findings= 1
   fov  A-3 link_not_ready … held= 77 (scan-moved), 77 (scan-right)
   A-5 not_in_v1 None ['target_state_not_in_case']   (all three)
   ```

4. R5A-02 on the fov phantom (scan-moved lower confirmed in memory, as the tests' `confirm()`):
   ```
   tooth 33 not_registered ['crown_on_no_tooth'] ['limited_by_module', 'moved'] semantic 2.03 ['crown_fit', 'moved']
   A-3 partly_seen findings 60 links ['scan:scan-moved:lower']
       tooth_not_registered cbct-f ['registration=dental-ct:3:lower:crown_on_no_tooth'] held= 7
       module_cannot cbct-f ['center_of_resistance=null'] findings= 10
   shown teeth [31, 32, 37, 38, 41, 42, 43, 44, 45, 47]
   placement {... 'fdi': 31, 'level': 'approximate', 'marks': ['limited_by_module', 'moved'], 'moved_mm': 0.18} …
   ```

5. R5A-01 in memory on the rebuilt fused case (a second CBCT `cbct-b`, declared, holding copies of cbct-a's fusion and scan-frame file under new ids; its registration with scan-right lower `cbct_result=None`; scan-right lower placed as the clinician's confirmation of (scan-right, lower, cbct-a) leaves it):
   ```
   B stopped   | B shown: 0 | A shown: 66 | links ['scan:scan-right:lower']
        link_not_ready cbct-b ['jaw=upper:no_registration', 'registration=dental-ct:90:lower:laterality_conflict',
        'registration=dental-ct:90:lower:pair_inconsistent', 'scan:scan-right:lower:placed_through_another_cbct'] 175
   B confirmed | B shown: 0 | A shown: 66 | links ['scan:scan-right:lower']
        link_not_ready cbct-b ['jaw=upper:no_registration', 'scan:scan-right:lower:placed_through_another_cbct'] 175
   ```

6. The germ planner file's named-only teeth:
   ```
   dental-ct:1 cbct_analysis cbct-g True [41, 42, 43, 44, 45, 47]
   named 38 None {'reason': 'not_provided_by_module', 'codes': ['38=dependency:scan_crown']}
   named 41 None {'reason': 'not_provided_by_module', 'codes': ['41=no_class:primary_tooth',
         '41=param_pending:dentition_adult_age_years', '41=param_pending:dentition_germ_depth_mm', …]}   (42-47 alike)
   withheld_segments [('dental-ct:3:upper', []), ('dental-ct:3:lower', ['lower_right'])]
   ```

7. RC5A-01 through the builder: copy of the germ case; `review.decide(…, "result_use", {"result_sha256": <sha>}, "not_used", "set aside")` for `dental-ct:1` then `dental-ct:3`, `manifest.refresh` after each:
   ```
   [('dental-ct:1', None, False, 'rejected_by_clinician'), ('dental-ct:2', 'cbct_planner_lps', True, None),
    ('dental-ct:3', None, False, 'rejected_by_clinician'), ('dental-ct:4', 'cbct_planner_scan_frame', True, None), …]
   registrations []
   A-3 not_assessed shown 0
       link_not_ready cbct-g ['jaw=lower:no_registration', 'jaw=upper:no_registration'] held= 126
       module_cannot cbct-g ['38=dependency:scan_crown', '41=no_class:primary_tooth', '41=param_pending:…', …]
           teeth named: [38, 41, 42, 43, 44, 45, 47]
   A-4 (alike) held= 108 ; teeth named: [38, 41, 42, 43, 44, 45, 47]
   ```

8. RC5A-02, the planner files' null findings against what the lens holds (rebuilt fused case):
   ```
   dental-ct:4 envelope findings 66 with a value 0 | A-3 findings 77 null 11
   dental-ct:6 envelope findings 132 with a value 0 | A-3 findings 154 null 23
   dental-ct:8 envelope findings 138 with a value 0 | A-3 findings 161 null 24
   dental-ct:10 envelope findings 150 with a value 0 | A-3 findings 175 null 26
   dental-ct:12 envelope findings 150 with a value 0 | A-3 findings 175 null 26
   A-4 [('link_not_ready', 66), ('module_cannot', None), ('link_not_ready', 132), …] module_cannot codes (not a tooth's): []
   ```

9. RC5A-02, A-4 before and after one confirmation (state, values shown, held by `link_not_ready`, envelope reasons said):
   ```
   before any confirmation: ('not_assessed', 0, 636, [])
   scan-right lower confirmed: ('not_assessed', 0, 570, ['envelope_mm=dependency:crest'])
   ```

10. RC5A-06, `FD.extract("dental-seg", "scan_segmentation", …)` on the module's example:
    ```
    emptied relations -> [('object', 'attachment', ['object_id=1', 'subtype=null', 'relation=empty_list'])]
    dangling relation -> [('object', 'attachment', ['object_id=1', 'subtype=null', 'relation=empty_list'])] []
    object flag -> [('tooth:object', 'attachment', ['object_id=1', 'subtype=null', 'relation=attached', 'relation=covered'])]
    ```

11. RC5A-07 in memory (rebuilt fused case; scan-right lower's `pairing.cbct_result = None`, identity and side confirmed, link placed):
    ```
    phase 2: numbers_withheld = ['cbct_result=null'] | tooth map lists it: False
    lens A-3 placements by number through it: [31, 32, 33, 37, 38, 41, 42, 43, 44, 45, 47]
    ```

12. The breakage script's texts, without running it (its `M` list read by `exec` of the file up to `ARGS =`; each lens 2 entry's `old` counted in its file, the broken Python compiled):
    ```
    lens 2 entries: 91 problems: []
    ```
    and the entries touching the contract or listed values: `contract: dental-ceph's classes not listed`, `contract: Winter's classes not listed`, `contract: a contact's gap no row of dental-seg's`, `contract: an object related to no numbered tooth no row of dental-seg's` - none changes a `values:` list of dental-seg's rows.

13. The scan-side cause of `numbers_withheld` (copy of the fused case; scan-right's stage and age removed from `declarations.json`; `manifest.refresh`):
    ```
    results: [('dental-seg:6', 'scan_segmentation', 'scan-right', True, None), ('dental-seg:7', …)]  - every dental-ct result left the case
    no registration of scan-right lower
    ```

14. Targeted tests:
    - `cd packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache python -m pytest tests/test_lenses.py -q -p no:cacheprovider --basetemp=/tmp/recheck5a_pt/pt -k "aligner or planner or pair or registration_does_not_place or number_the_planner or a1_says or clinicians_confirmation or entry_on_every_lens or one_lens_failing or scans_frame"` → `14 passed, 34 deselected in 20.46s`
    - `… pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/recheck5a_pt/pt2` → `59 passed in 12.62s`
    - `… pytest tests/test_serve.py -q -p no:cacheprovider --basetemp=/tmp/recheck5a_pt/pt3 -k "lens_entry"` → `2 passed, 44 deselected in 146.84s`

15. `cmp packages/dental-case/src/dentalcase/module_schemas/dental-seg/dental-seg-2.0.schema.json packages/dental-seg/src/dentalseg/schemas/dental-seg-2.0.schema.json` → no output (identical).

Not run: the full suites, `tests/test_build.py`, the browser tests, the breakage script. RC5A-04 and the page side of RC5A-05 rest on reading `viewer.js`.

**Counts:** review findings - fixed 11, partly 4 (R5A-04, R5A-08, R5A-09, R5A-15), not 0. New findings - critical 0, major 2 (RC5A-01, RC5A-02), minor 6 (RC5A-03…RC5A-08).
