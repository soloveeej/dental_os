# Phase 2 — one coordinate system

Design and order of work, written before any code of the phase (2026-11-25), revised 2026-11-30 after dental-ct's
audit stages 2–6 landed (`c2643df`, `4d76870`, 26.11) and after the user's instruction of 30.11 (`decisions.md`), and
on 01.12.2026 after the independent review of steps 3-5 (its findings and how each is held: "As built and as
reviewed", at the end; decisions Д-9…Д-20).
Requirements: PLT-REG-01…04, PLT-ID-01, PLT-LAT-01…04, PLT-TIME-01, PLT-CONF-01 (`requirements.csv`); hazards
PLT-H01 (patients or studies mixed up), H02 (side swapped), H03 (a wrong registration shown as accurate), H04 (old
data shown as current), H15 (the mandible position of one study shown as the patient's bite).

Gate (step 0b, section 8, with the answers of 30.11): on synthetic data every planted substitution, mirroring, stale
and undated study is caught (k = 0); the platform's own arithmetic on dental-ct's transforms reproduces the module's
numbers within the rounding of those numbers (`frames.POINT_TOL_MM`, 0.01 mm), and dental-ct's own error at its
phantom's known transform is reported;
the deliberate breakages "N of N"; the independent review and its re-check. Synthetic data and open datasets only
(brief, rule 9).

Every number a check needs is a parameter in `src/dentalcase/params.yaml` with its status and source. None is set:
nothing is measured or sourced, and clinic data stay out (rule 9). An unset parameter makes its check report "not
assessed: parameter not set", never "passed", and no link is `geometric` on a real case. Tests set their own values
inside the tests (status `test`); the shipped file may hold no `test` value, and a test holds that.

## 0. What the modules give today

Read from the code on `main` @ `03b2d6d` (30.11.2026) and from step 0a (`docs/phase0/step0a-report.md`, section 1).

| Module | Frame and units | Transforms it writes | Side | Date of the study |
| --- | --- | --- | --- | --- |
| dental-seg | the file's own frame, mm (`mesh.scale_to_mm` apart); canonical arch frame: +z occlusal, +y anterior, origin at the arch centroid, x̂ = ŷ × ẑ (lower jaw: x̂ = patient's right; upper: x̂ = patient's left; `docs/conventions.md` §1–2) | `frames.to_canonical` / `from_canonical`: 4×4, row-major, column vectors, rigid, det +1 | side table `conv-1`, verified on Teeth3DS+ only (the check on clinic scans, G-59, is not done): no scan's side is confirmed by its module; flags `possibly_mirrored`, `chirality_conflict`, `jaw_label_conflict`, `jaw_label_unverified`, `orientation_uncertain` | `days_from_anchor` in the anonymiser's `manifest.csv` |
| dental-ct | LPS, mm, the frame of the input volume | the fusion (`dentalct analyze --scan <dental-seg output folder>`, `ct_fusion.v0.2`): per jaw `transform_scan_to_cbct` (p_cbct = M·p_scan), `initial.common_teeth`, `icp` residuals, `crown_fit_median_mm` / `_p95_mm`; per tooth `tooth_transform_scan_to_cbct`, `moved_mm`, `rotated_deg`, `flags`, `cbct_tooth`, `numbering_agrees`; `numbering_disagreements`; per jaw `handedness` — the mirrored copy of the scan registered too, three outcomes: `given_fits_better`, `mirrored_copy_fits_better`, `undetermined`; `scan_inputs`: the sha256 of every scan file it read, the scan's dental-seg documents (status, tags, units, jaw, dental-seg's own mirror flags) and warnings (`no_document`, `status:auto`, `status:draft`, `status_unknown`, `orientation_uncertain`, `seg_possibly_mirrored`); a scan deferred by dental-seg or not in millimetres is refused; `validation`, `qa` | `qa.orientation.status` of its analysis: `consistent` (no problem) or `confirmed` (the doctor vouched) confirm the side, `unconfirmed` does not; left–right from the header only for a phantom with its record or a device profile that passed an asymmetric phantom | `days_from_anchor` in the sidecar `ct_volume.v3` and in `manifest_cbct.csv` |
| dental-ceph | 2D image; `reference_3d`: origin M6c, x along the functional occlusal plane forward, y perpendicular upward, mm of the mid-sagittal plane (held by `tests/test_ceph_reference_3d_contract.py`) | none in 3D | the profile's side from the points; points against the stated side give no frame (`hidden_profile_side`) | `days_from_anchor` in `manifest_ceph.csv` |
| dental-tmj-mri | DICOM LPS (+x the patient's left), evidence points `lps_mm` | none | per joint, from the module's laterality rule | none: `null` with its reason (request ЗК-09, open) |
| dental-photo | pixels; the patient in RAS signs | none (a geometric registration on the scan is a later version of the module) | parity from the doctor's marks or the sum of evidence; evidence from a scan only with a side known not from its labels (`SCAN_POSSIBLY_MIRRORED`) | `days_from_anchor` in its result 1.2.0 (since 0.3.0, `40b7506`) |

Measured on 30.11 with dental-ct 0.2.0.dev11 through its Python API on its own phantom (the scans are the phantom's
crowns moved by a known rigid transform; the gate's real-module tests hold the same cases):

- a mirrored scan carrying mirrored numbers registers by its numbers with the same crown fit as the right one
  (median 0.18 mm) while its transform is 27° and 24 mm off the truth — the residuals do not tell mirroring (dental-ct
  audit P1-03), and on the default phantom the mirror check says `undetermined` for both jaws, right or mirrored;
- on a phantom missing 25 and 34 as well, the scan as taken gives `given_fits_better` for the lower jaw and its
  mirrored copy `undetermined`; the upper jaw stays `undetermined` both ways;
- another phantom seed makes the same anatomy (the same transform and fit to 0.01 mm): a "substitution" by seed is no
  substitution; a scan lacking 15 and 44 registers with the same fit on the teeth they share.

Two things in the platform itself were out of date: the builder wrote `date_not_provided_by_module` for every photo
(true before dental-photo 0.3.0), and nothing set a study's mandible state, so every intake case had `unknown`.
Step 2 (30.11) fixed both: a study's day and mandible state are the clinician's declarations, an undeclared day is
`null` with `awaiting_clinician`, an attachment's day `null` with `not_implemented_in_this_version`, and the photo's
own days are kept in its result (`module_dates`) and compared with the declaration (section 8).

## 1. Frames and transforms (`frames.py`) — PLT-REG-01

- **A register of frames.** Every study keeps its own frame (`study:<key>`, with its module's units and convention);
  nothing is baked into geometry. Named frames besides: the canonical arch frame of a dental-seg document
  (`canonical:<study>:<jaw>`), the patient frame, and the named systems a measurement may name — the occlusal plane,
  the Frankfort horizontal, natural head position, dental-ceph's `reference_3d`. A named system no module gives in 3D
  today is registered as unavailable with its reason; a measurement names its system, and one never stands in
  silently for another.
- **The patient frame (П-16).** LPS axes (+x the patient's left, +y posterior, +z superior). For a case with exactly
  one CBCT whose side dental-ct confirms, the patient frame is that CBCT's frame. A case without one has no patient
  frame (`patient_frame_not_defined`); a case with two or more such CBCTs has none either
  (`patient_frame_ambiguous`): which study defines it is a choice no rule makes.
- **A transform record.** From, to, the 4×4 matrix (row-major, column vectors, `p_to = M · p_from`, as dental-seg's
  `conventions.md` §1), units, scale as a separate number (1.0), the body, the method, the residual and its kind, the
  sha256 of the inputs, the source (a module result and the key in it), the checks with their states, and the link
  level (section 4). Rigid only: the last row `0 0 0 1`, an orthonormal rotation, det +1, every entry finite — within
  `frames.TOL` (1e-5: dental-ct writes its matrices to six decimals, which puts a correct rotation up to about
  2.6e-6 off; an engineering constant of the arithmetic, not a clinical number).
- **The graph.** Edges are records; a path composes them (an edge walked backwards uses its exact inverse) and
  carries the worst level of its edges (`frames.Graph`; v1 places a scan's jaw by its one edge to the patient
  frame's CBCT, so no path of two edges is shown and no residuals are summed). The round trip is checked where two
  of a module's numbers meet: dental-ct's transform of a tooth into the scan's frame composed with its fusion's
  transform gives the identity within the tolerance (section 5, `arithmetic`). Two different paths between the same
  two frames are a cycle; its closure error at the data's own points of the cycle's body (dental-seg's crown
  centroids of a scan, dental-ct's crown centres of a CBCT, of that body's jaw) is a check with the bound [PARAM]
  (`cycle_closure_mm`); above the bound — or with the bound unset — no edge of the cycle is `geometric`, nor are its
  registrations and their teeth, and the cycle is listed with its error. A cycle only closes inside one body
  (section 3). (Made precise on 2026-12-02, the review of phase 4, Д-118: a cycle is a simple loop, counted once -
  two paths that share an edge or a frame between their ends are two loops, each found between its own frames; its
  error is measured at a frame of the loop itself, in that frame's units; and a cycle lowers its edges only when
  every one of them is geometric by its own checks - a loop through an edge that is approximate anyway cannot close
  better than that edge and says nothing of the others: it is measured, listed and marked
  `not_weighed:edge_not_geometric`.)
- **3D → 2D.** A photo or a cephalogram is not a rigid edge: its link is semantic in v1 (brief 5.3).

## 2. Conventions in one place (`conventions.py`)

The axis meanings of LPS (dental-ct, dental-tmj-mri), RAS (dental-photo), dental-seg's canonical arch frame per jaw
and dental-ceph's `reference_3d` (a plane: forward along the occlusal plane, up) live in one module, as directions of
the patient (left, right, anterior, posterior, superior, inferior). Each conversion has a test on every sign: the
patient's left is +x in LPS and −x in RAS; anterior is −y in LPS and +y in RAS and in the canonical frame; the
canonical x̂ is the patient's right for a lower jaw and the left for an upper one. They are directions only: a
position between two studies needs a registration.

## 3. Two bodies and the states of the mandible — PLT-REG-02, PLT-H15

- Two bodies: the cranium with the maxilla, and the mandible. The upper-jaw scan registers to the cranium, the
  lower-jaw scan to the mandible; every edge names its body, and an edge never spans both.
- The position of the mandible is a property of the study. The clinician declares it per study (П-18:
  `declare.py`, `mandible_state`, the closed list of the case document — habitual occlusion, rest, smile, open mouth,
  unknown; an assistant's declaration counts only with the clinician's confirmation); undeclared, it is `unknown`.
- Placed in a CBCT's frame, the two jaws stand as they stood in that CBCT; the case names that study's mandible state
  beside them, never "the bite". Occlusal values come only from a study declared in habitual occlusion and checked
  (today dental-photo's `STL_OCCLUSION_UNVERIFIED` is the only check, and dental-seg's occlusion phases are not
  built: the values stay not assessed with their reasons). The platform never moves a bite from a scan to a CBCT.
- No edge between the upper and the lower scan in v1: no file says whether the two scans share the scanner's frame,
  and an identity edge between frames that do not coincide would put one jaw in a wrong place. The pair is a semantic
  link «оклюзію не перевірено».

## 4. Link levels — PLT-REG-03, PLT-H03

- `geometric`: every check of the edge passed with its parameter set; only such data are drawn in the 3D scene at
  their place. `approximate`: anything short of that; drawn only when the clinician turns the layer on,
  half-transparent, «наближено — не для вимірів». `semantic`: tied to an entity without geometry. A pair the modules
  contradict (identity, side), one an unresolved contradiction withholds, and one that waits for the clinician (its
  side not cross-checked, its identity not assessed) is not merged at all: its link is semantic, with no path
  (section 5).
- The level is derived, never stored as an input: the builder and the parser compute it from the module results,
  the declarations and the parameters, and a document whose level differs from the derived one is refused. A test
  holds that removing any check's pass lowers the level, never raises it.
- The pairs of v1 (brief 5.3): scan ↔ CBCT (section 5); upper ↔ lower scan — semantic in v1 (section 3); photo,
  cephalogram, MRI ↔ the rest — semantic. The face scan waits for phase 4.

## 5. Scan ↔ CBCT — PLT-REG-04

- Only through dental-ct's fusion, which the platform does not rewrite: the orchestrator runs `dentalct analyze
  --image … --labels … --scan <folder> --mode research` (never `--renumber-from-scan`) on a phantom CBCT, once per
  scan visit, the folder holding per jaw the visit's mesh and the dental-seg document of that mesh (Д-1: the
  labelled-mesh layout dental-ct reads; one mesh of a jaw per visit, a PLY, not welded - Д-2, Д-11). A jaw with no
  document waits (`dependency_not_done`); a visit of one jaw is a fusion of that jaw (dental-ct writes only the jaws
  its scan holds).
- One edge per jaw (scan study → CBCT, the jaw's body). A tooth is not an edge: the registration keeps dental-ct's
  own transform of each tooth, by which a placed tooth is drawn (a root follows its crown). The jaw edge is
  `geometric` only when all nine checks pass, each with its own state:
  - `common_teeth`: three shared teeth at least (`initial.common_teeth`) and a transform;
  - `scan_document`: dental-seg's document is there, not deferred, its mesh in millimetres as dental-seg found it
    (`units_mm`), no warning of dental-ct the platform does not know, and reviewed (no `status:auto`,
    `status:draft`, `status_unknown`); dental-ct itself refuses a deferred or non-millimetre scan;
  - `scan_hashes`: the sha256 of the meshes and documents the platform gave dental-ct equal the fusion's
    `scan_inputs`;
  - `mirror_excluded`: `handedness.state` is `given_fits_better`, dental-seg's orientation settled and neither
    dental-seg's document nor the fusion flags the jaw as possibly mirrored (a flag not read fails closed);
    `mirrored_copy_fits_better` or any such flag gives `laterality_conflict` (section 7);
  - `cbct_side`: dental-ct confirms the CBCT's side, and its analysis is not withheld by its module;
  - `residual`: the crown fit within the bounds [PARAM] (`scan_cbct_crown_fit_median_mm`, `…_p95_mm`);
  - `identity`: section 6;
  - `time`: section 8 (`scan_cbct_max_gap_days` [PARAM]);
  - `arithmetic`: dental-ct's numbers reproduced (below), every tooth that would be placed among those checked.
- A tooth is «не суміщено» with its reason, never drawn at its place, when the CBCT does not hold it, dental-ct gave
  no transform of it, its crown sits on another CBCT tooth or on none (dental-ct's vote), dental-ct withholds its
  number (section 6), dental-ct flags its crown fit and does not find it moved, or a flag of dental-ct's is one the
  platform does not know. A tooth dental-ct finds moved between the studies (its own flag, «положення зуба на КПКТ і
  скані різне») is drawn with its own transform as dental-ct carries its root, with dental-ct's `moved_mm` and
  `rotated_deg`, and never above `approximate`; so is a tooth whose registration dental-ct limits in the scan's frame
  (`limited.registration`: low confidence, a mirror it could not exclude) or of which its scan-frame file says
  nothing. A tooth is never above its jaw.
- The platform's arithmetic: the edge holds dental-ct's matrix as written; its inverse, its composition with other
  edges and the points it carries are checked against the module's own numbers (the round trip, and the tooth points
  of dental-ct's scan-frame planner file) within the modules' own rounding (`frames.POINT_TOL_MM`: dental-ct's
  analysis writes points to two decimals of a millimetre).

## 6. Identity — PLT-ID-01, PLT-H01

- Who the data belong to comes from the case: its pseudonym. (Corrected on 2026-12-02, the review of phase 4,
  R4-06: this line said «and the module pseudonyms every adapter checks». An adapter keeps a module's own pseudonym
  only when it has the form of one - phase 1a - and compares it with nothing: the modules' own synthetic examples
  carry their own, dental-ct's results none. The comparison with the case's is built for dental-face alone, Д-117,
  and is phase 7's for the other modules.)
  Geometry cross-checks it, never replaces it, from the modules' own verdicts only:
  - the jaw did not register (dental-ct writes an error for it);
  - dental-ct's numbering disagrees (`numbering_disagreements`, a crown on another CBCT tooth);
  - the tooth sets differ: a scan tooth the CBCT does not hold, or a CBCT tooth the scan does not hold.
- A number dental-ct withholds or limits (its rule 3.6 for a quadrant of an adult with a sign, a number that
  contradicts its place) is compared by nobody and placed by nobody. A CBCT tooth the scan does not hold while
  dental-ct's analysis records it below the occlusal plane (`structures.eruption.<FDI>.tip_below_plane_mm`) is no
  cause and no consistency either: dental-ct's own depth for it is a pending parameter (`below_plane_skip_mm`, 4.0 mm
  by default), so an erupted tooth below it would read the same (the phantom's restored 16 does). The identity is
  then `not_assessed` with the tooth's code, for the clinician; so it is when the analysis is not in the case or
  lacks what the comparison needs.
- A cause makes the pair `pair_inconsistent`, its causes listed — another patient, a partial or mirrored file, a
  change of anatomy between the studies (an extraction, a pontic, an implant) — and every tooth difference a
  `tooth_presence` contradiction (a crown on another CBCT tooth a `tooth_numbering` one) with both sources and both
  dates. The clinician names the cause; the platform never does. With the bound set, a crown fit above it is a cause
  too.
- Teeth that changed between studies are not fitted: the tooth's own edge carries dental-ct's move, the bone stays at
  the CBCT's date, and the root–bone relation carries the CBCT's date (brief 4.4).
- The crown fit is one of the cross-checks (brief 4.3; decision Д-31): while it is not assessed - a bound unset, or
  no crown fit written - the identity is `not_assessed` (`residual_not_assessed`), and the pair waits for the
  clinician. That dental-ct could not register the jaw is its own verdict, which uses no number: a cause even when
  the module withholds the fusion whole for that failure alone (decision Д-36).
- What dental-ct does not assess is no difference (decision Д-21): in a jaw whose missing teeth its inventory does
  not assess (`inventory.not_assessed.missing_<jaw>`: out of its field of view, or too few teeth to tell missing from
  out of view), a scan tooth the CBCT lacks is no cause and no consistency (`scan_tooth_not_assessed_in_cbct:<FDI>`),
  and a jaw dental-ct could not register there is not compared at all: the identity is `not_assessed`, for the
  clinician. Where dental-ct does assess the jaw it lists a tooth out of a partial field of view as missing; the
  platform shows that as dental-ct says it (a cause, a contradiction).

## 7. Side — PLT-LAT-01…04, PLT-H02

- The platform keeps each module's side status as the module gives it and corrects nothing: a CBCT is confirmed when
  dental-ct's `qa.orientation.status` is `consistent` or `confirmed`; a scan never is by its own module (G-59); a
  photo, a cephalogram, an MRI keep their module's words, and their links are semantic.
- Right and left marks only on a set whose side is confirmed; otherwise «сторону не підтверджено», and the set is not
  merged. Nothing is mirrored anywhere.
- Cross-check: a pair whose arbiter's side is confirmed by its own module and whose mirrored copy fits worse than the
  scan as given gives `agrees` - «ознак дзеркалення не знайдено», dental-ct's words, never a verified side (the
  residual risk of hazards PLT-H02 and ct:H35 stays with the clinician); `mirrored_copy_fits_better` or a mirror flag
  of dental-seg or dental-ct gives `laterality_conflict`, which blocks; a mirror check that cannot tell
  (`undetermined`: no asymmetric feature both studies show), a pair whose arbiter's side is not confirmed, or a
  semantic pair gives `laterality_not_cross_checked`, which waits for the clinician; the pair carries the mark
  `mirror_not_excluded` whenever its mirror check did not pass.
- No circle: only a study whose side its own module confirms may arbitrate, so a side derived from a cross-check never
  arbitrates another (a test builds a chain and expects it refused).

## 8. Time — PLT-TIME-01, PLT-H04

- A study's date is the clinician's declaration (П-17: `declare.py`, `days_from_anchor` per study, an integer). A
  module's own date (dental-photo 1.2.0) is compared with it: a difference is a contradiction of topic `date`; a
  module date with no declaration stays the module's, shown as such, and is not used for the choice below. MRI has
  no module date (ЗК-09). The anonymisers' manifests are read only with clinic data (rule 9).
- The avatar's state on a chosen date: per layer the latest dated study not later than that date, with the layer's
  age on screen; an undated study, or one whose date a contradiction withholds, is «дата невідома» and takes no part
  in the choice; two studies of one layer on that latest day are no choice the platform makes (`tied`, neither
  shown). The allowed age is [PARAM] (`max_layer_age_days`); unset, the age is shown and its check is not assessed.
- A pair of studies merged (scan ↔ CBCT): both dated, neither date withheld, their gap within [PARAM]
  (`scan_cbct_max_gap_days`, brief 4.4: the gap the purpose allows); else the check `time` is not passed and the
  link is not `geometric`.

## 9. Contradictions across modalities — PLT-CONF-01

- The same quantity from two sources is compared: the presence of a tooth (section 6), the side (section 7), the date
  (section 8). Values are never averaged: both are shown with their sources. Midlines of photo and scan need a
  registration of the photo, a later version of dental-photo: not compared in v1.
- Which source wins for which quantity is the user's clinical decision with a number in the decision log. Until it is
  made, the contradiction is unresolved and blocks what depends on it, through the derived checks the parser has: a
  contradiction across a registration withholds the link of its fusion's visit, the merge and the tooth inventory
  (the outputs that read the links, `reads_links`); one that withholds a result or its numbers withholds every link
  resting on that result.

## 10. Validation state

Every output carries the validation state of its modules (`not_validated` until `validation_records.yaml` says
otherwise; the file stays empty). A `geometric` level is a computed level, not a validated one: the page marks a
geometric registration «межі не валідовано» and the output carries `limits_not_validated`.

## 11. Synthetic cases for the gate

dental-ct's own phantom (its `PhantomConfig`: `missing` teeth make the asymmetry the mirror check reads) and its
crowns moved by a known transform, joined into one PLY per jaw, each with the dental-seg document dental-seg's own
`import-v1` writes from the phantom's labels (`scripts/make_phantom_scans.py`); the orchestrator runs the real
dental-ct. Three cases: the main one (its CBCT fully erupted; five scan visits), the germ case (dental-ct's
impacted 38 and a germ beyond the root of 44; one visit) and the field-of-view case (the main phantom in a volume
that holds the lower jaw alone; the right visit and a visit of the lower jaw with 43 moved 0.8 mm and 33 moved 2.0 mm
along their buccal direction). Planted faults:

| Fault | Caught as |
| --- | --- |
| a module result under another pseudonym | **not caught** in this phase (corrected on 2026-12-02; this row said «refused by the adapter or the intake»): an identifier that is no pseudonym is refused, another pseudonym is kept as the module wrote it. dental-face's results: refused since phase 4 (Д-117); the others: phase 7 |
| a scan of another anatomy (other teeth) under the case's pseudonym | `pair_inconsistent`, `tooth_presence` contradictions |
| a mirrored scan with mirrored numbering | lower jaw `laterality_conflict` and `pair_inconsistent`, upper `laterality_not_cross_checked` with `mirror_not_excluded`; neither jaw merged |
| a scan document nobody reviewed (`auto`) | `scan_document` failed, `approximate` |
| a visit of one jaw | one registration, `geometric` with the test parameters |
| a quadrant whose numbers dental-ct withholds (germ case) | its teeth «не суміщено» (`numbering_withheld`), out of the identity and of the tooth map's CBCT holders |
| an impacted tooth of the CBCT the scan does not hold (germ case) | identity `not_assessed`, the jaw not merged (awaiting the clinician) |
| a CBCT whose field of view holds one jaw (field-of-view case) | the other jaw not registered and not compared (dental-ct: out of its field of view), not placed; the jaw in view merged |
| a tooth moved between the studies (field-of-view case) | dental-ct flags both moved crowns; the one on its CBCT tooth drawn with its own transform, `approximate`; the one on no CBCT tooth «не суміщено»; with a p95 bound below the jaw's, `pair_inconsistent` |
| a document of the other jaw, two meshes of one jaw, an OBJ mesh, a refused fusion file | not paired / blocked `inputs_ambiguous` / blocked `scan_mesh_format` / the step failed |
| a CBCT whose side dental-ct does not confirm | `laterality_not_cross_checked`, «сторону не підтверджено» |
| a study older than the allowed gap (test bound) | its layer's age above the bound |
| an undated study | «дата невідома», out of the choice |
| a crown fit above its bound (test bound) | the edge `approximate`, `residual` failed |
| a cycle above its closure bound (pure geometry) | its edges not `geometric` |
| an occlusal value from a CBCT in open-mouth position | not assessed; the jaws' placement named with the CBCT's state |
| side evidence in a chain | refused |

And a right case with every test parameter set: its lower jaw `geometric` (the asymmetric phantom), the teeth
dental-ct finds moved or limits in it `approximate`, its upper jaw `laterality_not_cross_checked` with
`mirror_not_excluded` and not merged — what dental-ct can and cannot tell.

## 12. Deliberate breakages

As in phase 1b, a script applies each and the tests that hold its control must catch it
(`scripts/breakages_phase2.py`, its list is the record): the frames' rigidity checks; each check of section 5 and
each of its signals dropped or read as passed; each reason and mark of a tooth; the identity's comparisons and the
below-plane rule; the side states and the patient frame; every stop of a link; the cycle and its points; the frames'
states; the pairing by content and the parser's structure rules; the time checks and the layers; the outputs that
read the links; what the adapters read of each module; the orchestrator's fusion step; what a run starts from; the
page's marks and its refusal of a stale document.

## 13. Decisions

Answered on 30.11.2026 under the user's instruction (`decisions.md`): П-16, П-17, П-18 accepted; every parameter
unset; k = 0. The source that wins per quantity (section 9) is the user's, as each contradiction comes up.

## 14. Dependencies

- dental-seg weights (the user's registered model): until then the scans' side of the fusion is synthetic.
- ЗК-09 (MRI dates) stays open: MRI dates are `null`.

## As built and as reviewed (30.11–01.12.2026)

The decisions Д-1…Д-20 and request ЗК-19 are in `decisions.md`; what follows is how the code holds them.

**The fusion step** (`orchestrate.plan_fusions`, a second tier after each study's own module). For each CBCT study
whose own dental-ct step is done and each scan visit with meshes: per jaw the intake's one mesh and the dental-seg
document of that mesh (`provenance.input_sha256`), labelled before automatic, staged as `scan/<scan id>.<ext>` and
`scan/<scan id>.json` beside the phantom volume, its labels and its record; `confirm-age`, then `analyze --image
--labels --study-id phantom:<study> --scan --out --no-figures --mode research` (the guard lets `--scan` through and
nothing that renumbers). The run's fusion and scan-frame planner are kept as `modules/<cbct>/with-<scan>/
dental-ct-run-<n>.json`; its analysis and planner must equal the study's own byte for byte, and both files it keeps
must be accepted, else the step fails. Every step records the files it gave by role (`given`); the run state is
`dental-case/run/0.3`. A visit is blocked, with codes, for a jaw without its document (`dependency_not_done`), two
documents of a kind or two meshes of one jaw (`inputs_ambiguous`), a welded document or a mesh not a PLY
(`not_implemented_in_this_version`). What a run starts from (`manifest.basis`) is the inputs, every module file the
intake took (a later dental-seg document changes what a fusion reads), the clinic marks and the stage and age at each
study: a study's day, its mandible state or the sex declared after a run make the case again and keep its runs; a
later module file of the intake leaves the case without the runs' results until the orchestrator runs again, which
keeps every step whose key is unchanged without running it.

**Observed, then derived** (case document 0.4.0). Each module result keeps its own facts (`observations`: a scan's
jaw, teeth, crown centroids, the mesh it labels, its format and whether it is in millimetres, its mirror flags and
whether its orientation settled; a CBCT analysis's teeth, the numbers dental-ct withholds or limits, the teeth below
the occlusal plane, its occlusal planes and crown centres; a fusion's jaws; the volume and labels every dental-ct
file read) and the files given to its run (`given`). The builder reads dental-ct's fusion, scan-frame and planner
files (a transform that is not rigid refuses the file; a warning or a limit of dental-ct's the platform does not
know is kept as `unknown_warning` / `unknown`, never as written) and makes a **registration** per fusion and jaw: the
module's values, the results it pairs with - found by content only - the platform's arithmetic on the module's
numbers, and the scan teeth with dental-ct's transforms, flags and limits. A registration with a transform and a scan
in the case gives an **edge**. Derived from them, and derived again by the parser (a document whose derived parts
differ is refused, as is one whose pairing names another volume, labels or module version, or whose registrations
are not its fusion's jaws), after the contradictions, which read only what was observed: each registration's nine
checks, its identity and side outcomes, its marks and its level (never above its transform's after the cycles); each
tooth's state, reasons, marks and level; the cycles; the frames with the patient frame; the tooth map; the link of
every dataset. The parameters' sha256 is in the provenance: a document built with other parameters is stale, and the
page refuses a stale document, and one its parser refuses.

**The checks of a jaw** (section 5), each `passed`, `failed` or `not_assessed` with its codes: `common_teeth`,
`scan_document`, `scan_hashes`, `mirror_excluded`, `cbct_side`, `residual`, `identity`, `time`, `arithmetic`.
`geometric` when all nine passed. Measured on the phantom (spacing 0.7 mm, 01.12.2026): the platform's arithmetic
reproduces dental-ct's numbers to 0.0008 mm and 1.2e-6 in the rotation at worst; dental-ct flags teeth of a scan with
no true movement as moved (their own turn of 2-10°, at this grid), and they are drawn `approximate`.

**The links** (section 4): a pair whose identity is `pair_inconsistent`, whose side is `laterality_conflict` or
`laterality_not_cross_checked`, whose identity is `not_assessed`, or which an unresolved contradiction stops, keeps a
semantic link with its reasons and no path. The merge output is shown only for the jaws the avatar places, each
named with what keeps it from `geometric` (`level=`, `teeth_approximate=`, `teeth_not_registered=`) and every other
jaw with why it is not placed (`link=`); with no jaw placed it is not assessed. The tooth inventory, which reads the
tooth map, is withheld by a contradiction across a registration as the merge is.

**Time** is a check of each pair (`time`) and a function of the document for the layers
(`registration.layers_on(doc, day, params)`).

**After the re-check (01.12, decisions Д-21…Д-30).** The builder finds the contradictions first, from what was
observed, then derives everything with them. A registration compares nothing - its identity `not_assessed` - without
the clinician's stage and age at both studies, when dental-ct withholds every number of the jaw (`teeth_compared=0`),
and for a scan tooth the CBCT lacks in a jaw whose missing teeth dental-ct does not assess (out of its field of view);
the common-teeth check counts only the numbers dental-ct does not withhold. The fusion step waits for the scan
visit's stage and age. A failed run's files stay in the case refused (`run_failed`). Two fusions of one pair are one
pair: a contradiction through either stops the jaw, and its link weighs every registration of the pair. dental-seg's
mirror sign is the jaw's whose document carries it. An analysis an unresolved contradiction withholds defines no
patient frame and holds no number of the tooth map, nor does a result its module withholds whole, nor a study without
its declarations. A planner file without points pairs with nothing. What a run starts from holds the intake's module
files. The page refuses a document its parser refuses, and shows each registration's crown fit and each tooth's
residual.

**After the second re-check (01.12, decisions Д-31…Д-33).** The crown fit is one of the identity's cross-checks: while
it is not assessed the identity is not either, and the pair waits for the clinician - with the shipped parameters no
scan is merged. A registration's numbers are used nowhere (compared, counted, listed, shown) when no scan result or
analysis of the case pairs with it, a declaration is missing at either study, or a result it rests on is withheld
whole or by an unresolved contradiction (`registration.numbers_withheld`); its tooth contradictions come only from
numbers that may be used. A merge whose placed jaws hold no tooth says «жоден зуб не суміщено».

**After the check of those fixes and its re-checks (01.12, decisions Д-34…Д-45).** The checks of a registration whose
numbers are withheld name no tooth: the arithmetic's teeth are counted, a jaw that did not register gives no count of
common teeth. A side contradiction rests on the modules' verdicts on the side, never on a number: it is found for
every jaw dental-ct registered whenever dental-seg's result of the scan and dental-ct's fusion are in the case, whatever
withholds the numbers (Д-45); the tooth contradictions still come only from numbers that may be used. A tooth a registration carries is «суміщено» - drawn
in place only where its jaw's link is placed through that registration: the page's tooth map says «не розміщено в 3D»
with the link's reasons for the others, and the inventory (the output that reads the tooth map, `reads_tooth_map`)
names what the map leaves out - a CBCT analysis without its declarations, withheld by a contradiction or by its
module; a registration of its scans whose numbers nobody may use - and each registration of its scans the map lists
whose jaw is not placed; a registration that holds no tooth is nothing of the map. A jaw placed with no tooth keeps
its level code, which counts for the notices of a merge shown through another jaw, and the reasons for a merge with
nothing placed have a stated order. A module's blocks are shown as the module wrote them, tooth numbers included.

## Order of work

1. `conventions.py`, `frames.py`, `params.py` with `params.yaml`: records, composition, inverse, round trip,
   closure, the parameter file — pure geometry on synthetic frames (done 30.11).
2. `declare.py`: mandible state and date per study; the builder's dates and mandible states; the photo's own date;
   the case document 0.3.0 (done 30.11).
3. `registration.py`: frames, edges from dental-seg documents and dental-ct's fusion, checks and levels, identity,
   side, time, contradictions; the case document 0.4.0 and its parser (done 30.11).
4. The orchestrator: the fusion step per scan visit (the labelled-mesh layout, Д-1); `scripts/make_phantom_scans.py`
   and the real-module tests of section 11 (done 30.11).
5. The page and glossary 0.4.0 (done 30.11).
6. The gate: the synthetic set, the breakages, the independent review (01.12, 30.11 in UTC) and its fixes, the
   re-check and its fixes (01.12), the record.
