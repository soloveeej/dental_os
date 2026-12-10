# Review R5F — lens 5 (prosthodontics), uncommitted working tree vs HEAD

Reviewer: an independent agent, read-only on `/home/claude/dental_os`. Every reproduction ran in my own copies
(`/tmp/r5f/packages/...`, `/tmp/r5f/brkroot/...`) with
`PYTHONPATH=<copy>/packages/dental-case/src:<copy>/packages/dental-face/src`, `DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache`
(read only: the cached germ, fused and fov cases were copied, then built again by the code under review with
`manifest.refresh`, schema 0.12.0). The browser tests were not run (as instructed): every claim about the page below is
"not run". Scripts: `/tmp/r5f/scripts/repro.py <letter>`, `germ_check.py`, `ct_length.py`, `brk_run.py` (deleted with
`/tmp/r5f` at the end; their outputs are quoted here).

The working tree moved while I reviewed it: my copies were taken at 02:33 and 02:57 (EET); at 03:03:52
`tests/test_findings.py` (a number planted under tooth 16's mark) and `scripts/breakages_phase5.py` (the entry "the
interalveolar distance not said") changed - both address points below (R5F-07, and the entry noted in the breakage
table), and I re-checked both on the new files. No source file of the platform changed after my copies (final
`diff -r` of my copy against the working tree: identical).

Lens 5's own tests, run first:

```
$ pytest -p no:cacheprovider --basetemp=/tmp/r5f/pt tests/test_lenses.py tests/test_findings.py -k "prosthodontic or crown_root_and_bone or restorations_are_read or kennedy or preparation_is_said or each_row_of_the_findings_contract"
11 passed, 154 deselected in 18.12s
```

Whole files in the copy: `tests/test_findings.py` 82 passed (23.8 s); `tests/test_lenses.py` 83 passed (81.5 s).

---

## Findings

### R5F-01 — critical — P-1 shows dental-ct's absences in a segment whose numbering it withholds (Д-168 broken by the new question)

Files: `src/dentalcase/lenses/prosthodontics.yaml:20` (P-1's CBCT source reads `inventory:missing`,
`inventory:third_molar_absent` through `_answer`), `src/dentalcase/lenses/__init__.py:218-226` (`_rests_on_quadrants`:
only an implant site rests on its quadrant) and `:487-492` (the `gone` gate).

What is wrong: lens 5 is the first `_answer` question that reads dental-ct's inventory absences. `_answer` holds a
finding back only by its own numbers (`held`: the teeth dental-ct marks), its `RESTS_ON` codes, or a quadrant it rests
on (`_rests_on_quadrants`, implant sites only). An absence has no number dental-ct marks - the tooth is not in its
table - so a tooth dental-ct says is missing in a segment whose numbering it withholds (rule 3.6) is shown by number.
O-16 holds exactly these absences back (`_inventory`, `held_segments = {_quadrant(t) for t in held}`, line 639; Д-168,
the test `test_a_tooth_dental_ct_says_is_missing_in_a_segment_whose_numbers_it_withholds_is_held_back`), and P-1 itself
holds back the *site* of the same 46 (quadrant rule, Д-215) while it shows "46 missing" beside it. The same absences
are not held in a jaw one of whose numbers a numbering check limits (Д-220) or a jaw dental-ct left partly unnumbered
(Д-215(b)), both of which lens 4 applies to sites. The spec says P-1 shows these as "lens 1's findings" and "never by a
number dental-ct withholds or limits"; no lens 5 test uses the germ phantom.

Evidence (germ phantom, `repro.py A`):

```
dental-ct numbering_withheld: [41, 42, 43, 44, 45, 47]
O-16 dental-ct rows not present: [(18, 'third_molar_absent'), (28, 'third_molar_absent'), (34, 'missing'), (35, 'missing'), (36, 'missing')]
P-1 shows: [('inventory:missing', 34), ('inventory:missing', 35), ('inventory:missing', 36), ('inventory:missing', 46), ('inventory:third_molar_absent', 18), ('inventory:third_molar_absent', 28), ('inventory:third_molar_absent', 48)]
P-1 holds: [('module_blocked', 1)]          # the site of 46 only
P-1 shows site of 46? ['inventory:missing']
```

Fix: make an absence rest on its quadrant's numbering as a site does - e.g. `_rests_on_quadrants` adds the quadrant of
an `inventory:missing` / `inventory:third_molar_absent` finding of a tooth (Д-168), which also brings the numbering-check
jaw (Д-220) and the unnumbered-label (Д-215(b)) holds; a test of P-1 on the germ phantom (46 and 48 held and counted,
34-36, 18, 28 shown); a breakage entry that removes the new rule.

### R5F-02 — critical (brief rule 4: an invented clinical definition) — the interalveolar distance is defined, without a source, in the page's words

Files: `src/dentalcase/glossary.yaml:629` (`lens_nv_interalveolar_distance`, uk and en, shown on the page),
`:624` (`lens_q_interalveolar_distance` meaning), `docs/lenses/prosthodontics.md:20` (P-3), `docs/decisions.md:877`
(Д-222), `docs/phase5.md:515-516, 535`.

What is wrong: the page tells the clinician «міжальвеолярна відстань: жоден модуль її не вимірює (потрібні обидві
щелепи у звичному змиканні)» / "(it needs both jaws in habitual occlusion)", and the spec and the glossary define the
quantity as "the distance between the ridges with the jaws in occlusion". Both are clinical definitions with no
source (none is named anywhere in the change), and they are contestable: the arches this question matters most for
are edentulous, which have no habitual occlusion to be "in"; where the reference jaw relation comes from is exactly the
"definition with its source" the same row says is missing. The brief: «Вигаданий … клінічне визначення … — критична
помилка, гірша за «не знаю»»; CLAUDE.md rule 6. The lens's own answer ("no module measures it") needs no definition.

Evidence (glossary as loaded by the code):

```
lens_nv_interalveolar_distance | міжальвеолярна відстань: жоден модуль її не вимірює (потрібні обидві щелепи у звичному змиканні) | interalveolar distance: no module measures it (it needs both jaws in habitual occlusion) | Lens 5, P-3: a value from two jaws registered in habitual occlusion would be a new requirement (brief 6)
lens_q_interalveolar_distance | ... | Question P-3: not in v1 - no module measures the distance between the ridges with the jaws in occlusion
```

Fix: words that define nothing - «міжальвеолярна відстань: жоден модуль її не вимірює; її визначення з джерелом -
нова вимога (затверджує користувач)» / "no module measures it; its definition with a source is a new requirement" - in
the glossary, the spec, Д-222 and section 12; ask the user for the definition and its source.

### R5F-03 — major — dental-seg's surveying is said as the platform's own omission («платформа не просила модуль про це значення»)

Files: `src/dentalcase/lenses/__init__.py:562-569` (`unasked`: every dental-seg null code ending `=not_requested`
becomes the platform's reason `not_requested`), `src/dentalcase/glossary.yaml:598`, `docs/phase5.md:513`,
`tests/test_lenses.py:1896`.

What is wrong: `not_requested` was made the platform's reason for one case (Д-194: the crown meshes, an option of
dental-seg's command - `--crowns` - that the platform's step does not pass). dental-seg writes the surveying null with
`not_requested` in every document (`packages/dental-seg/src/dentalseg/document.py:92-95`, `edentulous_unknown()`), and
its command has no option that computes or requests a surveying (no `survey`/path-of-insertion argument in
`dentalseg/cli.py`; no code computes it: `grep -rn survey src/dentalseg/*.py` finds only `document.py`). So every scan
in P-1 says the platform did not ask for a value the platform cannot ask for - a false reason (H13) that points at a
remedy that does not exist. The same mapping catches any other dental-seg part null with `not_requested` (a
preparation's undercut map - lens 5's own test builds one, `tests/test_findings.py:1825` `"undercut_map": "not_requested"` -
or the Kennedy override, whose null reason in dental-seg's own example is `not_requested`). The lens test asserts the
code but not under which reason, so it holds the defect.

Evidence (`repro.py B`, the full synthetic case; the same on the germ and fused phantoms):

```
[{'reason': 'not_requested', 'codes': ['edentulous.surveying=not_requested'], 'study_key': 'scan-upper', ...},
 {'reason': 'not_requested', 'codes': ['edentulous.surveying=not_requested'], 'study_key': 'scan-lower', ...}]
words: платформа не просила модуль про це значення | the platform did not ask the module for this value
```

and any dental-seg part with its own `not_requested` (`repro.py B2`: the full case's tooth 41 preparation given the
null reason `not_requested`):

```
[('not_requested', ['preparation=not_requested'])]          # P-5
```

Fix: restrict the platform's `not_requested` to the codes of the options its step does not pass (a list:
`crown_mesh=not_requested`, `mesh=not_requested`), and say every other dental-seg `not_requested` as the module's
(`module_cannot`, its code verbatim); a test that P-1's surveying is under `module_cannot`.

### R5F-04 — major — a tooth's bone values without a crest: dental-ct's reason is in the file and is not read; the docs say it gives none and request it (ЗК-38(b))

Files: `src/dentalcase/findings.py:441-450` (the per-tooth loop reads marks for the key alone),
`src/dentalcase/lenses/prosthodontics.yaml:45` (P-4 does not read `bone`), `docs/lenses/prosthodontics.md:21`,
`docs/phase5.md:505-506`, `findings.yaml:36-38`, `docs/decisions.md:880` (ЗК-38(b)), `docs/hazards.csv` PLT-H06.

What is wrong: where dental-ct finds no crest it writes none of `root_in_bone_mm`, `cej_to_crest_mm`,
`bone_support_pct`, and its pipeline puts the reason on the same tooth:
`packages/dental-ct/src/dentalct/analysis/pipeline.py:131-136`

```python
    for f, t in teeth.items():
        fr = frame_for(frames, f)
        if fr is None or t.get("_crest_t") is None:
            if opt["bone_profile"]:
                set_na(t, "bone", "dependency:occlusal_plane" if fr is None else "dependency:crest")
            continue
```

The platform says each value `<q>=no_entry` and the docs say "with no reason" / ask dental-ct for one. On both phantoms
the platform runs dental-ct on, every tooth has no crest, so P-4 shows no root-in-bone, CEJ-to-crest or bone-support
value of any tooth and gives the weaker reason everywhere. The same holds for a jaw without a plane
(`dependency:occlusal_plane`: `root_in_bone_mm` is not in dental-ct's `FROM_FRAME`, so it is not written and has no key
of its own), which the docs do not mention.

Evidence (`repro.py C`, the germ phantom's real analysis):

```
dental-ct tooth 11: crest None | root_in_bone_mm in file: False | not_assessed: {'bone': ['dependency:crest']}
tooth:root_in_bone_mm -> ['root_in_bone_mm=no_entry']
tooth:cej_to_crest_mm -> ['cej_to_crest_mm=no_entry']
tooth:bone_support_pct -> ['bone_support_pct=no_entry']
bone -> ['bone=dependency:crest']
P-4 codes: ['bone_support_pct=no_entry', 'cej_to_crest_mm=cej_not_found', 'cej_to_crest_mm=no_entry', 'cej_to_crest_mm=restoration_covers_cej', 'root_in_bone_mm=no_entry']
P-4 reads 'bone'? False
```

Fix: carry the tooth's `not_assessed.bone` reasons with each of the three values when dental-ct does not write them
(`bone=dependency:crest`, `bone=dependency:occlusal_plane`, beside `no_entry`); correct the spec, section 12, the
contract rows and PLT-H06; drop ЗК-38(b) or reword it (a reason per key rather than per block).

### R5F-05 — major — dental-seg's Kennedy class is shown without the assumption it is estimated under

Files: `src/dentalcase/findings.py:1101-1112` (`code("assumptions", len(assumptions))`),
`docs/lenses/prosthodontics.md:18` ("the number of its assumptions - their words never"), `findings.yaml:140`,
`docs/decisions.md:878`.

What is wrong: dental-seg reports the class as `estimated` *with its assumptions stated* - its own mitigation of its
hazard H18 "Kennedy class or surveying presented as definitive … wrong removable partial denture design"
(`packages/dental-seg/docs/risk_register.md:26`: "estimated status; stated assumptions; override field"). Its example
assumption is the one that changes the class ("Applegate rules applied; unreplaced missing third molars ignored"). The
platform keeps only their count, so the class reaches the page without the condition it holds under; brief 5.7 has a
module's caveats stand with its data, and the platform already carries module words as screened lines where a
module's statement qualifies a value (dental-ceph's norm source and notes, Д-153, Д-171; dental-ct's verdict words,
Д-165). No reason for dropping them is recorded.

Evidence (`repro.py H`, dental-seg's own example block through the extractor):

```
dental-seg writes: {'class': 'IV', 'modifications': 1, 'status': 'estimated', 'assumptions': ['Applegate rules applied; unreplaced missing third molars ignored'], 'override': None, 'null_reasons': {'override': 'not_requested'}}
the platform's finding: {'value': 'IV', 'source_status': ['modifications=0', 'status=estimated', 'assumptions=1', 'override=null'], 'verdicts': [], 'evidence': []}
assumption's words anywhere in it: False
```

Fix: carry the assumptions as screened lines (`_lines`) with the finding (a field for a module's words on a finding,
or a verdict-like entry with `text`, as dental-ceph's rule note), shown beside the class; a test with dental-seg's
example assumption. (The override's own null reason `not_requested` is also dropped: see R5F-15.)

### R5F-06 — major — a crown tip's distance to a plane borrowed from the opposing jaw is shown whatever the CBCT's mandible state (H15)

Files: `src/dentalcase/lenses/prosthodontics.yaml:31-32` (P-2's dental-ct source: no gate), `docs/hazards.csv`
PLT-H15.

What is wrong: where a jaw has fewer teeth than `min_teeth_plane` dental-ct measures its teeth against the *opposing*
jaw's plane (`frame.py:139-148`, `frame_for`: the other jaw's origin and normal) and only limits the values
(`teeth.py:331-336`, `dependency:frame_<jaw>`). `tip_to_occlusal_plane_mm` is then the distance of one jaw's tooth from
the other jaw's plane - a relation between the jaws, set by where the mandible was in that CBCT. Brief 5.3 / H15:
«Оклюзійні величини беруться лише з дослідження, заявленого як звичне змикання». P-2 shows it from any CBCT; in the
synthetic and demo cases the CBCT's mandible state is `unknown`. A jaw with few teeth is precisely the prosthodontic
case, and P-2's own comment reads this value for "a tooth grown into a gap opposite". (The angles of lenses 1, 3 and 4
read with a borrowed plane have the same gap - pre-existing.)

Evidence (`repro.py G`: the full case, its CBCT `unknown`; a lower tooth's tip given dental-ct's borrowed-plane marks):

```
parser problems: []
shown: [(31, -21.4, ['sign=positive_beyond_the_plane_towards_the_opposing_jaw', 'limited.tip_to_occlusal_plane_mm=dependency:frame_lower', 'limited.tip_to_occlusal_plane_mm=param_pending:min_teeth_plane'])]
P-2 reasons: []
study mandible_state: unknown
```

Fix: hold back (counted, `mandible_state_not_habitual`) every value of a study not declared in habitual occlusion
whose codes carry `dependency:frame_<jaw>` - a gate on the finding's codes, since `occlusal` matches quantities only;
apply it to every lens's dental-ct sources; a test and a breakage.

### R5F-07 — major (fixed in the working tree at 03:03:52, verified) — a breakage of lens 5 was not caught: "findings: a value from a CEJ dental-ct only estimates taken"

File: `scripts/breakages_phase5.py` (block "lens 5", its 5th entry), `tests/test_findings.py`
`test_dental_cts_crown_root_and_bone_values_and_crown_tip_are_read_tooth_by_tooth`.

What was wrong: the entry replaces `None if na else v` by `v` in the per-tooth loop. dental-ct's `set_na` writes `null`
under every `not_assessed` mark, so on every fixture the file's value is already null and nothing changes; no test put a
number under a `not_assessed` mark for these eight values (Д-152: a mark nulls a value whatever the file holds).

Evidence (the entry run against its listed tests in my copy of the tree as it was at 02:57):

```
4 findings: a value from a CEJ dental-ct only estimates taken -> 82 passed in 22.38s      (NOT CAUGHT)
```

After the working tree's change of 03:03:52 (tooth 16 given `root_length_mm = 12.3` under its mark), the same entry:

```
tests/test_findings.py:1660: in test_dental_cts_crown_root_and_bone_values_and_crown_tip_are_read_tooth_by_tooth
    assert planted["value"] is None and planted["_nulls"]["value"]["codes"] == [
E   assert (12.3 is None)
1 failed
```

Nothing left to fix but recording the run (a run not made is not claimed).

### R5F-08 — minor — `basis=cej_to_the_coronal_end_along_the_axis` is not what dental-ct computes

Files: `src/dentalcase/findings.py:285`, `findings.yaml:34`, `docs/lenses/prosthodontics.md:21`, Д-224(b).

What is wrong: dental-ct's crown length is `length_mm - cej_t`, and `length_mm = t2.max() - min(0.0, t2.min())`
(`packages/dental-ct/src/dentalct/analysis/teeth.py:90, 96, 301`): the tooth's extent from its most apical voxel when
that lies below the apex point (the mean of the apices), not from the apex. The crown "from the CEJ to the coronal end"
is therefore overstated by `-t2.min()`, and so is the ratio's numerator. Д-224(b) says the definitions were "read from
its code, not recalled".

Evidence (`ct_length.py`: dental-ct's own `raw_geometry` on the cached phantom):

```
11 n_roots 1 t2.min -0.25 t2.max 23.13 length_mm 23.38 apex->coronal end 23.13
16 n_roots 3 t2.min -0.29 t2.max 15.28 length_mm 15.57 apex->coronal end 15.28
17 n_roots 3 t2.min -0.34 t2.max 17.73 length_mm 18.07 apex->coronal end 17.73
26 n_roots 3 t2.min -0.21 t2.max 19.13 length_mm 19.33 apex->coronal end 19.13
```

Fix: `basis=tooth_length_less_root_length` (dental-ct's `length_mm`, from its most apical point or the apex, less the
apex-to-CEJ length), the same words in the contract and the spec; a test that checks the bases against the fixture's
own numbers (R5F-09).

### R5F-09 — minor — the definitions are held by a tautology, never against dental-ct's numbers

File: `tests/test_findings.py:1645` (`assert FD.CT_TOOTH_MEANING == {…}`).

What is wrong: the test compares the constant with a literal copy of itself; the per-tooth assertion compares each
finding's codes with the same constant. The two definition breakages ("the CEJ above the crest said without its sign",
"the bone support said as the root in bone over the root") are caught only by that copy (verified: the failure is at
line 1645, `Differing items: {'cej_to_crest_mm': [...]}`). A wrong definition copied into both - R5F-08 - passes. The
fixture carries what a real check needs: `cej.height_mm`, `crest.height_mm`, `length_mm` per tooth, and the relations
hold on all 27 teeth of the research fixture (my check: `root_length == cej.h`, `crown_length == length - cej.h`,
`root_in_bone == min(crest.h, length)`, `cej_to_crest == cej.h - crest.h`, `bone_support == 100·min(crest.h, cej.h)/cej.h`:
0 mismatches).

Fix: assert those relations tooth by tooth (and the sign: `cej_to_crest_mm > 0` exactly where `crest.h < cej.h`).

### R5F-10 — minor — a restoration's teeth that are no list are dropped in silence; the restoration is then shown past a withheld number (fails open)

Files: `src/dentalcase/findings.py:761, 783-786` (`_fdi_list`), `tests/test_findings.py:1713-1725` (line numbers of the tree after 03:03; 1706-1718 before),
`docs/decisions.md:879` (Д-224(d)), `docs/phase5.md:548`.

What is wrong: `touches_teeth`/`abutments` that are not a list, or entries that are no integer of the range (`"36"`,
`36.0`), are dropped without a word, and the finding is shown with fewer numbers than it rests on - the `RESTS_ON` gate
cannot hold what it never sees (Р-14: what the platform cannot read fails closed). Д-224(d) and section 12 claim "a
restoration's teeth that are no list - each refused or said, never dropped in silence"; the test asserts the silent drop
(`"touches_teeth": [35, 7, True, "36"]` -> `["implant=2", "touches_tooth=35"]`, `"touches_teeth": 36` ->
`["implant=3"]`), so the breakage "a restoration's teeth that are no list read as one" is caught only because the test
pins the defect (verified: failure at that assertion, line 1718 before the 03:03 change, 1725 after).

Evidence (`repro.py E`, `E2`):

```
crown: [({'kind': 'tooth', 'fdi': 16, 'namespace': 'dental-ct'}, [], True)]      # touches_teeth "15,16,17"
implant: [(['implant=1'], True, ...)]                                            # touches_teeth [36.0, "37"]
problems: []
as extracted from a well-formed file: ['touches_tooth=15', 'touches_tooth=16', 'touches_tooth=17'] -> shown in P-1: False   (17 withheld)
as extracted from touches_teeth='15,16,17': [] -> shown in P-1: True
```

Fix: a `touches_teeth`/`abutments` that is not a list of tooth numbers refuses that restoration (`value_not_taken`,
`touches_teeth=not_a_list` / `not_a_tooth_number`); the test asserts the refusal.

### R5F-11 — minor — the docs read more into dental-ct's restorations than its code says

Files: `docs/lenses/prosthodontics.md:18`, `docs/phase5.md:494-497`, `findings.yaml:104, 106`,
`src/dentalcase/findings.py:731-740` (docstring), `docs/decisions.md:878, 880`.

What is wrong: (a) "one on no tooth (an implant's crown)" / "a crown that touches no tooth (an implant's)": dental-ct
makes no such statement; a crown's ring counts only numbered labels (`np.isin(neigh, L.PERMANENT_FDI + L.DECIDUOUS_FDI)`,
`analysis/findings.py:56`), so a crown on a tooth dental-ct left as one unnumbered label also touches no tooth - or is
assigned to a numbered neighbour it touches; (b) "dental-ct gives it [an implant] no tooth number": its code writes
`on_tooth` for an implant that touches any tooth (`analysis/findings.py:62-65`, before the implant branch), which the
platform drops without a word (`findings.py:770`) - section 12 itself says so ("for an implant only the tooth it touches
most"); (c) "the tooth sharing by far the largest surface": the code takes `argmax` of ring-voxel counts, no "by far".

Fix: say what the code computes: a crown with no numbered tooth in its ring, an implant's `on_tooth` read or said as
not read (`on_tooth=<n>` is already in `RESTS_ON`), "the tooth with the most voxels in its ring".

### R5F-12 — minor — "a tooth grown past the plane towards a gap opposite is read here"

Files: `docs/lenses/prosthodontics.md:19` (P-2), `src/dentalcase/lenses/prosthodontics.yaml:31`.

What is wrong: an unsourced clinical reading of a geometric value. dental-ct's value is the tip's signed distance to a
plane fitted (robustly) through the jaw's own crown tips (`frame.py:80-107`), one CBCT tells no growth, and with a
borrowed plane (R5F-06) the value measures the mandible's position. The page does not show the sentence (the glossary
meaning of P-2 does not carry it), so minor - but it is in the specification the user approves.

Fix: drop the clause; "its signed distance to its jaw's occlusal plane as dental-ct gives it".

### R5F-13 — minor — an implant held back by a withheld number still shows its length and diameter under its place

Files: `src/dentalcase/findings.py:772-778`, `docs/decisions.md:878` ("an implant's length and diameter name no tooth and
are not held with it"), `docs/lenses/prosthodontics.md:25-28` ("a restoration … held back").

What is wrong: the spec says the restoration is held back, counted; the code holds only its `restoration:implant`
finding, while `implant=<k>`'s length and diameter stay shown - the page then shows "implant=1: 9.6 mm, 4.2 mm" and
"values held back: 2" for the same implant (Д-163: a value held back is counted, never pointed at).

Evidence (`repro.py K`: the full case's implant given `touches_tooth=37`, 37 withheld):

```
implant finding shown: False
its measurements shown: [('restoration:implant:length_mm', 9.6, ['implant=1', 'basis=extent_along_its_principal_axis']), ('restoration:implant:diameter_mm', 4.2, ['implant=1', 'basis=cylinder_of_its_volume_and_length'])]
held: [('module_blocked', ['numbering_withheld=37'], 2)]
```

Fix: carry the implant's `touches_tooth=` codes on its length and diameter (held with it), or record in the spec that
they are shown on their own and why.

### R5F-14 — minor — controls of lens 5 that no breakage entry breaks

(See the breakage table below for the entries that exist.) Not broken by any entry of the block: P-1's dental-ct `inventory:*` and `implant_site:state`
patterns; P-2's dental-seg planes and the photo's cant; P-4's dental-seg `tooth:restoration` and its verdict patterns
(tests read them; no entry removes them); `needs_declarations` of P-1 (both sources), P-2 (dental-seg, dental-ct) and P-5
(only P-4's CBCT source is broken); `jaws` of P-2, P-4, P-5 and P-1's dental-seg source (only P-1's CBCT source); the
restorations table's `limited` marks (`lim`); dental-seg's own reason for a Kennedy class it does not give
(`kennedy.class=`); the undercut depths (`SEG_UNDERCUT_DEPTHS`); the lens's `layers`; the glossary's other new terms
(`lens_prosthodontics`, `lens_q_*`, `lens_nv_abutments_not_named`, `lens_nv_prosthesis_target_state`); `vocab.SCHEMA` /
`SCHEMA_VERSION` 0.12. And, as R5F-01 and R5F-06 show, two controls the lens should have do not exist.

### R5F-15 — nit — small inaccuracies against dental-ct's and dental-seg's code

- "the roots it counts" (spec P-4, contract): dental-ct writes `n_roots = 1` when it finds no root piece of its size
  (`teeth.py:84-86`) - a default, not a count; worth a word or a request.
- "none, no reason, for a root shorter than its `ratio_min_root_mm`": the code is `root_cej > shortest`
  (`teeth.py:303`) - also none for a root of exactly that length.
- The Kennedy `override`'s own null reason (dental-seg's example: `not_requested`) is not read (`override=null`).
- P-2's photo value "the occlusal plane's cant against the interpupillary line in a smile": dental-photo measures the
  line through the upper canine tips (`smile/frontal.py:421-422`, `ie_13`-`ie_23`; its i18n "canine tip line
  ie_13–ie_23 to the interpupillary line") - say what it measures.
- `_seg_prosthetic` says a malformed `undercut_maps` (no table) or `guide_plane_candidates` (no list) as dental-seg's
  null (`=null`), not as the platform's refusal (its docstring: "A part that is no block, no list or no entry is the
  platform's refusal"); takes any non-null `vibrating_line` as given (`[1, 2]` -> `True`); turns a word in
  `modifications` into a code (`modifications=two`) and counts `assumptions` that are no list as 0 (my probe,
  `seg_robust.py`, no crash in any case) - all unreachable past dental-seg's schema check at intake, so nits.

### R5F-16 — nit — state file, a name, a test gap

- `docs/STATUS.md` says nothing of lens 5 (CLAUDE.md rule 1: the state file before the session ends).
- `lens_prosthodontics` uk «Ортопедія: діагностичні входи»: the brief names it «Ортопедична стоматологія (ортопедія)»;
  «ортопедія» alone is general orthopaedics in Ukrainian - the full term avoids it.
- `test_each_row_of_the_findings_contract_names_every_question_that_reads_it_and_no_other` checks rows against the
  questions, not the converse: a lens pattern that matches no row (a typo) reads nothing and the test still passes (none
  today: my check found no dangling pattern and no overlap its two-way `fnmatch` misses).

---

## The breakage entries of lens 5 (item 6)

`python3 -I scripts/breakages_phase5.py <copy> --check`: 585 breakages, texts found, syntax holds (before and after the
03:03 change). I ran each of the 60 code and data entries of the block "lens 5: prosthodontics" against its own listed
test files in a copy (`/tmp/r5f/brkroot`, whole files, without `-x`, so every failing test is named), and looked at the
failing assertion where the reason was in doubt. The page entry (`viewer.js`, its browser test) was not run.

| # in block | Entry | Result | Caught by | Own reason? |
| --- | --- | --- | --- | --- |
| 0 | restorations not read | caught | fixture contract test, restorations test | yes |
| 1 | crown, root and bone values not read | caught | fixture contract test, crown-root test | yes |
| 2 | value without what it is | caught | crown-root test (per tooth codes) | yes |
| 3 | value without its number's marks | caught | crown-root test (limited.numbering) | yes |
| 4 | value from an estimated CEJ taken | **NOT CAUGHT** (82 passed) on the tree at 02:57; caught after 03:03 | crown-root test, line 1660 | yes, after the change (R5F-07) |
| 5 | bone value not written said without a word | caught | crown-root test | yes |
| 6 | count of roots taken as a category | caught | crown-root test | yes |
| 7 | CEJ above the crest without its sign | caught | crown-root test, line 1645 only | **only by the literal copy of the constant** (R5F-09) |
| 8 | bone support as root in bone over root | caught | crown-root test, line 1645 only | **only by the literal copy** (R5F-09) |
| 9 | table not assessed read as given | caught | fixture contract test, restorations test | yes |
| 10 | crown said by no tooth | caught | restorations test | yes |
| 11 | bridge's abutments not said | caught | restorations test | yes |
| 12 | teeth a restoration touches not said | caught | restorations test, RESTS_ON lens test | yes |
| 13 | restoration's teeth that are no list read as one | caught | restorations test, its implants assertion (line 1718; 1725 after 03:03) | **no**: the test pins the silent drop the entry undoes; the control it names does not exist (R5F-10) |
| 14-18 | implant values; part no list; entry no restoration | caught | restorations test (14 also the fixture test) | yes |
| 19-30 | dental-seg's Kennedy, surveying, landmarks, vibrating line | caught | Kennedy/surveying test (19, 30 also fixture test) | yes |
| 31-36 | preparation, margin, axis, own reasons | caught | preparation test (31 also fixture test) | yes |
| 37-39 | RESTS_ON without touches_tooth / abutment / on_tooth | caught | RESTS_ON lens test | yes |
| 40 | lens not offered | caught | 10 tests | yes |
| 41, 43 | abutments / target state not in v1 not said | caught | main lens test | yes |
| 42 | interalveolar distance not said | caught (13 tests) on the tree at 02:57 | `prosth()`: `lens_failed`, TypeError - P-3's `sources:` left null | **no**, as it was: the lens crashed. Replaced at 03:03 by a source that finds nothing; that one is caught at the P-3 assertion (line 1901, `('module_cannot', ['no_finding']) != ('not_in_v1', …)`) - verified |
| 44 | ceph occlusal plane from any mandible state | caught | H15 lens test | yes |
| 45-51 | P-1 restorations, Kennedy, P-4 declarations, P-1 jaws, P-2 tip, P-5 preparations, P-6 TMJ | caught | main lens test, declarations test, fov jaws test, contract-lens test | yes |
| 52-54 | contract: Kennedy list, crowns row, margin row | caught | Kennedy test; fixture contract test (53: 27 tests) | yes |
| 55 | a row's questions short | caught | contract-lens test | yes |
| 56, 57 | schema: lens entry, restorations name | caught | entry tests; findings tests (57: 27 tests) | yes |
| 58 | build: a case of 0.11 not made again | caught | test_build (0.11 parameter) | yes |
| 59 | glossary: interalveolar words renamed | caught | glossary words test | yes |
| 60 | page: a restoration without its table | not run (browser) | - | - |

Copies restored after every entry (`diff -r` against the working tree: identical but the two files that changed at
03:03).

---

## Checked and found correct

- **dental-ct's restorations against its code** (`analysis/findings.py:35-77`, `pipeline.py:113-116, 286, 291`): a
  connected piece of each class above `restoration_rule.min_mm3`; `touches_teeth` = the numbered labels in a dilated
  ring; `on_tooth` = the label with the most ring voxels; a bridge's `abutments` = labels with at least
  `bridge_abutment_fraction` of the top count; an implant's `length_mm` = extent along its principal axis and
  `diameter_mm` = `2·sqrt((volume/length)/π)` (a cylinder of its volume and length); a crown touching no numbered label
  has no `on_tooth`; a blocked result writes `restorations: {}` and `not_assessed.restorations` - read as one
  `restoration` finding with its reasons (the blocked fixture: `restorations=orientation_unconfirmed`). Volumes and
  centroids are never read (test, and my reading of `_ct_restorations`). A crowned tooth is passed `restored=True`, so
  `restoration_covers_cej` reaches P-4 (seen on every phantom).
- **dental-ct's per tooth values** (`teeth.py:247-341`, `frame.py:65-68`): `root_length_mm = cej_t` (apex to CEJ along
  the axis), the ratio and its `ratio_min_root_mm` null without a reason, `root_in_bone_mm = min(crest_t, L)`,
  `cej_to_crest_mm = cej_t - crest_t` (the sign code is right), `bone_support_pct = 100·min(crest, cej)/cej`, `n_roots`
  given even without a plane, `tip_to_occlusal_plane_mm = JawFrame.height` (the sign code is right); a CEJ it only
  estimates nulls exactly `FROM_CEJ` with `cej_not_found`/`restoration_covers_cej` (root in bone stays, as in the code);
  a borrowed plane limits the `FROM_FRAME` values (`dependency:frame_<jaw>`), no plane leaves them not assessed
  (`dependency:occlusal_plane`); the tooth's numbering marks go with every value. The relations hold on all 27 teeth of
  the research fixture (my check, R5F-09). Research vs clinical mode changes none of these keys.
- **dental-seg** (schema 2.0 `$defs`, `document.py`): the Kennedy block's fields, `status` const `estimated`, classes
  I-IV; the surveying's parts and three depths; 16 landmark names, each a point or a line with confidence and
  provenance; `vibrating_line` always null; `preparation` and `margin_segment` (two points or more, three
  visibilities); its code's writes (state, ridge, Kennedy null `not_implemented_in_this_version`; surveying null
  `not_requested`; landmarks `[]`; vibrating line `not_derivable_from_scan`; preparation null
  `not_implemented_in_this_version`) - section 12 says all of this correctly. The adapter checks every dental-seg file
  against the schema before the extractor runs, so names, visibilities and enums cannot bring free words into a
  quantity or a code; nothing malformed crashes the readers (probe above); no coordinate, file name or free word in any
  code (the tests' regexes and my reading).
- **The lens's gates**: every CBCT and scan source of P-1, P-2, P-4, P-5 has `needs_declarations` and `jaws`; P-2's
  cephalogram has `occlusal: ["measurement:*"]` (test, breakage caught); `RESTS_ON` holds a crown by any tooth it
  touches and a bridge by its abutments or the tooth it sits on (tests; my run on the full case: the crown on 16 held
  with 17 withheld); lens 4's quadrant, numbering-check and unnumbered-label rules apply to `implant_site:state` in P-1
  (germ phantom: the site of 46 held, counted); one module verdict is one item (`_problems` deduplicates by finding id;
  the tooth verdicts are read by P-4 alone); the draft list is `none_approved` on the full, germ and fused cases and an
  enabled short-root verdict enters P-4 only while true (test); P-3 and the three not-in-v1 parts are said, each with
  glossary words in both languages; P-6's source is O-15's, pattern for pattern; dental-seg's numbers are not held by
  dental-ct's withheld numbers, as in lenses 1-4 (separate namespaces: `_withheld_numbers` is dental-ct's alone); a
  failing lens is `lens_failed` and touches nothing (breakage 42 as it was showed it).
- **The contract**: every new row is made by the fixtures or by its named test (the fixture contract test, the bridge
  by `MADE_BY_A_TEST`); its sources are true of the code but for R5F-04, R5F-08, R5F-10 and R5F-11; the `lens` column
  test is right as far as it goes - its two-way `fnmatch` matches the lens's own `fnmatch` of quantities, and my script
  found no lens pattern matching no row and no pair of wildcard patterns it misses (R5F-16 for what it does not check).
- **Privacy**: every code of the new findings passes `_screened_code` in `extract`; tooth numbers, indices, counts and
  enumerated words only; no identifier, date or path.
- **Schema, vocab, build**: case document 0.12.0, 0.11 kept as an earlier schema (`test_build` passes, breakage
  caught), the lens in the entry's enum, `restorations` in the structure names.
- **Words**: the glossary's `lens_q_*` uk terms are the brief's own words for the six questions;
  `lens_nv_abutments_not_named` and `lens_nv_prosthesis_target_state` are true of the modules today (dental-seg's
  requirement PRO-06 plans "abutment candidates"; its schema has none yet). PLT-LENS-07 names test files that exist and
  hold it (`test_page.py` covers the lens's names and not-in-v1 words through `LENS_IDS`). No document claims a run that
  was not made (the breakage run of lens 5 is not claimed anywhere).
- **Tests run**: lens 5's selection 11 passed (before and after the 03:03 change); `test_findings.py` 82 passed,
  `test_lenses.py` 83 passed in the copy.
