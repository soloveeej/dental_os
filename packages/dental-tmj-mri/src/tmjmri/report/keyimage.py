"""Key images (stage R, part 3; ADR-0023): a key slice shown on its original voxel grid with the
overlay of its evidence, so the clinician can confirm or reject a finding from what it was
measured on (answers 2026-10-29: «зріз із накладеною розміткою … щоб лікар за 10 секунд
підтвердив або відхилив»).

What the image shows and how:

* **The original pixels.** No resampling: the slice is cropped and enlarged by whole numbers
  (nearest neighbour), so every voxel stays a visible block; only the grey levels are scaled
  for display (1st–99th percentile of the crop — a display setting, not a measurement).
* **One display convention for every joint.** A sagittal slice is shown with the patient's
  front on the left and the top up — with the face to the left, 11:30 is anterior, as the
  clock of the report (ADR-0001); a coronal or axial slice in the radiological convention
  (the patient's right on the viewer's left; axial: the front up). The slice is only flipped
  or transposed to get there, never resampled.
* **The overlay where it was measured.** Every point, line and contour is given in patient
  coordinates (LPS, mm) and mapped to the slice through the slice's own geometry (position,
  orientation, pixel size); an element that lies off the slice's plane (farther than half the
  spacing between slice centres) is not drawn but named, so nothing from another slice is
  ever drawn on this one (risk: an overlay misaligned with the slice).
* **The side on every image** (risk R1): a badge «R» or «L» in the corner, and the patient's
  directions at the edges (A/P, S/I; R/L on coronal and axial slices), a 10 mm scale bar, and
  «SYNTHETIC» on invented images (prompt section 14). No other text: the legend, in the words
  of the glossary, is under the image in the report.
* **The badge is the side of the pixels.** The badge is the joint's side, and before an image
  is made that side must be the side the inventory gives the slice's series — for one series
  that holds both joints (two sagittal slabs), the side of the slab the slice lies in. A
  series of the other joint, a series whose side is unknown or in conflict, or one image with
  both joints in it gets no image (prompt section 5: a side error is a critical defect).
* **A slice is a slice, however it was stored** (ADR-0024): a classic image, or a frame of an
  enhanced (multi-frame) MR image with the geometry, rescaling and laterality of its own
  per-frame functional groups (else the shared ones); the slices of a series, from any mix of
  files, are ordered along their normal. The slice's own laterality tag, when it names R or
  L, must be the joint's side as well.
* **The joint, not the head.** With the landmarks of the temporal bone the image is cropped to
  the joint box of ADR-0009 (50 mm anterior-posterior and superior-inferior, 40 mm
  left-right) around its centre (``deid.crop.temporal_anchor``), else around the condylar
  centre; without either, the whole slice.

The PNG is identified by the SHA-256 of its pixels (``content_sha256``), not of its bytes, so
the identity does not depend on the compressor; the file is named by it.
"""

from __future__ import annotations

import hashlib
import io
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from ..deid.crop import TMJ_BOX_MM, temporal_anchor

# What an overlay may hold (the findings schema repeats these names).
POINTS = ("condyle_centre", "condyle_apex", "fossa_roof", "eminence_apex", "eminence_base", "pb_junction",
          "shaefer_reference_point")
LINES = ("reference_12", "pb_line")
CONTOURS = ("condyle", "disc", "effusion", "temporal_bone")
METHODS = ("condyle_centre_vertical", "eminence_slope_perpendicular", "frankfort_perpendicular")

# Screen axes in LPS: (to the right, downwards). Sagittal: the posterior to the right, so the
# front is on the left (ADR-0001); coronal and axial: the patient's left to the right
# (radiological), axial with the front up.
SCREEN = {
    "sagittal": (np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, -1.0])),
    "coronal": (np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, -1.0])),
    "axial": (np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])),
}
# The patient letters at the screen's left, right, top and bottom edges.
EDGE_LETTERS = {"sagittal": ("A", "P", "S", "I"), "coronal": ("R", "L", "S", "I"), "axial": ("R", "L", "A", "P")}
# The joint box (ADR-0009) along the patient axis each screen axis follows: x 40, y 50, z 50 mm.
BOX_BY_AXIS = dict(zip("xyz", TMJ_BOX_MM))

TARGET_PX = 512                       # the longer side of the shown crop, about (display)
MAX_SCALE = 8
COLOURS = {
    "condyle_centre": (255, 214, 0), "condyle_apex": (255, 214, 0), "fossa_roof": (0, 200, 255),
    "eminence_apex": (0, 200, 255), "eminence_base": (0, 200, 255), "pb_junction": (255, 64, 64),
    "shaefer_reference_point": (255, 0, 255),
    "reference_12:condyle_centre_vertical": (255, 214, 0), "reference_12:eminence_slope_perpendicular": (0, 200, 255),
    "reference_12:frankfort_perpendicular": (255, 255, 255), "pb_line": (255, 64, 64),
    "condyle": (255, 214, 0), "disc": (255, 140, 0), "effusion": (80, 160, 255), "temporal_bone": (0, 200, 255),
}
MARKERS = {"condyle_centre": "plus", "condyle_apex": "triangle", "fossa_roof": "square", "eminence_apex": "triangle_down",
           "eminence_base": "circle", "pb_junction": "diamond", "shaefer_reference_point": "cross"}


class KeyImageError(ValueError):
    """The slice cannot be shown (no pixels, an unknown slice, an inconsistent series), or its
    overlay does not fit it (exit 1)."""


class SideConflict(KeyImageError):
    """The joint's side cannot be confirmed as the side of the slice's series (prompt section 5:
    a side error is a critical defect): no image is made (exit 2, as a side conflict of the
    inventory)."""


class KeyImagesRefused(RuntimeError):
    """Key images are part of the analysis: findings with a review history get none (exit 5)."""


# ---------------------------------------------------------------------------------- geometry

@dataclass(frozen=True)
class SliceGeometry:
    """One slice in patient coordinates (DICOM conventions, LPS mm)."""

    ipp: np.ndarray                        # centre of the first pixel (row 0, column 0)
    row_dir: np.ndarray                    # along a row: increasing column index (IOP, first three)
    col_dir: np.ndarray                    # down a column: increasing row index (IOP, last three)
    spacing: tuple[float, float] | None    # (between rows, between columns), mm; None = unknown
    plane_tolerance_mm: float | None       # half the spacing between slice centres (None = unknown)

    @property
    def normal(self) -> np.ndarray:
        return np.cross(self.row_dir, self.col_dir)

    @property
    def plane(self) -> str:
        """sagittal, coronal or axial: the patient axis the slice normal is closest to."""
        return ("sagittal", "coronal", "axial")[int(np.argmax(np.abs(self.normal)))]

    def to_pixel(self, point: Sequence[float]) -> tuple[float, float, float]:
        """(row, column, distance from the plane in mm) of a patient point."""
        if self.spacing is None:
            raise KeyImageError("the pixel size is unknown: no patient point can be placed on the slice")
        d = np.asarray(point, dtype=float) - self.ipp
        return float(d @ self.col_dir) / self.spacing[0], float(d @ self.row_dir) / self.spacing[1], float(d @ self.normal)


@dataclass(frozen=True)
class Display:
    """How the stored slice is turned to the display convention: transposed and/or flipped."""

    plane: str
    transpose: bool
    flip_h: bool
    flip_v: bool

    @classmethod
    def for_slice(cls, geom: SliceGeometry) -> "Display":
        plane = geom.plane
        right, down = SCREEN[plane]
        transpose = abs(float(geom.col_dir @ right)) > abs(float(geom.row_dir @ right))
        horiz, vert = (geom.col_dir, geom.row_dir) if transpose else (geom.row_dir, geom.col_dir)
        return cls(plane, transpose, float(horiz @ right) < 0, float(vert @ down) < 0)

    def array(self, a: np.ndarray) -> np.ndarray:
        b = a.T if self.transpose else a
        if self.flip_v:
            b = b[::-1, :]
        if self.flip_h:
            b = b[:, ::-1]
        return b

    def point(self, row: float, col: float, shape: tuple[int, int]) -> tuple[float, float]:
        """(x, y) on the displayed array of a stored (row, column); shape is the stored shape."""
        y, x = (col, row) if self.transpose else (row, col)
        h, w = (shape[1], shape[0]) if self.transpose else shape
        if self.flip_v:
            y = h - 1 - y
        if self.flip_h:
            x = w - 1 - x
        return x, y

    def spacing_xy(self, spacing: tuple[float, float]) -> tuple[float, float]:
        """mm per displayed pixel, (horizontal, vertical)."""
        return (spacing[0], spacing[1]) if self.transpose else (spacing[1], spacing[0])


def _axis_letter(direction: np.ndarray) -> str:
    return "xyz"[int(np.argmax(np.abs(direction)))]


# ---------------------------------------------------------------------------------- the font

# A 5 x 7 bitmap font for the few letters an image carries (no font file, the same pixels
# everywhere).
_GLYPHS = {
    "A": ".###.#...##...#######...##...##...#", "C": ".###.#...##....#....#....#...#.###.",
    "E": "######....#....####.#....#....#####", "H": "#...##...##...#######...##...##...#",
    "I": ".###...#....#....#....#....#...###.", "L": "#....#....#....#....#....#....#####",
    "N": "#...###..##.#.##..###...##...##...#", "P": "####.#...##...#####.#....#....#....",
    "R": "####.#...##...#####.#.#..#..#.#...#", "S": ".#####....#.....###.....#....#####.",
    "T": "#####..#....#....#....#....#....#..", "Y": "#...##...#.#.#...#....#....#....#..",
    "0": ".###.#...##..###.#.###..##...#.###.", "1": "..#...##....#....#....#....#...###.",
    "m": "..........##.#.#.#.##.#.##.#.##.#.#", " ": "." * 35,
}


def _text_size(text: str, scale: int) -> tuple[int, int]:
    return (6 * len(text) - 1) * scale, 7 * scale


def _draw_text(draw, x: int, y: int, text: str, scale: int, fill, box=None, pad: int = 0) -> None:
    w, h = _text_size(text, scale)
    if box is not None:
        draw.rectangle([x - pad, y - pad, x + w + pad - 1, y + h + pad - 1], fill=box)
    for i, ch in enumerate(text):
        glyph = _GLYPHS[ch]
        for r in range(7):
            for c in range(5):
                if glyph[r * 5 + c] == "#":
                    x0, y0 = x + (i * 6 + c) * scale, y + r * scale
                    draw.rectangle([x0, y0, x0 + scale - 1, y0 + scale - 1], fill=fill)


# ---------------------------------------------------------------------------------- rendering

@dataclass
class KeyImage:
    png: bytes
    content_sha256: str
    width: int
    height: int
    plane: str
    drawn: list[str] = field(default_factory=list)            # overlay elements on the image
    not_drawn: list[tuple[str, str]] = field(default_factory=list)   # (element, why)
    marks: dict[str, list[tuple[float, float]]] = field(default_factory=dict)  # canvas positions

    @property
    def file_name(self) -> str:
        return f"{self.content_sha256}.png"


def content_sha256(img) -> str:
    """SHA-256 of an image's pixels (mode, size, RGB bytes): its identity, whatever the PNG
    compressor made of it."""
    rgb = img.convert("RGB")
    head = b"RGB" + struct.pack(">II", rgb.width, rgb.height)
    return hashlib.sha256(head + rgb.tobytes()).hexdigest()


def png_content_sha256(data: bytes) -> str:
    from PIL import Image

    with Image.open(io.BytesIO(data)) as img:
        img.load()
        return content_sha256(img)


def verified_png(data: bytes, name: str) -> bytes | None:
    """The PNG a page shows for the file named ``name`` (``<sha256 of the pixels>.png``): its
    decoded RGB pixels, checked against the name and encoded again with nothing but IHDR, IDAT
    and IEND - or None when they are other pixels or no image. A page never embeds the file's
    own bytes: an orientation chunk, a second frame (APNG), an alpha channel, a gamma chunk or a
    text chunk would show the browser something other than what was checked (independent review
    of 2026-11-18, D-02). An ImportError (Pillow missing) is raised, not taken for a change."""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as img:
            # one PNG image, as key-images writes it: another format under the name, or an animation
            # (APNG), is a changed file (ADR-0023, decision 9)
            if img.format != "PNG" or getattr(img, "is_animated", False):
                return None
            img.load()
            rgb = img.convert("RGB")
    except ImportError:                 # Pillow missing: an installation error, not a changed image
        raise
    except Exception:  # noqa: BLE001 - not an image at all
        return None
    if content_sha256(rgb) != name.removesuffix(".png"):
        return None
    buf = io.BytesIO()
    rgb.save(buf, format="PNG", optimize=False, compress_level=6)
    return buf.getvalue()


def _element_name(kind: str, el: Mapping[str, Any]) -> str:
    return f"reference_12:{el.get('method')}" if kind == "lines" and el.get("name") == "reference_12" else el["name"]


def _anchor(overlay: Mapping[str, Any]) -> np.ndarray | None:
    pts = {p["name"]: p["lps_mm"] for p in overlay.get("points", [])}
    if "fossa_roof" in pts and "eminence_apex" in pts:
        return temporal_anchor(pts["fossa_roof"], pts["eminence_apex"])
    if "condyle_centre" in pts:
        return np.asarray(pts["condyle_centre"], dtype=float)
    return None


def _labels(W: int, H: int, side: str, plane: str, mm_xy: tuple[float, float] | None, sx: int,
            synthetic: bool) -> list[tuple]:
    """What is drawn over the image, in order: the side, the patient's directions, the 10 mm
    bar and its label, the synthetic label - ("text", x, y, text, scale, colour, pad) and
    ("bar", x0, y0, x1, y1). The overlay is checked against their boxes before it is drawn."""
    s_big, s_small = 4, 2
    out: list[tuple] = [("text", 8, 8, side, s_big, (255, 255, 255), 6)]
    left, right_l, top, bottom = EDGE_LETTERS[plane]
    tw, th = _text_size("A", s_small)
    for letter, (x, y) in ((left, (4, H // 2 - th // 2)), (right_l, (W - tw - 4, H // 2 - th // 2)),
                           (top, (W // 2 - tw // 2, 4)), (bottom, (W // 2 - tw // 2, H - th - 4))):
        out.append(("text", x, y, letter, s_small, (255, 255, 255), 2))
    if mm_xy is not None:
        bar = 10.0 / mm_xy[0] * sx
        if bar < W - 24:
            bx1, by = W - 12, H - 14
            out.append(("bar", bx1 - bar, by, bx1, by + 3))
            lw, lh = _text_size("10 mm", s_small)
            out.append(("text", int(bx1 - lw), by - lh - 4, "10 mm", s_small, (255, 255, 255), 2))
    if synthetic:
        lw, lh = _text_size("SYNTHETIC", s_small)
        out.append(("text", W - lw - 8, 8, "SYNTHETIC", s_small, (255, 214, 0), 3))
    return out


def _label_box(op: tuple) -> tuple[float, float, float, float]:
    """The pixels a label covers: (x0, y0, x1, y1), inclusive."""
    if op[0] == "bar":
        return tuple(float(v) for v in op[1:])
    _, x, y, text, scale, _, pad = op
    w, h = _text_size(text, scale)
    return x - pad, y - pad, x + w + pad - 1, y + h + pad - 1


def _under_label(kind: str, pts: list[tuple[float, float]], boxes: list[tuple[float, float, float, float]]) -> bool:
    """Whether a label drawn over the image would cover part of an overlay element: a marker
    (it reaches 7 pixels around its point) or any point along a line or a contour (2 pixels
    wide). Such an element is named, never reported as drawn (review of 2026-11-18, D-14)."""
    def hit(x: float, y: float, m: float) -> bool:
        return any(x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m for x0, y0, x1, y1 in boxes)

    if kind == "points":
        return hit(pts[0][0], pts[0][1], 7.0)
    ring = pts + [pts[0]] if kind == "contours" else pts
    for (ax, ay), (bx, by) in zip(ring, ring[1:]):
        n = max(1, int(np.ceil(max(abs(bx - ax), abs(by - ay)))))
        if any(hit(ax + (bx - ax) * t, ay + (by - ay) * t, 1.0) for t in np.linspace(0.0, 1.0, n + 1)):
            return True
    return False


def render_key_image(pixels: np.ndarray, geom: SliceGeometry, overlay: Mapping[str, Any] | None, side: str,
                     synthetic: bool = False) -> KeyImage:
    """The key image of one slice: the display convention, the crop to the joint, the overlay
    mapped through the slice geometry (off-plane elements named, not drawn), the side, the
    patient's directions and the scale."""
    from PIL import Image, ImageDraw

    if side not in ("R", "L"):
        raise KeyImageError("a key image needs the joint's side (R or L)")
    a = np.asarray(pixels, dtype=float)
    if a.ndim != 2 or a.size == 0:
        raise KeyImageError("a key image needs one 2D slice")
    if not np.isfinite(a).all():
        # one value that is not a number blanks the whole picture (a rescale slope "NaN"): an
        # image that shows nothing is never made (review of 2026-11-18, D-13)
        raise KeyImageError("the slice holds values that are not finite numbers (a rescale slope or intercept that "
                            "is not a number): no key image is made")
    overlay = overlay or {}
    disp = Display.for_slice(geom)
    shown = disp.array(a)
    h, w = shown.shape
    not_drawn: list[tuple[str, str]] = []

    def place(p) -> tuple[tuple[float, float] | None, str | None]:
        """(x, y) on the displayed slice, or None and why not."""
        r, c, dist = geom.to_pixel(p)
        if geom.plane_tolerance_mm is None:
            return None, "plane_tolerance_unknown"    # nothing says how far the slice reaches (D-12)
        if abs(dist) > geom.plane_tolerance_mm:
            return None, "off_slice"
        return disp.point(r, c, a.shape), None

    # the crop: the joint box around the temporal-bone anchor (or the condylar centre)
    x0, y0, x1, y1 = 0, 0, w, h
    mm_xy = disp.spacing_xy(geom.spacing) if geom.spacing else None
    anchor = _anchor(overlay) if geom.spacing else None
    if anchor is not None:
        r, c, dist = geom.to_pixel(anchor)
        if geom.plane_tolerance_mm is not None and abs(dist) <= max(geom.plane_tolerance_mm, BOX_BY_AXIS["x"] / 2):
            ax, ay = disp.point(r, c, a.shape)
            right, down = SCREEN[disp.plane]
            half_x = BOX_BY_AXIS[_axis_letter(right)] / 2 / mm_xy[0]
            half_y = BOX_BY_AXIS[_axis_letter(down)] / 2 / mm_xy[1]
            x0, x1 = max(0, int(np.floor(ax - half_x))), min(w, int(np.ceil(ax + half_x)) + 1)
            y0, y1 = max(0, int(np.floor(ay - half_y))), min(h, int(np.ceil(ay + half_y)) + 1)
            if x1 - x0 < 2 or y1 - y0 < 2:
                x0, y0, x1, y1 = 0, 0, w, h
    crop = shown[y0:y1, x0:x1]
    lo, hi = np.percentile(crop, [1, 99])
    if hi <= lo:
        hi = lo + 1.0
    grey = (np.clip((crop - lo) / (hi - lo), 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    ch, cw = grey.shape
    k = max(1, min(MAX_SCALE, int(round(TARGET_PX / max(ch, cw)))))
    sx, sy = k, k
    if mm_xy is not None and abs(mm_xy[0] - mm_xy[1]) > 1e-6:        # non-square pixels keep their aspect
        base = min(mm_xy)
        sx, sy = max(1, int(round(k * mm_xy[0] / base))), max(1, int(round(k * mm_xy[1] / base)))
    img = Image.fromarray(grey).resize((cw * sx, ch * sy), Image.NEAREST).convert("RGB")
    draw = ImageDraw.Draw(img)

    def canvas(xy: tuple[float, float]) -> tuple[float, float]:
        return (xy[0] - x0 + 0.5) * sx, (xy[1] - y0 + 0.5) * sy

    W, H = img.size
    inside = lambda q: 0 <= q[0] < W and 0 <= q[1] < H     # noqa: E731
    on_slice = lambda q: -0.5 <= q[0] < w - 0.5 and -0.5 <= q[1] < h - 0.5     # noqa: E731
    labels = _labels(W, H, side, disp.plane, mm_xy, sx, synthetic)
    covered = [_label_box(op) for op in labels]
    drawn: list[str] = []
    marks: dict[str, list[tuple[float, float]]] = {}
    if overlay and geom.spacing is None:
        not_drawn += [(_element_name(kind, el), "pixel_size_unknown")
                      for kind in ("contours", "lines", "points") for el in overlay.get(kind, [])]
    elif overlay:
        for kind in ("contours", "lines", "points"):           # points last: on top
            for el in overlay.get(kind, []):
                name = _element_name(kind, el)
                coords = el["lps_mm"] if kind == "contours" else (
                    [el["from_lps_mm"], el["to_lps_mm"]] if kind == "lines" else [el["lps_mm"]])
                found = [place(p) for p in coords]
                why = next((r for _, r in found if r), None)
                if why:
                    not_drawn.append((name, why))
                    continue
                placed = [q for q, _ in found]
                pts = [canvas(q) for q in placed]
                if not all(inside(q) for q in pts):
                    # on the slice but outside the joint box is not outside the image (D-12)
                    not_drawn.append((name, "outside_crop" if all(on_slice(q) for q in placed) else "outside_image"))
                    continue
                if _under_label(kind, pts, covered):
                    # the side, a letter, the scale or the label would cover it (D-14)
                    not_drawn.append((name, "under_label"))
                    continue
                colour = COLOURS[name]
                if kind == "contours":
                    draw.line(pts + [pts[0]], fill=colour, width=2)
                elif kind == "lines":
                    _line(draw, pts[0], pts[1], colour, dashed=name.startswith("reference_12"))
                else:
                    _marker(draw, pts[0], MARKERS[name], colour)
                drawn.append(name)
                marks[name] = pts

    # the side, the patient's directions, the scale (and the synthetic label), over everything
    for op in labels:
        if op[0] == "bar":
            draw.rectangle(list(op[1:]), fill=(255, 255, 255), outline=(0, 0, 0))
        else:
            _, x, y, text, scale, colour, pad = op
            _draw_text(draw, x, y, text, scale, colour, box=(0, 0, 0), pad=pad)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False, compress_level=6)
    return KeyImage(buf.getvalue(), content_sha256(img), W, H, disp.plane, drawn, not_drawn, marks)


def _line(draw, a, b, colour, dashed: bool) -> None:
    if not dashed:
        draw.line([a, b], fill=colour, width=2)
        return
    length = float(np.hypot(b[0] - a[0], b[1] - a[1]))
    if length == 0:
        return
    step, on = 10.0, 6.0
    t = 0.0
    while t < length:
        t1 = min(length, t + on)
        p = (a[0] + (b[0] - a[0]) * t / length, a[1] + (b[1] - a[1]) * t / length)
        q = (a[0] + (b[0] - a[0]) * t1 / length, a[1] + (b[1] - a[1]) * t1 / length)
        draw.line([p, q], fill=colour, width=2)
        t += step


def _marker(draw, c, shape: str, colour) -> None:
    x, y, r = c[0], c[1], 6
    dark = (0, 0, 0)
    if shape == "plus":
        draw.line([(x - r, y), (x + r, y)], fill=colour, width=2)
        draw.line([(x, y - r), (x, y + r)], fill=colour, width=2)
        draw.ellipse([x - r, y - r, x + r, y + r], outline=colour, width=1)
    elif shape == "cross":
        draw.line([(x - r, y - r), (x + r, y + r)], fill=colour, width=2)
        draw.line([(x - r, y + r), (x + r, y - r)], fill=colour, width=2)
    elif shape == "square":
        draw.rectangle([x - r, y - r, x + r, y + r], outline=colour, width=2)
    elif shape == "circle":
        draw.ellipse([x - r, y - r, x + r, y + r], outline=colour, width=2)
    elif shape == "diamond":
        draw.polygon([(x, y - r - 1), (x + r + 1, y), (x, y + r + 1), (x - r - 1, y)], outline=colour, fill=dark)
        draw.point([(x, y)], fill=colour)
    elif shape == "triangle":
        draw.polygon([(x, y - r), (x + r, y + r), (x - r, y + r)], outline=colour)
    elif shape == "triangle_down":
        draw.polygon([(x - r, y - r), (x + r, y - r), (x, y + r)], outline=colour)


# ---------------------------------------------------------------------------------- DICOM slices

def _float_list(value, n: int) -> list[float] | None:
    try:
        out = [float(v) for v in value]
    except (TypeError, ValueError):
        return None
    return out if len(out) == n else None


REPEATED_POSITION_MM = 0.01   # two slices closer than this along the normal are one position (engineering)


@dataclass(frozen=True)
class StackSlice:
    """One slice of a series: its pixels (rescaled; a MONOCHROME1 image negated, so that it is
    shown as stored), its geometry and its own laterality: R or L when the image
    (ImageLaterality, Laterality) or the frame (FrameLaterality) states it, "RL" when the
    image's two tags name different sides, None when nothing names a side."""

    pixels: np.ndarray
    geom: SliceGeometry
    laterality: str | None


@dataclass(frozen=True)
class _Frame:
    path: Path
    index: int | None                  # the frame of a multi-frame image (0-based); None: a single-frame image
    row: np.ndarray
    col: np.ndarray
    ipp: np.ndarray
    spacing: list[float] | None
    thickness: float | None
    slope: float
    intercept: float
    laterality: str | None
    monochrome1: bool
    photometric: str
    transfer_syntax: str


def _side_tag(value: Any) -> str | None:
    v = str(value).strip().upper() if value not in (None, "") else ""
    return v if v in ("R", "L") else None


def _number(value: Any, default: float | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _frames_of(path: Path) -> list[_Frame]:
    """The slices one DICOM object holds, each with its own geometry: a classic image is one;
    an enhanced (multi-frame) image has one per frame, read from that frame's functional
    groups, else from the shared ones (PS3.3 C.7.6.16). Headers only: no pixel is read."""
    import pydicom

    ds = pydicom.dcmread(str(path), stop_before_pixels=True, force=True)    # as the inventory reads it (D-12)
    n = int(_number(ds.get("NumberOfFrames"), 1) or 1)
    meta = getattr(ds, "file_meta", None)
    photometric = str(ds.get("PhotometricInterpretation") or "").strip().upper()
    common = dict(monochrome1=photometric == "MONOCHROME1", photometric=photometric,
                  transfer_syntax=str(meta.get("TransferSyntaxUID") or "") if meta is not None else "")
    shared_seq, per_seq = ds.get("SharedFunctionalGroupsSequence"), ds.get("PerFrameFunctionalGroupsSequence")
    if shared_seq is None and per_seq is None:
        if n != 1:
            raise KeyImageError("a multi-frame image without functional groups: its frames have no geometry of "
                                "their own")
        iop = _float_list(ds.get("ImageOrientationPatient"), 6)
        ipp = _float_list(ds.get("ImagePositionPatient"), 3)
        if iop is None or ipp is None:
            raise KeyImageError("a slice without its position or orientation cannot be shown with an overlay")
        tags = {t for t in (_side_tag(ds.get("ImageLaterality")), _side_tag(ds.get("Laterality"))) if t}
        return [_Frame(path, None, np.array(iop[:3]), np.array(iop[3:]), np.array(ipp),
                       _float_list(ds.get("PixelSpacing"), 2), _number(ds.get("SliceThickness"), None),
                       _number(ds.get("RescaleSlope"), 1.0) or 1.0, _number(ds.get("RescaleIntercept"), 0.0) or 0.0,
                       tags.pop() if len(tags) == 1 else ("RL" if tags else None), **common)]
    shared = shared_seq[0] if shared_seq else None
    per = list(per_seq or [])
    frames = []
    for i in range(n):
        groups = [g for g in (per[i] if i < len(per) else None, shared) if g is not None]

        def pick(seq_kw: str, kw: str) -> Any:
            for g in groups:                                     # the frame's own groups first
                seq = g.get(seq_kw)
                if seq:
                    v = seq[0].get(kw)
                    if v not in (None, ""):
                        return v
            return None

        iop = _float_list(pick("PlaneOrientationSequence", "ImageOrientationPatient"), 6)
        ipp = _float_list(pick("PlanePositionSequence", "ImagePositionPatient"), 3)
        if iop is None or ipp is None:
            raise KeyImageError(f"frame {i + 1} of a multi-frame image has no position or orientation: it cannot be "
                                "shown with an overlay")
        frames.append(_Frame(path, i, np.array(iop[:3]), np.array(iop[3:]), np.array(ipp),
                             _float_list(pick("PixelMeasuresSequence", "PixelSpacing"), 2),
                             _number(pick("PixelMeasuresSequence", "SliceThickness"), None),
                             _number(pick("PixelValueTransformationSequence", "RescaleSlope"), 1.0) or 1.0,
                             _number(pick("PixelValueTransformationSequence", "RescaleIntercept"), 0.0) or 0.0,
                             _side_tag(pick("FrameAnatomySequence", "FrameLaterality")), **common))
    return frames


def _pixels_of(f: _Frame) -> np.ndarray:
    """The stored values of one slice (one frame read alone from a multi-frame image), rescaled.
    Pixels that cannot be decoded (a compressed image without its decoder, broken data) are
    refused; the message names the transfer syntax, never the file."""
    from pydicom.pixels import pixel_array

    if f.photometric not in ("MONOCHROME1", "MONOCHROME2"):
        # a palette or colour image would show its indices or one channel as grey levels (D-13)
        raise KeyImageError(f"the slice is not a greyscale image (PhotometricInterpretation "
                            f"{f.photometric or 'missing'}): its values cannot be shown as grey levels")
    try:
        arr = pixel_array(str(f.path), index=f.index)
    except Exception as exc:                                     # the decoder's own error, whatever its kind
        raise KeyImageError(f"the pixels of the slice cannot be decoded ({type(exc).__name__}; transfer syntax "
                            f"{f.transfer_syntax or 'unknown'}): a compressed image needs its decoder") from None
    if arr.ndim != 2:
        raise KeyImageError("the slice is not one greyscale image")
    pixels = arr.astype(float) * f.slope + f.intercept
    return -pixels if f.monochrome1 else pixels


def dicom_stack_slice(paths: Sequence[str | Path], index: int) -> StackSlice:
    """Slice ``index`` of a series: its slices — classic images and the frames of enhanced
    (multi-frame) images alike — ordered by their position along the slice normal, ascending
    (the convention of ``slice_index`` in the findings). Every slice must share one orientation
    and lie at its own position (a dynamic series or a repeated acquisition repeats positions,
    and an index would not name one slice); the plane tolerance is half the gap between the
    chosen slice's centre and its nearer neighbour's (half the slice thickness for one slice).
    Only the chosen slice's pixels are read."""
    frames = [f for p in paths for f in _frames_of(Path(p))]
    if not frames:
        raise KeyImageError("the series has no image")
    row0, col0 = frames[0].row, frames[0].col
    if any(np.max(np.abs(f.row - row0)) > 1e-3 or np.max(np.abs(f.col - col0)) > 1e-3 for f in frames):
        raise KeyImageError("the slices of the stack do not share one orientation")
    normal = np.cross(row0, col0)
    frames.sort(key=lambda f: float(f.ipp @ normal))
    positions = [float(f.ipp @ normal) for f in frames]
    gaps = np.diff(positions)
    if len(gaps) and float(np.min(gaps)) < REPEATED_POSITION_MM:
        raise KeyImageError("the stack repeats slice positions (a dynamic series or a repeated acquisition): a "
                            "slice index does not name one slice")
    if isinstance(index, bool) or not isinstance(index, (int, float)) or not float(index).is_integer():
        raise KeyImageError(f"the slice index {index!r} is not a whole number: it names no slice")   # D-12
    index = int(index)
    if not 0 <= index < len(frames):
        raise KeyImageError(f"slice {index} does not exist: the stack has {len(frames)} slices")
    f = frames[index]
    if len(gaps):
        # half the gap to the nearer of the slice's own neighbours: whatever lies nearer another
        # slice is never drawn on this one (ADR-0023, decision 4; review of 2026-11-18, D-09)
        near = [float(gaps[i]) for i in (index - 1, index) if 0 <= i < len(gaps)]
        tol = min(near) / 2.0
    else:
        tol = f.thickness / 2.0 if f.thickness and f.thickness > 0 else None
    geom = SliceGeometry(ipp=f.ipp, row_dir=f.row, col_dir=f.col,
                         spacing=(f.spacing[0], f.spacing[1]) if f.spacing and min(f.spacing) > 0 else None,
                         plane_tolerance_mm=tol)
    return StackSlice(_pixels_of(f), geom, f.laterality)


# ---------------------------------------------------------------------------------- the command

def _has_review_history(findings: Mapping[str, Any]) -> bool:
    r = findings["review"]
    return r["status"] != "pending" or bool(r["items"]) or bool(r.get("reviewer")) or r.get("audit") is not None


def _slice_centre(shape: tuple[int, ...], geom: SliceGeometry) -> np.ndarray:
    """The centre of the slice in patient coordinates (its first pixel without a pixel size)."""
    if geom.spacing is None:
        return np.asarray(geom.ipp, dtype=float)
    rows, cols = shape[:2]
    return (np.asarray(geom.ipp, dtype=float) + geom.row_dir * geom.spacing[1] * (cols - 1) / 2.0
            + geom.col_dir * geom.spacing[0] * (rows - 1) / 2.0)


def check_side(series: Mapping[str, Any] | None, side: str, shape: tuple[int, ...], geom: SliceGeometry,
               laterality: str | None = None) -> None:
    """The badge of the image is the joint's side: it must be the side the inventory gives the
    slice's series (``series``: its record in the inventory) — for one series that holds both
    joints in two sagittal slabs, the side of the slab nearer the slice — and the slice's own
    laterality, when its tags name a side (``laterality``: R, L or "RL"; ADR-0024). Anything
    else raises SideConflict: another joint's series or slice, a side unknown or in conflict, a
    series without slabs that holds both joints in one image (prompt section 5)."""
    if series is None:
        raise SideConflict("the series of the slice is not in the inventory: the side of the image cannot be "
                           "confirmed")
    if laterality is not None and laterality != side:
        raise SideConflict(f"the joint is {side}, but the slice itself is labelled {laterality}: no image is made"
                           if laterality in ("R", "L") else
                           "the slice's own laterality tags name both sides: no image is made")
    if "both_joints_in_plane" in ((series.get("qc") or {}).get("flags") or []):
        # one coronal image over both joints keeps the side its name gives, but its pixels hold
        # both joints (independent review of 2026-11-18, D-01): the badge would name one of two
        raise SideConflict("the series holds both joints in one image: the side of the image cannot be confirmed, "
                           "no image is made")
    if (series.get("plane") or {}).get("label") in ("axial", "oblique_axial", "mixed", "unknown"):
        # the inventory never places an axial (or mixed) series against the joints: its side is a
        # name, not a position (D-01)
        raise SideConflict("the inventory does not place a series of this plane against the joints: the side of "
                           "the image cannot be confirmed, no image is made")
    s = series.get("side") or {}
    value = s.get("value")
    if s.get("conflict"):
        raise SideConflict(f"the side of the series is in conflict: no image of the {side} joint is made from it")
    if value in ("R", "L"):
        if value != side:
            raise SideConflict(f"the joint is {side}, but its series is of the {value} joint: no image is made")
        return
    slabs = [ss for ss in series.get("subseries") or [] if ss.get("side") in ("R", "L")]
    if value == "bilateral" and slabs:
        x = float(_slice_centre(shape, geom)[0])
        slab = min(slabs, key=lambda ss: abs(float(ss["center_lps_mm"][0]) - x))
        if slab["side"] != side:
            raise SideConflict(f"the joint is {side}, but the slice lies in the {slab['side']} slab of its series: "
                               "no image is made")
        return
    if value == "bilateral":
        raise SideConflict("the series holds both joints in one image: the side of the image cannot be confirmed, "
                           "no image is made")
    raise SideConflict(f"the side of the series is {value or 'not known'}: no image of the {side} joint is made "
                       "from it")


def check_series(series: Mapping[str, Any] | None, files: list[Path]) -> None:
    """A key image is made only from the MR images of a series the inventory read (ADR-0023,
    decision 8; ADR-0024): never from a CT, a secondary capture or a localizer, nor from a series
    any of whose images declares text burned into its pixels (BurnedInAnnotation YES) - a name
    or a date would reach the report (independent review of 2026-11-18, D-03, D-06) -, nor from
    a series the inventory found repeating its slice positions (D-10). Raises KeyImageError."""
    import pydicom

    if series is None:
        return                                          # check_side names it
    if series.get("sop_class") not in ("mr", "enhanced_mr"):
        raise KeyImageError(f"series {series.get('series_ref')} is not a series of MR images "
                            f"({series.get('sop_class')}): no key image is made from it")
    if series.get("is_localizer"):
        raise KeyImageError(f"series {series.get('series_ref')} is a localizer: no key image is made from it")
    if "repeated_positions" in ((series.get("qc") or {}).get("flags") or []):
        # the inventory's tolerance (0.1 mm) decides what a repeated position is, for both (D-10)
        raise KeyImageError(f"series {series.get('series_ref')} repeats slice positions (the inventory found fewer "
                            "positions than images: a dynamic series or a repeated acquisition): a slice index does "
                            "not name one slice, no key image is made from it")
    for f in files:
        try:
            ds = pydicom.dcmread(str(f), stop_before_pixels=True, specific_tags=["BurnedInAnnotation"], force=True)
        except Exception:  # noqa: BLE001 - unreadable files are refused when their slice is read
            continue
        if str(ds.get("BurnedInAnnotation") or "").strip().upper() == "YES":
            raise KeyImageError(f"series {series.get('series_ref')} declares text burned into its pixels "
                                "(BurnedInAnnotation YES): no key image is made from it")


def make_key_images(findings: dict[str, Any], dicom_root: str | Path, salt: str) -> tuple[dict[str, Any], dict[str, bytes]]:
    """The key image of every key slice of the findings, from the study's DICOM files: the
    series found by their references (the inventory of ``dicom_root`` with the ``salt`` of the
    inventory the findings came from), the slice by its index, its side checked against the
    inventory, the overlay mapped through the slice's geometry. Returns the findings with
    ``image_ref`` set and the PNGs by file name.

    Raises KeyImagesRefused for findings with a review history (the images change the findings
    and so would orphan the review), SideConflict when the joint's side is not the side of the
    slice's series, and KeyImageError when a series is not found, a slice does not exist or an
    overlay element does not lie on its slice inside the image — an image that leaves out part
    of its overlay is never made."""
    import copy

    from ..ingest.inventory import build_inventory

    if _has_review_history(findings):
        raise KeyImagesRefused("these findings already have a review: key images are made before the review "
                               "(they change the findings the review is bound to)")
    root = Path(dicom_root)
    inventory, private = build_inventory(root, salt=salt)
    stacks = {row["ref"]: [root / f for f in row.get("files", [])] for row in private if row.get("files")}
    records = {s["series_ref"]: s for st in inventory["studies"] for s in st["series"]}
    out = copy.deepcopy(findings)
    images: dict[str, bytes] = {}
    done: dict[tuple, str] = {}
    synthetic = bool(out.get("synthetic"))
    for j in out["joints"]:
        for block, value in j.items():
            if not isinstance(value, dict):
                continue
            for ev in value.get("evidence", []) or []:
                if ev.get("kind") != "key_slice" or not ev.get("series_ref") or ev.get("slice_index") is None:
                    continue
                key = (ev["series_ref"], ev["slice_index"], j["side"], repr(ev.get("overlay")))
                if key not in done:
                    files = stacks.get(ev["series_ref"])
                    if not files:
                        raise KeyImageError(f"series {ev['series_ref']} is not in this folder (or the salt is not "
                                            f"the one of the inventory)")
                    check_series(records.get(ev["series_ref"]), files)
                    sl = dicom_stack_slice(files, ev["slice_index"])
                    check_side(records.get(ev["series_ref"]), j["side"], sl.pixels.shape, sl.geom, sl.laterality)
                    img = render_key_image(sl.pixels, sl.geom, ev.get("overlay"), j["side"], synthetic=synthetic)
                    if img.not_drawn:
                        raise KeyImageError(f"{j['side']} {block}, series {ev['series_ref']} slice {ev['slice_index']}: "
                                            "the overlay does not fit its slice: "
                                            + ", ".join(f"{n} ({why})" for n, why in img.not_drawn))
                    images[img.file_name] = img.png
                    done[key] = img.file_name
                ev["image_ref"] = done[key]
    return out, images


def write_key_images(findings: dict[str, Any], dicom_root: str | Path, salt: str, out_dir: str | Path) -> list[Path]:
    """``make_key_images`` and write: images/<sha256>.png and the findings (their report text
    rendered again) in ``out_dir``. Nothing is written when a check fails."""
    import json
    import os

    from . import FINDINGS_FILE, IMAGES_DIR, fill_report_text
    from ..schemas import validation_errors

    errs = validation_errors("findings", findings)
    if errs:
        raise KeyImageError("the findings do not match the schema: " + "; ".join(errs[:5]))
    new, images = make_key_images(findings, dicom_root, salt)
    new = fill_report_text(new)
    errs = validation_errors("findings", new)
    if errs:
        raise KeyImageError("the findings with their images do not match the schema: " + "; ".join(errs[:5]))
    out = Path(out_dir)
    (out / IMAGES_DIR).mkdir(parents=True, exist_ok=True)
    written = []
    for name, data in sorted(images.items()):
        p = out / IMAGES_DIR / name
        p.write_bytes(data)
        written.append(p)
    p = out / FINDINGS_FILE
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    written.append(p)
    return written


__all__ = ["CONTOURS", "Display", "KeyImage", "KeyImageError", "KeyImagesRefused", "LINES", "METHODS", "POINTS",
           "SideConflict", "SliceGeometry", "StackSlice", "check_side", "content_sha256", "dicom_stack_slice",
           "make_key_images", "png_content_sha256", "render_key_image", "write_key_images"]
