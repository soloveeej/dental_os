import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")
from dentalseg import numbering2 as n2  # noqa: E402
from alignerseg.fdi import class_to_fdi  # noqa: E402
R = Path(sys.argv[1]); names = sys.argv[2:]
gts = {r["name"]: r for r in n2.read_records(R / "gt_test.jsonl")}
preds = {r["name"]: r for r in n2.read_records(R / "records_teeth3ds_v1_test.jsonl")}
for nm in names:
    for kind, rec in (("GT  ", gts.get(nm)), ("v1  ", preds.get(nm))):
        if not rec or not rec.get("regions"):
            print(nm, kind, "no record"); continue
        reg = rec["regions"]
        fdi = class_to_fdi(np.array(reg["classes"]), rec["jaw"])
        cells = [f"{f}:{w:.1f}/{b:.1f}/{h:.1f}" for f, w, b, h in zip(fdi, reg["width_mm"], reg["bl_mm"], reg["h_mm"])]
        print(f"{nm} {kind} " + " ".join(cells))
