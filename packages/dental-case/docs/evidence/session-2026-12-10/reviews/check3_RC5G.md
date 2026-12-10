# Check RC5G — lens 5 (prosthodontics): the fixes of re-check RC5F (RC5F-01…RC5F-07; Д-231…Д-233)

Checker: an independent agent, read-only on `/home/claude/dental_os` (no edit, no git command that changes state; the
only reads of the tree were `git diff`/`git show`/`git archive HEAD` and plain file reads). Copies: the working tree's
`packages/dental-case` and `packages/dental-face` under `/tmp/rc5g/packages` (taken 04:53 EET; at the end `diff -rq` of
the tree's `packages/dental-case` against the copy: identical, so the tree did not move while I checked), HEAD's under
`/tmp/rc5g/head` (`git archive HEAD`), and a hybrid (the tree's package with HEAD's `lenses/__init__.py`) under
`/tmp/rc5g/hybrid`. Python: `/home/claude/dental_os/.venv/bin/python`,
`PYTHONPATH=<copy>/packages/dental-case/src:<copy>/packages/dental-face/src`, `DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache`
(read only: the germ, fov and fused cases copied from it and built again with `manifest.refresh`; `made_by.json` names
the sha256 of `orchestrate.py`, which is the same in HEAD and the tree). `/tmp/rc5g` deleted at the end, with the
scripts named below (`scripts/*.py`, mine); their outputs are quoted here.

Not run: the browser tests (as instructed - every statement about the page comes from reading `viewer.js`); the
breakage run (I ran `--check`, and four breakages of my own in throw-away copies, quoted where used; the 14 entries of
the block "the re-check of lens 5's fixes" and the six changed earlier ones are judged by reading).

## Tests run in the copy

```
pytest -p no:cacheprovider --basetemp=/tmp/rc5g/pt_test_findings -q tests/test_findings.py   83 passed in 22.60s
pytest -p no:cacheprovider --basetemp=/tmp/rc5g/pt_test_case     -q tests/test_case.py       22 passed in 11.69s
pytest -p no:cacheprovider --basetemp=/tmp/rc5g/pt_test_lenses   -q tests/test_lenses.py     89 passed in 80.11s (0:01:20)
python3 -I packages/dental-case/scripts/breakages_phase5.py <copy root> --check               644 breakages: texts found, syntax holds
```

(644 = the re-check's 630 + the 14 entries of the new block.)

## Lenses 1-4 against HEAD

Four cases built twice - with the tree's package (case document 0.12.0) and with HEAD's (0.11.0): the synthetic full
case (`synthetic.make_case(..., MODALITIES)`) and the germ, fov and fused phantoms. Each lens view normalised to
(result, quantity, entity, value, codes) per finding, reasons with their codes and counts, inventory rows, problems.

- As built: HEAD's lens code against the tree's on the same (tree) documents - lenses 1-4 identical on all four cases
  (16 of 16); HEAD (its documents, its code) against the tree (its documents, its code) - identical (16 of 16).
- With dental-ct's marks planted **as its adapter and extractor carry them** (`scripts/scen.py mark_limited`: the
  tooth added to the analysis's `observations.numbering_withheld` - `adapters.py:525-529` puts every tooth with
  `limited.numbering` or `not_assessed.numbering` there - and `limited.numbering=…` on each finding the extractor gives
  the tooth's `number` codes, the planner file's too), and with a jaw left partly unnumbered: six scenarios (16, 37, 31,
  26 limited; upper / lower teeth unnumbered) × four cases, HEAD's lens code against the tree's: lenses 2-4 identical
  in all 24; lens 1 differs in 21 of 24, **only in O-16**: the absences of a jaw a numbering check limits and of a jaw
  left partly unnumbered now held, counted, with `numbering_checked_jaw=<jaw>` / `unnumbered_teeth_left=<label>`
  (e.g. full case, 31 limited: HEAD shows 46 missing and 48 absent, `held: 2`; the tree holds them, `held: 4`; fused,
  lower teeth unnumbered: HEAD lists 34, 35, 36, 46 missing and 48 absent with no reason; the tree holds 5, said with
  the label). Each change is right by Д-168/Д-215/Д-220 and is said (Д-231(b)). No present tooth is lost, no hold is
  silent (the label's own row stays listed).
- With the marks planted **on the findings alone** (as the re-check simulated RC5F-02): O-11, O-12 and lenses 2-4
  differ as well - see RC5G-01: that document is one the adapter never writes.
- P-1's absences equal O-16's absence rows in every scenario on all four cases (36 runs; `scripts/scen_p1o16.py`).

## RC5F-01…RC5F-07

| Finding | Verdict | Evidence |
| --- | --- | --- |
| RC5F-01 (major) P-1 held absences O-16 showed; untested; "as O-16" false | **fixed** | `_inventory` (`lenses/__init__.py:716-763`) holds a marked tooth, an absence in a withheld/marked segment, in a numbering-checked jaw (`by_jaw`) and in a partly unnumbered jaw (`by_label`), counted, codes said; P-1 = O-16 in 36 of 36 scenario runs; `test_an_absence_waits_in_every_question…` (test_lenses.py:2205) holds both holds for P-1 and O-16; entries at breakages_phase5.py:969-976; the comment, the spec, section 12 and the docstring now true of the code. Left: O-16's count of the label-held absences held by no test (RC5G-02a); the P-1 tests choose their expectations through `lenses.ABSENCES` (RC5G-03) |
| RC5F-02 (major) a crown on a marked 16 shown in P-1; O-11, O-12 too | **fixed in code, but the defect did not exist on any document the platform builds** | `_marked_numbers` (`:255-265`) reads the marks from every finding of the result and its study's analyses. But `numbering_withheld` already lists every tooth dental-ct marks (`adapters.py:525-529`), and `_withheld_numbers` read it in every question before this fix: with the mark planted as the adapter writes it, the code without `_marked_numbers` holds the crown on 16 and the one touching 17 in P-1, O-12's widths and O-11's class and depth (0 pointed at in each). The exposure exists only on a document whose findings carry the mark and whose observations do not. The records say otherwise: RC5G-01 |
| RC5F-03 (major) the borrowed-plane gate held only dental-ct's marks | **fixed** (with new findings) | the extractor carries `frame_borrowed=<jaw>` on every value of the tooth (`findings.py:432-434`; test plants `frame_borrowed: true` on 33); `_borrowed_jaws`/`_jaws_of`/`FRAME_FREE` hold every dental-ct value resting on such a jaw from a CBCT not in habitual occlusion: with the lower jaw marked as dental-ct's pipeline marks it, the root in bone, the tooth verdicts, root proximity, the canal relation, bone, pairs, TAD sites, eruption and the planner files' envelope are held, counted, `frame_borrowed=lower` said; only `tooth:axis`, `tooth:crown_tip`, `tooth:n_roots` and the inventory stay shown (full and fused cases, `scripts/scen_borrowed.py`); the other jaw's values untouched (0 held of the other jaw in 6 runs: full, fused, germ × upper/lower); a planner file in a scan's frame held through its study's analysis (A-3 shows the lower axes and root counts only, `scripts/scen_planner.py`); an enabled verdict on a held value never in the draft list (test). Dental-ct's code read: everything in FRAME_FREE is from `raw_geometry`/`inventory`/`restorations` (no plane). New: placements recorded before the gate (RC5G-04), frame-free values over-held (RC5G-05), controls untested (RC5G-02b, c) |
| RC5F-04 (minor) definitions test missed a deleted definition; tip by a literal | **fixed** | `set(FD.CT_TOOTH_MEANING) == {CT_TOOTH_PROSTHETIC} - {"n_roots"}` and one `basis=` per value catch a deletion (entry :960); the tip's value held to `(crown_tip - origin)·occlusal` from the fixture's own frames (`frame.py:34-35, 65-68`) on > 20 teeth within 0.05 mm |
| RC5F-05 (minor) controls without a breakage entry | **fixed** for every control it named | entries :948 (bone reason alone), :951 (Kennedy words dropped), :960 (definition's presence), :965-987 (marked numbers, inventory holds, restorations by label, borrowed jaw, FRAME_FREE, `frame_borrowed=` read); by reading each fails its listed tests for its own reason. New controls without an entry or a test: RC5G-02 |
| RC5F-06 (minor) a crown of a partly unnumbered jaw shown by a neighbour's number | **fixed** | `by_label` (`:555-557`) holds a restoration by the quadrants of the teeth it names; test (b) of `test_an_absence_waits…` (upper unnumbered: crown on 16 held); entry :977. New: the held crown is still named through 16's own reasons (RC5G-06) |
| RC5F-07 (nit) words | **partly fixed** (5 of its 6 items) | spec P-4 "no plane: the root in bone not written…" true (`teeth.py:256-260`, `pipeline.py:131-136`); Д-230's range; the yaml comment; the page test's docstring; `not_a_point_or_line`. The reason's glossary meaning now names the borrowed plane; `lens_values_held` does not, and `frame_borrowed=<jaw>` is still a raw code (RC5G-08) |

Counts: fixed 5 (RC5F-01, -03, -04, -05, -06), partly fixed 1 (RC5F-07), fixed in code but its premise unreachable 1
(RC5F-02), not fixed 0.

## New findings

### RC5G-01 — minor — RC5F-02's defect is not reachable on a document the platform builds; Д-231(a), section 12, STATUS and two docstrings record a defect that was not there, and its test holds only the redundant path

Files: `src/dentalcase/adapters.py:524-529` (the real control); `src/dentalcase/lenses/__init__.py:255-260`
(`_marked_numbers` docstring: "RC5F-02: a question that reads no per-tooth value of the tooth learnt of no mark");
`docs/decisions.md:888` (Д-231(a): "before, a question learnt of a mark only from the findings it read itself, so P-1
showed a crown on a marked 16 that P-4 held, O-12 the widths between a marked 16 and 26 and O-11 the class of 38
measured against a marked 37"); `docs/phase5.md:578-580`; `docs/STATUS.md:214-215` ("O-11's class against a marked 37
and O-12's widths with a marked molar too"); `tests/test_lenses.py:2161-2203` (`_mark_tooth` marks the findings
alone; docstring "carried on the tooth's own values alone").

What is wrong: dental-ct's adapter lists in `observations.numbering_withheld` every tooth whose record carries
`not_assessed.numbering` **or `limited.numbering`**, and `_withheld_numbers` read that list in every question before
this change. So on every case document the platform builds, a tooth a numbering check limits was already held in P-1
(the crown on it, the crown touching it), O-12 and O-11. The re-check planted the mark on the findings and not in the
observations - a document the adapter never writes (the contract accepts one analysis format, `ct_analysis.v0.2`,
whose observations always carry the list). The fix is harmless defence for such a document, but the decision journal,
section 12 and STATUS tell the user that committed lenses 1 and 4 showed values resting on a limited number: they did
not. The RC5F-02 test and breakage entries :965 and :969 hold only the redundant reading (they are caught only on
marks-only documents); a reader may take `_marked_numbers` for the control and the adapter's `or "numbering" in
limited` for spare (its only entry, breakages_phase2.py:538-540, empties the whole list).

Evidence (`scripts/adapter_check.py`, dental-ct's clinical fixture through `adapters.read_bytes`):

```
accepted True withheld before: []
accepted True withheld after limited.numbering on 16: [16]
findings of 16 with the mark: 32 ['bone', 'bone_envelope', 'bone_thickness_apical', 'bone_thickness_below_crest', 'dehiscence_fenestration', 'tooth']
```

The tree's code with `_marked_numbers` removed from every question and the inventory (`scripts/rc5f02.py`, full case):

```
consistent: 16 limited | P-1: pointed at 0 | held [(['numbering_withheld=16', 'numbering_checked_jaw=upper'], 3)]
consistent: 17 limited | P-1: pointed at 0 | held [(['numbering_withheld=17', 'numbering_checked_jaw=upper'], 3)]
consistent: 16 limited | O-12: pointed at 0 | held [(['numbering_withheld=16'], 4)]
consistent: 37 limited | O-11: pointed at 0 | held [(['numbering_withheld=37'], None)]
marks only: 16 limited | P-1: pointed at 1 | held [(['numbering_checked_jaw=upper'], 2)]
marks only: 16 limited | O-12: pointed at 4 | held []
marks only: 37 limited | O-11: pointed at 2 | held []
```

And HEAD's lens code against the tree's with the marks planted consistently: lenses 2-4 identical in 24 of 24,
lens 1 differing only in O-16 (above).

Fix: correct Д-231(a), section 12's re-check bullet, STATUS and the two docstrings (the adapter lists a limited tooth in
`numbering_withheld`; `_marked_numbers` reads the same mark a second time, for a document whose findings and
observations disagree); either make the parser refuse such a document (a mark not in `numbering_withheld`) or keep
the second reading and say why; plant the mark as the adapter writes it in one test of the real path.

### RC5G-02 — minor — three controls of the fixes are held by no test (and no entry): each removed, test_lenses.py passes 89 of 89

(a) O-16's count of the absences it holds for a partly unnumbered jaw (`lenses/__init__.py:747-750`, `n_held += 1`
in the label branch). Test (b) of `test_an_absence_waits…` checks the rows and the label code, never the count; the
entries change the other branch's count (:429-430) and drop `held=` (:433-435), not this one.

```
$ (copy: "if quad in unnumbered:\n n_held += 1\n by_label += 1" -> "if quad in unnumbered:\n by_label += 1")
$ pytest -p no:cacheprovider -q tests/test_lenses.py
89 passed in 79.48s (0:01:19)
full case, lower teeth unnumbered, O-16 reason with the breakage: {'reason': 'module_blocked', 'codes': ['unnumbered_teeth_left=lower_teeth'], 'study_key': 'cbct'}
                                                  tree:           {'reason': 'module_blocked', 'codes': ['unnumbered_teeth_left=lower_teeth'], 'study_key': 'cbct', 'held': 3}
```

36, 46 and 48 then leave the inventory uncounted (Д-163).

(b) FRAME_FREE's members but the roots counted and the inventory (`:220`): the RC5F-03 test checks `tooth:n_roots` and
the inventory stand; the axis, the crown tip (B-1) and the restorations are checked nowhere, and the entry (:983)
empties the whole tuple.

```
$ (copy: FRAME_FREE = ("inventory:*", "tooth:n_roots"))
$ pytest -p no:cacheprovider -q tests/test_lenses.py
89 passed in 83.80s (0:01:23)
```

(c) the borrowed jaw read through the study's analyses (`_borrowed_jaws`, `:275`, `_ct_ids`): no test has a planner
file with a borrowed jaw.

```
$ (copy: "for i in _ct_ids(ctx, r):" -> "for i in [r['result_id']]:" in _borrowed_jaws)
$ pytest -p no:cacheprovider -q tests/test_lenses.py
89 passed in 80.18s (0:01:20)
fused, lower registration confirmed, lower jaw flagged on the analysis, CBCT unknown - A-3 with the breakage shows:
  {'tooth:root': 11, 'tooth:apex': 11, 'tooth:axis': 11, 'tooth:cej': 11, 'tooth:root_length_mm': 11, 'tooth:n_roots': 11}
  (the tree: {'tooth:axis': 11, 'tooth:n_roots': 11})
```

(In a real planner file the copied `limited.<key>=dependency:frame_<jaw>` on `cej` and `root_length_mm` would usually
reveal the jaw by itself; my scenario plants the analysis's marks only.) Also without an entry, though tested: O-16's
`numbering_checked_jaw=` and `unnumbered_teeth_left=` codes (`:761-763`) and the condition `if held or by_jaw or
by_label` (`:760`).

Fix: assert O-16's `held` in test (b) (3 for the lower jaw); a B-1 assertion (axis, crown tip) and a restoration of the
flagged jaw in the RC5F-03 test; a planner-file case of a flagged jaw (A-3) with the planner's own marks absent; an entry
for each.

### RC5G-03 — minor — the P-1 absence tests take their expectations from `lenses.ABSENCES`; since `_inventory` reads it too, the two R5F entries that shorten it are caught by O-16 and by preconditions, never at P-1's own assertion

Files: `tests/test_lenses.py:2091, 2093` (`… f["quantity"] in lenses.ABSENCES`, both the absences expected and those
shown), `:2220` (`absences()`); `scripts/breakages_phase5.py:1141-1144` ("an absence shown by its own number alone":
`ABSENCES = ()`; "an absent third molar shown by its own number alone": `ABSENCES = ("inventory:missing",)`);
`lenses/__init__.py:741` (`_inventory` now `if f["quantity"] in ABSENCES`, the RC5F-01 refactor).

What is wrong: each entry now also makes O-16 drop the absences it no longer names - not listed, not held, not said
(a silence of H06) - and the germ P-1 test, filtering with the broken constant, cannot see the absence P-1 shows by its
own number: it fails at its precondition. Д-207 asks a breakage to be caught for its own reason.

Evidence (the third-molar entry in a copy):

```
$ pytest -p no:cacheprovider -q tests/test_lenses.py -rf
FAILED tests/test_lenses.py::test_the_inventory_of_teeth_holds_each_modalitys_own_teeth_and_renumbers_nothing
FAILED tests/test_lenses.py::test_a_tooth_dental_ct_says_is_missing_in_a_segment_whose_numbers_it_withholds_is_held_back
FAILED tests/test_lenses.py::test_each_row_of_the_findings_contract_names_every_question_that_reads_it_and_no_other
FAILED tests/test_lenses.py::test_the_prosthodontic_lens_holds_an_absence_with_the_numbering_of_its_segment
FAILED tests/test_lenses.py::test_an_absence_waits_in_every_question_for_a_jaw_a_numbering_check_marks_or_left_partly_unnumbered
5 failed, 84 passed in 86.20s
E       assert ({4} == {4} … and {46, 48} <= {34, 35, 36, 46}     # the germ P-1 test's precondition, not its P-1 check
E       assert {36, 46} == {18, 28, 36, 46, 48}                    # O-16 lost 18, 28, 48
```

Fix: name the two quantities literally in the tests; give `_rests_on_quadrants` and `_inventory` their own breakage
entries (e.g. the absence clause of `_rests_on_quadrants` removed) so that each entry breaks one control.

### RC5G-04 — minor (latent) — a value in a scan's frame that the borrowed-plane gate holds keeps its placement and link: the held value's tooth is named

Files: `src/dentalcase/lenses/__init__.py:570-606` (the link gate records `links` and `placements` for each value that
passes it) before `:607-623` (the borrowed-plane gate removes values afterwards); `apps/patient-viewer/web/viewer.js:530-542`
(a result's placements drawn under any of its shown findings).

What is wrong: before this change no `needs_link` source had an occlusal gate, so nothing was held after a placement
was recorded; now every dental-ct source has the borrowed-plane gate. A tooth whose values are all held for the
mandible state stays in `placements` (number, registration, level, marks, move) and its link in `links`: in the view
(the API and the CLI) always, on the page wherever another value of the same result is shown in that question. Д-163:
a value held back is counted, never pointed at. Latent today (A-4's envelope is never given by this dental-ct; in A-3
the frame-free axis and root count keep a flagged jaw's teeth shown).

Evidence (`scripts/scen_place.py`: fused, the right visit's lower registration confirmed, one envelope level of 31 given,
the lower jaw flagged as dental-ct's pipeline flags it):

```
habitual_occlusion A-4 findings: ['f1668'] | placements: [(31, 'approximate', ['limited_by_module', 'moved'], 0.18)] | links: ['scan:scan-right:lower'] | gate: []
unknown A-4 findings: [] | placements: [(31, 'approximate', ['limited_by_module', 'moved'], 0.18)] | links: ['scan:scan-right:lower'] | gate: [(['mandible_state=unknown', 'frame_borrowed=lower'], 1, 65)]
```

Fix: record placements and links after the last gate (for the values left in `fs`), or run the occlusal and
borrowed-plane gate before the link gate; a test.

### RC5G-05 — minor — FRAME_FREE leaves out values dental-ct takes from its segmentation alone: the apex's distance to the canal or sinus and a planner file's apex are held from a CBCT not in habitual occlusion, against Д-232's "but what it takes from its segmentation alone"

Files: `src/dentalcase/lenses/__init__.py:216-220`; dental-ct `analysis/structures.py:66-67` (`apex_distance_mm` =
the structure's distance map sampled at `t["apex"]`), `analysis/teeth.py:84-87, 93-96` (`apex` from `raw_geometry`, no
frame); `docs/decisions.md:889`, `docs/phase5.md:557-560`, `docs/lenses/prosthodontics.md` P-2 and "Everywhere".

Evidence: full case, lower jaw flagged, CBCT unknown (`scripts/scen_borrowed.py`): held with values
`('dental-ct:1', 'root_to_canal:apex_distance_mm', True) 7`; fused, lower registration confirmed (`scripts/scen_planner.py`):

```
habitual_occlusion A-3 shown of the planner: {'tooth:root': 11, 'tooth:apex': 11, 'tooth:axis': 11, 'tooth:cej': 11, 'tooth:root_length_mm': 11, 'tooth:n_roots': 11}
unknown A-3 shown of the planner: {'tooth:axis': 11, 'tooth:n_roots': 11}
```

The axis is shown, the apex it starts from held. (A planner file's root mesh is frame-free where its boundary is the
CEJ found on the enamel, `root_boundary=cej_enamel`, and rests on the crest where estimated.) Over-holding is the safe
side; the records claim more than the code does.

Fix: add `root_to_canal:apex_distance_mm`, `root_to_sinus:apex_distance_mm` and `tooth:apex` to FRAME_FREE (and the root
mesh where `root_boundary=cej_enamel`), or record that they are held; a test.

### RC5G-06 — minor — a crown P-4 holds is still named by its tooth's own reasons: `restoration_covers_cej` on 16

Files: `src/dentalcase/lenses/__init__.py:550-557` (the crown held by `RESTS_ON` or by the label); dental-ct
`analysis/pipeline.py:113-122` (`crowned` from the same `on_tooth`/abutments: `measure_tooth(…, restored=True)`),
`analysis/teeth.py:273-293` (no CEJ searched, `restoration_covers_cej`).

What is wrong: P-4 holds the crown on 16 - because a tooth its ring touches is limited, or (RC5F-06) because the upper
teeth are partly unnumbered and the crown may be the unnumbered neighbour's - while it lists 16's five CEJ values as
not given with `restoration_covers_cej`: dental-ct's statement that a crown covers 16, the held finding pointed at
(Д-163). In the label case the reason rests on the very assignment the hold doubts.

Evidence (`scripts/crown_rests.py`, `scripts/crown_label.py`, full case):

```
P-4, 17 limited: crown on 16 shown: [] | held: [(['numbering_withheld=17'], 8)]
   16's values said not given: ['tooth:bone_support_pct', 'tooth:cej_to_crest_mm', 'tooth:crown_length_mm', 'tooth:crown_root_ratio', 'tooth:root_length_mm']
   reason codes of the question naming a covered CEJ: ['bone_support_pct=restoration_covers_cej', …, 'root_length_mm=restoration_covers_cej']
P-4 (upper teeth unnumbered) crown shown: [] | held: [(['unnumbered_teeth_left=upper_teeth'], 1)]
   reasons naming 16 / a restoration: [('module_cannot', ['bone_support_pct=restoration_covers_cej', …], ['tooth:root_length_mm@16', …])]
```

Fix: hold a tooth's `restoration_covers_cej` values with the crown they name (counted), or record in the
specification that dental-ct's own reason on the tooth is said and why that is not the held crown pointed at.

### RC5G-07 — minor (pre-existing; lens 5 widens it) — the stored-document parser screens no code and no line of a module's words in the findings, though section 8 says it "refuses the same"

Files: `src/dentalcase/case.py:302-336` (`_finding_problems`: no screen of `source_status`, verdict codes or `text`);
`src/dentalcase/findings.py:1617-1624` (the intake's screen, `findings.problems`); `docs/phase5.md:192-197` ("… a code
or a line of words that could carry a date or a card … - the parser refuses the same in a stored document").

What is wrong: the Kennedy verdict is read correctly by `_problems` and `ctx["approved"]` (no `APPROVED` rule for
dental-seg: never an item, never `approved`), by the page (`viewer.js:483-488`: `kennedy: estimated`, `assumptions=1`,
each line a notice line) and by the case schema (a state outside `^[A-Za-z0-9_.:+-]{1,60}$` refused). But a stored case
whose Kennedy line, or any finding's code, carries a date or a card number passes `case.problems` - HEAD alike. The
extractor screens at intake (`_lines`, `_screen`), so a document the platform builds is clean; the claimed second
check does not exist, and lens 5 adds dental-seg's own free words (the assumptions) to what is stored as lines.

Evidence (`scripts/kennedy.py`, `scripts/screen2.py`, full case):

```
problems with a class and its verdict: []                      # value "IV", verdict kennedy/estimated, one assumption line
odd state: ["schema: findings/8/verdicts/0/state: 'estimated 2091-01-01' does not match '^[A-Za-z0-9_.:+-]{1,60}$'"]
'seen on 12 March 2023' []                                     # a Kennedy line with a date: no problem
'card 4111 1111 1111 1111' []
ct source_status date code -> []                               # note=12.03.2023 on a dental-ct value
HEAD: ceph verdict text date -> []
```

Fix: run the intake's screen of codes and lines (or `findings.problems` per result) in `case._finding_problems`; a test
with a stored Kennedy line carrying a date.

### RC5G-08 — nit — words

- `glossary.yaml:565` `lens_values_held` still lists only "an occlusal value of a study not in habitual occlusion"
  among its holds - not the values of a jaw whose plane dental-ct borrows, nor the absences and restorations held with a
  jaw's label; `lens_reason_mandible_state_not_habitual` says "a value dental-ct measured against a plane borrowed",
  where Д-232 now holds every value of such a jaw but its segmentation's own. `frame_borrowed=<jaw>` reaches the page as
  a raw code (RC5F-07's item, unchanged).
- Д-226(b) and section 12 say dental-ct "measures them against the opposing jaw's" plane; for its sites, transverse widths
  and a third molar's class and depth it uses the jaw's own frame only (`structures.py:169, 247, 485`) and gives none
  for such a jaw - the platform's `no_entry` findings for them are then counted as `held_not_given` under the mandible
  state; worth one sentence.

## Breakage entries (item 6), by reading

- The new block (:947-987, 14 entries): each breaks what it names and each is held by its listed file for its own
  reason - the bone reason (`["…=no_entry", "bone=dependency:crest"]`), the Kennedy drop (`f["verdicts"] == []` with no
  class), `frame_borrowed=` (all of 33's values, none elsewhere), the landmark code, the definition's presence (the set
  equality), the tip's sign (the literal), the marked numbers and the inventory's tooth (marks-only documents only:
  RC5G-01), the checked jaw (O-16 shows 46, 48), the label (`if False`), the restoration by label (crown on 16), the jaw
  read from marks only (nothing held), FRAME_FREE emptied (n_roots and the inventory held), `frame_borrowed=` not read.
- The six changed earlier ones (occlusal ungated; pointed at by id; not counted; the inventory's segment rule; its
  count, :429-430; its `held=`, :433-435; the planner's two numbering marks, now in `_marked_numbers`, :855-861; the
  site by label, :1399) still break what they name and are caught by their own tests (P-2's and lens 1's cephalogram
  tests, the R5F-06 test's `held`/`"findings" not in`, the germ O-16 test and test (a)'s count, the planner tests
  planting `limited.numbering=fdi_position_mismatch` and a withheld number without its analysis, lens 4's site test).
- Controls with no entry: RC5G-02 (a)-(c) and O-16's two reason codes and its condition; and the two R5F ABSENCES
  entries now caught through O-16 rather than P-1 (RC5G-03).

## Summary

- critical 0, major 0, minor 7, nit 1. RC5F: 5 fixed, 1 partly (RC5F-07), RC5F-02 fixed in code but its premise
  unreachable, 0 not fixed.
- RC5G-01 (minor): RC5F-02's defect does not occur on documents the adapter builds (`numbering_withheld` already lists a
  limited tooth); Д-231(a), section 12, STATUS, two docstrings and its test describe a defect that was not there.
- RC5G-02 (minor): O-16's count of label-held absences, FRAME_FREE's axis/crown tip/restorations and the planner's
  borrowed jaw through its analysis - each removable with test_lenses 89/89 passing; no entries.
- RC5G-03 (minor): P-1 absence tests select through `lenses.ABSENCES`; the R5F ABSENCES entries now make O-16 drop
  absences silently and are caught only via O-16 and preconditions.
- RC5G-04 (minor, latent): placements/links recorded before the borrowed-plane gate - a held value's tooth named.
- RC5G-05 (minor): FRAME_FREE omits the apex distances and the planner's apex (over-held, contrary to Д-232).
- RC5G-06 (minor): P-4 holds the crown on 16 but says `restoration_covers_cej` by 16.
- RC5G-07 (minor, pre-existing): the stored-document parser screens no code or verdict line (Kennedy lines included),
  though section 8 says it does.
- RC5G-08 (nit): glossary meanings, a raw code, one sentence on dental-ct's own-frame-only tables.
