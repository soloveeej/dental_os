"""Round 2 of stage 6, N2(b): the markers the wider numbers rule asks for (collections, the literal 2).
usage: patch_markers.py <package dir>"""
import sys
from pathlib import Path

SRC = Path(sys.argv[1]) / "src/dentalct"
MARKS = [  # file, line, text the line holds, the marker's reason
    ("analysis/bone.py", 94, "structure=np.ones((3, 3))", "the 8-neighbourhood of a grid (connectivity)"),
    ("analysis/context.py", 192, "np.zeros((0, 3))", "no point (three coordinates each)"),
    ("analysis/structures.py", 227, "c0 = len(r) // 2", "the middle sample"),
    ("analysis/structures.py", 250, '"lower": {"right": 4, "left": 3}', "FDI quadrants"),
    ("analysis/structures.py", 468, '(("upper", (16, 26)), ("lower", (46, 36)))',
     "FDI codes: the first molars the width is measured between"),
    ("analysis/structures.py", 516, "m.sum(axis=(1, 2))", "the axes of a slice"),
    ("analysis/teeth.py", 164, "np.full((4, len(centers)), np.nan)", "the four sectors (buccal, mesial, lingual, distal)"),
    ("analysis/findings.py", 75, "2 * np.sqrt(area / np.pi)", "a circle's diameter from its area"),
    ("analysis/findings.py", 335, '{"attention": 0, "note": 1, "experimental": 2}', "the severities' order"),
    ("fusion.py", 378, "structure=np.ones((3, 3, 3), dtype=bool)", "the 26-neighbourhood (connectivity)"),
    ("fusion.py", 686, "structure=np.ones((3, 3, 3), dtype=bool)", "the 26-neighbourhood (connectivity)"),
    ("io.py", 266, '("v", "<f4", (3, 3))', "the binary STL record (format)"),
    ("migrate.py", 489, "else (2, 0.0)", "the order of the three ranks"),
    ("postprocess.py", 112, "np.zeros((n + 1, 256), dtype=np.int32)", "one count per uint8 label value"),
    ("postprocess.py", 222, "((11, 21), (31, 41))", "FDI codes of the central incisors"),
    ("postprocess.py", 363, '"lower": {"right": 4, "left": 3}', "FDI quadrants"),
    ("postprocess.py", 371, "np.full((m + 1, 9), INF)", "positions 0-8 of a quadrant (0: none yet)"),
    ("postprocess.py", 372, "np.zeros((m + 1, 9), dtype=int)", "positions 0-8 of a quadrant"),
    ("report.py", 546, "(11, 21, 31, 41, 12, 22, 32, 42)", "FDI codes: the incisors, after the flagged teeth"),
    ("mesh.py", 50, "int(np.ceil(R / s)) + 2", "two voxels beyond the closing's reach: a wider crop closes alike"),
    ("mesh.py", 84, "s.stop - s.start + 2", "an empty voxel on each side (a closed surface)"),
]
files = {}
for rel, line, text, why in MARKS:
    lines = files.setdefault(rel, (SRC / rel).read_text(encoding="utf-8").split("\n"))
    s = lines[line - 1]
    assert text in s and "numeric:" not in s, (rel, line, s)
    lines[line - 1] = f"{s}  # numeric: {why}"
for rel, lines in files.items():
    (SRC / rel).write_text("\n".join(lines), encoding="utf-8")


def patch(rel, pairs):
    p = SRC / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (rel, a[:100], s.count(a))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8")


patch("geometry.py", [(
    "        self.x0 = -self.b / (2 * self.a) if abs(self.a) > 1e-9 else float(np.mean(xy[:, 0]))",
    "        self.x0 = (-self.b / (2 * self.a)  # numeric: the parabola's vertex (definition)\n"
    "                   if abs(self.a) > 1e-9 else float(np.mean(xy[:, 0])))")])
patch("predict.py", [(
    '    core = max(max_voxels // plane - 2 * margin, max(1, patch0 // int(slabs["min_core_patch_divisor"])))',
    '    context = 2 * margin  # numeric: the context on both sides of a slab\n'
    '    core = max(max_voxels // plane - context, max(1, patch0 // int(slabs["min_core_patch_divisor"])))')])
for rel in sorted(files) + ["geometry.py", "predict.py"]:
    for i, s in enumerate((SRC / rel).read_text(encoding="utf-8").split("\n"), 1):
        if len(s) > 120:
            print(f"long line {rel}:{i} ({len(s)})")
print("ok")
