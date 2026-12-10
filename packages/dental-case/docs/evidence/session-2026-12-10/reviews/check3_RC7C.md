# Third check of lens 7's re-check fixes (RC7C) — oral surgery lens, Д-264…Д-267 (and Д-261 amended)

Checked on 2026-12-06, read-only, on the working tree of /home/claude/dental_os on top of 172c1db (23 files modified,
5 untracked: `docs/lenses/surgery.md`, `lenses/surgery.yaml`, `tests/data/modules/dental-ct/{third_molars,borrowed,no_plane}/`).
Read first: the repository's `CLAUDE.md`; the brief (sections 4, 5.5, 5.7, 6, 10; rules 4, 6, 7, 9); `docs/phase5.md`
sections 1-3, 8 and 14; decisions Д-256…Д-267. Read against dental-ct's own code: `analysis/structures.py`
(`_root_points`, `relation_to`, `relation_or_not_assessed`, `sinus_and_canal`, `eruption_status`, `implant_sites`,
`transverse`, `airway`), `analysis/teeth.py` (`measure_tooth`, `root_proximity`/`root_mask`), `analysis/pipeline.py`,
`analysis/frame.py`, `analysis/bone.py`, `analysis/findings.py` (`inventory`, `root_filling`), `analysis/status.py`,
`params.py`, `cli.py` (`cmd_confirm_orientation`), `synthetic.py`, `configs/thresholds.yaml`; dental-seg `document.py`.

## Verdicts

| Item | Verdict | Code / contract / docs | Held by a test that fails if undone | Breakage entries (section «the re-check of lens 7's fixes» and earlier ones brought) |
| --- | --- | --- | --- | --- |
| RC7-01 (the review's tests planted states dental-ct never writes) | **fixed** (for lens 7; its reach to the earlier lenses' tests is new finding RC7C-01) | `conftest.ct_borrowed_lower_plane`/`ct_no_plane` gone (no reference left anywhere); three analyses made by dental-ct's own commands (`make_module_fixtures.py` `CT_VARIANTS`, `ct_variants`) - I made them anew: `third_molars` and `borrowed` byte-identical, `no_plane` identical but for the random `uuid4` event id of the doctor's confirmation (dental-ct's `cmd_confirm_orientation`); the borrowing jaw holds 2 teeth, the no-plane result has an age of 29 years from a doctor and a confirmed orientation (without them dental-ct blocks it - checked); the assertion of a third molar absent in a borrowing jaw dropped (S-3 now asserts `missing_lower=dependency:teeth_lower`); Д-261 corrected, section 14, STATUS, PLT-H06, PLT-H15 no longer call the plants dental-ct's | `tests/test_case_contracts.py` `CT_STATES` + `state()` (teeth/borrowed/crest, eruption keys, planes, dentition basis, block) - not run by me (it regenerates every module's fixtures), reasoned and its three fixture breakages reproduced in part (see below); lens 7's tests in `test_findings.py`/`test_lenses.py` read the three fixtures | 3 fixture entries (REGEN): each changes the variant's state - verified for the one with 36 (the lower jaw then gets its own plane) and the one without the doctor (blocked); the third (38 impacted) changes 38's eruption keys |
| RC7-02 (a root's distance and a pair's proximity from the whole tooth, unsaid) | **fixed** (new minor findings RC7C-03, RC7C-05, RC7C-06 on test strength and other lenses' specs) | `findings.py:931-938` (`CT_WHOLE_TOOTH`, `_ct_no_crest`: dental-ct writes `crest` null both with no plane - `set_na` of `FROM_FRAME` - and with no crest found, and always writes the key), `:868-882` (sinus/canal: `min_root_distance_mm` and the relation verdict, never `apex_distance_mm`), `:1167, 1197-1203` (pairs: `min_root_distance_mm`, `at_height_above_apex_mm`, `proximity`, per tooth without a crest) - exactly the values dental-ct takes through `_root_points` and `root_mask`; no other value of dental-ct falls back to the whole tooth for want of a crest (tad sites, transverse widths, bone, interdental: no such fallback; a root filling's split is marked by dental-ct itself); contract rows `root_to_*`, `root_proximity*`; Д-265, section 14, `surgery.md` S-4/S-5, PLT-LENS-09, PLT-FIND-01, PLT-H06; request ЗК-41 recorded (STATUS) | `test_findings.py:533` (no_plane: 38's canal distance and relation, the pair 37-38's three values; none on research/borrowed/third_molars); `test_lenses.py:2882` (S-4, S-5 on no_plane) | 6 entries, each reasoned caught by `test_findings.py` for its own reason (the no-plane fixture is the only one with crest-less teeth, and the RC7-02 test is the first to read it) |
| RC7-03 (= R7-03's residue: a borrowing jaw has no transverse table; said without why and held as waiting) | **fixed** (new minor findings RC7C-03, RC7C-04) | `findings.py:941-960, 1253-1257` (`_ct_jaw_borrows` by the jaw's own teeth' `frame_borrowed`, `frame_borrowed=<jaw>` + `measured_in=its_jaws_own_plane_alone`); `lenses/__init__.py:234-237` `FRAME_FREE` + `transverse`, `transverse:*` - right: dental-ct's `transverse` takes `frames` (own planes) only, needs both first molars, its molar inclinations come from teeth measured in that jaw's own plane and its pipeline limits nothing of it for a borrowed plane, so no transverse value ever rests on a borrowed plane and a borrowing jaw's table never comes; contract rows of the three widths; Д-266, section 14, PLT-H06, PLT-H15 | `test_findings.py:563` (codes on `borrowed`, none on `third_molars`); `test_lenses.py:2971` (O-12: said under `module_cannot` with both codes from `unknown` and from habitual occlusion - would fail if held) | 2 new entries + the earlier «a jaw dental-ct leaves out of its transverse table not said» brought to the new text; each reasoned caught for its own reason |
| RC7-04 (the records of the breakage entries) | **fixed** (wording note in RC7C-06) | no count or result is claimed for lens 7's entries anywhere; Д-261/section 14/STATUS/PLT-H06/PLT-H15 corrected | records - no test | - |
| RC7-05 (an entry's name; the angle's sign test read a literal; two entries naming the document by an earlier schema) | **fixed** | entry renamed «a third molar's angle, class or depth it gives none for left out in silence» (`if quantity not in made:`); `tests/test_case_contracts.py:398` reads the sign from dental-ct's own `winter_class` with its `thresholds.yaml` limits (passes; fails if the platform's sign or dental-ct's classes turn); both vocab entries kept by decision (0.12 and 0.13, each an earlier schema) | the repository test (1 passed) | «repository: a third molar's angle said with its sign the other way…» (REPO_WINTER) reasoned caught |

Counts: 5 verdicts (RC7-03 is R7-03's residue) - 5 fixed, 0 partly fixed, 0 not fixed.

## New findings

### RC7C-01 — major — Д-264's facts reach the earlier lenses' tests, which still plant states dental-ct cannot write and call them its own

Files: `packages/dental-case/docs/decisions.md:947` (Д-264, «Д-255's rule, kept now»), `:926` (Д-255);
`packages/dental-case/docs/STATUS.md:256`; `packages/dental-case/tests/test_lenses.py:2119` (R5F-06), `:2272-2299`
(RC5F-03), `:2682-2689` (lens 6, borrowed), `:2757-2775` (lens 6, no plane); `packages/dental-case/tests/test_findings.py:2370-2381`.

What is wrong: the re-check's fix established, from dental-ct's code, that a jaw borrows its plane only with fewer than
`min_teeth_plane` (3) teeth, that such a jaw has no absences listed (`inventory_min_teeth_jaw` 4: `missing_<jaw>=dependency:teeth_<jaw>`),
and that a result with no plane at all has at most 2 teeth a jaw and is blocked (rule 3.6, orientation) unless a doctor
confirms its orientation and gives an age (I reproduced the block). It applied this to lens 7's tests alone. The earlier
lenses' tests still plant exactly the states it rejected: every lower tooth of the 27-tooth phantom flagged
`frame_borrowed` (RC5F-03; lens 6's E-3…E-7 test, whose docstring says «the lower jaw's plane borrowed as dental-ct writes
it»), three values of tooth 33 alone marked borrowed (R5F-06), and every plane value of every tooth of the full phantom
nulled as «a result with no plane at all … as dental-ct's teeth.py writes a tooth with no frame» (lens 6's no-plane tests;
Д-255: «planted on every tooth as its teeth.py writes»; STATUS: «the no-plane tests planted as dental-ct writes»).
RC5F-03's test also asserts (`test_lenses.py:2297-2299`) that P-1's absences 36 and 46 stand in the borrowing jaw - the
very kind of assertion Д-264 dropped from lens 7 as «no state it writes». So Д-264's «Д-255's rule, kept now» holds for
lens 7 alone, and the records above say what does not hold.

Failure scenario: input - a change that holds every inventory finding of a jaw whose plane dental-ct borrows; output -
RC5F-03's test fails on an absence no dental-ct analysis can contain, while the real borrowed state (P-1: no absence,
the jaw's missing teeth not assessed) is held by no P-1 test; and a reader of Д-255/STATUS takes lens 6's no-plane and
borrowed behaviours as tested on states dental-ct writes. (I checked one behaviour on the real state: E-7's codes on
`dental-ct/no_plane` - `periapical=no_entry`, `below_plane_skip_mm=not_applied`, the tooth's own reasons - are what the
planted test expects; the defect is the tests' basis and the records, not that output.)

Fix: rebase these tests on `dental-ct/borrowed` and `dental-ct/no_plane` (with any planted value said as planted, as
Д-264 does), drop the P-1 absence assertion for a borrowing jaw, and correct Д-255, STATUS:256 and the docstrings - or
narrow Д-264's «kept now» to lens 7 and record the earlier plants as plants.

### RC7C-02 — major (outside the RC7 fixes: lens 1's O-13; found while checking the reach of the borrowed-plane logic) — the airway's level is measured against the lower jaw's plane wherever the upper jaw has none, shown from any mandible state, its plane unsaid

Files: dental-ct `analysis/structures.py:552-554` (`fr = frames.get("upper") or frames.get("lower")`);
`packages/dental-case/src/dentalcase/findings.py:722-729`; `findings.yaml:83`; `lenses/__init__.py:662-678` (holds by
jaws and borrowed marks only; the airway names no jaw).

What is wrong: dental-ct measures `min_area_level_vs_occlusal_plane_mm` against the upper jaw's own plane, else the lower
jaw's (no upper teeth in view, or an upper jaw of at most 2 teeth). Against the lower jaw's plane, a skull structure's
level rests on where the mandible was in that CBCT (H15), and the same quantity silently changes its reference. The
platform reads it with `complete_in_fov` alone and shows it from any mandible state.

Failure scenario: `dental-ct/small_field` (upper jaw out of view: `frames.upper` null) in a case whose CBCT study's
mandible state is `unknown` → O-13 shows `airway:min_area_level_vs_occlusal_plane_mm -14.4 mm`
(`complete_in_fov=false` only), measured against the mandibular occlusal plane; the full phantom's -15.9 mm is against
the maxillary one. Nothing says which plane; nothing waits.

Fix: say the plane from the file's frames (upper's own, else lower's) beside the value, hold it as an occlusal value
outside habitual occlusion when it is the lower's; ask dental-ct to name the plane (a ЗК).

### RC7C-03 — minor — the tests of Д-265 and Д-266 do not tell apart what the code tells apart

Files: `findings.py:869` and `:1167` (per tooth), `:941-945` (per jaw); `tests/test_findings.py:533-574`;
`tests/test_lenses.py:2882, 2971`.

What is wrong: three breakages, each patched in-process into the imported module (no file changed), pass all 17 lens 7
tests of `test_findings.py`/`test_lenses.py` (`-k "whole_tooth or borrows or third_molar or surgery or borrowed_plane_holds"`):
(a) `_ct_jaw_borrows` true for every jaw when any jaw borrows; (b) `_ct_no_crest` true for every tooth when any tooth of
the file has no crest; (c) the sinus side dropped (`_ct_no_crest` false for upper teeth). The RC7-02 test reads the
canal alone, both teeth of its pair lack a crest, and no fixture holds a tooth with no crest found under a plane (only
`no_plane` has crest-less teeth); the RC7-03 test has no jaw left out for another reason beside a borrowing one.

Failure scenario: (c) on `dental-ct/no_plane`, 17's and 27's distances to the sinus (5.89 mm, from the whole tooth) shown
in S-4, I-2 and I-6 without `measured_from=the_whole_tooth_no_crest` - no test fails; (a) a CBCT whose lower jaw borrows
and whose upper jaw lacks 16: the upper's absent table said `frame_borrowed=upper`, `measured_in=its_jaws_own_plane_alone`
for a jaw with its own plane - no test fails; (b) one tooth with no crest found makes every root distance of the file read
«from the whole tooth» - no test fails.

Fix: assert 17's and 27's codes on `no_plane`; add a case with one tooth crest-less in a pair (planted and said so, or a
variant) and one with the other jaw left out for another reason (e.g. `borrowed` with 16 missing); add their breakage
entries.

### RC7C-04 — minor — with no plane at all, a jaw's transverse table is said `not_given` without dental-ct's why

File: `findings.py:1253-1257` (`_ct_jaw_own_plane_why` only for a borrowing jaw).

What is wrong: dental-ct writes no table for a jaw without a plane of its own; with no plane at all no tooth borrows, so
the platform says `transverse.<jaw>=not_given` alone - the same words as for a missing first molar - though the file says
why (`frames.<jaw>` null; each tooth's `dependency:occlusal_plane`), as the platform already says for a third molar not
listed. The RC7-03 residue «said without why» remains in this state (not held: correct).

Failure scenario: a no-plane result with 16, 26, 36, 46 alone (orientation confirmed, age given) → O-12 and B-4 say
`transverse.upper=not_given`, `transverse.lower=not_given` and nothing else. On `dental-ct/no_plane` the same output
(there the first molars are missing too).

Fix: add the jaw's teeth's own reason for a missing plane (or the frames' null) beside `not_given`.

### RC7C-05 — minor — the other lenses' specifications that show the changed findings were not brought to them

Files: `docs/lenses/brackets.md:20` (B-2: «the smallest distance between the two roots below their crest»);
`docs/phase5.md:372` (section 10: «roots below their crests»); `docs/lenses/orthodontics.md:30` (O-11: the depth and the
verdicts only).

What is wrong: B-2 (and I-2/I-6, which do not mention it) now show `measured_from_the_whole_tooth=<n>` /
`measured_from=the_whole_tooth_no_crest` (Д-265), but B-2's row and section 10 still state the distance is below the
crests. O-11 reads the third molar's angle and says a third molar listed without a depth or not listed (Д-258), which
lens 1's row - «brought to what was built» (section 8) - does not say.

Failure scenario: a reader of B-2's specification takes the no-plane pair 37-38's «possible contact» as the roots'; it is
the crowns' (the codes say so, the specification does not).

Fix: bring the B-2, I-2/I-6 and O-11 rows and section 10 to Д-258 and Д-265.

### RC7C-06 — minor — records

- `decisions.md:948` (Д-265): «On … `dental-ct/no_plane`: 38's distance to the canal (S-4) and the pair 37-38 (S-5)» - the
  platform also says 17's and 27's distances to the sinus and 37's to the canal from the whole tooth there (extract below;
  S-4's test asserts 37 and 38).
- `phase5.md:779-780` (section 14): «their counts and results in the state file, as run» - the state file holds no count
  or result of lens 7's breakage entries (by my count 88 to run against 172c1db: 58 with new names, 1 of them the
  rename, and 30 earlier ones brought to new texts); «Each fix of the code held by a test and a breakage entry» rests on
  entries not yet run (I reasoned each re-check entry caught; not run).
- `findings.yaml:69` (`eruption:winter_angle_deg`): a third molar the table does not list is said with dental-ct's
  borrowed flag too (`findings.py:1017-1018`); the row says it for a listed one only (also `surgery.md` S-3).

Fix: correct the wording.

## Checked and found sound

- `_ct_no_crest` against `teeth.py`: `crest` is always written for a measured tooth - null with no plane (`set_na` of
  `FROM_FRAME`) or with no crest found, a dict otherwise (a borrowed plane included, then limited) -, and `_crest_t`
  none is exactly when `_root_points` and `root_mask` take the whole tooth; a crest-key-absent tooth is no state dental-ct
  writes. Codes land on `min_root_distance_mm` (status, and why when null) and the relation verdict, on the pair's
  distance, height and verdict; never on `apex_distance_mm`; the eruption table's `canal` record is the same function's
  as `sinus_canal`'s (only the unread `closest_point` differs) and is read once.
- No whole-tooth, borrowed-plane or `FRAME_FREE` code triggers or releases a hold wrongly: `measured_from…` matches no
  `RESTS_ON` prefix and no `BORROWED_FRAME`; `_borrowed_jaws` reads source codes only; a whole-tooth distance in a
  borrowing jaw is held (whether a crest was found depends on the borrowed frame's sectors), with no plane at all it stands.
  `FRAME_FREE`'s third-molar and transverse entries release only absences that would never come and values never
  computed with a borrowed plane (O-11, O-12, B-4, S-3; S-4/S-5's below-crest values still wait - held by the test).
- `_ct_eruption` against `eruption_status`: listing rule, the angle only with the second molar and the jaw's own frame,
  the pipeline's borrowed limits, the not-listed loop with the tooth's own reasons, the refusal of a non-entry; the angle's
  definition recomputed from the files' axes, crown centres and plane (test) and its sign from `winter_class` (test).
- The three fixtures: made anew by `ct_variants` into /tmp (`made_out[0]` redirected): byte-identical but for the
  confirmation's random event id; sha256 and how/variant as recorded in `fixtures.json`; no date or year string; the
  privacy guard passes on the five untracked files; nothing edited by hand. Д-264's account of each variant, of the block
  without a doctor and of `missing_lower=dependency:teeth_lower` is what dental-ct writes.
- `tests/test_case_contracts.py` `CT_STATES`/`state()` hold what Д-264 says; the winter-class test reads dental-ct's
  classes. Lens 7's tests hold what their docstrings claim (beyond the gaps of RC7C-03); the `mandible_state_not_habitual`
  check in `test_lenses.py:3024` is vacuous (held reasons list no ids) but the `module_cannot` assertion before it is not.
- Breakage script: all 820 entries found exactly once, no duplicate name, every Python breakage still compiles; versus
  172c1db 58 new names (one the rename of «a third molar's class it gives none for…»), 1 old name gone, 30 earlier entries
  brought to the new texts (FRAME_FREE, `_ct_pairs`, `_ct_sinus_canal`, `_ct_eruption`, transverse, schema enums, build,
  vocab, the page) - same breakages. The 13 entries of the re-check's section each reasoned caught by the tests it names
  for its own reason.
- Д-261, Д-264 (but «kept now»: RC7C-01), Д-265 (but its example list: RC7C-06), Д-266, Д-267; section 14 (but the counts
  pointer); `surgery.md`; PLT-LENS-09; PLT-FIND-01; PLT-H06 and PLT-H15 (lens 7's parts); STATUS's lens 7 paragraph and
  ЗК-41; the contract rows of the transverse table, root proximity, `root_to_*` and the eruption table (but RC7C-06's
  omission): true of the code. No change under `packages/dental-ct` (brief rule 7); no threshold of the platform's own.

## Commands run (outputs abridged; every Python run with `PYTHONDONTWRITEBYTECODE=1 … python -B`)

```
$ git -C /home/claude/dental_os status --short | wc -l ; git log --oneline -1
28   (23 M, 5 ??)          172c1db case: record lens 6's breakage run - 114 of 114 caught

$ .venv/bin/python -B /tmp/check7c_tools/regen.py      # make_module_fixtures.ct_variants(made, /tmp/check7c_fx/work), made_out -> /tmp/check7c_fx/out
done in 98 s: ['dental-ct/third_molars/analysis.json', 'dental-ct/borrowed/analysis.json', 'dental-ct/no_plane/analysis.json']
$ .venv/bin/python -I -B /tmp/check7c_tools/compare.py
third_molars bytes equal: True | committed sha matches fixtures.json: True | how/variant as recorded: True   differences: 0
borrowed bytes equal: True | committed sha matches fixtures.json: True | how/variant as recorded: True       differences: 0
no_plane bytes equal: False | committed sha matches fixtures.json: True | how/variant as recorded: True      differences: 1
    /qa/orientation/confirmed_by/event '5f5cf133eab64cb1ae807c5486dedac5' != 'a45d00b8eceb4d849068e72f3cf1d310'

$ .venv/bin/python -B /tmp/check7c_tools/nodoc.py      # the no_plane variant without the doctor
blocked: {'rule': '3.6', 'reasons': ['mixed_dentition', 'param_pending:min_teeth_plane', 'orientation_unconfirmed'], 'unsided': True}
$ .venv/bin/python -B /tmp/check7c_tools/variant36.py  # the breakage entry's borrowed variant with 36 kept
lower teeth: ['36', '37', '38'] lower plane: True borrowed flags: []

$ (fixture survey) crest null: no_plane ['17','27','37','38'] only; crest key absent: none; planes: borrowed upper only,
  no_plane none, small_field lower only, the others both
$ python3 scripts/guard_private_files.py <the 3 fixtures, surgery.md, surgery.yaml> ; echo $?
0

$ .venv/bin/python -I -B /tmp/check7c_tools/entries.py 2258 2300     # parses M by ast; counts each text in the tree
entries 820 not found once: [] duplicate names: []   (+ the 13 entries of the re-check's section and their tests)
$ (same parse of 172c1db's script) old 763 new 820 added 58 removed 1 changed text 30
removed: ["findings: a third molar's class it gives none for left out in silence"]

$ cd packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache python -B -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/check7c_pt -o tmp_path_retention_policy=failed -k "whole_tooth or borrows or third_molar"
6 passed, 91 deselected in 2.62s
$ … pytest tests/test_lenses.py … -k "surgery or third_molar or borrowed_plane_holds" -rA
9 passed, 97 deselected in 38.20s
$ … pytest tests/test_lenses.py … -k "each_row_of_the_findings_contract or measured_against_the_opposing or whose_plane_dental_ct_borrows_waits"
3 passed, 103 deselected in 4.11s
$ cd /home/claude/dental_os && python -B -m pytest "tests/test_case_contracts.py::test_what_dental_case_says_a_third_molars_angle_is_reads_as_dental_cts_own_winter_classes" -q -p no:cacheprovider --basetemp=/tmp/check7c_pt3
1 passed in 0.70s

$ python -B /tmp/check7c_tools/uncaught.py {any_jaw|any_tooth|canal_only} tests/test_findings.py tests/test_lenses.py -q -p no:cacheprovider -k "whole_tooth or borrows or third_molar or surgery or borrowed_plane_holds"
any_jaw: 17 passed, 186 deselected   any_tooth: 17 passed, 186 deselected   canal_only: 17 passed, 186 deselected

$ (FD.extract on dental-ct/no_plane)
17 root_to_sinus:min_root_distance_mm 5.89 ['measured_from=the_whole_tooth_no_crest']   (27 the same; 37 canal 5.79; 38 canal 2.0)
37-38 root_proximity:min_root_distance_mm None | status ['suspicion=possible_contact', 'measured_from_the_whole_tooth=37', 'measured_from_the_whole_tooth=38']
37-38 root_proximity:at_height_above_apex_mm 8.4 | … ; root_proximity:verdict:proximity None | …
transverse:* upper/lower None ['transverse.<jaw>=not_given']   (no why)
periapical:relative_drop 17/27/37/38 None ['periapical=no_entry', 'below_plane_skip_mm=not_applied', 'tip_to_occlusal_plane_mm=dependency:occlusal_plane', 'tip_to_occlusal_plane_mm=param_pending:min_teeth_plane']

$ (synthetic.make_case on the small-field fixture, /tmp/check7c_case; lenses.view orthodontics O-13)
mandible_state: unknown
airway:min_area_level_vs_occlusal_plane_mm -14.4 mm ['complete_in_fov=false']   (research fixture: -15.9, upper plane)

$ git -C /home/claude/dental_os status --short | wc -l ; find <repo> -newer <my first script> -type f (excluding .git)
28 ; (nothing)
```

Not run: `tests/test_case_contracts.py::test_what_the_modules_write_now_is_accepted_as_before` (it regenerates every
module's fixtures; I made lens 7's three anew and compared instead), the breakage script, the browser tests and the full
suites (as the task says). Scratch under /tmp/check7c_* removed after this report.
