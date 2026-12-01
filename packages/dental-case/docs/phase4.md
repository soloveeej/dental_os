# Phase 4 — the face scan

Design and order of work, written before any code of the phase (2026-12-01); the choices are decisions Д-88…Д-99
(`decisions.md`), taken under the user's standing instruction of 2026-11-30, repeated on 2026-12-01. **As built**:
section 9 says what the code settled beyond this design (decisions Д-100…Д-111); a paragraph the build changed is
corrected in place and says so.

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
| `dentalface import FILE --state rest\|smile\|retractor --source face_scanner\|phone\|other --case-id ID --study-id KEY [--calibration-declared-by ROLE:ID] --out DIR` | reads STL, OBJ or PLY by content, refuses what is not finite or too large, writes the surface as its own PLY (binary little-endian, doubles, no comment) and its checks | `face.ply`, `face_scan.json` (`face_scan.v1`) |
| `dentalface register-teeth DIR --scan MESH --pairs FILE \| --already-aligned --out DIR` | joins a retractor scan with the upper jaw's intraoral scan by the teeth both show | `face_registration_teeth.json` (`face_registration.v1`, `face_to_scan`; as built, Д-105) |
| `dentalface register-states MOVING_DIR FIXED_DIR --region FILE --pairs FILE \| --already-aligned --out DIR` | joins a scan of one state with a scan of another, within the named stable region only | `face_registration_states.json` (`face_to_face`) |
| `dentalface phantom OUT [--teeth MESH --anterior x y z --up x y z] [--scale K] [--mirrored] [--holes N] [--noise S] [--seed N]` | a synthetic head - a parametric surface, not a person's face - in the three states, with an arch of its own or the teeth of a given mesh, and what was planted (`made.json`) | meshes, pairs, region, ground truth |
| `dentalface check-config` | the package's parameters and schemas read and hold | — |

- **The state** is declared at import, without a default (PLT-FACE-02): one file, one state. `retractor` is the one
  state with teeth to register by.
- **The scale** (PLT-FACE-01; Д-90). The file's unit is not assumed: `face_scan.json` says `scale.status:
  unverified` unless the person declares the scanner's passport calibration at import (`declared_calibration`, with
  who declared it). The other reference of v1 is the teeth: `register-teeth` fits a similarity and reports the factor
  that takes the file's units to the scan's millimetres - the platform, with its tolerance [PARAM], says whether that
  confirms millimetres. A marker of known size is not built: the clinic has named none (Р-7).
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
  mostly `undetermined`, and the platform then asks the clinician).
- **Quality** (Д-93). Computed, each a fact without a threshold: holes (boundary loops beside each part's rim),
  separate parts, edges of more than two triangles, triangles without area - each with advice what to rescan. Not
  assessed in v1, and said so in the output: hair and beard, glasses, closed eyes, motion (no method), texture seams
  (the texture is not read).
- **The upper jaw only.** The face is tied to the cranium's body through the upper teeth (brief 5.3: two bodies). A
  registration with the lower jaw - the mandible's position in that scan - is not built.
- **Privacy** (PLT-SEC-03; Д-97). The package has no network code and no pod script (a test reads its imports); its
  tests make their surfaces with its own phantom; its outputs name no file of the machine and no original name.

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
- a result names the surface it was made of by sha256; the builder ties them by that hash, never by a name. A
  surface whose result is not in the case yet waits as a question (`face_result_missing`) and is taken by the intake
  that brings its result; the surface of a study is shown only with exactly the counts its result names, read whole
  (a number that is not finite, a face that is no triangle, an index that is no vertex: `content`).

## 3. The case document 0.7.0 (Д-95)

- result kinds `face_scan` and `face_registration`; a study's `face_scan_state` is the accepted face scan result's own
  (two surfaces in one study: `unknown`, the frame ambiguous);
- frames `face:<study>` (kind `face_scan`, convention `face_as_exported`); its units are millimetres only where the
  scale is verified - the frame says `scale: verified | unverified | mismatch`;
- `face_registrations`: what dental-face wrote (observed), then the platform's checks, identity, side, marks and level
  (derived, and derived again by the parser);
- `transforms`: a face edge beside dental-ct's, with its `scale` as a number of its own and `method`
  `dental-face_teeth` or `dental-face_region`;
- `links`: one per face study;
- `views`: the face surface (role `surface`, structure `face`), tied to its result.

## 4. Checks, identity, side, level (Д-96)

A registration with the teeth (`face_to_scan`), in order:

| Check | Passed when | Otherwise |
| --- | --- | --- |
| `face_inputs` | the surface it names is the study's accepted face scan, the scan mesh it names is the one the visit's upper-jaw dental-seg document was made of | failed |
| `face_state` | the face scan's state is `retractor` | failed |
| `face_scale` | the factor is within `face_scale_tolerance` of 1 | failed (`scale_mismatch`); the parameter unset - not assessed |
| `face_mirror` | `given_fits_better` | `mirrored_copy_fits_better` - failed with `laterality_conflict`; `undetermined` - failed with `mirror_not_excluded` |
| `face_fit` | the fit converged; the residual's median and p95 within `face_teeth_fit_median_mm`, `face_teeth_fit_p95_mm`; the share of the near points it used and its stability at least `face_fit_min_used_fraction`, `face_fit_min_stability` (as built, Д-107) | failed; any of the four unset, or the scan's units not millimetres - not assessed |
| `face_identity` | the inputs, the state, the scale and the fit all passed | a residual or a used share beyond its bound - failed (`pair_inconsistent`); anything else - not assessed |
| `time` | both studies dated, the gap within `face_scan_max_gap_days` | failed; undated, a date withheld or unset - not assessed |

Between states (`face_to_face`): `face_inputs` (both surfaces are their studies' accepted scans), `face_region` (the
region is named, with its source), `face_scale` (both scans' own scales verified: the fit is rigid, dental-face
estimates no scale between two face scans - Д-108), `face_mirror`, `face_fit` (`face_states_fit_*` and the two floors;
read only where the fixed scan's units are millimetres), `time` (`face_states_max_gap_days`), and `face_identity` -
never assessed by the platform: it draws no conclusion on who a person is from the shape of a face (brief 10: «облич …
для ідентифікації не використовуємо»); the clinician confirms. Such an edge is therefore never geometric (Д-100).

- Every parameter is `pending` without a value (no source: brief, rule 4): with the shipped parameters each of these
  checks is «не оцінено», no face scan's scale is verified by teeth, and nothing is geometric. The tests set theirs.
- The side of a pair: `agrees` only when the mirror check passed (no sign of mirroring found - never a verified
  side); `laterality_conflict` on a mirrored copy that fits better, which is also a contradiction of the two studies
  (it withholds their link; the clinician decides which file is not used); else `laterality_not_cross_checked`, with
  the mark `mirror_not_excluded`. The scan's own side is weighed on the link: a face link's side and identity are the
  worst of its path, the scan's jaw included (as built, Д-107).
- The level of the edge: `geometric` when every check passed, else `approximate`. The link of a face study: its path
  to the patient frame through the upper scan (and, for another state, through the retractor scan first), at the
  worst level of the path; stopped - semantic, no path - when a pair of the path is inconsistent, its sides conflict,
  it waits for the clinician (the identity not assessed, the side not cross-checked) or the scan's own link is
  stopped. The clinician's decisions `pair_identity` and `pair_side` are taken for a face pair as for a scan's (the
  review layer's subject names the two studies); a confirmation never makes a link geometric.
- A cycle through a face frame is composed with each edge's scale and measured at the points of the first frame of
  the loop that holds any - a scan's or the CBCT's, in millimetres (`measured_at=`); a loop of face scans alone has
  no point of the data's own: not assessed, and its edges are not geometric (as built, Д-109: the design left every
  such cycle not assessed).
- The scale of a face study (Д-108): `mismatch` when any registration of it with the teeth contradicts millimetres,
  `verified` by a declared calibration or by the teeth, else `unverified`; the frame's units are millimetres only
  where it is verified.

## 5. The capability rows, the queue, the screens

- «Обличчя в 3D» is available when the case holds an accepted face scan; «Обличчя, зведене із зубами» when a
  registration with the teeth is in the case and its pair is not stopped - with the notice «наближено — не для
  вимірів» unless geometric, and «масштаб не перевірено» while the scale is.
- The queue: a retractor scan beside upper-jaw scans with no registration (`dentalface register-teeth`), a scan of
  another state tied to no face scan (`dentalface register-states`), a cause of an inconsistent pair, and a pair's
  identity and side - asked only where the answer places a scan (as built, Д-106). A surface without its result is
  an intake question, not a queue item. A face study is asked only for its day (Д-101).
- The page and the viewer show the face study with its state, its scale, its quality facts and advice, the list of
  what the module does not assess, the registration's values and the platform's checks.
- **In the 3D scene** (Д-99; brief 5.3). The scene of phase 3 draws the reference set alone. This phase adds the
  approximate layer as the brief describes it: a face scan whose link is approximate is drawn only when the clinician
  turns it on, semi-transparent, with «наближено — не для вимірів» on the screen while it is on, and the section is
  switched off while any is on; nothing of it is kept between sessions, and every new drawing starts with it off. A
  dataset whose link is semantic is never drawn in the scene. A face scan can also be looked at alone, in its own
  frame, with «власна система скану — не суміщено» - no side marked, no section. With either, «масштаб не перевірено»
  (or «масштаб не збігається із зубами») stands on the screen while it is so. As built: a scan's jaw with an
  approximate link stays listed, not drawn (Д-103); a face is shown to the clinician and the assistant only (Д-102).

## 6. Synthetic cases for the gate

Made by the modules themselves (`scripts/make_phantom_scans.py`, `dentalface phantom`): the head holds the visible
teeth of dental-ct's phantom scan under a known similarity.

| Planted | Caught as |
| --- | --- |
| the right head, registered | the transform within the test's bound of the known one at known points; the scale factor within the test's tolerance |
| a head exported at another scale (×1.05; in centimetres) | `face_scale` failed (`scale_mismatch`), the scale `mismatch`, no geometric link, no millimetres |
| no reference of scale at all | `scale_unverified`: display only |
| a mirrored head | `face_mirror` failed with `laterality_conflict`, the link stopped |
| the teeth of another anatomy - a scan of another arch form, 1.10 times wider (Д-111) | `face_fit` and `face_scale` failed with the test bounds, `pair_inconsistent`, the head's scale `mismatch`; with the shipped ones the pair waits for the clinician |
| a smile registered on the whole surface (a breakage) | differs from the known transform; on the named region it does not |
| a state without teeth given to `register-teeth`; a region without a name | refused |
| a raw OBJ answered as a face scan | stays a question (`face_scan_not_imported`) |

## 7. Not in phase 4

- Landmarks, the facial midline, planes and any measurement on a face scan (Д-98): their definitions need sources and
  the user's approval; the photo module's adopted ones are the reference when phase 6 needs them.
- A marker of known size; a scan-body technique; the lower jaw in the face scan; the skin of a CBCT (dental-ct writes
  none); textures; a tool to pick the pairs and the region (they come as files: `face_pairs.v1`).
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

## 9. As built (2026-12-01)

What the code settled beyond the design is in decisions Д-100…Д-111; the paragraphs above are corrected where it
changed them. In short:

- **dental-face** 0.1.0.dev0: 97 tests of its own. Its registrations start from picked pairs or from files already
  aligned; the mirrored copy is fitted from the pose reflected across each principal axis of the matched region; a
  fit reports `used_fraction` (the points within the final band among those within the start band) and `stability`
  (near zero where the region lets the surfaces slide). Its ids hold no date (Д-110).
- **The platform**, case document 0.7.0: `faces.py` (observed: registrations and their edges; derived: checks,
  identity, side, marks, level, scales, links, contradictions), the adapter, the intake's face surface, the builder's
  state and views, the review layer's face pairs, the queue, the capability rows `face_3d` and `face_with_teeth`,
  nine pending parameters (none set), the scene's `placed` and `alone`, the server's `view_face`, the page.
- **The viewer**: the approximate layers (off until turned on; semi-transparent; the caption; the section off), a
  scan alone, the face study's state and scale among the results, a face pair's evidence with both surfaces to look
  at; it reads exactly dental-face's surface file and no other format.
- **The repository**: the guard refuses a face surface that is not the synthetic head's; `tests/test_face_surfaces.py`
  makes the head again and compares; `tests/test_case_contracts.py` holds the copies of dental-face's schemas, the
  header in its four places and the commands the queue names.
- **Measured on the synthetic head** (the teeth of dental-ct's phantom `right` upper scan, surface noise 0.05 mm; test
  data, no accuracy claim): with the teeth - scale 0.99986, residual median 0.035 / p95 0.096 (the scan's
  millimetres), every near point used, stability 0.38, the mirrored copy fits worse; the planted teeth points land
  within 0.15 mm of the scan's own, and through dental-ct's fusion within 0.5 mm of the CBCT's (a 0.7 mm grid). The
  wider arch: scale 1.025, residual 0.27 / 0.69, 83 % of the near points used, the mirror undetermined. Rest and smile
  to the retractor scan on the forehead: residual about 0.046 / 0.125, stability about 0.04 (a forehead lets the
  surfaces slide), the mirror undetermined; the planted points of the upper face land within 2 mm of the CBCT's.
- **With the shipped parameters** every check that needs a number is «не оцінено»: no scale is verified by the teeth,
  nothing is geometric, each pair waits for the clinician; after the clinician's answers a face scan is placed at the
  approximate level - shown on request, «наближено — не для вимірів», «масштаб не перевірено».
- **Limits of v1**, said where they act: no marker of known size and no scan body (Р-7 names none); no texture, hair,
  glasses, closed eyes or motion assessed (the output lists them); the lower jaw's position in a face scan is not
  read; no landmark, midline or measurement on a face (Д-98); pairs and regions are picked outside the platform and
  come as files; the accuracy of dental-face's fits on people is not validated, and no real face scan was read
  anywhere in this work (brief, rule 9; section 10).
