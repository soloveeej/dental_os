# Review R5A — phase 5, lens 2 (aligners: the diagnostic inputs of dental-plan)

Reviewer: an independent agent that did not write this work. Scope: the uncommitted working tree on top of `a0b264b`
(`git diff` plus the untracked `docs/lenses/aligners.md` and `src/dentalcase/lenses/aligners.yaml`), and the parts of
the lens framework and of phase 2's registration that lens 2 relies on. Read-only on the repository: nothing under
`/home/claude/dental_os` was changed; every experiment ran on copies under `/tmp/review5a_pt` (removed afterwards) or in
memory. Read: `CLAUDE.md`, the brief (sections 4, 5.2-5.7, 6, rules 4, 6, 9), `phase5.md` (1-3, 8, 9),
`lenses/aligners.md`, Д-177…Д-179, PLT-LENS-04, `planner-parameters-pending.md`, the code and tests named in the
prompt, the breakage script's lens 2 entries, and the modules' own code: dental-seg `document.py` and its 2.0 schema,
dental-ct `analysis/bone.py` (`interdental`, `envelope`), `analysis/pipeline.py` (pairs, `planner_export`),
`analysis/teeth.py` (centre of resistance, `neighbour_pairs`), `fusion.py` (`fuse_jaw`, `export_scan_frame`),
`analysis/status.py`.

During the review the working tree moved (966+/67− → 970+/68−): the author added to the aligner browser test an
assertion that no entry is offered on A-5, and tied the page breakage of `const open` to it as well. Nothing below
is changed by it (the breakage entry of R5A-05 is still there, unchanged).

Severity: critical 1, major 6, minor 8 (R5A-01 … R5A-15).

---

## Findings

### R5A-01 — critical — the scan-frame gate checks the wrong registration: a planner file of a CBCT that is not the patient frame's is shown through another CBCT's pair

- **Where:** `packages/dental-case/src/dentalcase/lenses/__init__.py:161-169` (`_scan_links`) and `:278-292` (the
  `needs_link` gate); what it relies on: `registration.py:880-981` (`links`: a scan jaw's link weighs only the
  registrations of that scan with the patient frame's CBCT - lines 945, 956: `f"study:{r['cbct_study']}" == patient`).
  Claims: Д-178 («a value in a scan's frame … only where that scan's jaw is placed on the patient frame - its link not
  semantic (phase 2: its pair confirmed by the clinician, no contradiction)»), PLT-LENS-04 («its link not semantic: the
  clinician confirmed its pair»), `phase5.md` §9.
- **What is wrong:** `_scan_links(rid)` finds the registration whose `pairing.scan_frame_result` is the planner file,
  then returns the link `scan:<scan_study>:<jaw>` - the scan jaw's link to the patient frame. That link is built only
  from the scan's registrations with the CBCT that defines the patient frame; the registration the planner file itself
  rests on (its own fusion, its own identity, side and contradictions) is never looked at, and neither is
  `link["placed_as_in"]["study_key"]` (the CBCT the scan is placed through). With one CBCT the two coincide; with a
  second CBCT they do not.
- **Failure scenario (reachable through the builder):** a case with CBCT A (its analysis accepted, side confirmed: the
  patient frame) and CBCT B fused with the same scan visit S (B's fusion and its `cbct_planner_scan_frame` accepted;
  B's analysis absent, refused, or set aside by the clinician with `result_use=not_used` - e.g. because B is another
  patient's: the brief's own synthetic variant «КПКТ іншого пацієнта»). `patient_frame` stays A (B has no usable
  analysis), the registration (S, lower, B) is created by `registration.observe` with `cbct_result=None` and waits
  for the clinician (or is `pair_inconsistent` / `laterality_conflict`); the clinician confirms (S, lower, A). The
  aligner lens then shows **B's** roots, apices, axes, centres of resistance and root lengths under S's lower teeth in
  A-3 ("seen"), naming `scan:S:lower` (approximate) as the link they rest on. B's planner teeth that carry
  `limited.numbering` are shown by number too (B's analysis, which would hold them, is not in the case: see R5A-06).
  Demonstrated in memory on the rebuilt fused phantom (command 6 below): 66 values of the copied CBCT's planner file
  shown, `links: ['scan:scan-right:lower']`, while that file's own registration was `pair_inconsistent`,
  `laterality_conflict`. (The demonstration edits the document in memory; the builder path above was established by
  reading `observe`, `patient_frame` and `links`, not run end to end.)
- **Fix:** in `_scan_links`, take the link only when `link["placed_as_in"]["study_key"] == g["cbct_study"]` (the
  scan is placed through the very CBCT whose planner file is read) **and** the registration `g` itself is not stopped
  (its derived identity not `pair_inconsistent`/`not_assessed`, side not `laterality_conflict`/
  `laterality_not_cross_checked` unless confirmed, `registration._stopped_by_contradiction(doc, g)` false); otherwise
  `link_not_ready` with a code naming the registration (`registration=<id>:<reason>`). Add a test with a second CBCT
  whose analysis is set aside; reword Д-178 / PLT-LENS-04 to name the registration of the planner file.

### R5A-02 — major — a tooth the platform does not place has its scan-frame values shown (per-tooth registration ignored)

- **Where:** `lenses/__init__.py:278-292` (the gate is per jaw: `_jaw(_numbers(f)[0])` → the jaw's link);
  the per-tooth state it ignores: `registration.tooth_reasons` / `derive` (`reg["teeth"][i]["state"]`, `reasons`,
  `marks`, `level`). Brief 5.3: «Зуб, що не пройшов контроль суміщення, на місці не малюється — він у переліку «не
  суміщено» з причиною»; brief 4.4: a moved tooth «показується з позначкою й величиною зміщення».
- **What is wrong:** once a jaw's link is not semantic, every tooth of that jaw in the planner file is shown, even one
  whose own registration the platform marks `not_registered` (`crown_on_no_tooth`, `crown_fit`, `no_tooth_transform`,
  `module_flag_unknown`) with tooth level `semantic`. dental-ct exports such a tooth into the scan-frame file whenever
  its crown's vote is `None` (fusion.py:862 only skips a crown on *another* CBCT tooth). Its `moved` mark and
  `moved_mm` are not shown either (only dental-ct's `limited.registration=low_confidence,param_pending:...`).
- **Failure scenario (run, command 9):** the fov phantom, scan visit `scan-moved`, lower jaw: tooth 33 is
  `not_registered ['crown_on_no_tooth']`, level `semantic`, `moved_mm 2.03`. With the jaw's link placed (as the
  clinician's confirmation of that pair leaves it), A-3 shows 33's `tooth:root True`, `apex True`, `axis True`,
  `cej True`, `root_length_mm 15.85`, `n_roots 1` and names `scan:scan-moved:lower` - a tooth the platform itself says
  is «не суміщено».
- **Fix:** gate per tooth: hold (count) the scan-frame values of a tooth whose registration state is not `placed`,
  with codes `registration=<id>:<reason>`; carry the tooth's marks (`moved`, its `moved_mm`) and its own level with
  its values; test on the fov phantom (tooth 33) and on a moved tooth.

### R5A-03 — major — choosing one lens records every lens as shown: a lens entry on the aligner lens is taken after only the orthodontic lens was shown

- **Where:** `src/dentalcase/serve.py:446-457` (`shown = lenses.views(doc)`; evidence added for every question of
  every lens), `apps/patient-viewer/web/viewer.js:166-169` (`loadLens` always calls `/api/lenses`, whatever lens was
  chosen). Claim: `phase5.md` §8 («the page asks … for a lens only when it is chosen (the server then records it as
  shown to that person: the evidence of an entry)»), Д-143/Д-146 («after the lens was shown to that person»).
- **What is wrong:** with one lens this was harmless; with two, `GET /api/lenses` computes both and records both
  lenses' questions as shown. The page draws only the chosen lens (`renderLens` picks `state.lens`).
- **Failure scenario (by reading; not run - the server suite was not run):** the clinician chooses «Ортодонтія» →
  `/api/lenses` → evidence recorded for `aligners/A-1…A-4`; a `POST /api/decisions` `lens_entry`
  `{lens: aligners, question: A-3}` is accepted although the aligner lens was never on that person's screen (H14).
  `tests/test_serve.py::test_a_lens_entry_needs_the_lens_shown_first_and_its_evidence_is_the_lens` uses one lens and
  cannot see it.
- **Fix:** `GET /api/lenses?lens=<id>` computing and recording only the chosen lens (the page passing `state.lens`);
  a test: show orthodontics, then an aligners entry → `evidence_not_shown`.

### R5A-04 — major — A-1 says nothing of an object dental-seg relates to no numbered tooth, or of a tooth without a number (H13)

- **Where:** `findings.py:557-576` (objects only through a numbered tooth's relations), `findings.py:501-506` (an
  unnumbered tooth: `continue` before `_seg_crown`), `lenses/aligners.yaml` A-1 patterns (no `tooth:unnumbered`), the
  adapter (`adapters.py` reads no `objects`). dental-seg `document.py:252, 255-266`: its code writes every object with
  `attached_to_teeth: []` and every tooth with `covered_by_objects: []`.
- **What is wrong:** an object the module lists but relates to no numbered tooth (today: every object dental-seg's
  own code writes - a removable prosthesis, an `other`) never reaches the case or the lens, and no reason says that the
  module does not relate objects to teeth yet; a supernumerary/unnumbered tooth's crown, and an attachment on it, are
  absent from A-1 (the tooth is said only in O-16). The test covers the schema example only (objects related).
- **Failure scenario (run, command 7):** the dental-seg example with its object's relations emptied, as its code
  writes them: `findings that name an object: []`; an attachment on a supernumerary tooth: `object findings: []`, the
  tooth only `tooth:unnumbered` (not an A-1 pattern). A-1 reads «nothing on the teeth».
- **Fix:** one finding per object of the file (its type, `object_id`, and its relations or `relation=none` with
  dental-seg's state of the field), answering A-1; `tooth:unnumbered` (and its crown parts) in A-1; aligners.md's
  "Not assessed when" to name «objects not related to teeth by this dental-seg version» (a request to dental-seg, like
  ЗК-24). Test with the shape the module's code writes.

### R5A-05 — major — a breakage entry cannot be caught by the tests it names: "lens: a pair of teeth shown without its study's declarations"

- **Where:** `scripts/breakages_phase5.py` (lens 2 entries, `'teeth = [f for f in fs if f["entity"]["kind"] in TEETH]'`
  → `== "tooth"`), `lenses/__init__.py:261`; tests `test_a_contact_dental_seg_gives_answers_a2_by_the_pairs_two_numbers`,
  `test_a_pair_of_teeth_waits_for_the_declarations_and_never_shows_a_number_dental_ct_withholds`.
- **What is wrong:** every source whose findings include a `tooth_pair` (A-2's two sources) has
  `needs_declarations: true`, so an undeclared study is skipped at `lenses/__init__.py:244-246` before line 261 is
  reached; line 261's pair branch is dead for every shipped specification, and both tests pass with the breakage.
  The claim «the framework's gates hold a pair of teeth as a tooth (the declarations …)» is held only by
  `needs_declarations`.
- **Failure scenario (run, command 8: the breakage applied to an in-memory copy of the module):**
  `intact … passes: True | … True` and `broken contact test passes: True | undeclared pair test passes: True` - the
  breakage survives.
- **Fix:** a test that monkeypatches a specification source without `needs_declarations` holding a `tooth_pair`
  (the pair held back, counted), or drop the entry and say the declarations gate is the source's.

### R5A-06 — major — dental-ct's own marks on a planner tooth are dropped: `limited.root_boundary` (and `limited.numbering`)

- **Where:** `findings.py:706-722` (`_ct_planner_scan`: of the tooth-level `limited` table only `registration` is
  carried; per point only `limited[<point>]`). dental-ct `fusion.py:903-905` writes `limited.root_boundary =
  ["cej_not_found"]` and `files.root_boundary: "estimated"` (R-FUS-02: «a crown/root boundary not taken from a CEJ
  found on the enamel is marked … in the file and in the STL header»); `pipeline.py:362-363` carries
  `limited.numbering` (P1-12) into the planner files. Claims: findings.py docstring «each with dental-ct's own marks on
  it», `phase5.md` §8 («its `limited` marks said with it»).
- **Failure scenario (run, command 2):** the fixture's tooth 16 (`limited: {…, root_boundary: [cej_not_found]}`,
  `files.root_boundary: estimated`): `tooth:root True ['limited.registration=handedness_undetermined']` - the root's
  own limit is gone (it survives only as `boundary_estimated=true` on the CEJ row). A planner tooth with
  `limited.numbering` carries no code at all; the lens holds it only when the study's analysis is in the case (not in
  R5A-01's scenario).
- **Fix:** carry every tooth-level `limited`/`not_assessed` key that is not a quantity of its own (`root_boundary`,
  `numbering`) with each value of the tooth (or `root_boundary` and `files.root_boundary` with `tooth:root`); test on
  tooth 16.

### R5A-07 — major (latent) — a dental-ct verdict's own `limited` marks are dropped, so an enabled `papilla_risk` would show without them

- **Where:** `findings.py:306-337`, line 320: `_, na = _ct_marks(doc, path + (v["name"],))` - the limit of the
  verdict's result is discarded; for `_ct_interdental` the path is `()`, so `lim` is empty too. dental-ct writes
  `limited.papilla_risk = cej_not_found` (bone.py, «limited alike») and `dependency:frame_<jaw>` + pending
  (`pipeline.py` `limit_borrowed`) on an enabled risk.
- **Failure scenario (run, command 4):** papilla_risk of 17-16 enabled, result `moderate`, `limited.papilla_risk =
  [cej_not_found]` → finding `moderate`, `status: []`, no `limited.papilla_risk=…`; it would also enter the draft list
  (Д-166) without its limit. Latent while dental-ct's thresholds are pending (no fixture holds a verdict with its own
  limit today), but it is the framework code lens 2 relies on and the docstring of `_ct_interdental` claims «each with
  the entry's own marks».
- **Fix:** `lim_v, na = _ct_marks(...)` and add `lim_v` to the finding's status; a test with an enabled, limited
  `papilla_risk` (and an eruption verdict).

### R5A-08 — minor (latent) — the planner envelope: a mark on the whole `envelope_mm` nulls the levels dental-ct gives; the docs' condition is incomplete

- **Where:** `findings.py:726-731`; dental-ct `pipeline.py:367-376` (the planner file flattens the per-level reasons
  into `not_assessed.envelope_mm` while keeping the levels it gives); `bone.py:266-297, 423`
  (`envelope(case, levels, apical)` - `reviewed` is never passed, so every level is `awaiting_review` even after the
  margin is approved, R-FUS-04). Docs: aligners.md A-4, `phase5.md` §9, PLT-LENS-04 («not assessed until its margin is
  approved»).
- **Failure scenario:** a tooth whose apical level is not measured (`dependency:bone_thickness`) and whose cervical
  and middle levels are given → the lens shows all six levels null with `envelope_mm=dependency:bone_thickness`,
  including the ones the module gave. Latent: this dental-ct version gives no envelope at all.
- **Fix:** take a level that holds a number as given and the union reasons only for null levels (or ask dental-ct
  for per-level marks in the planner file); docs: «until its margin is approved and the tooth reviewed
  (`awaiting_review`)».

### R5A-09 — minor — a tooth dental-ct names only as not assessed is counted as a value held back, its own reason replaced

- **Where:** `lenses/__init__.py:278-292` applies the link gate to the null `tooth` findings of `named_only`
  (`findings.py:693-697`).
- **Failure scenario (run, command 5):** the lower-only visit's planner file names the CBCT's upper teeth only in
  its table of what it did not assess (no scan of that jaw: dental-ct's `no_scan` / `dependency:scan_registration`);
  A-3 says `link_not_ready … jaw=upper:no_registration held= 91` - by the arithmetic of the patterns, 11 lower teeth ×
  7 values + 14 upper teeth × 1 null `tooth` finding: 14 of the 91 «значень притримано» are teeth with no value in any
  frame, and dental-ct's own reason for them is never shown. A registration whose
  jaw has no dental-seg document gets `jaw=<jaw>:no_registration` although a registration exists (link id
  `scan:None:<jaw>`).
- **Fix:** let a finding without a value pass the link gate (it is said under `module_cannot` with its reasons), and
  word the code for a registration without a scan study separately.

### R5A-10 — minor — the page puts a geometric level beside values that rest on an approximate link

- **Where:** `viewer.js:507-521` (`byResult` → `lensLinks(v, r.study_key)` - for a planner file its CBCT study's
  link), `viewer.js:578-584` (the question's links on one separate line, not tied to a group; the comment says «each
  with its level and reasons», only the level is shown).
- **Failure scenario:** after the clinician confirms a pair, A-3's group of values reads `dental-ct:10 cbct-a … study:cbct-a
  рівень зв'язку: геометричний`, and only the last line says `scan:scan-right:lower … наближений`; with two visits
  placed, nothing says which link each group rests on (H03-adjacent).
- **Fix:** show, in each group of scan-frame values, the scan link(s) that group rests on with its level, instead of
  (or before) the CBCT study's.

### R5A-11 — minor — neighbouring pairs dental-ct leaves out of its interdental table are silent

- **Where:** dental-ct `pipeline.py:150-160` (no entry for a jaw without an occlusal frame, `if fr is not None`, nor
  where `bone.interdental` returns `None`); `findings.py:424-445`; docs «per pair of neighbouring teeth».
- **Failure scenario:** a jaw whose occlusal plane dental-ct does not give: A-2 shows the other jaw's pairs and says
  nothing of this jaw's (H13). (The three fixtures hold every neighbour pair - command 3 - so no test sees it.)
- **Fix:** say a jaw with no interdental entry as not assessed (the analysis's `occlusal_planes` observation already
  tells), and a request to dental-ct to name the pairs it leaves out.

### R5A-12 — minor — the parser takes a pair of one tooth twice and a second number on any entity

- **Where:** `case.py:325-328`, `schemas/case.schema.json` (`fdi2` allowed for every `kind`). `phase5.md` §9: «two
  different numbers».
- **Failure scenario (run, command 10):** a stored finding `tooth_pair 16-16` → `case.problems` `[]`; a `tooth`
  entity with `fdi2: 88` → `[]` (and the lens gates read only `fdi` of a tooth).
- **Fix:** refuse `fdi == fdi2` and `fdi2` outside `tooth_pair` (parser and `FD.problems`), with tests and breakages.

### R5A-13 — minor — dental-seg's per-tooth flags are not with A-1's findings

- **Where:** `findings.py:533-596`; dental-seg writes tooth-targeted flags (`quality.flags[].target.tooth`, and
  `teeth[].flags` in its code).
- **Failure scenario:** in the example, `low_tooth_confidence` targets tooth 31; A-1 shows 31's crown mesh and margin
  given with no mark, the flag only as the result-level block `quality.flags.review=low_tooth_confidence` without the
  tooth.
- **Fix:** carry a tooth's own flags (`flag=<code>`) with its A-1 findings.

### R5A-14 — minor — tests that hold less than they say

- `apps/patient-viewer/tests/test_in_browser.py::test_the_aligner_lens_shows_the_inputs_of_the_planner_in_glossary_words_and_plans_nothing`:
  «plans nothing … no plan, no stage, no attachment of its own» is asserted only through «немає затверджених правил».
- `tests/test_lenses.py::test_the_aligner_lens_gives_the_diagnostic_inputs…`: `not [f … if "predictab" in
  f["quantity"] or "per_aligner" in f["quantity"]]` is vacuous (no contract row could make one).
- No breakage removes A-4's `needs_link`; no test or breakage holds dental-seg's listed values (`tooth:restoration`,
  `tooth:eruption`, `tooth:object`) to its schema file (they equal it today - checked by hand), so «listed values from
  its own schema» is unguarded.

### R5A-15 — minor — stale or inexact words

- `vocab.py:32` `FINDING_ENTITIES` lacks `tooth_pair` (no test holds it to the schema).
- `glossary.yaml` `lens_tooth_pair` is used nowhere.
- `docs/STATUS.md` still says aligners is next (CLAUDE.md rule 1: the state file updated before the session ends).
- `findings.yaml` row `tooth:root` names `teeth.<fdi>.files.root`; the code reads `files.sha256.root`.
- PLT-LENS-04 «(its link not semantic: the clinician confirmed its pair)» holds only with the shipped parameters
  (with approved bounds the platform places a pair itself) - and not at all in R5A-01's case.

---

## Checked and found sound

- The module facts of `phase5.md` §9 against the modules' code: dental-seg `document.py` (crown mesh by file and
  sha256; closed crown, surfaces `not_implemented_in_this_version`; frame, crown axis, zenith `requires_landmarks`;
  gingival margin, restoration, eruption null in code, given in the example; `contacts: []` with no reason - ЗК-24;
  relations of objects never filled); dental-ct `bone.interdental` (gap where seen, `below_resolution` +
  `param_pending:resolution_limit_mm`, `space_mm` the same gap rounded, `no_contact`, papilla risk disabled),
  `teeth.py:319-328` (centre of resistance only with a crest, no reason otherwise - ЗК-25 true), `export_scan_frame`
  (meshes, apex/apices, axis, CEJ, crown tip, root length, roots, envelope, `limited.registration`
  `handedness_undetermined`/`low_confidence`/`possibly_mirrored`; teeth without a scan or with a withheld number only
  in `not_assessed["teeth.<n>"]`).
- A point is said as given or not; no coordinate, transform, `contact_point`, `crown_tip` or `crest` becomes a value.
- The interdental table is read pair by pair with each entry's own `not_assessed`/`limited` for the gap and the crest;
  on all three dental-ct fixtures the pairs equal dental-ct's own `neighbour_pairs` (command 3).
- dental-seg's listed values equal its 2.0 schema today (restoration 13, eruption 3, object types 16).
- Rule 3.6 and `numbering_not_assessed`: pairs with a withheld number held; planner teeth held by the study's analysis's
  numbers and by the fusion's quadrants (germ and fused tests); held values counted, never listed by id;
  `link_not_ready` codes carry link ids and reasons, no tooth number.
- A-5 `not_in_v1` once, with no study; no draft problem; the planner's coefficients and per-aligner limits are no
  findings. `planner-parameters-pending.md` agrees with the figures the user recorded earlier (the user's own project
  notes, read from memory: distalization 87–88 %, expansion 72–79 %, rotation ≈ 40 %, incisor intrusion 33–51 %,
  torque ≈ 42 %; per aligner rotation ≤ 2°, intrusion/extrusion ≤ 0.25 mm, bodily ≤ 0.33 mm, torque 1–2°; all pending).
- One lens failing leaves the other shown (`views` catches per lens; tested); the page draws a lens only on its case
  version (unchanged).
- The page writes a pair `fdi=a-b`; every new term has `uk` and `en` in the glossary (`test_page` families include
  `lens_reason_` over `REASONS`).
- Case document 0.9.0, `EARLIER_SCHEMAS` with 0.8, and its build test.
- Privacy (rule 4): no patient date, card number, raw filename or identifier in the diff; the only dates are the
  decision log's own.
- The breakage entries of lens 2 other than R5A-05 would each be caught by the tests they name (read and reasoned one
  by one; not run).
- Not verifiable here: that the user's standing instruction covers recording this specification as approved (brief 6:
  «Затверджую я») - a check only the user can make.

---

## Commands run and their outputs

All with `/home/claude/dental_os/.venv/bin/python` from `packages/dental-case` unless stated; scripts kept under
`/tmp/review5a_scripts` (removed afterwards); copies of the phase 2 cache under `/tmp/review5a_pt` (removed
afterwards). `/tmp/p5cache` was only read (its `made_by.json` and `made.json` hashes match this tree's
`orchestrate.py` and `make_phantom_scans.py`, so the tests below copied it and did not remake it).

1. `git -C /home/claude/dental_os log --oneline -5; git status --short; git diff --stat` — HEAD `a0b264b`, 18 files
   changed (966+, 67−), two untracked (`docs/lenses/aligners.md`, `lenses/aligners.yaml`).

2. Planner fixture (`FD.extract("dental-ct", "cbct_planner_scan_frame", research/planner_scan_frame.json)`):
   ```
   n findings 339
   problems []
   tooth with root_boundary limit: 16 {'center_of_resistance': ['param_pending:cres_root_fraction_multi_root'], 'cej': ['cej_not_found', 'restoration_covers_cej'], 'root_boundary': ['cej_not_found'], 'registration': ['handedness_undetermined']} files.root_boundary= estimated boundary_estimated= True
      tooth:root True ['limited.registration=handedness_undetermined'] ['root=46e85635…']
      tooth:cej True ['limited.cej=cej_not_found', 'limited.cej=restoration_covers_cej', 'cej_status=limited', 'cej_method=crest+1.5mm', 'boundary_estimated=true', 'limited.registration=handedness_undetermined']
      envelope:buccal:cervical None … {'reason': 'not_provided_by_module', 'codes': ['envelope_mm=param_pending:envelope_margin_mm']}
   named-only: {'kind': 'tooth', 'fdi': 38, 'namespace': 'dental-ct'} … ['38=dependency:scan_crown']
   ```

3. dental-ct's own `neighbour_pairs` against `pairs.interdental` (from `packages/dental-ct`):
   ```
   research … expected 23 given 23 missing [] extra []
   clinical … expected 23 given 23 missing [] extra []
   small_field … expected 10 given 10 missing [] extra []
   ```

4. An enabled, limited `papilla_risk` (fixture analysis, 17-16, in memory):
   ```
   verdicts with their own limited mark in the fixture: [] 0
   papilla_risk: moderate status: [] verdict codes: ['param=black_triangle_risk_mm', 'param=black_triangle_high_mm', 'reason=param_pending:black_triangle_risk_mm', 'reason=param_pending:black_triangle_high_mm']
   ```

5. `cp -a /tmp/p5cache/fused/case /tmp/review5a_pt/fused_case; manifest.refresh(...)` → `dental-case/0.9 4 2909`
   (8.6 s); the aligner lens on it (excerpt):
   ```
   A-2 partly_seen findings 20 verdicts 21 links []
   A-3 not_assessed …
       link_not_ready cbct-a ['jaw=upper:no_registration', 'scan:scan-lower-only:lower=awaiting_clinician'] held= 91
       link_not_ready cbct-a ['scan:scan-right:lower=awaiting_clinician', 'scan:scan-right:upper=awaiting_clinician'] held= 175
   A-5 not_assessed … not_in_v1 None ['target_state_not_in_case']
   A-3 after placing scan-right lower: 66 ['scan:scan-right:lower']
       dental-ct:10 31 tooth:root True ['limited.registration=low_confidence', 'limited.registration=param_pending:fusion_moved_flag']
   ```

6. R5A-01, in memory on the rebuilt fused case (a second CBCT `cbct-b` holding copies of cbct-a's fusion and planner
   file with new ids, declared; its registration with `scan-right` lower set `pair_inconsistent`,
   `laterality_conflict`, `cbct_result=None`; `scan:scan-right:lower` placed as the clinician's confirmation of
   (scan-right, lower, cbct-a) leaves it):
   ```
   A-3 shown from cbct-b's planner file: 66 links: ['scan:scan-right:lower']
   its own registration: dental-ct:90:lower pair_inconsistent laterality_conflict
      e.g. dental-ct:91 {'kind': 'tooth', 'fdi': 31, 'namespace': 'dental-ct'} tooth:root True ['limited.registration=low_confidence', …]
   ```

7. R5A-04 (dental-seg example; relations emptied as its code writes them; then an attachment on a supernumerary
   tooth):
   ```
   objects in the file: [(1, 'attachment')]
   findings that name an object: []
   unnumbered tooth findings: [('tooth:unnumbered', True, ['nearest_fdi=41', 'supernumerary=true', 'code=null'])]
   object findings: []
   ```

8. R5A-05: the breakage line applied to an in-memory copy of `dentalcase.lenses` (`exec` of the replaced source; the
   repository file untouched), the two tests' own checks run on `synthetic.make_case(…, MODALITIES)`:
   ```
   intact contact test passes: True | undeclared pair test passes: True
   broken contact test passes: True | undeclared pair test passes: True
   ```

9. R5A-02: `cp -a /tmp/p5cache/{fov,germ}/case …; manifest.refresh(...)`; teeth not placed whose root is in their
   planner file, then A-3 with `scan:scan-moved:lower` placed:
   ```
   fov_case dental-case/0.9
      dental-ct:3:lower scan-moved not placed but root in its planner file: [(33, ['crown_on_no_tooth'], ['limited_by_module', 'moved'])]
   germ_case dental-case/0.9  (none)
   registration's tooth 33: not_registered ['crown_on_no_tooth'] ['limited_by_module', 'moved'] semantic moved_mm 2.03 flags ['crown_fit', 'moved']
     A-3 shows 33 tooth:root True ['limited.registration=low_confidence', 'limited.registration=param_pending:fusion_crown_fit_flag_mm', 'limited.registration=param_pending:fusion_moved_flag']
     A-3 shows 33 tooth:root_length_mm 15.85 […]
   A-3 links: ['scan:scan-moved:lower']
   ```

10. R5A-12 (`case.problems` on the synthetic full case, edited in memory):
    ```
    pair 16-16 stored: []
    tooth with fdi2 stored: []
    ```

11. `DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/review5a_pt/pt`
    → `53 passed in 12.97s`.

12. `DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache python -m pytest tests/test_lenses.py -q -p no:cacheprovider --basetemp=/tmp/review5a_pt/pt2 -k "aligner or pair or planner or scans_frame or fails or failing or glossary or clinicians_confirmation"`
    → `9 passed, 33 deselected in 19.01s` (the lens 2 tests, the failing-lens test, the glossary test).

Not run: the full suites, `tests/test_serve.py`, `tests/test_build.py`, the browser tests and the breakage script
(the prompt's limits); R5A-03 and R5A-11 rest on reading the code.
