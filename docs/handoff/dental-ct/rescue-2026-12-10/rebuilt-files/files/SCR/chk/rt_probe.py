"""How exactly does a NIfTI round trip keep spacing, origin and direction?"""
import numpy as np
import SimpleITK as sitk

out = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rt/x.nii.gz"
rng = np.random.default_rng(1)


def rot(ax, deg):
    t = np.radians(deg)
    c, s = np.cos(t), np.sin(t)
    R = {"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
         "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[ax]
    return np.array(R, dtype=float)


dirs = {"identity": np.eye(3), "flip_xy": np.diag([-1.0, -1.0, 1.0]), "perm": np.array([[0, 1, 0], [1, 0, 0], [0, 0, -1.0]]),
        "rot_z_1.3": rot("z", 1.3), "rot_xz": rot("x", 7.1) @ rot("z", -3.3), "rot_big": rot("y", 33.0) @ rot("x", 12.0)}
origins = [(0.0, 0.0, 0.0), (-80.1234, -61.75, 12.6), (-105.4, -120.2, 345.6), (123.456789, -987.654321, 543.21)]
spacings = [(0.3, 0.3, 0.3), (0.125, 0.125, 0.2), (0.4, 0.4, 0.4)]
bad = {"f32_spacing": 0, "f32_origin": 0, "f32_dir": 0, "r5_origin": 0, "r5_dir": 0, "r4_dir": 0}
n = 0
for dn, D in dirs.items():
    for o in origins:
        for sp in spacings:
            img = sitk.Image(8, 8, 8, sitk.sitkUInt8)
            img.SetSpacing(sp); img.SetOrigin(o); img.SetDirection(D.flatten().tolist())
            sitk.WriteImage(img, out)
            b = sitk.ReadImage(out)
            n += 1
            f32 = lambda v: np.asarray(v, dtype=np.float32)
            bad["f32_spacing"] += not np.array_equal(f32(img.GetSpacing()), f32(b.GetSpacing()))
            bad["f32_origin"] += not np.array_equal(f32(img.GetOrigin()), f32(b.GetOrigin()))
            bad["f32_dir"] += not np.array_equal(f32(img.GetDirection()) + np.float32(0), f32(b.GetDirection()) + np.float32(0))
            bad["r5_origin"] += not np.array_equal(np.round(img.GetOrigin(), 5), np.round(b.GetOrigin(), 5))
            bad["r5_dir"] += not np.array_equal(np.round(img.GetDirection(), 5) + 0.0, np.round(b.GetDirection(), 5) + 0.0)
            bad["r4_dir"] += not np.array_equal(np.round(img.GetDirection(), 4) + 0.0, np.round(b.GetDirection(), 4) + 0.0)
            if dn.startswith("rot") and o == origins[2] and sp == spacings[0]:
                print(dn, "max dir diff", np.abs(np.array(img.GetDirection()) - np.array(b.GetDirection())).max())
print(n, "cases; mismatches:", bad)
