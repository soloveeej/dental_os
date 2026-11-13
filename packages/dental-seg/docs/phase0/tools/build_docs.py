"""Generate the requirements map, edge-case table and risk register; cross-check every ID reference.

Run from the repository root:  python3 -I docs/phase0/tools/build_docs.py
Writes docs/requirements/requirements.csv|md, docs/requirements/edge_cases.csv, docs/risk_register.csv|md.
Exits 1 if any check fails.
"""
import collections
import csv
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import reqdata  # noqa: E402
import riskdata  # noqa: E402

STATUS = {"v1", "done", "open", "partial", "assumed", "blocked", "no_data", "by_design"}
DSTATUS = {"available", "partial", "unlabelled", "restricted", "synthetic", "none", "n/a"}
EC_PRIORITY_DEF = {"EC-05", "EC-11", "EC-12", "EC-13", "EC-14", "EC-15", "EC-17", "EC-30", "EC-34", "EC-37"}
errors = []


def ids_in(text, pattern):
    return set(re.findall(pattern, text))


thresholds = (ROOT / "docs" / "thresholds.md").read_text(encoding="utf-8")
decisions = (ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
report_path = ROOT / "docs" / "phase0" / "PHASE0_REPORT_uk.md"
report = report_path.read_text(encoding="utf-8") if report_path.exists() else ""
T_IDS = ids_in(thresholds, r"\| (T-\d\d) \|") | ids_in(thresholds, r"### (T-\d\d|T-REPRO)")
D_IDS = ids_in(decisions, r"### ([DU]-\d\d)")
G_IDS = ids_in(decisions, r"### (G-\d\d)")
K_IDS = ids_in((ROOT / "KNOWN_ISSUES.md").read_text(encoding="utf-8"), r"\| (K-\d\d) \|")
Q_IDS = ids_in(report, r"\*\*(Q\d{1,2})\.") | ids_in(report, r"\*\*(C\d{1,2})\.")
EXTRA = {"A1"}

# ---------------------------------------------------------------- requirements
rows = [dict(zip(reqdata.COLUMNS, r)) for r in reqdata.ROWS]
for r in rows:
    if len(r) != len(reqdata.COLUMNS):
        errors.append(f"{r.get('id')}: wrong column count")
ec_req = []
for e in reqdata.EC_ROWS:
    d = dict(zip(reqdata.EC_COLUMNS, e))
    if d["tier"] == "F":
        acc = "scored by T-14"
    elif d["tier"] == "M":
        acc = "scored by the T-01/T-02 slice floor"
    else:
        acc = f"silent <= {d['k_silent']} and any <= {d['k_any']} of n >= {d['n_min']} (tier {d['tier']})"
    dn = d["data_now"]
    dstat = ("available" if dn.startswith("available") else "partial" if dn.startswith("partial")
             else "synthetic" if dn.startswith("synthetic") else "restricted" if dn == "restricted"
             else "unlabelled" if dn == "unreviewed" else "none")
    status = "no_data" if dstat == "none" else "blocked" if dstat == "restricted" else "open"
    ec_req.append({
        "id": d["id"], "source": "§6 edge cases", "phase": d["phase"],
        "priority": "DEF" if d["id"] in EC_PRIORITY_DEF else "MVP",
        "safety": "S" if d["tier"] in ("A", "B") else "",
        "requirement": f"{d['case']}: {d['required_behaviour']}.",
        "test": f"edge-case suite row; failure = {d['failure_definition']}",
        "acceptance": acc, "data": d["real_sources"] + ("; synthetic: " + d["synthetic_generator"]
                                                         if d["synthetic_generator"] not in ("-", "") else ""),
        "data_status": dstat, "status": status,
        "depends": {"F": "T-14", "M": "T-01, T-02"}.get(d["tier"], "T-19") + (", Q4" if dstat == "restricted" else ""),
        "notes": "unscored until n >= n_min",
    })
all_rows = rows + ec_req
ids = [r["id"] for r in all_rows]
dups = [k for k, v in collections.Counter(ids).items() if v > 1]
if dups:
    errors.append(f"duplicate ids: {dups}")
REQ_IDS = set(ids)
known = REQ_IDS | T_IDS | D_IDS | Q_IDS | EXTRA
for r in all_rows:
    if r["status"] not in STATUS:
        errors.append(f"{r['id']}: bad status {r['status']}")
    if r["data_status"] not in DSTATUS:
        errors.append(f"{r['id']}: bad data_status {r['data_status']}")
    if r["priority"] not in ("MVP", "DEF"):
        errors.append(f"{r['id']}: bad priority")
    if r["safety"] in ("S", "P") and r["status"] == "assumed":
        errors.append(f"{r['id']}: safety-relevant row marked assumed")
    if not (0 <= int(r["phase"]) <= 7):
        errors.append(f"{r['id']}: bad phase")
    for field in ("requirement", "test", "acceptance"):
        if not str(r[field]).strip():
            errors.append(f"{r['id']}: empty {field}")
    for ref in re.findall(r"\b(?:[A-Z]{2,4}-\d\d|T-\d\d|T-REPRO|[DU]-\d\d|Q\d{1,2}|C\d{1,2}|A1)\b",
                          " ".join(str(r[c]) for c in ("depends", "acceptance", "notes", "test"))):
        if ref not in known:
            errors.append(f"{r['id']}: unknown reference {ref}")

out = ROOT / "docs" / "requirements"
out.mkdir(parents=True, exist_ok=True)
with open(out / "requirements.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=reqdata.COLUMNS)
    w.writeheader()
    w.writerows(all_rows)
with open(out / "edge_cases.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(reqdata.EC_COLUMNS)
    for e in reqdata.EC_ROWS:
        w.writerow(["" if x is None else x for x in e])
# the same catalogue for the edge-case suite in the package (dentalseg.edgesuite reads it at run time)
(ROOT / "src" / "dentalseg" / "data" / "edge_cases.json").write_text(
    json.dumps({"source": "docs/phase0/tools/reqdata.py EC_ROWS (generated by build_docs.py)",
                "rows": [dict(zip(reqdata.EC_COLUMNS, e)) for e in reqdata.EC_ROWS]}, indent=1, ensure_ascii=False) + "\n",
    encoding="utf-8")

by_status = collections.Counter(r["status"] for r in all_rows)
by_phase = collections.Counter(int(r["phase"]) for r in all_rows)
by_prio = collections.Counter(r["priority"] for r in all_rows)
safety_n = sum(1 for r in all_rows if r["safety"] == "S")
privacy_n = sum(1 for r in all_rows if r["safety"] == "P")


def esc(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


md = ["# Requirements map (Phase 1 status, 1.11.2026)", "",
      "Generated from `docs/phase0/tools/reqdata.py` by `build_docs.py`; do not edit by hand. "
      "The CSV next to this file has every column (test, data, notes).", "",
      f"**{len(all_rows)} requirements**: {len(rows)} from §2–§5 and §1/§7–§10 (NFR), {len(ec_req)} edge-case rows (§6). "
      f"Safety-relevant (S): {safety_n}; privacy/licence (P): {privacy_n}. Priority: MVP {by_prio['MVP']}, deferrable {by_prio['DEF']}.", "",
      "Status: " + ", ".join(f"{k} {by_status[k]}" for k in sorted(by_status)) + ". "
      "Phase: " + ", ".join(f"P{k} {by_phase[k]}" for k in sorted(by_phase)) + ".", "",
      "Status legend: **v1** exists in aligner-seg (checked against the archive in Phase 1 where a note starts with 'P1:'); "
      "**done** built in Phase 1, its test passes (the note cites it); "
      "**partial** built, but the acceptance still needs data, a pod run or an answer (named in the note); "
      "**open** to build, test defined; **assumed** contains a non-safety assumption awaiting an answer; "
      "**blocked** waits for the archive, data or an answer (for safety-relevant rows nothing is assumed meanwhile); "
      "**no_data** no test data yet, stays unscored; **by_design** output is null/estimated by design.", "",
      "Phase 1 statuses are an overlay on the Phase 0 rows (`P1` in reqdata.py). Acceptance IDs T-xx are in `docs/thresholds.md`; "
      "D-xx/U-xx in `docs/decisions.md`; Q/C questions in `docs/phase0/PHASE0_REPORT_uk.md`; A1 = the code archive.", ""]
for prefix, title in reqdata.GROUPS:
    grp = [r for r in all_rows if r["id"].split("-")[0] == prefix]
    md += [f"## {title}", "", "| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in grp:
        md.append(f"| {r['id']} | {r['phase']} | {r['priority']} | {r['safety']} | {esc(r['requirement'])} | "
                  f"{esc(r['acceptance'])} | {esc(r['data_status'])} | {r['status']} | {esc(r['depends'])} |")
    md.append("")
(out / "requirements.md").write_text("\n".join(md), encoding="utf-8")

# ---------------------------------------------------------------- risk register
risk_rows = [dict(zip(riskdata.RISK_COLUMNS, r)) for r in riskdata.RISKS]
for r in risk_rows:
    if len(r) != len(riskdata.RISK_COLUMNS):
        errors.append(f"risk {r['id']}: {len(r)} fields, expected {len(riskdata.RISK_COLUMNS)}")
    for ref in [x.strip() for x in r["verification"].split(",")]:
        if ref and ref not in known:
            errors.append(f"risk {r['id']}: unknown verification reference {ref}")
    if r["status"] not in riskdata.STATUSES:
        errors.append(f"risk {r['id']}: unknown status {r['status']}")
    if r["status"] != "open" and not r["evidence"]:
        errors.append(f"risk {r['id']}: status {r['status']} without evidence")
    ev = r["evidence"]                      # every decision, known issue and file the evidence names must exist
    for ref in ids_in(ev, r"\b([DU]-\d\d)\b") - D_IDS:
        errors.append(f"risk {r['id']}: evidence names an unknown decision {ref}")
    for ref in ids_in(ev, r"\b(G-\d\d)\b") - G_IDS:
        errors.append(f"risk {r['id']}: evidence names an unknown answer {ref}")
    for ref in ids_in(ev, r"\b(K-\d\d)\b") - K_IDS:
        errors.append(f"risk {r['id']}: evidence names an unknown known issue {ref}")
    for path in ids_in(ev, r"((?:tests|docs)/[\w./-]+\.(?:py|md|csv))"):
        if not (ROOT / path).exists():
            errors.append(f"risk {r['id']}: evidence names a missing file {path}")
if len({r["id"] for r in risk_rows}) != len(risk_rows):
    errors.append("risk register: duplicate IDs")
with open(ROOT / "docs" / "risk_register.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=riskdata.RISK_COLUMNS)
    w.writeheader()
    w.writerows(risk_rows)
rmd = ["# Risk register (ISO 14971-style, living document)", "",
       "Generated from `docs/phase0/tools/riskdata.py`. " + riskdata.__doc__.split("\n", 1)[1].strip().replace("\n", " "), ""]
for kind, title in (("hazard", "Clinical hazards"), ("project", "Project risks")):
    rmd += [f"## {title}", "",
            "| ID | Hazard | Cause | Harm | Severity | Controls | Verification | Status | Evidence |",
            "|---|---|---|---|---|---|---|---|---|"]
    for r in risk_rows:
        if r["kind"] == kind:
            rmd.append(f"| {r['id']} | {esc(r['hazard'])} | {esc(r['cause'])} | {esc(r['harm'])} | {r['severity']} | "
                       f"{esc(r['controls'])} | {esc(r['verification'])} | {r['status']} | {esc(r['evidence'])} |")
    rmd.append("")
(ROOT / "docs" / "risk_register.md").write_text("\n".join(rmd), encoding="utf-8")

# every §6 row present, every S row traced to a hazard
if len(reqdata.EC_ROWS) != 37:
    errors.append(f"expected 37 edge-case rows (36 in §6, row 36 split), got {len(reqdata.EC_ROWS)}")
traced = set()
for r in risk_rows:
    traced |= {x.strip() for x in r["verification"].split(",")}
untraced_ec_a = [e[0] for e in reqdata.EC_ROWS if e[4] == "A" and e[0] not in traced]

print(f"requirements: {len(all_rows)} ({len(rows)} + {len(ec_req)} edge cases); status {dict(by_status)}")
print(f"phases {dict(sorted(by_phase.items()))}; priority {dict(by_prio)}; S {safety_n}, P {privacy_n}")
print(f"risks: {sum(1 for r in risk_rows if r['kind'] == 'hazard')} hazards, "
      f"{sum(1 for r in risk_rows if r['kind'] == 'project')} project risks; status "
      f"{dict(collections.Counter(r['status'] for r in risk_rows))}")
print(f"ids known: T {len(T_IDS)}, D/U {len(D_IDS)}, Q/C {len(Q_IDS)}")
if untraced_ec_a:
    print("note: tier-A edge cases not referenced by a hazard:", untraced_ec_a)
if errors:
    print("ERRORS:")
    for e in errors:
        print("  -", e)
    sys.exit(1)
print("all checks passed")
