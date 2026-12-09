"""Time candidate A's crop step on synthetic jaws at the density of real Teeth3DS+ scans.

Run 2-1's import report: median 227,633 faces (p90 312,358), median 14 teeth. Prints seconds per scan for
estimate_frame and for all crops of one scan, at two densities.
"""
import sys
import time

import numpy as np

sys.path.insert(0, "/home/claude/p1/dental-seg/src")
from alignerseg.canonical import estimate_frame  # noqa: E402
from alignerseg.fdi import class_to_fdi  # noqa: E402
from alignerseg.synth import generate_jaw  # noqa: E402
from dentalseg import cand_a  # noqa: E402

for spacing in (0.16, 0.13):
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(5), spacing=spacing, missing_prob=0.0,
                                third_molar_prob=0.0)
    fdi = class_to_fdi(cls, "lower")
    t0 = time.perf_counter()
    frame = estimate_frame(V, F)
    t1 = time.perf_counter()
    crops = list(cand_a.training_crops("SYN", V, F, fdi, cand_a.CropConfig(), np.random.default_rng(0), frame=frame))
    t2 = time.perf_counter()
    sizes = [len(c[2]) for c in crops]
    print(f"spacing {spacing}: {len(F)} faces, {len(crops)} teeth; frame {t1 - t0:.1f} s; crops {t2 - t1:.1f} s "
          f"({(t2 - t1) / max(len(crops), 1):.2f} s per tooth); crop faces {min(sizes)}..{max(sizes)}", flush=True)
