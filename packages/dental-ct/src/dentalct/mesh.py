"""Surface meshes from label maps: per-structure STL in LPS millimetres (3D Slicer reads them as is).

No surface of a canal is written, in any mode (R-SEG-13, Q7 a; hazards H01, H33; dental-ct audit of 17.11.2026, P1-08):
a canal's surface from an unvalidated segmentation could be opened in software that designs surgical guides.  Neither
as a file of its own nor inside a bone's: a bone is meshed with the canal voxels it encloses, so its surface has no
tunnel along the canal (review of stage 4 of the audit, C1).  R-SEG-13 names the mandibular canal (with or without its
side); the other canals and foramina of the v2 map are left out the same way - the author's reading, conservative, for
the doctor to confirm with decision Л-6.  The canals stay in the label map, where the report and a viewer show them."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from . import labels as L
from .io import save_stl, zyx_to_world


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
    pad = [int(np.ceil(2 * R / s)) + 2 for s in sp]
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


def mask_to_mesh(mask: np.ndarray, img: sitk.Image, smooth_sigma_vox: float = 0.6,
                 taubin_iters: int = 10, target_faces: int | None = 30000):
    """Binary (z, y, x) mask -> (V, F) in LPS mm.  Light Gaussian smoothing before marching cubes
    keeps voxel steps out of the surface without shrinking thin roots."""
    from skimage import measure

    sl = ndimage.find_objects(mask.astype(np.uint8))
    if not sl or sl[0] is None:
        return None
    pad = 3
    box = tuple(slice(max(0, s.start - pad), min(n, s.stop + pad)) for s, n in zip(sl[0], mask.shape))
    sub = np.zeros(tuple(s.stop - s.start + 2 for s in box), dtype=np.float32)
    sub[1:-1, 1:-1, 1:-1] = mask[box]
    if smooth_sigma_vox > 0:
        sub = ndimage.gaussian_filter(sub, smooth_sigma_vox)
    if sub.max() < 0.5:
        return None
    verts, faces, _, _ = measure.marching_cubes(sub, 0.5)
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
            filter_taubin(m, lamb=0.5, nu=-0.53, iterations=taubin_iters)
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
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def export_meshes(lbl_img: sitk.Image, out_dir, case_id: str, values=None,
                  target_faces_tooth: int = 20000, target_faces_other: int = 60000, log=None) -> dict[int, str]:
    """One STL per label value present (teeth ``<case>_tooth_36.stl``, ``<case>_mandible.stl``...), never of a canal
    (``NO_SURFACE``), nor a canal inside a bone's surface (``bone_with_canals``); a canal's STL an earlier version wrote
    there under this study's name goes.  Teeth are solid (their pulp included); a v2 map adds ``<case>_pulp_36.stl``."""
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
        tf = target_faces_tooth if (L.is_tooth(v) or L.is_pulp(v)) else target_faces_other
        sigma = 0.5 if L.is_pulp(v) else 0.6
        if L.is_tooth(v):
            m = solid == v
        elif v in CANALS_IN:
            m = bone_with_canals(arr, v, lbl_img.GetSpacing()[::-1])
        else:
            m = arr == v
        res = mask_to_mesh(m, lbl_img, smooth_sigma_vox=sigma, target_faces=tf)
        if res is None:
            continue
        p = Path(out_dir) / f"{case_id}_{L.label_name(v)}.stl"
        save_stl(p, *res, header=f"dentalct {L.label_name(v)} SPACE=LPS")
        out[v] = str(p)
    return out
