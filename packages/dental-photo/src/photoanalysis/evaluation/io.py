"""Input tables of the evaluation harness: column specifications, strict CSV loading and the
run configuration.

Every table is a UTF-8 CSV file with a header row (a UTF-8 byte-order mark is tolerated).
Validation is strict: a missing required column, an unknown column, an unparsable cell or a
value outside its vocabulary is an error that names the file, the line and the column.
Optional extra columns are allowed only when the run configuration declares them as
``subgroup_columns``. The authoritative description of each table is
``evaluation/README.md``; :data:`TABLE_SPECS` is its executable form.

Loaded tables are :class:`Table` objects: a column store of numpy arrays (strings as object
arrays with ``""`` for an empty cell, numbers and 0/1 flags as ``float64`` with ``nan`` for
an empty cell).
"""
from __future__ import annotations

import csv
import hashlib
import math
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from ..core import fdi as _fdi

__all__ = [
    "SPLITS",
    "STAGES",
    "UNDETERMINED",
    "VIEW_CLASSES",
    "VIEW_TYPES",
    "TASK_LABELS",
    "LANDMARK_SETS",
    "DENTAL_POINT_PREFIXES",
    "CONTACT_POINT_PREFIXES",
    "TableValidationError",
    "ConfigError",
    "ColumnSpec",
    "TableSpec",
    "TABLE_SPECS",
    "Table",
    "load_table",
    "table_from_records",
    "load_tables",
    "check_split_disjoint",
    "file_sha256",
    "RunConfig",
    "load_run_config",
    "derive_landmark_set",
]

SPLITS = ("val", "test")
STAGES = ("mvp", "v1", "v2")
UNDETERMINED = "undetermined"

#: The 14 classes of the view classifier (schema ViewType without the abstention "unknown").
VIEW_CLASSES: tuple[str, ...] = (
    "eo_frontal_rest",
    "eo_frontal_lips_apart",
    "eo_frontal_smile",
    "eo_smile_closeup",
    "eo_oblique_smile",
    "eo_profile_rest",
    "eo_profile_smile",
    "io_frontal_occlusion",
    "io_frontal_open",
    "io_buccal",
    "io_occlusal",
    "io_overjet",
    "other_dental",
    "non_dental",
)
VIEW_TYPES: tuple[str, ...] = VIEW_CLASSES + ("unknown",)

#: Ground-truth vocabularies of the fixed classification tasks; predictions may in addition
#: be "undetermined". Binary tasks use 1 = positive (unusable / issue present / flag present).
TASK_LABELS: dict[str, tuple[str, ...]] = {
    "view": VIEW_CLASSES,
    "rotation": ("0", "90", "180", "270"),
    "visible_side": ("right", "left", "none"),
    "parity": ("direct", "mirrored"),
    "qc_unusable": ("0", "1"),
    "qc_issue": ("0", "1"),
    "tissue_flag": ("0", "1"),
}

LANDMARK_SETS = ("face", "profile", "dental", "contact")
DENTAL_POINT_PREFIXES = ("ie_", "um_", "lm_", "gz_")
CONTACT_POINT_PREFIXES = ("cp_",)

UNITS = ("px", "mm", "deg", "ratio")
SCALE_KINDS = ("stl_tooth_scale", "scale_transfer")
REGISTRATION_KINDS = ("synthetic", "clinical")
LATENCY_SCENARIOS = ("qc_image", "case_full", "load_qc", "load_case")

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*([.][a-z0-9_]+)+$")
_CODE = r"[A-Z][A-Z0-9_]{2,63}"
_TASK_RE = re.compile(
    rf"^(view|rotation|visible_side|parity|qc_unusable|qc_issue:{_CODE}|tissue_flag:{_CODE}"
    r"|category:[a-z][a-z0-9_]*([.][a-z0-9_]+)+)$"
)
_PROB_TASK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_RATER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}(@[1-9][0-9]{0,2})?$")
_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_TOKEN_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_SUBGROUP_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_INT_RE = re.compile(r"^[0-9]+$")
_MAX_ERRORS = 50


class TableValidationError(ValueError):
    """An input table does not follow its specification. ``errors`` lists every problem."""

    def __init__(self, errors: Sequence[str]):
        self.errors = list(errors)
        shown = self.errors[:_MAX_ERRORS]
        more = len(self.errors) - len(shown)
        text = "\n".join(f"  - {e}" for e in shown)
        if more > 0:
            text += f"\n  ... and {more} more"
        super().__init__(f"{len(self.errors)} input table problem(s):\n{text}")


class ConfigError(ValueError):
    """The run configuration or the gates file is invalid."""


# --------------------------------------------------------------------------------------
# column specifications
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class ColumnSpec:
    """One column. ``kind`` is one of: id, key, task, prob_task, label, rater, name, token,
    enum, float, int, flag, fdi, fdi_pred. ``required`` means the column must be in the
    header; ``nullable`` allows an empty cell in a required column."""

    name: str
    kind: str
    required: bool = True
    nullable: bool = False
    allowed: tuple[str, ...] | None = None
    min_value: float | None = None
    max_value: float | None = None
    exclusive_min: bool = False
    description: str = ""

    @property
    def numeric(self) -> bool:
        return self.kind in ("float", "int", "flag")


@dataclass(frozen=True)
class TableSpec:
    name: str
    columns: tuple[ColumnSpec, ...]
    unique: tuple[str, ...] = ()
    description: str = ""

    @property
    def filename(self) -> str:
        return f"{self.name}.csv"

    def column(self, name: str) -> ColumnSpec:
        for c in self.columns:
            if c.name == name:
                return c
        raise KeyError(name)

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns)


def _c(name: str, kind: str, required: bool = True, **kw: Any) -> ColumnSpec:
    return ColumnSpec(name=name, kind=kind, required=required, **kw)


_PATIENT = _c("patient_id", "id", description="Patient identifier; splits and bootstrap are by patient.")
_IMAGE = _c("image_id", "id", description="Image identifier (unique within the patient).")
_SPLIT = _c("split", "enum", allowed=SPLITS, description="val | test")
_PROB = dict(min_value=0.0, max_value=1.0)

TABLE_SPECS: dict[str, TableSpec] = {
    "classification": TableSpec(
        "classification",
        (
            _PATIENT,
            _IMAGE,
            _c("task", "task", description="view | rotation | visible_side | parity | qc_unusable | "
               "qc_issue:<CODE> | tissue_flag:<CODE> | category:<parameter_key>"),
            _c("y_true", "label", description="Ground truth label (vocabulary depends on the task)."),
            _c("y_pred", "label", description="Model answer; 'undetermined' = abstention."),
            _c("p_pred", "float", required=False, **_PROB, description="Probability of the predicted answer."),
            _SPLIT,
            _c("mirrored", "flag", required=False, description="1 = synthetic mirror copy (parity)."),
            _c("has_stl", "flag", required=False, description="1 = an STL scan was available."),
        ),
        unique=("patient_id", "image_id", "task", "mirrored"),
        description="One row per image and task.",
    ),
    "landmarks": TableSpec(
        "landmarks",
        (
            _PATIENT,
            _IMAGE,
            _c("name", "name", description="Landmark name, e.g. pu_r, sn, ie_11, cp_11_21."),
            _c("x_true", "float"),
            _c("y_true", "float"),
            _c("x_pred", "float", nullable=True, description="Empty = the model did not place the point."),
            _c("y_pred", "float", nullable=True),
            _c("crop_scale", "float", min_value=0.0, exclusive_min=True,
               description="Factor from image px to the 512-px crop."),
            _c("norm_px", "float", min_value=0.0, exclusive_min=True,
               description="Interpupillary distance in image px (sn-pog_s for profile)."),
            _c("mm_per_px", "float", required=False, min_value=0.0, exclusive_min=True,
               description="Only where an in-frame reference or calibration exists."),
            _c("rater_true", "rater", required=False, description="Annotator id; doctor_a@2 = repeated session."),
            _c("landmark_set", "enum", required=False, allowed=LANDMARK_SETS,
               description="face | profile | dental | contact; derived from the name when empty."),
            _SPLIT,
        ),
        unique=("patient_id", "image_id", "name", "rater_true"),
        description="One row per landmark annotation.",
    ),
    "continuous": TableSpec(
        "continuous",
        (
            _PATIENT,
            _c("case_id", "id"),
            _c("image_id", "id", required=False),
            _c("key", "key", description="Parameter key, e.g. smile.midline.upper_to_facial_offset."),
            _c("unit", "enum", allowed=UNITS),
            _c("rater", "rater", description="model | doctor_a | doctor_b | ... (doctor_a@2 = repeat)."),
            _c("value", "float"),
            _c("ci_lo", "float", required=False),
            _c("ci_hi", "float", required=False),
            _c("pose_person", "id", required=False, description="Posed-subset person id (head-pose test)."),
            _c("yaw_deg", "float", required=False),
            _c("pitch_deg", "float", required=False),
            _SPLIT,
        ),
        unique=("patient_id", "case_id", "image_id", "key", "rater", "pose_person", "yaw_deg", "pitch_deg"),
        description="One row per measured value (model or doctor).",
    ),
    "categorical": TableSpec(
        "categorical",
        (
            _PATIENT,
            _c("case_id", "id"),
            _c("key", "key"),
            _c("rater", "rater"),
            _c("value", "label"),
            _SPLIT,
        ),
        unique=("patient_id", "case_id", "key", "rater"),
        description="One row per categorical answer (model or doctor).",
    ),
    "segmentation": TableSpec(
        "segmentation",
        (
            _PATIENT,
            _IMAGE,
            _c("view_type", "enum", allowed=VIEW_TYPES),
            _c("cls", "token", description="Mask class, e.g. teeth_region, gingiva, tooth."),
            _c("tp", "int", min_value=0),
            _c("fp", "int", min_value=0),
            _c("fn", "int", min_value=0),
            _SPLIT,
        ),
        unique=("patient_id", "image_id", "cls"),
        description="Pixel counts per image and class.",
    ),
    "detection": TableSpec(
        "detection",
        (
            _PATIENT,
            _IMAGE,
            _c("cls", "token"),
            _c("present_true", "flag"),
            _c("present_pred", "flag"),
            _SPLIT,
        ),
        unique=("patient_id", "image_id", "cls"),
        description="Presence of an object class per image.",
    ),
    "fdi": TableSpec(
        "fdi",
        (
            _PATIENT,
            _IMAGE,
            _c("segment_id", "id"),
            _c("fdi_true", "fdi"),
            _c("fdi_pred", "fdi_pred", description="FDI code or 'undetermined'."),
            _c("has_stl", "flag"),
            _SPLIT,
        ),
        unique=("patient_id", "image_id", "segment_id"),
        description="Tooth numbering per matched tooth segment.",
    ),
    "scale": TableSpec(
        "scale",
        (
            _PATIENT,
            _IMAGE,
            _c("kind", "enum", allowed=SCALE_KINDS),
            _c("scale_pred", "float", min_value=0.0, exclusive_min=True),
            _c("scale_ref", "float", min_value=0.0, exclusive_min=True),
            _c("rel_sigma", "float", required=False, min_value=0.0,
               description="Predicted relative 1-sigma of the scale."),
            _SPLIT,
        ),
        unique=("patient_id", "image_id", "kind"),
        description="Calibration scale per image (mm per px or any consistent unit).",
    ),
    "registration": TableSpec(
        "registration",
        (
            _PATIENT,
            _IMAGE,
            _c("kind", "enum", allowed=REGISTRATION_KINDS),
            _c("rot_err_deg", "float", required=False, min_value=0.0),
            _c("trans_err_mm", "float", required=False, min_value=0.0),
            _c("fdi", "fdi", required=False),
            _c("iou", "float", required=False, **_PROB),
            _SPLIT,
        ),
        unique=("patient_id", "image_id", "kind", "fdi"),
        description="[v2] STL-to-photo registration errors (synthetic) and per-tooth IoU (clinical).",
    ),
    "decisions": TableSpec(
        "decisions",
        (
            _PATIENT,
            _c("key", "key"),
            _c("confidence", "float"),
            _c("correct", "flag"),
            _SPLIT,
        ),
        description="One row per parameter answer, for abstention tuning and evaluation.",
    ),
    "probabilities": TableSpec(
        "probabilities",
        (
            _PATIENT,
            _c("task", "prob_task"),
            _c("p_pred", "float", **_PROB),
            _c("correct", "flag"),
            _SPLIT,
        ),
        description="Predicted probability of the given answer and whether it was right (ECE).",
    ),
    "latency": TableSpec(
        "latency",
        (
            _c("scenario", "enum", allowed=LATENCY_SCENARIOS),
            _c("seconds", "float", min_value=0.0),
        ),
        description="Wall-clock seconds per run; load_* rows come from the peak-load test.",
    ),
}


def derive_landmark_set(name: str) -> str:
    """Default landmark set from the name: ie_/um_/lm_/gz_ -> dental, cp_ -> contact,
    otherwise face. Profile landmarks must be marked with ``landmark_set=profile``."""
    if name.startswith(DENTAL_POINT_PREFIXES):
        return "dental"
    if name.startswith(CONTACT_POINT_PREFIXES):
        return "contact"
    return "face"


# --------------------------------------------------------------------------------------
# Table
# --------------------------------------------------------------------------------------

def _to_array(values: Sequence[Any]) -> np.ndarray:
    if isinstance(values, np.ndarray):
        return values
    vals = list(values)
    if vals and all(isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool) for v in vals):
        return np.asarray(vals, dtype=float)
    return np.asarray(["" if v is None else str(v) for v in vals], dtype=object)


class Table:
    """Column store with numpy arrays of equal length."""

    __slots__ = ("name", "_cols", "_n", "path", "sha256", "subgroup_columns")

    def __init__(
        self,
        name: str,
        columns: Mapping[str, Sequence[Any]],
        *,
        path: Path | None = None,
        sha256: str | None = None,
        subgroup_columns: Sequence[str] = (),
    ) -> None:
        cols: dict[str, np.ndarray] = {}
        n: int | None = None
        for key, values in columns.items():
            arr = _to_array(values)
            if arr.ndim != 1:
                raise ValueError(f"column {key!r} must be one-dimensional")
            if n is None:
                n = len(arr)
            elif len(arr) != n:
                raise ValueError(f"column {key!r} has {len(arr)} rows, expected {n}")
            cols[key] = arr
        self.name = name
        self._cols = cols
        self._n = n or 0
        self.path = path
        self.sha256 = sha256
        self.subgroup_columns = tuple(c for c in subgroup_columns if c in cols)

    def __len__(self) -> int:
        return self._n

    def __contains__(self, column: object) -> bool:
        return column in self._cols

    def __getitem__(self, column: str) -> np.ndarray:
        try:
            return self._cols[column]
        except KeyError:
            raise KeyError(f"table {self.name!r} has no column {column!r}") from None

    def __repr__(self) -> str:
        return f"Table({self.name!r}, rows={self._n}, columns={list(self._cols)})"

    @property
    def columns(self) -> list[str]:
        return list(self._cols)

    def get(self, column: str, default: Any = None) -> Any:
        return self._cols.get(column, default)

    def take(self, indices: Any) -> "Table":
        idx = np.asarray(indices, dtype=np.intp).reshape(-1)
        return Table(self.name, {k: v[idx] for k, v in self._cols.items()}, path=self.path,
                     sha256=self.sha256, subgroup_columns=self.subgroup_columns)

    def filter(self, mask: Any) -> "Table":
        m = np.asarray(mask, dtype=bool).reshape(-1)
        if len(m) != self._n:
            raise ValueError(f"mask has {len(m)} entries, table has {self._n} rows")
        return self.take(np.flatnonzero(m))

    def with_columns(self, **columns: Sequence[Any]) -> "Table":
        cols = dict(self._cols)
        cols.update({k: _to_array(v) for k, v in columns.items()})
        return Table(self.name, cols, path=self.path, sha256=self.sha256, subgroup_columns=self.subgroup_columns)

    def records(self) -> list[dict[str, Any]]:
        keys = list(self._cols)
        return [dict(zip(keys, row)) for row in zip(*(self._cols[k].tolist() for k in keys))]

    def unique(self, column: str) -> list[Any]:
        return sorted(set(self[column].tolist()), key=str)

    def patients(self) -> set[str]:
        return set(self["patient_id"].tolist()) if "patient_id" in self else set()


# --------------------------------------------------------------------------------------
# parsing and validation
# --------------------------------------------------------------------------------------

def file_sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


class _Errors:
    def __init__(self, source: str) -> None:
        self.source = source
        self.items: list[str] = []

    def add(self, line: int | None, column: str | None, message: str) -> None:
        where = self.source if line is None else f"{self.source}:{line}"
        col = f" column '{column}':" if column else ""
        self.items.append(f"{where}:{col} {message}")

    def __bool__(self) -> bool:
        return bool(self.items)


def _parse_cell(spec: ColumnSpec, text: str) -> tuple[Any, str | None]:
    """Return ``(value, error)``; ``text`` is already stripped and non-empty."""
    k = spec.kind
    if k == "id":
        return (text, None) if _ID_RE.match(text) else (None, f"invalid identifier {text!r}")
    if k == "key":
        return (text, None) if _KEY_RE.match(text) else (None, f"invalid parameter key {text!r}")
    if k == "task":
        return (text, None) if _TASK_RE.match(text) else (None, f"unknown task {text!r}")
    if k == "prob_task":
        return (text, None) if _PROB_TASK_RE.match(text) else (None, f"invalid task {text!r}")
    if k == "rater":
        return (text, None) if _RATER_RE.match(text) else (None, f"invalid rater id {text!r}")
    if k == "name":
        return (text, None) if _NAME_RE.match(text) else (None, f"invalid landmark name {text!r}")
    if k == "token":
        return (text, None) if _TOKEN_RE.match(text) else (None, f"invalid class name {text!r}")
    if k == "label":
        return text, None
    if k == "enum":
        assert spec.allowed is not None
        if text in spec.allowed:
            return text, None
        return None, f"{text!r} is not one of {', '.join(spec.allowed)}"
    if k == "flag":
        if text in ("0", "1"):
            return float(text), None
        return None, f"expected 0 or 1, got {text!r}"
    if k in ("fdi", "fdi_pred"):
        if k == "fdi_pred" and text == UNDETERMINED:
            return text, None
        if _INT_RE.match(text) and _fdi.is_valid(int(text)):
            return str(int(text)), None
        return None, f"{text!r} is not a valid FDI tooth code"
    if k == "int":
        if not _INT_RE.match(text):
            return None, f"expected a non-negative integer, got {text!r}"
        value = float(int(text))
    elif k == "float":
        try:
            value = float(text)
        except ValueError:
            return None, f"expected a number, got {text!r}"
        if not math.isfinite(value):
            return None, f"expected a finite number, got {text!r}"
    else:  # pragma: no cover - programming error
        raise AssertionError(f"unknown column kind {k}")
    if spec.min_value is not None:
        if spec.exclusive_min and not value > spec.min_value:
            return None, f"must be > {spec.min_value:g}, got {text}"
        if not spec.exclusive_min and value < spec.min_value:
            return None, f"must be >= {spec.min_value:g}, got {text}"
    if spec.max_value is not None and value > spec.max_value:
        return None, f"must be <= {spec.max_value:g}, got {text}"
    return value, None


def _check_header(spec: TableSpec, header: Sequence[str], subgroup_columns: Sequence[str], err: _Errors) -> None:
    seen: set[str] = set()
    for name in header:
        if name in seen:
            err.add(None, None, f"duplicate column '{name}'")
        seen.add(name)
    known = set(spec.column_names)
    missing = [c.name for c in spec.columns if c.required and c.name not in seen]
    if missing:
        err.add(None, None, f"missing required column(s): {', '.join(missing)}")
    unknown = [h for h in header if h not in known and h not in subgroup_columns]
    if unknown:
        err.add(None, None, f"unknown column(s): {', '.join(unknown)} (optional subgroup columns must be "
                            "declared in the run config under 'subgroup_columns')")


def _validate_rows(
    spec: TableSpec,
    header: Sequence[str],
    rows: Iterable[tuple[int, Sequence[str]]],
    *,
    subgroup_columns: Sequence[str],
    ordinal_levels: Mapping[str, Sequence[str]],
    err: _Errors,
) -> dict[str, list[Any]]:
    present_specs = [spec.column(h) if h in spec.column_names else None for h in header]
    data: dict[str, list[Any]] = {h: [] for h in header}
    lines: list[int] = []
    for line, cells in rows:
        if len(cells) != len(header):
            err.add(line, None, f"expected {len(header)} fields, got {len(cells)}")
            continue
        lines.append(line)
        for h, cs, raw in zip(header, present_specs, cells):
            text = raw.strip()
            if cs is None:  # declared subgroup column: free text
                data[h].append(text)
                continue
            if text == "":
                if cs.required and not cs.nullable:
                    err.add(line, h, "empty value in a required column")
                data[h].append(math.nan if cs.numeric else "")
                continue
            value, problem = _parse_cell(cs, text)
            if problem:
                err.add(line, h, problem)
                value = math.nan if cs.numeric else ""
            data[h].append(value)
    data["__line__"] = lines
    # optional columns absent from the header: fill with empty values
    for cs in spec.columns:
        if cs.name not in data:
            data[cs.name] = [math.nan if cs.numeric else ""] * len(lines)
    _ROW_CHECKS.get(spec.name, _no_check)(data, err, ordinal_levels)
    _check_unique(spec, data, err)
    return data


def _no_check(data: dict[str, list[Any]], err: _Errors, ordinal_levels: Mapping[str, Sequence[str]]) -> None:
    return None


def _is_missing(v: Any) -> bool:
    return v == "" or (isinstance(v, float) and math.isnan(v))


def _check_unique(spec: TableSpec, data: dict[str, list[Any]], err: _Errors) -> None:
    if not spec.unique:
        return
    seen: dict[tuple, int] = {}
    cols = [data[c] for c in spec.unique]
    for i, key in enumerate(zip(*cols)):
        norm = tuple("" if _is_missing(v) else v for v in key)
        if norm in seen:
            err.add(data["__line__"][i], None,
                    f"duplicate row for ({', '.join(spec.unique)}) = {norm!r}, first at line {seen[norm]}")
        else:
            seen[norm] = data["__line__"][i]


def _task_family(task: str) -> str:
    return task.split(":", 1)[0]


def _check_classification(data: dict[str, list[Any]], err: _Errors, ordinal_levels: Mapping[str, Sequence[str]]) -> None:
    for i, task in enumerate(data["task"]):
        if not task:
            continue
        line = data["__line__"][i]
        fam = _task_family(task)
        y_true, y_pred = data["y_true"][i], data["y_pred"][i]
        if fam == "view" and y_pred == "unknown":
            data["y_pred"][i] = y_pred = UNDETERMINED  # schema ViewType "unknown" is an abstention
        if y_true == UNDETERMINED:
            err.add(line, "y_true", "ground truth cannot be 'undetermined'")
            continue
        vocab = TASK_LABELS.get(fam)
        if fam == "category":
            key = task.split(":", 1)[1]
            levels = ordinal_levels.get(key)
            if levels is not None:
                vocab = tuple(levels)
        if vocab is not None:
            if y_true and y_true not in vocab:
                err.add(line, "y_true", f"{y_true!r} is not a valid label for task {task} ({', '.join(vocab)})")
            if y_pred and y_pred != UNDETERMINED and y_pred not in vocab:
                err.add(line, "y_pred", f"{y_pred!r} is not a valid label for task {task} "
                                        f"({', '.join(vocab)} or {UNDETERMINED})")
        if fam == "parity":
            for col in ("mirrored", "has_stl"):
                if _is_missing(data[col][i]):
                    err.add(line, col, "required for parity rows")
        elif data["mirrored"][i] == 1.0:
            err.add(line, "mirrored", "mirrored=1 is only meaningful for parity rows")


def _check_landmarks(data: dict[str, list[Any]], err: _Errors, ordinal_levels: Mapping[str, Sequence[str]]) -> None:
    preds: dict[tuple, tuple[Any, Any, int]] = {}
    for i, name in enumerate(data["name"]):
        line = data["__line__"][i]
        xp, yp = data["x_pred"][i], data["y_pred"][i]
        if _is_missing(xp) != _is_missing(yp):
            err.add(line, "x_pred", "x_pred and y_pred must both be given or both be empty")
        if name and not data["landmark_set"][i]:
            data["landmark_set"][i] = derive_landmark_set(name)
        key = (data["patient_id"][i], data["image_id"][i], name)
        cur = (None if _is_missing(xp) else xp, None if _is_missing(yp) else yp)
        if key in preds:
            if preds[key][:2] != cur:
                err.add(line, "x_pred", f"prediction differs from line {preds[key][2]} for the same point "
                                        "(all annotations of one point share one model prediction)")
        else:
            preds[key] = (cur[0], cur[1], line)


def _check_continuous(data: dict[str, list[Any]], err: _Errors, ordinal_levels: Mapping[str, Sequence[str]]) -> None:
    # A key may legitimately come in several units (mm when calibrated, ratio otherwise; see
    # config/parameter_catalog.yaml); model and reference values pair only when units match.
    for i, _key in enumerate(data["key"]):
        line = data["__line__"][i]
        lo, hi = data["ci_lo"][i], data["ci_hi"][i]
        if _is_missing(lo) != _is_missing(hi):
            err.add(line, "ci_lo", "ci_lo and ci_hi must both be given or both be empty")
        elif not _is_missing(lo) and lo > hi:
            err.add(line, "ci_lo", f"ci_lo ({lo}) > ci_hi ({hi})")
        posed = [not _is_missing(data[c][i]) for c in ("pose_person", "yaw_deg", "pitch_deg")]
        if any(posed) and not all(posed):
            err.add(line, "pose_person", "pose_person, yaw_deg and pitch_deg must be given together")


def _check_categorical(data: dict[str, list[Any]], err: _Errors, ordinal_levels: Mapping[str, Sequence[str]]) -> None:
    for i, key in enumerate(data["key"]):
        levels = ordinal_levels.get(key)
        value = data["value"][i]
        if levels is not None and value and value != UNDETERMINED and value not in levels:
            err.add(data["__line__"][i], "value",
                    f"{value!r} is not an ordinal level of {key} ({', '.join(levels)})")


def _check_registration(data: dict[str, list[Any]], err: _Errors, ordinal_levels: Mapping[str, Sequence[str]]) -> None:
    for i, kind in enumerate(data["kind"]):
        line = data["__line__"][i]
        if kind == "synthetic":
            for col in ("rot_err_deg", "trans_err_mm"):
                if _is_missing(data[col][i]):
                    err.add(line, col, "required for synthetic rows")
        elif kind == "clinical":
            for col in ("iou", "fdi"):
                if _is_missing(data[col][i]):
                    err.add(line, col, "required for clinical rows")


_ROW_CHECKS = {
    "classification": _check_classification,
    "landmarks": _check_landmarks,
    "continuous": _check_continuous,
    "categorical": _check_categorical,
    "registration": _check_registration,
}


def _build_table(spec: TableSpec, data: dict[str, list[Any]], *, path: Path | None, sha256: str | None,
                 subgroup_columns: Sequence[str]) -> Table:
    cols: dict[str, np.ndarray] = {}
    for cs in spec.columns:
        values = data[cs.name]
        cols[cs.name] = (np.asarray(values, dtype=float) if cs.numeric
                         else np.asarray(values, dtype=object))
    for sg in subgroup_columns:
        if sg in data:
            cols[sg] = np.asarray(data[sg], dtype=object)
    cols["__line__"] = np.asarray(data["__line__"], dtype=float)
    return Table(spec.name, cols, path=path, sha256=sha256, subgroup_columns=subgroup_columns)


def _validate_subgroup_names(subgroup_columns: Sequence[str]) -> None:
    reserved = {c for spec in TABLE_SPECS.values() for c in spec.column_names}
    for name in subgroup_columns:
        if not _SUBGROUP_RE.match(str(name)):
            raise ConfigError(f"invalid subgroup column name {name!r}")
        if name in reserved:
            raise ConfigError(f"subgroup column {name!r} collides with a specified column")


def load_table(
    name: str,
    path: str | Path,
    *,
    subgroup_columns: Sequence[str] = (),
    ordinal_levels: Mapping[str, Sequence[str]] | None = None,
) -> Table:
    """Load and strictly validate one CSV table; raises :class:`TableValidationError`."""
    if name not in TABLE_SPECS:
        raise ConfigError(f"unknown table {name!r}; known tables: {', '.join(TABLE_SPECS)}")
    _validate_subgroup_names(subgroup_columns)
    spec = TABLE_SPECS[name]
    p = Path(path)
    err = _Errors(str(p))
    if not p.is_file():
        raise TableValidationError([f"{p}: file not found"])
    try:
        with open(p, encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            try:
                header = [h.strip() for h in next(reader)]
            except StopIteration:
                raise TableValidationError([f"{p}: empty file (a header row is required)"]) from None
            _check_header(spec, header, subgroup_columns, err)
            if err:
                raise TableValidationError(err.items)
            rows = [(reader.line_num, cells) for cells in reader if cells and any(c.strip() for c in cells)]
    except UnicodeDecodeError as exc:
        raise TableValidationError([f"{p}: not valid UTF-8 ({exc})"]) from None
    data = _validate_rows(spec, header, rows, subgroup_columns=subgroup_columns,
                          ordinal_levels=ordinal_levels or {}, err=err)
    if err:
        raise TableValidationError(err.items)
    return _build_table(spec, data, path=p, sha256=file_sha256(p), subgroup_columns=subgroup_columns)


def table_from_records(
    name: str,
    records: Iterable[Mapping[str, Any]],
    *,
    subgroup_columns: Sequence[str] = (),
    ordinal_levels: Mapping[str, Sequence[str]] | None = None,
    columns: Sequence[str] | None = None,
) -> Table:
    """Build a table from row mappings with exactly the CSV validation (values are converted
    to text first; ``None`` is an empty cell). ``columns`` fixes the header; by default it is
    the union of the record keys in first-seen order."""
    if name not in TABLE_SPECS:
        raise ConfigError(f"unknown table {name!r}")
    _validate_subgroup_names(subgroup_columns)
    spec = TABLE_SPECS[name]
    recs = list(records)
    if columns is None:
        header: list[str] = []
        for r in recs:
            for k in r:
                if k not in header:
                    header.append(k)
    else:
        header = list(columns)
    err = _Errors(f"<{name}>")
    _check_header(spec, header, subgroup_columns, err)
    if err:
        raise TableValidationError(err.items)

    def text(v: Any) -> str:
        if v is None:
            return ""
        if isinstance(v, bool):
            return "1" if v else "0"
        if isinstance(v, float) and math.isnan(v):
            return ""
        return str(v)

    rows = [(i + 2, [text(r.get(h)) for h in header]) for i, r in enumerate(recs)]
    data = _validate_rows(spec, header, rows, subgroup_columns=subgroup_columns,
                          ordinal_levels=ordinal_levels or {}, err=err)
    if err:
        raise TableValidationError(err.items)
    return _build_table(spec, data, path=None, sha256=None, subgroup_columns=subgroup_columns)


def check_split_disjoint(tables: Mapping[str, Table]) -> None:
    """Splits are by patient: a patient may appear in one split only, across all tables."""
    where: dict[str, dict[str, str]] = defaultdict(dict)
    for name, t in tables.items():
        if "split" not in t or "patient_id" not in t:
            continue
        for pid, split in zip(t["patient_id"].tolist(), t["split"].tolist()):
            where[pid].setdefault(split, name)
    problems = [
        f"patient {pid} appears in more than one split: "
        + ", ".join(f"{s} (in {tbl})" for s, tbl in sorted(splits.items()))
        for pid, splits in sorted(where.items())
        if len(splits) > 1
    ]
    if problems:
        raise TableValidationError(problems)


def load_tables(
    paths: Mapping[str, str | Path],
    *,
    subgroup_columns: Sequence[str] = (),
    ordinal_levels: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Table]:
    """Load every listed table, collect all problems, then check split disjointness."""
    tables: dict[str, Table] = {}
    errors: list[str] = []
    for name, path in paths.items():
        try:
            tables[name] = load_table(name, path, subgroup_columns=subgroup_columns, ordinal_levels=ordinal_levels)
        except TableValidationError as exc:
            errors.extend(exc.errors)
    if errors:
        raise TableValidationError(errors)
    check_split_disjoint(tables)
    return tables


# --------------------------------------------------------------------------------------
# run configuration
# --------------------------------------------------------------------------------------

_RUN_KEYS = {
    "run_id", "stage", "split", "gates", "tables", "subgroup_columns", "model_rater", "reference_raters",
    "inter_expert", "ordinal_levels", "n_boot", "seed", "alpha", "output_dir", "frozen_test",
    "abstention_thresholds", "description",
}
CEILINGS = ("face_landmarks_mre_px", "profile_landmarks_mre_px", "categorical_kappa", "continuous_loa_abs")


@dataclass
class RunConfig:
    """Normalised run configuration (see ``evaluation/README.md``)."""

    stage: str = "mvp"
    split: str = "test"
    tables: dict[str, Path] = field(default_factory=dict)
    gates_path: Path | None = None
    subgroup_columns: list[str] = field(default_factory=list)
    model_rater: str = "model"
    reference_raters: list[str] | None = None
    inter_expert: dict[str, Any] = field(default_factory=dict)
    ordinal_levels: dict[str, list[str]] = field(default_factory=dict)
    n_boot: int = 2000
    seed: int = 0
    alpha: float = 0.05
    output_dir: Path | None = None
    frozen_manifest: Path | None = None
    frozen_data_root: Path | None = None
    abstention_thresholds: dict[str, float] | None = None
    run_id: str | None = None
    description: str | None = None
    config_path: Path | None = None
    config_sha256: str | None = None
    #: Development override: evaluate the test split without a verified manifest. Settable
    #: only from the command line flag or programmatically, never from the YAML file.
    allow_unverified_test: bool = False
    #: Result of the manifest verification, filled in by the harness.
    manifest_status: dict[str, Any] | None = None

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any], *, base_dir: Path | None = None) -> "RunConfig":
        if isinstance(data, RunConfig):
            return data
        unknown = set(data) - _RUN_KEYS - {"allow_unverified_test", "manifest_status", "gates_path"}
        if unknown:
            raise ConfigError(f"unknown run-config key(s): {', '.join(sorted(unknown))}")
        base = base_dir or Path.cwd()

        def resolve(p: Any) -> Path | None:
            if p is None or p == "":
                return None
            q = Path(str(p)).expanduser()
            return q if q.is_absolute() else (base / q)

        stage = str(data.get("stage", "mvp"))
        if stage not in STAGES:
            raise ConfigError(f"stage must be one of {', '.join(STAGES)}, got {stage!r}")
        split = str(data.get("split", "test"))
        if split not in SPLITS:
            raise ConfigError(f"split must be one of {', '.join(SPLITS)}, got {split!r}")
        tables_raw = data.get("tables") or {}
        if not isinstance(tables_raw, Mapping):
            raise ConfigError("'tables' must map table names to CSV paths")
        tables: dict[str, Path] = {}
        for name, p in tables_raw.items():
            if name not in TABLE_SPECS:
                raise ConfigError(f"unknown table {name!r} in 'tables'; known: {', '.join(TABLE_SPECS)}")
            if p is None:
                continue
            resolved = resolve(p)
            assert resolved is not None
            tables[str(name)] = resolved
        sub = list(data.get("subgroup_columns") or [])
        _validate_subgroup_names(sub)
        inter = data.get("inter_expert", "compute")
        if inter is None or inter == "compute":
            inter_map: dict[str, Any] = {}
        elif isinstance(inter, Mapping):
            bad = set(inter) - set(CEILINGS)
            if bad:
                raise ConfigError(f"unknown inter_expert entr(y/ies): {', '.join(sorted(bad))}; "
                                  f"known: {', '.join(CEILINGS)}")
            inter_map = {k: v for k, v in inter.items() if v != "compute"}
            for k, v in inter_map.items():
                if isinstance(v, Mapping):
                    for kk, vv in v.items():
                        if not isinstance(vv, (int, float)) or isinstance(vv, bool):
                            raise ConfigError(f"inter_expert.{k}.{kk} must be a number")
                elif not isinstance(v, (int, float)) or isinstance(v, bool):
                    raise ConfigError(f"inter_expert.{k} must be a number, a mapping or 'compute'")
        else:
            raise ConfigError("'inter_expert' must be 'compute' or a mapping")
        ordinal = data.get("ordinal_levels") or {}
        if not isinstance(ordinal, Mapping) or not all(isinstance(v, (list, tuple)) for v in ordinal.values()):
            raise ConfigError("'ordinal_levels' must map parameter keys to ordered lists of levels")
        ordinal_levels = {str(k): [str(x) for x in v] for k, v in ordinal.items()}
        for k, levels in ordinal_levels.items():
            if len(set(levels)) != len(levels) or len(levels) < 2:
                raise ConfigError(f"ordinal_levels.{k} must list at least two distinct levels")
        frozen = data.get("frozen_test") or {}
        if not isinstance(frozen, Mapping) or set(frozen) - {"manifest", "data_root"}:
            raise ConfigError("'frozen_test' takes 'manifest' and 'data_root'")
        thresholds = data.get("abstention_thresholds")
        if isinstance(thresholds, (str, Path)):
            tpath = resolve(thresholds)
            assert tpath is not None
            try:
                loaded = yaml.safe_load(tpath.read_text(encoding="utf-8")) or {}
            except OSError as exc:
                raise ConfigError(f"cannot read abstention thresholds {tpath}: {exc}") from None
            thresholds = loaded.get("thresholds", loaded) if isinstance(loaded, Mapping) else None
        if thresholds is not None:
            if not isinstance(thresholds, Mapping):
                raise ConfigError("'abstention_thresholds' must map parameter keys to thresholds")
            thresholds = {str(k): float(v["threshold"] if isinstance(v, Mapping) else v)
                          for k, v in thresholds.items()}
        n_boot = int(data.get("n_boot", 2000))
        if n_boot < 1:
            raise ConfigError("n_boot must be >= 1")
        alpha = float(data.get("alpha", 0.05))
        if not 0 < alpha < 1:
            raise ConfigError("alpha must be within (0, 1)")
        refs = data.get("reference_raters")
        gates_value = data.get("gates", data.get("gates_path"))
        return cls(
            stage=stage,
            split=split,
            tables=tables,
            gates_path=resolve(gates_value) if gates_value else None,
            subgroup_columns=sub,
            model_rater=str(data.get("model_rater", "model")),
            reference_raters=[str(r) for r in refs] if refs else None,
            inter_expert=inter_map,
            ordinal_levels=ordinal_levels,
            n_boot=n_boot,
            seed=int(data.get("seed", 0)),
            alpha=alpha,
            output_dir=resolve(data.get("output_dir")),
            frozen_manifest=resolve(frozen.get("manifest")),
            frozen_data_root=resolve(frozen.get("data_root")),
            abstention_thresholds=thresholds,
            run_id=str(data["run_id"]) if data.get("run_id") is not None else None,
            description=data.get("description"),
            allow_unverified_test=bool(data.get("allow_unverified_test", False)),
            manifest_status=data.get("manifest_status"),
        )


def load_run_config(path: str | Path) -> RunConfig:
    """Read a run-config YAML; relative paths are resolved against the file's directory.
    ``allow_unverified_test`` is rejected here: it is a command-line flag only."""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read run config {p}: {exc}") from None
    data = yaml.safe_load(text) or {}
    if not isinstance(data, Mapping):
        raise ConfigError(f"{p}: the run config must be a mapping")
    for forbidden in ("allow_unverified_test", "manifest_status"):
        if forbidden in data:
            raise ConfigError(f"{p}: '{forbidden}' cannot be set in the run config "
                              "(use the --allow-unverified-test command line flag for development runs)")
    cfg = RunConfig.from_mapping(data, base_dir=p.resolve().parent)
    cfg.config_path = p.resolve()
    cfg.config_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return cfg


def iter_rows(table: Table) -> Iterator[dict[str, Any]]:
    """Rows of a table as mappings (convenience for small tables)."""
    yield from table.records()
