"""QA sheet: a grid of sample images with their orientation letters and mapped labels.

Used to check a new dataset by eye (no manual work by the clinician): the declared
orientation (letters at the image edges come from the affine), the label mapping and the
defacing. Burned-in text: only item refs and mapped labels, never source names or paths.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import numpy as np

from .imageio import axis_directions, load_nifti

LETTERS = {0: ("R", "L"), 1: ("A", "P"), 2: ("I", "S")}   # LPS: -x right, +x left, -y anterior, ...


def edge_letter(direction: np.ndarray) -> str:
    """Patient direction letter(s) of a unit vector, dominant component first."""
    order = np.argsort(-np.abs(direction))
    out = ""
    for ax in order[:2]:
        if abs(direction[ax]) >= 0.3:
            out += LETTERS[int(ax)][1 if direction[ax] > 0 else 0]
    return out or "?"


def _tile(path: Path, size: int) -> tuple[np.ndarray, str, str]:
    data, aff, _ = load_nifti(path)
    vol = np.asarray(data, dtype=float)
    while vol.ndim > 3:          # cine / multi-echo: first volume
        vol = vol[..., 0]
    vol = vol if vol.ndim == 3 else vol[..., None]
    sl = vol[:, :, vol.shape[2] // 2].T          # rows = j (image down), columns = i (image right)
    lo, hi = np.percentile(sl, [1, 99]) if sl.size else (0.0, 1.0)
    img = np.clip((sl - lo) / (hi - lo if hi > lo else 1.0), 0, 1) * 255
    d = axis_directions(aff)
    down = d[:, 1]
    if down[2] > 0.5:          # rows run towards the head: show head up (letters follow the flip)
        img, down = img[::-1, :], -down
    return img.astype(np.uint8), edge_letter(d[:, 0]), edge_letter(down)


def contact_sheet(entries: list[tuple[Path, str, dict[str, Any]]], out: Path, *, seed: str, n: int = 12,
                  size: int = 192) -> Path:
    from PIL import Image, ImageDraw

    flip = {"R": "L", "L": "R", "A": "P", "P": "A", "S": "I", "I": "S"}
    rng = random.Random(seed)
    pick = entries if len(entries) <= n else rng.sample(entries, n)
    cols = min(4, len(pick))
    rows = (len(pick) + cols - 1) // cols
    cap = 28
    sheet = Image.new("L", (cols * (size + 8), rows * (size + cap + 8)), color=0)
    draw = ImageDraw.Draw(sheet)
    chars = max(8, size // 6)

    def letter(x: int, y: int, text: str) -> None:
        box = draw.textbbox((x, y), text)
        draw.rectangle(box, fill=0)
        draw.text((x, y), text, fill=255)

    for k, (path, ref, labels) in enumerate(pick):
        arr, right, down = _tile(path, size)
        im = Image.fromarray(arr)
        scale = size / max(im.size)
        im = im.resize((max(1, round(im.size[0] * scale)), max(1, round(im.size[1] * scale))), Image.BILINEAR)
        x0, y0 = (k % cols) * (size + 8) + 4, (k // cols) * (size + cap + 8) + 4
        sheet.paste(im, (x0, y0))
        w, h = im.size
        letter(x0 + w - 12, y0 + h // 2 - 5, right)
        letter(x0 + 2, y0 + h // 2 - 5, "".join(flip.get(c, c) for c in right))
        letter(x0 + w // 2 - 4, y0 + 2, "".join(flip.get(c, c) for c in down))
        letter(x0 + w // 2 - 4, y0 + h - 12, down)
        draw.text((x0, y0 + size + 2), ref[:chars], fill=255)
        text = ",".join(f"{t.split('.')[-1]}={v}" for t, v in labels.items())
        draw.text((x0, y0 + size + 14), text[:chars], fill=200)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out
