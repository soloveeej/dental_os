import tempfile, time
from pathlib import Path
import numpy as np
from dentalct import labels as L
from dentalct.synthetic import PhantomConfig, make_phantom, ios_crowns, write_ios_crowns, random_rigid
from dentalct.analysis import analyze_case
from dentalct.fusion import fuse
t0 = time.time()
ph = make_phantom(PhantomConfig(spacing=0.4))
an = analyze_case(ph.hu, ph.labels, "phantom:main", trust_phantom_id=True, log=lambda *a: None)
print("analysis", round(time.time() - t0), "s")
T = random_rigid(np.random.default_rng(7), 25, 30)
crowns = ios_crowns(ph, transform=T)
mir = {jaw: {L.mirror_fdi(f): (V * np.array([-1.0, 1, 1]), F[:, ::-1].copy()) for f, (V, F) in teeth.items()}
       for jaw, teeth in crowns.items()}
for name, cr in (("true", crowns), ("mirrored", mir)):
    with tempfile.TemporaryDirectory() as d:
        write_ios_crowns(cr, Path(d) / "scan", "PH")
        t1 = time.time()
        res = fuse(ph.labels, [Path(d) / "scan"], Path(d) / "out", "PH", analysis=an, log=lambda *a: None)
        print(name, round(time.time() - t1), "s")
        for jaw in ("upper", "lower"):
            r = res[jaw]
            print(" ", jaw, "fit median", r.get("crown_fit_median_mm"), "dis", r.get("numbering_disagreements"), "hand", r.get("handedness"))
        print("  proposal", res["numbering_proposal"], "warnings", [e["warnings"] for e in res["scan_inputs"]])
