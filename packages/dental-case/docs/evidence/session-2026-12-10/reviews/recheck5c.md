# Re-check RC5C — the fixes of lens 3 (brackets) after review R5C

Re-checker: an independent agent that wrote neither lens 3 nor its fixes. Scope: the uncommitted working tree on top of
`33e7646` (20 modified files + the untracked `docs/lenses/brackets.md`, `src/dentalcase/lenses/brackets.yaml`), against
`/tmp/p4scratch/review5c.md` (R5C-01…R5C-14) and decisions Д-196…Д-203. Read: `CLAUDE.md`, the review, Д-196…Д-203, the
brief (rules 4, 6, 9; 4; 5.2, 5.3, 5.5; 6), `phase5.md` §§0-3, 8, 9, 10, `brackets.md`, PLT-LENS-05, PLT-FIND-01,
PLT-H13, STATUS.md, the whole diff and the new tests, the 65 lens-3 entries of `scripts/breakages_phase5.py`, and
dental-ct's own code (`analysis/findings.py` `collect_flags`/`inventory`, `teeth.py`, `structures.py`, `bone.py`,
`pipeline.py`, `status.py`), dental-seg's 2.0 schema, the fixtures and the three phantom cases.

Read-only: nothing under `/home/claude/dental_os` was changed (`git status --short` 22 lines before and after, the same
two untracked files). Experiments ran in memory, on copies of `/tmp/p5cache/{fov,germ,fused}/case` (the cache only
read), on `git archive HEAD` of `packages/dental-case/src`, and on a copy of the package under `/tmp/recheck5c_copy`
(PYTHONPATH on the copy, checked by printing `dentalcase.__file__`). All removed afterwards.

## R5C findings

| R5C | Now | Evidence |
| --- | --- | --- |
| 01 major | **fixed** | `flagged` true to dental-ct: `collect_flags` raises `root_proximity` for attention/critical only (findings.py:259), `black_triangle` for papilla `high` only (:264), nothing for a site; `_problems` skips any other result (lenses/__init__.py:612-622); a row without `flagged` → `flagged()` None → Д-166 path unchanged. Reviewer's demonstration re-run: 67 verdicts enabled with none/suitable/low → 0 items (approved_shown 44 and 23); one `critical` → 1 item. Test `test_a_graded_verdict…` covers all 3+3+3 results; its 5 breakage entries are caught by it (read). |
| 02 major | **fixed** | Both entries applied with their own replacement to a copy: `findings.py` level guard → test_findings.py `1 failed` (assert at :1023); envelope guard → `1 failed` (:1045). |
| 03 major | **fixed** (as scoped) | fov phantom: B-1…B-4, O-8…O-12, A-2 carry `module_cannot jaw=upper missing_upper=out_of_fov` (study cbct-f); one-jaw scan variants say `no_result jaw=<jaw>` once (O-4…O-7, A-1, A-2, B-1); 15 synthetic variants + 3 phantoms, no lens failure. A-3/A-4 are left silent: RC5C-02. |
| 04 minor | **fixed** | `above_lim/above_na = _ct_marks(doc, path)` go into values, levels, both `no_entry` kinds and verdicts (`above=`); the test sets `not_assessed["structures.tad_sites"]`/`["pairs"]` and checks every pair value null and `tad_sites=orientation_unconfirmed` on every `tad_sites:` finding (verdicts included, so dropping `above=` is caught too). |
| 05 minor | **fixed** | Levels only for `inter_radicular_mm`; a dict in `contact_gap_mm` → `value_not_taken`; `inter_radicular_mm` null / 4.2 → one `tad_sites` finding (`=null` / `=not_a_table` + `value_not_taken`), `problems() == []`; test and two breakages. The wording now claims more than the code: RC5C-04. |
| 06 minor | **fixed** | A measured level or distance carries no suspicion (findings.py:564, :570); test checks 31-32 level 2 without and level 8 with it; 4 breakages caught. Residue on levels not given for another reason: RC5C-05. |
| 07 minor | **fixed** | `others - mine` over the file's four tables (findings.py:529-532): research fixture says `tad_sites.11-21` and `41-31=no_entry`; a dropped proximity pair said; jaw-level `no_entry` for proximity and sites tested; ЗК-27 extended (Д-202, STATUS). No interdental `no_entry` appears on the 5 cases compared (tables list the same pairs). |
| 08 minor | **fixed** | `bone_levels` over the file's teeth (findings.py:364-366, :398-402): small_field 41 → `thickness_below_crest.9.0=no_entry` both sides; test + breakage; ЗК-29. The same silence in the transverse table: RC5C-03. |
| 09 minor | **fixed** | Given landmark keeps `null_reason.<key>=<reason>` (findings.py:809-815); test checks `null_reason.confidence=not_calibrated`; breakage caught. |
| 10 minor | **fixed** | §10 and Д-197 now say "no dental-ct file in a scan's frame"; PLT-LENS-05 "never given by this dental-ct … awaiting_review" (true: `bone.envelope(…, reviewed=False)` from `analyse_bone`, bone.py:277, :423); brackets.md names O-8's angles and O-9's thickness "without its verdicts". New omission (thin bone) in RC5C-08. |
| 11 minor | **fixed** | PLT-FIND-01 0.10.0, three lenses, Д-197/Д-202; PLT-LENS-05 lists test_in_browser and no test_serve; `build.py` comment names 0.9/Д-197; PLT-H13's proximity/site `no_entry` now tested. New attribution slip in RC5C-08. |
| 12 minor | **partly** | New tests for proximity/site `no_entry` through the lens, suspicion on a verdict, B-1/B-4 held on germ, an entry end to end, the draft list with an enabled verdict. But the check that replaced the loop that could not fail cannot fail either: RC5C-01 (run). |
| 13 minor | **fixed** | `sign=positive_when_the_roots_diverge_apically` with each parallelism value, `height_from=the_apices_mean_along_the_pairs_axis` with each height (dental-ct's own: teeth.py:458, :470); tests; 3 breakages caught. |
| 14 minor | **fixed** | `molar=<n>` from the table's `molars` on each width and difference; `_named_teeth` in the gate; test: `numbering_withheld=[26]` → upper widths held and counted, 16's inclination shown; 4 breakages caught. |

## New findings

### RC5C-01 — major — the checks that replaced R5C-12's vacuous loop cannot fail: a point's coordinates carried in a code pass every test

- **Where:** `tests/test_lenses.py:1213-1214` (`"[" in c or "," in c`; regex `\[\s*-?\d+(\.\d+)?\s*,\s*-?\d` on `json.dumps(v)`),
  `tests/test_findings.py:1131` (`not any("[" in c …)` - the check R5C-12 said "held" the coordinates), the browser
  test's last regex. Claims: Д-203 ("replaced by a check of the lens's codes and of everything it gives the page for
  coordinates"), the docstring of `test_the_bracket_lens_gives_the_inputs…`.
- **What is wrong:** every code goes through `adapters.code`, whose `_ascii` (adapters.py:148-149) turns `[`, `,` and
  spaces into `_`. A coordinate list in a code reads `axis=_-0.0237__-0.266__-0.9637_`: no `[`, no `,`, no regex match.
  The view holds finding ids and reason codes, never a finding's value, and `_value` refuses lists anyway. (The
  dental-seg landmark test's `"1.0" in c` is the one check that can fail.)
- **Failure scenario (run on a copy):** in `_ct` the axis/crown-tip finding given `status=number + lim + [code(name,
  t.get(name))]` → research fixture, tooth 11: `source_status ['axis=_-0.0237__-0.266__-0.9637_']` (the CBCT axis's
  direction shown beside "given") → `tests/test_findings.py` **66 passed**, `tests/test_lenses.py` **62 passed** (whole
  files, `-x`).
- **Fix:** assert the closed set of codes of `tooth:axis`/`tooth:crown_tip` (the number marks and dental-ct's own marks
  only), or that no code holds any of the point's numbers as dental-ct writes them (`str(x) for x in t["axis"]`), as the
  landmark test does; add the breakage entry "findings: a point's coordinates in a code" (test_findings.py).

### RC5C-02 — major — A-3 and A-4 still say nothing of a jaw outside the CBCT, and the new test asserts that silence

- **Where:** `lenses/__init__.py:206` (`JAW_KINDS` has no `cbct_planner_scan_frame`; `jaws` there raises, :340-341),
  `aligners.yaml` A-3/A-4; `tests/test_lenses.py:1249` (`asked["aligners"] = ("A-2",)`: every other aligner question
  is asserted NOT to carry the jaw reason). Claims: Д-200's "Why" ("lens 1's and 2's questions per tooth the same"),
  PLT-H13 and STATUS.md:151 ("said in every lens").
- **What is wrong:** a planner file in a scan's frame of a CBCT holding one jaw has no tooth of the other jaw and no
  reason for it; its study's analysis says why (`missing_not_assessed`), but A-3/A-4 cannot read it.
- **Failure scenario:** fov phantom (copy, refreshed): planner files dental-ct:4 and :6 hold teeth 31…47 only,
  `not_assessed {}`; analysis dental-ct:1 `missing_not_assessed {'upper': ['missing_upper=out_of_fov']}`. A-3:
  `link_not_ready` (lower registrations), `module_cannot center_of_resistance=null`; A-4: `envelope_mm=dependency:crest`
  - no `jaw=upper`, while scan-right covers the upper jaw (A-1 shows its crowns). Once the clinician confirms the lower
  pair (as the fused phantom's test does), A-3 shows the lower roots «бачено частково» and nothing of the upper roots
  (reasoned from `_answer`'s `needs_link` path; not run).
- **Fix:** let a `cbct_planner_scan_frame` source with `jaws` read its study's analysis's `missing_not_assessed` (as
  `_withheld_numbers` reads the analysis's numbers for its study's planner files); add A-3, A-4 to the fov test's
  `asked` and a breakage entry.

### RC5C-03 — major — the transverse alveolar widths dental-ct leaves out of a jaw it gives are silent in B-4 (and O-12), on both real-dental-ct phantoms

- **Where:** `findings.py:616-618` (`_ct_transverse` reads only the keys a jaw holds); dental-ct `structures.py:493-516`
  (a width at a level is written only when bone is found on both sides - e.g. no `_crest_t` -, with no reason; the
  difference of the jaws only where both have it).
- **Failure scenario:** fused and germ phantoms (dental-ct's own runs): `structures.transverse.upper` =
  `{inclination_deg, intermolar_crown_width_mm, molars}`, no `alveolar_width_furcation_mm` / `alveolar_width_apical_mm`.
  B-4 and O-12 `partly_seen`: shown the intermolar crown width 50.9 mm and the inclinations of 16 and 26; the only
  transverse reason `transverse.lower=not_given`. Nothing says the upper alveolar widths - B-4's "bone limits for
  expansion" - were not given (H13). Inherited from O-12; the shape Д-202 fixed for a bone level (R5C-08), here a
  jaw's whole bone widths.
- **Fix:** per given jaw, each of `CT_TRANSVERSE` it lacks said (`transverse.upper.alveolar_width_furcation_mm=no_entry`),
  and a difference of the jaws at a level one jaw lacks; a request to dental-ct for the reason; a test on the fused
  phantom's file and a breakage entry.

### RC5C-04 — major — "a value that is no number where one belongs … the platform's refusal" does not hold for a string or a truth value

- **Where:** `_ct_pairs` → `_f` → `_value` (findings.py:138-153: a truth value or a lower-case category is taken
  whatever the quantity's unit). Claims: Д-202, `phase5.md:385-386`, the `_ct_pairs` docstring (findings.py:505-507),
  the `tad_sites` row of findings.yaml.
- **Failure scenario (in memory, research fixture):** parallelism 17-16 `md_angle_difference_deg: "wide"` → value
  `'wide'`, unit `deg`, with `sign=…`, `problems() == []` (file accepted); `True` → value `True` deg; site 17-16 level
  `"4": "wide"` / `True` → taken, unit mm; interdental `contact_to_crest_mm: "wide"` → taken. Only a dict or a list is
  `value_not_taken`. Latent (dental-ct's code writes a number or null there) and the same for every dental-ct value
  (`_ct_f`): the code is old, the new claim is not true of it.
- **Fix:** for a quantity with a unit take only a finite number (else `value_not_taken` with a code), or narrow the
  words to "a table or a list where a number belongs".

### RC5C-05 — minor — a site's suspicion now goes with levels dental-ct left out for another reason

- **Where:** `findings.py:564` (`suspicion` on every level without a number).
- **Scenario:** research fixture, site 42-41: levels 2 and 4 `below_resolution` (dental-ct's cause of
  `suspicion`: `distance(…, contact=True)`), levels 6 and 8 `dependency:roots_at_level` - all four carry
  `suspicion=possible_contact`; level 8 reads «possible contact» where dental-ct found too little root to measure.
- **Fix:** the suspicion with a level whose own reasons hold `below_resolution`, and with the verdict; another level
  says its own reason alone.

### RC5C-06 — minor — Д-199 stops at three rows: dental-ct's eruption classes still enter whatever their class, though dental-ct flags them only inside an «unerupted» flag

- **Where:** `findings.yaml:44-45` (no `flagged`); dental-ct `findings.py:309-319` (an eruption flag only where `status`
  holds; Winter's class and Pell-Gregory's depth only as words in it), `structures.py:166-196` (both computed for every
  third molar beside its second molar).
- **Scenario (in memory, full case):** 38's eruption verdicts enabled, `status` null (dental-ct flags nothing),
  `winter: vertical`, `pell_gregory_depth: A` → O-11's draft list: 2 items. Pell-Gregory's depth is a graded verdict
  (A/B/C); Д-199's bold rule says only a result its module flags enters. Latent; Д-166 keeps it on purpose.
- **Fix (the user's decision):** `flagged: []` on both rows, or record why Д-166 overrides Д-199 for them.

### RC5C-07 — minor — a third molar's eruption classes rest on its second molar, which the Д-201 gate does not weigh

- **Where:** `lenses/__init__.py:196-202` (`_named_teeth`: `molar=` only); dental-ct `structures.py:166-196` (Winter's
  angle against x7's axis, the depth against x7's crown tip and CEJ).
- **Scenario (reasoned, not run):** a numbering check limits 37 alone (`qa_limited:numbering_check`, pipeline.py:227-236,
  names single teeth) → 37's values held, 38's Winter class and depth - measured against the tooth numbered 37 -
  shown. Rule 3.6 withholds a whole quadrant, so only a numbering check splits them.
- **Fix:** name the second molar with these verdicts (a code) and let `_named_teeth` weigh it, or record the exception.

### RC5C-08 — minor — words

1. B-4 reads dental-ct's thin-bone verdict (`brackets.yaml` B-4; findings.yaml row `[O-9, B-4]`), but brackets.md's
   B-4 findings cell, `phase5.md:397` and the glossary's `lens_q_bone_torque_expansion` do not name it.
2. PLT-H13 (`hazards.csv:14`) credits test_findings with "a site outside the alveolar process said"; test_lenses holds
   it (B-3's `not_in_v1`).
3. `phase5.md:7` lists lens 3's decisions as Д-196…Д-198 only.
4. The pair-level `interdental.<a>-<b>=no_entry` (Д-202) is new in A-2; aligners.md's A-2 names only a jaw with no
   entry, and §10 says "the interdental findings as before".

**Fix:** reword.

### RC5C-09 — minor — "held by a test and a deliberate breakage" claimed before the run

- **Where:** `decisions.md:801-803` ("Every finding is fixed and held by a test and a deliberate breakage").
- **What:** R5C-10 and R5C-11 are words; R5C-12's coordinate claim is held by nothing (RC5C-01); the breakage run of
  lens 3's 65 entries has not run (STATUS.md: "the breakages … are under way"; `/tmp/p4scratch/bk6` holds lens 2's run
  only). Brief rule 4: a check not run is "not run".
- **Fix:** say which findings a breakage holds; record the run's result once run.

Outside this scope, seen while checking the machine's runs: `/tmp/p4scratch/bk6/lens2_py.txt` (lens 2's breakage run)
ends `108 of 110 caught` with two NOT CAUGHT - "lens: a planner file's teeth by numbers its study's analysis withholds"
and "lens spec: the planner's envelope without the scan's link". Not re-checked here.

## Checked and found sound

- `flagged`/`listed`/`named` with the papilla's two rows: only the specific row has `values` and `flagged`; the generic
  `interdental:verdict:*` row stays a catch-all (no values, no flag → Д-166). The papilla's results are now only
  low/moderate/high (stricter than before; dental-ct writes nothing else, bone.py:386-388).
- `missing_not_assessed` read right: only `ct_analysis.v0.2` maps to `cbct_analysis` and requires `inventory`; the
  blocked result (the only one without an inventory, so `inventory=null`) is `whole_result_blocked` and excluded;
  codes `missing_<jaw>=out_of_fov` / `dependency:teeth_<jaw>` as dental-ct writes them (findings.py:80-102).
- "Once for the case" fits the case's layouts: the synthetic case's per-jaw scan studies give no jaw reason; a one-jaw
  visit (fov scan-moved) beside a two-jaw visit says nothing, each study's values shown with its day; refusals said
  only in a study with another accepted result (no duplicate with the per-study loop); dental-seg's `jaw` is upper or
  lower by its schema; the page writes a reason without a study key (viewer.js:625). States: `partly_seen` only where
  values are shown; no lens failure on 15 synthetic variants and 3 phantoms.
- The Д-201 gate holds back the jaw widths and differences whose `molars` hold a withheld number, counted as values,
  and only those of the transverse table.
- Lens 1 and lens 2, HEAD vs working tree, compared by content on 5 cases (full, small_field, fused, germ, fov): the
  only differences are the decided ones - the `jaw=upper` reasons (fov, small_field), `molar=16/26` on the upper
  widths, small_field's `thickness_below_crest.9.0=no_entry`.
- Breakage list: 414 entries, unique names, every find text exactly once, every `.py` replacement compiles; the 65
  lens-3 entries read one by one against their named tests: all caught (two verified by running).
- Privacy: no date, card number, raw file name or identifier in the new code, tests or documents.

## Commands run and their outputs

```
$ git -C /home/claude/dental_os log --oneline -1; git status --short | wc -l
33e7646 viewer: lens 2 - the aligner lens on the page, one lens asked for at a time
22            (20 M + 2 ??; the same at the end, no new untracked file)

$ python -I scripts/fov_view.py fov      # copy of /tmp/p5cache/fov/case, manifest.refresh, three lenses
dental-ct:1 cbct_analysis … mna {'upper': ['missing_upper=out_of_fov']}; dental-seg:1 scan-moved lower; :2 scan-right lower; :3 scan-right upper
O-8 partly_seen 33 11 ('module_cannot','cbct-f',['jaw=upper','missing_upper=out_of_fov']) … O-9…O-12 likewise; O-13 none
A-2 partly_seen 8 8 (jaw=upper …); A-3 not_assessed: link_not_ready …:lower…, module_cannot center_of_resistance=null; A-4: envelope_mm=dependency:crest
B-1 partly_seen 55 0 … ('module_cannot','cbct-f',['jaw=upper','missing_upper=out_of_fov']); B-2 16 8; B-3 21 7 (+ not_in_v1); B-4 not_assessed
$ python -I scripts/fov_view.py germ
withheld [41, 42, 43, 44, 45, 47]; B-1 held 30; B-2 held 10 not_given 10; B-3 held 13 not_given 8; B-4 partly_seen 3 0, held_not_given 6, transverse.lower=not_given
$ python -I scripts/variants.py          # 15 synthetic variants × 3 lenses
no FAILED; jaw reasons only on small_field (jaw=upper) and one-jaw scans (no_result jaw=<other>, O-4…O-7, A-1, A-2, B-1)

$ python -I scripts/m_check.py           # the script's data part exec'd in memory, nothing applied
entries 414 names unique True not exactly once []
lens-3 section (non-page) entries: 65

$ python -I scripts/malformed.py         # RC5C-04
parallelism='wide' -> value 'wide' unit deg nulls None | problems []
parallelism=True -> value True unit deg nulls None | problems []
parallelism={'value': 0.4} -> value None … value_not_taken | problems []
tad level 4='wide' -> value 'wide' unit mm | problems [];  tad level 4=True -> value True unit mm
interdental contact_to_crest='wide' -> value 'wide' unit mm;  =True -> value True unit mm

$ git archive HEAD packages/dental-case/src | tar -x -C /tmp/recheck5c_copy/head
$ python -I scripts/compare_views.py work; PYTHONPATH=<head>/src python scripts/compare_views.py head; python -I scripts/diff_views.py
dentalcase from /tmp/recheck5c_copy/head/packages/dental-case/src/dentalcase/__init__.py   (HEAD run)
== fov orthodontics O-8…O-12, aligners A-2: reason + ["module_cannot", ["jaw=upper","missing_upper=out_of_fov"], "cbct-f" …]
== full/fused/germ orthodontics O-12: transverse widths + ["molar=16","molar=26"]
== small_field O-8…O-12, A-2: + jaw=upper; O-9: + "thickness_below_crest.9.0=no_entry"
(nothing else differs)

$ python -I - (transverse tables of the phantom runs)          # RC5C-03
fused/case/modules/cbct-a/dental-ct-run-1.json {'upper': ['inclination_deg', 'intermolar_crown_width_mm', 'molars']}
germ/case/modules/cbct-g/dental-ct-run-1.json {'upper': ['inclination_deg', 'intermolar_crown_width_mm', 'molars']}
fused O-12/B-4 partly_seen: crown width 50.9 + inclinations; reasons: module_cannot ['transverse.lower=not_given']
germ  O-12/B-4 likewise (+ module_blocked numbering_withheld=41…47, held_not_given 6)

$ python -I - (fov planner files)                                # RC5C-02
dental-ct:4 …/with-scan-moved/… teeth ['31','32','33','37','38','41','42','43','44','45','47'] not_assessed {}
dental-ct:6 …/with-scan-right/… teeth (the same) not_assessed {}

$ python -I - (R5C-01 demonstration, full case in memory)
patched {'interdental:verdict:papilla_risk': 23, 'root_proximity:verdict:proximity': 23, 'tad_sites:verdict:suitability': 21}
brackets approved 44 0 / aligners approved 23 0 / one critical -> approved 44 [('B-2', 'proximity')]
$ python -I - (eruption classes, full case in memory)            # RC5C-06
O-11 items: [('O-11', 'pell_gregory_depth'), ('O-11', 'winter')] approved 3
$ python -I - (research site 42-41)                              # RC5C-05
tad_sites:inter_radicular_mm:6 None ['suspicion=possible_contact'] ['inter_radicular_mm.6=dependency:roots_at_level']
tad_sites:inter_radicular_mm:8 None ['suspicion=possible_contact'] ['inter_radicular_mm.8=dependency:roots_at_level']

# copy of the package at /tmp/recheck5c_copy/work (src, tests with data linked, scripts identical)
$ PYTHONPATH=<copy>/src python -c "import dentalcase; print(dentalcase.__file__)"  -> the copy
$ python -I -c "from dentalcase.adapters import code; print(code('axis', [-12.31, 4.5, 6.7]))"
axis=_-12.31__4.5__6.7_
$ pytest tests/test_findings.py tests/test_lenses.py -k "axis_crown_tip_and_envelope or gives_the_inputs_of_a_fixed_appliance"
2 passed, 126 deselected            (control)
  (coordinates put into the axis/crown-tip code)  example finding codes: … True ['axis=_-0.0237__-0.266__-0.9637_']
2 passed, 126 deselected
$ pytest tests/test_findings.py -q -x  -> 66 passed in 15.31s     (same breakage)
$ pytest tests/test_lenses.py -q -x    -> 62 passed in 59.22s     (same breakage)
  (copy restored, cmp identical)
$ m_check.py apply "findings: a level's own reasons not read" + pytest tests/test_findings.py -q -x
tests/test_findings.py:1023: AssertionError / 1 failed, 54 passed in 13.45s
$ m_check.py apply "findings: an envelope level dental-ct gives taken without its reasons" + same
tests/test_findings.py:1045: AssertionError / 1 failed, 54 passed in 12.82s
  (copy restored, cmp identical)

# the working tree, the prompt's command
$ cd packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/recheck5c_pt
66 passed in 15.51s
$ … tests/test_lenses.py -k "jaw or graded or molar or bracket or width"
15 passed, 47 deselected in 25.94s
```

**Not run:** the full package and repository suites, the rest of `tests/test_lenses.py` on the working tree (it ran
whole only on the copy with my RC5C-01 breakage: 62 passed), `test_serve.py`, `test_build.py`, the browser tests (the
lens-3 page test among them), the breakage script; RC5C-02's state after a clinician's confirmation and RC5C-07 are
reasoned from the code.

**Counts:** R5C — fixed 13, partly 1 (R5C-12), not 0. New findings — critical 0, major 4 (RC5C-01…04), minor 5
(RC5C-05…09).
