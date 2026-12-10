import sys, tempfile
from pathlib import Path
import numpy as np
sys.path.insert(0, "tests")
from dentalct import labels as L
from dentalct.fusion import cbct_teeth, fuse, fuse_jaw, load_scan_crowns
from dentalct.synthetic import PhantomConfig, ios_crowns, make_phantom, random_rigid, write_ios_crowns
from test_audit_17_11 import _relabel

ph = make_phantom(PhantomConfig(spacing=0.6, missing=(18, 28, 46, 36, 32), impacted=None))
erupted = {"38": {"winter_angle_deg": 0.0}, "48": {"winter_angle_deg": 0.0}}
teeth = cbct_teeth(ph.labels, {"structures": {"eruption": erupted}})
lower = {f: t for f, t in teeth.items() if L.jaw_of(f) == "lower"}
for seed in (8, 9, 10):
    scan = ios_crowns(ph, transform=random_rigid(np.random.default_rng(seed), 25, 30))["lower"]
    for drop in (48, 47, 44, 31):
        h = fuse_jaw({f: v for f, v in scan.items() if f != drop}, lower, "lower", per_tooth=False)["handedness"]
        print(seed, drop, h.get("state"), h.get("why"), h.get("tooth_sets"), h.get("crown_fit_mean_mm"), h.get("mirrored_copy_crown_fit_mean_mm"))
    h = fuse_jaw(scan, lower, "lower", per_tooth=False)["handedness"]
    print(seed, "full", h.get("state"), h.get("why"))
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    up = ios_crowns(ph, transform=random_rigid(np.random.default_rng(600), 25, 30), seed=1)["upper"]
    write_ios_crowns({"upper": {f: v for f, v in up.items() if f in (11, 12, 13)}}, t / "scan", "PH")
    print(sorted(p.relative_to(t).as_posix() for p in t.rglob("*"))[:6])
    print(sorted(load_scan_crowns(t / "scan")))
