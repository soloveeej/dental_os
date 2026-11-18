"""Dataset manifests: loading, schema and consistency checks, attribute resolution."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from ..schemas import validation_errors

ATTRIBUTE_VALUES: dict[str, tuple[str, ...] | None] = {
    # Values our pipeline understands; a manifest map must land in these (None = free value).
    "side": ("R", "L", "bilateral"),
    "mouth": ("closed", "open", "intermediate", "cine"),
    # the inventory's sequence classes; fat suppression is a separate attribute
    "sequence": ("PD", "T1", "T2", "STIR", "GRE", "FLAIR", "IR_other"),
    "fat_suppression": ("yes", "no"),
    "plane": ("sagittal", "oblique_sagittal", "coronal", "oblique_coronal", "axial", "oblique_axial"),
    "sex": ("F", "M"),
    # MRAcquisitionType of the series: a 2D series of a few slices is checked in-plane only
    # for "box inside the volume" (decision 2026-11-05, item 1); unknown -> 3D (assumption 28)
    "acquisition": ("2D", "3D"),
    "patient": None, "center": None, "vendor": None, "model": None, "field_T": None, "age_years": None,
}


class ManifestError(ValueError):
    pass


@dataclass
class Manifest:
    data: dict[str, Any]
    sha256: str
    origin: str

    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def format(self) -> str:
        return self.data["source"]["format"]

    @property
    def status(self) -> str:
        return self.data.get("status", "unverified_layout")

    def attr(self, name: str) -> dict[str, Any] | None:
        return self.data["attributes"].get(name)

    @property
    def path_regex(self) -> re.Pattern | None:
        rx = self.data["source"].get("path_regex")
        return re.compile(rx) if rx else None


def _semantic_errors(d: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    src = d.get("source", {})
    fmt = src.get("format")
    groups: set[str] = set()
    if src.get("path_regex"):
        try:
            groups = set(re.compile(src["path_regex"]).groupindex)
        except re.error as exc:
            errs.append(f"source/path_regex: {exc}")
    specs: list[tuple[str, dict]] = list((d.get("attributes") or {}).items())
    specs += [(f"labels/{f.get('name')}", f.get("native", {})) for f in (d.get("labels", {}).get("fields") or [])]
    for name, spec in specs:
        frm = spec.get("from")
        if frm == "regex" and spec.get("key") not in groups:
            errs.append(f"{name}: regex group '{spec.get('key')}' not in source/path_regex")
        if frm == "table" and (not src.get("table") or not spec.get("key")):
            errs.append(f"{name}: 'from: table' needs source/table and a key column")
        if frm == "constant" and "value" not in spec:
            errs.append(f"{name}: 'from: constant' needs a value")
        if frm in ("detected", "dicom_patient_id") and fmt != "dicom_tree":
            # among them the side: from coordinates only in the confirmed scanner space of a DICOM
            # series, never from a NIfTI or a 2D export, whose origin may have been moved to the
            # volume centre (decision 2026-11-08, 23:19, item 1): their side comes from metadata
            errs.append(f"{name}: 'from: {frm}' works only for dicom_tree sources")
        if frm in ("regex", "table") and not name.startswith("labels/") \
                and name not in ("patient", "age_years", "field_T") and not spec.get("map"):
            # source text reaches shareable files only through a vocabulary the manifest names
            errs.append(f"{name}: a value map is required for 'from: {frm}' (source values are never copied unmapped)")
        allowed = ATTRIBUTE_VALUES.get(name)
        if allowed:
            values = list((spec.get("map") or {}).values())
            if frm == "constant":
                values.append(spec.get("value"))
            bad = [v for v in values if v is not None and v not in allowed]
            if bad:
                errs.append(f"{name}: values {bad} are not among {list(allowed)}")
    if fmt == "image_2d" and not d.get("orientation_2d"):
        errs.append("image_2d sources need orientation_2d (display orientation of the images)")
    if d.get("face_policy") == "crop_to_joints" and fmt != "nifti":
        errs.append("face_policy crop_to_joints works on whole-head NIfTI volumes only (source/format: nifti)")
    table = src.get("table")
    if table:
        key = table["item_key"]
        if fmt == "dicom_tree" and key not in ("patient_id", "patient_id+side"):
            errs.append("source/table/item_key: dicom_tree tables are keyed by patient_id or patient_id+side")
        if fmt != "dicom_tree" and key in ("patient_id", "patient_id+side"):
            errs.append("source/table/item_key: patient_id keys work only for dicom_tree sources")
        if key == "patient_id+side" and not (table.get("side_column") and table.get("side_map")):
            errs.append("source/table: patient_id+side needs side_column and side_map")
        if key.startswith("group:") and key[6:] not in groups:
            errs.append(f"source/table/item_key: regex group '{key[6:]}' not in source/path_regex")
    if fmt == "dicom_tree":
        if ((d.get("attributes") or {}).get("patient") or {}).get("from") != "dicom_patient_id":
            errs.append("attributes/patient: dicom_tree sources take the patient from DICOM (from: dicom_patient_id)")
        if (d.get("labels") or {}).get("level") == "image":
            errs.append("labels/level: DICOM labels are per joint (level: joint)")
    labels = d.get("labels", {})
    if labels.get("level") not in (None, "none") and not labels.get("fields"):
        errs.append("labels: a labelled dataset needs labels/fields")
    if labels.get("derive") and labels.get("level") != "image":
        errs.append("labels/derive works on image-level labels only")
    ratios = (d.get("splits") or {}).get("ratios") or {}
    if ratios and sum(ratios.values()) <= 0:
        errs.append("splits/ratios must sum to more than 0")
    for key in ("masks", "dicom_tags", "dicom_slice"):
        spec = src.get(key)
        if spec:
            try:
                re.compile(spec["path_regex"])
            except re.error as exc:
                errs.append(f"source/{key}/path_regex: {exc}")
    for key in ("dicom_tags", "dicom_slice"):
        if src.get(key) and fmt != "nifti":
            errs.append(f"source/{key} works for nifti sources only (a DICOM tree is checked from its own files)")
    o2d = d.get("orientation_2d") or {}
    if o2d.get("image_matrix") and not o2d.get("pixel_spacing_mm"):
        errs.append("orientation_2d/image_matrix is the matrix of the declared pixel size: set pixel_spacing_mm too")
    return errs


def _non_finite(node: Any, where: str = "") -> list[str]:
    """Places that hold a number that is not finite (YAML .nan, .inf): the schema's minimum lets
    NaN through, and a NaN pixel size skipped the 0.7 mm rule (independent review of
    2026-11-18, A-12 / B-09)."""
    if isinstance(node, float) and not math.isfinite(node):
        return [f"{where or '<root>'}: a number that is not finite"]
    if isinstance(node, dict):
        return [e for k, v in node.items() for e in _non_finite(v, f"{where}/{k}" if where else str(k))]
    if isinstance(node, list):
        return [e for i, v in enumerate(node) for e in _non_finite(v, f"{where}/{i}")]
    return []


def manifest_errors(data: Any) -> list[str]:
    errs = _non_finite(data) + validation_errors("dataset_manifest", data)
    if errs or not isinstance(data, dict):
        return errs
    return _semantic_errors(data)


def packaged_manifests() -> list[str]:
    base = resources.files(__package__).joinpath("manifests")
    return sorted(p.name[:-5] for p in base.iterdir() if p.name.endswith(".yaml"))


def load_manifest(ref: str | Path) -> Manifest:
    """Load a manifest from a path, or by id from the packaged manifests."""
    p = Path(ref)
    if p.suffix in (".yaml", ".yml") and p.exists():
        text, origin = p.read_text(encoding="utf-8"), str(p)
    else:
        res = resources.files(__package__).joinpath("manifests", f"{ref}.yaml")
        if not res.is_file():
            raise ManifestError(f"no manifest '{ref}' (packaged: {', '.join(packaged_manifests())})")
        text, origin = res.read_text(encoding="utf-8"), f"packaged:{ref}"
    data = yaml.safe_load(text)
    errs = manifest_errors(data)
    if errs:
        raise ManifestError("manifest is not valid:\n  " + "\n  ".join(errs[:30]))
    return Manifest(data=data, sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(), origin=origin)


class UnknownValue(ValueError):
    """A native value that the manifest does not map: the import stops (no guessing).

    The message never contains the value (it may be text from the source); the importer
    writes it to a local-only error file.
    """

    def __init__(self, what: str, value: Any):
        super().__init__(f"{what}: a native value is not in the manifest map")
        self.what, self.value = what, value


def resolve(spec: dict[str, Any] | None, *, groups: dict[str, str] | None = None,
            row: dict[str, str] | None = None, detected: Any = None, what: str = "attribute") -> tuple[Any, Any]:
    """Return (native value, mapped value) of one attribute for one item.

    from: regex -> path regex group; table -> metadata row column; constant -> value;
    detected -> what our ingest found (DICOM). A missing source value gives (None, None).
    With a map, a native value that is not a key raises UnknownValue.
    """
    if not spec:
        return None, None
    frm = spec["from"]
    if frm == "regex":
        native = (groups or {}).get(spec["key"])
    elif frm == "table":
        native = (row or {}).get(spec["key"])
        native = native.strip() if isinstance(native, str) else native
        native = None if native == "" else native
    elif frm == "constant":
        native = spec.get("value")
    else:  # detected / dicom_patient_id: supplied by the caller
        native = detected
    if native is None:
        return None, None
    mapping = spec.get("map")
    if mapping is None:
        return native, native
    key = str(native)
    if key not in mapping:
        raise UnknownValue(what, native)
    return native, mapping[key]
