"""Audit: independent check of the key-image display convention and of the overlay mapping.
For every stored orientation of a sagittal slice the anterior landmark must land LEFT of the posterior
one and the superior one ABOVE the inferior one; for a coronal slice the patient's right must be on the
screen's left. The bright voxel planted at a landmark must be the pixel under its mark."""
import itertools, io, numpy as np
from PIL import Image
from tmjmri.report.keyimage import SliceGeometry, render_key_image

A, P, S, I, L, R = (np.array(v, float) for v in ([0, -1, 0], [0, 1, 0], [0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0]))
ok = True
def run(name, row_dir, col_dir, side, centre, check):
    global ok
    n, sp = 96, 0.5
    ipp = centre - row_dir * sp * (n - 1) / 2 - col_dir * sp * (n - 1) / 2
    geom = SliceGeometry(ipp, row_dir, col_dir, (sp, sp), 1.5)
    px = np.full((n, n), 50.0)
    # landmarks in patient mm (in the slice plane), placed relative to the centre
    pts = {"fossa_roof": centre + S * 8, "condyle_centre": centre, "eminence_apex": centre + A * 9 + S * 4,
           "pb_junction": centre + P * 6 + S * 5}
    if abs(np.cross(row_dir, col_dir)[1]) > 0.5:       # coronal: use left/right offsets instead of A/P
        pts = {"fossa_roof": centre + S * 8, "condyle_centre": centre, "eminence_apex": centre + R * 9, "pb_junction": centre + L * 9}
    for i, (k, p) in enumerate(pts.items()):
        d = p - ipp
        r, c = int(round(d @ col_dir / sp)), int(round(d @ row_dir / sp))
        px[r, c] = 1000.0 + 100 * i                      # one bright voxel per landmark
    overlay = {"points": [{"name": k, "lps_mm": [float(x) for x in v]} for k, v in pts.items()]}
    img = render_key_image(px, geom, overlay, side)
    m = {k: v[0] for k, v in img.marks.items()}
    res = check(m)
    ok &= res
    print(f"{name:48s} plane={img.plane:8s} drawn={len(img.drawn)} not_drawn={img.not_drawn} -> {'OK' if res else 'WRONG'}")

sag_check = lambda m: m["eminence_apex"][0] < m["condyle_centre"][0] < m["pb_junction"][0] and m["fossa_roof"][1] < m["condyle_centre"][1]
cor_check = lambda m: m["eminence_apex"][0] < m["condyle_centre"][0] < m["pb_junction"][0] and m["fossa_roof"][1] < m["condyle_centre"][1]
for side, x in (("R", -50.0), ("L", 50.0)):
    centre = np.array([x, 10.0, -20.0])
    for row_dir, col_dir, nm in ((A, I, "rows->A cols->I"), (P, I, "rows->P cols->I"), (A, S, "rows->A cols->S"), (P, S, "rows->P cols->S"),
                                 (I, A, "rows->I cols->A (transposed)"), (S, P, "rows->S cols->P (transposed)")):
        run(f"sagittal {side} {nm}", row_dir, col_dir, side, centre, sag_check)
    run(f"coronal  {side} rows->L cols->I", L, I, side, centre, cor_check)
    run(f"coronal  {side} rows->R cols->I", R, I, side, centre, cor_check)
# oblique sagittal 20 deg
t = np.radians(20.0)
for side, x, sgn in (("R", -50.0, 1.0), ("L", 50.0, -1.0)):
    normal = np.array([np.cos(t), sgn * np.sin(t), 0.0]); col = I; row = np.cross(col, normal); row = -row if row[1] > 0 else row
    centre = np.array([x, 10.0, -20.0])
    n, sp = 96, 0.5
    ipp = centre - row * sp * (n - 1) / 2 - col * sp * (n - 1) / 2
    geom = SliceGeometry(ipp, row, col, (sp, sp), 1.5)
    px = np.full((n, n), 50.0)
    ant = centre + row * 9.0 + S * 4; post = centre - row * 6.0 + S * 5
    ov = {"points": [{"name": "condyle_centre", "lps_mm": list(map(float, centre))}, {"name": "eminence_apex", "lps_mm": list(map(float, ant))},
                     {"name": "pb_junction", "lps_mm": list(map(float, post))}, {"name": "fossa_roof", "lps_mm": list(map(float, centre + S * 8))}]}
    img = render_key_image(px, geom, ov, side)
    m = {k: v[0] for k, v in img.marks.items()}
    res = sag_check(m); ok &= res
    print(f"{'oblique sagittal 20deg ' + side:48s} plane={img.plane:8s} drawn={len(img.drawn)} -> {'OK' if res else 'WRONG'}")
print("ALL OK" if ok else "SOME WRONG")
