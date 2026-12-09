#!/usr/bin/env python3
"""Q4 view census, face pass: YuNet face detector (OpenCV Zoo, MIT licence) on the sessions of q4_views.py.

Runs on the clinic's computer; photos and names never leave it. The Haar pass of q4_views.py fires on retracted
intraoral frontals and misses most profiles, so face decisions come from YuNet here (score, five landmarks):
  profile        eyes close together or nose far off the eye midline
  three_quarter  nose clearly off the eye midline
  smile / rest   teeth or a wide mouth between the mouth corners, relative to the patient's own skin
Colour fractions from the Haar pass still separate intraoral photos (gingiva-red) from the rest.
stdout gets only aggregate counts, histograms and anonymous sequence patterns; the two CSV files in --out are
rewritten with these estimates and stay on this computer.

Usage: q4_faces.py --model YUNET.onnx --out DIR [--budget SEC] [--labels-only] [--thresholds JSON]
(run from the folder that holds q4_views.py and its cache)
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import multiprocessing as mp
import os
import time

import numpy as np

import q4_views as base

T3 = {"face_size": 0.12, "yn_score": 0.7, "yn_red_max": 0.25, "eye_rel_profile": 0.22, "yaw_profile": 0.75,
      "yaw_34": 0.30, "teeth_rel": 0.08, "mouth_ratio": 1.02, "haar_red_max": 0.08, "red": 0.10, "skin": 0.20,
      "io_min": 5}
LETTER3 = {"rest": "R", "smile": "S", "three_quarter": "Q", "profile": "P", "io": "I", "face?": "F", "other": "O",
           "raw": "X", "unreadable": "U"}
LABEL3_UK = {**base.LABEL_UK, "three_quarter": "три чверті"}
_DET = None


def _init(model: str) -> None:
    global _DET
    import cv2
    cv2.setNumThreads(1)
    _DET = cv2.FaceDetectorYN.create(model, "", (320, 320), 0.5, 0.3, 20)


def _box(arr: np.ndarray, y0: float, y1: float, x0: float, x1: float) -> np.ndarray:
    h, w = arr.shape[:2]
    y0, y1, x0, x1 = max(0, int(y0)), min(h, int(y1)), max(0, int(x0)), min(w, int(x1))
    return arr[y0:y1, x0:x1] if (y1 > y0 and x1 > x0) else arr[0:0, 0:0]


def yunet_features(path: str) -> dict:
    import cv2
    rgb = base.load_small(path, target=640)
    h, w = rgb.shape[:2]
    _DET.setInputSize((w, h))
    _, faces = _DET.detect(np.ascontiguousarray(rgb[..., ::-1]))
    out: dict = {"n": 0}
    if faces is None or len(faces) == 0:
        return out
    f = max(faces, key=lambda r: r[2] * r[3])
    fw = float(f[2])
    re, le, nt, rcm, lcm = f[4:14].reshape(5, 2).astype(float)
    eye_d = float(np.hypot(*(le - re)))
    out.update(n=int(len(faces)), score=round(float(f[14]), 3), size=round(fw / min(h, w), 3),
               eye_rel=round(eye_d / max(fw, 1.0), 3))
    if eye_d < 2:
        return out
    mid = (re + le) / 2
    out["yaw"] = round(float((nt[0] - mid[0]) / eye_d), 3)
    mouth_w = float(np.hypot(*(lcm - rcm)))
    out["mouth_ratio"] = round(mouth_w / eye_d, 3)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.int16)
    my, ey = (rcm[1] + lcm[1]) / 2, mid[1]
    xs = sorted([rcm[0], lcm[0]])
    ref = _box(hsv, ey + 0.25 * (my - ey), my - 0.35 * (my - ey), min(re[0], le[0]), max(re[0], le[0]))   # nose, cheeks
    band = _box(hsv, my - 0.18 * eye_d, my + 0.18 * eye_d, xs[0] + 0.1 * mouth_w, xs[1] - 0.1 * mouth_w)   # between lips
    if ref.size and band.size:
        s_ref, v_ref = float(np.median(ref[..., 1])), float(np.median(ref[..., 2]))
        s, v = band[..., 1], band[..., 2]
        out["teeth_rel"] = round(float(((s < 0.55 * s_ref) & (v > 0.9 * v_ref)).mean()), 4)
        out["dark_rel"] = round(float((v < 0.45 * v_ref).mean()), 4)
    return out


def _work(path: str) -> tuple[str, dict]:
    try:
        return path, yunet_features(path)
    except Exception as e:                          # only the type: messages may contain paths
        return path, {"error": type(e).__name__}


def pass_faces(sessions: list[dict], cache_path: str, model: str, budget: float, procs: int) -> tuple[int, int]:
    done = base.load_cache(cache_path)
    todo = [p for s in sessions for p, ext in s["photos"] if ext in base.DECODABLE and p not in done]
    total = len(done) + len(todo)
    if not todo:
        return total, total
    _init(model)                                    # fail fast in the main process
    t0, n = time.time(), 0
    with open(cache_path, "a", encoding="utf-8") as fh, mp.get_context("fork").Pool(procs, _init, (model,)) as pool:
        for path, f in pool.imap_unordered(_work, todo, chunksize=2):
            fh.write(json.dumps({"k": path, "f": f}, ensure_ascii=False) + "\n")
            n += 1
            if time.time() - t0 > budget:
                pool.terminate()
                break
    return len(done) + n, total


def label3(f1: dict | None, f3: dict | None, ext: str, t: dict) -> str:
    if ext not in base.DECODABLE:
        return "raw"
    if not f1 or "error" in f1:
        return "unreadable"
    if (f3 and f3.get("n") and f3.get("score", 0) >= t["yn_score"] and f3.get("size", 0) >= t["face_size"]
            and f1["red"] < t["yn_red_max"]):
        yaw = abs(f3.get("yaw", 9.0))
        if f3.get("eye_rel", 0) < t["eye_rel_profile"] or yaw >= t["yaw_profile"]:
            return "profile"
        if yaw >= t["yaw_34"]:
            return "three_quarter"
        wide = f3.get("teeth_rel", 0) >= t["teeth_rel"] or f3.get("mouth_ratio", 0) >= t["mouth_ratio"]
        return "smile" if wide else "rest"
    if f1["profile"] and f1["profile_size"] >= 0.15 and f1["red"] < t["haar_red_max"]:
        return "profile"
    if f1["red"] >= t["red"]:
        return "io"
    if f1["skin"] >= t["skin"]:
        return "face?"
    return "other"


def kind3(c: collections.Counter, t: dict) -> str:
    io = c["io"] >= t["io_min"]
    front = c["rest"] + c["smile"]
    if c["smile"] and c["rest"] and c["profile"] and io:
        return "smile+rest+profile+io"
    if c["smile"] and c["profile"] and io:
        return "smile+profile+io"
    if front and io:
        return "frontal+io (no profile)"
    if (c["profile"] or c["three_quarter"]) and io:
        return "profile/3-4+io (no frontal)"
    if io:
        return "io only"
    if front or c["profile"] or c["three_quarter"]:
        return "face photos without io set"
    return "neither"


RANK3 = {"smile+rest+profile+io": 6, "smile+profile+io": 5, "frontal+io (no profile)": 4,
         "profile/3-4+io (no frontal)": 3, "io only": 2, "face photos without io set": 1, "neither": 0}
KIND_UK = {"smile+rest+profile+io": "посмішка, спокій, профіль, IO", "smile+profile+io": "посмішка, профіль, IO",
           "frontal+io (no profile)": "анфас і IO, без профілю", "profile/3-4+io (no frontal)": "профіль або 3/4 і IO, без анфасу",
           "io only": "лише IO", "face photos without io set": "обличчя без повного IO", "neither": "інше"}


def pass3(data: dict, c1: dict, c3: dict, t: dict, out_dir: str) -> dict:
    units, sessions = data["units"], data["sessions"]
    rows, per_unit = [], collections.defaultdict(list)
    labels, patterns, feats = collections.Counter(), collections.Counter(), collections.defaultdict(list)
    haar_front_only = 0
    for s in sessions:
        c, seq = collections.Counter(), []
        u = units[s["unit"]]
        for i, (p, ext) in enumerate(s["photos"], 1):
            f1, f3 = c1.get(p), c3.get(p)
            lab = label3(f1, f3, ext, t)
            c[lab] += 1
            labels[lab] += 1
            seq.append(LETTER3[lab])
            if f3 and f3.get("n") and "error" not in f3:
                feats[lab].append(f3)
            if (f1 and "error" not in f1 and f1["frontal"] and f1["frontal_size"] >= 0.15 and f1["red"] < 0.08
                    and lab not in ("rest", "smile", "three_quarter", "profile")):
                haar_front_only += 1
            rows.append([u["root"], os.path.relpath(p, data["roots"][u["root"]]), s["day"], i, LABEL3_UK[lab],
                         *((f3 or {}).get(k, "") for k in ("score", "yaw", "eye_rel", "mouth_ratio", "teeth_rel")),
                         (f1 or {}).get("red", "")])
        patterns["".join(seq)[:40]] += 1
        per_unit[s["unit"]].append({"day": s["day"], "counts": c, "kind": kind3(c, t)})

    best_kind, cand, years = collections.Counter(), [], collections.Counter()
    for key, sess in per_unit.items():
        u = units[key]
        best = max(sess, key=lambda x: (RANK3[x["kind"]], -int(x["day"].replace("-", ""))))
        best_kind[best["kind"]] += 1
        full = RANK3[best["kind"]] >= 4          # frontal face photos + an IO set: what the MVP needs
        if full:
            years[best["day"][:4]] += 1
        c, days = best["counts"], sorted(x["day"] for x in sess)
        cand.append([u["root"], u["unit"], len(sess), days[0], days[-1], best["day"], c["rest"], c["smile"],
                     c["three_quarter"], c["profile"], c["io"], best["kind"], "так" if full else "ні",
                     "так" if u["mesh"] else "ні", "", "", "", "", ""])
    cand = (sorted((r for r in cand if r[12] == "так"), key=lambda r: r[4], reverse=True)
            + sorted((r for r in cand if r[12] != "так"), key=lambda r: (-RANK3[r[11]], r[4]), reverse=False))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "views_by_photo.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["тека", "файл", "дата сеансу", "№ у сеансі", "вид (оцінка)", "впевненість детектора обличчя",
                    "поворот (ніс від середини очей)", "очі / ширина обличчя", "рот / відстань між очима",
                    "частка зубів між губами", "частка червоного в кадрі"])
        w.writerows(rows)
    with open(os.path.join(out_dir, "candidates.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["№", "тека", "пацієнт (тека)", "сеансів з ≥ 9 фото", "перший", "останній", "найповніший сеанс",
                    "анфас у спокої", "анфас з посмішкою", "три чверті", "профіль", "IO (ймовірно)", "склад сеансу",
                    "анфас + IO ≥ 5 (кандидат для MVP)", "STL у теці", "вік", "брекети чи атачменти",
                    "згоду запитано", "згода отримана", "примітки"])
        for i, r in enumerate(cand, 1):
            w.writerow([i, *r[:11], KIND_UK[r[11]], *r[12:]])

    e = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.5, 9.9]
    front = feats["rest"] + feats["smile"]
    per_sess = {lab: base.hist([x["counts"][lab] for v in per_unit.values() for x in v], [0, 1, 2, 3, 4, 6, 10, 100])
                for lab in ("rest", "smile", "three_quarter", "profile", "io", "other")}
    return {
        "thresholds": t, "sessions": len(sessions), "patients": len(per_unit),
        "photos_by_estimate": dict(labels), "haar_frontal_not_confirmed": haar_front_only,
        "sessions_by_kind": dict(collections.Counter(x["kind"] for v in per_unit.values() for x in v)),
        "patients_by_best_session": dict(best_kind),
        "patients_frontal_io_by_year_of_best_session": dict(sorted(years.items())),
        "patients_frontal_io_with_stl_in_folder": sum(1 for r in cand if r[12] == "так" and r[13] == "так"),
        "patients_with_smile_and_rest_and_io_in_one_session": sum(
            1 for v in per_unit.values() if any(x["counts"]["smile"] and x["counts"]["rest"] and x["counts"]["io"] >= t["io_min"] for x in v)),
        "patients_with_any_profile": sum(1 for v in per_unit.values() if any(x["counts"]["profile"] for x in v)),
        "per_session_counts": per_sess,
        "hist_abs_yaw_all_faces": base.hist([abs(f.get("yaw", 9)) for v in feats.values() for f in v], e),
        "hist_eye_rel_all_faces": base.hist([f.get("eye_rel", 0) for v in feats.values() for f in v], e),
        "hist_mouth_ratio_frontal": base.hist([f.get("mouth_ratio", 0) for f in front], e),
        "hist_teeth_rel_frontal": base.hist([f.get("teeth_rel", 0) for f in front], e),
        "hist_score_faces": base.hist([f.get("score", 0) for v in feats.values() for f in v], e),
        "yunet_faces_by_label": {k: len(v) for k, v in feats.items()},
        "top_sequence_patterns": patterns.most_common(20),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--budget", type=float, default=140.0)
    ap.add_argument("--procs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--labels-only", action="store_true")
    ap.add_argument("--thresholds", default="{}")
    a = ap.parse_args()
    t = {**T3, **json.loads(a.thresholds)}
    with open(os.path.join(a.work, "q4_sessions.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    c3_path = os.path.join(a.work, "q4_yunet.jsonl")
    if not a.labels_only:
        done, total = pass_faces(data["sessions"], c3_path, a.model, a.budget, a.procs)
        if done < total:
            print(f"PROGRESS {done}/{total} - run again to continue")
            return
    res = pass3(data, base.load_cache(os.path.join(a.work, "q4_features.jsonl")), base.load_cache(c3_path), t, a.out)
    print(json.dumps(res, ensure_ascii=False))
    print("DONE")


if __name__ == "__main__":
    main()
