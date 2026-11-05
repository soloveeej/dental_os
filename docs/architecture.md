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
| `packages/dental-photo` | — | **Planned.** Intraoral/extraoral photo analysis (spec in the project doc `claude/photo-analysis.md`) | — |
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
  side-to-quadrant table is marked UNVERIFIED there until CONV-02 passes).
- **Fusion** — `dentalct fusion` consumes the `crowns` output of `alignerseg predict` and writes
  roots, apices and centres of resistance in the scan frame (`<ID>_planner_scan_frame.json`,
  per-tooth STL) for the planner.
- **Case IDs** — one pseudonymous table shared by all modules (`ids.csv`: `anon_id, jaw, case,
  source, sha256, anonymized_at`; CBCT rows use `jaw = cbct`). The private tables
  (`scans_private.csv`, `cbct_private.csv`, any `*mapping*.csv`) never leave the clinic Mac and are
  blocked from the repository by `.gitignore` and `scripts/guard_private_files.py`.

## Data and weights

Nothing clinical, no dataset and no model weight enters git — the repository holds code, configs,
docs, schemas and small synthetic fixtures (`packages/*/tests/data/`). Keep everything else under one
directory outside the repository, `$DENTAL_OS_DATA` (suggested `~/dental_os-data/`), and inside a
package's own gitignored folders (`packages/dental-seg/models/*.pt`, `data/`, `runs/`) when its
scripts expect them there. `models/registry.yaml` records every model file: sha256, size, package,
training data, licence note and where the copy lives.

## Environments

One `uv` workspace (`pyproject.toml` at the root, members `packages/*`), one `uv.lock`, Python ≥ 3.11.
Plain `uv sync --all-packages` installs the packages without torch; torch and nnU-Net come only
through the packages' `train` extras on a GPU pod. Consequence: all ML packages share one torch
version; a package that cannot is excluded from the workspace and gets its own environment.

Tests: `uv run pytest tests` (repository guards), `uv run pytest packages/dental-seg/tests -m "not slow"`,
`uv run pytest packages/dental-ct/tests` (synthetic phantoms, ≈2–4 min), `uv run pytest packages/dental-ceph`
(≈1 min), `uv run pytest packages/dental-tmj-mri/tests` (≈1 min). Each package keeps its own pytest
options. Without torch the torch-only tests of dental-seg and dental-ct skip (5.11.2026); to run them
too, `uv pip install torch` (CPU is enough). Nine dental-seg tests also need `packages/dental-seg/models/*.pt`
(gitignored; copies listed in `models/registry.yaml`).

## Licences

The repository is for the owner's personal, non-commercial use. The per-model licence bookkeeping of
`dental-seg` and `dental-ct` (`model_meta.licence_note`, `docs/licenses.md`/`docs/licences.md`,
product vs research weights) is kept anyway: it costs nothing and keeps the option of commercial use
of those two modules open.
