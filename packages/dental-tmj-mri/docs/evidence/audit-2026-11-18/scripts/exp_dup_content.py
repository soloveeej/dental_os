"""Audit experiment: the same image bytes under two patient keys. Does the import notice, and can
the two copies land in different splits while the leakage check says 'pass'? Synthetic PNGs."""
import sys, json, csv, shutil, tempfile, pathlib, collections
sys.path.insert(0, sys.argv[1])
from test_datasets import _png, _prov, _write_manifest, _manifest
from tmjmri.datasets.importer import import_dataset

tmp = pathlib.Path(tempfile.mkdtemp(prefix="audit_dup_"))
src = tmp / "src"
table = [("key", "label", "hospital")]
n = 40
for k in range(n):
    pid = f"p{k:03d}"
    for side in ("L", "R"):
        for mouth in ("closed", "open"):
            _png(src / pid / f"{side}_{mouth}.png", 4 * k + 2 * (side == "R") + (mouth == "open"))
            table.append((f"{pid}/{side}_{mouth}.png", "ADD" if k % 2 else "normal", "H1"))
# patients p900..p919 are byte-identical copies of p000..p019 (the same person under another record number)
for k in range(20):
    shutil.copytree(src / f"p{k:03d}", src / f"p{900 + k:03d}")
    for side in ("L", "R"):
        for mouth in ("closed", "open"):
            table.append((f"p{900 + k:03d}/{side}_{mouth}.png", "ADD" if k % 2 else "normal", "H1"))
with open(src / "labels.csv", "w", newline="", encoding="utf-8") as fh:
    csv.writer(fh).writerows(table)
data = _manifest("template_image2d_cohort", id="dup_2d", status="unverified_layout", access="open")
data["source"]["path_regex"] = r"(?P<key>(?P<patient>p\d{3})/(?P<side>[LR])_(?P<mouth>closed|open)\.png)$"
data["source"]["table"] = {"path": "labels.csv", "key_column": "key", "item_key": "group:key"}
data["splits"]["ratios"] = {"train": 0.7, "val": 0.15, "test": 0.15}
res = import_dataset(_write_manifest(tmp, data), src, tmp / "out", **_prov(tmp, src))
card = res.card
print("splits.patients:", card["splits"]["patients"], "| leakage_check:", card["splits"]["leakage_check"])
print("gate_stage1:", card["gate_stage1"])
print("card keys:", sorted(card.keys()))
print("limitations:", card.get("limitations"))
rows = list(csv.DictReader(open(res.private_dir / "map.csv", encoding="utf-8")))
items = {json.loads(x)["item_ref"]: json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()}
split_of_patient = {}
for r in rows:
    pid = r["source_paths"].split("/")[0]
    it = items.get(r["item_ref"])
    if it and it.get("split"):
        split_of_patient[pid] = it["split"]
cross = [(f"p{k:03d}", split_of_patient.get(f"p{k:03d}"), f"p{900+k:03d}", split_of_patient.get(f"p{900+k:03d}")) for k in range(20)]
diff = [c for c in cross if c[1] != c[3]]
print(f"identical-content patient pairs: {len(cross)}; pairs split across different splits: {len(diff)}")
print("examples:", diff[:6])
print("any word 'duplic' in data_card.json:", "duplic" in json.dumps(card).lower())
