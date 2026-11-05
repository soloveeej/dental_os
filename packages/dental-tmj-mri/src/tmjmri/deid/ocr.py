"""Burned-in text in pixels: two OCR passes with word boxes (decision 2026-11-03, item 8).

* Pass 1 reads the image at the resolution of the stage-0 audit (scaled up to at least
  1000 px); if it finds text-like words (three or more letters, or a date), pass 2 reads it
  again at twice that resolution. A word counts only when pass 2 finds a word at the same
  place: noise and texture rarely repeat in the same spot at another scale, real text does
  (factor 2 and the same-place rule are ours, assumption 23).
* Where the text is decides (the caller): inside the box of a joint -> the image is excluded;
  only outside it -> the image is cropped to the box (the full image never leaves the local
  folder).
* The recognised text is never written anywhere: records carry a keyed hash of each word
  (HMAC-SHA-256 with the dataset's secret salt), so repeated text can be matched without
  revealing it.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from .audit import _DATE, _TOKEN

BASE_MIN_PX = 1000      # as the stage-0 audit (deid.audit._to_png)
SECOND_PASS_FACTOR = 2


def _render(arr, path: Path, factor: int) -> float:
    """Window to 8 bit and write a PNG scaled by ``factor`` x the base scale; return the scale."""
    from PIL import Image

    a = np.asarray(arr, dtype=float)
    lo, hi = np.percentile(a, 1), np.percentile(a, 99.5)
    if hi <= lo:
        hi = lo + 1.0
    a8 = np.clip((a - lo) / (hi - lo) * 255.0, 0, 255).astype("uint8")
    img = Image.fromarray(a8)
    base = math.ceil(BASE_MIN_PX / max(img.size)) if max(img.size) < BASE_MIN_PX else 1
    scale = base * factor
    if scale != 1:
        img = img.resize((img.size[0] * scale, img.size[1] * scale), Image.Resampling.BICUBIC)
    img.save(path)
    return float(scale)


def _text_like(word: str) -> bool:
    return any(sum(ch.isalpha() for ch in t) >= 3 for t in _TOKEN.findall(word)) or bool(_DATE.search(word))


def ocr_words(arr, factor: int = 1, timeout_s: int = 60) -> list[dict[str, Any]]:
    """Text-like words with their boxes (row0, col0, row1, col1) in pixels of ``arr``."""
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "frame.png"
        scale = _render(arr, png, factor)
        res = subprocess.run(["tesseract", str(png), "stdout", "--psm", "11", "tsv"], capture_output=True,
                             text=True, timeout=timeout_s, check=False)
    words = []
    for line in (res.stdout or "").splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 12 or parts[0] != "5":
            continue
        text = parts[11].strip()
        if not text or not _text_like(text):
            continue
        left, top, width, height = (float(v) for v in parts[6:10])
        words.append({"text": text, "box": (top / scale, left / scale, (top + height) / scale, (left + width) / scale)})
    return words


def _overlap(a: tuple, b: tuple) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def confirmed_words(arr, timeout_s: int = 60) -> list[dict[str, Any]]:
    """Words of pass 1 that pass 2 (twice the resolution) finds at the same place."""
    first = ocr_words(arr, 1, timeout_s)
    if not first:
        return []
    second = ocr_words(arr, SECOND_PASS_FACTOR, timeout_s)
    return [w for w in first if any(_overlap(w["box"], v["box"]) for v in second)]


def text_digest(text: str, salt: str) -> str:
    """Keyed hash of a recognised word (never the word itself)."""
    return hmac.new(salt.encode("utf-8"), text.encode("utf-8"), hashlib.sha256).hexdigest()[:16]
