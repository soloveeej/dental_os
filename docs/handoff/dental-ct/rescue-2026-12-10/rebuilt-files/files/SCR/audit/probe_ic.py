"""The interdental entries of the test phantom (spacing 0.4 mm, package configuration): contact, gap, contact-to-crest.
usage: PYTHONPATH=<src> python probe_ic.py <out.json>"""
import json
import sys

from dentalct.analysis import analyze_case
from dentalct.synthetic import PhantomConfig, make_phantom
from dentalct.io import to_json

ph = make_phantom(PhantomConfig(spacing=0.4))
res = to_json(analyze_case(ph.hu, ph.labels, "phantom:main", trust_phantom_id=True, log=lambda *a: None))
inter = res["pairs"]["interdental"]
rows = [{k: e.get(k) for k in ("pair", "contact_point", "contact_gap_mm", "space_mm", "contact_to_crest_mm")}
        | {"na": (e.get("not_assessed") or {})} for e in inter]
json.dump(rows, open(sys.argv[1], "w"), indent=1)
for i, r in enumerate(rows):
    print(i, r["pair"], r["contact_point"], "gap", r["contact_gap_mm"], "c2c", r["contact_to_crest_mm"])
