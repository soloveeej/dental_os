"""Stage 1: import of external datasets (docs/plan.md, stage 1; ADR-0009).

A dataset is described by a manifest (YAML, `dataset_manifest.schema.json`): licence, layout,
where each attribute comes from, label mapping and split policy. `importer.import_dataset`
turns the source files into NIfTI + technical JSON + mapped labels + splits + a data card,
checking PHI and the face in the field of view before anything may leave the machine.
"""
