#!/usr/bin/env python3
"""View census of the photos inside the Word cards (orthodontic patients). Runs on the clinic's computer.

Each picture is taken from the card (.docx zip, or a JPEG/PNG blob inside a .doc), decoded small in memory and never
written to disk. Faces are searched with YuNet (OpenCV Zoo, MIT) upright and turned by 90 degrees either way, since
Word or EXIF may hold the rotation; the fraction of gingiva-red pixels separates intraoral photos. Results are cached
per picture in --work; stdout gets aggregate counts and anonymous letter patterns only.

Usage: cards_views.py ROOT --work DIR --model YUNET.onnx [--budget SEC] [--labels-only]
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import multiprocessing as mp
import os
import time
import zipfile

import numpy as np
from PIL import Image, ImageOps

import cards_census as cc
import q4_faces as qf
import q4_views as base

T = {**qf.T3}
LET = qf.LETTER3


def blobs(buf: bytes) -> list[tuple[int, int]]:
    """(start, end) of JPEG and PNG blobs in a byte stream (same rules as cards_census.carve)."""
    out, pos, n = [], 0, len(buf)
    while True:
        mt = cc.SIG.search(buf, pos)
        if not mt:
            return out
        i = mt.start()
        if buf[i] == 0xFF:
            hdr = cc.jpeg_header(buf, i)
            if not hdr:
                pos = i + 3
                continue
            e = buf.find(b"\xff\xd9", hdr["end"])
            end = e + 2 if e >= 0 else hdr["end"]
        else:
            if buf[i + 12:i + 16] != b"IHDR":
                pos = i + 8
                continue
            j, end = i + 8, None
            while j + 8 <= n:
                length, typ = int.from_bytes(buf[j:j + 4], "big"), buf[j + 4:j + 8]
                j += 12 + length
                if typ == b"IEND":
                    end = j
                    break
            end = min(end or i + 24, n)
        out.append((i, end))
        pos = end


def card_pictures(path: str) -> list[bytes]:
    """Picture bytes of one card in document order (.docx) or storage order (.doc), duplicates dropped."""
    pics, seen = [], set()

    def add(data: bytes) -> None:
        h = hashlib.sha256(data).hexdigest()
        if h not in seen:
            seen.add(h)
            pics.append(data)

    if path.lower().endswith((".docx", ".docm")):
        from xml.etree import ElementTree as ET
        import docx_census as dc
        with zipfile.ZipFile(path) as z:
            rels = dc.rels_of(z)
            doc = ET.fromstring(z.read("word/document.xml"))
            for p in dc.pictures(doc):
                target = rels.get(p["rid"]) if p["rid"] else None
                if target and target in z.namelist():
                    add(z.read(target))
    else:
        import olefile
        with olefile.OleFileIO(path) as ole:
            for st in ole.listdir(streams=True, storages=False):
                try:
                    data = ole.openstream(st).read()
                except Exception:
                    continue
                for s, e in blobs(data):
                    add(data[s:e])
    return pics


def yunet_rgb(rgb: np.ndarray) -> dict:
    import cv2
    h, w = rgb.shape[:2]
    qf._DET.setInputSize((w, h))
    _, faces = qf._DET.detect(np.ascontiguousarray(rgb[..., ::-1]))
    out: dict = {"n": 0}
    if faces is None or len(faces) == 0:
        return out
    f = max(faces, key=lambda r: r[2] * r[3])
    fw = float(f[2])
    re_, le, nt, rcm, lcm = f[4:14].reshape(5, 2).astype(float)
    eye_d = float(np.hypot(*(le - re_)))
    out.update(n=int(len(faces)), score=round(float(f[14]), 3), size=round(fw / min(h, w), 3),
               eye_rel=round(eye_d / max(fw, 1.0), 3))
    if eye_d < 2:
        return out
    mid = (re_ + le) / 2
    out["yaw"] = round(float((nt[0] - mid[0]) / eye_d), 3)
    mouth_w = float(np.hypot(*(lcm - rcm)))
    out["mouth_ratio"] = round(mouth_w / eye_d, 3)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.int16)
    my, ey = (rcm[1] + lcm[1]) / 2, mid[1]
    xs = sorted([rcm[0], lcm[0]])
    ref = qf._box(hsv, ey + 0.25 * (my - ey), my - 0.35 * (my - ey), min(re_[0], le[0]), max(re_[0], le[0]))
    band = qf._box(hsv, my - 0.18 * eye_d, my + 0.18 * eye_d, xs[0] + 0.1 * mouth_w, xs[1] - 0.1 * mouth_w)
    if ref.size and band.size:
        s_ref, v_ref = float(np.median(ref[..., 1])), float(np.median(ref[..., 2]))
        s, v = band[..., 1], band[..., 2]
        out["teeth_rel"] = round(float(((s < 0.55 * s_ref) & (v > 0.9 * v_ref)).mean()), 4)
    return out


def picture_features(data: bytes) -> dict:
    with Image.open(io.BytesIO(data)) as im:
        if im.width * im.height < 0.05e6:                 # logos, icons: same rule as cards_census
            return {"small": True}
        if im.format == "JPEG":
            im.draft("RGB", (max(1, im.width // 4), max(1, im.height // 4)))
        im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((800, 800))
    rgb = np.asarray(im)
    m = base.colour_masks(rgb)
    out = {"red": round(float(m["red"].mean()), 4), "skin": round(float(m["skin"].mean()), 4)}
    face, turn = {"n": 0}, 0
    for k in (0, 1, 3):
        f3 = yunet_rgb(np.ascontiguousarray(np.rot90(rgb, k)) if k else rgb)
        if f3.get("n") and f3.get("score", 0) >= T["yn_score"]:
            face, turn = f3, k
            break
    out["face"], out["turn"] = face, turn
    return out


def _init(model: str) -> None:
    qf._init(model)


def _work(path: str) -> tuple[str, list]:
    try:
        return path, [picture_features(d) for d in card_pictures(path)]
    except Exception as e:
        return path, [{"error": type(e).__name__}]


def label(f: dict) -> str:
    if "error" in f:
        return "unreadable"
    f1 = {"red": f["red"], "skin": f["skin"], "frontal": 0, "frontal_size": 0.0, "profile": 0, "profile_size": 0.0}
    return qf.label3(f1, f["face"], ".jpg", T)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--work", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--budget", type=float, default=140)
    ap.add_argument("--procs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--labels-only", action="store_true")
    a = ap.parse_args()
    cache_path = os.path.join(a.work, "cards_views.jsonl")
    census = {}
    for line in open(os.path.join(a.work, "cards_cache.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        census[r["k"]] = r["v"]
    files = sorted(p for p, v in census.items() if "error" not in v and os.path.exists(p))
    done = {}
    if os.path.exists(cache_path):
        for line in open(cache_path, encoding="utf-8"):
            try:
                r = json.loads(line)
                done[r["k"]] = r["v"]
            except Exception:
                pass
    todo = [p for p in files if p not in done]
    if todo and not a.labels_only:
        _init(a.model)
        t0 = time.time()
        with open(cache_path, "a", encoding="utf-8") as fh, mp.get_context("fork").Pool(a.procs, _init, (a.model,)) as pool:
            for path, res in pool.imap_unordered(_work, todo, chunksize=2):
                fh.write(json.dumps({"k": path, "v": res}, ensure_ascii=False) + "\n")
                done[path] = res
                if time.time() - t0 > a.budget:
                    pool.terminate()
                    break
        if len(done) < len(files):
            print(f"PROGRESS {len(done)}/{len(files)} - run again to continue")
            return

    labels = collections.Counter()
    groups = collections.defaultdict(collections.Counter)
    patterns = collections.defaultdict(collections.Counter)
    eras = collections.defaultdict(collections.Counter)
    turns = collections.Counter()
    for p in files:
        feats = [f for f in done.get(p, []) if not f.get("small")]
        labs = [label(f) for f in feats]
        for f, l in zip(feats, labs):
            labels[l] += 1
            if l in ("rest", "smile", "three_quarter", "profile"):
                turns[f.get("turn", 0)] += 1
        n = len(labs)
        g = str(n) if n <= 6 else "7-12" if n <= 12 else "13-20" if n <= 20 else ">20"
        c = collections.Counter(labs)
        front, io = c["rest"] + c["smile"], c["io"]
        year = census[p].get("year") or 0
        era = "2016+" if year >= 2016 else "<=2015"
        groups[g]["cards"] += 1
        groups[g]["frontal_face"] += int(front > 0)
        groups[g]["smile"] += int(c["smile"] > 0)
        groups[g]["smile_and_rest"] += int(c["smile"] > 0 and c["rest"] > 0)
        groups[g]["profile_or_34"] += int(c["profile"] + c["three_quarter"] > 0)
        groups[g]["io_2plus"] += int(io >= 2)
        groups[g]["io_5plus"] += int(io >= 5)
        groups[g]["frontal_and_io_2plus"] += int(front > 0 and io >= 2)
        eras[era]["cards"] += 1
        eras[era]["frontal_and_io_2plus"] += int(front > 0 and io >= 2)
        eras[era]["smile_and_io_2plus"] += int(c["smile"] > 0 and io >= 2)
        eras[era]["frontal_and_io_5plus"] += int(front > 0 and io >= 5)
        patterns[g]["".join(LET[l] for l in labs)[:24]] += 1
    order = [str(i) for i in range(0, 7)] + ["7-12", "13-20", ">20"]
    print(json.dumps({
        "cards": len(files), "pictures_by_estimate": dict(labels),
        "face_found_after_turn_90deg": {"upright": turns[0], "turned": turns[1] + turns[3]},
        "by_pictures_per_card": {g: dict(groups[g]) for g in order if g in groups},
        "top_patterns_by_group": {g: patterns[g].most_common(4) for g in order if g in patterns},
        "by_era_of_card": {k: dict(v) for k, v in sorted(eras.items())},
        "legend": {v: k for k, v in LET.items()},
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
