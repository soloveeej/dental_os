"""Surface meshes from label maps: per-structure STL in LPS millimetres (3D Slicer reads them as is).

No surface of a canal is written, in any mode (R-SEG-13, Q7 a; hazards H01, H33; dental-ct audit of 17.11.2026, P1-08):
a canal's surface from an unvalidated segmentation could be opened in software that designs surgical guides.  Neither
as a file of its own nor inside a bone's: a bone is meshed with the canal voxels it encloses, so its surface has no
tunnel along the canal (review of stage 4 of the audit, C1).  R-SEG-13 names the mandibular canal (with or without its
side); the other canals and foramina of the v2 map are left out the same way - the author's reading, conservative, for
the doctor to confirm with decision Л-6.  The canals stay in the label map, where the report and a viewer show them.

The smoothing and the size of the surfaces are ``surface_meshes`` of ``configs/thresholds.yaml`` (dental-ct audit of
17.11.2026, P1-11); a function given no ``P`` reads the configuration found as everywhere else."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from . import labels as L
from .io import save_stl, zyx_to_world
from .params import Params, load_params

FROM_REGISTRY = "registry"          # a default mask_to_mesh takes from surface_meshes


# the mandibular canal (with or without its side), its incisive continuations, the mental foramen, the lingual and the
# nasopalatine canals: the structures a surgical guide is planned around
NO_SURFACE = frozenset({L.CANAL_LEFT, L.CANAL_RIGHT, L.CANAL_UNSIDED, L.INCISIVE_CANAL_LEFT, L.INCISIVE_CANAL_RIGHT,
                        L.LINGUAL_CANAL, L.MENTAL_FORAMEN, L.NASOPALATINE_CANAL})
# the bone each of them runs in: the bone's surface is made as if they were bone
CANALS_IN = {L.MANDIBLE: (L.CANAL_LEFT, L.CANAL_RIGHT, L.CANAL_UNSIDED, L.INCISIVE_CANAL_LEFT,
                          L.INCISIVE_CANAL_RIGHT, L.LINGUAL_CANAL, L.MENTAL_FORAMEN),
             L.MAXILLA: (L.NASOPALATINE_CANAL,)}


def _grown(sl, pad, shape) -> tuple:
    """A box of ``ndimage.find_objects`` widened by ``pad`` voxels per axis, within the array."""
    return tuple(slice(max(0, s.start - p), min(n, s.stop + p)) for s, p, n in zip(sl, pad, shape))


def bone_with_canals(arr: np.ndarray, bone: int, spacing_zyx) -> np.ndarray:
    """The bone's mask with the canal voxels it encloses (``CANALS_IN``): a closing of the bone by a ball one voxel
    wider than the canal's own largest half-width fills the canal where bone surrounds it - the tunnel, and a foramen
    up to a shallow dimple where the canal opens to the surface (at most R - sqrt(R^2 - r^2) deep: about half a
    millimetre on the phantom) - and nowhere else (no other region changes: only canal voxels are added; a canal
    outside the bone adds no bump).  The radius is the canal's, measured, not a number of ours.

    Computed in boxes, with the whole volume's result (review of stage 4, recheck F1: over the whole volume it took
    4-5 times the memory of meshing the bone): the half-width over the canal voxels' box one voxel wider (every voxel
    of that rim is no canal, so the nearest one outside the canal is found inside it); the closing per canal class
    over its box widened by 2R (at a canal voxel the closing depends only on bone within 2R of it)."""
    m = arr == bone
    classes = CANALS_IN.get(bone, ())
    c = np.isin(arr, classes)
    if not m.any() or not c.any():
        return m
    sp = np.asarray(spacing_zyx, dtype=float)
    box = _grown(ndimage.find_objects(c.astype(np.uint8))[0], (1, 1, 1), arr.shape)
    R = float(ndimage.distance_transform_edt(c[box], sampling=sp).max()) + float(sp.max())
    # each canal class's box widened by 2R - the closing at its voxels reads bone within 2R - and two voxels more: a
    # wider box closes alike
    pad = [int(np.ceil(2 * R / s)) + 2 for s in sp]  # numeric: a margin
    objs = ndimage.find_objects(np.where(c, arr, 0))                 # one box per canal class present
    out = m.copy()
    for v in classes:
        if v > len(objs) or objs[v - 1] is None:
            continue
        b = _grown(objs[v - 1], pad, arr.shape)
        dilated = ndimage.distance_transform_edt(~m[b], sampling=sp) <= R
        # no voxel of the box farther than R from the bone: none within R of the canal either - closed everywhere
        closed = ndimage.distance_transform_edt(dilated, sampling=sp) > R if not dilated.all() else dilated
        out[b] |= (arr[b] == v) & closed
    return out


def mask_to_mesh(mask: np.ndarray, img: sitk.Image, smooth_sigma_vox: float | str = FROM_REGISTRY,
                 taubin_iters: int | str = FROM_REGISTRY, target_faces: int | str | None = FROM_REGISTRY,
                 P: Params | None = None):
    """Binary (z, y, x) mask -> (V, F) in LPS mm.  Light Gaussian smoothing before marching cubes
    keeps voxel steps out of the surface without shrinking thin roots; Taubin smoothing after it, then a
    simplification to ``target_faces`` (None: none).  Defaults and the Taubin weights: ``surface_meshes``."""
    from skimage import measure

    P = P or load_params()
    sm = P["surface_meshes"]
    if smooth_sigma_vox == FROM_REGISTRY:
        smooth_sigma_vox = float(sm["smooth_sigma_vox"])
    if taubin_iters == FROM_REGISTRY:
        taubin_iters = int(sm["taubin_iterations"])
    if target_faces == FROM_REGISTRY:
        target_faces = int(sm["faces_default"])

    sl = ndimage.find_objects(mask.astype(np.uint8))
    if not sl or sl[0] is None:
        return None
    # the crop's margin: the Gaussian before marching cubes reaches 4 sigma (scipy's truncate) - within v0's 3 voxels
    # at the registered sigma, wider for a wider sigma
    pad = max(3, int(np.ceil(4.0 * smooth_sigma_vox)))  # numeric: scipy's Gaussian truncate (4 sigma), v0's margin
    box = tuple(slice(max(0, s.start - pad), min(n, s.stop + pad)) for s, n in zip(sl[0], mask.shape))
    sub = np.zeros(tuple(s.stop - s.start + 2 for s in box), dtype=np.float32)  # numeric: an empty border voxel
    sub[1:-1, 1:-1, 1:-1] = mask[box]
    if smooth_sigma_vox > 0:
        sub = ndimage.gaussian_filter(sub, smooth_sigma_vox)
    if sub.max() < 0.5:  # numeric: the iso-level halfway between outside (0) and inside (1)
        return None
    verts, faces, _, _ = measure.marching_cubes(sub, 0.5)  # numeric: the same iso-level
    offset = np.array([s.start - 1 for s in box], dtype=float)
    V = zyx_to_world(img, verts + offset)
    F = faces.astype(np.int64)
    # marching cubes on a (z, y, x) array of an LPS image with positive spacing: check orientation
    if len(F) and _signed_volume(V, F) < 0:
        F = F[:, ::-1]
    if taubin_iters:
        try:
            import trimesh
            from trimesh.smoothing import filter_taubin

            m = trimesh.Trimesh(V, F, process=False)
            filter_taubin(m, lamb=float(sm["taubin_lambda"]), nu=float(sm["taubin_mu"]), iterations=taubin_iters)
            V = np.asarray(m.vertices)
        except Exception:  # noqa: BLE001 - smoothing is cosmetic
            pass
    if target_faces and len(F) > target_faces:
        try:
            import fast_simplification

            V2, F2 = fast_simplification.simplify(V.astype(np.float32), F.astype(np.int32),
                                                  target_reduction=1 - target_faces / len(F))
            V, F = np.asarray(V2, dtype=float), np.asarray(F2, dtype=np.int64)
        except ImportError:
            pass
    return V, F


def _written_by_dentalct(path: Path) -> bool:
    """Whether an STL carries the header ``save_stl`` writes for dental-ct (``dentalct <name> SPACE=LPS``)."""
    try:
        with open(path, "rb") as fh:
            return fh.read(80).startswith(b"dentalct ")
    except OSError:
        return False


def _signed_volume(V: np.ndarray, F: np.ndarray) -> float:
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)  # numeric: a tetrahedron's volume


def export_meshes(lbl_img: sitk.Image, out_dir, case_id: str, values=None, log=None,
                  P: Params | None = None) -> dict[int, str]:
    """One STL per label value present (teeth ``<case>_tooth_36.stl``, ``<case>_mandible.stl``...), never of a canal
    (``NO_SURFACE``), nor a canal inside a bone's surface (``bone_with_canals``); a canal's STL an earlier version wrote
    there under this study's name goes.  Teeth are solid (their pulp included); a v2 map adds ``<case>_pulp_36.stl``.
    Smoothing and size: ``surface_meshes``."""
    P = P or load_params()
    sm = P["surface_meshes"]
    arr = sitk.GetArrayFromImage(lbl_img)
    solid = L.to_v1(arr)
    present = [int(v) for v in np.unique(arr) if v]
    present += [int(v) for v in np.unique(solid) if L.is_tooth(v) and int(v) not in present]
    if values is not None:
        present = [v for v in present if v in set(values)]
    present = [v for v in present if v not in NO_SURFACE]
    gone, kept = [], []
    folder = Path(out_dir)
    for v in sorted(NO_SURFACE):          # exact names of this study: never another study's file
        old = folder / f"{case_id}_{L.label_name(v)}.stl"
        if not (old.is_file() or old.is_symlink()):
            continue
        # only a file dental-ct wrote (its STL header), in a folder that is no link: never a link, nor a file someone
        # saved under that name (review of stage 4 of the audit, M5)
        if not folder.is_symlink() and not old.is_symlink() and old.is_file() and _written_by_dentalct(old):
            old.unlink()
            gone.append(old.name)
        else:
            kept.append(old.name)
    if log and gone:
        log(f"[meshes] no canal surfaces (R-SEG-13): removed {', '.join(gone)} that an earlier version wrote")
    if log and kept:
        log(f"[meshes] {', '.join(kept)}: named like a canal surface but not written by dental-ct here (a link, or "
            "another program's file): left as it is - check it")
    out = {}
    for v in sorted(set(present)):
        tf = int(sm["faces_tooth"]) if (L.is_tooth(v) or L.is_pulp(v)) else int(sm["faces_other"])
        sigma = float(sm["pulp_smooth_sigma_vox"]) if L.is_pulp(v) else float(sm["smooth_sigma_vox"])
        if L.is_tooth(v):
            m = solid == v
        elif v in CANALS_IN:
            m = bone_with_canals(arr, v, lbl_img.GetSpacing()[::-1])
        else:
            m = arr == v
        res = mask_to_mesh(m, lbl_img, smooth_sigma_vox=sigma, target_faces=tf, P=P)
        if res is None:
            continue
        p = Path(out_dir) / f"{case_id}_{L.label_name(v)}.stl"
        save_stl(p, *res, header=f"dentalct {L.label_name(v)} SPACE=LPS")
        out[v] = str(p)
    return out
