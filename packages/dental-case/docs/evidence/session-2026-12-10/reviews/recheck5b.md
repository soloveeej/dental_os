# Re-check RC5B — phase 5, lens 2 (aligners): the fixes of re-check RC5A

Checker: an independent agent that wrote neither lens 2, nor its review (`review5a.md`), nor the re-check it follows
(`recheck5a.md`). Scope: the working tree on top of `a0b264b` (`git diff --stat`: 22 files, 1975+/116−; untracked
`docs/lenses/aligners.md`, `src/dentalcase/lenses/aligners.yaml`), against RC5A-01…RC5A-08, the four partly fixed
R5A-04, R5A-08, R5A-09, R5A-15, decisions Д-186…Д-190 and `docs/phase5.md` §9. Read first: `CLAUDE.md`, the brief
(section 6 - the aligners paragraph -, 4.4, 5.2-5.7, rules 4, 6, 9), `phase5.md`. Read-only on the repository: no file
under `/home/claude/dental_os` changed, no git command that changes anything. Experiments ran on copies of the phase 2
cache under `/tmp/recheck5b_pt` (removed afterwards) or in memory; `/tmp/p5cache` was only read.
Not run (the prompt's limits): the full suites, the browser tests (`test_in_browser.py`, `browser_check.py`), the
breakage script. Everything said below about the page and the browser check rests on reading `viewer.js` and
`browser_check.py`.

Counts: of the twelve findings re-checked **8 fixed, 4 partly, 0 not**; **5 new findings: 0 critical, 1 major, 4 minor**.

## 1. The findings re-checked

| No. | Status | Why (one line) |
| --- | --- | --- |
| RC5A-01 | fixed | `_ct_planner_scan` marks a named-only tooth whose reasons are not the fusion's own (`CT_FUSION_OWN` = exactly `export_scan_frame`'s four) `not_assessed.numbering=<reason>`, and `_answer` holds every number so marked; the RC5A-01 scenario through the builder (germ phantom, analysis and fusion set aside) is the test `test_a_tooth_the_planner_file_names_by_a_withheld_number_…` - passes (command 7); both breakages (`… names as withheld shown`, `… not said as such`) break assertions those tests make |
| RC5A-02 | fixed | a finding without a value skips the link and tooth gates and is said under `module_cannot`; `link_not_ready`/`tooth_not_registered` count values only; fused phantom: A-4 says `envelope_mm=dependency:crest` with no `link_not_ready` (636 envelope nulls listed, none held - command 3); test and breakage hold it. The numbering gate still counts findings without a value - RC5B-01 |
| RC5A-03 | fixed | entry `contract: dental-seg's restoration values not its schema's` (`pontic, temporary_crown` found once in `findings.yaml`); `test_dental_segs_listed_values_are_its_own_schemas` compares the lists and fails on it |
| RC5A-04 | partly | `chooseLens`'s catch returns when `state.lens !== id`, and the `--lens-switch` check fulfils a held first answer with a 500 and asserts no `#lens-error` (its breakage is caught by `lens_switch_fail_error == 0`, by reading); but `loadAll` (`viewer.js:151-158`) still sets `state.lensError` whichever lens is chosen by then: a lens open during a reload, another chosen, the first's request fails - the error is drawn in the chosen lens's pane and stays after its own answer comes (`loadLens` clears `lensError` only when it starts). Д-188 «a late answer … is dropped, a failure as a success» and PLT-LENS-02 hold for `chooseLens` only |
| RC5A-05 | partly | the lens gives `scan_frames` and the page heads each group and the list of results with the scan links of the file's jaws - the RC5A-05 scenarios are fixed; but a row copies the scan link's level and reasons without the registration's own standing: where the file's registration does not stand while its scan's jaw is placed (another CBCT, its numbers withheld) the header says «наближений», no reason, for a file none of whose values rests on it - RC5B-02 |
| RC5A-06 | fixed | `_seg_object_flags` (flags with `target.object`) goes with `tooth:object` and `object`; an object whose `attached_to_teeth` names only an instance the file does not hold says `attached_to_teeth=<id>`, `tooth=absent`; tests and four breakages hold them. Corners left (an absent id beside a held one, …): RC5B-04 |
| RC5A-07 | fixed | `_standing` adds `registration=<id>:numbers_withheld:<why>` from `registration.numbers_withheld`; in memory (fused, scan-right lower confirmed, `cbct_result=None`) 0 values shown, `numbers_withheld:cbct_result=null` said (command 5); test case and breakage hold it |
| RC5A-08 | fixed | `lens_reason_link_not_ready` reads «суміщення зі сканом не дає поставити значення на пацієнта» (true of every cause), `lens_values_held`'s meaning names the scan-frame reasons, `aligners.yaml`'s comment, `phase5.md` §8's route (`?lens=`, `?ids=1`, none) and Д-180 («every registration of the value's jaw…») say the code |
| R5A-04 | fixed | the crown parts of a tooth dental-seg gives no number are read at its arch with its nearest number, its code and its flags (`_seg_crown(…, numbered=False)`), its object said once at the arch; A-1's patterns hold them; test (`…relates_to_no_numbered_tooth…`) and four breakages |
| R5A-08 | fixed | `phase5.md:294-295`, PLT-LENS-04, `glossary.yaml` `lens_q_bone_limits` and `aligners.md` A-4 now say «until its margin is approved and the tooth reviewed (`awaiting_review`)», true of `bone.envelope` (`reviewed` never passed, `bone.py:423`); a level holding a number is given |
| R5A-09 | partly | the named-only teeth with the fusion's own reasons are said with them, a withheld number is held, `no_scan_study` is its own code in `_answer`; but (1) a named-only tooth with a withheld number is now counted under `module_blocked` as a value held back (germ: A-3 and A-4 `held=6`, all six without a value) - RC5B-01; (2) the new `_scan_frames` says `no_registration` («немає суміщення з КПКТ системи пацієнта») for a registration whose scan study is unknown - R5A-09's second clause back in the new code - RC5B-02 |
| R5A-15 | partly | the other parts stand fixed; `docs/STATUS.md` still does not say what lens 2 built (CLAUDE.md rule 1; Д-190 claims it does): its «Phase» section (lines 96-123) has no word of lens 2, «What exists» (153-156) names case document 0.8.0 and `lenses/orthodontics.yaml` only, «Next step» (185) says «aligners (built, reviewed; its re-check next - section "Phase")» after that re-check was made and fixed, and line 199 says «ЗК-01…ЗК-23» beside line 169's «ЗК-01…ЗК-27» |

## 2. New findings

### RC5B-01 — major — the numbering gate still counts findings without a value as «values held back»: Д-186's «`held` counts values alone» does not hold (germ phantom: A-4 «значень притримано: 6», none of them a value)

- **Where:** `src/dentalcase/lenses/__init__.py:332-338` (`gone` - every finding of a withheld number or quadrant, with a
  value or not - and `held=len(gone)`). Claims that do not hold: `docs/decisions.md:767` Д-186 (title «A finding without
  a value is never a value held back»; «`held` counts values alone»), `docs/phase5.md:336-337` («every finding without a
  value is said with its reasons and never counted»), `docs/requirements.csv:42` PLT-LENS-04 («a finding without a value
  said with its own reasons, never counted: Д-186»), `docs/lenses/aligners.md:22` (A-3, and A-4 «as A-3»: «a value the
  file does not give said with its reasons, never counted»), glossary `lens_values_held` («How many values … a reason
  holds back»; Д-163). Tests that pin the opposite: `tests/test_lenses.py:888-890` (`held["held"] > 0` on the germ
  phantom, where every finding the gate holds in A-3 is without a value) and `:784` (`held == len(gone) == 6` on the
  synthetic case: four of the six hold no value - the two pairs' gaps below resolution and their disabled verdicts,
  command 11).
- **What is wrong:** RC5A-02's fix made the scan-frame gates count values alone; the numbering gate (and the other
  finding-level gates of the framework) still count every finding they hold. A null held back by its number cannot be
  listed (its number may not be shown), so it has to be said somehow - but not as a value.
- **Failure scenario (rebuilt germ phantom, shipped parameters; commands 3, 6):** A-3 and A-4 each say
  `module_blocked … numbering_withheld=41…47, numbering_not_assessed=lower_right · значень притримано, не показано: 6`;
  the six are the `tooth` findings of 41, 42, 43, 44, 45, 47 that the planner file names only as not assessed - no
  value in any frame. Under «Межі кістки для переміщень» the page thus says six envelope values exist and are held,
  while dental-ct gives no envelope for any tooth (the brief: «межі переміщень порожні, доки я не затверджу запас»). The
  same with both pairs confirmed (A-3: 6 held, 0 with a value); A-2: 15 held, 10 of them without a value. It is the
  defect RC5A-02 named (a count of «значень» for findings the module never gave - here the clinician is led to unblock
  dental-ct's numbering for values that do not exist), through the gate RC5A-02's fix did not touch, and the decision
  says it is gone.
- **Fix:** count values alone in `held` at every gate, and say the findings without a value a number holds back as their
  own count (e.g. `held_not_given`, «значень, яких модуль не дав, притримано за номером: n») - never listed; or keep one
  count, word it as findings («знахідок притримано») and correct Д-186, §9, PLT-LENS-04 and `aligners.md`. Change the two
  tests to assert the split (germ A-4: values 0, findings without a value 6); a breakage that counts a null as a value.

### RC5B-02 — minor — `scan_frames` rows copy the scan link without the registration's own standing: a file none of whose values rests on a link is headed «наближений», and a registration without a scan study is said as «no registration»

- **Where:** `src/dentalcase/lenses/__init__.py:107-129` (`_scan_frames`: each row's level and reasons are those of
  `links["scan:<scan>:<jaw>"]`; `_standing(doc, ctx, g)` is never asked; `g["scan_study"] is None` gives
  `reasons: ["no_registration"]` beside a `registration_id`); `apps/patient-viewer/web/viewer.js:543-549`
  (`resultLinks`: a level other than semantic gets no warning; the rows head every group of the result, values or
  nulls, and its entry in the list of results). Claims: Д-188 («each jaw of its findings with the registration that
  holds the file, the scan link it rests on, its level and reasons, and none where no registration holds the jaw»),
  `phase5.md:337-338`, the function's docstring («A jaw no registration of the file holds: no link»).
- **What is wrong:** the gate (`_standing`) and the header disagree wherever a registration does not stand while its
  scan's jaw is placed: phase 2 places a scan's jaw through the patient frame's CBCT and weighs only that CBCT's pairs
  (`registration.links`), and it does not weigh `numbers_withheld`.
- **Failure scenario (in memory on the rebuilt fused phantom, scan-right lower confirmed as the tests' `confirm()`
  leaves it; command 5):** (a) the link placed through another CBCT (`placed_as_in.study_key = cbct-b` - R5A-01's case of
  a second CBCT, perhaps another patient's): A-3 shows 0 of `dental-ct:10`'s values, `link_not_ready
  scan:scan-right:lower:placed_through_another_cbct`, while `scan_frames["dental-ct:10"]` lower is
  `approximate`, reasons `[]` - the page heads that file in the list of results and its groups «значення в системі
  скану через зв'язок jaw=lower scan:scan-right:lower рівень зв'язку: наближений», no reason; (b) its analysis not
  paired (`cbct_result=None`, RC5A-07's case): the same; (c) its scan's dental-seg result not in the case
  (`scan_study=None`): the lens says `registration=dental-ct:9:lower:no_scan_study`, the row `link_id None`,
  `["no_registration"]` - «немає суміщення з КПКТ системи пацієнта» while a registration holds the jaw. No value is
  shown under such a header and the not-assessed list names the stop, hence minor; but the header states a link level
  for values that rest on no link - what R5A-10 and RC5A-05 were about.
- **Fix:** build each row from `_standing`: the link's level and reasons only where the registration stands, else
  `semantic` with the registration's own stops as reasons (glossary words for `placed_through_another_cbct`,
  `numbers_withheld`, the registration's identity/side/contradiction, `no_scan_study`); test the three changes of
  `test_a_planner_file_rests_on_its_own_registration…` against the rows; a breakage.

### RC5B-03 — minor — A-1's crown mesh is never given in a case the platform runs, and the platform's own omission is said as the module's

- **Where:** `src/dentalcase/orchestrate.py:65` (the guard lets `dentalseg predict` take `--out`, `--dentition`,
  `--checkpoint` only) and `:270-271` (the step's command, without `--crowns`); dental-seg `cli.py:1430` (`--crowns`
  writes `crowns/<scan_id>_<FDI>.stl`), `document.py:238-239` (`crown_mesh: null`, `null_reasons.crown_mesh =
  "not_requested"` without crown files); `docs/decisions.md` Д-1/ЗК-19 (a document a person labelled -
  `import-v1` - has no crowns to export). Claims: `phase5.md:280-281` («dental-seg gives per tooth its crown mesh (a
  file reference with its sha256)»), `aligners.md` A-1 and Д-177 (the scan's crowns for attachments), whose «Not
  assessed when» names only «dental-seg's own null reasons».
- **What is wrong:** the brief's first aligner input («коронки й поверхні під атачменти») can never be shown: a
  `predict` the platform runs is never asked for crowns, and a labelled document has none. A-1 says it under
  `module_cannot` («модуль значення не дав», code `crown_mesh=not_requested`) - the platform's choice under the module's
  heading (the rule of Д-173 the other way round) - and no decision or specification line records it.
- **Failure scenario (the three rebuilt phantoms; command 3):** A-1 is `not_assessed` on every scan result, its codes
  `crown_mesh=not_requested` for every tooth; a real case's `predict` step gives the same.
- **Fix:** decide (the user's call: such crowns come from dental-seg's unreviewed labels) whether the step asks for
  `--crowns`; until then say it in `aligners.md` A-1 and §9 as the platform's (the step does not request crowns; a
  labelled document has none, ЗК-19), and give it a platform reason rather than `module_cannot`.

### RC5B-04 — minor (latent) — dental-seg relations the extractor still drops or misnames

- **Where:** `src/dentalcase/findings.py:593-594` (an object related to any numbered tooth is said only with it),
  `:595-598` (`absent` only on that path), `:646-649` (`covered = []` and no objects for a tooth without a number),
  `:607-616` with `:680` (`_unpaired_gap` says `neighbour=not_numbered` for a neighbour the file does not hold). Claims:
  Д-189 («a relation to a tooth the file does not hold is said absent»), Д-182/PLT-H13 (an object never silent), the
  `contact:gap_mm` row of `findings.yaml`; `tests/test_findings.py:711-712` pins `neighbour=not_numbered` for instance 9,
  which the file does not hold.
- **Failure scenarios (the module's example, in memory; command 8):** (1) object 1 attached to 41 and to instance 9 (not
  in the file) → only `tooth:object 41 relation=attached`, 9 silent; (2) attached to a tooth without a number and
  covering 41 → `tooth:object 41 relation=covered`, the attachment to the unnumbered tooth silent; (3) a tooth without a
  number naming object 7 the file does not hold → no code names 7 (for a numbered tooth: `covered_by_objects=7`,
  `object=absent`); (4) a contact of 41 with instance 9 → `neighbour=not_numbered`. Latent: dental-seg's code fills
  neither relation list and writes no contact (ЗК-24, ЗК-26); its schema allows all four.
- **Fix:** say every relation the module writes: an absent id on every path (`attached_to_teeth=<id>`/`tooth=absent`,
  `covered_by_objects=<id>`/`object=absent`, a tooth without a number included), the relation to a tooth without a
  number beside the numbered one (`nearest_fdi=`), `neighbour=absent` for a contact; tests.

### RC5B-05 — minor — words behind the code

- PLT-LENS-04 (`requirements.csv:42`): «its independent review R5A-01…R5A-15 fixed: Д-180…Д-185» - no word of the
  re-check RC5A or of Д-186…Д-190 (it cites Д-186 inline); its list of what holds a value omits the registration's
  numbers withheld (Д-187) and a tooth the file names as withheld (Д-186).
- PLT-FIND-01 (`requirements.csv:43`): its decisions stop at Д-178, although Д-182, Д-183, Д-184, Д-186 and Д-189
  changed the record (objects at the arch, a planner tooth's marks, `interdental.<jaw>`, `not_assessed.numbering`, the
  crown parts of a tooth without a number).
- `phase5.md:296-297`: «the teeth of a jaw with no scan, or whose number the analysis withholds, only in its table of what
  it did not assess» - so are a tooth with no crown paired, a crown on another CBCT tooth and a jaw dental-ct could not
  register (`dependency:scan_crown`, `dependency:scan_numbering`, `dependency:scan_registration`: the fused phantom's
  `38=dependency:scan_crown`), which the code reads (`CT_FUSION_OWN`).
- **Fix:** reword the three.

## 3. Checked and found sound

- **The gate against phase 2:** `STOP_IDENTITY`/`STOP_SIDE` are `links()`'s stops and what `review.decided` makes of a
  clinician's cause or disagreement (`pair_inconsistent`, `laterality_conflict`); `_stopped_by_contradiction` is phase
  2's own; `numbers_withheld` is phase 2's (pairing missing, either study undeclared, a result withheld whole or by a
  contradiction); `placed_as_in.study_key` is always the patient frame's CBCT.
- **Findings without a value passing the scan-frame gates** show no value; their numbers pass the CBCT study's
  declarations (source-level `needs_declarations`) and the numbering gate (the study's analyses, the fusion's quadrants,
  and now the file's own `limited.numbering`/`not_assessed.numbering`). The scan study's declarations are not asked of a
  null (only `numbers_withheld` asks them, of values) - latent: the previous re-check found that removing a scan study's
  declarations takes every dental-ct result out of the case (not re-run here).
- **`CT_FUSION_OWN` against `export_scan_frame`:** its four reasons are exactly the fusion's (`fusion.py:849, 865,
  926`); every other `teeth.<n>` key comes from `planner_export`'s copy of `not_assessed.numbering` (`pipeline.py:346-347`,
  `setdefault` keeps it first); dental-ct's numbering reasons today (`no_class:primary_tooth`, `param_pending:…`,
  `dependency:numbering`) are none of the four; a reason dental-ct adds later falls on the safe side (held).
- **dental-seg 2.0 against the extractors:** `target.tooth` is the instance id and `teeth[].flags` is filled from it; a
  supernumerary tooth has `fdi: null` and its `nearest_fdi`; objects and teeth relations, contacts, margin, restoration,
  eruption as `document.py` writes them; the listed values equal the schema copy (the test passes).
- **The envelope:** `bone.envelope` gives a level only with the margin approved and `reviewed`; `planner_export`
  flattens the null levels' reasons; a level holding a number is given, a null one says the list.
- **Server and page:** `?lens=` one lens recorded alone; the `--lens-switch` check holds the first answer and lets it
  through as a success, then as a 500 (by reading); the page writes a pair `fdi=a-b`; every new glossary term has `uk`
  and `en`; no date, card number or raw name in any code.
- **The breakages:** all 108 lens 2 entries' texts found exactly once and every broken Python file compiles (command 9);
  the entries of this round reasoned one by one against the assertions of the tests they name (`… names as withheld
  shown`, `… limits shown`, `… not said as such`, `… counted as one held back`, `… numbers phase 2 withholds …`, `… jaws'
  scan links`, `… scan link not read`, the two page entries of a lens no longer chosen, `… restoration values …`, the
  four of a tooth without a number, the four of objects' flags and relations) - each would be caught. Not run.

## 4. Commands and outputs

All with `/home/claude/dental_os/.venv/bin/python` (scripts with `-I`), scripts under `/tmp/recheck5b_pt/s` (removed
with the folder).

1. `git -C /home/claude/dental_os status --short; git log --oneline -3; git diff --stat` → HEAD `a0b264b`; 22 files
   changed, 1975 insertions(+), 116 deletions(-); untracked `docs/lenses/aligners.md`, `lenses/aligners.yaml`. Checked
   again after a restart of the session: unchanged.

2. `for c in fused germ fov; do cp -a /tmp/p5cache/$c/case /tmp/recheck5b_pt/${c}_case; done` then `manifest.refresh`:
   ```
   fused_case 0.9.0 21 2909 8.5 s
   germ_case 0.9.0 6 734 1.6 s
   fov_case 0.9.0 9 807 2.0 s
   ```

3. The aligner lens on the three rebuilt phantoms (`lenses.view(doc, "aligners")`, excerpt; `teeth=` the numbers of the
   findings a reason lists):
   ```
   == fused_case
   A-1 not_assessed … module_cannot scan-right ['closed_crown=not_implemented_in_this_version', 'crown_mesh=not_requested', …]
   A-3 not_assessed
       link_not_ready cbct-a ['registration=dental-ct:3:lower:not_assessed', 'scan:scan-lower-only:lower=awaiting_clinician'] held= 66
       module_cannot cbct-a ['11=no_scan', … +7] findings=25 teeth=[11, …, 27, 31, 32, 33, 37, 38, 41, …, 47]
       link_not_ready cbct-a ['registration=dental-ct:5:lower:contradiction_unresolved', …] held= 131
       module_cannot cbct-a ['38=dependency:scan_crown', '44=dependency:scan_crown', '45=dependency:scan_crown',
                             'center_of_resistance=null', 'root_length_mm=cej_not_found', …] findings=26
   A-4 not_assessed
       module_cannot cbct-a ['11=no_scan', … +7] findings=80
       module_cannot cbct-a ['38=dependency:scan_crown', …, 'envelope_mm=dependency:crest'] findings=135
       module_cannot cbct-a ['14=dependency:scan_crown', '24=dependency:scan_crown', 'envelope_mm=dependency:crest'] findings=140
       module_cannot cbct-a ['envelope_mm=dependency:crest'] findings=150   (twice)
   scan_frames: dental-ct:4 [{'jaw': 'lower', 'registration_id': 'dental-ct:3:lower', 'link_id': 'scan:scan-lower-only:lower',
                'level': 'semantic', 'reasons': ['awaiting_clinician']}, {'jaw': 'upper', 'registration_id': None,
                'link_id': None, 'level': 'semantic', 'reasons': ['no_registration']}] …
   == germ_case
   A-2 partly_seen … module_blocked cbct-g ['numbering_withheld=41', …, '47'] held= 15
   A-3 not_assessed … module_blocked cbct-g ['numbering_withheld=41', …, '47', 'numbering_not_assessed=lower_right'] held= 6
       link_not_ready cbct-g ['registration=dental-ct:3:lower:not_assessed', …] held= 107
       module_cannot cbct-g ['38=dependency:scan_crown', 'center_of_resistance=null', …] findings=20
   A-4 not_assessed … module_blocked cbct-g [… 'numbering_not_assessed=lower_right'] held= 6
       module_cannot cbct-g ['38=dependency:scan_crown', 'envelope_mm=dependency:crest'] findings=109
   == fov_case
   A-3 … link_not_ready cbct-f ['registration=dental-ct:3:lower:not_assessed', 'scan:scan-moved:lower=awaiting_clinician'] held= 66
   A-4 … module_cannot cbct-f ['envelope_mm=dependency:crest'] findings=66   (twice)
   A-5 not_in_v1 None ['target_state_not_in_case']   (all three)
   ```
   (fused A-4 envelope nulls listed: 66 + 132 + 138 + 150 + 150 = 636, none held.)

4. RC5B-01, what the numbering gate holds on the germ phantom (recomputed from the specification and split):
   ```
   A-3 [('module_blocked', 'cbct-g', 6)]
   A-4 [('module_blocked', 'cbct-g', 6)]
      dental-ct:4 A-3 held by number: 6 with a value: 0 without: 6 [(41, 'tooth'), (42, 'tooth'), (43, 'tooth'), (44, 'tooth'), (45, 'tooth'), (47, 'tooth')]
      dental-ct:4 A-4 held by number: 6 with a value: 0 without: 6 [(41, 'tooth'), … (47, 'tooth')]
   ```

5. RC5B-02 and RC5A-07, in memory on the rebuilt fused case (scan-right lower confirmed as `confirm()` leaves it, then one
   change each):
   ```
   confirmed only | shown of dental-ct:10 : 66 | A-3 stop: []
        scan_frames[dental-ct:10] lower: [{… 'link_id': 'scan:scan-right:lower', 'level': 'approximate', 'reasons': []}]
   placed through another CBCT | shown of dental-ct:10 : 0 | A-3 stop: [('link_not_ready', ['scan:scan-right:lower:placed_through_another_cbct'], 149)]
        scan_frames[dental-ct:10] lower: [{… 'link_id': 'scan:scan-right:lower', 'level': 'approximate', 'reasons': []}]
   its analysis not paired (numbers withheld) | shown of dental-ct:10 : 0 | A-3 stop: [('link_not_ready', ['registration=dental-ct:9:lower:numbers_withheld:cbct_result=null'], 149)]
        scan_frames[dental-ct:10] lower: [{… 'link_id': 'scan:scan-right:lower', 'level': 'approximate', 'reasons': []}]
   its registration's scan study unknown | shown of dental-ct:10 : 0 | A-3 stop: [('link_not_ready', ['registration=dental-ct:9:lower:no_scan_study'], 149)]
        scan_frames[dental-ct:10] lower: [{'jaw': 'lower', 'registration_id': 'dental-ct:9:lower', 'link_id': None, 'level': 'semantic', 'reasons': ['no_registration']}]
   ```

6. RC5B-01 with both germ pairs confirmed in memory:
   ```
   A-2 partly_seen shown 15 module_blocked: [(['numbering_withheld=41', …], 15)]
        dental-ct:1 cbct_analysis held by number: 15 with a value: 5 without a value: 10
   A-3 partly_seen shown 107 module_blocked: [(['numbering_withheld=41', …], 6)]
        dental-ct:4 cbct_planner_scan_frame held by number: 6 with a value: 0 without a value: 6
   A-4 not_assessed shown 0 module_blocked: [(['numbering_withheld=41', …], 6)]
        dental-ct:4 cbct_planner_scan_frame held by number: 6 with a value: 0 without a value: 6
   ```

7. Targeted tests:
   - `cd packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache python -m pytest tests/test_lenses.py -q -p no:cacheprovider --basetemp=/tmp/recheck5b_pt/pt -k "aligner or scans_frame or own_registration or numbers_its_studys or withheld_number_is_never or contradicting_its_place or a1_says or does_not_place or quadrant_its_fusion or pair_of_teeth or contact_dental_seg or clinicians_confirmation or entry_on_every_lens"` → `15 passed, 35 deselected in 26.61s`
   - `… pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/recheck5b_pt/pt2 -k "dental_seg or planner or interdental or listed_values or kinds_of_entity or marks_on_a_verdict or pair_of_teeth"` → `13 passed, 46 deselected in 4.33s`

8. RC5B-04, `FD.extract("dental-seg", "scan_segmentation", …)` on the module's example (`scan_lower_ortho.json`; 41 is
   instance 1, 31 instance 2):
   ```
   1 attached to 41 and to absent 9 -> [('tooth:object', 41, 'attachment', ['object_id=1', 'subtype=null', 'relation=attached'], None)]
   2 attached to the unnumbered tooth, covering 41 -> [('tooth:object', 41, 'attachment', ['object_id=1', 'subtype=null', 'relation=covered'], None)]
   3 unnumbered tooth names absent object 7 -> [('object', 'lower', 'attachment', ['object_id=1', 'subtype=null', 'relation=empty_list'], None)] | any code naming 7: []
   4 contact with absent instance 9 -> {'kind': 'tooth', 'fdi': 41, …} {'reason': 'value_not_taken', 'codes': ['neighbour_instance_id=9', 'neighbour=not_numbered', 'value_not_taken']}
   ```

9. The breakage script's texts, without running it (its `M` read by `exec` of the file up to `ARGS =`; each lens 2
   entry's `old` counted in its file, the broken Python compiled):
   ```
   all entries 335 lens 2 entries 108 problems []
   ```

10. By reading (no command): `viewer.js:151-158` (`loadAll`'s catch), `:166-177`, `:437-456`, `:509-549`;
    `browser_check.py`'s `--lens-switch`; `orchestrate.py:65, 270-271`; dental-seg `document.py:196-340`, `cli.py:1430`;
    dental-ct `fusion.py:829-943`, `pipeline.py:323-391`, `bone.py:266-298`.

11. The six pair findings `test_lenses.py:784` counts as held (`synthetic.make_case(…, MODALITIES)`, the test's own
    selection of pairs with 16):
    ```
    6 [(17, 16, 'interdental:contact_gap_mm', None), (17, 16, 'interdental:contact_to_crest_mm', 4.3),
       (17, 16, 'interdental:verdict:papilla_risk', None), (16, 15, 'interdental:contact_gap_mm', None),
       (16, 15, 'interdental:contact_to_crest_mm', 4.7), (16, 15, 'interdental:verdict:papilla_risk', None)]
    ```

Not run: the full suites, `test_serve.py`, `test_build.py`, the browser tests, the breakage script.

**Counts:** re-checked - fixed 8 (RC5A-01, RC5A-02, RC5A-03, RC5A-06, RC5A-07, RC5A-08, R5A-04, R5A-08), partly 4
(RC5A-04, RC5A-05, R5A-09, R5A-15), not 0. New findings - critical 0, major 1 (RC5B-01), minor 4 (RC5B-02…RC5B-05).
