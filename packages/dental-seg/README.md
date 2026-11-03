# dental-seg

Segmentation and anatomical annotation of dental surface scans (STL / PLY / OBJ) for every dental specialty, built on the `aligner-seg` core.

- `src/alignerseg` — the existing core: anonymisation, pre-labelling, technician pipeline, MeshSegNet training and inference, evaluation, pod scripts. Its Ukrainian README is `docs/aligner-seg_README_uk.md`.
- `src/dentalseg` — the dental-seg layer (Phase 1): conventions (sides, tooth-frame signs), units, the `dental-seg/2.0` document with v1 export, candidate-pose orientation check, leakage assertion, paired comparison, handedness verification, CLI `dentalseg`.

Start with `docs/STATUS.md` and `CLAUDE.md`. The brief is `docs/brief/dental-seg-prompt-v1.2.md`; decisions are in `docs/decisions.md`; acceptance thresholds in `docs/thresholds.md`.

```bash
pip install -e ".[dev]"     # torch separately (the pod images ship it)
python -m pytest -q         # all aligner-seg and dental-seg tests
dentalseg --help
```
