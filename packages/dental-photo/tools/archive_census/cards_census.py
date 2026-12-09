#!/usr/bin/env python3
"""Census of patient cards in Word (.doc and .docx). Runs on the clinic's computer; nothing but counts leaves it.

.docx: pictures and their placement are read from the zip (see docx_census.py).
.doc (Word 97-2003): the file is an OLE container; pictures are stored as JPEG or PNG blobs inside its streams.
They are located by signature and only their headers are parsed (size, EXIF); pixels are never decoded. EXIF
thumbnails inside a JPEG header and blobs stored twice are not counted.
Per-file results are cached in --work (paths stay on this computer); stdout gets aggregate counts only.

Usage: cards_census.py ROOT --work DIR [--budget SEC] [--sessions q4_sessions.json]
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import multiprocessing as mp
import os
import re
import time
import unicodedata
import zipfile

SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
PNG_SIG = b"\x89PNG\r\n\x1a\n"


def jpeg_header(buf: bytes, i: int) -> dict | None:
    """Parse JPEG markers from SOI at i up to SOS. Returns size, EXIF flags and the header end, or None."""
    n, j = len(buf), i + 2
    out = {"w": 0, "h": 0, "exif": False, "exif_date": False, "exif_make": False, "end": i + 2}
    while j + 4 <= n:
        if buf[j] != 0xFF:
            return None
        while j < n and buf[j] == 0xFF:
            j += 1
        if j >= n:
            return None
        m = buf[j]
        j += 1
        if m in (0x01,) or 0xD0 <= m <= 0xD7:
            continue
        if m == 0xD9:
            return None
        seg_len = int.from_bytes(buf[j:j + 2], "big")
        if seg_len < 2 or j + seg_len > n:
            return None
        seg = buf[j + 2:j + seg_len]
        if m in SOF and len(seg) >= 5:
            out["h"], out["w"] = int.from_bytes(seg[1:3], "big"), int.from_bytes(seg[3:5], "big")
        elif m == 0xE1 and seg.startswith(b"Exif\x00\x00"):
            out["exif"] = True
            try:
                from PIL import Image
                ex = Image.Exif()
                ex.load(bytes(seg))
                sub = ex.get_ifd(0x8769)
                out["exif_date"] = bool(sub.get(0x9003) or ex.get(0x0132))
                out["exif_make"] = bool(str(ex.get(0x010F) or "").strip())
            except Exception:
                pass
        j += seg_len
        if m == 0xDA:
            out["end"] = j
            return out if out["w"] and out["h"] else None
    return None


SIG = re.compile(rb"\xff\xd8\xff|\x89PNG\r\n\x1a\n")


def carve(buf: bytes) -> list[dict]:
    """JPEG and PNG blobs in a byte stream; each is hashed whole, so a picture stored twice is recognised."""
    found, pos, n = [], 0, len(buf)
    while True:
        mt = SIG.search(buf, pos)
        if not mt:
            return found
        i = mt.start()
        if buf[i] == 0xFF:
            hdr = jpeg_header(buf, i)
            if not hdr:
                pos = i + 3
                continue
            e = buf.find(b"\xff\xd9", hdr["end"])      # FF D9 cannot occur inside entropy-coded data
            end = e + 2 if e >= 0 else hdr["end"]
            found.append({"fmt": "JPEG", "w": hdr["w"], "h": hdr["h"], "exif_date": hdr["exif_date"],
                          "exif_make": hdr["exif_make"], "key": hashlib.sha256(buf[i:end]).hexdigest()[:20]})
            pos = end
        else:
            if buf[i + 12:i + 16] != b"IHDR":
                pos = i + 8
                continue
            w, h = int.from_bytes(buf[i + 16:i + 20], "big"), int.from_bytes(buf[i + 20:i + 24], "big")
            j, end = i + 8, None
            while j + 8 <= n:
                length, typ = int.from_bytes(buf[j:j + 4], "big"), buf[j + 4:j + 8]
                j += 12 + length
                if typ == b"IEND":
                    end = j
                    break
            end = min(end or i + 24, n)
            found.append({"fmt": "PNG", "w": w, "h": h, "exif_date": False, "exif_make": False,
                          "key": hashlib.sha256(buf[i:end]).hexdigest()[:20]})
            pos = end


def scan_doc(path: str) -> dict:
    import olefile
    out = {"kind": "doc", "bytes": os.path.getsize(path)}
    if not olefile.isOleFile(path):
        out["error"] = "not_ole"
        return out
    with olefile.OleFileIO(path) as ole:
        pics, seen = [], set()
        for st in ole.listdir(streams=True, storages=False):
            try:
                data = ole.openstream(st).read()
            except Exception:
                continue
            for p in carve(data):
                if p["key"] not in seen:
                    seen.add(p["key"])
                    pics.append(p)
        try:
            md = ole.get_metadata()
            t = md.create_time or md.last_saved_time
            out["year"] = t.year if t else None
        except Exception:
            out["year"] = None
    out["pics"] = [{k: v for k, v in p.items() if k != "key"} for p in pics]
    out["keys"] = [p["key"] for p in pics]
    return out


def scan_docx(path: str) -> dict:
    from xml.etree import ElementTree as ET
    import docx_census as dc
    out = {"kind": "docx", "bytes": os.path.getsize(path)}
    with zipfile.ZipFile(path) as z:
        rels = dc.rels_of(z)
        doc = ET.fromstring(z.read("word/document.xml"))
        pics, keys = [], []
        for p in dc.pictures(doc):
            target = rels.get(p["rid"]) if p["rid"] else None
            if not target or target not in z.namelist():
                continue
            data = z.read(target)
            info = dc.image_info(data)
            if info["fmt"] in ("EMF", "WMF", "unreadable"):
                continue
            pics.append({"fmt": info["fmt"], "w": info["w"], "h": info["h"], "exif_date": info["exif_date"],
                         "exif_make": info["exif_make"], "flipH": p["flipH"], "flipV": p["flipV"],
                         "rot": p["rot"] != 0, "crop": p["crop"], "shape": dc.shape(p)})
            keys.append(hashlib.sha256(data[:65536]).hexdigest()[:20])
        try:
            core = ET.fromstring(z.read("docProps/core.xml"))
            c = core.find("dcterms:created", dc.NS)
            out["year"] = int(c.text[:4]) if c is not None and c.text else None
        except Exception:
            out["year"] = None
    out["pics"], out["keys"] = pics, keys
    return out


def _work(path: str) -> tuple[str, dict]:
    try:
        return path, (scan_docx(path) if path.lower().endswith((".docx", ".docm")) else scan_doc(path))
    except Exception as e:
        return path, {"kind": "error", "error": type(e).__name__}


def tokens(name: str) -> set[str]:
    s = unicodedata.normalize("NFKC", os.path.splitext(name)[0]).lower().replace("’", "'").replace("ʼ", "'")
    s = s.replace("!blank!", " ")
    return set(re.findall(r"[a-zа-яіїєґ']{3,}", s))


def similar(a: set[str], b: set[str]) -> bool:
    return bool(a and b) and len(a & b) / len(a | b) >= 0.5 and any(len(x) >= 4 for x in a & b)


def mp_bin(w: int, h: int) -> str:
    v = w * h / 1e6
    return "<0.3 MP" if v < 0.3 else "0.3-1 MP" if v < 1 else "1-2 MP" if v < 2 else "2-8 MP" if v < 8 else ">=8 MP"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--work", required=True)
    ap.add_argument("--budget", type=float, default=140)
    ap.add_argument("--procs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--sessions", default=None, help="q4_sessions.json of the photo archive, for patient overlap")
    ap.add_argument("--candidates", default=None, help="STL_для_тесту_і_валідації.csv, for overlap with the 66")
    a = ap.parse_args()
    cache_path = os.path.join(a.work, "cards_cache.jsonl")
    files = []
    for d, subdirs, fs in os.walk(a.root):
        for f in fs:
            low = f.lower()
            if low.startswith("~$"):
                continue
            if low.endswith((".doc", ".docx", ".docm")):
                files.append(os.path.join(d, f))
    files.sort()
    done = {}
    if os.path.exists(cache_path):
        for line in open(cache_path, encoding="utf-8"):
            try:
                r = json.loads(line)
                done[r["k"]] = r["v"]
            except Exception:
                pass
    todo = [p for p in files if p not in done]
    if todo:
        t0 = time.time()
        with open(cache_path, "a", encoding="utf-8") as fh, mp.get_context("fork").Pool(a.procs) as pool:
            for path, res in pool.imap_unordered(_work, todo, chunksize=4):
                fh.write(json.dumps({"k": path, "v": res}, ensure_ascii=False) + "\n")
                done[path] = res
                if time.time() - t0 > a.budget:
                    pool.terminate()
                    break
        if len(done) < len(files):
            print(f"PROGRESS {len(done)}/{len(files)} - run again to continue")
            return

    tot = collections.Counter()
    per_doc, years, fmts, mps, longs, layouts, folders = [], collections.Counter(), collections.Counter(), \
        collections.Counter(), [], collections.Counter(), collections.Counter()
    key_docs = collections.defaultdict(set)
    names = collections.Counter()
    for p in files:
        r = done[p]
        tot[f"files_{r['kind']}"] += 1
        if "error" in r:
            tot[f"error_{r['error']}"] += 1
            continue
        big = [x for x in r["pics"] if x["w"] * x["h"] >= 0.05e6]           # drop icons, logos, thumbnails
        tot["small_images_dropped"] += len(r["pics"]) - len(big)
        per_doc.append(len(big))
        years[r.get("year")] += 1
        folders[os.path.relpath(os.path.dirname(p), a.root).count(os.sep)] += 1
        for x in big:
            tot["pictures"] += 1
            fmts[x["fmt"]] += 1
            mps[mp_bin(x["w"], x["h"])] += 1
            longs.append(max(x["w"], x["h"]))
            tot["exif_date"] += int(x["exif_date"])
            tot["exif_make"] += int(x["exif_make"])
            for k in ("flipH", "flipV", "rot", "crop"):
                tot[f"docx_{k}"] += int(bool(x.get(k)))
        for x, k in zip(r["pics"], r["keys"]):
            if x["w"] * x["h"] >= 0.05e6:
                key_docs[k].add(p)
        layouts["".join("L" if x["w"] > 1.15 * x["h"] else "P" if x["h"] > 1.15 * x["w"] else "S" for x in big)[:24]] += 1
        names[frozenset(tokens(os.path.basename(p)))] += 1
    longs.sort()
    q = (lambda f: longs[int(f * (len(longs) - 1))]) if longs else (lambda f: None)
    res = {
        "files": len(files), "totals": dict(tot),
        "pictures_per_doc": dict(sorted(collections.Counter(
            "0" if n == 0 else "1-4" if n < 5 else "5-8" if n < 9 else "9-12" if n < 13 else "13-20" if n < 21 else ">20"
            for n in per_doc).items())),
        "docs_with_9plus_pictures": sum(1 for n in per_doc if n >= 9),
        "picture_formats": dict(fmts), "picture_megapixels": dict(mps),
        "picture_long_side_px": {"p10": q(0.1), "median": q(0.5), "p90": q(0.9)},
        "same_picture_in_several_docs": sum(1 for v in key_docs.values() if len(v) > 1),
        "docs_by_year_created": {str(k): v for k, v in sorted(years.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))},
        "docs_by_folder_depth": dict(sorted(folders.items())),
        "distinct_names": len(names), "names_used_by_2plus_docs": sum(1 for v in names.values() if v > 1),
        "top_pixel_orientation_layouts": layouts.most_common(8),
    }
    if a.sessions and os.path.exists(a.sessions):
        data = json.load(open(a.sessions, encoding="utf-8"))
        unit_toks = [(k, tokens(u["unit"].split("/")[-1])) for k, u in data["units"].items()]
        cand = set()
        if a.candidates and os.path.exists(a.candidates):
            import csv
            for row in list(csv.reader(open(a.candidates, encoding="utf-8-sig"), delimiter=";"))[1:]:
                cand.add(f"{row[2]}|{row[3]}")
        matched_docs = matched_units = 0
        units_hit, cand_hit = set(), set()
        for nm in names:
            hits = [k for k, t in unit_toks if similar(set(nm), t)]
            if hits:
                matched_docs += names[nm]
                units_hit.update(hits)
                cand_hit.update(h for h in hits if h in cand)
        res["overlap_with_photo_archive"] = {"doc_names_matching_a_patient_folder": matched_docs,
                                             "patient_folders_matched": len(units_hit),
                                             "of_the_66_candidates_matched": len(cand_hit)}
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
