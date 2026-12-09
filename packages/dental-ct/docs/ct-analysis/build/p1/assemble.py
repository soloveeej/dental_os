"""Assemble docs/ct-analysis/phase1-coverage.md from fragments and agent outputs.

Usage: python3 -I assemble.py <p1 dir> <scratch dir> <docs out dir>
"""
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

P1 = Path(sys.argv[1])
SCR = Path(sys.argv[2])
DOCS = Path(sys.argv[3])
OUT = P1 / "out"

spec = importlib.util.spec_from_file_location("coverage_rows", P1 / "coverage_rows.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
FIELDS = ["id", "section", "item", "specialties", "json_field", "metric", "hazards",
          "status", "tier", "confidence", "source", "note"]
rows = [dict(zip(FIELDS, t)) for t in mod.ROWS]
by_id = {r["id"]: r for r in rows}
lists = json.loads((OUT / "lists.json").read_text(encoding="utf-8"))

ID_RE = re.compile(r"\b(QA|[SLMFPRXV])(\d{2,3})\b(?:\s*[–-]\s*(?:QA|[SLMFPRXV])?(\d{2,3})\b)?")


def expand(text):
    """Expand IDs and ranges like M27–M33 or Q01–Q05 into a set of row IDs."""
    out = []
    for m in ID_RE.finditer(text):
        p, a, b = m.group(1), int(m.group(2)), m.group(3)
        width = len(m.group(2))
        if b is None:
            out.append(f"{p}{a:0{width}d}")
        else:
            for n in range(a, int(b) + 1):
                cand = f"{p}{n:02d}"
                out.append(cand)
    return out


errors = []

# ---------- data needs (Tier 2-3 new data) ----------
NEEDS = [
    ("Тимчасові зуби, зачатки, дитячі виміри", "S02, S03, M96–M101", "розмітка дитячих КПКТ клініки", "9.1, Q11, інвентар (Q10)"),
    ("Надкомплектні зуби й аномалії", "S04, S09, M57, F04", "розмітка клініки", "9.1"),
    ("Реставрації й апарати без класів: пломби, абатменти, брекети, мінігвинти, протези", "S10, S15–S18", "розмітка клініки", "9.1"),
    ("Ментальний отвір, передня петля, варіанти каналу, кортикал каналу", "S28–S31, M04, M73", "розмітка клініки; у Tier 1 до того — зона «не оцінено» (S60)", "9.1"),
    ("Інші судинно-нервові структури: носопіднебінний канал, отвори, канал ЗВАА, спадна піднебінна артерія, язикові отвори", "S34–S37, S62, M07", "розмітка клініки; спершу звірити класи TF3 у dataset.json", "9.1, архів"),
    ("Кістки поза поточними класами; ріст, розщелини, ортогнатія", "S24, S50, M36, M47, M48, M50", "розмітка великих полів клініки", "9.1, інвентар"),
    ("Пазуха, ніс, м'яке піднебіння, під'язикова кістка, відділи й рівні дихальних шляхів", "S39, S41–S44, S46, S47, S61, L22, L23, M81, M87–M89, F13, F26", "розмітка великих полів клініки", "9.1"),
    ("СНЩС: ямка, горбок, точки, кісткові зміни", "S48, L21, M24, M90, M92–M94, F22", "розмітка великих полів; диск і випіт — МРТ (dental-tmj-mri)", "9.1"),
    ("Орієнтири основи черепа й 3D-цефалометрія", "L01, L02, L06, L08, L09, L11, L12, L25, M39", "розмітка орієнтирів на великих полях або набір із дозволом (verify)", "9.1, фаза 4"),
    ("Ендодонтична мікроморфологія на нативному кроці", "S08, M60–M62, M64, M65, M67", "малі поля клініки з розміткою", "9.1, інвентар"),
    ("Патологія й травма окремими моделями", "S52, S53, S55, S56, M20, M45, M46, M66, M68, M78, M79, M83, M103, F12, F14–F20, F25", "розмітка патології й травм клініки; еталон — рентгенолог (9.2)", "9.1, 9.2"),
    ("МСКТ", "S63", "набір МСКТ із дозволом і розміткою — у дозволених наборах його немає (A21)", "фаза 4"),
    ("Структурований опис і випадкові знахідки", "S51, S57, S58, M102, M104, M105, F23", "описи ToothFairy4 як слабка супервізія; еталон — рентгенолог", "дозвіл на знімки Сфакса (6.2), 9.2"),
    ("Судова оцінка віку", "M106", "знімки з відомим віком; висновок — лише експерт", "поза Tier 1–2"),
    ("Якість зображення й стан під час зйомки", "QA06, QA13", "розмічені приклади артефактів; синтетика — лише для тестів", "—"),
    ("Щільність (псевдо-HU)", "M12", "калібрувальний фантом щільності", "Q13 б"),
    ("Прогноз складності видалення", "M76", "дані про результати видалень", "поза Tier 1–2"),
]
needed = {r["id"] for r in rows if r["status"] == "нові дані" and r["tier"] != "1"}
listed = set()
for _, ids, _, _ in NEEDS:
    for i in expand(ids):
        if i not in by_id:
            errors.append(f"NEEDS: невідомий ID {i}")
        listed.add(i)
missing = needed - listed
extra = {i for i in listed if by_id.get(i, {}).get("status") != "нові дані"}
if missing:
    errors.append(f"NEEDS: не покрито {sorted(missing)}")
if extra:
    errors.append(f"NEEDS: не «нові дані» {sorted(extra)}")
needs_md = ["| № | Що потрібно | Рядки | Звідки дані | Залежить від |", "|---|---|---|---|---|"]
for n, (what, ids, src, dep) in enumerate(NEEDS, 1):
    needs_md.append(f"| {n} | {what} | {ids} | {src} | {dep} |")
needs_md.append("")
needs_md.append("Обсяг розмітки за кожною групою (знімки × години) оцінить фаза 4.")

# ---------- check-archive and out-of-scope lists ----------
def lc_first(s):
    """Lower-case the first letter unless the word is an abbreviation (ЕЦМ, TF3, STL...)."""
    if len(s) > 1 and s[0].isupper() and (s[1].islower() or s[1] == " "):
        return s[0].lower() + s[1:]
    return s


arch = [f"- **{i}** {by_id[i]['item']} — {lc_first(by_id[i]['note'])}" for i in lists["check_archive"]]
oos = [f"- **{r['id']}** {r['item']} — {lc_first(r['note'])}" for r in rows if r["status"] == "поза межами"]


def id_key(i):
    m = re.match(r"(QA|[A-Z])(\d+)", i)
    return ("SLMFRXVPQA".find(m.group(1)) if m.group(1) != "QA" else -1, int(m.group(2)))


def compress(ids):
    """['QA01','QA02','QA03','QA05'] -> 'QA01–QA03, QA05'."""
    ids = sorted(set(ids), key=id_key)
    out, run = [], []
    for i in ids:
        if run:
            p0 = re.match(r"(QA|[A-Z])", run[-1]).group(1)
            p1 = re.match(r"(QA|[A-Z])", i).group(1)
            if p0 == p1 and id_key(i)[1] == id_key(run[-1])[1] + 1:
                run.append(i)
                continue
            out.append(run)
        run = [i]
    if run:
        out.append(run)
    return ", ".join(r[0] if len(r) == 1 else (f"{r[0]}, {r[1]}" if len(r) == 2 else f"{r[0]}–{r[-1]}") for r in out)


# ---------- prose ↔ data checks ----------
intro_txt = (P1 / "intro.md").read_text(encoding="utf-8")
t1 = lambda st: {r["id"] for r in rows if r["tier"] == "1" and r["status"] == st}


def section_ids(text, start, end):
    s = text.index(start)
    e = text.index(end, s)
    return set(expand(text[s:e])), text[s:e]


ids51, _ = section_ids(intro_txt, "### 5.1", "### 5.2")
if ids51 != t1("код"):
    errors.append(f"5.1 ≠ Tier 1 «код»: зайві {sorted(ids51 - t1('код'))}, бракує {sorted(t1('код') - ids51)}")
ids52, _ = section_ids(intro_txt, "### 5.2", "### 5.3")
if ids52 != t1("донавчання"):
    errors.append(f"5.2 ≠ Tier 1 «донавчання»: {sorted(ids52 ^ t1('донавчання'))}")
if t1("нові дані"):
    errors.append(f"текст 5.3 і висновку 1 припускає 0 рядків Tier 1 «нові дані», а їх {len(t1('нові дані'))}")
# section 4: every ID in the Tier 1 / Tier 2–3 columns has that tier and that specialty
_, sec4 = section_ids(intro_txt, "## 4.", "## 5.")
for line in sec4.splitlines():
    m = re.match(r"\|\s*(6\.\d+)\s", line)
    if not m:
        continue
    sp = m.group(1)
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    for col, ok in ((2, {"1"}), (3, {"2", "3"})):
        for i in expand(cells[col]):
            r = by_id.get(i)
            if r is None:
                errors.append(f"розділ 4, {sp}: невідомий ID {i}")
                continue
            if r["tier"] not in ok:
                errors.append(f"розділ 4, {sp}: {i} має Tier {r['tier']}")
            if sp not in r["specialties"].split(";") and r["specialties"] != "усі":
                errors.append(f"розділ 4, {sp}: {i} не має спеціальності {sp}")

# ---------- thresholds and refs from agents ----------
def load(name):
    p = SCR / name
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None

thr = load("thresholds_C.json")
refs = (load("refs_A.json") or []) + (load("refs_B.json") or [])
ref_by = {r["id"]: r for r in refs}

def esc(v):
    return (v or "").replace("|", "\\|").replace("\n", " ").strip()

thr_md = []
thr_comment = (P1 / "thresholds_comment.md")
if thr_comment.exists():
    thr_md.append(thr_comment.read_text(encoding="utf-8").strip())
    thr_md.append("")
if thr:
    thr_md += ["### 7.1 Пороги з файлу стану (A18 фази 0)", "",
               "| № | Поріг v0 | Що кажуть джерела | Підтверджено | Рекомендація | Джерела |", "|---|---|---|---|---|---|"]
    for t in thr:
        srcs = []
        says = []
        for s in t.get("sources", []):
            ids = []
            if s.get("doi"):
                ids.append(f"doi:{s['doi']}")
            if s.get("pmid"):
                ids.append(f"PMID {s['pmid']}")
            srcs.append(esc(s.get("citation", "")) + (f" ({', '.join(ids)})" if ids else ""))
            if s.get("what_it_says"):
                says.append(esc(s["what_it_says"]))
        thr_md.append(
            f"| {t.get('n')} | {esc(t.get('threshold'))} | {' '.join(says) or '—'} | "
            f"{'так' if t.get('verified') else 'ні'} | {esc(t.get('recommendation'))} | {'; '.join(srcs) or '—'} |"
        )
else:
    thr_md.append("_Результат звірки ще не надійшов._")
code_thr = P1 / "code_thresholds.md"
if code_thr.exists():
    thr_md += ["", code_thr.read_text(encoding="utf-8").strip()]

# My classification from the agents' notes (the JSON has only a boolean `verified`): existence confirmed,
# but content or attribution was not checked against the source text by a tool.
PARTIAL = {"REF-03", "REF-18", "REF-20", "REF-28", "REF-29", "REF-30", "REF-35", "REF-44", "REF-46", "REF-47",
           "REF-54", "REF-63",
           # added after the phase-1 review (S8): notes say the content was not checked by a tool
           "REF-13", "REF-19", "REF-23", "REF-32", "REF-36", "REF-40", "REF-42", "REF-55", "REF-56", "REF-68",
           "REF-69"}
refs_md = ["| ID | Джерело | DOI | PMID | Статус | Що беремо | Примітка |", "|---|---|---|---|---|---|---|"]
for n in range(1, 70):
    rid = f"REF-{n:02d}"
    r = ref_by.get(rid)
    if r is None:
        refs_md.append(f"| {rid} | — | — | — | verify (не звірено) | — | — |")
        continue
    status = "verify" if not r.get("verified") else ("частково" if rid in PARTIAL else "підтверджено")
    refs_md.append(
        f"| {rid} | {esc(r.get('citation'))} | {esc(r.get('doi')) or '—'} | {esc(r.get('pmid')) or '—'} | "
        f"{status} | {esc(r.get('supports'))} | {esc(r.get('notes')) or '—'} |"
    )
n_full = sum(1 for r in refs if r.get("verified") and r["id"] not in PARTIAL)
n_part = sum(1 for r in refs if r.get("verified") and r["id"] in PARTIAL)
n_no = sum(1 for r in refs if not r.get("verified"))
refs_head = (f"Окремі агенти звірили всі 69 джерел: повністю підтверджено {n_full}, частково — {n_part}, "
             f"не підтверджено — {n_no}. DOI і PMID узято лише з результатів інструментів: PubMed, а для книг "
             "і статей поза PubMed — Crossref, DataCite і сторінки видавців; жодного ідентифікатора не дописано "
             "з пам'яті.\n\nАгенти позначали лише «підтверджено» чи ні. Поділ на «підтверджено» й «частково» — "
             "моя класифікація за їхніми примітками. «Частково» означає: існування й вихідні дані підтверджено, "
             "але зміст (наприклад, що класифікація є саме в цьому виданні) або атрибуцію інструмент за текстом "
             "джерела не перевірив — видно лише з анотації, вторинних джерел або зовсім ні. «verify» — "
             "першоджерело не підтверджено. Два твердження в колонці «Що беремо» й примітках агенти подали за "
             "загальновідомим описом, а не за текстом, який повернули інструменти: межа 3 мм між ступенями "
             "фуркації (REF-36) і опис стадій CS1–CS6 (REF-42). Обидва — verify; так позначено й у рядках карти "
             "(M54, M47). Розбіжності з поширеною атрибуцією — у примітках (наприклад, REF-03, REF-21, REF-30, "
             "REF-33).")

# ---------- assemble ----------
intro = (P1 / "intro.md").read_text(encoding="utf-8")
outro = (P1 / "outro.md").read_text(encoding="utf-8")
summary = (P1 / "threshold_summary.txt")
thr_oq = (P1 / "threshold_oq.md")
cnt = lambda st, tier=None: sum(1 for r in rows if r["status"] == st and (tier is None or r["tier"] == tier))
rep = {
    "{{N_ROWS}}": str(len(rows)),
    "{{N_ARCHIVE}}": str(len(lists["check_archive"])),
    "{{N_VERIFY}}": str(len(lists["verify"])),
    "{{N_NEW}}": str(cnt("нові дані")),
    "{{T1_TOTAL}}": str(sum(1 for r in rows if r["tier"] == "1")),
    "{{T1_EXISTS}}": str(cnt("є", "1")),
    "{{T1_CODE}}": str(cnt("код", "1")),
    "{{T1_RETRAIN}}": str(cnt("донавчання", "1")),
    "{{T1_NEW}}": str(cnt("нові дані", "1")),
    "{{SUMMARY_STATUS}}": (OUT / "summary_status.md").read_text(encoding="utf-8"),
    "{{SUMMARY_SPECIALTY}}": (OUT / "summary_specialty.md").read_text(encoding="utf-8"),
    "{{DATA_NEEDS}}": "\n".join(needs_md),
    "{{CHECK_ARCHIVE}}": "\n".join(arch),
    "{{OUT_OF_SCOPE}}": "\n".join(oos),
    "{{THRESHOLD_SUMMARY}}": summary.read_text(encoding="utf-8").strip() if summary.exists() else "**Пороги v0:** звірка триває (розділ 7).",
}
for h in ("H17", "H18", "H19", "H20", "H21", "H22", "H23"):
    rep["{{" + h + "}}"] = str(lists["hazard_hits"].get(h + "*", 0))
t1_spec = lambda sp: sum(1 for r in rows if r["tier"] == "1" and sp in r["specialties"].split(";"))
rep.update({
    "{{T1_66}}": str(t1_spec("6.6")),
    "{{T1_67}}": str(t1_spec("6.7")),
    "{{T1_610}}": str(t1_spec("6.10")),
    "{{T1_QA_CODE}}": compress(i for i in t1("код") if i.startswith("QA") and i != "QA12"),
    "{{N_REF_FULL}}": str(n_full),
    "{{N_REF_PART}}": str(n_part),
    "{{N_REF_NO}}": str(n_no),
    "{{N_CODE_THR}}": str(sum(1 for ln in (P1 / "code_thresholds.md").read_text(encoding="utf-8").splitlines()
                              if re.match(r"\| \d+ \|", ln))),
})
for key, fname, default in (("{{REVIEW_SCORE}}", "review_score.txt", "очікується"),
                            ("{{REVIEW_NOTE}}", "review_note.txt", "Огляд окремим агентом ще не завершено"),
                            ("{{REVIEW_SECTION}}", "review_section.md", "_Огляд окремим агентом ще не завершено._")):
    f = P1 / fname
    rep[key] = f.read_text(encoding="utf-8").strip() if f.exists() else default
rep["{{THRESHOLD_OQ}}"] = thr_oq.read_text(encoding="utf-8").strip() if thr_oq.exists() else ""

doc = intro
doc += ("\n## 6. Карта покриття\n\n"
        "Плоска версія — `coverage-map.csv`: ті самі рядки й поля. Відмінності від таблиць нижче:\n"
        "- у CSV є колонка `section`; у таблицях розділ задає підзаголовок;\n"
        "- у CSV є колонка `prompt_status` — статус за словником промту (§5): «код» там — «є» (розділ 2);\n"
        "- CSV записано в UTF-8 з BOM, щоб Excel правильно показав кирилицю. Інструменти без підтримки BOM "
        "прочитають першу колонку як `\\ufeffid` — читайте файл з кодуванням `utf-8-sig`.\n\n")
doc += (OUT / "map_tables.md").read_text(encoding="utf-8")
doc += "## 7. Пороги v0: звірка з першоджерелами\n\n" + "\n".join(thr_md) + "\n\n"
doc += "## 8. Бібліографія\n\n" + refs_head + "\n\n" + "\n".join(refs_md) + "\n\n"
doc += outro
tail = P1 / "tail.md"
if tail.exists():
    doc += "\n" + tail.read_text(encoding="utf-8")
for _ in range(2):          # inserted fragments may carry placeholders of their own
    for k, v in rep.items():
        doc = doc.replace(k, v)
left = re.findall(r"\{\{[A-Z0-9_]+\}\}", doc)
if left:
    errors.append(f"незаповнені місця: {sorted(set(left))}")

# every row ID mentioned in prose must exist
prose = intro + outro + ((P1 / "tail.md").read_text(encoding="utf-8") if tail.exists() else "")
for i in expand(prose):
    if i not in by_id:
        errors.append(f"проза: невідомий ID {i}")

if errors:
    print("ПОМИЛКИ:")
    for e in errors:
        print(" -", e)
    sys.exit(1)

DOCS.mkdir(parents=True, exist_ok=True)
(DOCS / "phase1-coverage.md").write_text(doc, encoding="utf-8")
shutil.copy(OUT / "coverage-map.csv", DOCS / "coverage-map.csv")
print("OK", len(doc), "символів;", "refs:", len(refs), "thresholds:", len(thr or []))
