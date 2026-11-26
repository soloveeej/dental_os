"""Dental reference frame: occlusal plane and arch of each jaw, midline, local tooth directions.

Conventions (LPS millimetres): ``n_sup`` is the occlusal-plane normal pointing superiorly; for a
tooth, ``occlusal`` is the direction from its root to its crown in a normal position (upper: -n_sup,
lower: +n_sup); ``left`` / ``post`` span the plane (patient left, posterior).  The arch is a parabola
in (left, post) coordinates opening posteriorly; arc position ``s`` is 0 at the midline, positive
towards the patient's left.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import labels as L
from ..geometry import Arch, fit_plane, unit
from ..params import Params, load_params


@dataclass
class JawFrame:
    jaw: str
    origin: np.ndarray          # a point on the occlusal plane (mean of crown tips)
    n_sup: np.ndarray
    left: np.ndarray
    post: np.ndarray
    arch: Arch | None
    s_mid: float                # arc position of the midline (between central incisors)
    tips_used: list[int]
    plane_rms: float

    @property
    def occlusal(self) -> np.ndarray:
        return -self.n_sup if self.jaw == "upper" else self.n_sup

    def to2d(self, p) -> np.ndarray:
        d = np.atleast_2d(p) - self.origin
        return np.c_[d @ self.left, d @ self.post]

    def arc(self, p) -> tuple[float, float]:
        """(arc position relative to the midline, signed offset + buccal) of a point."""
        if self.arch is None:
            q = self.to2d(p)[0]
            return float(q[0]), 0.0
        s, off = self.arch.project(self.to2d(p))
        return float(s[0] - self.s_mid), float(off[0])

    def directions(self, p):
        """In-plane unit vectors (mesial, buccal) at the arch position of point ``p``."""
        if self.arch is None:
            s = float(self.to2d(p)[0][0])
            t2 = np.array([1.0, 0.0])  # numeric: unit vector
        else:
            s_abs = float(self.arch.project(self.to2d(p))[0][0])
            s = s_abs - self.s_mid
            t2 = self.arch.tangent(s_abs)
        b2 = np.array([t2[1], -t2[0]])
        if self.arch is not None and self.arch.a < 0:
            b2 = -b2
        m2 = -t2 if s > 0 else t2
        to3 = lambda v: unit(self.left * v[0] + self.post * v[1])  # noqa: E731
        return to3(m2), to3(b2), s

    def height(self, p) -> np.ndarray:
        """Signed distance of points from the plane along the occlusal direction of this jaw
        (positive = beyond the plane towards the opposing jaw)."""
        return (np.atleast_2d(p) - self.origin) @ self.occlusal

    def as_dict(self) -> dict:
        return {"jaw": self.jaw, "origin": self.origin.round(2).tolist(),
                "normal_superior": self.n_sup.round(4).tolist(), "left": self.left.round(4).tolist(),
                "posterior": self.post.round(4).tolist(),
                "arch": None if self.arch is None else
                {"a": round(float(self.arch.a), 5), "b": round(float(self.arch.b), 4),
                 "c": round(float(self.arch.c), 3)},
                "teeth_used": self.tips_used, "plane_rms_mm": round(self.plane_rms, 2)}


def build_jaw_frame(jaw: str, geo: dict[int, dict], P: Params | None = None) -> JawFrame | None:
    """Plane through crown tips of the teeth up to ``tooth_scope.occlusal_plane_to_position`` (1-7; robust:
    impacted teeth fall out), arch through crown centres.  ``geo``: per-tooth raw geometry with 'crown_tip',
    'crown_center', 'centroid'.  The plane needs ``min_teeth_plane`` teeth (protective); the outlier rule is
    ``plane_fit``."""
    P = P or load_params()
    fit = P["plane_fit"]
    need = P["min_teeth_plane"]
    to = int(P["tooth_scope"]["occlusal_plane_to_position"])
    cand = [f for f in geo if L.jaw_of(f) == jaw and L.position(f) <= to]
    if len(cand) < need:
        cand = [f for f in geo if L.jaw_of(f) == jaw]
    if len(cand) < need:
        return None
    tips = np.array([geo[f]["crown_tip"] for f in cand])
    refit = P["plane_fit_refit"]
    c, n = fit_plane(tips, iters=int(refit["iterations"]), trim=fit["trim_mm"],
                     keep_percentile=float(refit["keep_percentile"]))
    if n[2] < 0:
        n = -n
    d = np.abs((tips - c) @ n)
    keep = [f for f, di in zip(cand, d) if di <= max(fit["outlier_mm"], np.percentile(d, fit["outlier_percentile"]))]
    if len(keep) >= need:
        c, n = fit_plane(np.array([geo[f]["crown_tip"] for f in keep]), iters=int(refit["iterations"]),
                         trim=fit["trim_mm"], keep_percentile=float(refit["keep_percentile"]))
        if n[2] < 0:
            n = -n
    rms = float(np.sqrt(np.mean(((np.array([geo[f]["crown_tip"] for f in keep]) - c) @ n) ** 2)))
    post = np.array([0.0, 1.0, 0.0])  # numeric: unit vector
    post = unit(post - n * (post @ n))
    left = unit(np.cross(post, n))
    centres = np.array([geo[f]["crown_center"] for f in keep])
    fr = JawFrame(jaw, c, n, left, post, None, 0.0, sorted(keep), rms)
    if len(keep) >= fit["min_teeth_arch"]:
        xy = fr.to2d(centres)
        try:
            fr.arch = Arch(xy, sampling=P["arch_curve_sampling"])
        except Exception:  # noqa: BLE001
            fr.arch = None
    if fr.arch is not None:
        q = 1 if jaw == "upper" else 4  # numeric: FDI quadrant
        a, b = q * 10 + 1, (q + 1 if jaw == "upper" else q - 1) * 10 + 1  # numeric: FDI code
        if a in geo and b in geo:
            mid = 0.5 * (geo[a]["crown_center"] + geo[b]["crown_center"])  # numeric: midpoint
            fr.s_mid = float(fr.arch.project(fr.to2d(mid))[0][0])
        else:
            fr.s_mid = float(np.interp(fr.arch.x0, fr.arch.xs, fr.arch.s))
    return fr


def build_frames(geo: dict[int, dict], P: Params | None = None) -> dict:
    frames = {jaw: build_jaw_frame(jaw, geo, P) for jaw in ("upper", "lower")}
    out = {"upper": frames["upper"], "lower": frames["lower"], "inter_plane_angle_deg": None}
    if frames["upper"] is not None and frames["lower"] is not None:
        cosang = abs(float(frames["upper"].n_sup @ frames["lower"].n_sup))
        out["inter_plane_angle_deg"] = round(float(np.degrees(np.arccos(min(1.0, cosang)))), 1)  # numeric: cosine range
    return out


def frame_for(frames: dict, fdi: int) -> JawFrame | None:
    jaw = L.jaw_of(fdi)
    fr = frames.get(jaw)
    if fr is None:
        other = frames.get("lower" if jaw == "upper" else "upper")
        if other is not None:
            # borrow the opposing plane, flip the meaning of 'occlusal'
            fr = JawFrame(jaw, other.origin, other.n_sup, other.left, other.post, other.arch,
                          other.s_mid, [], other.plane_rms)
    return fr
