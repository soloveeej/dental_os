# -*- coding: utf-8 -*-
"""Assemble phase-3 document from sections, generated tables and fills.

Usage: python3 -I assemble_p3.py <p3 dir> <phase2 requirements csv> <out docs dir> [--draft]
Requires: <p3>/out/tables/*.md and <p3>/out/csv/*.csv from build_p3.py,
          <p3>/fills.py (FILLS dict, SOURCES list, NEW_A, NEW_OQ), <p3>/docs.py.
"""
import csv
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

P3, REQ_CSV, OUT = (Path(a) for a in sys.argv[1:4])
DRAFT = "--draft" in sys.argv


def load(name):
    spec = importlib.util.spec_from_file_location(name, P3 / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hz = load("hazards")
fl = load("fills")
dc = load("docs")
problems = []

ORDER = ["s00_status", "s01_purpose", "s02_plan", "s03_analysis", "s04_iec62304", "s05_regulatory",
         "s06_standards", "s07_docs", "s08_privacy", "s09_licences", "s10_open", "s11_sources",
         "s12_selfcheck", "s13_review"]

text = []
for name in ORDER:
    p = P3 / "sections" / f"{name}.md"
    if not p.exists():
        problems.append(f"missing section {name}")
        continue
    text.append(p.read_text(encoding="utf-8").rstrip() + "\n")
doc = "\n".join(text)

# ---------------------------------------------------------------- tables
tables = {p.stem: p.read_text(encoding="utf-8").rstrip() for p in (P3 / "out" / "tables").glob("*.md")}


def cell(s):
    return s.replace("|", "\\|")


# numbers and generated lists that may appear in sections, fills and DOCS
RID_RE = re.compile(r"R-[A-Z]+-\d\d")
_safeguards = set()
for _h in hz.HAZARDS:
    _safeguards |= set(RID_RE.findall(_h["design"] + " " + _h["protect"]))
_req_all = {r["id"] for r in csv.DictReader(open(REQ_CSV, encoding="utf-8-sig"))} | {r["id"] for r in hz.NEW_REQS}
_safeguards &= _req_all
GEN = {
    "N_EXEMPT": str(len(hz.REQ_EXEMPT)),
    "N_SAFEGUARDS": str(len(_safeguards)),
    "N_SAFE_BT": str(len(_safeguards - set(hz.REQ_EXEMPT))),
    "BT_LAST": hz.BT[-1][0],
    "IFU_LAST": hz.IFU[-1][0],
    "CLIN_SET": ", ".join(hz.CLINICIAN_RELIANT),
    "N_ADDB": str(len(hz.ADD_B)),
    "N_RULE31": str(len(hz.RULE31_ITEMS)),
}
_snap = json.loads((P3 / "snapshot.json").read_text(encoding="utf-8"))
GEN["SNAPSHOT_SHA"] = _snap.get("_sha256", "?")[:16]
GEN["SNAPSHOT_DATE"] = ".".join(reversed(_snap.get("_written", "?").split("-")))
_HS = {h["id"]: h for h in hz.HAZARDS}


def gen_subst(t):
    for k, v in GEN.items():
        t = t.replace("{{" + k + "}}", v)
    return re.sub(r"\{\{BTS:(H\d\d)\}\}", lambda m: ", ".join(_HS[m.group(1)]["bt"]) if m.group(1) in _HS else m.group(0), t)


DOCS_ROWS = [tuple(gen_subst(x) for x in d) for d in dc.DOCS]
rows = ["| ID | Документ | Зміст | Підстава | Посилання | Стан | Відповідальний |", "|---|---|---|---|---|---|---|"]
for d in DOCS_ROWS:
    rows.append("| " + " | ".join(cell(x) for x in d) + " |")
tables["docs"] = "\n".join(rows)

# sources
SRC = {s["key"]: s for s in fl.SOURCES}
ids = {}
for i, s in enumerate(fl.SOURCES, 1):
    ids[s["key"]] = f"RG-{i:02d}"
rows = ["| ID | Тема | Джерело | Посилання | Перевірено | Де використано |", "|---|---|---|---|---|---|"]
used = {}
for m in re.finditer(r"\{\{SRC:([A-Z0-9_]+)\}\}", doc + "".join(str(v) for v in fl.FILLS.values())):
    used.setdefault(m.group(1), 0)
    used[m.group(1)] += 1

# replace fills (they may contain SRC placeholders and table placeholders)
for _ in range(3):
    for k, v in fl.FILLS.items():
        doc = doc.replace("{{" + k + "}}", v)
    for k, v in tables.items():
        doc = doc.replace("{{TABLE:" + k + "}}", v)

# severity distribution
from collections import defaultdict
dist = defaultdict(list)
for h in hz.HAZARDS:
    dist[h["S"]].append(h["id"])
sd = []
for s in [5, 4, 3, 2, 1]:
    if dist.get(s):
        sd.append(f"- **S{s}** ({len(dist[s])}): {', '.join(dist[s])}.")
doc = doc.replace("{{SEVERITY_DIST}}", "\n".join(sd))

# where each source is used: by section number
sec_of = {}
cur = "0"
for line in doc.splitlines():
    m = re.match(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", line)
    if m:
        cur = m.group(1)
    for mm in re.finditer(r"\{\{SRC:([A-Z0-9_]+)\}\}", line):
        sec_of.setdefault(mm.group(1), set()).add(cur)

for key, s in SRC.items():
    where = ", ".join(sorted(sec_of.get(key, []), key=lambda x: [int(p) for p in x.split(".")])) or "—"
    rows.append("| " + " | ".join(cell(x) for x in [ids[key], s["topic"], s["title"], f"<{s['url']}>",
                                                     s["verified"], where]) + " |")
doc = doc.replace("{{TABLE:sources}}", "\n".join(rows))
for key in list(SRC):
    doc = doc.replace("{{SRC:" + key + "}}", ids[key])
for m in re.finditer(r"\{\{SRC:([A-Z0-9_]+)\}\}", doc):
    problems.append(f"unknown source key {m.group(1)}")
for key in SRC:
    if key not in sec_of:
        problems.append(f"source {key} never used")

# numbers
NUM = {
    "N_HAZ": str(len(hz.HAZARDS)),
    "N_BT": str(len(hz.BT)),
    "N_NEWREQ": str(len(hz.NEW_REQS)),
    "N_IFU": str(len(hz.IFU)),
    "N_DOCS": str(len(dc.DOCS)),
    "N_SRC": str(len(fl.SOURCES)),
    "N_S5": str(len(dist.get(5, []))), "N_S4": str(len(dist.get(4, []))),
    "N_S3": str(len(dist.get(3, []))), "N_S2": str(len(dist.get(2, []))),
}
for k, v in NUM.items():
    doc = doc.replace("{{" + k + "}}", v)
doc = gen_subst(doc)

left = sorted(set(re.findall(r"\{\{[^}]+\}\}", doc)))
if left:
    problems.append(f"placeholders left: {left}")

# ---------------------------------------------------------------- reference checks
chk = re.sub(r"<https?://[^>]+>", "", doc)
req2 = {r["id"] for r in csv.DictReader(open(REQ_CSV, encoding="utf-8-sig"))}
newr = {r["id"] for r in hz.NEW_REQS}
for r in sorted(set(re.findall(r"R-[A-Z]+-\d\d", chk))):
    if r not in req2 and r not in newr:
        problems.append(f"unknown requirement {r}")
HIDS = {h["id"] for h in hz.HAZARDS}
for h in sorted(set(re.findall(r"\bH\d\d\b", chk))):
    if h not in HIDS:
        problems.append(f"unknown hazard {h}")
BTS = {b[0] for b in hz.BT}
for b in sorted(set(re.findall(r"\bBT-\d{2,3}\b", chk))):
    if b not in BTS:
        problems.append(f"unknown BT {b}")
IF = {i for i, _ in hz.IFU}
for i in sorted(set(re.findall(r"\bI-\d\d\b", chk))):
    if i not in IF:
        problems.append(f"unknown IFU {i}")
DOCS = {d[0] for d in dc.DOCS}
for d in sorted(set(re.findall(r"\bDOC-\d\d\b", chk))):
    if d not in DOCS:
        problems.append(f"unknown DOC {d}")
max_a = 46 + len(fl.NEW_A)
for a in sorted(set(re.findall(r"\bA(\d{1,2})\b", chk)), key=int):
    if not 1 <= int(a) <= max_a:
        problems.append(f"unknown assumption A{a}")
max_oq = 24 + len(fl.NEW_OQ)
for q in sorted(set(re.findall(r"\bOQ(\d{1,2})\b", chk)), key=int):
    if not 1 <= int(q) <= max_oq:
        problems.append(f"unknown OQ{q}")
for a in fl.NEW_A:
    if a not in doc:
        problems.append(f"new assumption {a} not defined in text")

# markdown table shape and backticks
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


incode = False
i = 0
while i < len(lines):
    l = lines[i]
    if l.startswith("```"):
        incode = not incode
    if not incode and l.startswith("|") and i + 1 < len(lines) and re.match(r"^\|(\s*:?-+:?\s*\|)+\s*$", lines[i + 1]):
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
(OUT / "phase3-risk-regulatory.md").write_text(doc, encoding="utf-8")
for f in (P3 / "out" / "csv").glob("*.csv"):
    shutil.copy(f, OUT / f.name)
with open(OUT / "phase3-documents.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "document", "content", "basis", "links", "status", "owner"])
    for d in DOCS_ROWS:
        w.writerow(d)
for d in DOCS_ROWS:
    for x in d:
        if "{{" in x:
            problems.append(f"placeholder left in DOCS: {x[:60]}")
with open(OUT / "phase3-sources.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "topic", "title", "url", "verified", "accessed"])
    for s in fl.SOURCES:
        w.writerow([ids[s["key"]], s["topic"], s["title"], s["url"], s["verified"], s.get("accessed", "01.11.2026")])

print(json.dumps({"chars": len(doc), "lines": len(lines), "problems": problems}, ensure_ascii=False, indent=1))
if problems and not DRAFT:
    sys.exit(1)
