import sys, collections
sys.path.insert(0, "tests")
import numpy as np
from dentalct.synthetic import make_phantom, PhantomConfig
from dentalct.analysis import analyze_case
from dentalct import labels as L
import test_metamorphic as TM
ph = make_phantom(PhantomConfig(spacing=0.4))
a = analyze_case(ph.hu, ph.labels, "phantom:p", trust_phantom_id=True, log=lambda *x: None)
img = ph.labels
c = 2 * img.GetOrigin()[0] + (img.GetSize()[0] - 1) * img.GetSpacing()[0]
m = analyze_case(TM._reflected(ph.hu), TM._reflected(ph.labels, relabel=True), "phantom:m", trust_phantom_id=True, log=lambda *x: None)
bad = []
theirs = m["structures"].get("sinus_canal") or {}
for f, r in (a["structures"].get("sinus_canal") or {}).items():
    TM._diff(r, TM._get(theirs, L.mirror_fdi(int(f))), c, ("sinus_canal", int(f)), bad, places=True)
n_sc = len(bad)
pairs = {frozenset(int(x) for x in p["pair"]): p for p in (m.get("pairs") or {}).get("root_proximity") or []}
for p in (a.get("pairs") or {}).get("root_proximity") or []:
    q = pairs[frozenset(L.mirror_fdi(int(x)) for x in p["pair"])]
    TM._diff({k: v for k, v in p.items() if k != "pair"}, {k: v for k, v in q.items() if k != "pair"}, c,
             ("root_proximity", tuple(p["pair"])), bad, places=True)
print("sinus_canal place differences:", n_sc, "root_proximity:", len(bad) - n_sc)
for b in bad[:40]:
    print(b)
# which tooth carries the root-proximity point: distance of the point to each tooth's points
case = a["_case"]
for p in (a.get("pairs") or {}).get("root_proximity", [])[:6]:
    pt = np.array(p["point"]); fa, fb = p["pair"]
    da = np.linalg.norm(case.tooth_points(fa) - pt, axis=1).min(); db = np.linalg.norm(case.tooth_points(fb) - pt, axis=1).min()
    print(p["pair"], "point on", fa if da < db else fb, round(da, 2), round(db, 2))
