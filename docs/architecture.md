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
| `packages/dental-photo` | `photoanalysis` / `photoanalysis` | Intraoral/extraoral photo analysis, MVP stage 1 (project name `photo-analysis`; spec and state in the project doc `claude/photo-analysis.md`) | `photo-analysis-mvp-v0.1.0.zip` (30.10.2026), snapshot (no history existed), imported 17.11.2026; outside the uv workspace (Environments) |
| `apps/` | — | **Planned.** Web tools: the labeler (today `packages/dental-seg/tools/labeler.html`), the planner UI | — |

Import names and CLI names are kept exactly as the modules were written: renaming them would break
tests, pod scripts and documentation for no gain. Each package keeps its own `README.md`, `docs/`,
`tests/`, `configs/`, `scripts/` and, where it exists, `CLAUDE.md` + `docs/STATUS.md`. Pod scripts
(`scripts/runpod_*.sh`) assume the package directory is the root: pack and run them from
`packages/<name>`, not from the repository root.

## Dependency direction

Packages may depend on each other only in this direction (no edge may ever point backwards):

```
dental-core ─▶ dental-seg ─▶ dental-ct ─▶ dental-plan
                   │                          ▲
                   ├──▶ dental-photo ─────────┤
dental-ceph ──────────────────────────────────┤
dental-tmj-mri ───────────────────────────────┘
```

Today the packages communicate through files only (no Python imports between them); the graph is the
rule for the day an import appears. It will then be enforced with `import-linter` contracts in CI.
Reason for the leaves: `dental-ceph` and `dental-tmj-mri` are built with any datasets and tools,
non-commercial ones included; nothing of theirs may flow into `dental-seg`/`dental-ct` code or weights.

## Contracts between packages

- **Scan segmentation output** — one JSON per scan (`labels`, `instances`, `face_labels`,
  `meta.status`, `meta.prosthesis_code`), schema 1.x from `alignerseg`, 2.0-draft in
  `packages/dental-seg/src/dentalseg/schemas/` with a v1 export. Label codes:
  `packages/dental-seg/src/dentalseg/schemas/label_codes.csv`; conventions:
  `packages/dental-seg/docs/conventions.md` (canonical frame +z occlusal, +y anterior; the
  side-to-quadrant table is VERIFIED there since CONV-02 passed, decision G-26).
- **Fusion** — `dentalct fusion` consumes scan crowns, `crowns/<name>_<FDI>.stl` in mm in the scan's
  own frame, as `alignerseg predict` and `dentalseg predict --crowns` write them (CONV-10: the same
  fusion result from both on the dental-ct phantom pair, `tests/test_seg_ct_fusion.py`), and writes
  roots, apices and centres of resistance in the scan frame (`<ID>_planner_scan_frame.json`,
  per-tooth STL) for the planner.
- **Case IDs** — one pseudonymous table shared by all modules (`ids.csv`: `anon_id, jaw, case,
  source, sha256, anonymized_at, anchor_date`; one row per anonymised file, `jaw` = its tag: `upper`,
  `lower2`, `cbct`, `ceph2` …). The private tables (`scans_private.csv`, `cbct_private.csv`,
  `ceph_private.csv`, any `*mapping*.csv`) never leave the clinic Mac and are blocked from the
  repository by `.gitignore` and `scripts/guard_private_files.py`.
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
    sidecar `ct_volume.v3` (CBCT), `manifest_ceph.csv` (cephalograms). The anchor date itself stays
    in `ids.csv`, in the clinic;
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
    `tests/test_anchor_contract.py` holds the copies to the same results and checks the intervals of
    one patient anonymised by the three modules separately.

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
`uv run pytest packages/dental-ct/tests` (synthetic phantoms, ≈2–4 min), `uv run pytest packages/dental-ceph`
(≈1 min), `uv run pytest packages/dental-tmj-mri/tests` (≈2 min; without the `dcm2niix` binary the tests that convert DICOM skip — `uv pip install dcm2niix` runs them), `packages/dental-photo` in its own environment (above; ≈1 min). Each package keeps its own pytest
options. Without torch the torch-only tests of dental-seg and dental-ct skip (5.11.2026); to run them
too, `uv pip install torch` (CPU is enough). Nine dental-seg tests also need `packages/dental-seg/models/*.pt`
(gitignored; copies listed in `models/registry.yaml`).

## Licences

The repository is for the owner's personal, non-commercial use. The per-model licence bookkeeping of
`dental-seg` and `dental-ct` (`model_meta.licence_note`, `docs/licenses.md`/`docs/licences.md`,
product vs research weights) is kept anyway: it costs nothing and keeps the option of commercial use
of those two modules open.
