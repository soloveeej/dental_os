"""Probe: do the new scope keys move what they cover?  (frame, implant sites, germ sign)"""
import numpy as np
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.analysis.context import Case
from dentalct.analysis.frame import build_jaw_frame
from dentalct.analysis.structures import implant_sites
from dentalct.params import load_params
from dentalct.qa import dentition as DQ
from dentalct.synthetic import PhantomConfig, make_phantom

P = load_params()
P8 = P.with_changes("tooth_scope", value={**P["tooth_scope"], "occlusal_plane_to_position": 8,
                                          "implant_site_to_position": 8, "germ_to_position": 8})
print("P8 scope", P8["tooth_scope"], P8.param("tooth_scope").status)
geo = {}
for q, sign in ((4, -1.0), (3, 1.0)):
    for p in range(1, 9):
        x = sign * (2.0 + 4.5 * (p - 1))
        tip = np.array([x, 0.04 * x * x, 0.0])
        geo[q * 10 + p] = {"crown_tip": tip, "crown_center": tip - np.array([0.0, 0.0, 2.0]), "centroid": tip}
print("plane 7:", build_jaw_frame("lower", geo, P).tips_used)
print("plane 8:", build_jaw_frame("lower", geo, P8).tips_used)
geo7 = {f: g for f, g in geo.items() if L.position(f) <= 7}
teeth = {f: {"fdi": f, "crown_center": g["crown_center"].tolist()} for f, g in geo7.items()}
arr = np.zeros((8, 8, 8), np.uint8)
arr[:4] = L.MANDIBLE
lab = sitk.GetImageFromArray(arr)
hu = sitk.GetImageFromArray(np.where(arr > 0, 1200.0, 0.0).astype(np.float32))
for name, params in (("7", P), ("8", P8)):
    case = Case(hu, lab, "probe", params=params)
    out = implant_sites(case, teeth, {"lower": build_jaw_frame("lower", geo7, params)})
    print("sites", name, [(e["fdi"], e.get("status"), e.get("site_point")) for e in out])
ph = make_phantom(PhantomConfig(spacing=0.6))
print("germs 7:", DQ.signs(ph.labels, P)["germs"], "germs 8:", DQ.signs(ph.labels, P8)["germs"])
