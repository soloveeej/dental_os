"""`tmjmri dataset import`: one dataset -> NIfTI + technical JSON + mapped labels + splits + data card.

Steps (ADR-0009): checksums of the source -> items (adapter) -> audit of the source -> per
item: conversion / rewrite with clean headers, face check (deface or exclude), optional OCR
screen of the written pixels (exclude on suspicion), masks (integer values, same grid) ->
labels (native + mapped, derived joint labels) -> patient-level splits -> classification
check (declared vs detected) -> scan of the shareable output for anything identifying ->
data card with the stage-1 gate criteria -> QA sheet.

Shareable output: <out>/<id>/ (images, masks, items.jsonl, labels.jsonl, splits.json,
data_card.json/.md, inventory.json, qa/). Local only: <out>/<id>.private/ (secret salt, map
from refs to source paths and patient keys, source checksums) and, after an unmapped value,
<out>/<id>.import_error.private.txt. The output is written to a partial folder and renamed at
the end, so a failed import never looks complete.
"""

from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import json
import re
import secrets
import shutil
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .. import __version__
from ..deid import face as F
from ..ingest.convert import SIDECAR_KEYS
from . import labels as LB
from . import splits as SP
from . import sources as SRC
from .imageio import LPS_RAS, load_nifti, nifti_header_facts, save_nifti
from .manifest import Manifest, ManifestError, UnknownValue, load_manifest

CARD_SCHEMA_VERSION = "0.1.0"
TMJ_REQUIRED = ("sequence", "plane", "side")
TECH_KEYS = {"Dataset", "SequenceClass", "FatSuppression", "Plane", "Manufacturer", "ManufacturersModelName",
             "MagneticFieldStrength", "Orientation2D", "PixelSpacingDeclared", "OrientationVerified"}
MIN_SECRET_LEN = 4   # ours: shorter strings ("R", "01") occur everywhere and identify nothing


class ImportBlocked(RuntimeError):
    """The dataset must not be imported as it stands (licence, face policy, existing output)."""


class MaskMismatch(ValueError):
    """A mask that does not lie on its image's voxel grid: the item is excluded."""


@dataclass
class ImportResult:
    out_dir: Path
    private_dir: Path
    card: dict[str, Any]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_sources(root: Path, rels: list[str]) -> tuple[list[str], int, str]:
    lines, total = [], 0
    for rel in rels:
        p = root / rel
        total += p.stat().st_size
        lines.append(f"{_sha256_file(p)}  {rel}")
    content = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    return lines, total, content


def _archives(root: Path, manifest: Manifest) -> list[dict[str, str]]:
    out = []
    for a in manifest.data["source"].get("archives") or []:
        cands = [root / a["name"], root.parent / a["name"]]
        found = next((c for c in cands if c.is_file()), None)
        status = "not_present" if found is None else ("verified" if _sha256_file(found) == a["sha256"] else "mismatch")
        out.append({"name": a["name"], "status": status})
    return out


def _obligations(manifest: Manifest) -> list[str]:
    lic = manifest.data["licence"]
    out = []
    if lic["non_commercial"]:
        out.append("non_commercial_use_only_incl_derived_models")
    if lic["no_derivatives"]:
        out.append("no_sharing_of_adapted_data_or_masks")
    if lic.get("share_alike"):
        out.append("share_alike_for_redistributed_derivatives")
    if lic.get("attribution"):
        out.append("attribution_required")
    if manifest.data["access"] == "dua":
        out.append("follow_dua_terms_no_redistribution")
    if lic["cloud_processing"] == "unknown":
        out.append("cloud_processing_unknown_do_not_upload")
    elif lic["cloud_processing"] == "allowed_in_writing":
        out.append("cloud_processing_per_written_permission")
    return out


# ------------------------------------------------------------------------------- PHI
def _source_audit(root: Path, manifest: Manifest, items: list[SRC.Item]) -> tuple[list[dict[str, Any]], int]:
    """How well the data owner de-identified the source (information; the output is scanned
    separately). Returns findings with a 'source:' prefix and the number of leak findings."""
    if manifest.format == "dicom_tree":
        from ..deid.audit import audit_folder

        rep = audit_folder(root, ocr=False)
        findings = [{"code": f"source:{f['code']}", "count": f["count"], "severity": f["severity"]}
                    for f in rep["findings"]]
        return findings, int(rep["leaks"])
    counts: Counter = Counter()
    if manifest.format == "nifti":
        for it in items:
            meta = nifti_header_facts(root / it.rel_paths[0])
            for k in meta["text_fields_present"]:
                counts[f"source:nifti_{k}_text_dropped"] += 1
            if meta["extensions"]:
                counts["source:nifti_extensions_dropped"] += 1
    return [{"code": k, "count": v, "severity": "info"} for k, v in sorted(counts.items())], 0


def _ocr_suspected(path: Path) -> bool:
    """Burned-in text in the written pixels (first, middle and last slice)."""
    from ..deid.audit import ocr_text_tokens

    data, _, _ = load_nifti(path)
    vol = np.asarray(data, dtype=float)
    while vol.ndim > 3:
        vol = vol[..., 0]
    vol = vol if vol.ndim == 3 else vol[..., None]
    n = vol.shape[2]
    return any(ocr_text_tokens(vol[:, :, k].T) for k in sorted({0, n // 2, n - 1}))


def _own_vocabulary() -> set[str]:
    """Words our own outputs use (schema keys and enum values, rule domains, folder names):
    a source string equal to one of them cannot be told apart and is not searched for."""
    from ..schemas import load_schema

    words = {"images", "masks", "qa", "sample_sheet", "items", "labels", "splits", "data_card", "inventory",
             "json", "jsonl", "nii", "png"}

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            words.update(k for k in node if isinstance(k, str))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,40}", node):
            words.add(node)

    for name in ("data_card", "dataset_manifest", "series_inventory", "findings"):
        walk(load_schema(name))
    for values in LB.label_targets().values():
        words.update(values)
    words.update(LB.MASK_VALUES)
    return words


def _secret_strings(root: Path, manifest: Manifest, items: list[SRC.Item]) -> set[str]:
    """Strings from the source that must never appear in the shareable output: patient keys,
    file and folder names, and metadata-table cells, minus the manifest's own vocabulary and
    the words our outputs use. Numbers count only from 6 digits (shorter ones occur by
    chance in hashes and measurements)."""
    vocab: set[str] = set(_own_vocabulary())

    def add_vocab(mapping: dict[str, Any] | None) -> None:
        for k, v in (mapping or {}).items():
            vocab.update({str(k), str(v)})

    for spec in manifest.data["attributes"].values():
        add_vocab(spec.get("map"))
        if spec.get("from") == "constant":
            vocab.add(str(spec.get("value")))
    add_vocab((manifest.data["source"].get("table") or {}).get("side_map"))
    for f in manifest.data["labels"].get("fields") or []:
        add_vocab(f.get("map"))
        for assignment in (f.get("map") or {}).values():
            vocab.update(str(v) for v in assignment.values())
    out: set[str] = set()
    for it in items:
        if not it.subject_key.startswith("study:"):   # fallback keys are built from our own refs
            out.add(it.subject_key)
        for rel in it.rel_paths:
            for part in rel.split("/"):
                out.add(re.sub(r"(\.nii\.gz|\.[A-Za-z0-9]{1,5})$", "", part))
    rows, _ = SRC.load_table(root, manifest)
    for key, row in rows.items():
        out.update(key if isinstance(key, tuple) else (key,))
        out.update(v.strip() for v in row.values() if isinstance(v, str))

    def worth(s: str) -> bool:
        if not s or s in vocab:
            return False
        return len(s) >= 6 if s.replace(".", "").isdigit() else len(s) >= MIN_SECRET_LEN

    return {s for s in out if worth(s)}


def _scan_output(dest: Path, secret: set[str]) -> list[dict[str, Any]]:
    """Scan every shareable file: NIfTI headers, sidecar keys, and text for source strings."""
    counts: Counter = Counter()
    for p in sorted(dest.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(dest))
        if any(s in rel for s in secret):
            counts["output:source_string_in_file_name"] += 1
        if p.name.endswith(".nii.gz") or p.name.endswith(".nii"):
            meta = nifti_header_facts(p)
            if meta["text_fields_present"] or meta["extensions"]:
                counts["output:nifti_header_text"] += 1
            continue
        if p.parent.parent.name == "images" and p.name.endswith(".json"):
            keys = set(json.loads(p.read_text(encoding="utf-8")))
            if keys - SIDECAR_KEYS - TECH_KEYS:
                counts["output:sidecar_key_not_allowed"] += 1
        if p.suffix in (".json", ".jsonl", ".md", ".csv", ".txt"):
            text = p.read_text(encoding="utf-8", errors="replace")
            if any(s in text for s in secret):
                counts["output:source_string_in_file"] += 1
    return [{"code": k, "count": v, "severity": "leak"} for k, v in sorted(counts.items())]


# ------------------------------------------------------------------------------- face
def _ref_key(it: SRC.Item) -> tuple:
    """One joint reference per study (DICOM) or per subject and session (files)."""
    if it.geometry.get("study_ref"):
        return ("study", it.geometry["study_ref"])
    return ("subject", it.subject_key, it.groups.get("session"))


def _joint_refs(items: list[SRC.Item]) -> dict[tuple, F.JointReference | None]:
    per_key: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        if it.excluded:
            continue
        g = it.geometry
        plane = str(g.get("plane") or "")
        for ss in g.get("subseries") or []:
            per_key[_ref_key(it)].append({"side": ss["side"], "plane": plane, "center_lps_mm": ss["center_lps_mm"]})
        side = it.attrs.get("side")
        if side in ("R", "L") and g.get("center_lps_mm") is not None:
            per_key[_ref_key(it)].append({"side": side, "plane": plane, "center_lps_mm": g["center_lps_mm"]})
    return {k: F.joint_reference(v) for k, v in per_key.items()}


def _face_one(path: Path, ref: F.JointReference | None, policy: str, n_dims_image: int) -> dict[str, Any]:
    data, aff, _ = load_nifti(path)
    risk = F.face_risk(data.shape, aff, ref, n_dims_image=n_dims_image)
    act = F.decide(risk, ref, policy)
    info = {"risk": risk["risk"], "basis": risk["basis"], "anterior_reach_mm": risk["anterior_reach_mm"],
            "action": act["action"], "reason": act["reason"], "voxels_zeroed": 0}
    if act["action"] == "deface":
        data, n = F.deface(data, aff, ref)
        info["voxels_zeroed"] = n
    if act["action"] != "exclude":
        save_nifti(path, data, aff)        # always rewrite: clean header, no extensions
    return info


# ------------------------------------------------------------------------------- writing
def _tech_sidecar(it: SRC.Item, manifest: Manifest, orientation: dict[str, Any] | None) -> dict[str, Any]:
    a = it.attrs
    doc = {"Dataset": manifest.id, "SequenceClass": a.get("sequence"), "FatSuppression": a.get("fat_suppression"),
           "Plane": a.get("plane"), "Manufacturer": a.get("vendor"), "ManufacturersModelName": a.get("model"),
           "MagneticFieldStrength": a.get("field_T")}
    if manifest.format == "image_2d" and orientation:
        o = manifest.data["orientation_2d"]
        doc.update({"Orientation2D": {"image_right": orientation["image_right"], "image_down": orientation["image_down"]},
                    "PixelSpacingDeclared": o.get("pixel_spacing_mm"), "OrientationVerified": o["verified"]})
    return {k: v for k, v in doc.items() if v is not None}


def _write_image_item(it: SRC.Item, root: Path, dest: Path, manifest: Manifest) -> list[Path]:
    out_dir = dest / "images" / it.subject_ref
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{it.item_ref}.nii.gz"
    orientation = None
    if manifest.format == "nifti":
        data, aff, _ = load_nifti(root / it.rel_paths[0])
        save_nifti(target, data, aff)
    else:
        orientation = SRC.orientation_for(manifest.data["orientation_2d"], it.attrs.get("side"))
        with SRC.open_image(root / it.rel_paths[0]) as im:
            # grey levels as stored; colour exports (screenshots) are reduced to luminance
            arr = np.asarray(im if im.mode in ("L", "I;16", "I;16B", "I", "F") else im.convert("L"))
        save_nifti(target, arr.T[..., None], np.asarray(it.geometry["affine"]))
    (out_dir / f"{it.item_ref}.json").write_text(
        json.dumps(_tech_sidecar(it, manifest, orientation), indent=2) + "\n", encoding="utf-8")
    return [target]


def mask_on_image_grid(mask: np.ndarray, m_aff: np.ndarray, img_shape: tuple, img_aff: np.ndarray) -> np.ndarray:
    """Return the mask on the image's voxel grid, reorienting axis flips/permutations exactly.

    Anything else (another origin, spacing or a rotation) raises MaskMismatch: labels are
    never resampled."""
    if mask.shape[:3] == tuple(img_shape[:3]) and np.allclose(m_aff, img_aff, atol=1e-3):
        return mask
    from .imageio import _nib

    o = _nib().orientations
    ras_m, ras_i = LPS_RAS @ np.asarray(m_aff, float), LPS_RAS @ np.asarray(img_aff, float)
    xform = o.ornt_transform(o.io_orientation(ras_m), o.io_orientation(ras_i))
    moved = o.apply_orientation(mask, xform)
    new_aff = LPS_RAS @ (ras_m @ o.inv_ornt_aff(xform, mask.shape[:3]))
    if moved.shape[:3] != tuple(img_shape[:3]) or not np.allclose(new_aff, img_aff, atol=1e-3):
        raise MaskMismatch("mask_not_on_image_grid")
    return moved


def _write_mask(it: SRC.Item, root: Path, dest: Path, manifest: Manifest, image: Path) -> set[str]:
    values = manifest.data["source"]["masks"]["values"]
    img, img_aff, _ = load_nifti(image)
    if manifest.format == "nifti":
        m, m_aff, _ = load_nifti(root / it.mask_rel)
    else:
        with SRC.open_image(root / it.mask_rel) as im:
            m = np.asarray(im).T[..., None]
        m_aff = img_aff
    m = np.asarray(m)
    if m.ndim > 3 or (m.dtype.kind not in "iub" and (not np.all(np.isfinite(m)) or not np.all(np.mod(m, 1) == 0))):
        raise UnknownValue("masks/values", "non_integer_or_non_finite_mask_values")
    m = mask_on_image_grid(m, m_aff, img.shape, img_aff)
    out = np.zeros(m.shape, dtype=np.uint8)
    present: set[str] = set()
    for native in np.unique(m):
        key = str(int(native))
        if key not in values:
            raise UnknownValue("masks/values", key)
        structure = values[key]
        out[m == native] = LB.MASK_VALUES[structure]
        if structure not in ("background", "ignore"):
            present.add(structure)
    target = dest / "masks" / it.subject_ref / f"{it.item_ref}_mask.nii.gz"
    save_nifti(target, out, img_aff)
    return present


def _remove_outputs(dest: Path, rels: list[str]) -> None:
    for rel in rels:
        p = dest / rel
        p.unlink(missing_ok=True)
        if p.name.endswith(".nii.gz"):
            p.with_name(p.name[:-7] + ".json").unlink(missing_ok=True)


# ------------------------------------------------------------------------------- labels
def _label_records(manifest: Manifest, items: list[SRC.Item], root: Path) -> list[dict[str, Any]]:
    lab = manifest.data["labels"]
    fields = lab.get("fields") or []
    if lab["level"] == "none" or not fields:
        return []
    records: list[dict[str, Any]] = []
    kept = [it for it in items if not it.excluded]
    if manifest.format == "dicom_tree":
        rows, tspec = SRC.load_table(root, manifest)
        joints: dict[tuple[str, str], list[SRC.Item]] = defaultdict(list)
        for it in kept:
            side = it.attrs.get("side")
            for s in (("R", "L") if side == "bilateral" else (side,)):
                if s in ("R", "L"):
                    joints[(it.subject_key, s)].append(it)
        for (key, side), its in sorted(joints.items()):
            row = None
            if tspec:
                row = rows.get((key, side)) if tspec["item_key"] == "patient_id+side" else rows.get(key)
            native, mapped = LB.map_item(fields, {"side": side}, groups=None, row=row)
            if not native:
                continue
            records.append({"level": "joint", "subject_ref": its[0].subject_ref, "side": side,
                            "items": sorted(i.item_ref for i in its), "native": native, "mapped": mapped,
                            "_key": key})
        return records
    for it in kept:
        native, mapped = LB.map_item(fields, it.attrs, groups=it.groups, row=it.row)
        if not native:
            continue
        records.append({"level": lab["level"], "subject_ref": it.subject_ref, "item_ref": it.item_ref,
                        "side": it.attrs.get("side"), "mouth": it.attrs.get("mouth"), "native": native,
                        "mapped": mapped, "_key": it.subject_key})
    if lab["level"] == "joint":   # one record per joint: items of a joint must agree
        merged: dict[tuple, dict[str, Any]] = {}
        for r in records:
            k = (r["_key"], r["side"])
            if k in merged:
                if merged[k]["mapped"] != r["mapped"]:
                    raise ValueError("items of one joint carry different joint labels")
                merged[k]["items"].append(r.pop("item_ref"))
            else:
                r["items"] = [r.pop("item_ref")]
                merged[k] = r
        records = list(merged.values())
    keys = {r["subject_ref"]: r["_key"] for r in records}
    for name in lab.get("derive") or []:
        for d in LB.DERIVATIONS[name](records):
            d["_key"] = keys.get(d["subject_ref"])
            records.append(d)
    return records


# ------------------------------------------------------------------------------- checks
def _plane_base(v: Any) -> str | None:
    return None if v is None else str(v).replace("oblique_", "")


def _classification(manifest: Manifest, items: list[SRC.Item]) -> dict[str, Any]:
    required = list(TMJ_REQUIRED) if manifest.data["labels"]["level"] != "none" else ["sequence", "plane"]
    stats: dict[str, Counter] = defaultdict(Counter)
    mismatches = []
    checked = full = 0
    for it in items:
        if it.excluded:
            continue
        checked += 1
        ok = True
        for attr in ("sequence", "fat_suppression", "plane", "side", "mouth"):
            dec, det = it.declared.get(attr), it.detected.get(attr)
            if dec is not None:
                stats[attr]["declared"] += 1
                if det is not None:
                    same = _plane_base(dec) == _plane_base(det) if attr == "plane" else str(dec) == str(det)
                    if same:
                        stats[attr]["agree"] += 1
                    else:
                        stats[attr]["disagree"] += 1
                        ok = False
                        if len(mismatches) < 200:
                            mismatches.append({"item_ref": it.item_ref, "attribute": attr, "declared": dec, "detected": det})
            final = it.attrs.get(attr)
            needed = attr in required or (attr == "mouth" and "side" in required
                                           and str(it.attrs.get("plane") or "").endswith("sagittal"))
            if final is None:
                stats[attr]["undetermined"] += 1
                if needed:
                    ok = False
            if attr == "side" and it.geometry.get("side_conflict"):
                ok = False
        full += ok
    attrs = {a: {k: int(stats[a][k]) for k in ("declared", "agree", "disagree", "undetermined")}
             for a in ("sequence", "fat_suppression", "plane", "side", "mouth")}
    pct = round(100.0 * full / checked, 2) if checked else None
    return {"attributes": attrs, "items_checked": checked, "items_fully_classified": full,
            "classified_pct": pct, "mismatches": mismatches}


def _composition(items: list[SRC.Item]) -> dict[str, dict[str, int]]:
    comp: dict[str, Counter] = defaultdict(Counter)
    for it in items:
        if it.excluded:
            continue
        for k in ("vendor", "model", "field_T", "sequence", "fat_suppression", "plane", "side", "mouth", "center"):
            comp[k][str(it.attrs.get(k))] += 1
    return {k: dict(sorted(v.items())) for k, v in sorted(comp.items())}


# ------------------------------------------------------------------------------- main
def import_dataset(manifest_ref: str | Path, source: str | Path, out: str | Path, *, convert: bool = True,
                   ocr: bool = False, qa_sheet: bool = True, now: _dt.datetime | None = None,
                   git_sha: str | None = None, salt: str | None = None) -> ImportResult:
    """Import one dataset. `salt`: reuse the secret of an earlier import (its .private/salt.txt)
    to keep the same refs; by default a new random secret is drawn and kept in .private."""
    m = load_manifest(manifest_ref)
    errs = LB.label_map_errors(m.data)
    if errs:
        raise ManifestError("label map is not valid:\n  " + "\n  ".join(errs[:30]))
    if m.data["face_policy"] == "undecided":
        raise ImportBlocked("face policy of this dataset is undecided (decision requested): not imported")
    if m.data["licence"]["cloud_processing"] == "forbidden":
        raise ImportBlocked("the licence forbids cloud processing: dataset not used (answers, question 3)")
    root, out_root = Path(source), Path(out)
    if not root.is_dir():
        raise ImportBlocked("source folder not found")
    dest, private = out_root / m.id, out_root / f"{m.id}.private"
    if dest.exists() or private.exists():
        raise ImportBlocked(f"output for '{m.id}' exists already: remove it or choose another --out")
    tmp, tmp_private = out_root / f".{m.id}.partial", out_root / f".{m.id}.private.partial"
    for p in (tmp, tmp_private):
        if p.exists():
            shutil.rmtree(p)
    tmp.mkdir(parents=True)
    tmp_private.mkdir(parents=True)
    error_file = out_root / f"{m.id}.import_error.private.txt"
    error_file.unlink(missing_ok=True)
    try:
        card = _run(m, root, tmp, tmp_private, convert=convert, ocr=ocr, qa_sheet=qa_sheet, now=now,
                    git_sha=git_sha, salt=salt or secrets.token_hex(16))
    except BaseException as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(tmp_private, ignore_errors=True)
        if isinstance(exc, UnknownValue):
            # local only: the operator needs the value to extend the manifest map
            error_file.write_text(f"{exc.what}\t{exc.value!r}\n", encoding="utf-8")
        raise
    tmp.rename(dest)
    tmp_private.rename(private)
    return ImportResult(dest, private, card)


def _run(m: Manifest, root: Path, dest: Path, private: Path, *, convert: bool, ocr: bool, qa_sheet: bool,
         now: _dt.datetime | None, git_sha: str | None, salt: str) -> dict[str, Any]:
    from ..schemas import validate

    (private / "salt.txt").write_text(salt + "\n", encoding="utf-8")
    rels_all = SRC.list_files(root, None, None)
    lines, nbytes, content = hash_sources(root, rels_all)
    (private / "checksums.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    archives = _archives(root, m)

    skipped: dict[str, int] = {}
    inventory = None
    if m.format == "dicom_tree":
        items, inventory, _ = SRC.discover_dicom(root, m, salt)
    elif m.format == "nifti":
        items, skipped = SRC.discover_nifti(root, m, salt)
    else:
        items, skipped = SRC.discover_image2d(root, m, salt)
    if not items:
        raise ImportBlocked("no items found: check source/include and source/path_regex")
    source_findings, source_leaks = _source_audit(root, m, items)
    if ocr:
        from ..deid.audit import ocr_available

        if not ocr_available():
            raise ImportBlocked("--ocr needs the tesseract binary")

    refs = _joint_refs(items)
    policy = m.data["face_policy"]
    face_basis: Counter = Counter()
    face_actions: Counter = Counter()
    mask_counts: Counter = Counter()
    ocr_excluded = 0
    item_rows = []
    for it in items:
        it_out: list[str] = []
        face: dict[str, Any] | None = None
        if not it.excluded and (convert or m.format != "dicom_tree"):
            try:
                if m.format == "dicom_tree":
                    from ..ingest.convert import convert_files

                    paths, _ = convert_files([root / r for r in it.rel_paths], dest / "images" / it.subject_ref,
                                             it.item_ref)
                else:
                    paths = _write_image_item(it, root, dest, m)
            except Exception as exc:  # conversion problems exclude the item, never the dataset
                it.excluded = f"conversion_failed:{type(exc).__name__.lower()}"
                paths = []
            n_dims = 2 if m.format == "image_2d" else 3
            infos = []
            for p in paths:
                info = _face_one(p, refs.get(_ref_key(it)), policy, n_dims)
                infos.append(info)
                face_basis[info["basis"]] += 1
                if info["action"] == "exclude":
                    _remove_outputs(dest, [p.relative_to(dest).as_posix()])
                else:
                    it_out.append(p.relative_to(dest).as_posix())
            if infos:
                worst = max(infos, key=lambda i: ("keep", "deface", "exclude").index(i["action"]))
                face = worst
                face_actions[worst["action"]] += 1
                if not it_out:
                    it.excluded = worst["reason"]
            if it_out and ocr and any(_ocr_suspected(dest / o) for o in it_out):
                # keep a local copy for review (OCR also fires on texture), then drop the item
                review = private / "ocr_excluded"
                review.mkdir(exist_ok=True)
                shutil.copy2(dest / it_out[0], review / f"{it.item_ref}.nii.gz")
                _remove_outputs(dest, it_out)
                it_out, it.excluded = [], "burned_in_text_suspected"
                ocr_excluded += 1
            if it.mask_rel and it_out and not it.excluded:
                try:
                    mask_counts.update(_write_mask(it, root, dest, m, dest / it_out[0]))
                    it_out.append(f"masks/{it.subject_ref}/{it.item_ref}_mask.nii.gz")
                except MaskMismatch as exc:
                    _remove_outputs(dest, it_out)
                    it_out, it.excluded = [], str(exc)
        elif not it.excluded:
            it.notes.append("not_converted_dry_run")
        item_rows.append((it, it_out, face))

    records = _label_records(m, items, root)

    # splits (patient level, stable)
    patients: dict[str, dict[str, Any]] = {}
    by_patient_items: Counter = Counter()
    first_target: dict[str, set] = defaultdict(set)
    for r in records:
        vals = list(r.get("mapped", {}).values()) or list(r.get("derived", {}).values())
        if vals:
            first_target[r["_key"]].add(vals[0])
    for it in items:
        if it.excluded:
            continue
        by_patient_items[it.subject_key] += 1
        patients.setdefault(it.subject_key, {"center": it.attrs.get("center"),
                                             "label": "|".join(sorted(first_target.get(it.subject_key, set()))) or None})
    sp = m.data["splits"]
    assignment = SP.assign(patients, seed=sp["seed"], ratios=sp["ratios"], stratify=sp.get("stratify"),
                           external_test_centers=sp.get("external_test_centers"))
    split_summary = SP.summary(assignment, by_patient_items, seed=sp["seed"], ratios=sp["ratios"],
                               stratify=sp.get("stratify"), external_test_centers=sp.get("external_test_centers"),
                               patients=patients)
    for r in records:
        r["split"] = assignment.get(r["_key"])
    item_splits = [{"subject_ref": it.subject_ref, "split": assignment.get(it.subject_key)} for it in items]
    if SP.leakage(records) or SP.leakage(item_splits):
        split_summary["leakage_check"] = "fail"

    # outputs
    with open(dest / "items.jsonl", "w", encoding="utf-8") as fh:
        for it, it_out, face in item_rows:
            fh.write(json.dumps({"item_ref": it.item_ref, "subject_ref": it.subject_ref, "kind": it.kind,
                                 "split": assignment.get(it.subject_key), "attributes": it.attrs,
                                 "declared": {k: v for k, v in it.declared.items() if v is not None},
                                 "detected": {k: v for k, v in it.detected.items() if v is not None},
                                 "plane_geometry": {k: it.geometry.get(k) for k in ("plane", "obliquity_deg", "center_lps_mm")
                                                    if it.geometry.get(k) is not None},
                                 "face": face, "excluded": it.excluded, "notes": sorted(set(it.notes)),
                                 "outputs": it_out}, ensure_ascii=False) + "\n")
    with open(dest / "labels.jsonl", "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, ensure_ascii=False) + "\n")
    subjects = {it.subject_ref: assignment[it.subject_key] for it in items if it.subject_key in assignment}
    (dest / "splits.json").write_text(json.dumps({"subjects": dict(sorted(subjects.items())),
                                                  "summary": split_summary}, indent=2) + "\n", encoding="utf-8")
    if inventory is not None:
        validate("series_inventory", inventory)
        (dest / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    with open(private / "map.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item_ref", "subject_ref", "patient_key", "source_paths"])
        for it in items:
            w.writerow([it.item_ref, it.subject_ref, it.subject_key, ";".join(it.rel_paths)])

    # card
    classification = _classification(m, items)
    exclusions = Counter(it.excluded for it in items if it.excluded)
    for k, v in skipped.items():
        exclusions[k] += v
    lab_summary = LB.summarise(records)
    labelled = (any(r.get("mapped") or r.get("derived") for r in records)) or bool(mask_counts)
    all_classified = classification["classified_pct"] == 100.0
    notes = Counter(n for it in items for n in it.notes)
    limitations = []
    if m.status != "verified_layout":
        limitations.append(f"manifest_{m.status}")
    if m.format == "image_2d":
        o = m.data["orientation_2d"]
        if not o["verified"]:
            limitations.append("orientation_2d_not_verified")
        if not o.get("pixel_spacing_mm"):
            limitations.append("pixel_spacing_unknown_mm_outputs_not_assessable")
    if not ocr and m.format != "image_2d":
        limitations.append("pixel_text_not_screened")
    if source_leaks:
        limitations.append("source_not_fully_deidentified_inform_data_owner")
    limitations += [f"{k}:{v}" for k, v in sorted(notes.items())]
    if m.data["labels"]["level"] != "none":
        limitations.append("opening_adequacy_not_in_labels")

    def card_doc(output_findings: list[dict[str, Any]], qa_note: str | None) -> dict[str, Any]:
        leaks = sum(f["count"] for f in output_findings)
        reasons = []
        if not labelled:
            reasons.append("no_tmj_labels")
        if not all_classified:
            reasons.append("series_not_all_classified")
        if leaks:
            reasons.append("output_phi_leaks")
        if m.format == "image_2d" and not ocr:
            reasons.append("burned_in_text_not_screened")
        if m.format == "dicom_tree" and not convert:
            reasons.append("dry_run_face_not_checked")
        if notes.get("patient_id_missing_study_used"):
            reasons.append("patient_grouping_uncertain")
        if split_summary["leakage_check"] != "pass":
            reasons.append("split_leakage")
        findings = output_findings + source_findings
        if ocr_excluded:
            findings = findings + [{"code": "output:burned_in_text_items_excluded", "count": ocr_excluded,
                                    "severity": "info"}]
        return {
            "schema_version": CARD_SCHEMA_VERSION,
            "dataset": {"id": m.id, "name": m.data["name"], "version": m.data.get("version"),
                        "access": m.data["access"], "homepage": m.data.get("homepage"),
                        "citation": m.data.get("citation"), "manifest_sha256": m.sha256, "manifest_status": m.status},
            "licence": m.data["licence"],
            "obligations": _obligations(m),
            "import": {"date": (now or _dt.datetime.now(_dt.timezone.utc)).isoformat(timespec="seconds"),
                       "software": {"name": "dental-tmj-mri", "version": __version__, "git_sha": git_sha},
                       "source_files": len(rels_all), "source_bytes": nbytes, "content_sha256": content,
                       "archives": archives},
            "counts": {"subjects": len({it.subject_key for it in items}),
                       "items": len(items) + sum(skipped.values()),
                       "items_kept": sum(1 for it in items if not it.excluded),
                       "items_excluded": sum(1 for it in items if it.excluded) + sum(skipped.values()),
                       "label_records": len(records)},
            "composition": _composition(items),
            "classification_check": classification,
            "phi": {"leaks": leaks, "method": "output_scan+source_audit" + ("+ocr" if ocr else ""),
                    "findings": findings, "source_leak_findings": source_leaks,
                    "ocr": "run" if ocr else "not_run"},
            "face": {"policy": policy, "kept": face_actions["keep"], "defaced": face_actions["deface"],
                     "excluded": face_actions["exclude"], "by_basis": dict(sorted(face_basis.items())),
                     "cut_mm": F.FACE_CUT_MM},
            "labels": {"level": m.data["labels"]["level"], "reader": m.data["labels"].get("reader"),
                       **lab_summary, "masks": dict(sorted(mask_counts.items()))},
            "splits": split_summary,
            "exclusions": [{"reason": k, "count": v} for k, v in sorted(exclusions.items())],
            "gate_stage1": {"labelled_tmj_cohort": labelled, "all_series_classified": all_classified,
                            "zero_phi_leaks": leaks == 0, "met": not reasons, "reasons": reasons},
            "intended_use": list(m.data["use"]),
            "limitations": limitations + ([qa_note] if qa_note else []),
        }

    qa_note = None
    if qa_sheet:
        try:
            from .qa import contact_sheet

            kept = [(it, outs) for it, outs, _ in item_rows if outs and not it.excluded]
            if kept:
                labels_by_item: dict[str, dict] = {}
                for r in records:
                    for ref in ([r["item_ref"]] if r.get("item_ref") else r.get("items", [])):
                        labels_by_item.setdefault(ref, r.get("mapped") or {})
                contact_sheet([(dest / outs[0], it.item_ref, labels_by_item.get(it.item_ref, {})) for it, outs in kept],
                              dest / "qa" / "sample_sheet.png", seed=m.data["splits"]["seed"])
            review = sorted((private / "ocr_excluded").glob("*.nii.gz")) if ocr_excluded else []
            if review:   # local only: the pixels may hold text
                contact_sheet([(p, p.name[:-7], {}) for p in review], private / "qa_ocr_excluded.png",
                              seed=m.data["splits"]["seed"], n=24)
        except Exception as exc:  # the QA sheet never decides an import
            qa_note = f"qa_sheet_failed:{type(exc).__name__.lower()}"

    # write the card, scan everything shareable (the card included), then write the final card
    from .card import render_markdown

    secret = _secret_strings(root, m, items)
    card = card_doc([], qa_note)
    for _ in range(2):
        validate("data_card", card)
        (dest / "data_card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (dest / "data_card.md").write_text(render_markdown(card), encoding="utf-8")
        card = card_doc(_scan_output(dest, secret), qa_note)
    validate("data_card", card)
    (dest / "data_card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (dest / "data_card.md").write_text(render_markdown(card), encoding="utf-8")
    return card
