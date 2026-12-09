"""Two synthetic lower jaws: one named as it is, one named as an upper jaw (a deliberately swapped name)."""
import sys
from pathlib import Path
import numpy as np
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
for seed, name in ((3, "SWAPDEMO_upper.ply"), (3, "SAMEDEMO_lower.ply")):
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(seed))
    save_ply(out / name, V, F)
print(sorted(p.name for p in out.iterdir()))
