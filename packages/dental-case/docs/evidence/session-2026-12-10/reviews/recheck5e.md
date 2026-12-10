# Independent re-check of phase 5, lens 4 (implants) and the fixes of its review (R5E) - RC5E

Re-checker: a separate agent that neither wrote nor reviewed this work. Read-only: nothing under
`/home/claude/dental_os` was changed (before and after: `git status --short` 22 entries - 20 modified, 2 untracked -
and `git diff --stat` "20 files changed, 1307 insertions(+), 82 deletions(-)"). Scope: the working tree on top of
24aff6e, the review `/tmp/p4scratch/review5e.md`, decisions Д-214…Д-219, `docs/phase5.md` section 11,
`docs/lenses/implants.md`, `lenses/implants.yaml`, and the code, contracts, tests and documents they touch.

All runs used synthetic data only: the platform's module fixtures, its synthetic full case
(`synthetic.make_case(…, vocab.MODALITIES)`), copies of the cached germ, fused and fov phantom cases rebuilt by the
working tree's code (`manifest.refresh`), and the cached demo case `/tmp/p5demo9` read (its `case.json` loaded,
nothing written). Scratch: `/tmp/recheck5e_work`, `/tmp/recheck5e_pt`, both removed at the end. Not run: the full
suites, the browser tests, the breakage script (its entries were applied only in memory, to strings and module
objects, never to a file).

## Part 1 - the fourteen findings of the review

### R5E-01 (critical) - a site in a quadrant whose numbering dental-ct withholds shown by that number - **fixed**

- Code: every finding of a site, and every `implant_sites.<fdi>=no_entry`, carries `rests_on_quadrant=<q>`
  (`findings.py:579`, `:627-631`); the gate (`lenses/__init__.py:461-471`) holds back a finding whose quadrant is that
  of any number in `held` - the result's and its study's analyses' `numbering_withheld`, which the adapter fills with
  both `not_assessed.numbering` and `limited.numbering` (`adapters.py:527-529`) - or a fusion's withheld segment.
- Run (germ copy, `numbering_withheld [41, 42, 43, 44, 45, 47]`): I-1 shows 34, 35, 36 only; `module_blocked` with the
  six `numbering_withheld=` codes, `held 7`, `held_not_given 2` (46's seven values; 46's disabled verdict and 48's
  `no_entry`); nothing of quadrant 4 shown or listed by id in I-1, I-2 or I-6. A withheld primary number (85) holds
  quadrant 4 as dental-ct's segment does.
- Test: `test_the_implant_lens_holds_back_a_site_or_a_root_with_a_number_dental_ct_withholds` now requires `gone`
  non-empty for I-1, counted, and `46 not in i1`; `test_a_site_rests_on_the_numbering_of_its_quadrant_and_of_a_jaw…`
  withholds 45 on the synthetic case and requires every quadrant-4 site held with exactly `numbering_withheld=45`.
  Without the new clause of `gone`, 46 is shown and both fail.
- Breakage: «lens: a site held back by its own number alone», «findings: a site said without the quadrant it rests
  on», «findings: a missing tooth with no site said without its quadrant» - texts found once, compile; applied in
  memory they change the view of the full and germ cases (their test runs: not run).
- What the fix does not reach is new: RC5E-01 (a numbering check across the midline), RC5E-04 (the code is optional
  for the parser).

### R5E-02 (major) - I-3 shows dental-seg's occlusion without the habitual-occlusion gate - **fixed**

- `implants.yaml:30` has `occlusal: ["occlusion"]`. Run: the synthetic case with both scans' occlusion set to `True`
  and both studies `open_mouth` - I-3 shows no occlusion, `mandible_state_not_habitual … held 1` per study, as O-6.
- Test `test_the_implant_lens_reads_the_antagonists_only_from_a_study_in_habitual_occlusion` (`bite=False`): without
  the gate the occlusion findings (value null) would be listed under `module_cannot` and its `seen` check fails.
  Breakage «lens spec: the antagonists from a study not in habitual occlusion».

### R5E-03 (major) - roots dental-ct does not relate, and third molars outside its site scope, silent - **fixed**

- `findings.py:686-690` says each tooth of the analysis that `structures.sinus_canal` does not list, by the structure of
  its jaw (`sinus_canal.<fdi>=no_entry`); `:627` adds `third_molars_absent` to the teeth compared with the sites. The
  claim "outside its `tooth_scope`" holds: dental-ct's `sinus_and_canal` (`structures.py:115-133`) writes an entry for
  every in-scope tooth of the same `teeth` dict the file holds (`pipeline.py:164`), never none
  (`relation_or_not_assessed`). An empty table now gives one `no_entry` per tooth.
- Run (full case): I-2 `sinus_canal.11/12/21/22/31/32/33/41/42/43=no_entry`, I-6 the four upper ones, I-1
  `implant_sites.18/28/48=no_entry`.
- Tests: the lens test (exact code sets for I-2 and I-6), `test_the_marks_above_…` (needs the `root_to_sinus`
  quantity, only made for an out-of-scope tooth), the sites test (18, 38). Breakages: four entries.
- Residual, not counted: the code says `no_entry` only - the scope (a pending technical parameter) is named in the
  spec, not on the page, and no request asks dental-ct to name it (as ЗК-27 does for lens 3's pairs). The contract's
  `implant_site` row does not mention the third molars (RC5E-06).

### R5E-04 (major) - the site's «space» described as a measured space between its neighbours' crowns - **partly fixed**

- Fixed: the value carries `basis=share_of_the_gap_by_typical_crown_widths` (`findings.py:543`); `findings.yaml:80`,
  the docstring of `_ct_implant_sites`, `implants.md:22`, `phase5.md:429-431` and the test's docstring describe dental-ct's
  computation, which I checked against `structures.py:264-283` (gap from crown centres ± typical half-widths, shares by
  typical widths). Test: the sites test asserts the code; breakage «findings: a site's share of the gap said as a
  measured space».
- Left: `glossary.yaml:615`, the meaning of `lens_q_implant_sites` - the term of the question the page shows, which the
  user approves (brief, rule 5) and which the review named - still reads «each its state, **the space between its
  neighbours' crowns**, …». No test holds it.

### R5E-05 (major) - the available length recorded without its unit - **fixed**

- `_ct_verdicts(…, units={"available_length_mm": "mm"})` (`findings.py:617`): unit `mm` in the record, `numeric=True`.
  Run (parser, full case, the verdict's stored value): `9.5 -> []`; `'long'`, `True` and dental-ct's relation words
  -> «a value its module's contract does not take».
- Test: the sites test (`True`, `'long'`, `[9.5]`, `{'mm': 9.5}` -> `value_not_taken`; `value_ok(…, "mm") is False`).
  Breakages «a site's length said without its unit», «a site's length that is no number taken».
- Residual, not counted (general since Д-208, not of this fix): the parser holds a value to the unit the stored
  finding carries; with that unit set to null in the stored document, `'long'` and `True` pass (run below).

### R5E-06 (major) - dental-seg's ridge neither read nor said - **fixed**

- `_seg` reads `ridge_crest` (`_polyline`, dental-seg's `$defs.polyline`) and `ridge_profile` (`_file_ref`, its
  `$defs.file_ref`) as given or not, with their own reasons, a malformed one the platform's refusal; never points or
  file. Rows in `findings.yaml`, patterns in I-3 and I-5; `implants.md:14-15` and I-5 corrected.
- Run (full case): I-3 and I-5 show the upper `edentulous:ridge_crest True` (dental-seg's edentulous example);
  `edentulous.ridge_profile=not_implemented_in_this_version`, `edentulous.ridge_crest=not_applicable` (lower) said.
- Tests: `test_dental_segs_ridge_and_its_own_reasons_are_said_as_given_or_not`, the lens test (I-3, I-5). Breakages:
  four; one of them is caught for the wrong reason (RC5E-03). The glossary's I-5 meaning still carries the old claim
  (RC5E-05).

### R5E-07 (major) - dental-seg's own null reason for the edentulous state dropped - **fixed**

- `findings.py:943`. Run (fused phantom, the dental-seg documents its own code writes): I-3 and lens 1 say
  `edentulous.state=not_implemented_in_this_version`. Test: the ridge test's first part (the block as
  `edentulous_unknown()` writes it, schema-checked). Breakage «findings: dental-seg's own reason for an edentulous state
  dropped». No earlier test relied on `edentulous.state=null` (grep).

### R5E-08 (major) - a jaw's teeth dental-ct left unnumbered: I-1 without the caveat - **fixed (for I-1)**

- `_unnumbered_quadrants` and `by_label` (`lenses/__init__.py:221-237`, `:467-471`) hold back the sites and `no_entry`
  findings of a jaw whose teeth dental-ct left as one label, said with `unnumbered_teeth_left=<label>`. Run: lower
  label -> 36, 46, 48 held with that code; a label of no jaw -> every site held (`held 9`, `held_not_given 4`).
- Test `test_a_site_rests_on_the_numbering_of_its_quadrant_and_of_a_jaw…` (lower and upper labels). Breakages «lens:
  a site in a jaw dental-ct left partly unnumbered shown», «lens: a jaw left partly unnumbered read from no finding».
- The same teeth stay silent in I-2 and I-6: RC5E-02.

### R5E-09 (minor) - one root-to-sinus verdict listed and counted twice - **fixed**

- `_problems` keeps a set of the findings already weighed (`lenses/__init__.py:674-681`). Test
  `test_a_verdict_two_questions_show_is_one_item_of_the_draft_list` (`root_to_sinus`, `contact`: one item under I-2,
  `approved_shown == 1`). Breakage «lens: a verdict two questions show listed twice».
- Lenses 1-3: on the full, germ, fused and fov cases the only verdict findings two questions share are the photo
  module's (O-7, O-14), which never count as approved - nothing changes there (run below).

### R5E-10 (minor) - the page test asserted no site - **fixed (test not run)**

- The browser test now requires `fdi=<n> implant_site:state <state> rests_on_quadrant=<q>` for every state I-1 shows
  (an implant present among them) and `fdi=<n> implant_site:bone_height_mm <v> mm`. Read against `viewer.js`
  `findingText` (who, quantity, value with unit, each code) and the demo case `/tmp/p5demo9` (its lens computed in
  memory): 46 `site`, 34 `site`, 35 `site`, 36 `implant present`, each with the single code `rests_on_quadrant=<q>`;
  heights 11.9, 31.5, 32.2 - the strings the test looks for are those the page would write. The test itself: not run.

### R5E-11 (minor) - saddles: entity, meaning, test fixture - **fixed**

- A saddle is a finding of its arch with `from_site=`/`to_site=` codes (`findings.py` `_seg`), meaning not assumed,
  ЗК-34 extended (Д-218); the test's saddles pass `adapters._schema_check` against dental-seg's schema (metric with
  `definition: MP-…`, `landmarks`, null `status`). Breakages: three saddle entries.

### R5E-12 (minor) - tests and breakages missing - **fixed**

- `test_the_marks_above_the_sites_and_the_roots_tables_go_with_each_of_their_findings` (a limit above the sites, a
  reason above the roots), the clinician's entry end to end, entries for both tables' marks, for `sinus_canal` in the
  schema (I checked in memory that the schema so changed refuses the blocked fixture's structure-level `sinus_canal`
  finding, which `test_every_finding_of_a_module_fixture…` holds to `FD.problems == []`) and for the jaws of I-2, I-3
  and I-6.

### R5E-13 (minor) - words - **fixed**

- 45 characters (`test_findings.py:1611`, `phase5.md:451`); the 0.11.0 line of `vocab.py`; the site's suspicion «with a
  distance below the resolution and with its verdict» in `phase5.md`, `implants.md` (I-1) and PLT-LENS-06 (Д-212's own
  text still says «only», its correction recorded in Д-217); Д-214 in STATUS's list for the user; ten `lens_nv_*` terms
  (uk, en) shown on the page. The same «only» survives for the roots in `implants.md` I-2 (RC5E-06).

### R5E-14 (minor, module-side) - crest→canal beyond the end of the bone - **fixed (as a request)**

- ЗК-35 (Д-218) states dental-ct's rule correctly (`structures.py:313`, `:332`, `:354`: the depth of the first sample
  within `column_reach_mm` of the canal, against the end of the bone run); the platform shows both as written.

## Part 2 - new findings

### RC5E-01 - major - the quadrant gate follows the numbers, not where a tooth a numbering check names stands

**Where.** `lenses/__init__.py:461-466` (quadrants = those of the held numbers); `findings.py:579`
(`rests_on_quadrant` = the site's number's quadrant); dental-ct `postprocess.py:451-456` (the `side` check: a tooth whose
centroid lies across the midline from the side its number names), `analysis/pipeline.py:230-236` (that tooth alone
limited; `jaws`: every tooth), `analysis/structures.py:254-262` (a site's neighbours taken by number within its
quadrant). Claims: Д-215 (a) «Д-168's rule for an absence, here exact»; `phase5.md:435-436`, `implants.md:22`.

**What is wrong.** A `side` check says a number names the wrong side. The tooth stands in the other quadrant of its
jaw; there, by number, its place is a gap, and dental-ct places a site in it from that quadrant's numbers, untouched.
The gate holds the quadrant of the limited *number*, where nothing changed, and shows the quadrant the tooth stands in.
With a `jaws` check every tooth is limited, but a quadrant with no tooth keeps its `implant_sites.<fdi>=no_entry`
listed by number, though the jaw assignment is exactly what the check questions.

**Failure scenario.** The label map numbers the patient's lower right second premolar 35 (the real 35 is missing):
dental-ct's side check names 35, limits it alone, `numbering_withheld = [35]`. Quadrant 4 lacks 45 by number: a site 45
is placed between 44 and 46 - where the tooth numbered 35 stands - with state `site`, bone height, ridge widths and
crest→canal; quadrant 3's real gap has no site (35 is «present»). The lens holds quadrant 3 and shows site 45 with its
values. The gate's part of this was run on the synthetic case with the record that check leaves
(`numbering_withheld [35]`): I-1 holds 36 alone (`module_blocked ['numbering_withheld=35'] held 2`) and shows 46 and
lists 48. (The site's placement is read from dental-ct's code; no phantom has such a label.)

**Fix.** Carry the kinds of dental-ct's numbering checks into the result (today only `flags.attention=numbering_check`
reaches the module blocks) and hold every site and `no_entry` of the jaw a `side` or `order` check names, and of both
jaws for `jaws`; or hold a jaw's sites whenever a number of it is limited (rule 3.6's segments stay per quadrant). Test
and breakage; drop «here exact».

### RC5E-02 - major - the teeth dental-ct left unnumbered are said in I-1 alone, and only with a site there

**Where.** `implants.yaml:23` (I-2) and `:52` (I-6): no `inventory:unnumbered_teeth_left`; `lenses/__init__.py:467-471`
(the label said only `if by_label`). dental-ct leaves such teeth out of every per-tooth measurement
(`pipeline.py:98-101`) and relates only numbered teeth to the sinus or the canal (`structures.py:115-133`) - their roots
have no relation and, without a number, no `sinus_canal.<fdi>=no_entry` either.

**Failure scenario (run).** The synthetic case with the finding the extractor makes of dental-ct's label 91
(`inventory:unnumbered_teeth_left`, lower): I-1 holds 36, 46, 48 and says `unnumbered_teeth_left=lower_teeth`; I-2
shows 12 lower root-to-canal values and says nothing of the unnumbered teeth; I-6 nothing. In a jaw with no site I-1
says nothing either. One lens is shown at a time, so O-16's «unnumbered» row is not on that screen. A clinician
weighing a lower site reads the canal relations shown as all the roots there are - R5E-03's «a root the module does not
relate», for the teeth R5E-08 is about (H13).

**Fix.** Say dental-ct's `unnumbered_teeth_left` in I-2 and I-6, and in I-1 whatever its sites (the inventory finding in
their patterns, or a `module_cannot` per jaw with the label); a test and a breakage entry; PLT-H13.

### RC5E-03 - minor - the breakage «findings: dental-seg's ridge not read» crashes `_seg` instead of dropping the ridge

**Where.** `scripts/breakages_phase5.py:1103-1105`.

**What is wrong.** The replacement leaves `for name, given in ((…),)[:0] + (\n ("ridge_profile", _file_ref(…))):` - the
sum is the pair `("ridge_profile", <bool>)` itself, so the loop unpacks the string `"ridge_profile"`. Applied in memory to
the source of `findings.py` (never the file) and run on dental-seg's edentulous example: `ValueError: too many values to
unpack (expected 2)`. Of the 83 entries new or changed since 24aff6e (72 new, 11 changed), those of `findings.py`
applied the same way and run on the dental-ct and dental-seg fixtures, and those of `lenses/__init__.py` run on the full
and germ cases, it is the only one that raises.

**Consequence.** It is «caught» by any test that extracts a dental-seg document, not by the test that holds the ridge
(Д-207: caught for the right reason).

**Fix.** Replace both lines by `    for name, given in (("ridge_profile", _file_ref(ed.get("ridge_profile"))),):`; the
ridge test then fails at `one(found, "edentulous:ridge_crest", …)`.

### RC5E-04 - minor - R5E-01's gate rests on a code the parser does not require

**Where.** `lenses/__init__.py:215-218`, `:466-467` (the quadrant read from `rests_on_quadrant=` among the codes);
`case.py:303-339` (`_finding_problems` asks for no such code).

**Failure scenario (run).** The germ copy with `rests_on_quadrant=` taken from its 29 site findings: `case.problems(doc)`
is `[]` and I-1 shows site 46 with its seven values (site, 11.0, 11.9, 11.9, 13.1, 13.9, 14.0) - R5E-01 again. Such a
document is a valid 0.11.0 one: the schema version did not change when the code was added, so a case lens 4's code built
before the fixes is one.

**Fix.** Take a site's quadrant from its own number in the gate (an `implant_site*` finding of a dental-ct tooth) and
keep the code for the page; or have the parser refuse such a finding without `rests_on_quadrant=<its quadrant>`.

### RC5E-05 - minor - the glossary's meanings of two lens 4 questions predate the fixes; one term repeats its reason

- `glossary.yaml:617` `lens_q_space_antagonists_mucosa`: «edentulous state and saddles, … and its occlusion as it gives
  it» - no ridge (R5E-06), no habitual-occlusion gate (R5E-02).
- `glossary.yaml:619` `lens_q_ridge_defect`: «not in v1 - …; the ridge's measurements are those of I-1 and I-3» - I-5
  now shows dental-seg's crest line and profile, and I-3 gives no ridge measurement (the claim R5E-06 corrected in
  `implants.md`).
- `glossary.yaml:629` with `:572`: for O-15 the page writes «не в цій версії виміри на скані обличчя: не в цій версії».
- Fix: bring the meanings to `implants.yaml` and `implants.md` (and `lens_q_implant_sites`, R5E-04); drop the second «не
  в цій версії».

### RC5E-06 - minor - sentences of the spec, the contract, section 11 and PLT-H13 the code does not bear out

- `implants.md:27` (I-6): «bone density in Hounsfield units: a CBCT gives none (not in v1, said)» - I-6 has no such
  source (`implants.yaml:49-54`); it is said in I-1 alone (the browser test's set of seven codes holds it once).
- `implants.md:23` (I-2): «the tooth's suspicion only with a distance below the resolution» - the relation verdict carries
  it too (`_ct_verdicts(e, (), tooth, prefix, suspicion, …)`, asserted in `test_findings.py`): the wording R5E-13
  corrected for sites.
- `findings.yaml:78` (`implant_site`): «a tooth its inventory says is missing» - not the absent third molars the code
  says too (`findings.py:627`, Д-216), nor a place beyond `implant_site_to_position`.
- `phase5.md:444-446`: «… and its saddles, each with its own null reason (its code: none of them yet,
  `not_implemented_in_this_version`)» - dental-seg's code writes `saddles: []` with no reason (`document.py:89-95`), as the
  same section says further on (`saddles=empty_list`).
- `hazards.csv:14` (PLT-H13, lens 4): «… said, in the glossary's words beside their codes» - only the not-in-v1 parts have
  words; the `no_entry` and null codes are codes.

### RC5E-07 - minor - the state file, the decision log and the requirement's tests

- `STATUS.md:216-218` ("What exists"): «the finding record in the case document (0.10.0 …)» and the lens files without
  `implants.yaml`.
- `decisions.md:845-861`: the review's decisions Д-215…Д-219 sit under the lens 4 section, whose intro speaks of the
  specification alone; no intro says which fixes a test and a breakage hold and which were words or requests (R5E-13,
  R5E-14) - the rule Д-210 set for the reviews' intros. Д-212 still says «the site's suspicion only with a distance below
  the resolution».
- `requirements.csv:44` (PLT-LENS-06): its tests leave out `tests/test_case_contracts.py`, which holds Д-214's `flagged`.

## Checked and found sound

- **Lenses 1-3 unchanged** by the gate and the draft list: HEAD's `lenses/__init__.py` executed in memory gives views
  equal to the working tree's for lenses 1-3 on the full, germ, fused and fov cases, and on the full case with every CBCT
  number withheld and an unnumbered label added. The planner file in a scan's frame and the fusion's withheld segments
  go through the unchanged clauses; a primary number holds its segment's quadrant; a label of no jaw holds every
  quadrant; `gone`/`by_label` are counted apart into `held`/`held_not_given` and never listed.
- **`_problems`**: one module verdict one item and one count; no lens 1-3 verdict that can be approved is shown by two
  questions on the four cases.
- **`_ct_implant_sites`**: the quadrant code on every finding of a site and every `no_entry`, the basis code on the space
  alone, unit `mm` and `numeric` on the length, the third molars compared; **`_ct_sinus_canal`**: an out-of-scope tooth
  by the structure of its jaw (`_jaw_of`, primary teeth included); **`_seg`**: the state's own reason, the ridge by
  dental-seg's own `$defs`, saddles by its `$defs.fdi` and `metric`.
- **`findings.yaml`**: the new rows' values and `flagged` match dental-ct's `relation_to` and `collect_flags`.
- **The repository test** holds what Д-214 says: for each tried length `collect_flags` raises the same `implant_site`
  note, so nothing is selected; for the relation, `sinus_/canal_possible_contact` (from the suspicion) and `_contact`
  alone; it would fail if a row's `flagged` differed from that selection.
- **Glossary `lens_nv_*`**: ten terms, uk and en, true to their yamls and specs and to brief 6; the mini-screw examples
  come from `brackets.md`; dental-ct's coverage map gives sinus septa status «код» (no code yet) and density «нові
  дані», so «no module gives them» holds. The page writes each beside its code.
- **New tests** fail when their fix is undone (reasoned for each above); none passes vacuously. The 72 new and 11 changed
  breakage entries are found once and compile.
- **Privacy**: no date, card-like number, raw filename or identifier in the changes; nothing of a face.

## Commands run and their outputs

```
$ git -C /home/claude/dental_os log --oneline -1; git status --short | wc -l; git diff --stat | tail -1
24aff6e viewer: lens 3 - the bracket lens's page test
22
 20 files changed, 1307 insertions(+), 82 deletions(-)          (the same at the end)

$ cp -a /tmp/p5cache/{germ,fused,fov}/case /tmp/recheck5e_work/<name>_case
$ .venv/bin/python mk.py      # manifest.refresh(copy) for each; synthetic.make_case(full, vocab.MODALITIES)
germ findings 1105 full findings 1629 | fused 3475 | fov 1026

# germ: I-1 after the fix
numbering_withheld [41, 42, 43, 44, 45, 47]
I-1 shown fdi: [34, 35, 36]
I-1 reasons: [('module_blocked', ['numbering_withheld=41', …, 'numbering_withheld=47'], 7, 2),
  ('module_cannot', ['crest_to_canal_mm=dependency:canal_below_site', 'implant_sites.18=no_entry',
  'implant_sites.28=no_entry', 'verdict=disabled'], None, None), ('not_in_v1', ['bone_density_hounsfield_units'], …)]
I-1/I-2/I-6 numbers shown or listed & withheld: [] / [] / []

# simulations on the synthetic full case (I-1: shown or listed fdi, module_blocked)
(a) label of no jaw: ([], [('module_blocked', ['unnumbered_teeth_left=teeth'], 9, 4)])
(b) side check on 35: ([18, 28, 46, 48], [('module_blocked', ['numbering_withheld=35'], 2, None)])
(c) withheld 85: ([18, 28, 36], [('module_blocked', ['numbering_withheld=85'], 7, 2)])
I-1 says the unnumbered teeth: ['unnumbered_teeth_left=lower_teeth'] | lower roots shown: 0
I-2 says the unnumbered teeth: [] | lower roots shown: 12
I-6 says the unnumbered teeth: [] | lower roots shown: 0
O-16 unnumbered rows: [{… 'state': 'unnumbered', … 'codes': ['label=lower_teeth']}]
occlusion True in both scans, both studies open_mouth: I-3 occlusion shown: [] ;
  I-3 gate: [('mandible_state_not_habitual', ['mandible_state=open_mouth'], 1, None) ×2]; O-6 the same
parser, available length (stored unit 'mm'): 9.5 -> [] ; 'long' / True / 'possible contact (…)' ->
  ["finding f1123: a value its module's contract does not take"] ; stored unit None: 'long' -> [] ; True -> []
germ, rests_on_quadrant= removed from 29 findings: parser problems: [] ; I-1 shown fdi: [34, 35, 36, 46]
  46: [('implant_site:state','site'), (…space…, 11.0), (…bone_height…, 11.9), (…crest_to_canal…, 11.9),
       (…ridge_width_mm:1, 13.1), (…:3, 13.9), (…:5, 14.0)]

# demo case /tmp/p5demo9 read: dental-case/0.11, version 3, problems []; I-1 states and heights
46 site ['rests_on_quadrant=4'] 11.9 mm | 34 site 31.5 mm | 35 site 32.2 mm | 36 implant present ['rests_on_quadrant=3']

# lens 1-3: HEAD's lenses/__init__.py (git show 24aff6e:…) exec'd in memory vs the working tree's
full/germ/fused/fov × orthodontics/aligners/brackets: same: True (12 of 12); simulated holds: same: True (3 of 3)
verdict findings shown by two questions: orthodontics (O-7, O-14) photo parameters only; implants (I-2, I-6) root_to_sinus

# breakages, read-only (definitions up to `M` exec'd, sys.argv = [_, /home/claude/dental_os]; nothing applied to a file)
entries: 517 at 24aff6e: 445 new or changed: 83 ; duplicate names: [] ; not found once or broken syntax: []
new names 72, changed (same name) 11, removed 0
each findings.py entry applied to an in-memory module and run on the dental-ct and dental-seg fixtures, each lenses entry
on the full/germ cases: raises only «findings: dental-seg's ridge not read» -> ['dental-seg:ValueError']
  (alone: _seg(scan_upper_edentulous.json) -> ValueError too many values to unpack (expected 2))
schema with "sinus_canal" taken out, blocked fixture's findings: ["'sinus_canal' is not one of ['airway', …"]

$ cd packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache .venv/bin/python -m pytest tests/test_lenses.py -q \
    -p no:cacheprovider --basetemp=/tmp/recheck5e_pt -k "implant or verdict_two_questions or site_rests_on" -rA
7 passed, 68 deselected in 20.05s
$ … tests/test_lenses.py tests/test_findings.py -k "sites_length or sites_of_missing or marks_above_the_sites or
    roots_relation_to_the_sinus or saddles_are_said or ridge_and_its_own or relation_in_its_own_words or
    every_word_a_lens or jaw_a_per_jaw or jaw_no_scan_covers or made_by_a_test or every_finding_of_a_module_fixture"
16 passed, 137 deselected in 10.26s
$ … tests/test_lenses.py -k "edentulous or segment_whose_numbers or planner_files_teeth_carry or
    bracket_lens_holds_back or held_back_by_the_numbers or quadrant"
7 passed, 68 deselected in 9.32s
$ cd /home/claude/dental_os && .venv/bin/python -m pytest \
    "tests/test_case_contracts.py::test_the_results_the_platform_takes_as_flagged_are_those_dental_cts_own_flags_select" \
    -q -p no:cacheprovider --basetemp=/tmp/recheck5e_pt
1 passed in 0.51s
$ .venv/bin/python -m pytest apps/patient-viewer/tests/test_page.py -q -p no:cacheprovider -k glossary
1 passed, 10 deselected in 0.21s
```

Not run: the package, viewer and repository suites as a whole, the browser tests (lens 4's page test among them), the
breakage script.

## Count

New findings: 0 critical, 2 major (RC5E-01, RC5E-02), 5 minor (RC5E-03…RC5E-07) - 7 in all.
R5E findings: 13 fixed, 1 partly fixed (R5E-04: the glossary's meaning of `lens_q_implant_sites`), 0 not fixed.
