"""Quick PNG renders for QA (no 3D viewer needed).

Occlusal view (canonical +z towards the viewer, incisors at the top) and an optional side view
(anterior to the right, crowns up). Unlabeled scans are coloured by height (gum pink -> crown
ivory), labeled scans by tooth. Large meshes are simplified for drawing only.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from .fdi import colors_for_classes
from .geometry import face_normals

MAX_RENDER_FACES = 80_000


def _maybe_decimate(V, F, fcls=None, ffdi=None, max_faces: int = MAX_RENDER_FACES):
    if len(F) <= max_faces:
        return V, F, fcls, ffdi
    from .preprocess import decimate

    Vd, Fd = decimate(V, F, max_faces)
    if fcls is not None or ffdi is not None:
        _, idx = cKDTree(V[F].mean(1)).query(Vd[Fd].mean(1))
        fcls = None if fcls is None else np.asarray(fcls)[idx]
        ffdi = None if ffdi is None else np.asarray(ffdi)[idx]
    return Vd, Fd, fcls, ffdi


def height_colors(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    z = V[F][:, :, 2].mean(1)
    lo, hi = np.percentile(z, 2), np.percentile(z, 98)
    t = np.clip((z - lo) / max(hi - lo, 1e-9), 0.0, 1.0)
    rgb = np.stack([0.93 + 0.07 * t, 0.72 + 0.26 * t, 0.74 + 0.24 * t], 1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _project(V, view):
    if view == "top":
        return V[:, [0, 1]], V[:, 2], np.array([0.35, 0.45, 1.0])
    return V[:, [1, 2]], -V[:, 0], np.array([-1.0, 0.3, 0.6])


def _draw(ax, V, F, face_rgb, title=None, labels_at=None, view: str = "top"):
    from matplotlib.collections import PolyCollection

    P, depth, light = _project(V, view)
    light = light / np.linalg.norm(light)
    n = face_normals(V, F)
    lit = n @ light
    shade = 0.35 + 0.65 * (np.clip(lit, 0.0, 1.0) if view == "top" else np.abs(lit))
    col = np.clip(face_rgb.astype(np.float64) / 255.0 * shade[:, None], 0.0, 1.0)
    order = np.argsort(depth[F].mean(1))
    ax.add_collection(PolyCollection(P[F][order], facecolors=col[order], edgecolors="none",
                                     antialiased=False))
    ax.set_xlim(P[:, 0].min() - 2, P[:, 0].max() + 2)
    ax.set_ylim(P[:, 1].min() - 2, P[:, 1].max() + 2)
    ax.set_aspect("equal")
    ax.axis("off")
    for text, (x, y) in labels_at or []:
        ax.text(x, y, text, fontsize=7, ha="center", va="center", color="black",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))
    if title:
        ax.set_title(title, fontsize=9)


def tooth_label_positions(V, F, face_cls, face_fdi=None):
    out = []
    if face_cls is None:
        return out
    bc = V[F].mean(1)
    for c in np.unique(face_cls):
        if c <= 0:
            continue
        m = face_cls == c
        p = bc[m].mean(0)
        text = str(int(face_fdi[m][0])) if face_fdi is not None else str(int(c))
        out.append((text, (p[0], p[1])))
    return out


def render_panels(path, panels, suptitle=None, size: float = 5.0, side_view: bool = False):
    """panels: list of (V, F, face_classes or None, title, face_fdi or None), canonical frame."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = 2 if side_view else 1
    fig, axes = plt.subplots(rows, len(panels), figsize=(size * len(panels), size * (1.45 if side_view else 1.0)),
                             gridspec_kw={"height_ratios": [2.2, 1]} if side_view else None, squeeze=False)
    for k, (V, F, fcls, title, ffdi) in enumerate(panels):
        V, F, fcls, ffdi = _maybe_decimate(np.asarray(V, dtype=np.float64), np.asarray(F), fcls, ffdi)
        rgb = colors_for_classes(fcls) if fcls is not None else height_colors(V, F)
        _draw(axes[0, k], V, F, rgb, title, tooth_label_positions(V, F, fcls, ffdi), "top")
        if side_view:
            _draw(axes[1, k], V, F, rgb, "side view: crowns up, incisors to the right", None, "side")
    if suptitle:
        fig.suptitle(suptitle, fontsize=10)
    fig.tight_layout()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
