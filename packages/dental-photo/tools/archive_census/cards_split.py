#!/usr/bin/env python3
"""Fixed order of orthodontic cards for the frozen test and validation, and the scans to look for.

Runs on the clinic's computer. Eligible: a card made in 2016 or later (DSLR protocol) with a frontal face photo and
>= 2 intraoral photos (view estimates from cards_views.py) and an EXIF shooting date. One card per patient (cards with
the same name are one patient; the most complete card wins, ties -> the earliest). The order is random with a fixed
seed, stratified by period, and fixed before any scan is looked up. stdout gets counts only; the CSV stays here.
"""
from __future__ import annotations

import collections
import csv
import datetime as dt
import io
import json
import os
import random
import sys

from PIL import Image

import cards_census as cc
import cards_views as cv

SEED = 20261105
N_TEST, N_VAL = 30, 10


def shot_day(pics: list[bytes]) -> str | None:
    days = collections.Counter()
    for b in pics:
        try:
            with Image.open(io.BytesIO(b)) as im:
                ex = im.getexif()
                s = str(ex.get_ifd(0x8769).get(0x9003) or ex.get(0x0132) or "")
            if s[:4].isdigit():
                days[dt.datetime.strptime(s[:10], "%Y:%m:%d").date().isoformat()] += 1
        except Exception:
            continue
    return days.most_common(1)[0][0] if days else None


def main(root: str, out_dir: str, sessions_path: str) -> None:
    census = {json.loads(l)["k"]: json.loads(l)["v"] for l in open("cards_cache.jsonl", encoding="utf-8")}
    views = {json.loads(l)["k"]: json.loads(l)["v"] for l in open("cards_views.jsonl", encoding="utf-8")}
    per_patient = collections.defaultdict(list)
    for p, feats in views.items():
        if not os.path.exists(p) or "error" in census.get(p, {"error": 1}):
            continue
        labs = [cv.label(f) for f in feats if not f.get("small")]
        c = collections.Counter(labs)
        year = census[p].get("year") or 0
        if year < 2016 or c["rest"] + c["smile"] == 0 or c["io"] < 2:
            continue
        name = os.path.basename(p)
        key = frozenset(cc.tokens(name)) or frozenset([name.lower()])
        score = (int(c["smile"] > 0) + int(c["rest"] > 0) + int(c["profile"] + c["three_quarter"] > 0), c["io"], -year)
        per_patient[key].append((score, p, c, year))
    chosen = []
    for key, cards in per_patient.items():
        score, p, c, year = max(cards)
        chosen.append({"key": key, "path": p, "counts": c, "year": year, "n_cards": len(cards)})
    no_date = 0
    for ch in chosen:
        ch["day"] = shot_day(cv.card_pictures(ch["path"]))
        no_date += int(ch["day"] is None)
    elig = [ch for ch in chosen if ch["day"]]
    rng = random.Random(SEED)
    strata = {k: sorted((c for c in elig if (c["day"] >= "2021-01-01") == k), key=lambda c: c["path"]) for k in (True, False)}
    for v in strata.values():
        rng.shuffle(v)
    n = len(elig)
    order, taken = [], {True: 0, False: 0}
    while len(order) < n:
        k = max((k for k in strata if taken[k] < len(strata[k])), key=lambda k: len(strata[k]) / n * (len(order) + 1) - taken[k])
        order.append(strata[k][taken[k]])
        taken[k] += 1
    # the same patient elsewhere: other eligible cards with a similar name, folders of the photo archive
    data = json.load(open(sessions_path, encoding="utf-8"))
    folders = [(f'{u["root"]}: {u["unit"]}', cc.tokens(u["unit"].split("/")[-1])) for u in data["units"].values()]
    keys = [c["key"] for c in order]
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "STL_для_тесту_і_валідації.csv")
    n_dup_card = n_dup_folder = 0
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["порядок", "вибірка (попередньо)", "картка", "дата фото", "шукати скан з", "по", "фото в картці (оцінка)",
                    "можливо той самий пацієнт", "скан знайдено (так/ні)", "дата скану",
                    "сепарація чи реставрації 11/21 між сканом і фото (так/ні)", "файли STL", "примітки"])
        for i, c in enumerate(order, 1):
            d = dt.date.fromisoformat(c["day"])
            same = [os.path.basename(o["path"]) for o, k in zip(order, keys) if o is not c and cc.similar(set(c["key"]), set(k))]
            same += [f for f, t in folders if cc.similar(set(c["key"]), t)]
            n_dup_card += int(any(not s.startswith(("5.2:", "photos:")) for s in same))
            n_dup_folder += int(any(s.startswith(("5.2:", "photos:")) for s in same))
            cnt = c["counts"]
            views_txt = f'анфас {cnt["rest"] + cnt["smile"]} (посмішка {cnt["smile"]}), профіль/3/4 {cnt["profile"] + cnt["three_quarter"]}, IO {cnt["io"]}'
            stage = "тест" if i <= N_TEST else "валідація" if i <= N_TEST + N_VAL else "резерв"
            w.writerow([i, stage, os.path.relpath(c["path"], root), d.isoformat(), (d - dt.timedelta(days=30)).isoformat(),
                        (d + dt.timedelta(days=30)).isoformat(), views_txt, " | ".join(same), "", "", "", "", ""])
    first = order[:N_TEST + N_VAL]
    print(json.dumps({
        "seed": SEED, "patients_eligible_before_date": len(chosen), "without_exif_date": no_date, "in_list": n,
        "recent_2021_2026": len(strata[True]), "2016_2020": len(strata[False]),
        "test_recent": sum(c["day"] >= "2021-01-01" for c in order[:N_TEST]),
        "first40_with_smile_estimate": sum(1 for c in first if c["counts"]["smile"] > 0),
        "first40_with_profile_or_34": sum(1 for c in first if c["counts"]["profile"] + c["counts"]["three_quarter"] > 0),
        "first40_median_io": sorted(c["counts"]["io"] for c in first)[len(first) // 2] if first else None,
        "patients_with_2plus_eligible_cards": sum(1 for c in chosen if c["n_cards"] > 1),
        "listed_with_similar_card_name": n_dup_card, "listed_with_similar_archive_folder": n_dup_folder,
        "file": os.path.basename(path),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
