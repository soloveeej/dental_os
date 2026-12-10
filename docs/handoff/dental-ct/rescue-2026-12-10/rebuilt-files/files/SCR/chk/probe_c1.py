"""Probe for the C1 guard: lists of numbers under side keys in the analysis JSON (0.8 mm phantom)."""
from dentalct.analysis import analyze_case
from dentalct.analysis import status as ST
from dentalct.analysis.pipeline import to_json
from dentalct.synthetic import PhantomConfig, make_phantom

ph = make_phantom(PhantomConfig(spacing=0.8))
r = analyze_case(ph.hu, ph.labels, "phantom:probe", log=lambda *a: None)


def side_lists(j):
    out = []
    for path, node in ST.walk(j):
        for side in ("buccal", "lingual", "mesial", "distal"):
            v = node.get(side)
            if isinstance(v, list) and any(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
                out.append((".".join(map(str, path)), side))
    return out


print("clean:", side_lists(to_json(r))[:5])
for f, t in r["teeth"].items():
    if (t.get("bone") or {}).get("_profile") is not None:
        t["bone"]["profile"] = t["bone"]["_profile"]
print("mutant:", len(side_lists(to_json(r))), side_lists(to_json(r))[:2])
b = r["teeth"][11].get("bone") or {}
print("bone keys:", sorted(b))
prof = b.get("_profile")
print("profile type:", type(prof), (sorted(prof) if isinstance(prof, dict) else None))
