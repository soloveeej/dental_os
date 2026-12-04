# Phase 4 — the face scan

Design and order of work, written before any code of the phase (2026-12-01); the choices are decisions Д-88…Д-99
(`decisions.md`), taken under the user's standing instruction of 2026-11-30, repeated on 2026-12-01. **As built**:
section 9 says what the code settled beyond this design (decisions Д-100…Д-111); a paragraph the build changed is
corrected in place and says so. **After the independent review** of 2026-12-02: section 10 says what its seventeen
findings changed (decisions Д-112…Д-125); the paragraphs they changed are corrected in place too, each with its
decision - the rules below are the rules as they stand.

Requirements: PLT-FACE-01 (the scale only from an independent reference, otherwise `scale_unverified`), PLT-FACE-02 (the
states are separate files; registration only on named stable regions), PLT-SEC-03 (the face never leaves the clinic
computer); the rows «Обличчя в 3D» and «Обличчя, зведене із зубами» of the capability matrix; of the synthetic variants
of brief 11, «скан обличчя з хибним масштабом» and a face scan geometrically consistent with the teeth by a known
transform. Hazards: PLT-H03 (a wrong registration shown as accurate), H02 (a side lost), H01 (another patient's data),
H10 (a data leak, the face above all).

Gate (step 0b, section 8; `docs/gates/README.md`): a wrong scale of the synthetic head is caught; registration on
synthetic data with a known transform ≤ [PARAM] mm; the user's own test scans — on the user's decision. Synthetic data
only (brief, rule 9): no face of a person is read, made or stored anywhere in this work.

## 0. Facts (read 01.12 on `main` @ `19903a0`, and from sources)

- **The package's place and names** were approved with step 0b (25.11): `packages/dental-face`, import and CLI
  `dentalface`, commit prefix `face:`; a leaf of the graph - it imports no module and nothing of it is imported;
  `dental-case` reads its files. In the uv workspace (Python ≥ 3.11), without torch.
- **Formats.** The MetiSmile exports STL, OBJ and PLY (the vendor's brochure, Д-88). None of the three carries a unit.
  The vendor's software also aligns intraoral and facial data itself («Automatic Alignment of Intraoral and Facial
  Data», its catalogue): files may come already in one frame.
- **Techniques** of joining a face scan with the teeth (Lawand et al. 2025, a systematic review, its PubMed abstract):
  guided by retracted facial scans, by extraoral scan bodies, by perioral intraoral scans; the scan-body techniques
  showed the best accuracy. Step 0b chose the retracted scan for v1 (no new equipment).
- **A stable region named from a source** for joining face scans of different expressions: adhesive references on the
  forehead and the glabella were reliable for aligning face scans in maximum intercuspation, with a full smile and with
  a scan reference device - no significant difference in linear measurements (p = .22) or surface analysis (p = .58),
  nine patients, a tablet scanner (Raffone et al., J Dent 2022;122:104123, DOI 10.1016/j.jdent.2022.104123; its PubMed
  abstract). The region of v1 is `forehead_glabella`, with this source; the study used markers, the module uses the
  surface of the region - said with the result.
- **The photo module's facial conventions** (its `config/`, approved with that module): the facial midline is the line
  g–n′s–sn, without the chin, measured along the interpupillary line. Phase 4 defines no landmark and no plane of its
  own (Д-98).
- **What the platform holds today**: a face scan is a study of modality `face_scan` whose file is an attachment
  without analysis; `face_scan_state` comes from the manifest (the intake never set it: `unknown`); the profile
  `product` takes no face scan (Р-6); the guard keeps meshes out of git but for fixtures under `tests/data/`; a
  transform record already has `scale` (a constant 1.0) and `method`; the review layer's pair subject is a scan's jaw
  with a CBCT.
- **dental-ct** joins nothing with a face scan (R-FUS-07: only on-prem and only in research mode; S59: the skin
  surface is not written). Face ↔ CBCT therefore goes through the teeth: face → the upper jaw's scan → the CBCT.

## 1. The package `dental-face` 0.1.0 (Д-89)

Geometry only: vertices and triangles. A texture, a material, a colour, a normal, a comment, an object or group name,
an STL header are never read into anything the package writes - which is how «метадані файлів знімаються на прийомі»
holds without a list of fields to remember. Research use only; every output says so.

| Command | What it does | Output |
| --- | --- | --- |
| `dentalface import FILE --state rest\|smile\|retractor --source face_scanner\|phone\|other --ids IDS.csv --case NAME [--date YYYY-MM-DD] [--calibration-declared-by clinician:ID --declared-unit mm] --out DIR` (the clinic's path, Д-117; for the phantom's files `--synthetic --case-id ID --study-id KEY` instead of the table) | reads STL, OBJ or PLY by content, refuses what is not finite or too large, registers the scan in the clinic's shared ID table (the patient's ID, a tag, the days from the patient's anchor), writes the surface as its own PLY (binary little-endian, doubles, no comment) and its checks | `<ID>_<tag>/face.ply`, `face_scan.json` (`face_scan.v1`), `manifest_face.csv` |
| `dentalface register-teeth DIR --scan MESH --pairs FILE \| --already-aligned --out DIR` | joins a retractor scan with the upper jaw's intraoral scan by the teeth both show | `face_registration_teeth.json` (`face_registration.v1`, `face_to_scan`; as built, Д-105) |
| `dentalface register-states MOVING_DIR FIXED_DIR --region FILE --pairs FILE \| --already-aligned --out DIR` | joins a scan of one state with a scan of another, within the named stable region only | `face_registration_states.json` (`face_to_face`) |
| `dentalface phantom OUT [--teeth MESH --anterior x y z --up x y z] [--scale K] [--mirrored] [--holes N] [--noise S] [--seed N]` | a synthetic head - a parametric surface, not a person's face - in the three states, with an arch of its own or the teeth of a given mesh, and what was planted (`made.json`) | meshes, pairs, region, ground truth |
| `dentalface check-config` | the package's parameters and schemas read and hold | — |

- **The state** is declared at import, without a default (PLT-FACE-02): one file, one state. `retractor` is the one
  state with teeth to register by.
- **The scale** (PLT-FACE-01; Д-90, Д-114). The file's unit is not assumed: `face_scan.json` says `scale.status:
  unverified` unless a clinician declares at import the scanner's passport calibration and the unit of the file it
  exports (`declared_calibration`, with who declared it; the clinician alone, millimetres alone - after the review,
  Д-114). The module does not check a declaration. The other reference of v1 is the teeth: `register-teeth` fits a
  similarity and reports the factor that takes the file's units to the scan's millimetres - the platform, with its
  tolerance [PARAM], says whether that confirms millimetres, and what a declaration is worth beside it (Д-113). A
  marker of known size is not built: the clinic has named none (Р-7).
- **The fit** (Д-91). Start: three or more pairs of points a person picked on both surfaces (not collinear), or the
  files as they are when the scanner's software aligned them. Then closest-point iterations of a similarity (scale,
  rotation, shift) between the face's vertices that lie within a band of the fixed surface and their closest points
  on its triangles; the band narrows to its final width. Written: the rigid 4×4 and the scale apart (`p_fixed = scale
  · R · p_moving + t`), the residuals of the points used (median, p95, RMS; in the fixed surface's units), their
  count and spread, whether it converged, and the same fit of the mirrored copy with its verdict in dental-ct's words
  (`given_fits_better`, `mirrored_copy_fits_better`, `undetermined`). Every number that changes the result is in the
  package's `params.yaml` with its status (an engineering choice tried on the synthetic head, not validated on scans
  of people). No clinical threshold lives in the package: it reports, the platform decides.
- **Between states** (Д-92). Only within the region the person marks on the fixed scan (spheres in its coordinates)
  and names; the name must be one the package knows with its source - in v1 `forehead_glabella` alone. Nothing outside
  the region enters the fit. The verdict of the mirrored copy is written too (a forehead is close to symmetric: it is
  mostly `undetermined`, and the platform then asks the clinician). The package cannot tell whether the marks are
  that region, so it says how large they are - the region's triangles beside the whole surface's and its share of
  the surface's area; the bound is the platform's (after the review, Д-115).
- **Quality** (Д-93). Computed, each a fact without a threshold: holes (boundary loops beside each part's rim),
  separate parts, edges of more than two triangles, triangles without area - each with advice what to rescan. Not
  assessed in v1, and said so in the output: hair and beard, glasses, closed eyes, motion (no method), texture seams
  (the texture is not read).
- **The upper jaw only.** The face is tied to the cranium's body through the upper teeth (brief 5.3: two bodies). A
  registration with the lower jaw - the mandible's position in that scan - is not built.
- **Privacy** (PLT-SEC-03; Д-97). The package has no network code and no pod script (a test reads its imports); its
  tests make their surfaces with its own phantom; its outputs name no file of the machine and no original name.
- **Identity** (brief 4.4; after the review, Д-117). A patient's scan is registered in the clinic's shared ID table
  by the import itself: the patient's ID by the case's name, a tag per scan, the day the person gives counted from
  the patient's anchor - the anchor rules as every other module keeps them (`tests/test_anchor_contract.py`). The
  case's name, the day and the path of the export stay in the tables. A face is not de-identified by this and cannot
  be: what the import writes stays on the clinic computer.

## 2. How a face scan enters a case (Д-94)

The platform runs no command of dental-face: its import and its registrations need the person (the state, the picked
pairs, the region) and are the module's clinic-side tools, as `photoanalysis import` is. Their outputs come through
the intake:

- `face_scan.json` and the two registration files (`face_registration_teeth.json`, `face_registration_states.json`)
  are module results of `dental-face` (read by its adapter; copies of its schemas held to the originals by
  `tests/test_case_contracts.py`); its pairs and region files are inputs of its commands, not results (Д-105);
- `face.ply` is taken as a face scan only when its header is exactly the one dental-face writes and its size is what
  the header says; an STL, an OBJ or another PLY is no longer a candidate for a face scan: answered as one, it stays
  a question under `pending/` with the reason «сирий файл не береться як скан обличчя: спершу dentalface import» -
  never a face scan of the case, never shown (as built, Д-104). The person runs `dentalface import` first;
- a dental-face result under another pseudonym than the case's is listed and not taken («файл під іншим псевдонімом,
  ніж у кейсу»): another patient's, or a case mistyped at its import (after the review, Д-117); the day its import
  counted is the module's own date, compared with the day the clinician declares (П-17);
- a result names the surface it was made of by sha256; the builder ties them by that hash, never by a name. A
  surface whose result is not in the case yet waits as a question (`face_result_missing`) and is taken by the intake
  that brings its result; the surface of a study is shown only with exactly the counts its result names, read whole
  (a number that is not finite, a face that is no triangle, an index that is no vertex: `content`).

## 3. The case document 0.7.0 (Д-95)

- result kinds `face_scan` and `face_registration`; a study's `face_scan_state` is the accepted face scan result's own
  (two surfaces in one study: `unknown`, the frame ambiguous);
- frames `face:<study>` (kind `face_scan`, convention `face_as_exported`); its units are millimetres only where the
  scale is verified - the frame says `scale: verified | declared | unverified | mismatch` (Д-113);
- `face_registrations`: what dental-face wrote (observed, with what the fit was made with: Д-121), then the
  platform's checks, identity, side, marks and level (derived, and derived again by the parser); the level of one
  that did not hold is `semantic` (Д-120);
- `contradictions`: the topic `face_state` beside the others (Д-116); a result's rejection
  `subject_of_another_case` (Д-117);
- `transforms`: a face edge beside dental-ct's, with its `scale` as a number of its own and `method`
  `dental-face_teeth` or `dental-face_region`;
- `links`: one per face study;
- `views`: the face surface (role `surface`, structure `face`), tied to its result.

## 4. Checks, identity, side, level (Д-96; after the review Д-112, Д-113, Д-115, Д-118…Д-121)

A registration with the teeth (`face_to_scan`), in order:

| Check | Passed when | Otherwise |
| --- | --- | --- |
| `face_inputs` | the surface it names is the study's accepted face scan, **held by the case as dental-face wrote it and by no other study** (Д-134); the scan mesh it names is the one the visit's upper-jaw dental-seg document was made of, in millimetres, not withheld | failed - and the pair is stopped (`face_inputs_failed`), whatever is answered (Д-119, Д-133) |
| `face_state` | the face scan's state is `retractor`, by every accepted result of that surface | failed - the pair is stopped (`face_state_failed`: Д-133); two results that say different states - failed with `states_disagree`, and a contradiction (Д-116) |
| `face_scale` | the factor is within `face_scale_tolerance` of 1 | failed (`scale_mismatch`: said, stops nothing); the parameter unset - not assessed |
| `face_mirror` | `given_fits_better` **and the cost of the scan as given at most `face_mirror_max_cost_ratio` of the mirrored copy's** (the platform's own bound: Д-135) | `mirrored_copy_fits_better` - failed with `laterality_conflict`; `undetermined`, or a ratio above the bound - failed with `mirror_not_excluded`; the bound unset or a cost not given - not assessed: the clinician is asked |
| `face_fit` | the fit converged; the residual's median and p95 within `face_teeth_fit_median_mm`, `face_teeth_fit_p95_mm`; the share of the near points it used and its stability at least `face_fit_min_used_fraction`, `face_fit_min_stability` (as built, Д-107) | failed - the pair inconsistent where the residual or the used share is beyond its bound, else stopped (`face_fit_failed`: Д-133); any of the four unset, the scan's units not millimetres, **or a residual's bound not below the band dental-face counted its points within** (such a bound cannot fail: Д-121) - not assessed |
| `face_identity` | **never** (Д-112): the platform compares no teeth of a face scan with the scan's | a residual or a used share beyond its bound - failed (`pair_inconsistent`); anything else - not assessed (`teeth_not_compared`), for the clinician |
| `time` | both studies dated, the gap within `face_scan_max_gap_days` | failed; undated, a date withheld or unset - not assessed |

Between states (`face_to_face`): `face_inputs` (both surfaces are their studies' accepted scans, both held by the
case and each by one study; the region's count of the fixed surface's triangles is the fixed scan's own - Д-135),
`face_region` (the region is named, with its source, **and the share of the fixed scan's area that the marks cover
is at most `face_region_max_share`** - unset, not assessed: Д-115), `face_scale` (both scans' own scales verified:
the fit is rigid, dental-face estimates no scale between two face scans - Д-108), `face_mirror`, `face_fit`
(`face_states_fit_*` and the two floors; read only where the fixed scan's units are millimetres), `time`
(`face_states_max_gap_days`), and `face_identity` - never assessed by the platform: it draws no conclusion on who a
person is from the shape of a face (brief 10: «облич … для ідентифікації не використовуємо»); the clinician confirms.
A failed `face_inputs`, `face_region` or `face_fit` stops the pair whatever is answered (Д-133); a registration each
way between the same two scans is one pair (Д-132).

- Every parameter is `pending` without a value (no source: brief, rule 4): with the shipped parameters each of these
  checks is «не оцінено», no face scan's scale is verified by teeth, every side waits for the clinician, and
  nothing is geometric. The tests set theirs. There are eleven (the tenth, the region's share, after the review; the
  eleventh, the bound on the mirror's cost ratio, after its re-check: Д-135).
- **No face scan is at the geometric level in v1** (Д-112, extending Д-100): the identity check of a face pair
  never passes - the platform never concludes from a fit whose data these are - and the level of a registration
  that held is `approximate`, stated in the code and held by the document's format, not left to follow from the
  checks (Д-126). Of a registration that did not hold there is no edge, and its level is `semantic` (Д-120). What
  the checks decide: a scan's scale, an inconsistency, the side, and the words on the screen.
- The side of a pair: `agrees` only when the mirror check passed - dental-face found its mirrored copy fitting
  worse, by the platform's own bound (Д-135); no sign of mirroring found, never a verified side;
  `laterality_conflict` on a mirrored copy that fits better, which is also a contradiction - of dental-face's
  own results, the scan visit named in its codes (Д-116): it withholds the link of the two studies and nothing of the
  teeth; the clinician decides which file is not used; else `laterality_not_cross_checked`, with the mark
  `mirror_not_excluded`. The scan's own side is weighed on the link: a face link's side and identity are the worst
  of its path, the scan's jaw included (as built, Д-107).
- The link of a face study: its path to the patient frame through the upper scan (and, for another state, through
  the retractor scan first), at the worst level of the path - approximate at best; stopped - semantic, no path -
  when a check of a pair of the path failed (its inputs, the state, the region, the fit: Д-133), the pair is
  inconsistent, its sides conflict, a contradiction withholds it (one that names any registration of the pair:
  Д-132), it waits for the clinician (the identity not assessed - of every face pair, until confirmed - or the side
  not cross-checked) or the scan's own link is stopped. Only the registrations that held are weighed (Д-120).
  The clinician's decisions `pair_identity` and `pair_side` are taken for a face pair as for a scan's (the review
  layer's subject names the two studies); a confirmation never makes a link geometric.
- A cycle through a face frame is composed with each edge's scale and measured at the points of a frame of the loop
  itself that holds any - a scan's or the CBCT's, in millimetres (`measured_at=`); a loop of face scans alone has
  no point of the data's own: not assessed. It is measured and shown and **not weighed**: a cycle lowers its edges
  only when every one of them is geometric by its own checks, which a face edge never is - a face scan added to a
  case never takes the level of a scan's own registration (Д-118, correcting Д-109).
- The scale of a face study (Д-113, correcting Д-108; Д-131 after the re-check) is its surface's. What the teeth
  say is read only from a registration that held, whose inputs and state passed and whose pair is not stopped as a
  whole. Surfaces a registration of two face scans holds together are of one unit. `mismatch` when the teeth
  contradict millimetres for any surface of the unit, whatever was declared; `verified` by the teeth when its scale
  and fit checks passed and **the clinician confirmed the pair** as this patient's; else, with a calibration a
  clinician declared (in results nothing withholds): `verified` when no surface of the unit is left unconfirmed,
  `declared` («масштаб заявлено — зубами не підтверджено») when one is - by any registration that is no usable
  confirmation, a stopped pair's and one the clinician set aside included: **stopping never raises a scale**; else
  `unverified`. The frame's units are millimetres only where it is verified.

## 5. The capability rows, the queue, the screens

- «Обличчя в 3D» is available when the case holds an accepted face scan; «Обличчя, зведене із зубами» when a
  registration with the teeth is in the case and its pair is not stopped - always with the notice «наближено — не
  для вимірів» (no face scan is geometric: Д-112, Д-126), and with «масштаб не перевірено» while the scale is.
- The queue: a retractor scan beside upper-jaw scans with no registration that held (`dentalface register-teeth`),
  a scan of another state tied to no face scan (`dentalface register-states`) - each request naming what
  dental-face said of the attempts that did not hold: its reason, and its verdict where a mirrored copy fitted
  (Д-127) -, a cause of an inconsistent pair, and
  a pair's identity and side - asked only where the answer places a scan (as built, Д-106), never on a pair whose
  inputs do not hold (Д-119), a check of its own stops (Д-133) or the clinician stopped, and of the registrations
  that held alone (Д-120); dental-face is asked again for a pair a check stops, the request naming the check; a
  contradiction of two results' states, or of one surface in two studies (Д-116, Д-134). A surface without its
  result is an intake question, not a queue item. A face study is asked only
  for its day (Д-101); the mandible's state is its own all the same - `unknown` until declared (Д-124).
- The page and the viewer show the face study with its state, its scale, its quality facts and advice, the list of
  what the module does not assess, the registration's values and the platform's checks.
- **In the 3D scene** (Д-99; brief 5.3). The scene of phase 3 draws the reference set alone. This phase adds the
  approximate layer as the brief describes it: a face scan whose link is approximate is drawn only when the clinician
  turns it on, semi-transparent, with «наближено — не для вимірів» on the screen while it is on, and the section is
  switched off while any is on; nothing of it is kept between sessions, and every new drawing starts with it off. A
  dataset whose link is semantic is never drawn in the scene. A face scan can also be looked at alone, in its own
  frame, with «власна система скану — не суміщено» - no side marked, no section. With either, «масштаб не перевірено»
  (or «масштаб не збігається із зубами», or «масштаб заявлено — зубами не підтверджено») stands on the screen while
  it is so. As built: a scan's jaw with an approximate link stays listed, not drawn (Д-103); a face is shown to the
  clinician and the assistant only (Д-102). After the review: a face study that can be offered neither way says why
  («поверхні скану обличчя в кейсі немає або її не взято», Д-119).

## 6. Synthetic cases for the gate

Made by the modules themselves (`scripts/make_phantom_scans.py`, `dentalface phantom`): the head holds the visible
teeth of dental-ct's phantom scan under a known similarity.

| Planted | Caught as |
| --- | --- |
| the right head, registered | the transform within the test's bound of the known one at known points; the scale factor within the test's tolerance; every check of the geometry passed - and the identity not assessed, the link approximate, the scale verified only once the clinician confirms the pair (Д-112, Д-113) |
| a head exported at another scale (×1.05; in centimetres) | `face_scale` failed (`scale_mismatch`), the scale `mismatch`, no millimetres |
| the same in centimetres with a calibration declared | `declared` with the tolerance unset, `mismatch` with it set - never millimetres (Д-113) |
| the same, all three states declared and registered as usual; then each stop of the retractor scan's pair (after the re-check) | the three `declared` / `mismatch` alike (one unit); after a side that disagrees, a cause named, the registration set aside, or the surface said to be another state - `declared` or `unverified`, never millimetres (Д-131) |
| a registration of two face scans whose region or fit fails its bound (after the re-check) | the pair stopped (`face_region_failed`, `face_fit_failed`), nothing asked, dental-face asked again (Д-133) |
| one surface in two studies, in either order (after the re-check) | a contradiction (`face_surface`, or `face_state` when the two say different states), both results withheld, the registration's inputs failed (Д-134) |
| no reference of scale at all | `scale_unverified`: display only |
| a mirrored head | `face_mirror` failed with `laterality_conflict`, the link stopped, a contradiction of dental-face's own results; no output of the teeth changes (Д-116) |
| the teeth of another anatomy the control can see - a scan of another arch form, 1.10 times wider (Д-111) | `face_fit` and `face_scale` failed with the test bounds, `pair_inconsistent`; the head's scale is not read from that pair; with the shipped ones the pair waits for the clinician |
| the teeth of another anatomy the control cannot see - the scan of another visit, two teeth missing (after the review) | every check of the geometry passes with the test bounds; the identity is not assessed, the scale not verified, the scan not placed, until the clinician - who may name the cause (Д-112) |
| a smile registered on the whole surface (a breakage) | differs from the known transform; on the named region it does not |
| a region marked ten times too large (after the review) | dental-face's share of the surface is 1.0; `face_region` failed with the test bound, «не оцінено» with the shipped one (Д-115) |
| a state without teeth given to `register-teeth`; a region without a name | refused |
| a raw OBJ answered as a face scan | stays a question (`face_scan_not_imported`) |
| a result under another pseudonym; one surface imported under two states; a result without its surface (after the review) | not taken (`subject_of_another_case`); a `face_state` contradiction, the pair stopped; the pair not placed (`face_inputs_failed`), the scene says why (Д-116, Д-117, Д-119) |

## 7. Not in phase 4

- Landmarks, the facial midline, planes and any measurement on a face scan (Д-98): their definitions need sources and
  the user's approval; the photo module's adopted ones are the reference when phase 6 needs them.
- A marker of known size; a scan-body technique; the lower jaw in the face scan; the skin of a CBCT (dental-ct writes
  none); textures; a tool to pick the pairs and the region (they come as files: `face_pairs.v1`).
- A comparison of the teeth a face scan shows with the scan's, tooth by tooth - which is why no face scan is
  geometric (Д-112); the comparison of a module result's pseudonym with the case's for the modules other than
  dental-face (phase 7: Д-117).
- The user's own test scans: on the user's decision, never in a chat or on a pod (brief 10).

## 8. Order of work

1. `packages/dental-face`: mesh reading and writing, quality, the fit, import, the two registrations, the phantom,
   schemas, CLI; its tests.
2. The repository: the workspace member, `CLAUDE.md` and `docs/architecture.md`, the guard's rule for face surfaces,
   the contract tests.
3. The platform: vocabulary and schema 0.7.0, the adapter, the intake, the builder, `faces.py` (observed and derived),
   links, the review layer's face pairs, the queue, the capability rows, parameters, the page, the glossary; the
   synthetic generator and the demo case.
4. The viewer: the face study on its panels; the approximate layers.
5. Deliberate breakages (`scripts/breakages_phase4.py`); the independent review by a separate agent, its fixes, the
   re-check; the final runs; the gate record.

## 9. As built (2026-12-01; its numbers measured again on 2026-12-02)

What the code settled beyond the design is in decisions Д-100…Д-111; the paragraphs above are corrected where it
changed them. In short (and as the review of section 10 left it):

- **dental-face** 0.1.0.dev1: its own tests (`uv run pytest packages/dental-face/tests`). Its registrations start
  from picked pairs or from files already aligned; the mirrored copy is fitted from the pose reflected across each
  principal axis of the matched region; a fit reports `used_fraction` (the points within the final band among those
  within the start band), `stability` (near zero where the region lets the surfaces slide) and the band itself. Its
  ids hold no date (Д-110, Д-114). Its import registers a patient's scan in the clinic's ID table (Д-117).
- **The platform**, case document 0.7.0: `faces.py` (observed: registrations and their edges; derived: checks,
  identity, side, marks, level, scales, links, contradictions), the adapter, the intake's face surface, the builder's
  state and views, the review layer's face pairs, the queue, the capability rows `face_3d` and `face_with_teeth`,
  ten pending parameters (none set), the scene's `placed` and `alone`, the server's `view_face`, the page.
- **The viewer**: the approximate layers (off until turned on; semi-transparent; the caption; the section off), a
  scan alone, the face study's state and scale among the results, a face pair's evidence with both surfaces to look
  at; it reads exactly dental-face's surface file and no other format.
- **The repository**: the guard refuses a face surface that is not the synthetic head's - the three it holds itself,
  by path and sha256 (Д-123); `tests/test_face_surfaces.py` makes the head again and compares;
  `tests/test_case_contracts.py` holds the copies of dental-face's schemas, the header in its four places and the
  commands the queue names; `tests/test_anchor_contract.py` holds dental-face's copy of the anchor rules to the
  other four.
- **Measured on the synthetic head** (the teeth of dental-ct's phantom `right` upper scan shown through the mouth as
  that mesh's vertices moved within its own triangles - so the residual is the planted noise of 0.05 mm alone; test
  data, no accuracy claim): with the teeth - scale 0.99997, residual median 0.034 / p95 0.097 (the scan's
  millimetres; the band of the fit 0.73), every near point used, stability 0.39, the mirrored copy fits worse (cost
  0.050 against 0.147); the planted teeth points land within 0.15 mm of the scan's own, and through dental-ct's
  fusion within 0.5 mm of the CBCT's (a 0.7 mm grid). The wider arch: scale 1.037, residual 0.28 / 0.65, 84 % of the
  near points used, the mirror undetermined. **The scan of another visit that lacks two teeth: scale 1.0005,
  residual 0.040 / 0.114, 97 % used, stability 0.40, the mirrored copy worse - within every test bound** (Д-112).
  Rest and smile to the retractor scan on the forehead: residual about 0.047 / 0.127, stability about 0.04 (a
  forehead lets the surfaces slide), the mirror undetermined, the region as marked 7.8 % of the surface's area; the
  planted points of the upper face land within 2 mm of the CBCT's. On dental-face's own arch, where the face scan
  samples the crowns at its own points: residual about 0.04 / 0.09 without any noise, the scale 0.1 % under 1
  (its README).
- **With the shipped parameters** every check that needs a number is «не оцінено»: no scale is verified by the teeth,
  nothing is geometric, each pair waits for the clinician; after the clinician's answers a face scan is placed at the
  approximate level - shown on request, «наближено — не для вимірів», «масштаб не перевірено». With any parameters
  a face scan is approximate at best (Д-112).
- **Limits of v1**, said where they act: no marker of known size and no scan body (Р-7 names none); no texture, hair,
  glasses, closed eyes or motion assessed (the output lists them); the lower jaw's position in a face scan is not
  read; no landmark, midline or measurement on a face (Д-98); pairs and regions are picked outside the platform and
  come as files; the accuracy of dental-face's fits on people is not validated, and no real face scan was read
  anywhere in this work (brief, rule 9; section 10). After the review, said too: the platform cannot tell whose
  teeth a face scan shows (no tooth-by-tooth comparison: the clinician confirms every face pair); it cannot tell
  whether the marks of a region are that region (it bounds their size, with a parameter that is not set); a
  document's observed values are held to the files only by making the case again from its folder (Д-121); the
  pseudonym of a result is compared with the case's for dental-face alone (the other modules: phase 7, Д-117); a
  mirrored copy that fits better says that one of the two files is a mirror image, not which - the queue offers
  dental-face's own results to set aside (Д-116), and a scan that is itself the mirrored file is told by its own
  checks with the CBCT (phase 2), never by the face scan: until one of them is set aside the face scan stays out.

## 10. After the independent review (2026-12-02)

A separate agent that had not seen the phase built read it at `4a276ef` and returned seventeen findings, each with a
script that reproduces it; the deliberate breakages, run for the first time, caught 116 of 121. Every finding was
confirmed before anything was changed; none was set aside. What each was and where it went:

| Finding | What it was | Decision |
| --- | --- | --- |
| R4-01 (critical once a bound is set) | a face pair read «consistent», geometric and its scale verified from a surface fit alone - the scan of another visit, two teeth missing, fitted within every test bound | Д-112: the platform never calls a face pair consistent; no face scan is geometric in v1; the scale by the teeth needs the clinician's confirmation of the pair (Д-113) |
| R4-02 (major) | a declared calibration gave millimetres whatever the teeth said while the tolerance was unset; any role could declare | Д-113, Д-114 |
| R4-03 (major) | any spheres were taken as «лоб і глабела» - ten times too large, the whole face | Д-115 |
| R4-04 (major, a regression) | one mirrored face scan withheld every output that reads the scans' own links | Д-116 |
| R4-05 (major) | of two results that disagree on a surface's state the first in the list decided | Д-116 |
| R4-06 (major) | dental-face did not register its scans in the ID table (brief 4.4); a result under another pseudonym entered the case | Д-117 (built; the other modules' pseudonyms: phase 7) |
| R4-07 | a cycle's closure read at a frame off the loop; an approximate face edge opened a cycle that lowered a scan's own edge | Д-118 |
| R4-08 | a scan's scale read «mismatch» from a pair that was stopped | Д-113 |
| R4-09 | a result without its surface was placed and merged | Д-119 |
| R4-10 | a failed attempt beside a good registration made the pair wait and asked the clinician | Д-120 |
| R4-11 | two breakages not caught; decisions said to be held by breakages before any was run; a layer's opacity held by words only | the tests added; the sentence corrected; the page's drawn opacity read by the browser test |
| R4-12 | the phantom's face scan held the intraoral scan's own vertices: optimistic residuals, a symmetric arch read «given fits better» | Д-122 |
| R4-13 | a name could be written as the «role» of a declaration | Д-114 |
| R4-14 | an index of twenty-three digits ended in a traceback with the machine's paths | Д-114 |
| R4-15 | a new face surface passed the guard by listing itself | Д-123 |
| R4-16 | a registration file that contradicts itself was taken; what the fit was made with was dropped; a bound above the band could not fail | Д-121 |
| R4-17 (nit) | a registration that did not hold shown as an approximate layer; `face-2090-12` as a study id; a citation's pages not confirmed | Д-120, Д-114, Д-125 |
| noted beside them | the mandible's state of a face study said «не застосовно» against brief 5.3 | Д-124 |
| found by the first run of the fixes' own breakages | two rules no case reaches any more (a face link above its scan's level; a cycle lowering a face registration), and an untested path of the scene and the viewer for a geometric face scan drawn in place; the anchor of a patient whose anchor row is gone held by no test | Д-126; the tests added |
| found by the re-check's own breakages | a declaration one of a surface's two results gives; the basis of a pair that holds only an attempt; an attempt whose mirrored copy fitted; a face test of the cycles that could not show an edge kept (the phantom's upper jaw is never geometric) | the tests added; Д-127 |

The re-check of these fixes by another separate agent, the final runs and the breakages are in
`docs/gates/phase-4.md`.
