# dental-face

A face scan's geometry, its scale, quality and registration with the teeth. **Research use only — not for clinical
decision-making.** Import name and CLI: `dentalface`. Commit prefix: `face:`.

A leaf of the repository's dependency graph (`docs/architecture.md`): it imports no other module of the repository,
and none imports it. The platform (`packages/dental-case`) reads its files; the design and its reasons are the
platform's `docs/phase4.md` and decisions Д-88…Д-99, Д-112… (`packages/dental-case/docs/decisions.md`).

## What it does

| Command | What it does |
| --- | --- |
| `dentalface import FILE --state rest\|smile\|retractor --source face_scanner\|phone\|other --ids IDS.csv --case NAME [--date YYYY-MM-DD] [--private FILE] [--calibration-declared-by clinician:ID --declared-unit mm] --out DIR` | the clinic's path: reads an STL, OBJ or PLY by its content, registers the scan in the clinic's shared ID table (the patient's ID, the tag `face`, `face2` …, the day counted from the patient's anchor) and writes `DIR/<ID>_<tag>/face.ply` (the package's own surface file) and `face_scan.json` (`face_scan.v1`), with `DIR/manifest_face.csv`. `--private`: this tool's own table of what it imported (default `faces_private.csv` next to the ID table) |
| `dentalface import FILE --state … --source … --synthetic --case-id ID --study-id KEY [--days-from-anchor N] --out DIR` | the synthetic path, for the phantom's files only: ids by hand, no table; the same two files in `DIR` itself, marked `synthetic: true` |
| `dentalface register-teeth DIR --scan MESH (--pairs FILE \| --already-aligned) --out DIR` | joins a retractor scan with the upper jaw's intraoral scan by the teeth both show: `face_registration_teeth.json` (`face_registration.v1`, `face_to_scan`) |
| `dentalface register-states MOVING FIXED --region FILE (--pairs FILE \| --already-aligned) --out DIR` | joins a face scan with one of another state, within the named stable region only: `face_registration_states.json` (`face_to_face`) |
| `dentalface phantom OUT […]` | the synthetic head with what was planted (`made.json`) |
| `dentalface check-config` | the parameters and schemas read and hold |

A refusal ends with status 2 and one line, `refused: <code>` — never a path of the machine or a text of the input;
a refusal over the ID table adds one line of the package's own words on what to do with the table. Anything the
package did not foresee ends with status 1 and `failed: internal_error`, never a traceback. A warning of a library is
no line of the screen either (it carries the path of its source): a numeric one the code did not provide for ends
the command as such an unforeseen error, with nothing written; numbers too large to be squared are refused where
they are read (`not_finite`, `pairs_file`).

## Rules it keeps

- **Geometry only.** Nothing but vertices and triangles is read from a scan file: a texture, a material, a colour, a
  normal, a comment, an object name, an STL header reach no output. An output names its input by sha256 and type.
- **One file, one declared state**, without a default. `retractor` is the state with teeth to register by.
- **A scan of a patient is registered** (`deid.py`; the platform's brief 4.4): its import takes the patient's ID
  from the clinic's shared ID table by the case's name - or issues one, and says so (`new_id`: a mistyped name would
  get one too) - writes one row per scan, and counts the day the person gives from the patient's anchor date
  (`days_from_anchor`; a mesh holds no date). The rules of the table - one anchor per patient, set once, the lock,
  an anchor another tool set meanwhile - are this package's own copy, held to the other modules' by the repository
  test `tests/test_anchor_contract.py`. The case's name, the day and the path of the export stay in the two tables
  (`ids.csv`, `faces_private.csv`), outside the folder of imported scans. **A face is not de-identified by this and
  cannot be**: what the import writes stays on the clinic computer like the tables - the folder is no share folder.
  An id typed by hand is the synthetic path's alone: without `--synthetic` the import asks for the table.
- **A table is read as it is written, or the import stops** (nothing written, the package's own words on what to
  do): a first line that is not the header - saved by a spreadsheet with «;», or another file altogether
  (`table_header`: no row could be read, and the case would get a second ID); text that is not UTF-8
  (`table_encoding`). A row is appended on a line of its own even when the table's last line was left without its
  end.
- **One scan is one patient's, imported once.** A scan the tables already hold - the file by its sha256 in the
  private table, its surface by the sha256 of its face row in the ID table (so the private table may be lost) - is
  never imported again, and a second run changes nothing. It answers `already_imported` only when that import is
  this case's, the folder given holds it, and what is said now is what was said then (the day, the state, the
  source, the calibration declaration). Otherwise it stops and says what does not agree: `scan_of_another_case`
  (the same scan under another case's ID: a mistyped name, a wrong file, or the earlier import was the mistake -
  the tool does not guess which), `tables_disagree` (the two tables do not hold one and the same import of it),
  `scan_not_in_folder`, `imported_differently`. **A second run is no correction**: a wrongly said day or state is
  put right by hand (the scan's folder and its rows taken away, then imported again) - the tool has no command for
  it in 0.1.0.
- **A run that is refused or fails leaves nothing**: the scan is written first, into a folder that was not there
  (`folder_exists` if it is: the tables are behind the folder), and only then the table; a scan that could not be
  written (`not_written`) or registered is taken away again, and so is a folder the run made for a first table. A
  folder of imported scans that is a file is refused before the table is touched (`out_not_a_folder`).
- **Ids are pseudonyms.** The patient's ID is the repository's pseudonym (8 capitals or digits, a letter among
  them); a study id and the id of who declares a calibration are lowercase keys with at most one number of at most
  three digits - no date however it is written (`face-2090-12`, `visit-90-12-01`), no card number.
- **The scale is never assumed.** `face_scan.json` says `scale.status: unverified` unless a clinician declares at
  import the scanner's passport calibration **and** the unit of the file it exports (`--calibration-declared-by
  clinician:ID --declared-unit mm`; the clinician alone, millimetres alone in 0.1.0 - a closed list, so that the
  "role" of a declaration is never a free word). The package does not check a declaration. `register-teeth` fits a
  similarity and reports the factor that takes the file's units to the scan's millimetres; whether that confirms
  millimetres, and what a declaration is worth beside it, is the platform's decision. The package never rescales a
  surface.
- **Between states, only a region named from a source.** `register-states` uses nothing of the fixed scan outside the
  region the person marks, and refuses a region whose name it does not know with its source. In 0.1.0 the one name is
  `forehead_glabella` (Raffone et al., J Dent 2022;122:104123, doi:10.1016/j.jdent.2022.104123 — that study aligned by
  adhesive references there; the package aligns by the surface of the marked region). The fit between two face scans
  is rigid: a smooth forehead says little about scale. **The package cannot tell whether the marks are that
  region**: any spheres are taken as what they are named, and spheres ten times too large cover the whole face and
  register all the same. So the result says how large the marked region is - its triangles beside the whole
  surface's (`region.surface_triangles`) and its share of the surface's area (`region.area_share`); what share is
  still a forehead is the platform's parameter.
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

## State (0.1.0.dev1, 02.12.2026)

Built for the platform's phase 4 and tried on the synthetic head only (`dentalface.synthetic`: a parametric surface —
not a person's face — in three states, with an arch of ellipsoid crowns or the teeth of a given scan). No scan of a
person was read, here or anywhere in this work. 0.1.0.dev1 (after the independent review of the platform's phase 4):
the registered import, the declaration's rules, the region's size, the phantom's own sampling of the teeth; the two
result formats gained fields (`days_from_anchor`, `scale.unit`, `region.surface_triangles`, `region.area_share`) —
no file of 0.1.0.dev0 existed outside tests. After the re-check of that review's fixes (02.12.2026): the rules of a
scan the tables already hold, of a table that cannot be read as written, of a run that leaves nothing, and of
warnings (the platform's decisions Д-128, Д-129).

**How the phantom's face scan holds the teeth.** Never as the intraoral scan's own vertices: two scanners do not
sample a crown at the same points. Of the package's own arch the face scan holds a second, coarser tessellation of
the same crowns (the two differ by the chord of each facet); of a given mesh, its vertices moved within its own
triangles — a mesh has no ideal surface to sample again, so such teeth lie exactly on the scan and their residual is
the planted noise alone. (With the scan's own vertices in the face scan the right arch fitted to zero, any other
looked far worse than it would, and a symmetric arch read «given fits better».)

Measured on the synthetic head (grid step 2 mm; `tests/test_register.py`; test data, no accuracy claim):

| Case | Result |
| --- | --- |
| retractor scan with the teeth, the package's own arch, no noise | residual median about 0.04, p95 below 0.12 (the facets' chords); the scale within 0.3 % of 1; the planted points within 0.1 mm at the teeth, 0.5 mm at the upper face |
| the same with 0.1 mm noise | within 0.1 mm at the teeth, 0.5 mm at the upper face (the lever arm of a small region); the scale within 0.5 % |
| teeth that lie exactly on the scan (a given mesh), no noise | the known transform within 0.001 mm at known points; the scale within 1e-6 — what an exact fit must find |
| exported at ×1.05, in centimetres, in inches | the factor found within 1e-5 of the planted one on exact teeth, within 0.3 % on the sampled arch |
| a mirrored export | `mirrored_copy_fits_better` |
| a symmetric arch, at noise 0, 0.01, 0.05 and 0.3 mm | `undetermined` at each |
| the arch as given (a tooth missing, a canine turned) | `given_fits_better` at noise up to 0.1 mm; `undetermined` at 0.3 mm — the two costs are then too close to say |
| another arch of the same form, its crowns a few per cent other | it registers; its residual is only two to four times the right arch's, its scale within 1 % — **a surface fit alone does not tell a similar arch from the right one** |
| rest and smile with the retractor scan, within the forehead and glabella, no noise | within 0.05 mm at known points of the upper face; `stability` below 0.1 — a smooth region; the region as marked covers about 8 % of the surface's area |

Not built: a marker of known size as a reference of scale; a scan-body technique; the lower jaw; textures; landmarks,
planes and any measurement on a face; a tool to pick the pairs and to mark the region (they come as files); a
comparison of the teeth a face scan shows with the scan's, tooth by tooth.

Tests: `uv run pytest packages/dental-face/tests` (about three minutes on two cores, 02.12.2026).
