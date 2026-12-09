import sys, pathlib, csv, zipfile
sys.path.insert(0, sys.argv[1])
from test_datasets import _image2d_cohort, _image2d_manifest
tmp = pathlib.Path(sys.argv[2]); tmp.mkdir(parents=True, exist_ok=True)
src = tmp / "src"
_image2d_cohort(src)
rows = list(csv.reader(open(src / "labels.csv", encoding="utf-8")))
rows[3][1] = "ZZUNMAPPED Petrenko 12.03.2025"            # a native label value the manifest does not map
csv.writer(open(src / "labels.csv", "w", newline="", encoding="utf-8")).writerows(rows)
print(_image2d_manifest(tmp, "unmapped_2d"))
with zipfile.ZipFile(tmp / "received.zip", "w") as zf:
    for f in sorted(src.rglob("*")):
        if f.is_file(): zf.write(f, f.relative_to(src).as_posix())
