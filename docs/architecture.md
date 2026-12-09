# dental_os — architecture of the monorepo

Personal, non-commercial repository of the Dental diagnostic and treatment planning OS: the analysis
modules (block 1–2 of the planning pipeline) and, later, the planner itself (blocks 3–6). One
repository so that the shared conventions (FDI codes, canonical frames, case IDs, JSON contracts)
are changed in one place together with every consumer.

## Packages

| Package (dir) | Import / CLI | Role | Origin |
| --- | --- | --- | --- |
| `packages/dental-seg` | `alignerseg`, `dentalseg` / `alignerseg`, `dentalseg` | Intraoral/lab scan segmentation, FDI numbering, anatomical annotation (JSON 1.x and 2.0-draft) | `dental-seg-phase1.zip` (5.11.2026, original commit 8051ae0: Phase 1 closed, Phase 2 started), full git history; its first commit is the `aligner-seg` archive of 31.10.2026 |
| `packages/dental-ct` | `dentalct` / `dentalct` | CBCT anonymisation, nnU-Net training (ToothFairy3), analysis, IOS–CBCT fusion, Ukrainian HTML report | `dental-ct-runpod.zip` (31.10.2026), snapshot (no history existed) |
| `packages/dental-ceph` | `dentalceph` / `dentalceph` | Lateral cephalogram analysis: landmarks → YAML analyses → norms → uncertainty → JSON for the report and the 3D planner | `dental-ceph-stage1-v0.10.0.zip` (5.11.2026), snapshot (no history existed); state in its `README.md` |
| `packages/dental-tmj-mri` | `tmjmri` / `tmjmri` | TMJ MRI decision support (research use only) | `dental-tmj-mri-stage1.zip` (5.11.2026), full git history (10 commits); state in `docs/plan.md` and `docs/gates/` |
| `packages/dental-core` | — | **Planned.** Only what two packages already share: FDI/label codes, canonical arch frame, JSON schemas + reference parser, case-ID rules. Grows by extraction, never by design; no torch | — |
| `packages/dental-plan` | — | **Planned.** Blocks 3–6: target setup, staging, biomechanical validation, export/QA; no torch | — |
| `packages/dental-photo` | `photoanalysis` / `photoanalysis` | Intraoral/extraoral photo analysis, MVP stage 1 (project name `photo-analysis`; state in its `README.md`, section «Стан»; the specification is a Claude Doc with a snapshot in `docs/spec/`; the project note `claude/photo-analysis.md` points to both) | `photo-analysis-mvp-v0.1.0.zip` (30.10.2026), snapshot (no history existed), imported 17.11.2026; outside the uv workspace (Environments) |
| `packages/dental-case` | `dentalcase` / — | Digital patient platform (working name «Цифровий пацієнт»), research use only: one case document over the outputs of the modules — intake, read-only adapters, coordinate frames and transforms, identity / side / time checks, contradictions, validation state, orchestrator, review queue, API. Reads module outputs as files, imports no module code. State in `packages/dental-case/docs/STATUS.md` | new, 25.11.2026 (the user's decision of that day, step 0b of the platform brief) |
| `packages/dental-face` | `dentalface` / `dentalface` | 3D face scan (platform phase 4, research use only): geometry-only import of an STL, OBJ or PLY with a declared state - registered in the clinic's shared ID table (`dentalface import --ids`), the scale never assumed (a calibration is a clinician's declaration, with the file's unit), counted quality facts, registration with the upper jaw's scan by the teeth and between states within a region named from a source, whose size it reports; a synthetic head for the tests. Local only (dental-ct R-FUS-07, R-ANON-02): no network code, no pod script, no scan in git. State in its `README.md` | new, 01.12.2026 |
| `apps/patient-viewer` | — / — | The viewer of a case (platform phase 3, research use only): a static page and a bundled three.js (MIT) that `dentalcase serve` serves on 127.0.0.1 - the 3D scene of the reference CBCT, the modules' caveats, the confirmation queue, the clinician's decisions; later the lenses and the target state. Reads only what the server gives (the case document, its files by sha256); computes no measurement. `apps/patient-viewer/README.md` | new, 01.12.2026 |
| `apps/` (rest) | — | **Planned.** Web tools: the labeler (today `packages/dental-seg/tools/labeler.html`), the planner UI | — |

Import names and CLI names are kept exactly as the modules were written: renaming them would break
tests, pod scripts and documentation for no gain. Each package keeps its own `README.md`, `docs/`,
`tests/`, `configs/`, `scripts/` and, where it exists, `CLAUDE.md` + `docs/STATUS.md`. Pod scripts
(`scripts/runpod_*.sh`) assume the package directory is the root: pack and run them from
`packages/<name>`, not from the repository root.

Commit prefixes of the platform (approved by the user on 25.11.2026, next to those of root `CLAUDE.md`, rule 8):
`case:` for `packages/dental-case`, `face:` for `packages/dental-face`, `viewer:` for `apps/patient-viewer`.

## Dependency direction

Packages may depend on each other only in this direction (no edge may ever point backwards):

```
dental-core ─▶ dental-seg ─▶ dental-ct ─▶ dental-case ─▶ dental-plan ─▶ apps/patient-viewer
                   │                         ▲    │                          ▲
                   ├──▶ dental-photo ────────┤    └──────────────────────────┘
dental-ceph ─────────────────────────────────┤
dental-tmj-mri ──────────────────────────────┤
dental-face ─────────────────────────────────┘
```

Today the packages communicate through files only (no Python imports between them); the graph is the
rule for the day an import appears. It will then be enforced with `import-linter` contracts in CI.
Reason for the leaves: `dental-ceph` and `dental-tmj-mri` are built with any datasets and tools,
non-commercial ones included; nothing of theirs may flow into `dental-seg`/`dental-ct` code or weights.

The platform (added 25.11.2026): `dental-case` stands above `dental-plan` — it reads the modules' outputs and
gives the planner its input; the patient viewer stands below it — it shows the case and the planner's outputs.
`dentalcase serve` serves the viewer's page from the folder it is given at start (`--viewer`): no code or path of
the viewer is in `dental-case`, whose tests serve a stand-in page; the viewer's tests use `dentalcase`.
No package is on both sides of `dental-plan`. `dental-face` is a leaf like `dental-ceph` and `dental-tmj-mri`: the
face is kept in its own package so that a build profile can leave it out. The modules know nothing of the
platform; `dental-case` uses a module's schema only through a copy that a repository test compares with the
module's original.

## Contracts between packages

- **Scan segmentation output** — one JSON per scan (`labels`, `instances`, `face_labels`,
  `meta.status`, `meta.prosthesis_code`), schema 1.x from `alignerseg`, 2.0-draft in
  `packages/dental-seg/src/dentalseg/schemas/` with a v1 export. Label codes:
  `packages/dental-seg/src/dentalseg/schemas/label_codes.csv`; conventions:
  `packages/dental-seg/docs/conventions.md` (canonical frame +z occlusal, +y anterior; the
  side-to-quadrant table is VERIFIED there since CONV-02 passed, decision G-26).
- **Fusion** — there is no `dentalct fusion` command: the fusion is the `--scan` option of
  `dentalct analyze` and `dentalct run` (a correction of 25.11.2026; this line named a command that does
  not exist). It consumes scan crowns, `crowns/<name>_<FDI>.stl` in mm in the scan's own frame, as
  `alignerseg predict` and `dentalseg predict --crowns` write them (CONV-10: the same fusion result from
  both on the dental-ct phantom pair, `tests/test_seg_ct_fusion.py`), and the dental-seg document next to them:
  a scan the document marks `deferred`, one not in millimetres or a document not shaped as dental-seg writes it is
  refused; `auto` / `draft`, an unknown status, an uncertain orientation or no document are said in the report and
  in `fusion.json`; only dental-seg's own codes reach the outputs, and a scan is named by its place on the command
  line, never by its file name. A mirrored copy of each jaw's scan is registered too and both are measured without
  their numbers: the copy fitting better than the crowns' own fit flags the jaw `possibly_mirrored`, a difference
  within it leaves it `undetermined` (`handedness_undetermined`); either limits the jaw's teeth for the planner.
  The CBCT tooth numbers change only by the changes a doctor confirms (`--confirm-renumbering … --by`, R-FUS-01),
  never one that merges two teeth. It writes, under `fusion/`, `<case>_fusion.json` (`ct_fusion.v0.2`; the scan
  inputs with the sha256 of their files and documents, the scan's numbering proposal), roots, apices and centres
  of resistance in the scan frame (`<stem>_planner_scan_frame.json`, `planner_scan_frame.v1`; files written before
  25.11.2026 carry `planner_export.v1`) and per-tooth STL for the planner. It runs only with a confirmed
  orientation and outside rule 3.6 (R-FUS-06). The current dental-ct outputs (`ct_analysis.v0.2`,
  `ct_segmentation.v0.2`, `ct_fusion.v0.2`, `planner_export.v1`, `planner_scan_frame.v1`) have no schema yet; the
  schemas in `packages/dental-ct/src/dentalct/schemas/` (`ct_result.v3`, `planner_export.v2`, `run_manifest.v1`)
  are not written by the code yet (dental-ct audit of 17.11.2026, P1-01 … P1-03, P2-12).
- **dental-ct outputs for the planner** — `<ID>_planner.json` (`planner_export.v1`, CBCT, LPS mm) and the
  scan-frame file above. Every dental-ct JSON carries `validation` (`state: not_validated`,
  `for_clinical_decisions: false`, `validated_on_sirona: false`, `uncertainty_intervals: false`,
  `volume_review_recorded: false`); both planner files are written only with exactly that block, and they and
  `fusion.json` carry a `qa` block (audit P1-07). No surface of a canal is exported, neither as a file nor inside a
  bone's surface (R-SEG-13, audit P1-08). `<ID>_ct.json` (`ct_result.v3`) is specified, not written.
- **Label codes above 90** — module-specific, never mixed: dental-seg (`label_codes.csv`) 99 object, 100 base,
  101 palate, 102 soft tissue, 103 artifact, 104 torus or exostosis, 2xx supernumerary teeth; dental-ct
  (`dentalct/labels.py`) 90 and 91 teeth without numbers (upper, lower), 92 a canal without its side, 101
  nasopalatine canal, 102 mental foramen, 103 and 104 incisive canals, 105 lingual canal, 100 + FDI a tooth's pulp.
  Neither of the two reads the other's codes above 90; a shared table with a namespace is for `dental-core` (dental-ct audit
  P2-06).
- **Case IDs** — one pseudonymous table shared by all modules (`ids.csv`: `anon_id, jaw, case,
  source, sha256, anonymized_at, anchor_date`; one row per anonymised file, `jaw` = its tag: `upper`,
  `lower2`, `cbct`, `ceph2`, `photo2`, `face2` …). The private tables (`scans_private.csv`, `cbct_private.csv`,
  `ceph_private.csv`, `photos_private.csv`, `faces_private.csv`, any `*mapping*.csv`) never leave the clinic Mac
  and are blocked from the repository by `.gitignore` and `scripts/guard_private_files.py`.
- **Anchor date** (R-ANON-07, the user's decision of 08.11.2026) — every module counts a study's days
  from one date per patient, so that the interval between a scan, a CBCT and a cephalogram is right
  whichever module wrote them and in whatever order the archives arrive:
  - the anchor is one row of `ids.csv` per patient: `jaw = anchor`, the date in `anchor_date`
    (ISO `YYYY-MM-DD`), `anonymized_at` when it was set, `source` which tool set it; `case` and
    `sha256` empty; `anchor_date` is empty on every other row;
  - it is set once, by the first tool that needs the days of a patient who has none and knows a
    dated study of that patient: the earliest study date that tool knows (for a new patient, the
    date of its first registered dated study). It is appended before any file that counts from it
    and never edited or moved;
  - `days_from_anchor` = study date − anchor in whole days: negative for an older study found later,
    empty without a date. Outputs: `manifest.csv` (scans), `manifest_cbct.csv` and the volume
    sidecar `ct_volume.v3` (CBCT), `manifest_ceph.csv` (cephalograms), `manifest_photo.csv` (photos),
    `manifest_face.csv` and each `face_scan.json` (face scans). The anchor date itself stays in `ids.csv`, in the
    clinic;
  - an anchor row without a readable date or ID, two different anchors of one patient, or an anchor
    date on a file row stop every module before it writes anything;
  - one run at a time writes `ids.csv`: every tool holds `ids.csv.lock` next to the table for its
    whole run (a second run stops; a run killed with `kill -9` leaves the lock, to be deleted by
    hand). The lock holds the tool, its process and a token of the run: a run removes only its own
    lock, and a lock whose content cannot be written is removed at once. The checks that refuse a
    run (locations, folders, the tables, a device profile) come before the lock, so a refused run
    creates nothing;
  - just before appending an anchor a tool reads the table again and takes an anchor another tool
    set meanwhile; it never appends a second anchor row for a patient, and after appending it reads
    the table again and stops the whole run if the table holds another anchor (the table keeps one);
  - `ids.csv` may be a symbolic link: a tool rewrites the table it points to (the link stays) and
    keeps the lock next to that table; a table saved by Excel ("CSV UTF-8", with a BOM) is read
    alike by every tool;
  - the earlier day fields (`days_from_first_scan`, `days_from_first_cbct` / `ct_volume.v1`,
    `days_from_first_ceph`) never mix with the new ones: manifests are rewritten whole by their
    tool's next run; `ct_volume.v1` sidecars (and `ct_volume.v2`, whose age statuses followed the
    rules before the decisions of 08.11.2026 evening) are refused by every reader until `dentalct
    migrate` rewrites them in the clinic; a table without the `anchor_date` column gets it once;
  - each package keeps its own copy of these rules (files only, no imports); the repository test
    `tests/test_anchor_contract.py` holds the five copies to the same results and checks the intervals of
    one patient whose studies the five modules registered separately (dental-photo's standalone
    `photoanalysis/deid.py` is loaded by its path: the package is outside the workspace).
  - `dental-photo` joined on 25.11.2026 (photo audit P2-01): `photoanalysis import` de-identifies the clinic's
    photos into the share folder (`<ID>_photo.jpg`, `photo2` …; JPEG data kept bit for bit, metadata replaced by
    the orientation and technical tags) with `manifest_photo.csv`, and its result counts `days_from_anchor`
    (schema 1.2.0). `dental-tmj-mri` does not use `ids.csv` or the anchor yet (tmj audit P2-06): until it does,
    the platform gives its studies no date (`null` with a reason).
  - `dental-face` joined on 02.12.2026 (the platform's brief 4.4; the review of platform phase 4, R4-06):
    `dentalface import --ids IDS --case NAME [--date DAY]` takes the patient's ID by the case's name (or issues
    one), gives the scan a tag (`face`, `face2` …), counts the day the person gives - a mesh holds no date - from
    the patient's anchor, and writes `<ID>_<tag>/face_scan.json` and `face.ply` with `manifest_face.csv`; only the
    days are written beside the scan. A face is never de-identified: unlike the other modules' outputs, what this
    import writes is no share folder - it stays on the clinic computer like the tables. An id typed by hand is the
    synthetic path's alone (`--synthetic`, for the phantom's files). The platform takes a dental-face result only
    under the case's own pseudonym; the same comparison for the other modules' results is not built yet (the
    platform's phase 7; its decision Д-117).
  - a table whose first line is not its header (saved by a spreadsheet with «;», or another file): `dental-face`
    refuses it before writing anything (`table_header`; the platform's decision Д-128) - no row of it can be read,
    and a case would get a second ID. The other four tools add their missing columns to such a table and go on (by
    their code, not run): an open request to their chats, ЗК-22.
  - a table whose last line was left without its end (saved by an editor): `dental-face` starts its row on a new
    line. The other four tools append as the file stands, so their row joins that line and both are spoilt (by
    their code; dental-ceph's copy run by the re-check of phase 4): an open request, ЗК-23 (Д-129).
  - a face scan the tables already hold (its file in `faces_private.csv`, its surface in the face rows of
    `ids.csv`) is never registered twice, and never under two patients: `dental-face` stops and says what does not
    agree (Д-129). A run of it that is refused or fails leaves no row, no anchor and no folder.
- **Cephalogram** (`dental-ceph`) — input: the landmark file `<ID>_<image>_landmarks.json`
  (`packages/dental-ceph/src/dentalceph/schema/landmarks.schema.json`), whose points a person places in the
  annotator; output: `ceph/<ID>_<image>.json` (`ceph.schema.json`, schema_version 1.21: measurements with a status
  and a 95 % interval, norms marked for checking, the `reference_3d` block in the FOP frame for the planner) and
  `manifest_ceph.csv` with `days_from_anchor`. The `reference_3d` block: origin M6c, x along the functional occlusal
  plane forward (M6c → PMc), y perpendicular to it upward, mm of the mid-sagittal plane (`relative` without a trusted
  scale); the incisor axes are unit vectors from the tip to the apex; an image whose profile faces left, or a turned
  image, gives the same block; points that contradict the stated side of the profile give `hidden_profile_side` with
  no frame. Until `dental-plan` reads it, `tests/test_ceph_reference_3d_contract.py` holds this from the module's
  written output (ceph audit P2-06). Nothing writes `half_width_mm`, reads `<ID>_ct.json` or uses `axis_ceph` yet
  (stage 4 of dental-ceph).
- **TMJ MRI** (`dental-tmj-mri`, research use only) — `tmj_findings.json` (`src/tmjmri/schemas/`,
  0.12.0) is the single source of truth; `tmj_flags.json` (0.5.0) is its summary for the planner, where `null`
  means "not cleared"; `clinical_input.json` (0.2.0) is an input no module writes yet (the platform is meant to).
  The study pseudonym `pseudo_id` is a free string, not a row of `ids.csv`, and `acquired_at` is always `null`.
- **Photos** (`dental-photo`) — the result `packages/dental-photo/schemas/photo-analysis-result.schema.json`
  (1.2.0) with the inputs of planner block 3; the API `packages/dental-photo/api/openapi.yaml`, run on the clinic
  computer (platform decision Г-2 а, 25.11.2026). It reads a scan segmented by dental-seg - the 2.0 document with the
  mesh dental-seg read (PLY, STL welded as dental-seg welds it, OBJ), its labelled export `<scan_id>_segmented.ply`, or
  its v1 export - reads every code of `label_codes.csv` as dental-seg's own v1 down-mapping does
  (`packages/dental-photo/config/seg_label_codes.csv`), and measures nothing from a scan dental-seg refused or deferred
  (photo audit P2-02; `tests/test_seg_photo_contract.py` runs a scan through dental-seg's pipeline into the photo
  module). Its days count from the anchor (`days_from_anchor`, photo audit P2-01). Side evidence does not go in
  circles (photo audit P2-03, the platform's request ЗК-12): evidence from a scan decides no photo's parity unless the
  scan's side is known from something other than its labels, and a scan that matches the photos only with its sides
  swapped (incisor widths, midline offsets) is reported as `SCAN_POSSIBLY_MIRRORED` for review.
- **Platform** (`dental-case`, from 25.11.2026) — reads the outputs above as files, refuses an unknown format,
  version or status value, and never rewrites a module's output. Its own contract with each module is held by
  `tests/test_case_contracts.py`: the module schema copies are byte-equal to the modules' own; the modules' own
  examples, and the outputs they write now with their own commands (dental-ct, dental-ceph) and pipelines
  (dental-seg with the stand-in network of CONV-10, dental-photo in its own environment), are accepted with the
  formats of the platform's fixtures. A module that changes a contract turns this test red, and `dental-case`
  follows in its own `case:` commit. Where a module withholds a whole result by its own rule (dental-ct
  `is_blocked()`, dental-seg deferred labelling), the platform applies that rule; it does not weaken it. From phase
  1b its orchestrator also runs the modules' own commands as separate processes — dental-ct `confirm-age` and
  `analyze --mode research` on phantom studies only, dental-ceph `measure`, dental-seg `predict` with a registered
  model — still importing no module code; the same test holds the options of those commands, the dental-ct
  commands that take a mode, and the scan names dental-seg takes. From phase 2 (30.11.2026) it also runs dental-ct's
  fusion once per scan visit, `analyze ... --scan <folder>` (never `--renumber-from-scan`), the folder holding each
  jaw's one mesh beside the dental-seg document of that mesh (`<scan id>.<ext>`, `<scan id>.json`: dental-ct reads the
  per-vertex labels of a labelled mesh; only a PLY is fused, the one format both modules read vertex for vertex
  alike - dental-seg welds an STL, and a reader may split an OBJ's vertex by its texture coordinates), once the
  clinician has declared the dentition stage and the age at both studies, and keeps the run's fusion and scan-frame
  planner (a run one of whose files the platform refuses has failed: its files stay in the case, refused); it reads
  dental-ct's transforms as written and derives the levels of its links, comparing no number dental-ct withholds and
  no tooth out of what dental-ct's inventory assesses, and taking no pair for one patient while its crown fit is not
  assessed - with the shipped parameters, which set no bound, every pair waits for the clinician
  (`packages/dental-case/docs/phase2.md`). From phase 3 (01.12.2026) the study step also runs dental-ct's own `meshes`
  (one surface per structure, none of a canal) and keeps its reports, which the case names by sha256 as files for
  display; `dentalcase serve` serves the case on 127.0.0.1 to `apps/patient-viewer`, lists what the case waits for
  with each module's own tool (the confirmation queue), and takes the clinician's decisions of the platform's level -
  a pair's identity and side, whether a result is used - one at a time, after their evidence, into a hash-chained
  journal; a module's own confirmation stays the module's tool's (`packages/dental-case/docs/phase3.md`). From
  phase 4 (01.12.2026) it reads dental-face's two results - an imported face scan (`face_scan.v1`) with the surface
  that result names by sha256 (taken only as dental-face's own surface file, read whole), and a registration
  (`face_registration.v1`) with the upper jaw's scan or with another face scan - and runs no dental-face command: an
  import and a registration need the person (the state, the picked pairs, the region), and the queue names the
  module's commands. The same test holds the copies of dental-face's two result schemas, the header of its surface
  file in every place that reads it (the platform, the viewer, the guard), what its commands write now, and the
  commands the queue names. The platform reads the module's rigid matrix as written and its scale as a number
  apart, never assumes millimetres (a face scan's scale is verified by the teeth - within the platform's tolerance,
  unset in the shipped parameters, and only of a pair the clinician confirmed - or by a calibration a clinician
  declared at import that the teeth do not leave unconfirmed; four states, decision Д-113), concludes nothing on
  whose teeth or whose face a scan shows from a fit - no face scan is at the geometric level in this version
  (Д-112) -, refuses a registration file that contradicts itself and a dental-face result under another pseudonym
  than the case's, and places a face scan only through the upper jaw of a scan that is itself placed
  (`packages/dental-case/docs/phase4.md`, sections 4 and 10). `dentalcase serve` gives a face scan's surface to the
  clinician and the assistant only. Its decisions and requirements: `packages/dental-case/docs/`.

## Data and weights

Nothing clinical, no dataset and no model weight enters git — the repository holds code, configs,
docs, schemas and small synthetic fixtures (`packages/*/tests/data/`). Keep everything else under one
directory outside the repository, `$DENTAL_OS_DATA` (suggested `~/dental_os-data/`), and inside a
package's own gitignored folders (`packages/dental-seg/models/*.pt`, `data/`, `runs/`) when its
scripts expect them there. `models/registry.yaml` records every model file: sha256, size, package,
training data, licence note and where the copy lives.

Scan names in code, tests and documents are synthetic: a word prefix and scan times in the years 2090–2099
(`demo_20900101000000_UpperJaw.stl`), never a card number; placeholders (`<card>_<YYYYMMDDhhmmss>`) where a
document describes a layout. `scripts/guard_private_files.py` reads every staged text file and refuses a card
number with a scan time, a name or initials with a scan time and a card number with a date (dental-seg audit
P0-01, decision D-71); it reports the file, the kind and the lines, never the text.

One recorded exception (the user's answer of 08.11.2026; dental-seg decision G-42). Two small files stay in git,
so that the jaw check always runs and is always tested:
- `packages/dental-seg/src/dentalseg/data/jawcheck_v1.json` (4 KB) — the packaged jaw model fitted on Teeth3DS+
  ground-truth features, which `pipeline.jaw_check` loads for every scan;
- `packages/dental-seg/tests/data/jawcheck/t3d_test_gt_rows.csv` (9 KB) — its fixture: crown features of Teeth3DS+
  test scans under row names.

A second recorded exception (the user's decision of 17.11.2026). The four key images of the synthetic
dental-tmj-mri examples stay in git as `packages/dental-tmj-mri/examples/images/<sha256 of the pixels>.png`
(≈ 22 KB each, stamped SYNTHETIC): the package generates them from its synthetic study, and its test
`test_the_committed_examples_are_the_generated_ones` compares the committed files with the generated ones. The guard
and `.gitignore` let through only a PNG with such a name in that folder.

A face scan (platform phase 4; the platform's decisions Д-97, Д-110, Д-123). A face is a biometric identifier that is
never de-identified: no person's face scan enters git. The fixtures of the face scan are surfaces of dental-face's
synthetic head - a parametric surface, not a person's face - under
`packages/dental-case/tests/data/modules/dental-face/` (three files, 38-112 KB), listed with their sha256 in
`packages/dental-case/tests/data/modules/fixtures.json`. The guard holds the three itself, each by its path and its
sha256 (`SYNTHETIC_FACE_SURFACES` in `scripts/guard_private_files.py`), and refuses any other file in dental-face's
surface format, whatever its name and wherever it lies - its header as written or touched by hand (bytes before it,
comment lines, other spaces or line ends) and gzipped too - a new surface cannot pass by listing itself;
`tests/test_face_surfaces.py` makes the head again with `dentalface phantom` and holds the guard, the index and the
files to one another. A face scan in a scanner's raw format (STL, OBJ, another PLY) is a mesh like any other to the
guard - refused outside `tests/data/` by its name, and a PLY or an ASCII STL by its content whatever its name - so
none is ever put there. No archive enters git (zip, tar, gz, bz2, xz, 7z, rar, zst, lz4), not as a fixture either:
what it holds is not checked; a gzipped NIfTI volume is a volume, and its content is read (the platform's
decision Д-136).

Any other model, image or dataset-derived file stays outside git.

## Environments

One `uv` workspace (`pyproject.toml` at the root, members `packages/*`), one `uv.lock`, Python ≥ 3.11.
Plain `uv sync --all-packages` installs the packages without torch; torch and nnU-Net come only
through the packages' `train` extras on a GPU pod. Consequence: all ML packages share one torch
version; a package that cannot is excluded from the workspace and gets its own environment.

`packages/dental-photo` is excluded (17.11.2026): it requires Python ≥ 3.12, and as a member it would raise the
one lock of the repository to 3.12, while `dental-tmj-mri` is tested on 3.11. Its environment:
`cd packages/dental-photo && uv venv && uv pip install -e ".[dev]"`, then `.venv/bin/python -m pytest`.
Whether it joins the workspace (the repository moves to 3.12, or the package is checked on 3.11) is open.

Tests: `uv run pytest tests` (repository guards), `uv run pytest packages/dental-seg/tests -m "not slow"`,
`uv run pytest packages/dental-ct/tests` (synthetic phantoms, ≈57 min of test time on two cores), `uv run pytest packages/dental-case/tests`, `uv run pytest packages/dental-ceph`
(≈1 min), `uv run pytest packages/dental-tmj-mri/tests` (≈2 min; without the `dcm2niix` binary the tests that convert DICOM skip — `uv pip install dcm2niix` runs them), `packages/dental-photo` in its own environment (above; ≈1 min), `uv run pytest apps/patient-viewer/tests` (≈1 min; the browser tests need Playwright and Chrome, else they skip). Each package keeps its own pytest
options. Without torch the torch-only tests of dental-seg and dental-ct skip (5.11.2026); to run them
too, `uv pip install torch` (CPU is enough). Nine dental-seg tests also need `packages/dental-seg/models/*.pt`
(gitignored; copies listed in `models/registry.yaml`).

## Skills

`skills/<name>/` holds the sources of this project's Claude skills (`dental-os-*`, from 09.12.2026): how to
work in the repository, not what is done in it. A skill is a folder with `SKILL.md` (at most 200 lines; no state
of the work in it - a path to a state file or a command instead), `references/` (snapshots stamped with their
date and the commit of `main`; the files of the repository are the truth) and `scripts/`. They are documents
and small scripts: no package imports them and no test runs them. The file a skill is installed from
(`<name>.skill`, built by `skills/dental-os-handover/scripts/pack_skill.py`) is an archive and stays outside
git (Data and weights). The list of the skills is in the root `README.md`.

## Licences

The repository is for the owner's personal, non-commercial use. Third-party code in git: three.js 0.187.0 (MIT),
bundled in `apps/patient-viewer/web/vendor/` with its licence beside it and its sources pinned in
`apps/patient-viewer/vendor/package-lock.json`. The per-model licence bookkeeping of
`dental-seg` and `dental-ct` (`model_meta.licence_note`, `docs/licenses.md`/`docs/licences.md`,
product vs research weights) is kept anyway: it costs nothing and keeps the option of commercial use
of those two modules open.
