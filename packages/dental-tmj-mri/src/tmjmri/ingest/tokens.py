"""Tokenising free-text series descriptions (SeriesDescription, ProtocolName, SequenceName).

Descriptions differ between sites and vendors, so they are only one source of evidence;
the DICOM tags and the geometry come first wherever they exist. Vocabularies cover
English, German, French, Italian, Spanish, Ukrainian and Russian abbreviations seen in TMJ
protocols. Matching is on whole tokens (or explicit prefixes), never on substrings of
unrelated words. Extend the vocabularies when real data show new spellings.
"""

from __future__ import annotations

import re
from typing import Iterable

_SPLIT = re.compile(r"[^0-9a-zа-яіїєґё]+", re.IGNORECASE)


def tokenize(*texts: object) -> list[str]:
    tokens: list[str] = []
    for text in texts:
        if text is None:
            continue
        values = text if isinstance(text, (list, tuple)) else [text]
        for value in values:
            tokens.extend(t for t in _SPLIT.split(str(value).lower()) if t)
    return tokens


# ---------------------------------------------------------------- side
RIGHT = {"r", "rt", "right", "rechts", "re", "dx", "dex", "dext", "dexter", "dextra", "droite", "destra", "derecha"}
LEFT = {"l", "lt", "left", "links", "li", "sin", "sinister", "sinistra", "gauche", "izquierda"}
BILATERAL = {"bilat", "bilateral", "both", "bds", "beidseits", "bil", "bilaterale"}
RIGHT_PREFIX = ("прав", "справ")
LEFT_PREFIX = ("лів", "лев", "злів", "слев")
BILATERAL_PREFIX = ("обидв", "двобіч", "двусторон", "обе")

# ---------------------------------------------------------------- mouth
OPEN = {"open", "opened", "offen", "geoffnet", "om", "mo", "opn", "ouvert", "ouverte", "aperta", "abierta",
        "maxopen", "openmouth", "mouthopen"}
CLOSED = {"closed", "close", "clsd", "cm", "mc", "geschlossen", "zu", "ferme", "fermee", "chiusa", "cerrada",
          "occl", "occlusion", "icp", "closedmouth", "mouthclosed"}
CINE = {"cine", "kine", "dyn", "dynamic", "dynamisch", "pseudodynamic", "pseudodyn", "movie", "motion"}
INTERMEDIATE = {"half", "semi", "mid", "partial", "intermediate", "halfopen"}
OPEN_PREFIX = ("відкр", "откр", "geöffnet")
CLOSED_PREFIX = ("закр",)
CINE_PREFIX = ("кіно", "кино", "динам")

# ---------------------------------------------------------------- localizer
LOCALIZER = {"loc", "scout", "survey", "pilot", "tripilot", "aascout", "aahead", "3plane", "3pl", "localizer",
             "localiser", "planning"}

# ---------------------------------------------------------------- fat suppression
FS_TOKENS = {"fs", "fsat", "fatsat", "fatsup", "fsup", "spair", "spir", "chess", "fsat2"}
NO_FS_TOKENS = {"nofs", "nfs", "wofs", "nonfs"}
FS_COMBINED = re.compile(r"^(t1w?|t2w?|pdw?|tse|fse|frfse)fs$")

# ---------------------------------------------------------------- sequence classes
GRE_TOKENS = {"gre", "fl2d", "fl3d", "flash", "spgr", "ffe", "t1ffe", "t2ffe", "fiesta", "trufi", "truefisp",
              "bffe", "medic", "merge", "swi", "vibe", "lava", "fisp", "ssfp", "t2star", "fl2d1", "fl3d1"}

# ---------------------------------------------------------------- whitelist for outputs
# Free text can hold a name or a date. Outputs therefore never copy a description; they keep
# only tokens from the vocabularies of this module (plus plane and generic MR words).
PLANE_TOKENS = {"sag", "sagittal", "cor", "coronal", "ax", "axial", "tra", "transversal", "obl", "oblique"}
GENERIC_TOKENS = {"tmj", "atm", "se", "tse", "fse", "frfse", "ir", "tir", "haste", "space", "spc", "cube", "vista",
                  "2d", "3d", "mpr", "hr", "dixon", "w", "f", "in", "opp", "water", "fat", "stir", "tirm", "flair"}


def recognised_tokens(tokens: Iterable[str]) -> list[str]:
    """Description tokens that belong to a known vocabulary (safe to write to an output)."""
    vocab = (RIGHT | LEFT | BILATERAL | OPEN | CLOSED | CINE | INTERMEDIATE | LOCALIZER | FS_TOKENS
             | NO_FS_TOKENS | GRE_TOKENS | PLANE_TOKENS | GENERIC_TOKENS)
    prefixes = (RIGHT_PREFIX + LEFT_PREFIX + BILATERAL_PREFIX + OPEN_PREFIX + CLOSED_PREFIX + CINE_PREFIX)
    keep = set()
    for t in tokens:
        if (t in vocab or t.startswith(prefixes) or FS_COMBINED.match(t)
                or re.match(r"^(t1|t2|pd)(w|wi|fs|tse|fse|spair|spir|ffe|star)?$", t)):
            keep.add(t)
    return sorted(keep)


def has_any(tokens: Iterable[str], vocab: set[str], prefixes: tuple[str, ...] = ()) -> list[str]:
    hits = []
    for t in tokens:
        if t in vocab or (prefixes and t.startswith(prefixes)):
            hits.append(t)
    return hits


def side_from_tokens(tokens: list[str]) -> tuple[str | None, list[str]]:
    right = has_any(tokens, RIGHT, RIGHT_PREFIX)
    left = has_any(tokens, LEFT, LEFT_PREFIX)
    both = has_any(tokens, BILATERAL, BILATERAL_PREFIX)
    if both or (right and left):
        return "bilateral", [f"desc:{t}" for t in both + right + left]
    if right:
        return "R", [f"desc:{t}" for t in right]
    if left:
        return "L", [f"desc:{t}" for t in left]
    return None, []


def mouth_from_tokens(tokens: list[str]) -> tuple[str | None, list[str]]:
    cine = has_any(tokens, CINE, CINE_PREFIX)
    opened = has_any(tokens, OPEN, OPEN_PREFIX)
    closed = has_any(tokens, CLOSED, CLOSED_PREFIX)
    inter = has_any(tokens, INTERMEDIATE)
    if cine:
        return "cine", [f"desc:{t}" for t in cine]
    if opened and closed:
        return None, [f"desc_conflict:{t}" for t in opened + closed]
    if inter and opened:
        return "intermediate", [f"desc:{t}" for t in inter + opened]
    if opened:
        return "open", [f"desc:{t}" for t in opened]
    if closed:
        return "closed", [f"desc:{t}" for t in closed]
    return None, []


def is_localizer_tokens(tokens: list[str]) -> list[str]:
    return [t for t in tokens if t in LOCALIZER or t.startswith("locali") or "scout" in t or "survey" in t]


def fat_suppression_tokens(tokens: list[str]) -> tuple[bool | None, list[str]]:
    neg = [t for t in tokens if t in NO_FS_TOKENS]
    if neg:
        return False, [f"desc:{t}" for t in neg]
    pos = [t for t in tokens if t in FS_TOKENS or FS_COMBINED.match(t) or "fatsat" in t or "spair" in t
           or t.startswith("spir") or "stir" in t or "tirm" in t]
    # answers 2026-10-29 list "water" itself as a fat-suppression token (Dixon water image or
    # water excitation); a bare "w" counts only next to "dixon"
    water = "water" in tokens or ("dixon" in tokens and "w" in tokens)
    if water:
        pos.append("water")
    if pos:
        return True, [f"desc:{t}" for t in pos]
    return None, []


def sequence_from_tokens(tokens: list[str]) -> tuple[str | None, list[str]]:
    found: dict[str, list[str]] = {}
    for t in tokens:
        if "stir" in t or "tirm" in t:
            found.setdefault("STIR", []).append(t)
        elif "flair" in t:
            found.setdefault("FLAIR", []).append(t)
        elif t in GRE_TOKENS or t.startswith("t2star"):
            found.setdefault("GRE", []).append(t)
        elif t.startswith("t2"):
            found.setdefault("T2", []).append(t)
        elif re.match(r"^pd(w|wi|fs|tse|fse|spair|spir)?$", t) or t in ("proton", "protondensity", "rho", "dp"):
            found.setdefault("PD", []).append(t)
        elif t.startswith("t1"):
            found.setdefault("T1", []).append(t)
    if "STIR" in found:
        return "STIR", [f"desc:{t}" for t in found["STIR"]]
    classes = [c for c in found if c != "STIR"]
    if len(classes) == 1:
        c = classes[0]
        return c, [f"desc:{t}" for t in found[c]]
    if len(classes) > 1:
        return None, [f"desc_ambiguous:{c.lower()}" for c in sorted(classes)]
    return None, []
