# Per-year flow from EXIF dates only: full sessions (>=9 photos on one day) and patients whose FIRST full session
# falls in that year. Counts only.
import os, sys, collections, datetime as dt
from PIL import Image
IMG = {".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff"}
def walk(root, unit_depth):
    for d, _, files in os.walk(root):
        rel = d[len(root):].strip("/").split("/") if d != root else []
        for f in files:
            if os.path.splitext(f)[1].lower() in IMG:
                yield ("/".join(rel[:unit_depth]) if len(rel) >= unit_depth else "/".join(rel) + "/(loose)"), os.path.join(d, f)
for label, root, depth in (("photos", sys.argv[1], 1), ("5.2", sys.argv[2], 2)):
    days = collections.defaultdict(collections.Counter)
    for unit, p in walk(root, depth):
        try:
            with Image.open(p) as im:
                ex = im.getexif(); sub = ex.get_ifd(0x8769) if ex else {}
                s = str(sub.get(0x9003) or ex.get(0x0132) or "")
                if s[:4].isdigit(): days[unit][dt.datetime.strptime(s[:10], "%Y:%m:%d").date()] += 1
        except Exception:
            pass
    full = collections.Counter(); new = collections.Counter(); last = None
    for unit, c in days.items():
        fs = sorted(d for d, n in c.items() if n >= 9)
        for d in fs: full[d.year] += 1
        if fs: new[fs[0].year] += 1
        for d in c: last = d if last is None or d > last else last
    print(label, "full sessions/yr:", dict(sorted(full.items())), "| new patients/yr:", dict(sorted(new.items())), "| latest photo month:", last.strftime("%Y-%m") if last else None)
