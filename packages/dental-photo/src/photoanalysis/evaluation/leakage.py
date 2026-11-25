"""Leak check between the frozen test (and validation) images and the training images, by content (audit 17.11.2026,
P1-11): a test patient's photo must reach training from no source - the same photo is often stored twice in the
clinic (a Word card and a folder of the same visit), renamed, re-encoded, resized or mirrored, so folder and file names
prove nothing.

For every image: the SHA-256 of its bytes, the SHA-256 of its decoded pixels (after the EXIF orientation), and the
perceptual hash of the module's duplicate check (``ingest.duplicates.phash``) of the image and of its mirror. A test
image and a training image are the same photo when the bytes or the pixels are equal, or when the perceptual hashes
are within the distances the duplicate check uses (``qc_rules.yaml`` DUPLICATE ``max_phash_hamming``; a mirror within
the stricter ``find_duplicates`` default) - the same distances, no new number. Two photos of one session can be that
close too: every pair is for a person to look at, and the check never decides on its own that a patient is clean.

The summary names images by the first 12 characters of their byte SHA-256, never by a path (paths carry patients'
names in the clinic); the pairs with their paths go to ``leak_check_private.csv`` next to the summary, a private table
that stays in the clinic (``*_private.csv``: the repository's guard refuses it).
"""
from __future__ import annotations

import csv
import hashlib
import inspect
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageOps

from ..ingest.duplicates import find_duplicates, hamming, phash

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif", ".webp"}
PRIVATE = "leak_check_private.csv"
# the stricter distance for a mirrored copy: the duplicate check's own (a left buccal and a flipped right one look alike)
MAX_HAMMING_MIRROR = inspect.signature(find_duplicates).parameters["max_hamming_mirror"].default


@dataclass(frozen=True)
class Fingerprint:
    path: Path
    sha256: str
    pixels_sha256: str
    phash: int
    phash_mirrored: int


def fingerprint(path: Path) -> Fingerprint:
    raw = Path(path).read_bytes()
    img = Image.open(io.BytesIO(raw))
    img.load()
    rgb = np.asarray(ImageOps.exif_transpose(img).convert("RGB"))
    return Fingerprint(Path(path), hashlib.sha256(raw).hexdigest(),
                       hashlib.sha256(rgb.tobytes() + str(rgb.shape).encode()).hexdigest(),
                       phash(rgb), phash(np.ascontiguousarray(rgb[:, ::-1])))


def images_under(folders: Iterable[Path]) -> list[Path]:
    out: list[Path] = []
    for folder in folders:
        out += sorted(p for p in Path(folder).rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
                      and not any(part.startswith(".") for part in p.relative_to(folder).parts))
    return out


def _kind(t: Fingerprint, r: Fingerprint, max_hamming: int) -> tuple[str, int] | None:
    if t.sha256 == r.sha256:
        return "identical_bytes", 0
    if t.pixels_sha256 == r.pixels_sha256:
        return "identical_pixels", 0
    d = hamming(t.phash, r.phash)
    if d <= max_hamming:
        return "near_duplicate", d
    d = min(hamming(t.phash, r.phash_mirrored), hamming(t.phash_mirrored, r.phash))
    if d <= MAX_HAMMING_MIRROR:
        return "mirrored_near_duplicate", d
    return None


def leak_check(test: Iterable[Path], train: Iterable[Path], max_hamming: int, log=print) -> tuple[dict, list[dict]]:
    """``(summary, pairs)``: the summary without paths, the pairs with them (for the private table)."""
    fps: dict[str, list[Fingerprint]] = {"test": [], "train": []}
    unreadable = {"test": 0, "train": 0}
    for side, folders in (("test", test), ("train", train)):
        for p in images_under(folders):
            try:
                fps[side].append(fingerprint(p))
            except Exception:  # noqa: BLE001 - an unreadable file is counted, its name not printed
                unreadable[side] += 1
    pairs = []
    for t in fps["test"]:
        for r in fps["train"]:
            found = _kind(t, r, max_hamming)
            if found:
                pairs.append({"kind": found[0], "hamming": found[1], "test_sha256": t.sha256,
                              "train_sha256": r.sha256, "test_path": str(t.path), "train_path": str(r.path)})
    kinds: dict[str, int] = {}
    for p in pairs:
        kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
    summary = {"test_images": len(fps["test"]), "train_images": len(fps["train"]), "unreadable": unreadable,
               "max_hamming": max_hamming, "max_hamming_mirror": MAX_HAMMING_MIRROR, "pairs": len(pairs),
               "by_kind": kinds, "test_images_in_a_pair": len({p["test_sha256"] for p in pairs}),
               "pairs_by_sha": [{"kind": p["kind"], "hamming": p["hamming"], "test": p["test_sha256"][:12],
                                 "train": p["train_sha256"][:12]} for p in pairs]}
    log(f"{summary['test_images']} test and {summary['train_images']} training images; {len(pairs)} pair(s) to look at")
    return summary, pairs


def write_report(summary: dict, pairs: list[dict], out: Path) -> tuple[Path, Path]:
    """The summary (no paths) as JSON at ``out``; the pairs with their paths in ``leak_check_private.csv`` beside it."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    private = out.with_name(PRIVATE)
    with open(private, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["kind", "hamming", "test_sha256", "train_sha256", "test_path",
                                           "train_path"])
        w.writeheader()
        w.writerows(pairs)
    return out, private
