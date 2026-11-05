"""Face in the field of view: risk test, geometric defacing or exclusion.

Answers of 2026-10-29, question 4: before any volume goes to the cloud the face must not be
in the field of view (deface if needed). ADR-0009 sets the method; the numbers below are
engineering heuristics of ours, not anatomical norms, and are checked on the first real
dataset with the QA sheet (`tmjmri dataset import --qa-sheet`).

Joint reference: the centres of the sagittal joint series of ONE study (one visit; scanner
coordinates differ between visits), one per side; same-side centres more than
JOINT_SPREAD_MAX_MM apart make the reference ambiguous, i.e. absent. A volume reaching no
more than FACE_CUT_MM anterior to the joints is kept. Beyond that it is kept only when it is
a slab (at most SLAB_MAX_MM along its slice axis) that, with both joints known, does not
cross the midline, or, with one joint known, is a sagittal slab lying over that joint. So a
TMJ slab over one joint, or a coronal slab through both joints, stays as acquired — training
images then look like the clinical ones — while anything else that reaches forward is
defaced: every voxel anterior to the cut plane (a coronal plane in patient coordinates) is
zeroed, which keeps the condyle, fossa and eminence. Without a joint reference the face
cannot be placed and the volume is excluded. A single 2D image is never defaced: it is kept
or excluded by its width (``face_risk``).

The cut plane lies FACE_CUT_MM anterior to the MOST ANTERIOR joint (a rotated head puts one
joint further forward). Invariant (decision 2026-11-05, item 2; assumption 26): no cut crosses
a joint box. ``deface`` checks it against the box of every joint (deid/crop.py, half-depth
25 mm, so the margin is 10 mm) and any further boxes given, and refuses to cut otherwise
(``CutCrossesJointBox``: the volume is then excluded, never cut through the joint).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..datasets.imageio import corners, slice_normal
from ..ingest.classify import plane_of_normal
from ..ingest.gates import LARGE_FOV_MM

# Decision 2026-11-03, item 4 (2D exports): wider than 200 mm (LARGE_FOV_MM) is excluded only
# for (oblique-)sagittal images - a dedicated TMJ field of view is 80-160 mm; coronal and axial
# bilateral images need both condyles with margin (a head width of about 150-160 mm plus
# margins), so their limit is 240 mm. An unknown plane gets the stricter limit (assumption 22).
FOV_2D_BILATERAL_MM = 240.0
BILATERAL_2D_PLANES = ("coronal", "oblique_coronal", "axial", "oblique_axial")
# Decision 2026-11-05, item 3: a 2D export without a pixel size is accepted unmeasured only
# when it is already published (a public dataset). For unpublished images the scale is
# estimated from the size of the condylar head instead, and the estimated width must not
# exceed 140 mm. The reference size of the head is a [PARAM] still pending: while it is None,
# unpublished 2D exports without a pixel size are excluded (the face cannot be ruled out).
FOV_2D_ESTIMATED_MAX_MM = 140.0
CONDYLE_AP_REFERENCE_MM: float | None = None   # [PARAM] pending (assumption 29: what is measured)

FACE_CUT_MM = 35.0   # ours (ADR-0009): cut plane distance anterior to the joint reference
SLAB_MAX_MM = 60.0   # ours (ADR-0009): a TMJ slab (e.g. 16 slices x 3.5 mm = 52.5 mm) is thinner
JOINT_SPREAD_MAX_MM = 20.0   # ours (ADR-0009): same-side joint centres of one study agree within this
OVER_JOINT_MARGIN_MM = 5.0   # ours (ADR-0009): a slab "lies over" a joint within half its thickness + this


@dataclass
class JointReference:
    """Joint centres of one subject in LPS mm, keyed by side (R/L)."""

    centers: dict[str, np.ndarray] = field(default_factory=dict)

    @property
    def y(self) -> float:
        """y of the most anterior joint (anterior = smaller y in LPS): the cut plane and the
        anterior reach are measured from it, so a rotated head never moves the plane into the
        box of the forward joint."""
        return float(min(c[1] for c in self.centers.values()))

    def boxes(self) -> list:
        from . import crop as CR

        return [CR.joint_box(c) for _, c in sorted(self.centers.items())]

    @property
    def midline_x(self) -> float | None:
        if "R" in self.centers and "L" in self.centers:
            return float((self.centers["R"][0] + self.centers["L"][0]) / 2.0)
        return None

    def as_dict(self) -> dict[str, Any]:
        return {"sides": sorted(self.centers), "cut_plane_y_lps_mm": round(self.y - FACE_CUT_MM, 2)}


def joint_reference(items: list[dict[str, Any]]) -> JointReference | None:
    """Reference from the items of ONE study: keys side (R/L), plane label, center_lps_mm.

    None when no sagittal joint series has a side, or when the series of one side disagree
    by more than JOINT_SPREAD_MAX_MM (e.g. two visits pooled by mistake).
    """
    acc: dict[str, list[np.ndarray]] = {}
    for it in items:
        if it.get("side") in ("R", "L") and str(it.get("plane", "")).endswith("sagittal") \
                and it.get("center_lps_mm") is not None:
            acc.setdefault(it["side"], []).append(np.asarray(it["center_lps_mm"], dtype=float))
    if not acc:
        return None
    centers = {}
    for side, pts in acc.items():
        mean = np.mean(pts, axis=0)
        if max(float(np.linalg.norm(p - mean)) for p in pts) > JOINT_SPREAD_MAX_MM:
            return None
        centers[side] = mean
    return JointReference(centers)


class CutCrossesJointBox(ValueError):
    """A defacing cut would enter a joint box (decision 2026-11-05, item 2): exclude instead."""


def condyle_ap_width_px(condyle: np.ndarray) -> int | None:
    """Largest anterior-posterior extent, in pixels, of the condyle label of a sagittal 2D
    image (rows = superior-inferior, columns = anterior-posterior: a 2D export is declared
    with image_right anterior or posterior, ``imageio.affine_2d``), measured row by row;
    None when there is no condyle label (assumption 29)."""
    m = np.asarray(condyle, dtype=bool)
    while m.ndim > 2:
        m = m[..., 0]
    widths = [int(np.flatnonzero(r)[-1] - np.flatnonzero(r)[0] + 1) for r in m if r.any()]
    return max(widths) if widths else None


def fov_limit_2d(plane: str | None) -> float:
    """Widest accepted 2D export for its plane (decision 2026-11-03, item 4)."""
    return FOV_2D_BILATERAL_MM if plane in BILATERAL_2D_PLANES else LARGE_FOV_MM


def face_risk(shape: tuple[int, ...], affine: np.ndarray, ref: JointReference | None,
              n_dims_image: int = 3, spacing_known: bool = True, plane: str | None = None,
              published: bool = False, condyle_ap_px: int | None = None) -> dict[str, Any]:
    """Return {risk: yes|no|unknown, basis, anterior_reach_mm} for one volume.

    A single 2D slice cannot be rendered as a face and TMJ datasets hold lateral slices; but a
    2D export with a known pixel size wider than the limit of its plane (``fov_limit_2d``) may
    be a whole-head slice (risk "yes", excluded: a 2D image is never defaced). Without a pixel
    size (decision 2026-11-05, item 3): a published image is kept unmeasured; for an
    unpublished one the width is estimated from the condylar head (``condyle_ap_px`` against
    CONDYLE_AP_REFERENCE_MM) and must not exceed 140 mm; without the estimate the risk is
    unknown (excluded). Checks are automatic, nothing waits for the QA sheet."""
    if n_dims_image == 2:
        if spacing_known:
            a = np.asarray(affine, dtype=float)
            fov = max(float(np.linalg.norm(a[:3, 0])) * shape[0], float(np.linalg.norm(a[:3, 1])) * shape[1])
            if fov > fov_limit_2d(plane):
                return {"risk": "yes", "basis": "large_fov_2d", "anterior_reach_mm": None}
            return {"risk": "no", "basis": "single_2d_slice", "anterior_reach_mm": None}
        if published:
            return {"risk": "no", "basis": "single_2d_slice_fov_unknown", "anterior_reach_mm": None}
        if CONDYLE_AP_REFERENCE_MM is None:
            return {"risk": "unknown", "basis": "fov_unknown_scale_reference_pending", "anterior_reach_mm": None}
        if not condyle_ap_px:
            return {"risk": "unknown", "basis": "fov_unknown_no_condyle_measure", "anterior_reach_mm": None}
        est = CONDYLE_AP_REFERENCE_MM / float(condyle_ap_px) * max(shape[0], shape[1])
        if est > FOV_2D_ESTIMATED_MAX_MM:
            return {"risk": "yes", "basis": "estimated_fov_2d", "anterior_reach_mm": None}
        return {"risk": "no", "basis": "single_2d_slice_estimated_fov", "anterior_reach_mm": None}
    if ref is None:
        return {"risk": "unknown", "basis": "no_joint_reference", "anterior_reach_mm": None}
    a = np.asarray(affine, dtype=float)
    dims = list(shape[:3]) + [1] * (3 - len(shape[:3]))
    pts = corners(shape, affine)
    reach = ref.y - float(pts[:, 1].min())          # anterior = -y in LPS
    if reach <= FACE_CUT_MM:
        return {"risk": "no", "basis": "joint_reference", "anterior_reach_mm": round(reach, 1)}
    thickness = float(np.linalg.norm(a[:3, 2]) * (dims[2] - 1))
    slab = thickness <= SLAB_MAX_MM
    mid = ref.midline_x
    if mid is not None:
        crosses = float(pts[:, 0].min()) <= mid <= float(pts[:, 0].max())
        risk = "no" if (slab and not crosses) else "yes"
        return {"risk": risk, "basis": "joint_reference", "anterior_reach_mm": round(reach, 1)}
    # one joint known: keep only a sagittal slab lying over that joint
    (center,) = ref.centers.values()
    normal = slice_normal(a)
    sagittal = plane_of_normal(normal)[0] in ("sagittal", "oblique_sagittal")
    middle = pts.mean(axis=0)
    over = abs(float(np.dot(normal, center - middle))) <= thickness / 2.0 + OVER_JOINT_MARGIN_MM
    risk = "no" if (slab and sagittal and over) else "yes"
    return {"risk": risk, "basis": "joint_reference_one_side", "anterior_reach_mm": round(reach, 1)}


def deface(data: np.ndarray, affine: np.ndarray, ref: JointReference,
           cut_mm: float = FACE_CUT_MM, fill: int | float = 0, boxes: list | None = None) -> tuple[np.ndarray, int]:
    """Set every voxel whose centre lies more than cut_mm anterior to the most anterior joint
    to ``fill`` (0 for images; the ``ignore`` code for the masks of a defaced image). Refuses
    (``CutCrossesJointBox``) when the cut would enter the box of any joint of the reference or
    any box in ``boxes`` (decision 2026-11-05, item 2)."""
    a = np.asarray(affine, dtype=float)
    out = np.array(data, copy=True)
    cut_y = ref.y - cut_mm
    for box in ref.boxes() + list(boxes or []):
        if cut_y > float(box.lo[1]) + 1e-9:          # the zeroed half-space y < cut_y enters the box
            raise CutCrossesJointBox("a defacing cut would cross a joint box")
    vol = out if out.ndim >= 3 else out[..., None]
    ni, nj = vol.shape[0], vol.shape[1]
    ii, jj = np.meshgrid(np.arange(ni), np.arange(nj), indexing="ij")
    zeroed = 0
    for k in range(vol.shape[2]):
        y = a[1, 0] * ii + a[1, 1] * jj + a[1, 2] * k + a[1, 3]
        mask = y < cut_y
        if mask.any():
            sl = vol[:, :, k]
            zeroed += int(mask.sum())
            sl[mask] = fill
    return out, zeroed


def decide(risk: dict[str, Any], ref: JointReference | None, policy: str) -> dict[str, Any]:
    """Action for one volume: keep, deface or exclude (never upload a face). No policy exempts
    a dataset, public ones included (decision 2026-11-01, item 1)."""
    if policy != "check":
        raise ValueError(f"face policy {policy!r} has no per-volume rule")
    if risk["risk"] == "no":
        return {"action": "keep", "reason": f"no_face_risk:{risk['basis']}"}
    if risk["risk"] == "yes" and ref is not None:
        return {"action": "deface", "reason": f"face_risk:{risk['basis']}"}
    return {"action": "exclude", "reason": f"face_not_placeable:{risk['basis']}"}
