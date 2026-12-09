import time
import numpy as np
from dentalct.synthetic import PhantomConfig, make_phantom, ios_crowns, random_rigid
t = time.time()
ph = make_phantom(PhantomConfig(spacing=0.4))
print("phantom", round(time.time() - t, 1), "s")
T = random_rigid(np.random.default_rng(7), 25, 30)
cr = ios_crowns(ph, transform=T)
for jaw, teeth in cr.items():
    nf = sum(len(F) for V, F in teeth.values()); nv = sum(len(V) for V, F in teeth.values())
    V = np.vstack([V for V, F in teeth.values()])
    ext = V.max(0) - V.min(0)
    print(jaw, len(teeth), "teeth", nv, "vertices", nf, "faces; extent", np.round(ext, 1), sorted(teeth))
