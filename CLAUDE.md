# dental_os — working rules for Claude

1. **Read first:** this file, `docs/architecture.md`, then the package's own state: `CLAUDE.md` +
   `docs/STATUS.md` in `dental-seg`, `docs/plan.md` + `docs/gates/` in `dental-tmj-mri`, the state
   section of `README.md` in `dental-ceph`, `dental-ct` and `dental-face`, `docs/STATUS.md` + `docs/decisions.md` in
   `dental-case`. A package's own rules win inside that
   package. Resume from files, not from memory; update the package's state file before the session ends.
2. **Never rename** import names, CLI names or package directories (`alignerseg`, `dentalseg`,
   `dentalct`, `dentalceph`, `tmjmri`, `photoanalysis`, `dentalcase`, `dentalface`). Never restructure an imported package in the same commit that
   imports it.
3. **Dependency direction** is fixed in `docs/architecture.md`; no backwards edge, ever. `dental-ceph`
   and `dental-tmj-mri` never feed `dental-seg`/`dental-ct` code or weights.
4. **Privacy:** no raw filenames, card numbers, dates or patient identifiers in code, tests, logs,
   reports, previews, docs, commit messages or model metadata. `ids.csv`, `*_private.csv`,
   `*mapping*.csv` never leave the clinic Mac. Clinical data, datasets and weights stay outside git
   (`.gitignore`, `scripts/guard_private_files.py`); test fixtures are synthetic — scan names with a word prefix
   and years 2090–2099, the guard reads contents (`docs/architecture.md`). No person's face scan enters git: the only
   face surfaces are dental-face's synthetic head's, listed by sha256 (the guard refuses any other;
   `tests/test_face_surfaces.py`). Two recorded exceptions: the
   dental-seg jaw model and its fixture, and the generated key images of the synthetic dental-tmj-mri
   examples (`docs/architecture.md`, Data and weights).
5. **Licences:** every training run writes its dataset manifest into the model metadata; non-commercial
   sources train only separate research weights; record every model file in `models/registry.yaml`.
6. **Never invent** clinical thresholds, norms, dataset facts or licence terms; mark unknowns and ask.
   A check not run is "not run", never "passed"; show commands and outputs.
7. **Pods:** every GPU run is approved by the user with an hours estimate. Pod scripts run from the
   package directory (`packages/<name>`); pods receive open datasets only.
8. **Commits:** prefix the scope (`seg:`, `ct:`, `ceph:`, `tmj:`, `photo:`, `case:`, `face:`, `viewer:`, `root:`); one package per commit
   unless a contract change touches several; run the affected package's tests before committing.
9. **Commands:** `uv sync --all-packages`; `uv run pytest tests`;
   `uv run pytest packages/dental-seg/tests -m "not slow"`; `uv run pytest packages/dental-ct/tests`
   (torch-only tests skip unless `uv pip install torch`); `uv run pytest packages/dental-ceph`;
   `uv run pytest packages/dental-tmj-mri/tests`; `uv run pytest packages/dental-case/tests` (its slowest test:
   `-k "not every_combination"` leaves it out); `uv run pytest packages/dental-face/tests`;
   `uv run pytest apps/patient-viewer/tests` (the page; its browser tests
   skip without Playwright and Chrome); `uv run pre-commit install` once per clone.
   `packages/dental-photo` is outside the workspace (Python ≥ 3.12): `cd packages/dental-photo && uv venv &&
   uv pip install -e ".[dev]"`, then `.venv/bin/python -m pytest`.
10. **History rewritten once** (dental-seg audit P0-01, the user's decision): `main` was rewritten to remove
    real patient identifiers from past versions of files. A clone made before it must not push its old history:
    with no unpushed commits, `git fetch && git reset --hard origin/main` (or clone again); with unpushed commits,
    `git fetch` and then `git rebase --onto origin/main origin/main@{1} <branch>` (`origin/main@{1}` is the old tip
    the clone last fetched). Old commit hashes in docs and notes map to new ones in `docs/history-rewrite-map.txt`.
