import sys, tempfile
from pathlib import Path
import numpy as np
sys.path.insert(0, "tests")
from dentalct import labels as L
from dentalct.fusion import fuse
from dentalct.synthetic import PhantomConfig, ios_crowns, make_phantom, random_rigid, write_ios_crowns
from test_audit_17_11 import _relabel

ph = make_phantom(PhantomConfig())
lab = _relabel(ph.labels, lambda a: np.where(a == 14, L.MAXILLA, a))
up = ios_crowns(ph, transform=random_rigid(np.random.default_rng(600), 25, 30), seed=1)["upper"]
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    write_ios_crowns({"upper": {f: v for f, v in up.items() if f in (11, 12, 13, 14, 15, 16, 17, 21, 22, 23)}}, t / "scan", "PH")
    lines = []
    res = fuse(lab, [t / "scan"], t / "o", "PH", analysis=None, per_tooth=False, log=lines.append)
    print(sorted(res))
    print(lines[:8])
