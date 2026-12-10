# Check RC5D — the latest fixes of lens 3 (brackets), after re-check RC5C

Checker: an independent agent. I wrote neither lens 3 nor its fixes. Scope: the uncommitted working tree on top of
`33e7646` (22 modified files and the untracked `docs/lenses/brackets.md` and `src/dentalcase/lenses/brackets.yaml`),
checked against `/tmp/p4scratch/recheck5c.md` (RC5C-01…RC5C-09, R5C-12) and decisions Д-204…Д-207. I read
`CLAUDE.md`, both reports, Д-196…Д-207, the brief (rules 4, 6, 9; sections 4, 5.2, 5.3, 5.5, 6), `phase5.md` (sections 0-3, 8,
9, 10), `brackets.md`, the diffs of `aligners.md`, `orthodontics.md`, `requirements.csv` (PLT-LENS-02…05, PLT-FIND-01),
`hazards.csv` (PLT-H13), `STATUS.md` and the glossary, the whole `findings.py` and `lenses/__init__.py`, the contract, the
new tests, the 18 entries of the breakage section «the re-check of lens 3's fixes», and the two lens 2 entries. I also read
dental-ct's own code (`analysis/findings.py` `collect_flags`/`inventory`, `structures.py` `eruption_status`/`tad_sites`/
`transverse`, `teeth.py` `root_proximity`/`parallelism`, `status.py` `distance`, `pipeline.py` blocked result and
`planner_export`, `configs/thresholds.yaml`) and the platform's adapter (`numbering_withheld`, `missing_not_assessed`,
point checks).

The check was read-only. Nothing under `/home/claude/dental_os` was changed: `git status --short` showed the same 24 lines
before and after, and no tracked file's mtime moved. Every Python run used `PYTHONDONTWRITEBYTECODE=1` and every pytest run
used `-p no:cacheprovider`. The breakages ran on a copy, `/tmp/check5d_copy` (`packages/dental-case`, `packages/dental-face`,
`apps/patient-viewer`), with `PYTHONPATH` set to the copy. Each run printed the imported `dentalcase` from the copy, and
each file was restored and compared byte for byte. HEAD ran from `git archive 33e7646` into `/tmp/check5d_head`.
`/tmp/p5cache` was only read: its `made_by.json` hashes equal `orchestrate.py`'s, so the fixtures copy the cache and never
rebuild it, and its timestamps were unchanged at the end. All my folders were removed afterwards.

## RC5C findings (and R5C-12)

| Finding | Now | Evidence |
| --- | --- | --- |
| RC5C-01 major | **fixed** | The point's codes in `test_findings` are now limited to `limited.`/`not_assessed.numbering=`, and the check `written in c` uses `adapters.code`'s own form. B-1 in `test_lenses` checks for a fraction in a point's codes. The breakage «a point's coordinates in a code» was run: `test_findings.py` 1 failed, and the lens test alone also fails (`test_lenses.py:1215`, `['axis=_-0.0237__-0.266__-0.9637_', …]`). The page's regexes were not run (browser). |
| RC5C-02 major | **fixed** | `JAW_KINDS` includes the planner file. `_uncovered_ct_jaws` reads the study's analyses, and A-3/A-4 have `jaws: true`. On the fov phantom, A-3/A-4 now say `module_cannot jaw=upper missing_upper=out_of_fov` (my HEAD/working-tree diff). The fov test asserts this for A-3 and A-4. 4 breakages were run and caught. A refused analysis is said as `no_result` (RC5D-03). |
| RC5C-03 major | **fixed** | `transverse.<jaw>.<key>=no_entry`, and `transverse.upper_minus_lower_<level>_mm=no_entry` when both jaws are given (`findings.py:638-657`). On fused and germ, B-4 and O-12 now say both upper alveolar widths (diff run). There is a test on the fused phantom and one in `test_findings`. 3 breakages were run and caught. |
| RC5C-04 major | **partly** | `_f(numeric=…)` is used in `_ct_f`, in `_ct_pairs` values and levels, and in the planner's root length, and 4 breakages were run and caught. But both envelopes (analysis and planner) still say a category or truth value as the module's null, so Д-206's "every value of its analysis and its planner file" does not hold (RC5D-01). The planner part is held by no test (RC5D-02). |
| RC5C-05 minor | **fixed** | `_below_resolution(na)` (`findings.py:587-591`) matches dental-ct: `status.distance(…, contact=True)` is the only writer of `possible_contact` and adds `below_resolution`. The test checks that a level left out with `dependency:roots_at_level` carries no suspicion. 2 breakages were run and caught. |
| RC5C-06 minor | **fixed** | `flagged: []` on the Winter and Pell-Gregory rows matches `collect_flags` (`findings.py:309-319` of dental-ct): there they are only words of «unerupted». The test covers vertical, horizontal and C (no item) and status (an item). 2 breakages were run and caught. |
| RC5C-07 minor | **fixed** | `measured_against=<x7>` is on a third molar's class and depth, and `RESTS_ON` is in `_named_teeth`. A second molar that a numbering check only *limits* is held too, because the adapter's `numbering_withheld` includes limited numbers (`adapters.py:527-529`). Tests are in both files. 2 breakages were run and caught. A third molar without a second molar is still silent (RC5D-08, from before these fixes). |
| RC5C-08 minor | **fixed** | The thin-bone verdict is named in `brackets.md` B-4, `phase5.md` section 10 and `lens_q_bone_torque_expansion`. PLT-H13 credits `test_lenses` with the site outside the alveolar process. `phase5.md:7` names Д-196…Д-207. `aligners.md` A-2 and section 10 name the pair-level interdental `no_entry`. |
| RC5C-09 minor | **partly** | The claim of a run is withdrawn ("recorded after the commits"). But `decisions.md:801-803` still says "Every finding is fixed and held by a test, and each fix has a deliberate breakage entry", although R5C-10 and R5C-11 are wording fixes with neither. Its fix ("say which findings a breakage holds") was not done, and the new intro repeats the claim (RC5D-04). |
| R5C-12 minor | **fixed** | The coordinate checks can now fail (see RC5C-01). The other tests R5C-12 asked for are present and pass (16 targeted tests run). |

### Lens 2's two breakage entries

| Entry | Now | Evidence (run on the copy, `test_lenses.py` whole, `-x`) |
| --- | --- | --- |
| «lens: a planner file's teeth by numbers its study's analysis withholds» | **caught, for the right reason** | 1 failed, 60 passed, in `test_a_planner_file_is_held_back_by_the_numbers_its_studys_analysis_withholds_without_its_own_marks`. It fails with `StopIteration` at `test_lenses.py:1423`: A-3 has no `module_blocked`, because with the file's marks and the fusion's quadrant removed in memory, only the analysis's numbers held the teeth (`41…47`). |
| «lens spec: the planner's envelope without the scan's link» | **caught, for the right reason** | 1 failed, 61 passed, in `test_an_envelope_level_in_a_scans_frame_waits_for_its_scans_link`: `assert 'f465' not in ['f465']` at `:1444`. The level given in memory is shown without the link that the pair still waits for. |

## New findings

### RC5D-01 — major — Д-206 does not hold for the envelope: a category or truth value in an envelope level is said as the module's null

- **Where:** `src/dentalcase/findings.py:419-431` (the analysis's `bone_envelope`: `given = _number(v) is not None and not na`,
  value `v if given else None`, `why = na or [code("envelope.<side>.<level>", None)]`) and `:1049-1059` (the planner's
  `envelope`, the same pattern). Claims: Д-206 ("A value of dental-ct's with a unit is a finite number or none: a category,
  a truth value, a table or a list there is the platform's refusal (`value_not_taken`) … every value of its analysis and
  its planner file") and Д-173 (never said as the module's silence).
- **What is wrong:** a non-number, non-null level is passed to `_f` as `None`. So the finding is `not_provided_by_module`
  with `envelope.<side>.<level>=null`: the module's value is reported as its null.
- **Failure scenario (run in memory):** in the research fixture, set a tooth's `bone.envelope.buccal.cervical = "wide"`
  (its own mark removed). The finding becomes `{'reason': 'not_provided_by_module', 'codes': ['envelope.buccal.cervical=null']}`,
  and the same happens for `True`. The planner file's `envelope_mm.buccal.cervical = "wide"` or `True` behaves the same. The
  same file's `thickness_apical` set to "wide" gives `value_not_taken`. So B-4 and A-4 would say «модуль значення не дав»
  `envelope.buccal.cervical=null` where the module wrote "wide". This is latent: dental-ct's `bone.envelope` writes a number
  or null.
  The same pattern applies to a CBCT `tooth:axis`/`crown_tip` that is not a list (`findings.py:382-386`, no unit, so it
  falls under Д-173 rather than Д-206): `axis = "up"` or `{"x": 1}` gives `axis=null`, `not_provided_by_module`. The adapter
  checks only the analysis's `crown_center`, not its axis.
- **Fix:** pass the level to `_f(…, numeric=True)` as `None if na else v`, with the reasons `na` (or `=null` only when `v is
  None`). A point that is neither a list nor null should be `value_not_taken`. Add tests in both files and breakage entries.

### RC5D-02 — minor — the planner-file part of Д-206 is held by no test and no breakage entry

- **Where:** `findings.py:1045-1048` (`numeric=unit is not None` for the planner's `root_length_mm`). The breakage «a
  value of dental-ct's with a unit taken whatever it is» targets `_ct_f` only, and no test gives a planner value with a
  unit as a category or truth value.
- **Scenario (run on the copy):** with that `numeric=…` removed, `test_findings.py` and `test_lenses.py` give **134
  passed**, so the planner's root length "long" or `True` would be taken in mm with every test green. Meanwhile the
  intro of Д-204…Д-207 says "Every one is fixed and held by a test, each with a breakage entry".
- **Fix:** in `test_a_malformed_value_of_a_pair_table_is_one_finding_never_the_whole_file_refused`, add the planner
  file's root length as "long" and as `True`, expecting `value_not_taken`. Add a breakage entry.

### RC5D-03 — minor — a planner file whose study's analysis the platform refused is said as `no_result`

- **Where:** `lenses/__init__.py:226-231` (`sources` takes accepted analyses only; with none it says `no_result`
  `result=cbct_analysis`, `jaws=not_assessed`). `tests/test_lenses.py:1266-1273` asserts exactly this for a *refused*
  analysis. Claims: Д-205 and `phase5.md` section 10 ("with no analysis of its study in the case `no_result`"), and the closed
  list's `no_result` ("a study of it holds no result of the kind - its module has not run…, or its step stopped",
  `lenses/__init__.py:31-33`).
- **What is wrong:** the refused analysis *is* in the case (`accepted: false`), and the platform refused it. A-3 and A-4
  say «немає результату» and give no refusal, while the analysis's own questions say `module_refused`.
- **Scenario (run):** in a fov copy with `dental-ct:1` refused (`schema_invalid`), A-3 gives `('no_result',
  ['result=cbct_analysis', 'jaws=not_assessed'], 'cbct-f')` and A-4 the same, while B-2 gives `('module_refused',
  ['dental-ct:1:schema_invalid'], 'cbct-f')`.
- **Fix:** where the study has a refused analysis, say `module_refused` with its refusals and `jaws=not_assessed`, as
  `_uncovered_scan_jaws` does for scans, and keep `no_result` for a study with none. Test both cases.

### RC5D-04 — minor — both review intros still say every finding is held by a test and a breakage

- **Where:** `docs/decisions.md:801-803` ("Every finding is fixed and held by a test, and each fix has a deliberate
  breakage entry"), `:816-818` ("Every one is fixed and held by a test, each with a breakage entry"), and
  `docs/STATUS.md:157` ("is fixed too").
- **What is wrong:** R5C-10, R5C-11, RC5C-08 and RC5C-09 are fixes to wording, and no test or breakage holds them.
  RC5C-04's planner part has neither (RC5D-02). RC5C-04 and RC5C-09 are only partly fixed (above). Brief rule 4.
- **Fix:** name the findings that a test and a breakage hold, and list the wording fixes as wording fixes.

### RC5D-05 — minor — the parser does not hold Д-206: a category stored where dental-ct writes a number loads and is shown

- **Where:** `src/dentalcase/case.py:335` uses `findings.value_ok` (`findings.py:115-120`), which takes a category or a
  truth value for any quantity, including a dental-ct quantity with a unit. Only the extractor holds Д-206.
- **Scenario (run):** in the full synthetic case in memory, set a `parallelism:md_angle_difference_deg` value to "wide".
  `case.problems(doc) == []`, and B-2 shows it (`'wide' deg`). A stored document carrying one (a hand edit, or a 0.10.0
  document made by this working tree before Д-206) loads and is shown.
- **Fix:** make `value_ok` refuse anything but a finite number or `None` for a dental-ct row with a unit (or a `numeric`
  mark on such rows in `findings.yaml`), and add a test.

### RC5D-06 — minor — wording made stale by these fixes

1. The text now says the suspicion goes with any value left out, but after Д-206 it goes only with a level or value
   below the resolution. This affects:
   - `findings.yaml:74` (`tad_sites:inter_radicular_mm:*`): "the site's suspicion possible_contact with a level not given
     and the verdict".
   - PLT-LENS-05 (`requirements.csv:43`): "its suspicion with the values it does not give and the verdicts".
   - The docstring at `test_findings.py:952-953`: "with a value it does not give and its verdicts only".
2. `phase5.md:226` (section 8) and the `_problems` docstring at `lenses/__init__.py:623-624` say "a classification (a class,
   a depth) whatever its value (Д-166)". After Д-204, dental-ct's class and depth never enter by themselves.
3. The docstring at `test_lenses.py:1307` (`test_only_a_per_jaw_kind_takes_the_jaws_flag`) names only dental-seg's
   segmentation and dental-ct's analysis. The planner file is now in `JAW_KINDS`.
4. `phase5.md:392-393`: "a difference of both jaws it gives said". The difference that is said is one it does *not* give,
   with both jaws given.

### RC5D-07 — minor — PLT-H13's "every lens's question that reads it per tooth" does not hold for O-16

- **Where:** `docs/hazards.csv:14` ("a jaw a per-jaw source does not cover - … no scan result of it - said in every lens's
  question that reads it per tooth, pair or jaw"). `_inventory` (`lenses/__init__.py:518-607`) reads no `jaws`, and
  `test_lenses.py:1291-1301` asserts that O-16 says nothing about the missing jaw.
- **Scenario (run, synthetic `jaws="upper"` case):** O-4…O-7 say `no_result result=scan_segmentation jaw=lower`. O-16 is
  `seen` with no reason: it shows the CBCT's teeth and the upper scan's row, and nothing says no scan of the lower jaw is in
  the case (H13).
- **Fix:** have O-16 say a jaw no scan covers, as it does the CBCT's uncovered jaws, or name O-16 as the exception in
  PLT-H13 and Д-200.

### RC5D-08 — minor (present before these fixes, next to Д-205) — a third molar without its second molar: no class or depth, nothing said

- **Where:** dental-ct `structures.py:166-196` computes Winter's class and Pell-Gregory's depth only `if f7 in teeth and
  fr is not None`, and writes nothing otherwise. `findings.py:444-460` reads the verdicts the file holds.
- **Scenario (simulated in memory):** in the research fixture, remove 37 and remove 38's `winter`/`pell_gregory_depth`
  (what dental-ct writes then). 38's O-11 findings are `eruption:tip_below_plane_mm 9.1` and `eruption:verdict:status`
  only. Neither its class nor its depth is said as absent, with or without a reason (H13). Д-205 handles a second molar
  that is withheld, but not one that is missing.
- **Fix:** request a reason from dental-ct (a ЗК, e.g. `dependency:tooth_37`). Until then, have the platform say it
  (`eruption.38.winter=no_entry`), as Д-202 does for a bone level.

## Checked and found sound

- **The breakage list:** 432 entries, unique names, every find text exactly once, every `.py` replacement compiles. All
  18 entries of the new section were run on the copy and **all are caught** by the tests they name. Three were caught
  first by another test in the named files, and their own test was checked alone:
  - «a point's coordinates in a code»: caught by the lens test as well (above).
  - «a planner file's jaws not read…»: caught first by the lens 2 test (a wrong `no_result` appears); the fov test alone
    also fails.
  - «a difference … where a jaw is not given»: caught first by the generic contract test; its own test alone also fails.
- **Lenses 1 and 2, HEAD and the working tree compared by content** on 7 cases (synthetic full, small_field, upper scan
  only, CBCT blocked; phantoms fused, germ, fov). The only differences are the ones the decisions name:
  - `jaw=upper` on fov and small_field (now also A-3 and A-4 on fov);
  - `measured_against=37` on O-11's class and depth;
  - `molar=16/26` on O-12;
  - `transverse.upper.alveolar_width_*=no_entry` on fused and germ;
  - `thickness_below_crest.9.0=no_entry` on small_field;
  - the scan's `jaw=lower` on the upper-only case.

  No lens failed on 25 single-variant synthetic cases × 3 lenses (75 views).
- **What the new code says about dental-ct matches its code:**
  - The transverse levels `furcation` and `apical` are its `transverse_levels`.
  - A width is left out without a reason where no crest or no end of bone is found, and the difference is written only
    where both widths exist.
  - The class and depth rest on x7's axis, crown tip and CEJ (x7 = `int(key) - 1` for x8).
  - Of proximity's results, only `attention`/`critical` raise a flag.
  - Every parameter name in `brackets.md` exists in `thresholds.yaml`.
- **The new tests** change only copies (`fused_case` is a function-scoped deepcopy; `germ` and `full_case` are read or
  copied). The three changed test files compile and have no duplicate test names.
- **Privacy:** the new code, tests and documents contain no date, card number, raw file name or identifier, only
  document dates and commit hashes.
- **Lens 2's recorded run:** `bk6/lens2_py.txt` 279 of 281 caught and the page 17 of 17, as Д-207 says.

## Commands run and their outputs

```
$ git -C /home/claude/dental_os log --oneline -1; git status --short | wc -l
33e7646 viewer: lens 2 - the aligner lens on the page, one lens asked for at a time
24            (22 M + 2 ??; the same at the end; no tracked file's mtime after 18:36:45)
$ (cache) made_by.json orchestrate_sha256 == sha256(orchestrate.py): fused True, germ True, fov True (42b73b17…)

# working tree, the prompt's command
$ cd packages/dental-case && PYTHONDONTWRITEBYTECODE=1 DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache \
    ../../.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/check5d_pt
67 passed in 14.39s
$ … tests/test_lenses.py -k "bracket or graded or per_jaw or no_scan_covers or jaws_flag or width or third_molar or
    planner_file_is_held_back or envelope_level_in_a_scans or pair_dental_cts_tables"
16 passed, 51 deselected in 18.52s

# copy /tmp/check5d_copy (bk.py: an entry by name from the script's M, applied, pytest on its named files with -x,
# restored and compared); every run printed: imported /tmp/check5d_copy/packages/dental-case/src/dentalcase/__init__.py
$ bk.py - (control)                    -> 67 passed in 14.44s         (test_findings.py)
$ bk.py - test_lenses.py (control)     -> 67 passed in 56.16s
$ m_check.py   -> entries 432 names unique True; not exactly once: []; not compiling: []; new section entries: 18
findings: a point's coordinates in a code | caught | 1 failed, 59 passed in 13.44s (axis_crown_tip_and_envelope…)
findings: a category or a truth value taken as a measured value | caught | 1 failed, 55 passed (a_malformed_value…)
findings: a value of dental-ct's with a unit taken whatever it is | caught | 1 failed, 55 passed (a_malformed_value…)
findings: a measured value of a pair table taken whatever it is | caught | 1 failed, 55 passed (a_malformed_value…)
findings: a site's level taken whatever it is | caught | 1 failed, 55 passed (a_malformed_value…)
findings: a site's suspicion said with a level left out for another reason | caught | 1 failed, 53 passed (root_tables…)
findings: the suspicion read from any reason a value has | caught | 1 failed, 53 passed (root_tables…)
findings: a third molar's class without the second molar it is measured against | caught | 1 failed, 58 passed (a_third_molars_class…name_the_second_molar)
findings: a transverse width left out of a jaw it gives not said | caught | 1 failed, 59 passed (axis_crown_tip_and_envelope…)
findings: a difference of the jaws left out not said | caught | 1 failed, 59 passed (axis_crown_tip_and_envelope…)
findings: a difference of the jaws said left out where a jaw is not given | caught | 1 failed, 4 passed (every_finding_…_named_by_the_contract[key1]; its own test alone: 1 failed at test_findings.py:1218)
lens: a third molar's class shown with its second molar's number withheld | caught | 1 failed, 59 passed in 46.50s
contract: a Winter class flagged | caught | 1 failed, 58 passed in 47.30s
contract: a Pell and Gregory depth flagged | caught | 1 failed, 58 passed in 48.21s
lens: a planner file's jaws not read from its study's analysis | caught | 1 failed, 36 passed (the aligner lens test; -k per_jaw_source…: 1 failed)
lens: a planner file with no analysis of its study says nothing of its jaws | caught | 1 failed, 53 passed (a_jaw_a_per_jaw_source…)
lens: a planner file's jaws refused | caught | 1 failed, 5 passed (the lens command test: every lens fails)
lens spec: A-3 says no jaw the CBCT does not cover | caught | 1 failed, 53 passed (a_jaw_a_per_jaw_source…)
lens: a planner file's teeth by numbers its study's analysis withholds | caught | 1 failed, 60 passed in 48.19s
   (-k: E StopIteration, tests/test_lenses.py:1423)
lens spec: the planner's envelope without the scan's link | caught | 1 failed, 61 passed in 48.40s
   (-k: E AssertionError: assert 'f465' not in ['f465'], tests/test_lenses.py:1444)
findings: a point's coordinates in a code, test_lenses -k gives_the_inputs_of_a_fixed_appliance | caught | 1 failed
   (E assert not ['axis=_-0.0237__-0.266__-0.9637_', 'crown_tip=_-4.51__-26.91__0.58_', …], test_lenses.py:1215)

# my own replacement (RC5D-02): the planner's root length without numeric=… (findings.py:1047-1048)
$ bk_custom.py findings.py … test_findings.py test_lenses.py
NOT CAUGHT | 134 passed in 67.75s

# in memory (RC5D-01): research fixtures
analysis envelope 'wide' -> None {'reason': 'not_provided_by_module', 'codes': ['envelope.buccal.cervical=null']}
analysis thickness_apical 'wide' -> None {'reason': 'value_not_taken', 'codes': ['value_not_taken']}
analysis envelope True -> None {'reason': 'not_provided_by_module', 'codes': ['envelope.buccal.cervical=null']}
planner envelope 'wide' -> None {'reason': 'not_provided_by_module', 'codes': ['envelope.buccal.cervical=null']}
planner envelope True -> None {'reason': 'not_provided_by_module', 'codes': ['envelope.buccal.cervical=null']}
planner root_length_mm 'wide' -> None {'reason': 'value_not_taken', …} problems []
'up' -> None {'reason': 'not_provided_by_module', 'codes': ['axis=null']}       (tooth 11's axis)
{'x': 1} -> None {'reason': 'not_provided_by_module', 'codes': ['axis=null']}

# in memory (RC5D-05): full synthetic case, a parallelism value set to 'wide'
parser problems: []
shown in B-2: True wide deg

# copy of /tmp/p5cache/fov/case refreshed (RC5D-03); research fixture without 37 (RC5D-08)
aligners A-3 [('no_result', ['result=cbct_analysis', 'jaws=not_assessed'], 'cbct-f'), ('link_not_ready', …), …]
aligners A-4 [('no_result', ['result=cbct_analysis', 'jaws=not_assessed'], 'cbct-f'), ('module_cannot', ['envelope_mm=dependency:crest'], 'cbct-f'), …]
brackets B-2 [('module_refused', ['dental-ct:1:schema_invalid'], 'cbct-f')]
research 38 eruption keys: ['canal', 'pell_gregory_depth', 'status', 'tip_below_plane_mm', 'verdicts', 'winter', 'winter_angle_deg']
38 eruption findings without 37: [('eruption:tip_below_plane_mm', 9.1, None), ('eruption:verdict:status', None, ['verdict=disabled'])]

# HEAD (git archive 33e7646) against the working tree (copy), three lenses on 7 cases, by content
$ PYTHONPATH=<head>/src… views.py head.json  -> wrote 14 views (HEAD has no brackets)
$ PYTHONPATH=<copy>/src… views.py work.json  -> wrote 21 views
$ diffviews.py   (lenses 1 and 2)
ct_blocked, full/aligners, fused/aligners, germ/aligners: IDENTICAL
fov: A-2, A-3, A-4, O-8…O-12 + module_cannot ['jaw=upper','missing_upper=out_of_fov']; O-11 + measured_against=37
full: O-11 + measured_against=37; O-12 widths + molar=16, molar=26
fused, germ: O-11 + measured_against=37; O-12 + transverse.upper.alveolar_width_{apical,furcation}_mm=no_entry
small_field: jaw=upper on A-2, O-8…O-12; O-9 + thickness_below_crest.9.0=no_entry; O-11 + measured_against=37
upper_scan: O-4…O-7, A-1, A-2 + no_result ['result=scan_segmentation','jaw=lower']; O-11, O-12 as full
(nothing else differs; no lens failed); upper_scan O-16: seen [] (no reason)
$ (25 single-variant synthetic cases × 3 lenses) -> views 75 failed []
```

**Not run:**
- the package and repository suites;
- the browser tests, including the bracket lens page test with its new coordinate regexes. Its last recorded run,
  `/tmp/p4scratch/browser6.log` at 18:16, predates the edit at 18:29;
- `test_serve.py`, `test_build.py`;
- the breakage script itself. Its data part was executed in memory and its entries applied by my runner.

RC5D-08's dental-ct behaviour is reasoned from its code and simulated in memory.

## Counts

- **RC5C:** 7 fixed (01, 02, 03, 05, 06, 07, 08), 2 partly (04, 09), 0 not. **R5C-12:** fixed.
- **Lens 2's two entries:** both caught, for the right reason.
- **New findings:** 0 critical, 1 major (RC5D-01), 7 minor (RC5D-02…RC5D-08).
