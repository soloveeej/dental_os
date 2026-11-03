"""Import the Poseidon3D dataset (Kubík & Španěl, Bioengineering 2024; Zenodo record 15608906,
CC BY 4.0) into the common layout ``<name>/<name>.ply + <name>.json`` (FDI labels).

Archive layout (confirmed on the real archive, 27.10.2026):
    data/metadata.json   list of cases: id, *_paths, <jaw>_region_mapping (17 slots), markers
    data/split.txt       "train:", "validation:", "test-simple:", "test-complex:" + case ids
    data/<case>/<case>_MODEL_<maxilla|mandible>.stl
    data/<case>/<case>_REGIONS_FACES_<jaw>.pkl      list: one int per face
    data/<case>/<case>_MAPPING_<jaw>.pkl            tuple of 17 slots: region index or -1
    data/<case>/*_REGIONS_FACES_TRANSLATED_*_<jaw>.pkl, *_QUADRANT_NUMBERING_*_<jaw>.pkl (variants)
In the main label file the regions present in a scan are numbered 0..K-1 and gingiva is 17;
the 17-slot mapping says which slot (tooth position) each region index occupies.

Neither the slot order nor the variants are documented (the paper names the classes R1..R8, L1..L8
and G but not whether L/R is the patient's side in both jaws), so the importer *calibrates* the
decoding on a sample of scans against the geometry: in the canonical frame (canonical.py) every
tooth, central incisors included, must lie on its own side of the midline and the teeth must
follow the arch order. Candidates: per-face names, FDI codes, fixed integer orders and region
index + slot table in several slot orders, on every label variant. Candidates that give the same
labels (tooth identity on >= 99% of the tooth area) are grouped; the best group must win clearly.
Each jaw is calibrated on its own, because the slot order may be mirrored between the jaws.
Scans that still fail are excluded and listed. Pickles are read with a restricted unpickler
(safe_pickle.py).
"""

from __future__ import annotations

import csv
import json
from collections import Counter
import re
import time
import traceback
import zipfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import safe_pickle
from .canonical import estimate_frame
from .fdi import NUM_CLASSES, class_to_fdi, fdi_to_class
from .geometry import barycenters, clean_mesh, face_areas, face_to_vertex_labels
from .io import instances_from_labels, load_mesh_bytes, save_ply, write_labels_json
from .postprocess import check_numbering

MODEL_RE = re.compile(r"^(?P<prefix>.+)_MODEL_(?P<jaw>maxilla|mandible)\.(?P<ext>stl|obj|ply)$", re.I)
JAW_OF = {"maxilla": "upper", "mandible": "lower"}
SKIP_PARTS = ("__MACOSX",)
VARIANTS = ("primary", "translated", "quadrant")


class FormatError(ValueError):
    pass


# ------------------------------------------------------------------ archive access

class Source:
    """Poseidon3D files read straight from the downloaded zip (no extraction) or a folder."""

    def __init__(self, path):
        self.path = Path(path)
        self.is_zip = self.path.is_file()
        if self.is_zip:
            with zipfile.ZipFile(self.path) as z:
                names = [n for n in z.namelist() if not n.endswith("/")]
        else:
            names = [p.relative_to(self.path).as_posix() for p in self.path.rglob("*") if p.is_file()]
        names = [n for n in names if not any(p in SKIP_PARTS for p in n.split("/"))
                 and not n.split("/")[-1].startswith("._") and n.split("/")[-1] != ".DS_Store"]
        case_dirs = {n.rsplit("/", 2)[-2] for n in names if "/" in n and MODEL_RE.match(n.split("/")[-1])}
        self.cases: dict[str, dict[str, str]] = {c: {} for c in sorted(case_dirs)}
        self.top: dict[str, str] = {}
        for n in names:
            parts = n.split("/")
            if len(parts) >= 2 and parts[-2] in self.cases:
                self.cases[parts[-2]][parts[-1]] = n
            elif parts[-1].lower() in ("metadata.json", "split.txt"):
                self.top[parts[-1].lower()] = n

    def read(self, member: str) -> bytes:
        if self.is_zip:
            with zipfile.ZipFile(self.path) as z:
                return z.read(member)
        return (self.path / member).read_bytes()


@dataclass
class ScanEntry:
    case: str
    jaw_word: str
    jaw: str
    name: str
    model: str
    label_files: list = field(default_factory=list)  # [(member, variant)], primary first
    mapping: str | None = None
    meta_mapping: tuple | None = None  # the same slot table from metadata.json


def label_variant(fname: str) -> str:
    f = fname.lower()
    return "quadrant" if "quadrant" in f else "translated" if "translated" in f else "primary"


def _meta_mappings(src: Source) -> dict:
    out = {}
    if "metadata.json" not in src.top:
        return out
    try:
        meta = json.loads(src.read(src.top["metadata.json"]))
    except (ValueError, OSError):
        return out
    entries = meta if isinstance(meta, list) else list(meta.values()) if isinstance(meta, dict) else []
    for ent in entries:
        if not isinstance(ent, dict) or "id" not in ent:
            continue
        for jw in ("maxilla", "mandible"):
            m = as_mapping(ent.get(f"{jw}_region_mapping"))
            if m is not None:
                out[(str(ent["id"]), jw)] = m
    return out


def discover(src: Source) -> list[ScanEntry]:
    meta_maps = _meta_mappings(src)
    out = []
    for case, files in src.cases.items():
        lower = {f.lower(): f for f in files}
        for fname in sorted(files):
            m = MODEL_RE.match(fname)
            if not m:
                continue
            prefix, jw = m["prefix"], m["jaw"].lower()
            primary = lower.get(f"{prefix}_regions_faces_{jw}.pkl".lower())
            candidates = [f for f in files if f.lower().endswith(f"_{jw}.pkl") and "_regions_faces" in f.lower()]
            labels, seen = [], set()
            # one file per variant; the file named after the model wins, then alphabetical
            for f in ([primary] if primary else []) + sorted(c for c in candidates if c != primary):
                v = label_variant(f)
                if v not in seen:
                    seen.add(v)
                    labels.append((files[f], v))
            mp = lower.get(f"{prefix}_mapping_{jw}.pkl".lower())
            out.append(ScanEntry(case=case, jaw_word=jw, jaw=JAW_OF[jw], name=f"{case}_{JAW_OF[jw]}",
                                 model=files[fname], label_files=labels, mapping=files[mp] if mp else None,
                                 meta_mapping=meta_maps.get((case, jw))))
    return out


# ------------------------------------------------------------------ reading label objects

def describe(obj, depth: int = 0) -> str:
    """Short structural description of an unpickled object (for the format report)."""
    pad = "  " * depth
    if isinstance(obj, np.ndarray):
        s = f"ndarray shape={obj.shape} dtype={obj.dtype}"
        if obj.ndim == 1 and obj.size:
            try:
                u, c = np.unique(obj, return_counts=True)
                s += f" unique({len(u)})=" + ", ".join(f"{a!r}:{b}" for a, b in list(zip(u, c))[:24])
            except TypeError:
                s += f" first={obj[:5].tolist()!r}"
        return s
    if isinstance(obj, (list, tuple)):
        s = f"{type(obj).__name__} len={len(obj)} first={[type(x).__name__ for x in obj[:3]]}"
        if obj and isinstance(obj[0], dict):
            return s + f" keys={list(obj[0])[:16]} first_entry={repr(obj[0])[:600]}"
        if len(obj) <= 40:
            return s + f" values={list(obj)!r}"[:800]
        try:
            vals, counts = np.unique(np.asarray([str(x) for x in obj]), return_counts=True)
            s += f" unique({len(vals)})=" + ", ".join(f"{a}:{b}" for a, b in list(zip(vals, counts))[:24])
        except Exception:  # noqa: BLE001
            pass
        return s
    if isinstance(obj, dict):
        lines = [f"dict len={len(obj)}"]
        for k in list(obj)[: 6 if depth else 20]:
            lines.append(f"{pad}  {k!r}: " + (describe(obj[k], depth + 1) if depth < 2 else type(obj[k]).__name__))
        return "\n".join(lines)
    if hasattr(obj, "to_numpy"):
        return f"{type(obj).__module__}.{type(obj).__name__} -> " + describe(obj.to_numpy(), depth)
    return f"{type(obj).__name__}: {repr(obj)[:200]}"


def _norm_token(x):
    if x is None:
        return None
    if isinstance(x, bytes):
        x = x.decode("utf-8", "replace")
    if isinstance(x, (np.integer, int)) and not isinstance(x, bool):
        return int(x)
    if isinstance(x, (np.floating, float)):
        if not np.isfinite(x):
            return None
        return int(x) if float(x).is_integer() else str(x)
    s = str(x).strip()
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def _normalize(arr) -> np.ndarray:
    arr = np.asarray(arr)
    if arr.dtype.kind in "iub":
        return arr.astype(np.int64).astype(object)
    out = np.empty(len(arr), dtype=object)
    cache = {}
    for i, x in enumerate(arr.tolist()):
        key = (type(x), x) if not isinstance(x, float) or np.isfinite(x) else ("nan",)
        try:
            tok = cache[key]
        except (KeyError, TypeError):
            tok = _norm_token(x)
            try:
                cache[key] = tok
            except TypeError:
                pass
        out[i] = tok
    return out


def _is_index_seq(v) -> bool:
    try:
        a = np.asarray(v)
    except Exception:  # noqa: BLE001
        return False
    return a.ndim == 1 and (a.size == 0 or a.dtype.kind in "iub")


def _as_array(obj) -> np.ndarray:
    if isinstance(obj, np.ndarray):
        return obj
    try:
        arr = np.asarray(obj)
        if arr.dtype.kind in "iubfUS":
            return arr
    except (ValueError, TypeError):
        pass
    return np.asarray(obj, dtype=object)


def face_tokens(obj, n_faces: int) -> np.ndarray:
    """Per-face raw labels (python int / str / None) from the common pickle layouts."""
    if isinstance(obj, dict):
        lower = {str(k).lower(): k for k in obj}
        for key in ("labels", "face_labels", "faces", "regions", "regions_faces", "per_face", "label"):
            if key in lower:
                try:
                    return face_tokens(obj[lower[key]], n_faces)
                except FormatError:
                    pass
        keys = list(obj)
        if (len(obj) == n_faces and all(isinstance(k, (int, np.integer)) for k in keys)
                and min(keys) == 0 and max(keys) == n_faces - 1):
            return _normalize(np.array([obj[i] for i in range(n_faces)], dtype=object))
        if obj and all(_is_index_seq(v) for v in obj.values()):
            out = np.full(n_faces, None, dtype=object)
            for k, v in obj.items():
                a = np.asarray(v).ravel()
                if a.size == 0:
                    continue
                if a.dtype.kind == "b":
                    if len(a) != n_faces:
                        raise FormatError(f"mask for region {k!r} has {len(a)} entries, mesh has {n_faces} faces")
                    a = np.nonzero(a)[0]
                if a.size == 0:
                    continue
                if a.min() < 0 or a.max() >= n_faces:
                    raise FormatError(f"face index out of range in region {k!r} (mesh has {n_faces} faces)")
                out[a] = _norm_token(k)
            return out
        raise FormatError("unrecognised dict layout")
    if hasattr(obj, "to_numpy"):
        obj = obj.to_numpy()
    arr = _as_array(obj)
    if arr.ndim == 1 and len(arr) == n_faces:
        return _normalize(arr)
    if arr.ndim == 2:
        if arr.shape[0] == n_faces and 16 <= arr.shape[1] <= 19:
            return _normalize(np.asarray(arr, dtype=float).argmax(1))
        if arr.shape[1] == n_faces and 16 <= arr.shape[0] <= 19:
            return _normalize(np.asarray(arr, dtype=float).argmax(0))
        if arr.shape[0] == n_faces and arr.shape[1] == 1:
            return _normalize(arr[:, 0])
    raise FormatError(f"{arr.ndim}-d array of shape {arr.shape} does not match {n_faces} faces")


def factorize(tokens: np.ndarray):
    uniq, codes = {}, np.empty(len(tokens), dtype=np.int64)
    for i, t in enumerate(tokens.tolist()):
        codes[i] = uniq.setdefault(t, len(uniq))
    return list(uniq), codes


def as_mapping(obj) -> tuple | None:
    """A slot table: sequence of 15..18 ints (region index or -1), or {slot: region}."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        try:
            items = {int(k): v for k, v in obj.items()}
        except (TypeError, ValueError):
            return None
        if sorted(items) != list(range(len(items))):
            return None
        obj = [items[k] for k in range(len(items))]
    try:
        vals = [-1 if x is None else int(x) for x in obj]
    except (TypeError, ValueError):
        return None
    return tuple(vals) if 15 <= len(vals) <= 18 else None


# ------------------------------------------------------------------ label decoders

_NAME_RE = re.compile(r"^([LR])[\s_\-]*0?([1-8])$", re.I)          # R1 .. L8
_PALMER_RE = re.compile(r"^([UL])([LR])[\s_\-]*0?([1-8])$", re.I)   # UR1 = upper right 1
_FDI_NAME_RE = re.compile(r"^(?:TOOTH|T)?[\s_\-]*([1-4])([1-8])$", re.I)
_GUM = {"", "G", "GUM", "GUMS", "GINGIVA", "GINGIVAE", "GINGIVAL", "BG", "BACKGROUND", "NONE", "NULL"}
_SWAP_Q = {1: 2, 2: 1, 3: 4, 4: 3}
_FDI_VALID = {q * 10 + t for q in (1, 2, 3, 4) for t in range(1, 9)}
ORDER_NAMES = ("R8-R1,L1-L8", "L8-L1,R1-R8", "R1-R8,L1-L8", "L1-L8,R1-R8", "FDI", "FDI-mirror")
GUM_PLACEMENTS = [(1, 0), (0, 16), (0, -1), (1, 17), (0, 17), (0, 255)]  # (first tooth code, gingiva)
_R = [f"R{i}" for i in range(1, 9)]
_L = [f"L{i}" for i in range(1, 9)]


def tooth_order(name: str, jaw: str) -> list[str]:
    """16 region names in the given order. 'FDI' = quadrant order of the jaw (upper 1x then 2x,
    lower 3x then 4x)."""
    fixed = {"R8-R1,L1-L8": _R[::-1] + _L, "L8-L1,R1-R8": _L[::-1] + _R,
             "R1-R8,L1-L8": _R + _L, "L1-L8,R1-R8": _L + _R}
    if name in fixed:
        return fixed[name]
    upper_first = (jaw == "upper") == (name == "FDI")
    return _R + _L if upper_first else _L + _R


def slot_arrangement(order: str, extra: str, jaw: str) -> list[str]:
    teeth = tooth_order(order, jaw)
    return (["X"] if extra == "first" else []) + teeth + (["X"] if extra == "last" else [])


def name_to_fdi_or_none(name: str, jaw: str, swap: bool = False) -> int:
    """'R1'..'L8' (patient's right/left) -> FDI; gingiva names -> 0; anything else -> -1."""
    s = str(name).strip().upper()
    if s in _GUM or s == "0":
        return 0
    if m := _NAME_RE.match(s):
        side, tooth = m.group(1), int(m.group(2))
    elif m := _PALMER_RE.match(s):
        side, tooth = m.group(2), int(m.group(3))
    elif m := _FDI_NAME_RE.match(s):
        q, t = int(m.group(1)), int(m.group(2))
        return (_SWAP_Q[q] if swap else q) * 10 + t
    else:
        return -1
    if swap:
        side = "L" if side == "R" else "R"
    quadrant = {("upper", "R"): 1, ("upper", "L"): 2, ("lower", "L"): 3, ("lower", "R"): 4}[(jaw, side)]
    return quadrant * 10 + tooth


def decode(spec: tuple, token, jaw: str, mapping: tuple | None = None) -> int:
    """Map one raw token to FDI (0 gingiva, -1 unknown/ignored) under a decoder ``spec``."""
    kind = spec[0]
    if kind == "slots":
        _, order, extra = spec
        if mapping is None:
            return -1
        arrangement = slot_arrangement(order, extra, jaw)
        if len(arrangement) != len(mapping):
            return -1
        if token is None:
            return 0
        slots = [s for s, r in enumerate(mapping) if r >= 0 and r == token]
        if not slots:
            return 0  # region index not in the table: gingiva (17 in Poseidon3D)
        name = arrangement[slots[0]]
        return -1 if name == "X" else name_to_fdi_or_none(name, jaw)
    if token is None:
        return 0
    if kind == "names":
        swap = spec[1]
        if isinstance(token, int):
            if token == 0:
                return 0
            if token in _FDI_VALID:
                q, t = divmod(token, 10)
                return (_SWAP_Q[q] if swap else q) * 10 + t
            return -1
        return name_to_fdi_or_none(token, jaw, swap)
    if kind == "fdi":
        if not isinstance(token, int):
            return name_to_fdi_or_none(token, jaw, spec[1])
        if token in (0, spec[2] if len(spec) > 2 else 0):
            return 0
        if token in _FDI_VALID:
            q, t = divmod(token, 10)
            return (_SWAP_Q[q] if spec[1] else q) * 10 + t
        return -1
    if kind == "order":
        _, order, first, gum = spec
        if not isinstance(token, int):
            return name_to_fdi_or_none(token, jaw)
        if token == gum:
            return 0
        k = token - first
        if 0 <= k < 16:
            return name_to_fdi_or_none(tooth_order(order, jaw)[k], jaw)
        return -1
    if kind == "map":
        lut = dict(spec[1])
        if token in lut:
            return name_to_fdi_or_none(lut[token], jaw)
        return name_to_fdi_or_none(token, jaw) if isinstance(token, str) else -1
    raise ValueError(f"unknown decoder {spec!r}")


def spec_name(spec: tuple) -> str:
    if spec[0] == "names":
        return "names R/L = patient's side" + (" (SWAPPED)" if spec[1] else "")
    if spec[0] == "fdi":
        g = f", gingiva={spec[2]}" if len(spec) > 2 else ""
        return "FDI codes" + g + (" (quadrants SWAPPED)" if spec[1] else "")
    if spec[0] == "order":
        return f"integers {spec[2]}.. = {spec[1]}, gingiva={spec[3]}"
    if spec[0] == "slots":
        return f"region index + slot table, slots = {'[X] + ' if spec[2] == 'first' else ''}{spec[1]}" \
               f"{' + [X]' if spec[2] == 'last' else ''}"
    return "MAPPING file lookup"


def key_name(key: tuple) -> str:
    return f"{key[0]}: {spec_name(key[1])}"


def mapping_lookup_spec(obj):
    """A decoder from a MAPPING object that maps code <-> region *name*."""
    pairs = None
    if isinstance(obj, dict) and obj:
        k0, v0 = next(iter(obj.items()))
        if isinstance(v0, str) and not isinstance(k0, str):
            pairs = [(_norm_token(k), v) for k, v in obj.items()]
        elif isinstance(k0, str) and not isinstance(v0, str):
            pairs = [(_norm_token(v), k) for k, v in obj.items()]
    elif isinstance(obj, (list, tuple)) and 16 <= len(obj) <= 18 and all(isinstance(x, str) for x in obj):
        pairs = list(enumerate(obj))
    if not pairs:
        return None
    if sum(name_to_fdi_or_none(v, "upper") >= 0 for _, v in pairs) < 0.8 * len(pairs):
        return None
    return ("map", tuple(pairs))


def candidate_specs(uniq_tokens: list, mapping: tuple | None = None, mapping_obj=None) -> list[tuple]:
    ints = [t for t in uniq_tokens if isinstance(t, int)]
    strs = [t for t in uniq_tokens if isinstance(t, str)]
    specs = []
    if mapping_obj is not None:
        ms = mapping_lookup_spec(mapping_obj)
        if ms:
            specs.append(ms)
    if strs and len(strs) >= len(ints):
        return specs + [("names", False), ("names", True)]
    tooth_like = [t for t in ints if t in _FDI_VALID]
    if len(tooth_like) >= 3:
        others = set(ints) - _FDI_VALID - {0, -1}
        if not others:
            specs += [("fdi", False), ("fdi", True)]
        elif len(others) == 1:  # a single non-FDI code is the gingiva (e.g. 99)
            g = others.pop()
            specs += [("fdi", False, g), ("fdi", True, g)]
    if mapping is not None:
        regions = {r for r in mapping if r >= 0}
        extras = {17: ("first", "last"), 16: ("none",), 18: ()}.get(len(mapping), ())
        if regions and len(set(ints) - regions) <= 2:
            for order in ORDER_NAMES:
                for extra in extras:
                    specs.append(("slots", order, extra))
    for order in ORDER_NAMES:
        for first, gum in GUM_PLACEMENTS:
            if set(ints) <= set(range(first, first + 16)) | {gum}:
                specs.append(("order", order, first, gum))
    return specs


# ------------------------------------------------------------------ geometric checks

def geometric_check(bary_c: np.ndarray, areas: np.ndarray, fdi_faces: np.ndarray, jaw: str,
                    strict_midline: bool = False) -> dict:
    """Plausibility of a labelling in the canonical frame.

    strict_midline: central incisors must be on their own side too (0.5 mm tolerance). Used to
    pick the label encoding, because an encoding shifted by one position only moves a central
    incisor across the midline; acceptance of single scans uses the lenient check."""
    cls = fdi_to_class(fdi_faces, jaw)
    total = areas.sum()
    valid = float(areas[cls >= 0].sum() / total)
    gum = float(areas[cls == 0].sum() / total)
    tooth_area = np.bincount(np.where(cls > 0, cls, 0), weights=areas, minlength=NUM_CLASSES)
    teeth = [c for c in range(1, NUM_CLASSES) if tooth_area[c] > 2.0]
    wrong_side = []
    for c in teeth:
        m = cls == c
        x = float((bary_c[m, 0] * areas[m]).sum() / areas[m].sum())
        central = c in (1, 9)
        if central and not strict_midline:
            continue
        tol = 0.5 if central else 0.0
        if (c <= 8 and x < -tol) or (c >= 9 and x > tol):
            wrong_side.append(c)
    keep = np.isin(cls, teeth)
    issues = check_numbering(bary_c[keep], cls[keep], areas[keep]) if len(teeth) >= 2 else ["fewer than 2 teeth"]
    issues = [s for s in issues if not s.endswith("wrong side of the midline")]
    reasons = []
    if valid < 0.9:
        reasons.append(f"{100 * (1 - valid):.0f}% of the area has unknown labels")
    if not 0.15 <= gum <= 0.95:
        reasons.append(f"gingiva covers {100 * gum:.0f}% of the area")
    if len(teeth) < 4:
        reasons.append(f"only {len(teeth)} teeth")
    if wrong_side:
        codes = class_to_fdi(np.array(wrong_side), jaw).tolist()
        reasons.append("on the wrong side of the midline: " + " ".join(map(str, codes)))
    reasons += issues
    return {"ok": not reasons, "valid_frac": valid, "gum_frac": gum, "n_teeth": len(teeth),
            "teeth_fdi": [int(x) for x in class_to_fdi(np.array(teeth, dtype=int), jaw)] if teeth else [],
            "reasons": reasons}


def _units_to_mm(V: np.ndarray):
    diag = float(np.linalg.norm(V.max(0) - V.min(0)))
    if diag < 1.0:
        return V * 1000.0, "metres -> mm (x1000)"
    return V, ""


def _load_scan(src_path, e: dict, variants=None):
    """Mesh + canonical geometry + per-face tokens of the requested label variants."""
    src = Source(src_path) if not isinstance(src_path, Source) else src_path
    ext = e["model"].rsplit(".", 1)[-1]
    mesh = load_mesh_bytes(src.read(e["model"]), ext)
    V, units = _units_to_mm(mesh.vertices)
    F = mesh.faces
    tokens, errors = {}, []
    for member, variant in e["label_files"]:
        if variants is not None and variant not in variants:
            continue
        try:
            tokens[variant] = (face_tokens(safe_pickle.loads(src.read(member)), len(F)), member)
        except Exception as exc:  # noqa: BLE001 - report and try the other variants
            errors.append(f"{member.split('/')[-1]}: {type(exc).__name__}: {exc}")
    if not tokens:
        raise FormatError("; ".join(errors) or "no REGIONS_FACES file for this model")
    mapping_obj, mapping = None, None
    if e.get("mapping"):
        try:
            mapping_obj = safe_pickle.loads(src.read(e["mapping"]))
            mapping = as_mapping(mapping_obj)
        except Exception:  # noqa: BLE001
            mapping_obj = None
    if mapping is None and e.get("meta_mapping"):
        mapping = tuple(e["meta_mapping"])
    Vc, Fc, _, _ = clean_mesh(V, F)
    frame = estimate_frame(Vc, Fc)
    bary_c = frame.apply(barycenters(V, F))
    return {"V": V, "F": F, "tokens": tokens, "errors": errors, "mapping": mapping,
            "mapping_obj": mapping_obj, "frame": frame, "bary_c": bary_c, "areas": face_areas(V, F),
            "units": units}


def _decode_all(spec, uniq, codes, jaw, mapping) -> np.ndarray:
    lut = np.array([decode(spec, t, jaw, mapping) for t in uniq], dtype=np.int64)
    return lut[codes]


def label_groups(labelings: list[np.ndarray], areas: np.ndarray) -> list[int]:
    """Group near-identical labelings of one scan: the same tooth on >= 99% of the area both call
    tooth, and the same tooth / gingiva / unknown category on >= 95% of the surface (label variants
    may differ a little at the boundaries). Returns a group id per labeling; ids are only
    comparable within the scan."""
    total = float(areas.sum()) or 1.0
    reps, out = [], []
    for lab in labelings:
        cat = np.sign(lab)
        gid = -1
        for g, (rlab, rcat) in enumerate(reps):
            if np.array_equal(lab, rlab):
                gid = g
                break
            both = (lab > 0) & (rlab > 0)
            w = float(areas[both].sum())
            ident = float(areas[both & (lab == rlab)].sum()) / w if w > 0 else 1.0
            if ident >= 0.99 and float(areas[cat == rcat].sum()) / total >= 0.95:
                gid = g
                break
        if gid < 0:
            reps.append((lab, cat))
            gid = len(reps) - 1
        out.append(gid)
    return out


def _calibrate_one(args):
    src_path, e = args
    try:
        s = _load_scan(src_path, e)
        results, token_info, labelings = [], {}, []
        for variant, (tokens, member) in s["tokens"].items():
            uniq, codes = factorize(tokens)
            counts = np.bincount(codes, minlength=len(uniq))
            token_info[variant] = {str(t): int(c) for t, c in sorted(zip(uniq, counts), key=lambda x: -x[1])}
            for spec in candidate_specs(uniq, s["mapping"], s["mapping_obj"]):
                fdi = _decode_all(spec, uniq, codes, e["jaw"], s["mapping"])
                chk = geometric_check(s["bary_c"], s["areas"], fdi, e["jaw"], strict_midline=True)
                results.append({"key": (variant, spec), "ok": chk["ok"], "why": chk["reasons"][:2]})
                labelings.append(fdi.astype(np.int16))
        for r, g in zip(results, label_groups(labelings, s["areas"])):
            r["sig"] = g
        return {"name": e["name"], "jaw": e["jaw"], "results": results, "n_faces": len(s["F"]),
                "tokens": token_info, "mapping": s["mapping"], "errors": s["errors"], "error": ""}
    except Exception as exc:  # noqa: BLE001
        return {"name": e["name"], "jaw": e["jaw"], "results": [], "error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc(limit=4)}


def _convert_one(args):
    src_path, e, key, out_dir = args
    variant, spec = key
    t0 = time.time()
    row = {"name": e["name"], "case": e["case"], "jaw": e["jaw"]}
    try:
        s = _load_scan(src_path, e, variants={variant})
        tokens, member = s["tokens"][variant]
        uniq, codes = factorize(tokens)
        fdi_faces = _decode_all(spec, uniq, codes, e["jaw"], s["mapping"])
        chk = geometric_check(s["bary_c"], s["areas"], fdi_faces, e["jaw"], strict_midline=False)
        strict = geometric_check(s["bary_c"], s["areas"], fdi_faces, e["jaw"], strict_midline=True)
        q = s["frame"].quality
        row.update({"n_faces": len(s["F"]), "n_teeth": chk["n_teeth"], "teeth": " ".join(map(str, chk["teeth_fdi"])),
                    "gum_frac": round(chk["gum_frac"], 3), "unknown_frac": round(1 - chk["valid_frac"], 4),
                    "arch_width_mm": round(q["arch_width"], 1), "symmetry_mm": round(q["symmetry_mm"], 2),
                    "occlusal_method": q.get("occlusal_method", ""), "normal_ratio": q.get("normal_ratio", ""),
                    "roughness_occlusal": q.get("roughness_occlusal", ""),
                    "roughness_opposite": q.get("roughness_opposite", ""),
                    "occlusal_uncertain": bool(q.get("occlusal_uncertain", False)),
                    "units": s["units"], "label_file": member.split("/")[-1], "ok": chk["ok"],
                    "strict_ok": strict["ok"], "reasons": "; ".join(chk["reasons"])})
        if chk["ok"]:
            V, F = s["V"], s["F"]
            cls_f = fdi_to_class(fdi_faces, e["jaw"])
            cls_v = face_to_vertex_labels(len(V), F, cls_f, NUM_CLASSES)
            fdi_v = class_to_fdi(np.where(cls_v < 0, 0, cls_v), e["jaw"])
            d = Path(out_dir) / e["name"]
            save_ply(d / f"{e['name']}.ply", V, F)
            write_labels_json(d / f"{e['name']}.json", fdi_v, e["jaw"], e["case"],
                              instances_from_labels(fdi_v), face_labels=fdi_faces)
    except Exception as exc:  # noqa: BLE001
        row.update({"ok": False, "reasons": f"{type(exc).__name__}: {exc}"})
    row["seconds"] = round(time.time() - t0, 1)
    return row


# ------------------------------------------------------------------ split

_SECTION = {"train": "train", "training": "train", "trn": "train", "test": "test", "testing": "test",
            "eval": "test", "evaluation": "test", "val": "val", "valid": "val", "validation": "val"}


def parse_split(text: str, cases) -> dict | None:
    case_set = set(cases)
    by_digits = {c.lstrip("0"): c for c in cases}
    current, assign = None, {}
    for line in text.splitlines():
        toks = re.findall(r"[A-Za-z0-9]+", line)
        section = next((_SECTION[t.lower()] for t in toks if t.lower() in _SECTION), None)
        ids = []
        for t in toks:
            if t in case_set:
                ids.append(t)
            elif t.isdigit() and t.lstrip("0") in by_digits:
                ids.append(by_digits[t.lstrip("0")])
        if section and not ids:
            current = section
            continue
        for c in ids:
            assign[c] = section or current
    if not assign or None in assign.values():
        return None
    if not {"train", "test"} <= set(assign.values()):
        return None
    return assign


def make_split(cases_by_name: dict, split_txt: str | None, val_frac: float = 0.1,
               test_frac: float = 0.2, seed: int = 42):
    cases = sorted(set(cases_by_name.values()))
    assign = parse_split(split_txt, cases) if split_txt else None
    source = "split.txt"
    rng = np.random.default_rng(seed)
    if assign is None:
        source = "random (split.txt not usable)"
        order = list(cases)
        rng.shuffle(order)
        n_test = int(round(test_frac * len(order)))
        assign = {c: ("test" if i < n_test else "train") for i, c in enumerate(order)}
    unlisted = [c for c in cases if c not in assign]
    for c in unlisted:
        assign[c] = "train"
    if "val" not in assign.values():
        train_cases = sorted(c for c, s in assign.items() if s == "train")
        rng.shuffle(train_cases)
        for c in train_cases[: max(1, int(round(val_frac * len(train_cases))))]:
            assign[c] = "val"
    split = {"train": [], "val": [], "test": []}
    for name, case in sorted(cases_by_name.items()):
        split[assign[case]].append(name)
    return split, {"source": source, "unlisted_cases": len(unlisted)}


# ------------------------------------------------------------------ calibration

def _equivalent(a: dict, b: dict) -> bool:
    common = set(a) & set(b)
    return bool(common) and all(a[s] == b[s] for s in common)


def choose_decoding(calib: list[dict], prefer=None):
    """Best (variant, decoder) by scans passing the strict checks; candidates that give the
    same labels on every common scan count as one; ties go to ``prefer``, then to the main label
    file. Returns (key, passes, best non-equivalent passes, table)."""
    stats = {}
    for c in calib:
        for r in c["results"]:
            st = stats.setdefault(r["key"], {"pass": 0, "n": 0, "sig": {}})
            st["pass"] += int(r["ok"])
            st["n"] += 1
            st["sig"][c["name"]] = r["sig"]
    pref = {v: i for i, v in enumerate(VARIANTS)}
    ranked = sorted(stats.items(),
                    key=lambda kv: (-kv[1]["pass"], kv[0] != prefer, pref.get(kv[0][0], 9), -kv[1]["n"]))
    if not ranked:
        return None, 0, 0, []
    best_key, best = ranked[0]
    second = max((st["pass"] for k, st in ranked[1:] if not _equivalent(st["sig"], best["sig"])), default=0)
    table = [(k, st["pass"], st["n"], _equivalent(st["sig"], best["sig"])) for k, st in ranked]
    return best_key, best["pass"], second, table


MIN_JAW_CALIB = 4  # sample scans needed to calibrate a jaw on its own


def reliable(best_pass: int, second: int, n: int) -> bool:
    return n > 0 and best_pass >= max(2, 0.4 * n) and best_pass - second >= 0.25 * n


def decide_keys(calib: list[dict], jaws) -> tuple[dict, list[str], dict]:
    """Decoding per jaw. The slot order may be mirrored between the jaws (left/right read from each
    jaw's own occlusal view), so a jaw with enough sample scans is calibrated on its own; one with
    fewer uses the overall choice. A jaw whose decoding is not clear maps to None."""
    ok = [c for c in calib if not c["error"]]
    gkey, gpass, gsecond, _ = choose_decoding(ok)
    g_ok = gkey is not None and reliable(gpass, gsecond, len(ok))
    keys, lines, stats = {}, [], {}
    for jaw in jaws:
        cj = [c for c in ok if c.get("jaw") == jaw]
        keys[jaw] = None
        if len(cj) >= MIN_JAW_CALIB:
            jkey, jpass, jsecond, jtable = choose_decoding(cj, prefer=gkey)
            lines += ["", f"{jaw} jaw only ({len(cj)} sample scans):"]
            lines += [f"  {p}/{n} {'=' if eq else ' '} {key_name(k)}" for k, p, n, eq in jtable[:8]]
            if jkey is not None and reliable(jpass, jsecond, len(cj)):
                keys[jaw] = jkey
                stats[jaw] = f"{jpass}/{len(cj)} sample scans, best different {jsecond}"
        elif g_ok:
            keys[jaw] = gkey
            stats[jaw] = f"overall choice {gpass}/{len(ok)}, best different {gsecond}"
            lines += ["", f"{jaw} jaw: only {len(cj)} sample scans, the overall choice is used"]
    return keys, lines, stats


def _spread(pool: list, k: int) -> list:
    """k items spread evenly over the pool (the sample should not come from one end of the list)."""
    if len(pool) <= k:
        return list(pool)
    idx = np.unique(np.linspace(0, len(pool) - 1, k).round().astype(int))
    return [pool[i] for i in idx]


# ------------------------------------------------------------------ main entry

def import_poseidon3d(src_path, out_dir, report_dir, workers: int = 4, calib_scans: int = 24,
                      limit: int | None = None, render: bool = True) -> dict:
    src_path = str(src_path)
    out_dir, report_dir = Path(out_dir), Path(report_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    src = Source(src_path)
    entries = discover(src)[: limit or None]
    rep = [f"Poseidon3D import - {time.strftime('%Y-%m-%d %H:%M')}", f"source: {src_path}",
           f"case folders: {len(src.cases)}; scans: {len(entries)} "
           f"(maxilla {sum(e.jaw == 'upper' for e in entries)}, mandible {sum(e.jaw == 'lower' for e in entries)}); "
           f"scans without a REGIONS_FACES file: {sum(not e.label_files for e in entries)}; "
           f"slot tables: MAPPING files {sum(bool(e.mapping) for e in entries)}, "
           f"metadata.json {sum(e.meta_mapping is not None for e in entries)}"]
    split_txt = src.read(src.top["split.txt"]).decode("utf-8", "replace") if "split.txt" in src.top else None
    if split_txt:
        rep += ["", "split.txt (first 12 lines, cut at 300 characters):"]
        rep += ["  " + ln[:300] for ln in split_txt.splitlines()[:12]]
    if "metadata.json" in src.top:
        try:
            meta = json.loads(src.read(src.top["metadata.json"]))
            rep += ["", "metadata.json: " + describe(meta).replace("\n", "\n  ")[:1500]]
        except Exception as exc:  # noqa: BLE001
            rep += ["", f"metadata.json unreadable: {exc}"]
    for e in entries[:3]:
        rep += ["", f"--- {e.name}: files in {e.case}/"] + [f"  {f}" for f in sorted(src.cases[e.case])]
        for member, variant in e.label_files:
            try:
                rep.append(f"  [{variant}] {member.split('/')[-1]} -> "
                           + describe(safe_pickle.loads(src.read(member))).replace("\n", "\n    "))
            except Exception as exc:  # noqa: BLE001
                rep.append(f"  [{variant}] {member.split('/')[-1]} -> unreadable: {type(exc).__name__}: {exc}")
        if e.mapping:
            try:
                rep.append(f"  [mapping] {e.mapping.split('/')[-1]} -> "
                           + describe(safe_pickle.loads(src.read(e.mapping))))
            except Exception as exc:  # noqa: BLE001
                rep.append(f"  [mapping] unreadable: {type(exc).__name__}: {exc}")
        rep.append(f"  [metadata.json slot table] {e.meta_mapping}")
    (report_dir / "format_report.txt").write_text("\n".join(rep) + "\n")
    labeled = [e for e in entries if e.label_files]
    if not labeled:
        raise FormatError(f"no labeled scans found in {src_path}; see {report_dir / 'format_report.txt'}")

    # ---- calibration on a sample of both jaws, spread over the dataset
    ups = [e for e in labeled if e.jaw == "upper"]
    lows = [e for e in labeled if e.jaw == "lower"]
    half = calib_scans // 2
    sample = _spread(ups, max(half, calib_scans - len(lows))) + _spread(lows, max(half, calib_scans - len(ups)))
    with ProcessPoolExecutor(max(1, workers)) as ex:
        calib = list(ex.map(_calibrate_one, [(src_path, asdict(e)) for e in sample]))
    errors = [c for c in calib if c["error"]]
    _, _, _, table = choose_decoding([c for c in calib if not c["error"]])
    lines = ["", "label decoding calibration (sample scans passing the strict geometric checks;",
             "'=' marks candidates that give the same labels as the best one):", "both jaws:"]
    lines += [f"  {p}/{n} {'=' if eq else ' '} {key_name(k)}" for k, p, n, eq in table[:24]]
    if len(table) > 24:
        lines.append(f"  ... {len(table) - 24} more candidates")
    jaws = [j for j in ("upper", "lower") if any(e.jaw == j for e in labeled)]
    keys, jaw_lines, jaw_stats = decide_keys(calib, jaws)
    lines += jaw_lines
    if errors:
        lines += ["", "errors:"] + [f"  {c['name']}: {c['error']}" for c in errors[:6]]
    shown = [c for c in calib if not c["error"] and c["jaw"] == "upper"][:2] + \
            [c for c in calib if not c["error"] and c["jaw"] == "lower"][:2]
    for c in shown:
        lines.append(f"  {c['name']}: {c['n_faces']} faces, slot table {c['mapping']}")
        for variant, toks in c["tokens"].items():
            lines.append(f"      {variant} tokens {dict(list(toks.items())[:20])}")
        top = sorted(c["results"], key=lambda r: (not r["ok"], key_name(r["key"])))[:6]
        for r in top:
            lines.append(f"      {key_name(r['key'])}: {'ok' if r['ok'] else 'FAIL ' + '; '.join(r['why'])}")
    with open(report_dir / "format_report.txt", "a") as fh:
        fh.write("\n".join(lines) + "\n")
    unclear = [j for j in jaws if keys.get(j) is None]
    if unclear:
        raise FormatError(f"could not determine the label encoding reliably ({', '.join(unclear)} jaw); "
                          f"see {report_dir / 'format_report.txt'}")
    with open(report_dir / "format_report.txt", "a") as fh:
        fh.write("\n" + "\n".join(f"CHOSEN for {j}: {key_name(keys[j])} ({jaw_stats[j]})" for j in jaws) + "\n")

    # ---- convert everything
    jobs = [(src_path, asdict(e), keys[e.jaw], str(out_dir)) for e in labeled]
    with ProcessPoolExecutor(max(1, workers)) as ex:
        results = list(ex.map(_convert_one, jobs, chunksize=1))
    cols = ["name", "case", "jaw", "ok", "strict_ok", "n_faces", "n_teeth", "teeth", "gum_frac", "unknown_frac",
            "arch_width_mm", "symmetry_mm", "occlusal_method", "normal_ratio", "roughness_occlusal",
            "roughness_opposite", "occlusal_uncertain", "units", "label_file", "seconds", "reasons"]
    with open(report_dir / "import_report.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)
    accepted = [r for r in results if r.get("ok")]
    excluded = [r for r in results if not r.get("ok")]
    with open(report_dir / "excluded.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "reasons"], extrasaction="ignore")
        w.writeheader()
        w.writerows(excluded)
    split, info = make_split({r["name"]: r["case"] for r in accepted}, split_txt)
    with open(report_dir / "split.json", "w") as fh:
        json.dump(split, fh, indent=1)
    same = len({keys[j] for j in jaws}) == 1
    strict, warnings = {}, []
    for j in jaws:
        acc_j = [r for r in accepted if r["jaw"] == j]
        n_strict = sum(bool(r.get("strict_ok")) for r in acc_j)
        strict[j] = f"{n_strict}/{len(acc_j)}"
        if acc_j and n_strict < 0.5 * len(acc_j):
            warnings.append(f"{j}: most accepted scans have a central incisor across the midline "
                            "- the slot order may be shifted by one position")
    summary = {"scans_found": len(entries), "labeled": len(labeled), "accepted": len(accepted),
               "excluded": len(excluded),
               "decoding": key_name(keys[jaws[0]]) if same else "; ".join(f"{j}: {key_name(keys[j])}" for j in jaws),
               "calibration": "; ".join(f"{j} {jaw_stats[j]}" for j in jaws),
               "strict_midline_check": strict, "warnings": warnings,
               "occlusal_method": dict(sorted(Counter(r.get("occlusal_method") or "error" for r in results).items())),
               "occlusal_uncertain": sum(bool(r.get("occlusal_uncertain")) for r in results),
               "split": {k: len(v) for k, v in split.items()},
               "split_source": info["source"], "unlisted_cases": info["unlisted_cases"]}
    with open(report_dir / "import_summary.json", "w") as fh:
        json.dump(summary, fh, indent=1)
    if warnings:
        with open(report_dir / "format_report.txt", "a") as fh:
            fh.write("\n" + "\n".join(f"WARNING {w}" for w in warnings) + "\n")
    if render:
        _render_examples(src_path, labeled, accepted, excluded, keys, report_dir)
    return summary


def _render_examples(src_path, labeled, accepted, excluded, keys, report_dir, n: int = 6):
    from .render import render_panels

    by_name = {e.name: e for e in labeled}
    ok_up = [r["name"] for r in accepted if r["jaw"] == "upper"]
    ok_low = [r["name"] for r in accepted if r["jaw"] == "lower"]
    ok_names = ok_up[: n // 2] + ok_low[: n - min(n // 2, len(ok_up))]
    picks = [(name, "ok") for name in ok_names] + [(r["name"], "excluded") for r in excluded[:n]]
    for name, tag in picks:
        e = by_name[name]
        variant, spec = keys[e.jaw]
        try:
            s = _load_scan(src_path, asdict(e), variants={variant})
            uniq, codes = factorize(s["tokens"][variant][0])
            fdi_f = _decode_all(spec, uniq, codes, e.jaw, s["mapping"])
            render_panels(Path(report_dir) / "renders" / f"{tag}_{name}.png",
                          [(s["frame"].apply(s["V"]), s["F"], fdi_to_class(fdi_f, e.jaw), f"{name} ({tag})", fdi_f)],
                          size=5.5, side_view=True)
        except Exception:  # noqa: BLE001 - renders are a convenience
            continue
