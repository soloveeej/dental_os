import sys, tempfile
from pathlib import Path
import numpy as np, SimpleITK as sitk
from dentalct import cli
d = Path(tempfile.mkdtemp())
assert cli.main(["phantom", str(d / "ph"), "--name", "swap", "--scan", "--spacing", "0.6"]) == 0
lab = d / "ph" / "phantom-swap_cbct_labels.nii.gz"
img = sitk.ReadImage(str(lab)); a = sitk.GetArrayFromImage(img)
b = np.where(a == 12, 13, np.where(a == 13, 12, a)); o = sitk.GetImageFromArray(b); o.CopyInformation(img)
sitk.WriteImage(o, str(lab))
image = d / "ph" / "phantom-swap_cbct.nii.gz"
print("confirm", cli.main(["confirm-orientation", str(image), "--by", "D1"]))
cli.main(["analyze", "--image", str(image), "--labels", str(lab), "--no-figures", "--scan", str(d / "ph" / "scan"), "--renumber-from-scan", "--out", str(d / "a")])
