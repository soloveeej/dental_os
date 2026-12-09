"""Assemble docs/ct-analysis/phase2-architecture.md from section fragments and generated tables, with checks.

Usage: python3 -I assemble_p2.py <p2 dir> <p1 dir> <research dir> <out docs dir> [--draft]
"""
import csv
import importlib.util
import io
import json
import re
import shutil
import sys
import zipfile
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

P2, P1, RES, OUT = (Path(a) for a in sys.argv[1:5])
DRAFT = "--draft" in sys.argv


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REQS_T = load(P2 / "requirements.py", "requirements").REQS
ROWS_T = load(P1 / "coverage_rows.py", "coverage_rows").ROWS
REASONS = load(P2 / "reasons.py", "reasons").REASONS
RF = ["id", "group", "title", "text", "release", "acceptance", "verify", "hazards", "rows", "source"]
CF = ["id", "section", "item", "specialties", "json_field", "metric", "hazards", "status", "tier", "confidence",
      "source", "note"]
reqs = [dict(zip(RF, t)) for t in REQS_T]
req_by = {r["id"]: r for r in reqs}
rows = [dict(zip(CF, t)) for t in ROWS_T]
row_by = {r["id"]: r for r in rows}
stats = json.loads((P2 / "out" / "req_stats.json").read_text(encoding="utf-8"))
ex_report = json.loads((P2 / "out" / "examples_report.json").read_text(encoding="utf-8"))
C = json.loads((RES / "research_p2_clinical.json").read_text(encoding="utf-8"))
T = json.loads((RES / "research_p2_tech.json").read_text(encoding="utf-8"))
c_by = {x["id"]: x for x in C}
t_by = {x["id"]: x for x in T}
schema = json.loads((P2 / "schemas" / "ct_result.v3.schema.json").read_text(encoding="utf-8"))

errors, warnings = [], []
ID_RE = re.compile(r"\b(QA|[SLMFPRXV])(\d{2,3})\b(?:\s*[–-]\s*(?:QA|[SLMFPRXV])?(\d{2,3})\b)?")


def expand(text):
    out = []
    for m in ID_RE.finditer(text):
        p, a, b = m.group(1), int(m.group(2)), m.group(3)
        width = len(m.group(2))
        if b is None:
            out.append(f"{p}{a:0{width}d}")
        else:
            out.extend(f"{p}{n:02d}" for n in range(a, int(b) + 1))
    return out


# ------------------------------------------------------------------ 2.4 reason table + schema check
pat = schema["$defs"]["reason_code"]["pattern"]
m1 = re.match(r"^\^\(([^)]*)\)\$\|\^\(([^)]*)\):", pat)
fixed_schema = set(m1.group(1).split("|"))
prefix_schema = {p + ":" for p in m1.group(2).split("|")}
dict_fixed = {k for k in REASONS if not k.endswith(":")}
dict_prefix = {k for k in REASONS if k.endswith(":")}
if fixed_schema != dict_fixed:
    errors.append(f"словник причин ≠ схема (коди): {sorted(fixed_schema ^ dict_fixed)}")
if prefix_schema != dict_prefix:
    errors.append(f"словник причин ≠ схема (префікси): {sorted(prefix_schema ^ dict_prefix)}")
reason_md = ["| Код | Коли вживається | Вимога | Текст у звіті (uk) | Текст у звіті (en) |", "|---|---|---|---|---|"]
for k, (when, req, uk, en) in REASONS.items():
    code = f"`{k}<суфікс>`" if k.endswith(":") else f"`{k}`"
    reason_md.append(f"| {code} | {when} | {req} | {uk} | {en} |")
REASON_TABLE = "\n".join(reason_md)

# ------------------------------------------------------------------ 6.2 summary + 6.3.. tables
GROUP_TITLES = OrderedDict()
for line in (P2 / "out" / "req_tables.md").read_text(encoding="utf-8").splitlines():
    m = re.match(r"^### 6\.(\d+) (.+)$", line)
    if m:
        GROUP_TITLES[int(m.group(1))] = m.group(2)
groups = list(stats["by_group"].keys())
summ = ["| Розділ | Група | Назва | v1 | v2 | дослідж. | Разом |", "|---|---|---|---|---|---|---|"]
for i, g in enumerate(groups):
    gr = [r for r in reqs if r["group"] == g]
    cnt = Counter(r["release"] for r in gr)
    summ.append(f"| 6.{i + 3} | {g} | {GROUP_TITLES[i + 3]} | {cnt.get('v1', 0)} | {cnt.get('v2', 0)} | "
                f"{cnt.get('дослідж.', 0)} | {len(gr)} |")
rel = Counter(r["release"] for r in reqs)
summ.append(f"| | | **Усього** | **{rel['v1']}** | **{rel['v2']}** | **{rel['дослідж.']}** | **{len(reqs)}** |")
haz = Counter(h for r in reqs for h in r["hazards"].split("; "))
hz = ", ".join(f"{h} — {haz[h]}" for h in sorted(haz, key=lambda x: (int(re.sub(r'\D', '', x)), x)))
trace = defaultdict(list)
for r in reqs:
    for i in expand(r["rows"]):
        trace[i].append(r["id"])
tier1 = [r["id"] for r in rows if r["tier"] == "1"]
t23 = [r["id"] for r in rows if r["tier"] in ("2", "3")]
t23_traced = [i for i in t23 if trace.get(i)]
REQ_SUMMARY = ("\n".join(summ) + "\n\n"
               f"Простежуваність, яку перевіряє скрипт збірки:\n"
               f"- **Tier 1:** усі {len(tier1)} рядків карти мають щонайменше одну вимогу v1.\n"
               f"- **Tier 2 і 3:** вимоги вже мають {len(t23_traced)} з {len(t23)} рядків. Для решти вимоги "
               f"з'являться в ТЗ v2.\n"
               f"- **Небезпеки** — скільки вимог посилається на кожну: {hz}.")
REQ_TABLES = (P2 / "out" / "req_tables.md").read_text(encoding="utf-8").strip()

# ------------------------------------------------------------------ 7.3 plugin table
PLUG = [("ORT", "orthodontics", "6.1"), ("IMP", "implant", "6.2"), ("SUR", "surgery", "6.4"),
        ("PER", "periodontics", "6.5"), ("AIR", "airway", "6.8"), ("RAD", "radiology", "6.9"),
        ("END", "endodontics", "6.3")]
pl = ["| Плагін | Напрямок | Рядки Tier 1 (v1) | Рядків Tier 2 у карті | Вимоги |", "|---|---|---|---|---|"]
for g, name, sp in PLUG:
    gr = [r for r in reqs if r["group"] == g]
    rr = sorted({i for r in gr for i in expand(r["rows"]) if row_by[i]["tier"] == "1"},
                key=lambda x: (re.sub(r"\d", "", x), int(re.sub(r"\D", "", x))))
    n2 = sum(1 for r in rows if r["tier"] == "2" and sp in r["specialties"].split(";"))
    span = gr[0]["id"] if len(gr) == 1 else f"{gr[0]['id']}–{gr[-1]['id']}"
    pl.append(f"| `{name}` | {sp} | {', '.join(rr)} | {n2} | {span} |")
PLUGIN_TABLE = "\n".join(pl)

# ------------------------------------------------------------------ 9.3 report table (rules)
SPN = {"6.1": "Ортодонтія", "6.2": "Імплантологія й ортопедія", "6.3": "Ендодонтія", "6.4": "Хірургія",
       "6.5": "Пародонтологія", "6.6": "Діти", "6.7": "СНЩС", "6.8": "Дихальні шляхи",
       "6.9": "Рентгенологічний опис", "6.10": "Суміжні", "усі": "усі розділи"}
CONF = {"виявляє": "виявляє", "підозрює": "підозрює", "не оцінює": "не оцінює"}
# reasons that a v1 requirement attaches to every coverage row it traces (review S1: from requirements, not notes)
REQ_REASONS = {
    "R-QA-08": ["`mixed_dentition`"], "R-FUS-06": ["`mixed_dentition`"], "R-QA-04": ["`orientation_unconfirmed`"],
    "R-LMK-01": ["`cej_not_found`"], "R-MIG-02": ["`cej_not_found`"], "R-FUS-02": ["`cej_not_found`"],
    "R-PER-01": ["`restoration_covers_cej`", "`cej_not_found`"],
    "R-MEAS-02": ["`below_resolution`"], "R-MIG-12": ["`below_resolution`"], "R-IMP-03": ["`below_resolution`"],
    "R-FUS-09": ["`below_resolution`"], "R-MIG-03": ["`below_resolution`", "`param_pending:…`"],
    "R-SUR-02": ["`below_resolution`", "`param_pending:…`"], "R-SUR-04": ["`below_resolution`", "`param_pending:…`"],
    "R-SEG-05": ["`no_class:mental_foramen`"],
    "R-GEN-03": ["`param_pending:…`"], "R-LMK-06": ["`param_pending:…`"], "R-SUR-01": ["`param_pending:…`"],
    "R-IMP-04": ["`param_pending:…`"], "R-ORT-03": ["`param_pending:…`"], "R-PER-02": ["`param_pending:…`"],
    "R-PER-03": ["`param_pending:…`"], "R-AIR-03": ["`param_pending:…`"], "R-MIG-11": ["`param_pending:…`"],
    "R-MIG-01": ["`param_pending:envelope_margin_mm`"],
    "R-FUS-04": ["`param_pending:envelope_margin_mm`", "`awaiting_review`", "`below_resolution`"],
    "R-END-01": ["`metal_artifact`"], "R-SEG-12": ["`metal_artifact`", "`low_confidence`", "`truncated`"],
    "R-LMK-07": ["`out_of_fov`"], "R-AIR-01": ["`truncated`", "`out_of_fov`"], "R-AIR-02": ["`truncated`"],
    "R-FUS-01": ["`low_confidence`"], "R-SEG-02": ["`low_confidence`"],
}
for rid in REQ_REASONS:
    if rid not in req_by:
        errors.append(f"REQ_REASONS: невідома вимога {rid}")
ORDER = ["`mixed_dentition`", "`orientation_unconfirmed`", "`no_class:primary_tooth`", "`cej_not_found`",
         "`restoration_covers_cej`", "`below_resolution`", "`no_class:mental_foramen`",
         "`param_pending:envelope_margin_mm`", "`param_pending:…`", "`awaiting_review`", "`metal_artifact`",
         "`truncated`", "`out_of_fov`", "`low_confidence`", "`ood:edentulous`", "`no_scan`", "`dependency:…`"]
trace_v1 = defaultdict(list)
for r in reqs:
    if r["release"] == "v1":
        for i in expand(r["rows"]):
            trace_v1[i].append(r["id"])
WEAK = {"S07", "S11", "S32", "S33"}          # weak classes with a separate training strategy (R-SEG-02)
WEAK_DEP = {"M05": "S32", "M63": "S07"}      # measurements that hang on a weak class
SCAN_ONLY = {"X01", "X02", "X03", "X04"}     # rows that exist only in the scan frame


def sp_names(r):
    return ", ".join(SPN.get(s, s) for s in r["specialties"].split(";"))


def ordered(reasons):
    seen, out = set(), []
    for x in reasons:
        if x not in seen:
            seen.add(x)
            out.append(x)
    if "`param_pending:envelope_margin_mm`" in seen:
        seen.discard("`param_pending:…`")   # the specific parameter is named, the generic one would repeat it
    known = [x for x in ORDER if x in seen]
    return known + [x for x in out if x not in ORDER]


def report_row(r):
    i, note, hz = r["id"], r["note"], r["hazards"]
    pre = "QA" if i.startswith("QA") else i[0]
    reasons = [x for rid in trace_v1.get(i, []) for x in REQ_REASONS.get(rid, [])]
    if "правило 3.6" in note or "QA10" in note:
        reasons.append("`mixed_dentition`")
    if "OQ9" in note or "H22*" in hz:
        reasons.append("`cej_not_found`")
    if "роздільності" in note:
        reasons.append("`below_resolution`")
    if "S60" in note and i != "S60":
        reasons.append("`no_class:mental_foramen`")
    if "обрізан" in note:
        reasons.append("`truncated`")
    if pre == "QA":
        sec = "1. Паспорт: QA й обмеження"
        show = "результат перевірки й обмеження людською мовою"
        if i == "QA16":
            sec, show = "5. Версії й хеші", "версії й sha256 моделей і конфігів, стан параметрів"
        elif i == "QA14":
            sec, show = "1. Паспорт", "показання й анамнез або порожнє поле"
        elif i == "QA15":
            sec, show = "1. Паспорт (аудит)", "DAP і CTDI — лише для аудиту"
        elif i in ("QA11", "QA12"):
            sec, show = "1. Паспорт", "знеособлений ID, хеш тому, стан знеособлення й defacing"
        QA_R = {"QA04": "`orientation_unconfirmed`: до підтвердження — жодного виходу з номером зуба й жодного "
                        "геометричного експорту",
                "QA05": "`metal_artifact` для уражених зубів і ділянок; доки поріг `pending` — зуби з коронкою, "
                        "імплантом чи пломбуванням каналу та їхні сусіди",
                "QA07": "`truncated`, `out_of_fov`", "QA08": "`out_of_fov` або `no_class:…`",
                "QA09": "`qa_limited:QA09`; доки таблиця не затверджена, діють кандидати з джерел і додається "
                        "`param_pending:…`",
                "QA10": "`mixed_dentition`: блок 3.6 для всіх виходів із номером зуба, зокрема при невизначеному "
                        "прикусі; персистентний тимчасовий зуб — `no_class:primary_tooth`",
                "QA11": "без ID і хешу вихід не пишеться (схема)",
                "QA12": "без defacing експорт за межі клініки заблоковано",
                "QA14": "— (порожнє поле, а не вигадане значення)", "QA15": "— (порожнє поле)",
                "QA16": "— (без версій і хешів вихід не пишеться)", "QA17": "`ood:device`",
                "QA18": "`modality_mdct`; невизначена модальність — `ood:modality`"}
        return f"| {i} | {r['item']} | {sec} | {show} | {QA_R.get(i, '`qa_rejected` або `qa_limited:…` для всього дослідження')} |"
    if pre == "S":
        sec = "2. Загальний опис; 3D у переглядачі"
        show = "структура є чи немає; позначка «на Sirona не валідовано»"
        if i in WEAK:
            show += "; слабкий клас моделі (окрема стратегія навчання)"
        if i == "S60":
            sec = "3. Імплантологія, хірургія; переглядач"
            show = "зона «не оцінено» біля ментального отвору; виміри, що її перетинають, — «не оцінено»"
            reasons = ["`no_class:mental_foramen` для вимірів у зоні"]
        elif i == "S22":
            show = "ділянки щелеп за визначеннями розділу 7.4"
        elif i == "S27":
            show = ("канал є чи немає; положення з σ уздовж каналу (R-SEG-12); позначка «на Sirona не валідовано»")
        reasons += ["`out_of_fov`", "`truncated`"]
    elif pre == "L":
        sec = "переглядач; у звіті — у методиці вимірів"
        show = "точка з методом визначення й σ"
        if i == "L14":
            show = "точка ЕЦМ і метод (`enamel`, `scan_margin`, `estimated` чи `doctor`) — у таблиці зубів"
        elif i == "L19":
            sec, show = "`ct.json` для `dental-ceph` (розділ 4.8)", "`axis_ceph` зі статусом"
        elif i == "L20":
            sec = "файл для планувальника; у звіті — методика"
            show = "оцінка з формулою й статусом параметра: доки частки кореня `pending` — «обмежено»"
        elif i in ("L05", "L07"):
            sec = "`ct.json` для `dental-ceph`; переглядач"
        elif i == "L24":
            show = ("оклюзійна площина й дуга кожної щелепи, зубна середня лінія, серединна сагітальна площина: "
                    "з чого побудовано й RMS")
            reasons += ["`mixed_dentition`", "`orientation_unconfirmed`", "`ood:edentulous`"]
        reasons += ["`low_confidence`", "`out_of_fov`"]
    elif pre == "M":
        if i in ("M109", "M110", "M111"):
            sec = "3. Кожна таблиця вимірів"
            show = {"M109": "інтервал або «не оцінено» з причиною", "M110": "система відліку й крок вокселя (у методиці)",
                    "M111": "референс за віком і статтю або «референсу немає»"}[i]
            reasons = ["—"]
        else:
            sec = f"3. {sp_names(r)}"
            show = "значення, 95 % інтервал, референс або «референсу немає», джерело визначення"
            if "`param_pending:…`" in reasons and i not in ("M31",):
                show += "; прапорець чи клас — у «не оцінено», доки поріг не затверджено"
            if i in ("M70", "M71", "M116", "M72", "M80"):
                show = ("вимір, з якого випливає клас чи відношення (значення з інтервалом); клас чи відношення — "
                        "`verdict` лише після затвердження меж, до того — у «не оцінено»")
            elif i == "M114":
                show = ("позиція каналу (щічна, язикова, нижня, міжкоренева) як категорія; кількість коренів у контакті — "
                        "після затвердження межі «контакту»")
            elif i == "M42":
                show = "положення (щічно чи піднебінно) як категорія; глибина й нахил — значення з інтервалом"
            elif i == "M115":
                show = "поріг сірого (`grey_norm`, не HU) і метод його вибору — параметр виходу поруч з об'ємом і mCSA"
            elif i == "M31":
                show = ("«запас» = нижня межа інтервалу товщини − запас (A46), як і межа для планувальника; 0 — «запасу немає»; "
                        "лише після затвердження запасу й перевірки зуба, до того — у «не оцінено»")
            elif i == "M30":
                show += "; рівні від гребеня й, паралельно, від ЕЦМ"
                reasons += ["`cej_not_found`"]
            if i in ("M70", "M71", "M116"):
                show += "; позначка «2D-класифікація»"
            if i in WEAK_DEP:
                show += f"; позначка «слабкий клас моделі» ({WEAK_DEP[i]})"
                reasons += ["`low_confidence`"]
            reasons = reasons or ["`dependency:…`"]
    elif pre == "F":
        sec = f"4. Знахідки ({sp_names(r)})"
        show = (f"рівень довіри «{CONF.get(r['confidence'], r['confidence'])}», значущість, "
                f"зрізи-докази з R/L і масштабом, «розгляньте…»")
        if i in ("F02", "F08", "F09", "F10", "F11", "F21"):
            reasons.append("`param_pending:…`")
            show = ("до затвердження критеріїв — лише рядок у «не оцінено»; після — "
                    f"«{CONF.get(r['confidence'], r['confidence'])}» зі зрізами-доказами")
        if i == "F01":
            sec, show = "2. Загальний опис", "зубна формула FDI: наявні й відсутні; калібрована ймовірність (знахідка моделі)"
        elif i == "F05":
            show += "; калібрована ймовірність (знахідка моделі)"
        if i == "F24":
            sec, show = "5. Не оцінено", "перелік того, чого модель не бачить (патологія поза класами)"
            reasons = ["— (розділ є в кожному звіті)"]
        reasons = reasons or ["`dependency:…`", "`metal_artifact`"]
    elif pre == "X":
        if i in ("X10", "X11"):
            sec, show = "експорт DICOM", "файли SEG чи SR/KOS; тест сторони"
            if i == "X10":
                show += "; номери зубів — лише без блоку 3.6 і з узгодженою орієнтацією"
                reasons += ["`mixed_dentition`", "`orientation_unconfirmed`"]
        elif i in ("X13", "X15"):
            sec, show = "звіт", "HTML і PDF, uk і en, паспорт, «не оцінено», версії, підпис"
        elif i == "X14":
            sec, show = "5. Статуси", "статус перевірки кожного об'єкта й версія звіту"
        else:
            sec = "файли для планувальника; у паспорті — якість злиття"
            show = {
                "X01": "медіана й 95-й перцентиль похибки злиття для кожної щелепи",
                "X02": "перенумерація зі скану; розбіжність — попередження, зуби щелепи «обмежено»",
                "X03": "STL «коронка зі скану + корінь із КПКТ»; межа — з методом ЕЦМ",
                "X04": "файл у системі скану й STL; при блоці 3.6 чи непідтвердженій орієнтації — лише статус",
                "X05": ("карта товщини вестибулярної й оральної пластинок уздовж кореня та STL кісткової оболонки "
                        "(обидві системи); кожне значення — зі статусом та інтервалом"),
                "X06": "межі переміщень — лише після затвердження запасу й для перевірених зубів; до того `null`",
                "X07": "центр опору — модельна оцінка з формулою; доки частки кореня `pending` — «обмежено»",
            }.get(i, "файли v2 і STL")
            if i in ("X05", "X06", "X07"):
                sec = "файли для планувальника (обидві системи координат)"
            if i == "X04":
                reasons += ["`mixed_dentition`", "`orientation_unconfirmed`"]
            if i in SCAN_ONLY:
                reasons += ["`no_scan`"]
        reasons = reasons or ["—"]
    elif pre == "V":
        sec, show = "переглядач", "функція переглядача"
        if i == "V02":
            show = "панорама лише для навігації, без вимірів (R-REV-08)"
        reasons = reasons or ["—"]
    else:
        sec, show = "—", "—"
    return f"| {i} | {r['item']} | {sec} | {show} | {', '.join(ordered(reasons))} |"


GENERAL_ROW = ("| усі | Причини, що діють для кожного рядка | усі розділи | — | у клінічному режимі до калібрування — "
               "`uncertainty_uncalibrated` для кожного числа й знахідки моделі; `dependency:…`, `metal_artifact`, "
               "`out_of_fov`, `truncated`, `low_confidence`, `ood:…`, `qa_limited:…`, `review_rejected`; для всього з "
               "номером зуба — `mixed_dentition` (блок 3.6); для всього з номером зуба чи стороною (лівий чи правий канал, "
               "пазуха, Go, Co) — `orientation_unconfirmed`; захисний параметр на `pending` додає `param_pending:…` |")
rep = ["| Рядок | Пункт | Розділ звіту | Що показує | Якщо не оцінено — причина (не вичерпно) |", "|---|---|---|---|---|",
       GENERAL_ROW]
for r in rows:
    if r["tier"] == "1":
        rep.append(report_row(r))
REPORT_TABLE = "\n".join(rep)
# every reason code shown in the table must exist in the dictionary
NON_REASON = {"enamel", "scan_margin", "estimated", "doctor", "pending", "verdict", "null", "axis_ceph", "grey_norm",
              "dental-ceph", "ct.json"}
for tok in sorted(set(re.findall(r"`([^`]+)`", REPORT_TABLE))):
    key = tok.split(":")[0] + ":" if ":" in tok else tok
    if key not in REASONS and tok not in NON_REASON:
        errors.append(f"9.3: «{tok}» немає в словнику причин")

# ------------------------------------------------------------------ 5.7 examples table
ex = ["| Файл | Схема | Очікування | Результат | Правило |", "|---|---|---|---|---|"]
for e in ex_report:
    exp = "проходить" if e["expect"] == "valid" else "падає в " + (e["expect"].split(" at ")[-1])
    res = ("так" if e["ok"] else "НІ")
    ex.append(f"| `{e['file']}` | `{e['schema']}` | {exp} | {res} | {e.get('rule', '—')} |")
n_pos = sum(1 for e in ex_report if e["expect"] == "valid")
n_neg = len(ex_report) - n_pos
if not all(e["ok"] for e in ex_report):
    errors.append("не всі приклади поводяться як очікується")
EXAMPLES_TABLE = "\n".join(ex)

# ------------------------------------------------------------------ assemble
frags = ["s00_02.md", "s03_04.md", "s05.md", "s06_08.md", "s09_12.md", "s13_18.md"]
doc = "\n\n".join((P2 / "sections" / f).read_text(encoding="utf-8").strip() for f in frags) + "\n"
review_path = P2 / "review_section.md"
REVIEW = review_path.read_text(encoding="utf-8").strip() if review_path.exists() else "{{REVIEW_PENDING}}"
selfcheck_path = P2 / "self_check.md"
SELF_CHECK = selfcheck_path.read_text(encoding="utf-8").strip() if selfcheck_path.exists() else "{{SELF_PENDING}}"

def plural(n, one, few, many):
    n10, n100 = n % 10, n % 100
    if n10 == 1 and n100 != 11:
        return one
    if 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        return few
    return many


review_meta_path = P2 / "review_meta.json"
review_meta = json.loads(review_meta_path.read_text(encoding="utf-8")) if review_meta_path.exists() else {}
vals = {
    "REQ_PHRASE": f"{len(reqs)} {plural(len(reqs), 'вимога', 'вимоги', 'вимог')}",
    "EX_PHRASE": f"{n_pos} {plural(n_pos, 'позитивний', 'позитивні', 'позитивних')} і {n_neg} "
                 f"{plural(n_neg, 'негативний приклад', 'негативні приклади', 'негативних прикладів')}",
    "C_PHRASE": f"{len(C)} {plural(len(C), 'джерело', 'джерела', 'джерел')}",
    "T_PHRASE": f"{len(T)} {plural(len(T), 'джерело', 'джерела', 'джерел')}",
    "REVIEW_SCORE": review_meta.get("score", "{{REVIEW_SCORE}}"),
    "REVIEW_NOTE": review_meta.get("note", "{{REVIEW_NOTE}}"),
    "N_REQ": str(len(reqs)), "N_V1": str(rel["v1"]), "N_V2": str(rel["v2"]), "N_RES": str(rel["дослідж."]),
    "N_T1": str(len(tier1)), "N_ROWS": str(len(rows)), "N_EX_POS": str(n_pos), "N_EX_NEG": str(n_neg),
    "N_C": f"{len(C):02d}", "N_C_OK": str(sum(1 for x in C if x["verified"])),
    "N_T": f"{len(T):02d}", "N_T_OK": str(sum(1 for x in T if x["verified"])),
    "N_T23": str(len(t23)), "N_T23_TR": str(len(t23_traced)),
    "REASON_TABLE": REASON_TABLE, "REQ_SUMMARY": REQ_SUMMARY, "REQ_TABLES": REQ_TABLES,
    "PLUGIN_TABLE": PLUGIN_TABLE, "REPORT_TABLE": REPORT_TABLE, "EXAMPLES_TABLE": EXAMPLES_TABLE,
    "SELF_CHECK": SELF_CHECK, "REVIEW": REVIEW,
}
for _ in range(3):
    for k, v in vals.items():
        doc = doc.replace("{{" + k + "}}", v)


# ------------------------------------------------------------------ sources (need the doc for "where used")
def section_index(text):
    idx, cur = [], "0"
    for ln, line in enumerate(text.splitlines()):
        m = re.match(r"^#{2,3} (\d+(?:\.\d+)?)[. ]", line)
        if m:
            cur = m.group(1)
        idx.append(cur)
    return idx


def where_used(text, prefix, ids):
    lines = text.splitlines()
    sec = section_index(text)
    used = defaultdict(set)
    rng = re.compile(r"(?<![A-Za-z\-])" + prefix + r"-(\d{2})(?:\s*[–-]\s*(?:" + prefix + r"-)?(\d{2}))?")
    for ln, line in enumerate(lines):
        if sec[ln].startswith("16") or sec[ln].split(".")[0] == "0":
            continue  # the summary ranges in 0.2 and the source tables themselves are not uses
        for m in rng.finditer(line):
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            for n in range(a, b + 1):
                used[f"{prefix}-{n:02d}"].add(sec[ln])
    return used


def sec_key(s):
    return tuple(int(x) for x in s.split("."))


QTOPIC_C = {1: "крок вокселя й поле зору", 2: "рівні ширини гребеня", 3: "сітка піднебіння",
            4: "поріг для дихальних шляхів"}
QTOPIC_T = {1: "переглядач", 2: "профілі IHE", 3: "бібліотеки DICOM", 4: "Orthanc", 5: "FHIR",
            6: "defacing", 7: "конформні інтервали", 8: "SBOM і кібербезпека"}
used_c = where_used(doc, "C", c_by)
used_t = where_used(doc, "T", t_by)
sc = ["| ID | Джерело | DOI / PMID | Тема | Перевірено | Де використано |", "|---|---|---|---|---|---|"]
for x in C:
    ids = " / ".join(v for v in (f"doi:{x['doi']}" if x["doi"] else "", f"PMID {x['pmid']}" if x["pmid"] else "") if v) or "—"
    w = ", ".join(sorted(used_c.get(x["id"], []), key=sec_key)) or "—"
    sc.append(f"| {x['id']} | {x['citation'].replace('|', '/')} | {ids} | {QTOPIC_C[x['question']]} | "
              f"{'так' if x['verified'] else 'ні'} | {w} |")
st = ["| ID | Тема | Що перевірялось (мовою джерела) | Джерело | Перевірено | Де використано |", "|---|---|---|---|---|---|"]
for x in T:
    w = ", ".join(sorted(used_t.get(x["id"], []), key=sec_key)) or "—"
    st.append(f"| {x['id']} | {QTOPIC_T[x['question']]} | {x['topic']} | <{x['url']}> | "
              f"{'так' if x['verified'] else 'ні'} | {w} |")
doc_pre_sources = doc
doc = doc.replace("{{SOURCES_C}}", "\n".join(sc)).replace("{{SOURCES_T}}", "\n".join(st))

# ------------------------------------------------------------------ checks
left = re.findall(r"\{\{[A-Z0-9_]+\}\}", doc)
if left and not DRAFT:
    errors.append(f"незаповнені місця: {sorted(set(left))}")
elif left:
    warnings.append(f"незаповнені місця (чернетка): {sorted(set(left))}")
# requirement IDs
for rid in set(re.findall(r"\bR-[A-Z]+-\d{2}\b", doc)):
    if rid not in req_by:
        errors.append(f"невідома вимога {rid}")
for g in set(re.findall(r"\bR-([A-Z]+)\b(?!-)", doc)):
    if g not in stats["by_group"]:
        errors.append(f"невідома група вимог R-{g}")
# C / T ids
for pre, base in (("C", c_by), ("T", t_by)):
    for m in re.finditer(r"(?<![A-Za-z\-])" + pre + r"-(\d{2})(?:\s*[–-]\s*(?:" + pre + r"-)?(\d{2}))?", doc):
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        for n in range(a, b + 1):
            if f"{pre}-{n:02d}" not in base:
                errors.append(f"невідоме джерело {pre}-{n:02d}")
unused = [x for x in list(c_by) + list(t_by) if not (used_c.get(x) or used_t.get(x))]
if unused:
    warnings.append(f"джерела, на які текст не посилається: {unused}")
# coverage-row ids (outside code blocks and the generated requirement tables are also checked)
text_no_code = re.sub(r"```.*?```", "", doc_pre_sources, flags=re.S)  # citations carry page numbers like S74
bad_rows = sorted({i for i in expand(text_no_code) if i not in row_by})
if bad_rows:
    errors.append(f"невідомі рядки карти: {bad_rows}")
# hazards
for h in set(re.findall(r"\bH\d{2}\*?", doc)):
    n = int(h[1:3])
    if not (1 <= n <= 16 and not h.endswith("*")) and not (17 <= n <= 23 and h.endswith("*")):
        errors.append(f"невідома небезпека {h}")
# assumptions and open questions
for a in set(re.findall(r"\bA(\d{1,2})\b", doc)):
    if not 1 <= int(a) <= 46:
        errors.append(f"невідоме припущення A{a}")
for q in set(re.findall(r"\bOQ(\d{1,2})\b", doc)):
    if not 1 <= int(q) <= 24:
        errors.append(f"невідоме відкрите питання OQ{q}")
# internal section references
heads = set()
for line in doc.splitlines():
    m = re.match(r"^#{2,3} (\d+(?:\.\d+)?)[. ]", line)
    if m:
        heads.add(m.group(1))
for m in re.finditer(r"розділ[а-яіїє]*\s+((?:\d+(?:\.\d+)?)(?:(?:,\s*|\s+і\s+|–)\d+(?:\.\d+)?)*)", text_no_code):
    ctx_before = text_no_code[max(0, m.start() - 25):m.start()]
    ctx_after = text_no_code[m.end():m.end() + 14]
    if re.search(r"фаз[аиіу]\s*[01]|фази\s*[01]", ctx_before + " " + ctx_after) or "промту" in ctx_after \
            or "ПРОМТ" in ctx_before:
        continue
    for ref in re.split(r",\s*|\s+і\s+|–", m.group(1)):
        if ref and ref not in heads:
            warnings.append(f"посилання на розділ {ref}: «…{ctx_before[-20:]}{m.group(0)}{ctx_after}…»")
# numbers in acceptance criteria without a source tag are already checked in build_p2.py
if stats.get("warnings"):
    warnings.extend(stats["warnings"])

print(json.dumps({"chars": len(doc), "requirements": len(reqs), "examples": [n_pos, n_neg],
                  "tier23_traced": [len(t23_traced), len(t23)]}, ensure_ascii=False))
for w in warnings:
    print("WARN:", w)
if errors:
    print("ПОМИЛКИ:")
    for e in errors:
        print(" -", e)
    sys.exit(1)

# ------------------------------------------------------------------ write
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "phase2-architecture.md").write_text(doc, encoding="utf-8")
shutil.copy(P2 / "out" / "requirements.csv", OUT / "phase2-requirements.csv")
shutil.copy(P2 / "out" / "traceability.csv", OUT / "phase2-traceability.csv")
with zipfile.ZipFile(OUT / "phase2-schemas.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted((P2 / "schemas").glob("*.json")):
        z.write(p, f"schemas/{p.name}")
    for p in sorted((P2 / "examples").rglob("*.json")):
        z.write(p, f"examples/{p.relative_to(P2 / 'examples')}")
    z.write(P2 / "examples.py", "examples.py")
    z.write(P2 / "make_schemas.py", "make_schemas.py")
    z.write(P2 / "reasons.py", "reasons.py")
    z.write(P1 / "coverage_rows.py", "coverage_rows.py")
    z.writestr("README.md", "# dental-ct: схеми фази 2\n\n"
               "- `schemas/` — `ct_result.v3`, `planner_export.v2`, `run_manifest.v1` (JSON Schema draft 2020-12).\n"
               "- `examples/` — позитивні приклади; `examples/negative/` — негативні.\n"
               "- `make_schemas.py` будує схеми зі словника причин (`reasons.py`) і карти покриття фази 1 "
               "(`coverage_rows.py`): `python3 -I make_schemas.py . .`\n"
               "- `examples.py` будує приклади й перевіряє їх: `python3 -I examples.py .` "
               "(потрібні jsonschema ≥ 4.18 і referencing).\n\n"
               "Позитивні приклади мають проходити, негативні — падати в очікуваному місці (JSON-шлях). "
               "Значення синтетичні й лише показують структуру.\n")
print("written", OUT / "phase2-architecture.md")
