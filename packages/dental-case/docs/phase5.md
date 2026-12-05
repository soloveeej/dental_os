# Phase 5 — the lenses

Design and order of work, written on 2026-12-05 before any code of the phase, while the last breakage runs of phase 4
ran (its gate: `docs/gates/phase-4.md`); what was built, and where it differs from the design, is section 8. The
choices are decisions Д-140…Д-147, those of the review of what was built Д-148…Д-162 and of its re-check Д-163…Д-176
(`decisions.md`), taken under the user's standing
instruction of 2026-11-30 (repeated on 2026-12-01 and 2026-12-04): the brief has the user approve each lens's
specification (section 6, «Затверджую я»); the instruction says to answer the user's questions as is best and record
the answer - so each specification is recorded as a decision, which the user may change at any time. A check that
only the user can make is not replaced by it.

Requirements: PLT-LENS-01 (a lens only reads the case; its one-page specification is approved before code; it has no
thresholds of its own) and, new with this phase, PLT-FIND-01 (the finding record of brief 5.5 in the case document),
PLT-LENS-02 (a lens's three parts; an error in one lens changes neither the model nor the other lenses), PLT-LENS-03
(the general orthodontic lens: every question a finding or «не оцінено» with its reason), PLT-INV-01 (the inventory
of teeth across modalities, the clinician's object of brief 5.2). Hazards: PLT-H17 (a lens introduces its own
problem / no-problem rule), H06 (a missing finding read as normal), H13 (an illusion of completeness), H05 (an
unreviewed, unvalidated or research finding shown as a fact), H14 (automation bias), H15 (one study's mandible
position shown as the patient's bite), H02 (a side swapped), H04 (old data shown as current).

Gate (step 0b, section 8, `docs/gates/README.md`): for each lens an approved specification; each question of the lens
a finding or «не оцінено» with a reason; no thresholds of its own. Synthetic data only (brief, rule 9).

## 0. Facts (read 2026-12-05 on `main` @ `5fbd444`, from the platform's adapters, the module schemas it holds and the
modules' own fixtures in `tests/data/modules`)

What the case document carries of each module today is what its adapter takes (`adapters.py`): the kind, the
versions, the subject, the review and mode, the blocks and refusals, the module's own words, how it checked its input,
and the few observations the registration needs (teeth, centroids, jaws, planes). **No module value a lens asks for
is in the case document yet** - there is no `findings` section (case document 0.7.0). What the modules' own files
hold, for the questions of the general orthodontic lens (brief 6):

| Question (brief 6) | Module and what its file holds today |
| --- | --- |
| Skeletal relation of the jaws, growth type | dental-ceph (ceph schema 1.21): 42 measurements in its adult phantom (groups sagittal, vertical, dental, soft tissue, service, reference 3D), each with value, unit, status, the points used, uncertainty (`not_estimated` without a σ), the norm (set and source, selection, status `normal`/`high`/`low`/`borderline`/`in_range`/…/`not_compared`/`reference_only`, z, deviation, threshold 2.0 with `threshold_confirmed: false`); its interpretation rules `sagittal_class`, `vertical_type`, `incisors` disabled «до затвердження лікарем» |
| Arch form and dimensions, crowding and spacing, molar and canine relation, overjet and overbite, midlines (scans) | dental-seg 2.0 (draft 5): per tooth FDI, centroid, gingival margin, eruption, dentition; the widths, crown heights, landmarks, contacts, the arch's widths, curve, planes and dental midline `null` with its reasons (`requires_landmarks`, `not_calibrated`, `not_implemented_in_this_version`); occlusion `null` (`single_arch_document`). The brief: «після фаз 3–4 dental-seg» - not built |
| Root position and inclination; alveolar bone thickness; dehiscence and fenestration; impacted teeth; transverse dimensions; airway (CBCT) | dental-ct (`ct_analysis.v0.2`): per tooth angulation, inclination, tilt from the occlusal plane's normal, root length, crown-root ratio, bone support, bone thickness 3, 6 and 9 mm below the crest and at the apex, buccal and lingual (with `bone_present` and its own reasons where not assessed, e.g. `below_resolution`), dehiscence and fenestration margins with its verdicts `disabled` (`param_pending:…`); structures: eruption (depth below the occlusal plane, verdicts disabled), transverse (intermolar crown width, alveolar widths, molar inclinations), airway (volume, minimal area, length, `complete_in_fov`, verdict disabled). Its coverage map (`packages/dental-ct/docs/ct-analysis/coverage-map.csv`) marks dehiscence and fenestration «підозрює» |
| Face and smile | dental-photo 1.2.0: 25 parameters in its example (smile and occlusion midlines, cants, incisor and gingival display, lip line, smile arc, face thirds, symmetry, chin deviation, lip length, interlabial gap), each with value, unit, CI95, reliability class, method, calibration and its evidence; its own Ukrainian summary («ймовірно…»). dental-face 0.1.0.dev1: no measurement on a face scan in v1 (Д-98) |
| TMJ before moving teeth | dental-tmj-mri 0.12.0: per joint disc position closed and open, effusion, osseous findings, condyle mobility, DC/TMD candidates, a Wilkes imaging estimate (`not_in_v1` in its example), each with its own status, validation state (`research`) and evidence (key slices); red flags not assessed (`red_flags_assessed: false`); `needs_review`, the side and whether it is confirmed; its review `pending`; research use only |
| Blocks of mixed dentition and under 18 | each module's own (dental-ct's dentition blocks, dental-ceph's age and dentition, dental-seg's dentition); the brief: they stay blocks |

The modules' own verdicts on these values are, today, all disabled or unconfirmed: dental-ct's wait for its
parameters (`param_pending`), dental-ceph's threshold is not confirmed and its rules are off, the parameters of the MRI
module's rules are provisional (`rules_provisional_params`). So every lens's draft problem list is, today, empty - «немає
затверджених правил» - and that is the right result (brief 6).

## 1. The finding record (Д-141; case document 0.8.0; PLT-FIND-01)

`findings`: the one record of brief 5.5, made by the builder from each accepted module result **as the module gave
it** - nothing is measured, converted or judged by the platform:

- `entity`: a tooth (the FDI number as the module numbered it, in that module's namespace; which teeth are the same
  across modalities is the tooth map's, phase 2), a jaw, an arch, a joint (with its side as the module says it and
  whether the side is confirmed), a structure (airway, palate, an implant or TAD site), the face, the smile, the
  profile;
- `quantity`: the module's own key, and the platform's name for it from the findings contract;
- `value`, `unit`, `frame` (the module's: dental-ct's volume, the cephalogram's image, the photo's image);
- `uncertainty` with its kind - `ci95`, `sample_spread` or `none` - as the module gives it, never renamed into a
  probability;
- `source` (module, version, schema, the result's sha256), `source_status` verbatim, the module's own verdict on the
  value with its state (`disabled`, `param_pending`, `threshold_confirmed`…) verbatim;
- `display`: the display status from the status table (PLT-ADP-03): an unknown status stops the intake of the
  result, as it does today;
- `mode`, `validation` (the platform's: `not_validated` today), `days_from_anchor` (the study's), `link_level` (the
  study's link, where a finding's place in 3D matters), `review` (the module's and the platform's);
- `null_reason`: a value the module did not give is a finding with `value: null` and the module's own reason - never
  left out (H06).

Which values become findings is a contract, `findings.yaml` (module, format, the path in the module's file, entity,
quantity, unit, where its uncertainty, status and verdict are), held by tests against the modules' own fixtures:
in this phase the values the general orthodontic lens asks for; each later lens adds its rows. The findings of a
result an unresolved contradiction withholds are withheld with it. A module's file is never rewritten (brief 5.1).

## 2. The lenses (Д-142; PLT-LENS-01, PLT-LENS-02)

- `dentalcase.lenses`: a lens is a specification file (`lenses/<id>.yaml`: its questions, each with the findings that
  answer it, the data it needs, the blocks that stop it, where any norm comes from) and a pure function of the stored
  case document. It reads nothing else - no module file, no parameter file, no network - and writes nothing: a lens
  is computed on request (`dentalcase lens <case> <id>`, the server's `/api/lenses/<id>`) and never stored in the
  case document, so it cannot change the model.
- Three parts (brief 6): **seen** - each question with its findings and their evidence; **not assessed** - each
  question without a finding, with its reason from a closed list: `data_missing:<modality>`,
  `module_blocked:<code>`, `module_cannot:<reason>` (the module's own null reason), `result_withheld`,
  `link_not_ready`, `norm_not_verified`; **draft problems** - see Д-143.
- One lens's error is caught where the lenses are run and said as that lens's failure (`lens_failed`, the error's
  class only - no text, no path); the other lenses and the model are untouched.
- Words: every word of a lens from the glossary; «оцінка», «ймовірно»; no recommendation of treatment.

## 3. What may enter a draft problem list (Д-143; PLT-H17)

Only three things, each with its source:

1. a module's own verdict that its file says is enabled by a confirmed threshold (dental-ct: a verdict whose state is
   not `disabled` and that names no `param_pending`; dental-ceph: an interpretation rule enabled with
   `z_threshold_confirmed: true`, a norm comparison with `threshold_confirmed: true`) - today none;
2. a deviation from a norm the user verified with its source (the norm register of phase 6) - today none;
3. an entry the clinician writes (a new review decision kind, `lens_entry`: a lens, a question, a note of at most
   200 characters screened as notes are) - by its author, in the journal.

Otherwise the part says «немає затверджених правил». A lens never compares a value with a number of its own, and a
test holds that its draft problems come from these three sources alone.

## 4. Lens 1 — general orthodontics, with the inventory of teeth across modalities (Д-144, Д-145)

Its one-page specification is `docs/lenses/orthodontics.md` (recorded as Д-144): the questions of brief 6 in the
order of the table in section 0, each with the findings that answer it and what stops it. In short, on today's
modules: the cephalometric values with the module's own norm statuses, each marked «поріг модуля не підтверджено»
and the module's rules «вимкнено до затвердження»; the arch, crowding, occlusion and the scans' midlines «не
оцінено: модуль цього ще не вміє» with dental-seg's own reasons; the CBCT's per-tooth inclinations, bone thickness,
dehiscence and fenestration margins, impaction depths, transverse widths and airway values, each with dental-ct's
verdict as it stands («вимкнено: параметр не затверджено»); the photo's midlines and smile values with their
intervals and reliability; the face scan «не оцінено: виміри на скані обличчя у v1 не робляться»; the joints as the
MRI module gives them, «червоні прапорці не оцінювалися» in its words. A block of a module for mixed dentition or a
patient under 18 stays a block: the question says `module_blocked` with the module's codes.

The inventory of teeth across modalities (Д-145; PLT-INV-01): one row per tooth of the tooth map (phase 2) - present,
missing or not assessed in each modality as each module says it (dental-seg's teeth; dental-ct's teeth and the jaws
whose missing teeth it does not assess; the photo's teeth where its parameters name them), with the contradictions
the tooth map already holds. The lens renumbers nothing (brief 5.2).

## 5. The page (Д-146)

A lens panel on the viewer: the lenses, each with its three parts; a question opens its findings' evidence (the
module's own values, then the platform's checks, as in phase 3); the clinician's entry (`lens_entry`) through the
review layer, one at a time, after the lens was shown to that person for that case version.

## 6. Order of work

1. The findings contract and case document 0.8.0 (findings from dental-ceph, dental-ct, dental-seg, dental-photo,
   dental-tmj-mri for lens 1's questions), the status table's rows for them; tests against the modules' fixtures.
2. The lens framework (`dentalcase.lenses`, the CLI, the server's route, the isolation, the draft problems' three
   sources, `lens_entry`).
3. Lens 1 and the inventory of teeth; its specification recorded first.
4. The page's lens panel; the glossary's new words (`proposed`).
5. Deliberate breakages (`scripts/breakages_phase5.py`); the independent review by a separate agent, its fixes, the
   re-check; then the next lenses in the order of Р-5 (aligners → brackets → implantology and augmentation →
   prosthodontics → endodontics and restorative → the rest), each: its specification recorded → code → tests →
   breakages; the final runs and the gate record.

## 7. Not in phase 5

- A measurement of the platform's own, or a derived value from two modules' outputs (brief 6: a new requirement with
  a definition, a source, the propagation of uncertainty, a test and the user's approval) - none is proposed here.
- Norms: the norm register and its verification are phase 6 (the target state); until then no deviation from a norm
  enters a draft problem list.
- The modules' disabled rules and pending parameters: the user's, in each module's own process.
- Clinic data (brief, rule 9).

## 8. As built (2026-12-05: the framework and lens 1, with the fixes of its independent review and re-check)

Built in the order of section 6, steps 1-4, then reviewed by a separate agent (20 findings, R5-01…R5-20; decisions
Д-148…Д-162) and fixed, then re-checked by another (16 findings, RC5-01…RC5-16; decisions Д-163…Д-176) and fixed.
Where it differs from sections 1-5:

- **The finding** (`findings.py`, `findings.yaml` 0.1.0, case document 0.8.0): `finding_id`, `result_id`, `entity`,
  `quantity`, `value`, `unit`, `frame`, `uncertainty` - a list, each with its kind as the module gives it: `ci95` (a
  95 % interval), `range95` (dental-ceph's 95 % range over the unknown side of a point of one contour) or
  `sample_spread` (dental-photo's `confidence`: the share of its samples within the tolerance of their median - in its
  own words "not a calibrated probability of being right"); none beside a value not given -, `source_status` (the
  module's own codes), `verdicts` (the module's own, each with its state, its codes, its numbers as numbers and its
  words as screened lines - dental-ct's verdicts on a tooth, its bone, each side of its bone, an eruption and the
  airway, dental-ceph's norm and rules, the photo module's flag) and
  `evidence` (the module's own: dental-ceph's points, the photo's images and landmarks, the MRI's key slices, images
  and series). The rest of brief 5.5 - the source (module, version, schema, sha256), the display status, the mode,
  the validation state, the review, the study's day and link level - is the result's and its study's, joined by
  `result_id`: never written twice. A value is a finite number, a truth value, a category of lower-case letters,
  digits and `_` that the screen of notes passes (no capital letter, no date in words, no number that could be a
  card), or - for a quantity whose values the contract lists - one of them as the module's code writes it, and only
  such (dental-ceph's classes, dental-ct's Winter's classes and depths: Д-166); anything else the module gives is the
  platform's refusal: no value, the null reason `value_not_taken` with its code - never said as the module's silence
  (Д-173). A value is taken only where the module's own status says it gave
  one (ceph `ok`, dental-seg `measured` or `estimated`, photo `determined`, MRI `assessed`; dental-ct: no
  `not_assessed` mark on the way to it - the value's entity, any entity above it such as a tooth's whole `bone`, or the
  file's by the dotted path; its `limited` marks said with it as `limited.<key>=<reason>`, a tooth's limited number
  with each of its values); otherwise it is null, and the case document's `null_reasons` names
  `not_provided_by_module` with the module's codes (H05, H06). dental-ct's verdict results are taken only while the
  verdict is enabled and not marked not assessed; a list of results is said as whether it holds any, with their count
  (`result_items=n`), a table of them as a value not taken (`result=table`), a result in words (an eruption's status)
  as holding, with its words (`result=text`); a verdict state the platform does not know refuses the file
  (`unknown_status`); the depth of an eruption's tip below the plane is a value, never a result (Д-165). A part dental-ct does not give at all (a tooth's bone, the airway, the eruption or
  transverse tables, a jaw it leaves out of the transverse table) is a finding without a value, with its reasons.
  Each module's carriers: dental-ceph's range, flags, `definition_verify`, the norm's `verify` and `reason`, its
  ranges, its population (codes `population.<key>`) and its source, population and note in its own words, and each
  rule's own note (Д-171); the photo's `undetermined_reason`, side, typed value and tooth; the MRI's
  aspect reasons, the joint's own review and the provisional parameters of its rules, with every value of a joint;
  dental-seg's tooth without a number (`tooth:unnumbered`), `edentulous.state` and its arch's own null reason;
  dental-ct's teeth it says missing, its absent third molars and its jaws' teeth left without numbers. The adapter
  reads the findings with the file and refuses it (`schema_invalid`, `findings`) when the contract cannot read it or
  when a finding is one the case could not hold - the case's own schema for a finding, the contract's quantities and
  frame, the module's tooth namespace, a value its contract does not take, a code or a line of words that could
  carry a date or a card, a number that is not finite - so one odd file never stops the building of a case; the
  parser refuses the same in a stored document. Every code and every line of a module's words is screened first
  (Д-169): a date in digits, in words, in Roman numerals, spaced, or a day and month without a year, a run of five
  digits, digits grouped like a card's or a phone's - such a code's value is `redacted`, such a line `redacted`; a
  hash, a literature year or a measurement in its words passes; no list of names is held. The findings of a result an
  unresolved contradiction withholds stay in the document - they are the module's - and no lens shows them.
- **The lenses** (`lenses/__init__.py`, `lenses/orthodontics.yaml`): the CLI is `dentalcase lens <case> [--lens <id>]`
  and the server's route `GET /api/lenses` gives every lens of the case at once (`?ids=1`: their names alone, nothing
  computed and no evidence recorded). Each question: its state (`seen`, `partly_seen`, `not_assessed`), the findings
  with values, those carrying the module's verdicts, the results it rests on, the module's partial blocks, and its
  reasons from the closed list as built: `data_missing` (no study of the modality), `no_result` (a study of it holds no
  result of the kind: its module has not run, waits to run again after a change of what it ran from, or its step
  stopped - the run's state says which), `module_refused` (a refused file of the kind asked, or of no kind the
  platform could read: another kind's refusal is no reason of the question), `module_blocked` (a result its module
  withholds whole; a number dental-ct withholds), `module_cannot` (with the findings the module gave no value for,
  each with its own reasons - also beside the values it did give: H06, H13), `value_not_taken` (with the findings the
  module gave a value for that the platform did not take: Д-173), `result_withheld`, `awaiting_clinician` (the study's
  stage or age not declared: no value of a source that needs them, and no tooth by number of any source),
  `mandible_state_not_habitual` (the occlusal values a source names - dental-seg's occlusion, every measurement and
  rule of a cephalogram (Д-174), the photo's occlusion values - only from a study declared in habitual occlusion:
  brief 5.3, H15), `not_in_v1`, `norm_not_verified` (kept for the norm register of phase 6). A reason that holds
  values back - a tooth by number before the declarations, a number dental-ct withholds, an occlusal value - says how
  many (`held`) and never which: no id of a value held back reaches the page (Д-163).
  `link_not_ready` is not in it: no question of lens 1 places two modalities together. The view also gives each
  shown study's place in time and its mandible state - its day, «дата невідома», or withheld by a contradiction on
  its date, then no day said (brief 4.4, H04) -, its links to the avatar as the scene has them (each with its level
  and reasons: brief 5.5; Д-176) and the scene's layers the lens looks at.
- **Draft problems** (section 3, as built stricter): source 1 is a module verdict its module's own contract says is
  enabled by approved thresholds - dental-ct's `enabled` (it enables one only when every parameter it rests on is
  approved), dental-ceph's interpretation rule enabled with `z_threshold_confirmed: true` - on a finding the lens
  shows: a condition only with a result that holds (true, a list with items; never one its module gives as false,
  empty or not at all), a classification (a class, a depth) whatever its value - the platform judges no class
  (Д-166). dental-ceph's norm comparisons are not source 1: a deviation from a norm enters only from a norm the user
  verified (source 2, phase 6's register), and the photo module's flag compares with norms the user has not verified.
  `rules` says whether any verdict of the results a question's sources hold is so enabled, shown or held back
  (Д-170): `none_approved` - «немає затверджених правил» - today, since none is; `approved_shown` counts the shown
  ones, and with none in the list the page says «жоден показаний увімкнений вердикт модуля проблеми не дав» or,
  every one held back, «увімкнені вердикти модулів притримано разом зі значеннями». Source 3 is the clinician's
  `lens_entry`, each with its state (`stale` when the
  results its question rests on changed), the unresolved contradictions withholding any of those results and the
  results their modules withhold whole - shown as a stop (brief 5.6). An entry whose results left stays in the list
  and revocable until revoked.
- **Lens 1** (`docs/lenses/orthodontics.md`, as recorded, its rows brought to what was built - Д-144): every source
  with teeth by number waits for the study's declarations; O-1…O-3 and O-14 show a cephalogram's values only from a
  study declared in habitual occlusion (Д-174); O-4 and O-5 also show whether each jaw has teeth; O-8 adds dental-ct's
  short root, O-9 its bone loss and thin bone, O-11 its verdicts on an eruption (Д-165, Д-171); O-5 holds no
  contacts (dental-seg's example writes an empty list with no
  reason - request ЗК-24); O-7 gates the photo's occlusion values; O-12 reads dental-ct's table jaw by jaw with the
  difference of the jaws, and a jaw it leaves out is said; O-14 adds dental-ceph's soft tissue group (dental-ceph's
  `service` and `reference_3d` groups answer no question of this lens); O-16, the inventory, is per result (below).
  Its layers of the scene: the teeth, the bone, the airway.
- **The inventory** (O-16; Д-145, Д-149): one row per tooth of each accepted scan segmentation and CBCT analysis, in
  its module's own numbering - present, said missing or its third molar absent by its module (dental-ct's own
  inventory), or given without a number (dental-seg's supernumerary tooth, dental-ct's teeth left as one label), with
  the module's codes - and the registrations of the tooth map (phase 2) that placed that result's tooth, each with
  its identity and side as they stand. No row joins two modules by a number (brief 5.2); a result a contradiction
  withholds or its module blocks whole gives no tooth, a study's teeth wait for its declarations, a number dental-ct
  withholds is not listed, nor a tooth it says missing or absent in a segment whose numbering it withholds (dental-ct
  assesses the numbering per segment; those held back counted: Д-168); dental-ct's jaws whose missing teeth it does
  not assess are said with their codes (the question then partly assessed), as are a jaw dental-seg says has no
  tooth, the results' partial blocks, the unresolved contradictions on teeth in the case's order and each scan or CBCT
  study without its result. The photo is no inventory: its parameters name a tooth only as the place of a value.
- **The page** (section 5): the lens is chosen in the left panel (brief 5.7: «перемикач лінз») - the page asks for the
  lenses' names at its load and for a lens only when it is chosen (the server then records it as shown to that person:
  the evidence of an entry) -, switches the scene's layers to its own, and opens its own tab below the scene. It shows
  first the results the lens takes findings from - each with its study, its day, its mandible state, its review,
  validation and mode, the module's own words and its report (brief 5.5, 5.7) -, then the questions seen, the
  findings under their result, each group marked «не валідовано — не для клінічних рішень», each finding with its
  uncertainties by kind, the module's statuses, verdicts (with «поріг модуля не підтверджено» where the module says
  so), numbers and words verbatim, its evidence, and «сторону не підтверджено» on a joint whose side its module has
  not confirmed; the inventory's rows, their placements, the jaws not assessed and the contradictions on teeth; then
  what is not assessed - each reason with its codes, the values the module did not give or the platform did not take,
  and how many values it holds back («значень притримано, не показано: n»), never which -, then the draft problem
  list as above, a module's verdict under its result, with the form for an entry on a question that rests on results
  or holds one. Each result and each group of values carries its study's links to the avatar - their level and
  reasons, a scan's per jaw -, each placement its registration's level, and a click on a finding opens its evidence,
  its result's report as the module made it (brief 5.5, 5.7; Д-176). A lens is drawn only on the version of the case
  the page shows: one of another version shows the case
  again, the lens with it; one that does not come is said in its pane, the rest of the case shown (Д-164, Д-172). The
  decisions tab names a lens entry by its lens and question, styled as an entry (no stop, its state neutral), and
  revokes it on the lens's tab, the lens shown first. The MRI's key slices are named by their codes; the page has no
  route for MRI images yet.
