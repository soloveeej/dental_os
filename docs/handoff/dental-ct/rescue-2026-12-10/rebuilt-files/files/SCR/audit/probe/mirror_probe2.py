import tempfile
from pathlib import Path
import numpy as np, SimpleITK as sitk
from dentalct import labels as L
from dentalct.synthetic import PhantomConfig, make_phantom, ios_crowns, write_ios_crowns, random_rigid
from dentalct.analysis import analyze_case
from dentalct.fusion import fuse
from dentalct.qa import dentition as DQ, orientation as OQ
def mir(cr):
    return {j: {L.mirror_fdi(f): (V * np.array([-1.0, 1, 1]), F[:, ::-1].copy()) for f, (V, F) in t.items()} for j, t in cr.items()}
def relabel(img, fn):
    o = sitk.GetImageFromArray(fn(sitk.GetArrayFromImage(img))); o.CopyInformation(img); return o
for name, cfg, swap in (("default0.4", PhantomConfig(spacing=0.4), False), ("asym0.4", PhantomConfig(spacing=0.4, missing=(18, 28, 48, 46, 36, 22)), False),
                        ("default0.6-swap1213", PhantomConfig(spacing=0.6), True)):
    ph = make_phantom(cfg)
    labels = relabel(ph.labels, lambda a: np.where(a == 12, 13, np.where(a == 13, 12, a))) if swap else ph.labels
    T = random_rigid(np.random.default_rng(7), 25, 30)
    cr = ios_crowns(ph, transform=T)
    for kind, c in (("true", cr), ("mirrored", mir(cr))):
        with tempfile.TemporaryDirectory() as d:
            write_ios_crowns(c, Path(d) / "s", "PH")
            res = fuse(labels, [Path(d) / "s"], Path(d) / "o", "PH", log=lambda *a: None,
                       dentition=DQ.assess(labels, "040Y"), orientation=OQ.assess(labels, study_kind="phantom", trust_phantom_id=True))
            print(name, kind, {j: (res[j]["handedness"]["crown_fit_mean_mm"], res[j]["handedness"].get("mirrored_copy_crown_fit_mean_mm"), res[j]["handedness"]["possibly_mirrored"]) for j in ("upper", "lower")}, res["numbering_proposal"]["changes"])
