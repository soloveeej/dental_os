# Phase 2 — one coordinate system

Design and order of work, written before any code of the phase (2026-11-25), revised 2026-11-30 after dental-ct's
audit stages 2–6 landed (`c2643df`, `4d76870`, 26.11) and after the user's instruction of 30.11 (`decisions.md`).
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
  carries the worst level of its edges and the sum of their residuals. Every record passes a round-trip test
  (forward then inverse gives the identity within the tolerance). Two different paths between the same two frames
  are a cycle; its closure error at the frames' reference points is a check with the bound [PARAM]
  (`cycle_closure_mm`); above the bound — or with the bound unset — no edge of the cycle is `geometric`, and the
  cycle is listed with its error. A cycle only closes inside one body (section 3).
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

- `geometric`: every check of the edge passed with its parameter set, and the edge's pair is not blocked by an
  identity, side or time finding; only such data are drawn in the 3D scene at their place. `approximate`: anything
  short of that; drawn only when the clinician turns the layer on, half-transparent, «наближено — не для вимірів».
  `semantic`: tied to an entity without geometry.
- The level is derived, never stored as an input: the builder and the parser compute it from the module results,
  the declarations and the parameters, and a document whose level differs from the derived one is refused. A test
  holds that removing any check's pass lowers the level, never raises it.
- The pairs of v1 (brief 5.3): scan ↔ CBCT (section 5); upper ↔ lower scan — semantic in v1 (section 3); photo,
  cephalogram, MRI ↔ the rest — semantic. The face scan waits for phase 4.

## 5. Scan ↔ CBCT — PLT-REG-04

- Only through dental-ct's fusion, which the platform does not rewrite: the orchestrator runs `dentalct analyze
  --image … --labels … --scan <folder> --mode research` (never `--renumber-from-scan`) on a phantom CBCT, once per
  scan visit, the folder holding dental-seg's output of that visit (`dentalseg predict --crowns`: the documents and
  `crowns/<scan id>_<FDI>.stl`). Without registered weights dental-seg does not run, and neither does the fusion
  (`dependency:dental-seg`).
- One edge per jaw (scan study → CBCT, the jaw's body), one per tooth (a root follows its crown). The jaw edge is
  `geometric` only when all of these hold, each a check with its own state:
  - `common_teeth`: three shared teeth at least (`initial.common_teeth`) and a transform;
  - `scan_document`: dental-seg's document is there and reviewed (no `no_document`, `status:auto`, `status:draft`,
    `status_unknown` for the jaw); deferred and non-millimetre scans dental-ct refuses itself;
  - `scan_hashes`: the sha256 of the files the platform gave dental-ct equal the fusion's `scan_inputs.files_sha256`;
  - `mirror_excluded`: `handedness.state` is `given_fits_better` and neither dental-seg's document nor the fusion
    flags the jaw as possibly mirrored; `mirrored_copy_fits_better` or a dental-seg flag gives `laterality_conflict`,
    `undetermined` gives `mirror_not_excluded` (section 7);
  - `cbct_side`: dental-ct confirms the CBCT's side;
  - `residual`: the crown fit within the bounds [PARAM] (`scan_cbct_crown_fit_median_mm`, `…_p95_mm`);
  - `identity`: the pair is not `pair_inconsistent` (section 6).
- A tooth whose crown dental-ct flags (`crown fit …`), whose crown sits on another CBCT tooth, or that is not in the
  fusion is listed «не суміщено» with its reason and not drawn at its place; a tooth dental-ct finds moved between the
  studies carries its own edge with the move (`moved_mm`, `rotated_deg`) and a mark. A tooth's edge is never above its
  jaw's.
- The platform's arithmetic: the edge holds dental-ct's matrix as written; its inverse, its composition with other
  edges and the points it carries are checked against the module's own numbers (the round trip, and the tooth points
  of dental-ct's scan-frame planner file) within the modules' own rounding (`frames.POINT_TOL_MM`: dental-ct's
  analysis writes points to two decimals of a millimetre).

## 6. Identity — PLT-ID-01, PLT-H01

- Who the data belong to comes from the case: its pseudonym, and the module pseudonyms every adapter checks (phase 1a).
  Geometry cross-checks it, never replaces it, from the modules' own verdicts only:
  - the jaw did not register (dental-ct writes an error for it);
  - dental-ct's numbering disagrees (`numbering_disagreements`, a crown on another CBCT tooth);
  - the tooth sets differ: a scan tooth the CBCT does not hold, or a CBCT tooth the scan does not hold unless dental-ct's
    analysis records it below the occlusal plane (`structures.eruption.<FDI>.tip_below_plane_mm`, the record its own
    fusion uses to leave such teeth out).
- Any of these makes the pair `pair_inconsistent`, its causes listed — another patient, a partial or mirrored file, a
  change of anatomy between the studies (an extraction, a pontic, an implant) — and every tooth difference a
  `tooth_presence` contradiction with both sources and both dates. The clinician names the cause; the platform never
  does. With the bound set, a crown fit above it is a cause too.
- Teeth that changed between studies are not fitted: the tooth's own edge carries dental-ct's move, the bone stays at
  the CBCT's date, and the root–bone relation carries the CBCT's date (brief 4.4).

## 7. Side — PLT-LAT-01…04, PLT-H02

- The platform keeps each module's side status as the module gives it and corrects nothing: a CBCT is confirmed when
  dental-ct's `qa.orientation.status` is `consistent` or `confirmed`; a scan never is by its own module (G-59); a
  photo, a cephalogram, an MRI keep their module's words, and their links are semantic.
- Right and left marks only on a set whose side is confirmed; otherwise «сторону не підтверджено», and the set is not
  merged. Nothing is mirrored anywhere.
- Cross-check: a pair whose arbiter's side is confirmed by its own module and whose mirror check excludes the mirrored
  copy agrees; `mirrored_copy_fits_better` or a dental-seg mirror flag gives `laterality_conflict`, which blocks;
  `undetermined` gives `mirror_not_excluded`, which waits for the clinician; a pair whose arbiter's side is not
  confirmed, or a semantic pair, gives `laterality_not_cross_checked`, shown on the layer.
- No circle: only a study whose side its own module confirms may arbitrate, so a side derived from a cross-check never
  arbitrates another (a test builds a chain and expects it refused).

## 8. Time — PLT-TIME-01, PLT-H04

- A study's date is the clinician's declaration (П-17: `declare.py`, `days_from_anchor` per study, an integer). A
  module's own date (dental-photo 1.2.0) is compared with it: a difference is a contradiction of topic `date`; a
  module date with no declaration stays the module's, shown as such, and is not used for the choice below. MRI has
  no module date (ЗК-09). The anonymisers' manifests are read only with clinic data (rule 9).
- The avatar's state on a chosen date: per layer the latest dated study not later than that date, with the layer's
  age on screen; an undated study is «дата невідома» and takes no part in the choice. The allowed gap per purpose is
  [PARAM] (`max_layer_age_days`); unset, the age is shown and the gap check reports not assessed.

## 9. Contradictions across modalities — PLT-CONF-01

- The same quantity from two sources is compared: the presence of a tooth (section 6), the side (section 7), the date
  (section 8). Values are never averaged: both are shown with their sources. Midlines of photo and scan need a
  registration of the photo, a later version of dental-photo: not compared in v1.
- Which source wins for which quantity is the user's clinical decision with a number in the decision log. Until it is
  made, the contradiction is unresolved and blocks what depends on it, through the derived checks the parser has.

## 10. Validation state

Every edge, link and output carries its validation state (`not_validated` until `validation_records.yaml` says
otherwise; the file stays empty). A `geometric` link is a computed level, not a validated one: the page says both.

## 11. Synthetic cases for the gate

dental-ct's own phantom (its `PhantomConfig`: `missing` teeth make the asymmetry the mirror check reads) and its
crowns moved by a known transform, turned into scans and put through dental-seg's own pipeline with a stand-in
network that returns the phantom's labels (CONV-10; `scripts/make_phantom_scans.py`). In the orchestrator's tests a
stand-in for `dentalseg predict` writes that output; dental-ct runs for real. Planted faults, each its own case:

| Fault | Caught as |
| --- | --- |
| a module result or an input under another pseudonym | refused by the adapter or the intake (phase 1a/1b) |
| a scan of another anatomy (other teeth) under the case's pseudonym | `pair_inconsistent`, `tooth_presence` contradictions |
| a mirrored scan with mirrored numbering | `mirror_not_excluded` or `laterality_conflict`, never `geometric` |
| a CBCT whose side dental-ct does not confirm | `laterality_not_cross_checked`, «сторону не підтверджено» |
| a study older than the allowed gap (test bound) | its layer's age above the bound |
| an undated study | «дата невідома», out of the choice |
| a crown fit above its bound (test bound) | the edge `approximate`, `residual` failed |
| a cycle above its closure bound (pure geometry) | its edges not `geometric` |
| an occlusal value from a CBCT in open-mouth position | not assessed; the jaws' placement named with the CBCT's state |
| side evidence in a chain | refused |

And a right case with every test parameter set: its lower jaw `geometric` (the asymmetric phantom), its upper jaw
`mirror_not_excluded` — what dental-ct can and cannot tell.

## 12. Deliberate breakages

As in phase 1b, a script applies each and the fast suite must catch it: the det +1, orthonormality, last-row or
finiteness check off; the inverse made a transpose of the whole matrix; the round trip given the forward matrix twice;
the closure check off or crossing the bodies; a level stored instead of derived; a level raised with a check missing;
an unset parameter read as passed; a `test` value allowed in the shipped file; each condition of section 5 dropped
(common teeth, document, its review, hashes, mirror, CBCT side, residual, identity); `--renumber-from-scan` let
through; an edge across both bodies; occlusal values from a study not in habitual occlusion; a side mark on an
unconfirmed set; a derived side arbitrating; `laterality_not_cross_checked` read as agreed; `pair_inconsistent`
merged; a below-plane tooth counted as missing from the scan; an undated study chosen for a date; a date guessed;
the photo's own date taken over the declaration; two contradicting values averaged; an unresolved contradiction not
blocking.

## 13. Decisions

Answered on 30.11.2026 under the user's instruction (`decisions.md`): П-16, П-17, П-18 accepted; every parameter
unset; k = 0. The source that wins per quantity (section 9) is the user's, as each contradiction comes up.

## 14. Dependencies

- dental-seg weights (the user's registered model): until then the scans' side of the fusion is synthetic.
- ЗК-09 (MRI dates) stays open: MRI dates are `null`.

## Steps 3 and 4 as built (30.11.2026)

The decisions Д-1…Д-8 and request ЗК-19 are in `decisions.md`; what follows is how the code holds them.

**The fusion step** (`orchestrate.plan_fusions`, a second tier after each study's own module). For each CBCT study
whose own dental-ct step is done and each scan visit with meshes: per jaw the intake's mesh and the dental-seg
document of that mesh (`provenance.input_sha256`), labelled before automatic, staged as `scan/<scan id>.<ext>` and
`scan/<scan id>.json` beside the phantom volume, its labels and its record; `confirm-age`, then `analyze --image
--labels --study-id phantom:<study> --scan --out --no-figures --mode research` (the guard lets `--scan` through and
nothing that renumbers). The run's fusion and scan-frame planner are kept as `modules/<cbct>/with-<scan>/
dental-ct-run-<n>.json`; its analysis and planner must equal the study's own byte for byte. Every step records the
files it gave by role (`given`); the run state is `dental-case/run/0.3` (a 0.2 state is read with no partner and
nothing given). A visit without a document, an ambiguous or a welded one: the step is blocked with the codes.

**Observed, then derived** (case document 0.4.0). Each module result keeps its own facts (`observations`: a scan's
jaw, teeth, crown centroids, the mesh it labels, its mirror flags and whether its orientation settled; a CBCT
analysis's teeth, the teeth below the occlusal plane, its occlusal planes and crown centres; the volume and labels
every dental-ct file read) and the files given to its run (`given`). The builder then reads dental-ct's fusion,
scan-frame and planner files (`adapters.fusion_geometry`, `scan_frame_geometry`, `planner_geometry`; a transform
that is not rigid refuses the file) and makes a **registration** per fusion and jaw: the module's values, the
results it pairs with - found by content only (the analysis and planner of the same volume, labels and version;
the scan-frame file of the same scan inputs; the dental-seg result whose sha256 dental-ct recorded for the jaw) -
the platform's arithmetic on the module's numbers, and the scan teeth with their transforms. A registration with a
transform and a scan in the case gives an **edge** (`transforms`). Derived from them, and derived again by the
parser (`registration.derive`; a document whose derived parts differ is refused): each registration's eight checks,
its identity and side outcomes and its level; each tooth's state; the cycles; the frames with the patient frame; the
link of every dataset; the tooth map; the contradictions. The parameters' sha256 is in the provenance: a document
built with other parameters is stale.

**The checks of a jaw** (section 5), each `passed`, `failed` or `not_assessed` with its codes: `common_teeth` (at
least three, dental-ct's own minimum); `scan_document` (the jaw's document `labeled` or `reviewed`, not deferred);
`scan_hashes` (the scan files and documents dental-ct read are exactly those the platform gave; not assessed for a
fusion the platform did not run); `mirror_excluded` (`given_fits_better`, no mirror flag of dental-seg or dental-ct,
dental-seg's orientation settled; `mirrored_copy_fits_better` or a flag is a `laterality_conflict`); `cbct_side`
(dental-ct confirms the CBCT's side); `residual` (both crown fits within their parameters); `identity` (section 6;
with the bound set, a crown fit above it is a cause too); `arithmetic` (every tooth of the scan-frame file: the
module's two transforms compose to the identity within `TOL` and `POINT_TOL_MM`, and the inverse of the fusion's
transform carries each CBCT point onto the scan-frame point within `POINT_TOL_MM`; measured 30.11: 0.0008 mm at
worst). `geometric` when all eight passed; a tooth is never above its jaw.

**Time** is a function of the document, not a stored part: `registration.layers_on(doc, day, params)` gives per layer
the latest dated study on or before the day, its age and the age check; undated studies, and those whose date a
contradiction withholds, are listed apart.

## Order of work

1. `conventions.py`, `frames.py`, `params.py` with `params.yaml`: records, composition, inverse, round trip,
   closure, the parameter file — pure geometry on synthetic frames.
2. `declare.py`: mandible state and date per study; the builder's dates and mandible states; the photo's own date;
   the case document 0.3.0 (done 30.11).
3. `registration.py`: frames, edges from dental-seg documents and dental-ct's fusion, checks and levels, identity,
   side, time, contradictions; the case document 0.4.0 and its parser.
4. The orchestrator: `dentalseg predict --crowns`, the fusion step per scan visit; `scripts/make_phantom_scans.py`
   and the real-module tests of section 11.
5. The page and glossary 0.4.0.
6. The gate: the synthetic set, the breakages, the independent review and its re-check, the record.
