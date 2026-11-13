"""Choose which clinic scans to label, from the pre-labelling summary (``prelabel`` summary.csv).

* **test** (default 36 scans): whole patients, chosen first and never trained on. About 70% are
  hard cases (teeth missing, crowding or spacing, the model in doubt), the rest ordinary scans so
  the test also says how the model does on a typical patient. One visit per test patient is
  labelled; the patient's other visits are held out as well (same teeth: they would leak).
* **train** (default 200 scans): from the other patients, stratified by jaw x missing teeth x
  crowding/spacing x model doubt, with more weight on the strata where the model doubts, and
  inside each stratum the most different scans first (farthest point sampling). At most
  ``max_per_patient`` scans per patient.
* **calib** (default 10, part of train): labelled by two technicians to measure agreement.
* **excluded**: failed pre-labelling, very few teeth (partial scans), models with a base, and scans declared
  mixed or primary dentition (``dentition``, dental-seg G-55: no automatic numbers for them, deferred as the
  labelling guidelines defer primary teeth).
* **pool**: everything else, for later rounds (``previous`` keeps earlier choices fixed).

The hard-case signals come from the model's own pre-labels, so they are proxies: the technician
fixes the labels, the doctor can move scans between subsets before labelling starts.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from .dentition import NO_NUMBERS
from .prelabel import REFUSED, read_summary

SELECTION_FIELDS = ["order", "name", "patient", "jaw", "tag", "visit", "subset", "calib", "stratum",
                    "hard_score", "reasons", "n_teeth", "missing", "min_conf", "n_flags",
                    "crowding_mm", "spacing_mm", "irregularity_mm"]
_FEATURES = ["n_teeth", "n_missing", "third_molars", "min_conf", "mean_conf", "irregularity_mm",
             "crowding_mm", "spacing_mm", "arch_width_mm", "arch_depth_mm", "numbering_margin",
             "n_flags"]


def _f(r: dict, k: str, default=np.nan) -> float:
    try:
        v = r.get(k, "")
        return float(v) if v not in ("", None) else default
    except (TypeError, ValueError):
        return default


def _features(rows: list[dict]) -> np.ndarray:
    X = np.array([[_f(r, k) for k in _FEATURES] for r in rows], dtype=np.float64)
    if len(X) == 0:
        return X.reshape(0, len(_FEATURES))
    X[:, _FEATURES.index("numbering_margin")] = np.minimum(
        np.nan_to_num(X[:, _FEATURES.index("numbering_margin")], nan=10.0), 10.0)
    med = np.nanmedian(X, axis=0)
    med = np.where(np.isfinite(med), med, 0.0)
    X = np.where(np.isfinite(X), X, med)
    q75, q25 = np.percentile(X, 75, axis=0), np.percentile(X, 25, axis=0)
    scale = np.where(q75 - q25 > 1e-6, q75 - q25, np.maximum(X.std(0), 1.0))
    return (X - med) / scale


def hardness(rows: list[dict]) -> list[dict]:
    """Per scan: which hard-case signals are on, a score, and readable reasons."""
    crowd = np.array([_f(r, "crowding_mm", 0.0) for r in rows])
    irr = np.array([_f(r, "irregularity_mm", 0.0) for r in rows])
    c_hi = max(np.percentile(crowd, 75), 1.0) if len(rows) else 1.0
    i_hi = max(np.percentile(irr, 75), 0.8) if len(rows) else 0.8
    out = []
    for r, c, i in zip(rows, crowd, irr):
        n_missing = int(_f(r, "n_missing", 0))
        spacing = _f(r, "spacing_mm", 0.0)
        margin = _f(r, "numbering_margin", np.inf)
        doubt = int(_f(r, "n_flags", 0)) > 0 or _f(r, "min_conf", 1.0) < 0.8 or margin < 2.0
        crowded = c >= c_hi or i >= i_hi
        spaced = spacing >= 2.0
        reasons = []
        if n_missing:
            reasons.append(f"missing {r.get('missing', '')}".strip())
        if crowded:
            reasons.append(f"crowding {c:.1f} mm, irregularity {i:.1f} mm")
        if spaced:
            reasons.append(f"spacing {spacing:.1f} mm")
        if doubt:
            fl = r.get("flags", "")
            reasons.append("model in doubt" + (f": {fl[:120]}" if fl else ""))
        if int(_f(r, "third_molars", 0)):
            reasons.append("third molars")
        score = (1.0 * bool(n_missing) + 1.0 * crowded + 0.5 * spaced + 1.0 * doubt
                 + 0.1 * min(n_missing, 4) + 0.1 * min(c / c_hi, 3) + 0.2 * (1 - _f(r, "min_conf", 1.0)))
        out.append({"missing": bool(n_missing), "crowded": crowded or spaced, "doubt": doubt,
                    "score": round(float(score), 3), "reasons": "; ".join(reasons)})
    return out


def _fps(X: np.ndarray, cand: list[int], k: int, first: int | None, cap_ok, on_pick=None) -> list[int]:
    """Farthest point sampling over rows ``cand`` of X, starting at ``first``; ``cap_ok(i)``
    may veto a pick (e.g. a patient already has enough scans), ``on_pick(i)`` is told of each."""
    chosen: list[int] = []
    if not cand or k <= 0:
        return chosen
    cand = list(cand)
    d = np.full(len(cand), np.inf)
    pos = {c: j for j, c in enumerate(cand)}
    order = [first] if first is not None else []
    nxt = next((c for c in order + cand if cap_ok(c)), None)
    while nxt is not None and len(chosen) < k:
        chosen.append(nxt)
        if on_pick is not None:
            on_pick(nxt)
        d = np.minimum(d, np.linalg.norm(X[cand] - X[nxt], axis=1))
        d[pos[nxt]] = -1.0
        nxt = None
        for j in np.argsort(-d, kind="stable"):
            if d[j] < 0:
                break
            if cap_ok(cand[j]):
                nxt = cand[j]
                break
            d[j] = -1.0
    return chosen


def _allocate(sizes: dict, weights: dict, total: int) -> dict:
    """Integer budget per stratum, proportional to the weights, capped by the stratum size."""
    alloc = {s: 0 for s in sizes}
    left = total
    active = {s for s in sizes if sizes[s] > 0}
    while left > 0 and active:
        wsum = sum(weights[s] for s in active)
        give = {s: max(1, int(round(left * weights[s] / wsum))) for s in active}
        changed = False
        for s in sorted(active, key=lambda s: -weights[s]):
            g = min(give[s], sizes[s] - alloc[s], left)
            if g > 0:
                alloc[s] += g
                left -= g
                changed = True
            if alloc[s] >= sizes[s]:
                active.discard(s)
            if left <= 0:
                break
        if not changed:
            break
    return alloc


def select_scans(summary_rows: list[dict], n_train: int = 200, n_test: int = 36, n_calib: int = 10,
                 test_hard_frac: float = 0.7, max_per_patient: int = 2, seed: int = 42,
                 previous: list[dict] | None = None, include_base_models: bool = False,
                 max_test_frac: float = 0.25, dentition: dict | None = None) -> list[dict]:
    rng = np.random.default_rng(seed)
    rows = [dict(r) for r in summary_rows]
    for r in rows:
        r.setdefault("patient", r["name"].rsplit("_", 1)[0])
    prev = {r["name"]: r for r in (previous or [])}
    prev_test_patients = {r["patient"] for r in (previous or []) if r.get("subset") == "test"}

    # ---- exclusions
    usable = []
    for r in rows:
        why = ""
        stage = (dentition or {}).get(r["name"])
        if stage in NO_NUMBERS:
            why = f"declared {stage} dentition (G-55): no automatic numbers, deferred"
        elif str(r.get("error") or "").startswith(REFUSED):
            why = r["error"][:80]
        elif r.get("error"):
            why = f"pre-labelling failed: {r['error'][:80]}"
        elif _f(r, "n_teeth", 0) < 6:
            why = f"only {r.get('n_teeth')} teeth found: partial scan?"
        elif r.get("occlusal_method") == "base" and not include_base_models:
            why = "model with a base, not an intraoral scan"
        elif "orientation:" in r.get("flags", "") and _f(r, "n_teeth", 0) < 10:
            why = "orientation doubtful and few teeth"
        if why:
            r.update(subset="excluded", reasons=why, calib="", stratum="", hard_score="")
        else:
            usable.append(r)
    hard = hardness(usable)
    for r, h in zip(usable, hard):
        r["_h"] = h
        r["hard_score"] = h["score"]
        r["reasons"] = h["reasons"]
        r["stratum"] = (f"{r.get('jaw', '')}/{'missing' if h['missing'] else 'complete'}/"
                        f"{'crowded' if h['crowded'] else 'aligned'}/{'doubt' if h['doubt'] else 'sure'}")
        r["calib"] = ""
    X = _features(usable)
    idx_of = {r["name"]: i for i, r in enumerate(usable)}
    by_patient: dict[str, list[dict]] = {}
    for r in usable:
        by_patient.setdefault(r["patient"], []).append(r)

    # ---- test: whole patients, one visit each (the hardest), other visits held out
    def best_visit(p):
        visits: dict[int, list[dict]] = {}
        for r in by_patient[p]:
            visits.setdefault(int(_f(r, "visit", 1)), []).append(r)
        return max(visits.values(), key=lambda v: (sum(x["_h"]["score"] for x in v), len(v)))

    test_patients = [p for p in sorted(by_patient) if p in prev_test_patients]
    n_scans = lambda ps: sum(len(best_visit(p)) for p in ps)  # noqa: E731
    patients = [p for p in sorted(by_patient) if p not in prev_test_patients]
    p_score = {p: max(x["_h"]["score"] for x in best_visit(p)) for p in patients}
    p_feat = {p: X[[idx_of[x["name"]] for x in best_visit(p)]].mean(0) for p in patients}
    hard_p = [p for p in patients if p_score[p] >= 1.0]
    easy_p = [p for p in patients if p_score[p] < 1.0]
    want_hard = int(round(test_hard_frac * n_test))
    # a small pool must not go to the test whole: at most max_test_frac of the patients
    cap = max(1, int(max_test_frac * (len(patients) + len(test_patients))))
    full = lambda: n_scans(test_patients) >= n_test or len(test_patients) >= cap  # noqa: E731
    if hard_p and not full():
        P = np.array([p_feat[p] for p in hard_p])
        order = _fps(P, list(range(len(hard_p))), len(hard_p),
                     int(np.argmax([p_score[p] for p in hard_p])), lambda i: True)
        for i in order:
            if (n_scans(test_patients) >= min(want_hard, n_test) and test_patients) or full():
                break
            test_patients.append(hard_p[i])
    rest = [p for p in easy_p + hard_p if p not in test_patients]
    rng.shuffle(rest)
    for p in rest:
        if full():
            break
        test_patients.append(p)
    test_names = set()
    for p in test_patients:
        for r in best_visit(p):
            test_names.add(r["name"])
    for r in usable:
        if r["patient"] in test_patients:
            r["subset"] = "test" if r["name"] in test_names else "held_out"
            if r["subset"] == "held_out":
                r["reasons"] = ("other visit of a test patient; " + r["reasons"]).strip("; ")

    # ---- train: stratified, farthest point sampling inside each stratum
    per_patient: dict[str, int] = {}
    chosen = []
    for r in usable:                                # earlier rounds stay chosen
        pr = prev.get(r["name"])
        if pr and pr.get("subset") in ("train",) and r["patient"] not in test_patients:
            r["subset"] = "train"
            r["calib"] = pr.get("calib", "")
            chosen.append(r)
            per_patient[r["patient"]] = per_patient.get(r["patient"], 0) + 1
    cand = [r for r in usable if r.get("subset") not in ("test", "held_out", "train")]
    strata: dict[str, list[dict]] = {}
    for r in cand:
        strata.setdefault(r["stratum"], []).append(r)
    weights = {s: np.sqrt(len(v)) * (1.5 if s.endswith("/doubt") else 1.0)
               * (1.25 if "/missing/" in s or "/crowded/" in s else 1.0) for s, v in strata.items()}
    alloc = _allocate({s: len(v) for s, v in strata.items()}, weights, max(0, n_train - len(chosen)))
    rank = {}

    def cap_ok(i):
        return per_patient.get(usable[i]["patient"], 0) < max_per_patient

    def on_pick(i):
        per_patient[usable[i]["patient"]] = per_patient.get(usable[i]["patient"], 0) + 1

    for s in sorted(strata, key=lambda s: -weights[s]):
        members = strata[s]
        ids = [idx_of[r["name"]] for r in members]
        first = ids[int(np.argmax([r["_h"]["score"] for r in members]))]

        picked = _fps(X, ids, alloc[s], first, cap_ok, on_pick)
        for k, i in enumerate(picked):
            r = usable[i]
            r["subset"] = "train"
            rank[r["name"]] = k
            chosen.append(r)
    short = n_train - len(chosen)
    if short > 0:                 # strata ran out (patient cap): fill from all that is left
        left = [idx_of[r["name"]] for r in usable if not r.get("subset")]
        if left:
            far = np.array([min((np.linalg.norm(X[i] - X[idx_of[c["name"]]]) for c in chosen),
                                default=0.0) for i in left])
            first = left[int(np.argmax(far))]
            picked = _fps(X, left, short, first, cap_ok, on_pick)
            base = max(rank.values(), default=-1) + 1
            for k, i in enumerate(picked):
                r = usable[i]
                r["subset"] = "train"
                rank[r["name"]] = base + k
                chosen.append(r)
    for r in usable:
        if not r.get("subset"):
            r["subset"] = "pool"

    # ---- calibration scans: part of train, half per jaw, spread over strata
    have = sum(1 for r in chosen if r.get("calib"))
    if n_calib > have:
        pool = [r for r in chosen if not r.get("calib")]
        rng.shuffle(pool)
        pool.sort(key=lambda r: r.get("jaw", ""))
        jaws = {}
        for r in pool:
            jaws.setdefault(r.get("jaw", ""), []).append(r)
        seen_strata = set()
        need = n_calib - have
        while need > 0 and any(jaws.values()):
            for j in sorted(jaws):
                if need <= 0 or not jaws[j]:
                    continue
                lst = jaws[j]
                k = next((i for i, r in enumerate(lst) if r["stratum"] not in seen_strata), 0)
                r = lst.pop(k)
                r["calib"] = "1"
                seen_strata.add(r["stratum"])
                need -= 1

    # ---- labelling order: calibration, then test, then train (most informative first)
    def order_key(r):
        sub = r.get("subset")
        if sub == "train" and r.get("calib"):
            return (0, 0, r["name"])
        if sub == "test":
            return (1, -float(r.get("hard_score") or 0), r["name"])
        if sub == "train":
            return (2, rank.get(r["name"], -1), r["name"])
        return (9, 0, r["name"])

    out = sorted(rows, key=order_key)
    n = 0
    for r in out:
        r.pop("_h", None)
        if r.get("subset") in ("train", "test"):
            n += 1
            r["order"] = n
        else:
            r["order"] = ""
    return out


def write_selection(out_dir, rows: list[dict]) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "selection.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SELECTION_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    test_p = sorted({r["patient"] for r in rows if r.get("subset") in ("test", "held_out")})
    (out / "test_patients.txt").write_text("\n".join(test_p) + ("\n" if test_p else ""))
    to_label = [r["name"] for r in rows if r.get("subset") in ("train", "test")]
    (out / "to_label.txt").write_text("\n".join(to_label) + ("\n" if to_label else ""))
    counts = {}
    for r in rows:
        counts[r.get("subset", "")] = counts.get(r.get("subset", ""), 0) + 1
    lines = ["# Відбір сканів для розмітки", "",
             "| Частина | Сканів |", "| --- | --- |"]
    names = {"test": "тест (не тренуємо)", "held_out": "інші візити тестових пацієнтів",
             "train": "розмітка для навчання", "pool": "резерв для наступних раундів",
             "excluded": "виключено"}
    for k in ("train", "test", "held_out", "pool", "excluded"):
        if counts.get(k):
            lines.append(f"| {names[k]} | {counts[k]} |")
    calib = sum(1 for r in rows if r.get("calib"))
    lines += ["", f"Калібрувальних сканів (їх розмічають двоє техніків, вони входять у навчальні): {calib}.", "",
              "## Навчальні скани за групами", "", "| Група (щелепа/зуби/положення/модель) | Сканів |",
              "| --- | --- |"]
    st = {}
    for r in rows:
        if r.get("subset") == "train":
            st[r["stratum"]] = st.get(r["stratum"], 0) + 1
    for k in sorted(st):
        lines.append(f"| {k} | {st[k]} |")
    test = [r for r in rows if r.get("subset") == "test"]
    hard = sum(1 for r in test if float(r.get("hard_score") or 0) >= 1.0)
    lines += ["", f"Тест: сканів {len(test)}, пацієнтів {len({r['patient'] for r in test})}, "
              f"складних сканів {hard}.", ""]
    excl = [r for r in rows if r.get("subset") == "excluded"]
    if excl:
        lines += ["## Виключені", ""] + [f"- {r['name']}: {r.get('reasons', '')}" for r in excl[:50]]
    (out / "selection.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return counts


def read_selection(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def select_from_files(summary_csv, out_dir, previous=None, **kw) -> dict:
    rows = read_summary(summary_csv)
    prev = read_selection(previous) if previous else None
    sel = select_scans(rows, previous=prev, **kw)
    return write_selection(out_dir, sel)
