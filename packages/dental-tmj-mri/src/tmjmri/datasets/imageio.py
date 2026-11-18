"""Volumes in patient coordinates: NIfTI read/write with DICOM LPS affines.

NIfTI world coordinates are RAS+ (+x towards the patient's right, +y anterior, +z superior);
DICOM patient coordinates are LPS+ (+x left, +y posterior, +z superior). Everything in this
package works in LPS, like the ingest and the clock geometry (ADR-0001), so the conversion
happens only here: A_ras = diag(-1, -1, 1) . A_lps (the matrix is its own inverse).

An array index (i, j, k) maps to the patient point A . (i, j, k, 1).

A missing pixel size is unknown, never 1.0 (decision 2026-11-06, item 1). NIfTI cannot leave
pixdim empty, so an image whose pixel size is unknown is written in pixel units with the
spatial unit "unknown" (xyzt_units) and read back with ``spacing_known`` False; records, sidecars
and the data card carry null, and no millimetre is ever taken from such a file. A source NIfTI
whose unit is not set is treated the same way (assumption 33).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

LPS_RAS = np.diag([-1.0, -1.0, 1.0, 1.0])

# NIfTI-1 header fields that can hold free text (a name or a date could hide there).
TEXT_FIELDS = ("descrip", "aux_file", "intent_name", "db_name", "data_type")


def _nib():
    try:
        import nibabel as nib
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise RuntimeError("NIfTI support needs nibabel: pip install 'dental-tmj-mri[data]'") from exc
    return nib


def _text(value: Any) -> str:
    if value is None:
        return ""
    raw = value.tobytes() if hasattr(value, "tobytes") else value
    if isinstance(raw, bytes):
        raw = raw.split(b"\0", 1)[0].decode("latin-1", "replace")
    return str(raw).strip()


def _facts(img) -> dict[str, Any]:
    hdr = img.header
    text = {k: _text(hdr[k]) for k in TEXT_FIELDS if k in hdr}
    return {
        "sform_code": int(hdr["sform_code"]) if "sform_code" in hdr else 0,
        "qform_code": int(hdr["qform_code"]) if "qform_code" in hdr else 0,
        "extensions": len(getattr(hdr, "extensions", None) or []),
        "text_fields_present": sorted(k for k, v in text.items() if v),
        "zooms": [round(float(z), 5) for z in hdr.get_zooms()[:3]],
        "shape": [int(v) for v in img.shape],
        "spatial_unit": str(hdr.get_xyzt_units()[0]),
        # only millimetres: the transforms are read as mm everywhere, so a file in metres or microns
        # would look 1000 times too small or too large (independent review of 2026-11-18, A-01: a
        # head in metres passed the face check and reached the cloud folder) - unknown, like no unit
        "spacing_known": hdr.get_xyzt_units()[0] == "mm",
        "transform_finite": _transforms_finite(hdr),
    }


def _transforms_finite(hdr) -> bool:
    """Every number of pixdim, the quaternion, the qform and the sform is finite (review of
    2026-11-18, A-02 / B-05: a NaN or an infinity compares as agreeing and made the face check
    keep a whole head)."""
    vals = [hdr["pixdim"][1:4], hdr["quatern_b"], hdr["quatern_c"], hdr["quatern_d"], hdr["qoffset_x"],
            hdr["qoffset_y"], hdr["qoffset_z"], hdr["srow_x"], hdr["srow_y"], hdr["srow_z"]]
    return all(bool(np.all(np.isfinite(np.asarray(v, dtype=float)))) for v in vals)


def _raw_vox_offset(path: str | Path) -> int | None:
    """Offset of the voxels as written in the file (nibabel resets it in the loaded header):
    352 = nothing between the header and the voxels."""
    import gzip
    import struct

    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rb") as fh:
        raw = fh.read(112)
    if len(raw) < 112:
        return None
    for endian in ("<", ">"):
        if struct.unpack(endian + "i", raw[:4])[0] == 348:
            return int(struct.unpack(endian + "f", raw[108:112])[0])
    return None


def nifti_header_facts(path: str | Path) -> dict[str, Any]:
    """Header facts without reading the voxels (text fields are named, never returned)."""
    return {**_facts(_nib().load(str(path))), "vox_offset": _raw_vox_offset(path)}


def nifti_transforms(path: str | Path) -> dict[str, Any]:
    """pixdim, qfac, the two transforms of a NIfTI header (RAS; None when its code is 0) and
    their codes, without reading the voxels: the header is checked against itself (decisions
    2026-11-08 evening, item 3, and 22:05, item 3: pixdim against the affine, qform against
    sform, qfac against the handedness of the sform, codes other than 1)."""
    hdr = _nib().load(str(path)).header
    q, q_code = hdr.get_qform(coded=True)
    s, s_code = hdr.get_sform(coded=True)
    return {"pixdim": [float(v) for v in hdr["pixdim"][1:4]], "qform_code": int(q_code), "sform_code": int(s_code),
            # the handedness of the qform (pixdim[0]; 0 is read as 1, as the format says)
            "qfac": -1.0 if float(hdr["pixdim"][0]) < 0 else 1.0,
            "qform": None if q is None or not q_code else np.asarray(q, dtype=float),
            "sform": None if s is None or not s_code else np.asarray(s, dtype=float)}


def nifti_affine(path: str | Path) -> np.ndarray:
    """LPS affine of a NIfTI file without reading the voxels."""
    return LPS_RAS @ np.asarray(_nib().load(str(path)).affine, dtype=float)


def load_nifti(path: str | Path) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Return (data, LPS affine, header facts). Text fields are reported, never copied out."""
    img = _nib().load(str(path))
    data = np.asanyarray(img.dataobj)
    affine = LPS_RAS @ np.asarray(img.affine, dtype=float)
    return data, affine, _facts(img)


def save_nifti(path: str | Path, data: np.ndarray, affine_lps: np.ndarray, spacing_known: bool = True) -> Path:
    """Write a fresh NIfTI-1 file: no extensions, empty text fields, sform/qform = scanner.
    ``spacing_known`` False: the affine is in pixel units and the spatial unit is written as
    "unknown" (decision 2026-11-06, item 1: a missing pixel size is never 1.0 mm)."""
    nib = _nib()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ras = LPS_RAS @ np.asarray(affine_lps, dtype=float)
    img = nib.Nifti1Image(np.asarray(data), ras)
    img.set_sform(ras, code=1)
    img.set_qform(ras, code=1)
    img.header.set_xyzt_units("mm" if spacing_known else "unknown", "sec")
    for k in ("descrip", "aux_file", "intent_name"):
        img.header[k] = b""
    nib.save(img, str(path))
    return path


def voxel_to_patient(affine: np.ndarray, ijk: np.ndarray) -> np.ndarray:
    ijk = np.asarray(ijk, dtype=float)
    return ijk @ np.asarray(affine)[:3, :3].T + np.asarray(affine)[:3, 3]


def patient_to_voxel(affine: np.ndarray, xyz: np.ndarray) -> np.ndarray:
    a = np.asarray(affine, dtype=float)
    inv = np.linalg.inv(a[:3, :3])
    return (np.asarray(xyz, dtype=float) - a[:3, 3]) @ inv.T


def corners(shape: tuple[int, ...], affine: np.ndarray) -> np.ndarray:
    """The 8 corner voxel centres of a volume (2D images count as one slice) in LPS mm."""
    dims = list(shape[:3]) + [1] * (3 - len(shape[:3]))
    pts = np.array([[i, j, k] for i in (0, dims[0] - 1) for j in (0, dims[1] - 1) for k in (0, dims[2] - 1)],
                   dtype=float)
    return voxel_to_patient(affine, pts)


def axis_directions(affine: np.ndarray) -> np.ndarray:
    """Unit direction of each voxel axis (columns) in LPS."""
    m = np.asarray(affine, dtype=float)[:3, :3]
    return m / np.linalg.norm(m, axis=0, keepdims=True)


def spacing(affine: np.ndarray) -> list[float]:
    return [round(float(v), 5) for v in np.linalg.norm(np.asarray(affine, dtype=float)[:3, :3], axis=0)]


def slice_normal(affine: np.ndarray) -> np.ndarray:
    """Normal of the (i, j) image plane = direction of the k axis, orthogonalised."""
    d = axis_directions(affine)
    n = np.cross(d[:, 0], d[:, 1])
    return n / np.linalg.norm(n)


def affine_2d(orientation: dict[str, Any], pixel_mm: float | None) -> tuple[np.ndarray, list[str]]:
    """Affine of a 2D sagittal image from a dataset's declared display orientation.

    `orientation`: image_right in {anterior, posterior}, image_down in {inferior, superior}.
    Column index i runs to the right of the image, row index j runs down. The lateral
    direction (+x / -x) is unknown for a 2D image and does not enter the clock angle, which
    uses only anterior and up within the slice (ADR-0001). Pixels are square: an image of known
    size is resampled to the 0.4 mm model grid before it is written, and one of unknown size
    whose source names a size per axis is made square by their ratio (assumption 35); the
    affine stays in pixel units either way. Without a pixel size the affine is
    in pixel units (flag ``pixel_spacing_unknown``): it carries the directions only, the file
    is written with the spatial unit "unknown" (``save_nifti(..., spacing_known=False)``) and
    no millimetre output of that dataset exists (decision 2026-11-06, item 1).
    """
    flags: list[str] = []
    s = pixel_mm
    if not s:
        s = 1.0
        flags.append("pixel_spacing_unknown")
    right = {"posterior": np.array([0.0, 1.0, 0.0]), "anterior": np.array([0.0, -1.0, 0.0])}[orientation["image_right"]]
    down = {"inferior": np.array([0.0, 0.0, -1.0]), "superior": np.array([0.0, 0.0, 1.0])}[orientation["image_down"]]
    normal = np.cross(right, down)
    a = np.eye(4)
    a[:3, 0], a[:3, 1], a[:3, 2] = right * s, down * s, normal * s
    return a, flags
