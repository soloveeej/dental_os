import json, re, sys
sys.path.insert(0, "tests")
import numpy as np, SimpleITK as sitk
from dentalct.synthetic import PhantomConfig, make_phantom, ios_crowns, write_ios_crowns
from dentalct.fusion import fuse, renumber_from_scan
from dentalct.qa import dentition as DQ, orientation as OQ
from dentalct import labels as L
ph = make_phantom(PhantomConfig(spacing=0.6))
arr = sitk.GetArrayFromImage(ph.labels).copy()
arr[arr == 33] = 43
wrong = sitk.GetImageFromArray(arr); wrong.CopyInformation(ph.labels)
print("signs before", DQ.signs(wrong)["objects_per_segment"])
from pathlib import Path
import tempfile
d = Path(tempfile.mkdtemp())
write_ios_crowns(ios_crowns(ph), d / "scans", "X")
dent = DQ.assess(wrong, None)
ori = OQ.assess(wrong, study_kind="phantom", trust_phantom_id=True)
print("dent", dent["blocked"], dent["basis"], "ori", ori["status"])
f0 = fuse(wrong, [d / "scans"], d / "f", "X", analysis=None, per_tooth=False, log=print, dentition=dent, orientation=ori)
new, ch = renumber_from_scan(wrong, f0)
print("changes", ch)
print("signs after", DQ.signs(new)["objects_per_segment"], DQ.assess(new, None)["basis"])
