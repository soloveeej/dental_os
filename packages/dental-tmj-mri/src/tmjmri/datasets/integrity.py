"""Dataset hash and its check (decision 2026-11-01, item 2: content hashes instead of DVC).

An imported dataset folder carries ``files.sha256`` (content hashes of every shareable file
except the data card and the QA sheets), ``provenance.json`` (listed there, so covered by the
hash) and a data card whose ``import.outputs_sha256`` is the SHA-256 of ``files.sha256``. A
model records, for every dataset it used, the reference returned by
:func:`dataset_reference` (schema ``model_card``); :func:`verify_model_card` checks a model card
against the dataset folders.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Iterable

from . import provenance as PV

SPLITS = ("train", "val", "test", "external_test")
# gate reasons a model may knowingly accept for a dataset (e.g. unlabelled data for
# self-supervised pre-training); privacy, provenance and leakage reasons never
ACCEPTABLE_GATE_REASONS = ("no_tmj_labels",)


class DatasetIntegrityError(ValueError):
    """The folder does not match its checksums, its provenance or its data card."""


def _content_digest(path: Path) -> str | None:
    """The content hash of one file, or None when its content cannot be read as its format (a
    damaged .gz or .png, or a file that cannot be opened): such a file is not the file that was
    imported. Audit of 2026-11-18, P3-04: one flipped byte stopped `dataset verify` and
    `dataset export` with a traceback that did not name the file."""
    try:
        return PV.content_sha256(path)
    except Exception:  # noqa: BLE001 - any failure to read the content fails closed as "changed"
        return None


def _walk(d: Path) -> set[str]:
    """Relative paths of all files; symlinks and special files are refused."""
    out: set[str] = set()
    for top, dirs, files in os.walk(d, followlinks=False):
        for name in dirs + files:
            p = Path(top) / name
            if p.is_symlink():
                raise DatasetIntegrityError("the dataset folder contains a symbolic link")
        for name in files:
            p = Path(top) / name
            if not p.is_file():
                raise DatasetIntegrityError("the dataset folder contains a special file")
            out.add(p.relative_to(d).as_posix())
    return out


def verify_dataset(folder: str | Path) -> dict[str, Any]:
    """Recompute every content hash; any changed, missing or extra file, a data card that
    disagrees with provenance.json, or a link is an error."""
    d = Path(folder)
    if d.is_symlink():
        raise DatasetIntegrityError("the dataset folder is a symbolic link")
    listing, card_path, prov_path = d / "files.sha256", d / "data_card.json", d / PV.PROVENANCE_FILE
    if not (listing.is_file() and card_path.is_file() and prov_path.is_file()):
        raise DatasetIntegrityError("not an imported dataset folder (files.sha256, provenance.json or data_card.json missing)")
    text = listing.read_text(encoding="utf-8")
    expected: dict[str, str] = {}
    for line in text.splitlines():
        digest, _, rel = line.partition("  ")
        if len(digest) != 64 or not rel or rel in expected:
            raise DatasetIntegrityError("files.sha256 is malformed")
        expected[rel] = digest
    present = {rel for rel in _walk(d) if PV.is_hashed(rel)}
    if present != set(expected):
        raise DatasetIntegrityError(f"files differ from files.sha256: {len(present - set(expected))} extra, "
                                    f"{len(set(expected) - present)} missing")
    changed = sorted(rel for rel, digest in expected.items() if _content_digest(d / rel) != digest)
    if changed:
        named = ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else "")
        raise DatasetIntegrityError(f"{len(changed)} file(s) changed since the import: {named}")
    dataset_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
    try:
        card = json.loads(card_path.read_text(encoding="utf-8"))
        prov = json.loads(prov_path.read_text(encoding="utf-8"))
        recorded = card["import"]["outputs_sha256"]
        card_core = PV.core(card)
    except (ValueError, KeyError, TypeError):
        raise DatasetIntegrityError("the data card or provenance.json is unreadable") from None
    if recorded != dataset_sha256:
        raise DatasetIntegrityError("the data card does not describe this files.sha256")
    if card_core != prov:
        raise DatasetIntegrityError("the data card disagrees with provenance.json")
    gate = prov["gate_stage1"]
    return {"dataset_id": prov["dataset"]["id"], "dataset_sha256": dataset_sha256,
            "manifest_sha256": prov["dataset"]["manifest_sha256"], "files": len(expected),
            "gate_stage1_met": gate["met"], "gate_stage1_reasons": list(gate["reasons"])}


def dataset_reference(folder: str | Path, splits: Iterable[str],
                      accept_gate_reasons: Iterable[str] = ()) -> dict[str, Any]:
    """The entry a model card records for one dataset it used. The folder is verified first; a
    dataset whose stage-1 gate is not met is refused unless every open reason is listed in
    ``accept_gate_reasons`` (only ACCEPTABLE_GATE_REASONS may be), and the accepted reasons are
    recorded in the entry."""
    used = sorted(set(splits))
    if not used or any(s not in SPLITS for s in used):
        raise ValueError(f"splits must be a non-empty subset of {SPLITS}")
    accepted = set(accept_gate_reasons)
    if accepted - set(ACCEPTABLE_GATE_REASONS):
        raise ValueError(f"only {ACCEPTABLE_GATE_REASONS} may be accepted")
    v = verify_dataset(folder)
    open_reasons = set(v["gate_stage1_reasons"])
    if open_reasons - accepted:
        raise DatasetIntegrityError("the stage-1 gate of this dataset is not met: "
                                    + ", ".join(sorted(open_reasons - accepted)))
    ref = {"dataset_id": v["dataset_id"], "dataset_sha256": v["dataset_sha256"],
           "manifest_sha256": v["manifest_sha256"], "splits": used}
    if open_reasons:
        ref["accepted_gate_reasons"] = sorted(open_reasons)
    return ref


def verify_model_card(card: dict[str, Any], dataset_folders: Iterable[str | Path]) -> list[dict[str, Any]]:
    """Check a model card against the dataset folders it names: schema, then each entry's
    hashes against a verified folder. Returns the verified folder summaries."""
    from ..schemas import validation_errors

    from ..validation import check_model_card

    errs = validation_errors("model_card", card)
    if errs:
        raise DatasetIntegrityError("model card does not match its schema: " + "; ".join(errs[:5]))
    safety = check_model_card(card)       # decision 2026-11-05, item 4: a gate, not a warning
    if safety:
        raise DatasetIntegrityError("safety gate of the disc model not met: " + "; ".join(safety))
    found: dict[str, tuple[dict[str, Any], Path]] = {}
    for f in dataset_folders:
        v = verify_dataset(f)
        found[v["dataset_sha256"]] = (v, Path(f))
    out = []
    for entry in card["datasets"]:
        v, _ = found.get(entry["dataset_sha256"], (None, None))
        if v is None or v["dataset_id"] != entry["dataset_id"] or v["manifest_sha256"] != entry["manifest_sha256"]:
            raise DatasetIntegrityError(f"no verified folder for dataset '{entry['dataset_id']}' with the recorded hash")
        out.append(v)
    _bind_safety_metric(card, {sha: folder for sha, (_, folder) in found.items()})
    return out


def _bind_safety_metric(card: dict[str, Any], folders: dict[str, Path]) -> None:
    """The denominator of the safety metric must be every patient with a reference DDwoR in the
    external-test split of the datasets it names, each listed in the card with that split and
    verified above, and each with a consensus or surgical reference standard (decision
    2026-11-06, item 3; assumption 30). A dataset whose card does not declare it eligible for
    acceptance (2D exports: square pixels assumed, decision 2026-11-08, item 2) is refused."""
    import json

    from ..validation import DISC_OUTPUTS, METRIC_KEY, REFERENCE_STANDARDS, reference_ddwor_patients

    if not set(card.get("outputs") or []) & set(DISC_OUTPUTS):
        return
    m = card["safety"][METRIC_KEY]
    named = set(m.get("datasets") or [])
    if not named:
        raise DatasetIntegrityError("safety metric: the datasets of the external test are not named")
    listed = {e["dataset_sha256"] for e in card["datasets"] if "external_test" in e.get("splits", [])}
    if not named <= listed:
        raise DatasetIntegrityError("safety metric: a dataset it names is not listed in the card with its external_test split")
    if named != listed:
        # an evaluation on a subset is refused (decision 2026-11-05, item 4): every external test the
        # card uses counts (independent review of 2026-11-18, A-05)
        raise DatasetIntegrityError("safety metric: it must count every external test the card lists; it leaves out "
                                    f"{len(listed - named)} dataset(s)")
    expected = 0
    for sha in sorted(named):
        data_card = json.loads((folders[sha] / "data_card.json").read_text(encoding="utf-8"))
        acceptance = data_card.get("acceptance") or {}
        if acceptance.get("eligible") is not True:
            why = ", ".join(acceptance.get("reasons") or ["not declared"])
            raise DatasetIntegrityError(f"safety metric: dataset '{data_card['dataset']['id']}' may not enter an "
                                        f"acceptance criterion ({why})")
        standard = data_card["labels"].get("reference_standard")
        if standard not in REFERENCE_STANDARDS:
            raise DatasetIntegrityError(f"safety metric: dataset '{data_card['dataset']['id']}' has the reference "
                                        f"standard '{standard}'; only a consensus or surgical one counts")
        lines = (folders[sha] / "labels.jsonl").read_text(encoding="utf-8").splitlines()
        expected += len(reference_ddwor_patients(json.loads(x) for x in lines if x.strip()))
    if int(m["n_patients"]) != expected:
        raise DatasetIntegrityError(f"safety metric: {m['n_patients']} patients with DDwoR counted, the external test "
                                    f"of the named datasets holds {expected}")
