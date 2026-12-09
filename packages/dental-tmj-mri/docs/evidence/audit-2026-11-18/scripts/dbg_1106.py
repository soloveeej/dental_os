"""Audit helper: re-run the body of the failing test and print what the importer produced."""
import json, sys, tempfile, pathlib
sys.path.insert(0, sys.argv[1])  # tests dir of the package (helpers live there)
import test_decisions_1106 as t
tmp = pathlib.Path(tempfile.mkdtemp(prefix="audit1106_"))
src = tmp / "src"
t._dicom_cohort(src)
t._edit(t._series_dir(src / "SYNTH0001", 5), lambda i, ds: setattr(ds, "ImageType", ["DERIVED", "SECONDARY"]))
t._edit(t._series_dir(src / "SYNTH0002", 4), lambda i, ds: delattr(ds, "PixelSpacing"))
res = t.import_dataset(t._dicom_manifest(tmp), src, tmp / "out", **t._prov(tmp, src))
print("exclusions:", json.dumps(res.card["exclusions"]))
rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
for r in rows:
    print(r.get("excluded"), r.get("exclusion_reason") or r.get("reason"), json.dumps(r.get("mm")), {k: r[k] for k in r if k in ("role", "series_role", "plane", "side", "kind")})
print("keys:", sorted(rows[0].keys()))
