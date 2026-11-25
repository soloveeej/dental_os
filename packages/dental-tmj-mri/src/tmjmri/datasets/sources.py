"""Source adapters: find the items of a dataset and what is known about each.

An item is one DICOM series (stack), one NIfTI volume or one 2D image. For every item the
adapter records what the dataset DECLARES (manifest: path regex, metadata table, constants)
and what our ingest DETECTS (DICOM headers, NIfTI affine); the importer compares them.
Raw patient keys, paths, regex groups and table rows stay in memory and in the private map;
they never reach a shareable output.
"""

from __future__ import annotations

import csv
import fnmatch
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..ingest import classify as C
from ..ingest.inventory import build_inventory, make_ref
from .imageio import affine_2d, corners, slice_normal
from .manifest import Manifest, ManifestError, UnknownValue, resolve

ATTRS = ("side", "mouth", "sequence", "fat_suppression", "plane", "center", "vendor", "model", "field_T",
         "age_years", "sex", "acquisition")


@dataclass
class Item:
    item_ref: str
    subject_key: str                      # raw patient key - local only
    subject_ref: str
    kind: str                             # series | volume | image
    rel_paths: list[str]                  # local only
    groups: dict[str, str] = field(default_factory=dict)   # local only
    row: dict[str, str] | None = None     # local only
    declared: dict[str, Any] = field(default_factory=dict)
    detected: dict[str, Any] = field(default_factory=dict)
    geometry: dict[str, Any] = field(default_factory=dict)
    mask_rel: str | None = None
    excluded: str | None = None
    notes: list[str] = field(default_factory=list)
    localize: dict[str, Any] | None = None   # joint localization of a whole-head volume (crop path)

    @property
    def attrs(self) -> dict[str, Any]:
        out = {}
        for k in ATTRS:
            d = self.declared.get(k)
            out[k] = d if d is not None else self.detected.get(k)
        return out


def list_files(root: Path, include: list[str] | None, exclude: list[str] | None) -> list[str]:
    include = include or ["**/*"]
    rels = set()
    for pattern in include:
        for p in root.glob(pattern):
            if p.is_file():
                rels.add(p.relative_to(root).as_posix())
    rels = {r for r in rels if not any(fnmatch.fnmatch(r, x) for x in (exclude or []))}
    return sorted(rels)


def load_table(root: Path, manifest: Manifest) -> tuple[dict[Any, dict[str, str]], dict[str, Any] | None]:
    spec = manifest.data["source"].get("table")
    if not spec:
        return {}, None
    path = root / spec["path"]
    if not path.is_file():
        raise ManifestError(f"metadata table {spec['path']} not found in the source")
    rows: dict[Any, dict[str, str]] = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            key = (row.get(spec["key_column"]) or "").strip()
            if not key:
                continue
            if spec["item_key"] == "patient_id+side":
                native_side = (row.get(spec["side_column"]) or "").strip()
                side = (spec.get("side_map") or {}).get(native_side)
                if side is None:
                    raise UnknownValue("source/table/side_map", native_side)
                key = (key, side)
            if key in rows:
                raise ManifestError("metadata table has a duplicated key (rows must be unique per item)")
            rows[key] = row
    return rows, spec


def _table_key(rel: str, groups: dict[str, str], spec: dict[str, Any]) -> str | None:
    how = spec["item_key"]
    name = rel.rsplit("/", 1)[-1]
    if how == "name":
        return name
    if how == "stem":
        for ext in (".nii.gz", ".nii", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"):
            if name.lower().endswith(ext):
                return name[: -len(ext)]
        return name.rsplit(".", 1)[0]
    if how.startswith("group:"):
        return groups.get(how.split(":", 1)[1])
    return None


NUMERIC_ATTRS = ("field_T", "age_years")


def _declared(manifest: Manifest, groups: dict[str, str], row: dict[str, str] | None) -> dict[str, Any]:
    """Declared attributes. Text reaches the output only through a manifest map; numbers are
    parsed (a value that is not a number stops the import, it is never copied as text)."""
    out = {}
    for name in ATTRS:
        spec = manifest.attr(name)
        if spec and spec["from"] in ("regex", "table", "constant"):
            _, value = resolve(spec, groups=groups, row=row, what=f"attributes/{name}")
            if value is not None and name in NUMERIC_ATTRS:
                try:
                    value = float(value)
                except (TypeError, ValueError):
                    raise UnknownValue(f"attributes/{name}", value) from None
            out[name] = value
    return out


def _consensus(rows: list[dict[str, str]]) -> dict[str, str] | None:
    """The columns on which all rows of a patient agree (others dropped): never a guessed row."""
    if not rows:
        return None
    keys = set(rows[0])
    for r in rows[1:]:
        keys &= set(r)
    return {k: rows[0][k] for k in keys if all(r.get(k) == rows[0][k] for r in rows)}


def _subject(manifest: Manifest, salt: str, groups: dict[str, str], row: dict[str, str] | None,
             fallback: str | None = None) -> tuple[str, str]:
    spec = manifest.attr("patient")
    key = None
    if spec and spec["from"] in ("regex", "table", "constant"):
        key, _ = resolve({k: v for k, v in spec.items() if k != "map"}, groups=groups, row=row,
                         what="attributes/patient")
    key = fallback if key is None else str(key)
    if key is None:
        raise ManifestError("an item has no patient key (attributes/patient)")
    return key, make_ref("pt", key, salt)


def _fs(value: Any) -> str | None:
    return None if value is None else ("yes" if value else "no")


# ------------------------------------------------------------------------------- DICOM
def _patient_id(root: Path, rel: str) -> str | None:
    import pydicom

    try:
        ds = pydicom.dcmread(root / rel, stop_before_pixels=True, specific_tags=["PatientID"])
    except Exception:  # pragma: no cover - unreadable file
        return None
    pid = str(getattr(ds, "PatientID", "") or "").strip()
    return pid or None


def discover_dicom(root: Path, manifest: Manifest, salt: str) -> tuple[list[Item], dict[str, Any], list[dict]]:
    pspec = manifest.attr("patient")
    if pspec["from"] != "dicom_patient_id":
        raise ManifestError("dicom_tree sources take the patient from DICOM (attributes/patient from: dicom_patient_id)")
    doc, private = build_inventory(root, salt=salt)
    rows, tspec = load_table(root, manifest)
    files = {r["ref"]: r for r in private if r["kind"] != "study"}
    rx = manifest.path_regex
    items: list[Item] = []
    for st in doc["studies"]:
        first = next((files[s["series_ref"]] for s in st["series"] if s["series_ref"] in files), None)
        pid = _patient_id(root, first["first_file"]) if first else None
        notes = [] if pid else ["patient_id_missing_study_used"]
        raw_key = pid or f"study:{st['study_ref']}"
        for s in st["series"]:
            rec = files.get(s["series_ref"])
            rel_paths = rec["files"] if rec else []
            m = rx.search(rel_paths[0]) if (rx and rel_paths) else None
            groups = m.groupdict() if m else {}
            detected = {
                "sequence": None if s["sequence"]["class"] == "unknown" else s["sequence"]["class"],
                "fat_suppression": _fs(s["fat_suppression"]["value"]),
                "plane": None if s["plane"]["label"] in ("unknown", "mixed") else s["plane"]["label"],
                "side": None if s["side"]["value"] == "unknown" else s["side"]["value"],
                "mouth": None if s["mouth"]["state"] == "unknown" else s["mouth"]["state"],
                "vendor": s["scanner"]["vendor"], "model": s["scanner"]["model"], "field_T": s["scanner"]["field_T"],
                "age_years": st.get("patient_age_years"),
                # MRAcquisitionType: a 2D series is checked in-plane only for "box inside the
                # volume" (decision 2026-11-05, item 1); absent -> unknown -> the 3D rule
                # (assumption 28)
                "acquisition": s.get("acquisition_type"),
            }
            row = None
            if tspec and pid:
                if tspec["item_key"] == "patient_id":
                    row = rows.get(pid)
                elif detected["side"] in ("R", "L"):
                    row = rows.get((pid, detected["side"]))
                else:   # side unknown or bilateral: only what the patient's rows agree on
                    row = _consensus([r for k, r in sorted(rows.items()) if k[0] == pid])
            declared = _declared(manifest, groups, row)
            item = Item(item_ref=s["series_ref"], subject_key=raw_key, subject_ref=make_ref("pt", raw_key, salt),
                        kind="series", rel_paths=list(rel_paths), groups=groups, row=row, declared=declared,
                        detected=detected,
                        geometry={"plane": s["plane"]["label"], "center_lps_mm": s["geometry"]["center_lps_mm"],
                                  "subseries": s.get("subseries", []), "fov_mm": s["geometry"]["fov_mm"],
                                  "study_ref": st["study_ref"], "side_conflict": s["side"]["conflict"],
                                  "mm_scale": s["mm_scale"]},
                        notes=list(notes))
            if s["is_localizer"]:
                item.excluded = "localizer"
            elif s["sop_class"] not in ("mr", "enhanced_mr"):
                # photographs, screen captures, reports: no patient geometry, often burned-in text
                item.excluded = f"not_mr_image:{s['sop_class']}"
            elif s["plane"]["label"] in ("unknown", "mixed") or s["geometry"]["center_lps_mm"] is None:
                item.excluded = "no_patient_geometry"
            elif not _size_known(s["geometry"]["pixel_spacing_mm"]):
                # a missing PixelSpacing is unknown, never 1.0 (decision 2026-11-06, item 1), and so
                # is one of zero, below zero or not a number (independent review of 2026-11-18,
                # A-10: 0\0 ended the whole import): the series cannot become a NIfTI without
                # inventing a pixel size, nor be placed against the joints, so it is excluded
                item.excluded = "pixel_spacing_unknown"
            items.append(item)
    return items, doc, private


def _size_known(ps: Any) -> bool:
    """A pixel size the series states: two finite numbers above zero."""
    try:
        return ps is not None and len(ps) == 2 and all(math.isfinite(float(v)) and float(v) > 0 for v in ps)
    except (TypeError, ValueError):
        return False


# ------------------------------------------------------------------------------- files
def _mask_for(rel: str, manifest: Manifest) -> str | None:
    import re

    spec = manifest.data["source"].get("masks")
    if not spec or not re.search(spec["path_regex"], rel):
        return None
    return re.sub(spec["path_regex"], spec["replace"], rel)


def tags_for(rel: str, manifest: Manifest) -> str | None:
    """Path of the DICOM-tag JSON of a NIfTI source (``source.dicom_tags``), or None."""
    import re

    spec = manifest.data["source"].get("dicom_tags")
    if not spec or not re.search(spec["path_regex"], rel):
        return None
    return re.sub(spec["path_regex"], spec["replace"], rel)


def load_dicom_tags(root: Path, rel: str | None) -> tuple[dict[str, Any] | None, str | None]:
    """The technical keys (``classify.DICOM_TAG_KEYS``) of one tag JSON, or why there are none.
    Nothing else in the file is read; nothing of it is written out."""
    import json

    if rel is None or not (root / rel).is_file():
        return None, "dicom_tags_missing"
    try:
        doc = json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None, "dicom_tags_unreadable"
    if not isinstance(doc, dict):
        return None, "dicom_tags_unreadable"
    return {k: doc[k] for k in C.DICOM_TAG_KEYS if k in doc}, None


def _file_items(root: Path, manifest: Manifest, salt: str, kind: str) -> tuple[list[Item], dict[str, int]]:
    rels = list_files(root, manifest.data["source"].get("include"), manifest.data["source"].get("exclude"))
    table_path = (manifest.data["source"].get("table") or {}).get("path")
    rels = [r for r in rels if r != table_path]
    # the tag JSONs and the proof slices of NIfTI sources are not items
    tag_files = {t for t in (tags_for(r, manifest) for r in rels) if t}
    tag_files |= {t for t in (slice_for(r, manifest) for r in rels) if t}
    rels = [r for r in rels if r not in tag_files]
    masks = {m for m in (_mask_for(r, manifest) for r in rels) if m}
    rows, tspec = load_table(root, manifest)
    rx = manifest.path_regex
    skipped: dict[str, int] = {}
    items: list[Item] = []
    for rel in rels:
        if rel in masks:
            continue
        groups: dict[str, str] = {}
        if rx:
            m = rx.search(rel)
            if not m:
                skipped["path_regex_no_match"] = skipped.get("path_regex_no_match", 0) + 1
                continue
            groups = {k: v for k, v in m.groupdict().items() if v is not None}
        row = None
        if tspec:
            row = rows.get(_table_key(rel, groups, tspec))
            if row is None:
                skipped["no_table_row"] = skipped.get("no_table_row", 0) + 1
                continue
        key, sref = _subject(manifest, salt, groups, row)
        item = Item(item_ref=make_ref(kind[:2], f"{manifest.id}|{rel}", salt), subject_key=key, subject_ref=sref,
                    kind=kind, rel_paths=[rel], groups=groups, row=row,
                    declared=_declared(manifest, groups, row))
        mask = _mask_for(rel, manifest)
        if mask:
            if (root / mask).is_file():
                item.mask_rel = mask
            else:
                item.notes.append("mask_missing")
        items.append(item)
    return items, skipped


def slice_for(rel: str, manifest: Manifest) -> str | None:
    """Path of the DICOM proof slice of a NIfTI source (``source.dicom_slice``), or None."""
    import re

    spec = manifest.data["source"].get("dicom_slice")
    if not spec or not re.search(spec["path_regex"], rel):
        return None
    return re.sub(spec["path_regex"], spec["replace"], rel)


def _pixel_proof(root: Path, rel: str | None, image: Path, header: dict[str, Any],
                 manifest: Manifest) -> tuple[str | None, list[str]]:
    """The transform that the authors' DICOM slice of the series proves (decision 2026-11-09,
    item 1), or None with the reasons. The slice is read here, audited for PHI and compared with
    the voxels; nothing of it is written out."""
    import pydicom

    from ..deid.audit import identifying_codes
    from ..ingest import orientation as O
    from .imageio import _nib

    if rel is None or not (root / rel).is_file():
        return None, ["proof_slice_missing"]
    try:
        ds = pydicom.dcmread(root / rel)
    except Exception:  # noqa: BLE001 - an unreadable file proves nothing
        return None, ["proof_slice_unreadable"]
    src = manifest.data["source"]
    phi = identifying_codes(ds, set(src.get("retained_options") or []), set(src.get("acknowledged_findings") or []))
    volume = np.asanyarray(_nib().load(str(image)).dataobj)
    return O.pixel_proof(ds, volume, header, phi)


def proven_transform(proofs: dict[str, str]) -> str | None:
    """The transform the proofs name — only when they name the same one (decision 2026-11-09,
    item 1): the tags of the series and its slice naming different transforms prove nothing."""
    named = set(proofs.values())
    return named.pop() if len(named) == 1 else None


def discover_nifti(root: Path, manifest: Manifest, salt: str) -> tuple[list[Item], dict[str, int]]:
    from .imageio import _nib, nifti_header_facts, nifti_transforms

    nib = _nib()
    items, skipped = _file_items(root, manifest, salt, "volume")
    tag_spec = manifest.data["source"].get("dicom_tags") or {}
    with_tags = bool(tag_spec)
    with_slices = bool(manifest.data["source"].get("dicom_slice"))
    # decision 2026-11-08 evening, item 3: signs of cropping or resampling keep the mm only when
    # the dataset's documentation describes that post-processing (recorded in the manifest)
    documented = bool(tag_spec.get("postprocessing"))
    lps = np.diag([-1.0, -1.0, 1.0, 1.0])
    for it in items:
        path = root / it.rel_paths[0]
        img = nib.load(str(path))
        if int(img.header["sform_code"]) == 0 and int(img.header["qform_code"]) == 0:
            it.excluded = "nifti_without_orientation"     # nibabel would invent an affine
        if not nifti_header_facts(path)["transform_finite"]:
            # a NaN or an infinity in pixdim, the quaternion or either transform compares as agreeing
            # and places nothing: no geometry, no face check can be trusted (review 2026-11-18, A-02)
            it.excluded = "transform_not_finite"
            it.geometry.update({"plane": None, "shape": [int(v) for v in img.shape[:3]]})
            continue
        shape = tuple(int(v) for v in img.shape[:3])
        header = nifti_transforms(path)
        tags, problem = load_dicom_tags(root, tags_for(it.rel_paths[0], manifest)) if with_tags else (None, None)
        stops = C.orientation_stops(header)
        in_use = "sform" if header["sform"] is not None else "qform"
        proofs: dict[str, str] = {}
        why: list[str] = []
        if with_slices:
            # one DICOM slice of the series with its pixels, from the authors (2026-11-09, item 1):
            # it proves which transform places the voxels, also where the header raises no stop —
            # what a stopped cross-series group needs (2026-11-10, item 1)
            by_slice, why = _pixel_proof(root, slice_for(it.rel_paths[0], manifest), path, header, manifest)
            if by_slice:
                proofs["dicom_slice"] = by_slice
            it.notes += why
        if stops:
            # the qform and the sform mirror or rotate against each other: sides, anterior-posterior
            # and superior-inferior may be swapped, and with them the disc categories (H3, S4) —
            # the series is not processed unless a technical proof names one transform, never
            # documentation: the DICOM orientation and position tags of the series, where exactly
            # one transform fits them (23:19, item 1), or one DICOM slice with its pixels, which
            # also tells a turn about the centre of the volume or a mirror through its middle
            # (2026-11-09, item 1). The proven transform is the one used (assumption 37).
            by_tags = C.tags_prove(tags, header, shape) if tags else None
            if by_tags:
                proofs["dicom_tags"] = by_tags
        named = proven_transform(proofs)
        if named:
            in_use = named
            it.notes += [f"orientation_proven_by_{kind}" for kind in proofs]
            if in_use == "qform":
                it.notes.append("qform_used_as_proven")
            it.geometry["proven_transform"] = in_use
        elif stops:
            it.excluded = it.excluded or ("orientation_proofs_disagree" if proofs else stops[0])
        if "proof_slice_fits_no_transform" in why:
            # the slice is the image itself and fits neither transform: the voxels are not where
            # the header puts them — a turn or a mirror of the voxel order (our reading, assumption 37)
            it.excluded = it.excluded or "proof_slice_contradicts_transforms"
        chosen = header.get(in_use)
        affine = lps @ np.asarray(chosen if chosen is not None else img.affine, dtype=float)
        label, obl = C.plane_of_normal(slice_normal(affine))
        pts = corners(shape, affine)
        it.detected["plane"] = label
        it.geometry.update({"plane": label, "obliquity_deg": round(obl, 2), "shape": list(shape),
                            "center_lps_mm": [round(float(v), 2) for v in pts.mean(axis=0)]})
        # the scanner space is confirmed only when the DICOM orientation and position of the series
        # fit the transform used — its tags, or its slice whose pixels proved it; only then may a
        # position along X give a side (decision 2026-11-08, 23:19, item 1: after post-processing
        # the origin is often moved to the centre of the volume)
        it.geometry["scanner_space_confirmed"] = bool(
            (tags and C.fits_dicom_geometry(tags, affine, shape)) or proofs.get("dicom_slice") == in_use)
        if with_tags:
            # a NIfTI converted from DICOM gives mm when its dcm2niix JSON or DICOM tags vouch for
            # an original MR image whose size the file still has (decisions 2026-11-08, item 1,
            # and 2026-11-08 evening, item 3; assumption 37)
            it.geometry["mm_scale"] = (
                C.nifti_scale_from_tags(tags, affine, shape, nifti_header_facts(path)["spacing_known"],
                                        {**header, "in_use": in_use}, postprocessing_documented=documented,
                                        orientation_proven="proven_transform" in it.geometry)
                if tags is not None else {"trusted": False, "reasons": [problem], "checks": []})
    return items, skipped


def source_affine(root: Path, it: Item) -> np.ndarray:
    """LPS affine of a NIfTI source as the import uses it: the transform a proof named
    (``proven_transform``, the qform included), else nibabel's (the sform when set)."""
    from .imageio import LPS_RAS, nifti_affine, nifti_transforms

    name = it.geometry.get("proven_transform")
    if name:
        return LPS_RAS @ np.asarray(nifti_transforms(root / it.rel_paths[0])[name], dtype=float)
    return nifti_affine(root / it.rel_paths[0])


def open_image(path: Path):
    """A 2D export as displayed: EXIF orientation applied (cameras and some exporters rotate)."""
    from PIL import Image, ImageOps

    im = Image.open(path)
    out = ImageOps.exif_transpose(im)
    return out if out is not None else im


def orientation_for(orient: dict[str, Any], side: str | None) -> dict[str, Any] | None:
    """Display orientation of one image: per side when the exports mirror one joint."""
    by_side = orient.get("by_side")
    if not by_side:
        return orient
    if side not in by_side:
        return None
    return {**orient, **by_side[side]}


# Decision 2026-11-08 (22:05), item 1: a 2D export whose pixel size is known is resampled at
# once to the standard in-plane grid of the model input, as the DICOM 2D series are (plan,
# architecture choices: 0.4 x 0.4 mm). A normalisation of the input, never a millimetre output:
# the file stays in pixel units.
MODEL_GRID_2D_MM = 0.4


def declared_spacing(orient: dict[str, Any]) -> tuple[float, float] | None:
    """The pixel size a source declared for its 2D exports as (horizontal, vertical) mm per
    pixel of the image as displayed: one number for both axes (the square-pixel assumption,
    decision 2026-11-08 evening, item 2), or ``{horizontal, vertical}`` when the source names a
    size per axis."""
    px = orient.get("pixel_spacing_mm")
    if not px:
        return None
    if isinstance(px, dict):
        return float(px["horizontal"]), float(px["vertical"])
    return float(px), float(px)


def same_size(a: float, b: float) -> bool:
    """Two pixel sizes within the pixel-size tolerance (1 %, decision 2026-11-08, item 3)."""
    return abs(a - b) / min(a, b) <= C.PIXEL_SPACING_REL_TOL


def anisotropic(spacing: tuple[float, float]) -> bool:
    """Sizes per axis that differ by more than the pixel-size tolerance; within it they count
    as one size."""
    return not same_size(*spacing)


def fov_mm_2d(width: int, height: int, spacing: tuple[float, float]) -> float:
    """The field of a 2D export from its declared sizes on the raster of the declared matrix:
    the larger of its width and height in mm (both axes, decision 2026-11-08 evening, item 2)."""
    return max(int(width) * spacing[0], int(height) * spacing[1])


def on_grid(size: float) -> bool:
    """A pixel size already on the model grid: within 1 % of 0.4 mm (assumption 35), the 1 %
    taken of the grid and «within» inclusive - 0.404 mm is on it, whatever the binary rounding
    of 0.404 - 0.4 (independent review of 2026-11-18, A-12/B-09)."""
    gap, limit = abs(size - MODEL_GRID_2D_MM), C.PIXEL_SPACING_REL_TOL * MODEL_GRID_2D_MM
    return gap <= limit or math.isclose(gap, limit)


def grid_raster(width: int, height: int, spacing: tuple[float, float]) -> tuple[int, int]:
    """(columns, rows) of a 2D export of known pixel size once on the model grid
    (``MODEL_GRID_2D_MM``); unchanged when both sizes are within 1 % of it."""
    h, v = spacing
    if on_grid(h) and on_grid(v):
        return int(width), int(height)
    return int(round(width * h / MODEL_GRID_2D_MM)), int(round(height * v / MODEL_GRID_2D_MM))


def square_raster(width: int, height: int, spacing: tuple[float, float]) -> tuple[int, int]:
    """(columns, rows) once the pixels are made square by the declared ratio, for an image
    whose absolute size is not known but whose aspect is (a published export on a raster
    proportional to the declared matrix): the coarser axis is brought to the finer pixel, since
    reducing the finer one loses detail (decisions 2026-11-08 evening, item 2, and 22:05,
    item 1); unchanged when the sizes agree within 1 %."""
    h, v = spacing
    if not anisotropic(spacing):
        return int(width), int(height)
    if h > v:                                      # columns lie further apart: more columns
        return int(round(width * h / v)), int(height)
    return int(width), int(round(height * v / h))


def resample_raster(arr: np.ndarray, cols: int, rows: int, order: int) -> np.ndarray:
    """A 2D raster (rows x columns, as displayed) resampled to ``rows`` x ``cols``: linearly
    (order 1) for an image, to the nearest pixel (order 0) for a mask, so a label value is never
    mixed (decision 2026-11-08, 22:05, item 1: intensities linearly or by B-spline, masks by
    nearest neighbour). Pixel centres are aligned; the edges are held."""
    arr = np.asarray(arr)
    out = arr
    for axis, n, n_new in ((0, arr.shape[0], int(rows)), (1, arr.shape[1], int(cols))):
        if n_new == n:
            continue
        centres = (np.arange(n_new) + 0.5) * n / n_new - 0.5      # pixel centres on the old axis
        if order == 0:
            out = np.take(out, np.clip(np.floor(centres + 0.5).astype(int), 0, n - 1), axis=axis)
            continue
        pos = np.clip(centres, 0, n - 1)
        lo = np.floor(pos).astype(int)
        hi = np.minimum(lo + 1, n - 1)
        shape = [1] * out.ndim
        shape[axis] = n_new
        w = (pos - lo).reshape(shape)
        mixed = np.take(out, lo, axis=axis).astype(float) * (1 - w) + np.take(out, hi, axis=axis).astype(float) * w
        out = np.rint(mixed).astype(arr.dtype) if arr.dtype.kind in "iub" else mixed.astype(arr.dtype)
    return out


def proportional(width: int, height: int, matrix: list[int]) -> bool:
    """A raster that is the declared matrix scaled by one factor (within 1 %): cropped by the
    same factor or scaled uniformly — either keeps the aspect of its pixels."""
    sx, sy = int(width) / int(matrix[0]), int(height) / int(matrix[1])
    return abs(sx - sy) / min(sx, sy) <= C.PIXEL_SPACING_REL_TOL


def declared_pixel_trusted(orient: dict[str, Any], width: int, height: int) -> tuple[float, float] | None:
    """The pixel size (horizontal, vertical) a source declared for its 2D exports, known for an
    image only when the source also named the image matrix and this raster is exactly that
    matrix (decision 2026-11-08, item 1: an export downscaled by half would turn a 240 mm field
    into 120 mm). It enters only the width check (decision 2026-11-08 evening, item 1) and the
    resampling to the model grid (22:05, item 1); the 0.7 mm rule reads the declared size
    itself, on any raster (23:19, item 2; importer). The image itself stays in pixel units
    (assumption 36)."""
    spacing, matrix = declared_spacing(orient), orient.get("image_matrix")
    if not spacing or not matrix:
        return None
    return spacing if [int(width), int(height)] == [int(v) for v in matrix] else None


def discover_image2d(root: Path, manifest: Manifest, salt: str) -> tuple[list[Item], dict[str, int]]:
    items, skipped = _file_items(root, manifest, salt, "image")
    orient = manifest.data["orientation_2d"]
    published = manifest.data["access"] == "open"
    declared = declared_spacing(orient)
    for it in items:
        with open_image(root / it.rel_paths[0]) as im:
            w, h = im.size
        o = orientation_for(orient, it.attrs.get("side"))
        if o is None:
            it.excluded = "orientation_needs_side"
            o = orient
        trusted = declared_pixel_trusted(orient, w, h)
        matrix = orient.get("image_matrix")
        if trusted is None and matrix and not published:
            # unpublished: without a known size its privacy (width) check cannot be passed
            # (decisions 2026-11-08, item 1, and 22:05, item 2)
            it.excluded = it.excluded or "raster_not_matching_declared_matrix"
        affine, flags = affine_2d(o, None)          # pixel units: the file never carries a scale
        if trusted is None:
            it.notes += flags
        geometry: dict[str, Any] = {
            "plane": "sagittal_declared", "shape": [w, h, 1], "center_lps_mm": None, "affine": affine.tolist(),
            "declared_pixel_mm_trusted": list(trusted) if trusted else None,
            # the field for the width check only (both declared sizes on the declared matrix)
            "fov_mm_2d": round(fov_mm_2d(w, h, trusted), 3) if trusted else None,
            # angles on a 2D export assume square pixels (decision 2026-11-08, item 2)
            "aspect_assumed_square": True, "angles_assessable": True}
        if trusted:
            # a known size: resampled at once to the model grid (decision 2026-11-08, 22:05, item 1)
            geometry["model_grid_mm"] = MODEL_GRID_2D_MM
            target = grid_raster(w, h, trusted)
            if min(target) < 1:
                # a declared size so small that the model grid holds no pixel of the image
                # (independent review of 2026-11-18, B-09: 0.004 mm wrote an image of 0 rows)
                it.excluded = it.excluded or "declared_pixel_size_gives_an_empty_image"
            elif target != (w, h):
                geometry["resampled_to"] = list(target)
        elif not matrix and declared and anisotropic(declared):
            # sizes per axis without the matrix: whether this raster still has the declared aspect
            # is unknown — no angle (decision 2026-11-08, 23:19, item 2)
            geometry["angles_assessable"] = False
            it.notes.append("declared_sizes_differ_without_matrix")
        elif matrix and published:
            # a published image on another raster takes the path "published without a size": no mm,
            # no 0.7 mm rule (decision 2026-11-08, 22:05, item 2). On a raster proportional to the
            # matrix the aspect of its pixels is the declared one: angles as usual, sizes per axis
            # made square by their ratio; otherwise cropping cannot be told from non-uniform
            # scaling and no angle is computed
            if proportional(w, h, matrix):
                if declared and anisotropic(declared):
                    geometry["resampled_to"] = list(square_raster(w, h, declared))
                    geometry["square_by_declared_ratio"] = True
            else:
                geometry["angles_assessable"] = False
                it.notes.append("raster_not_proportional_to_declared_matrix")
        it.geometry = geometry
    return items, skipped
