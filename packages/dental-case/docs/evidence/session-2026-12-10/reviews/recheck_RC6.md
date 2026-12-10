# Re-check RC6 — phase 5, lens 6 (endodontics and restorative dentistry): the fixes after review R6

Independent re-checker; I did not write this work and did not review it before. Scope: the uncommitted working tree on
top of 35bc1ca (`git diff` and the untracked `docs/lenses/endodontics.md`, `src/dentalcase/lenses/endodontics.yaml`,
`tests/data/modules/dental-ct/pulp/`), read against review R6 (`/tmp/p4scratch/review_R6.md`), decisions Д-235…Д-248,
`docs/phase5.md` section 13, the brief (sections 4, 5.2, 5.3, 5.5-5.7, 6, 10; rules 4, 6, 7, 9) and the modules' own code
(dental-ct `analysis/findings.py`, `pipeline.py`, `status.py`, `teeth.py`, `frame.py`, `context.py`, `labels.py`, `cli.py`,
`synthetic.py`, `configs/thresholds.yaml`, its coverage map and R-END-01; dental-seg `document.py` and its schemas).

Read-only: nothing under /home/claude/dental_os was changed; `git status --short` was the same at the end as at the
start (20 modified, 3 untracked). Scratch: `/tmp/recheck6_work` (two case folders built by `synthetic.make_case`, a copy of
the module fixtures, two edited JSON files), `/tmp/recheck6_pt` (pytest's basetemp) and `/tmp/recheck6_lenses_diff.txt`
(a copy of `git diff` of `test_lenses.py`, written by mistake to read it in parts) - all three deleted at the end.
Nothing under /tmp/p4scratch but this report was written; /tmp/p5cache was only read (its cases are of schema 0.7, so
I built my own); /tmp/rc6 and /tmp/try6_* were not touched. The session was interrupted once (the server restarted);
the tree was checked again on resuming and was unchanged.

**Result.** Of R6-01…R6-13: **11 fixed, 2 partly fixed (R6-02, R6-05), 0 not fixed.** New findings: **0 critical,
2 major (RC6-01, RC6-02), 3 minor (RC6-03…RC6-05).**

---

## 1. Verdicts on R6-01…R6-13

Each fix was reasoned against the code, its contract and its documents, its test(s) run where allowed, and its
breakage entries' texts checked in memory (each found exactly once in its file, the broken source still compiling -
command 16) and reasoned through against the tests they name. The breakage script itself was not run.

### R6-01 (major) — the adapters' test could not type the new fixtures: **fixed**
- The fixtures are `dental-ct/pulp/research/analysis.json` and `dental-ct/pulp/clinical/analysis.json`; every reader
  follows: `make_module_fixtures.py:202` (`f"pulp/{mode}/analysis.json"`), `fixtures.json:104,111`, `test_findings.py:67-68,
  2099-2100, 2245`, `test_lenses.py:2513`, `tests/test_case_contracts.py:361`, `test_in_browser.py:1337`. No reader of
  the old names is left (command 5's grep). sha256 equal `fixtures.json`.
- Held by a test that fails if undone: `test_adapters.py::test_every_fixture_is_accepted_by_its_adapter` types a dental-ct
  file by its base name (`CT_KIND`), so the old names raise `KeyError` - 24 of 24 JSON fixtures pass now (command 5).
- No breakage entry holds the name (none is really needed for a rename; but see RC6-05: section 13 and STATUS say every
  finding has one). Д-239's "the whole package suite run before the commit" is a promise not yet recorded as kept
  (not run here either: the instructions forbid it).

### R6-02 (major) — a listed kind taken when it is not a string; the parser's looseness: **partly fixed**
- Intake: `_value` (`findings.py:158-176`) now takes a value of a listed quantity only as a string among the listed values;
  `root_filling = {"kind": true}` / `{"kind": 1}` → `value_not_taken` (command 18; test
  `test_dental_cts_root_canal_filling_finding_is_read_as_it_writes_it`, teeth 22 and 23).
- Parser: `value_ok` (`findings.py:128-140`) asks `truth_only` (34 rows `truth: true`) and `listed`; `pulp:detected`
  `"yes"`/`3`, `tooth:apex` `"yes"`, `root_filling` `true`/`1` are refused (command 18).
- Held by tests (`test_a_listed_value_is_one_of_its_words_and_one_said_given_or_not_a_truth_value_alone`, the fixture
  test's new assertion) and by five entries ("findings: a listed value taken as a truth value or a number", "parser: a
  listed value taken as a truth value or a number", "parser: a value said as given or not taken as a word", "contract:
  whether the pulp was found taken as a word by the parser", "contract: a scan's zenith taken as a word by the
  parser") - each would be caught by `test_findings.py` for its own reason (a bool/number taken at intake; `value_ok`
  True for `True`/`"yes"`; the mark's set no longer equal to the rows whose source says "given or not"). The two
  earlier entries on `_value` were brought to its new text and are still caught (a ceph class / a root-filling kind
  refused; any value taken).
- **Left:** for dental-ct's rows the parser's first branch (`if module == "dental-ct" and unit is not None: return
  number`) runs before the new rules, so a stored finding of a truth or listed row of dental-ct's that carries a unit
  takes a number - `tooth:apex 3.2 mm` passes the parser and E-6 shows it (RC6-01). The test probes `value_ok` without a
  unit only.

### R6-03 (major) — the experimental signs gated by dental-ct's marks, not by the mode: **fixed**
- `_ct_endo` (`findings.py:458-555`): `research = doc.get("mode") == "research"`. The adapter requires the top-level
  `mode` (`ct_contract.yaml`: `ct_analysis.v0.2` requires `mode`) and refuses a file whose `mode` differs from
  `provenance.mode`, which must be `clinical` or `research` (`adapters.py:417-425`) - so this is the mode as the adapter
  checked it. The review's scenario now gives `pulp:detected` and `periapical:relative_drop` none, `value_not_taken` with
  `mode=clinical` (command 18).
- Branch order sound against dental-ct: the tooth's/file's own reason first (clinical `research_only` for the whole
  file, `pipeline.py:249-252`), then the mode, then the value (a bool for `detected`; a number for the drop), then the
  refusal of what is no entry.
- Tests (`test_dental_cts_pulp_is_read…`, `test_dental_cts_sign_near_the_apex…`) and three entries ("…read from a result
  in another mode" ×2, "findings: a result's mode not read") - each caught by the deleted-`not_assessed` parts of those
  tests.

### R6-04 (minor) — a given sign held with a borrowed plane without a reason: **fixed** (but see RC6-02)
- Д-242 records the reason (the protective filter `below_plane_skip_mm`, quoted verbatim from dental-ct's
  `configs/thresholds.yaml:73-75`, kind protective, pending, "the same v0 number as `impacted_depth_mm`"); FRAME_FREE's
  comment (`lenses/__init__.py:216-228`), Д-236 ("kept"), E-7's "Not assessed when", PLT-H15 say it.
- It is true of dental-ct's code for a borrowed plane: the filter (`pipeline.py:202`) uses the crown tip's height
  (`teeth.py:263-264`) against the frame `frame_for` gives, which for a jaw with fewer than `min_teeth_plane` tips is the
  opposing jaw's plane (`frame.py:90-93, 139-148`; limited `dependency:frame_<jaw>`, `teeth.py:331-336`) - so which teeth
  are looked at depends on where the mandible was. It is what the lens does: every value of such a jaw, a given sign too,
  is held and counted (`lenses/__init__.py:656-669`; `test_a_tooths_endodontic_values_wait_for_its_number_and_a_borrowed
  _plane_holds_all_but_its_pulp`, passed, command 9). The entry "lens: a sign near the apex taken as the segmentation's
  alone with a borrowed plane" is now caught by a given sign (33), for its own reason.
- New finding on the same reasoning: with **no** plane at all dental-ct's filter does not run, every tooth is looked at,
  and the lens shows the sign unmarked (RC6-02).

### R6-05 (minor) — "each root's length": **partly fixed**
- Code: the analysis's apex is said with `apices=<n>` (or `apices=not_points`), never their points (`findings.py:586-595`;
  dental-ct always writes ≥ 1 apex point: `teeth.py:84-86, 253`). Contract row, spec E-6, glossary E-6, phase5.md,
  PLT-LENS-08 and PLT-H13 say "one per tooth, from the mean of its apices". Test
  `test_dental_cts_apex_is_said_as_given_or_not_never_by_its_coordinates`; entries "findings: the apices an apex is the
  mean of not counted", "findings: apices that are no points counted as points" - caught by that test's status equality.
- **Left:** Д-235 (`decisions.md:904`, named by R6-05) still says "…each root's length, the roots counted and the apex
  given or not…", although Д-243 says "The documents no longer say «each root's length»"; so does the demo page test's
  docstring (`test_in_browser.py:1265`). The root length's own record still carries only
  `basis=apex_to_cej_along_the_axis` (the mean is said on the apex beside it in E-6) - acceptable as recorded.

### R6-06 (minor) — a post not told apart from a filling: **fixed**
- `CT_ROOT_FILLING_LIMIT` (`limit=post_not_told_apart_from_filling`) with the kind `root canal filling suspected` and each
  of its measures, never with the crown's kind (`findings.py:479-501`); sources quoted correctly (thresholds `root_filling_rule`
  note; R-END-01 «Штифт від пломбування не відрізняється, і так і написано»; coverage map S13). Spec E-3, glossary E-3,
  ЗК-40 (e). Test and three entries ("…without dental-ct's own limit" ×2, "dense material in a crown said with a post's
  limit") caught by status equalities.

### R6-07 (minor) — the crown's dense material outside E-2: **fixed** (residue on the page: RC6-04)
- E-2 reads `root_filling` (the kind alone) beside dental-ct's restorations (`endodontics.yaml`, E-2); the contract row
  names `[E-2, E-3]`; a tooth with no entry is said `root_filling=no_entry` in E-2. Test
  `test_the_endodontic_lens_gives…` and the column test (passed); entries "lens spec: dental-ct's root-filling kind not
  among the restorations", "contract: the root filling's row without the restorations' question" - caught by them.
- E-3 still lists the crown kind among its seen findings by design (Д-245); the only word saying it is no endodontic
  finding is a glossary meaning, which the page never displays (RC6-04).

### R6-08 (minor) — a canal end past the mean apex said `below_resolution`: **fixed** (as the review asked: words and ЗК-40)
- Contract row, spec E-5, glossary E-5, Д-246, ЗК-40 (f) say it; true of `status.py:38-39, 97-113` (`res.below(v)` is
  `v < limit_mm`, a negative value too). No code change, so no test or entry. On the page the code is shown as before
  (RC6-04 for PLT-H13's new clause).

### R6-09 (minor) — a malformed sign said as the refusal beside `research_only`: **fixed**
- The file's own reason wins for the sign as for the pulp (`if na:` first). Replay: `periapical = "dark"` in a clinical
  file → `not_provided_by_module` with `periapical_lucency=research_only` (command 18). Test (clinical tooth 12) and entry
  "findings: a malformed sign said as the platform's refusal beside dental-ct's own reason" (caught: its codes become
  `mode=clinical, value_not_taken`).

### R6-10 (minor) — the definitions held by copies and literals: **fixed**
- `tests/test_case_contracts.py::test_what_dental_case_says_the_pulps_values_are_is_what_dental_cts_phantom_holds` makes
  the phantom again with dental-ct's own code and holds each tooth's fixture volume to its pulp label's voxels ×
  voxel volume (dental-ct rounds `count × voxel_mm3` to 0.1: `context.py:72-76`) and the canal end to the lowest pulp
  height along the axis from the label map alone - not through `pulp_info`; it requires both given and below-resolution
  ends. Passed (command 11). Д-237 (c) reworded truthfully (a root filling's and a sign's definitions read from the code,
  held by no output).
- No breakage entry names this test (the script's `CONTRACTS` names only the flagged-results test) - RC6-05.

### R6-11 (minor) — gaps in the tests' evidence: **fixed** (the page tests not run here)
- (a) a page test on the pulp fixture in research mode with a filling at 11 and a sign at 12
  (`test_the_endodontic_lens_shows_dental_cts_experimental_signs_only_as_such_and_a_post_not_told_apart`) - read, not run
  (browser tests excluded); (b) a lens test shows a given sign (12, research; passed); (c) the borrowed plane planted in
  the analysis as `teeth.py` writes it (`frame_borrowed`, `limited.<FROM_FRAME key>`) and read by the extraction (passed);
  (d) the vacuous clause is gone; (e) E-6's `held_not_given` asserted for a crowned tooth (passed, command 10).

### R6-12 (minor) — wording: **fixed**
- PLT-LENS-08 names every FRAME_FREE value lens 6 shows with a borrowed plane; section 13 says which findings carry a
  definition; E-7 lists all six reasons dental-ct may write no entry for (checked against `periapical_lucency` and
  `pipeline.py:202`); E-4 names dental-seg's longitudinal documents (`document.py:322, 337`: `longitudinal: None`,
  `no_previous_visit`; `dental-seg-longitudinal-2.0.schema.json` has `wear_maps`).

### R6-13 (minor) — a mark above a root filling said twice: **fixed**
- `[c for c in lim_q if c not in lim]` drops exact duplicates only; replay gives `limited.root_filling=metal_nearby` once
  on the kind and each measure (command 18). Test (tooth 16, `count(...) == 1`) and entry (caught).

---

## 2. New findings

### RC6-01 (major): the parser's "truth value alone" and "one of its words alone" are bypassed by a unit on dental-ct's rows
- **Where:** `packages/dental-case/src/dentalcase/findings.py:133-136` (`value_ok`: `if module == "dental-ct" and unit is
  not None: return value is None or _number(value) is not None` returns before `truth_only` and `listed` are asked);
  `packages/dental-case/tests/test_findings.py:2261-2293` (the test probes `value_ok` without a unit only).
  The claim: Д-240 (`decisions.md:909`: "the parser takes a truth value alone there (`yes` or `3` refused)"; "a truth
  value or a number there is the platform's refusal … in a stored document (`value_ok`)"), PLT-FIND-01, `phase5.md:647-649`.
- **What:** the extraction never writes a unit on dental-ct's truth rows (`tooth:axis`, `tooth:crown_tip`, `tooth:apex`,
  `pulp:detected`, the planner file's five points) or listed rows (`root_filling`, the listed verdicts, `implant_site:state`);
  a unit there is itself the sign of a document the platform did not write - the case Д-240 says is refused - yet with any
  unit the parser takes any finite number.
- **Failure scenario:** a stored case.json (0.13) whose dental-ct finding `tooth:apex` holds `value: 3.2, unit: "mm"` →
  `case.problems(doc) == []` and E-6 lists it among its shown values - a number at a point the platform says is never a
  value; the same value without the unit is refused ("a value its module's contract does not take") (command 7).
  `value_ok` gives True for `pulp:detected 1 "mm"`, `pulp:detected 3.0 "ratio"`, `root_filling 1 "mm"`, the planner's
  `tooth:cej 12.5 "mm"`, `root_to_sinus:verdict:relation 2.0 "mm"` (command 6); dental-seg's rows are not affected.
- **Fix:** ask `truth_only` and `listed` before the unit branch (and refuse a unit on such a row: the extraction writes
  none there); probe each with a unit in the test; add a breakage entry (the order swapped back).

### RC6-02 (major): with no plane at all dental-ct's protective filter does not run; the lens shows the sign there unmarked, and the documents say a deep tooth is not looked at
- **Where:** dental-ct `analysis/pipeline.py:202` (`(t.get("tip_to_occlusal_plane_mm") or 0) > -P["below_plane_skip_mm"]`),
  `analysis/teeth.py:256-260` (with no frame every FROM_FRAME value is not assessed, `dependency:occlusal_plane`, the
  tip's distance None), `analysis/frame.py:90-93, 139-148` (no plane under `min_teeth_plane` = 3 tips; a plane is borrowed
  only if the opposing jaw has one). Platform: `lenses/__init__.py:656-669` (holds by `frame_borrowed` /
  `dependency:frame_<jaw>` only), `lenses/__init__.py:221-226` (FRAME_FREE's comment: "a tooth deep below it - an
  impacted one among them - is not looked at"), `docs/phase5.md:628-630` ("In research mode only it looks for a darker
  zone near the apex … at a tooth whose crown tip is not below the plane by more than `below_plane_skip_mm`"),
  `docs/lenses/endodontics.md:29` (E-7), `docs/decisions.md:911` (Д-242).
- **What:** where a jaw has no plane of its own and none to borrow, the tip's distance is None, `(None or 0) > -4.0`
  holds, and dental-ct looks for the darker zone at every tooth of the jaw - a deep or impacted one too. The platform
  shows such a sign like any other (`sign=experimental`), with nothing saying the filter did not run, whatever the
  study's mandible state - while the same sign with a borrowed plane is held because "a sign at a tooth dental-ct's
  protective filter would have kept out is a sign it would not have given" (Д-242). By that reason the no-plane case is
  the more exposed one; the documents describe dental-ct's filter as always applied. (Wording, same place: Д-242's "a
  tooth the jaw's own plane would keep out" names a plane a borrowing jaw does not have - it borrows because it has fewer
  than three tips; and with the mandible open the borrowed plane lies further from the jaw and keeps more teeth out, so a
  tooth is let in that a plane at the jaw's occlusal level would keep out only where the borrowed plane lies nearer the
  jaw than that level - a jaw closed beyond it, an edentulous one without its denture, say. The hold itself is sound:
  which teeth are looked at rests on where the mandible was.)
- **Failure scenario:** a research-mode CBCT whose field holds two teeth of one jaw and none of the other (say 37 and an
  impacted 38 in a small field): dental-ct builds no plane, looks at 38 and writes `teeth.38.periapical = {relative_drop:
  0.6}` → E-7 shows `fdi=38 periapical:relative_drop 0.6 ratio basis=… sign=experimental` with no mark; had the upper jaw
  been in the field (a borrowed plane), the same value would be held and counted. Reproduced on the pulp fixture with the
  lower jaw given no plane as `teeth.py` writes it and a sign at 33: E-7 shows 33's 0.6, its only reason
  `module_cannot periapical=no_entry`, mandible state `unknown` (command 8).
- **Fix:** say it with the sign - carry the tooth's own `not_assessed.tip_to_occlusal_plane_mm`
  (`dependency:occlusal_plane`) as a code on its sign near the apex (or a code that the filter did not run), or hold such
  a jaw's signs as a borrowed jaw's (for the user to decide: it is the module's own output); word phase5.md, E-7,
  FRAME_FREE's comment and Д-242 to dental-ct's code; add to ЗК-40 (c) that dental-ct say when it looked without a plane;
  a test and a breakage entry.

### RC6-03 (minor): rows the extraction writes as true alone, or none alone, are not marked; the parser takes a number or a word there
- **Where:** `findings.yaml` - dental-ct `inventory:missing`, `inventory:third_molar_absent`, `inventory:unnumbered_teeth_left`,
  `restoration:crown|bridge|implant` (written `True`: `findings.py:664-668, 950`), dental-seg `tooth:unnumbered` (`True`:
  `findings.py:1183`); the absence rows written `None` alone (`pulp`, `bone`, `restoration`, `airway`, `edentulous:saddles`,
  `edentulous:denture_landmarks`, …). `test_findings.py:2268-2272` holds the mark to the source's words "given or not" only.
- **What:** Д-240's own reason - "The extraction writes these as true or none by construction; a stored document holding
  anything else was not written by it, and is refused rather than shown" - holds for these rows too, but the mark (and so
  the parser's rule) follows the source's wording instead.
- **Failure scenario:** a stored case with dental-ct's `restoration:crown` of 16 holding `2.5` (or `"yes"`), `pulp`
  holding `"found"`, `inventory:missing` holding `7` → `value_ok` True for each (command 13), the parser accepts, and
  E-2 lists `fdi=16 restoration:crown 2.5 touches_tooth=…`.
- **Fix:** mark every row whose value the extraction writes as a truth value or none by construction (a `none: true` mark
  for the absence rows), held by a test over the extraction's own outputs (every fixture and every test-made finding),
  not over the words of `source`.

### RC6-04 (minor): two of the fixes' mitigations live only in glossary meanings the page never shows
- **Where:** `lenses/endodontics.yaml` E-3 (reads `root_filling` for both kinds), glossary `lens_q_endodontically_treated`
  and `lens_q_pulp_canals` meanings, Д-245, Д-246, `hazards.csv:14` (PLT-H13: "a canal's end below the resolution never read
  as short of the apex (Д-246)"); `apps/patient-viewer/web/viewer.js` (the page shows a term's words, never its meaning:
  no `meaning` anywhere in `web/`, `serve.py` or `page.py`).
- **What:** the screen is as before the fixes: under «Ендодонтично ліковані зуби» a coronal restoration mark is a seen
  finding, and E-5 says `canal_end_to_apex_mm=below_resolution` under «модуль значення не дав» with nothing saying it may
  be an end at or past the mean apex. PLT-H13's new clause claims a control the page does not hold.
- **Failure scenario:** tooth 26 with dense material in its crown → E-3 still lists `fdi=26 root_filling dense material in
  the crown (restoration)` among the treated teeth' findings (R6-07's first half); a molar whose palatal canal ends 0.6 mm
  past the mean apex → E-5 shows `below_resolution`, read as "short of the apex by less than the resolution" (R6-08).
- **Fix:** carry both on the record as codes, as the post's limit is carried (`limit=…`): on the crown kind that it is the
  restoration mark, no root filling (or give the crown kind a quantity E-2 alone reads); on a canal end below the
  resolution that it includes an end at or past the mean apex. Else word PLT-H13 and Д-245 to what the page does.

### RC6-05 (minor): the records claim more than was done
- `STATUS.md:241` ("each finding fixed with a test and a breakage entry") and `phase5.md:683` ("Each fix held by a test and
  a breakage entry"): R6-01 has no entry; R6-08 and R6-12 are words; no entry names R6-10's repository test or R6-11's page
  test (the script's `CONTRACTS` names only the flagged-results test, its `BROWSER` list no lens 6 test). The decisions'
  preface ("Each fix of the code is held by a test and an entry", `decisions.md:900`) is the accurate wording.
- `phase5.md:672-673` "(and 14 of earlier lenses brought to its texts)": the fixes brought two more earlier entries to new
  texts ("findings: a value the contract lists taken whatever the list", "findings: a value the contract lists refused
  (a ceph class dropped)"). Against HEAD there are now 82 entries with new names (63 in the lens 6 section, 18 in the
  review's, 1 renamed earlier one) and 15 earlier entries with changed texts (command 12): a run of lens 6's entries must
  select 97, not 64 + 14 + 18.
- Д-239's "the whole package suite run before the commit" is not recorded as done (STATUS: "The re-check next").
- The contract's header (`findings.yaml:1-13`) describes `values`, `flagged` and `lens` but not the new `truth` key, and
  its "any other value is a category … or not taken" reads as if a listed row took a category.
- **Failure scenario:** the next breakage run selects its entries from section 13's counts and leaves out the two
  `_value` entries the fixes changed; a reader takes R6-10/R6-11's tests as held by breakage entries.
- **Fix:** word STATUS and section 13 as the decisions' preface does; give the counts as they are now; describe `truth`
  in the contract's header; record the full suite's run when it is made.

---

## 3. Checked and found sound

- **`_value` / `value_ok` and `truth: true`, every module, kind and lens.** On all 16 module fixtures (dental-ceph 2,
  dental-ct analysis 6 and planner scan frame 1, dental-seg 3, dental-photo 3, dental-tmj-mri 1) the current extraction
  has no problem and no non-truth value on a truth row; HEAD's (35bc1ca) extraction of the same files - 6,802 findings -
  passes the new `value_ok` with 0 refused (command 4); with lens 6's quantities removed, the current extraction equals
  HEAD's on all 16 (command 15) - no earlier lens's finding changed. Reading the code: every one of the 34 `truth: true`
  rows is written `True` or `None` (dental-seg's `tooth:landmarks`/`tooth:contacts` with their count as a code,
  `edentulous:surveying` with its parts as codes, the planner's `tooth:root` with its hash as evidence); no listed row can
  legitimately hold a bool or a number (dental-ct's listed verdict results are words in its code, the list-to-bool path of
  `_ct_verdicts` never meets a listed row; dental-ceph's class, dental-seg's Kennedy class, restoration, eruption and
  object types are words). The 34 = 33 rows whose source says "given or not" + `pulp:detected`, as Д-240 and STATUS say.
- **A stored document of 35bc1ca's code.** A 0.12 document is kept unread (`build._stored`: case id and version only;
  `review.stored_heads` reads only its journal head); `test_build`'s earlier-schema tests with 0.12 pass (command 14).
- **`_ct_endo` against dental-ct.** The two kinds, `beyond_mean_apex`, `limited.kind=cej_not_found` (`findings.py:140-142`
  of dental-ct, said with the kind and each measure), `distance()`'s reasons (`below_resolution`,
  `param_pending:resolution_limit_mm`, `dependency:native_voxel`), `pulp_info`'s volume and canal end and its
  research-only `detected`, the clinical file-level reasons, the grey values dropped (`_jsonable` drops `_grey`); the
  post's limit only with the root kind and its measures; marks above said once. All review scenarios replayed (command 18).
- **The borrowed plane for a borrowed jaw** (RC6-02 aside): reason and hold as in R6-04's verdict; lens tests on it
  passed (commands 9, 17).
- **`lenses/endodontics.yaml` and the `lens` column**: E-2 reads the kind only (`"root_filling"` matches no measure); the
  column names exactly the questions that read each row (test passed, command 9).
- **The fixtures**: renamed, sha256 as recorded, every reader follows; adapters' test 24/24 (command 5).
- **The tests the fixes added or changed** hold what they claim (each replayed or reasoned; none vacuous): test_findings'
  lens 6 tests (14 passed, command 3), test_lenses' (7 + 3 + 3 passed, commands 9, 10, 17), the repository pulp test
  (passed, command 11). The two page tests were read, not run.
- **The glossary's lens 6 terms**: Ukrainian words are the brief's own («Ендодонтично ліковані зуби», «Пульпа й канали»,
  «Довжини й верхівки коренів», «Ознаки біля верхівки кореня», «робоча довжина…»); meanings true to the code (dental-seg's
  restoration null with `not_implemented_in_this_version`, `document.py:234, 242`; dental-ct's S10, S13 and R-END-01 quoted
  correctly; `PhantomConfig.pulp_labels` exists and `cli.py` has no pulp option).
- **Documents**: Д-237…Д-248, section 13, the spec, PLT-LENS-08, PLT-FIND-01, PLT-H05, H06, H13, H15, STATUS's lens 6
  paragraph and its ЗК-40 list match the code, except where RC6-01, RC6-02, RC6-04, RC6-05 and R6-05's residue say.
- **Breakage entries**: all 81 lens 6 entries (63 + 18) found once in their files and compiling when applied (command 16);
  each of the review section's 18 reasoned against its named tests (section 1).
- **Privacy**: no identifier, date or path in the code, fixtures or texts read; nothing written into the repository.

---

## 4. Commands run and their outputs

Python: `/home/claude/dental_os/.venv/bin/python`, snippets with `-I` and `nice`; pytest with
`DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache -p no:cacheprovider --basetemp=/tmp/recheck6_pt -o tmp_path_retention_policy=failed`.

1. `git log --oneline -5; git status --short; git diff --stat` → HEAD `35bc1ca`; 20 modified, untracked `endodontics.md`,
   `endodontics.yaml`, `tests/data/modules/dental-ct/pulp/`; `20 files changed, 1386 insertions(+), 118 deletions(-)`.
2. Reads and greps of the files named above (no output worth repeating).
3. `pytest tests/test_findings.py -k "endodontic or root_canal or pulp or apex or listed or every_finding_of_a_module_fixture"`
   → `14 passed, 78 deselected in 7.11s`.
4. Snippet: current `FD.extract`/`FD.problems` on 16 fixtures, and HEAD's `findings.py`/`findings.yaml` (from `git show`,
   executed in memory) re-parsed by the current `value_ok` → for every file `problems 0, non-truth on truth rows 0 |
   refused by current value_ok 0, unnamed []`; e.g. `dental-ct/pulp/research/analysis.json: current 1528 findings … | HEAD
   1366 findings, refused 0`; `totals 7394 6802`.
5. `grep -rn "research_analysis|clinical_analysis|pulp/…"` → only the new names; `pytest tests/test_adapters.py -k
   test_every_fixture_is_accepted_by_its_adapter` → `24 passed, 81 deselected in 2.27s`; `sha256sum` →
   `16a4d72f…c5085c clinical/analysis.json`, `3fe7800e…86194b2 research/analysis.json` (= fixtures.json).
6. Snippet `FD.value_ok` with units:
   ```
   pulp:detected 1 None -> False | pulp:detected 1 'mm' -> True | pulp:detected 3.0 'ratio' -> True
   tooth:apex 3.2 None -> False | tooth:apex 3.2 'mm' -> True | root_filling 1 None -> False | root_filling 1 'mm' -> True
   root_filling True None -> False | planner tooth:cej 12.5 'mm' -> True | root_to_sinus:verdict:relation 2.0 'mm' -> True
   dental-seg tooth:zenith 2.0 'mm' -> False
   ```
7. Snippet: `synthetic.make_case(… ("cbct",), write=False)`, then dental-ct's `tooth:apex` of one tooth set to 3.2 "mm":
   ```
   schema dental-case/0.13 problems: [] | mode research
   a stored tooth:apex = 3.2 mm -> problems: []
   a stored tooth:apex = 3.2 (no unit) -> problems: ["finding f6: a value its module's contract does not take"]
   E-6 shows the number: True
   ```
8. Snippet (RC6-02): the research pulp fixture with every lower tooth's FROM_FRAME values not assessed
   (`dependency:occlusal_plane`, `param_pending:min_teeth_plane`) as `teeth.py` writes a tooth with no frame, a sign at 33,
   laid in the small field's place, `make_case`:
   ```
   problems: [] | mandible_state: unknown
   E-7 shows 33's sign from a jaw with no plane: True 0.6 ['basis=bone_shell_median_less_apex_zone_mean_over_bone_less_soft_tissue', 'sign=experimental']
   E-7 reasons: [('module_cannot', ['periapical=no_entry'])]
   ```
9. `pytest tests/test_lenses.py -k "endodontic or each_row_of_the_findings_contract or every_word_a_lens_shows"` →
   `7 passed, 91 deselected in 24.23s`.
10. `pytest tests/test_lenses.py -k "crowned_teeths_values_wait or jaw_a_per_jaw_source_does_not_cover or jaw_no_scan_covers"`
    → `3 passed, 95 deselected in 5.25s`.
11. `cd /home/claude/dental_os && pytest tests/test_case_contracts.py -k pulps_values` → `1 passed, 21 deselected in 6.91s`.
12. Snippet (ast) on `breakages_phase5.py` against HEAD's → `entries now 746 at HEAD 665`; `lens 6 section
    (self-check): 63 | review section: 18`; `names not at HEAD: 82`; `earlier entries changed: 15` (among them the two
    `_value` entries and "lens: what dental-ct takes from its segmentation alone held with a borrowed plane");
    `HEAD entries gone: ["vocab: the case document named by lens 4's schema"]` (renamed to lens 5's, line 1319).
13. Snippet `FD.value_ok` on rows the extraction writes true or none alone → `restoration:crown 2.5 -> True`,
    `restoration:crown 'yes' -> True`, `inventory:missing 7 -> True`, `pulp 'found' -> True`, `tooth:unnumbered 3 -> True`,
    `bone 1.0 -> True` (each `truth_only: False`).
14. `pytest tests/test_build.py -k "earlier_schema or cannot_read"` → `10 passed, 22 deselected in 25.84s`.
15. Snippet: HEAD's extraction vs the current one with lens 6's quantities (`root_filling*`, `pulp*`, `periapical*`, the
    analysis's `tooth:apex`) removed → `SAME` for all 16 fixtures.
16. Snippet: every entry of the two lens 6 sections of `breakages_phase5.py` - its `old` text counted in its file, the file
    with `old` replaced compiled → `lens 6 entries (both sections): 81 found once and compile; 0 problems`.
17. `pytest tests/test_lenses.py -k borrow` → `3 passed, 95 deselected in 5.58s`.
18. Snippet: the review's scenarios on the fixed code (via `adapters.read` and `FD.extract` on edited copies in
    /tmp/recheck6_work):
    ```
    R6-02 11 accepted: True value: None {'reason': 'value_not_taken', 'codes': ['value_not_taken']}   (kind true; 12: kind 1 the same)
    value_ok root_filling True/1: False False | pulp:detected 'yes'/3, tooth:apex 'yes': False False False
    R6-03 pulp:detected 11 accepted: True mode: clinical value: None {'reason': 'value_not_taken', 'codes': ['mode=clinical', 'value_not_taken']}
    R6-03 periapical:relative_drop 12 … the same
    R6-09 periapical:relative_drop 11 {'reason': 'not_provided_by_module', 'codes': ['periapical_lucency=research_only']}
    R6-09 pulp:detected 12 {'reason': 'not_provided_by_module', 'codes': ['pulp_visibility=research_only']}
    R6-13/R6-06 root_filling:extent_mm 9.0 ['limited.root_filling=metal_nearby', 'basis=extent_of_its_dense_root_core_along_the_axis', 'limit=post_not_told_apart_from_filling']
    R6-05 tooth:apex 16: True ['apices=3']
    ```
19. A first attempt to use a cached case of /tmp/p5cache (read only) failed: `schema dental-case/0.7 … KeyError:
    'findings'` - the cache holds phase 2 cases; the cases above were built in /tmp/recheck6_work instead.

**Not run:** the full test suites; the browser tests (including the two lens 6 page tests); the breakage script (not
even `--check` - command 16 did its text check in memory for the lens 6 entries);
`tests/test_case_contracts.py::test_what_the_modules_write_now_is_accepted_as_before`; `make_module_fixtures.py`.

---

**Verdicts: 11 fixed, 2 partly fixed (R6-02, R6-05), 0 not fixed. New findings: 0 critical, 2 major (RC6-01, RC6-02),
3 minor (RC6-03, RC6-04, RC6-05).**
