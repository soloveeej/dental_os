"""The test phantom's pairs (interdental, TAD sites, root proximity) and closest points, with the dental-ct on
PYTHONPATH - run once per tree:  python probe_pairs.py <out.json> [spacing]"""
import json
import sys

from dentalct.analysis import analyze_case
from dentalct.synthetic import PhantomConfig, make_phantom

sp = float(sys.argv[2]) if len(sys.argv) > 2 else 0.4
ph = make_phantom(PhantomConfig(spacing=sp))
a = analyze_case(ph.hu, ph.labels, "phantom:main", trust_phantom_id=True, log=lambda *x: None)
pairs = a.get("pairs") or {}
out = {"interdental": {}, "tad": {}, "proximity": {}, "closest": {}}
for d in pairs.get("interdental") or []:
    k = "-".join(str(x) for x in d["pair"])
    out["interdental"][k] = {x: d.get(x) for x in ("contact_point", "contact_gap_mm", "space_mm", "contact_to_crest_mm")}
    out["interdental"][k]["na"] = d.get("not_assessed")
for d in (a["structures"].get("tad_sites") or []):
    k = "-".join(str(x) for x in d["pair"])
    out["tad"][k] = {"mm": d.get("inter_radicular_mm"), "na": d.get("not_assessed")}
for d in pairs.get("root_proximity") or []:
    k = "-".join(str(x) for x in d["pair"])
    out["proximity"][k] = {x: d.get(x) for x in ("min_root_distance_mm", "at_height_above_apex_mm", "point")}
for f, r in (a["structures"].get("sinus_canal") or {}).items():
    out["closest"][str(f)] = {x: r.get(x) for x in ("closest_point", "min_root_distance_mm")}
json.dump(out, open(sys.argv[1], "w"), indent=1, default=str)
print("ok", len(out["interdental"]), len(out["tad"]), len(out["proximity"]), len(out["closest"]))
