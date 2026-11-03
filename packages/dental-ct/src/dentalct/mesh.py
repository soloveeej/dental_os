"""Surface meshes from label maps: per-structure STL in LPS millimetres (3D Slicer reads them as is)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from . import labels as L
from .io import save_stl, zyx_to_world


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


def _signed_volume(V: np.ndarray, F: np.ndarray) -> float:
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def export_meshes(lbl_img: sitk.Image, out_dir, case_id: str, values=None,
                  target_faces_tooth: int = 20000, target_faces_other: int = 60000) -> dict[int, str]:
    """One STL per label value present (teeth ``<case>_tooth_36.stl``, ``<case>_mandible.stl``...).
    Teeth are solid (their pulp included); a v2 map adds ``<case>_pulp_36.stl`` and the small
    canals as meshes of their own."""
    arr = sitk.GetArrayFromImage(lbl_img)
    solid = L.to_v1(arr)
    present = [int(v) for v in np.unique(arr) if v]
    present += [int(v) for v in np.unique(solid) if L.is_tooth(v) and int(v) not in present]
    if values is not None:
        present = [v for v in present if v in set(values)]
    out = {}
    for v in sorted(set(present)):
        tf = target_faces_tooth if (L.is_tooth(v) or L.is_pulp(v)) else target_faces_other
        thin = v in (L.CANAL_LEFT, L.CANAL_RIGHT) or L.is_pulp(v) or v in (
            L.INCISIVE_CANAL_LEFT, L.INCISIVE_CANAL_RIGHT, L.LINGUAL_CANAL)
        sigma = 0.5 if thin else 0.6
        m = (solid == v) if L.is_tooth(v) else (arr == v)
        res = mask_to_mesh(m, lbl_img, smooth_sigma_vox=sigma, target_faces=tf)
        if res is None:
            continue
        p = Path(out_dir) / f"{case_id}_{L.label_name(v)}.stl"
        save_stl(p, *res, header=f"dentalct {L.label_name(v)} SPACE=LPS")
        out[v] = str(p)
    return out
