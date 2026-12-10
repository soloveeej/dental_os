import sys
sys.path.insert(0, "tests")
import numpy as np
from dentalct import labels as L
from dentalct.synthetic import make_phantom
import test_metamorphic as TM
from dentalct.analysis import analyze_case
ph = make_phantom()
a = analyze_case(ph.hu, ph.labels, "phantom:p", trust_phantom_id=True, log=lambda *x: None)
img = ph.labels
c = 2 * img.GetOrigin()[0] + (img.GetSize()[0] - 1) * img.GetSpacing()[0]
m = analyze_case(TM._reflected(ph.hu), TM._reflected(ph.labels, relabel=True), "phantom:m", trust_phantom_id=True, log=lambda *x: None)
def idd(res):
    return {frozenset(p["pair"]): p for p in res["pairs"]["interdental"]}
A, M = idd(a), idd(m)
def tads(res):
    return {frozenset(p["pair"]): p for p in res["structures"]["tad_sites"]}
TA, TMm = tads(a), tads(m)
for pair in [(14, 15), (14, 13), (12, 13), (24, 25)]:
    k = frozenset(pair); km = frozenset(L.mirror_fdi(f) for f in pair)
    p, q = A.get(k), M.get(km)
    if not p or not q:
        print(pair, "missing"); continue
    cp = np.array(p["contact_point"]); cq = np.array(q["contact_point"])
    print(pair, "contact", cp.round(2).tolist(), "mirror-reflected", [round(c - cq[0], 2), cq[1], cq[2]],
          "c2c", p.get("contact_to_crest_mm"), q.get("contact_to_crest_mm"), "gap", p.get("contact_gap_mm"), q.get("contact_gap_mm"))
    print("   tad", TA.get(k, {}).get("inter_radicular_mm"), TMm.get(km, {}).get("inter_radicular_mm"))
