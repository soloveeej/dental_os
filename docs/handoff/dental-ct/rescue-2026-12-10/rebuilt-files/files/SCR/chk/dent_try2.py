import json, time, sys
from pathlib import Path
from dentalct.synthetic import PhantomConfig, make_phantom
from dentalct.analysis import analyze_case
from dentalct.analysis.pipeline import planner_export, to_json
from dentalct.report import build_report
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
ph = make_phantom(PhantomConfig(spacing=0.6, germs=(33, 35, 43, 45)))
t = time.time()
r = analyze_case(ph.hu, ph.labels, "phantom:mixed", log=lambda *a: None)
print("blocked", time.time() - t, r.get("blocked"), r["qa"]["status"], list(r["not_assessed"])[:4])
pl = planner_export(r)
print(json.dumps(to_json(pl))[:300])
build_report(r, out / "mixed.html")
t = time.time()
r2 = analyze_case(ph.hu, ph.labels, "phantom:adult", log=lambda *a: None, patient={"age": "034Y"})
print("adult", round(time.time() - t), r2.get("blocked"), r2["qa"]["dentition"].get("segments", {}).keys())
pl2 = planner_export(r2)
print(sorted(pl2["teeth"]), pl2.get("not_assessed"))
build_report(r2, out / "adult.html", figures=False)
