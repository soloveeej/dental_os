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
            elif s["geometry"]["pixel_spacing_mm"] is None:
                # a missing PixelSpacing is unknown, never 1.0 (decision 2026-11-06, item 1): the
                # series cannot become a NIfTI without inventing a pixel size, nor be placed
                # against the joints, so it is excluded
                item.excluded = "pixel_spacing_unknown"
            items.append(item)
    return items, doc, private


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
    tag_files = {t for t in (tags_for(r, manifest) for r in rels) if t}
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


def discover_nifti(root: Path, manifest: Manifest, salt: str) -> tuple[list[Item], dict[str, int]]:
    from .imageio import _nib, nifti_header_facts, nifti_transforms

    nib = _nib()
    items, skipped = _file_items(root, manifest, salt, "volume")
    tag_spec = manifest.data["source"].get("dicom_tags") or {}
    with_tags = bool(tag_spec)
    # decision 2026-11-08 evening, item 3: signs of cropping or resampling keep the mm only when
    # the dataset's documentation describes that post-processing (recorded in the manifest)
    documented = bool(tag_spec.get("postprocessing"))
    for it in items:
        img = nib.load(str(root / it.rel_paths[0]))
        if int(img.header["sform_code"]) == 0 and int(img.header["qform_code"]) == 0:
            it.excluded = "nifti_without_orientation"     # nibabel would invent an affine
        affine = np.diag([-1.0, -1.0, 1.0, 1.0]) @ np.asarray(img.affine, dtype=float)
        shape = tuple(int(v) for v in img.shape[:3])
        label, obl = C.plane_of_normal(slice_normal(affine))
        pts = corners(shape, affine)
        it.detected["plane"] = label
        it.geometry = {"plane": label, "obliquity_deg": round(obl, 2), "shape": list(shape),
                       "center_lps_mm": [round(float(v), 2) for v in pts.mean(axis=0)]}
        if with_tags:
            # a NIfTI converted from DICOM gives mm when its dcm2niix JSON or DICOM tags vouch for
            # an original MR image whose size the file still has (decisions 2026-11-08, item 1,
            # and 2026-11-08 evening, item 3; assumption 37)
            path = root / it.rel_paths[0]
            tags, problem = load_dicom_tags(root, tags_for(it.rel_paths[0], manifest))
            it.geometry["mm_scale"] = (
                C.nifti_scale_from_tags(tags, affine, shape, nifti_header_facts(path)["spacing_known"],
                                        nifti_transforms(path), postprocessing_documented=documented)
                if tags is not None else {"trusted": False, "reasons": [problem], "checks": []})
    return items, skipped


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


def anisotropic(spacing: tuple[float, float]) -> bool:
    """Sizes per axis that differ by more than the pixel-size tolerance (1 %, decision
    2026-11-08, item 3); within it they count as one size."""
    return abs(spacing[0] - spacing[1]) / min(spacing) > C.PIXEL_SPACING_REL_TOL


def square_raster(width: int, height: int, spacing: tuple[float, float]) -> tuple[int, int, float]:
    """(columns, rows, pixel size) of a 2D export after its pixels are made square (decision
    2026-11-08 evening, item 2: resampled by the declared ratio). The coarser axis is resampled
    to the finer pixel, so no detail is lost (our reading, assumption 35); sizes within 1 % are
    one size, the larger of the two (the wider estimate of the field)."""
    h, v = spacing
    if not anisotropic(spacing):
        return int(width), int(height), max(h, v)
    if h > v:                                      # columns lie further apart: more columns
        return int(round(width * h / v)), int(height), v
    return int(width), int(round(height * v / h)), h


def resample_to_square(arr: np.ndarray, spacing: tuple[float, float], order: int) -> np.ndarray:
    """A 2D raster (rows x columns, as displayed) resampled to square pixels along its coarser
    axis (``square_raster``): linearly (order 1) for an image, to the nearest pixel (order 0)
    for a mask, so a label value is never mixed."""
    arr = np.asarray(arr)
    rows, cols = arr.shape[:2]
    new_cols, new_rows, _ = square_raster(cols, rows, spacing)
    out = arr
    for axis, n, n_new in ((0, rows, new_rows), (1, cols, new_cols)):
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


def declared_pixel_trusted(orient: dict[str, Any], width: int, height: int) -> tuple[float, float] | None:
    """The pixel size (horizontal, vertical) a source declared for its 2D exports, trusted only
    when the source also named the image matrix and this raster is exactly that matrix (decision
    2026-11-08, item 1: an export downscaled by half would turn a 240 mm field into 120 mm). It
    serves only the gates — the width check and the 0.7 mm rule (decision 2026-11-08 evening,
    item 1) — and the resampling to square pixels; the image itself stays in pixel units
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
    anisotropic_declared = bool(declared) and anisotropic(declared)
    for it in items:
        with open_image(root / it.rel_paths[0]) as im:
            w, h = im.size
        o = orientation_for(orient, it.attrs.get("side"))
        if o is None:
            it.excluded = "orientation_needs_side"
            o = orient
        trusted = declared_pixel_trusted(orient, w, h)
        # another raster than the declared matrix: excluded when unpublished; and always when the
        # source declared a size per axis, since then the aspect of that raster is unknown
        if trusted is None and orient.get("image_matrix") and (not published or anisotropic_declared):
            it.excluded = it.excluded or "raster_not_matching_declared_matrix"
        affine, flags = affine_2d(o, None)          # pixel units: the file never carries a scale
        if trusted is None:
            it.notes += flags
        it.geometry = {"plane": "sagittal_declared", "shape": [w, h, 1], "center_lps_mm": None,
                       "affine": affine.tolist(), "declared_pixel_mm_trusted": list(trusted) if trusted else None,
                       # the pixel of the written raster, for the width check only
                       "square_pixel_mm": square_raster(w, h, trusted)[2] if trusted else None,
                       # angles on a 2D export assume square pixels (decision 2026-11-08, item 2)
                       "aspect_assumed_square": True}
        if trusted and anisotropic(trusted):
            # sizes per axis: resampled to square pixels by the declared ratio when written; the
            # flag and the 7 deg band stay (decision 2026-11-08 evening, item 2)
            it.geometry["resampled_to"] = list(square_raster(w, h, trusted)[:2])
    return items, skipped
