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

from .classify import PIXEL_SPACING_REL_TOL, _tag_numbers, orientation_stops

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
    * the pair agrees with exactly one of the two transforms (``agrees``). Our reading: a header
      whose two transforms agree in direction and handedness (no orientation stop) has one
      transform, the one used — so a slice can also prove a file whose header raises no stop,
      which lifts the stop of a cross-series group (decision 2026-11-10, item 1).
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
    names = [name for name in TRANSFORMS if header.get(name) is not None]
    if len(names) == 2 and not orientation_stops(header):
        names = names[:1]
    fitting = [name for name in names
               if agrees(match, TO_LPS @ np.asarray(header[name], dtype=float), shape, geometry, *pixels.shape)]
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


def point_in_box(point: Any, affine_lps: np.ndarray, shape: tuple[int, ...]) -> bool:
    """True when a physical point (LPS, mm) lies among the voxel centres of a volume."""
    a = np.asarray(affine_lps, dtype=float)
    idx = np.linalg.inv(a[:3, :3]) @ (np.asarray(point, dtype=float) - a[:3, 3])
    return bool(np.all(idx >= -1e-6) and np.all(idx <= np.asarray(shape[:3], dtype=float) - 1 + 1e-6))


def above_condyle(mask: np.ndarray, affine_lps: np.ndarray, condyle_centre: Any) -> np.ndarray:
    """The part of a mask on a series' grid (the temporal bone, from segmentation) that lies above
    the centre of the condyle: where series in different mouth states are compared (decision
    2026-11-10, item 1). Our reading: above the closed-mouth condylar centre, along the patient's
    superior axis (+z of LPS)."""
    m = np.asarray(mask, dtype=bool)
    a = np.asarray(affine_lps, dtype=float)
    grid = np.stack(np.meshgrid(*[np.arange(n) for n in m.shape[:3]], indexing="ij"), axis=-1).reshape(-1, 3)
    height = (grid @ a[:3, :3].T + a[:3, 3])[:, 2] - float(np.asarray(condyle_centre, dtype=float)[2])
    return m.reshape(-1) & (height > 0.0)


def cross_series_similarity(volume: np.ndarray, affine_lps: np.ndarray, partner_volume: np.ndarray,
                            partner_affine_lps: np.ndarray, region: np.ndarray | None = None,
                            bins: int = SIMILARITY_BINS, max_points: int | None = None,
                            seed: int = 0) -> dict[str, Any]:
    """The similarity of a series to a partner series of the same frame of reference under its
    own transform and under each false variant (decisions 2026-11-09, item 2, and 2026-11-10).
    The sample points are the partner's voxel centres inside the box of the series — the same
    points for every variant, since a variant keeps the box — and, for series in different mouth
    states, only those in ``region`` (a mask on the partner's grid: the temporal bone above the
    condyle, ``above_condyle``). ``points`` is their number: the voxels with data in both
    series. ``max_points`` compares on a random subset of them (the calibration of the
    overlap)."""
    vol = np.asarray(volume, dtype=float)
    vol = vol.reshape(vol.shape[:3]) if vol.ndim > 3 else vol
    ref = np.asarray(partner_volume, dtype=float)
    ref = ref.reshape(ref.shape[:3]) if ref.ndim > 3 else ref
    own = np.asarray(affine_lps, dtype=float)
    r_aff = np.asarray(partner_affine_lps, dtype=float)
    grid = np.stack(np.meshgrid(*[np.arange(n) for n in ref.shape], indexing="ij"), axis=-1).reshape(-1, 3)
    world = grid @ r_aff[:3, :3].T + r_aff[:3, 3]
    idx = (world - own[:3, 3]) @ np.linalg.inv(own[:3, :3]).T
    inside = np.all((idx >= -1e-6) & (idx <= np.array(vol.shape) - 1 + 1e-6), axis=1)
    if region is not None:
        inside &= np.asarray(region, dtype=bool).reshape(-1)
    chosen = np.nonzero(inside)[0]
    out: dict[str, Any] = {"points": int(len(chosen)), "used": int(len(chosen)), "own": None, "variants": {}}
    if not len(chosen):
        return out
    if max_points is not None and len(chosen) > max_points:
        chosen = np.sort(np.random.default_rng(seed).choice(chosen, size=max_points, replace=False))
        out["used"] = int(max_points)
    points, ref_values = world[chosen], ref.reshape(-1)[chosen]

    def score(affine: np.ndarray) -> float:
        at = (points - affine[:3, 3]) @ np.linalg.inv(affine[:3, :3]).T
        return normalised_mutual_information(_trilinear(vol, at), ref_values, bins)

    out["own"] = score(own)
    out["variants"] = {name: score(variant_affine(own, vol.shape, axes)) for name, axes in FALSE_VARIANTS.items()}
    return out


def pair_margin(own: float | None, alternatives: dict[str, float]) -> float | None:
    """(NMI_own - max NMI_alt) / (NMI_own - 1) (decision 2026-11-10, item 2): how far the own
    transform leads the best alternative, as a share of its gain over independence (NMI 1).
    None when a value is missing or the own transform gains nothing over independence."""
    values = list(alternatives.values())
    if own is None or not np.isfinite(own) or not values or any(v is None or not np.isfinite(v) for v in values):
        return None
    if own <= 1.0:
        return None
    return float((own - max(values)) / (own - 1.0))


def pair_status(own: float | None, variants: dict[str, float], overlap_voxels: int, landmark_in_overlap: bool,
                margin_min: float, overlap_min: int) -> str:
    """One comparison of a series with a partner (decision 2026-11-10, item 2): "not_performed"
    when fewer than ``overlap_min`` voxels have data in both series or the overlap does not hold
    the condylar centre (the fossa roof for series in different mouth states), or — our reading
    — when the eight candidates are not all computed; else "match" when the margin
    (``pair_margin``) is at least ``margin_min``, "mismatch" otherwise, an own transform that
    gains nothing over independence included."""
    if overlap_voxels is None or not np.isfinite(float(overlap_voxels)) or overlap_voxels < overlap_min \
            or not landmark_in_overlap:
        return "not_performed"                         # a NaN overlap is no overlap (review B-11)
    if set(variants) != set(FALSE_VARIANTS) or own is None or not np.isfinite(own) \
            or any(v is None or not np.isfinite(v) for v in variants.values()):
        return "not_performed"
    margin = pair_margin(own, variants)
    return "match" if margin is not None and margin >= margin_min else "mismatch"


def group_status(pairs: list[dict[str, Any]], margin_min: float, overlap_min: int) -> dict[str, str]:
    """The verdict of the cross-series check per series (decision 2026-11-10, item 1). Every
    series is compared with every other series of its frame of reference (``pairs``: ordered
    pairs with ``series_ref``, ``partner_ref``, ``same_frame_of_reference``, ``overlap_voxels``,
    ``landmark_in_overlap``, ``own``, ``variants``). Any pair that does not match stops every
    series of the group — no majority vote: series processed the same way err together, and the
    majority may be the mirrored one ("mismatch"). Otherwise a series with a matched pair is
    "partnered"; one without a performed pair is "without_partner" (processed with the residual
    risk, outside the test sets of acceptance criteria)."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    checked = []
    for p in pairs:
        a, b = find(p["series_ref"]), find(p["partner_ref"])
        if p.get("same_frame_of_reference") and p["series_ref"] != p["partner_ref"]:
            parent[a] = b
            checked.append((p, pair_status(p.get("own"), p.get("variants") or {}, p.get("overlap_voxels") or 0,
                                           bool(p.get("landmark_in_overlap")), margin_min, overlap_min)))
    mismatched = {find(p["series_ref"]) for p, status in checked if status == "mismatch"}
    matched = {ref for p, status in checked if status == "match" for ref in (p["series_ref"], p["partner_ref"])}
    return {ref: "mismatch" if find(ref) in mismatched else ("partnered" if ref in matched else "without_partner")
            for ref in list(parent)}


def calibrate_margin(results: list[dict[str, Any]], current: float | None = None) -> dict[str, Any]:
    """The calibration of the margin on pairs of series that passed every check (decision
    2026-11-10, item 2). Each own transform is a correct candidate; each false variant, applied
    to the series artificially, is a false one. The variants compose, so the false series has the
    same eight candidates: its margin takes that variant as the own transform and the other
    seven — the true own among them — as the alternatives. A threshold separates the correct
    candidates from the false ones when it is above every false margin and at most the smallest
    correct one, and — our reading — above 0, since at 0 or below an own transform that does
    not lead would pass; a candidate without a margin passes at no threshold. ``proposed`` is the
    middle of the separating interval (ours; the value stays the clinician's to approve)."""
    correct: list[float] = []
    false: list[float] = []
    for r in results:
        own, variants = r["own"], dict(r["variants"])
        m = pair_margin(own, variants)
        correct.append(m if m is not None else float("-inf"))
        for name, value in variants.items():
            alternatives = {**{k: v for k, v in variants.items() if k != name}, "own": own}
            fm = pair_margin(value, alternatives)
            false.append(fm if fm is not None else float("-inf"))
    lo = max([0.0] + false)
    hi = min(correct) if correct else float("-inf")
    separates = bool(correct) and lo < hi
    return {"pairs": len(results), "correct_margins": sorted(correct), "false_margins": sorted(false),
            "separating_above": lo, "separating_up_to": hi, "separates": separates,
            "proposed": (lo + hi) / 2 if separates else None,
            "current_separates": None if current is None else bool(separates and lo < current <= hi)}


def calibrate_overlap(pairs: list[dict[str, Any]], sizes: list[int], seed: int = 0,
                      bins: int = SIMILARITY_BINS) -> dict[str, Any]:
    """The calibration of the overlap (decision 2026-11-10, item 2): each pair of series that
    passed every check (``volume``, ``affine``, ``partner_volume``, ``partner_affine``, optional
    ``region``) is compared on random subsets of its overlap of each size; a size counts when the
    margins of the correct and the false candidates still separate. ``smallest`` is the smallest
    tested size from which every larger tested size separates (None when none does)."""
    curve = []
    for n in sorted(sizes):
        results = []
        for p in pairs:
            r = cross_series_similarity(p["volume"], p["affine"], p["partner_volume"], p["partner_affine"],
                                        region=p.get("region"), bins=bins, max_points=n, seed=seed)
            if r["used"] == n:
                results.append(r)
        cal = calibrate_margin(results)
        curve.append({"size": n, "pairs": len(results), "separates": cal["separates"] and len(results) == len(pairs),
                      "separating_above": cal["separating_above"], "separating_up_to": cal["separating_up_to"]})
    smallest = None
    for point in reversed(curve):
        if not point["separates"]:
            break
        smallest = point["size"]
    return {"curve": curve, "smallest": smallest}
