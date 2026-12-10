# Independent review of phase 5, lens 4 (implantology and augmentation, `implants`) - R5E

Reviewer: a separate agent, read-only. Scope: the uncommitted work on top of `24aff6e` in `/home/claude/dental_os`
(`git diff` plus the untracked `packages/dental-case/docs/lenses/implants.md` and
`packages/dental-case/src/dentalcase/lenses/implants.yaml`), and the framework parts it relies on.

**The tree changed while I reviewed it.** After the prompt was written (22:22 +0200), files were edited again until
22:43: `findings.py` (22:24), `test_findings.py` (22:24), `implants.md` (22:29), `phase5.md`, `requirements.csv`,
`hazards.csv` (22:30), the repository's `tests/test_case_contracts.py` (22:32, new contract test), `decisions.md`
(22:32, new Д-214), `findings.yaml` (22:33), `test_lenses.py` (22:38), `breakages_phase5.py` (22:38), `STATUS.md`
(22:43). I re-read every changed file and re-ran every demonstration below on the state of 22:45. Four things I had
noted on the earlier state were fixed during the review and are **not** counted (see "Checked and found sound").

Line numbers are those of the state of 22:45. All runs used synthetic data only (the platform's module fixtures, its
synthetic full case, and a copy of the cached germ phantom case).

## Findings

### R5E-01 - critical - an implant site in a quadrant whose numbering dental-ct withholds is shown by that number

**Where.**
- `packages/dental-case/src/dentalcase/lenses/__init__.py:421-435`: the gate holds back a finding only if one of its
  own numbers (`_named_teeth`) is in `numbering_withheld`.
- `packages/dental-case/src/dentalcase/adapters.py:527-529`: `numbering_withheld` lists only the teeth the analysis
  holds.
- `packages/dental-case/src/dentalcase/findings.py:525-593` (`_ct_implant_sites`): a site is the missing tooth's
  number, which is never among the analysis's teeth (dental-ct skips `if fdi in teeth`, `structures.py:257`).

So the documented gate «a site … with a number dental-ct withholds is held back and counted»
(`docs/phase5.md:460`, `implants.md:22` and the closing paragraph, PLT-LENS-06 in `requirements.csv:44`, Д-212) can
never fire for a site.

**What is wrong.** dental-ct withholds numbering per quadrant (`pipeline.py:123-126`: every tooth of a segment named
in `qa.dentition.segments` gets `not_assessed.numbering`, its rule 3.6). Its numbering checks limit teeth whose number
contradicts the anatomy (`pipeline.py:227-248`; the kind `jaws`, «upper teeth lie below lower teeth», limits every
tooth). It writes the implant sites untouched in both cases.

A site rests entirely on the numbers of its own quadrant:
- its neighbours are taken only from that quadrant (`structures.py:254-262`);
- its place along the arch is set by their crown centres and the typical widths of their positions (`264-283`);
- its jaw decides whether it is measured to the canal or to the sinus floor (`316-353`).

The platform's own rule for exactly this case is Д-168 (`lenses/__init__.py:529-531, 573-593`): «a tooth it says is
missing … in a quadrant where it withholds a number … such an absence rests on the numbering of that segment». O-16
applies it; I-1 does not.

**Failure scenario (run).** The germ phantom (a copy of the cached case, rebuilt by the working tree's code).
- dental-ct withholds the numbers of `lower_right`: `numbering_withheld [41, 42, 43, 44, 45, 47]`. Its site 46 lies
  between 45 and 47.
- O-16 holds the absence of 46 back: no CBCT row in quadrant 4, and `module_blocked … held 8`.
- I-1 shows site 46 by its number with seven values: state `site`, space 11.0, bone height 11.9, crest→canal 11.9, and
  ridge widths 13.1 / 13.9 / 14.0 mm. Its verdict is also listed by id among «module_cannot».

In a second run I simulated what the adapter records after dental-ct's `jaws` numbering check, with every CBCT tooth
number limited:
- I-2 holds back 113 values, I-6 holds back 20, and O-16 holds back all 32 teeth;
- I-1 still shows sites 36 and 46, including 46's distance «to the canal». That distance follows from a jaw assignment
  the module itself flagged as possibly swapped.

The same applies to an `implant_sites.<fdi>=no_entry` finding of a missing tooth in such a quadrant: its number is
listed. Such numbers must be «never shown or listed by id».

**The test does not hold it.**
`test_the_implant_lens_holds_back_a_site_or_a_root_with_a_number_dental_ct_withholds(germ)`
(`tests/test_lenses.py:1621-1643`) claims «its sites and roots there are held back». It checks only that no shown
number is in `numbering_withheld` (46 is not). It also allows I-1 to hold nothing (`assert gone or qid == "I-1"`, with
the comment «a site there, should it have one»). The germ phantom has one, and it passes. No breakage entry covers
the case.

**Fix.**
- Hold back (and count) every I-1 finding of a site, and every `implant_sites.<fdi>=no_entry`, whose quadrant
  (`_quadrant`, dental-ct's segment) holds a number that dental-ct withholds or limits. That is Д-168's rule, exact
  here because a site's neighbours are always in its quadrant.
- Better still, have the site findings carry the quadrant they rest on so that `_named_teeth` and the gate weigh it.
  After ЗК-32, name the neighbours (`between=`) as `molar=` is named.
- Make the germ test assert that site 46 is held back and counted, and add a breakage entry.

### R5E-02 - major - I-3 shows dental-seg's occlusion without the habitual-occlusion gate (H15)

**Where.** `packages/dental-case/src/dentalcase/lenses/implants.yaml:29`: the I-3 source reads `occlusion` with no
`occlusal: ["occlusion"]`. O-6 has one (`orthodontics.yaml:41`). PLT-H15 (`docs/hazards.csv:16`) claims «(5) a lens:
the occlusal values of every module - dental-seg's occlusion … - only from a study declared in habitual occlusion».

**Failure scenario (run).** On the synthetic full case, both scan studies were set to `mandible_state=open_mouth` and
dental-seg was given an occlusion (a two-arch document), value `True`.
- O-6 holds it back: `mandible_state_not_habitual … held 1` per jaw.
- I-3 shows `occlusion: True` for the upper and the lower arch, and says nothing about the mandible state.

(The parser complained only because I edited the stored state without a declaration. The lens reads
`study.mandible_state` alone.)

dental-seg's code writes no occlusion in this version (a single-arch document), so nothing leaks today. The gate is
nevertheless missing, and no test or breakage holds it.

**Fix.** Add `occlusal: ["occlusion"]` to I-3's dental-seg source, with a test like O-6's and a breakage entry.

### R5E-03 - major - roots dental-ct does not relate, and third molars outside its site scope, are silent (H13)

**Where.**
- `findings.py:600-` (`_ct_sinus_canal`) reads only the teeth that `structures.sinus_canal` lists.
- dental-ct relates only upper teeth from `sinus_from_position` (3) on and lower teeth from `canal_from_position` (4)
  on (`structures.py:115-129`; `tooth_scope`, `thresholds.yaml:1201`, technical and pending).
- The spec lists «dental-ct's scope …» as a «Not assessed when» condition of I-2 (`implants.md:23`), but nothing is
  emitted for it.
- Likewise for I-1, «a third molar's place outside its scope (`implant_site_to_position`)» (`implants.md:22`) is
  never said. Only `inventory.missing` (positions 1-7) is compared, never `third_molars_absent`.
- An empty `sinus_canal` table (a CBCT with no tooth in scope) yields no finding at all.

**Failure scenario (run).** On the synthetic full case, I-2 («Сусідні корені») shows the angles of 11, 12, 21, 22,
31, 32, 33, 41, 42 and 43 with no relation to the canal or the sinus. Its only codes are
`implant_site_neighbours_not_named`, `min_root_distance_mm=below_resolution`,
`…=param_pending:resolution_limit_mm` and `verdict=disabled`.

A clinician weighing a site at 44, between 43 and 45, sees 45's relation to the canal and nothing for 43. That reads
as «no proximity», which is the case named in the prompt: «a root the module does not relate».

**Fix.** Say each tooth of the analysis that `sinus_canal` does not list (`sinus_canal.<fdi>=no_entry`, naming
dental-ct's `tooth_scope` as its own technical scope). Lens 3 does the same for pairs (`tad_sites.11-21=no_entry`,
Д-202). Do the same for an empty table and for absent third molars in I-1.

### R5E-04 - major - the site's «space» is described as a measured space between its neighbours' crowns; it is not

**Where.** These all say «the space between its neighbours' crowns»:
- `findings.yaml:80`;
- `findings.py:528`, the docstring of `_ct_implant_sites`;
- `implants.md:22`;
- `docs/phase5.md:428`;
- `glossary.yaml:615`, the meaning of `lens_q_implant_sites`;
- the test docstring at `test_findings.py`.

**What dental-ct writes** (`structures.py:264-283`):
- the gap between the nearest present teeth of the quadrant is estimated from their crown centres along the arch,
  plus and minus *typical* half-widths (`typical_md_width_mm`, `thresholds.yaml:749`: technical, `source: verify`,
  `status: pending`);
- each missing tooth in the gap gets its typical width, scaled so that the shares fill the gap;
- `mesiodistal_space_mm` is that share (`space_here = widths[p] * scale`).

**Failure scenario (run, germ phantom).** Sites 34 and 35 (with the implant at 36) share the gap 33…37. dental-ct
writes 7.0 and 7.1 mm, which are the typical lower widths of positions 4 and 5 (7.0 and 7.1) scaled by about 1.0.
The page and the spec present each as «the space between its neighbours' crowns», which a clinician takes for a
measured mesio-distal space. Site 34's neighbours are 33 and a missing 35.

**Fix.**
- Describe the value as dental-ct computes it: the site's share of the gap between the nearest present teeth of its
  quadrant, apportioned by its pending typical crown widths, the gap itself estimated from crown centres and typical
  half-widths.
- Carry a code with each value (e.g. `basis=typical_width_share`) so that the page says it.
- Consider a request to dental-ct to name this in its file.

### R5E-05 - major - the available length is recorded without its unit, so neither the extractor nor the parser holds it to a number

**Where.**
- `findings.py:371`: `_ct_verdicts` makes every verdict finding with `unit=None`.
- `findings.py:582-585`: the length's unit is appended only as a code `unit=mm`.
- `value_ok` (`findings.py:115-123`) checks a number only for dental-ct values with a unit.

The record (brief 5.5: value and unit) therefore says the unit of a length in mm is «not_applicable». The claim of
PLT-FIND-01 / Д-206 / Д-208, «a value of dental-ct's with a unit taken only as a finite number … by the extractor and
the parser alike», fails here, and so does PLT-LENS-06 «the available length as it stands with its unit».

**Failure scenario (run).** With the verdict enabled, `available_length_mm` was written as each of these:

| dental-ct writes | taken as | the record says | the platform's check |
| --- | --- | --- | --- |
| `True` | the value `True` | `unit None {'reason': 'not_applicable'}`, `source_status ['unit=mm', 'limited_by=canal', 'safety_margin_mm=2.0']` | `problems: []` |
| `'long'` | the value `'long'` | as above | `problems: []` |
| `[9.5]` | the value `True`, `result_items=1` | as above | `problems: []` |

A stored `'long'` or `True` passes the parser (`case.problems(doc) -> []`) and would be shown as a length with
`unit=mm`. dental-ct's code always writes a float, so this is the same class as RC5D-01 and RC5D-05.

**Fix.** Give the length its unit in the record (`unit="mm"`, `numeric=True` for this verdict). The extractor then
refuses a non-number (`value_not_taken`) and the parser checks the stored value. Add a test and a breakage entry.

### R5E-06 - major - dental-seg's ridge (crest line, width/height profile) is neither read nor said; the spec says it is

**Where.**
- `implants.md:14-15` says «A site's point, its crest point, a root's closest point **and a ridge's crest line** are a
  planner's input … **said as given or not**».
- No code reads dental-seg's `edentulous.ridge_crest` or `edentulous.ridge_profile` (`findings.py` `_seg`; no
  contract row). Nor is any of the four «said as given or not»: the site's and the root's points are never read at all.
- `implants.md:26` (I-5) says «the ridge's measurements the modules give are I-1's and I-3's», but I-3 gives no ridge
  measurement.
- dental-seg's schema has both fields (its OUT-33, «ridge-crest curve, ridge width/height profile»).
- Its example of an edentulous arch gives a ridge crest. Its code writes both as null with `not_implemented_in_this_version`
  (`document.py:89-95`).

**Failure scenario (run).** The synthetic full case uses dental-seg's edentulous example for the upper jaw. I-3 shows
`edentulous:state complete` and nothing about the given ridge crest line, nor the ridge profile's own reason. No
`edentulous:*ridge*` finding exists in the case. This is the edentulous arch, the case most relevant to implants and
augmentation.

**Fix.**
- Read `ridge_crest`, said as given or not (never its points), and `ridge_profile` with its null reason, for I-3 and
  I-5.
- Or correct `implants.md` and name them as not read.

### R5E-07 - major - dental-seg's own null reason for the edentulous state is dropped (I-3's central question)

**Where.** `findings.py:891-892`: `edentulous:state` always says `why=[code("edentulous.state", None)]`. dental-seg's
code writes `state: null` with `null_reasons.state = not_implemented_in_this_version` (`document.py:89-95`).

The code is lens 1's, but I-3 relies on it, and lens 4's new saddle code reads the same `edentulous.null_reasons` a
few lines below (`findings.py:893-911`, `ed_why` at line 897).

**Failure scenario (run).** With the edentulous block as dental-seg's code writes it, the finding says
`{'reason': 'not_provided_by_module', 'codes': ['edentulous.state=null']}`. The module's reason
`not_implemented_in_this_version` is lost. In this dental-seg version, I-3's «is the jaw edentulous» is always said
without the module's reason, so a module silence and a module limitation read alike.

**Fix.** `code("edentulous.state", ed_why.get("state"))`, plus a test with `document.edentulous_unknown()`.

### R5E-08 - major - a jaw's teeth dental-ct left unnumbered: I-1 shows absences without the module's own caveat

**Where.**
- dental-ct's inventory lists as `missing` every position 1-7 not among its *numbered* teeth (`findings.py:80-102` of
  dental-ct). It places sites on those positions too (`structures.py:254-258`), even where it also says
  `unnumbered_teeth_left: [upper_teeth]`.
- O-16 says that statement (`lenses/__init__.py:596-598`). I-1's patterns do not include
  `inventory:unnumbered_teeth_left` (checked: no I-1 pattern matches it).

**Failure scenario.** An analysis with at least four numbered upper teeth (`inventory_min_teeth_jaw` is 4, so the jaw
counts as assessed) and some left as the `upper_teeth` label. I-1 shows «site 15» with a bone height and ridge widths
(or `implant_sites.15=no_entry`) at a place where an unnumbered tooth may stand. Nothing in the lens says that the
absence rests on numbers dental-ct did not give. That is H06: an absence read from a tooth the result lacks.

**Fix.** Add `inventory:unnumbered_teeth_left` to I-1 (as O-16 has it), or hold back a jaw's sites and `no_entry`
findings when dental-ct left that jaw's teeth unnumbered.

### R5E-09 - minor - one root-to-sinus verdict appears twice in the draft list and is counted twice

**Where.** `implants.yaml:23` and `:47`: `root_to_sinus:verdict:*` is in both I-2 and I-6. `_problems`
(`lenses/__init__.py:625-669`; the loop at 638, the item at 657) iterates per question.

**Failure scenario (run).** Enabling one sinus relation with `contact` gives
`approved_shown 2 [('I-2', 'f1124'), ('I-6', 'f1124')]`: one module verdict, two items, counted twice (H14 noise).
The draft-list test uses `root_to_canal` (I-2 only) and asserts `approved_shown == 1`, so it does not see this.

**Fix.** List and count a verdict once per lens (under its first question), or keep the relation's verdict in one
question only; then test it with `root_to_sinus`.

### R5E-10 - minor - the page test of lens 4 asserts no finding of a site

**Where.** `apps/patient-viewer/tests/test_in_browser.py:1143-1177`. The test is named «shows the inputs of an implant
site», but it checks only question terms, reasons, codes, counts, the empty draft list and the absence of
coordinates. The bracket test asserts that its pairs are on the page (`fdi=a-b`).

**Failure scenario.** A page that drew none of I-1's findings (no `fdi=46`, no `site` or `implant present`) passes.

**Fix.** Assert each shown site (`fdi=<n>`) and one listed value (`implant present`) on the page.

### R5E-11 - minor - saddles: an entity, a meaning and a test fixture that are not dental-seg's

**Where.** `findings.py:905-907`; `tests/test_findings.py:1504-1524`. Three problems:

- **(a) The entity.** A saddle from 14 to 16 (or 12 to 22) is recorded as `tooth_pair`. That entity is the case's «pair
  of neighbouring teeth» (Д-178, `vocab.py:24`), and the page writes it as such (`fdi=14-16`). No decision records the
  new use.
- **(b) The meaning.** «One where it spans one site» assumes that `from_site` and `to_site` are the first and last
  missing positions. dental-seg's documents define only «saddle extents» (OUT-33), not whether the ends are sites or
  abutments.
- **(c) The test fixture.** The test's saddle metric is not valid against dental-seg's schema: `status: "null"` (a
  string), `definition: "arc"` (the schema wants `^MP-…`), and no `landmarks`. dental-seg cannot write that document,
  and the intake's schema check would refuse it.

**Fix.**
- An entity for a span (or codes `from_site=`, `to_site=` on an arch finding).
- Ask dental-seg what the two numbers are (add it to ЗК-34).
- Make the test's metric schema-valid.

### R5E-12 - minor - tests and breakages missing for new code paths

- The marks above the two new tables (`_ct_marks(doc, path)` → `above_lim` / `above_na` in `_ct_implant_sites` and
  `_ct_sinus_canal`) are exercised by no test. No breakage entry covers them either: removing them (`above_lim,
  above_na = [], []`) would pass, since no fixture or test puts a mark above a present table.
- No breakage covers `"sinus_canal"` in the schema's structure names; only `implant_sites` has one.
- No breakage covers the `jaws` of I-2, I-3 and I-6 (only I-1's). The fov test does cover them.
- No end-to-end clinician entry on an implant question, unlike lens 3 (`test_a_clinicians_entry_on_a_bracket_question…`).

### R5E-13 - minor - words

- `test_findings.py:1531` says the relation «has … 46 characters»; it has 45.
- `vocab.py:8-29`: the version history has a line for every schema version up to 0.10.0 and none for 0.11.0.
- «the site's suspicion only with a distance below the resolution» (`phase5.md:446`, `implants.md:22`, PLT-LENS-06,
  Д-212) leaves out that it also goes with the site's verdict. The code (`findings.py:582`), Д-206 and the test assert
  that.
- `STATUS.md`'s list of decisions for the user to change (from `:229`) does not name Д-214 («which length is a
  problem is the user's to name»).
- What the lens cannot assess is named on the page only by English codes beside «не в цій версії»
  (`bone_density_hounsfield_units`, …). The glossary has no words for them in either language. The brief asks that
  bone density be named directly (section 6) and that every interface term come from the glossary (rule 5). The
  convention dates from lenses 1-3; lens 4's brief text is the most explicit about it.

### R5E-14 - minor (module-side, for a request) - dental-ct's crest→canal distance can exceed the site's bone height

**Where.** dental-ct `structures.py:310-354`. `bone_height_mm` is the depth to the first non-bone sample of the
column. `crest_to_canal_mm` is the depth at which the column first comes within `column_reach_mm` of the canal, and
it may be met after the column has left the bone.

**Failure scenario (run, germ phantom).** Site 34 reads `bone_height_mm 31.5`, `crest_to_canal_mm 39.5`. Both are
shown as given, with no mark. Read as «the canal 39.5 mm below the crest» beside 31.5 mm of bone, they contradict
each other. Whether this is a phantom artefact or the column's rule, the platform cannot tell.

**Fix.** A request to dental-ct (e.g. with ЗК-33): mark a canal reached beyond the end of the bone, or do not give it.

## Checked and found sound

- **Canal and sinus floor not swapped.** A lower site is read to the canal and an upper site to the sinus floor
  (`CT_SITE_TO` with `_jaw_of`), as dental-ct writes them (`structures.py:316-353`).
- **dental-ct's own silences said.** A distance a site does not write (`crest_to_sinus_floor_mm=no_entry`), a ridge
  level without bone (`=null`), widths that are no table (refused), an entry with no number, a missing tooth with no
  site, and a blocked analysis's absent tables (one finding each, with the rule 3.6 reasons) are each said as
  dental-ct leaves them.
- **Points never values.** `site_point`, `crest_point` and `closest_point` are never read, and the tests check the
  codes. dental-ct's suspicion goes with a below-resolution distance and with the verdicts only (Д-206).
- **The root's relation as dental-ct writes it.** Values and flagged results match `relation_to` and `collect_flags`.
  Д-214 («a note on every site selects none») is true of dental-ct's `collect_flags:324-330`. The new repository
  contract test passes.
- **Gates of lenses 1-3 carry over.** Declarations on every module source; jaws a CBCT or the scans do not cover are
  said (fov and one-jaw tests run and pass); the roots of a withheld segment are held back and counted (germ: I-2
  held 23).
- **The widened value pattern** helps only listed values; unlisted text is still refused by the parser
  (`value_ok`).
- **Earlier lenses unchanged.** No earlier lens pattern matches a new quantity. The relative order of earlier findings
  is unchanged. Re-anchored breakage entries still break the same lines. Earlier tests were extended, none loosened.
- **Privacy.** The changes hold no dates other than work-log headings, no card-like numbers, raw filenames or
  identifiers, and nothing of a face.
- **Glossary.** The seven new terms are in uk and en.
- **Fixed during this review (not counted):**
  - the contract's former «no flag for an available length», now Д-214, true of dental-ct;
  - a root dental-ct relates to nothing, now said with its relation;
  - the declarations test, which now fails if a source is only counted;
  - `implants.md`'s layer sentence, which no longer names a canal layer.

## Commands run and their outputs

Not run: the full test suites, the browser tests and the breakage script. Scratch folders were `/tmp/review5e_work`
and `/tmp/review5e_pt`, both removed at the end. `/tmp/p5cache` was only read: the germ case was copied out of it.

```
$ git -C /home/claude/dental_os log --oneline -3 ; git status --short ; git diff --stat
24aff6e viewer: lens 3 - the bracket lens's page test
… 17 modified files and 2 untracked (implants.md, implants.yaml); at 22:36 also tests/test_case_contracts.py
 18 files changed, 808 insertions(+), 57 deletions(-)        (state of 22:42)

# germ phantom: a copy of the cached case, rebuilt by the working tree's code
$ cp -a /tmp/p5cache/germ/case /tmp/review5e_work/germ_case
$ .venv/bin/python - (dentalcase.manifest.refresh(copy); lenses.view(doc, "implants"|"orthodontics"))
numbering_withheld [41, 42, 43, 44, 45, 47]
I-1 shown in quadrant 4: [(46, 'implant_site:bone_height_mm', 11.9), (46, 'implant_site:crest_to_canal_mm', 11.9),
  (46, 'implant_site:mesiodistal_space_mm', 11.0), (46, 'implant_site:ridge_width_mm:1', 13.1),
  (46, 'implant_site:ridge_width_mm:3', 13.9), (46, 'implant_site:ridge_width_mm:5', 14.0), (46, 'implant_site:state', 'site')]
I-1 reasons: [('module_cannot', ['crest_to_canal_mm=dependency:canal_below_site', 'verdict=disabled'],
  [(46, 'implant_site:verdict:available_length_mm'), (34, …), (35, 'implant_site:crest_to_canal_mm'), (35, …)]), ('not_in_v1', ['bone_density_hounsfield_units'], [])]
O-16 CBCT rows in quadrant 4: []
O-16 module_blocked: [(['numbering_withheld=41', … '=47'], 8)]
germ sites space: {46: 11.0, 34: 7.0, 35: 7.1, 36: 11.1} | states: {46: 'site', 34: 'site', 35: 'site', 36: 'implant present'}
germ 34/35 bone height and canal: {(34, 'bone_height_mm'): 31.5, (34, 'crest_to_canal_mm'): 39.5, (35, 'bone_height_mm'): 32.2, (35, 'crest_to_canal_mm'): None}

# synthetic full case: dentalcase.synthetic.make_case(…, vocab.MODALITIES), then edits in memory
== A2. every CBCT tooth number limited (as after dental-ct's numbering check of kind 'jaws') ==
I-1 shown fdi: [36, 46] held: []
I-2 shown fdi: [] held: [(113, 19)]
I-6 shown fdi: [] held: [(20, 10)]
== B. I-3 and dental-seg's occlusion from a study not in habitual occlusion ==
O-6 occlusion shown: [] held: [('mandible_state_not_habitual', ['mandible_state=open_mouth'], 1), (… 1)]
I-3 occlusion shown: [('upper', True), ('lower', True)] mandible gate: []
== C. I-2: teeth shown with angles, no relation, nothing said ==
angles, no relation: [11, 12, 21, 22, 31, 32, 33, 41, 42, 43] | all codes of I-2: ['implant_site_neighbours_not_named',
  'min_root_distance_mm=below_resolution', 'min_root_distance_mm=param_pending:resolution_limit_mm', 'verdict=disabled']
== E. the available length: unit, extractor and parser ==
 dental-ct writes 9.5 -> value 9.5 unit None {'reason': 'not_applicable'} ['unit=mm', 'limited_by=canal', 'safety_margin_mm=2.0'] problems: []
 dental-ct writes True -> value True unit None {'reason': 'not_applicable'} […] problems: []
 dental-ct writes 'long' -> value 'long' unit None {'reason': 'not_applicable'} […] problems: []
 dental-ct writes [9.5] -> value True unit None {'reason': 'not_applicable'} ['result_items=1', …] problems: []
 parser, a stored 'long' -> []
 parser, a stored True -> []
== G. one enabled sinus contact in the draft list ==
  approved approved_shown 2 [('I-2', 'f1124'), ('I-6', 'f1124')]
I-3 edentulous findings: [({'kind': 'arch', 'jaw': 'upper'}, 'edentulous:state', 'complete'), (… 'lower' …, 'none')]
any ridge finding in the case: []

# findings.extract on the module fixtures, changed in memory
== H. a jaw's teeth left unnumbered: what I-1 takes ==
finding: [({'kind': 'jaw', 'jaw': 'upper'}, ['label=upper_teeth'])]
I-1 patterns match it: False
== F. dental-seg's edentulous block as its code writes it (document.py edentulous_unknown) ==
  edentulous:state None {'reason': 'not_provided_by_module', 'codes': ['edentulous.state=null']} | module reason: not_implemented_in_this_version
  edentulous:saddles None {'reason': 'not_provided_by_module', 'codes': ['saddles=empty_list']} | module reason: None
(my snippet then raised KeyError 'sources' on O-16, a question without sources: an error of my script, not of the code)

$ python3 -c "print(len('possible contact (below the resolution limit)'))"
45

$ cd packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache .venv/bin/python -m pytest tests/test_findings.py -q \
    -p no:cacheprovider --basetemp=/tmp/review5e_pt -k "implant or sinus or saddle or relation"
3 passed, 73 deselected in 3.03s
$ … tests/test_findings.py … -k "implant or sinus or saddle or relation or sites_of_missing or every_finding_of_a_module_fixture or contract or edentulous"
23 passed, 53 deselected in 9.03s
$ … tests/test_lenses.py … -k "implant or sites_length" -rA
PASSED tests/test_lenses.py::test_the_implant_lens_gives_the_inputs_of_an_implant_site_as_the_modules_give_them_or_says_why_not
PASSED tests/test_lenses.py::test_a_roots_relation_or_a_sites_length_enters_the_draft_list_only_as_dental_ct_flags_it
PASSED tests/test_lenses.py::test_the_implant_lens_holds_back_a_site_or_a_root_with_a_number_dental_ct_withholds
PASSED tests/test_lenses.py::test_the_implant_lens_waits_for_the_declarations_before_any_value_of_its_sources
4 passed, 67 deselected in 3.97s
$ … tests/test_lenses.py … -k "a_jaw_a_per_jaw_source or a_jaw_no_scan_covers" -rA
PASSED …::test_a_jaw_a_per_jaw_source_does_not_cover_is_said_never_a_silence
PASSED …::test_a_jaw_no_scan_covers_is_said_by_every_question_that_reads_the_scans_per_jaw
2 passed, 69 deselected in 3.66s
$ cd /home/claude/dental_os && .venv/bin/python -m pytest \
    "tests/test_case_contracts.py::test_the_results_the_platform_takes_as_flagged_are_those_dental_cts_own_flags_select" \
    -q -p no:cacheprovider --basetemp=/tmp/review5e_pt
1 passed in 0.37s

# the breakage texts, checked without running the script: its definitions up to the list M exec'd with
# sys.argv = [_, /home/claude/dental_os]; for each entry, old.count == 1 and the broken .py compiles; nothing applied
entries: 488
texts not found once or broken syntax: 0
```

## Count

1 critical (R5E-01), 7 major (R5E-02 … R5E-08), 6 minor (R5E-09 … R5E-14). 14 findings.
