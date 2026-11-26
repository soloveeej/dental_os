"""Peak memory and time of the bone's surface on a clinic-sized synthetic label map (n^3 voxels of 0.16 mm: a bone
block with a canal of radius 1.3 mm through it).  predict keeps the native voxel (prepare_volume, min_spacing None),
so a Sirona map of 8 x 8 cm at 0.16 mm has ~500^3 voxels.

argv: <out dir> <n> <old|fill|new>:  old = the bone meshed alone (as before the fix: mask_to_mesh of the bone);
fill = bone_with_canals alone; new = export_meshes of the bone (the fill, then the mesh).  One mode per process.
"""
import resource
import sys
import time
from pathlib import Path

import numpy as np
import SimpleITK as sitk

from dentalct import labels as L
from dentalct import mesh as M

out, n, mode = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
sp = 0.16
arr = np.zeros((n, n, n), np.uint8)
z0, z1, y0, y1, x0, x1 = int(.3 * n), int(.7 * n), int(.15 * n), int(.85 * n), int(.15 * n), int(.85 * n)
arr[z0:z1, y0:y1, x0:x1] = L.MANDIBLE
r = 1.3 / sp
zz, yy = np.ogrid[:n, :n]
disk = (zz - n / 2) ** 2 + (yy - n / 2) ** 2 <= r * r
sub = arr[:, :, int(.1 * n):int(.9 * n)]
sub[disk] = L.CANAL_LEFT
img = sitk.GetImageFromArray(arr)
img.SetSpacing((sp, sp, sp))
rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
t = time.time()
if mode == "old":
    res = M.mask_to_mesh(arr == L.MANDIBLE, img, target_faces=60000)
elif mode == "fill":
    m = M.bone_with_canals(arr, L.MANDIBLE, (sp, sp, sp))
    print("filled canal voxels:", int((m & (arr == L.CANAL_LEFT)).sum()), "of", int((arr == L.CANAL_LEFT).sum()))
else:
    M.export_meshes(img, out / "new", "S", values=[L.MANDIBLE])
dt = time.time() - t
rss1 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(f"n={n} ({n ** 3 / 1e6:.1f} M voxels at {sp} mm), {mode}: {dt:.1f} s; peak RSS before {rss0:.0f} MB, "
      f"after {rss1:.0f} MB (+{rss1 - rss0:.0f} MB, {(rss1 - rss0) * 2 ** 20 / n ** 3:.1f} B/voxel)")
