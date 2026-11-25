"""Reading a scan segmented by dental-seg: its document (schema ``dental-seg/2.0``) and the mesh it labels (photo
audit P2-02; the platform's request ЗК-11).

dental-seg writes, per scan, ``<scan_id>.json`` with one code per vertex of the mesh it read (``labels``), in the
codes of its ``label_codes.csv``: teeth 11-48 and 51-85, gingiva 0, an object 99 (attachment, bracket, scan body
...), regions 100-104 (base, palate, soft tissue, artifact, torus), a supernumerary tooth 200 + the nearest
position, 255 unknown. How this module reads each code is the table ``config/seg_label_codes.csv`` (the roles
``tooth``, ``gingiva``, ``other``, ``supernumerary``, the same split as dental-seg's own v1 down-mapping); the
repository test ``tests/test_seg_photo_contract.py`` holds the table to dental-seg's and runs a scan through
dental-seg's pipeline into this reader. A code the table does not know is refused, never guessed.

The mesh is either the file dental-seg read - its sha256 is the document's ``provenance.input_sha256``; an STL is
welded as dental-seg welds it, and coordinates are scaled by ``mesh.scale_to_mm`` - or dental-seg's labelled
export ``<scan_id>_segmented.ply`` (mm, the codes in the vertex property ``code``). Any other mesh is refused: the
labels of one mesh on another would name other teeth.

What dental-seg withholds is not used: a document it refused (a quality flag of severity ``refuse``), whose
labelling it deferred (``meta.deferred_reason``) or whose units it could not determine raises ``ScanNotUsable``
with the reasons, and the photos are analysed without that scan. A document of a draft this reader was not checked
against is refused as a changed contract.

Messages name the document's file name and its pseudonymous scan id, never a folder.
"""
from __future__ import annotations

import csv
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from .io import OTHER, JawMesh, _stl_corners, derive_instances, read_obj, read_ply

SCHEMA = "dental-seg/2.0"
DRAFTS = ("2.0.0-draft.5",)      # the drafts this reader was checked against (tests/test_seg_photo_contract.py)
ROLES = ("tooth", "gingiva", "other", "supernumerary")
STATUSES = ("auto", "draft", "labeled", "reviewed")


class ScanNotUsable(Exception):
    """dental-seg withheld this scan (refused it, deferred its labelling, units unknown): the photos go on without
    it. ``reasons`` are short codes with dental-seg's own flag names, no file names."""

    def __init__(self, scan_id: str, reasons: list[str]):
        super().__init__(f"{scan_id}: " + "; ".join(reasons))
        self.scan_id, self.reasons = scan_id, list(reasons)


@lru_cache(maxsize=1)
def code_roles() -> dict[int, str]:
    """``{dental-seg code: role}`` from ``config/seg_label_codes.csv``."""
    from ..core.config import find_config_root

    out: dict[int, str] = {}
    with open(find_config_root() / "seg_label_codes.csv", newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            role = row["role"].strip()
            if role not in ROLES:
                raise ValueError(f"seg_label_codes.csv: role {role!r} of code {row['code']} is not one of {ROLES}")
            out[int(row["code"])] = role
    return out


def weld_like_dental_seg(corners: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """dental-seg's weld of an STL triangle soup (``alignerseg.geometry.merge_duplicate_vertices``): corners equal
    after rounding to 1e-6 are one vertex, numbered in order of first appearance; faces keep their order."""
    corners = np.asarray(corners, dtype=np.float64)
    if not len(corners):
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
    _, first, inverse = np.unique(np.round(corners, 6), axis=0, return_index=True, return_inverse=True)
    order = np.argsort(first, kind="stable")
    remap = np.empty_like(order)
    remap[order] = np.arange(len(order))
    return corners[first[order]], remap[inverse.reshape(-1)].reshape(-1, 3).astype(np.int64)


def _flags(quality: dict[str, Any], severity: str) -> list[str]:
    return sorted({str(f.get("code")) for f in quality.get("flags") or [] if isinstance(f, dict)
                   and f.get("severity") == severity})


def withheld(doc: dict[str, Any]) -> list[str]:
    """Why dental-seg withholds the labels of this document (empty: it does not)."""
    meta, mesh, quality = doc.get("meta") or {}, doc.get("mesh") or {}, doc.get("quality") or {}
    reasons = [f"refused: {c}" for c in _flags(quality, "refuse")]
    if meta.get("deferred_reason"):
        reasons.append(f"deferred: {meta['deferred_reason']}")
    if mesh.get("scale_to_mm") is None and not reasons:      # a refusal has no units either: it is the reason
        reasons.append("units: not determined")
    return reasons


def read_document(doc_path: str | Path) -> dict[str, Any]:
    """The document, checked for what this reader relies on (ValueError otherwise)."""
    doc_path = Path(doc_path)
    name = doc_path.name
    try:
        doc = json.loads(doc_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{name}: not a JSON document ({exc.__class__.__name__})") from None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise ValueError(f"{name}: not a dental-seg {SCHEMA} document")
    if doc.get("schema_draft") not in DRAFTS:
        raise ValueError(f"{name}: dental-seg document draft {doc.get('schema_draft')!r} is not one this reader was "
                         f"checked against ({', '.join(DRAFTS)}): the contract changed - update "
                         "photoanalysis.stl.seg2 together with tests/test_seg_photo_contract.py")
    if doc.get("jaw") not in ("upper", "lower"):
        raise ValueError(f"{name}: 'jaw' must be 'upper' or 'lower'")
    if (doc.get("meta") or {}).get("status") not in STATUSES:
        raise ValueError(f"{name}: meta.status {(doc.get('meta') or {}).get('status')!r} is not one of {STATUSES}")
    if not isinstance(doc.get("labels"), list):
        raise ValueError(f"{name}: 'labels' must be a list with one code per vertex")
    return doc


def _mesh_of(doc: dict[str, Any], mesh_path: Path, n_labels: int, name: str) -> tuple[np.ndarray, np.ndarray, str]:
    raw = mesh_path.read_bytes()
    suffix = mesh_path.suffix.lower()
    if hashlib.sha256(raw).hexdigest() == (doc.get("provenance") or {}).get("input_sha256"):
        if suffix == ".stl":
            corners, _ = _stl_corners(raw, mesh_path.name)
            verts, faces = weld_like_dental_seg(corners)
        elif suffix == ".ply":
            verts, faces, _ = read_ply(mesh_path)
        elif suffix == ".obj":
            verts, faces = read_obj(mesh_path)
        else:
            raise ValueError(f"{name}: unsupported mesh format {suffix!r} (expected .stl, .ply or .obj)")
        return verts * float(doc["mesh"]["scale_to_mm"]), faces, "input"
    if suffix == ".ply":
        verts, faces, props = read_ply(mesh_path)
        code = props.get("code")
        if code is not None and len(code) == n_labels and np.array_equal(np.asarray(code, dtype=np.int64),
                                                                          np.asarray(doc["labels"], dtype=np.int64)):
            return verts, faces, "segmented_export"
    raise ValueError(f"{name}: the mesh given is neither the file this document labels (its sha256 differs from "
                     "provenance.input_sha256) nor dental-seg's labelled export of it (<scan_id>_segmented.ply): "
                     "labels on another mesh would name other teeth")


def load_seg2_jaw(doc_path: str | Path, mesh_path: str | Path) -> JawMesh:
    """One jaw from dental-seg's 2.0 document and the mesh it labels. Raises ``ScanNotUsable`` for a scan dental-seg
    withheld and ValueError for anything inconsistent."""
    doc_path, mesh_path = Path(doc_path), Path(mesh_path)
    doc = read_document(doc_path)
    name = doc_path.name
    scan_id = str(doc.get("scan_id") or "scan")
    reasons = withheld(doc)
    if reasons:
        raise ScanNotUsable(scan_id, reasons)
    codes = np.asarray(doc["labels"], dtype=np.int64)
    verts, faces, mode = _mesh_of(doc, mesh_path, len(codes), name)
    n_doc = (doc.get("mesh") or {}).get("n_vertices")
    if len(codes) != len(verts) or (n_doc is not None and int(n_doc) != len(verts)):
        raise ValueError(f"{name}: {len(codes)} labels and n_vertices {n_doc} for {len(verts)} mesh vertices")
    roles = code_roles()
    present = [int(c) for c in np.unique(codes)]
    unknown = [c for c in present if c not in roles]
    if unknown:
        raise ValueError(f"{name}: codes {unknown[:12]} are not in dental-seg's label table as this reader knows it "
                         "(config/seg_label_codes.csv)")
    labels = np.zeros(len(codes), dtype=np.int64)
    for c in present:
        role = roles[c]
        labels[codes == c] = c if role == "tooth" else (0 if role == "gingiva" else OTHER)
    source = {"format": SCHEMA, "draft": doc["schema_draft"], "scan_id": scan_id, "labels": name,
              "mesh": mesh_path.name, "mesh_format": mesh_path.suffix.lower().lstrip("."), "mesh_mode": mode,
              "label_status": doc["meta"]["status"],
              "supernumerary_near": sorted(c - 200 for c in present if roles[c] == "supernumerary"),
              "other_codes": sorted(c for c in present if roles[c] in ("other", "supernumerary")),
              "review_flags": _flags(doc.get("quality") or {}, "review"), "instances": "derived_from_labels"}
    try:
        return JawMesh(verts, faces, labels, derive_instances(labels), doc["jaw"],
                       None if doc.get("id_patient") is None else str(doc["id_patient"]), source)
    except ValueError as exc:
        raise ValueError(f"{name}: {exc}") from None
