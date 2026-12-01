# dental-face

A face scan's geometry, its scale, quality and registration with the teeth. **Research use only — not for clinical
decision-making.** Import name and CLI: `dentalface`. Commit prefix: `face:`.

A leaf of the repository's dependency graph (`docs/architecture.md`): it imports no other module of the repository,
and none imports it. The platform (`packages/dental-case`) reads its files; the design and its reasons are the
platform's `docs/phase4.md` and decisions Д-88…Д-99 (`packages/dental-case/docs/decisions.md`).

## What it does

| Command | What it does |
| --- | --- |
| `dentalface import FILE --state rest\|smile\|retractor --source face_scanner\|phone\|other --case-id ID --study-id KEY [--calibration-declared-by ROLE:ID] --out DIR` | reads an STL, OBJ or PLY by its content and writes `face.ply` (the package's own surface file) and `face_scan.json` (`face_scan.v1`) |
| `dentalface register-teeth DIR --scan MESH (--pairs FILE \| --already-aligned) --out DIR` | joins a retractor scan with the upper jaw's intraoral scan by the teeth both show: `face_registration_teeth.json` (`face_registration.v1`, `face_to_scan`) |
| `dentalface register-states MOVING FIXED --region FILE (--pairs FILE \| --already-aligned) --out DIR` | joins a face scan with one of another state, within the named stable region only: `face_registration_states.json` (`face_to_face`) |
| `dentalface phantom OUT […]` | the synthetic head with what was planted (`made.json`) |
| `dentalface check-config` | the parameters and schemas read and hold |

A refusal ends with status 2 and one line, `refused: <code>` — never a path of the machine or a text of the input.

## Rules it keeps

- **Geometry only.** Nothing but vertices and triangles is read from a scan file: a texture, a material, a colour, a
  normal, a comment, an object name, an STL header reach no output. An output names its input by sha256 and type.
- **One file, one declared state**, without a default. `retractor` is the state with teeth to register by.
- **Ids are pseudonyms.** `--case-id` is the repository's pseudonym (8 capitals or digits, a letter among them);
  `--study-id` and the id of who declares a calibration are lowercase keys that hold no five digits in a row and no
  calendar date (`face-2090-12-01` is refused: the platform would refuse a file that names a date).
- **The scale is never assumed.** `face_scan.json` says `scale.status: unverified` unless the person declares the
  scanner's passport calibration at import. `register-teeth` fits a similarity and reports the factor that takes the
  file's units to the scan's millimetres; whether that confirms millimetres is the platform's decision by its own
  parameter. The package never rescales a surface.
- **Between states, only a region named from a source.** `register-states` uses nothing of the fixed scan outside the
  region the person marks, and refuses a region whose name it does not know with its source. In 0.1.0 the one name is
  `forehead_glabella` (Raffone et al., J Dent 2022;122:104123, doi:10.1016/j.jdent.2022.104123 — that study aligned by
  adhesive references there; the package aligns by the surface of the marked region). The fit between two face scans
  is rigid: a smooth forehead says little about scale.
- **The upper jaw only**: the face is tied to the cranium through the upper teeth.
- **A mirrored copy is fitted too**, and the result says which fits better: `given_fits_better` (no sign of
  mirroring found — never "the side is verified"), `mirrored_copy_fits_better`, `undetermined`.
- **`stability`** of a fit near zero means that the matched region lets the surfaces slide on each other (flat or
  round): a small residual then does not show that the position is right. On the synthetic head the forehead region
  is such a region.
- **Quality**: counted facts with advice — holes, separate parts, edges of more than two triangles, triangles without
  area. Not assessed, and said so in every output: hair and beard, glasses, closed eyes, motion (no method), texture
  seams (no texture is read).
- **No clinical threshold lives here.** `params.yaml` holds the algorithm's numbers, each an engineering choice tried
  on the synthetic head only, none validated on scans of people.
- **Privacy** (the platform's PLT-SEC-03): no network code, no pod script, no scan or image in the package; its tests
  make their surfaces with its own phantom. A face never goes to a pod, a chat or a server.

## Files

- `face_pairs.v1`: pairs of points a person picked on the two surfaces, bound to the two files by their sha256.
- `face_region.v1`: spheres in the fixed surface's own coordinates, with the region's name and the surface's sha256.
- Schemas: `src/dentalface/schemas/`. The transform of a registration: `p_fixed = scale_moving_to_fixed · R ·
  p_moving + t`, `[R|t]` the 4×4 `transform_moving_to_fixed` (rigid, six decimals), the scale a number of its own.

## State (0.1.0.dev0, 01.12.2026)

Built for the platform's phase 4 and tried on the synthetic head only (`dentalface.synthetic`: a parametric surface —
not a person's face — in three states, with an arch of ellipsoid crowns or the teeth of a given scan). No scan of a
person was read, here or anywhere in this work.

Measured on the synthetic head (its own arch, grid step 2 mm; `tests/test_register.py`):

| Case | Result |
| --- | --- |
| retractor scan with the teeth, no noise | the known transform within 0.001 mm at known points of the teeth and of the upper face; the scale within 1e-6 |
| the same with 0.1 mm noise | within 0.1 mm at the teeth, 0.5 mm at the upper face (the lever arm of a small region); the scale within 0.5 % |
| exported at ×1.05, in centimetres, in inches | the factor found within 1e-5 of the planted one |
| a mirrored export | `mirrored_copy_fits_better` |
| a symmetric arch | `undetermined` |
| rest and smile with the retractor scan, within the forehead and glabella, no noise | within 0.05 mm at known points of the upper face; `stability` below 0.1 — a smooth region |

Not built: a marker of known size as a reference of scale; a scan-body technique; the lower jaw; textures; landmarks,
planes and any measurement on a face; a tool to pick the pairs and to mark the region (they come as files).

Tests: `uv run pytest packages/dental-face/tests` (about two minutes).
