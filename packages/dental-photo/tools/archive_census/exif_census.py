# Q4 census from EXIF headers only (pixels are never decoded). Output: counts only - no names, no paths.
import os, sys, json, collections, datetime as dt
from PIL import Image
IMG = {".jpg", ".jpeg", ".png", ".nef", ".heic", ".tif", ".tiff", ".dng"}
MESH = {".stl", ".ply", ".obj"}
PHONE = {"apple", "samsung", "google", "xiaomi", "huawei", "oneplus", "oppo", "vivo", "motorola", "honor", "realme", "nothing"}
CAMERA = {"canon", "nikon", "nikon corporation", "sony", "fujifilm", "olympus", "om digital solutions", "panasonic", "leica", "pentax", "ricoh"}

def exif_of(path):
    try:
        with Image.open(path) as im:          # header only; no im.load()
            ex = im.getexif()
            sub = ex.get_ifd(0x8769) if ex else {}
            gps = ex.get_ifd(0x8825) if ex else {}
            make = (ex.get(0x010F) or "").strip().strip("\x00")
            model = (ex.get(0x0110) or "").strip().strip("\x00")
            date = sub.get(0x9003) or ex.get(0x0132)
            f35 = sub.get(0xA405)
            f = sub.get(0x920A)
            return {"make": make, "model": model, "date": str(date) if date else None, "f35": float(f35) if f35 else None,
                    "f": float(f) if f else None, "gps": bool(gps), "size": im.size, "ok": True}
    except Exception:
        return {"ok": False}

def klass(make, model):
    m = (make or "").lower()
    if not m: return "no_exif_camera"
    if any(p in m for p in PHONE): return "smartphone"
    if any(c in m for c in CAMERA): return "dslr_mirrorless"
    return "other"

def day_of(s):
    try: return dt.datetime.strptime(s[:10], "%Y:%m:%d").date()
    except Exception: return None

def units(root, unit_depth):
    """(unit_key, top_label, path) for every image; unit = folder at unit_depth (anonymised index)."""
    base = root.rstrip("/").count("/")
    for d, subdirs, files in os.walk(root):
        rel = d[len(root):].strip("/").split("/") if d != root else []
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in IMG or ext in MESH:
                top = rel[0] if rel else "(root)"
                unit = "/".join(rel[:unit_depth]) if len(rel) >= unit_depth else "/".join(rel) + "/(loose)"
                yield unit, top, os.path.join(d, f), ext

def census(root, unit_depth, label):
    tops = sorted({u[1] for u in units(root, unit_depth)})
    top_idx = {t: i + 1 for i, t in enumerate(tops)}
    per_unit = collections.defaultdict(lambda: {"imgs": 0, "days": collections.Counter(), "classes": collections.Counter(), "mesh": 0, "top": None})
    tot = collections.Counter(); models = collections.Counter(); f35s = []; months = collections.Counter(); sizes = collections.Counter()
    for unit, top, path, ext in units(root, unit_depth):
        u = per_unit[unit]; u["top"] = top_idx[top]
        if ext in MESH:
            u["mesh"] += 1; tot["mesh"] += 1; continue
        tot["images"] += 1; u["imgs"] += 1
        if ext == ".nef": tot["raw_nef"] += 1
        e = exif_of(path)
        if not e["ok"]:
            tot["unreadable_header"] += 1; u["classes"]["unknown"] += 1; continue
        c = klass(e["make"], e["model"]); tot[c] += 1; u["classes"][c] += 1
        if e["model"]: models[f"{e['make']} {e['model']}".strip()] += 1
        if e["gps"]: tot["with_gps"] += 1
        if e["f35"]: f35s.append(e["f35"])
        w, h = e["size"]; mp = w * h / 1e6
        sizes["<2 MP" if mp < 2 else "2-8 MP" if mp < 8 else "8-20 MP" if mp < 20 else ">=20 MP"] += 1
        d = day_of(e["date"]) if e["date"] else None
        if d: u["days"][d] += 1; months[d.strftime("%Y-%m")] += 1
        else: tot["no_date"] += 1
    out = {"label": label, "totals": dict(tot), "top_folders": len(tops)}
    unit_list = [u for k, u in per_unit.items() if u["imgs"] or u["mesh"]]
    real = [u for u in unit_list if u["imgs"]]
    sess = [n for u in real for n in u["days"].values()]
    out["units_with_images"] = len(real)
    out["units_with_mesh"] = sum(1 for u in unit_list if u["mesh"])
    out["units_with_mesh_and_images"] = sum(1 for u in unit_list if u["mesh"] and u["imgs"])
    out["sessions_dated"] = len(sess)
    out["sessions_by_size"] = {k: sum(1 for n in sess if lo <= n <= hi) for k, (lo, hi) in
                               {"1-4": (1, 4), "5-8": (5, 8), "9-15": (9, 15), "16-30": (16, 30), ">30": (31, 10**6)}.items()}
    out["units_by_number_of_sessions_ge9"] = dict(collections.Counter(min(sum(1 for n in u["days"].values() if n >= 9), 4) for u in real))
    spans = []
    for u in real:
        big = sorted(d for d, n in u["days"].items() if n >= 9)
        if len(big) >= 2: spans.append((big[-1] - big[0]).days)
    out["units_with_2plus_full_sessions"] = len(spans)
    out["span_days_first_to_last_full_session"] = {"<90": sum(s < 90 for s in spans), "90-365": sum(90 <= s <= 365 for s in spans), ">365": sum(s > 365 for s in spans)}
    out["unit_main_device"] = dict(collections.Counter(max(u["classes"], key=u["classes"].get) if u["classes"] else "none" for u in real))
    out["images_per_unit"] = sorted(u["imgs"] for u in real)
    by_top = collections.defaultdict(lambda: collections.Counter())
    for u in real:
        by_top[u["top"]]["units"] += 1; by_top[u["top"]]["images"] += u["imgs"]
        by_top[u["top"]]["units_with_session_ge9"] += int(any(n >= 9 for n in u["days"].values()))
    out["by_top_folder"] = {f"#{k}": dict(v) for k, v in sorted(by_top.items())}
    out["camera_models"] = models.most_common(12)
    out["focal35_mm"] = {"n": len(f35s), "median": sorted(f35s)[len(f35s)//2] if f35s else None,
                         "share_ge_85": round(sum(f >= 85 for f in f35s) / len(f35s), 2) if f35s else None}
    out["resolution"] = dict(sizes)
    out["months"] = dict(sorted(months.items()))
    return out

res = [census(sys.argv[1], 1, "photos"), census(sys.argv[2], 2, "5.2")]
for r in res:
    r["images_per_unit"] = {"n": len(r["images_per_unit"]), "median": r["images_per_unit"][len(r["images_per_unit"])//2] if r["images_per_unit"] else None,
                            "max": r["images_per_unit"][-1] if r["images_per_unit"] else None}
print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
