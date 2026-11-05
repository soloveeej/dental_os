"""Pixel <-> millimetre conversion — the ONLY place where image coordinates become model coordinates.

Pixel coordinates are continuous: (0, 0) is the top-left corner of the image, the centre of pixel
(column i, row j) is (i + 0.5, j + 0.5), u grows to the right and v grows downwards.
Model coordinates are millimetres of the mid-sagittal plane: x forward (towards the face), y up.

* The profile always faces right in model coordinates; an image whose profile faces left is mirrored
  here (``mirrored=True``), never anywhere else.
* Pixel spacing is kept separately for columns (x) and rows (y): DICOM PixelSpacing is
  [row spacing (vertical), column spacing (horizontal)], so spacing_x = PixelSpacing[1].
  Some cephalostats magnify differently along the two axes (decision of 30.10).
* Without an absolute scale (``scale: none``) coordinates are in relative units (x = u, y = -v * aspect):
  angles and ratios stay correct when the pixel aspect is known; millimetre measures are hidden upstream.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PixelFrame:
    width_px: float
    height_px: float
    spacing_x_mm: float | None = None      # mm per pixel along columns (x), mid-sagittal plane
    spacing_y_mm: float | None = None      # mm per pixel along rows (y), mid-sagittal plane
    mirrored: bool = False                 # True: the profile faces left in the file
    aspect_y_over_x: float = 1.0           # used only when there is no absolute scale

    @property
    def absolute(self) -> bool:
        return self.spacing_x_mm is not None and self.spacing_y_mm is not None

    @classmethod
    def from_dicom_pixel_spacing(cls, width_px, height_px, pixel_spacing, mirrored=False) -> "PixelFrame":
        """pixel_spacing = DICOM (row spacing, column spacing), already in the mid-sagittal plane."""
        row, col = float(pixel_spacing[0]), float(pixel_spacing[1])
        return cls(width_px, height_px, spacing_x_mm=col, spacing_y_mm=row, mirrored=mirrored)

    def _sx_sy(self) -> tuple[float, float]:
        if self.absolute:
            return float(self.spacing_x_mm), float(self.spacing_y_mm)
        return 1.0, float(self.aspect_y_over_x)

    def to_model(self, uv) -> np.ndarray:
        """Pixels (..., 2) -> model coordinates (..., 2): mm when the scale is absolute."""
        uv = np.asarray(uv, dtype=float)
        sx, sy = self._sx_sy()
        u = uv[..., 0]
        if self.mirrored:
            u = self.width_px - u
        return np.stack([u * sx, -uv[..., 1] * sy], axis=-1)

    def to_pixels(self, xy) -> np.ndarray:
        """Inverse of to_model."""
        xy = np.asarray(xy, dtype=float)
        sx, sy = self._sx_sy()
        u = xy[..., 0] / sx
        if self.mirrored:
            u = self.width_px - u
        return np.stack([u, -xy[..., 1] / sy], axis=-1)
