"""Step 8 of runpod_ct.sh: the model's metadata, the archives' sha256 and the registry entry.

    pod_finish.py meta --metrics M --out model_meta.json --schema S --source SRC --plans P --purpose personal|product
                       --dataset <nnUNet_raw/DatasetXXX_...> --preprocessed <nnUNet_preprocessed/DatasetXXX_...>
                       [--init-checkpoint FILE] [--dry-run]
    pod_finish.py sums --out SHA256SUMS_....txt FILE [FILE ...]
    pod_finish.py registry --model model_....zip --meta model_meta.json --id dental-ct/<tag>_<stamp>

The model carries its data (root CLAUDE.md, item 5; dental-ct audit of 17.11.2026, P2-08): the cases of every part of
the split with their voxel hashes, the sha256 of the manifest, of splits.json, of nnU-Net's splits_final.json and
dataset fingerprint and of the test list, the counts, the purpose and the starting checkpoint if any; and a licence
note that says no more than is recorded (P2-07).  ``meta`` and ``sums`` use the standard library; ``registry`` writes
YAML with PyYAML (a dependency of dental-ct), so the entry parses (review of stage 5 of the audit, F4).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha_or_none(path: Path) -> str | None:
    return sha256(path) if path.is_file() else None


def licence_note(source: str, purpose: str, dry_run: bool = False) -> str:
    if source == "toothfairy2":
        note = ("ToothFairy2 CC BY-SA; the authors do not object to commercial use as described in our letter (reply "
                "recorded 2026-10-28) - attribute them; the weights stay on our servers, sharing them needs a separate "
                "permission")
    elif purpose == "product":
        note = ("ToothFairy3 CC BY-NC-SA 4.0: product weights under the dataset owners' written permission recorded in "
                "docs/licences.md - attribute the authors; the weights stay on our servers")
    else:
        note = ("ToothFairy3 CC BY-NC-SA 4.0: personal research weights, non-commercial use only - not for the product "
                "(no permission record used for this run); attribute the authors")
    if dry_run:
        note = "Dry run on synthetic phantoms - not a model. " + note
    return note


def model_meta(metrics: str | None, schema: str, source: str, plans: str, purpose: str, dataset, preprocessed,
               init_checkpoint: str | None = None, dry_run: bool = False) -> dict:
    ds, pre = Path(dataset), Path(preprocessed)
    m = json.loads(Path(metrics).read_text(encoding="utf-8"))["summary"] if metrics else {}
    sp = json.loads((ds / "splits.json").read_text(encoding="utf-8"))
    with open(ds / "manifest.csv", newline="", encoding="utf-8") as fh:
        rows = {r["case_id"]: r for r in csv.DictReader(fh)}

    def part(ids):           # [case ID, voxel sha256] - the dataset manifest of the model (open-dataset IDs only)
        return [[c, rows.get(c, {}).get("voxel_sha256") or None] for c in ids]

    excluded = sp.get("excluded_duplicates_of_test") or []
    return {
        "label_schema": schema, "trained_on": source, "plans": plans, "purpose": purpose, "dry_run": bool(dry_run),
        "data": {
            "manifest_sha256": sha256(ds / "manifest.csv"), "splits_sha256": sha256(ds / "splits.json"),
            "splits_final_sha256": _sha_or_none(pre / "splits_final.json"),
            "fingerprint_sha256": _sha_or_none(pre / "dataset_fingerprint.json"),
            "test_list_sha256": sp.get("test_list_sha256"),
            "n_train": len(sp["train"]), "n_val": len(sp["val"]), "n_test": len(sp["test"]),
            "n_excluded_duplicates_of_test": len(excluded),
            "duplicate_groups": len(sp.get("duplicate_groups") or []),
            "cases": {"train": part(sp["train"]), "val": part(sp["val"]), "test": part(sp["test"]),
                      "excluded_duplicates_of_test": part(excluded)},
        },
        "init_checkpoint": ({"file": Path(init_checkpoint).name, "sha256": sha256(init_checkpoint)}
                            if init_checkpoint else None),
        "validation": {k: v for k, v in m.items() if k != "classes"},
        "licence_note": licence_note(source, purpose, dry_run),
    }


def sums(out, files) -> str:
    """``sha256sum``'s format with bare file names: checked with ``sha256sum -c`` (or ``shasum -a 256 -c``) in the
    folder the files were downloaded to."""
    text = "".join(f"{sha256(f)}  {Path(f).name}\n" for f in files)
    Path(out).write_text(text, encoding="utf-8")
    return text


def registry_entry(model_zip, meta: dict, entry_id: str) -> str:
    """The entry for ``models:`` of models/registry.yaml, as YAML that parses."""
    import yaml

    p = Path(model_zip)
    entry = {
        "id": entry_id, "file": p.name, "package": "dental-ct", "sha256": sha256(p), "bytes": p.stat().st_size,
        "trained_on": f"{meta['trained_on']} ({meta['purpose']}; the cases and data hashes are in the model's "
                      "model.json)",
        "role": "product model candidate" if meta["purpose"] == "product" else "research weights, not for the product",
        "licence_note": meta["licence_note"],
        "lives_at": ["<where the downloaded copy lives>"],
    }
    return yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=1000)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="pod_finish.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("meta")
    for k in ("--metrics", "--out", "--schema", "--source", "--plans", "--purpose", "--dataset", "--preprocessed"):
        s.add_argument(k, required=k != "--metrics")
    s.add_argument("--init-checkpoint")
    s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("sums")
    s.add_argument("--out", required=True)
    s.add_argument("files", nargs="+")
    s = sub.add_parser("registry")
    s.add_argument("--model", required=True)
    s.add_argument("--meta", required=True)
    s.add_argument("--id", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "meta":
        meta = model_meta(a.metrics, a.schema, a.source, a.plans, a.purpose, a.dataset, a.preprocessed,
                          a.init_checkpoint, a.dry_run)
        Path(a.out).write_text(json.dumps(meta, indent=1), encoding="utf-8")
    elif a.cmd == "sums":
        sums(a.out, a.files)
    else:
        meta = json.loads(Path(a.meta).read_text(encoding="utf-8"))
        sys.stdout.write(registry_entry(a.model, meta, a.id))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
