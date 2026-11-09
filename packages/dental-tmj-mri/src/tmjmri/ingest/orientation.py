"""Orientation beyond the header: a DICOM slice with its pixel data proves which transform of a
NIfTI file places its voxels, and a series can pass the anatomical check by its similarity to a
fully checked sagittal series of the same study.

The DICOM orientation and position tags describe where a volume lies, not the order of its
voxels: a turn by 180 deg about the centre of the volume, or a mirror through its middle, keeps
the volume in place and fits the same tags. One slice of the series with its pixels tells them
apart (decision 2026-11-09, item 1). A series in which the apex of the eminence is not found
cannot pass the anatomical check by its landmarks; it can pass it by comparing its images with
a sagittal series of the same study that passed the check in full, under its own transform and
under the false ones (decision 2026-11-09, item 2).
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from .classify import PIXEL_SPACING_REL_TOL, _tag_numbers

# --------------------------------------------------------------------------- pixel proof
# Decision 2026-11-09, item 1 (the clinician's): a slice of the NIfTI file, in one of the 8
# in-plane orientations, is the DICOM slice when their correlation is at least this.
PROOF_CORRELATION_MIN = 0.999
TRANSFORMS = ("sform", "qform")
TO_LPS = np.diag([-1.0, -1.0, 1.0, 1.0])

# the 8 in-plane orientations of a slice: (transposed, rows reversed, columns reversed)
IN_PLANE = tuple(itertools.product((False, True), repeat=3))


def oriented(stack: np.ndarray, orientation: tuple[bool, bool, bool]) -> np.ndarray:
    """A slice, or a stack of slices on the last two axes, in one in-plane orientation."""
    transposed, rows_reversed, cols_reversed = orientation
    out = np.swapaxes(stack, -1, -2) if transposed else stack
    if rows_reversed:
        out = out[..., ::-1, :]
    if cols_reversed:
        out = out[..., :, ::-1]
    return out


def slice_matches(volume: np.ndarray, pixels: np.ndarray,
                  min_r: float = PROOF_CORRELATION_MIN) -> list[dict[str, Any]]:
    """Every pair (slice of the volume along any axis, in-plane orientation) whose correlation
    with the DICOM pixels is at least ``min_r``. A constant image correlates with nothing."""
    vol = np.asarray(volume, dtype=float)
    vol = vol.reshape(vol.shape[:3]) if vol.ndim > 3 else vol
    px = np.asarray(pixels, dtype=float)
    p = px - px.mean()
    p_norm = float(np.sqrt((p * p).sum()))
    out: list[dict[str, Any]] = []
    if p_norm == 0.0 or vol.ndim != 3:
        return out
    for axis in range(3):
        stack = np.moveaxis(vol, axis, 0)
        for orientation in IN_PLANE:
            cand = oriented(stack, orientation)
            if cand.shape[1:] != px.shape:
                continue
            c = cand - cand.mean(axis=(1, 2), keepdims=True)
            c_norm = np.sqrt((c * c).sum(axis=(1, 2)))
            with np.errstate(invalid="ignore", divide="ignore"):
                r = (c * p).sum(axis=(1, 2)) / (c_norm * p_norm)
            for index in np.nonzero(np.nan_to_num(r, nan=-1.0) >= min_r)[0]:
                out.append({"axis": axis, "index": int(index), "orientation": orientation, "r": float(r[index])})
    return out


def voxel_of_pixel(match: dict[str, Any], row: int, col: int, shape: tuple[int, ...]) -> np.ndarray:
    """The voxel index (i, j, k) of the volume that the matched slice puts at DICOM pixel
    (row, col)."""
    axis, index = match["axis"], match["index"]
    transposed, rows_reversed, cols_reversed = match["orientation"]
    others = [a for a in range(3) if a != axis]
    h, w = (shape[others[1]], shape[others[0]]) if transposed else (shape[others[0]], shape[others[1]])
    r = h - 1 - row if rows_reversed else row
    c = w - 1 - col if cols_reversed else col
    u, v = (c, r) if transposed else (r, c)
    out = np.zeros(3)
    out[axis], out[others[0]], out[others[1]] = index, u, v
    return out


def _slice_geometry(ds) -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float]] | None:
    iop = _tag_numbers(ds.get("ImageOrientationPatient"), 6)
    ipp = _tag_numbers(ds.get("ImagePositionPatient"), 3)
    spacing = _tag_numbers(ds.get("PixelSpacing"), 2)
    if iop is None or ipp is None or spacing is None:
        return None
    return (np.asarray(ipp, dtype=float), np.asarray(iop[:3], dtype=float), np.asarray(iop[3:], dtype=float),
            (float(spacing[0]), float(spacing[1])))


def agrees(match: dict[str, Any], affine_lps: np.ndarray, shape: tuple[int, ...], geometry, n_rows: int,
           n_cols: int) -> bool:
    """True when the transform puts the voxels of the matched slice where the DICOM slice says
    its pixels are: at its four corners within 1 % of the smallest voxel (the origin tolerance
    of assumption 37). DICOM: pixel (row, col) lies at ImagePositionPatient + col x column
    spacing along the row direction + row x row spacing along the column direction."""
    ipp, row_dir, col_dir, (row_mm, col_mm) = geometry
    a = np.asarray(affine_lps, dtype=float)
    tol = PIXEL_SPACING_REL_TOL * min(float(np.linalg.norm(a[:3, k])) for k in range(3))
    for row, col in ((0, 0), (0, n_cols - 1), (n_rows - 1, 0), (n_rows - 1, n_cols - 1)):
        where = ipp + col * col_mm * row_dir + row * row_mm * col_dir
        placed = a[:3, :3] @ voxel_of_pixel(match, row, col, shape) + a[:3, 3]
        if float(np.linalg.norm(placed - where)) > tol:
            return False
    return True


def pixel_proof(ds, volume: np.ndarray, header: dict[str, Any],
                phi_codes: list[str]) -> tuple[str | None, list[str]]:
    """Which transform of a NIfTI file one DICOM slice of its series proves, or None with the
    reasons (decision 2026-11-09, item 1). All four conditions must hold:

    * the slice passes the PHI audit (``phi_codes``: its identifying findings, empty);
    * among all slices of the file along any axis and all 8 in-plane orientations, exactly one
      pair correlates with the slice's pixels at least ``PROOF_CORRELATION_MIN`` — a resampled
      volume gives no exact match, so its series stays stopped;
    * that slice is not the central one: a mirror through the middle maps it onto itself;
    * the pair agrees with exactly one of the two transforms (``agrees``).
    """
    reasons: list[str] = []
    if phi_codes:
        reasons.append("proof_slice_phi")
    geometry = _slice_geometry(ds)
    if geometry is None:
        reasons.append("proof_slice_without_geometry")
    try:
        pixels = np.asarray(ds.pixel_array)
    except Exception:  # noqa: BLE001 - a slice whose pixels cannot be decoded proves nothing
        pixels = None
    if pixels is None or pixels.ndim != 2:
        reasons.append("proof_slice_pixels_not_one_frame")
        return None, reasons
    vol = np.asarray(volume)
    shape = tuple(int(v) for v in vol.shape[:3])
    matches = slice_matches(vol, pixels)
    if len(matches) != 1:
        reasons.append("proof_slice_no_exact_match" if not matches else "proof_slice_matches_more_than_once")
        return None, reasons
    match = matches[0]
    if 2 * match["index"] == shape[match["axis"]] - 1:
        reasons.append("proof_slice_central")
    if geometry is None:
        return None, reasons
    fitting = [name for name in TRANSFORMS if header.get(name) is not None
               and agrees(match, TO_LPS @ np.asarray(header[name], dtype=float), shape, geometry, *pixels.shape)]
    if len(fitting) != 1:
        reasons.append("proof_slice_fits_no_transform" if not fitting else "proof_slice_fits_both_transforms")
    return (fitting[0] if not reasons else None), reasons


# ---------------------------------------------------------------------- cross-series check
# Decision 2026-11-09, item 2: the false variants of a series' transform — its voxel order
# turned or mirrored inside its box (index axes reversed about the centre of the volume): three
# mirrors (one axis) and three turns by 180 deg (two axes) are the clinician's six; the
# inversion (all three axes) is ours — without it an inverted series could pass (assumption 38).
FALSE_VARIANTS: dict[str, tuple[int, ...]] = {
    "mirror_i": (0,), "mirror_j": (1,), "mirror_k": (2,),
    "turn_ij": (0, 1), "turn_ik": (0, 2), "turn_jk": (1, 2),
    "inversion": (0, 1, 2),
}
# ours (engineering): bins per image of the joint histogram behind the normalised mutual information
SIMILARITY_BINS = 32


def variant_affine(affine_lps: np.ndarray, shape: tuple[int, ...], axes: tuple[int, ...]) -> np.ndarray:
    """The transform that places the voxel order reversed along ``axes`` in the same box."""
    flip = np.eye(4)
    for a in axes:
        flip[a, a], flip[a, 3] = -1.0, float(shape[a] - 1)
    return np.asarray(affine_lps, dtype=float) @ flip


def _trilinear(volume: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """Values of the volume at fractional voxel indices (all inside the volume)."""
    vol = np.asarray(volume, dtype=float)
    hi = np.array(vol.shape[:3]) - 1
    lo = np.clip(np.floor(idx).astype(int), 0, np.maximum(hi - 1, 0))
    t = np.clip(idx - lo, 0.0, 1.0)
    out = np.zeros(len(idx))
    for corner in itertools.product((0, 1), repeat=3):
        pos = np.minimum(lo + np.array(corner), hi)
        weight = np.prod(np.where(np.array(corner) == 1, t, 1.0 - t), axis=1)
        out += weight * vol[pos[:, 0], pos[:, 1], pos[:, 2]]
    return out


def normalised_mutual_information(a: np.ndarray, b: np.ndarray, bins: int = SIMILARITY_BINS) -> float:
    """(H(A) + H(B)) / H(A, B): 1 for independent images, 2 for images that determine each
    other; works across contrasts (PD against T1)."""
    hist, _, _ = np.histogram2d(np.asarray(a, dtype=float), np.asarray(b, dtype=float), bins=bins)
    p = hist / hist.sum()

    def entropy(q: np.ndarray) -> float:
        q = q[q > 0]
        return float(-(q * np.log(q)).sum())

    joint = entropy(p.ravel())
    return (entropy(p.sum(axis=1)) + entropy(p.sum(axis=0))) / joint if joint > 0 else float("nan")


def cross_series_similarity(volume: np.ndarray, affine_lps: np.ndarray, ref_volume: np.ndarray,
                            ref_affine_lps: np.ndarray, bins: int = SIMILARITY_BINS) -> dict[str, Any]:
    """The similarity of a series to a reference series of the same study (same frame of
    reference, closed mouth) under its own transform and under each false variant (decision
    2026-11-09, item 2). The sample points are the reference's voxel centres inside the box of
    the series — the same points for every variant, since a variant keeps the box."""
    vol = np.asarray(volume, dtype=float)
    vol = vol.reshape(vol.shape[:3]) if vol.ndim > 3 else vol
    ref = np.asarray(ref_volume, dtype=float)
    ref = ref.reshape(ref.shape[:3]) if ref.ndim > 3 else ref
    own = np.asarray(affine_lps, dtype=float)
    r_aff = np.asarray(ref_affine_lps, dtype=float)
    grid = np.stack(np.meshgrid(*[np.arange(n) for n in ref.shape], indexing="ij"), axis=-1).reshape(-1, 3)
    world = grid @ r_aff[:3, :3].T + r_aff[:3, 3]
    idx = (world - own[:3, 3]) @ np.linalg.inv(own[:3, :3]).T
    inside = np.all((idx >= -1e-6) & (idx <= np.array(vol.shape) - 1 + 1e-6), axis=1)
    out: dict[str, Any] = {"points": int(inside.sum()), "own": None, "variants": {}}
    if not inside.any():
        return out
    points, ref_values = world[inside], ref.reshape(-1)[inside]

    def score(affine: np.ndarray) -> float:
        at = (points - affine[:3, 3]) @ np.linalg.inv(affine[:3, :3]).T
        return normalised_mutual_information(_trilinear(vol, at), ref_values, bins)

    out["own"] = score(own)
    out["variants"] = {name: score(variant_affine(own, vol.shape, axes)) for name, axes in FALSE_VARIANTS.items()}
    return out


def own_transform_most_similar(own: float | None, variants: dict[str, float]) -> bool:
    """The series passes the cross-series check when its own transform is more similar to the
    reference than every false variant, all of them computed (decision 2026-11-09, item 2)."""
    if own is None or not np.isfinite(own) or set(variants) != set(FALSE_VARIANTS):
        return False
    return all(np.isfinite(v) and own > v for v in variants.values())
