"""Reading and writing volumes and meshes; voxel <-> patient (LPS, mm) geometry.

Volumes are handled as SimpleITK images, which keep origin, spacing and direction in DICOM/LPS
patient coordinates.  ``sitk.GetArrayFromImage`` gives arrays in (z, y, x) order; every helper here
says which order it expects.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import SimpleITK as sitk

VOLUME_EXTS = (".nii", ".nii.gz", ".mha", ".mhd", ".nrrd", ".seg.nrrd")


def is_volume_file(p: Path) -> bool:
    name = p.name.lower()
    return any(name.endswith(e) for e in VOLUME_EXTS)


def strip_volume_ext(name: str) -> str:
    low = name.lower()
    for e in sorted(VOLUME_EXTS, key=len, reverse=True):
        if low.endswith(e):
            return name[: -len(e)]
    return Path(name).stem


# ----------------------------------------------------------------------------------------------
# DICOM
# ----------------------------------------------------------------------------------------------

@dataclass
class DicomSeries:
    folder: Path
    series_uid: str
    files: list[str]
    n_files: int
    first_header: object  # pydicom Dataset (header only), never written anywhere


def find_dicom_series(folder: str | os.PathLike, recursive: bool = True) -> list[DicomSeries]:
    """All DICOM series under ``folder``.  Uses GDCM through SimpleITK for slice ordering."""
    import pydicom

    folder = Path(folder)
    dirs = [folder] + ([p for p in folder.rglob("*") if p.is_dir()] if recursive else [])
    found: list[DicomSeries] = []
    sitk.ProcessObject_SetGlobalWarningDisplay(False)   # "No Series were found" for every non-DICOM dir
    reader = sitk.ImageSeriesReader()
    for d in dirs:
        try:
            uids = reader.GetGDCMSeriesIDs(str(d)) or []
        except RuntimeError:
            uids = []
        for uid in uids:
            files = list(reader.GetGDCMSeriesFileNames(str(d), uid))
            if not files:
                continue
            try:
                hdr = pydicom.dcmread(files[0], stop_before_pixels=True, force=True)
            except Exception:
                hdr = None
            found.append(DicomSeries(d, uid, files, len(files), hdr))
    return found


def _is_volume_series(s: DicomSeries, P=None) -> bool:
    """3D volumes: many slices, or one multi-frame file (``dicom_volume_series``).  Skips scouts, panoramas,
    reports."""
    from .params import load_params

    P = P or load_params()
    n = int(P["dicom_volume_series"]["min_slices_or_frames"])
    hdr = s.first_header
    if hdr is None:
        return s.n_files > n
    frames = int(getattr(hdr, "NumberOfFrames", 1) or 1)
    modality = str(getattr(hdr, "Modality", "")).upper()
    if modality in ("SR", "PR", "KO", "DOC", "OT") and frames <= 1:
        return False
    return s.n_files >= n or frames >= n


def pick_volume_series(series: list[DicomSeries], P=None) -> DicomSeries:
    vols = [s for s in series if _is_volume_series(s, P)]
    if not vols:
        raise ValueError("no 3D volume series found (only single images, scouts or reports)")
    def size(s):
        frames = int(getattr(s.first_header, "NumberOfFrames", 1) or 1) if s.first_header else 1
        return max(s.n_files, frames)
    return max(vols, key=size)


def read_dicom_volume(series: DicomSeries) -> sitk.Image:
    """Read a DICOM series into an image in modality units (rescale slope/intercept applied)."""
    if series.n_files == 1:
        img = sitk.ReadImage(series.files[0])
    else:
        reader = sitk.ImageSeriesReader()
        reader.SetFileNames(series.files)
        reader.MetaDataDictionaryArrayUpdateOff()
        reader.LoadPrivateTagsOff()
        img = reader.Execute()
    if img.GetDimension() != 3:  # numeric: three dimensions
        raise ValueError(f"expected a 3D volume, got {img.GetDimension()}D")
    return img


def dicom_tech_info(hdr) -> dict:
    """Non-identifying technical fields worth keeping (device, protocol)."""
    if hdr is None:
        return {}
    keep = ["Manufacturer", "ManufacturerModelName", "Modality", "KVP", "XRayTubeCurrent",
            "ExposureTime", "SliceThickness", "ConvolutionKernel", "SoftwareVersions",
            "RescaleSlope", "RescaleIntercept", "BitsStored", "PhotometricInterpretation"]
    out = {}
    for k in keep:
        v = getattr(hdr, k, None)
        if v is None or v == "":
            continue
        if isinstance(v, (list, tuple)) or v.__class__.__name__ == "MultiValue":
            v = [str(x) for x in v]
        else:
            v = str(v)
        out[k] = v
    return out


def dicom_dates(hdr) -> dict:
    """Study date and patient keys - private, only for the in-clinic mapping table."""
    if hdr is None:
        return {}
    def g(k):
        v = getattr(hdr, k, "")
        return str(v).strip() if v is not None else ""
    return {"PatientID": g("PatientID"), "PatientName": g("PatientName"),
            "StudyDate": g("StudyDate") or g("SeriesDate") or g("AcquisitionDate"),
            "StudyInstanceUID": g("StudyInstanceUID")}


# ----------------------------------------------------------------------------------------------
# Generic volume I/O
# ----------------------------------------------------------------------------------------------

def read_image(path: str | os.PathLike) -> sitk.Image:
    """NIfTI / MHA / NRRD file, a single DICOM file, or a folder with a DICOM series."""
    p = Path(path)
    if p.is_dir():
        return read_dicom_volume(pick_volume_series(find_dicom_series(p)))
    if not p.exists():
        raise FileNotFoundError(p)
    return sitk.ReadImage(str(p))


def clean_copy(img: sitk.Image, pixel_type=None) -> sitk.Image:
    """Same voxels and geometry, no metadata dictionary (nothing from DICOM headers survives)."""
    arr = sitk.GetArrayFromImage(img)
    out = sitk.GetImageFromArray(arr)
    out.CopyInformation(img)
    if pixel_type is not None:
        out = sitk.Cast(out, pixel_type)
    return out


def write_image(img: sitk.Image, path: str | os.PathLike, compress: bool = True) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(clean_copy(img), str(p), compress)


def replace_image(img: sitk.Image, path: str | os.PathLike) -> None:
    """Write an image as a new file in place of ``path``: never through a link to a file elsewhere, and a failure
    half-way leaves the previous file (the temporary one keeps the extension, which picks the format)."""
    p = Path(path)
    tmp = p.with_name("." + p.name)
    try:
        write_image(img, tmp)
        os.replace(tmp, p)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def replace_text(path: str | os.PathLike, text: str) -> None:
    """A text file written as a new file in place of ``path`` (never through a link; all or nothing)."""
    p = Path(path)
    tmp = p.with_name(f".{p.name}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def array_to_image(arr: np.ndarray, reference: sitk.Image) -> sitk.Image:
    """(z, y, x) array -> image with the reference geometry."""
    img = sitk.GetImageFromArray(arr)
    img.CopyInformation(reference)
    return img


def image_info(img: sitk.Image) -> dict:
    size = img.GetSize()
    sp = img.GetSpacing()
    return {"size_xyz": list(size), "spacing_mm": [round(s, 4) for s in sp],
            "fov_mm": [round(n * s, 1) for n, s in zip(size, sp)],
            "origin": [round(o, 3) for o in img.GetOrigin()],
            "direction": [round(d, 4) for d in img.GetDirection()]}


# ----------------------------------------------------------------------------------------------
# Geometry
# ----------------------------------------------------------------------------------------------

def index_to_world_matrix(img: sitk.Image) -> np.ndarray:
    """4x4 matrix mapping (i, j, k, 1) voxel index (x, y, z order) to LPS mm."""
    D = np.array(img.GetDirection(), dtype=float).reshape(3, 3)
    S = np.diag(img.GetSpacing())
    M = np.eye(4)
    M[:3, :3] = D @ S  # numeric: the 3x3 block and the translation of a 4x4 transform (definition)
    M[:3, 3] = img.GetOrigin()  # numeric: the 3x3 block and the translation of a 4x4 transform (definition)
    return M


def zyx_to_world(img: sitk.Image, zyx: np.ndarray) -> np.ndarray:
    """(N, 3) array of (z, y, x) voxel coordinates (may be fractional) -> (N, 3) LPS mm."""
    zyx = np.asarray(zyx, dtype=float).reshape(-1, 3)
    ijk = zyx[:, ::-1]
    M = index_to_world_matrix(img)
    return ijk @ M[:3, :3].T + M[:3, 3]  # numeric: the 3x3 block and the translation of a 4x4 transform (definition)


def world_to_zyx(img: sitk.Image, pts: np.ndarray) -> np.ndarray:
    pts = np.asarray(pts, dtype=float).reshape(-1, 3)
    M = index_to_world_matrix(img)
    ijk = (pts - M[:3, 3]) @ np.linalg.inv(M[:3, :3]).T  # numeric: 4x4 transform
    return ijk[:, ::-1]


def voxel_volume_mm3(img: sitk.Image) -> float:
    sx, sy, sz = img.GetSpacing()
    return float(sx * sy * sz)


# ----------------------------------------------------------------------------------------------
# Meshes
# ----------------------------------------------------------------------------------------------

def save_stl(path, V: np.ndarray, F: np.ndarray, header: str = "dentalct SPACE=LPS") -> None:
    """Binary STL.  ``SPACE=LPS`` in the header lets 3D Slicer place it correctly."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    V = np.asarray(V, dtype=np.float32)
    F = np.asarray(F, dtype=np.int64)
    tri = V[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    norm = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, norm, out=np.zeros_like(n), where=norm > 0)
    rec = np.zeros(len(F), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")])  # numeric: STL format
    rec["n"] = n
    rec["v"] = tri
    with open(p, "wb") as fh:
        fh.write(header.encode("ascii", "ignore")[:80].ljust(80, b" "))  # numeric: an STL header is 80 bytes (format)
        fh.write(np.uint32(len(F)).tobytes())
        fh.write(rec.tobytes())


def load_mesh(path):
    """Any mesh trimesh can read -> (V, F) as float64 / int64, merged duplicate vertices."""
    import trimesh

    m = trimesh.load(str(path), force="mesh", process=True)
    return np.asarray(m.vertices, dtype=float), np.asarray(m.faces, dtype=np.int64)


def json_text(obj, indent: int = 2) -> str:  # numeric: JSON indentation
    """The text ``write_json`` writes."""
    return json.dumps(obj, indent=indent, ensure_ascii=False, default=_json_default)


def write_json(path, obj, indent: int = 2) -> None:  # numeric: JSON indentation
    """Write JSON atomically: a failure half-way leaves the previous file (or none), never a cut-off one."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json_text(obj, indent=indent)
    tmp = p.with_name(f".{p.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _json_default(o):
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return str(o)
    raise TypeError(f"not JSON serialisable: {type(o).__name__}")
