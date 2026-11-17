"""Decoding and normalization of uploaded photos (spec 4.1).

- EXIF Orientation is applied first; the 3x3 matrix original -> normalized is recorded.
- Embedded ICC profiles (Display P3, Adobe RGB, ...) are converted to sRGB with LittleCMS (Pillow).
- Geodata, serial numbers and owner names never leave this function: the normalized image is a new
  pixel array, and `encode_master` writes only technical tags.
- f_px = f35 * diagonal_px / 43.27 (spec 4.1).
"""
from __future__ import annotations

import hashlib
import io
from datetime import datetime

import numpy as np
from PIL import ExifTags, Image, ImageCms, ImageOps

from ..core.types import CameraInfo, NormalizedImage

try:  # HEIC/HEIF (spec: libheif with the libde265 decoder only, no x265)
    from pillow_heif import register_heif_opener  # type: ignore

    register_heif_opener()
    HEIF_AVAILABLE = True
except Exception:  # pragma: no cover - optional dependency
    HEIF_AVAILABLE = False

SUPPORTED_FORMATS = {"JPEG", "PNG", "TIFF", "HEIF", "WEBP"}
FULL_FRAME_DIAGONAL_MM = 43.27
TECHNICAL_TAGS = {"Make", "Model", "FocalLength", "FocalLengthIn35mmFilm", "ExposureTime", "FNumber",
                  "ISOSpeedRatings", "PhotographicSensitivity", "Flash", "WhiteBalance"}
_TAG_IDS = {name: tid for tid, name in ExifTags.TAGS.items()}
SMARTPHONE_MAKES = {"apple", "samsung", "google", "xiaomi", "huawei", "oneplus", "oppo", "vivo", "motorola",
                    "honor", "realme", "nothing", "sony mobile"}
CAMERA_MAKES = {"canon", "nikon", "sony", "fujifilm", "olympus", "om digital solutions", "panasonic", "leica",
                "pentax", "ricoh", "sigma"}

# IJG standard luminance quantization table (quality 50), natural order.
_STD_LUMA = np.array([
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99], dtype=float)
_ZIGZAG = np.array([
    0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7,
    14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39,
    46, 53, 60, 61, 54, 47, 55, 62, 63])


class UnsupportedMedia(ValueError):
    """Maps to Problem code UNSUPPORTED_MEDIA (HTTP 415)."""


def orientation_matrix(orientation: int, width: int, height: int) -> np.ndarray:
    """3x3 matrix mapping original pixel coords to coords after `ImageOps.exif_transpose`.
    width/height are of the ORIGINAL image. Uses the pixel-index convention (0 .. w-1)."""
    w1, h1 = width - 1, height - 1
    mats = {
        1: [[1, 0, 0], [0, 1, 0]],
        2: [[-1, 0, w1], [0, 1, 0]],            # mirror horizontal
        3: [[-1, 0, w1], [0, -1, h1]],          # rotate 180
        4: [[1, 0, 0], [0, -1, h1]],            # mirror vertical
        5: [[0, 1, 0], [1, 0, 0]],              # transpose
        6: [[0, -1, h1], [1, 0, 0]],            # rotate 90 CW (display)
        7: [[0, -1, h1], [-1, 0, w1]],          # transverse
        8: [[0, 1, 0], [-1, 0, w1]],            # rotate 270 CW (display)
    }
    m = np.eye(3)
    m[:2, :] = np.array(mats.get(int(orientation), mats[1]), dtype=float)
    return m


def rotation_matrix(rotation_deg: int, width: int, height: int) -> np.ndarray:
    """Matrix for an additional clockwise rotation (0/90/180/270) of an image of size width x height."""
    return orientation_matrix({0: 1, 90: 6, 180: 3, 270: 8}[int(rotation_deg) % 360], width, height)


def estimate_jpeg_quality(img: Image.Image) -> int | None:
    """IJG quality estimate from the luminance quantization table; None for non-JPEG."""
    tables = getattr(img, "quantization", None)
    if not tables:
        return None
    q = np.array(tables[0], dtype=float)
    if q.size != 64:
        return None
    # Pillow returns the table in zigzag order; map to natural order.
    natural = np.empty(64)
    natural[_ZIGZAG] = q
    scale = float(np.median(100.0 * natural / _STD_LUMA))
    if scale <= 0:
        return 100
    quality = 5000.0 / scale if scale > 100 else (200.0 - scale) / 2.0
    return int(round(min(max(quality, 1.0), 100.0)))


def _exif_dict(img: Image.Image) -> dict[str, object]:
    out: dict[str, object] = {}
    try:
        exif = img.getexif()
    except Exception:
        return out
    for tid, value in exif.items():
        out[ExifTags.TAGS.get(tid, str(tid))] = value
    try:
        for tid, value in exif.get_ifd(0x8769).items():  # Exif sub-IFD
            out[ExifTags.TAGS.get(tid, str(tid))] = value
    except Exception:
        pass
    return out


def _to_float(v: object) -> float | None:
    try:
        f = float(v)  # handles IFDRational
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return f if np.isfinite(f) and f > 0 else None


def device_class(make: str | None, model: str | None) -> str:
    m = (make or "").strip().lower()
    if any(m.startswith(s) for s in SMARTPHONE_MAKES):
        return "smartphone"
    if any(m.startswith(s) for s in CAMERA_MAKES):
        return "dslr_mirrorless"
    return "unknown"


def camera_info(exif: dict[str, object], width: int, height: int) -> CameraInfo:
    make = str(exif["Make"]).strip("\x00 ") if "Make" in exif else None
    model = str(exif["Model"]).strip("\x00 ") if "Model" in exif else None
    f = _to_float(exif.get("FocalLength"))
    f35 = _to_float(exif.get("FocalLengthIn35mmFilm"))
    f_px = f35 * float(np.hypot(width, height)) / FULL_FRAME_DIAGONAL_MM if f35 else None
    return CameraInfo(device_class=device_class(make, model), make=make, model=model, focal_length_mm=f,
                      focal_length_35mm=f35, f_px=f_px, intrinsics_source="exif" if f_px else "none")


def _capture_time(exif: dict[str, object]) -> datetime | None:
    raw = exif.get("DateTimeOriginal") or exif.get("DateTime")
    if not raw:
        return None
    try:
        return datetime.strptime(str(raw).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def _to_srgb(img: Image.Image) -> tuple[Image.Image, str | None]:
    icc = img.info.get("icc_profile")
    if img.mode not in ("RGB", "RGBA", "L", "I;16", "P", "CMYK", "LA"):
        img = img.convert("RGB")
    if not icc:
        return img.convert("RGB"), None
    src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    try:
        desc = ImageCms.getProfileDescription(src).strip() or "embedded"
    except Exception:
        desc = "embedded"
    if img.mode not in ("RGB", "CMYK", "L"):
        img = img.convert("RGB")
    dst = ImageCms.createProfile("sRGB")
    out = ImageCms.profileToProfile(img, src, dst, outputMode="RGB")
    return (out if out is not None else img).convert("RGB"), desc


def normalize_image(data: bytes, image_id: str, original_filename: str | None = None) -> NormalizedImage:
    sha = hashlib.sha256(data).hexdigest()
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise UnsupportedMedia(f"cannot decode image: {exc}") from exc
    if img.format not in SUPPORTED_FORMATS:
        raise UnsupportedMedia(f"unsupported format {img.format}")
    exif = _exif_dict(img)
    orientation = int(exif.get("Orientation", 1) or 1)
    w0, h0 = img.size
    jpeg_q = estimate_jpeg_quality(img)
    rgb, icc_desc = _to_srgb(ImageOps.exif_transpose(img))
    pixels = np.asarray(rgb, dtype=np.uint8).copy()
    h, w = pixels.shape[:2]
    return NormalizedImage(
        image_id=image_id,
        pixels=pixels,
        sha256_original=sha,
        original_filename=original_filename,
        exif_orientation=orientation if 1 <= orientation <= 8 else 1,
        transform=orientation_matrix(orientation, w0, h0),
        icc_source=icc_desc,
        camera=camera_info(exif, w, h),
        capture_time=_capture_time(exif),
        jpeg_quality=jpeg_q,
        gps_removed=True,
    )


def apply_rotation(image: NormalizedImage, rotation_deg: int) -> NormalizedImage:
    """Apply the model's (or doctor's) extra rotation and compose the transform."""
    if rotation_deg % 360 == 0:
        return image
    k = {90: 3, 180: 2, 270: 1}[rotation_deg % 360]  # np.rot90 is counter-clockwise
    m = rotation_matrix(rotation_deg, image.width, image.height)
    image.pixels = np.ascontiguousarray(np.rot90(image.pixels, k=k))
    image.transform = m @ image.transform
    return image


def encode_master(image: NormalizedImage, fmt: str = "PNG", technical_exif: dict[str, object] | None = None) -> bytes:
    """Master copy for storage: no GPS, no serials, no owner; only technical tags (spec 4.1)."""
    pil = Image.fromarray(image.pixels, "RGB")
    buf = io.BytesIO()
    exif = Image.Exif()
    for name, value in (technical_exif or {}).items():
        if name in TECHNICAL_TAGS and name in _TAG_IDS:
            exif[_TAG_IDS[name]] = value
    if fmt.upper() == "JPEG":
        pil.save(buf, "JPEG", quality=95, exif=exif.tobytes())
    else:
        pil.save(buf, "PNG", exif=exif.tobytes())
    return buf.getvalue()


def technical_exif(data: bytes) -> dict[str, object]:
    """The allow-listed technical EXIF tags of an upload (everything else is dropped)."""
    try:
        exif = _exif_dict(Image.open(io.BytesIO(data)))
    except Exception:
        return {}
    return {k: v for k, v in exif.items() if k in TECHNICAL_TAGS}
