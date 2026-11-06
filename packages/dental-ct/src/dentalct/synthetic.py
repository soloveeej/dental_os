"""Synthetic CBCT phantom with known anatomy - for tests and dry runs only, never for training.

The phantom has a mandible and maxilla along parabolic arches, teeth with crowns, multi-rooted molars
and pulp, enamel/dentin grey levels, inferior alveolar canals, maxillary sinuses, a pharynx with a
narrowing, plus clinical situations the analysis must find:

* 46 missing with a resorbed ridge (implant site), 36 replaced by an implant;
* 16 with a prosthetic crown (label 9), 38 impacted and tipped mesially by 45 degrees;
* 41 with a buccal dehiscence (no bone over the upper 6 mm of the buccal root surface).

Everything is in LPS millimetres (+x patient left, +y posterior, +z superior); the occlusal plane is
z = 0.  ``Phantom.truth`` records the geometry each tooth was built from (axis, CEJ centre, apex,
crown tip, torque, angulation), which the tests compare the measurements against.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy import ndimage
from scipy.spatial import cKDTree

from . import labels as L

HU = {"air": -1000.0, "soft": 40.0, "enamel": 2400.0, "dentin": 1500.0, "pulp": 60.0,
      "cortical": 1300.0, "cancellous": 600.0, "canal": 80.0, "implant": 3500.0,
      "crown_restoration": 3200.0}

# per FDI position 1..8: (mesio-distal width, bucco-lingual width, crown height, root length)
UPPER_DIMS = {1: (8.5, 7.0, 10.5, 13.0), 2: (6.5, 6.0, 9.0, 13.0), 3: (7.5, 8.0, 10.0, 17.0),
              4: (7.0, 9.0, 8.5, 14.0), 5: (6.5, 9.0, 7.5, 14.0), 6: (10.0, 11.0, 7.0, 13.0),
              7: (9.0, 10.5, 6.5, 12.0), 8: (8.5, 10.0, 6.0, 11.0)}
LOWER_DIMS = {1: (5.5, 6.0, 9.0, 12.5), 2: (6.0, 6.2, 9.5, 14.0), 3: (7.0, 7.5, 11.0, 16.0),
              4: (7.0, 7.5, 8.5, 14.0), 5: (7.0, 8.0, 8.0, 14.5), 6: (11.0, 10.5, 7.5, 14.0),
              7: (10.5, 10.0, 7.0, 13.0), 8: (10.0, 9.5, 6.5, 11.0)}
# long-axis inclinations in degrees: torque = crown buccal, angulation = crown mesial
UPPER_TORQUE = {1: 15, 2: 10, 3: 5, 4: 0, 5: 0, 6: -5, 7: -5, 8: -5}
LOWER_TORQUE = {1: 10, 2: 8, 3: 3, 4: -5, 5: -5, 6: -10, 7: -10, 8: -10}
UPPER_ANG = {1: 4, 2: 8, 3: 8, 4: 0, 5: 0, 6: 0, 7: 0, 8: 0}
LOWER_ANG = {1: 0, 2: 0, 3: 3, 4: 2, 5: 2, 6: 2, 7: 2, 8: 2}


@dataclass
class Arch:
    a: float
    y0: float
    xs: np.ndarray = field(init=False)
    ys: np.ndarray = field(init=False)
    s: np.ndarray = field(init=False)

    def __post_init__(self):
        self.xs = np.linspace(-40, 40, 8001)
        self.ys = self.a * self.xs ** 2 + self.y0
        seg = np.hypot(np.diff(self.xs), np.diff(self.ys))
        s = np.concatenate([[0], np.cumsum(seg)])
        self.s = s - np.interp(0.0, self.xs, s)

    def point(self, s: float) -> np.ndarray:
        return np.array([np.interp(s, self.s, self.xs), np.interp(s, self.s, self.ys)])

    def tangent(self, s: float) -> np.ndarray:
        x = np.interp(s, self.s, self.xs)
        t = np.array([1.0, 2 * self.a * x])
        return t / np.linalg.norm(t)

    def buccal(self, s: float) -> np.ndarray:
        x = np.interp(s, self.s, self.xs)
        n = np.array([2 * self.a * x, -1.0])
        return n / np.linalg.norm(n)

    def column_coords(self, X: np.ndarray, Y: np.ndarray):
        """Arc position s and signed distance d (buccal positive) of every (x, y)."""
        tree = cKDTree(np.c_[self.xs, self.ys])
        pts = np.c_[X.ravel(), Y.ravel()]
        dist, idx = tree.query(pts)
        sign = np.where(pts[:, 1] < self.a * pts[:, 0] ** 2 + self.y0, 1.0, -1.0)
        return self.s[idx].reshape(X.shape), (dist * sign).reshape(X.shape)


@dataclass
class ToothSpec:
    fdi: int
    cej: np.ndarray            # CEJ centre, LPS mm
    axis: np.ndarray           # unit, apex -> crown
    t: np.ndarray              # unit, mesial direction (perpendicular to axis)
    b: np.ndarray              # unit, buccal direction (perpendicular to axis)
    md: float
    bl: float
    crown_h: float
    root_l: float
    torque: float
    angulation: float
    roots: list[tuple[float, float, float, float]]   # (du, dv, semi-axis u, semi-axis v)
    impacted: bool = False
    pulp_label: bool = False   # label the pulp separately (100 + FDI)

    @property
    def crown_tip(self) -> np.ndarray:
        return self.cej + self.axis * self.crown_h

    @property
    def apex(self) -> np.ndarray:
        """Mean apex of all roots."""
        tips = [self.cej - self.axis * self.root_l + self.t * du + self.b * dv
                for du, dv, _, _ in self.roots]
        return np.mean(tips, axis=0)

    def as_dict(self) -> dict:
        return {"fdi": self.fdi, "cej": self.cej.round(3).tolist(),
                "axis": self.axis.round(5).tolist(), "mesial": self.t.round(5).tolist(),
                "buccal": self.b.round(5).tolist(), "crown_tip": self.crown_tip.round(3).tolist(),
                "apex": self.apex.round(3).tolist(), "crown_height": self.crown_h,
                "root_length": self.root_l, "torque_deg": self.torque,
                "angulation_deg": self.angulation, "n_roots": len(self.roots),
                "impacted": self.impacted}


def _roots_for(fdi: int, md: float, bl: float) -> list[tuple[float, float, float, float]]:
    pos, jaw = L.position(fdi), L.jaw_of(fdi)
    if pos >= 6 and jaw == "lower":         # mesial + distal root
        return [(0.24 * md, 0.0, 0.17 * md, 0.40 * bl), (-0.24 * md, 0.0, 0.17 * md, 0.40 * bl)]
    if pos >= 6 and jaw == "upper":         # mesio-buccal, disto-buccal, palatal
        return [(0.22 * md, 0.2 * bl, 0.15 * md, 0.16 * bl),
                (-0.22 * md, 0.2 * bl, 0.15 * md, 0.16 * bl),
                (0.0, -0.24 * bl, 0.2 * md, 0.18 * bl)]
    if pos == 4 and jaw == "upper":         # buccal + palatal
        return [(0.0, 0.22 * bl, 0.3 * md, 0.18 * bl), (0.0, -0.22 * bl, 0.3 * md, 0.18 * bl)]
    return [(0.0, 0.0, 0.36 * md, 0.42 * bl)]


def _frame(base_axis, buccal, mesial, torque_deg, ang_deg):
    th, ph = np.radians(torque_deg), np.radians(ang_deg)
    a = np.cos(th) * base_axis + np.sin(th) * buccal
    a = a + np.tan(ph) * mesial
    a /= np.linalg.norm(a)
    t = mesial - a * (mesial @ a)
    t /= np.linalg.norm(t)
    b = np.cross(a, t)
    if b @ buccal < 0:
        b = -b
    return a, t, b


@dataclass
class PhantomConfig:
    spacing: float = 0.5
    bounds: tuple = ((-60.0, 60.0), (-45.0, 65.0), (-50.0, 46.0))   # x, y, z in mm
    noise_hu: float = 25.0
    blur_vox: float = 0.6
    seed: int = 0
    missing: tuple = (18, 28, 48, 46, 36)
    edentulous_site: int = 46
    implant_site: int = 36
    restored_crown: int | None = 16
    impacted: int | None = 38
    dehiscence: int | None = 41
    pulp_labels: bool = False        # label the pulp as 100 + FDI (ToothFairy3 / schema v2)
    # mixed dentition: a successor germ (crown only) beyond the root apex of each of these teeth, with the same
    # label - what the model does to a primary tooth and its successor, having no primary classes (rule 3.6)
    germs: tuple = ()


@dataclass
class Phantom:
    hu: sitk.Image
    labels: sitk.Image
    teeth: dict[int, ToothSpec]
    truth: dict
    config: PhantomConfig

    def raw(self, scale: float = 0.5, offset: float = 700.0, pad_value: int = 0,
            fov_radius: float = 62.0) -> sitk.Image:
        """Device-like grey values (not HU) with a cylindrical field of view."""
        arr = sitk.GetArrayFromImage(self.hu)
        raw = np.clip(np.round(arr * scale + offset), 0, 4095).astype(np.uint16)
        raw[~_fov_mask(self.hu, fov_radius)] = pad_value
        img = sitk.GetImageFromArray(raw)
        img.CopyInformation(self.hu)
        return img


def _fov_mask(img: sitk.Image, radius: float, center=(0.0, 10.0)) -> np.ndarray:
    nz, ny, nx = sitk.GetArrayFromImage(img).shape
    ox, oy, _ = img.GetOrigin()
    sx, sy, _ = img.GetSpacing()
    X = ox + np.arange(nx) * sx
    Y = oy + np.arange(ny) * sy
    inside = (X[None, :] - center[0]) ** 2 + (Y[:, None] - center[1]) ** 2 <= radius ** 2
    return np.broadcast_to(inside[None], (nz, ny, nx))


def make_phantom(config: PhantomConfig | None = None) -> Phantom:
    cfg = config or PhantomConfig()
    rng = np.random.default_rng(cfg.seed)
    sp = cfg.spacing
    (x0, x1), (y0, y1), (z0, z1) = cfg.bounds
    X = np.arange(x0, x1, sp)
    Y = np.arange(y0, y1, sp)
    Z = np.arange(z0, z1, sp)
    nx, ny, nz = len(X), len(Y), len(Z)
    hu = np.full((nz, ny, nx), HU["air"], dtype=np.float32)
    lbl = np.zeros((nz, ny, nx), dtype=np.uint8)

    # head soft tissue
    zz, yy, xx = np.meshgrid(Z, Y, X, indexing="ij")
    head = ((xx / 62.0) ** 2 + ((yy - 10.0) / 58.0) ** 2 + ((zz + 5.0) / 62.0) ** 2) <= 1.0
    hu[head] = HU["soft"]

    arches = {"upper": Arch(0.045, -25.0), "lower": Arch(0.05, -22.0)}
    teeth: dict[int, ToothSpec] = {}
    sites: dict[int, dict] = {}
    for jaw, arch in arches.items():
        dims = UPPER_DIMS if jaw == "upper" else LOWER_DIMS
        torque = UPPER_TORQUE if jaw == "upper" else LOWER_TORQUE
        ang = UPPER_ANG if jaw == "upper" else LOWER_ANG
        base = np.array([0, 0, -1.0]) if jaw == "upper" else np.array([0, 0, 1.0])
        tip_z = 0.3 if jaw == "upper" else -0.3
        for q in ((1, 2) if jaw == "upper" else (4, 3)):
            sign = -1.0 if q in (1, 4) else 1.0
            acc = 0.0
            for p in range(1, 9):
                md, bl, ch, rl = dims[p]
                s_c = sign * (acc + md / 2)
                acc += md
                fdi = q * 10 + p
                xy = arch.point(s_c)
                tan = arch.tangent(s_c)
                mesial = np.r_[tan * (1.0 if s_c < 0 else -1.0), 0.0]
                buccal = np.r_[arch.buccal(s_c), 0.0]
                impacted = fdi == cfg.impacted
                th, an = torque[p], ang[p]
                if impacted:
                    th, an = 0.0, 45.0
                a, t, b = _frame(base, buccal, mesial, th, an)
                if impacted:
                    cej = np.r_[arch.point(s_c + sign * 1.0), -14.0]
                else:
                    cej = np.r_[xy, tip_z - a[2] * ch]
                spec = ToothSpec(fdi, cej, a, t, b, md, bl, ch, rl, th, an,
                                 _roots_for(fdi, md, bl), impacted)
                spec.pulp_label = cfg.pulp_labels
                sites[fdi] = {"s": s_c, "cej_z": float(cej[2]), "jaw": jaw, "spec": spec}
                if fdi in cfg.missing:
                    continue
                teeth[fdi] = spec

    # ------------------------------------------------------------------ bone
    XX, YY = np.meshgrid(X, Y)               # (ny, nx) columns
    lower, upper = arches["lower"], arches["upper"]
    s_lo, d_lo = lower.column_coords(XX, YY)
    s_up, d_up = upper.column_coords(XX, YY)

    def crest_profile(jaw):
        items = sorted((v["s"], v["cej_z"], f) for f, v in sites.items()
                       if v["jaw"] == jaw and f != cfg.impacted)
        s_arr = np.array([i[0] for i in items])
        cz = np.array([i[1] for i in items])
        off = -1.5 if jaw == "lower" else 1.5
        crest = cz + off
        for k, (_, _, f) in enumerate(items):
            if f == cfg.edentulous_site:
                crest[k] += -1.5 if jaw == "lower" else 1.5     # resorbed ridge
        return s_arr, crest

    s_arr, crest = crest_profile("lower")
    crest_lo = np.interp(s_lo, s_arr, crest)
    s_max_lo = np.abs(s_arr).max() + 9.0
    hw_lo = 4.0 + 3.0 * np.clip(np.abs(s_lo) / 45.0, 0, 1)
    z_low = -42.0
    zc = Z[:, None, None]
    depth = np.clip((crest_lo[None] - zc) / 15.0, 0, 1)
    hw3 = hw_lo[None] + 1.5 * depth
    mand = (np.abs(d_lo)[None] <= hw3) & (zc <= crest_lo[None]) & (zc >= z_low) & \
           (np.abs(s_lo)[None] <= s_max_lo)
    cortex = mand & ((hw3 - np.abs(d_lo)[None] < 1.5) | (zc - z_low < 2.0) |
                     (crest_lo[None] - zc < 1.0))
    hu[mand] = HU["cancellous"]
    hu[cortex] = HU["cortical"]
    lbl[mand] = L.MANDIBLE

    s_arr_u, crest_u_pts = crest_profile("upper")
    crest_up = np.interp(s_up, s_arr_u, crest_u_pts)
    s_max_up = np.abs(s_arr_u).max() + 7.0
    hw_up = 4.5 + 3.0 * np.clip(np.abs(s_up) / 45.0, 0, 1)
    z_top = 30.0
    maxi = (np.abs(d_up)[None] <= hw_up[None] + 1.0 * np.clip((zc - crest_up[None]) / 15, 0, 1)) & \
           (zc >= crest_up[None]) & (zc <= z_top) & (np.abs(s_up)[None] <= s_max_up)
    y_back = upper.point(50.0)[1]
    palate = (d_up[None] < -hw_up[None] + 0.5) & (YY[None] < y_back) & (zc >= 18.0) & (zc <= 20.5)
    sinus_c = {L.SINUS_LEFT: np.array([24.0, 8.0, 33.0]), L.SINUS_RIGHT: np.array([-24.0, 8.0, 33.0])}
    sinus_ax = np.array([10.0, 14.0, 10.0])
    sinus_masks, housing = {}, np.zeros_like(mand)
    for v, c in sinus_c.items():
        e = ((xx - c[0]) / sinus_ax[0]) ** 2 + ((yy - c[1]) / sinus_ax[1]) ** 2 + \
            ((zz - c[2]) / sinus_ax[2]) ** 2
        sinus_masks[v] = e <= 1.0
        eh = ((xx - c[0]) / (sinus_ax[0] + 2.5)) ** 2 + ((yy - c[1]) / (sinus_ax[1] + 2.5)) ** 2 + \
             ((zz - c[2]) / (sinus_ax[2] + 2.5)) ** 2
        housing |= eh <= 1.0
    maxi_all = maxi | palate | housing
    hu[maxi_all] = HU["cancellous"]
    hu[maxi_all & ~ndimage.binary_erosion(maxi_all, iterations=3)] = HU["cortical"]
    lbl[maxi_all] = L.MAXILLA
    for v, m in sinus_masks.items():
        hu[m] = HU["air"]
        lbl[m] = v

    # ------------------------------------------------------------------ canals
    canal_pts = {}
    for v, sgn in ((L.CANAL_LEFT, 1.0), (L.CANAL_RIGHT, -1.0)):
        ss = np.linspace(33.0, s_max_lo - 2.0, 200) * sgn
        zcan = np.where(np.abs(ss) > 45, -26.0, -22.0 - 4.0 * (np.abs(ss) - 33.0) / 12.0)
        pts = np.array([np.r_[lower.point(s) + lower.buccal(s) * -0.5, z]
                        for s, z in zip(ss, zcan)])
        canal_pts[v] = pts
        tree = cKDTree(pts)
        lo_b = pts.min(0) - 2.0
        hi_b = pts.max(0) + 2.0
        sel = (xx >= lo_b[0]) & (xx <= hi_b[0]) & (yy >= lo_b[1]) & (yy <= hi_b[1]) & \
              (zz >= lo_b[2]) & (zz <= hi_b[2])
        q = np.c_[xx[sel], yy[sel], zz[sel]]
        dist, _ = tree.query(q)
        idx = np.argwhere(sel)[dist <= 1.3]
        hu[idx[:, 0], idx[:, 1], idx[:, 2]] = HU["canal"]
        lbl[idx[:, 0], idx[:, 1], idx[:, 2]] = v

    # ------------------------------------------------------------------ teeth
    origin = np.array([X[0], Y[0], Z[0]])
    for fdi, spec in teeth.items():
        _draw_tooth(spec, hu, lbl, origin, sp, restored=(fdi == cfg.restored_crown))

    for fdi in cfg.germs:
        if fdi in teeth:
            _draw_tooth(_germ_spec(teeth[fdi]), hu, lbl, origin, sp)

    # dehiscence: remove buccal bone over the upper 6 mm of the root
    if cfg.dehiscence in teeth:
        spec = teeth[cfg.dehiscence]
        _carve_dehiscence(spec, hu, lbl, origin, sp, depth_mm=6.0)

    # implant in the implant site
    implant_truth = None
    if cfg.implant_site in sites:
        st = sites[cfg.implant_site]["spec"]
        top = np.r_[st.cej[:2], st.cej[2] - 1.0]
        axis = np.array([0, 0, -1.0])
        length, radius = 10.0, 2.05
        rel = np.stack([xx - top[0], yy - top[1], zz - top[2]], -1)
        w = rel @ axis
        r = np.linalg.norm(rel - w[..., None] * axis, axis=-1)
        imp = (w >= 0) & (w <= length) & (r <= radius)
        hu[imp] = HU["implant"]
        lbl[imp] = L.IMPLANT
        implant_truth = {"site": cfg.implant_site, "top": top.tolist(), "axis": axis.tolist(),
                         "length": length, "diameter": 2 * radius}

    # pharynx with a narrowing at z = -15
    narrow = 1.0 - 0.45 * np.exp(-((Z + 15.0) / 5.0) ** 2)
    ax_x, ax_y = 13.0 * narrow, 7.0 * narrow
    ph = ((xx / ax_x[:, None, None]) ** 2 + ((yy - 50.0) / ax_y[:, None, None]) ** 2 <= 1.0) & \
         (zz >= -48.0) & (zz <= 40.0)
    hu[ph] = HU["air"]
    lbl[ph] = L.PHARYNX

    hu = ndimage.gaussian_filter(hu, cfg.blur_vox) + rng.normal(0, cfg.noise_hu, hu.shape)
    img = sitk.GetImageFromArray(hu.astype(np.float32))
    img.SetSpacing((sp, sp, sp))
    img.SetOrigin(tuple(origin.tolist()))
    limg = sitk.GetImageFromArray(lbl)
    limg.CopyInformation(img)

    edentulous = sites.get(cfg.edentulous_site, {}).get("spec")
    canal_top = None
    if edentulous is not None:
        v = L.CANAL_LEFT if L.side_of(edentulous.fdi) == "left" else L.CANAL_RIGHT
        d = np.linalg.norm(canal_pts[v][:, :2] - edentulous.cej[:2], axis=1)
        canal_top = float(canal_pts[v][np.argmin(d), 2] + 1.3)
    truth = {
        "teeth": {f: s.as_dict() for f, s in teeth.items()},
        "missing": list(cfg.missing),
        "germs": [f for f in cfg.germs if f in teeth],
        "edentulous_site": None if edentulous is None else {
            "fdi": edentulous.fdi, "crest_z": float(np.interp(sites[edentulous.fdi]["s"], s_arr, crest)),
            "canal_top_z": canal_top},
        "implant": implant_truth,
        "impacted": cfg.impacted,
        "dehiscence": {"fdi": cfg.dehiscence, "depth_mm": 6.0} if cfg.dehiscence else None,
        "pharynx_min_area_z": -15.0,
        "pharynx_min_area_mm2": float(np.pi * 13.0 * 7.0 * 0.55 ** 2),
        "canals": {int(k): v.round(2).tolist() for k, v in canal_pts.items()},
    }
    return Phantom(img, limg, teeth, truth, cfg)


def _tooth_local(spec: ToothSpec, shape, origin, sp):
    """Voxel indices of the tooth bounding box and their local (u, v, w) coordinates."""
    ends = [spec.crown_tip, spec.cej - spec.axis * spec.root_l]
    lo = np.min(ends, 0) - max(spec.md, spec.bl)
    hi = np.max(ends, 0) + max(spec.md, spec.bl)
    i0 = np.clip(np.floor((lo - origin) / sp).astype(int), 0, None)
    i1 = np.minimum(np.ceil((hi - origin) / sp).astype(int) + 1, [shape[2], shape[1], shape[0]])
    xs = origin[0] + np.arange(i0[0], i1[0]) * sp
    ys = origin[1] + np.arange(i0[1], i1[1]) * sp
    zs = origin[2] + np.arange(i0[2], i1[2]) * sp
    Zg, Yg, Xg = np.meshgrid(zs, ys, xs, indexing="ij")
    rel = np.stack([Xg, Yg, Zg], -1) - spec.cej
    u, v, w = rel @ spec.t, rel @ spec.b, rel @ spec.axis
    sl = (slice(i0[2], i1[2]), slice(i0[1], i1[1]), slice(i0[0], i1[0]))
    return sl, u, v, w


def _tooth_masks(spec: ToothSpec, u, v, w, shrink: float = 0.0, scale: float = 1.0):
    pos = L.position(spec.fdi)
    h = spec.crown_h
    A0, B0 = spec.md / 2 * scale - shrink, spec.bl / 2 * scale - shrink
    wc = np.clip(w / h, 0, 1)
    prof = np.where(wc < 0.45, 0.82 + 0.18 * wc / 0.45,
                    np.power(np.clip(1 - ((wc - 0.45) / 0.55) ** 4, 0, 1), 0.25))
    A, B = A0 * prof, B0 * prof
    if pos <= 2:
        B = B * (1 - 0.7 * wc ** 1.5)
    elif pos == 3:
        tip = np.clip((wc - 0.6) / 0.4, 0, 1)
        A, B = A * (1 - 0.6 * tip), B * (1 - 0.45 * tip)
    top = h - shrink * 1.2
    crown = (w >= 0) & (w <= top) & ((u / np.maximum(A, 1e-3)) ** 2 + (v / np.maximum(B, 1e-3)) ** 2 <= 1)
    root = np.zeros_like(crown)
    rl = spec.root_l - shrink * 1.5
    trunk = 3.0 if len(spec.roots) > 1 else rl
    tw = (w < 0) & (w >= -trunk)
    root |= tw & ((u / (A0 * 0.82)) ** 2 + (v / (B0 * 0.82)) ** 2 <= 1)
    for du, dv, ra, rb in spec.roots:
        f = np.clip(1 + w / rl, 0, 1) ** 0.6
        ra_s, rb_s = ra * scale * f - shrink * f, rb * scale * f - shrink * f
        rr = ((u - du) / np.maximum(ra_s, 1e-3)) ** 2 + ((v - dv) / np.maximum(rb_s, 1e-3)) ** 2
        root |= (w < 0) & (w >= -rl) & (rr <= 1) & (ra_s > 0.05)
    return crown, root


def flip_header(img: sitk.Image, axis: str) -> sitk.Image:
    """The same header over voxels mirrored along one patient axis (``lr``, ``ap`` or ``si``) - what a wrong header
    does to a scan (R-QA-04 tests).  The phantom's grid is LPS-aligned: x, y, z = array axes 2, 1, 0."""
    k = {"lr": 2, "ap": 1, "si": 0}[axis]
    out = sitk.GetImageFromArray(np.flip(sitk.GetArrayFromImage(img), axis=k).copy())
    out.CopyInformation(img)
    return out


def _germ_spec(spec: ToothSpec, gap_mm: float = 1.5) -> ToothSpec:
    """A successor germ of ``spec``: a smaller crown with a stub of root, ``gap_mm`` beyond its apex, pointing the
    same way (a separate object deep under the occlusal plane)."""
    ch = 0.75 * spec.crown_h
    cej = spec.apex - spec.axis * (gap_mm + ch)
    return ToothSpec(spec.fdi, cej, spec.axis, spec.t, spec.b, 0.85 * spec.md, 0.85 * spec.bl, ch, 0.6,
                     spec.torque, spec.angulation, [(0.0, 0.0, 0.25 * spec.md, 0.3 * spec.bl)])


def _draw_tooth(spec: ToothSpec, hu, lbl, origin, sp, restored: bool = False):
    sl, u, v, w = _tooth_local(spec, hu.shape, origin, sp)
    crown, root = _tooth_masks(spec, u, v, w)
    tooth = crown | root
    inner_c, inner_r = _tooth_masks(spec, u, v, w, shrink=1.2)
    pulp_c, pulp_r = _tooth_masks(spec, u, v, w, scale=0.32)
    pulp = (pulp_c & (w < 0.55 * spec.crown_h)) | (pulp_r & (w > -spec.root_l + 1.0))
    # periodontal ligament: 0.3 mm soft-tissue shell around the root, bone label kept
    pdl = ndimage.binary_dilation(root, iterations=1) & ~tooth & (w < 0)
    sub_hu, sub_lbl = hu[sl], lbl[sl]
    sub_hu[pdl & (sub_lbl > 0)] = HU["soft"]
    sub_hu[tooth] = HU["dentin"]
    sub_hu[crown & ~inner_c] = HU["enamel"]
    sub_hu[pulp] = HU["pulp"]
    sub_lbl[tooth] = spec.fdi
    if spec.pulp_label:
        sub_lbl[pulp & tooth] = L.PULP_OFFSET + spec.fdi
    if restored:
        cap = crown & (w > 3.0)
        sub_hu[cap] = HU["crown_restoration"]
        sub_lbl[cap] = L.CROWN


def _carve_dehiscence(spec: ToothSpec, hu, lbl, origin, sp, depth_mm: float):
    sl, u, v, w = _tooth_local(spec, hu.shape, origin, sp)
    crest_w = -1.5
    zone = (v > 0) & (w <= crest_w + 0.5) & (w >= crest_w - depth_mm) & (np.abs(u) < spec.md * 0.6)
    sub_hu, sub_lbl = hu[sl], lbl[sl]
    bone = np.isin(sub_lbl, L.JAWBONES)
    sub_hu[zone & bone] = HU["soft"]
    sub_lbl[zone & bone] = 0


# ----------------------------------------------------------------------------------------------
# Intra-oral scan crowns and DICOM export
# ----------------------------------------------------------------------------------------------

def random_rigid(rng: np.random.Generator, max_deg: float = 20.0, max_mm: float = 30.0) -> np.ndarray:
    axis = rng.normal(size=3)
    axis /= np.linalg.norm(axis)
    ang = np.radians(rng.uniform(-max_deg, max_deg))
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    R = np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = rng.uniform(-max_mm, max_mm, size=3)
    return T


def ios_crowns(ph: Phantom, transform: np.ndarray | None = None, noise_mm: float = 0.03,
               seed: int = 1, gingiva_mm: float = 1.0) -> dict[str, dict[int, tuple]]:
    """Crown surfaces as an intra-oral scanner would see them (above the gingiva), optionally moved
    by a rigid ``transform``.  Returns {jaw: {fdi: (V, F)}}."""
    from skimage import measure

    from .io import zyx_to_world

    rng = np.random.default_rng(seed)
    lbl = sitk.GetArrayFromImage(ph.labels)
    T = np.eye(4) if transform is None else transform
    out: dict[str, dict[int, tuple]] = {"upper": {}, "lower": {}}
    for fdi, spec in ph.teeth.items():
        if spec.impacted:
            continue
        m = lbl == fdi
        if fdi == ph.config.restored_crown:      # the scan sees the restoration, not the stump
            near = ndimage.binary_dilation(m, iterations=int(np.ceil(3.0 / ph.config.spacing)))
            m = m | ((lbl == L.CROWN) & near)
        idx = np.argwhere(m)
        lo = np.maximum(idx.min(0) - 2, 0)
        hi = idx.max(0) + 3
        sub = m[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]].astype(np.float32)
        sub = ndimage.gaussian_filter(sub, 0.7)
        verts, faces, _, _ = measure.marching_cubes(sub, 0.5)
        V = zyx_to_world(ph.labels, verts + lo)
        w = (V - spec.cej) @ spec.axis
        keep = (w[faces] > gingiva_mm).all(1)
        F = faces[keep]
        used = np.unique(F)
        remap = -np.ones(len(V), dtype=np.int64)
        remap[used] = np.arange(len(used))
        Vc = V[used] @ T[:3, :3].T + T[:3, 3]
        Vc = Vc + rng.normal(0, noise_mm, Vc.shape)
        out[L.jaw_of(fdi)][fdi] = (Vc, remap[F])
    return out


def write_ios_crowns(crowns: dict[str, dict[int, tuple]], out_dir, case_id: str) -> list[Path]:
    """Same layout as ``alignerseg predict``: crowns/<name>_<FDI>.stl."""
    from .io import save_stl

    paths = []
    for jaw, teeth in crowns.items():
        for fdi, (V, F) in teeth.items():
            p = Path(out_dir) / "crowns" / f"{case_id}_{jaw}_{fdi}.stl"
            save_stl(p, V, F, header="synthetic IOS crown")
            paths.append(p)
    return paths


def write_dicom_series(img: sitk.Image, out_dir, patient_name: str = "Test^Patient",
                       patient_id: str = "000", study_date: str = "20261020",
                       birth_date: str | None = "19800101", flip_x: bool = False,
                       manufacturer: str = "SYNTHETIC", model: str = "PHANTOM", sex: str = "O",
                       patient_age: str | None = None, extra_phi: dict | None = None) -> Path:
    """Write a CT-image DICOM series (one file per axial slice) with patient data in the header -
    used to test reading and anonymisation.  ``extra_phi``: more header fields, ``keyword -> value`` or
    ``(tag, VR) -> value`` (private and repeating-group attributes), e.g. every identifying attribute of PS3.15
    Table E.1-1 a PHI audit needs; the fields below are set after them and win."""
    import pydicom
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    arr = sitk.GetArrayFromImage(img)
    if arr.dtype != np.uint16:
        arr = np.clip(np.round(arr), 0, 65535).astype(np.uint16)
    sx, sy, sz = img.GetSpacing()
    ox, oy, oz = img.GetOrigin()
    iop = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    if flip_x:
        arr = arr[:, :, ::-1]
        ox = ox + (arr.shape[2] - 1) * sx
        iop = [-1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    study_uid, series_uid, frame_uid = generate_uid(), generate_uid(), generate_uid()
    order = list(range(arr.shape[0]))[::-1]      # reverse order on disk: the reader must sort
    for n, k in enumerate(order):
        meta = FileMetaDataset()
        meta.MediaStorageSOPClassUID = CTImageStorage
        sop = generate_uid()
        meta.MediaStorageSOPInstanceUID = sop
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        fn = out / f"IM{n:05d}.dcm"
        ds = FileDataset(str(fn), {}, file_meta=meta, preamble=b"\0" * 128)
        ds.SOPClassUID = CTImageStorage
        ds.SOPInstanceUID = sop
        ds.PatientName = patient_name
        ds.PatientID = patient_id
        if birth_date is not None:
            ds.PatientBirthDate = birth_date
        ds.PatientSex = sex
        if patient_age is not None:
            ds.PatientAge = patient_age
        for key, v in (extra_phi or {}).items():
            if isinstance(key, tuple):
                ds.add_new(key[0], key[1], v)
            else:
                setattr(ds, key, v)
        ds.StudyDate = study_date
        ds.SeriesDate = study_date
        ds.StudyTime = "101500"
        ds.InstitutionName = "Test Clinic"
        ds.ReferringPhysicianName = "Doctor^Test"
        ds.StudyInstanceUID = study_uid
        ds.SeriesInstanceUID = series_uid
        ds.FrameOfReferenceUID = frame_uid
        ds.Modality = "CT"
        ds.Manufacturer = manufacturer
        ds.ManufacturerModelName = model
        ds.KVP = "85"
        ds.SeriesNumber = 1
        ds.InstanceNumber = k + 1
        ds.ImagePositionPatient = [ox, oy, oz + k * sz]
        ds.ImageOrientationPatient = iop
        ds.PixelSpacing = [sy, sx]
        ds.SliceThickness = sz
        ds.Rows, ds.Columns = arr.shape[1], arr.shape[2]
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
        ds.RescaleIntercept, ds.RescaleSlope = 0, 1
        ds.PixelData = arr[k].tobytes()
        ds.ContentDate = dt.date.today().strftime("%Y%m%d")
        pydicom.dcmwrite(str(fn), ds, enforce_file_format=True)
    return out


# ----------------------------------------------------------------------------------------------
# A ToothFairy2-like dataset of phantoms (dry runs of the training pipeline)
# ----------------------------------------------------------------------------------------------

def toothfairy2_label_names() -> dict[str, int]:
    """Class names as in ToothFairy2's dataset.json (FDI-coded values, NA placeholders)."""
    names = {0: "background", 1: "Lower Jawbone", 2: "Upper Jawbone",
             3: "Left Inferior Alveolar Canal", 4: "Right Inferior Alveolar Canal",
             5: "Left Maxillary Sinus", 6: "Right Maxillary Sinus", 7: "Pharynx", 8: "Bridge",
             9: "Crown", 10: "Implant"}
    q_words = {1: "Upper Right", 2: "Upper Left", 3: "Lower Left", 4: "Lower Right"}
    pos_words = {1: "Central Incisor", 2: "Lateral Incisor", 3: "Canine", 4: "First Premolar",
                 5: "Second Premolar", 6: "First Molar", 7: "Second Molar",
                 8: "Third Molar (Wisdom Tooth)"}
    for v in range(11, 49):
        q, p = divmod(v, 10)
        names[v] = f"{q_words[q]} {pos_words[p]}" if 1 <= p <= 8 else f"NA_{v}"
    return {n: v for v, n in names.items()}


def toothfairy3_label_names() -> dict[str, int]:
    """ToothFairy3-style names: ToothFairy2's classes, the pulp of every tooth, the mandibular
    incisive canals and the lingual canal (values: 100 + FDI for pulp, 103/104/105 for the canals)."""
    names = toothfairy2_label_names()
    for name, v in list(names.items()):
        if 11 <= v <= 48 and not name.startswith("NA"):
            names[f"{name} Pulp"] = 100 + v
    names.update({"Left Mandibular Incisive Canal": 103, "Right Mandibular Incisive Canal": 104,
                  "Lingual Canal": 105})
    return names


def rpi_like(img: sitk.Image) -> sitk.Image:
    """A volume stored the way ToothFairy3 stores it: voxel array axes 1 and 2 (y, x) flipped, the
    header unchanged (the inverse - and the same - of the authors' fix_orientation.py)."""
    out = sitk.GetImageFromArray(np.ascontiguousarray(sitk.GetArrayFromImage(img)[:, ::-1, ::-1]))
    out.CopyInformation(img)
    return out


def write_toothfairy2_like(out_dir, n: int = 4, spacing: float = 1.0, ending: str = ".mha",
                           version: int = 2) -> Path:
    """Phantoms in the ToothFairy layout: imagesTr/<F|P>NNN_0000.mha (HU), labelsTr, dataset.json.
    ``version=3``: ToothFairy3 classes (pulp labelled separately), stored like the real ToothFairy3
    in its RPI orientation: voxel array axes 1 and 2 flipped against the header."""
    import json

    root = Path(out_dir)
    (root / "imagesTr").mkdir(parents=True, exist_ok=True)
    (root / "labelsTr").mkdir(parents=True, exist_ok=True)
    for i in range(n):
        cfg = PhantomConfig(spacing=spacing, seed=i,
                            missing=((18, 28, 48, 46, 36) if i % 2 == 0 else (18, 28, 38, 48)),
                            impacted=38 if i % 2 == 0 else None,
                            implant_site=36 if i % 2 == 0 else 99,
                            edentulous_site=46 if i % 2 == 0 else 99, pulp_labels=version >= 3)
        ph = make_phantom(cfg)
        cid = f"{'F' if i % 2 == 0 else 'P'}{i:03d}"
        img, lbl = sitk.Cast(ph.hu, sitk.sitkInt16), ph.labels
        if version >= 3:
            img, lbl = rpi_like(img), rpi_like(lbl)
        sitk.WriteImage(img, str(root / "imagesTr" / f"{cid}_0000{ending}"), True)
        sitk.WriteImage(lbl, str(root / "labelsTr" / f"{cid}{ending}"), True)
    (root / "dataset.json").write_text(json.dumps(
        {"channel_names": {"0": "CT"},
         "labels": toothfairy3_label_names() if version >= 3 else toothfairy2_label_names(),
         "numTraining": n, "file_ending": ending,
         "name": f"synthetic ToothFairy{version}-like phantoms"}, indent=1))
    return root
