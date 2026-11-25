# Phase 2 — one coordinate system

Design and order of work (2026-11-25), written before any code of the phase, for the user to read before it is
built. Requirements: PLT-REG-01…04, PLT-ID-01, PLT-LAT-01…04, PLT-TIME-01, PLT-CONF-01 (`requirements.csv`);
hazards PLT-H01 (patients or studies mixed up), H02 (side swapped), H03 (a wrong registration shown as accurate),
H04 (old data shown as current), H15 (the mandible position of one study shown as the patient's bite). Gate (step
0b, section 8): on synthetic data every planted substitution, mirroring, stale and undated study is caught — "no
more than k misses of n" [PARAM], with Р-14; the registration error at known points ≤ [PARAM] mm; the list of
deliberate breakages "N of N". Synthetic data and open datasets only (brief, rule 9). Every number this phase needs
is a [PARAM] the user sets (brief, rule 4): the code reads them from a configuration file with their status and
source, as dental-ct does, and a check whose number is not set reports "not assessed: parameter not set", never
"passed".

## 0. What the modules give today

Read from the code on `main` @ `dbed394` (25.11.2026) and from step 0a (`docs/phase0/step0a-report.md`, section 1),
checked again where it changed since.

| Module | Frame and units | Transforms it writes | Side | Date of the study |
| --- | --- | --- | --- | --- |
| dental-seg | the file's own frame, mm (`mesh.scale_to_mm` apart); a canonical arch frame: +z occlusal, +y forward, origin at the arch centre (`docs/conventions.md` §1–2) | `frames.to_canonical` / `from_canonical`: 4×4, row-major, rigid, det +1 | side table `conv-1`, verified on Teeth3DS+ only (the check on clinic scans, G-59, is not done); flags `possibly_mirrored`, `chirality_conflict`, `jaw_label_conflict`, `jaw_label_unverified`, `orientation_uncertain` | `days_from_anchor` in the anonymiser's `manifest.csv` |
| dental-ct | LPS, mm, the frame of the input volume | the fusion (`dentalct analyze --scan <dental-seg prediction folders>`): `p_cbct = R·p_scan + t`, one transform per jaw (`transform_scan_to_cbct`) and one per tooth (`tooth_transform_scan_to_cbct`, `moved_mm`, `rotated_deg`), `crown_fit_median_mm`, `crown_fit_p95_mm`, `numbering_disagreements`; three shared teeth at least (`fusion.py`) | up–down and front–back from the anatomy; left–right from the header only for a device profile that passed an asymmetric phantom, otherwise the clinician confirms each study (`qa.orientation`) | `days_from_anchor` in the sidecar `ct_volume.v3` and in `manifest_cbct.csv` |
| dental-ceph | 2D image; `reference_3d`: origin M6c, x along the functional occlusal plane forward, y up, mm of the mid-sagittal plane (held by `tests/test_ceph_reference_3d_contract.py`) | none in 3D | the profile's side from the points; points against the stated side give no frame (`hidden_profile_side`) | `days_from_anchor` in `manifest_ceph.csv` |
| dental-tmj-mri | DICOM LPS (+x the patient's left), evidence points `lps_mm` | none | per joint, from the module's laterality rule | none: `null` with its reason (request ЗК-09, open) |
| dental-photo | pixels; the patient in RAS signs | none (a geometric registration on the scan is a later version of the module) | parity from the doctor's marks or the sum of evidence; evidence from a scan only with a side known not from its labels (`SCAN_POSSIBLY_MIRRORED`; request ЗК-12) | `days_from_anchor` in its result 1.2.0, since 0.3.0 (`40b7506`; request ЗК-10 done) |

What waits outside `main`: dental-ct's audit stages 2–5 are on the branch `wip/ct-land-stages2-5`, not landed. There
the fusion reads the scan's dental-seg document (a deferred scan or one not in millimetres is refused, an unreviewed
one reported), writes the sha256 of the scan files (`scan_inputs`; request ЗК-03) and checks a mirrored copy of the
scan three ways (request ЗК-04); its outputs carry `validation` and `qa`; the branch's own `case:` commit moves
`ct_contract.yaml` to 0.2.0. Its landing needs a rebase onto phase 1b (its `case:` commit edits `docs/STATUS.md`
of this package, which phase 1b rewrote, and its `root:` commit `docs/architecture.md`).

Two things in the platform itself are out of date: the builder still writes `date_not_provided_by_module` for every
photo (true before dental-photo 0.3.0), and nothing sets a study's mandible state, so every intake case has
`unknown` (only the synthetic generator sets `habitual_occlusion`).

## 1. Frames and transforms (`frames.py`) — PLT-REG-01

- **A register of frames.** Every study keeps its own frame (`study:<key>`, with the module's units and convention);
  nothing is baked into geometry. Named systems besides: the patient frame, the occlusal plane, the Frankfort
  horizontal, natural head position, dental-ceph's `reference_3d`. Every measurement names its system, and one never
  stands in silently for another.
- **The patient frame.** Axes fixed as LPS (+x the patient's left, +y posterior, +z superior), because both
  volumetric modules work in LPS; origin and orientation by a named construction. Proposal П-16 (the user decides):
  for a case with a CBCT whose side is confirmed, the patient frame is that CBCT's LPS frame; a case without one has
  no patient frame, and its studies stay in their own frames, linked semantically.
- **A transform record.** From, to, the 4×4 matrix (row-major, `p_to = M · p_from` in homogeneous coordinates, the
  convention of dental-seg's `conventions.md` §1), units, scale as a separate number (1.0 unless a method measures
  it), the method, the residual and its kind, the sha256 of the inputs, the source (a module's file and key, or the
  platform), the status and the link level (section 4). Rigid only: det +1 and an orthonormal rotation, checked
  within a numerical tolerance of the floating point arithmetic (an engineering constant, not a clinical number).
- **The graph.** Edges are records; a path composes them and carries the worst link level and the sum of residuals
  of its edges. Every record has a round-trip test (forward then inverse gives the identity within the numerical
  tolerance). Where the graph has a cycle, its closure error is a check of its own with the bound [PARAM]; above
  the bound, every edge of the cycle drops to `approximate` and the cycle is listed with its error.
- **3D → 2D.** A photo or a cephalogram is not a rigid edge: its link stays semantic in v1 (brief 5.3). A
  projection model with its parameters and uncertainty comes with the module that measures it.

## 2. Conventions in one place (`conventions.py`)

The conversions between LPS (dental-ct, dental-tmj-mri), RAS signs (dental-photo), dental-seg's file frame and
canonical arch frame, and dental-ceph's `reference_3d` live in one module, each with a test on every sign: a point on
the patient's left goes to the left in every frame, a point in front goes to the front. The tests use the modules'
own synthetic outputs (dental-ct's and dental-ceph's phantoms, dental-seg's stand-in network of CONV-10), not
hand-made numbers alone.

## 3. Two bodies and the states of the mandible — PLT-REG-02, PLT-H15

- Two bodies: the cranium with the maxilla, and the mandible. A transform links frames of one body; a study that
  holds both bodies (a CBCT, a pair of scans in occlusion) gives an edge per body, never one edge for both.
- The position of the mandible is a property of the study. The clinician declares it per study, as the stage and the
  age (`declare.py`: `mandible_state`, the closed list of the case document — habitual occlusion, rest, smile, open
  mouth, unknown; an assistant's declaration only with the clinician's confirmation); without it the study is
  `unknown`. The intake does not guess it from a file name.
- Occlusal values come only from a study declared in habitual occlusion and checked (today dental-photo's
  `STL_OCCLUSION_UNVERIFIED` is the only check, and dental-seg's occlusion phases are not built: the values stay not
  assessed with their reasons). The platform never moves a bite from a scan to a CBCT or back.

## 4. Link levels — PLT-REG-03, PLT-H03

- `geometric`: a checked transform whose residual is within the approved bounds [PARAM] for its pair; only such data
  are drawn in the 3D scene at their place. `approximate`: a partial registration; shown only when the clinician
  turns the layer on, half-transparent, labelled «наближено — не для вимірів», with no ruler or section across it.
  `semantic`: tied to an entity (a tooth, a joint, a jaw) without geometry.
- A level is derived, never stored as an input: the platform computes it from the record and the parameters each
  time, so it cannot be raised by editing a file, and a test holds that removing any check lowers the level, never
  raises it. A level without its parameter set is `approximate` at best.
- The pairs of v1 and their bases are the table of the brief, section 5.3; phase 2 builds scan ↔ CBCT (section 5),
  upper ↔ lower scan (the scanner's bite, «оклюзію не перевірено» unless checked), and the semantic links of photo,
  cephalogram and MRI. The face scan waits for phase 4.

## 5. Scan ↔ CBCT — PLT-REG-04

- Only through dental-ct's fusion: the orchestrator runs `dentalct analyze --scan <prediction folders> --mode
  research` (never `--renumber-from-scan`) and the platform reads its fusion file without rewriting it. One edge per
  jaw, one per tooth (a root follows its crown). A tooth that fails the fit check is not drawn at its place: it is
  listed «не суміщено» with its reason.
- The jaw edge is `geometric` only when: three shared teeth at least; the scan is not `deferred`; its units are mm;
  the platform holds the sha256 of the scan files the fusion read, and they are the case's files; a mirrored copy is
  excluded (section 7); and the residuals are within the bounds [PARAM]. Otherwise `approximate`.
- On `main` today the fusion neither reads the scan's document nor records its hashes, nor checks a mirrored copy, so
  the platform does it: it reads the scan's dental-seg document itself (status, tags, units, `refuse` flags),
  records the hashes of the folders it gave dental-ct, and marks the pair `mirror_not_excluded` (ЗК-03, ЗК-04).
  After dental-ct's stages 2–5 land, the platform takes `scan_inputs` and the module's mirror check, and keeps its
  own checks as cross-checks: a disagreement between them is a contradiction (section 9).
- dental-seg's `predict` needs registered weights, which are not here (rule 9). The synthetic tests take the scans
  from dental-ct's own phantom (`dentalct phantom --scan`) and from dental-seg's stand-in network, as the fixtures of
  phase 1a do; a real scan prediction waits for the user's registered model.

## 6. Identity — PLT-ID-01, PLT-H01

- Who the data belong to comes from the case: the pseudonym, and the module pseudonyms every adapter already checks.
  Geometry cross-checks it, never replaces it: the fusion's residuals, the asymmetric features two modalities both
  see (a missing tooth, a restoration, an implant), the midlines of photo and scan.
- A suspicion stops the merge of that pair and gives `pair_inconsistent` with its possible causes — another patient,
  a mirrored file, a change of anatomy between the studies; the clinician names the cause, the platform never does.
  What counts as a suspicion (residual and feature bounds) is [PARAM]; without it, no pair is `geometric`.
- Teeth that changed between studies (extraction, restoration, movement) are not "fitted": dental-ct's tooth edge
  carries the move, the tooth is shown with a mark and the size of the move, the bone stays at the CBCT's date, and
  the root–bone relation carries the CBCT's date (brief 4.4).

## 7. Side — PLT-LAT-01…04, PLT-H02

- The platform keeps each module's side status as the module gives it and corrects nothing. Right and left marks only
  on a set whose side is confirmed by its module's rule; otherwise «сторону не підтверджено», and the set is not merged
  with others. Nothing is mirrored anywhere.
- Cross-check on asymmetric features two modalities see. A disagreement blocks the merge (`laterality_conflict`);
  no shared feature gives `laterality_not_cross_checked`, shown on the layer, and the merge waits for the clinician.
- The residuals of a fusion do not tell a mirrored scan (dental-ct audit P1-03): unless another proof excludes a
  mirrored copy, the pair is `mirror_not_excluded` and waits for the clinician.
- Evidence of side does not go in a circle: the evidence forms a graph, and a modality whose own side is not confirmed
  is never the only arbiter of another's (a test builds the circle and expects it refused).

## 8. Time — PLT-TIME-01, PLT-H04

- A study's date is its `days_from_anchor` where its module gives one: scans, CBCT and cephalograms through the
  anonymisers' manifests and dental-ct's sidecar, photos through their result (1.2.0). MRI stays `null` with
  `date_not_provided_by_module` (ЗК-09). The platform invents no date.
- Where the dates of scans, CBCT and cephalograms come in is a decision of this phase (proposal П-17): the anonymisers'
  manifests and dental-ct's sidecar are files of the clinic computer, and phase 1b counts the sidecar as a sign of
  clinic data that stops every CBCT (П-10). Proposed: the platform takes the date only from the clinician's
  declaration per study (`declare.py`, in days from the anchor, as the age), and a module's own date (photo 1.2.0),
  when present, is compared with it: a disagreement is a contradiction of topic `date`. The anonymisers' manifests
  are read only with clinic data, after the user's decision (rule 9).
- The avatar is the state on a chosen date: per layer the latest study not later than that date, with the layer's
  age on screen; an undated study is labelled «дата невідома» and takes no part in the choice or in the gap check.
  The allowed gap between studies, per purpose, is [PARAM].

## 9. Contradictions across modalities — PLT-CONF-01

- The same quantity from two sources is compared: the presence of a tooth (the tooth inventory between modalities,
  П-7), the midlines, the side, the date. Values are never averaged: both are shown with their sources.
- Which source wins for which quantity is the user's clinical decision, with a number in the decision log (as the
  one already recorded: incisor inclination is not taken from photos). Until it is made, the contradiction is
  unresolved and blocks everything that depends on it, through the derived checks the parser already has.

## 10. Validation state

Every transform record, link and output carries its validation state (`not_validated` until a record in
`validation_records.yaml` says otherwise; the file stays empty). A `geometric` link is a computed level, not a
validated one: the page and the case say both.

## 11. Synthetic cases for the gate

The generator gains known transforms between the studies' frames and planted faults, each a variant of the gate set:
another patient's scan in the case; a mirrored scan with mirrored numbering; a study older than the allowed gap; an
undated study; a transform whose residual is above its bound; a cycle whose closure error is above its bound; a
mandible state that differs between the scans and the CBCT; side evidence that goes in a circle. The gate counts
"caught" per planted fault (k of n, [PARAM]) and the registration error at the generator's known points ([PARAM] mm).

## 12. Deliberate breakages

As in phase 1b, a script applies each breakage and the fast suite must catch it: the det +1 check off; the
round-trip test given the forward matrix twice; the closure check off; a level stored instead of derived; a level
raised when a check is missing; a missing parameter read as passed; scan ↔ CBCT `geometric` with two shared teeth,
a deferred scan, a scan not in mm, a scan hash not the case's, or a mirrored copy not excluded; `--renumber-from-scan`
passed; one edge for both bodies; a bite moved from a scan to a CBCT; occlusal values from a study not in habitual
occlusion; a side mark on an unconfirmed set; a mirrored set merged; `laterality_not_cross_checked` read as agreed;
side evidence in a circle accepted; `pair_inconsistent` merged; an undated study chosen for a date; a date guessed;
two contradicting values averaged; an unresolved contradiction not blocking.

## 13. What the user decides

- П-16: the patient frame — the confirmed CBCT's LPS frame, no patient frame without one (section 1).
- П-17: study dates from the clinician's declaration per study until clinic data, the modules' own dates compared
  with it (section 8).
- П-18: the mandible state declared per study by the clinician (section 3).
- [PARAM] for each check: the cycle closure bound; the residual bounds of `geometric` per pair; the suspicion bounds of
  identity; the allowed gap per purpose; k of n and the error at known points for the gate. Until set, the checks
  report "not assessed: parameter not set", and no link is `geometric`.
- The source that wins per quantity (section 9), as each contradiction comes up.

## 14. Dependencies

- dental-ct stages 2–5 landing (`wip/ct-land-stages2-5`): the fusion's own scan checks and hashes. Phase 2 does not
  wait for it; it reads both formats and keeps its own checks.
- ЗК-09 (MRI dates) stays open: MRI dates are `null`.
- dental-seg weights (the user's registered model): until then the scan side of the fusion is synthetic.

## Order of work

1. `conventions.py` and `frames.py`: records, composition, round trip, closure, the parameters file — pure
   geometry on synthetic frames.
2. Two bodies; the mandible state and the date in `declare.py` (if П-17 and П-18 are accepted); the builder's dates.
3. Scan ↔ CBCT: the fusion run by the orchestrator, its edges, the platform's own scan checks, both dental-ct formats.
4. Identity, side and the evidence graph; the contradiction topics across modalities.
5. Link levels in the case document and on the page.
6. The synthetic gate set, the breakages, the independent review, the gate record.
