#!/usr/bin/env python3
"""Census of patient Word documents with photos. Runs on the clinic's computer.

A .docx is a zip archive: the pictures sit in word/media as files, and word/document.xml says in which order each
picture appears, its displayed size, and whether Word flips, rotates or crops it on the page. This script reads only
that structure and the image headers (pixel size, format, EXIF tags); pixels are not decoded and no text, name or
picture leaves the computer: stdout gets aggregate counts only.

Usage: docx_census.py ROOT [ROOT ...]
"""
from __future__ import annotations

import collections
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

from PIL import Image

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "v": "urn:schemas-microsoft-com:vml",
    "dcterms": "http://purl.org/dc/terms/",
}
R_EMBED = f"{{{NS['r']}}}embed"
R_ID = f"{{{NS['r']}}}id"
DATE_RE = re.compile(r"\b(0?[1-9]|[12]\d|3[01])[./-](0?[1-9]|1[0-2])[./-]((?:19|20)\d{2})\b")
SKIP_DIRS = ("_Q4",)


def rels_of(z: zipfile.ZipFile) -> dict[str, str]:
    try:
        root = ET.fromstring(z.read("word/_rels/document.xml.rels"))
    except KeyError:
        return {}
    out = {}
    for rel in root:
        target = rel.get("Target", "")
        if rel.get("TargetMode") == "External":
            continue
        out[rel.get("Id")] = os.path.normpath(os.path.join("word", target)).replace("\\", "/")
    return out


def pictures(doc: ET.Element) -> list[dict]:
    """Pictures in document order: DrawingML (wp:inline / wp:anchor) and legacy VML (v:imagedata)."""
    out = []
    for el in doc.iter():
        tag = el.tag
        if tag in (f"{{{NS['wp']}}}inline", f"{{{NS['wp']}}}anchor"):
            ext = el.find("wp:extent", NS)
            for pic in el.iter(f"{{{NS['pic']}}}pic"):
                blip = pic.find(".//a:blip", NS)
                xfrm = pic.find(".//pic:spPr/a:xfrm", NS)
                src = pic.find(".//pic:blipFill/a:srcRect", NS)
                crop = src is not None and any(int(src.get(k, "0") or 0) != 0 for k in ("l", "t", "r", "b"))
                out.append({
                    "rid": blip.get(R_EMBED) if blip is not None else None,
                    "anchor": tag.endswith("anchor"),
                    "cx": int(ext.get("cx", "0")) if ext is not None else 0,
                    "cy": int(ext.get("cy", "0")) if ext is not None else 0,
                    "flipH": xfrm is not None and xfrm.get("flipH") in ("1", "true"),
                    "flipV": xfrm is not None and xfrm.get("flipV") in ("1", "true"),
                    "rot": int(xfrm.get("rot", "0")) if xfrm is not None else 0,
                    "crop": crop,
                })
        elif tag == f"{{{NS['v']}}}imagedata":
            out.append({"rid": el.get(R_ID), "anchor": False, "cx": 0, "cy": 0, "flipH": False, "flipV": False,
                        "rot": 0, "crop": False, "vml": True})
    return out


def image_info(data: bytes) -> dict:
    try:
        with Image.open(io.BytesIO(data)) as im:
            info = {"fmt": im.format or "?", "w": im.width, "h": im.height}
            ex = im.getexif()
            sub = ex.get_ifd(0x8769) if ex else {}
            info["exif_date"] = bool(sub.get(0x9003) or ex.get(0x0132))
            info["exif_make"] = bool((ex.get(0x010F) or "").strip())
            info["exif_orientation"] = int(ex.get(0x0112) or 1)
            return info
    except Exception:
        return {"fmt": "unreadable", "w": 0, "h": 0, "exif_date": False, "exif_make": False, "exif_orientation": 1}


def shape(p: dict) -> str:
    if not p["cx"] or not p["cy"]:
        return "?"
    r = p["cx"] / p["cy"]
    if p["rot"] in (5400000, 16200000):
        r = 1 / r
    return "L" if r > 1.15 else "P" if r < 0.87 else "S"


def mp_bin(mp: float) -> str:
    return "<0.5 MP" if mp < 0.5 else "0.5-2 MP" if mp < 2 else "2-8 MP" if mp < 8 else "8-20 MP" if mp < 20 else ">=20 MP"


def census(roots: list[str]) -> dict:
    tot = collections.Counter()
    per_doc_imgs, layouts, years_created, years_text = [], collections.Counter(), collections.Counter(), collections.Counter()
    fmts, mps, long_side = collections.Counter(), collections.Counter(), []
    hashes = collections.Counter()
    for root in roots:
        for d, subdirs, files in os.walk(root):
            subdirs[:] = [s for s in subdirs if not s.startswith(SKIP_DIRS)]
            for f in files:
                low = f.lower()
                if low.startswith("~$"):
                    tot["word_lock_files"] += 1
                    continue
                if low.endswith(".doc"):
                    tot["doc_legacy"] += 1
                    continue
                if not low.endswith((".docx", ".docm")):
                    continue
                tot["docx"] += 1
                path = os.path.join(d, f)
                try:
                    with zipfile.ZipFile(path) as z:
                        rels = rels_of(z)
                        doc = ET.fromstring(z.read("word/document.xml"))
                        pics = pictures(doc)
                        text = " ".join(t.text or "" for t in doc.iter(f"{{{NS['w']}}}t"))
                        m = DATE_RE.findall(text)
                        if m:
                            tot["docs_with_date_in_text"] += 1
                            years_text[max(y for *_, y in m)] += 1
                        try:
                            core = ET.fromstring(z.read("docProps/core.xml"))
                            c = core.find("dcterms:created", NS)
                            if c is not None and c.text:
                                years_created[c.text[:4]] += 1
                        except KeyError:
                            pass
                        media = [n for n in z.namelist() if n.startswith("word/media/")]
                        tot["media_files"] += len(media)
                        seen_doc = set()
                        n_pics = 0
                        for p in pics:
                            target = rels.get(p["rid"]) if p["rid"] else None
                            if not target or target not in z.namelist():
                                tot["pictures_unresolved"] += 1
                                continue
                            data = z.read(target)
                            info = image_info(data)
                            if info["fmt"] in ("EMF", "WMF") or target.lower().endswith((".emf", ".wmf")):
                                tot["vector_or_icon"] += 1
                                continue
                            n_pics += 1
                            tot["pictures"] += 1
                            tot["vml_pictures"] += int(bool(p.get("vml")))
                            tot["anchored"] += int(p["anchor"])
                            tot["flipH"] += int(p["flipH"])
                            tot["flipV"] += int(p["flipV"])
                            tot["rotated"] += int(p["rot"] != 0)
                            tot["cropped"] += int(p["crop"])
                            tot["exif_date"] += int(info["exif_date"])
                            tot["exif_make"] += int(info["exif_make"])
                            tot["exif_orientation_not_1"] += int(info["exif_orientation"] != 1)
                            fmts[info["fmt"]] += 1
                            mps[mp_bin(info["w"] * info["h"] / 1e6)] += 1
                            long_side.append(max(info["w"], info["h"]))
                            h = hashlib.sha256(data).hexdigest()
                            if h in seen_doc:
                                tot["same_picture_twice_in_doc"] += 1
                            seen_doc.add(h)
                            hashes[h] += 1
                        per_doc_imgs.append(n_pics)
                        layouts["".join(shape(p) for p in pics)[:30]] += 1
                except Exception as e:
                    tot[f"unreadable_docx:{type(e).__name__}"] += 1
    long_side.sort()
    q = (lambda k: long_side[int(k * (len(long_side) - 1))]) if long_side else (lambda k: None)
    return {
        "totals": dict(tot),
        "pictures_per_doc": dict(sorted(collections.Counter(
            "0" if n == 0 else "1-4" if n < 5 else "5-8" if n < 9 else "9-12" if n < 13 else "13-20" if n < 21 else ">20"
            for n in per_doc_imgs).items())),
        "picture_formats": dict(fmts),
        "picture_megapixels": dict(mps),
        "picture_long_side_px": {"p10": q(0.1), "median": q(0.5), "p90": q(0.9)},
        "pictures_in_more_than_one_doc": sum(1 for v in hashes.values() if v > 1),
        "docs_created_by_year": dict(sorted(years_created.items())),
        "latest_date_in_text_by_year": dict(sorted(years_text.items())),
        "top_layouts_by_displayed_shape": layouts.most_common(10),
        "legend_layout": {"L": "landscape", "P": "portrait", "S": "square-ish", "?": "size unknown"},
    }


if __name__ == "__main__":
    print(json.dumps(census(sys.argv[1:]), ensure_ascii=False))
