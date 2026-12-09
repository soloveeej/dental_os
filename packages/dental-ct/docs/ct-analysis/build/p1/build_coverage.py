"""Validate the phase-1 coverage map and render CSV + Markdown fragments.

Usage: python3 -I build_coverage.py <rows.py dir> <out dir>
"""
import csv
import importlib.util
import io
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

SRC_DIR = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

spec = importlib.util.spec_from_file_location("coverage_rows", SRC_DIR / "coverage_rows.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
ROWS = mod.ROWS

FIELDS = ["id", "section", "item", "specialties", "json_field", "metric", "hazards",
          "status", "tier", "confidence", "source", "note"]
STATUSES = ["є", "код", "донавчання", "нові дані", "поза межами"]
TIERS = ["1", "2", "3", "поза"]
CONF = ["виявляє", "підозрює", "не оцінює", "н/з"]
METRICS = {"SEG", "SEG-S", "LMK", "MEAS", "CLS", "DET", "FUS", "REG", "QA", "VIS", "UNC", "REP"}
SPECS = ["6.1", "6.2", "6.3", "6.4", "6.5", "6.6", "6.7", "6.8", "6.9", "6.10"]
HAZ_RE = re.compile(r"^H(0[1-9]|1[0-6])$|^H(1[7-9]|2[0-3])\*$")
# statuses in the prompt's own vocabulary (§5): «код» is a refinement of «є»
PROMPT_STATUS = {"є": "є", "код": "є", "донавчання": "донавчання", "нові дані": "нові дані",
                 "поза межами": "поза межами"}
REF_RE = re.compile(r"REF-(\d{2})")
SECTIONS = OrderedDict([
    ("4", "Вхід і контроль якості (розділ 4 промту)"),
    ("5.1", "Сегментація (5.1)"),
    ("5.2", "Анатомічні орієнтири (5.2)"),
    ("5.3", "Вимірювання (5.3)"),
    ("5.4", "Знахідки (5.4)"),
    ("5.5", "Поздовжній аналіз (5.5)"),
    ("5.6", "Злиття й експорт (5.6)"),
    ("5.7", "Реконструкції для перегляду (5.7)"),
])

errors = []
rows = []
seen = set()
for t in ROWS:
    if len(t) != len(FIELDS):
        errors.append(f"{t[0] if t else '?'}: {len(t)} полів замість {len(FIELDS)}")
        continue
    r = dict(zip(FIELDS, [s.strip() for s in t]))
    for k, v in r.items():
        if not v:
            errors.append(f"{r['id']}: порожнє поле {k}")
        if "|" in v:
            errors.append(f"{r['id']}: символ | у полі {k}")
    if r["id"] in seen:
        errors.append(f"{r['id']}: повторний ID")
    seen.add(r["id"])
    if r["section"] not in SECTIONS:
        errors.append(f"{r['id']}: невідомий розділ {r['section']}")
    if r["status"] not in STATUSES:
        errors.append(f"{r['id']}: статус {r['status']}")
    if r["tier"] not in TIERS:
        errors.append(f"{r['id']}: рівень {r['tier']}")
    if r["confidence"] not in CONF:
        errors.append(f"{r['id']}: довіра {r['confidence']}")
    if r["id"].startswith("F") and r["confidence"] == "н/з":
        errors.append(f"{r['id']}: знахідка без рівня довіри")
    if "DET" in r["metric"].split(";") and r["confidence"] == "н/з":
        errors.append(f"{r['id']}: виявлення без рівня довіри")
    for m in r["metric"].split(";"):
        if m not in METRICS:
            errors.append(f"{r['id']}: метрика {m}")
    for h in r["hazards"].split(";"):
        if not HAZ_RE.match(h):
            errors.append(f"{r['id']}: небезпека {h}")
    sp = r["specialties"].split(";")
    for s in sp:
        if s != "усі" and s not in SPECS:
            errors.append(f"{r['id']}: спеціальність {s}")
    rows.append(r)

# coverage checks
spec_hits = Counter()
for r in rows:
    for s in r["specialties"].split(";"):
        spec_hits[s] += 1
for s in SPECS:
    if spec_hits[s] == 0:
        errors.append(f"спеціальність {s} не має жодного рядка")
haz_hits = Counter(h for r in rows for h in r["hazards"].split(";"))
for i in range(1, 17):
    h = f"H{i:02d}"
    if haz_hits[h] == 0:
        errors.append(f"небезпека {h} не пов'язана з жодним рядком")

# rule 3.6: every Tier-1 output that depends on tooth numbering is blocked in mixed dentition
PER_TOOTH_KEYS = ("teeth[", "tooth_pairs[", "third_molars[", "impacted[", "tad_sites[", "implant_sites[",
                  "planner_export", "fusion.", "supernumerary[")
MIXED = "при змінному прикусі — не оцінено (qa10, правило 3.6)"
for r in rows:
    if r["tier"] == "1" and any(k in r["json_field"] for k in PER_TOOTH_KEYS):
        hz = r["hazards"].split(";")
        if MIXED not in r["note"].lower() or "H03" not in hz or "H13" not in hz:
            errors.append(f"{r['id']}: вихід за номером зуба без блоку змінного прикусу (H03, H13, QA10)")

json_hits = Counter(r["json_field"] for r in rows)
for k, v in json_hits.items():
    if v > 1:
        errors.append(f"поле JSON {k} повторюється в {v} рядках")

refs_used = sorted({int(m) for r in rows for f in ("source", "note") for m in REF_RE.findall(r[f])})
for n in refs_used:
    if not 1 <= n <= 69:
        errors.append(f"REF-{n:02d} поза переліком")

if errors:
    print("ПОМИЛКИ:")
    for e in errors:
        print(" -", e)
    sys.exit(1)

# ---------- CSV ----------
with open(OUT / "coverage-map.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(FIELDS + ["prompt_status"])
    for r in rows:
        w.writerow([r[k] for k in FIELDS] + [PROMPT_STATUS[r["status"]]])

# ---------- Markdown ----------
def md_cell(v):
    return v.replace("|", "\\|")

def code(v):
    return "; ".join(f"`{p.strip()}`" for p in v.split(";"))

def spec_fmt(v):
    return ", ".join(v.split(";"))

md = io.StringIO()
for sec, title in SECTIONS.items():
    sec_rows = [r for r in rows if r["section"] == sec]
    with_conf = True
    n = len(sec_rows)
    word = "рядків" if 11 <= n % 100 <= 14 else {1: "рядок", 2: "рядки", 3: "рядки", 4: "рядки"}.get(n % 10, "рядків")
    md.write(f"#### {title} — {n} {word}\n\n")
    head = ["ID", "Структура / вимір", "Спеціальності", "Поле JSON", "Метрика", "Небезпеки", "Статус", "Рівень"]
    if with_conf:
        head.append("Довіра")
    head += ["Джерело", "Примітка"]
    md.write("| " + " | ".join(head) + " |\n")
    md.write("|" + "---|" * len(head) + "\n")
    for r in sec_rows:
        cells = [r["id"], md_cell(r["item"]), spec_fmt(r["specialties"]), code(r["json_field"]),
                 ", ".join(r["metric"].split(";")), ", ".join(r["hazards"].split(";")),
                 r["status"], r["tier"]]
        if with_conf:
            cells.append(r["confidence"])
        cells += [md_cell(r["source"]), md_cell(r["note"])]
        md.write("| " + " | ".join(cells) + " |\n")
    md.write("\n")
(OUT / "map_tables.md").write_text(md.getvalue(), encoding="utf-8")

# ---------- summaries ----------
s = io.StringIO()
cnt = Counter((r["status"], r["tier"]) for r in rows)
s.write("| Статус \\ рівень | Tier 1 | Tier 2 | Tier 3 | Поза межами | Разом |\n|---|---|---|---|---|---|\n")
for st in STATUSES:
    vals = [cnt[(st, t)] for t in TIERS]
    s.write(f"| {st} | " + " | ".join(str(v) for v in vals) + f" | {sum(vals)} |\n")
tot = [sum(cnt[(st, t)] for st in STATUSES) for t in TIERS]
s.write("| **Разом** | " + " | ".join(f"**{v}**" for v in tot) + f" | **{sum(tot)}** |\n\n")
(OUT / "summary_status.md").write_text(s.getvalue(), encoding="utf-8")

s = io.StringIO()
names = {"6.1": "Ортодонтія й ортогнатія", "6.2": "Ортопедія й імплантологія", "6.3": "Терапія й ендодонтія",
         "6.4": "Хірургія й ЩЛХ", "6.5": "Пародонтологія", "6.6": "Дитяча стоматологія",
         "6.7": "СНЩС і гнатологія", "6.8": "Дихальні шляхи", "6.9": "Рентгенологія, випадкові знахідки",
         "6.10": "Суміжні потреби"}
s.write("| Розділ | Напрямок | Tier 1 | Tier 2 | Tier 3 | Поза межами | Разом | з них «є» | «код» | «донавчання» | «нові дані» |\n|---|---|---|---|---|---|---|---|---|---|---|\n")
for sp in SPECS:
    rs = [r for r in rows if sp in r["specialties"].split(";")]
    t = Counter(r["tier"] for r in rs)
    st = Counter(r["status"] for r in rs)
    s.write(f"| {sp} | {names[sp]} | {t['1']} | {t['2']} | {t['3']} | {t['поза']} | {len(rs)} | {st['є']} | {st['код']} | {st['донавчання']} | {st['нові дані']} |\n")
rs = [r for r in rows if r["specialties"] == "усі"]
t = Counter(r["tier"] for r in rs)
st = Counter(r["status"] for r in rs)
s.write(f"| — | Наскрізні («усі») | {t['1']} | {t['2']} | {t['3']} | {t['поза']} | {len(rs)} | {st['є']} | {st['код']} | {st['донавчання']} | {st['нові дані']} |\n\n")
(OUT / "summary_specialty.md").write_text(s.getvalue(), encoding="utf-8")

lists = {
    "tier1_new_data": [r["id"] for r in rows if r["tier"] == "1" and r["status"] == "нові дані"],
    "tier1_code": [r["id"] for r in rows if r["tier"] == "1" and r["status"] == "код"],
    "tier1_retrain": [r["id"] for r in rows if r["tier"] == "1" and r["status"] == "донавчання"],
    "tier1_exists": [r["id"] for r in rows if r["tier"] == "1" and r["status"] == "є"],
    "check_archive": [r["id"] for r in rows if "звірити" in (r["note"] + r["source"]).lower()],
    "verify": [r["id"] for r in rows if "verify" in (r["note"] + r["source"])],
    "refs_used": [f"REF-{n:02d}" for n in refs_used],
    "hazard_hits": dict(sorted(haz_hits.items())),
    "n_rows": len(rows),
}
(OUT / "lists.json").write_text(json.dumps(lists, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"OK: {len(rows)} рядків; REF використано: {len(refs_used)}")
print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in lists.items()}, ensure_ascii=False))
