# Third check RC6C — phase 5, lens 6 (endodontics and restorative dentistry): the fixes after re-check RC6

I am an independent checker. I did not write, review or re-check this work before.

**Scope.** The uncommitted working tree on top of 35bc1ca: the `git diff` plus the untracked
`docs/lenses/endodontics.md`, `src/dentalcase/lenses/endodontics.yaml` and `tests/data/modules/dental-ct/pulp/`. I read
it against:
- the re-check `/tmp/p4scratch/recheck_RC6.md` (RC6-01…RC6-05, and the residues it left on R6-02 and R6-05) and the
  review `/tmp/p4scratch/review_R6.md`;
- the fixes Д-249…Д-252 (and the amended Д-235, Д-238, Д-242), `docs/phase5.md` sections 1-3, 8 and 13, and the brief
  (sections 4, 5.5, 5.7, 6, 10; rules 4, 6, 7, 9);
- the modules' own code: dental-ct `analysis/findings.py`, `pipeline.py`, `teeth.py`, `frame.py`, `status.py`,
  `context.py`, `configs/thresholds.yaml` and its `coverage-map.csv`.

**What I touched.** Nothing under /home/claude/dental_os was changed. `git status --short` showed 20 modified and 3
untracked at the end, as at the start. I wrote only this report under /tmp/p4scratch, read /tmp/p5cache only, and did
not touch /tmp/rc6 or /tmp/try6_*. My scratch was:
- `/tmp/check6c_work`: case folders laid out by `synthetic.make_case`, and the case I made with no plane in either jaw;
- `/tmp/check6c_pt`: pytest's basetemp;
- two diff copies, `/tmp/check6c_tf_diff.txt` and `/tmp/check6c_tl_diff.txt`.

All of them were deleted at the end.

**Result.**
- **Verdicts (7 items):** 5 fixed (RC6-01, RC6-04, RC6-05, R6-02's residue, R6-05's residue), 2 partly fixed (RC6-02,
  RC6-03), 0 not fixed.
- **New findings:** 0 critical, 1 major (RC6C-01), 4 minor (RC6C-02…RC6C-05).

---

## 1. Verdicts

For each item I checked:
- the code, the contract and the documents;
- a test that would fail if the fix were undone (unit and lens tests run where allowed; the browser tests read, not run);
- the breakage entries that name it. I reasoned these through against their named tests and checked that each text is
  found once and still compiles (command 10). The script itself was not run.

### RC6-01 (major) — the parser's forms bypassed by a unit on dental-ct's rows: **fixed**

**Code** (`findings.py:136-158`):
- `value_ok` now asks first whether a row is a truth value alone, none alone, or one of its listed words (`:144`). On
  such a row any unit is refused.
- Only after that does it take a value of dental-ct's with a unit as a finite number (`:154-155`).
- Every probe of the re-check is now refused (command 8): `pulp:detected 1 mm`, `tooth:apex 3.2 mm`, `root_filling 1 mm`,
  the planner's `tooth:cej 12.5 mm`, `root_to_sinus:verdict:relation 2.0 mm`.
- The failure scenario now fails as it should: a stored `tooth:apex` of 3.2 mm gives `finding f6: a value its module's
  contract does not take`.
- Measured rows are still taken: `tooth:root_length_mm 12.4 mm` and `periapical:relative_drop 0.6 ratio` both give True.

**Documents.** The contract's header (`findings.yaml:7-14`), Д-251, PLT-FIND-01 and section 13 say this.

**Test.** `test_a_listed_value_is_one_of_its_words_and_one_said_given_or_not_a_truth_value_alone`
(`test_findings.py:2307`) probes every truth, none and listed row with `(True|3.2|1|None, "mm"/"ratio")`. It would fail
on any dental-ct truth row if the order were undone.

**Breakage entries.** Each is caught by that test for its own reason:
- "parser: a value of dental-ct's with a unit taken before its row's form";
- "parser: a unit taken on a row of one form".

### RC6-02 (major) — with no plane, dental-ct's filter does not run; the sign was shown unmarked: **partly fixed**

**Code.** `_ct_endo` (`findings.py:570-589`) says `below_plane_skip_mm=not_applied`, with the tooth's own reasons for
its missing distance:
- on a given sign, in its `source_status`;
- beside a no-entry, in its null codes;
- in research mode, wherever the tooth's crown-tip distance is no number.

This matches dental-ct's code for all three cases:
- **No plane.** `teeth.py:256-260` writes every FROM_FRAME key null with `dependency:occlusal_plane` (and
  `param_pending:min_teeth_plane`). `pipeline.py:202` then looks at the tooth, because `(None or 0) > -4.0`
  (`below_plane_skip_mm` = 4.0, pending).
- **Borrowed plane.** The distance is a number limited `dependency:frame_<jaw>`, so no note is added. The lens holds the
  jaw's values (Д-242).
- **Own plane.** The distance is a number, so no note.

In one result, either every tooth has a distance or none has: `frame.py:139-148` borrows the opposing plane whenever one
exists, and the tip distance is written as a number whenever there is a frame. So on dental-ct's real output, the merged
E-7 reason row says the note truly of every no-entry it lists. I checked this on a case with neither jaw holding a plane
(command 6):
- 33's sign is shown with the note;
- the single `module_cannot` row (26 findings) carries `below_plane_skip_mm=not_applied`, `periapical=no_entry` and the
  two reasons.

**Documents updated.** Section 13, E-7, `FRAME_FREE`'s comment, PLT-LENS-08, PLT-H05, PLT-H15, Д-238 (c) and the
glossary's E-7 meaning.

**Tests.**
- `test_dental_cts_sign_near_the_apex…` (31: given, 32: no entry, 33: a distance);
- `test_a_sign_near_the_apex_from_a_jaw_with_no_plane…` (passed, command 2).

Both would fail if the note were undone.

**Breakage entries.** Three "findings: … said without the filter not applied", each caught by `test_findings`' 31 and 32
assertions for its own reason.

**Left:**
- Д-242 is not brought to the code, although Д-249 says it is: see RC6C-05.
- The lens test plants a state dental-ct cannot write: see RC6C-04.

### RC6-03 (minor) — rows written true alone or none alone left unmarked: **partly fixed**

**What is fixed.**
- There are 41 `truth: true` rows and 17 `none: true` rows. Each marked row is written by the extractor in its form
  alone. I read this for every module and kind (`findings.py`):
  - the truth rows are written `True if given else None`, or `True`; `pulp:detected` is a bool or None;
  - the none rows are written with no value and no unit.
- The extractor writes no unit on any form row, and no absence row can carry a unit. The `unit="mm"` absences of
  `_ct_absent` are `transverse:*` rows, which are numbers otherwise.
- The parser refuses a number, a word or a unit there (command 8).
- The test holds the marks, and `test_every_finding_of_a_module_fixture…` holds every fixture's findings to them
  (passed, command 1).
- Breakage entries: "parser: an absence's row taken with a value"; "contract: the pulp's absence…"; "contract: a missing
  tooth taken as a number…". All three are caught.

**Left:**
- One absence row is still unmarked: `implant_site:ridge_width_mm` (RC6C-02). The reverse direction — every row the
  extractor writes in one form is marked — is held only by a hand-written list (`WRITTEN_NONE`), not by the extractor's
  outputs, as the re-check asked.
- `truth: true` takes `false` on the 40 rows the extractor writes true or none alone (RC6C-03).

### RC6-04 (minor) — two safeguards only in glossary meanings the page never shows: **fixed** (but see RC6C-01)

Both safeguards are now carried on the record as codes, and the page shows them:
- **The crown's dense material.** `basis=restoration_mark_in_the_crown_not_a_root_filling` is on the crown kind's
  `source_status` (`findings.py:361, 509`). It is shown with the finding in E-2 and E-3 (`viewer.js:482`).
- **A canal's end below the resolution.** `canal_end=below_resolution_includes_at_or_past_the_mean_apex` is among the
  null codes of every canal end that dental-ct says is `below_resolution` (`:539`), and so on E-5's reason row
  (`viewer.js:629`). It is true of `status.py:38-39`, where `v < limit_mm` includes negative values.

**Tests.**
- `test_findings`: the root-filling and pulp tests;
- `test_lenses`: the pulp test (passed, commands 1 and 2);
- the page test `test_the_endodontic_lens_shows_dental_cts_experimental_signs_only_as_such_and_a_post_not_told_apart`,
  which asserts both in the pane (read, not run).

**Breakage entries.** "findings: dense material in a crown not said as dental-ct's restoration mark" and "findings: a
canal's end below the resolution said without what it may be". Both are caught by `test_findings`' equalities.

**What the crown mark says is wrong:** RC6C-01.

### RC6-05 (minor) — records that claimed more than was done: **fixed**

- **Wording of the records.** STATUS (`:241`) and section 13 (`:689`) now say "each fix of the code held by a test and a
  breakage entry (a rename and words need none)".
- **New breakage entries.**
  - "fixtures: a pulp's volume not what dental-ct's phantom holds" changes `"volume_mm3": 57.9,`. That text is found
    once, and it is tooth 16's pulp. The repository test compares each volume with its label's voxel count, with no
    sha256 check, so the change is caught for its own reason.
  - "page: a finding's number written without its unit" is caught by the page test's `row(f) in pane`.
- **Counts.** "94 with new names … and 15 earlier ones brought to new texts: 109" is exact against 35bc1ca (command 9):
  - the 94 are 63, 17 and 13 entries in lens 6's three sections, plus the lens 5 vocabulary entry that was renamed;
  - of lens 6's 93, 92 break code or fixtures and 1 breaks the page.
- **Contract header.** It describes `truth`, `none` and that a listed row takes its words alone.
- **Д-239's full suite run.** It is honestly recorded as not yet done ("The full runs next").
- **Bookkeeping only, no count affected.** The last entry of the re-check's section, "fixtures: dental-ct's pulp
  analysed in research mode alone", is the self-check's (the review had it among its 64), moved to the end.

### R6-02's residue (a unit bypassing the parser's new rules): **fixed** — as RC6-01

### R6-05's residue (Д-235 and the demo page test said «each root's length»): **fixed**

- Д-235 (`decisions.md:905`) now says "each tooth's root length (one per tooth, from the mean of its apices: Д-243)".
- The demo page test's docstring says "one per tooth, from the mean of its apices".
- «each root's length» remains only as quoted history in Д-243, Д-252 and `phase5.md:685`.

---

## 2. New findings

### RC6C-01 (major): the crown kind's new mark says «not a root filling», which dental-ct does not say; under «Ендодонтично ліковані зуби» it reads «not treated»

**Where:**
- `packages/dental-case/src/dentalcase/findings.py:358-361` (`CT_CROWN_DENSE_MARK =
  [code("basis", "restoration_mark_in_the_crown_not_a_root_filling")]`) and `:509`;
- the documents that word it so:
  - Д-250 (`docs/decisions.md:920`);
  - PLT-H13 (`docs/hazards.csv:14`: "said on its finding as dental-ct's restoration mark, no root filling");
  - the page test's docstring (`apps/patient-viewer/tests/test_in_browser.py`, "the crown's dense material said as its
    restoration mark, no root filling").

**What:**

*dental-ct's rule decides nothing of the kind.* Its `root_filling` (`analysis/findings.py:117-127`) writes
`dense material in the crown (restoration)` whenever:
- the eroded tooth core holds at least `min_mm3` (1.5 mm³) of material above its grey threshold, and
- less than `root_min_mm3` (1.0 mm³; `root_filling_rule`, pending) of it lies below its crown/root split.

So the kind says only that too little dense material lies in the root. It does not say there is no root filling:
- a short or thin obturation (under 1.0 mm³ in the root) with a coronal filling or core is written as this kind;
- the same root material without the coronal part is written as no entry.

*Its documents don't say it either.* Coverage map S10, which Д-250 quotes as the source, says only «у v0 щільний
матеріал у коронковій частині позначається «реставрація» за порогом сірого», and gives S10's own status as «не оцінює»
(`coverage-map.csv:29`).

*So the platform states a negative that the module never states.* On a tooth listed in E-3 «Ендодонтично ліковані зуби»,
"not_a_root_filling" reads as "this tooth is not root-treated". Д-235 and PLT-H06's lens 6 clause forbid exactly this
reading of something dental-ct does not say ("never «not treated»"). It is an absence read as normal (H06, brief
principle 4).

*Second problem: the key.* The mark uses `basis=`, the key the platform gives a value's definition. Section 13
(`phase5.md:645`: "the kind, an absence and the apex carry none") and Д-248 ("not a kind") say a kind carries no such
code, and neither holds any more.

**Failure scenario** (dental-ct's own code on its own phantom, command 7). Tooth 21 holds 7 voxels of dense material in
its root core, 0.875 mm³ spread over 7.8 mm along the axis:
- with nothing in the crown, `root_filling` → `None`. The platform says `root_filling=no_entry`, which is neutral.
- with 0.75 mm³ added in the crown, it returns `{'kind': 'dense material in the crown (restoration)', 'volume_mm3': 1.6}`.
  E-3 then shows `fdi=21 root_filling dense material in the crown (restoration)
  basis=restoration_mark_in_the_crown_not_a_root_filling`. This is the row that
  `test_the_endodontic_lens_shows_dental_cts_pulp…` and the page test assert. The tooth is said not root-filled, though
  its root core holds dense material along 7.8 mm.
- with 1.5 mm³ in the root and the same crown material, the kind is `root canal filling suspected`.

**Fix:**
- Say what the rule decided, and nothing more. For example, `kind=dense_material_mostly_in_the_crown` (under a key that
  is no definition key) with `root_filling=not_excluded` (or `…below_root_min_mm3`), so that it is "no root-filling
  finding of dental-ct's", never "no root filling".
- Word Д-250, PLT-H13, the page test's docstring and the glossary's E-3 meaning to match, and bring section 13 and Д-248
  to the key used.
- Add to ЗК-40 that dental-ct say the dense volume it found below its crown/root split for this kind.
- Adjust the tests that assert the code, and the breakage entry.

### RC6C-02 (minor): one absence row is still unmarked — `implant_site:ridge_width_mm` — and the parser takes any number there

**Where:**
- `packages/dental-case/src/dentalcase/findings.yaml:106` (no `none: true`);
- `findings.py:825-829`: the 2-part quantity is written only with no value, for a table that is none or no table. With a
  table, its levels are `implant_site:ridge_width_mm:<level>` (`:835`);
- the hand-written list `WRITTEN_NONE` (`tests/test_findings.py:2300`), to which the test holds the marks (`:2322`).

**What:**
- It is "a part a module does not give", written none alone by construction, which is exactly what Д-251 marks.
- It was left out, so `value_ok` takes a finite number there:
  - with a unit, by the dental-ct branch;
  - without one, by the generic branch;
  - a word or a truth value too (command 4).
- The test cannot see this: its list of rows "written none" is written by hand, not derived from what the extractor
  writes, although this row is among those made by a test (`MADE_BY_A_TEST`, `test_findings.py:80`).
- So these claims say more than is true:
  - Д-251 ("every row of one form marked", "the 17 rows of a part a module does not give");
  - section 13 (`phase5.md:653`);
  - STATUS (`:250`, "every row of one form marked");
  - PLT-FIND-01 ("a part the module does not give none alone").

**Failure scenario** (command 5). In a stored case (0.13), the finding `implant_site:bone_height_mm` of 46 (11.6 mm) is
keyed `implant_site:ridge_width_mm`:
- `case.problems(doc) == []`;
- I-1 lists it among its shown values, as `implant_site:ridge_width_mm 11.6 mm` beside the site's own widths at its
  levels (13.2, 13.8, 14.2). That is a ridge width with no level, which dental-ct never gives.

**Fix:**
- Mark the row `none: true` and add it to `WRITTEN_NONE`.
- Better, hold the reverse direction on the extractor's outputs: over every fixture and every test-made row, a row whose
  findings are all none without a unit must be `none: true`, and one whose findings are all true or none must be
  `truth: true`.
- Add a breakage entry (the mark removed).

### RC6C-03 (minor): `truth: true` takes `false` on the 40 rows the extractor writes true or none alone

**Where:**
- `findings.py:151-152` (`return value is None or isinstance(value, bool)` for every truth row);
- `tests/test_findings.py:2327-2328`, which requires `False` to be accepted on every truth row.

**What:**
- The extractor writes `False` on only one of the 41 truth rows, `pulp:detected`.
- The other 40 are written `True` or none. These are the given-or-not points and parts, and the rows written true where
  the module names something: a missing tooth, a crown, a bridge, an implant, a tooth without a number.
- A stored `false` there is a value the extractor never writes. Yet it is accepted and shown, against Д-240's and Д-251's
  own reason ("a stored document holding anything else … was not written by it, and is refused rather than shown").

**Failure scenario** (command 5):
- a stored `restoration:crown` of 16 = `false` → `case.problems(doc) == []`. E-2 shows `fdi=16 restoration:crown false
  touches_tooth=15 touches_tooth=16 touches_tooth=17`, which reads «no crown on 16» — a statement dental-ct never makes;
- a stored `tooth:apex` of 11 = `false` → accepted, and shown in E-6;
- a stored `inventory:missing` = `false` would drop the tooth from the inventory in silence, because only
  `value is True` is listed (`lenses/__init__.py:793`).

**Fix:**
- Give the 40 rows a form of their own, "true or none". Keep `pulp:detected` as a truth value, or as true/false/none.
- Hold both forms in the test.
- Add a breakage entry.

### RC6C-04 (minor): the lens test of Д-249 plants a state dental-ct cannot write, and its "a jaw with a plane, nothing said" does not hold where the lens shows its reasons

**Where:** `tests/test_lenses.py:2747-2778`.
- `no_plane` (`:2755-2761`) takes the distance away from the lower teeth only; the upper teeth keep theirs.
- `:2774` asserts the single reason row `sorted(["periapical=no_entry"] + note)`.
- The extraction test does the same on 31 and 32 only (`test_findings.py:2201`, "as its teeth.py writes a tooth with no
  frame"). There, `t.pop` drops the key, where teeth.py writes it `null` and nulls every FROM_FRAME key.

**What:**
- **The planted state cannot occur.** A lower jaw with no plane beside an upper jaw with its own is not what dental-ct
  writes: `frame.py:139-148` gives the lower jaw the upper plane (borrowed, `frame_borrowed`), and that case is Д-242's
  hold, not Д-249's.
- **The last clause fails at the lens level.** In the planted state, the one E-7 `module_cannot` row lists the upper jaw's
  no-entries too, under `below_plane_skip_mm=not_applied`. The test asserts that row. On the page the row's codes stand
  above its teeth, which are listed without their own codes (`viewer.js:624-638`). So the docstring's "a jaw with a
  plane, nothing said" holds per finding only.
- **The real case is untested.** dental-ct's real no-plane output — neither jaw with a plane, or a one-jaw field, which is
  RC6-02's own scenario — is held by no lens test or page test. It is correct, as command 6 shows. PLT-H05 lists
  `test_in_browser` for the lens 6 clause that includes Д-249, but no page test shows the note.

**Failure scenario.** A change that keyed the note on the jaw instead of the tooth, or that dropped the note from the
reason row of an all-no-plane result, would be tested only on a configuration that never occurs. The test's own row
already says "filter not applied" of the upper jaw's teeth, whose filter did run.

**Fix:**
- Plant the no-plane state on every tooth of the result, as teeth.py writes it: all FROM_FRAME keys `null` with their
  reasons.
- Test the "with a plane, nothing said" clause on a separate case where both jaws have planes.
- Optionally, add the note to the pulp page test.

### RC6C-05 (minor): Д-242 still describes the filter as applied against the jaw's plane, and its "Why" is the reason Д-249 sets aside

**Where:** `docs/decisions.md:912` (Д-242) against `:919` (Д-249).

**What:**
- **Д-242 is not reworded.** Д-249 says "Section 13, the specification, `FRAME_FREE`'s comment and Д-242 no longer
  describe the filter as always applied". Д-242 still reads, without a qualifier: "which teeth it looks at is its
  protective filter on a crown tip against the jaw's plane". It names no jaw with no plane.
- **Its "Why" now argues for the opposite policy.** Д-242's Why is "A sign at a tooth dental-ct's protective filter would
  have kept out is a sign it would not have given; holding it is no hold without reason". This reason applies with more
  force to a jaw with no plane: a deep or impacted tooth there is looked at, which the filter would have kept out. Yet
  Д-249 shows that sign, with a note. The two decisions give opposite policies for the same kind of sign by their
  stated reasons.
- **The criterion actually applied is only in the decision texts.** Whether the selection of teeth rests on where the
  mandible was (H15) is stated in Д-242's text and in Д-249, but not in Д-242's Why.

**Failure scenario.** A reader, or the next change, applying Д-242's Why would hold the no-plane sign. One applying
Д-249 shows it. The record does not say which reason governs.

**Fix:**
- Qualify Д-242's sentence ("with a plane - its own or borrowed - …; with none, Д-249").
- Give it the reason it actually rests on: with a borrowed plane, which teeth are looked at rests on the mandible's
  position (H15).

---

## 3. Checked and found sound

**`value_ok`, `_form_rows`, `truth_only`, `none_only` and the forms.**
- Forms are asked before dental-ct's units, and a unit is refused on every form row.
- Listed rows take their words alone, as written (`LISTED` bounds them). No two rows of different forms match one
  quantity (patterns compared part by part).
- Every unit and value the extractor writes is still taken:
  - no form row is written with a unit;
  - no listed row is written with a truth value or a number. The list-to-bool path of `_ct_verdicts` meets no listed
    verdict of dental-ct's.
  - the fixture test (every module fixture: `problems == []` plus the new form assertions) passed (command 1).
- The marks match the counts (41 and 17): the word diff of `findings.yaml` adds 39 `truth: true` and 16 `none: true` to
  existing rows, plus the two new rows marked truth (`tooth:apex`, `pulp:detected`) and `pulp` marked none.

**The contract's header** (`findings.yaml:1-18`) says what the code does: listed rows, the generic rule, dental-ct's
units, `truth`, `none`, no unit on any of them.

**`_ct_endo` against dental-ct.** The note's condition and reasons match the code for a jaw with no plane, a borrowed
plane and its own plane. In one result, either every tooth has a tip distance or none has (`frame_for`; `measure_tooth`
writes the distance whenever there is a frame; nothing else nulls it), so the merged reason row is true of its teeth on
real outputs (command 6). The canal-end note matches `status.py` (`v < limit_mm`, a negative value too). The crown
kind's mark is attached only to that kind and only when it is not marked not assessed. Its wording is RC6C-01.

**Where the page shows the notes.**
- A shown finding's `source_status` (`viewer.js:482`): the note on a given sign, the crown mark, the post's limit.
- A reason row's codes, gathered as the sorted union of its findings' null codes (`lenses/__init__.py:697-701`;
  `viewer.js:629`): the note beside no-entries, the canal-end note. The canal-end note is self-naming (`canal_end=…`),
  so it is not read as said of the volumes in the same row.

**Д-249's choice.**
- It is consistent with H15: a sign from a jaw with no plane rests on no mandible position.
- It is consistent with dental-ct's code: there is no plane only when neither jaw has one, `None or 0` means the tooth is
  looked at, and `below_plane_skip_mm` = 4.0 > 0.
- Its recorded facts are true; the left-over wording is RC6C-05.
- `FRAME_FREE` is unchanged in substance; only its comment was reworded.

**The tests the fixes added or changed hold what they claim; none passes vacuously.** RC6C-02 and RC6C-04 above are the
exceptions.
- `test_a_listed_value…` probes every truth, none and listed row with and without units.
- The fixture test's form assertions meet real truth and none rows: the fixtures hold `pulp`, `implant_site` and others.
- The root-filling, pulp and sign tests assert the new codes exactly.
- The repository pulp test reads the research fixture and compares volumes to voxel counts.
- The page test asserts both safeguards in the pane (read, not run).

**Breakage entries.** All 109 entries new or changed since 35bc1ca are found once in their files, and the `.py` ones
still compile with the breakage applied (command 10).
- *The re-check's 13, reasoned one by one; each is caught for its own reason:*
  - entries 1-3 by the value_ok probes;
  - 4-5 by the marks' equality with the lists;
  - 6-8 by 31's and 32's codes;
  - 9-10 by the root-filling and pulp equalities;
  - 11 by tooth 16's voxel count;
  - 12 by `row(f) in pane`;
  - 13 by the regenerated clinical pulp file's top-level keys (research has no top-level `not_assessed`; clinical
    does).
- *The six earlier entries brought to new texts.* I had no copy of the script from before the re-check's fixes, and did
  not read /tmp/try6_* or /tmp/rc6. So I took as candidates every earlier entry whose text touches code or contract
  lines the fixes changed. Six of them hold the fixes' new texts:
  - "contract: dental-ct's missing teeth without the endodontic inventory" (its text has the new `truth: true`);
  - "parser: a listed value taken as a truth value or a number" and "parser: a value said as given or not taken as a
    word" (value_ok's new block);
  - "findings: a filling in the root said without dental-ct's own limit" and "findings: dense material in a crown said
    with a post's limit" (the kind's status line, now continued with the crown mark);
  - "parser: a category stored where dental-ct writes a number taken" (the dental-ct unit branch, now after the forms).

  Each is caught by its named tests for its own reason:
  - the lens-column test;
  - the probes on bools/numbers and on `"yes"`;
  - the root kind's `source_status == post`;
  - the crown kind's `source_status` equality;
  - `test_findings.py:1445` with `True, "mm"`.

  So are the periapical entries of the self-check and review sections whose texts touch the reworked block: "a tooth
  with no sign near the apex said without its reason", "an entry that is no sign near the apex taken as the module's
  silence", "the sign near the apex read from a result in another mode", "a malformed sign said as the platform's
  refusal beside dental-ct's own reason".

**Documents.** These are true of the code, except where RC6C-01, RC6C-02, RC6C-03 and RC6C-05 say:
- Д-235, Д-238 (c), Д-249, Д-250 (its S10 quote is verbatim), Д-251, Д-252;
- section 13's facts on dental-ct: the two kinds, `cej_not_found`, `beyond_mean_apex`, the pulp's reasons by mode, the
  canal end, the filter, the clinical file-level reasons, the flags;
- E-5 and E-7;
- PLT-LENS-08, PLT-H05, PLT-H06, PLT-H15, STATUS's lens 6 paragraph and its counts, and the glossary's lens 6 meanings.

**Privacy.** No identifier, date or path appeared in the code, the fixtures or the texts I read. Nothing was written into
the repository.

---

## 4. Commands run and their outputs

Python was `/home/claude/dental_os/.venv/bin/python`, with snippets under `-I` and `nice`. pytest ran with
`DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache -p no:cacheprovider --basetemp=/tmp/check6c_pt -o tmp_path_retention_policy=failed`
from `packages/dental-case`.

0. **Repository state.**
   - `git status --short`, start and end: 20 modified, 3 untracked (`endodontics.md`, `endodontics.yaml`,
     `tests/data/modules/dental-ct/pulp/`).
   - `git log --oneline -5`: HEAD `35bc1ca`.
   - `git diff --stat`: `20 files changed, 1627 insertions(+), 136 deletions(-)`.
1. `pytest tests/test_findings.py -k "endodontic or root_canal or pulp or apex or listed or sign or
   every_finding_of_a_module_fixture"` → `14 passed, 78 deselected in 6.10s`.
2. `pytest tests/test_lenses.py -k "endodontic or no_plane or borrowed_plane_holds"` → `6 passed, 93 deselected in
   24.57s`.
3. `pytest tests/test_lenses.py tests/test_findings.py -k "each_row_of_the_findings_contract or every_word_a_lens_shows or
   contract_names or sites_of_missing_teeth"` → `4 passed, 187 deselected in 1.16s`.
4. **Snippet `FD.value_ok`** (RC6C-02, RC6C-03):
   ```
   value_ok implant_site:ridge_width_mm 6.5 mm -> True | none_only: False truth_only: False
   value_ok implant_site:ridge_width_mm 6.5 None -> True | ...
   value_ok implant_site:ridge_width_mm True None -> True | ...
   value_ok implant_site:ridge_width_mm 'found' None -> True | ...
   value_ok restoration:crown False -> True
   value_ok inventory:missing False -> True
   value_ok inventory:unnumbered_teeth_left False -> True
   value_ok tooth:apex False -> True
   value_ok tooth:axis False -> True
   value_ok dental-seg tooth:unnumbered False -> True
   ```
5. **Snippet:** `synthetic.make_case(…, ("cbct",), write=False)`, then edited stored findings:
   ```
   schema dental-case/0.13 problems [] | mode research, mandible_state unknown
   A restoration:crown of 16 stored false -> problems: []
   A E-2 shows it as a value: True restoration:crown False ['touches_tooth=15', 'touches_tooth=16', 'touches_tooth=17']
   A tooth:apex of 11 stored false -> problems: [] | E-6 shows it: True
   B source finding: ('implant_site:bone_height_mm', {'kind': 'tooth', 'fdi': 46, ...}, 11.6, 'mm')
   B stored implant_site:ridge_width_mm = 11.6 mm -> problems: []
   B I-1 shows it as a value: True | state partly_seen
   B the site's own ridge widths: [('implant_site:ridge_width_mm', 11.6), ('…:1', 13.2), ('…:3', 13.8), ('…:5', 14.2)]
   ```
6. **Snippet** (RC6-02 on dental-ct's real no-plane output): the research pulp fixture with every tooth's FROM_FRAME keys
   null with `dependency:occlusal_plane` and `param_pending:min_teeth_plane` (both jaws, as teeth.py writes a tooth with
   no frame), a sign at 33, then `make_case`:
   ```
   problems []
   E-7 shown: [(33, 0.6, ['basis=bone_shell_median_less_apex_zone_mean_over_bone_less_soft_tissue', 'sign=experimental',
     'below_plane_skip_mm=not_applied', 'tip_to_occlusal_plane_mm=dependency:occlusal_plane',
     'tip_to_occlusal_plane_mm=param_pending:min_teeth_plane'])]
   E-7 reasons: [('module_cannot', ['below_plane_skip_mm=not_applied', 'periapical=no_entry',
     'tip_to_occlusal_plane_mm=dependency:occlusal_plane', 'tip_to_occlusal_plane_mm=param_pending:min_teeth_plane'], 26)]
   ```
7. **Snippet** (RC6C-01): dental-ct's own code — `make_phantom(PhantomConfig())`, `Case(ph.hu, ph.labels)`,
   `raw_geometry`, `build_frames`, `measure_tooth` for tooth 21. Dense grey (threshold + 1500) was set in voxels of its
   eroded core, nearest the axis; then `analysis.findings.root_filling`:
   ```
   voxel_mm3 0.125 rule {'grey_above_tooth_p95': 400.0, 'grey_min': 2500.0, 'min_mm3': 1.5, 'root_min_mm3': 1.0, 'min_extent_mm': 3.0} threshold 2681
   tooth 21 length 23.42 cej height 12.5 core voxels 2636
   dense voxels in the root core 7 (0.875 mm3, spanning 7.8 mm along the axis) + in the crown 0 (0.000 mm3) -> None
   dense voxels in the root core 7 (0.875 mm3, spanning 7.8 mm along the axis) + in the crown 6 (0.750 mm3) -> {'kind': 'dense material in the crown (restoration)', 'volume_mm3': 1.6}
   dense voxels in the root core 12 (1.500 mm3, spanning 9.3 mm along the axis) + in the crown 6 (0.750 mm3) -> {'kind': 'root canal filling suspected', 'extent_mm': 9.3, 'closest_to_apex_mm': 2.3}
   ```
8. **Snippet:** the re-check's probes on the fixed code:
   ```
   pulp:detected 1 mm -> False | pulp:detected 3.0 ratio -> False | tooth:apex 3.2 mm -> False | root_filling 1 mm -> False
   planner tooth:cej 12.5 mm -> False | root_to_sinus:verdict:relation 2.0 mm -> False | restoration:crown 2.5 -> False
   inventory:missing 7 -> False | pulp 'found' -> False | dental-seg tooth:unnumbered 3 -> False | bone 1.0 -> False
   restoration None mm -> False | tooth:root_length_mm 12.4 mm -> True | periapical:relative_drop 0.6 ratio -> True
   RC6-01 scenario: a stored tooth:apex = 3.2 mm -> problems: ['reason without a null: /findings/5/unit',
     "finding f6: a value its module's contract does not take"]
   ```
9. **Snippet (ast):** `breakages_phase5.py` against `git show HEAD:…`:
   ```
   now 758 HEAD 665; new names: 94; gone: ["vocab: the case document named by lens 4's schema"]
   by section: lens 6 63, its review 17, its re-check 13, lens 5 1 (the renamed one)
   by file: findings.py 50, ENDO_YAML 21, findings.yaml 9, LENS_PY 4, glossary.yaml 4, vocab.py 1, SCHEMA 1, build.py 1,
            PULP_RESEARCH 1, VIEWER 1, FIXTURES_PY 1
   changed earlier entries: 15 (the two `_value` entries, "lens: what dental-ct takes from its segmentation alone held with
   a borrowed plane", two borrowed-apex entries, and ten lens-list, schema and build entries)
   ```
10. **Snippet:** every entry new or changed since 35bc1ca. Its `old` was counted in its file and, for `.py`, the file
    with `old` replaced was compiled (in memory; nothing written) → `entries new or changed since 35bc1ca: 109;
    problems: []`.
    - `grep -c '"--mode", mode)' make_module_fixtures.py` → 1.
    - `grep -c '"volume_mm3": 57.9,' pulp/research/analysis.json` → 1 (tooth 16's pulp; no tooth's own volume is 57.9).
    - The two pulp fixtures' top-level keys: research has `research_use_only`, clinical has `not_assessed`
      (`periapical_lucency`, `pulp_visibility`: `research_only`).
11. **Reads and greps:**
    - `git diff` of every changed file, the breakage sections at `:1880`, `:2025`, `:2077`;
    - `grep -n "each root's length"` → only Д-243, Д-252 and `phase5.md:685` (history);
    - `grep -n "the kind, an absence and the apex carry none"` → `phase5.md:645`;
    - dental-ct `thresholds.yaml` (`root_filling_rule` `:810-821`, `below_plane_skip_mm` `:63-74`, `min_teeth_plane`
      `:48-60`), `coverage-map.csv` S10 and S13, and `grep -rn tip_to_occlusal_plane_mm` in dental-ct (only `teeth.py`
      writes it; nothing nulls it after).

**Not run:**
- the full test suites;
- the browser tests (including both lens 6 page tests);
- the breakage script (not even `--check`; command 10 did the text check in memory);
- `tests/test_case_contracts.py`: its pulp test and `test_what_the_modules_write_now_is_accepted_as_before`;
- `make_module_fixtures.py`.

---

**Verdicts: 5 fixed, 2 partly fixed (RC6-02, RC6-03), 0 not fixed. New findings: 0 critical, 1 major (RC6C-01), 4
minor (RC6C-02…RC6C-05).**
