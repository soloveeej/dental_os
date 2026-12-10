import csv, sys
from pathlib import Path
import SimpleITK as sitk
sys.path.insert(0, "tests")
from test_datasets import _tf2_labels  # noqa
from dentalct.datasets import read_nnunet_dataset, build_dataset, lps_voxel_sha256, flip_raw
from dentalct.io import read_image
import json, tempfile
from dentalct.synthetic import PhantomConfig, make_phantom
tmp = Path(tempfile.mkdtemp(dir="/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit"))
root = tmp / "Dataset112_ToothFairy2"; (root / "imagesTr").mkdir(parents=True); (root / "labelsTr").mkdir()
for i, cid in enumerate(["F001", "P002"]):
    ph = make_phantom(PhantomConfig(spacing=1.0, seed=i))
    sitk.WriteImage(sitk.Cast(ph.hu, sitk.sitkInt16), str(root / "imagesTr" / f"{cid}_0000.mha"))
    sitk.WriteImage(ph.labels, str(root / "labelsTr" / f"{cid}.mha"))
(root / "dataset.json").write_text(json.dumps({"channel_names": {"0": "CT"}, "labels": _tf2_labels(), "numTraining": 2, "file_ending": ".mha"}))
cases = read_nnunet_dataset(root, "toothfairy2")
build_dataset(cases, tmp / "raw", "product", workers=1, target_spacing=1.0, log=lambda *a: None)
out = tmp / "raw" / "Dataset501_DentalCTv1"
rows = list(csv.DictReader(open(out / "manifest.csv")))
for r in rows:
    c = next(c for c in cases if c.case_id == r["case_id"])
    print(r["case_id"], r["voxel_sha256"][:12], lps_voxel_sha256(sitk.ReadImage(c.image))[:12], lps_voxel_sha256(read_image(c.image))[:12], lps_voxel_sha256(flip_raw(read_image(c.image), ()))[:12], c.image)
