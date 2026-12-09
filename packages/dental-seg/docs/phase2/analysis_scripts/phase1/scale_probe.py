import sys, time
import numpy as np
from alignerseg.synth import generate_jaw, to_scanner_frame
from alignerseg.infer import Predictor

pred = Predictor("models/teeth3ds_v1.pt", device="cpu")
for jaw, seed in (("lower", 0), ("upper", 3)):
    V, F, cls, present = generate_jaw(jaw, np.random.default_rng(seed))
    V = to_scanner_frame(V, jaw, np.random.default_rng(seed + 100))
    for s in (1.0, 2.54, 1 / 2.54):
        t = time.time()
        res = pred.predict(V * s, F, jaw, "probe")
        lab = np.asarray(res["labels"])
        teeth = [c for c in np.unique(lab) if 0 < c < 99]
        sizes = []
        Vc = np.asarray(res["canonical_vertices"]) if res.get("canonical_vertices") is not None else None
        for c in teeth:
            P = (V * s)[lab == c]
            P = P - P.mean(0)
            ev = np.sqrt(np.linalg.eigvalsh(np.cov(P.T)))[::-1]
            sizes.append(float(np.ptp(P @ np.linalg.eigh(np.cov(P.T))[1][:, -1])))
        conf = np.mean([t_["confidence"] for t_ in res["report"]["teeth"]]) if res["report"]["teeth"] else 0
        print(jaw, seed, f"scale {s:.3f}", f"{time.time()-t:.1f}s", "teeth", len(teeth), "true", int(np.sum(present)) if np.ndim(present) else present,
              "median size", round(float(np.median(sizes)), 2) if sizes else None, "conf", round(float(conf), 3),
              "flags", [f[:40] for f in res["report"]["flags"]][:4])
