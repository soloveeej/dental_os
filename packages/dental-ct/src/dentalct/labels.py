"""Label schema shared by training data, the model, meshes and reports.

Label maps on disk (predictions, corrected annotations, everything a clinician sees) are
**FDI-coded**: the voxel value of a tooth is its FDI number, and the ten non-tooth structures keep
the ToothFairy2 numbering 1..10.  nnU-Net needs consecutive class indices, so the files given to
nnU-Net use ``index = position in the schema`` instead; ``to_index`` / ``to_fdi`` convert.

Schema v1 = the 42 ToothFairy2 classes.  Schema v2-tf3 = the 77 ToothFairy3 classes (v1 + the pulp of
every tooth, the mandibular incisive canals and the lingual canal); the product model is trained on
it.  ``to_v1`` folds a v2 map back onto v1 (pulp into its tooth, small canals into the jaw) - the
geometry of the analysis, fusion and tooth meshes works on that view.

Patient coordinates follow DICOM/ITK **LPS**: +x = patient left, +y = posterior, +z = superior.
FDI quadrants: 1 upper right, 2 upper left, 3 lower left, 4 lower right (5-8 deciduous, same order).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

# ----------------------------------------------------------------------------------------------
# FDI helpers
# ----------------------------------------------------------------------------------------------

PERMANENT_FDI: tuple[int, ...] = tuple(q * 10 + t for q in (1, 2, 3, 4) for t in range(1, 9))
DECIDUOUS_FDI: tuple[int, ...] = tuple(q * 10 + t for q in (5, 6, 7, 8) for t in range(1, 6))

TOOTH_TYPE_UK = {1: "центральний різець", 2: "бічний різець", 3: "ікло", 4: "перший премоляр",
                 5: "другий премоляр", 6: "перший моляр", 7: "другий моляр", 8: "третій моляр"}
TOOTH_TYPE_EN = {1: "central incisor", 2: "lateral incisor", 3: "canine", 4: "first premolar",
                 5: "second premolar", 6: "first molar", 7: "second molar", 8: "third molar"}


def is_tooth(v: int) -> bool:
    return int(v) in PERMANENT_FDI or int(v) in DECIDUOUS_FDI


def quadrant(fdi: int) -> int:
    return int(fdi) // 10


def position(fdi: int) -> int:
    """1 = central incisor ... 8 = third molar."""
    return int(fdi) % 10


def jaw_of(fdi: int) -> str:
    return "upper" if quadrant(fdi) in (1, 2, 5, 6) else "lower"


def side_of(fdi: int) -> str:
    """Patient side: quadrants 1/4 (5/8) are the patient's right."""
    return "right" if quadrant(fdi) in (1, 4, 5, 8) else "left"


def tooth_group(fdi: int) -> str:
    p = position(fdi)
    return "incisor" if p <= 2 else "canine" if p == 3 else "premolar" if p <= 5 else "molar"


def mirror_fdi(fdi: int) -> int:
    """Same tooth on the other side (11 <-> 21, 36 <-> 46)."""
    q = quadrant(fdi)
    swap = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5, 7: 8, 8: 7}
    return swap[q] * 10 + position(fdi)


def arch_order(jaw: str) -> list[int]:
    """Permanent teeth of one jaw from the patient's right distal end to the left distal end."""
    if jaw == "upper":
        return [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28]
    return [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38]


def mesial_neighbor(fdi: int) -> int | None:
    """Neighbour towards the midline; the central incisor's is the contralateral central incisor."""
    p, q = position(fdi), quadrant(fdi)
    if p == 1:
        return mirror_fdi(fdi)
    return q * 10 + p - 1


def distal_neighbor(fdi: int) -> int | None:
    p, q = position(fdi), quadrant(fdi)
    return None if p >= 8 else q * 10 + p + 1


def fdi_name(fdi: int, lang: str = "uk") -> str:
    jaw, side, p = jaw_of(fdi), side_of(fdi), position(fdi)
    if lang == "uk":
        j = "верхній" if jaw == "upper" else "нижній"
        s = "правий" if side == "right" else "лівий"
        return f"{fdi} — {TOOTH_TYPE_UK[p]}, {j} {s}"
    return f"{fdi} {jaw} {side} {TOOTH_TYPE_EN[p]}"


# ----------------------------------------------------------------------------------------------
# Non-tooth structures (ToothFairy2 numbering)
# ----------------------------------------------------------------------------------------------

MANDIBLE, MAXILLA = 1, 2
CANAL_LEFT, CANAL_RIGHT = 3, 4
SINUS_LEFT, SINUS_RIGHT = 5, 6
PHARYNX, BRIDGE, CROWN, IMPLANT = 7, 8, 9, 10
CANALS = (CANAL_LEFT, CANAL_RIGHT)
SINUSES = (SINUS_LEFT, SINUS_RIGHT)
JAWBONES = (MANDIBLE, MAXILLA)
RESTORATIONS = (BRIDGE, CROWN, IMPLANT)

# Values outside the training schema, used only by the DentalSegmentator baseline
UPPER_TEETH_UNNUMBERED, LOWER_TEETH_UNNUMBERED = 90, 91
CANAL_UNSIDED = 92
UNNUMBERED_TEETH = (UPPER_TEETH_UNNUMBERED, LOWER_TEETH_UNNUMBERED)

# Schema v2 extras (ToothFairy3 classes and future clinic annotations).  Pulp of tooth FDI is stored
# as 100 + FDI (111..148, 151..185 for deciduous teeth).
NASOPALATINE_CANAL, MENTAL_FORAMEN = 101, 102
INCISIVE_CANAL_LEFT, INCISIVE_CANAL_RIGHT, LINGUAL_CANAL = 103, 104, 105
PULP_OFFSET = 100

STRUCTURES: dict[int, tuple[str, str]] = {
    MANDIBLE: ("mandible", "Нижня щелепа"),
    MAXILLA: ("maxilla", "Верхня щелепа"),
    CANAL_LEFT: ("canal_left", "Лівий канал нижньощелепного нерва"),
    CANAL_RIGHT: ("canal_right", "Правий канал нижньощелепного нерва"),
    SINUS_LEFT: ("sinus_left", "Ліва верхньощелепна пазуха"),
    SINUS_RIGHT: ("sinus_right", "Права верхньощелепна пазуха"),
    PHARYNX: ("pharynx", "Глотка"),
    BRIDGE: ("bridge", "Міст"),
    CROWN: ("crown", "Коронка (реставрація)"),
    IMPLANT: ("implant", "Імплант"),
    UPPER_TEETH_UNNUMBERED: ("upper_teeth", "Верхні зуби без нумерації"),
    LOWER_TEETH_UNNUMBERED: ("lower_teeth", "Нижні зуби без нумерації"),
    CANAL_UNSIDED: ("canal", "Канал нижньощелепного нерва (сторона не визначена)"),
    NASOPALATINE_CANAL: ("nasopalatine_canal", "Різцевий (носо-піднебінний) канал"),
    MENTAL_FORAMEN: ("mental_foramen", "Ментальний отвір"),
    INCISIVE_CANAL_LEFT: ("incisive_canal_left", "Лівий різцевий канал нижньої щелепи"),
    INCISIVE_CANAL_RIGHT: ("incisive_canal_right", "Правий різцевий канал нижньої щелепи"),
    LINGUAL_CANAL: ("lingual_canal", "Язиковий канал"),
}


def is_pulp(v: int) -> bool:
    v = int(v)
    return v > PULP_OFFSET and is_tooth(v - PULP_OFFSET)


def label_name(v: int) -> str:
    """Short machine name used in file names: ``mandible``, ``tooth_36``."""
    v = int(v)
    if v in STRUCTURES:
        return STRUCTURES[v][0]
    if is_tooth(v):
        return f"tooth_{v}"
    if is_pulp(v):
        return f"pulp_{v - PULP_OFFSET}"
    return f"label_{v}"


def label_title(v: int) -> str:
    v = int(v)
    if v in STRUCTURES:
        return STRUCTURES[v][1]
    if is_tooth(v):
        return fdi_name(v)
    if is_pulp(v):
        return f"Пульпа {v - PULP_OFFSET}"
    return f"мітка {v}"


# ----------------------------------------------------------------------------------------------
# Schemas
# ----------------------------------------------------------------------------------------------

IGNORE_NAME = "ignore"


@dataclass(frozen=True)
class LabelSchema:
    """Ordered FDI-coded values; nnU-Net index of ``values[i]`` is ``i + 1`` (0 = background)."""

    name: str
    values: tuple[int, ...]
    _lut_to_index: np.ndarray = field(init=False, repr=False, compare=False)
    _lut_to_fdi: np.ndarray = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if len(set(self.values)) != len(self.values):
            raise ValueError("duplicate values in schema")
        to_index = np.zeros(256, dtype=np.uint8)
        to_fdi = np.zeros(256, dtype=np.uint8)
        for i, v in enumerate(self.values, start=1):
            to_index[v] = i
            to_fdi[i] = v
        object.__setattr__(self, "_lut_to_index", to_index)
        object.__setattr__(self, "_lut_to_fdi", to_fdi)

    @property
    def n_classes(self) -> int:
        """Foreground classes (without background and without the ignore label)."""
        return len(self.values)

    @property
    def ignore_index(self) -> int:
        return len(self.values) + 1

    def to_index(self, fdi_coded: np.ndarray, ignore_value: int | None = None) -> np.ndarray:
        """FDI-coded map -> consecutive indices.  Values not in the schema become background,
        or the ignore index when they equal ``ignore_value``."""
        a = np.asarray(fdi_coded)
        if a.size and (a.min() < 0 or a.max() > 255):
            raise ValueError("label values must be within 0..255")
        out = self._lut_to_index[a.astype(np.int64)]
        if ignore_value is not None:
            out = np.where(a == ignore_value, np.uint8(self.ignore_index), out)
        return out.astype(np.uint8)

    def to_fdi(self, index_map: np.ndarray) -> np.ndarray:
        a = np.asarray(index_map).astype(np.int64)
        a = np.where(a > len(self.values), 0, a)   # ignore index -> background
        return self._lut_to_fdi[a].astype(np.uint8)

    def unknown_values(self, fdi_coded: np.ndarray) -> list[int]:
        present = np.unique(np.asarray(fdi_coded))
        return [int(v) for v in present if v != 0 and v not in self.values]

    def nnunet_labels(self, with_ignore: bool = False) -> dict[str, int]:
        d = {"background": 0}
        for i, v in enumerate(self.values, start=1):
            d[label_name(v)] = i
        if with_ignore:
            d[IGNORE_NAME] = self.ignore_index
        return d


SCHEMA_V1 = LabelSchema("dentalct-v1", tuple(range(1, 11)) + PERMANENT_FDI)

# The 77 ToothFairy3 classes in our coding: v1 + mandibular incisive canals, lingual canal and the
# pulp of every permanent tooth.
SCHEMA_V2_TF3 = LabelSchema(
    "dentalct-v2-tf3",
    tuple(range(1, 11)) + PERMANENT_FDI + (INCISIVE_CANAL_LEFT, INCISIVE_CANAL_RIGHT, LINGUAL_CANAL)
    + tuple(PULP_OFFSET + f for f in PERMANENT_FDI))

SCHEMAS = {"v1": SCHEMA_V1, "v2-tf3": SCHEMA_V2_TF3}


def _v1_lut() -> np.ndarray:
    lut = np.arange(256, dtype=np.uint8)
    for f in PERMANENT_FDI + DECIDUOUS_FDI:
        if PULP_OFFSET + f < 256:
            lut[PULP_OFFSET + f] = f
    for v in (INCISIVE_CANAL_LEFT, INCISIVE_CANAL_RIGHT, LINGUAL_CANAL, MENTAL_FORAMEN):
        lut[v] = MANDIBLE
    lut[NASOPALATINE_CANAL] = MAXILLA
    return lut


V1_LUT = _v1_lut()


def to_v1(label_map: np.ndarray) -> np.ndarray:
    """A v2 map seen as v1 (exactly how ToothFairy2 labels these voxels): pulp becomes part of its
    tooth, mandibular incisive / lingual canals and the mental foramen the mandible, the
    nasopalatine canal the maxilla.  A v1 map comes back unchanged."""
    return V1_LUT[np.asarray(label_map).astype(np.int64)]


def has_v2_classes(label_map: np.ndarray) -> bool:
    a = np.asarray(label_map)
    return bool(a.size) and bool((V1_LUT[a.astype(np.int64)] != a).any())


def _unnumbered_lut() -> np.ndarray:
    lut = np.arange(256, dtype=np.uint8)
    for f in PERMANENT_FDI + DECIDUOUS_FDI:
        to = UPPER_TEETH_UNNUMBERED if jaw_of(f) == "upper" else LOWER_TEETH_UNNUMBERED
        lut[f] = to
        if PULP_OFFSET + f < 256:
            lut[PULP_OFFSET + f] = to
    return lut


UNNUMBERED_LUT = _unnumbered_lut()


def to_unnumbered(label_map: np.ndarray) -> np.ndarray:
    """Mask variant ``unnumbered`` (rule 3.6, R-QA-08): every tooth - permanent or primary - and its pulp become
    "upper teeth" (90) or "lower teeth" (91); the other classes stay."""
    return UNNUMBERED_LUT[np.asarray(label_map).astype(np.int64)]


# classes that carry a side, and what the ``unnumbered_unsided`` variant makes of them (R-QA-04): the canals one
# class "side not determined", the sinuses not exported, the mandibular incisive canals part of the mandible (as v1)
SIDED_CLASSES = {CANAL_LEFT: CANAL_UNSIDED, CANAL_RIGHT: CANAL_UNSIDED, SINUS_LEFT: 0, SINUS_RIGHT: 0,
                 INCISIVE_CANAL_LEFT: MANDIBLE, INCISIVE_CANAL_RIGHT: MANDIBLE}


def _unsided_lut() -> np.ndarray:
    lut = UNNUMBERED_LUT.copy()
    for v, to in SIDED_CLASSES.items():
        lut[v] = to
    return lut


UNSIDED_LUT = _unsided_lut()


def to_unnumbered_unsided(label_map: np.ndarray) -> np.ndarray:
    """Mask variant ``unnumbered_unsided`` (unconfirmed orientation, R-QA-04): teeth without numbers, the canals
    without side (92), no sinuses, the incisive canals in the mandible."""
    return UNSIDED_LUT[np.asarray(label_map).astype(np.int64)]


def sided_values(values) -> list[int]:
    """The values among ``values`` that carry a side (besides teeth, whose quadrant is a side)."""
    return [int(v) for v in values if int(v) in SIDED_CLASSES]


def numbered_values(values) -> list[int]:
    """The values among ``values`` that carry a tooth number (a tooth or its pulp)."""
    return [int(v) for v in values if is_tooth(int(v)) or is_pulp(int(v))]


def renumber_teeth(label_map: np.ndarray, mapping: dict[int, int]) -> np.ndarray:
    """Apply {old FDI: new FDI} to the teeth and, consistently, to their pulp."""
    lut = np.arange(256, dtype=np.uint8)
    for old, new in mapping.items():
        lut[int(old)] = int(new)
        if PULP_OFFSET + int(old) < 256 and PULP_OFFSET + int(new) < 256:
            lut[PULP_OFFSET + int(old)] = PULP_OFFSET + int(new)
    return lut[np.asarray(label_map).astype(np.int64)]


def get_schema(name: str = "v1") -> LabelSchema:
    try:
        return SCHEMAS[name]
    except KeyError:
        raise ValueError(f"unknown label schema {name!r}; available: {sorted(SCHEMAS)}") from None


# ----------------------------------------------------------------------------------------------
# Parsing label names of external datasets
# ----------------------------------------------------------------------------------------------

_POS_WORDS = [
    (r"central\s+incisor", 1), (r"lateral\s+incisor", 2), (r"canine|cuspid", 3),
    (r"first\s+premolar|1st\s+premolar", 4), (r"second\s+premolar|2nd\s+premolar", 5),
    (r"first\s+molar|1st\s+molar", 6), (r"second\s+molar|2nd\s+molar", 7),
    (r"third\s+molar|3rd\s+molar|wisdom", 8),
]


_PLACEHOLDER = re.compile(r"^(na|n/a|none|unused|empty|reserved|not used|placeholder)[\s_\-]*\d*$")


def _tooth_from_words(n: str, raw: str) -> int | None:
    """FDI number from a name: a two-digit FDI code in it, or jaw + side + position words."""
    m = re.search(r"(?<!\d)([1-8][1-8])(?!\d)", n)
    if m and is_tooth(int(m.group(1))):
        return int(m.group(1))
    upper = bool(re.search(r"\bupper\b|\bmaxill", n))
    lower = bool(re.search(r"\blower\b|\bmandib", n))
    left, right = bool(re.search(r"\bleft\b", n)), bool(re.search(r"\bright\b", n))
    for pattern, pos in _POS_WORDS:
        if re.search(pattern, n):
            if upper == lower or left == right:
                raise ValueError(f"cannot tell jaw/side of tooth label {raw!r}")
            q = (1 if right else 2) if upper else (4 if right else 3)
            return q * 10 + pos
    return None


def parse_label_name(name: str, v2: bool = False) -> int | None:
    """Map a free-text class name of an external dataset to an FDI-coded value.

    Handles ToothFairy2/3-style names ("Upper Right Central Incisor", "Left Inferior Alveolar Canal",
    "Upper Right Central Incisor Pulp"), DentalSegmentator names ("Upper Teeth", "Mandibular canal"),
    names with the FDI number ("tooth_36", "FDI 36", "36") and our own short names.

    ``v2=False`` (schema v1, the ToothFairy2 classes): a pulp becomes part of its tooth, mandibular
    incisive and lingual canals become mandible and the nasopalatine canal maxilla - exactly how
    ToothFairy2 labels these voxels.  ``v2=True`` keeps them as separate classes.

    Returns ``None`` for placeholder names ("NA") and raises ``ValueError`` for names it does not
    understand, so that no class is ever dropped silently.
    """
    raw = name.strip()
    n = raw.lower().replace("_", " ").replace("-", " ")
    n = re.sub(r"\s+", " ", n)
    if n in ("background", "bg", "0"):
        return 0
    if _PLACEHOLDER.match(n) or n == "ignore":
        return None
    for v, (short, _) in STRUCTURES.items():
        if n == short.replace("_", " ") and (v2 or v < NASOPALATINE_CANAL):
            return v
    m = re.fullmatch(r"(?:tooth|fdi|t)?\s*(\d{2})", n)
    if m and is_tooth(int(m.group(1))):
        return int(m.group(1))
    left, right = bool(re.search(r"\bleft\b", n)), bool(re.search(r"\bright\b", n))
    upper = bool(re.search(r"\bupper\b|\bmaxill", n))
    lower = bool(re.search(r"\blower\b|\bmandib", n))

    if "pulp" in n or "root canal" in n:
        fdi = _tooth_from_words(n, raw)
        if fdi is None:
            raise ValueError(f"cannot tell which tooth the pulp label {raw!r} belongs to")
        return PULP_OFFSET + fdi if v2 else fdi
    if "lingual canal" in n or "lingual foramen" in n:
        return LINGUAL_CANAL if v2 else MANDIBLE
    if "incisive" in n or "nasopalatine" in n:
        if "nasopalatine" in n or (left == right and not lower):
            return NASOPALATINE_CANAL if v2 else MAXILLA
        if left != right:
            return (INCISIVE_CANAL_LEFT if left else INCISIVE_CANAL_RIGHT) if v2 else MANDIBLE
        raise ValueError(f"cannot tell the side of incisive canal label {raw!r}")
    if "foramen" in n:
        return MENTAL_FORAMEN if v2 else MANDIBLE
    if "implant" in n:
        return IMPLANT
    if "bridge" in n:
        return BRIDGE
    if "crown" in n and not any(re.search(p, n) for p, _ in _POS_WORDS):
        return CROWN
    if "pharynx" in n or "airway" in n:
        return PHARYNX
    if "sinus" in n:
        if left != right:
            return SINUS_LEFT if left else SINUS_RIGHT
        raise ValueError(f"cannot tell the side of sinus label {raw!r}")
    if "canal" in n or "alveolar nerve" in n or re.search(r"\biac\b|\bian\b", n):
        if left != right:
            return CANAL_LEFT if left else CANAL_RIGHT
        return CANAL_UNSIDED                     # DentalSegmentator: one class for both canals
    if "teeth" in n and not any(re.search(p, n) for p, _ in _POS_WORDS):
        if upper != lower:
            return UPPER_TEETH_UNNUMBERED if upper else LOWER_TEETH_UNNUMBERED
        raise ValueError(f"cannot tell the jaw of teeth label {raw!r}")
    if "skull" in n:                             # DentalSegmentator "Maxilla & Upper Skull"
        return MAXILLA
    if ("jaw" in n or "bone" in n or n in ("maxilla", "mandible")) and not any(
            re.search(p, n) for p, _ in _POS_WORDS):
        if upper != lower:
            return MAXILLA if upper else MANDIBLE
    fdi = _tooth_from_words(n, raw)
    if fdi is not None:
        return fdi
    raise ValueError(f"unknown label name {raw!r}")


def mapping_from_dataset_json(labels: dict, v2: bool = False) -> dict[int, int | None]:
    """``dataset.json`` "labels" (name -> value, or value -> name) -> {source value: FDI-coded}.

    A value maps to ``None`` when its class is a placeholder (it becomes background, or the
    ignore label if the caller asks for it).  Several source classes may map to the same target
    only when that is a deliberate merge (pulp into its tooth, small canals into the jaw).
    """
    pairs: list[tuple[str, int]] = []
    for k, v in labels.items():
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.lstrip("-").isdigit()):
            pairs.append((str(k), int(v)))
        elif isinstance(v, (list, tuple)):          # nnU-Net region labels are not supported here
            raise ValueError(f"region-based label {k!r} is not supported")
        else:
            pairs.append((str(v), int(k)))
    out: dict[int, int | None] = {}
    names: dict[int, str] = {}
    errors = []
    for name, value in pairs:
        if value in out and name.strip().lower() != "ignore":
            errors.append(f"value {value} appears twice in the label list")
            continue
        if name.strip().lower() == "ignore":
            out[value] = None
            continue
        try:
            out[value] = parse_label_name(name, v2=v2)
            names[value] = name
        except ValueError as e:
            errors.append(str(e))
    if errors:
        raise ValueError("; ".join(errors))
    # a target reached from several names is allowed only for deliberate merges
    by_target: dict[int, list[str]] = {}
    for value, t in out.items():
        if t:
            by_target.setdefault(t, []).append(names[value])
    bad = {}
    for t, src_names in by_target.items():
        if len(src_names) < 2:
            continue
        merged = [s for s in src_names if re.search(r"pulp|root canal|incisive|nasopalatine|lingual|foramen",
                                                    s, re.IGNORECASE)]
        if len(src_names) - len(merged) > 1:
            bad[t] = src_names
    if bad:
        raise ValueError(f"several source classes map to the same target: {bad}")
    return out


def remap(label_map: np.ndarray, mapping: dict[int, int | None], ignore_value: int = 255,
          unmapped: str = "background") -> np.ndarray:
    """Apply {source value: FDI-coded value or None}.  ``None`` and values missing from the mapping
    become background, or ``ignore_value`` when ``unmapped == "ignore"``."""
    lut = np.zeros(max(256, int(label_map.max()) + 1 if label_map.size else 256), dtype=np.uint8)
    fill = ignore_value if unmapped == "ignore" else 0
    lut[:] = fill
    lut[0] = 0
    for src, dst in mapping.items():
        if src < 0 or src >= len(lut):
            continue
        lut[src] = fill if dst is None else dst
    return lut[np.asarray(label_map).astype(np.int64)]


# Colours for viewers (3D Slicer colour table, previews).  Teeth get a hue by position.
def label_color(v: int) -> tuple[int, int, int]:
    fixed = {MANDIBLE: (241, 214, 145), MAXILLA: (230, 200, 130), CANAL_LEFT: (220, 40, 40),
             CANAL_RIGHT: (180, 20, 20), SINUS_LEFT: (110, 170, 230), SINUS_RIGHT: (80, 140, 210),
             PHARYNX: (150, 210, 240), BRIDGE: (200, 200, 60), CROWN: (230, 230, 80),
             IMPLANT: (150, 150, 160), UPPER_TEETH_UNNUMBERED: (250, 250, 240),
             LOWER_TEETH_UNNUMBERED: (240, 240, 230), NASOPALATINE_CANAL: (240, 120, 60),
             MENTAL_FORAMEN: (250, 90, 90), INCISIVE_CANAL_LEFT: (240, 80, 40),
             INCISIVE_CANAL_RIGHT: (200, 60, 30), LINGUAL_CANAL: (250, 150, 80)}
    if v in fixed:
        return fixed[v]
    if is_pulp(v):
        return (235, 70, 110) if jaw_of(v - PULP_OFFSET) == "upper" else (215, 50, 95)
    if is_tooth(v):
        import colorsys
        hue = ((position(v) - 1) / 8.0 + (0.05 if side_of(v) == "left" else 0.0)) % 1.0
        light = 0.62 if jaw_of(v) == "upper" else 0.5
        r, g, b = colorsys.hls_to_rgb(hue, light, 0.75)
        return int(r * 255), int(g * 255), int(b * 255)
    return (128, 128, 128)


def slicer_color_table(schema: LabelSchema = SCHEMA_V2_TF3, values=None) -> str:
    """3D Slicer colour table (.ctbl) for FDI-coded label maps (v2 covers v1 maps too)."""
    lines = ["# 3D Slicer colour table for dentalct FDI-coded label maps", "0 background 0 0 0 0"]
    vals = [int(v) for v in values if int(v)] if values is not None else list(schema.values)
    for v in sorted(set(vals) | {UPPER_TEETH_UNNUMBERED, LOWER_TEETH_UNNUMBERED}):
        r, g, b = label_color(v)
        lines.append(f"{v} {label_name(v)} {r} {g} {b} 255")
    return "\n".join(lines) + "\n"
