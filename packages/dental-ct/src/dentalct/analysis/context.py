"""Volume + label map with the cached derived data every analysis module needs."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from .. import labels as L
from ..io import index_to_world_matrix, world_to_zyx, zyx_to_world
from ..params import Params, load_params
from .status import Resolution, resolution

LUT_SIZE = 256                   # label values are uint8


@dataclass
class Case:
    image: sitk.Image            # grey scale (HU-like), LPS
    labels: sitk.Image           # FDI-coded, same grid
    case_id: str = "case"
    params: Params | None = None             # configs/thresholds.yaml (default: the package configuration)
    # voxel of the original scan for the resolution limit: "image" = the image is the scan itself (not
    # resampled), a number = the original voxel, None = unknown (resampled, original voxel not known)
    native_voxel_mm: float | str | None = "image"
    _cache: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        if self.image.GetSize() != self.labels.GetSize():
            raise ValueError("image and label map must share the grid "
                             f"({self.image.GetSize()} vs {self.labels.GetSize()})")
        if self.params is None:
            self.params = load_params()

    @property
    def P(self) -> Params:
        return self.params

    @cached_property
    def inside(self) -> float:
        """A sampled point is inside a structure from this linearly interpolated mask value on
        (``mask_inside_fraction``)."""
        P = self.P
        return float(P["mask_inside_fraction"])

    @cached_property
    def res(self) -> Resolution:
        """Resolution limit of this case (R-MEAS-02)."""
        native = float(self.spacing_zyx.max()) if self.native_voxel_mm == "image" else self.native_voxel_mm
        return resolution(self.P, float(self.spacing_zyx.max()), native)

    # ------------------------------------------------------------------ arrays
    @cached_property
    def hu(self) -> np.ndarray:
        return sitk.GetArrayFromImage(self.image).astype(np.float32)

    @cached_property
    def raw_lbl(self) -> np.ndarray:
        """The label map as given (v2: with pulp and the small canals)."""
        return sitk.GetArrayFromImage(self.labels).astype(np.uint8)

    @cached_property
    def lbl(self) -> np.ndarray:
        """v1 view used by every measurement: pulp is part of its tooth, the small canals part of
        the jaw - so the geometry is the same whichever model made the map."""
        return L.to_v1(self.raw_lbl)

    @cached_property
    def pulp_mm3(self) -> dict[int, float]:
        """Pulp volume per tooth (FDI -> mm3); empty for v1 maps."""
        vals, counts = np.unique(self.raw_lbl, return_counts=True)
        return {int(v) - L.PULP_OFFSET: round(float(c) * self.voxel_mm3, 1)
                for v, c in zip(vals, counts) if L.is_pulp(v)}

    @cached_property
    def has_pulp_labels(self) -> bool:
        return bool(self.pulp_mm3)

    @cached_property
    def spacing_zyx(self) -> np.ndarray:
        return np.array(self.image.GetSpacing(), dtype=float)[::-1]

    @cached_property
    def voxel_mm3(self) -> float:
        return float(np.prod(self.spacing_zyx))

    @cached_property
    def M(self) -> np.ndarray:
        return index_to_world_matrix(self.image)

    @cached_property
    def present(self) -> list[int]:
        return [int(v) for v in np.unique(self.lbl) if v]

    @cached_property
    def teeth(self) -> list[int]:
        return [v for v in self.present if L.is_tooth(v)]

    @cached_property
    def objects(self):
        return ndimage.find_objects(self.lbl)

    def bbox(self, value: int, pad_mm: float = 0.0):
        if value - 1 >= len(self.objects) or self.objects[value - 1] is None:
            return None
        sl = self.objects[value - 1]
        pad = np.ceil(pad_mm / self.spacing_zyx).astype(int)
        return tuple(slice(max(0, s.start - p), min(n, s.stop + p))
                     for s, p, n in zip(sl, pad, self.lbl.shape))

    def union_bbox(self, values, pad_mm: float = 0.0):
        boxes = [self.bbox(v, pad_mm) for v in values]
        boxes = [b for b in boxes if b is not None]
        if not boxes:
            return None
        return tuple(slice(min(b[i].start for b in boxes), max(b[i].stop for b in boxes))
                     for i in range(3))

    # ------------------------------------------------------------------ masks
    def mask(self, values) -> np.ndarray:
        key = ("mask", tuple(sorted(values)) if not np.isscalar(values) else (int(values),))
        if key not in self._cache:
            self._cache[key] = np.isin(self.lbl, key[1])
        return self._cache[key]

    @property
    def bone(self) -> np.ndarray:
        return self.mask(L.JAWBONES)

    def dist_to(self, values) -> np.ndarray:
        """Distance (mm) from every voxel to the structure (0 inside), cached."""
        key = ("dist", tuple(sorted(values)) if not np.isscalar(values) else (int(values),))
        if key not in self._cache:
            m = self.mask(key[1])
            if not m.any():
                self._cache[key] = None
            else:
                self._cache[key] = ndimage.distance_transform_edt(~m, sampling=self.spacing_zyx
                                                                  ).astype(np.float32)
        return self._cache[key]

    # ------------------------------------------------------------------ coordinates
    def to_world(self, zyx) -> np.ndarray:
        return zyx_to_world(self.image, zyx)

    def to_index(self, pts) -> np.ndarray:
        return world_to_zyx(self.image, pts)

    def points(self, mask: np.ndarray, offset=(0, 0, 0), max_points: int | None = None) -> np.ndarray:
        idx = np.argwhere(mask)
        if max_points and len(idx) > max_points:
            idx = idx[:: len(idx) // max_points + 1]
        return self.to_world(idx + np.asarray(offset))

    def sample(self, arr: np.ndarray, pts: np.ndarray, order: int = 1, cval: float = 0.0) -> np.ndarray:
        zyx = self.to_index(pts)
        return ndimage.map_coordinates(arr, zyx.T, order=order, mode="constant", cval=cval)

    def sample_mask(self, values, pts: np.ndarray) -> np.ndarray:
        """Linearly interpolated membership (0..1) of world points in a structure, read straight
        from the label map (no per-structure float volumes are kept in memory)."""
        vals = np.atleast_1d(np.asarray(values, dtype=np.int64))
        lut = np.zeros(LUT_SIZE, dtype=np.float32)
        lut[vals[(vals >= 0) & (vals < LUT_SIZE)]] = 1.0  # numeric: a value of the table is in or out
        zyx = self.to_index(np.atleast_2d(pts))
        base = np.floor(zyx).astype(np.int64)
        frac = zyx - base
        shape = np.array(self.lbl.shape)
        out = np.zeros(len(zyx), dtype=np.float32)
        for dz in (0, 1):
            for dy in (0, 1):
                for dx in (0, 1):
                    c = base + np.array([dz, dy, dx])
                    ok = np.all((c >= 0) & (c < shape), axis=1)
                    w = ((frac[:, 0] if dz else 1 - frac[:, 0]) *
                         (frac[:, 1] if dy else 1 - frac[:, 1]) *
                         (frac[:, 2] if dx else 1 - frac[:, 2]))
                    lab = np.zeros(len(zyx), dtype=np.int64)
                    lab[ok] = self.lbl[c[ok, 0], c[ok, 1], c[ok, 2]]
                    out += w * lut[lab]
        return out

    def tooth_points(self, fdi: int) -> np.ndarray:
        """World coordinates of all voxels of a tooth (cached)."""
        key = ("tpts", int(fdi))
        if key not in self._cache:
            box = self.bbox(fdi)
            if box is None:
                self._cache[key] = np.zeros((0, 3))  # numeric: no point (three coordinates each)
            else:
                off = np.array([s.start for s in box])
                self._cache[key] = self.to_world(np.argwhere(self.lbl[box] == fdi) + off)
        return self._cache[key]

    def value_at(self, pts: np.ndarray) -> np.ndarray:
        """Label value at the nearest voxel of each world point (0 outside the volume)."""
        zyx = np.round(self.to_index(pts)).astype(int)
        ok = np.all((zyx >= 0) & (zyx < np.array(self.lbl.shape)), axis=1)
        out = np.zeros(len(zyx), dtype=np.uint8)
        out[ok] = self.lbl[zyx[ok, 0], zyx[ok, 1], zyx[ok, 2]]
        return out

    # ------------------------------------------------------------------ grey-scale references
    @cached_property
    def grey(self) -> dict:
        """Patient-specific grey levels: soft tissue, cancellous/cortical bone, dentine, enamel."""
        out = {}
        ref = self.P["grey_reference"]
        hu = self.hu
        bone = self.bone
        peel = int(ref["core_erosion_voxels"])         # the surface voxels peeled off before a median
        if bone.any():
            inner = ndimage.binary_erosion(bone, iterations=peel)
            out["bone_inner"] = float(np.median(hu[inner])) if inner.any() else float(np.median(hu[bone]))
            out["bone_p90"] = float(np.percentile(hu[bone], ref["bone_percentile"]))
        teeth = self.mask(L.PERMANENT_FDI + L.DECIDUOUS_FDI)
        if teeth.any():
            core = ndimage.binary_erosion(teeth, iterations=peel)
            out["tooth_p50"] = float(np.median(hu[core])) if core.any() else float(np.median(hu[teeth]))
            out["tooth_p95"] = float(np.percentile(hu[teeth], ref["tooth_percentile"]))
        lo, hi = ref["soft_window"]
        soft = (self.lbl == 0) & (hu > lo) & (hu < hi)
        out["soft"] = float(np.median(hu[soft])) if soft.any() else 0.0
        return out
