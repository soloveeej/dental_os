"""Shorter markers where the first ones made lines over 120.  usage: patch_markers2.py <package dir>"""
import sys
from pathlib import Path

SRC = Path(sys.argv[1]) / "src/dentalct"


def patch(rel, pairs):
    p = SRC / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (rel, a[:100], s.count(a))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8")


patch("fusion.py", [
    ("structure=np.ones((3, 3, 3), dtype=bool))  # numeric: the 26-neighbourhood (connectivity)\n"
     "    if n", "structure=np.ones((3, 3, 3), dtype=bool))  # numeric: 26-neighbourhood\n    if n")
    if False else ("lab, n = ndimage.label(arr == L.CROWN, structure=np.ones((3, 3, 3), dtype=bool))  # numeric: the "
                   "26-neighbourhood (connectivity)",
                   "lab, n = ndimage.label(arr == L.CROWN, structure=np.ones((3, 3, 3), dtype=bool))  # numeric: "
                   "26-neighbourhood"),
    ("n = ndimage.label(arr == old, structure=np.ones((3, 3, 3), dtype=bool))[1]  # numeric: the 26-neighbourhood "
     "(connectivity)", "n = ndimage.label(arr == old, structure=np.ones((3, 3, 3), dtype=bool))[1]  # numeric: "
     "26-neighbourhood")])
patch("analysis/findings.py", [("  # numeric: a circle's diameter from its area", "  # numeric: a diameter from an area")])
patch("analysis/structures.py", [
    ('"lower": {"right": 4, "left": 3}}[jaw][side]  # numeric: FDI quadrants',
     '"lower": {"right": 4, "left": 3}}[jaw][side]  # numeric: quadrants'),
    ('    for jaw, (fr_r, fr_l) in (("upper", (16, 26)), ("lower", (46, 36))):  # numeric: FDI codes: the first molars '
     'the width is measured between',
     '    # the width is measured between the first molars\n'
     '    for jaw, (fr_r, fr_l) in (("upper", (16, 26)), ("lower", (46, 36))):  # numeric: FDI codes')])
patch("io.py", [("  # numeric: the binary STL record (format)", "  # numeric: STL format")])
patch("mesh.py", [
    ("    pad = [int(np.ceil(R / s)) + 2 for s in sp]  # numeric: two voxels beyond the closing's reach: a wider crop "
     "closes alike",
     "    # the crop holds the closing's reach and two voxels beyond it: a wider crop closes alike\n"
     "    pad = [int(np.ceil(R / s)) + 2 for s in sp]  # numeric: a margin"),
    ("  # numeric: an empty voxel on each side (a closed surface)", "  # numeric: an empty border voxel")])
patch("report.py", [("  # numeric: FDI codes: the incisors, after the flagged teeth", "  # numeric: FDI codes (incisors)")])
for rel in ("fusion.py", "analysis/findings.py", "analysis/structures.py", "io.py", "mesh.py", "report.py"):
    for i, s in enumerate((SRC / rel).read_text(encoding="utf-8").split("\n"), 1):
        if len(s) > 120 and "numeric:" in s:
            print(f"long marked line {rel}:{i} ({len(s)})")
print("ok")
