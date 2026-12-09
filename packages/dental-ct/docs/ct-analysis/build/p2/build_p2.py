"""Validate phase-2 requirements against the phase-1 coverage map and render tables.

Usage: python3 -I build_p2.py <p2 dir> <p1 dir> <out dir>
"""
import csv
import importlib.util
import io
import json
import re
import sys
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

P2, P1, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REQS = load(P2 / "requirements.py", "requirements").REQS
ROWS = load(P1 / "coverage_rows.py", "coverage_rows").ROWS
RF = ["id", "group", "title", "text", "release", "acceptance", "verify", "hazards", "rows", "source"]
CF = ["id", "section", "item", "specialties", "json_field", "metric", "hazards", "status", "tier", "confidence",
      "source", "note"]
reqs = [dict(zip(RF, t)) for t in REQS]
rows = [dict(zip(CF, t)) for t in ROWS]
row_by = {r["id"]: r for r in rows}

GROUPS = OrderedDict([
    ("GEN", "Загальні вимоги"), ("QA", "Вхід і QA-брама"), ("ANON", "Знеособлення й потоки даних"),
    ("SEG", "Сегментація"), ("LMK", "Орієнтири"), ("MEAS", "Ядро вимірів"), ("PLG", "Плагіни: загальне"),
    ("ORT", "Плагін «Ортодонтія й елайнери» (ПРОМТ §6.1)"), ("IMP", "Плагін «Ортопедія й імплантологія» (ПРОМТ §6.2)"),
    ("SUR", "Плагін «Хірургія» (ПРОМТ §6.4)"), ("PER", "Плагін «Пародонтологія» (ПРОМТ §6.5)"),
    ("END", "Плагін «Ендодонтія» (ПРОМТ §6.3), частина Tier 1"), ("AIR", "Плагін «Дихальні шляхи» (ПРОМТ §6.8)"),
    ("RAD", "Плагін «Рентгенологія» (ПРОМТ §6.9)"), ("FND", "Знахідки й прапорці"),
    ("FUS", "Злиття й експорт у планувальник"), ("REP", "Звіт"), ("REV", "Перевірка лікарем і переглядач"),
    ("EXP", "Формати експорту"), ("SEC", "Розгортання, безпека, дані"), ("OPS", "Експлуатація"),
    ("MIG", "Виправлення v0 (OQ10 а)"), ("VER", "Інфраструктура перевірки"),
])
RELEASES = {"v1", "v2", "дослідж."}
VERIFY = {"U", "B", "M", "R2", "I", "D", "C", "V", "Dc", "Us"}
HAZ_RE = re.compile(r"^H(0[1-9]|1[0-6])$|^H(1[7-9]|2[0-3])\*$")
ID_RE = re.compile(r"\b(QA|[SLMFPRXV])(\d{2,3})\b(?:\s*[–-]\s*(?:QA|[SLMFPRXV])?(\d{2,3})\b)?")


def expand(text):
    out = []
    for m in ID_RE.finditer(text):
        p, a, b = m.group(1), int(m.group(2)), m.group(3)
        width = len(m.group(2))
        if b is None:
            out.append(f"{p}{a:0{width}d}")
        else:
            for n in range(a, int(b) + 1):
                out.append(f"{p}{n:02d}")
    return out


errors, warnings = [], []
seen = set()
for r in reqs:
    if r["id"] in seen:
        errors.append(f"{r['id']}: повторний ID")
    seen.add(r["id"])
    if not re.match(r"^R-[A-Z]+-\d{2}$", r["id"]):
        errors.append(f"{r['id']}: формат ID")
    if r["group"] not in GROUPS or not r["id"].startswith(f"R-{r['group']}-"):
        errors.append(f"{r['id']}: група {r['group']}")
    for k in RF:
        if not str(r[k]).strip():
            errors.append(f"{r['id']}: порожнє поле {k}")
        if "|" in str(r[k]):
            errors.append(f"{r['id']}: символ | у полі {k}")
    if r["release"] not in RELEASES:
        errors.append(f"{r['id']}: випуск {r['release']}")
    for v in r["verify"].split(", "):
        if v not in VERIFY:
            errors.append(f"{r['id']}: перевірка {v}")
    for h in r["hazards"].split("; "):
        if not HAZ_RE.match(h):
            errors.append(f"{r['id']}: небезпека {h}")
    r["_rows"] = expand(r["rows"])
    for i in r["_rows"]:
        if i not in row_by:
            errors.append(f"{r['id']}: невідомий рядок карти {i}")
    # every number with a unit (in the text or the criterion) needs a source tag in the same field;
    # "ПЛАН" alone is not enough: plan numbers are achieved v0 results, so they also need confirm_by_clinician
    TAG = re.compile(r"confirm_by_clinician|pending|verify|REF-\d|C-\d|T-\d|\bA\d+\b|фаз[аиі] 1|Greenstein|Rédua|"
                     r"§\d|правило 3|промт|ПРОМТ|v0|A4|100 %")
    NUMU = re.compile(r"(?<![\w.])\d+(?:,\d+)?\s*(?:мм|°|%)(?!\w)")
    for fld in ("text", "acceptance"):
        val = r[fld]
        for mnum in NUMU.finditer(val):
            if mnum.group(0).startswith("95 %") or mnum.group(0) == "100 %":
                continue
            if not TAG.search(val):
                warnings.append(f"{r['id']}: число «{mnum.group(0)}» у полі {fld} без позначки джерела")
                break
        if "ПЛАН" in val and "confirm_by_clinician" not in val:
            warnings.append(f"{r['id']}: «ПЛАН» у полі {fld} без confirm_by_clinician")

# traceability: every Tier-1 row has a v1 requirement
trace = defaultdict(list)
for r in reqs:
    for i in r["_rows"]:
        trace[i].append(r["id"])
tier1 = [r["id"] for r in rows if r["tier"] == "1"]
uncovered = [i for i in tier1 if not any(rq.startswith("R-") and
                                          next(x for x in reqs if x["id"] == rq)["release"] == "v1"
                                          for rq in trace.get(i, []))]
if uncovered:
    errors.append(f"рядки Tier 1 без вимоги v1: {uncovered}")
haz = Counter(h for r in reqs for h in r["hazards"].split("; "))
for i in range(1, 17):
    if haz[f"H{i:02d}"] == 0:
        errors.append(f"небезпека H{i:02d} без вимоги")
for i in range(17, 24):
    if haz[f"H{i}*"] == 0:
        warnings.append(f"кандидат H{i}* без вимоги")

row_haz_gaps = []
for row in rows:
    if row["tier"] != "1":
        continue
    req_h = set()
    for rid in trace.get(row["id"], []):
        rq = next(x for x in reqs if x["id"] == rid)
        if rq["release"] == "v1":
            req_h |= set(rq["hazards"].split("; "))
    own = {h.strip() for h in row["hazards"].split(";") if h.strip() and h.strip() != "—"}
    miss = sorted(own - req_h)
    if miss:
        row_haz_gaps.append(f"{row['id']}: {', '.join(miss)}")
if row_haz_gaps:
    warnings.append(f"рядки Tier 1, чиї небезпеки не названо в жодній вимозі v1 ({len(row_haz_gaps)}): " + "; ".join(row_haz_gaps))

if errors:
    print("ПОМИЛКИ:")
    for e in errors:
        print(" -", e)
    sys.exit(1)

# ---------- markdown tables per group ----------
md = io.StringIO()
for g, title in GROUPS.items():
    gr = [r for r in reqs if r["group"] == g]
    md.write(f"### 6.{list(GROUPS).index(g) + 3} {title}\n\n")
    md.write("| ID | Вимога | Випуск | Критерій приймання | Перевірка | Небезпеки | Рядки карти | Джерело |\n")
    md.write("|---|---|---|---|---|---|---|---|\n")
    for r in gr:
        md.write(f"| {r['id']} | **{r['title']}.** {r['text']} | {r['release']} | {r['acceptance']} | "
                 f"{r['verify']} | {r['hazards'].replace('; ', ', ')} | {r['rows']} | {r['source']} |\n")
    md.write("\n")
(OUT / "req_tables.md").write_text(md.getvalue(), encoding="utf-8")

# ---------- CSV ----------
with open(OUT / "requirements.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(RF)
    for r in reqs:
        w.writerow([r[k] for k in RF])
with open(OUT / "traceability.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["row_id", "tier", "status", "item", "requirements"])
    for row in rows:
        w.writerow([row["id"], row["tier"], row["status"], row["item"], "; ".join(trace.get(row["id"], []))])

stats = {
    "n_req": len(reqs),
    "by_release": dict(Counter(r["release"] for r in reqs)),
    "by_group": {g: sum(1 for r in reqs if r["group"] == g) for g in GROUPS},
    "tier1_rows": len(tier1),
    "tier1_traced": len(tier1) - len(uncovered),
    "hazards": dict(sorted(haz.items())),
    "warnings": warnings,
}
(OUT / "req_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in stats.items() if k != "hazards"}, ensure_ascii=False))
