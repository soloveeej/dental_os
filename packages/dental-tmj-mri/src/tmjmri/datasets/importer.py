"""`tmjmri dataset import`: one dataset -> NIfTI + technical JSON + mapped labels + splits + data card.

Steps (ADR-0009): checksums of the source -> items (adapter) -> audit of the source -> per
item: conversion / rewrite with clean headers, face check (deface or exclude), optional OCR
screen of the written pixels (exclude on suspicion), masks (integer values, same grid) ->
labels (native + mapped, derived joint labels) -> patient-level splits -> classification
check (declared vs detected) -> scan of the shareable output for anything identifying ->
data card with the stage-1 gate criteria -> QA sheet.

Shareable output: <out>/<id>/ (images, masks, items.jsonl, labels.jsonl, splits.json,
inventory.json, qa/, files.sha256, data_card.json/.md). Local only: <out>/<id>.private/ (map
from refs to source paths and patient keys, source checksums, OCR review copies) and, after an
unmapped value, <out>/<id>.import_error.private.txt. The secret salt of the refs lives in the
key store (keys.py), apart from both. The output is written to a partial folder and renamed at
the end, so a failed import never looks complete.

Reproducibility (decision 2026-11-01, item 2): the data files carry no time; files.sha256
lists every shareable file except the data card, and its hash is the dataset hash that models
record. Re-importing the same source with the same key store, manifest and importer commit
gives the same files.sha256 and the same split.
"""

from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import json
import re
import shutil
import tarfile
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .. import __version__
from ..deid import crop as CR
from ..deid import face as F
# the rule of identifying findings lives with the audit (shared with the proof slices)
from ..deid.audit import PIXEL_SOURCE_CODES
from ..deid.audit import is_identifying as _identifying
from ..ingest.convert import SIDECAR_KEYS
from . import keys as K
from . import labels as LB
from . import provenance as PV
from . import splits as SP
from . import sources as SRC
from ..ingest.gates import MAX_INPLANE_PIXEL_MM
from .imageio import LPS_RAS, load_nifti, nifti_affine, nifti_header_facts, save_nifti
from .manifest import Manifest, ManifestError, UnknownValue, load_manifest

CARD_SCHEMA_VERSION = "0.3.0"   # 0.2.0: labels.reference_standard (2026-11-06, item 3); 0.3.0: acceptance (2026-11-08, item 2)
TMJ_REQUIRED = ("sequence", "plane", "side")
TECH_KEYS = {"Dataset", "SequenceClass", "FatSuppression", "Plane", "Manufacturer", "ManufacturersModelName",
             "MagneticFieldStrength", "Orientation2D", "PixelSpacingDeclared", "ImageMatrixDeclared",
             "AspectAssumedSquare", "ModelGridMm", "ResampledToSquarePixels", "AnglesAssessable",
             "OrientationVerified", "JointSide", "JointCrop"}
MIN_SECRET_LEN = 4   # ours: shorter strings ("R", "01") occur everywhere and identify nothing


class ImportBlocked(RuntimeError):
    """The dataset must not be imported as it stands (licence, face policy, existing output)."""


class Quarantined(ImportBlocked):
    """Identifying data in the source DICOM files of a DUA dataset (decision 2026-11-03, item
    7): this version is quarantined - nothing is written, nothing is trained on it, the owner
    is to be notified; a local record and a draft notice are left in <out>/<id>.quarantine.private/."""

    def __init__(self, record: dict[str, Any], notice: str):
        super().__init__("identifying data found in the source DICOM files: this version of the dataset is "
                         "quarantined (decision 2026-11-03, item 7); the local record and a draft notice to the "
                         "data owner are in <out>/<id>.quarantine.private/")
        self.record, self.notice = record, notice


class MaskMismatch(ValueError):
    """A mask that does not lie on its image's voxel grid: the item is excluded."""


@dataclass
class ImportResult:
    out_dir: Path
    private_dir: Path
    card: dict[str, Any]
    key_file: Path | None = None


def hash_sources(root: Path, rels: list[str]) -> tuple[list[str], int, str]:
    lines, total = [], 0
    for rel in rels:
        p = root / rel
        total += p.stat().st_size
        lines.append(f"{PV.sha256_file(p)}  {rel}")
    content = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    return lines, total, content


def _declared_archives(manifest: Manifest, received: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Archives with a checksum declared by the manifest (e.g. published by the data owner),
    matched by checksum (a renamed download still matches; a different file never does)."""
    got = {r["sha256"] for r in received}
    return [{"name": a["name"], "status": "verified" if a["sha256"] in got else "not_received"}
            for a in manifest.data["source"].get("archives") or []]


def _card_received(manifest: Manifest, received: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Received files as the shareable card shows them: no file names (free text), only a
    label, the checksum, the size, the kind and the manifest's own name when declared."""
    declared = {a["sha256"]: a["name"] for a in manifest.data["source"].get("archives") or []}
    return [{"label": r["label"], "sha256": r["sha256"], "bytes": r["bytes"], "kind": r["kind"],
             "declared_name": declared.get(r["sha256"])} for r in received]


def _lock_down(folder: Path) -> None:
    """Local-only folder: owner access only (it holds patient keys and source paths)."""
    folder.chmod(0o700)
    for p in folder.rglob("*"):
        if p.is_symlink():
            continue
        p.chmod(0o700 if p.is_dir() else 0o600)


def _received_date(value: str | None, today: _dt.date) -> str | None:
    if value is None:
        return None
    try:
        day = _dt.date.fromisoformat(value)
    except ValueError:
        raise ImportBlocked("--received must be a date YYYY-MM-DD") from None
    if day > today + _dt.timedelta(days=1):   # one day of slack: the UTC date lags east of Greenwich
        raise ImportBlocked("--received is in the future")
    return day.isoformat()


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
    """How well the data owner de-identified the source (the output is scanned separately).
    Returns findings with a 'source:' prefix and the number of identifying findings; options
    the owner retained by agreement (``source.retained_options``) are not counted, nor
    'check' codes the manifest acknowledges (``source.acknowledged_findings``)."""
    if manifest.format == "dicom_tree":
        from ..deid.audit import audit_folder

        src = manifest.data["source"]
        rep = audit_folder(root, allow=set(src.get("retained_options") or []), ocr=False)
        acknowledged = set(src.get("acknowledged_findings") or [])
        findings = [{"code": f"source:{f['code']}", "count": f["count"], "severity": f["severity"]}
                    for f in rep["findings"]]
        n = sum(f["count"] for f in rep["findings"] if _identifying(f["code"], f["severity"], acknowledged))
        return findings, n
    counts: Counter = Counter()
    slices: Counter = Counter()
    n_identifying = 0
    if manifest.format == "nifti":
        from ..deid.audit import audit_dataset
        from ..ingest.dicomio import read_dataset

        src = manifest.data["source"]
        allow, acknowledged = set(src.get("retained_options") or []), set(src.get("acknowledged_findings") or [])
        for it in items:
            meta = nifti_header_facts(root / it.rel_paths[0])
            for k in meta["text_fields_present"]:
                counts[f"source:nifti_{k}_text_dropped"] += 1
            if meta["extensions"]:
                counts["source:nifti_extensions_dropped"] += 1
            # the authors' proof slices are DICOM files of the source: audited as any DICOM source
            # (decision 2026-11-09, item 1: the slice passes the PHI audit)
            rel = SRC.slice_for(it.rel_paths[0], manifest)
            ds = read_dataset(root / rel) if rel and (root / rel).is_file() else None
            for sev, code in audit_dataset(ds, allow) if ds is not None else []:
                slices[(code, sev)] += 1
                n_identifying += int(_identifying(code, sev, acknowledged))
    findings = [{"code": k, "count": v, "severity": "info"} for k, v in sorted(counts.items())]
    findings += [{"code": f"source:{code}", "count": v, "severity": sev} for (code, sev), v in sorted(slices.items())]
    return findings, n_identifying


def _source_leak_items(root: Path, manifest: Manifest, items: list[SRC.Item]) -> dict[str, list[str]]:
    """Identifying codes per item (DICOM): which elements of a public dataset hold identifying data."""
    from ..deid.audit import audit_dataset
    from ..ingest.dicomio import read_dataset

    allow = set(manifest.data["source"].get("retained_options") or [])
    acknowledged = set(manifest.data["source"].get("acknowledged_findings") or [])
    out: dict[str, list[str]] = {}
    for it in items:
        codes: set[str] = set()
        # a NIfTI item: its proof slice is the DICOM file it brings (decision 2026-11-09, item 1)
        rels = it.rel_paths if manifest.format == "dicom_tree" else \
            [r for r in [SRC.slice_for(it.rel_paths[0], manifest)] if r and (root / r).is_file()]
        for rel in rels:
            ds = read_dataset(root / rel)
            if ds is not None:
                codes |= {code for sev, code in audit_dataset(ds, allow) if _identifying(code, sev, acknowledged)}
        if codes:
            out[it.item_ref] = sorted(codes)
    return out


def _quarantine(m: Manifest, findings: list[dict[str, Any]], received_on: str | None,
                received_archives: list[dict[str, Any]], content: str, n_files: int,
                today: str) -> Quarantined:
    """Record of a quarantined source version and a draft notice to its owner: codes and
    counts only, never values or file names (decision 2026-11-03, item 7)."""
    acknowledged = set(m.data["source"].get("acknowledged_findings") or [])
    leak_codes = [{"code": f["code"].removeprefix("source:"), "count": f["count"], "severity": f["severity"]}
                  for f in findings if _identifying(f["code"].removeprefix("source:"), f["severity"], acknowledged)]
    record = {
        "dataset_id": m.id, "dataset_name": m.data["name"], "manifest_sha256": m.sha256,
        "status": "quarantined", "quarantined_on": today, "rule": "decision 2026-11-03, item 7",
        "version": {"received": received_on, "received_archives": received_archives,
                    "source_content_sha256": content, "source_files": n_files},
        "findings": leak_codes,
        "not_used": "nothing of this version is imported or used for training",
        "resolution": [
            "a clean version provided again by the data owner, imported as a new version",
            "our de-identification, only if the DUA allows de-identification by the recipient: then set "
            "licence.recipient_deidentification: allowed in the manifest, with its reference in licence.quote",
        ],
        "received_files": "hold identifying data; keep them only as the DUA allows until this is resolved",
    }
    lines = [f"- {f['code']}: {f['count']} file(s)" for f in leak_codes] or ["- (see the record)"]
    when = f" (received on {received_on})" if received_on else ""
    sums = ", ".join(r["sha256"][:16] for r in received_archives) or "not recorded"
    notice = (
        f"Subject: {m.data['name']}: identifying data in the delivered DICOM files\n\n"
        f"Our automatic check of the delivered version{when}, archive checksum(s) {sums}, found DICOM "
        f"elements that the agreed de-identification should have removed:\n" + "\n".join(lines) + "\n\n"
        "We have not used this version and will not use it. Could you provide a de-identified version "
        "(DICOM PS3.15 basic profile with the Clean Descriptors and Retain Patient Characteristics options), "
        "or confirm in writing whether the agreement allows us to de-identify it on our side?\n\n"
        "[DRAFT generated by tmjmri: check, complete and sign before sending. It lists element codes and "
        "counts only.]\n")
    return Quarantined(record, notice)


def _write_owner_only(folder: Path, files: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    for name, text in files.items():
        p = folder / name
        p.write_text(text, encoding="utf-8")
        p.chmod(0o600)


def _joint_boxes(it: SRC.Item, ref: F.JointReference | None) -> list[CR.Box]:
    """Joint box(es) of one item: its own side, or both joints for a bilateral series; none for
    a 2D export (no patient geometry) or when the joints of its study are not known."""
    if ref is None:
        return []
    side = it.attrs.get("side")
    if side in ("R", "L"):
        return [CR.joint_box(ref.centers[side])] if side in ref.centers else []
    return [CR.joint_box(c) for _, c in sorted(ref.centers.items())]


def _hull(boxes: list[CR.Box]) -> CR.Box:
    return CR.Box(np.min([b.lo for b in boxes], axis=0), np.max([b.hi for b in boxes], axis=0))


def _ocr_check(path: Path, boxes: list[CR.Box], salt: str) -> dict[str, Any]:
    """Burned-in text in the written pixels (first, middle and last slice), decision
    2026-11-03, item 8: ``none``; ``inside_box`` (text in a joint box) or ``no_box`` (no joint
    box known, e.g. a 2D export) -> exclude; ``margin`` (text only outside the joint box) ->
    crop to the box. Words are kept only as keyed hashes."""
    from ..deid.ocr import confirmed_words, text_digest
    from .imageio import voxel_to_patient

    data, aff, _ = load_nifti(path)
    vol = np.asarray(data, dtype=float)
    while vol.ndim > 3:
        vol = vol[..., 0]
    vol = vol if vol.ndim == 3 else vol[..., None]
    n = vol.shape[2]
    words = []
    for k in sorted({0, n // 2, n - 1}):
        for w in confirmed_words(vol[:, :, k].T):          # rows = j, columns = i
            r0, c0, r1, c1 = w["box"]
            lps = voxel_to_patient(aff, np.array([[c, r, k] for c in (c0 - 0.5, c1 - 0.5) for r in (r0 - 0.5, r1 - 0.5)]))
            words.append({"digest": text_digest(w["text"], salt), "lo": lps.min(axis=0), "hi": lps.max(axis=0)})
    if not words:
        status = "none"
    elif not boxes:
        status = "no_box"
    elif any(b.intersects(w["lo"], w["hi"]) for b in boxes for w in words):
        status = "inside_box"
    else:
        status = "margin"
    return {"status": status, "digests": sorted({w["digest"] for w in words})}


def _crop_output(path: Path, box: CR.Box) -> dict[str, Any] | None:
    """Crop one written image to the joint box (exact voxels); returns what a mask needs to
    follow, or None when the box does not overlap the image."""
    data, aff, facts = load_nifti(path)
    bounds = CR.voxel_bounds(box, data.shape, aff)
    if bounds is None:
        return None
    out, new_aff = CR.crop(data, aff, bounds)
    save_nifti(path, out, new_aff, spacing_known=facts["spacing_known"])
    return {"bounds": bounds, "shape": tuple(data.shape), "affine": aff}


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
            if meta["text_fields_present"] or meta["extensions"] or meta.get("vox_offset") != 352:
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


def _face_one(path: Path, ref: F.JointReference | None, policy: str, n_dims_image: int,
              plane: str | None = None, published: bool = False, fov_mm_2d: float | None = None) -> dict[str, Any]:
    data, aff, facts = load_nifti(path)
    # a volume: from the written file (unknown unit = unknown size); a 2D export: only the field
    # its declared sizes give on a raster of the declared matrix (decision 2026-11-08, item 1)
    spacing_known = (fov_mm_2d is not None) if n_dims_image == 2 else facts["spacing_known"]
    risk = F.face_risk(data.shape, aff, ref, n_dims_image=n_dims_image, spacing_known=spacing_known,
                       plane=plane, published=published, fov_mm_2d=fov_mm_2d)
    # a 2D image is never defaced (no joint geometry to place a cut): kept or excluded
    act = F.decide(risk, ref if n_dims_image == 3 else None, policy)
    info = {"risk": risk["risk"], "basis": risk["basis"], "anterior_reach_mm": risk["anterior_reach_mm"],
            "action": act["action"], "reason": act["reason"], "voxels_zeroed": 0, "dims": n_dims_image}
    if n_dims_image == 2:
        # the declared size checked the width only when the raster matched the declared matrix;
        # otherwise the image is kept unmeasured only because the dataset is published
        # (decisions 2026-11-05, item 3; 2026-11-06 and 2026-11-08, item 1); the exporter rechecks
        info["fov_mm_2d"] = fov_mm_2d
        if fov_mm_2d is None:
            info["spacing"] = "unknown"
    if ref is not None and n_dims_image == 3:
        # scanner coordinates of the joints, exact: the cloud exporter recomputes the face check
        # from them (decision 2026-11-03, item 10)
        info["joint_reference"] = {"centers_lps_mm": {s: [float(v) for v in c] for s, c in sorted(ref.centers.items())}}
    if act["action"] == "deface":
        try:
            data, n = F.deface(data, aff, ref)
        except F.CutCrossesJointBox:          # never cut through a joint box: exclude instead
            info.update(action="exclude", reason="face_cut_would_cross_joint_box")
            return info
        info["voxels_zeroed"] = n
    if act["action"] != "exclude":       # always rewrite: clean header, no extensions
        save_nifti(path, data, aff, spacing_known=facts["spacing_known"])
    return info


def _mm_status(m: Manifest, out_path: Path, it: SRC.Item) -> dict[str, Any]:
    """Whether mm outputs can be derived from one written item.

    H5 (decisions 2026-11-06 and 2026-11-08, item 1): no anatomical check; millimetres only
    from a scale the DICOM itself vouches for — an original MR image with consistent
    pixel-geometry tags (``mm_scale`` of the inventory), or a NIfTI converted from such an image
    whose dcm2niix JSON or DICOM tags (``source.dicom_tags``) match it within the tolerances
    (``classify.nifti_scale_from_tags``). A 2D export is written in pixel units and its scale
    cannot be traced to an original image: ``mm_unavailable`` (assumption 32). Its declared
    pixel size serves only the width check, and only on a raster of the declared matrix
    (assumption 36); a declared size above 0.7 mm still excludes the dataset's images before this
    point (decision 2026-11-03, item 4). A missing pixel size is unknown, never 1.0. The in-plane
    pixel of a volume must also be <= 0.7 mm. ``reasons`` lists every reason, ``reason`` the
    first."""
    reasons: list[str] = []
    scale_reasons: list[str] = []
    out: dict[str, Any] = {}
    if m.format == "image_2d":
        px = None                                   # the file carries no scale
        if it.geometry.get("declared_pixel_mm_trusted") is None:
            reasons.append("pixel_spacing_unknown")
        reasons.append("scale_not_from_original_mr_dicom")
    else:
        facts = nifti_header_facts(out_path)
        a = nifti_affine(out_path)
        px = max(float(np.linalg.norm(a[:3, 0])), float(np.linalg.norm(a[:3, 1]))) if facts["spacing_known"] else None
        if px is None:
            reasons.append("pixel_spacing_unknown")
        if m.format == "dicom_tree" or m.data["source"].get("dicom_tags"):
            scale = it.geometry.get("mm_scale") or {"trusted": False, "reasons": ["not_checked"]}
            if not scale["trusted"]:
                reasons.append("mm_scale_not_trusted")
                scale_reasons = list(scale["reasons"])
            if scale.get("checks"):                 # NIfTI: which comparisons with the tags were made
                out["scale_checks"] = list(scale["checks"])
            if scale.get("waived"):                 # signs of post-processing the dataset documents
                out["scale_waived_by_documentation"] = list(scale["waived"])
        else:
            reasons.append("scale_not_from_original_mr_dicom")
    if px is not None and px > MAX_INPLANE_PIXEL_MM:
        reasons.append("inplane_pixel_gt_0_7mm")
    out = {"pixel_spacing_mm": None if px is None else round(px, 4),
           "mm_outputs": "mm_unavailable" if reasons else "available", **out}
    if reasons:
        out.update(reason=reasons[0], reasons=reasons)
    if scale_reasons:
        out["mm_scale_reasons"] = scale_reasons
    return out


# ------------------------------------------------------------------------------- writing
def _tech_sidecar(it: SRC.Item, manifest: Manifest, orientation: dict[str, Any] | None) -> dict[str, Any]:
    a = it.attrs
    doc = {"Dataset": manifest.id, "SequenceClass": a.get("sequence"), "FatSuppression": a.get("fat_suppression"),
           "Plane": a.get("plane"), "Manufacturer": a.get("vendor"), "ManufacturersModelName": a.get("model"),
           "MagneticFieldStrength": a.get("field_T"), "MRAcquisitionType": a.get("acquisition")}
    if manifest.format == "image_2d" and orientation:
        o = manifest.data["orientation_2d"]
        # the declared size and matrix let the exporter recheck the width; the file is in pixel
        # units and its angles assume square pixels (decision 2026-11-08, items 1 and 2); sizes
        # per axis: resampled to square pixels (decision 2026-11-08 evening, item 2)
        doc.update({"Orientation2D": {"image_right": orientation["image_right"], "image_down": orientation["image_down"]},
                    "PixelSpacingDeclared": o.get("pixel_spacing_mm"), "ImageMatrixDeclared": o.get("image_matrix"),
                    "AspectAssumedSquare": True,
                    # the grid of a known size (model input, not a scale) or square pixels by the
                    # declared ratio (decision 2026-11-08, 22:05, items 1 and 2)
                    "ModelGridMm": it.geometry.get("model_grid_mm"),
                    "ResampledToSquarePixels": True if it.geometry.get("square_by_declared_ratio") else None,
                    "AnglesAssessable": bool(it.geometry.get("angles_assessable", True)),
                    "OrientationVerified": o["verified"]})
    return {k: v for k, v in doc.items() if v is not None}


def _write_image_item(it: SRC.Item, root: Path, dest: Path, manifest: Manifest) -> list[Path]:
    out_dir = dest / "images" / it.subject_ref
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{it.item_ref}.nii.gz"
    orientation = None
    if manifest.format == "nifti":
        data, _, facts = load_nifti(root / it.rel_paths[0])
        # the transform a proof named, the qform included (decision 2026-11-09, item 1)
        save_nifti(target, data, SRC.source_affine(root, it), spacing_known=facts["spacing_known"])
    else:
        orientation = SRC.orientation_for(manifest.data["orientation_2d"], it.attrs.get("side"))
        with SRC.open_image(root / it.rel_paths[0]) as im:
            # grey levels as stored; colour exports (screenshots) are reduced to luminance
            arr = np.asarray(im if im.mode in ("L", "I;16", "I;16B", "I", "F") else im.convert("L"))
        if it.geometry.get("resampled_to"):
            # a known size: onto the model grid (decision 2026-11-08, 22:05, item 1); a published
            # image of unknown size with sizes per axis: square pixels by the declared ratio
            # (evening, item 2); intensities linearly (assumption 35)
            arr = SRC.resample_raster(arr, *it.geometry["resampled_to"], order=1)
        # a 2D export is written in pixel units with the unit "unknown": a declared pixel size
        # serves only the gates (decisions 2026-11-06 and 2026-11-08, item 1), never 1 mm
        save_nifti(target, arr.T[..., None], np.asarray(it.geometry["affine"]), spacing_known=False)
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


def _same_transforms(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """The two NIfTI headers place their voxels alike: pixdim, qfac, both transforms (or both
    absent)."""
    if not np.allclose(a["pixdim"], b["pixdim"], rtol=1e-5, atol=1e-6) or a["qfac"] != b["qfac"]:
        return False
    for k in ("qform", "sform"):
        if (a[k] is None) != (b[k] is None) or (a[k] is not None and not np.allclose(a[k], b[k], atol=1e-4)):
            return False
    return True


def _nifti_mask_affine(root: Path, it: SRC.Item, m_aff: np.ndarray) -> np.ndarray:
    """The LPS affine that places a NIfTI mask (independent review of 2026-11-18, B-01). A mask
    header that cannot be trusted - non-finite, its qform and sform mirrored or turned - stops the
    item, as for an image (decisions 2026-11-08, 22:05 and 23:19). When the image is placed by a
    transform a proof named (decision 2026-11-09, item 1), the mask must carry the image's own
    header and is placed by the same proven transform; its own sform proves nothing."""
    from ..ingest import classify as C
    from .imageio import nifti_header_facts as facts
    from .imageio import nifti_transforms

    mask_path = root / it.mask_rel
    if not facts(mask_path)["transform_finite"]:
        raise MaskMismatch("mask_transform_not_finite")
    m_hdr = nifti_transforms(mask_path)
    stops = C.orientation_stops(m_hdr)
    if it.geometry.get("proven_transform"):
        proven = SRC.source_affine(root, it)
        # the proof of the image covers a mask with the very same header; a mask with a header of
        # its own must agree with itself and place its voxels by the proven transform
        if _same_transforms(m_hdr, nifti_transforms(root / it.rel_paths[0])):
            return proven
        if stops or not np.allclose(m_aff, proven, atol=1e-3):
            raise MaskMismatch("mask_header_differs_from_its_proven_image")
        return m_aff
    if stops:
        raise MaskMismatch(f"mask_{stops[0]}")
    return m_aff


def _write_mask(it: SRC.Item, root: Path, dest: Path, manifest: Manifest, image: Path,
                deface_ref: F.JointReference | None = None, cropped: dict[str, Any] | None = None) -> set[str]:
    """Recode the mask onto its image's grid. When the image was defaced, the mask is cut at
    the same plane (set to ``ignore``), so no label outlines the face; when the image was
    cropped to the joint box (text on its margins), the mask is cropped the same way."""
    values = manifest.data["source"]["masks"]["values"]
    img_aff = nifti_affine(image)
    grid_shape = tuple(int(v) for v in _nifti_shape(image))
    final_aff = img_aff
    if cropped is not None:                      # the mask maps onto the grid before the crop
        grid_shape, img_aff = tuple(cropped["shape"]), cropped["affine"]
    if manifest.format == "nifti":
        m, m_aff, _ = load_nifti(root / it.mask_rel)
        m_aff = _nifti_mask_affine(root, it, m_aff)
    else:
        with SRC.open_image(root / it.mask_rel) as im:
            raw = np.asarray(im)
        w, h = it.geometry["shape"][:2]
        if it.geometry.get("resampled_to") and raw.shape[:2] == (h, w):
            # the mask follows its image, to the nearest pixel (no label value mixed; decision
            # 2026-11-08, 22:05, item 1)
            raw = SRC.resample_raster(raw, *it.geometry["resampled_to"], order=0)
        m = raw.T[..., None]
        m_aff = img_aff
    m = np.asarray(m)
    if m.ndim > 3 or (m.dtype.kind not in "iub" and (not np.all(np.isfinite(m)) or not np.all(np.mod(m, 1) == 0))):
        raise UnknownValue("masks/values", "non_integer_or_non_finite_mask_values")
    m = mask_on_image_grid(m, m_aff, grid_shape, img_aff)
    out = np.zeros(m.shape, dtype=np.uint8)
    for native in np.unique(m):
        key = str(int(native))
        if key not in values:
            raise UnknownValue("masks/values", key)
        out[m == native] = LB.MASK_VALUES[values[key]]
    if deface_ref is not None:
        out, _ = F.deface(out, img_aff, deface_ref, fill=LB.MASK_VALUES["ignore"])
    if cropped is not None:
        out, crop_aff = CR.crop(out, img_aff, cropped["bounds"])
        if not np.allclose(crop_aff, final_aff, atol=1e-3):
            raise MaskMismatch("mask_not_on_image_grid")
    present = {name for name, code in LB.MASK_VALUES.items()
               if name not in ("background", "ignore") and bool((out == code).any())}
    target = dest / "masks" / it.subject_ref / f"{it.item_ref}_mask.nii.gz"
    save_nifti(target, out, final_aff, spacing_known=nifti_header_facts(image)["spacing_known"])
    return present


def _remove_item_files(dest: Path, it: SRC.Item) -> None:
    for sub in ("images", "masks"):
        folder = dest / sub / it.subject_ref
        if folder.is_dir():
            for f in folder.glob(f"{it.item_ref}*"):
                f.unlink()
            if not any(folder.iterdir()):
                folder.rmdir()


def _nifti_shape(path: Path) -> tuple[int, ...]:
    from .imageio import _nib

    return tuple(int(v) for v in _nib().load(str(path)).shape)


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


# ------------------------------------------------------------------------------- crops of whole heads
def _crop_path_ready(joint_template: str | Path | None) -> dict[str, Any]:
    """Everything the crop path needs, or ImportBlocked saying what is missing."""
    from ..localize import joints as LJ

    if joint_template is None:
        raise ImportBlocked("this dataset is imported only as TMJ crops from a joint localization (decisions "
                            "2026-11-01, item 1 and 2026-11-03, item 6): give --joint-template")
    cfg = LJ.load_config()
    pending = LJ.pending_qa_params(cfg)
    if pending:
        raise ImportBlocked("the automatic QA of the joint localization has pending thresholds ("
                            + ", ".join(pending) + "): not imported")
    try:
        jt = LJ.load_joint_template(joint_template)
        LJ._sitk()
    except LJ.LocalizerUnavailable as exc:
        raise ImportBlocked(str(exc)) from None
    template, taff, _ = load_nifti(jt.path)
    return {"jt": jt, "cfg": cfg, "template": template, "template_affine": taff,
            "record": {"method": "affine_registration_to_template", "config_version": cfg["version"],
                       "config_sha256": LJ.config_sha256(), "template": jt.as_record()}}


# names of the two crops of a whole head whose scanner space is not confirmed: the template's
# right and left joints, which are positions along X of the file's world space, not sides
UNCONFIRMED_CROP_LABELS = {"R": "a", "L": "b"}


def _write_joint_crops(it: SRC.Item, root: Path, dest: Path, manifest: Manifest,
                       loc: dict[str, Any]) -> tuple[list[Path], F.JointReference | None]:
    """Localize both joints in a whole-head volume and write the crop of each box that passes
    the automatic QA (decision 2026-11-03, item 6); the full volume is never written. A crop
    carries a side only when the scanner space of the volume is confirmed by the DICOM tags of
    its series (decision 2026-11-08, 23:19, item 1); otherwise ``JointSide`` is null."""
    from ..localize import joints as LJ

    data, _, facts = load_nifti(root / it.rel_paths[0])
    aff = SRC.source_affine(root, it)             # the transform a proof named (2026-11-09, item 1)
    if not facts["spacing_known"]:
        # the localization works in mm: an unknown spatial unit is an unknown voxel size, never
        # taken as 1 mm (decision 2026-11-06, item 1)
        it.excluded = "voxel_size_unknown"
        return [], None
    res = LJ.localize(data, aff, loc["jt"], loc["template"], loc["template_affine"], loc["cfg"],
                      acquisition=it.attrs.get("acquisition") or "3D")
    it.localize = {"cost": res["cost"], "lr_symmetry": res["lr_symmetry"], "sides_kept": res["sides_kept"],
                   "joints": res["joints"]}
    out_dir = dest / "images" / it.subject_ref
    paths, centers = [], {}
    confirmed = bool(it.geometry.get("scanner_space_confirmed"))
    it.localize["sides_confirmed"] = confirmed
    if not confirmed:
        it.notes.append("crop_sides_unknown_scanner_space_not_confirmed")
    for side in LJ.SIDES:
        j = res["joints"][side]
        if not j["passed"]:
            continue
        bounds = CR.voxel_bounds(CR.joint_box(res["centers_lps_mm"][side]), data.shape, aff)
        if bounds is None:
            j["passed"], j["reasons"] = False, j["reasons"] + ["box_not_inside_volume"]
            continue
        crop_data, crop_aff = CR.crop(data, aff, bounds)
        out_dir.mkdir(parents=True, exist_ok=True)
        label = side if confirmed else UNCONFIRMED_CROP_LABELS[side]
        target = out_dir / f"{it.item_ref}_{label}.nii.gz"
        save_nifti(target, crop_data, crop_aff)
        sidecar = {**_tech_sidecar(it, manifest, None), "JointSide": side if confirmed else None,
                   "JointCrop": "template_registration"}
        (out_dir / f"{it.item_ref}_{label}.json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
        paths.append(target)
        centers[side] = res["centers_lps_mm"][side]
    if not paths:
        it.excluded = "joint_localization_failed"
    return paths, (F.JointReference(centers) if centers else None)


# ------------------------------------------------------------------------------- main
def import_dataset(manifest_ref: str | Path, source: str | Path, out: str | Path, *, convert: bool = True,
                   ocr: bool = False, ocr_review: bool = False, qa_sheet: bool = True,
                   now: _dt.datetime | None = None,
                   git_sha: str | None = None, git_dirty: bool | None = None, salt: str | None = None,
                   key_dir: str | Path | None = None, archives: list[str | Path] | None = None,
                   received: str | None = None, joint_template: str | Path | None = None) -> ImportResult:
    """Import one dataset.

    * ``archives``/``received``: the archive(s) the source was unpacked from and the date they
      were received; recorded with their checksums (the stage-1 gate needs both).
    * ``git_sha``/``git_dirty``: commit of the importer; unknown or uncommitted changes leave
      the gate unmet.
    * The salt of the refs comes from the key store (``key_dir``, default
      :func:`keys.default_key_dir`) and is created there on first import. ``salt`` overrides
      it (tests).
    """
    m = load_manifest(manifest_ref)
    errs = LB.label_map_errors(m.data)
    if errs:
        raise ManifestError("label map is not valid:\n  " + "\n  ".join(errs[:30]))
    if m.data["face_policy"] == "undecided":
        raise ImportBlocked("face policy of this dataset is undecided (decision requested): not imported")
    if (m.format == "image_2d" and m.data["access"] != "open"
            and not (m.data["orientation_2d"].get("pixel_spacing_mm") and m.data["orientation_2d"].get("image_matrix"))):
        # Decisions 2026-11-06, item 1, and 2026-11-08, item 1: no anatomical scale; an
        # unpublished 2D dataset is imported only with the pixel size and the image matrix its
        # source states (the size is trusted only on a raster of that matrix)
        raise ImportBlocked("an unpublished 2D dataset without a declared pixel size and image matrix is not "
                            "imported (decisions 2026-11-06, item 1, and 2026-11-08, item 1): ask the authors for both")
    localizer = None
    if m.data["face_policy"] == "crop_to_joints":
        # Decision 2026-11-01, item 1: whole-head data only as crops of the TMJ regions, from a
        # joint localization; decision 2026-11-03, item 6: the QA of the localization is
        # automatic. Nothing runs without a joint template and approved QA thresholds.
        localizer = _crop_path_ready(joint_template)
    if m.data["licence"]["cloud_processing"] == "forbidden":
        raise ImportBlocked("the licence forbids cloud processing: dataset not used (answers, question 3)")
    root, out_root = Path(source), Path(out)
    if not root.is_dir():
        raise ImportBlocked("source folder not found")
    from .cloud import CloudFolderError, refuse_cloud_target

    try:   # the shareable output, the local-only folder beside it and the key store
        refuse_cloud_target(out_root, "tmjmri dataset import")
        refuse_cloud_target(Path(key_dir).expanduser() if key_dir else (None if salt else K.default_key_dir()),
                            "the key store")
    except CloudFolderError as exc:
        raise ImportBlocked(str(exc)) from None
    dest, private = out_root / m.id, out_root / f"{m.id}.private"
    if dest.exists() or private.exists():
        raise ImportBlocked(f"output for '{m.id}' exists already: remove it or choose another --out")
    stamp = now or _dt.datetime.now(_dt.timezone.utc)
    received_on = _received_date(received, stamp.date())
    try:
        received_files = PV.received_items(archives)
    except FileNotFoundError:
        raise ImportBlocked("an --archive file was not found") from None
    except (OSError, ValueError, EOFError, zipfile.BadZipFile, tarfile.TarError) as exc:
        raise ImportBlocked(f"an --archive file could not be read ({type(exc).__name__})") from None
    key_file = None
    if salt is None:
        kdir = Path(key_dir).expanduser() if key_dir else K.default_key_dir()
        try:
            K.check_apart(kdir, root, out_root)
            salt, _ = K.salt_for(m.id, kdir)
        except K.KeyStoreError as exc:
            raise ImportBlocked(str(exc)) from None
        key_file = kdir / f"{m.id}.salt"
    tmp, tmp_private = out_root / f".{m.id}.partial", out_root / f".{m.id}.private.partial"
    for p in (tmp, tmp_private):
        if p.exists():
            shutil.rmtree(p)
    tmp.mkdir(parents=True)
    tmp_private.mkdir(parents=True, mode=0o700)
    error_file = out_root / f"{m.id}.import_error.private.txt"
    error_file.unlink(missing_ok=True)
    try:
        card = _run(m, root, tmp, tmp_private, convert=convert, ocr=ocr, ocr_review=ocr_review,
                    qa_sheet=qa_sheet, now=stamp, localizer=localizer,
                    git_sha=git_sha, git_dirty=git_dirty, salt=salt, received_on=received_on,
                    received_files=received_files)
        _lock_down(tmp_private)
    except BaseException as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(tmp_private, ignore_errors=True)
        if isinstance(exc, Quarantined):
            _write_owner_only(out_root / f"{m.id}.quarantine.private",
                              {"quarantine.json": json.dumps(exc.record, ensure_ascii=False, indent=2) + "\n",
                               "notice_to_owner.txt": exc.notice})
        if isinstance(exc, UnknownValue):
            # local only: the operator needs the value to extend the manifest map
            error_file.write_text(f"{exc.what}\t{exc.value!r}\n", encoding="utf-8")
            error_file.chmod(0o600)
        raise
    tmp.rename(dest)
    tmp_private.rename(private)
    return ImportResult(dest, private, card, key_file)


def _run(m: Manifest, root: Path, dest: Path, private: Path, *, convert: bool, ocr: bool, ocr_review: bool,
         qa_sheet: bool, localizer: dict[str, Any] | None = None,
         now: _dt.datetime, git_sha: str | None, git_dirty: bool | None, salt: str, received_on: str | None,
         received_files: list[dict[str, Any]]) -> dict[str, Any]:
    from ..schemas import validate

    rels_all = SRC.list_files(root, None, None)
    lines, nbytes, content = hash_sources(root, rels_all)
    (private / "checksums.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    archives = _declared_archives(m, received_files)
    received_archives = _card_received(m, received_files)
    # every source file must come from what was received (an archive member or a plain file)
    members = set().union(*(r["members"] for r in received_files)) if received_files else set()
    uncovered = [line.split("  ", 1)[1] for line in lines if line.split("  ", 1)[0] not in members]
    coverage = {"files": len(lines), "covered": len(lines) - len(uncovered)}
    with open(private / "received_files.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["label", "file_name", "sha256", "bytes", "kind"])
        for r in received_files:
            w.writerow([r["label"], r["name"], r["sha256"], r["bytes"], r["kind"]])
    if received_files and uncovered:
        (private / "source_files_not_received.txt").write_text("\n".join(uncovered) + "\n", encoding="utf-8")
    options = {"convert": convert, "ocr": ocr, "ocr_review": ocr_review, "qa_sheet": qa_sheet}
    environment = PV.environment(dcm2niix=m.format == "dicom_tree" and convert, ocr=ocr)
    package_sha256 = PV.package_sha256()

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
    if m.format == "image_2d":
        # decision 2026-11-03, item 4: the defining criterion of a usable 2D export is the
        # pixel size <= 0.7 mm (stage-0 quality gate). A declared size describes the acquisition
        # itself, whatever the raster or the matrix: above 0.7 mm the acquisition is coarse for
        # any raster, so every image is excluded; at most 0.7 mm it confirms nothing (decisions
        # 2026-11-08 evening, item 1, and 23:19, item 2). With a size per axis the coarser counts
        declared = SRC.declared_spacing(m.data["orientation_2d"])
        if declared and max(declared) > MAX_INPLANE_PIXEL_MM:
            for it in items:
                it.excluded = it.excluded or "inplane_pixel_gt_0_7mm"
    source_findings, source_leaks = _source_audit(root, m, items)
    pixel_flagged = any(f["code"].removeprefix("source:") in PIXEL_SOURCE_CODES for f in source_findings)
    # Decision 2026-11-03, item 7: identifying data in the source stops, it is not recorded and
    # passed over. DUA data: the version is quarantined, unless the DUA allows de-identification
    # by the recipient. Public data: the element is excluded and the platform notified.
    recipient_deidentified = False
    if source_leaks:
        if m.data["access"] == "open":
            leaky = _source_leak_items(root, m, items)
            for it in items:
                if it.item_ref in leaky:
                    it.excluded = it.excluded or "source_phi_found_platform_to_notify"
            with open(private / "platform_notice_items.csv", "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["item_ref", "source_paths", "codes"])
                for it in items:
                    if it.item_ref in leaky:
                        w.writerow([it.item_ref, ";".join(it.rel_paths), ";".join(leaky[it.item_ref])])
            (private / "notice_to_platform.txt").write_text(
                f"Subject: {m.data['name']}: identifying data in published DICOM files\n\n"
                f"Our automatic check found DICOM elements that identify a person in {len(leaky)} published "
                "item(s); the files are listed in platform_notice_items.csv (check that list before sending). "
                "We excluded them from our use.\n\n[DRAFT generated by tmjmri: check and complete before "
                "sending.]\n", encoding="utf-8")
        elif m.data["licence"].get("recipient_deidentification") == "allowed":
            recipient_deidentified = True
        else:
            raise _quarantine(m, source_findings, received_on, received_archives, content, len(rels_all),
                              now.date().isoformat())
    if ocr:
        from ..deid.audit import ocr_available

        if not ocr_available():
            raise ImportBlocked("--ocr needs the tesseract binary")

    refs = _joint_refs(items)
    policy = m.data["face_policy"]
    face_rule = "check"          # crops of whole-head volumes are checked like any volume
    face_basis: Counter = Counter()
    face_actions: Counter = Counter()
    mask_counts: Counter = Counter()
    ocr_excluded = ocr_cropped = 0
    ocr_rows: list[list[str]] = []
    item_rows = []
    mm_by_item: dict[str, dict[str, Any]] = {}
    for it in items:
        it_out: list[str] = []
        face: dict[str, Any] | None = None
        if not it.excluded and (convert or m.format != "dicom_tree"):
            try:
                if m.format == "dicom_tree":
                    from ..ingest.convert import convert_files

                    paths, _ = convert_files([root / r for r in it.rel_paths], dest / "images" / it.subject_ref,
                                             it.item_ref)
                elif localizer is not None:
                    paths, crop_ref = _write_joint_crops(it, root, dest, m, localizer)
                    refs[_ref_key(it)] = crop_ref
                else:
                    paths = _write_image_item(it, root, dest, m)
            except ImportBlocked:
                raise
            except Exception as exc:  # conversion problems exclude the item, never the dataset
                it.excluded = f"conversion_failed:{type(exc).__name__.lower()}"
                paths = []
                _remove_item_files(dest, it)        # nothing half-written stays in the shareable folder
            n_dims = 2 if m.format == "image_2d" else 3
            infos = []
            for p in paths:
                info = _face_one(p, refs.get(_ref_key(it)), face_rule, n_dims, it.attrs.get("plane"),
                                 published=m.data["access"] == "open",
                                 fov_mm_2d=it.geometry.get("fov_mm_2d") if n_dims == 2 else None)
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
            cropped: dict[str, Any] | None = None
            if it_out and ocr:
                # decision 2026-11-03, item 8: text in the joint box (or no box known) -> exclude;
                # text only on the margins -> keep the crop to the box; a second OCR pass at a
                # higher resolution filters texture; words only as keyed hashes
                boxes = _joint_boxes(it, refs.get(_ref_key(it)))
                checks = {o: _ocr_check(dest / o, boxes, salt) for o in it_out}
                worst = max((c["status"] for c in checks.values()),
                            key=("none", "margin", "inside_box", "no_box").index)
                if worst == "margin":
                    hull = _hull(boxes)
                    for o, c in checks.items():
                        if c["status"] == "margin":
                            info = _crop_output(dest / o, hull)
                            again = _ocr_check(dest / o, boxes, salt)["status"] if info else "no_box"
                            if again != "none":
                                worst = "inside_box"
                                break
                            if o == it_out[0]:
                                cropped = info
                for o, c in checks.items():
                    ocr_rows.append([it.item_ref, o, c["status"], str(len(c["digests"])), ";".join(c["digests"])])
                if worst in ("inside_box", "no_box"):
                    if ocr_review:   # optional local review set; nothing waits for it
                        review = private / "ocr_excluded"
                        review.mkdir(exist_ok=True)
                        shutil.copy2(dest / it_out[0], review / f"{it.item_ref}.nii.gz")
                    _remove_outputs(dest, it_out)
                    it_out, it.excluded, cropped = [], "burned_in_text_suspected", None
                    ocr_excluded += 1
                elif worst == "margin":
                    it.notes.append("margin_text_cropped_to_joint_box")
                    ocr_cropped += 1
            if it.mask_rel and it_out and not it.excluded:
                try:
                    cut = refs.get(_ref_key(it)) if face and face["action"] == "deface" else None
                    mask_counts.update(_write_mask(it, root, dest, m, dest / it_out[0], deface_ref=cut,
                                                   cropped=cropped))
                    it_out.append(f"masks/{it.subject_ref}/{it.item_ref}_mask.nii.gz")
                except MaskMismatch as exc:
                    _remove_outputs(dest, it_out)
                    it_out, it.excluded = [], str(exc)
        elif not it.excluded:
            it.notes.append("not_converted_dry_run")
        if it_out and not it.excluded:
            mm_by_item[it.item_ref] = _mm_status(m, dest / it_out[0], it)
        item_rows.append((it, it_out, face))

    records = _label_records(m, items, root)

    # splits (patient level, stable). Decision 2026-11-03, item 9: the external test is a whole
    # held-out centre or scanner. A patient with series from a held-out scanner AND from
    # others keeps the split of his hash and his held-out series are dropped: a new series must
    # not move a patient from a training split into the external test (an earlier model would
    # then be tested on its own training patient). Our reading, assumption 25.
    sp = m.data["splits"]
    held = sp.get("external_test_scanners") or []
    if held:
        per_patient: dict[str, list[SRC.Item]] = defaultdict(list)
        for it in items:
            if not it.excluded:
                per_patient[it.subject_key].append(it)
        for its in per_patient.values():
            on_held = [it for it in its if SP.held_scanner({(it.attrs.get("vendor"), it.attrs.get("model"))}, held)]
            if on_held and len(on_held) < len(its):
                for it in on_held:
                    it.excluded = "held_out_scanner_series_of_a_hash_split_patient"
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
        pat = patients.setdefault(it.subject_key, {
            "center": it.attrs.get("center"), "scanners": set(),
            "label": "|".join(sorted(first_target.get(it.subject_key, set()))) or None})
        if it.attrs.get("vendor") is not None:
            pat["scanners"].add((it.attrs.get("vendor"), it.attrs.get("model")))
    assignment = SP.assign(patients, seed=sp["seed"], ratios=sp["ratios"], stratify=sp.get("stratify"),
                           external_test_centers=sp.get("external_test_centers"),
                           external_test_scanners=sp.get("external_test_scanners"))
    mm_items: Counter = Counter()
    for it in items:
        if not it.excluded and mm_by_item.get(it.item_ref, {}).get("mm_outputs") == "available":
            mm_items[assignment.get(it.subject_key)] += 1
    split_summary = SP.summary(assignment, by_patient_items, seed=sp["seed"], ratios=sp["ratios"],
                               stratify=sp.get("stratify"), external_test_centers=sp.get("external_test_centers"),
                               patients=patients, external_test_scanners=sp.get("external_test_scanners"),
                               mm_items=dict(mm_items))
    unmatched = SP.unmatched_external(patients, sp.get("external_test_centers"), held)
    if unmatched:
        split_summary["external_test_unmatched"] = unmatched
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
                                 # aspect_assumed_square: a 2D export, whose angles assume square
                                 # pixels (decision 2026-11-08, item 2); proven_transform: the one a
                                 # proof named and the file is written with (2026-11-09, item 1);
                                 # scanner_space_confirmed: X may give a side (23:19, item 1)
                                 "plane_geometry": {k: it.geometry.get(k) for k in ("plane", "obliquity_deg", "center_lps_mm",
                                                                                   "aspect_assumed_square", "angles_assessable",
                                                                                   "proven_transform", "scanner_space_confirmed")
                                                    if it.geometry.get(k) is not None},
                                 "face": face, "mm": mm_by_item.get(it.item_ref),
                                 "localize": it.localize,
                                 "excluded": it.excluded, "notes": sorted(set(it.notes)),
                                 "outputs": it_out}, ensure_ascii=False) + "\n")
    with open(dest / "labels.jsonl", "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, ensure_ascii=False) + "\n")
    subjects = {it.subject_ref: assignment[it.subject_key] for it in items if it.subject_key in assignment}
    (dest / "splits.json").write_text(json.dumps({"subjects": dict(sorted(subjects.items())),
                                                  "summary": split_summary}, indent=2) + "\n", encoding="utf-8")
    if inventory is not None:
        inventory.pop("generated_at", None)   # no time in the data files; the card has the date
        validate("series_inventory", inventory)
        (dest / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    if ocr_rows:   # local only: keyed hashes of the recognised words, never the words
        with open(private / "ocr_findings.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["item_ref", "output", "status", "words", "word_hmacs"])
            w.writerows(ocr_rows)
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
    acceptance_reasons: list[str] = []
    if m.format == "image_2d":
        o = m.data["orientation_2d"]
        if not o["verified"]:
            limitations.append("orientation_2d_not_verified")
        if not o.get("pixel_spacing_mm"):
            limitations.append("pixel_spacing_unknown_mm_outputs_not_assessable")
        elif not o.get("image_matrix"):
            # the declared size is trusted only on a raster of the declared matrix (2026-11-08, item 1)
            limitations.append("image_matrix_not_declared_width_not_checked")
        # decision 2026-11-08, item 2: angles on a 2D export assume square pixels (band 7 deg) and
        # such images enter no acceptance criterion
        limitations.append("aspect_assumed_square_not_in_acceptance")
        acceptance_reasons.append("aspect_assumed_square")
        kept = [it for it in items if not it.excluded]
        if any("raster_not_proportional_to_declared_matrix" in it.notes for it in kept):
            # decision 2026-11-08, 22:05, item 2: a published raster not proportional to the declared
            # matrix — cropping cannot be told from non-uniform scaling, so no angle is computed
            limitations.append("angles_not_assessable_raster_not_proportional_to_declared_matrix")
        if any("declared_sizes_differ_without_matrix" in it.notes for it in kept):
            # decision 2026-11-08, 23:19, item 2: sizes per axis without the matrix — no angle
            limitations.append("angles_not_assessable_sizes_per_axis_without_matrix")
    if m.format == "image_2d" or (m.format == "nifti" and not m.data["source"].get("dicom_tags")):
        # H5 (decisions 2026-11-06 and 2026-11-08, item 1): the scale cannot be traced to an
        # original MR image (a NIfTI can, through its dcm2niix JSON or DICOM tags)
        limitations.append("mm_outputs_need_original_mr_dicom")
    if any(v.get("scale_waived_by_documentation") and v["mm_outputs"] == "available" for v in mm_by_item.values()):
        # decision 2026-11-08 evening, item 3: mm kept despite signs of post-processing, because
        # the dataset's documentation describes it (the manifest names where)
        limitations.append("mm_scale_relies_on_documented_postprocessing")
    if not ocr and m.format != "image_2d":
        limitations.append("pixel_text_not_screened")
    if recipient_deidentified:
        limitations.append("source_phi_removed_by_recipient_as_the_dua_allows")
    elif source_leaks and m.data["access"] == "open":
        limitations.append("source_phi_items_excluded_platform_to_notify")
    limitations += [f"{k}:{v}" for k, v in sorted(notes.items())]
    if m.data["labels"]["level"] != "none":
        limitations.append("opening_adequacy_not_in_labels")
    if split_summary.get("external_test_unmatched"):
        limitations.append("external_test_entries_matched_no_patient")

    def card_doc(output_findings: list[dict[str, Any]], qa_note: str | None,
                 outputs: tuple[int, str] = (0, "0" * 64)) -> dict[str, Any]:
        leaks = sum(f["count"] for f in output_findings)
        reasons = []
        if not labelled:
            reasons.append("no_tmj_labels")
        if not all_classified:
            reasons.append("series_not_all_classified")
        if leaks:
            reasons.append("output_phi_leaks")
        if (m.format == "image_2d" or pixel_flagged) and not ocr:
            # 2D exports, and any source whose DICOM says the pixels hold text (burned-in
            # annotation, secondary capture): headers cannot be cleaned of it, OCR must run
            reasons.append("burned_in_text_not_screened")
        if m.format == "dicom_tree" and not convert:
            reasons.append("dry_run_face_not_checked")
        if notes.get("patient_id_missing_study_used"):
            reasons.append("patient_grouping_uncertain")
        if split_summary["leakage_check"] != "pass":
            reasons.append("split_leakage")
        if split_summary["proportions"]["check"] == "fail":
            # decision 2026-11-03, item 9: up to +-5 % is acceptable; the remedy is adding
            # patients, never moving them
            reasons.append("split_proportions_outside_tolerance")
        if not received_archives or not received_on:
            reasons.append("source_archive_not_recorded")
        elif coverage["covered"] < coverage["files"]:
            reasons.append("source_not_from_received_files")
        if archives and any(r["declared_name"] is None for r in received_archives):
            reasons.append("received_file_not_declared_by_manifest")
        if not git_sha or git_dirty is None:
            reasons.append("importer_commit_unknown")
        elif git_dirty:
            reasons.append("importer_uncommitted_changes")
        findings = output_findings + source_findings
        if ocr_excluded:
            findings = findings + [{"code": "output:burned_in_text_items_excluded", "count": ocr_excluded,
                                    "severity": "info"}]
        if ocr_cropped:
            findings = findings + [{"code": "output:margin_text_items_cropped_to_joint_box", "count": ocr_cropped,
                                    "severity": "info"}]
        return {
            "schema_version": CARD_SCHEMA_VERSION,
            "dataset": {"id": m.id, "name": m.data["name"], "version": m.data.get("version"),
                        "access": m.data["access"], "homepage": m.data.get("homepage"),
                        "citation": m.data.get("citation"), "manifest_sha256": m.sha256, "manifest_status": m.status},
            "licence": m.data["licence"],
            "obligations": _obligations(m),
            "import": {"date": now.isoformat(timespec="seconds"),
                       "software": {"name": "dental-tmj-mri", "version": __version__, "git_sha": git_sha,
                                    "git_dirty": git_dirty, "package_sha256": package_sha256,
                                    "environment": environment},
                       "options": options,
                       "received": received_on, "received_archives": received_archives,
                       "source_files": len(rels_all), "source_bytes": nbytes, "content_sha256": content,
                       "source_coverage": coverage,
                       "archives": archives, "outputs_files": outputs[0], "outputs_sha256": outputs[1],
                       **({"localizer": localizer["record"]} if localizer else {})},
            "counts": {"subjects": len({it.subject_key for it in items}),
                       "items": len(items) + sum(skipped.values()),
                       "items_kept": sum(1 for it in items if not it.excluded),
                       "items_excluded": sum(1 for it in items if it.excluded) + sum(skipped.values()),
                       "items_mm_unavailable": sum(1 for v in mm_by_item.values()
                                                   if v["mm_outputs"] == "mm_unavailable"),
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
                       "reference_standard": m.data["labels"].get("reference_standard", "unknown"),
                       **lab_summary, "masks": dict(sorted(mask_counts.items()))},
            "splits": split_summary,
            "exclusions": [{"reason": k, "count": v} for k, v in sorted(exclusions.items())],
            "gate_stage1": {"labelled_tmj_cohort": labelled, "all_series_classified": all_classified,
                            "zero_phi_leaks": leaks == 0, "met": not reasons, "reasons": reasons},
            "intended_use": list(m.data["use"]),
            # whether this dataset may enter an acceptance criterion at all (decision 2026-11-08,
            # item 2); the safety gate refuses a dataset that may not (integrity._bind_safety_metric)
            "acceptance": {"eligible": not acceptance_reasons, "reasons": list(acceptance_reasons)},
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
            review = sorted((private / "ocr_excluded").glob("*.nii.gz")) if ocr_excluded and ocr_review else []
            if review:   # local only: the pixels may hold text; captions carry hashes, never the text
                digest = {r[0]: (r[4].split(";")[0][:8] if r[4] else "") for r in ocr_rows}
                contact_sheet([(p, f"{p.name[:-7]} #{digest.get(p.name[:-7], '')}", {}) for p in review],
                              private / "qa_ocr_excluded.png", seed=m.data["splits"]["seed"], n=24)
        except Exception as exc:  # the QA sheet never decides an import
            qa_note = f"qa_sheet_failed:{type(exc).__name__.lower()}"

    # provenance.json (what defines the import) -> files.sha256 (dataset hash) -> data card;
    # everything shareable is scanned and the three are rewritten until the findings settle
    from .card import render_markdown

    secret = _secret_strings(root, m, items)
    findings: list[dict[str, Any]] = []
    for _ in range(3):
        PV.write_provenance(dest, card_doc(findings, qa_note))
        card = card_doc(findings, qa_note, PV.write_file_hashes(dest))
        validate("data_card", card)
        (dest / "data_card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (dest / "data_card.md").write_text(render_markdown(card), encoding="utf-8")
        new = _scan_output(dest, secret)
        if new == findings:
            break
        findings = new
    else:
        raise RuntimeError("output scan did not settle")
    return card
