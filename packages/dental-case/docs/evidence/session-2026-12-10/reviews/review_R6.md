# Review R6 — phase 5, lens 6: endodontics and restorative dentistry (`endodontics`)

Independent reviewer; I did not write this work. Scope: the uncommitted working tree on top of 35bc1ca
(`git diff` and the untracked `docs/lenses/endodontics.md`, `src/dentalcase/lenses/endodontics.yaml` and
`tests/data/modules/dental-ct/pulp/`), with the framework parts it relies on, read against dental-ct's and dental-seg's
own code. Read-only: nothing under /home/claude/dental_os was changed; `git status` was the same at the end as at the
start. My scratch files were kept in /tmp/review6_work and /tmp/review6_pt, and I deleted both at the end. One slip:
I wrote a copy of the breakage script's diff to /tmp/p4scratch/review6_breakdiff.txt by mistake, and deleted it at
once, in the next command. Nothing else under /tmp/p4scratch was touched.

**Result: 13 findings. 0 critical, 3 major, 10 minor.** The definitions the platform attaches match dental-ct's code. The
pulp fixture is exactly what dental-ct's code computes on its own phantom (27 of 27 teeth recomputed). The earlier
lenses read the same findings as before. The problems are the following:

- two of the package's own tests now fail (R6-01);
- two refusal and research-only gates hold only for the module's well-formed output (R6-02, R6-03);
- one value is held without a reason (R6-04);
- the rest are gaps in wording, carried caveats and test evidence.

---

## Findings

### R6-01 (major): the package's own tests fail, because `test_adapters.py` cannot type the new fixtures
- **Where:** `packages/dental-case/tests/test_adapters.py:21-28` (`CT_KIND`, `_kind`) and `:37-42`
  (`test_every_fixture_is_accepted_by_its_adapter`). It meets the new
  `tests/data/modules/dental-ct/pulp/research_analysis.json` and `clinical_analysis.json`, listed in `fixtures.json`.
- **What:** the test runs once for every JSON fixture listed in `fixtures.json`. It finds a dental-ct file's kind by the
  file's base name (`CT_KIND = {"analysis.json": …, "planner.json": …, "fusion.json": …, "planner_scan_frame.json": …}`).
  The two new fixtures are named `research_analysis.json` and `clinical_analysis.json`, so `CT_KIND[name]` raises
  `KeyError`. `test_adapters.py` was not changed with lens 6.
- **Failure scenario:** `uv run pytest packages/dental-case/tests` gives two failures:
  `test_every_fixture_is_accepted_by_its_adapter[dental-ct/pulp/research_analysis.json]` and
  `[...clinical_analysis.json]`, both `KeyError` (command 11 below).
  - This breaks CLAUDE.md rule 8 (run the package's tests before committing) and the brief's section 13 («усі тести
    платформи … пройшли»).
  - Section 13 of phase5.md ("The self-check") and STATUS do not say whether the whole suite was run (brief 13: name
    first what failed or was not run).
- **Fix:** name the fixtures the way the other variants are named: `dental-ct/pulp/research/analysis.json` and
  `dental-ct/pulp/clinical/analysis.json`. `MORE_FIXTURES`, `pulp_case`, the `fixtures:` breakage entry and
  `fixtures.json` follow. Alternatively, map `*_analysis.json` in `_kind`. Then run the whole package suite before the
  commit and say so.

### R6-02 (major): a root filling's kind that dental-ct's code never writes is taken when it is not a string (intake and parser)
- **Where:**
  - `findings.py:452-456` (`_ct_endo`, the kind);
  - `findings.py:141-156` (`_value`: the contract's list is applied to strings only);
  - `findings.py:115-123` (`value_ok`, used by the stored document's parser).
- **The claim it breaks:** "a kind its code does not write … the platform's refusal". It is made in `docs/phase5.md:640-641`,
  in `docs/decisions.md:904` (Д-236), in PLT-LENS-08 / PLT-FIND-01, and in the docstring of
  `test_dental_cts_root_canal_filling_finding_is_read_as_it_writes_it`.
- **What:** `_value(v, listed_values)` checks the list only when `v` is a string. A truth value or a number is returned
  as itself.
  - `value_ok` accepts it too, so a stored case holding it passes the parser.
  - The same looseness lets the parser accept `pulp:detected = "yes"` (or `3`) and `tooth:apex = "yes"`, although the
    contract says `pulp:detected` is "a truth value, anything else the platform's refusal" (command 6).
- **Failure scenario:** a dental-ct analysis with `teeth.11.root_filling = {"kind": true}`.
  - `adapters.read` accepts it and `FD.problems == []` (command 16).
  - The finding is `root_filling` with value `True` and no null reason (command 5).
  - E-3 «Ендодонтично ліковані зуби» shows `fdi=11 root_filling true`, which reads as "treated: yes".
  - `{"kind": 1}` gives the value `1`.
  - Latent: dental-ct's code writes only "root canal filling suspected" and "dense material in the crown (restoration)".
    The documented refusal does not hold all the same.
- **Fix:**
  - When `listed_values` is given, take a value only as a string among the listed values, in both `_value` and
    `value_ok`. Any other value is the platform's refusal (`value_not_taken`).
  - Let the parser take `pulp:detected` and the given-or-not points (`tooth:apex`, `tooth:axis`, `tooth:crown_tip`) as
    truth values only.
  - Add a test and a breakage entry for each.

### R6-03 (major): dental-ct's experimental signs are gated by its file-level marks, never by the result's mode
- **Where:** `findings.py:485-493` (`pulp:detected`) and `:494-509` (`periapical:relative_drop`).
- **The claim it breaks:** that these signs "come only from a result in research mode". It is made in
  `docs/lenses/endodontics.md:13-15` and its E-5 and E-7 rows, in `lenses/endodontics.yaml:7-9`, in PLT-H05
  (`hazards.csv:6`), in PLT-LENS-08 and in Д-236. The brief's section 6 says: «Ознаки біля верхівки кореня в
  dental-ct — лише режим research».
- **What:** the platform takes `pulp.detected` and `periapical.relative_drop` whenever the file lacks the top-level
  `not_assessed.pulp_visibility` and `not_assessed.periapical_lucency`. It never checks the result's mode, which the
  adapter already reads and cross-checks with `provenance.mode` (`adapters.py:417-425`).
- **Failure scenario:** a dental-ct analysis whose `mode` and `provenance.mode` are "clinical", whose top-level
  `not_assessed` is missing, with `teeth.11.pulp.detected = false` and `teeth.12.periapical = {"relative_drop": 0.55}`.
  The file could be an earlier dental-ct output; its old `experimental` option now raises "removed".
  - The adapter accepts it, with mode `clinical`.
  - The findings are `pulp:detected = False` and `periapical:relative_drop = 0.55`, each with `sign=experimental`
    (command 4).
  - E-5 and E-7 then show experimental signs from a clinical-mode result.
- **Fix:**
  - Take `detected` and `relative_drop` only from a result whose mode is `research`, using `doc["mode"]` as the adapter
    has checked it.
  - A clinical file that holds them is the platform's refusal (`value_not_taken`, `mode=clinical`), whatever its marks.
  - Add a test and a breakage entry.

### R6-04 (minor): a given sign near the apex is held with a borrowed plane, though it does not rest on the plane
- **Where:**
  - `lenses/__init__.py:216-225` (`FRAME_FREE` and its comment) and `:653-666`;
  - Д-236 ("the sign near the apex (whether a tooth is looked at rests on its crown tip against the plane) wait[s]");
  - `endodontics.md` E-7, "Not assessed when".
- **What:** dental-ct's pipeline (`pipeline.py:202`) decides whether to look at a tooth by its crown tip against the
  jaw's plane: `(tip_to_occlusal_plane_mm or 0) > -below_plane_skip_mm`.
  - Once it looks, `periapical_lucency` computes the relative drop at the apex from the grey image and the labels alone.
    It takes no plane and no axis (`findings.py:172-206`).
  - So the stated reason covers which teeth have an entry, not a value given.
  - Holding a given relative drop is a hold without reason, by the task's own rule "wrongly out of FRAME_FREE".
  - The no-entry findings do depend on the plane, but they are said neutrally ("no sign, or not looked at").
- **Failure scenario:** a research-mode CBCT, the lower jaw's plane borrowed (`frame_borrowed`), mandible state
  `unknown`, and dental-ct finds a darker zone at 33 (`relative_drop` 0.6).
  - E-7 says «стан нижньої щелепи — не звичне змикання», `frame_borrowed=lower`, held 1, plus 12 no-entries held
    (commands 15 and 17).
  - The experimental sign is hidden for a reason that does not apply to it.
- **Fix:** either
  - show a given relative drop with `frame_borrowed=<jaw>`, and hold only the no-entry findings of such a jaw, or none;
    or
  - record a decision that the sign waits as a whole and why (for example, the set of teeth looked at is selected by
    the borrowed plane), and reword FRAME_FREE's comment and Д-236 to match.

### R6-05 (minor): "each root's length" and "the apices of the roots", when dental-ct gives one length per tooth, from the mean of its apices
- **Where:**
  - `docs/phase5.md:646-647` ("E-6 each root's length"), `docs/decisions.md:903` (Д-235), `requirements.csv:46`
    (PLT-LENS-08: "each root's length to the CEJ");
  - `findings.py:289` (`basis=apex_to_cej_along_the_axis`);
  - `endodontics.md:27` (E-6).
- **What:** dental-ct's `root_length_mm` is the CEJ's height along the axis above the mean of the tooth's apices
  (`teeth.py:87`, `:313`). It is one number per tooth, and for a multi-rooted tooth it is no single root's length.
  - dental-ct also writes each root's apex (`teeth.<fdi>.apices`). The lens does not read it: E-6 says only whether the
    mean apex is given.
  - The code the page shows, `basis=apex_to_cej_along_the_axis`, does not say "mean", while the root filling's own code
    says `negative_past_the_mean_apex`.
  - The planner file's `tooth:apex` already carries `apices=<n>`; the analysis's does not.
- **Failure scenario:** a three-rooted 16 with a root length of 12.4 mm.
  - E-6 «Довжини й верхівки коренів» shows `fdi=16 tooth:root_length_mm 12.4 mm basis=apex_to_cej_along_the_axis`.
  - With the docs' "each root's length", this reads as the length of one root (for example, the palatal one).
- **Fix:**
  - In the docs, say "each tooth's root length from the mean of its apices".
  - On the record, add a code saying the apex is the mean of n apices for a multi-rooted tooth, for example
    `apices=<n>` as the planner file carries.
  - Say whether each root's apex is given (never its coordinates), or record why not.

### R6-06 (minor): dental-ct's own limit of its root-filling rule is not carried: a post is not told apart from a filling
- **Where:** `endodontics.md:24` (E-3), the glossary's `lens_q_endodontically_treated` meaning, and the `root_filling`
  row of `findings.yaml`.
- **Sources (dental-ct's own):**
  - `configs/thresholds.yaml` `root_filling_rule.note`: "A post is not told apart from a filling";
  - `docs/ct-analysis/phase2-requirements.csv` R-END-01: «Штифт від пломбування не відрізняється, і так і написано»;
  - `coverage-map.csv` S13;
  - `analysis/findings.py:106`: "(root-canal filling / post)".
- **What:** E-3 shows "root canal filling suspected" with its extent and its end against the apex. dental-ct documents
  that this dense material may be a post. Its R-END-01 says this must be written, but its outputs do not write it (no
  "штифт" anywhere in its code). The lens repeats none of it, so a post's length and end are read as a filling's.
- **Failure scenario:** a tooth with a metal post and a short apical filling.
  - E-3 shows `root_filling root canal filling suspected`, `root_filling:extent_mm 9.0` and
    `root_filling:closest_to_apex_mm 3.5`.
  - These read as the obturation's extent and its distance short of the apex.
- **Fix:**
  - Say it in E-3 of the specification and in the glossary meaning, with its source.
  - Add to ЗК-40 a request that dental-ct write it in its output, as its R-END-01 requires.

### R6-07 (minor): dental-ct's coronal restoration ("dense material in the crown (restoration)") is shown under E-3 and not under E-2
- **Where:** `lenses/endodontics.yaml:23` (E-2's dental-ct patterns) and `:30` (E-3); `endodontics.md` E-2 and E-3.
- **What:** dental-ct's own coverage map (S10) says that in v0 dense material in the crown is its "restoration" mark (for
  fillings, inlays and posts; `findings.root_filling`).
  - The lens reads that kind only in E-3 «Ендодонтично ліковані зуби».
  - E-2 «Реставрації» lists only dental-ct's crowns, bridges and implants.
  - So the one per-tooth coronal-restoration finding dental-ct gives sits outside the restorations question and inside
    the endodontic one.
- **Failure scenario:** tooth 26 with a large amalgam filling.
  - E-2 shows nothing of 26 from the CBCT.
  - E-3 lists `fdi=26 root_filling dense material in the crown (restoration)` under «Ендодонтично ліковані зуби».
  - 26 is then counted among the treated teeth, or its restoration is missed when E-2 is read.
- **Fix:**
  - Read `root_filling` (its kind alone) in E-2 too; the contract's column test will then name E-2 on the row.
  - Alternatively, say in E-2 where dental-ct's coronal dense material is shown, and word E-3's glossary meaning so the
    crown kind is not read as an endodontic finding.

### R6-08 (minor): dental-ct says a canal end past the mean apex is `below_resolution`; the docs and ЗК-40 do not mention it
- **Where:**
  - dental-ct `analysis/findings.py:168` and `status.py:38-39, 105-109`. `res.below(v)` is `v < limit_mm`, so negative
    values count as below.
  - The platform's E-5 at `findings.py:478-484`.
  - `endodontics.md:26` and `phase5.md:624-625` ("the pulp's most apical point above the apex … or not assessed below
    the resolution").
- **What:** for a root filling, dental-ct writes a negative height past the mean apex with `beyond_mean_apex`. For the
  pulp it does not. A canal end below the mean apex gets `not_assessed: below_resolution`. This is likely for a
  multi-rooted tooth whose roots differ in length; the phantom's roots are alike, so all its ends are positive
  (command 10).
  - The platform says `canal_end_to_apex_mm=below_resolution`.
  - That reads as "within the resolution of the apex", not "past the mean apex".
- **Failure scenario:** a molar whose palatal canal reaches 0.6 mm past the mean apex.
  - dental-ct's `distance(..., -0.6, ...)` writes `None` with `below_resolution` (command 14).
  - E-5 shows «модуль значення не дав» with `canal_end_to_apex_mm=below_resolution`.
- **Fix:** in the specification and the contract row, say that `below_resolution` also stands for a canal end past the
  mean apex. Add to ЗК-40 a request to write a signed end with `beyond_mean_apex`, as for the root filling.

### R6-09 (minor): in clinical mode, an entry that is no sign near the apex is said as the platform's refusal, not with the file's own reason
- **Where:** `findings.py:499-501`; compare `:450`, `:476` and `:493`.
- **What:** for `root_filling`, `pulp` and `pulp:detected`, a value that is not an entry is refused only when the module
  gives no reason of its own (`… and not na`).
  - For `periapical`, the refusal is applied whatever `na` holds.
  - So in clinical mode, the file's own `research_only` is said beside `value_not_taken`, and the lens files it under
    «значення модуля платформа не взяла», as if dental-ct gave a value in clinical mode.
  - The test of the pulp states the opposite rule: "clinical: the file's own reason wins".
- **Failure scenario:** a clinical file (command 19).
  - With `teeth.11.periapical = "dark"`, the null reason is `value_not_taken`, with codes
    `[periapical_lucency=research_only, value_not_taken]`.
  - With `teeth.12.pulp.detected = "yes"`, the null reason is `not_provided_by_module`, with codes
    `[pulp_visibility=research_only]`.
  - Latent: dental-ct writes no such entry.
- **Fix:** refuse only `if not na`, as for the others, and add a clinical-mode test.

### R6-10 (minor): Д-237 (c) says the definitions are held by tests to dental-ct's output; the tests hold copied values and literal codes
- **Where:** `docs/decisions.md:905` (Д-237 (c)) and `docs/phase5.md:655-656`; `tests/test_findings.py:2075-2133`
  and `:2211-2219`.
- **What:** the pulp test compares the platform's value with the same file's value, and the `basis=` code with a literal.
  `test_each_endodontic_value_of_dental_ct_carries_what_it_is` checks the dictionary's shape.
  - A wrong definition written the same way in `CT_ENDO_MEANING` and in the test (for example "most coronal point")
    passes every test.
  - Lens 5 held its crown tip's sign to dental-ct's own frames (Д-233). Nothing comparable holds lens 6's definitions.
  - The definitions are right: I recomputed the fixture's 27 pulp entries with dental-ct's own `pulp_info` on its
    phantom with the pulp labelled, and all are equal (command 9). No test does this.
- **Fix:** one of these:
  - a repository test (like `tests/test_case_contracts.py`, which may import the modules) that makes the phantom and
    holds the fixture's volume and canal end to `pulp_info`, as command 9 does;
  - checks of relations the file allows (a volume that is a whole number of voxels within rounding; a canal end below
    the tooth's `length_mm`);
  - rewording Д-237 (c).

### R6-11 (minor): gaps in the evidence of the tests named for lens 6
- **Where:** `apps/patient-viewer/tests/test_in_browser.py:1259`; PLT-H05 (`hazards.csv:6`, "… test_in_browser");
  `tests/test_lenses.py:2555-2593`, `:2633-2678` and `:2437-2443`; `tests/test_findings.py:2183`.
- **What:**
  - (a) No page test shows a pulp value, whether the pulp was found, a root filling or a sign near the apex with
    `sign=experimental`. The demo's CBCT is a v1 research map with none of these, so the page test holds only the
    `no_entry` codes, the crowns, the root lengths and the apices. Yet H05's lens 6 clause cites test_in_browser.
  - (b) No lens-level test shows a given sign near the apex. E-7 is only ever seen as no-entries, or held. A breakage
    that drops only given E-7 values would pass every lens test.
  - (c) The borrowed-plane lens test plants `frame_borrowed=lower` only on `tooth:*` findings. That is not how `_ct`
    writes it: `_ct` puts it on every finding of the tooth, the pulp's included. Д-234 (a) asked for marks planted as the
    platform writes them. The real path behaves as claimed when the file is written as dental-ct writes it
    (command 17).
  - (d) In `test_dental_cts_apex_is_said…`, the clause `not [c … if "[" in c]` is vacuous after
    `source_status == []`.
  - (e) The crowned-tooth test's new E-6 check asserts only that 16's root length is absent from E-6. It does not
    assert that it is held and counted.
- **Fix:**
  - A page test on a case made from the pulp fixture in research mode, with one sign planted.
  - A lens test where a sign is shown.
  - Plant the borrowed flag through extraction, as command 17 does.
  - Drop the vacuous clause.
  - Assert E-6's `held_not_given`.

### R6-12 (minor): wording of the documents
- **PLT-LENS-08** (`requirements.csv:46`) says "and - but the pulp, its segmentation's own - with a plane borrowed …".
  The apex, the roots counted, the restorations and the inventory are in `FRAME_FREE` too, so all of them are shown with
  a borrowed plane.
- **phase5.md:636-640** says "each with its definition as codes". `root_filling` (the kind), `pulp` (no entry) and
  `tooth:apex` carry none.
- **endodontics.md:28** (E-7) lists the reasons for no entry as "no sign found, or the tooth not looked at - a tip below
  the occlusal plane, or a canal or sinus too near". dental-ct's code also gives none in three more cases:
  - too few voxels in the zone or the bone shell;
  - bone too close to soft tissue in grey (`min_bone_soft_grey`);
  - an apex whose box is empty.
  Д-238 (c) names the voxels; the specification does not.
- **endodontics.md:25** (E-4) says "no module gives a visible defect of a crown". That is true of the code. dental-seg's
  longitudinal schema 2.0 does define `wear_maps`, which its scan document writes as `longitudinal: null` with
  `no_previous_visit`. It is worth naming, so the user knows where tooth wear would come from.
- **Fix:** reword as above.

### R6-13 (minor): a tooth-level mark on the root filling is said twice on its measures
- **Where:** `findings.py:452` and `:462-466`. `lim`, from the way to `kind`, and `lim_q`, from the way to the measure,
  both include the tooth's `limited["root_filling"]`.
- **Failure scenario:** with `teeth.11.limited.root_filling = ["metal_nearby"]`, the status of `root_filling:extent_mm`
  is `["limited.root_filling=metal_nearby", "limited.root_filling=metal_nearby", "basis=…"]` (command 18). dental-ct
  writes no such mark today.
- **Fix:** remove the duplicates (`list(dict.fromkeys(...))`), or take `lim_q` without the marks above `root_filling`.

---

## Checked and found sound

**dental-ct as the platform reads it.** I read dental-ct's `analysis/findings.py` (`root_filling`, `pulp_info`,
`periapical_lucency`, `collect_flags`), `pipeline.py`, `status.py` (`distance`, `set_na`, `set_limited`), `teeth.py`
(`raw_geometry`, `measure_tooth`, `FROM_FRAME`), `context.py` (`pulp_mm3`, `has_pulp_labels`, `grey`) and `labels.py`.
- `pipeline.py` writes these entries per tooth, writes `pulp` only when the map has pulp labels, looks for the sign near
  the apex only in research mode and only below its tip filter, marks the whole file in clinical mode, and marks the
  blocked result too.
- Every key, kind, reason, mark, unit and flag the platform reads is one dental-ct writes:
  - the two kinds, `beyond_mean_apex` and `limited.kind=cej_not_found`;
  - the reasons `below_resolution`, `param_pending:resolution_limit_mm` and `research_only`;
  - `label_schema`;
  - the flags: `root_filling` is a note, `no_pulp` and `periapical_lucency` are experimental, and none is a verdict.
- The six definitions in `CT_ENDO_MEANING` are what the code computes:
  - extent = the peak-to-peak height of the dense core below the crown/root split;
  - end = the minimum height above the mean apex, signed;
  - volume = the pulp label's voxels;
  - canal end = the minimum pulp height above the mean apex;
  - relative drop = (shell median − zone mean) / (shell median − soft tissue).
- The contract lists exactly the two kinds dental-ct's code writes, and dental-seg's 13 restoration values equal its
  schema's enum.
- The parameters the specification calls pending are pending: `root_filling_rule`, `pulp_min_mm3`, `periapical_rule`
  and `below_plane_skip_mm`.
- The grey values are never read (`_grey` is dropped by dental-ct's `_jsonable`), nor is a crown's dense-material volume,
  nor a point's coordinates.

**The borrowed plane.**
- The pulp is the segmentation's alone. `pulp_info` uses the pulp labels, the apex and the axis. Those come from
  `raw_geometry` ("needs no reference frame": the axis is oriented by a fixed LPS guess per jaw), never from the CEJ or
  the jaw's frame. So `FRAME_FREE` is right for it.
- A root filling's crown/root split at `_cej_t` rests on the plane by dental-ct's own account: `FROM_FRAME` lists the
  CEJ, which it marks `dependency:frame_<jaw>`, and its crest fallback is found in sectors laid out along the plane.
  With no plane at all, the split is a fraction of the length and nothing is flagged.
- On a file written the way dental-ct writes a borrowed plane (command 17):
  - the lower pulp values are shown;
  - the root filling on 37 (three values) and the sign on 33 are held;
  - E-6's lower root lengths (13) are held;
  - the apex and the roots counted are shown.

**The earlier lenses.**
- I extracted findings with HEAD's code and with the working tree's from all committed fixtures. Once lens 6's
  quantities are removed, they are identical in values, marks, codes and order (command 7).
- No earlier pattern matches a lens 6 quantity: A-3's `tooth:apex` belongs to the planner kind.
- `_borrowed_jaws`, `_marked_numbers`, `_restored_teeth` and `_unnumbered_quadrants` see no new tooth.
- Only finding ids shift, and no decision refers to them.
- The earlier tests changed with lens 6 only by adding the endodontic lens (they are stricter); none was loosened.

**The fixtures.**
- Their sha256 equal `fixtures.json`.
- Mode, `label_schema` and the file-level marks are as `dentalct analyze` writes them in each mode.
- dental-ct's own `pulp_info`, run on its phantom with the pulp labelled, reproduces all 27 teeth exactly (command 9).
- The record is written with `cmd_phantom`'s own three lines. The phantom uses `PhantomConfig`'s default spacing of
  0.5 mm, as `ct_small_field` does; the command's default is 0.4 mm.
- No module's code changed: git lists changes only under dental-case and `apps/patient-viewer/tests`.

**The lens.**
- E-1 is O-16's own function and gives the same rows.
- Every CBCT and scan source has `needs_declarations` and `jaws`; E-4 has only `not_in_v1` sources.
- No verdict pattern, so the draft list says «немає затверджених правил», and there is no threshold of the lens's own.
- A tooth with no entry is said with its code under «модуль значення не дав», never as «not treated» or «no lesion».
- The not-in-v1 parts are said in the glossary's words in both languages.
- The contract's `lens` column matches the questions, including the E-1, E-2 and E-6 additions to earlier rows, and
  every lens word is in the glossary (command 13).

**The breakage entries.** I reasoned through the 64 new and 14 changed entries against the tests they name. Each would
be caught.
- "Inventory not in the endodontic lens" is caught by the lens failing on a question without `sources`, not by an
  inventory assertion.
- The fixtures entry is caught by the regenerated files' key comparison.
- There are no jaw entries for E-2 (CBCT), E-6 and E-7, but the jaw test asserts every question.

**Privacy.** The guard passes on every new and changed file (command 12). There is no date-like string in the
fixtures, and the clinician's note in the test holds no date or identifier.

**Already recorded, not counted as a finding.** In clinical mode, whether a tooth's pulp volume is given or
`research_only` still tells dental-ct's F07 sign (pulp found or not). That is dental-ct's own output, and it is asked
for in ЗК-40 (d).

---

## Commands run and their outputs

Python: `/home/claude/dental_os/.venv/bin/python`. Snippets ran with `-I` from /tmp/review6_work (since deleted).
pytest ran with `DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache` (read only), `-p no:cacheprovider --basetemp=/tmp/review6_pt
-o tmp_path_retention_policy=failed`. Everything ran under `nice`.

1. `git -C /home/claude/dental_os status --short; git log --oneline -3; git diff --stat`
   - 19 files modified; untracked: `endodontics.md`, `endodontics.yaml`, `tests/data/modules/dental-ct/pulp/`.
   - HEAD: 35bc1ca.
   - Nothing changed under `packages/dental-ct`, `dental-seg` or any other module.
2. `sha256sum tests/data/modules/dental-ct/pulp/*.json`
   ```
   16a4d72f…c5085c  clinical_analysis.json
   3fe7800e…86194b2 research_analysis.json
   ```
   Both equal `fixtures.json`.
3. Snippet: `FD.extract` on both pulp fixtures, summarised. Research mode:
   ```
   27 periapical:relative_drop None ('periapical=no_entry',) ; 6 canal_end given ; 21 canal_end None
   (below_resolution, param_pending:resolution_limit_mm) ; 27 pulp:detected given ; 27 pulp:volume_mm3 given ;
   27 root_filling None ('root_filling=no_entry',) ; 27 tooth:apex given ; problems: []
   ```
   Clinical mode is the same, except: `27 periapical None ('periapical_lucency=research_only',)` and
   `27 pulp:detected None ('pulp_visibility=research_only',)`.
4. Snippet (R6-03): the clinical pulp fixture without `not_assessed`, with `teeth.11.pulp.detected = False` and
   `teeth.12.periapical = {"relative_drop": 0.55}`, read with `adapters.read`:
   ```
   accepted: True None
   mode: clinical
   B pulp:detected 11 False ['sign=experimental'] None
   B periapical:relative_drop 12 0.55 ['basis=bone_shell_median_less_apex_zone_mean_over_bone_less_soft_tissue', 'sign=experimental'] None
   ```
5. Snippet (R6-02): root filling kinds `True`, `1` and `"Root canal filling suspected"`:
   ```
   A 11 True None
   A 12 1 None
   A 13 None {'reason': 'value_not_taken', 'codes': ['value_not_taken']}
   A problems: []
   A value_ok(True): True value_ok(1): True
   ```
6. Snippet (R6-02, the parser): `FD.value_ok`:
   ```
   pulp:detected 'yes' True / pulp:detected 3 True / tooth:apex 'yes' True / root_filling True True /
   root_filling 2.5 True / root_filling 'obturated' False / periapical:relative_drop True False
   ```
7. Snippet: HEAD's `findings.py`/`findings.yaml` (copied with `git show HEAD:…` to /tmp/review6_work/old) against the
   working tree's, on every committed JSON fixture. With lens 6's quantities removed (`root_filling*`, `pulp*`,
   `periapical*`, and the analysis's `tooth:apex`), every pair is `SAME`; no `DIFF` was printed.
8. `pytest tests/test_findings.py -k "endodontic or root_canal or pulp or apex"`: `6 passed, 85 deselected in 2.51s`.
   `pytest tests/test_lenses.py -k endodontic`: `5 passed, 93 deselected in 22.30s`.
9. Snippet (fixture provenance, R6-10): `make_phantom(PhantomConfig(pulp_labels=True))`, then `Case(...)`, then per
   tooth `teeth.raw_geometry` and `findings.pulp_info(case, …, research=True)`, compared with the fixture:
   ```
   phantom made in 5 s; spacing (0.5, 0.5, 0.5) size (240, 220, 192)
   16 fixture {'volume_mm3': 57.9, 'detected': True, 'canal_end_to_apex_mm': 1.4} | dental-ct now {same}
   … teeth differing: 0 of 27
   ```
10. Snippet: raw pulp heights above the mean apex on the phantom. The resolution limit is 1.0. Every height is positive,
    from 0.41 (37, 47) to 1.66 (14, 24); there are none past the mean apex.
11. `pytest tests/test_adapters.py -k "test_every_fixture_is_accepted_by_its_adapter and pulp"` (R6-01):
    ```
    >  return CT_KIND[name]   E  KeyError: 'clinical_analysis.json'
    FAILED tests/test_adapters.py::test_every_fixture_is_accepted_by_its_adapter[dental-ct/pulp/research_analysis.json]
    FAILED tests/test_adapters.py::test_every_fixture_is_accepted_by_its_adapter[dental-ct/pulp/clinical_analysis.json]
    2 failed, 103 deselected in 1.30s
    ```
    `pytest tests/test_adapters.py tests/test_page.py -k "pulp or fixture or glossary or words"` gave
    `2 failed, 26 passed, 83 deselected` (the same two). `pytest apps/patient-viewer/tests/test_page.py -k "glossary or
    words or term"` gave `3 passed, 8 deselected`.
12. `python -I scripts/guard_private_files.py <the 2 pulp fixtures, endodontics.md, endodontics.yaml, every file of git
    diff --name-only>`: `guard exit: 0`.
13. `pytest tests/test_lenses.py tests/test_findings.py -k "each_row_of_the_findings_contract or every_word_a_lens_shows
    or contract_names or every_row or made_by"`: `9 passed, 180 deselected in 4.89s`.
14. Snippet (R6-08): `dentalct.analysis.status.distance(out, "canal_end_to_apex_mm", -0.6, Resolution(1.0, …))`:
    ```
    None {'canal_end_to_apex_mm': None, 'not_assessed': {'canal_end_to_apex_mm': ['below_resolution', 'param_pending:resolution_limit_mm']}}
    ```
15. Snippet (R6-04). A case was made with `synthetic.make_case(("cbct",), ct="small_field")`, with the research pulp
    fixture in the small field's place. 33's `periapical:relative_drop` was set to 0.6 and `frame_borrowed=lower` was
    added on the lower teeth's `tooth:*` findings:
    ```
    mandible_state: unknown
    E-7 shows the value: False
    E-7 reasons: [('mandible_state_not_habitual', ['mandible_state=unknown', 'frame_borrowed=lower'], 1, 12), ('module_cannot', ['periapical=no_entry'], None, None)]
    ```
16. Snippet (R6-02): the research pulp fixture with `teeth.11.root_filling = {"kind": true}`, read with
    `adapters.read`: `accepted: True None`.
17. Snippet (R6-04, R6-11 (c): the borrowed plane as dental-ct writes it). In the research pulp fixture, every lower
    tooth got `frame_borrowed: true` and `limited.root_length_mm` / `limited.tip_to_occlusal_plane_mm` =
    `[dependency:frame_lower, param_pending:min_teeth_plane]`. 37 got a root filling, 33 a sign. The case was made with
    `synthetic.make_case`:
    ```
    pulp 37 status: ['frame_borrowed=lower', 'basis=its_pulp_labels_voxels']
    E-5 lower pulp volumes shown: [True, True, True]
    E-3 root filling 37 shown: False
    E-7 sign 33 shown: False
    E-3 [('mandible_state_not_habitual', ['mandible_state=unknown', 'frame_borrowed=lower'], 3, 12)]
    E-5 []
    E-6 [('mandible_state_not_habitual', ['mandible_state=unknown', 'frame_borrowed=lower'], 13, None)]
    E-7 [('mandible_state_not_habitual', ['mandible_state=unknown', 'frame_borrowed=lower'], 1, 12)]
    ```
18. Snippet (R6-13): `teeth.11.limited.root_filling = ["metal_nearby"]` plus a root filling:
    ```
    root_filling ['limited.root_filling=metal_nearby']
    root_filling:extent_mm ['limited.root_filling=metal_nearby', 'limited.root_filling=metal_nearby', 'basis=extent_of_its_dense_root_core_along_the_axis']
    ```
19. Snippet (R6-09): the clinical pulp fixture with `teeth.11.periapical = "dark"` and `teeth.12.pulp.detected = "yes"`:
    ```
    periapical:relative_drop 11 None {'reason': 'value_not_taken', 'codes': ['periapical_lucency=research_only', 'value_not_taken']}
    pulp:detected 12 None {'reason': 'not_provided_by_module', 'codes': ['pulp_visibility=research_only']}
    ```

**Not run:** the full test suites, the browser tests (including the lens 6 page test), the breakage script,
`tests/test_case_contracts.py::test_what_the_modules_write_now_is_accepted_as_before` (it regenerates every fixture),
and `make_module_fixtures.py`.

---

**Findings by severity: 0 critical, 3 major (R6-01, R6-02, R6-03), 10 minor (R6-04 … R6-13).**
