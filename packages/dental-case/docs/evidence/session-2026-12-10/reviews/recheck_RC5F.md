# Re-check RC5F — lens 5 (prosthodontics): the fixes of review R5F (R5F-01…R5F-16)

Re-checker: an independent agent, read-only on `/home/claude/dental_os` (`git status --short` identical before and after;
the only command run against the tree itself was `python3 -I packages/dental-case/scripts/breakages_phase5.py <tree>
--check`, which reads each file, compiles the broken text in memory or under a temporary folder and writes nothing).
Everything else ran in copies under `/tmp/rc5f` (deleted at the end) with
`PYTHONPATH=<copy>/packages/dental-case/src:<copy>/packages/dental-face/src` and `DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache`
(read only; its `made_by.json` names the sha256 of the tree's `orchestrate.py`, so no kept case was made again or
removed). HEAD's package for the comparisons: `git archive HEAD packages/dental-case | tar -x` into the copy.

Not run: the browser tests (as instructed - every statement about the page below comes from reading `viewer.js` and the
page test: "not run"); the breakage run (another process runs it) - I tried four breakages of my own in throw-away
copies, quoted where they are used.

## Tests run in the copy

```
pytest -p no:cacheprovider --basetemp=/tmp/rc5f/pt  -q tests/test_findings.py    83 passed in 23.08s
pytest -p no:cacheprovider --basetemp=/tmp/rc5f/pt2 -q tests/test_lenses.py      86 passed in 78.26s (0:01:18)
pytest -p no:cacheprovider --basetemp=/tmp/rc5f/pt3 -q tests/test_case.py        22 passed in 11.41s
pytest -p no:cacheprovider --basetemp=/tmp/rc5f/pt_build -q tests/test_build.py  31 passed in 34.69s
python3 -I scripts/breakages_phase5.py <tree> --check                            630 breakages: texts found, syntax holds
```

The lens-5 block of `breakages_phase5.py` holds 106 entries (630 - HEAD's 524).

## Lenses 1-4: unchanged

The four cases were built with HEAD's package (case document 0.11.0) and with the working tree's (0.12.0): the
synthetic full case (`synthetic.make_case(..., MODALITIES)`) and the germ, fov and fused phantom cases (the cached cases
copied and built again with `manifest.refresh`). Then:

- HEAD's `lenses/__init__.py` against the tree's, on the same (tree) documents: lenses 1-4 identical on all four cases
  (16 of 16 views equal).
- HEAD (its documents and lens code) against the tree (its documents and lens code), each finding id mapped to (result,
  quantity, entity, value, codes): lenses 1-4 identical on all four cases (16 of 16).

So ABSENCES, BORROWED_FRAME, PLATFORM_UNASKED and the new RESTS_ON codes change no output of lenses 1-4 on these cases:
none of them carries a borrowed-plane mark, no question of lenses 1-4 reads dental-ct's absences through `_answer`, and
the only dental-seg `not_requested` lenses 1-4 read is `crown_mesh=not_requested`, still under `not_requested` in A-1
(germ, fused). What they would change on a case with such marks is RC5F-02 and RC5F-03.

## R5F-01…R5F-16

| Finding | Verdict | Evidence |
| --- | --- | --- |
| R5F-01 (critical) absences shown in a withheld segment | **fixed** for what it reported | germ: P-1 shows missing 34, 35, 36 and absent 18, 28 = O-16's rows; holds 46 missing, 48 absent and the site of 46 (`module_blocked`, `numbering_withheld=41…47`, held 3); full, fov, fused: P-1's absences = O-16's. `test_the_prosthodontic_lens_holds_an_absence_with_the_numbering_of_its_segment` and O-16's test pass; the two ABSENCES entries are held by the germ test. The extension the review asked for (a numbering check's jaw, a jaw left partly unnumbered) makes P-1 stricter than O-16 and is untested: RC5F-01 |
| R5F-02 (critical) interalveolar distance defined | **fixed** | `lens_nv_interalveolar_distance` «міжальвеолярна відстань: жоден модуль її не вимірює» / "interalveolar distance: no module measures it"; `lens_q_interalveolar_distance`, spec P-3, Д-222, Д-227, section 12 define nothing; the question is put to the user (Д-227, STATUS). Leftover gloss in a test docstring: RC5F-07 |
| R5F-03 (major) surveying said as the platform's omission | **fixed** | `PLATFORM_UNASKED = {"dental-seg": ("crown_mesh=not_requested",)}`. dental-seg writes `not_requested` for the surveying (`document.py:95`, no option asks), a crown mesh (`:239`, `--crowns`/`--meshes` off), an object's mesh (`:265`, `--meshes`) and the second route (`:180`, `--second-route`); the guard passes `--out`, `--dentition`, `--checkpoint` (`orchestrate.py:65`). The platform makes a finding of the crown mesh alone (`tooth:crown_mesh`, A-1) - no object mesh, no second route - so the list holds every option-not-passed code a finding can carry, and nothing else. Run: P-1's `edentulous.surveying=not_requested` under `module_cannot` on full, germ and fused; no `not_requested` reason in lens 5; A-1's `crown_mesh=not_requested` still `not_requested` |
| R5F-04 (major) a tooth's bone reason not read | **fixed** | `findings.py:447, 453`: a bone value not written carries `bone=<reason>` beside `<q>=no_entry`; the test plants `dependency:crest`. Removing the bone reason alone in a copy: `1 failed, 82 passed` ("Right contains one more item: 'bone=dependency:crest'"). No breakage entry for it (RC5F-05); the spec's "or no plane" half true (RC5F-07) |
| R5F-05 (major) Kennedy class without its assumptions | **fixed** | value the class; verdict `kennedy` (state its status), `assumptions=<n>`, text the assumptions through `_lines`; a class whose assumptions cannot be read refused (`kennedy.assumptions=not_taken`); the verdict dropped with no class (`findings.py:1141`). Everywhere a verdict is read: `_answer`'s `ctx["approved"]` and `_problems` go through `APPROVED`, which has no dental-seg entry - the verdict never makes `rules` approved and never enters a draft list, it is listed in P-1's `verdicts` to be shown; `findings.problems` screens its codes and lines; `case.py` checks no verdict state (schema: any `[A-Za-z0-9_.:+-]{1,60}`); `viewer.js` `findingText` writes `kennedy: estimated`, `assumptions=1` and each line as a notice line (not run: the demo case's dental-seg gives no Kennedy block, so the page test does not show one) |
| R5F-06 (major) value against a borrowed plane from any CBCT | **partly fixed** | Every code the extractor makes of a mark dental-ct writes with `dependency:frame_<jaw>` (tooth keys; `limited.bone` on each bone value, the thin-bone verdict included; interdental, parallelism, TAD sites, eruption) matches the regex: on the full case with its lower jaw marked as dental-ct's code marks a borrowed jaw, no value carrying such a code is shown in any lens. The reason is `mandible_state_not_habitual` with `mandible_state=<state>`, `frame_borrowed=<jaw>`, counted (`held`, `held_not_given`), never pointed at; the page shows the reason's words and the codes as raw codes (no glossary word for `frame_borrowed=`: RC5F-07). But what dental-ct computes from the borrowed plane without a mark is shown, and an enabled verdict on a held value enters the draft list: RC5F-03 |
| R5F-07 (major) breakage not caught | **fixed** | the test plants `root_length_mm = 12.3` under tooth 16's mark; passes on the tree |
| R5F-08 (minor) crown's basis | **fixed** | `basis=tooth_length_less_root_length`; spec, contract, section 12 say `length_mm` runs from the apex or the most apical point. dental-ct's own `raw_geometry` on the cached phantom (my run): 25 teeth, the tooth's start 0.01-0.34 mm below the apex (Д-230's range: RC5F-07) |
| R5F-09 (minor) definitions held by a tautology | **partly fixed** | 156 checks against the fixture's CEJ and crest heights and length, tooth by tooth (26 teeth with a CEJ found); an unknown code fails; tooth 38 (crest above its CEJ) distinguishes the bone support's cap. But a definition deleted from `CT_TOOTH_MEANING` passes both tests, and the tip's sign is held by a literal though the fixture allows the numbers check: RC5F-04 |
| R5F-10 (minor) teeth that are no list dropped in silence | **fixed** | `_teeth_of` (`findings.py:737`) returns none for a ring or abutments that are no list, or any entry no tooth number, or an `on_tooth` that is none: refused, `restorations.<part>=teeth_not_tooth_numbers`; the test asserts implants 4-6 and the crown with `on_tooth: "16"` refused |
| R5F-11 (minor) docs read more into dental-ct's restorations | **fixed** (words) | "the tooth with the most voxels in the ring", "a crown with no numbered tooth in its ring", an implant's `on_tooth` read (and in RESTS_ON), no "by far". The consequence R5F-11(a) named - a crown on an unnumbered tooth put on a numbered neighbour - is neither held nor said: RC5F-06 |
| R5F-12 (minor) "a tooth grown past the plane" | **fixed** | spec P-2 and the yaml comment: "as dental-ct gives it"; no reading of growth anywhere (`grep -i grown`: none) |
| R5F-13 (minor) implant's measurements shown while it is held | **fixed** | `findings.py:802`: `implant=<k>` and its teeth on its length and diameter; lens test: the implant touching a withheld 37 - no implant finding shown, held ≥ 3 |
| R5F-14 (minor) controls without an entry | **partly fixed** | every control R5F-14 listed now has an entry (106 new); controls the fixes themselves added without one: RC5F-05 |
| R5F-15 (nit) | **fixed** | `n_roots` default said; "not longer than"; the override's own reason (`override=not_requested`); the photo's cant the line through `ie_13`, `ie_23` (dental-photo `smile/frontal.py:421-422`, read); schema-refused parts refused (test). Leftover: a yaml comment (RC5F-07) |
| R5F-16 (nit) | **fixed** | STATUS.md (lens 5, Д-226…Д-230, 630 entries); `lens_prosthodontics` «Ортопедична стоматологія: діагностичні входи»; `test_every_pattern_of_a_lens_reads_some_row_of_the_findings_contract` (the converse) |

Counts: fixed 13, partly fixed 3 (R5F-06, R5F-09, R5F-14), not fixed 0 (R5F-01 fixed for what it reported, with a new
consequence, RC5F-01; R5F-11 fixed in its words, its consequence RC5F-06).

## New findings

### RC5F-01 — major — P-1 now holds absences that O-16 shows; the stricter gate has no test, and the code, the spec and the test say "as O-16"

Files: `src/dentalcase/lenses/__init__.py:208-210` (comment "as O-16 holds them"), `:237` (ABSENCES in
`_rests_on_quadrants`), `:496-513` (`checked`, `quadrants`, `by_label`); `_inventory` `:657-677` (O-16 holds an
absence only by its own withheld number or the quadrant of one); `docs/phase5.md:565` ("now held as O-16 holds it");
`tests/test_lenses.py:2078-2082` (docstring "as O-16 does"); `docs/lenses/prosthodontics.md` P-1; Д-226(a).

What is wrong: resting an absence on its quadrant brings the numbering-check jaw (Д-220) and the unnumbered-label
(Д-215(b)) holds into P-1, as the review asked; O-16 holds an absence only in a quadrant of a withheld number (Д-168).
In a jaw one of whose numbers a numbering check limits, or that dental-ct left partly unnumbered, the same dental-ct
finding ("46 missing") is shown in lens 1's inventory - the clinician's object of brief 5.2 - and held in P-1 (lens 4
holds the site of the same 46). By Д-226(a)'s own reasoning (the absence rests on that numbering; there it may be a tooth
dental-ct did not number), O-16 then shows a finding resting on a number a module limits. Holding them in P-1 is right
by that reasoning and said (`module_blocked` with `numbering_checked_jaw=<jaw>` or the label, counted; the unnumbered
finding shown beside), but no test holds either hold: with both removed, every test of `test_lenses.py` passes, and no
breakage entry targets them (the shared lines' entries are caught by lens 4's site tests).

Evidence (full case; the mark as the extractor writes dental-ct's `limited.numbering`, or the inventory finding as it
writes `unnumbered_teeth_left`):

```
as built:  P-1 absences = O-16 absences = missing 36, 46; third_molar_absent 18, 28, 48
(a) a numbering check limits 31:
  P-1 absences shown: [('third_molar_absent', 18), ('third_molar_absent', 28)]
  P-1 module_blocked: [(['numbering_checked_jaw=lower'], 5, None)]
  O-16 absences shown: [('missing', 36), ('missing', 46), ('third_molar_absent', 18), ('third_molar_absent', 28), ('third_molar_absent', 48)]
  O-16 module_blocked: []
(b) the lower teeth left partly unnumbered (label=lower_teeth):
  P-1 absences shown: [('third_molar_absent', 18), ('third_molar_absent', 28)]
  P-1 module_blocked: [(['unnumbered_teeth_left=lower_teeth'], 5, None)]
  O-16 absences shown: [('missing', 36), ('missing', 46), ('third_molar_absent', 18), ('third_molar_absent', 28), ('third_molar_absent', 48)]
  O-16 unnumbered rows: [['label=lower_teeth']]
```

The two holds broken in a copy (an absence held by rule 3.6's segments alone, as O-16):

```
gone = [... or _rests_on_quadrants(f) & (quadrants if f["quantity"] not in ABSENCES else {_quadrant(t) for t in held})]
by_label = [... and f["quantity"] not in ABSENCES]
$ pytest -p no:cacheprovider -q tests/test_lenses.py
86 passed in 79.99s (0:01:19)
```

Fix: bring O-16 to the same rule (an absence in a jaw a numbering check limits or left partly unnumbered held, counted -
Д-168 extended) or record why the inventory differs; correct "as O-16" in the comment, the test's docstring and
section 12; a P-1 test for each hold (a check's mark on a lower tooth; a lower `unnumbered_teeth_left`) and a breakage
entry for each.

### RC5F-02 — major — P-1 shows a restoration by a tooth number dental-ct's numbering check limits (P-4 holds the same crown): the shared gate learns a limited number only from the source's own findings

Files: `src/dentalcase/lenses/__init__.py:486-492` (`held` = the result's and its study's withheld numbers plus the
`limited.numbering`/`not_assessed.numbering` codes of the findings `fs` this source matched), `:503-505`;
`src/dentalcase/findings.py:791-795` (a crown is a finding of its `on_tooth`; restorations carry no numbering marks);
Д-223, Д-229 and the spec's P-1 ("never by a number dental-ct withholds or limits - a crown by the tooth it sits on or any
tooth in its ring, a bridge by any of its teeth, an implant with its measurements by any tooth it touches"); section 12
("each held back, counted, where dental-ct withholds or limits a number they rest on").

What is wrong: dental-ct's numbering checks (a tooth across the midline, an order reversed, the jaws) limit a tooth on
its record, and the extractor carries `limited.numbering` on that tooth's own values only. `_answer` adds a limited
number to `held` only where a finding the source matched carries the mark. P-1's CBCT source matches no per-tooth value
(inventory, restorations, a site's state), so in P-1 a limited number never enters `held`: a crown on a limited tooth is
shown by that number, and RESTS_ON holds nothing for a limited tooth it touches. P-4 reads the per-tooth values and
holds the same crown. In P-1 itself the check's jaw rule then holds the upper absences (18, 28) because of 16 while the
crown on 16 is shown. The root cause is shared and older than this change: O-12 shows the widths between 16 and 26 and
16's own molar inclination with 16 limited (`_named_teeth`'s docstring: "withholds or limits"), and O-11 shows 38's
Winter class and depth `measured_against=37` with 37 limited - the case Д-205 (RC5C-07) records as held.

Evidence (full case; `limited.numbering=qa_limited:numbering_check` added to each `tooth:*` finding of the tooth, as the
extractor writes dental-ct's mark; nothing withheld):

```
16 limited | orthodontics O-8:  held: [(['numbering_withheld=16'], 3)]
16 limited | orthodontics O-12: shown by 16: ['transverse:molar_inclination_deg'] | resting on 16: [('transverse:alveolar_width_apical_mm', 68.3), ('transverse:alveolar_width_furcation_mm', 67.5), ('transverse:intermolar_crown_width_mm', 50.9)] | held: []
16 limited | prosthodontics P-1: shown by 16: ['restoration:crown'] | held: [(['numbering_checked_jaw=upper'], 2)]
16 limited | prosthodontics P-4: shown by 16: [] | held: [(['numbering_withheld=16'], 3)]
17 limited | P-1: crown shown [(16, ['touches_tooth=15', 'touches_tooth=16', 'touches_tooth=17'])] | P-4: crown held ([(['numbering_withheld=17'], 8)])
37 limited | orthodontics O-11: resting on 37: [('eruption:verdict:pell_gregory_depth', None), ('eruption:verdict:winter', None)] | held: []
```

The RESTS_ON test (`test_the_prosthodontic_lens_holds_back_a_restoration_by_any_number_it_rests_on`) withholds numbers
through `observations.numbering_withheld` only.

Fix: compute the limited (and per-tooth withheld) numbers of a result and of its study's analyses from all their
findings, once per result as `_numbering_checked_jaws` does for jaws, and add them to `held` in every question; tests on
P-1 (a crown on, and one touching, a limited tooth), O-11 and O-12; a breakage entry.

### RC5F-03 — major — the borrowed-plane gate holds only what dental-ct marks: values it computes from that plane without a mark are shown, and an enabled verdict on a held value enters the draft list

Files: `src/dentalcase/lenses/__init__.py:211-214, 556-567` (the gate reads each finding's own codes);
`src/dentalcase/findings.py:372-390` (`_ct_verdicts`: a tooth's verdict carries its own key's marks only), `:444-456`
(the tooth bone's limits are not carried on the tooth's bone values, though its not-assessed reasons are);
`docs/phase5.md:509-511` ("limits every value from it (`dependency:frame_<jaw>`, on the teeth, their bone and the
pairs)"), Д-226(b), PLT-H15. dental-ct (read): `analysis/teeth.py:31-33` (FROM_FRAME: no `root_in_bone_mm`, no
verdict), `:300-315`, `:331-336` (limits only FROM_FRAME keys with a value; writes `frame_borrowed: true` on the tooth);
`pipeline.py:141-144` (the tooth's bone), `:174-193` (`limit_borrowed`: interdental, parallelism, TAD sites, eruption -
not root proximity, not the sinus/canal table); `teeth.py:421-466` (root proximity: root masks cut at `_crest_t`, the
closest point placed with the borrowed frame); `structures.py:39-46, 115-127` (the root's relation: root points cut at
the crest, `frame_for`); `pipeline.py:323-390` (`planner_export` keeps a tooth's limits only for its own keys: the bone's
mark does not reach `envelope_mm`).

What is wrong: from the borrowed plane dental-ct also computes, without a mark: `root_in_bone_mm = min(crest_t, L)`
from the crest it finds in the sectors the borrowed frame sets (it marks `crest` itself, not this value); the tooth's
verdicts `short_root` (on the ratio) and `bone_loss` (on the CEJ to the crest), whose inputs it marks; root proximity
and the root's relation to the canal or the sinus (root points below that crest). And the planner's envelope loses the
bone's mark in the export (A-4 would show what B-4 holds; null today, its margin pending). The platform never reads
dental-ct's `frame_borrowed: true`. So, from a CBCT not declared in habitual occlusion, P-4 shows a tooth's root in bone
beside its CEJ-to-crest and bone support held (same crest); B-2 and I-2 show the lower roots' proximity and canal
relation; and once a threshold is approved, the verdict on a held value is shown in O-8, O-9 and P-4 and listed as a
module problem - a value held back pointed at by its verdict (Д-163), the H15 gate passed by the draft list (H14).

Evidence: the full case with its lower jaw marked exactly as dental-ct's code marks a borrowed jaw (FROM_FRAME keys with
a value, the tooth's `bone`, the interdental, parallelism, TAD and eruption entries; the CBCT's mandible state as the
synthetic case declares it, `unknown`):

```
33 tooth:root_length_mm     15.5   held  ['limited.root_length_mm=dependency:frame_lower']
33 tooth:crown_length_mm    11.45  held  ['limited.crown_length_mm=dependency:frame_lower']
33 tooth:crown_root_ratio   0.74   held  ['limited.crown_root_ratio=dependency:frame_lower']
33 tooth:root_in_bone_mm    15.2   SHOWN []
33 tooth:cej_to_crest_mm    0.3    held  ['limited.cej_to_crest_mm=dependency:frame_lower']
33 tooth:bone_support_pct   98.1   held  ['limited.bone_support_pct=dependency:frame_lower']
P-4 gate: [(['mandible_state=unknown', 'frame_borrowed=lower'], 65)]
lower-tooth findings shown with no borrowed code: O-8 tooth:verdict:short_root | O-9 tooth:verdict:bone_loss |
  B-2 root_proximity:at_height_above_apex_mm, :min_root_distance_mm, :verdict:proximity |
  I-2 root_to_canal:apex_distance_mm, :min_root_distance_mm, :verdict:relation |
  P-4 tooth:root_in_bone_mm, tooth:verdict:bone_loss, tooth:verdict:short_root (and tooth:n_roots, frame-free)
```

With 33's short-root verdict enabled (`status: enabled`, result true), as dental-ct writes it once its threshold is
approved:

```
33 ratio codes: 0.74 ['limited.crown_root_ratio=dependency:frame_lower', 'limited.crown_root_ratio=param_pending:min_teeth_plane', 'basis=crown_length_over_root_length']
33 short_root verdict: True [] [{'name': 'short_root', 'state': 'enabled', 'codes': [], 'values': {}, 'text': []}]
orthodontics O-8 ratio of 33 shown: False | verdict of 33 shown: True
   draft: {'rules': 'approved', 'approved_shown': 1, 'items': [{'source': 'module_verdict', 'question': 'O-8', 'finding_id': 'f675', 'verdict': 'short_root', 'state': 'enabled'}]}
prosthodontics P-4 ratio of 33 shown: False | verdict of 33 shown: True
   draft: {'rules': 'approved', 'approved_shown': 1, 'items': [{'source': 'module_verdict', 'question': 'P-4', 'finding_id': 'f675', 'verdict': 'short_root', 'state': 'enabled'}]}
```

Fix: read dental-ct's `frame_borrowed` on the tooth and carry a borrowed-plane code (`frame_borrowed=<jaw>`) on every
finding of that tooth - its values, its verdicts, its bone - and on what rests on it (its pairs, its root's relation; a
planner file's tooth through its study's analysis, as its numbering is), so that the gate holds them; at the least carry
the tooth bone's limits on root_in_bone_mm, cej_to_crest_mm and bone_support_pct as its reasons are carried (R5F-04),
and a verdict's input marks with the verdict. A request (ЗК) to dental-ct to mark root_in_bone_mm, the tooth verdicts,
root proximity, the root's relation and the planner's envelope. Correct section 12's sentence. Tests with dental-ct's own
marking (and an enabled verdict); breakage entries.

### RC5F-04 — minor — the definitions test cannot catch a definition removed, and the tip's sign is still held by a literal (Д-230: "every `basis=`/`sign=` code … held … to dental-ct's own numbers")

Files: `tests/test_findings.py:1640-1646` (the per-tooth test compares each finding with the constant),
`:1772-1805` (the definitions test iterates the constant; `elif q != "tip_to_occlusal_plane_mm"` skips the tip);
Д-230; `docs/phase5.md` section 12 ("held to its own numbers by a test").

Evidence: `"root_in_bone_mm": [code("basis", "apex_to_bone_crest_along_the_axis")],` deleted from `CT_TOOTH_MEANING` in
a copy - the root in bone then shown without what it is:

```
$ pytest -p no:cacheprovider -q tests/test_findings.py -k crown_root_and_bone
2 passed, 81 deselected in 0.84s          (156 checks fall to 130: `checked > 100` still holds)
```

The tip: the fixture's own frames give `(crown_tip - origin)·occlusal` (occlusal = -`normal_superior` upper, +lower:
dental-ct `frame.py:34-35, 65-68`) equal to `tip_to_occlusal_plane_mm` within 0.02 mm on 27 of 27 teeth - the sign
could be held to the numbers and is held to a literal.

Fix: assert that each of the six values carries exactly one `basis=` code (the constant's keys equal to
`CT_TOOTH_PROSTHETIC` less `n_roots` and the tip, plus the tip's sign), and hold the tip's value and sign to
`(crown_tip - origin)·occlusal` tooth by tooth.

### RC5F-05 — minor — controls the fixes added that no breakage entry breaks

- the tooth's bone reason beside a bone value not written (R5F-04, `findings.py:453`, `+ (bone_na …)`): the only entry
  ("a bone value dental-ct does not write said without a word") removes both codes; removing the reason alone is caught
  by the test (my copy: `1 failed, 82 passed`) but by no entry;
- the Kennedy verdict dropped where no class is shown (`findings.py:1141`): held by the Kennedy test
  (`f["verdicts"] == []`), no entry;
- P-1's absences in a numbering check's jaw and in a jaw left partly unnumbered: no test, no entry (RC5F-01);
- a definition deleted from `CT_TOOTH_MEANING`: no test, no entry (RC5F-04).

The five earlier entries changed for the new gates ("an occlusal value of another module ungated", the habitual-occlusion
reason "pointed at by its id" and "not counted", "a value dental-seg was not asked for said as the module's", "a site's
quadrant read from its code alone") still break what they name, and each is held by its own test - P-2's and lens 1's
cephalogram tests, the R5F-06 test (`"findings" not in`, `held >= 1`), A-1's crown-mesh test, lens 4's site without its
code (by reading; not run). Of the lens-5 block, the two I doubted read as caught for their own reason: "the bone
support said as the root in bone over the root" fails at the definitions test's lookup of the code (tooth 38, crest above
its CEJ, would also separate the two definitions by number); "a lens pattern that reads no row" is caught by the
converse test (and by the intake's contract check).

### RC5F-06 — minor — a crown on a tooth dental-ct left unnumbered is shown by a numbered neighbour's number; the jaw's absences and sites are held for that doubt, the crown is not

Files: dental-ct `analysis/findings.py:56, 65` (the ring counts numbered labels only; `on_tooth` is the one with most
voxels), `pipeline.py:115, 122` (that neighbour is then measured as crowned: `restoration_covers_cej`);
`src/dentalcase/findings.py:791-795`; `lenses/__init__.py:506` (`by_label` holds only findings resting on quadrants);
spec P-1, section 12 ("a crown with no numbered tooth in its ring sits on none").

What is wrong: R5F-11(a) named it; the words were fixed, the consequence not. In a jaw dental-ct left partly
unnumbered, a crown on an unnumbered tooth is shown as the crown of the numbered neighbour it touches most, while P-1
holds that jaw's absences and sites because a number there may be a tooth dental-ct did not number (Д-215(b),
Д-226(a)) - and nothing beside the crown says so.

Evidence (full case, the upper teeth partly unnumbered, `label=upper_teeth`):

```
upper shown: [('restoration:crown', 16, ['touches_tooth=15', 'touches_tooth=16', 'touches_tooth=17'])]
held: [(['unnumbered_teeth_left=upper_teeth'], 2)]          # 18 and 28 absent: held
```

Fix: hold a jaw's restorations by its label as its sites and absences are (counted), or say beside each restoration of
such a jaw that its tooth may be one left unnumbered; record it in the spec; a request (ЗК) to dental-ct to count its
unnumbered labels in the ring.

### RC5F-07 — nit — words

- Spec P-4 and section 12: "no crest found, or no plane: the bone's values not written, said with its reason for the
  tooth's bone" - with no plane dental-ct writes `cej_to_crest_mm` and `bone_support_pct` null with their own reasons
  (`dependency:occlusal_plane`, `param_pending:min_teeth_plane`: `teeth.py:257-259`, FROM_CEJ within FROM_FRAME); only
  `root_in_bone_mm` is not written.
- Д-230: "by 0.07-0.34 mm, as the review measured" - the review's file shows four teeth (0.21-0.34); dental-ct's
  `raw_geometry` on the cached phantom gives 0.01-0.34 mm over 25 teeth (14 and 24: 0.01; 47: 0.07).
- `lenses/prosthodontics.yaml:37` comment: "the occlusal plane's cant against the interpupillary line" (the docs now say
  the upper canine tips' line).
- Glossary meanings of `lens_reason_mandible_state_not_habitual` ("Occlusal values come only from…") and
  `lens_values_held` do not name a value against a borrowed plane; `frame_borrowed=<jaw>` reaches the page as a raw code
  (as `numbering_checked_jaw=` and the other codes do).
- `apps/patient-viewer/tests/test_in_browser.py:1205-1206` docstring: "the distance between the ridges" - a gloss of the
  term R5F-02 took out of the words.
- `findings.py:1180`: a denture landmark whose geometry is no point nor line is refused with `geometry=null`; the
  convention elsewhere is `not_a_point` (RC5D-01).

## Summary

- critical 0, major 3, minor 3, nit 1.
- RC5F-01 (major): P-1 holds absences O-16 shows (numbering-check jaw, partly unnumbered jaw); untested; "as O-16" false.
- RC5F-02 (major): a restoration shown in P-1 by a number dental-ct limits (P-4 holds it); shared `held` sees limited
  numbers only through the source's own findings - also O-11, O-12.
- RC5F-03 (major): the borrowed-plane gate follows dental-ct's marks only - root in bone, the tooth verdicts, root
  proximity, the canal/sinus relation (and the planner's envelope) pass; an enabled verdict on a held value enters the
  draft list.
- RC5F-04 (minor): the definitions test misses a deleted definition; the tip's sign held by a literal.
- RC5F-05 (minor): no breakage entry for the bone reason, the Kennedy verdict's drop, P-1's two absence holds, a
  definition's presence.
- RC5F-06 (minor): a crown in a partly unnumbered jaw shown by a neighbour's number, while the jaw's absences are held.
- RC5F-07 (nit): words (spec "no plane", Д-230's range, a yaml comment, glossary meanings, a test docstring, a refusal
  code).
