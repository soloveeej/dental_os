#!/usr/bin/env python3
"""Order the MVP candidates for the frozen test and validation, and list the scans the doctor has to find.

Runs on the clinic's computer. Candidates are the patients whose most complete >= 9-photo session has frontal face
photos and >= 5 intraoral photos (q4_faces.py). The order is random with a fixed seed, stratified by period
(2025-2026 vs earlier), and is fixed BEFORE anyone looks for scans: the doctor walks down the list, and the first
30 patients with a matching scan form the test, the next 10 the validation; the rest go to training.
stdout gets only counts; the CSV (with folder names) stays on this computer.
"""
from __future__ import annotations

import collections
import csv
import datetime as dt
import json
import os
import random
import re
import sys
import unicodedata

import q4_faces as qf
import q4_views as base

SEED = 20261102
N_TEST, N_VAL = 30, 10


def tokens(unit: str) -> set[str]:
    name = unit.split("/")[-1]
    if name == "(loose)":
        return set()
    s = unicodedata.normalize("NFKC", name).lower().replace("’", "'").replace("ʼ", "'")
    return set(re.findall(r"[a-zа-яіїєґ']{3,}", s))


def main(out_dir: str) -> None:
    data = json.load(open("q4_sessions.json", encoding="utf-8"))
    c1, c3, t = base.load_cache("q4_features.jsonl"), base.load_cache("q4_yunet.jsonl"), qf.T3
    per_unit = collections.defaultdict(list)
    for s in data["sessions"]:
        c = collections.Counter(qf.label3(c1.get(p), c3.get(p), e, t) for p, e in s["photos"])
        per_unit[s["unit"]].append({"day": s["day"], "kind": qf.kind3(c, t)})
    cands = []
    for key, sess in per_unit.items():
        best = max(sess, key=lambda x: (qf.RANK3[x["kind"]], -int(x["day"].replace("-", ""))))
        if qf.RANK3[best["kind"]] >= 4:
            cands.append({"key": key, "day": best["day"], "recent": best["day"] >= "2025-01-01"})

    # random order, stratified by period, fixed before any scan is looked up
    rng = random.Random(SEED)
    strata = {k: sorted((c for c in cands if c["recent"] == k), key=lambda c: c["key"]) for k in (True, False)}
    for v in strata.values():
        rng.shuffle(v)
    n = len(cands)
    share = {k: len(v) / n for k, v in strata.items()}
    order, taken = [], {True: 0, False: 0}
    while len(order) < n:
        k = max((k for k in strata if taken[k] < len(strata[k])),
                key=lambda k: share[k] * (len(order) + 1) - taken[k])
        order.append(strata[k][taken[k]])
        taken[k] += 1

    # possible same patient under two folder names (the photos folder and 5.2 overlap in 2026)
    all_units = list(data["units"])
    toks = {u: tokens(data["units"][u]["unit"]) for u in all_units}
    dup = {}
    for c in order:
        a = toks[c["key"]]
        hits = [u for u in all_units if u != c["key"] and a and toks[u]
                and len(a & toks[u]) / len(a | toks[u]) >= 0.5 and any(len(x) >= 4 for x in a & toks[u])]
        dup[c["key"]] = hits

    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "STL_для_тесту_і_валідації.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["порядок", "вибірка (попередньо)", "тека", "пацієнт (тека)", "дата сеансу фото", "шукати скан з",
                    "по", "STL уже в теці", "можливо той самий пацієнт у теці", "скан знайдено (так/ні)",
                    "дата скану", "сепарація чи реставрації 11/21 між сканом і фото (так/ні)", "файли STL", "примітки"])
        for i, c in enumerate(order, 1):
            u = data["units"][c["key"]]
            d = dt.date.fromisoformat(c["day"])
            stage = "тест" if i <= N_TEST else "валідація" if i <= N_TEST + N_VAL else "резерв"
            w.writerow([i, stage, u["root"], u["unit"], d.isoformat(), (d - dt.timedelta(days=30)).isoformat(),
                        (d + dt.timedelta(days=30)).isoformat(), "так" if u["mesh"] else "ні",
                        " | ".join(f'{data["units"][h]["root"]}: {data["units"][h]["unit"]}' for h in dup[c["key"]]),
                        "", "", "", "", ""])
    first40 = order[:N_TEST + N_VAL]
    print(json.dumps({
        "seed": SEED, "candidates": n, "recent_2025_2026": len(strata[True]), "earlier": len(strata[False]),
        "test_recent": sum(c["recent"] for c in order[:N_TEST]),
        "validation_recent": sum(c["recent"] for c in order[N_TEST:N_TEST + N_VAL]),
        "first40_with_stl_in_folder": sum(1 for c in first40 if data["units"][c["key"]]["mesh"]),
        "first40_by_folder": dict(collections.Counter(data["units"][c["key"]]["root"] for c in first40)),
        "candidates_with_possible_same_patient_elsewhere": sum(1 for c in order if dup[c["key"]]),
        "of_them_in_first40": sum(1 for c in first40 if dup[c["key"]]),
        "file": os.path.basename(path),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
