# -*- coding: utf-8 -*-
"""Validate phase-4 data (datasets, sets, metrics, acceptance rows, annotation volume, phantoms) and render tables.

Usage: python3 -I build_p4.py <p4 dir> <phase2 requirements csv> <p3 dir> <out dir> [--draft]
Exit code 1 on any validation error (in --draft mode, TBD placeholders are warnings, not errors).
"""
import csv
import importlib.util
import json
import re
import sys
from collections import defaultdict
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
st = load(P4 / "stats_p4.py", "stats_p4")
hz3 = load(P3 / "hazards.py", "hazards3")
errors, warnings = [], []

req2 = {r["id"]: r for r in csv.DictReader(open(REQ_CSV, encoding="utf-8-sig"))}
new3 = {r["id"]: r for r in hz3.NEW_REQS}
allreq = set(req2) | set(new3)
HZ = {h["id"] for h in hz3.HAZARDS}
SRC = {s[0] for s in fl._S}
SPECIAL_BASIS = set(vd.SPECIAL_BASIS)


def codes(rid):
    v = new3[rid]["verify"] if rid in new3 else req2[rid]["verify"]
    return {x.strip() for x in v.split(",")}


def acceptance(rid):
    return new3[rid]["acceptance"] if rid in new3 else req2[rid]["acceptance"]


def release(rid):
    return new3[rid]["release"] if rid in new3 else req2[rid]["release"]


PLACEHOLDER = re.compile(r"(?:≥|≤|=|межах|\[)\s*[XY]\b|\b[XY]\s*(?:мм|°|\])|\(X, Y|\bX\b(?= \(confirm)|\bY\b(?= \(confirm)|\bX\b(?=;)|фаз[аи] 4")


def needs_validation(rid):
    """A requirement needs a phase-4 row when it has code V or C, or its acceptance has an X/Y placeholder
    or defers to phase 4."""
    return bool(codes(rid) & {"V", "C"}) or bool(PLACEHOLDER.search(acceptance(rid)))


def scan_text(where, text):
    for m in re.findall(r"R-[A-Z]+-\d\d", text):
        if m not in allreq:
            errors.append(f"{where}: unknown requirement {m}")
    for m in re.findall(r"\bH\d\d\b", text):
        if m not in HZ:
            errors.append(f"{where}: unknown hazard {m}")
    for m in re.findall(r"\{\{SRC:([A-Z0-9_]+)\}\}", text):
        if m not in SRC:
            errors.append(f"{where}: unknown source {m}")


# ---------------------------------------------------------------- datasets
DS = {}
for d in vd.DATASETS:
    if d["id"] in DS:
        errors.append(f"duplicate dataset {d['id']}")
    DS[d["id"]] = d
    for f in ("name", "modality", "size", "licence", "status", "use"):
        if not str(d.get(f, "")).strip():
            errors.append(f"{d['id']}: empty {f}")
    if d["status"] not in vd.DS_STATUS:
        errors.append(f"{d['id']}: status {d['status']!r} not in {sorted(vd.DS_STATUS)}")
    for k in d.get("src", []):
        if k not in SRC:
            errors.append(f"{d['id']}: unknown source {k}")
    scan_text(d["id"], " ".join(str(d.get(f, "")) for f in ("size", "licence", "use", "notes")))

# ---------------------------------------------------------------- sets
SETS = {}
for s in vd.SETS:
    if s["id"] in SETS:
        errors.append(f"duplicate set {s['id']}")
    SETS[s["id"]] = s
    for f in ("name", "role", "n", "reference", "notes"):
        if not str(s.get(f, "")).strip():
            errors.append(f"{s['id']}: empty {f}")
    for d in s.get("from", []):
        if d not in DS:
            errors.append(f"{s['id']}: unknown dataset {d}")
        elif DS[d]["status"] in ("not-permitted", "not-verified"):
            errors.append(f"{s['id']}: uses dataset {d} with status {DS[d]['status']}")
    scan_text(s["id"], " ".join(str(s.get(f, "")) for f in ("name", "n", "reference", "notes")))
    if "TBD" in str(s.get("n", "")):
        (warnings if DRAFT else errors).append(f"{s['id']}: n is TBD")
    # leakage guard: training data (ToothFairy3) may feed only training, the sealed internal test and determinism runs
    if "D-TF3" in s.get("from", []) and s["id"] not in ("S-TRAIN", "S-INT", "S-DET"):
        errors.append(f"{s['id']}: draws on D-TF3, which feeds S-TRAIN — only S-INT is carved out before retraining")
for sid in vd.SEALED:
    if sid not in SETS:
        errors.append(f"SEALED: unknown set {sid}")

# ---------------------------------------------------------------- metrics
MT = {}
for m in vd.METRICS:
    if m["id"] in MT:
        errors.append(f"duplicate metric {m['id']}")
    MT[m["id"]] = m
    for f in ("name", "task", "definition", "unit", "level", "ci"):
        if not str(m.get(f, "")).strip():
            errors.append(f"{m['id']}: empty {f}")
    for k in m.get("src", []):
        if k not in SRC:
            errors.append(f"{m['id']}: unknown source {k}")

# ---------------------------------------------------------------- acceptance rows
covered = defaultdict(list)
vids = set()
for v in vd.VREQ:
    vid = v["id"]
    if vid in vids:
        errors.append(f"duplicate acceptance row {vid}")
    vids.add(vid)
    for f in ("what", "ref", "thr", "rule", "status", "when"):
        if not str(v.get(f, "")).strip():
            errors.append(f"{vid}: empty {f}")
    if not v["req"]:
        errors.append(f"{vid}: no requirement")
    for r in v["req"]:
        if r not in allreq:
            errors.append(f"{vid}: unknown requirement {r}")
        else:
            covered[r].append(vid)
    for m in v["metric"]:
        if m not in MT:
            errors.append(f"{vid}: unknown metric {m}")
    if not v["metric"]:
        errors.append(f"{vid}: no metric")
    for s in v["sets"]:
        if s not in SETS:
            errors.append(f"{vid}: unknown set {s}")
        elif s in ("S-TRAIN", "S-DEV") and vid != "V-58":
            errors.append(f"{vid}: acceptance decision on {s} (training or tuning data)")
        elif s not in vd.SEALED and v["status"] == "confirm" and s not in ("S-PHYS", "S-SYN", "S-DET", "S-OPS", "S-USE", "S-ENDO") and vid != "V-58":
            errors.append(f"{vid}: decision set {s} is not sealed (vd.SEALED)")
    if not v["sets"]:
        errors.append(f"{vid}: no set")
    if v["status"] not in vd.THR_STATUS:
        errors.append(f"{vid}: status {v['status']!r} not in {sorted(vd.THR_STATUS)}")
    if not v["basis"]:
        errors.append(f"{vid}: no basis (source key, plan item or 'verify')")
    for k in v["basis"]:
        if k not in SRC and k not in SPECIAL_BASIS:
            errors.append(f"{vid}: unknown basis {k}")
    if "TBD" in v["thr"] or "TBD" in v.get("note", ""):
        (warnings if DRAFT else errors).append(f"{vid}: threshold TBD")
    if re.search(r"(?<![\w-])[XY](?![\w-])", v["thr"]):
        errors.append(f"{vid}: threshold still contains X/Y")
    scan_text(vid, " ".join(str(v.get(f, "")) for f in ("what", "ref", "thr", "rule", "note")))

need = sorted(r for r in allreq if needs_validation(r))
for r in need:
    if r not in covered and r not in vd.VEXEMPT:
        errors.append(f"requirement {r} needs a phase-4 acceptance row or an exemption")
for r, why in vd.VEXEMPT.items():
    if r not in allreq:
        errors.append(f"VEXEMPT: unknown requirement {r}")
    if not str(why).strip():
        errors.append(f"VEXEMPT {r}: empty reason")
    if r in covered:
        errors.append(f"VEXEMPT {r}: also has acceptance rows {covered[r]}")
    if r not in need:
        warnings.append(f"VEXEMPT {r}: requirement does not need phase-4 validation (stale?)")
    scan_text(f"VEXEMPT {r}", str(why))

# hazards whose effectiveness defers to phase 4 must be reachable through rows
eff_p4 = [h["id"] for h in hz3.HAZARDS if re.search(r"фаз[аи] 4|\bX\b|\[X; Y\]", h["eff"])]
hz_of_row = defaultdict(set)
for v in vd.VREQ:
    for r in v["req"]:
        src = new3[r]["hazards"] if r in new3 else re.findall(r"H\d\d", req2[r]["hazards"])
        for x in src:
            hz_of_row[x].add(v["id"])
    for x in v.get("hazards", []):
        if x not in HZ:
            errors.append(f"{v['id']}: unknown hazard {x}")
        hz_of_row[x].add(v["id"])
for x in eff_p4:
    if not hz_of_row.get(x) and x not in vd.HZ_EXEMPT:
        errors.append(f"hazard {x}: effectiveness defers to phase 4 but no acceptance row reaches it")

# ---------------------------------------------------------------- annotation volume
ann_total = [0.0, 0.0]
ann_scope = defaultdict(lambda: [0.0, 0.0])
for a in vd.ANNOT:
    if a.get("scope") not in vd.ANN_SCOPE:
        errors.append(f"{a.get('id')}: scope {a.get('scope')!r} not in {sorted(vd.ANN_SCOPE)}")
    for f in ("set", "what", "n", "per_scan_h", "annotators", "adjud_h", "basis"):
        if f not in a or a[f] in ("", None):
            errors.append(f"{a.get('id')}: missing {f}")
    if a["set"] not in SETS:
        errors.append(f"{a['id']}: unknown set {a['set']}")
    lo, hi = a["per_scan_h"]
    alo, ahi = a["adjud_h"]
    a["_h"] = (a["n"] * (a["annotators"] * lo + alo), a["n"] * (a["annotators"] * hi + ahi))
    ann_total[0] += a["_h"][0]
    ann_total[1] += a["_h"][1]
    ann_scope[a.get("scope")][0] += a["_h"][0]
    ann_scope[a.get("scope")][1] += a["_h"][1]
    for k in a["basis"]:
        if k not in SRC and k not in SPECIAL_BASIS:
            errors.append(f"{a['id']}: unknown basis {k}")

# ---------------------------------------------------------------- phantoms
for p in vd.PHANTOMS:
    for f in ("name", "type", "purpose", "design", "truth"):
        if not str(p.get(f, "")).strip():
            errors.append(f"{p['id']}: empty {f}")
    for r in p.get("reqs", []):
        if r not in allreq:
            errors.append(f"{p['id']}: unknown requirement {r}")
    scan_text(p["id"], " ".join(str(p.get(f, "")) for f in ("purpose", "design", "truth")))

# ---------------------------------------------------------------- render
(OUT / "tables").mkdir(parents=True, exist_ok=True)
(OUT / "csv").mkdir(parents=True, exist_ok=True)


def cell(x):
    return str(x).replace("|", "\\|").replace("\n", " ")


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        out.append("| " + " | ".join(cell(x) for x in r) + " |")
    return "\n".join(out) + "\n"


def srcs(keys):
    return ", ".join("{{SRC:" + k + "}}" if k in SRC else vd.SPECIAL_LABEL.get(k, k) for k in keys) or "—"


(OUT / "tables" / "datasets.md").write_text(table(
    ["ID", "Набір", "Модальність", "Обсяг", "Дозвіл / ліцензія", "Стан", "Для чого", "Джерело"],
    [[d["id"], d["name"], d["modality"], d["size"], d["licence"], vd.DS_STATUS[d["status"]], d["use"], srcs(d.get("src", []))]
     for d in vd.DATASETS]), encoding="utf-8")

(OUT / "tables" / "sets.md").write_text(table(
    ["ID", "Набір у плані", "Роль", "З чого", "Обсяг", "Еталон", "Примітка"],
    [[s["id"], s["name"], s["role"], ", ".join(s.get("from", [])) or "—", s["n"], s["reference"], s["notes"]]
     for s in vd.SETS]), encoding="utf-8")

(OUT / "tables" / "metrics.md").write_text(table(
    ["ID", "Метрика", "Задача", "Визначення", "Одиниця", "Рівень", "Довірчий інтервал", "Джерело"],
    [[m["id"], m["name"], m["task"], m["definition"], m["unit"], m["level"], m["ci"], srcs(m.get("src", []))]
     for m in vd.METRICS]), encoding="utf-8")

rows = []
for v in vd.VREQ:
    rows.append([v["id"], ", ".join(v["req"]), v["what"], ", ".join(v["metric"]), ", ".join(v["sets"]), v["ref"],
                 v["thr"], v["rule"], srcs(v["basis"]), vd.THR_STATUS[v["status"]], v["when"]])
(OUT / "tables" / "acceptance.md").write_text(table(
    ["ID", "Вимоги", "Що доводимо", "Метрики", "Набори", "Еталон", "Поріг (пропозиція)", "Правило рішення", "Підстава",
     "Стан", "Коли"], rows), encoding="utf-8")

KEY_RE = re.compile(r"\b(" + "|".join(sorted((re.escape(k) for k in SRC), key=len, reverse=True)) + r")\b")


def link_sources(text):
    """Replace bare source keys in free text by {{SRC:KEY}} so the assembler numbers them."""
    return KEY_RE.sub(lambda m: "{{SRC:" + m.group(1) + "}}", text)


CONFIRM_GROUPS = [
    ("цілі плану 28.10 (A28)", {"A28"}),
    ("числа й правила промту", {"PROMPT"}),
    ("правило Е — не гірше за розкид експертів", {"EXPERT_VAR"}),
    ("категорії з джерел (ICC — Koo і Li; каппа — McHugh)", {"KOO2016", "MCHUGH2012"}),
    ("фаза 2: результат v0 як поріг «не гірше» і вимоги ТЗ; критерій `dental-ceph` (A4)", {"PHASE2", "A4"}),
    ("технічні домовленості й рішення (A61)", {"DESIGN"}),
    ("пропозиції без джерела (verify)", {"verify"}),
]
cg_rows = []
for title, keys in CONFIRM_GROUPS:
    ids = [v["id"] for v in vd.VREQ if v["status"] == "confirm" and keys & set(v["basis"])]
    cg_rows.append([title, len(ids), ", ".join(ids) or "—"])
(OUT / "tables" / "confirm_groups.md").write_text(table(["Звідки поріг", "Рядків", "Рядки"], cg_rows), encoding="utf-8")
summary_confirm = sum(1 for v in vd.VREQ if v["status"] == "confirm")

notes = [f"- **{v['id']}.** {link_sources(v['note'])}" for v in vd.VREQ if v.get("note", "").strip()]
(OUT / "tables" / "acceptance_notes.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
for v in vd.VREQ:
    scan_text(v["id"] + " note", v.get("note", ""))

(OUT / "tables" / "vexempt.md").write_text(table(
    ["Вимога", "Чому без рядка приймання тут"], [[r, w] for r, w in sorted(vd.VEXEMPT.items())]), encoding="utf-8")


def h(x):
    return f"{x:,.0f}".replace(",", " ")


def num(x):
    return f"{x:g}".replace(".", ",")


def rng(pair):
    lo, hi = pair
    return num(lo) if lo == hi else f"{num(lo)}–{num(hi)}"


(OUT / "tables" / "annotation.md").write_text(table(
    ["ID", "Обсяг", "Набір", "Що розмічають", "Знімків", "Год на знімок (один розмітник)", "Розмітників", "Узгодження, год на знімок",
     "Разом, год", "Підстава"],
    [[a["id"], vd.ANN_SCOPE[a["scope"]], a["set"], a["what"], a["n"], rng(a["per_scan_h"]),
      a["annotators"], rng(a["adjud_h"]), f"{h(a['_h'][0])}–{h(a['_h'][1])}", srcs(a["basis"])]
     for a in vd.ANNOT]
    + [["", f"**Разом: {vd.ANN_SCOPE[s]}**", "", "", "", "", "", "", f"**{h(ann_scope[s][0])}–{h(ann_scope[s][1])}**", ""]
       for s in vd.ANN_SCOPE if s in ann_scope]), encoding="utf-8")

weeks_rows = []
core = ann_scope.get("core", [0.0, 0.0])
enr = ann_scope.get("enrich", [0.0, 0.0])
for per_week in vd.HOURS_PER_WEEK:
    weeks_rows.append([f"≈ {per_week}", f"{core[0] / per_week:.0f}–{core[1] / per_week:.0f}",
                       f"{(core[0] + enr[0]) / per_week:.0f}–{(core[1] + enr[1]) / per_week:.0f}"])
(OUT / "tables" / "calendar.md").write_text(table(
    ["Годин експертів на тиждень", "Тижнів: ядро v1", "Тижнів: ядро + збагачення"], weeks_rows), encoding="utf-8")

# archive demand vs supply (A9: «300+»; A73 sharing rules)
POP = {"adult": "дорослі", "child": "діти й підлітки", "any": "дорослі й діти"}
dem_rows = []
for d in vd.DEMAND:
    if d["set"].split(":")[0] not in SETS:
        errors.append(f"DEMAND: unknown set {d['set']}")
    dem_rows.append([d["set"], POP[d["pop"]], d["own"] if d["own"] else "0 (ділить)", d["share"], d["fallback"]])
dem_rows.append(["**Разом окремих пацієнтів з архіву — за планом, без перетину квот**", "дорослі", f"**≈ {vd.DEMAND_ADULT}**", "", ""])
dem_rows.append(["", "діти й підлітки", f"**≈ {vd.DEMAND_CHILD}**", "", ""])
(OUT / "tables" / "archive_demand.md").write_text(table(
    ["Набір", "Пацієнти", "Окремих пацієнтів", "Може ділити пацієнтів із", "Якщо не вистачає"], dem_rows), encoding="utf-8")

# task-level breakdown (prompt §8: scans × structures × hours)
tt_rows = [[name, count, f"{lo}–{hi}", srcs(basis)] for name, count, lo, hi, basis in vd.TT_BREAKDOWN]
tt_rows.append(["**Разом на знімок, один експерт**", "", f"**{vd.TT_MIN[0]}–{vd.TT_MIN[1]}** (≈ {num(vd.TT_H[0])}–{num(vd.TT_H[1])} год)", ""])
for name, count, lo, hi, basis in vd.TT_BREAKDOWN:
    for k in basis:
        if k not in SRC and k not in SPECIAL_BASIS:
            errors.append(f"TT_BREAKDOWN {name}: unknown basis {k}")
(OUT / "tables" / "tt_breakdown.md").write_text(table(
    ["Структура задачного рівня", "Скільки на знімок", "Хв на знімок (оцінка)", "Підстава"], tt_rows), encoding="utf-8")

# ways to cut hours: recompute the changed annotation rows
ANN_BY_ID = {a["id"]: a for a in vd.ANNOT}
cut_rows = []
for c in vd.CUTS:
    save = [0.0, 0.0]
    for aid, new_n in c["change"].items():
        if aid not in ANN_BY_ID:
            errors.append(f"{c['id']}: unknown annotation row {aid}")
            continue
        a = ANN_BY_ID[aid]
        dn = a["n"] - new_n
        save[0] += dn * (a["annotators"] * a["per_scan_h"][0] + a["adjud_h"][0])
        save[1] += dn * (a["annotators"] * a["per_scan_h"][1] + a["adjud_h"][1])
    c["_save"] = save
    cut_rows.append([c["id"], c["what"], ", ".join(sorted(c["change"])), f"{h(save[0])}–{h(save[1])}", c["price_fn"](st)])
cut_rows.append(["C6", "попередня сегментація щільних масок незалежною моделлю (OQ48 б)", "AN-TD", "оцінимо в пілоті",
                 "ризик зміщення до попередньої сегментації; контроль на 5 знімках"])
cut_rows.append(["C7", "третій експерт або резиденти для першого проходу (OQ44)", "—", "0 (коротший календар)",
                 "оплата; еталон однаково з двох експертів"])
(OUT / "tables" / "cuts.md").write_text(table(
    ["ID", "Варіант", "Рядки розмітки", "Економія, год", "Ціна"], cut_rows), encoding="utf-8")

(OUT / "tables" / "phantoms.md").write_text(table(
    ["ID", "Фантом", "Тип", "Для чого", "Будова", "Еталон", "Вимоги"],
    [[p["id"], p["name"], p["type"], p["purpose"], p["design"], p["truth"], ", ".join(p.get("reqs", [])) or "—"]
     for p in vd.PHANTOMS]), encoding="utf-8")

SUP = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def sci(x):
    """1.5e-3 -> '1,5·10⁻³' (two significant digits at most)."""
    import math as _m
    e = _m.floor(_m.log10(x))
    mnt = round(x / 10 ** e, 1)
    if mnt >= 10:
        mnt, e = mnt / 10, e + 1
    mtxt = f"{mnt:g}".replace(".", ",")
    return ("" if mtxt == "1" else mtxt + "·") + "10" + str(e).translate(SUP)


def e_band(lo, hi):
    if hi is None:
        return f"E ≥ {num(lo)}"
    if lo is None:
        return f"E < {num(hi)}"
    return f"{num(lo)} ≤ E < {num(hi)}"


def p_band(lo, hi, n):
    if hi is None:
        return f"≥ {sci(lo / n)}"
    if lo is None:
        return f"< {sci(hi / n)}"
    return f"{sci(lo / n)} – {sci(hi / n)}"


def n_show(hi, n):
    if hi is None:
        return "—"
    u = hi / n
    import math as _m
    return f"{_m.ceil(_m.log(0.05) / _m.log(1 - u)):,}".replace(",", " ")


pl_rows = []
for lvl, name, lo, hi in vd.PLEVELS:
    pl_rows.append([lvl, name, e_band(lo, hi)] + [p_band(lo, hi, n) for n in vd.N_LIFE_EXAMPLES]
                   + [" / ".join(n_show(hi, n) for n in vd.N_LIFE_EXAMPLES)])
(OUT / "tables" / "plevels.md").write_text(table(
    ["Рівень", "Назва (фаза 3)", "Очікувана кількість подій за життєвий цикл E = p · N"]
    + [f"p на дослідження при N = {n:,}".replace(",", " ") for n in vd.N_LIFE_EXAMPLES]
    + ["n тесту з нулем подій, щоб показати верхню межу рівня (N = " + " / ".join(f"{n:,}".replace(",", " ") for n in vd.N_LIFE_EXAMPLES) + ")"],
    pl_rows), encoding="utf-8")

# sample-size table (computed)
ss_rows = []
for item in vd.SAMPLE:
    n = item["calc"](st)
    item["_n"] = n
    note = item["note_fn"](st) if "note_fn" in item else item.get("note", "")
    item["_note"] = note
    ss_rows.append([item["id"], item["what"], item["inputs"], item["formula"], n, srcs(item["basis"]), link_sources(note)])
    scan_text(item["id"] + " note", note)
    for k in item["basis"]:
        if k not in SRC and k not in SPECIAL_BASIS:
            errors.append(f"{item['id']}: unknown basis {k}")
(OUT / "tables" / "samples.md").write_text(table(
    ["ID", "Що оцінюємо", "Вхідні величини", "Формула", "n", "Підстава", "Примітка"], ss_rows), encoding="utf-8")

conf_rows = []
for n in vd.CONFORMAL_N:
    lo, hi = st.conformal_coverage_range(n)
    conf_rows.append([n, f"{lo:.3f}".replace(".", ","), f"{hi:.3f}".replace(".", ",")])
(OUT / "tables" / "conformal.md").write_text(table(
    ["Розмір калібрувального набору n (незалежних залишків)", "У 95 % калібрувальних наборів покриття — від",
     "до"], conf_rows), encoding="utf-8")

# CSV
with open(OUT / "csv" / "phase4-datasets.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "name", "modality", "size", "licence", "status", "use", "notes", "sources"])
    for d in vd.DATASETS:
        w.writerow([d["id"], d["name"], d["modality"], d["size"], d["licence"], d["status"], d["use"], d.get("notes", ""),
                    "; ".join(d.get("src", []))])
with open(OUT / "csv" / "phase4-sets.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "name", "role", "from", "n", "reference", "notes"])
    for s in vd.SETS:
        w.writerow([s["id"], s["name"], s["role"], "; ".join(s.get("from", [])), s["n"], s["reference"], s["notes"]])
with open(OUT / "csv" / "phase4-acceptance.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "requirements", "what", "metrics", "sets", "reference", "threshold", "decision_rule", "basis",
                "status", "when", "note"])
    for v in vd.VREQ:
        w.writerow([v["id"], "; ".join(v["req"]), v["what"], "; ".join(v["metric"]), "; ".join(v["sets"]), v["ref"],
                    v["thr"], v["rule"], "; ".join(v["basis"]), v["status"], v["when"], v.get("note", "")])
with open(OUT / "csv" / "phase4-annotation.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "set", "what", "n_scans", "hours_per_scan_low", "hours_per_scan_high", "annotators",
                "adjudication_low", "adjudication_high", "total_low", "total_high", "basis"])
    for a in vd.ANNOT:
        w.writerow([a["id"], a["set"], a["what"], a["n"], a["per_scan_h"][0], a["per_scan_h"][1], a["annotators"],
                    a["adjud_h"][0], a["adjud_h"][1], round(a["_h"][0], 1), round(a["_h"][1], 1), "; ".join(a["basis"])])

summary = {"datasets": len(vd.DATASETS), "sets": len(vd.SETS), "metrics": len(vd.METRICS), "acceptance_rows": len(vd.VREQ),
           "reqs_needing_validation": len(need), "covered": len([r for r in need if r in covered]),
           "exempt": len(vd.VEXEMPT), "annotation_hours": [round(ann_total[0]), round(ann_total[1])],
           "annotation_by_scope": {k: [round(v[0]), round(v[1])] for k, v in ann_scope.items()},
           "annotation_by_row": {a["id"]: [round(a["_h"][0], 1), round(a["_h"][1], 1)] for a in vd.ANNOT},
           "annotation_scope_exact": {k: [v[0], v[1]] for k, v in ann_scope.items()},
           "confirm_rows": summary_confirm,
           "status_counts": {k: sum(1 for v in vd.VREQ if v["status"] == k) for k in vd.THR_STATUS},
           "phantoms": len(vd.PHANTOMS), "errors": errors, "warnings": warnings}
(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False))
sys.exit(1 if errors else 0)
