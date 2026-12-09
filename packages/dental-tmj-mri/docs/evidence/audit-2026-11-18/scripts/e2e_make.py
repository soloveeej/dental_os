"""Audit smoke: a synthetic DICOM cohort and its manifest for an end-to-end CLI run."""
import sys, pathlib, zipfile
sys.path.insert(0, sys.argv[1])
from test_datasets import _dicom_cohort, _dicom_manifest
tmp = pathlib.Path(sys.argv[2]); tmp.mkdir(parents=True, exist_ok=True)
src = tmp / "src"
_dicom_cohort(src)
man = _dicom_manifest(tmp)
arc = tmp / "received.zip"
with zipfile.ZipFile(arc, "w") as zf:
    for f in sorted(src.rglob("*")):
        if f.is_file():
            zf.write(f, "delivery/" + f.relative_to(src).as_posix())
print(man)
