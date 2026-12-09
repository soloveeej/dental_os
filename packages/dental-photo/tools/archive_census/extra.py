# GPS coordinates actually present? Full-session flow per month, new patients, exact duplicates between folders.
import os, sys, hashlib, collections, datetime as dt
from PIL import Image
IMG = {".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff"}
def walk(root, unit_depth):
    for d, _, files in os.walk(root):
        rel = d[len(root):].strip("/").split("/") if d != root else []
        for f in files:
            if os.path.splitext(f)[1].lower() in IMG:
                yield ("/".join(rel[:unit_depth]) if len(rel) >= unit_depth else "/".join(rel) + "/(loose)"), os.path.join(d, f)
gps_coords = collections.Counter(); sha = {}
for label, root, depth in (("photos", sys.argv[1], 1), ("5.2", sys.argv[2], 2)):
    days = collections.defaultdict(collections.Counter)
    for unit, p in walk(root, depth):
        try:
            with Image.open(p) as im:
                ex = im.getexif(); g = ex.get_ifd(0x8825) if ex else {}; sub = ex.get_ifd(0x8769) if ex else {}
                if g:
                    gps_coords[(label, "has_lat_lon" if (2 in g and 4 in g) else "gps_ifd_without_coordinates")] += 1
                s = str(sub.get(0x9003) or ex.get(0x0132) or "")
                d = dt.datetime.strptime(s[:10], "%Y:%m:%d").date() if s[:4].isdigit() else None
                if d: days[unit][d] += 1
        except Exception:
            pass
        with open(p, "rb") as fh:
            sha.setdefault(hashlib.sha256(fh.read()).hexdigest(), set()).add(label)
    full = collections.Counter(); first = collections.Counter()
    for unit, c in days.items():
        fs = sorted(d for d, n in c.items() if n >= 9)
        for d in fs: full[d.strftime("%Y-%m")] += 1
        if fs: first[fs[0].strftime("%Y-%m")] += 1
    recent = [m for m in sorted(set(full) | set(first)) if m >= "2024-08"]
    print(f"== {label}: full sessions (>=9 photos on one day) and patients whose FIRST full session falls in the month")
    for m in recent: print(f"  {m}: full sessions {full[m]:3d}, new patients {first[m]:3d}")
    yrs = collections.Counter()
    for m, n in full.items(): yrs[m[:4]] += n
    print("  full sessions per year:", dict(sorted(yrs.items())))
print("GPS:", dict(gps_coords))
print("identical files present in both folders:", sum(1 for v in sha.values() if len(v) == 2))
