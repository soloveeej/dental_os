# -*- coding: utf-8 -*-
"""Assemble the phase-4 document from sections, generated tables and fills.

Usage: python3 -I assemble_p4.py <p4 dir> <phase2 requirements csv> <p3 dir> <out docs dir> [--draft]
Requires <p4>/out/tables/*.md and <p4>/out/csv/*.csv from build_p4.py.
"""
import csv
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

P4, REQ_CSV, P3, OUT = (Path(a) for a in sys.argv[1:5])
DRAFT = "--draft" in sys.argv


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vd = load(P4 / "vdata.py", "vdata")
fl = load(P4 / "fills.py", "fills")
hz3 = load(P3 / "hazards.py", "hazards3")
dc3 = load(P3 / "docs.py", "docs3")
problems = []

ORDER = ["s00_status", "s01_goals", "s02_datasets", "s03_dedup", "s04_splits", "s05_metrics", "s06_acceptance",
         "s07_samples", "s08_calibration", "s09_reference", "s10_phantoms", "s11_beyond", "s12_readers_usability",
         "s13_ethics", "s14_reporting", "s15_open", "s16_sources", "s17_selfcheck", "s18_review"]

parts = []
for name in ORDER:
    p = P4 / "sections" / f"{name}.md"
    if not p.exists():
        problems.append(f"missing section {name}")
        continue
    parts.append(p.read_text(encoding="utf-8").rstrip() + "\n")
doc = "\n".join(parts)

tables = {p.stem: p.read_text(encoding="utf-8").rstrip() for p in (P4 / "out" / "tables").glob("*.md")}

# fills and tables (fills may contain tables and sources)
for _ in range(3):
    for k, v in fl.FILLS.items():
        doc = doc.replace("{{" + k + "}}", v)
    for k, v in tables.items():
        doc = doc.replace("{{TABLE:" + k + "}}", v)

# numbers
summ = json.loads((P4 / "out" / "summary.json").read_text(encoding="utf-8"))
NUM = {
    "N_DS": str(len(vd.DATASETS)), "N_SETS": str(len(vd.SETS)), "N_MT": str(len(vd.METRICS)),
    "N_VREQ": str(len(vd.VREQ)), "N_NEED": str(summ["reqs_needing_validation"]), "N_VEX": str(len(vd.VEXEMPT)),
    "ANN_LO": f"{summ['annotation_hours'][0]}", "ANN_HI": f"{summ['annotation_hours'][1]}",
    "N_PH": str(len(vd.PHANTOMS)), "N_SRC": str(len(fl._S)),
    "N_CONFIRM": str(summ["status_counts"]["confirm"]), "N_TECH": str(summ["status_counts"]["technical"]),
    "N_REPORT": str(summ["status_counts"]["report"]),
}
for scope, key in (("core", "CORE"), ("enrich", "ENR"), ("v2", "V2")):
    lo, hi = summ["annotation_by_scope"].get(scope, [0, 0])
    NUM[f"ANN_{key}_LO"], NUM[f"ANN_{key}_HI"] = f"{lo:,}".replace(",", " "), f"{hi:,}".replace(",", " ")
    for per_week in vd.HOURS_PER_WEEK:
        NUM[f"WK{per_week}_{key}"] = f"{lo / per_week:.0f}–{hi / per_week:.0f}"
# core + enrichment from the unrounded sums (rounding the subtotals first would be off by one)
core_lo, core_hi = summ["annotation_scope_exact"].get("core", [0, 0])
enr_lo, enr_hi = summ["annotation_scope_exact"].get("enrich", [0, 0])
NUM["ANN_V1_LO"] = f"{round(core_lo + enr_lo):,}".replace(",", " ")
NUM["ANN_V1_HI"] = f"{round(core_hi + enr_hi):,}".replace(",", " ")
NUM["ARCHIVE_N"] = str(vd.ARCHIVE_N)
NUM["DEM_ADULT"] = str(vd.DEMAND_ADULT)
NUM["DEM_CHILD"] = str(vd.DEMAND_CHILD)
NUM["DEM_SHORT"] = str(vd.DEMAND_ADULT - vd.ARCHIVE_N)
NUM["DEM_ADULT_MAX"] = str(vd.DEMAND_ADULT + next(x["n"] for x in vd.ANNOT if x["id"] == "AN-MENT"))
# OQ64 a (not chosen): each Sirona device its own subgroup -> rows whose own minimum would apply per device get a second copy
# AN-MIX: only the positives (mixed dentition) get a per-device minimum; the adolescents' specificity is only reported
DEV_DOUBLE = {"AN-TD": 1.0, "AN-PULP": 1.0, "AN-MIX": 0.5, "AN-MET": 1.0, "AN-QA": 1.0, "AN-DEF": 1.0,
              "AN-ENR": 1.0, "AN-ENRM": 1.0, "AN-FUS": 1.0, "AN-MENT": 1.0}
_an = {x["id"]: x for x in vd.ANNOT}
def _rate(a, i):
    return a["annotators"] * a["per_scan_h"][i] + a["adjud_h"][i]
NUM["DEV_AN_LO"] = f"{sum(f * _an[k]['n'] * _rate(_an[k], 0) for k, f in DEV_DOUBLE.items()):,.0f}".replace(",", " ")
NUM["DEV_AN_HI"] = f"{sum(f * _an[k]['n'] * _rate(_an[k], 1) for k, f in DEV_DOUBLE.items()):,.0f}".replace(",", " ")
NUM["DEV_ADULT_MAX"] = f"{vd.DEMAND_ADULT + _an['AN-QA']['n'] + vd.ENR_TOTAL + 2 * _an['AN-MENT']['n']:,}".replace(",", " ")
NUM["DEV_ADULT"] = f"{vd.DEMAND_ADULT + _an['AN-QA']['n'] + vd.ENR_TOTAL:,}".replace(",", " ")
NUM["DEV_CHILD"] = str(vd.DEMAND_CHILD + vd.B5_N)
for per_week in vd.HOURS_PER_WEEK:
    NUM[f"WK{per_week}_V1"] = f"{(core_lo + enr_lo) / per_week:.0f}–{(core_hi + enr_hi) / per_week:.0f}"
for aid, (lo, hi) in summ["annotation_by_row"].items():
    NUM["AN:" + aid] = f"{lo:.0f}–{hi:.0f}"
st = load(P4 / "stats_p4.py", "st")
for item in vd.SAMPLE:
    NUM["SS:" + item["id"]] = str(item["calc"](st))


def pct(x):
    return f"{x * 100:.1f} %".replace(".", ",")


for n in (30, 40, 50, 60, 100, 120):
    NUM[f"UB0_{n}"] = pct(st.cp_upper(0, n))
NUM["B10_N1"] = str(st.n_for_events(0.10, 1))
_se = 0.08 * (2 / 15) ** 0.5   # SS-03: SD of Dice 0.08; about 15 dense-mask scans per device (A74)
NUM["DEV_HW"] = f"{1.959964 * _se:.2f}".replace(".", ",")
NUM["DEV_MDD"] = f"{(1.959964 + 0.841621) * _se:.2f}".replace(".", ",")
NUM.update({
    "B5_N": str(vd.B5_N), "B5_N1": str(vd.B5_N1), "B5_N_ONE": str(st.n_zero_events(0.05, 0.05)),
    "B3_N": str(st.n_zero_events(0.03)), "B10_N": str(st.n_zero_events(0.10)), "ICC_N": str(vd.ICC_N), "A59_N": str(vd.A59_N),
    "TT_MIN_LO": str(vd.TT_MIN[0]), "TT_MIN_HI": str(vd.TT_MIN[1]),
    "TT_H_LO": f"{vd.TT_H[0]:g}".replace(".", ","), "TT_H_HI": f"{vd.TT_H[1]:g}".replace(".", ","),
    "ENR_TOTAL": str(vd.ENR_TOTAL),
})
for k, v in NUM.items():
    doc = doc.replace("{{" + k + "}}", v)

# sources: number by first use
SRC = {s[0]: s for s in fl._S}
order = []
for m in re.finditer(r"\{\{SRC:([A-Z0-9_]+)\}\}", doc):
    if m.group(1) not in order:
        order.append(m.group(1))
for k in SRC:
    if k not in order:
        problems.append(f"source {k} never used")
ids = {k: f"RD-{i:02d}" for i, k in enumerate(order, 1)}
sec_of, cur = {}, "0"
for line in doc.splitlines():
    m = re.match(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", line)
    if m:
        cur = m.group(1)
    for mm in re.finditer(r"\{\{SRC:([A-Z0-9_]+)\}\}", line):
        sec_of.setdefault(mm.group(1), set()).add(cur)


def cell(x):
    return str(x).replace("|", "\\|")


rows = ["| ID | Тема | Джерело | Посилання | Перевірено | Де використано |", "|---|---|---|---|---|---|"]
for k in order:
    if k not in SRC:
        problems.append(f"unknown source key {k}")
        continue
    _, topic, title, url, verified = SRC[k]
    where = ", ".join(sorted(sec_of.get(k, []), key=lambda x: [int(p) for p in x.split(".")]))
    rows.append("| " + " | ".join(cell(x) for x in [ids[k], topic, title, f"<{url}>", verified, where]) + " |")
doc = doc.replace("{{TABLE:sources}}", "\n".join(rows))
for k, i in ids.items():
    doc = doc.replace("{{SRC:" + k + "}}", i)

left = sorted(set(re.findall(r"\{\{[^}]+\}\}", doc)))
if left:
    problems.append(f"placeholders left: {left[:12]}")

# ---------------------------------------------------------------- reference checks
chk = re.sub(r"<https?://[^>]+>", "", doc)
req2 = {r["id"] for r in csv.DictReader(open(REQ_CSV, encoding="utf-8-sig"))}
new3 = {r["id"] for r in hz3.NEW_REQS} | {r["id"] for r in getattr(fl, "NEW_REQS4", [])}
for r in sorted(set(re.findall(r"\bR-[A-Z]+-\d\d\b", chk))):
    if r not in req2 and r not in new3:
        problems.append(f"unknown requirement {r}")
HIDS = {h["id"] for h in hz3.HAZARDS}
for h in sorted(set(re.findall(r"\bH\d\d\b", chk))):
    if h not in HIDS:
        problems.append(f"unknown hazard {h}")
BTS = {b[0] for b in hz3.BT}
for b in sorted(set(re.findall(r"\bBT-\d{2,3}\b", chk))):
    if b not in BTS:
        problems.append(f"unknown BT {b}")
DOCS = {d[0] for d in dc3.DOCS}
for d in sorted(set(re.findall(r"\bDOC-\d\d\b", chk))):
    if d not in DOCS:
        problems.append(f"unknown DOC {d}")
for kind, pat, known in (("set", r"\bS-[A-Z0-9-]+[A-Z0-9]\b", {s["id"] for s in vd.SETS}),
                         ("dataset", r"\bD-[A-Z0-9-]+[A-Z0-9]\b", {d["id"] for d in vd.DATASETS}),
                         ("metric", r"\bMT-[A-Z0-9-]+[A-Z0-9]\b", {m["id"] for m in vd.METRICS}),
                         ("row", r"\bV-\d\d\b", {v["id"] for v in vd.VREQ}),
                         ("annotation", r"\bAN-[A-Z0-9-]+[A-Z0-9]\b", {a["id"] for a in vd.ANNOT}),
                         ("phantom", r"\bPH-\d\d\b", {p["id"] for p in vd.PHANTOMS}),
                         ("sample", r"\bSS-\d\d\b", {s["id"] for s in vd.SAMPLE})):
    for x in sorted(set(re.findall(pat, chk))):
        if x not in known:
            problems.append(f"unknown {kind} {x}")
max_a = 51 + len(fl.NEW_A)
for a in sorted(set(re.findall(r"\bA(\d{1,2})\b", chk)), key=int):
    if not 1 <= int(a) <= max_a:
        problems.append(f"unknown assumption A{a}")
for a in fl.NEW_A:
    if f"| {a} |" not in doc:
        problems.append(f"new assumption {a} not defined in a table")
max_oq = max(int(q[2:]) for q in fl.NEW_OQ)  # OQ55–OQ63 belong to the DPIA (DOC-26)
for q in sorted(set(re.findall(r"\bOQ(\d{1,2})\b", chk)), key=int):
    if not 1 <= int(q) <= max_oq:
        problems.append(f"unknown OQ{q}")
for q in fl.NEW_OQ:
    if f"**{q}" not in doc:
        problems.append(f"new open question {q} not defined")

# table shape and backticks
lines = doc.splitlines()


def cells(line):
    out, cur, tick = [], "", False
    body = line.strip()
    body = body[1:-1] if body.endswith("|") else body[1:]
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body) and body[i + 1] == "|":
            cur += "\\|"
            i += 2
            continue
        if ch == "`":
            tick = not tick
        if ch == "|" and not tick:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    out.append(cur)
    return out


i = 0
while i < len(lines):
    l = lines[i]
    if l.startswith("|") and i + 1 < len(lines) and re.match(r"^\|(\s*:?-+:?\s*\|)+\s*$", lines[i + 1]):
        n = len(cells(l))
        j = i + 2
        while j < len(lines) and lines[j].startswith("|"):
            if len(cells(lines[j])) != n:
                problems.append(f"table row {j + 1}: {len(cells(lines[j]))} cells, header {n}")
            j += 1
        i = j
        continue
    i += 1
for k, l in enumerate(lines):
    if not l.startswith("```") and l.count("`") % 2:
        problems.append(f"odd backticks line {k + 1}")

# ---------------------------------------------------------------- write
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "phase4-data-validation.md").write_text(doc, encoding="utf-8")
for f in (P4 / "out" / "csv").glob("*.csv"):
    shutil.copy(f, OUT / f.name)
with open(OUT / "phase4-sources.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "key", "topic", "title", "url", "verified"])
    for k in order:
        if k in SRC:
            _, topic, title, url, verified = SRC[k]
            w.writerow([ids[k], k, topic, title, url, verified])

print(json.dumps({"chars": len(doc), "lines": len(lines), "problems": problems}, ensure_ascii=False, indent=1))
if problems and not DRAFT:
    sys.exit(1)
