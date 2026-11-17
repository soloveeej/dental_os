"""Perceptual hashes and duplicate detection (spec 4.1).

Duplicates are searched only between images of the same view within a case; every image is also
compared with the horizontally flipped copy of the others (`mirror_of`). For EO frontal views the hash
is computed on the mouth crop when one is given, because rest and lips-apart differ exactly there.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.fft import dctn


def phash(gray_or_rgb: np.ndarray, hash_size: int = 8, highfreq: int = 4) -> int:
    """64-bit DCT perceptual hash (median threshold of the low-frequency block, DC excluded)."""
    import cv2

    img = gray_or_rgb
    if img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    n = hash_size * highfreq
    small = cv2.resize(img.astype(np.float32), (n, n), interpolation=cv2.INTER_AREA)
    coeffs = dctn(small, norm="ortho")[:hash_size, :hash_size]
    flat = coeffs.flatten()
    med = np.median(flat[1:])
    bits = flat > med
    return int(sum(1 << i for i, b in enumerate(bits) if b))


def hamming(a: int, b: int) -> int:
    return int(bin(a ^ b).count("1"))


@dataclass
class HashRecord:
    image_id: str
    view_type: str
    sha256: str
    phash: int
    phash_flipped: int
    quality_score: float = 0.0


def hash_record(image_id: str, view_type: str, sha256: str, pixels: np.ndarray,
                crop: tuple[int, int, int, int] | None = None, quality_score: float = 0.0) -> HashRecord:
    region = pixels
    if crop is not None:
        x, y, w, h = crop
        region = pixels[max(0, y):y + h, max(0, x):x + w]
    return HashRecord(image_id, view_type, sha256, phash(region), phash(region[:, ::-1]), quality_score)


@dataclass
class DuplicateFinding:
    image_id: str
    duplicate_of: str
    relation: str  # identical | near_duplicate | mirror_of
    hamming: int


def find_duplicates(records: list[HashRecord], max_hamming: int = 6, max_hamming_mirror: int = 3) -> list[DuplicateFinding]:
    """Within each view, keep the best-quality image and mark the others. Identical bytes are
    duplicates regardless of view. `max_hamming_mirror` is stricter than `max_hamming` because a true
    left buccal and a flipped right buccal look alike (spec 4.4); starting value, calibrate."""
    findings: list[DuplicateFinding] = []
    taken: set[str] = set()
    ordered = sorted(records, key=lambda r: -r.quality_score)
    for i, keep in enumerate(ordered):
        if keep.image_id in taken:
            continue
        for other in ordered[i + 1:]:
            if other.image_id in taken:
                continue
            if other.sha256 == keep.sha256:
                findings.append(DuplicateFinding(other.image_id, keep.image_id, "identical", 0))
                taken.add(other.image_id)
                continue
            if other.view_type != keep.view_type or keep.view_type in ("unknown", "other_dental", "non_dental"):
                continue
            d_direct = hamming(keep.phash, other.phash)
            d_mirror = hamming(keep.phash, other.phash_flipped)
            if d_direct <= max_hamming:
                findings.append(DuplicateFinding(other.image_id, keep.image_id, "near_duplicate", d_direct))
                taken.add(other.image_id)
            elif d_mirror <= max_hamming_mirror:
                findings.append(DuplicateFinding(other.image_id, keep.image_id, "mirror_of", d_mirror))
                taken.add(other.image_id)
    return findings
