"""Seal what a pod run produced before the pod is stopped (audit P1-04).

Weights lost with a stopped pod (the seed replicates of the Phase 1 gate, K-26) and archives nobody can check
afterwards are what this prevents. On the pod, before the archives are packed:

* ``registry_entries`` - one ``models/registry.yaml`` entry per model file of the run (sha256, size, the licence
  note and the training summary from the model's own metadata), written into the run folder so that the results
  archive carries it to the chat even when the models archive stays on the owner's Mac;
* ``sha256sums`` - ``sha256sum`` lines for the model files (inside the models archive) and, after packing, for the
  archives themselves; the run script prints them last and the owner checks the download with
  ``shasum -a 256 -c SHA256SUMS_<run>.txt`` before the pod is stopped.

Nothing here invents a role or a dataset: what the metadata does not say is written as "not recorded".
"""

from __future__ import annotations

import hashlib
from pathlib import Path

MODEL_SUFFIXES = (".pt", ".pth")
NOT_RECORDED = "not recorded in the model metadata"


def sha256_file(path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def sha256sums(paths, base=None) -> str:
    """``sha256sum``-format lines ("<hash>  <name>"); names relative to ``base`` (file names when it is None)."""
    lines = []
    for p in paths:
        p = Path(p)
        name = p.relative_to(base).as_posix() if base is not None else p.name
        lines.append(f"{sha256_file(p)}  {name}\n")
    return "".join(lines)


def find_models(run_dir) -> list[Path]:
    return sorted(p for p in Path(run_dir).rglob("*") if p.is_file() and p.suffix in MODEL_SUFFIXES)


def read_model_meta(path) -> dict:
    """``meta``, ``epoch`` and ``best_metric`` of a checkpoint (weights only; nothing executed)."""
    import torch

    ck = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(ck, dict):
        return {}
    out = dict(ck.get("meta") or {})
    for key in ("epoch", "best_metric"):
        if key in ck:
            out[f"_{key}"] = ck[key]
    return out


def _one_line(value, limit: int = 600) -> str:
    return " ".join(str(value).split())[:limit]


def registry_entries(models, run: str, run_dir, archive_name: str, package: str = "dental-seg",
                     meta_reader=read_model_meta) -> list[dict]:
    """Registry entries for the model files of one run, in the shape of ``models/registry.yaml``."""
    run_dir = Path(run_dir)
    out = []
    for p in sorted(Path(m) for m in models):
        rel = p.relative_to(run_dir)
        meta = meta_reader(p) or {}
        label = "_".join(rel.with_suffix("").parts).replace("-", "_")
        training = [f"from the model metadata: {_one_line(meta['licence_note'])}"] if meta.get("licence_note") else []
        if "_epoch" in meta:
            training.append(f"best epoch {meta['_epoch']}")
        if "_best_metric" in meta:
            training.append(f"best validation metric {meta['_best_metric']}")
        out.append({
            "id": f"{package}/{run}_{label}",
            "file": p.name,
            "package": package,
            "sha256": sha256_file(p),
            "bytes": p.stat().st_size,
            "trained_on": "; ".join(training) or NOT_RECORDED,
            "role": f"output of pod run {run}; its role is written when the entry is added to the registry",
            "licence_note": _one_line(meta["licence_note"]) if meta.get("licence_note") else NOT_RECORDED,
            "lives_at": [f"{archive_name}:{Path(archive_name).stem}/{rel.as_posix()}"],
        })
    return out


def registry_yaml(entries: list[dict], run: str) -> str:
    """The entries as YAML to paste under ``models:`` of ``models/registry.yaml``."""
    import yaml

    head = (f"# Registry entries written on the pod by `dentalseg register-models` (run {run}).\n"
            "# Paste under `models:` in models/registry.yaml; write each `role` there. A model whose licence note\n"
            f"# says '{NOT_RECORDED}' is not registered until the note is known.\n")
    if not entries:
        return head + "# no model files in this run\n"
    return head + yaml.safe_dump(entries, sort_keys=False, allow_unicode=True, width=120)
