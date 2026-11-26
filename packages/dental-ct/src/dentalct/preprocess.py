"""Bring every CBCT into the same frame before training or inference.

1. **Orientation** - reorient to LPS so that array axis 2 (x) is always patient right -> left.  The
   trainer switches off mirroring along exactly this axis, so this step is what keeps quadrants
   (left/right teeth, canals, sinuses) learnable.
2. **Field-of-view padding** - the constant value outside the reconstructed cylinder is found and
   set to air.
3. **Grey-scale** - CBCT grey values are not true Hounsfield units and differ by device.  The air and
   soft-tissue peaks of the histogram are mapped linearly onto those of the training data
   (ToothFairy by default).  Already HU-like volumes are left alone.
4. **Spacing** - very fine scans can be resampled (nnU-Net resamples to its own target spacing anyway;
   this only saves disk and memory).

Label maps get the same orientation and grid.  ``check_label_orientation`` uses anatomy (left canal
left of the right canal, upper teeth above lower ones, incisors in front of molars) to catch volumes
whose header disagrees with their voxels.

The numbers of the grey-scale step (``intensity_standardisation``, ``intensity_landmarks``, ``fov_padding``) and of the
enamel vote (``orientation_enamel_vote``, protective; ``orientation_enamel_sampling``) come from
``configs/thresholds.yaml`` (dental-ct audit of 17.11.2026, P1-11); a function given no ``P`` reads the configuration
found as everywhere else.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import SimpleITK as sitk
from scipy import ndimage, signal

from . import labels as L
from .io import array_to_image, zyx_to_world
from .params import Params, load_params


def default_reference(P: Params) -> dict:
    """The grey levels air and soft tissue are mapped onto when no training reference is given."""
    s = P["intensity_standardisation"]
    return {"air": float(s["reference_air_hu"]), "soft": float(s["reference_soft_hu"])}


# ----------------------------------------------------------------------------------------------
# Orientation
# ----------------------------------------------------------------------------------------------

def to_lps(img: sitk.Image, is_label: bool = False) -> tuple[sitk.Image, list[str]]:
    """Reorient to LPS.  Oblique volumes are resampled onto an axis-aligned grid."""
    warnings = []
    out = sitk.DICOMOrient(img, "LPS")
    D = np.array(out.GetDirection()).reshape(3, 3)
    if np.abs(D - np.eye(3)).max() > 1e-3:  # numeric: tolerance of a direction cosine
        warnings.append("oblique volume: resampled onto an axis-aligned grid")
        out = _resample_axis_aligned(out, is_label)
    return out, warnings


def _resample_axis_aligned(img: sitk.Image, is_label: bool) -> sitk.Image:
    size = np.array(img.GetSize())
    corners = np.array([[i, j, k] for i in (0, size[0] - 1) for j in (0, size[1] - 1)
                        for k in (0, size[2] - 1)], dtype=float)
    world = np.array([img.TransformContinuousIndexToPhysicalPoint(c.tolist()) for c in corners])
    lo, hi = world.min(0), world.max(0)
    sp = min(img.GetSpacing())
    new_size = np.ceil((hi - lo) / sp).astype(int) + 1
    res = sitk.ResampleImageFilter()
    res.SetOutputOrigin(lo.tolist())
    res.SetOutputSpacing([sp] * 3)  # numeric: three axes
    res.SetOutputDirection(np.eye(3).flatten().tolist())
    res.SetSize([int(s) for s in new_size])
    res.SetInterpolator(sitk.sitkNearestNeighbor if is_label else sitk.sitkLinear)
    res.SetDefaultPixelValue(0 if is_label else float(_image_min(img)))
    return res.Execute(img)


def _image_min(img: sitk.Image) -> float:
    f = sitk.MinimumMaximumImageFilter()
    f.Execute(img)
    return f.GetMinimum()


# ----------------------------------------------------------------------------------------------
# Field of view and grey-scale
# ----------------------------------------------------------------------------------------------

def detect_padding_value(arr: np.ndarray, P: Params | None = None) -> float | None:
    """Constant value filling the corners of axial slices (outside the reconstructed cylinder): one value holding
    ``fov_padding.corner_share`` of the corners and at least ``min_fraction`` of the volume."""
    P = P or load_params()
    pad = P["fov_padding"]
    z = arr.shape[0]
    sl = arr[:: max(1, z // int(pad["slices_sampled"]))]
    k = int(pad["corner_voxels"])                 # the square read in each corner of a slice
    corners = np.concatenate([sl[:, :k, :k].ravel(), sl[:, :k, -k:].ravel(),
                              sl[:, -k:, :k].ravel(), sl[:, -k:, -k:].ravel()])
    vals, counts = np.unique(corners, return_counts=True)
    v = vals[np.argmax(counts)]
    if counts.max() < float(pad["corner_share"]) * corners.size:
        return None
    frac = float(np.mean(arr == v))
    return float(v) if frac >= float(pad["min_fraction"]) else None


def _smooth_hist(values: np.ndarray, lm: dict):
    lo, hi = np.percentile(values, [float(lm["hist_low_percentile"]), float(lm["hist_high_percentile"])])
    if hi <= lo:
        return None
    h, edges = np.histogram(values, bins=int(lm["hist_bins"]), range=(lo, hi))
    centers = 0.5 * (edges[:-1] + edges[1:])  # numeric: bin centres
    hs = ndimage.gaussian_filter1d(np.log1p(h.astype(float)), float(lm["hist_smooth_bins"]))
    return h, hs, centers, lo, hi


def intensity_landmarks(arr: np.ndarray, mask: np.ndarray | None = None, P: Params | None = None) -> dict:
    """Air peak, soft-tissue peak and the 99.5th percentile inside the field of view (``intensity_landmarks``: the
    histogram, the peaks' prominence and where in the grey range each peak may lie)."""
    P = P or load_params()
    lm = P["intensity_landmarks"]
    v = arr[mask] if mask is not None else arr.ravel()
    cap = int(lm["sample_max"])
    if v.size > cap:
        v = v[:: v.size // cap + 1]
    # the landmarks' own definitions: the 99.5th percentile ("p995") and the median
    out = {"air": None, "soft": None, "p995": float(np.percentile(v, 99.5)),  # numeric: the landmark's definition
           "p50": float(np.percentile(v, 50))}
    sh = _smooth_hist(v, lm)
    if sh is None:
        return out
    h, hs, centers, lo, hi = sh
    span = hi - lo
    peaks, props = signal.find_peaks(hs, prominence=float(lm["peak_prominence"]))
    if len(peaks) == 0:
        return out
    frac = h[peaks] / max(1, h.sum())
    air_top, air_share = float(lm["air_max_range_fraction"]), float(lm["air_min_share"])
    air_cands = [p for p, f in zip(peaks, frac) if centers[p] < lo + air_top * span and f > air_share]
    if air_cands:
        out["air"] = float(centers[min(air_cands)])
    floor = (out["air"] if out["air"] is not None else lo) + float(lm["soft_min_above_air_range_fraction"]) * span
    soft_cands = [p for p in peaks if floor < centers[p] < lo + float(lm["soft_max_range_fraction"]) * span]
    if soft_cands:
        best = max(soft_cands, key=lambda p: hs[p])
        out["soft"] = float(centers[best])
    return out


@dataclass
class IntensityInfo:
    landmarks: dict
    scale: float = 1.0
    offset: float = 0.0
    method: str = "none"
    padding_value: float | None = None
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"landmarks": self.landmarks, "scale": self.scale, "offset": self.offset,
                "method": self.method, "padding_value": self.padding_value,
                "warnings": self.warnings}


def standardize_intensity(arr: np.ndarray, reference: dict | None = None,
                          P: Params | None = None) -> tuple[np.ndarray, IntensityInfo]:
    """Map grey values linearly so that air and soft tissue land on the reference values (``intensity_standardisation``:
    the default reference, when a volume counts as HU already, how far apart its air and soft tissue must lie)."""
    P = P or load_params()
    st = P["intensity_standardisation"]
    hu_tolerance = float(st["already_hu_tolerance_hu"])
    ref = default_reference(P)
    if reference:
        ref.update({k: float(v) for k, v in reference.items() if v is not None})
    arr = arr.astype(np.float32, copy=False)
    pad = detect_padding_value(arr, P)
    mask = arr != pad if pad is not None else None
    if mask is not None:
        mask = ndimage.binary_erosion(mask, iterations=int(st["fov_erosion_voxels"]))
    lm = intensity_landmarks(arr, mask, P)
    info = IntensityInfo(landmarks=lm, padding_value=pad)
    air, soft = lm["air"], lm["soft"]
    if air is not None and soft is not None and soft - air > float(st["min_air_soft_gap_hu"]):
        if abs(air - ref["air"]) < hu_tolerance and abs(soft - ref["soft"]) < hu_tolerance:
            info.method = "already_hu"
        else:
            info.scale = (ref["soft"] - ref["air"]) / (soft - air)
            info.offset = ref["air"] - air * info.scale
            info.method = "air_soft_linear"
    elif soft is not None and ref.get("p995") is not None and lm["p995"] > soft:
        info.scale = (ref["p995"] - ref["soft"]) / (lm["p995"] - soft)
        info.offset = ref["soft"] - soft * info.scale
        info.method = "soft_p995_linear"
        info.warnings.append("air peak not found (small field of view?): scaled by soft tissue "
                             "and dense structures, check the result")
    else:
        info.method = "none"
        info.warnings.append("grey-scale landmarks not found: intensities left unchanged")
    out = arr * info.scale + info.offset if info.method.endswith("linear") else arr.copy()
    if pad is not None:
        out[arr == pad] = ref["air"]
    if not float(st["unusual_scale_min"]) < info.scale < float(st["unusual_scale_max"]):
        info.warnings.append(f"unusual grey-scale factor {info.scale:.2f}")
    return out.astype(np.float32), info


# ----------------------------------------------------------------------------------------------
# Spacing
# ----------------------------------------------------------------------------------------------

def resample(img: sitk.Image, spacing: float | tuple[float, float, float],
             is_label: bool = False, default_value: float | None = None) -> sitk.Image:
    if np.isscalar(spacing):
        spacing = (float(spacing),) * 3  # numeric: three axes
    old_sp = np.array(img.GetSpacing())
    old_size = np.array(img.GetSize())
    new_size = np.maximum(1, np.round(old_size * old_sp / np.array(spacing))).astype(int)
    res = sitk.ResampleImageFilter()
    res.SetOutputOrigin(img.GetOrigin())
    res.SetOutputDirection(img.GetDirection())
    res.SetOutputSpacing(list(spacing))
    res.SetSize([int(s) for s in new_size])
    res.SetInterpolator(sitk.sitkNearestNeighbor if is_label else sitk.sitkLinear)
    res.SetDefaultPixelValue(0 if is_label else
                             (default_value if default_value is not None else _image_min(img)))
    return res.Execute(img)


def resample_like(img: sitk.Image, reference: sitk.Image, is_label: bool = False,
                  default_value: float = 0.0) -> sitk.Image:
    return sitk.Resample(img, reference, sitk.Transform(),
                         sitk.sitkNearestNeighbor if is_label else sitk.sitkLinear,
                         default_value, img.GetPixelID())


# ----------------------------------------------------------------------------------------------
# Whole-volume preparation
# ----------------------------------------------------------------------------------------------

@dataclass
class Prepared:
    image: sitk.Image                 # LPS, standardised grey-scale, float32
    info: dict


def prepare_volume(img: sitk.Image, reference: dict | None = None,
                   min_spacing: float | None = None, target_spacing: float | None = None,
                   standardize: bool = True, P: Params | None = None) -> Prepared:
    """Orientation, grey-scale and (optionally) spacing.  ``min_spacing``: volumes with finer voxels
    are resampled to ``target_spacing`` (None = keep the native spacing); both are the caller's - the import of a
    training set takes them from ``training_grid``."""
    P = P or load_params()
    info: dict = {"input_spacing": list(img.GetSpacing()), "input_size": list(img.GetSize()),
                  "warnings": []}
    img = sitk.Cast(img, sitk.sitkFloat32)
    img, w = to_lps(img)
    info["warnings"] += w
    arr = sitk.GetArrayFromImage(img)
    if standardize:
        arr, iinfo = standardize_intensity(arr, reference, P)
        info["intensity"] = iinfo.as_dict()
        info["warnings"] += iinfo.warnings
    out = array_to_image(arr.astype(np.float32), img)
    if min_spacing is not None and target_spacing is not None and min(out.GetSpacing()) < min_spacing:
        out = resample(out, target_spacing, default_value=(reference or default_reference(P))["air"])
        info["resampled_to"] = target_spacing
    info["spacing"] = list(out.GetSpacing())
    info["size"] = list(out.GetSize())
    return Prepared(out, info)


def prepare_labels(lbl: sitk.Image, reference: sitk.Image) -> sitk.Image:
    """Label map onto the grid of an already prepared image."""
    lbl, _ = to_lps(sitk.Cast(lbl, sitk.sitkUInt8), is_label=True)
    same = (lbl.GetSize() == reference.GetSize()  # numeric: tolerances of the same grid (spacing, origin, direction)
            and np.allclose(lbl.GetSpacing(), reference.GetSpacing(), atol=1e-4)  # numeric: the same grid
            and np.allclose(lbl.GetOrigin(), reference.GetOrigin(), atol=1e-3)
            and np.allclose(lbl.GetDirection(), reference.GetDirection(), atol=1e-4))  # numeric: the same grid
    return lbl if same else resample_like(lbl, reference, is_label=True)


# ----------------------------------------------------------------------------------------------
# Anatomical orientation check (on FDI-coded labels)
# ----------------------------------------------------------------------------------------------

def _centroid(lbl: np.ndarray, values, img: sitk.Image, max_points: int):
    m = np.isin(lbl, list(values))
    if not m.any():
        return None
    idx = np.argwhere(m)
    if len(idx) > max_points:
        idx = idx[:: len(idx) // max_points + 1]
    return zyx_to_world(img, idx).mean(0)


def check_label_orientation(lbl: np.ndarray, img: sitk.Image, P: Params | None = None,
                            basis: dict | None = None) -> dict:
    """Which patient axes look flipped, judged by anatomy.  ``None`` = not enough labels.  ``basis`` (a dict, filled
    when given): what decided up-down - both jaws (``si: "jaws"``) or, with one jaw, the enamel vote (``"enamel"``:
    its numbers are protective)."""
    P = P or load_params()
    left = [L.CANAL_LEFT, L.SINUS_LEFT] + [v for v in L.PERMANENT_FDI if L.side_of(v) == "left"]
    right = [L.CANAL_RIGHT, L.SINUS_RIGHT] + [v for v in L.PERMANENT_FDI if L.side_of(v) == "right"]
    upper = [L.MAXILLA] + [v for v in L.PERMANENT_FDI if L.jaw_of(v) == "upper"]
    lower = [L.MANDIBLE] + [v for v in L.PERMANENT_FDI if L.jaw_of(v) == "lower"]
    ap = P["orientation_ap_teeth"]                # the teeth that stand for front and back (FDI positions)
    front = [v for v in L.PERMANENT_FDI if L.position(v) in ap["front_positions"]]
    back = [v for v in L.PERMANENT_FDI if L.position(v) in ap["back_positions"]]
    res: dict = {}
    most = int(P["orientation_centroid_points"])
    cl, cr = _centroid(lbl, left, img, most), _centroid(lbl, right, img, most)
    res["lr_flipped"] = None if cl is None or cr is None else bool(cl[0] < cr[0])
    cu, cd = _centroid(lbl, upper, img, most), _centroid(lbl, lower, img, most)
    both = cu is not None and cd is not None
    res["si_flipped"] = bool(cu[2] < cd[2]) if both \
        else _enamel_vote(lbl, img, P)            # one jaw only (e.g. a cropped lower-jaw volume)
    if basis is not None:
        basis["si"] = "jaws" if both else "enamel"
    cf, cb = _centroid(lbl, front, img, most), _centroid(lbl, back, img, most)
    res["ap_flipped"] = None if cf is None or cb is None else bool(cf[1] > cb[1])
    return res


def _enamel_vote(lbl: np.ndarray, img: sitk.Image, P: Params) -> bool | None:
    """Up-down from the teeth themselves: enamel, the densest part of a tooth (``orientation_enamel_sampling``: its
    densest voxels), sits on the occlusal side - above the root for lower teeth, below it for upper teeth.  Majority of
    up to ``teeth_max`` posterior-first teeth; ``None`` when the vote is not clear (``orientation_enamel_vote``: the
    share of votes either way and the fewest votes - protective, a larger number leaves more studies undecided)."""
    vote, smp = P["orientation_enamel_vote"], P["orientation_enamel_sampling"]
    share = float(vote["share"])
    hu = sitk.GetArrayViewFromImage(img)
    D = np.array(img.GetDirection()).reshape(3, 3)
    z_up = 1.0 if D[2, 2] >= 0 else -1.0  # numeric: sign; +z index = superior in an LPS-oriented grid
    objs = ndimage.find_objects(lbl)
    teeth = sorted((v for v in L.PERMANENT_FDI if v - 1 < len(objs) and objs[v - 1] is not None),
                   key=lambda f: -L.position(f))[:int(smp["teeth_max"])]
    votes = []
    for f in teeth:
        box = objs[f - 1]
        m = lbl[box] == f
        if m.sum() < int(smp["tooth_min_voxels"]):
            continue
        zz = np.nonzero(m)[0].astype(float)
        vals = np.asarray(hu[box])[m]
        dense = vals >= np.percentile(vals, float(smp["dense_percentile"]))
        enamel_up = (zz[dense].mean() - zz.mean()) * z_up > 0
        votes.append(enamel_up == (L.jaw_of(f) == "lower"))
    if len(votes) < int(vote["min_votes"]):
        return None
    agree = float(np.mean(votes))
    return False if agree >= share else True if agree <= 1 - share else None


def flip_axes(arr: np.ndarray, flips: dict) -> np.ndarray:
    """Flip a (z, y, x) array of an LPS volume according to ``check_label_orientation``."""
    out = arr
    if flips.get("lr_flipped"):
        out = out[:, :, ::-1]
    if flips.get("ap_flipped"):
        out = out[:, ::-1, :]
    if flips.get("si_flipped"):
        out = out[::-1, :, :]
    return np.ascontiguousarray(out)
