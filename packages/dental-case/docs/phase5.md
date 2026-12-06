# Phase 5 — the lenses

Design and order of work, written on 2026-12-05 before any code of the phase, while the last breakage runs of phase 4
ran (its gate: `docs/gates/phase-4.md`); what was built, and where it differs from the design, is section 8,
lens 2 (aligners) section 9, lens 3 (brackets) section 10, lens 4 (implants) section 11, lens 5 (prosthodontics) section
12 and lens 6 (endodontics and restorative dentistry) section 13. The choices are decisions Д-140…Д-147, those of the
review of what was built Д-148…Д-162 and of its re-check Д-163…Д-176, lens 2's Д-177…Д-179 and those of its review and
two re-checks Д-180…Д-195, lens 3's Д-196…Д-198 and those of its review and two checks Д-199…Д-210, lens 4's Д-211…Д-214 and those of its review and re-check Д-215…Д-221,
lens 5's Д-222…Д-225 and those of its review and two checks Д-226…Д-234, lens 6's Д-235…Д-238 and those of its review and two checks Д-239…Д-255
(`decisions.md`),
taken under the user's standing
instruction of 2026-11-30 (repeated on 2026-12-01 and 2026-12-04): the brief has the user approve each lens's
specification (section 6, «Затверджую я»); the instruction says to answer the user's questions as is best and record
the answer - so each specification is recorded as a decision, which the user may change at any time. A check that
only the user can make is not replaced by it.

Requirements: PLT-LENS-01 (a lens only reads the case; its one-page specification is approved before code; it has no
thresholds of its own) and, new with this phase, PLT-FIND-01 (the finding record of brief 5.5 in the case document),
PLT-LENS-02 (a lens's three parts; an error in one lens changes neither the model nor the other lenses), PLT-LENS-03
(the general orthodontic lens: every question a finding or «не оцінено» with its reason), PLT-INV-01 (the inventory
of teeth across modalities, the clinician's object of brief 5.2), PLT-LENS-04 (the aligner lens: the diagnostic inputs
of `dental-plan` as the modules give them, a value in a scan's frame only where that scan's jaw is placed),
PLT-LENS-05 (the bracket lens: the inputs of a fixed appliance as the modules give them). Hazards: PLT-H17 (a lens introduces its own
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
  parser refuses the same in a stored document (its screen of codes and lines since the third check of lens 5, Д-234),
  saying where and which rule, never what it found there. Every code and every line of a module's words is screened first
  (Д-169): a date in digits, in words, in Roman numerals, spaced, or a day and month without a year, a run of five
  digits, digits grouped like a card's or a phone's - such a code's value is `redacted`, such a line `redacted`; a
  hash, a literature year or a measurement in its words passes; no list of names is held. The findings of a result an
  unresolved contradiction withholds stay in the document - they are the module's - and no lens shows them.
- **The lenses** (`lenses/__init__.py`, `lenses/orthodontics.yaml`): the CLI is `dentalcase lens <case> [--lens <id>]`
  and the server's route `GET /api/lenses?lens=<id>` gives the lens chosen, recorded as shown to that person for that
  case version (`?ids=1`: their names alone, nothing computed; no choice: every lens, shown to nobody - Д-181). Each question: its state (`seen`, `partly_seen`, `not_assessed`), the findings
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
  (Д-166) -, unless its contract names the results its module's own flags raise (`flagged`): then those alone, none
  where it names none (dental-ct's root proximity, papilla risk, mini-screw site, a third molar's class and depth:
  Д-199, Д-204). dental-ceph's norm comparisons are not source 1: a deviation from a norm enters only from a norm the user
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

## 9. Lens 2 — aligners: the diagnostic inputs of `dental-plan` (as built, 2026-12-05; Д-177…Д-179)

Its one-page specification is `docs/lenses/aligners.md` (recorded before code, Д-177). What it took to build:

- **The facts** (the modules' fixtures and code, and the real dental-ct's files on the phantoms): dental-seg gives per
  tooth its crown mesh (a file reference with its sha256), null closed crown and surfaces
  (`not_implemented_in_this_version`), null frame, crown axis and zenith (`requires_landmarks`); its gingival margin,
  restoration and eruption are given in its schema's example and null in its code of this version
  (`not_implemented_in_this_version`); an object is related to a tooth both ways - the object's `attached_to_teeth`
  (instance ids) and the tooth's `covered_by_objects` (object ids), its code filling neither yet; its contacts (each
  the neighbour's instance id, points and a gap measured as a metric) are an empty list with no reason in its code and
  its example (ЗК-24).
  dental-ct's analysis gives per pair of neighbouring teeth (`pairs.interdental`) the gap between the crowns where it
  sees one (`contact_gap_mm`, else not assessed `below_resolution` with its pending resolution limit), its rounded
  twin `space_mm`, the contact's height above the crest (`contact_to_crest_mm`, not assessed `no_contact` where there
  is a gap) and its verdict `papilla_risk` (disabled, pending). Its planner file in a scan's frame
  (`cbct_planner_scan_frame`, one per fused scan visit) gives per tooth its root, crown and tooth meshes, apex and
  apices, axis, CEJ, crown tip, root length, number of roots, centre of resistance (limited until its root fraction is
  approved - and absent, with no reason, where the crest was not found: ЗК-25), its envelope (null until its margin is
  approved and the tooth reviewed - `awaiting_review`: this version passes no review to it -, or `dependency:crest`)
  and its registration's limit (`handedness_undetermined` where the handedness of the scan is not determined); a tooth it carries into the scan's frame for no reason of its own (a jaw with no scan, or
  one it could not register, a tooth with no crown paired, a crown on another CBCT tooth: `no_scan`,
  `dependency:scan_registration`, `dependency:scan_crown`, `dependency:scan_numbering`), or whose number the analysis
  withholds (its numbering reasons), only in its table of what it did not assess. Its planner file in the CBCT's frame (`cbct_planner_lps`, LPS) holds the same points with
  angulation, inclination and crest, and no meshes: not read by this lens (A-3 asks for the scan's frame).
- **The finding record** (case document 0.9.0, Д-178): a pair of teeth (`tooth_pair`, `fdi` and `fdi2`, two different
  numbers, its module's namespace); the rows of `findings.yaml` for the three sources above (dental-seg's listed values
  from its own schema); an object on a tooth by its type and how (`relation=attached`, `relation=covered`), one the
  tooth names that the file does not hold said as absent; a contact's gap a finding of the pair of the tooth and its
  neighbour (`contact:gap_mm`), one whose neighbour the file does not number said so; an interdental entry that names
  no two teeth said, never left out; a point said as given or not, its coordinates never a value; the registration's
  limit with every value of its tooth.
- **The lens** (`lenses/aligners.yaml`): A-1 dental-seg's crown per tooth; A-2 dental-ct's interdental table and
  dental-seg's contacts; A-3 and A-4 the planner file, each value only where the scan's jaw it rests on is placed on
  the patient frame through the very registration the file rests on (`needs_link`, Д-180: that registration not
  stopped, its scan's jaw placed through its own CBCT, its tooth placed by it; `link_not_ready` or
  `tooth_not_registered` otherwise, counted, with their codes) - with the shipped parameters every pair waits for the
  clinician or is stopped, so A-3 and A-4 wait until the clinician confirms a pair -, each tooth shown with its
  registration's marks and its move; A-5 never (`not_in_v1`: the target state is not in the case). The framework's gates hold a pair of teeth as a tooth (the
  declarations, the numbers dental-ct withholds - a planner file's by its study's analysis's, and in a quadrant its
  fusion does not number: `numbering_not_assessed`, the registrations' `withheld_segments`). One lens's failure leaves
  the other shown. End to end on the fused phantom: the clinician's confirmation of a visit's lower pair places that
  jaw (its link approximate - no bound is set) and the lens shows the planner's values of its teeth, naming the link.
- **The page**: the lens is offered beside the first; a pair of teeth is written `fdi=17-16`; a group of values in a
  scan's frame names the scan links it rests on, each with its level, never its CBCT study's own, and each tooth its
  registration marks, with its marks, its move and its level. The page asks the server for the chosen lens alone,
  which records it alone as shown (Д-181).
- **The independent review** (a separate agent, read-only): fifteen findings (R5A-01…R5A-15) - one critical: a second
  CBCT's planner file was shown under a scan another CBCT's pair placed, the file's own pair inconsistent -, six major
  (a tooth not placed shown; every lens recorded as shown when one is chosen - and, found by its test, the case
  schema that named the first lens alone, so an entry on the aligner lens broke the case; objects related to no
  numbered tooth silent; a breakage no test could catch; dental-ct's marks on a planner tooth and on a verdict dropped)
  and eight minor (an envelope level a number would be given for, named-only teeth counted as values held, the
  group's link on the page, a jaw with no interdental entry, a pair of one tooth twice, the tooth's flags, tests that
  held less than they said, stale words). Each fixed and held by a test and a deliberate breakage: Д-180…Д-185,
  requests ЗК-26 (dental-seg's relations of objects) and ЗК-27 (dental-ct's pairs left out).
- **The independent re-check** (another separate agent): of the fifteen findings eleven fixed, four partly; eight new
  (RC5A-01…RC5A-08) - two major: the fix of R5A-09 let a tooth the planner file names by a number its analysis withholds
  be listed once the clinician set aside the analysis and the fusion, and values the module never gave were counted as
  waiting for the clinician (A-4: 636 on the fused phantom) -, six minor (a registration whose numbers phase 2 withholds,
  the page's links of a file in a scan's frame and a late failure of a lens no longer chosen, a tooth without a number's
  crown and an object's flags, a breakage claimed and missing, stale words). Each fixed and held by a test and a
  deliberate breakage: Д-186…Д-190. As built now: every finding without a value is said with its reasons and never
  counted; a planner tooth's withheld number holds it in every lens; the page shows each file in a scan's frame on the
  scan links of its jaws (`scan_frames`), with their levels and reasons.
- **A third check** (a third separate agent): of the twelve findings re-checked eight fixed, four partly; five new
  (RC5B-01…RC5B-05) - one major: the numbering gate still counted findings without a value as values held back -,
  four minor (a jaw's row of a file whose registration does not stand headed with the link's level, the platform's own
  choice not to ask dental-seg for its crowns said as the module's, relations of objects left unsaid, stale words).
  Each fixed and held by a test and a deliberate breakage: Д-191…Д-195. As built now: every reason counts the values
  it holds back (`held`) apart from the findings without a value it holds with them (`held_not_given`); each jaw's row
  says what stops its registration (`stops`); dental-seg's `not_requested` is the platform's reason (`not_requested`);
  whether the platform's step should ask dental-seg for its crowns is the user's decision (Д-194).

## 10. Lens 3 — brackets: the inputs of a fixed appliance (as built, 2026-12-05; Д-196…Д-210)

Its one-page specification is `docs/lenses/brackets.md` (recorded before code, Д-196). What it took to build:

- **The facts** (the modules' fixtures and code): dental-seg gives per tooth a null frame, crown axis and cervical
  zenith (`requires_landmarks`) and an empty list of landmarks with no null reason (its code and its example: request
  ЗК-28); its schema has each landmark by its family (`facial_axis`, `cusp`, `incisal_edge_mid`, `marginal_ridge_*`,
  `cervical_zenith`…), its position or null with its reasons, its provenance and confidence. dental-ct's analysis gives
  per tooth its axis and crown tip (points and a direction in the CBCT's frame) and its envelope beside the bone
  thickness (`bone.envelope`, per side at the cervical, middle and apical level: null with `param_pending:envelope_margin_mm`
  or `awaiting_review` until its margin is approved and the tooth reviewed, its `margin_mm` null till then - its
  analysis passes no review to it, so this version never gives a level); per pair of
  neighbouring teeth its parallelism (`pairs.parallelism`, `md_angle_difference_deg`, + = the roots diverge apically,
  limited where the plane was borrowed) and root proximity (`pairs.root_proximity`: `min_root_distance_mm` between the
  roots below their crests (from the whole of a tooth it has no crest for, said per such tooth since lens 7: Д-265) -
  not determined below its resolution, the pair then `suspicion: possible_contact` -, where
  it is (`at_height_above_apex_mm` above the mean of the two apices along the pair's axis, `point`), its verdict
  `proximity`: critical, attention or none, disabled until its two thresholds are approved; its own flags raise
  attention and critical alone); its mini-screw sites from a position of the arch on (`structures.tad_sites`: the
  distance between the roots at each depth below the crest, `inter_radicular_mm.<depth>`, each with its own marks -
  `dependency:contact_to_crest_mm` where no crest was found, `dependency:roots_at_level` where too little root -, the
  site's `suspicion`, its verdict `suitability`: suitable, borderline or not suitable, disabled until its thresholds and
  levels are approved; no flag of its own); a jaw it does not assess is said in its inventory
  (`missing_<jaw>`: `out_of_fov`, or too few teeth to tell). A pair it leaves out of a table is left out without a
  reason (ЗК-27) - the central pairs from its sites by their own scope, a pair from its proximity where it found no
  root -, a bone level too close to the apex likewise (ЗК-29); a site outside the alveolar process no module measures.
- **The finding record** (case document 0.10.0, Д-197): an entry on the bracket lens; the rows of `findings.yaml` for
  the sources above - one function reads dental-ct's four tables per pair (interdental, parallelism, root proximity,
  sites; the interdental findings as before, and a pair another table lists said - Д-202): each value with the entry's
  own marks for the value, its level or the
  whole table, and the file's above the table (`not_assessed["pairs"]`, `["structures.tad_sites"]`), named by its
  table and level (`inter_radicular_mm.2=below_resolution`), the entry's suspicion with the values it does not give
  below its resolution and with its verdicts (a level measured, or left out for another reason, carries none: Д-206),
  the sign or origin of a signed value with it
  (`sign=positive_when_the_roots_diverge_apically`, `height_from=the_apices_mean_along_the_pairs_axis`); a table it
  does not give, an entry that names no two teeth, a jaw of the analysis's teeth with no entry and a pair one table
  lists and another leaves out (`tad_sites.11-21=no_entry`) said; a value that is no finite number where dental-ct
  writes one with a unit (a table, a list, a category, a truth value), or a site's levels that are no table, one
  finding the platform did not take, never the file refused (Д-202, Д-206); a point never read. A tooth's axis and crown tip said as given or not; its envelope per side and level named by both
  (`envelope.buccal.cervical=param_pending:envelope_margin_mm`), with the margin it took; a bone level the file gives
  for its other teeth and not one said for it (`thickness_below_crest.9.0=no_entry`); each transverse width with the
  first molars it is measured between (`molar=16`); a width it leaves out of a jaw it gives said, and, with both jaws
  given, a difference of the jaws it does not give at a level (`transverse.upper.alveolar_width_apical_mm=no_entry`:
  request ЗК-30); a third molar's Winter class and depth with the second molar they are measured against
  (`measured_against=37`, Д-205), and said where it gives none (`eruption.winter=no_entry`: request ЗК-31); a point
  that is no three numbers, an envelope level or another value with a unit that is no number the platform's refusal
  (Д-206, Д-208). dental-seg's zenith given or not, its landmarks (an empty list no
  value: `landmarks=empty_list`) and each landmark by its family, given or not, with its own null reasons. The verdicts'
  results are the values dental-ct's code writes (`values` in the contract), and the results its own flags raise are
  named with them (`flagged`: proximity attention and critical, the papilla's high, no site, no Winter class or depth -
  those are words of its «unerupted» flag, whose own verdict is the status) - only those enter a draft problem list
  (Д-199, Д-204).
- **The lens** (`lenses/brackets.yaml`): B-1 the crowns' reference points and axes (dental-seg and dental-ct, each in
  its own frame, each point or axis given or not) with dental-ct's angles; B-2 the parallelism and proximity tables;
  B-3 the sites, and `not_in_v1` for a site outside the alveolar process; B-4 the bone thickness and the thin-bone
  verdict, dehiscence and fenestration, the envelope in the CBCT's frame and the transverse table. Every value waits for its study's
  declarations; a tooth or a pair with a number dental-ct withholds, and a width measured between such a molar, is held
  back and counted (Д-201). A jaw a source does not cover is said (`jaws`, Д-200): dental-ct's own word that it does
  not assess a jaw (`jaw=upper`, `missing_upper=out_of_fov`), per study - a planner file in a scan's frame by its
  study's analysis, which says it (`no_result`, `jaws=not_assessed` with none in the case: Д-205); a jaw no scan of the
  case has an accepted dental-seg result of, once for the case (`no_result`, `jaw=lower`) - lenses 1 and 2 likewise
  (O-4…O-12, A-1…A-4).
  No source of the lens is a dental-ct file in a scan's frame: none needs a link (B-1's dental-seg findings are in the
  scan's own frame, by its own numbering, as lens 1's).
- **The page**: nothing new - a pair of teeth is written by its two numbers, a finding's codes as codes, each reason
  with its codes and counts (sections 8 and 9).

## 11. Lens 4 — implantology and augmentation: the inputs of an implant site (as built, 2026-12-05; Д-211…Д-221)

Its one-page specification is `docs/lenses/implants.md` (recorded before code, Д-211); Р-5 makes implantology and
augmentation one step, so one lens (`implants`, I-1…I-6). Reviewed by a separate agent (R5E-01…R5E-14: one critical,
seven major, six minor) and fixed (Д-215…Д-219); the fixes re-checked by another (RC5E-01…RC5E-07: two major, five
minor; R5E 13 fixed, 1 partly) and fixed (Д-220, Д-221). What it took to build:

- **The facts** (the modules' fixtures and code): dental-ct's analysis gives a site per missing tooth of the positions
  its `tooth_scope.implant_site_to_position` covers (`structures.implant_sites`: its `status` - `site`, `implant
  present`, `no bone found under the site` -; its share of the gap between the nearest present teeth of its quadrant,
  the gap estimated from their crown centres and typical half-widths and apportioned among its missing teeth by their
  typical crown widths (`typical_md_width_mm`, pending); for a site the bone's height, the ridge's width at its
  `ridge_width_levels_mm` below the crest, the crest's distance to the canal (lower) or the sinus floor (upper) - not
  determined below its resolution, the site then `suspicion: possible_contact` -, its verdict `available_length_mm`, a
  length, disabled until its margins are approved, with `limited_by` and `safety_margin_mm`; its points `site_point`,
  `crest_point`). A site's neighbours, its place along the arch and its jaw are its quadrant's teeth's: it rests on that
  quadrant's numbering, which dental-ct withholds per segment or limits per tooth, and writes the sites untouched. It
  takes a gap below its technical `implant_min_space_mm` as no site and writes nothing for it, nor for a place beyond its
  scope (a third molar's); an upper site whose column reaches no sinus floor has no distance and no reason; a ridge
  level with no bone segment is null with no reason. Per tooth of its scope (upper from its `sinus_from_position`, lower
  from its `canal_from_position`) it gives the root's and the apex's distance to the sinus or the canal of its side
  (`structures.sinus_canal`, `relation`: possible contact, contact, close, separate; its flags raise a contact and a
  possible contact alone), and nothing for a tooth outside that scope; a root it relates to nothing (the structure not
  in its segmentation, the tooth no root points) gets a record of every value not assessed with the reason, the
  relation too, the side and no verdict. It names no tooth a site lies between. dental-seg's edentulous block gives its
  state and the ridge's crest line and profile, each with its own null reason (its code: none of them yet,
  `not_implemented_in_this_version`; its example of an edentulous arch: a crest line), and its saddles - its code an
  empty list with no reason -, a saddle by its `from_site` and `to_site`, which it does not define further. Its
  numbering checks (a tooth across the midline, an arch order reversed, the upper teeth below the lower) limit the teeth
  they name, every tooth for the last, and leave the sites untouched; teeth it leaves without numbers
  (`unnumbered_teeth_left`) get no site and no relation. No module gives the mucosa's thickness, a defect's volume, the sinus's
  septa, membrane or volume, or bone density (a CBCT has no Hounsfield units).
- **The finding record** (case document 0.11.0, Д-212): an entry on the implant lens; the structures `implant_sites` and
  `sinus_canal`; a value the contract lists may hold parentheses and run to 61 characters (dental-ct's «possible contact
  (below the resolution limit)», 45). A site is a finding of the missing tooth's number in dental-ct's numbering, each
  with `rests_on_quadrant=<q>` (Д-215): `implant_site:state`, `:mesiodistal_space_mm` (with
  `basis=share_of_the_gap_by_typical_crown_widths`, Д-216), `:bone_height_mm`, `:crest_to_canal_mm`,
  `:crest_to_sinus_floor_mm`, `:ridge_width_mm:<level>`, `:verdict:available_length_mm` (its unit mm in the record, a
  number or the platform's refusal: Д-216; with `limited_by=…`, `safety_margin_mm=…`), each value with its own marks,
  the site's suspicion with a distance below the resolution and with its verdict (Д-206); a distance a site does not
  write (`crest_to_sinus_floor_mm=no_entry`), a missing tooth or an absent third molar with no site
  (`implant_sites.<fdi>=no_entry`: the file's inventory and its sites compared), an entry that names no tooth and
  widths that are no table said. A root's relation per tooth by the structure dental-ct names (`root_to_sinus:*`,
  `root_to_canal:*`, with its verdict; an entry of another structure refused alone; a root related to nothing read value
  by value with its reason, the relation said too); a tooth of the analysis outside its scope said by the structure of
  its jaw (`root_to_sinus`, `root_to_canal`: `sinus_canal.<fdi>=no_entry`, Д-216). dental-seg's edentulous state with
  its own reason, its ridge's crest line and profile said as given or not (never their points or the file), its saddles
  each a finding of its arch with `from_site=` and `to_site=` (its words: Д-216) and its length, an empty list no value
  (`saddles=empty_list`). The relation's results flagged as dental-ct flags them (`flagged`), an available length never
  (dental-ct's note on every site with a length selects none: Д-214; every `flagged` list of dental-ct's held to its
  `collect_flags` by a repository test).
- **The lens** (`lenses/implants.yaml`): I-1 the sites (and `not_in_v1` bone density), I-2 the roots' angles and their
  relation to the sinus and the canal, a tooth outside dental-ct's scope said (and `not_in_v1` the site's neighbours),
  I-3 the scan's edentulous state, ridge, saddles, restorations, objects and occlusion - the occlusion only from a study
  declared in habitual occlusion (H15; Д-215) - (and `not_in_v1` the mucosa's thickness), I-4 `not_in_v1` (the target
  state), I-5 the ridge's crest line and profile as dental-seg gives them (and `not_in_v1` a defect's geometry and
  volume), I-6 the sinus as dental-ct gives it (and `not_in_v1` its septa, membrane and volume). Every CBCT and scan
  source waits for its study's declarations and says the jaws it does not cover (`jaws`); a root with a number
  dental-ct withholds is held back and counted, and a site in a quadrant where it withholds a number (rule 3.6: Д-168's
  rule for an absence), in a jaw one of whose numbers its numbering checks limit (the tooth they name may stand in the
  other quadrant: Д-220) or in a jaw whose teeth it left partly unnumbered (Д-215); the teeth it left unnumbered are said
  in I-1, I-2 and I-6 (Д-220). A verdict two questions show is one item of the draft list (Д-215). Its layers: the bone, the teeth, the sinuses and the restorations.
- **The page** (Д-217): what any lens does not assess in this version is said in the glossary's words beside its code
  (`lens_nv_<code>`, uk and en, for the ten codes of lenses 1-4).

## 12. Lens 5 — prosthodontics: the inputs of a prosthesis (as built, 2026-12-06; Д-222…Д-234)

Its one-page specification is `docs/lenses/prosthodontics.md` (recorded before code, Д-222): one lens
(`prosthodontics`, P-1…P-6). Reviewed by a separate agent (R5F-01…R5F-16: two critical, five major, seven minor, two
nits) and fixed (Д-226…Д-230); the fixes re-checked by another (RC5F-01…RC5F-07: three major, three minor, a nit; R5F 13
fixed, 3 partly) and fixed (Д-231…Д-233); those fixes checked a third time by another (RC5G-01…RC5G-08: seven minor, a
nit; RC5F 5 fixed, 1 partly, RC5F-02's premise unreachable) and fixed (Д-234). What it took to build:

- **The facts** (the modules' code, schemas and fixtures): dental-ct's analysis gives its restorations
  (`restorations`, its `findings.py` `restorations`): the crowns, bridges and implants its segmentation labels, each a
  connected piece above its `restoration_rule.min_mm3`, with its volume and centroid, every numbered tooth in a ring
  around it (`touches_teeth`), the one with the most voxels in that ring (`on_tooth`: the tooth it sits on - for an
  implant the tooth it touches most, no site), a bridge's abutments (the teeth with at least its
  `bridge_abutment_fraction` of that tooth's voxels), an implant's length (its extent along its principal axis) and
  diameter (a cylinder's of its volume and length); a crown with no numbered tooth in its ring sits on none; it names
  an implant's site nowhere; a blocked result gives the table empty and not assessed. Per tooth (`teeth.py`
  `measure_tooth`), along the axis from the apex (the mean of its apices): the root's length to the CEJ, the crown's
  (the tooth's `length_mm` - to its most coronal point, from the apex or from its most apical point where that lies
  beyond the apex - less the root's), their ratio (none, no reason, for a root not longer than its
  `ratio_min_root_mm`), the root in bone (to the bone crest, at most the tooth's length), the CEJ's height less the
  crest's, the bone support (the apex to the crest, at most to the CEJ, over the apex to the CEJ, in percent), the roots
  it counts (1 where it finds no root piece of its size, its default), and the crown tip's signed distance to its jaw's
  occlusal plane (`frame.py` `JawFrame.height`: positive beyond the plane towards the opposing jaw). A CEJ it only
  estimates - not found on the enamel, or under a crown - leaves every value from the CEJ not assessed
  (`cej_not_found`, `restoration_covers_cej`); where it finds no crest it writes none of the bone's values and says why
  on the tooth's bone (`not_assessed.bone`: `dependency:crest`; no plane: `dependency:occlusal_plane`); where a jaw has
  too few teeth for a plane of its own it measures them against the opposing jaw's, flags each of its teeth
  (`frame_borrowed`) and marks some of what it computes from that plane (`dependency:frame_<jaw>`: the teeth's values
  from it, their bone, the pairs, the third molars) - not the root in bone, the verdicts on its values, root proximity,
  a root's relation below the crest or a planner file's envelope, which rest on it too; its own list of the values from
  the plane (`teeth.py` `FROM_FRAME`) holds the CEJ, found on a profile laid out in the plane's directions. For such a
  jaw it gives no implant site, no transverse width and no third molar's Winter angle and class or Pell and Gregory
  depth (they use the jaw's own plane alone): what the platform reads of them is not given. Its flags raise a short
  root and bone loss while they hold. dental-seg's schema 2.0 gives an arch's Kennedy class (I-IV, its modifications, `status: estimated`, its
  assumptions in words - its control of its hazard H18, a class shown as definitive -, an override, its null reasons),
  its surveying (a path of insertion, a survey line, an undercut map at each of three depths, guide plane candidates),
  its denture landmarks (sixteen names, each a point or a line with its confidence and provenance) and its vibrating
  line (always null), and per tooth a preparation (its margin's segments with their visibility, an insertion axis, an
  undercut and a reduction map); its code writes the state, the ridge and the Kennedy class null
  (`not_implemented_in_this_version`), the surveying null (`not_requested` - no option of its command asks for it), no
  denture landmark and no reason (an empty list), the vibrating line null (`not_derivable_from_scan`) and every
  preparation null (`not_implemented_in_this_version`); its examples: a landmark on the edentulous arch, a preparation
  on tooth 16 of the mixed arch, a Kennedy block with its Applegate assumption. dental-photo's occlusal cant is the line
  through the upper canine tips (`ie_13`, `ie_23`) against the interpupillary line. No module measures the
  interalveolar distance, and none names the teeth that could bear a prosthesis.
- **The finding record** (case document 0.12.0, Д-223): an entry on the prosthodontic lens; the structure
  `restorations`. dental-ct's per tooth `tooth:root_length_mm`, `:crown_length_mm`, `:crown_root_ratio`,
  `:root_in_bone_mm`, `:cej_to_crest_mm`, `:bone_support_pct`, `:n_roots`, `:tip_to_occlusal_plane_mm`, each a number
  or the platform's refusal (a count of roots too), with what it is as codes (`basis=…`, `sign=…`: its definition, held
  to its own numbers by a test) and its own marks, a value it does not write said (`<value>=no_entry`, a bone value with
  its reason for the tooth's bone); its restorations - a crown a finding of the tooth it sits on with `touches_tooth=<n>`,
  one on no tooth, a bridge and an implant by their place (`crown=<k>`, `bridge=<k>`, `implant=<k>`) with `on_tooth=`,
  `abutment=` and `touches_tooth=`, an implant's `restoration:implant:length_mm` and `:diameter_mm` with their basis and
  the implant's teeth -, the table not given or not assessed one finding with its reasons, a part that is no list, an
  entry that is no restoration and one whose teeth are no tooth numbers refused; never a volume or a centroid.
  dental-seg's `edentulous:kennedy` (its classes listed by the contract; its status and assumptions in its own words
  as a verdict `kennedy` with screened lines, never a code; a class whose assumptions cannot be read refused),
  `:surveying` (each part given, not taken or not given with its own reason, never a direction, a line or a file),
  `:denture_landmark:<name>` (given or not, its provenance and confidence; an empty list no value, ЗК-37; an entry that
  is no landmark or names none refused), `:vibrating_line` (a line, or not given; anything else refused); per tooth
  `tooth:preparation`, `:preparation_margin` (its segments counted by visibility; a segment that is none of dental-seg's
  refuses the margin), `:insertion_axis`, `:undercut_map`, `:reduction_map`.
- **The lens** (`lenses/prosthodontics.yaml`): P-1 the defects - dental-ct's inventory, a site's state, its
  restorations; dental-seg's edentulous block, restorations and objects (and `not_in_v1` which teeth could bear a
  prosthesis); P-2 the occlusal plane - dental-seg's planes, each crown tip's distance to its jaw's plane, the
  cephalogram's functional occlusal plane angles only from a study declared in habitual occlusion (H15), the photo's
  cant; P-3 `not_in_v1` (the interalveolar distance, defined nowhere); P-4 dental-ct's crown, root and bone values per
  tooth with their verdicts as they stand, its crowns and bridges, dental-seg's restorations; P-5 dental-seg's
  restorations and preparations; P-6 the TMJ as O-15 shows it (and `not_in_v1` the target state). Every CBCT and scan
  source waits for its study's declarations and says the jaws it does not cover; a restoration rests on every tooth
  number it names - the tooth it sits on, its abutments, the teeth in its ring (`RESTS_ON`), an implant's measurements
  with it - and an absence on the numbering of its segment (`ABSENCES`, as a site on its quadrant's: Д-168, Д-215,
  Д-220): each held back, counted, where dental-ct withholds or marks a number they rest on, in a jaw a numbering check
  limits, and in a jaw it left partly unnumbered (a restoration there too: Д-231). A verdict enters the draft
  list as section 3 allows, once. Its layers: the teeth, the bone and the restorations.
- **Every lens** (Д-226, Д-228, Д-231, Д-232, Д-234): a value dental-ct measured against a plane borrowed from the
  opposing jaw - marked so, or of a jaw it flags (`_borrowed_jaws`, from the result and its study's analyses: a planner
  file's jaw by its analysis's flag), but what it takes from its segmentation alone (`FRAME_FREE`: its inventory, its
  restorations, the roots counted, the axis, the crown tip, the apex and a structure's distance at the apex - not the
  CEJ, which it lists among the values from the plane, nor a root mesh cut at it) - is an occlusal value: held back,
  counted, from a CBCT not declared in habitual occlusion (`frame_borrowed=<jaw>`), shown, marked, from one that is; a
  number dental-ct marks on a tooth's values - which its adapter lists in the result's `numbering_withheld`, read by
  every question - is held in every question, whichever table names it, and read a second time from the findings for
  a document whose findings and observations disagree (`_marked_numbers`); a tooth's values dental-ct leaves out or
  limits because a crown or a bridge covers its CEJ (`restoration_covers_cej`, a planner file's copy too) are held with
  that restoration wherever a number or a label holds it, whether or not the question reads it; a tooth
  in a scan's frame is placed - its registration, level, marks and move named - and its link named only beside a value of
  it that every gate lets through; the inventory of teeth (O-16) holds as every question does; the platform's own
  `not_requested` is only the codes of an option its step does not pass (`PLATFORM_UNASKED`: dental-seg's crown meshes)
  - any other module `not_requested` is the module's word.
- **The page**: the three not-in-v1 codes in the glossary's words beside them (`lens_nv_*`); the page test of the lens.
- **The self-check** (before the review): the contract's `lens` of each row held to the questions that read it by a
  test - the column was short of lens 1's O-14 (the soft tissue measurements) and of lens 3's B-1 (a tooth without a
  number, an arch without teeth) as well as of lens 5's; dental-ct's definitions read from its code; a count of roots a
  number; a landmark that is no entry or names none and a margin segment that is none of dental-seg's refused, never
  dropped (Д-224).
- **The review** (R5F-01…R5F-16; Д-226…Д-230): an absence in a segment whose numbering dental-ct withholds was shown
  in P-1 (critical: now held as O-16 holds it); the interalveolar distance was defined in the page's words without a
  source (critical: now defined nowhere, the definition asked of the user); dental-seg's surveying `not_requested` was
  said as the platform's omission; a tooth's bone reason was not read; the Kennedy class reached the page without its
  assumptions; a value against a borrowed plane was shown from any CBCT; a breakage was not caught; the crown's basis
  was not dental-ct's; the definitions were held by a copy of themselves; a restoration's unreadable teeth were dropped
  in silence and an implant's measurements stayed shown when it was held; words, breakage entries for the controls no
  entry broke, nits.
- **The re-check** (RC5F-01…RC5F-07; Д-231…Д-233): P-1 held absences that O-16 showed, untested (now one rule, and
  tests); on a document whose findings carry dental-ct's numbering mark and whose observations do not list the tooth,
  a crown on it was shown in P-1 while P-4 held it, as were O-11's and O-12's values - the shared gate learnt a mark
  only from the question's own findings (now read from all of a result's findings too; the third check showed such a
  document is none the adapter writes: RC5G-01); the borrowed-plane gate held only what dental-ct marks (now every
  value of a flagged jaw but its segmentation's own; request ЗК-39); the definitions test let a definition go;
  controls without a breakage entry; a crown in a partly unnumbered jaw shown by a neighbour's number (now held with
  the label); words.
- **The third check** (RC5G-01…RC5G-08; Д-234): the re-check's record of RC5F-02 described a defect no document the
  platform builds has (the adapter lists a marked tooth in `numbering_withheld`) - corrected, a test of the mark as the
  adapter writes it; three controls held by no test (O-16's count of the absences held with a jaw's label, the axis,
  crown tip and restorations of a borrowed jaw, a planner file's jaw flagged by its analysis); the absence tests chose
  their expectations through the lens's own list; a held value's tooth still placed and its link named (now recorded
  after every gate); the apex and a structure's distance at it held though they are the segmentation's own; a crown P-4
  held still named by its tooth's `restoration_covers_cej` (now held with it); the stored document's parser screened no
  code and no line of a module's words (now it does, and says a schema problem by its place and rule, never what it
  holds there); words.

## 13. Lens 6 — endodontics and restorative dentistry: the inputs of a tooth's treatment (as built, 2026-12-06; Д-235…Д-255)

Its one-page specification is `docs/lenses/endodontics.md` (recorded before code, Д-235): one lens (`endodontics`,
E-1…E-7) for both, as Р-5 makes them one step. What it took to build:

- **The facts** (the modules' code and their own outputs): dental-ct's analysis (`analysis/findings.py`, run per tooth
  by `pipeline.py`) writes a tooth's root-canal filling finding where its rule (F06, `root_filling_rule`: pending)
  finds very dense material in the root's core - its kind (`root canal filling suspected`, or `dense material in the
  crown (restoration)` where too little of it lies in the root), for a filling in the root its extent along the axis
  and its end against the apex (h = (point - apex) . axis; negative past the mean apex, with `beyond_mean_apex`; below
  the resolution not assessed), its kind limited where the boundary of crown and root is only estimated
  (`cej_not_found`); nothing where it finds none or no root core - no reason either way. Its own documents say a post is
  not told apart from a filling (`root_filling_rule`'s note, its R-END-01); its output does not. From a label map with the pulp
  (its schema v2) it writes the pulp's volume (its pulp labels' voxels; none below `pulp_min_mm3`: in clinical mode
  `research_only`, in research mode `below_resolution`) and the end of the visible canal (the pulp's most apical point
  above the apex - the mean of its apices - along the axis, or not assessed below the resolution, which it also says of
  an end at or past the mean apex); whether it found the pulp only in research mode (F07, an experimental sign); with no
  pulp in its label map, no entry. Its root length is one per tooth, from the mean of its apices to the CEJ. In research mode only it looks for a
  darker zone near the apex (F12, `periapical_rule`: pending) at a tooth whose crown tip is not below the plane by more
  than `below_plane_skip_mm` (a protective filter - and where a jaw has no plane at all, a tip with no distance to one,
  at every tooth of it: its filter not applied) - its relative drop of grey, given only at or above `min_relative_drop`, its grey values
  dropped when written; in clinical mode it says both experimental signs are not assessed for the whole file
  (`not_assessed.periapical_lucency`, `not_assessed.pulp_visibility`: `research_only`). Its flags on them are a note
  (`root_filling`) and experimental signs (`no_pulp`, `periapical_lucency`), no verdicts. Its own phantom can label
  the pulp (`PhantomConfig.pulp_labels`), its command not: the fixtures `dental-ct/pulp/` are that phantom with its
  record written as `dentalct phantom` writes it, analysed by `dentalct analyze` in both modes. dental-seg's tooth
  gives a restoration (its code: null, not implemented in this version), no defect; dental-photo gives no tooth's
  surface; no module detects caries or counts canals.
- **The finding record** (case document 0.13.0, Д-236): an entry on the endodontic lens; dental-ct's `root_filling`
  (its kind as the contract lists it - one of its words alone, Д-240 -, a filling in the root said with its own limit,
  `limit=post_not_told_apart_from_filling`, Д-244), `root_filling:extent_mm`, `:closest_to_apex_mm`, `pulp` (its
  absence, with the label map's schema), `pulp:volume_mm3`, `:canal_end_to_apex_mm`, `:detected`,
  `periapical:relative_drop`, `tooth:apex` (given or not, with the count of the apices it is the mean of: Д-243) - the
  measures, the pulp's values and the sign each with its definition as codes (`basis=…`, `sign=…`; `sign=experimental`
  on the experimental signs; the kind in the root with its limit alone, the kind in the crown with its definition and
  its limit - Д-253 -, an absence and the apex with none), all with their own marks, the file's own
  reasons for the whole file where it gives them; the experimental signs from a result in research mode alone, from
  another its own reason or its mode, an entry there refused (Д-241), a sign from a jaw with no plane said with its
  filter not applied (`below_plane_skip_mm=not_applied`, Д-249); the crown's dense material said with what dental-ct's
  rule decided - less than its root minimum of it below the boundary of crown and root - and that a root filling under
  it is not excluded, never «no root filling» (Д-250, Д-253); a canal's end below the resolution said with what it may
  be (Д-250); an entry that is no entry, a kind its code does not write and a finding that is no truth value refused; a
  volume of dense material in a crown and the grey values never read. The contract's forms of a value (Д-240, Д-251,
  Д-254): `given: true` - true or none - on 40 rows of lenses 1-6 (those said as given or not, those written true where
  the module names them), `truth: true` - true, false or none - on whether the pulp was found, `none: true` - none alone
  - on the 18 rows of a part a module does not give; none of them, nor a listed row, takes a unit, asked before
  dental-ct's units; a test classes every row of the contract.
- **The lens** (`lenses/endodontics.yaml`): E-1 the inventory of teeth as lens 1's O-16 (one function, the same rows);
  E-2 the restorations (dental-ct's crowns, bridges and implants, each resting on every tooth it names, and its
  root-filling finding's kind - its dense material in a crown is its restoration mark: Д-245, Д-253; dental-seg's restoration
  of each tooth and the objects on it); E-3 the root-canal filling finding; E-4 `not_in_v1` (caries, a crown's visible
  defects); E-5 the pulp (and `not_in_v1` the number of canals); E-6 each tooth's root length (one per tooth, from the
  mean of its apices), the roots counted and the apex given (and `not_in_v1` the working length); E-7 the sign near the
  apex. Every CBCT and scan source waits for its study's declarations and says the jaws it does not cover; every value
  holds as in every lens - by a number dental-ct withholds or marks, with a restoration held by number or label (a
  crowned tooth's values from the CEJ), with a borrowed plane but what dental-ct takes from its segmentation alone (the
  pulp, the apex, the roots counted, the restorations, the inventory: `FRAME_FREE`) - the sign near the apex, a given
  one too, waits with its jaw: which teeth dental-ct looks at is its protective filter on the plane (Д-242); from a jaw
  with no plane at all it stands, said with its filter not applied (Д-249). No verdict
  of its findings: its draft list «немає затверджених правил». Its layers: the teeth, the restorations and the bone.
- **The page**: the four not-in-v1 codes in the glossary's words beside them (`lens_nv_*`); the inventory as lens 1
  shows it; the page tests of the lens - on the demo case, and on dental-ct's pulp fixture in research mode with a
  filling and a sign (each value with what it is, the experimental signs marked so, the post's limit, the apices'
  count: Д-247).
- **The self-check** (before the review): a kind dental-ct's code does not write was said with `kind=null` beside the
  platform's refusal (now the refusal alone); the inventory's rows name both questions that read them; the definitions
  read from dental-ct's code (their tests held the platform's values to the same file's - no definition: R6-10, now
  the pulp's held to dental-ct's phantom, Д-247); five controls no test
  held, found while writing the breakages - the wait for the declarations, a jaw not covered, a clinician's entry, a
  tooth's marks on its endodontic values, dental-ct's mark on a sign near the apex - each now held by a test (Д-237);
  request ЗК-40. Its breakages: 64 entries in `scripts/breakages_phase5.py` (and 14 of earlier lenses brought to its
  texts) - with those of its review and re-check, below.
- **The independent review** (R6-01…R6-13: 0 critical, 3 major, 10 minor; Д-239…Д-248): the new fixtures' names failed
  the adapters' test, before the package's full run (renamed as dental-ct's other variants); a listed kind taken when it
  was a truth value or a number, and a value said as given or not taken as a word by the parser (one of the listed words
  alone; `truth: true`); the experimental signs gated by dental-ct's marks, never by the result's mode (research alone);
  a given sign held with a borrowed plane without a recorded reason (its reason recorded: dental-ct's protective filter);
  «each root's length» (one per tooth; the apices counted); a post not told apart (dental-ct's own limit, carried); the
  crown's dense material outside the restorations (E-2 reads it); a canal's end past the mean apex said below the
  resolution (said, ЗК-40 (f)); a malformed sign said as the platform's refusal beside dental-ct's own reason (its
  reason wins); tests that held no definition, and five gaps in the tests' evidence (each now held); wording; a mark
  said twice. Each fix of the code held by a test and a breakage entry (a rename and words need none).
- **The re-check** (RC6: 11 of R6 fixed, 2 partly; RC6-01…RC6-05: 2 major, 3 minor; Д-249…Д-252): the parser's new
  rules bypassed by a unit on dental-ct's rows (asked first now); a jaw with no plane at all looked at whole by
  dental-ct, its sign shown with nothing said (said now: the filter not applied); rows written true alone or none alone
  left unmarked (marked: Д-251, Д-254); two safeguards only in glossary meanings the page never shows (carried as
  codes); records that claimed more than was done (brought to it).
- **The third check** (RC6C: 5 of RC6 and its residues fixed, 2 partly; RC6C-01…RC6C-05: 1 major, 4 minor;
  Д-253…Д-255): the crown kind's new code said «not a root filling», which dental-ct's rule does not decide (said now
  as what it decided, with a root filling under its minimum not excluded); an absence row left unmarked, and `false`
  taken where the extractor writes true or none (three forms of a value; every row of the contract classed by a test);
  the no-plane tests planted in a state dental-ct cannot write (planted as it writes); Д-242's wording and reason (now
  the mandible's position, H15). Lens 6's breakage entries against 35bc1ca: 99 with new names (lens 6's, its review's,
  its re-check's and its third check's - 97 of the code and the fixtures, 1 of the page - and one earlier entry
  renamed) and 15 earlier ones brought to new texts: 114 to run.

## 14. Lens 7 — oral surgery: the inputs of impacted teeth, third molars and extractions (as built, 2026-12-06; Д-256…Д-267)

«The rest» of Р-5, in its order (Д-256, answered under the standing instruction): oral surgery, preparation for
orthognathic surgery, periodontology, gnathology and the TMJ, paediatric dentistry; aesthetics with the target state in
phase 6. Lens 7's one-page specification is `docs/lenses/surgery.md` (recorded before code, Д-257): one lens
(`surgery`, S-1…S-6). What it took to build:

- **The facts** (the modules' code and their own outputs): dental-ct's analysis (`analysis/structures.py`
  `eruption_status`) lists in `structures.eruption` a tooth whose crown tip lies deeper under its jaw's occlusal plane
  than the smaller of `below_plane_skip_mm` and `impacted_depth_mm` - its depth (`tip_below_plane_mm`) and its verdict
  `status` («below the occlusal plane (unerupted, impacted or infra-occluded)», disabled until `impacted_depth_mm` is
  approved) -, and a third molar with a distance to its plane - every lower one, an upper one where it lies deep or has
  its second molar and its jaw's own plane (its pipeline gives eruption_status the jaws' own planes, never a borrowed
  one: with a borrowed plane it writes no angle, class or depth): with its second molar and its jaw's own plane, the
  angle of its axis against the second molar's (`winter_angle_deg`: each axis's angle from the jaw's occlusal direction
  towards mesial - from the third molar's crown centre to its second molar's, in the plane -, the third molar's less the
  second's; its `winter_class` reads a positive angle above `vertical_max` as mesioangular), its Winter class and its
  Pell and Gregory depth (A, B, C: its crown tip against the second molar's crown tip and CEJ); a lower one its relation
  to the canal - the same function's record as `sinus_canal`'s (`relation_or_not_assessed`). An upper third molar
  neither deep nor with its second molar and its jaw's own plane gets no entry, nor does a tooth with no distance to its
  plane; it writes no reason for either (ЗК-31). Every tooth's crown tip against its plane is in its teeth table
  (`tip_to_occlusal_plane_mm`, P-2's), with its reasons where it has no plane. A root's distance to the canal or the
  sinus and the roots' proximity of a pair it measures from the root below the crest - from the whole tooth, crown
  included, where it has no crest for it (none found, or no plane to find one from), and nothing in its output says
  so (Д-265). A jaw's transverse table, like a third molar's angle, class and depth, it measures in the jaw's own plane
  alone (Д-266). Its analysis writes no uncertainty band of the canal. It gives no class against the ramus, no root's
  shape, no pathology around a tooth, no difficulty. Its own analyses of its phantom (the fixtures) list 38 with its
  angle (42 degrees); three more, of variants of its phantom made by its own commands, hold a third molar without its
  second molar, a lower jaw that borrows the upper's plane and no plane at all (Д-264). dental-seg's tooth gives an
  eruption (its code: null, not implemented in this version).
- **The finding record** (case document 0.14.0, Д-258): an entry on the oral surgery lens; dental-ct's eruption table
  read by one function for O-11, S-2 and S-3: `eruption:winter_angle_deg` (deg, its definition as codes, named with
  its second molar - held to dental-ct's numbers on its fixtures and its sign to its own classes by a repository
  test); a third molar listed without a depth said with what that means, one listed without its angle said
  (`no_entry`), one not listed said - angle, class and depth - with the tooth's own reasons for a missing distance to
  its plane, an entry that is no entry refused. The contract's `lens` column names S-1…S-5 on the rows they read.
- **The lens** (`lenses/surgery.yaml`): S-1 the inventory of teeth as O-16; S-2 dental-ct's crown tip of every tooth
  against its plane (Д-260), its depth below the plane and status, dental-seg's eruption; S-3 the third molar's angle, Winter class and Pell and Gregory depth against its
  second molar, the third molars dental-ct says absent (and `not_in_v1` the class against the ramus); S-4 each root's
  distance to the canal or the sinus of its side with its relation, as lens 4 reads them (and `not_in_v1` the canal's
  uncertainty band, in I-1 and I-2 too: Д-262); S-5 the roots counted, each
  tooth's root length and the roots' proximity per pair of neighbours (and `not_in_v1` a root's shape); S-6
  `not_in_v1` (pathology around a tooth, an extraction's difficulty). S-2…S-5 say the teeth of a jaw dental-ct left
  without numbers. Every CBCT and scan source waits for its study's declarations and says the jaws it does not cover;
  every value holds as in every lens - by a number dental-ct withholds or marks (a third molar's values by its second
  molar's), with a restoration held by number or label, with a borrowed plane but what dental-ct takes from its
  segmentation alone or measures in a jaw's own plane alone (a third molar's angle, class and depth: their absence
  with a borrowed plane stands, said so - Д-261). The brief's words beside the canal (brief 5.7) are in S-4's own
  words - and in lens 4's I-1 and I-2, which show distances to it too: a test holds them on every question that reads
  one or what rests on one -, and each draft list item shows its question's words beside its code (Д-262). Its draft list: an enabled
  verdict as section 3 lets it (a tooth's status while it holds, a relation or a proximity as dental-ct flags it, a
  class and a depth never by themselves) - today «немає затверджених правил». Its layers: the teeth, the bone and the
  sinuses.
- **The self-check** (Д-259): the canal's words missing on lens 4's I-1 and I-2; dental-ct's third molar angle unread;
  O-11's third molar listed without a depth said with no code, one not listed and an entry that was no entry not said;
  S-6's words naming a lesion (held to be the only place one is named); 18 breakage entries of lenses 1-6 whose text
  moved, brought to the code.
- **The independent review** (R7-01…R7-09: 0 critical, 1 major, 4 minor, 4 nits; Д-260…Д-263): S-2 silent on every
  tooth the eruption table does not list - no deeper than two pending parameters, or no plane (every tooth's crown tip
  against its plane read now); a borrowed plane planted beside an angle dental-ct never writes with one, and its absence
  counted as waiting (said and standing now: dental-ct measures the three in a jaw's own plane alone), other states
  planted as its code cannot write them (planted again, in states it cannot write either: read on its own analyses
  since the re-check, Д-264); the canal's uncertainty band not said and a
  draft item without its question's words (said; shown); the listing rule misstated, the depth's code on any tooth, the
  angle's projection unsaid, two entries misnamed, records and words. Each fix of the code held by a test and a breakage
  entry.
- **The re-check** (RC7: R7's fixes but R7-03's, partly; RC7-01…RC7-05; Д-264…Д-267): the review's tests planted states
  no run of dental-ct writes (each now read on an analysis dental-ct makes itself of a variant of its phantom, made
  anew and held to its state by the repository's test); a root's distance it measures from the whole tooth, where it
  has no crest, unsaid (said beside it; request ЗК-41); a jaw whose plane it borrows - no transverse table - said
  without why and held as waiting (said, standing); the records, an entry's name and the repository's test of the
  angle's sign (now from dental-ct's own classes). Each fix of the code held by a test and a breakage entry. Lens 7's
  breakage entries against 172c1db: those of the lens, of its self-check, of its review and of its re-check - and the
  earlier entries brought to new texts.
- **The third check** (RC7C: the re-check's five fixed, R7-03's residue among them; RC7C-01…RC7C-06: 0 critical, 2
  major, 4 minor; Д-268…Д-271): Д-264's facts reached the earlier lenses' tests - lens 5's and lens 6's borrowed-plane
  and no-plane tests still planted states no run of dental-ct writes, one asserting a borrowing jaw's absences (each now
  on dental-ct's own analyses - `dental-ct/borrowed` made anew with the pulp labelled and 26 missing -, two keeping a
  planted flag, said so: a crown in a borrowing jaw, which its dentition check blocks as a germ, and a planner file of
  one); the airway's level measured against the lower jaw's plane where the upper jaw has none, shown from any mandible
  state with its plane unsaid (lens 1's O-13: the plane named, the level against the lower jaw's held outside habitual
  occlusion; request ЗК-41 (c)); tests that did not tell one tooth or one jaw from another (per tooth and per jaw now);
  a jaw with no plane at all said without why (the reasons its teeth carry); the other lenses' specifications and the
  records. Each fix of the code held by a test and a breakage entry. Lens 7's breakage entries against 172c1db - those
  of the lens, its self-check, its review, its re-check and its third check, and the earlier entries brought to new
  texts - each tried one by one before the commits; their counts and results in the state file.
