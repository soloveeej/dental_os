#!/usr/bin/env python3
"""Q4 view census. Runs on the clinic's computer; photos and names never leave it.

Sessions are rebuilt exactly as in the EXIF census: a patient folder (unit) and one EXIF day with >= 9 photos.

Pass 1 (features, resumable within a time budget): every decodable photo of those sessions is decoded small
(JPEG draft 1/8), faces are searched with OpenCV Haar cascades (frontal; profile in both directions) and colour
fractions are measured. Results go to a local cache next to this script.

Pass 2 (estimates): thresholds turn features into view estimates. stdout gets ONLY aggregate counts, histograms
and anonymous sequence patterns. Two CSV files are written for the doctor into --out; they contain folder names,
so they stay on this computer:
  views_by_photo.csv   per-photo estimate, for a spot check
  candidates.csv       one row per patient folder with a >= 9-photo session: the re-consent list

Usage:
  q4_views.py PHOTOS_ROOT ARCHIVE_ROOT --out DIR [--budget SEC] [--labels-only] [--thresholds JSON]
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import json
import multiprocessing as mp
import os
import time

import numpy as np
from PIL import Image, ImageOps

IMG = {".jpg", ".jpeg", ".png", ".nef", ".heic", ".tif", ".tiff", ".dng"}   # same set as the EXIF census
DECODABLE = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
MESH = {".stl", ".ply", ".obj"}
MIN_SESSION = 9
OUT_PREFIX = "_Q4"            # our own output folders are never walked
DEFAULT_T = {"face_size": 0.15, "face_red_max": 0.08, "smile": 0.06, "red": 0.10, "skin": 0.20, "io_min": 5}
LETTER = {"rest": "R", "smile": "S", "profile": "P", "io": "I", "face?": "F", "other": "O", "raw": "X", "unreadable": "U"}
LABEL_UK = {"rest": "анфас у спокої", "smile": "анфас з посмішкою", "profile": "профіль", "io": "інтраоральне (ймовірно)",
            "face?": "обличчя без детекції (ймовірно)", "other": "інше", "raw": "RAW, не аналізувався",
            "unreadable": "не прочиталося"}


# ---------------------------------------------------------------- sessions (EXIF only)

def exif_time(path: str) -> tuple[str | None, str]:
    try:
        with Image.open(path) as im:
            ex = im.getexif()
            sub = ex.get_ifd(0x8769) if ex else {}
            s = sub.get(0x9003) or ex.get(0x0132)
            return (str(s) if s else None), str(sub.get(0x9291) or "").strip()
    except Exception:
        return None, ""


def parse_day(s: str | None) -> dt.date | None:
    try:
        return dt.datetime.strptime(s[:10], "%Y:%m:%d").date() if s else None
    except Exception:
        return None


def walk_units(root: str, unit_depth: int):
    root = os.path.abspath(root)
    for d, subdirs, files in os.walk(root):
        subdirs[:] = sorted(s for s in subdirs if not s.startswith(OUT_PREFIX))
        rel = d[len(root):].strip("/").split("/") if d != root else []
        for f in sorted(files):
            ext = os.path.splitext(f)[1].lower()
            if ext in IMG or ext in MESH:
                unit = "/".join(rel[:unit_depth]) if len(rel) >= unit_depth else "/".join(rel) + "/(loose)"
                yield unit, os.path.join(d, f), ext


def build_sessions(roots: list[tuple[str, str, int]]) -> dict:
    units: dict[str, dict] = {}
    for label, root, depth in roots:
        for unit, path, ext in walk_units(root, depth):
            u = units.setdefault(f"{label}|{unit}", {"root": label, "unit": unit, "mesh": 0, "undated": 0, "days": {}})
            if ext in MESH:
                u["mesh"] += 1
                continue
            s, sub = exif_time(path)
            day = parse_day(s)
            if day is None:
                u["undated"] += 1
                continue
            u["days"].setdefault(day.isoformat(), []).append([f"{s}.{sub}", os.path.basename(path), path, ext])
    sessions = []
    for key, u in units.items():
        for day, items in u["days"].items():
            if len(items) >= MIN_SESSION:
                items.sort()
                sessions.append({"unit": key, "day": day, "photos": [[p, ext] for _, _, p, ext in items]})
        u["n_days"] = len(u["days"])
        u.pop("days")
    sessions.sort(key=lambda s: (s["unit"], s["day"]))
    return {"roots": {label: os.path.abspath(root) for label, root, _ in roots}, "units": units, "sessions": sessions}


# ---------------------------------------------------------------- pass 1: features

_FC = _PC = None


def cascade_dir_default() -> str | None:
    try:
        import cv2
        d = getattr(getattr(cv2, "data", None), "haarcascades", None)
        if d and os.path.exists(os.path.join(d, "haarcascade_frontalface_default.xml")):
            return d
    except Exception:
        pass
    return None


def _init(cascade_dir: str) -> None:
    global _FC, _PC
    import cv2
    cv2.setNumThreads(1)
    _FC = cv2.CascadeClassifier(os.path.join(cascade_dir, "haarcascade_frontalface_default.xml"))
    _PC = cv2.CascadeClassifier(os.path.join(cascade_dir, "haarcascade_profileface.xml"))
    if _FC.empty() or _PC.empty():
        raise RuntimeError("Haar cascades not found")


def load_small(path: str, target: int = 800) -> np.ndarray:
    with Image.open(path) as im:
        if im.format == "JPEG":
            im.draft("RGB", (max(1, im.width // 8), max(1, im.height // 8)))
        im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((target, target))
    return np.asarray(im)


def colour_masks(rgb: np.ndarray) -> dict[str, np.ndarray]:
    import cv2
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, s, v = (hsv[..., i].astype(np.int16) for i in range(3))
    return {"red": ((h <= 8) | (h >= 165)) & (s >= 90) & (v >= 50),          # gingiva, lips, mucosa
            "skin": (h > 8) & (h <= 25) & (s >= 40) & (s <= 170) & (v >= 60),
            "white": (s < 60) & (v >= 150)}                                    # teeth (and bright background)


def mouth_box(x: int, y: int, w: int, h: int) -> tuple[slice, slice]:
    """Lower part of a Haar frontal face box, where the lips are."""
    return slice(int(y + 0.66 * h), int(y + 0.95 * h)), slice(int(x + 0.28 * w), int(x + 0.72 * w))


def features(path: str) -> dict:
    import cv2
    rgb = load_small(path)
    h, w = rgb.shape[:2]
    short = min(h, w)
    gray = cv2.equalizeHist(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY))
    ms = max(24, int(0.12 * short))
    fr = list(_FC.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(ms, ms)))
    pl = list(_PC.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(ms, ms)))
    pr = list(_PC.detectMultiScale(cv2.flip(gray, 1), scaleFactor=1.1, minNeighbors=6, minSize=(ms, ms)))
    m = colour_masks(rgb)
    f = {"w": w, "h": h, "red": round(float(m["red"].mean()), 4), "skin": round(float(m["skin"].mean()), 4),
         "white": round(float(m["white"].mean()), 4), "frontal": len(fr), "profile": len(pl) + len(pr),
         "frontal_size": 0.0, "profile_size": 0.0, "teeth_mouth": 0.0}
    if fr:
        x, y, bw, bh = (int(v) for v in max(fr, key=lambda r: r[2] * r[3]))
        f["frontal_size"] = round(bw / short, 3)
        sl = mouth_box(x, y, bw, bh)
        roi = m["white"][sl]
        f["teeth_mouth"] = round(float(roi.mean()), 4) if roi.size else 0.0
    if pl or pr:
        f["profile_size"] = round(max(r[2] for r in pl + pr) / short, 3)
    return f


def _work(path: str) -> tuple[str, dict]:
    try:
        return path, features(path)
    except Exception as e:                          # only the exception type: messages may contain paths
        return path, {"error": type(e).__name__}


def load_cache(cache_path: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                    out[rec["k"]] = rec["f"]
                except Exception:
                    continue
    return out


def pass1(sessions: list[dict], cache_path: str, cascade_dir: str, budget: float, procs: int) -> tuple[int, int]:
    done = load_cache(cache_path)
    todo = [p for s in sessions for p, ext in s["photos"] if ext in DECODABLE and p not in done]
    total = len(done) + len(todo)
    if not todo:
        return total, total
    _init(cascade_dir)                  # fail fast here: a worker that cannot start would hang the pool
    t0, n = time.time(), 0
    ctx = mp.get_context("fork")
    with open(cache_path, "a", encoding="utf-8") as fh, ctx.Pool(procs, initializer=_init, initargs=(cascade_dir,)) as pool:
        for path, f in pool.imap_unordered(_work, todo, chunksize=2):
            fh.write(json.dumps({"k": path, "f": f}, ensure_ascii=False) + "\n")
            n += 1
            if n % 20 == 0:
                fh.flush()
            if time.time() - t0 > budget:
                pool.terminate()
                break
    return len(done) + n, total


# ---------------------------------------------------------------- pass 2: estimates

def label(f: dict | None, ext: str, t: dict) -> str:
    if ext not in DECODABLE:
        return "raw"
    if not f or "error" in f:
        return "unreadable"
    # Haar fires on retracted intraoral frontals (teeth + lips); a real face photo has little gingiva-red
    face_ok = f["red"] < t["face_red_max"]
    if f["frontal"] and f["frontal_size"] >= t["face_size"] and face_ok:
        return "smile" if f["teeth_mouth"] >= t["smile"] else "rest"
    if f["profile"] and f["profile_size"] >= t["face_size"] and face_ok:
        return "profile"
    if f["red"] >= t["red"]:
        return "io"
    if f["skin"] >= t["skin"]:
        return "face?"
    return "other"


def session_kind(c: collections.Counter, t: dict) -> str:
    eo_front = c["rest"] + c["smile"]
    if c["rest"] and c["smile"] and c["profile"] and c["io"] >= t["io_min"]:
        return "full"
    if eo_front and c["io"] >= t["io_min"]:
        return "eo_front+io"
    if c["io"] >= t["io_min"]:
        return "io_only" if not (eo_front or c["profile"] or c["face?"]) else "io+face_undetected"
    if eo_front or c["profile"]:
        return "eo_without_io_set"
    return "neither"


KIND_RANK = {"full": 5, "eo_front+io": 4, "io+face_undetected": 3, "io_only": 2, "eo_without_io_set": 1, "neither": 0}


def hist(values: list[float], edges: list[float]) -> dict[str, int]:
    out = collections.OrderedDict()
    for lo, hi in zip(edges[:-1], edges[1:]):
        out[f"{lo:g}-{hi:g}"] = sum(1 for v in values if lo <= v < hi)
    return dict(out)


def pass2(data: dict, cache: dict[str, dict], t: dict, out_dir: str) -> dict:
    units, sessions = data["units"], data["sessions"]
    photo_rows, per_unit = [], collections.defaultdict(list)
    labels, patterns = collections.Counter(), collections.Counter()
    feats_by_label = collections.defaultdict(list)
    for s in sessions:
        c = collections.Counter()
        seq = []
        for i, (p, ext) in enumerate(s["photos"], 1):
            f = cache.get(p)
            lab = label(f, ext, t)
            c[lab] += 1
            labels[lab] += 1
            seq.append(LETTER[lab])
            if f and "error" not in f:
                feats_by_label[lab].append(f)
            u = units[s["unit"]]
            photo_rows.append([u["root"], os.path.relpath(p, data["roots"][u["root"]]), s["day"], i, LABEL_UK[lab],
                               *(f.get(k, "") if f else "" for k in ("teeth_mouth", "red", "skin", "frontal", "profile"))])
        kind = session_kind(c, t)
        patterns["".join(seq)[:40]] += 1
        per_unit[s["unit"]].append({"day": s["day"], "counts": c, "kind": kind})

    sess_kinds = collections.Counter(x["kind"] for v in per_unit.values() for x in v)
    patient_best, cand_rows, best_year = collections.Counter(), [], collections.Counter()
    for key, sess in per_unit.items():
        u = units[key]
        best = max(sess, key=lambda x: (KIND_RANK[x["kind"]], -int(x["day"].replace("-", ""))))  # ties -> earliest
        patient_best[best["kind"]] += 1
        if best["kind"] == "full":
            best_year[best["day"][:4]] += 1
        c = best["counts"]
        days = sorted(x["day"] for x in sess)
        cand_rows.append([u["root"], u["unit"], len(sess), days[0], days[-1], best["day"],
                          c["rest"], c["smile"], c["profile"], c["io"], c["face?"],
                          "так" if best["kind"] == "full" else "ні", "так" if u["mesh"] else "ні", "", "", "", "", ""])
    # full-protocol candidates first, each group newest last session first
    cand_rows = (sorted((r for r in cand_rows if r[11] == "так"), key=lambda r: r[4], reverse=True)
                 + sorted((r for r in cand_rows if r[11] != "так"), key=lambda r: r[4], reverse=True))

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "views_by_photo.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["тека", "файл", "дата сеансу", "№ у сеансі", "вид (оцінка)", "частка зубів у роті", "частка червоного",
                    "частка шкіри", "анфас знайдено", "профіль знайдено"])
        w.writerows(photo_rows)
    with open(os.path.join(out_dir, "candidates.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["№", "тека", "пацієнт (тека)", "сеансів з ≥ 9 фото", "перший", "останній", "найповніший сеанс",
                    "анфас у спокої", "анфас з посмішкою", "профіль", "IO (ймовірно)", "обличчя без детекції",
                    "повний протокол (оцінка)", "STL у теці", "вік", "брекети чи атачменти", "згоду запитано",
                    "згода отримана", "примітки"])
        for i, r in enumerate(cand_rows, 1):
            w.writerow([i, *r])

    edges = [0, 0.02, 0.04, 0.06, 0.08, 0.1, 0.15, 0.2, 0.3, 0.5, 1.01]
    face = feats_by_label["rest"] + feats_by_label["smile"]
    noface = feats_by_label["io"] + feats_by_label["face?"] + feats_by_label["other"]
    return {
        "thresholds": t,
        "sessions": len(sessions), "patients": len(per_unit),
        "photos_by_estimate": dict(labels),
        "sessions_by_kind": dict(sess_kinds),
        "patients_by_best_session": dict(patient_best),
        "patients_full_by_year_of_best_session": dict(sorted(best_year.items())),
        "patients_full_with_stl_in_folder": sum(1 for r in cand_rows if r[11] == "так" and r[12] == "так"),
        "hist_teeth_in_mouth_frontal_faces": hist([f["teeth_mouth"] for f in face], edges),
        "hist_red_frontal_faces": hist([f["red"] for f in face], edges),
        "hist_red_no_face": hist([f["red"] for f in noface], edges),
        "hist_skin_no_face": hist([f["skin"] for f in noface], edges),
        "hist_skin_frontal_faces": hist([f["skin"] for f in face], edges),
        "hist_red_profiles": hist([f["red"] for f in feats_by_label["profile"]], edges),
        "hist_white_other": hist([f["white"] for f in feats_by_label["other"]], edges),
        "hist_skin_other": hist([f["skin"] for f in feats_by_label["other"]], edges),
        "frontal_detected_but_red": sum(1 for v in feats_by_label.values() for f in v
                                        if f["frontal"] and f["frontal_size"] >= t["face_size"] and f["red"] >= t["face_red_max"]),
        "photos_per_session_by_estimate": {lab: hist([x["counts"][lab] for v in per_unit.values() for x in v],
                                                     [0, 1, 2, 3, 4, 5, 6, 8, 10, 20, 100])
                                           for lab in ("rest", "smile", "profile", "io", "other")},
        "top_sequence_patterns": patterns.most_common(15),
        "legend": {v: k for k, v in LETTER.items()},
    }


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("photos_root")
    ap.add_argument("archive_root")
    ap.add_argument("--out", required=True, help="folder for the two CSV files (stays on this computer)")
    ap.add_argument("--work", default=os.path.dirname(os.path.abspath(__file__)), help="cache folder")
    ap.add_argument("--budget", type=float, default=140.0)
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 0))
    ap.add_argument("--cascades", default=None)
    ap.add_argument("--labels-only", action="store_true")
    ap.add_argument("--thresholds", default="{}")
    a = ap.parse_args()

    t = {**DEFAULT_T, **json.loads(a.thresholds)}
    sess_path = os.path.join(a.work, "q4_sessions.json")
    cache_path = os.path.join(a.work, "q4_features.jsonl")
    if os.path.exists(sess_path):
        with open(sess_path, encoding="utf-8") as fh:
            data = json.load(fh)
    else:
        data = build_sessions([("photos", a.photos_root, 1), ("5.2", a.archive_root, 2)])
        with open(sess_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
    n_photos = sum(len(s["photos"]) for s in data["sessions"])
    n_dec = sum(1 for s in data["sessions"] for _, e in s["photos"] if e in DECODABLE)
    print(json.dumps({"sessions_ge9": len(data["sessions"]), "patients_with_session_ge9": len({s["unit"] for s in data["sessions"]}),
                      "photos_in_sessions": n_photos, "decodable": n_dec}))
    if not a.labels_only:
        cdir = a.cascades or cascade_dir_default()
        if not cdir:
            raise SystemExit("Haar cascades not found: install opencv-python-headless 4.x or pass --cascades DIR")
        done, total = pass1(data["sessions"], cache_path, cdir, a.budget, a.procs)
        if done < total:
            print(f"PROGRESS {done}/{total} - run again to continue")
            return
    cache = load_cache(cache_path)
    print(json.dumps(pass2(data, cache, t, a.out), ensure_ascii=False, indent=1))
    print("DONE")


if __name__ == "__main__":
    main()
