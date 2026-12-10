# Review R5C — phase 5, lens 3 (brackets: the inputs of a fixed appliance)

Reviewer: an independent agent that did not write this work. Scope: the uncommitted working tree on top of `33e7646`
(`git diff`, 18 files, 619+/95−, plus the untracked `docs/lenses/brackets.md` and `src/dentalcase/lenses/brackets.yaml`),
`_ct_pairs` and what lens 2's interdental table now goes through, and the parts of the lens framework lens 3 relies on.
Read-only on the repository: nothing under `/home/claude/dental_os` was changed (`git status` identical before and
after; every Python run with `PYTHONDONTWRITEBYTECODE=1`, pytest with `-p no:cacheprovider`). Experiments ran in memory
or on copies under `/tmp/review5c_*` (case copies taken from `/tmp/p5cache`, which was only read; all removed).

Read: `CLAUDE.md`; the brief (0, rules 4, 6, 9; 4; 5.2, 5.3, 5.5, 5.6, 5.7; 6 - the bracket paragraph); `phase5.md`
sections 0-3, 8, 9, 10; `lenses/brackets.md`; Д-196…Д-198 (and Д-143, Д-166, Д-184 they rest on); PLT-LENS-05,
PLT-FIND-01, PLT-H13; the code and tests named in the prompt; the 34 new and moved entries of
`scripts/breakages_phase5.py`. The modules' own code: dental-seg `document.py` and its 2.0 schema (`$defs.landmark`,
`tooth.frame`, `long_axis_crown`, `zenith`, `landmarks`, `null_reasons`), its example (the copy is byte-identical to
`packages/dental-seg/tests/data/schema/valid/scan_lower_ortho.json`); dental-ct `analysis/teeth.py`
(`root_proximity`, `parallelism`, `neighbour_pairs`), `structures.py` (`tad_sites`, `transverse`), `bone.py`
(`thickness_at`, `envelope`, `analyse_bone`, `interdental`), `pipeline.py` (tables, `limit_borrowed`, blocked result),
`status.py`, `analysis/findings.py` (`collect_flags`), `configs/thresholds.yaml` (`tad_pair_from_position`,
`bone_levels_mm`); the four dental-ct fixtures.

**Incident to know about (not a finding of the code):** at about 17:00 EET (15:00 UTC) the volume holding `/tmp` hit
0 MB free (mostly other runs: `/tmp/p5pkg_pt` 21 GB, `/tmp/pytest-of-root` 6.2 GB; my case copies, about 350 MB, were
removed at once; 18 GB free afterwards). Any breakage run or browser test running around then may have failed with
"No space left on device" and should be looked at, or run again.

Severity: critical 0, major 3, minor 11 (R5C-01 … R5C-14).

---

## Findings

### R5C-01 — major — an enabled verdict whose result says "no condition" enters the draft problem list: dental-ct's `proximity: none` (and `suitability: suitable`)

- **Where:** `src/dentalcase/lenses/__init__.py:559-569` (`_problems`: an item for every enabled verdict whose value
  `is not None and is not False`), with lens 3's contract rows `src/dentalcase/findings.yaml:69`
  (`root_proximity:verdict:proximity`, `values: [critical, attention, none]`) and `:72` (`tad_sites:verdict:suitability`,
  `values: [suitable, borderline, "not suitable"]`). Claims: Д-143 ("a module's own verdict … whose result holds",
  Д-159), Д-166 and `phase5.md` §8 ("a condition only with a result that holds … never one its module gives as false,
  empty or not at all").
- **What is wrong:** every string result is treated as a classification that "enters whatever its value". dental-ct's
  `proximity` is a graded condition: `"none"` is its result for roots that are NOT close (`dental-ct
  analysis/teeth.py:461-462`), and dental-ct's own flags raise a root-proximity flag only for `attention`/`critical`
  (`analysis/findings.py:259`). Lens 3 makes `"none"` a value the case takes - and so a draft "problem".
- **Failure scenario** (in memory, the full synthetic case; every `root_proximity:verdict:proximity` set to state
  `enabled`, value `none`, every `tad_sites:verdict:suitability` to `enabled`, `suitable` - what dental-ct writes once the
  user approves its thresholds): `problems == {"rules": "approved", "approved_shown": 44, items: 44}` - 23 items
  "proximity: none" (every pair the module found not close) and 21 "suitability: suitable", under «чернетка переліку
  проблем» with «вердикт модуля». Latent today (all disabled); the day `root_proximity_*_mm` are approved, the lens lists
  every unremarkable pair as a module's problem - the noise H14 warns of, and a "problem" the module itself does not flag.
- **Not tested:** no test drives `_problems` with an enabled lens 3 verdict; `test_findings.py` only checks that
  `critical` and `not suitable` are taken.
- **Fix:** record which result of a graded verdict says its condition does not hold, from the module's own code (e.g. a
  `no_condition:` list on the contract row with its source, like `values`: proximity `none`), keep such a result out of
  the items (the finding stays in its question), and test `none`/`critical`, `suitable`/`not suitable`. Which grades of
  `suitability` are a "problem" is the user's decision, not the platform's. (Lens 2's `papilla_risk` has the same shape:
  dental-ct flags only `high`.)

### R5C-02 — major — two of lens 3's breakage entries are not caught by the tests they name

- **Where:** `scripts/breakages_phase5.py:953` ("findings: an envelope level dental-ct gives taken without its reasons":
  `given = _number(v) is not None and not na` → `… is not None`, guard at `findings.py:397`) and `:979` ("findings: a
  level's own reasons not read": `None if na else v.get(level)` → `v.get(level)`, guard at `findings.py:494`). Both name
  only `tests/test_findings.py`.
- **What is wrong:** no test builds a level that holds a number AND carries a `not_assessed` mark (its own, the whole
  table's, or one above it). `test_dental_cts_axis_crown_tip_and_envelope_in_the_cbcts_frame_are_said_given_or_not`
  (`test_findings.py:1013`) sets a level to 1.2 only after deleting its mark; the site test (`:945`) reads fixture
  levels, which dental-ct nulls wherever it marks them - with or without the guard the result is the same.
- **Evidence:** each entry's own replacement (taken from the script's `M` list) applied to a temporary copy of
  `src/dentalcase`, `tests/test_findings.py` run against it: control 62 passed; envelope breakage 62 passed; level
  breakage 62 passed - NOT CAUGHT (commands below).
- **Failure scenario:** with either guard gone, a file whose level holds a number under a mark
  (`not_assessed["inter_radicular_mm.4"]` or the whole table's `not_assessed["inter_radicular_mm"]` beside a number; an
  envelope level beside its own `not_assessed.<level>` or a mark above it) shows the number as a value and drops the
  module's reason (`_f` keeps no `_nulls` once a value is taken) - "a value only where the module's own status says it
  gave one" broken with every test green.
- **Fix:** in the two tests add such levels (own mark; a mark on the whole table / above) and assert no value with the
  module's reasons.

### R5C-03 — major — a jaw the CBCT (or the scan) does not cover is silent in B-1, B-2 and B-3

- **Where:** `src/dentalcase/findings.py:466-475` (`_ct_pairs` says `<table>.<jaw>=no_entry` only for a jaw with two
  teeth or more in the analysis), `lenses/__init__.py:298-301` (`data_missing` per modality only). Claims that do not
  hold: `docs/lenses/brackets.md:19` (B-1 "Not assessed when: no scan or no CBCT of the jaw"), `docs/hazards.csv:14`
  (PLT-H13: "lens 3: a jaw with no entry in dental-ct's parallelism, root proximity or mini-screw table … said"), Д-197
  ("a jaw with no entry said").
- **Failure scenario:** the fov phantom (a copy of `/tmp/p5cache/fov/case`, refreshed with this code); its CBCT holds the
  lower jaw alone and says why (`observations.missing_not_assessed = {"upper": ["missing_upper=out_of_fov"]}`). Lens 3:
  B-2 `partly_seen`, 16 values and 8 verdicts, all lower pairs, its only reason `module_cannot`
  (`min_root_distance_mm=below_resolution …`, `verdict=disabled`); B-3 the same plus `not_in_v1`; B-1 shows the CBCT's
  axes and crown tips of the lower teeth beside the scan's upper teeth. Nothing says the upper roots, sites and CBCT axes
  were not assessed; only B-4 says something, through the transverse table (`transverse.upper=not_given`). O-16 of the
  same case says `missing_upper=out_of_fov` - the case holds the reason. Read: "root parallelism and proximity - seen
  (partly)", the upper jaw reading as nothing to report (H06, H13).
- **Fix:** per dental-ct analysis source say each jaw it does not cover with its codes (`missing_not_assessed`, as
  `_inventory` does) - or emit the jaw's `no_entry` finding with those codes in `_ct_pairs`; per dental-seg source, a jaw
  of the study without a document. Test it on the fov phantom. (The same silence is in lens 2's A-2 and lens 1's
  per-tooth questions; "no scan of the jaw" is also the wording of `aligners.md` A-1 and `orthodontics.md` O-4.)

### R5C-04 — minor — dental-ct's marks above a pair table, and the file's dotted marks, never reach its values

- **Where:** `findings.py:488`, `:497`, `:498` (`_ct_marks(e, …)`, `_ct_f(e, …)`, `_ct_verdicts(e, …)` take the entry as
  the document); the rule they should keep: `phase5.md` §8 and `_ct_marks`'s docstring ("the value's own entity's, any
  above it …, or the file's by the dotted path").
- **Scenario** (in memory, research fixture plus `not_assessed = {"pairs": […], "structures": […],
  "structures.tad_sites": […]}`): 20 `root_proximity:min_root_distance_mm`, 17 `tad_sites:inter_radicular_mm:4` and 5
  `interdental:contact_gap_mm` values still given, while every `airway:*` and `eruption:*` value goes null. Latent:
  dental-ct writes such marks only with the tables absent (`pipeline._blocked_result`). Inherited from lens 2's
  interdental; now on three more tables.
- **Fix:** add `_ct_marks(doc, path)` (the table, what is above it, the file's dotted keys) to each entry's own marks;
  test it.

### R5C-05 — minor — the refactor turned a malformed pair-table value from `value_not_taken` into a refusal of the whole CBCT analysis

- **Where:** `findings.py:484-497`: any dict value is read as a table of levels; a non-dict `inter_radicular_mm` becomes
  the quantity `tad_sites:inter_radicular_mm`, which the contract does not name.
- **Scenario** (in memory): `pairs.interdental[0].contact_gap_mm = {"value": 0.4}` → finding
  `interdental:contact_gap_mm:value` → `problems()`: "quantity interdental:contact_gap_mm:value not in the contract" → the
  adapter refuses the file (`schema_invalid`, `findings`) and every CBCT finding of every lens is gone; before the change
  it was one `value_not_taken` finding (Д-173). `tad_sites[0].inter_radicular_mm = null` → refused likewise. dental-ct
  writes neither today: "the interdental findings as before" holds for well-formed files only.
- **Fix:** read levels only for the key that is a table of levels (`inter_radicular_mm`); a non-table there, or a table
  elsewhere, one finding `value_not_taken` with a code; test both.

### R5C-06 — minor — a site's `suspicion` is carried on every level, the measured ones included

- **Where:** `findings.py:483`, `:495`.
- **Scenario:** research fixture, site 37-38: level 4 below the resolution (dental-ct then sets the site's
  `suspicion: possible_contact`), level 8 measured 4.7 mm → `fdi=37-38 tad_sites:inter_radicular_mm:8 4.7 mm
  suspicion=possible_contact` (levels 2 and 6, 1.2 and 2.2 mm, likewise). Nothing says the suspicion is the site's, from
  level 4: it reads as a possible contact at 4.7 mm.
- **Fix:** carry it as the site's (`site.suspicion=…`, or with the verdict and the levels without a value), the level
  saying its own reason.

### R5C-07 — minor — a pair or site dental-ct leaves out within a jaw that has other entries is silent; ЗК-27 does not name the sites' scope

- **Where:** `findings.py:466-475`; Д-184 (ЗК-27: "no occlusal frame, no contact walk, no root"); `phase5.md` §10.
- **Scenario:** every dental-ct fixture: `structures.tad_sites` has no 11-21 and no 41-31 (dental-ct's own scope,
  `tad_pair_from_position: 2`, `structures.py:388-389`), while interdental, parallelism and root proximity list both; B-3
  says nothing of the central pairs. A pair `root_proximity` drops (`teeth.py:433-434`, `:451-452` return None) while
  parallelism lists it is silent the same way.
- **Fix:** say a neighbouring pair one table of the file lists and another omits (`<table>.<a>-<b>=no_entry`: the file's
  own tables, nothing computed); extend ЗК-27 to the sites' scope and the proximity's dropped pairs.

### R5C-08 — minor — a bone level dental-ct leaves out is silent in B-4 (inherited from O-9)

- **Where:** `findings.py:368-373` reads the levels the file holds; dental-ct `bone.py:114-115` returns `{}` for a level
  too close to the apex and `analyse_bone` (`:407-410`) leaves that level out without a reason.
- **Scenario:** `small_field` fixture, tooth 41: `thickness_below_crest` holds 3.0 and 6.0, every other tooth 3.0, 6.0
  and 9.0 → B-4 shows 41's two levels and nothing of 9 mm ("a level not measured").
- **Fix:** say a level the file gives for its other teeth and not this one; a request to dental-ct for its reason.

### R5C-09 — minor — a landmark whose position is given drops its own null reasons

- **Where:** `findings.py:731-732` (`why=[] if given else …`); the claim: Д-197, `findings.yaml` row `tooth:landmark:*`
  ("its null reasons").
- **Scenario** (in memory): landmark `{position: [1, 2, 3], confidence: null, null_reasons: {confidence:
  "not_calibrated"}}` → finding `True`, status `… confidence=null`; `not_calibrated` nowhere.
- **Fix:** with the position given, carry its other null reasons as codes (`null_reason.confidence=not_calibrated`).

### R5C-10 — minor — sentences of the lens's documents that do not hold

1. `phase5.md:386-387` "No value of the lens is in a scan's frame: no source needs a link", Д-197 "No source of the lens
   is in a scan's frame": B-1's dental-seg findings are in the scan's frame (`frame: scan`). What holds: no source is a
   dental-ct file in a scan's frame (`needs_link`).
2. PLT-LENS-05 (`requirements.csv:43`): "envelope in the CBCT's frame (empty until its margin is approved)". dental-ct's
   analysis computes the envelope without a review (`bone.py:423`, `envelope(case, levels, apical)`, `reviewed=False`;
   `:277`): with the margin approved every level stays null `awaiting_review`; this dental-ct never gives one
   (PLT-LENS-04 says so for the planner file; the glossary and `phase5.md` §10 name the review).
3. `brackets.md:19` "(O-8's findings)" and `:22` "(O-9's findings)": O-8 and O-9 also read `tooth:verdict:short_root`
   and `tooth:verdict:bone_loss`, which `brackets.yaml` B-1/B-4 do not (their rows stay `lens: [O-8]`, `[O-9]`).
4. Д-197 "a jaw with no entry said" and PLT-H13 - see R5C-03.

- **Fix:** reword (or add the two verdicts to B-1 and B-4, if meant).

### R5C-11 — minor — stale or missing references

- PLT-FIND-01 (`requirements.csv:44`) still says "case document 0.9.0" and "the questions of the general orthodontic
  and aligner lenses", and names no Д-197.
- PLT-LENS-05 names `tests/test_serve.py` (which holds nothing of lens 3: its only change swaps the unknown-lens example
  `brackets` for `no_such_lens`) and omits `apps/patient-viewer/tests/test_in_browser.py`, which holds the lens 3 page
  test.
- `build.py:395-398`: the comment of `EARLIER_SCHEMAS` names 0.5, 0.7 and 0.8, not 0.9 (lens 2's) or Д-197.
- PLT-H13 cites test_findings and test_lenses for "a jaw with no entry in … root proximity or mini-screw table": only
  parallelism's `no_entry` is tested (`parallelism.lower=no_entry`).

### R5C-12 — minor — tests that hold less than they say

- `tests/test_lenses.py:1206-1209` ("no point is a value … its coordinates in no finding of the lens"):
  `not isinstance(value, (list, dict))` cannot fail - `findings._value` returns no list or dict and the case schema
  takes none; the coordinates are held only by `test_findings.py` (no `[` in the axis' and crown tip's codes).
- No lens 3 test of: the `no_entry` of root proximity and of the sites; the suspicion carried on a verdict finding
  (`_ct_verdicts(…, marks)`); a B-1 or B-4 tooth held back by a number dental-ct withholds (the germ test covers B-2 and
  B-3); an entry on a bracket question end to end (only the schema's enum is held, by
  `test_the_case_document_takes_an_entry_on_every_lens_and_on_no_other`); the draft list with an enabled lens 3 verdict
  (R5C-01).

### R5C-13 — minor — the meaning of a signed or relative value is not with it

- `parallelism:md_angle_difference_deg` (+ = the roots diverge apically: dental-ct `teeth.py:470`) and
  `root_proximity:at_height_above_apex_mm` (above the mean of the two apices, along the pair's axis): the meaning is in
  `findings.yaml` and the documents only; the page shows `fdi=42-41 parallelism:md_angle_difference_deg -3.9 deg`, no
  direction - the sign can be read either way.
- **Fix:** a glossary word per lens 3 quantity (or a code with its sign) shown with the value.

### R5C-14 — minor — B-4 shows the transverse widths "between the first molars" where dental-ct withholds a molar's number (inherited from O-12)

- **Where:** `lenses/__init__.py:351-360`: the number gate weighs `_numbers(f)`; a `transverse:*` jaw finding has none,
  though dental-ct measures it between the teeth it numbers 16/26 or 46/36 (`structures.py:484-492`, the table's own
  `molars`). The molar's inclination (`transverse:molar_inclination_deg`, a tooth) is held back; the widths and
  `upper_minus_lower_*` are shown. Latent in the fixtures (the germ phantom's withheld quadrant has no 46). Under rule
  3.6 for a quadrant with a sign, the "first molar" may be a primary one.
- **Fix (the user's to decide; stricter than the module is allowed, brief principle 3):** hold back, counted, a jaw's
  transverse values whose table's `molars` hold a withheld number.

---

## Checked and found sound

- **The refactor:** lens 2's interdental findings, and every dental-ct finding that existed before, are byte-identical
  (values, marks, codes, order) between `HEAD` and the working tree on all four dental-ct fixtures; the views of lens 1
  and lens 2 are identical by content (findings compared by result, entity, quantity, value, codes, verdicts, evidence)
  on the full synthetic case and on the fused and germ phantoms. Interdental entries carry no `suspicion`
  (`distance(…, contact=False)`), so `marks` adds nothing to them.
- **Lens 1 and 2 tests changed with it** - each for a reason, none loosened: the pair sets restricted to `interdental:`
  (the analysis now yields other pairs; `counted(held, pairs)` needs A-2's own), `brackets` replaced by `no_such_lens` as
  the unknown lens (CLI, server).
- **Faithfulness to dental-ct:** keys `pairs.parallelism`, `pairs.root_proximity`, `structures.tad_sites`,
  `bone.envelope`, `axis`, `crown_tip`; marks per value, level and whole table (`inter_radicular_mm.<level>=…`,
  `limited.inter_radicular_mm=cej_not_found`, `limited.inter_radicular_mm.<level>=dependency:native_voxel`, the frame's
  limit); envelope marks renamed by side and level, `margin_mm`; the verdicts' values as `teeth.py`/`structures.py`
  write them, a state the platform does not know refusing the file; `point`/`contact_point` never read; a disabled
  verdict's result never taken. The envelope's own `verdict` record is not read; its content is in the levels' reasons
  and `margin_mm`.
- **Faithfulness to dental-seg:** `frame`, `long_axis_crown`, `zenith` null with `requires_landmarks`; `landmarks: []`
  with no reason in its code (`document.py:230-251`) and example; each landmark by its schema's family (the document is
  schema-checked at intake, `adapters.py:274`); the tooth's flags appended to each.
- **Gates:** a pair with a withheld number held back and counted, values apart from findings without one (germ phantom:
  B-1 held 30; B-2 held 10, not given 10; B-3 held 13, not given 7; B-4 not given 6); every source `needs_declarations`;
  B-3's `not_in_v1`; a lens's failure isolated by `view`. Today the draft list is `none_approved`.
- **Contract and schema:** every quantity of the four fixtures named by the contract, every row made (generic test);
  case schema 0.10.0 (lens enum, structure names), `EARLIER_SCHEMAS` with 0.9; the glossary's five new words in both
  languages; the page needs nothing new (`findingText` writes a pair `fdi=a-b`, codes as codes).
- **Breakage list:** 380 entries (346 + 34), every find text occurs exactly once. By reading each named test: all
  lens 3 entries are caught but the two of R5C-02; "schema: a finding of a mini-screw site refused" is caught by the
  generic fixture test (the blocked fixture yields a `{"kind": "structure", "name": "tad_sites"}` finding, checked);
  "lens spec: the transverse table without the declarations" by the declarations test (the stage-only case's upper
  transverse values would show in B-4).
- **Privacy:** no patient date, card number, raw file name or identifier in the new code, tests or documents (only
  document dates, as in the existing documents).

---

## Commands run and their outputs

```
$ git -C /home/claude/dental_os log --oneline -3 && git status --short && git diff --stat
33e7646 viewer: lens 2 - the aligner lens on the page, one lens asked for at a time
…  18 files changed, 619 insertions(+), 95 deletions(-)   (+ 2 untracked: brackets.md, brackets.yaml)

$ cd packages/dental-case && PYTHONDONTWRITEBYTECODE=1 DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache \
    ../../.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/review5c_pt
62 passed in 17.88s

$ … -m pytest tests/test_lenses.py -k "bracket or every_lens or every_word" -q -p no:cacheprovider --basetemp=/tmp/review5c_pt
5 passed, 49 deselected in 5.61s
```

(the phantom cache checked first: `made_by.json` of fused, germ, fov = `_orchestrator_sha256()` =
`42b73b17…3d83`, so the fixtures copy it and never rebuild it.)

Lens 3 on the full synthetic case (`synthetic.make_case(…, MODALITIES)`, `lenses.view(doc, "brackets")`):
```
B-1 partly_seen 137 0  module_cannot scan-lower [frame=requires_landmarks, landmarks=empty_list, long_axis_crown=…, zenith=…]
B-2 partly_seen 66 23  module_cannot cbct [min_root_distance_mm=below_resolution, …=param_pending:resolution_limit_mm, verdict=disabled]
B-3 partly_seen 70 21  module_cannot cbct [inter_radicular_mm.2=below_resolution, …] ; not_in_v1 [tad_sites_outside_alveolar_process]
B-4 partly_seen 306 126 module_cannot cbct [bone=dependency:tip_to_occlusal_plane_mm, …, envelope.buccal.cervical=param_pending:envelope_margin_mm, …]
{'rules': 'none_approved', 'approved_shown': 0, 'items': []}
```
Germ phantom (copy of `/tmp/p5cache/germ/case`, `manifest.refresh`, schema 0.10.0; withheld [41, 42, 43, 44, 45, 47]):
```
B-1 module_blocked cbct-g numbering_withheld=41…47 held 30
B-2 module_blocked … held 10 not_given 10 ; B-3 … held 13 not_given 7 ; B-4 … held_not_given 6, module_cannot [bone=dependency:crest, transverse.lower=not_given]
```
FOV phantom (copy of `/tmp/p5cache/fov/case`, refreshed) - R5C-03:
```
B-2 partly_seen 16 8   module_cannot cbct-f [min_root_distance_mm=below_resolution, …, verdict=disabled]
B-3 partly_seen 21 7   module_cannot cbct-f [inter_radicular_mm.*…] ; not_in_v1
B-4 not_assessed 0 0   module_cannot cbct-f [bone=dependency:crest, transverse.lower=not_given, transverse.upper=not_given]
dental-ct:1 teeth [31, 32, 33, 37, 38, 41, 42, 43, 44, 45, 47] missing_not_assessed {'upper': ['missing_upper=out_of_fov']}
O-16 missing_not_assessed [{'result_id': 'dental-ct:1', 'jaw': 'upper', 'codes': ['missing_upper=out_of_fov']}]
```
Old against new (`git archive HEAD packages/dental-case/src packages/dental-case/tests/data` into `/tmp`, the same
script run with `PYTHONPATH` on each):
```
interdental findings + every earlier dental-ct finding, 4 fixtures: IDENTICAL
lens 1 + lens 2 views (findings by content): full IDENTICAL, germ IDENTICAL, fused IDENTICAL
```
Enabled verdicts in memory (R5C-01): `patched 23` → `approved 44 44`,
`Counter({('proximity', 'none'): 23, ('suitability', 'suitable'): 21})`.

Breakage list (the script's data part executed in memory, nothing applied to the tree): `380` entries, `not exactly
once: []`. Breakage simulation on a copy of `src/dentalcase` (tests/data linked), `tests/test_findings.py` run with
`PYTHONPATH` on the copy (R5C-02):
```
CONTROL -> 62 passed
findings: an envelope level dental-ct gives taken without its reasons -> NOT CAUGHT | 62 passed in 20.45s
findings: a level's own reasons not read -> NOT CAUGHT | 62 passed in 17.99s
```
(a first control with the copy laid out wrongly failed on `/tmp/tests/data/…` - proof the copy was the one imported;
fixed before the runs above.) Two more simulations ("schema: a finding of a mini-screw site refused…", "lens spec: the
transverse table without the declarations") were refused by the permission system and reasoned instead (above).

In memory (R5C-04): `not_assessed` = pairs, structures, structures.tad_sites added →
`root_proximity:min_root_distance_mm values still given: 20`, `tad_sites:inter_radicular_mm:4 … 17`,
`interdental:contact_gap_mm … 5`, `airway:volume_cm3 … 0`, `eruption:tip_below_plane_mm … 0`.
(R5C-05): `dict gap -> [('interdental:contact_gap_mm:value', None)]`, `problems: ['799: quantity
interdental:contact_gap_mm:value not in the contract']`; `null table -> [('tad_sites:inter_radicular_mm', None)]`,
`problems: ['960: quantity tad_sites:inter_radicular_mm not in the contract']`.
(R5C-06): `research [37, 38] {'2': 1.2, '4': None, '6': 2.2, '8': 4.7} {'inter_radicular_mm.4': ['below_resolution', …]}`.
(R5C-08): `small_field 41 ('3.0', '6.0')`, `Counter({('3.0', '6.0', '9.0'): 11, ('3.0', '6.0'): 1})`.
(R5C-09): `True ['landmark=L1', 'name=null', 'provenance=estimated', 'confidence=null'] {'unit': {'reason': 'not_applicable'}}`.
Blocked fixture: `({'kind': 'structure', 'name': 'tad_sites'}, 'tad_sites', ['tad_sites=orientation_unconfirmed'])` among
its findings.

**Not run:** the package's and the repository's full suites, the rest of `tests/test_lenses.py`, `tests/test_serve.py`,
`tests/test_build.py`, the browser tests (the lens 3 page test among them), the breakage script itself.
