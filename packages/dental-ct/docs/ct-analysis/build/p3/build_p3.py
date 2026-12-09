# -*- coding: utf-8 -*-
"""Validate phase-3 risk data and render tables / CSV files.

Usage: python3 -I build_p3.py <p3 dir> <phase2 requirements csv> <out dir>
Writes <out>/tables/*.md and <out>/csv/*.csv and prints a JSON summary.
Exit code 1 on any validation error.
"""
import csv
import importlib.util
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

P3, REQ_CSV, OUT = (Path(a) for a in sys.argv[1:4])


def load(name):
    spec = importlib.util.spec_from_file_location(name, P3 / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hz = load("hazards")
errors, warnings = [], []

# ------------------------------------------------------------ inputs
req2 = {r["id"]: r for r in csv.DictReader(open(REQ_CSV, encoding="utf-8-sig"))}
new = {r["id"]: r for r in hz.NEW_REQS}
for rid in new:
    if rid in req2:
        errors.append(f"new requirement {rid} collides with phase 2")
allreq = set(req2) | set(new)


def verify_codes(rid):
    if rid in new:
        v = new[rid]["verify"]
    else:
        v = req2[rid]["verify"]
    return {x.strip() for x in v.split(",")}


H = hz.HAZARDS
hid = [h["id"] for h in H]
if len(set(hid)) != len(hid):
    errors.append("duplicate hazard id")
HS = {h["id"]: h for h in H}
BT = {b[0]: b for b in hz.BT}
if len(BT) != len(hz.BT):
    errors.append("duplicate BT id")
IFU = dict(hz.IFU)

# ------------------------------------------------------------ hazard checks
RID = re.compile(r"R-[A-Z]+-\d\d")
IID = re.compile(r"\bI-\d\d\b")
BID = re.compile(r"\bBT-\d{2,3}\b")
HID = re.compile(r"\bH\d\d\b")
NO_BT_OK = {}  # every hazard must have at least one breakage test
LEVELS = {"U", "I", "D"}
TEXT_FIELDS = ["title", "origin", "causes", "situation", "harm", "design", "protect", "info", "eff", "residual"]


def release(rid):
    return new[rid]["release"] if rid in new else req2[rid]["release"]


def scan_ids(where, text):
    for m in RID.findall(text):
        if m not in allreq:
            errors.append(f"{where}: mentions unknown requirement {m}")
    for m in IID.findall(text):
        if m not in IFU:
            errors.append(f"{where}: mentions unknown IFU {m}")
    for m in BID.findall(text):
        if m not in BT:
            errors.append(f"{where}: mentions unknown BT {m}")
    for m in HID.findall(text):
        if m not in HS:
            errors.append(f"{where}: mentions unknown hazard {m}")


for h in H:
    for f in ["id", "title", "origin", "rules", "causes", "situation", "harm", "S", "design",
              "protect", "info", "reqs", "bt", "eff", "residual", "ifu"]:
        if f not in h:
            errors.append(f"{h.get('id')}: missing field {f}")
    for f in TEXT_FIELDS:
        if not str(h.get(f, "")).strip():
            errors.append(f"{h['id']}: empty field {f}")
        scan_ids(f"{h['id']}.{f}", str(h.get(f, "")))
    scan_ids(f"{h['id']}.s_note", h.get("s_note", ""))
    if not 1 <= h["S"] <= 5:
        errors.append(f"{h['id']}: bad S")
    for r in h["rules"]:
        if r not in hz.RULES:
            errors.append(f"{h['id']}: unknown rule {r}")
    for r in h["reqs"]:
        if r not in allreq:
            errors.append(f"{h['id']}: unknown requirement {r}")
    mentioned = set(RID.findall(" ".join([h["design"], h["protect"], h["info"]])))
    for r in mentioned:
        if r in allreq and r not in h["reqs"]:
            errors.append(f"{h['id']}: text mentions {r} not in reqs list")
    # safeguards (design/protect) must be v1 or explicitly allowed
    for r in set(RID.findall(" ".join([h["design"], h["protect"]]))):
        if r in allreq and release(r) != "v1" and (h["id"], r) not in hz.NON_V1_OK:
            errors.append(f"{h['id']}: safeguard {r} is release '{release(r)}', not v1")
    for b in h["bt"]:
        if b not in BT:
            errors.append(f"{h['id']}: unknown BT {b}")
        elif h["id"] not in BT[b][1]:
            errors.append(f"{h['id']} lists {b} but {b} does not list {h['id']}")
    if not h["bt"] and h["id"] not in NO_BT_OK:
        errors.append(f"{h['id']}: no breakage test")
    for i in h["ifu"]:
        if i not in IFU:
            errors.append(f"{h['id']}: unknown IFU {i}")
    for i in set(IID.findall(" ".join([h["design"], h["protect"], h["info"]]))):
        if i in IFU and i not in h["ifu"]:
            errors.append(f"{h['id']}: text mentions {i} not in ifu list")
    for f in ("rules", "reqs", "bt", "ifu"):
        if len(set(h[f])) != len(h[f]):
            errors.append(f"{h['id']}: duplicate entries in {f}")
for (hh, r), why in hz.NON_V1_OK.items():
    if not str(why).strip():
        errors.append(f"NON_V1_OK {hh}/{r}: empty reason")
    if hh not in HS or r not in RID.findall(HS[hh]["design"] + " " + HS[hh]["protect"]):
        errors.append(f"NON_V1_OK {hh}/{r}: stale entry")

# probability not estimable / clinician-reliant set
for k, why in getattr(hz, "P_NOT_ESTIMABLE", {}).items():
    scan_ids(f"P_NOT_ESTIMABLE {k}", str(why))
    if k not in HS:
        errors.append(f"P_NOT_ESTIMABLE: unknown hazard {k}")
    if not str(why).strip():
        errors.append(f"P_NOT_ESTIMABLE {k}: empty reason")
for k in getattr(hz, "CLINICIAN_RELIANT", []):
    if k not in HS:
        errors.append(f"CLINICIAN_RELIANT: unknown hazard {k}")

# BT checks
for b in hz.BT:
    if len(b) != 7:
        errors.append(f"{b[0] if b else '?'}: malformed BT entry")
        continue
    bid, hs, rs, sg, mut, fail, lvl = b
    for f, v in (("safeguard", sg), ("mutation", mut), ("must_fail", fail)):
        if not str(v).strip():
            errors.append(f"{bid}: empty {f}")
        scan_ids(f"{bid}.{f}", str(v))
    if lvl not in LEVELS:
        errors.append(f"{bid}: level {lvl!r} not in {sorted(LEVELS)}")
    if not hs:
        errors.append(f"{bid}: no hazards")
    if not rs:
        errors.append(f"{bid}: no requirements")
    for x in hs:
        if x not in HS:
            errors.append(f"{bid}: unknown hazard {x}")
        elif bid not in HS[x]["bt"]:
            errors.append(f"{bid} lists {x} but {x} does not list {bid}")
    for x in hs:
        if x in HS and not (set(rs) & set(HS[x]["reqs"])):
            errors.append(f"{bid}: shares no requirement with its hazard {x}")
    if len(set(hs)) != len(hs) or len(set(rs)) != len(rs):
        errors.append(f"{bid}: duplicate hazards or requirements")
    _norm = lambda t: re.sub(r"[\W_]+", " ", str(t).lower()).strip()
    if _norm(fail) and (_norm(fail) == _norm(mut) or _norm(fail) in _norm(mut)):
        errors.append(f"{bid}: must_fail repeats the mutation (no independent oracle)")
    hz_reqs = set().union(*[set(HS[x]["reqs"]) for x in hs if x in HS]) if hs else set()
    for r in rs:
        if r not in allreq:
            errors.append(f"{bid}: unknown requirement {r}")
            continue
        if "B" not in verify_codes(r) and r not in hz.ADD_B:
            errors.append(f"{bid}: {r} has no code B and is not in ADD_B")
        if r not in hz_reqs:
            errors.append(f"{bid}: requirement {r} is not among the requirements of its hazards {hs}")
for r, b in hz.ADD_B.items():
    if r not in req2:
        errors.append(f"ADD_B: unknown {r}")
        continue
    if b not in BT or r not in BT[b][2]:
        errors.append(f"ADD_B: {r} -> {b} mismatch")
    if "B" in {x.strip() for x in req2[r]["verify"].split(",")}:
        errors.append(f"ADD_B: {r} already has code B in phase 2 (stale entry)")

# every phase-2 requirement with code B is covered by a BT
bt_reqs = defaultdict(list)
for b in hz.BT:
    for r in b[2]:
        bt_reqs[r].append(b[0])
for rid, r in req2.items():
    if "B" in {x.strip() for x in r["verify"].split(",")} and rid != "R-VER-02":
        if rid not in bt_reqs:
            errors.append(f"phase-2 requirement {rid} has code B but no BT")
for rid, r in new.items():
    for f in ("title", "text", "acceptance", "verify", "release"):
        if not str(r.get(f, "")).strip():
            errors.append(f"{rid}: empty {f}")
    if "B" in {x.strip() for x in r["verify"].split(",")} and rid not in bt_reqs:
        errors.append(f"new requirement {rid} has code B but no BT")
    for x in r["hazards"]:
        if x not in HS:
            errors.append(f"{rid}: unknown hazard {x}")
    if not any(rid in h["reqs"] for h in H):
        errors.append(f"new requirement {rid} not used by any hazard")
    scan_ids(rid, r["title"] + " " + r["text"] + " " + r["acceptance"])
for rid, t in hz.CHANGED_REQS:
    scan_ids(f"CHANGED {rid}", t)
for i, t in hz.IFU:
    if not t.strip():
        errors.append(f"{i}: empty IFU text")
    scan_ids(i, t)

# every safeguard (design/protect requirement) has a breakage test or a documented exemption
safeguards = defaultdict(set)
for h in H:
    for r in set(RID.findall(h["design"] + " " + h["protect"])):
        if r in allreq:
            safeguards[r].add(h["id"])
for r, hs_ in sorted(safeguards.items()):
    if r not in bt_reqs and r not in hz.REQ_EXEMPT:
        errors.append(f"safeguard {r} ({', '.join(sorted(hs_))}) has neither a BT nor an exemption")
# pair level: if a safeguard of a hazard has BTs, at least one of them lists that hazard
for h in H:
    for r in sorted(set(RID.findall(h["design"] + " " + h["protect"]))):
        if r in bt_reqs and not any(h["id"] in BT[b][1] for b in bt_reqs[r]):
            errors.append(f"{h['id']}: safeguard {r} is tested only under other hazards ({', '.join(bt_reqs[r])})")
for r, why in hz.REQ_EXEMPT.items():
    scan_ids(f"REQ_EXEMPT {r}", str(why))
    if not str(why).strip():
        errors.append(f"REQ_EXEMPT {r}: empty reason")
    if r not in safeguards:
        errors.append(f"REQ_EXEMPT {r}: not a safeguard of any hazard (stale)")
    if r in bt_reqs:
        warnings.append(f"REQ_EXEMPT {r}: also has BT {bt_reqs[r]}")

# rule 3.1: each of the 15 items maps to hazards tagged 3.1
items_seen = set()
for item, hs_ in hz.RULE31_ITEMS:
    items_seen.add(item)
    if not hs_:
        errors.append(f"rule 3.1 item '{item}': no hazard")
    for x in hs_:
        if x not in HS:
            errors.append(f"rule 3.1 item '{item}': unknown hazard {x}")
        elif "3.1" not in HS[x]["rules"]:
            errors.append(f"rule 3.1 item '{item}': {x} is not tagged 3.1")
        elif not HS[x]["bt"]:
            errors.append(f"rule 3.1 item '{item}': {x} has no BT")
if len(hz.RULE31_ITEMS) != 15:
    errors.append(f"rule 3.1 must list 15 items, found {len(hz.RULE31_ITEMS)}")

# phase-2 hazards all present
p2_haz = set()
for r in req2.values():
    for x in re.findall(r"H\d\d\*?", r["hazards"]):
        p2_haz.add(x.rstrip("*"))
for x in sorted(p2_haz):
    if x not in HS:
        errors.append(f"phase-2 hazard {x} missing in table")

# rules coverage
rule_cov = defaultdict(list)
for h in H:
    for r in h["rules"]:
        rule_cov[r].append(h["id"])
for r in hz.RULES:
    if r != "3.12" and not rule_cov.get(r):
        errors.append(f"rule {r} has no hazard")

# IFU usage
ifu_used = set(i for h in H for i in h["ifu"])
for i in IFU:
    if i not in ifu_used:
        warnings.append(f"IFU {i} not referenced by any hazard")

# snapshot: deliberate changes only. Pinned: hazard set with titles, S and rules; safeguards of each hazard;
# BT set and levels; exemptions; clinician-reliant set; hazards with non-estimable probability; scale texts;
# phase-2 B codes; rule 3.1 items. S levels are proposals until OQ26.
import datetime
import hashlib


def _safeguards_of(h):
    return sorted(r for r in set(RID.findall(h["design"] + " " + h["protect"])) if r in allreq)


snap_now = {
    "hazards": {h["id"]: {"title": h["title"], "S": h["S"], "rules": sorted(h["rules"])} for h in H},
    "safeguards": {h["id"]: _safeguards_of(h) for h in H},
    "bt": sorted(BT, key=lambda x: int(x[3:])),
    "bt_levels": {b[0]: b[6] for b in hz.BT},
    "bt_records": {b[0]: {"hazards": list(b[1]), "reqs": list(b[2]), "safeguard": b[3], "mutation": b[4],
                          "must_fail": b[5], "level": b[6]} for b in hz.BT},
    "exempt": sorted(hz.REQ_EXEMPT),
    "clinician_reliant": list(getattr(hz, "CLINICIAN_RELIANT", [])),
    "p_not_estimable": sorted(getattr(hz, "P_NOT_ESTIMABLE", {})),
    "scales": {"severity": [list(x) for x in hz.SEVERITY], "probability": [list(x) for x in hz.PROBABILITY]},
    "phase2_B": sorted(r for r, v in req2.items() if "B" in {x.strip() for x in v["verify"].split(",")}),
    "rule31": [[i, list(h_)] for i, h_ in hz.RULE31_ITEMS],
}


def _sha(d):
    return hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


SNAP = P3 / "snapshot.json"
if "--write-snapshot" in sys.argv:
    out_ = dict(snap_now)
    out_["_written"] = datetime.date.today().isoformat()
    out_["_sha256"] = _sha(snap_now)
    SNAP.write_text(json.dumps(out_, ensure_ascii=False, indent=1), encoding="utf-8")
    warnings.append("snapshot written")
elif SNAP.exists():
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    body = {k: v for k, v in snap.items() if not k.startswith("_")}
    if snap.get("_sha256") != _sha(body):
        errors.append("snapshot: sha256 does not match its content (edited by hand?)")
    for key in snap_now:
        if key not in body:
            errors.append(f"snapshot: key {key} missing; rewrite after a deliberate review")
            continue
        a, b_ = body[key], snap_now[key]
        if a == b_:
            continue
        if isinstance(a, dict) and isinstance(b_, dict):
            for k in sorted(set(a) | set(b_)):
                if k not in b_:
                    errors.append(f"snapshot: {key}: {k} removed")
                elif k not in a:
                    errors.append(f"snapshot: {key}: {k} added")
                elif a[k] != b_[k]:
                    errors.append(f"snapshot: {key}: {k} changed {a[k]} -> {b_[k]}")
        else:
            gone = [x for x in a if x not in b_]
            added = [x for x in b_ if x not in a]
            errors.append(f"snapshot: {key} changed; removed {gone}, added {added}")
else:
    errors.append("snapshot.json missing: run with --write-snapshot after a deliberate review")

# full traceability: hazard -> all requirements from TZ (phase 2 + new)
full = defaultdict(set)
for rid, r in req2.items():
    for x in re.findall(r"H\d\d\*?", r["hazards"]):
        full[x.rstrip("*")].add(rid)
for rid, r in new.items():
    for x in r["hazards"]:
        full[x].add(rid)
for h in H:
    for r in h["reqs"]:
        full[h["id"]].add(r)


def rsort(ids):
    def key(x):
        g, n = re.match(r"R-([A-Z]+)-(\d+)", x).groups()
        return (g, int(n))
    return sorted(ids, key=key)


# ------------------------------------------------------------ render
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "tables").mkdir(exist_ok=True)
(OUT / "csv").mkdir(exist_ok=True)
SLABEL = {int(s[0][1]): s[1] for s in hz.SEVERITY}


def cell(s):
    return s.replace("|", "\\|").replace("\n", " ")


PNE = getattr(hz, "P_NOT_ESTIMABLE", {})


def before(h):
    if h["id"] in PNE:
        return f"оцінка лише за тяжкістю S{h['S']}: правило розділу 2.5 для неоцінюваних ймовірностей"
    return "неприйнятний" if h["S"] >= 3 else "потребує зменшення"


def p_before(h):
    if h["id"] in PNE:
        return "не оцінюється: " + PNE[h["id"]]
    return "P5 (конвенція для ПЗ: даних немає)"


rows = ["| ID | Небезпека | Шкода | S | Вимоги-заходи | Навмисні поломки |",
        "|---|---|---|---|---|---|"]
for h in H:
    s_ = f"S{h['S']}"
    rows.append("| " + " | ".join(cell(x) for x in [
        h["id"], h["title"], h["harm"], s_, ", ".join(rsort(h["reqs"])),
        ", ".join(h["bt"]) if h["bt"] else "—"]) + " |")
rows.append("")
rows.append("**Деталі за небезпеками**")
for h in H:
    rows.append("")
    note = f"; {h['s_note']}" if h.get("s_note") else ""
    rl = ("правило " if len(h["rules"]) == 1 else "правила ") + ", ".join(h["rules"])
    rows.append(f"**{h['id']}. {h['title']}** (S{h['S']}{note}; {rl}; з якої фази: {h['origin']})")
    rows.append("")
    rows.append(f"- **Причини:** {h['causes']}.")
    rows.append(f"- **Небезпечна ситуація:** {h['situation']}.")
    rows.append(f"- **Шкода:** {h['harm']}.")
    rows.append(f"- **Заходи — дизайн:** {h['design']}.")
    if h["protect"] != "—":
        rows.append(f"- **Заходи — захист:** {h['protect']}.")
    if h["info"] != "—":
        rows.append(f"- **Заходи — інформація:** {h['info']}.")
    bts = ", ".join(h["bt"]) if h["bt"] else "— (" + NO_BT_OK.get(h["id"], "") + ")"
    rows.append(f"- **Навмисні поломки:** {bts}.")
    rows.append(f"- **Ефективність:** {h['eff']}.")
    rows.append(f"- **Залишковий ризик:** {h['residual']}.")
(OUT / "tables" / "hazards.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

rows = ["| ID | Небезпеки | Вимоги | Запобіжник | Мутація | Що має впасти | Рівень |",
        "|---|---|---|---|---|---|---|"]
for b in hz.BT:
    bid, hs, rs, sg, mut, fail, lvl = b
    rows.append("| " + " | ".join(cell(x) for x in [bid, ", ".join(hs), ", ".join(rs), sg, mut, fail, lvl]) + " |")
(OUT / "tables" / "bt.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

rows = ["| Вимога-запобіжник | Небезпеки | Чому без навмисної поломки | Перевірка (коди) |", "|---|---|---|---|"]
for r, why in sorted(hz.REQ_EXEMPT.items()):
    hs_ = sorted(safeguards.get(r, []), key=lambda x: int(x[1:]))
    vc = ", ".join(sorted(verify_codes(r))) if r in allreq else "?"
    rows.append("| " + " | ".join(cell(x) for x in [r, ", ".join(hs_), why, vc]) + " |")
(OUT / "tables" / "exempt.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

rows = ["| ID | Вимога | Випуск | Критерій приймання | Перевірка | Небезпеки |", "|---|---|---|---|---|---|"]
for r in hz.NEW_REQS:
    rows.append("| " + " | ".join(cell(x) for x in [
        r["id"], f"**{r['title']}.** {r['text']}", r["release"], r["acceptance"], r["verify"], ", ".join(r["hazards"])]) + " |")
(OUT / "tables" / "new_reqs.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

rows = ["| Вимога ТЗ | Зміна |", "|---|---|"]
for rid, t in hz.CHANGED_REQS:
    rows.append(f"| {cell(rid)} | {cell(t)} |")
for rid, b in sorted(hz.ADD_B.items()):
    rows.append(f"| {rid} | Перевірка доповнюється кодом B: навмисна поломка {b} |")
(OUT / "tables" / "changed_reqs.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

rows = ["| ID | Текст для інструкції (uk) | Небезпеки |", "|---|---|---|"]
for i, t in hz.IFU:
    hs = [h["id"] for h in H if i in h["ifu"]]
    rows.append(f"| {i} | {cell(t)} | {', '.join(hs) or '—'} |")
(OUT / "tables" / "ifu.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

rows = ["| Правило розділу 3 | Небезпеки | Тести навмисної поломки |", "|---|---|---|"]
for r, name in hz.RULES.items():
    hs = rule_cov.get(r, [])
    bts = sorted({b for x in hs for b in HS[x]["bt"]}, key=lambda s: int(s[3:]))
    if r == "3.12":
        rows.append(f"| {r}. {name} | — (не небезпека: регуляторна вимога, розділ 6) | — |")
    else:
        rows.append(f"| {r}. {name} | {', '.join(hs)} | {', '.join(bts) or '—'} |")
(OUT / "tables" / "rules.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

rows = ["| Рівень | Назва | Опис |", "|---|---|---|"]
for s in hz.SEVERITY:
    rows.append(f"| {s[0]} | {s[1]} | {cell(s[2])} |")
(OUT / "tables" / "severity.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
rows = ["| Рівень | Назва | Опис |", "|---|---|---|"]
for s in hz.PROBABILITY:
    rows.append(f"| {s[0]} | {s[1]} | {cell(s[2])} |")
(OUT / "tables" / "probability.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

# severity distribution
dist = defaultdict(list)
for h in H:
    dist[h["S"]].append(h["id"])

# CSV: hazards
with open(OUT / "csv" / "phase3-hazards.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "hazard", "origin", "prompt_rules", "causes", "hazardous_situation", "harm",
                "severity", "severity_note", "probability_before", "risk_before",
                "control_design", "control_protective", "information_for_safety",
                "key_requirements", "all_requirements_tz", "breakage_tests", "effectiveness_verification",
                "residual_risk", "ifu_items"])
    for h in H:
        w.writerow([h["id"], h["title"], h["origin"], "; ".join(h["rules"]), h["causes"], h["situation"], h["harm"],
                    f"S{h['S']}", h.get("s_note", ""), p_before(h), before(h),
                    h["design"], h["protect"], h["info"],
                    "; ".join(h["reqs"]), "; ".join(rsort(full[h["id"]])), "; ".join(h["bt"]), h["eff"],
                    h["residual"], "; ".join(h["ifu"])])

with open(OUT / "csv" / "phase3-breakage-tests.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "hazards", "requirements", "safeguard", "mutation", "must_fail", "level"])
    for b in hz.BT:
        w.writerow([b[0], "; ".join(b[1]), "; ".join(b[2]), b[3], b[4], b[5], b[6]])

with open(OUT / "csv" / "phase3-requirements-delta.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "change", "group", "title", "text", "release", "acceptance", "verify", "hazards"])
    for r in hz.NEW_REQS:
        w.writerow([r["id"], "new", r["group"], r["title"], r["text"], r["release"], r["acceptance"], r["verify"], "; ".join(r["hazards"])])
    for rid, t in hz.CHANGED_REQS:
        w.writerow([rid, "changed", "", "", t, "", "", "", ""])
    for rid, b in sorted(hz.ADD_B.items()):
        w.writerow([rid, "verify+B", "", "", f"навмисна поломка {b}", "", "", "", ""])

summary = {
    "hazards": len(H),
    "by_severity": {f"S{k}": len(v) for k, v in sorted(dist.items(), reverse=True)},
    "bt": len(hz.BT),
    "new_reqs": len(hz.NEW_REQS),
    "add_b": len(hz.ADD_B),
    "ifu": len(hz.IFU),
    "rules_covered": sorted(rule_cov),
    "phase2_B_reqs": sum(1 for r in req2.values() if "B" in {x.strip() for x in r["verify"].split(",")}),
    "errors": errors,
    "warnings": warnings,
}
(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False))
sys.exit(1 if errors else 0)
