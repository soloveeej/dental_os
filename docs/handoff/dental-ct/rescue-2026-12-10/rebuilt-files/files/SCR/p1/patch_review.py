"""Apply the phase-1 review fixes (review-phase1.md) to the coverage rows.

Reads coverage_rows.orig.py (created on first run from coverage_rows.py) and
writes coverage_rows.py, so the patch can be re-run from the same baseline.
"""
import importlib.util
import shutil
from pathlib import Path

HERE = Path(__file__).parent
ORIG = HERE / "coverage_rows.orig.py"
DST = HERE / "coverage_rows.py"
if not ORIG.exists():
    shutil.copy(DST, ORIG)

spec = importlib.util.spec_from_file_location("coverage_rows_orig", ORIG)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
F = ["id", "section", "item", "specialties", "json_field", "metric", "hazards",
     "status", "tier", "confidence", "source", "note"]
rows = [dict(zip(F, t)) for t in mod.ROWS]
by = {r["id"]: r for r in rows}


def add_haz(rid, *hs):
    cur = by[rid]["hazards"].split(";")
    for h in hs:
        if h not in cur:
            cur.append(h)
    by[rid]["hazards"] = ";".join(cur)


def drop_haz(rid, h):
    by[rid]["hazards"] = ";".join(x for x in by[rid]["hazards"].split(";") if x != h)


def add_note(rid, text):
    n = by[rid]["note"]
    by[rid]["note"] = text[0].upper() + text[1:] if n == "—" else f"{n}; {text}"


def set_(rid, **kw):
    for k, v in kw.items():
        assert k in F, k
        by[rid][k] = v


def add_spec(rid, s):
    cur = by[rid]["specialties"].split(";")
    if s not in cur:
        cur.append(s)
    by[rid]["specialties"] = ";".join(cur)


def prefix(i):
    return "QA" if i.startswith("QA") else i[0]


def append_row(*vals):
    """Append a new row at the end of its ID-prefix group (keeps IDs monotonic)."""
    row = dict(zip(F, vals))
    assert len(vals) == len(F), row["id"]
    assert row["id"] not in by, row["id"]
    last = max(k for k, r in enumerate(rows) if prefix(r["id"]) == prefix(row["id"]))
    rows.insert(last + 1, row)
    by[row["id"]] = row


MIXED = "при змінному прикусі — не оцінено (QA10, правило 3.6)"
SIRONA = "на Sirona не валідовано"

# ---------------- B1: fallback CEJ (hypothesis; all CEJ-dependent outputs) ----------------
set_("S05", note="ЕЦМ — падіння сірого, інакше гребінь + 1,5 мм: 1,5 мм — confirm_by_clinician (розділ 7, п. 2); "
                 "якщо ЕЦМ запасний — «не визначено (ЕЦМ не знайдено)», а не межа; від якого гребеня рахується "
                 "запасний ЕЦМ — звірити з кодом (OQ9)")
set_("L14", note="Евристика; запасний ЕЦМ (гребінь + 1,5 мм) — confirm_by_clinician (розділ 7, п. 2); запасну точку "
                 "позначати, а не подавати як знайдену; від якого гребеня — звірити з кодом (OQ9)")
add_note("M27", "довжина коронки й співвідношення від запасного ЕЦМ — «не визначено» (OQ9)")
add_note("M51", "від запасного ЕЦМ — «не визначено», а не 1,5 мм за побудовою (OQ9)")
add_note("M52", "від запасного ЕЦМ — «не визначено» (OQ9)")
set_("F08", note="Лише «підозра»; 2,5 + 1,5 мм джерела не мають (частіше > 2 мм від ЕЦМ) — confirm_by_clinician; "
                 "із запасним ЕЦМ критерій, імовірно, замкнений — «не визначено» (розділ 7, пп. 2 і 4; звірити з кодом); "
                 "прапорець вимкнено (Q8 а), вимір лишається")
add_note("M30", "відлік від запасного ЕЦМ — «не визначено» (OQ9)")
for rid in ("S05", "L14", "M27", "M30", "M51", "M52", "F08"):
    add_haz(rid, "H10", "H22*")

# ---------------- B2: H03/H04 on planner export; rule 3.6 on per-tooth rows ----------------
for rid in ("X05", "X06", "X07"):
    add_haz(rid, "H04")
for rid in ("X01", "X03", "X04", "X05", "X06", "X07"):
    add_haz(rid, "H03")
PER_TOOTH = ["M22", "M27", "M28", "M29", "M30", "M31", "M32", "M33", "M51", "M52", "M56", "M63",
             "M70", "M71", "M72", "F06", "F08", "F09", "L14", "L15", "L18", "L20"]
for rid in PER_TOOTH:
    add_haz(rid, "H03", "H13")
    add_note(rid, MIXED)

# ---------------- B3: mental-foramen «not assessed» zone as its own Tier-1 row ----------------
append_row("S60", "5.1", "Зона «не оцінено» для ментального отвору й передньої петлі (без класу)", "6.2;6.3;6.4",
           "canals.mental_zone[side]", "QA", "H01;H02;H03", "код", "1", "н/з", "розбіжність 4 фази 0; OQ1",
           "Межі — за номерами зубів FDI і переднім кінцем класу каналу (S27) із запасом — confirm_by_clinician (OQ1); "
           "метрика — частка еталонних ментальних отворів, що потрапили в зону (поріг — confirm_by_clinician); "
           "якщо нумерацію заблоковано (QA10), межі визначає фаза 2")
set_("S29", tier="2", note="Клас — лише за згодою на розмітку (9.1); у v1 — лише через зону S60")
set_("S31", tier="2", note="Як S29: у v1 — лише через зону S60")
set_("M04", tier="2", note="До класу — «не оцінено» в зоні S60")
add_note("M03", "у зоні S60 — «не оцінено»")
add_note("M10", "у зоні S60 — «не оцінено»")

# ---------------- S1: one rule for «є» ----------------
set_("M01", note="За планом v1 — звірити з архівом")
set_("M02", note="За планом v1 — звірити з архівом; рівні вимірювання — фаза 2 (OQ3)")
add_note("M10", "за планом v1 — звірити з архівом")
add_note("M27", "за планом v1 — звірити з архівом")
set_("M28", item="Ангуляція й торк зуба відносно оклюзійної площини; паралельність коренів")
add_note("M28", "паралельність коренів — за планом v1, звірити з архівом")
set_("M42", status="є", source="ПЛАН", note="За планом v1 (ретиновані зуби: положення, нахил, глибина) — звірити з архівом")
set_("M72", item="Третій моляр: мінімальна відстань коренів до каналу", status="є", source="ПЛАН",
     json_field="third_molars[].ian_min_distance_mm", metric="MEAS",
     note="За планом v1 — звірити з архівом; " + MIXED)
append_row("M114", "5.3", "Третій моляр і канал: контакт, позиція каналу (щічна, язикова, нижня, міжкоренева), "
           "кількість коренів у контакті", "6.4", "third_molars[].ian_relation", "MEAS;CLS", "H01;H03;H13", "код", "1",
           "н/з", "ПРОМТ §6.4", "Пряма 3D-оцінка; " + MIXED)
set_("M84", status="є", source="ПЛАН",
     note="За планом v1 — звірити з архівом; поріг сірого — явний параметр виходу; повторюваність — у валідації")
set_("M85", status="є", source="ПЛАН", note="За планом v1 — звірити з архівом")
set_("F02", status="є", source="ПЛАН", note="За планом v1 (ретиновані зуби) — звірити з архівом")
set_("X07", status="код", source="ПРОМТ §5.6",
     note="Центр опору рахується (L20, СТАН); передачі в планувальник ні стан, ні план не описують; "
          "числа — confirm_by_clinician (розділ 7, п. 10)")
set_("V04", status="код", note="STL є (СТАН); 3D у переглядачі — код (переглядач — Q12)")
set_("V06", status="код", source="ПРОМТ §11; ПЛАН",
     note="У звіті v0 — лише зрізи через зуби (ПЛАН); зрізів-доказів для кожної знахідки немає")
set_("X13", item="Звіт HTML українською зі зрізами через зуби (v0)", json_field="report.html", source="СТАН; ПЛАН",
     note="Решта вимог до звіту — X15")
append_row("X15", "5.6", "Звіт: PDF, англійська версія, паспорт дослідження, розділ «не оцінено», версії й підпис",
           "усі", "report.pdf; report.passport; report.not_assessed", "REP", "H15", "код", "1", "н/з", "ПРОМТ §11",
           "Статуси перевірки — X14")
set_("S45", item="Глотка — один клас TF3", note="Поріг сірого — явний параметр")
append_row("S61", "5.1", "Відділи глотки: носо-, рото- й гортаноглотка до надгортанника", "6.8", "airway.segments[]",
           "SEG", "H19*", "нові дані", "2", "н/з", "ПРОМТ §5.1", "Межі — за орієнтирами L22 (нові дані)")
add_note("L18", "центроїди коронки й кореня у файлі стану не згадані — звірити з архівом")
set_("S13", item="Пломбування кореневих каналів",
     note="Евристика v0 (для ознаки no_pulp); біля металу — «обмежений»")
set_("S10", item="Пломби, вкладки, штифти", json_field="teeth[].restorations[type=filling або inlay або post]",
     note="Класів немає в TF3; чи потрапляють металеві пломби й штифти в клас коронки — звірити")

# ---------------- S2: dependencies ----------------
set_("M05", note="Залежить від слабкого класу S32 (донавчання)")
add_note("M56", "контактний пункт — L17 (код); як його знаходить v0 — звірити")

# ---------------- S3: pulp is a weak class ----------------
set_("S07", status="донавчання",
     note="Пульпа 26 — 0,62 у першому тренуванні (A2); промт §8 називає пульпу серед слабких класів; від S07 залежать M63 і F07")
add_note("M63", "залежить від S07 (донавчання); у Tier 1, бо є у v0 — Q3 а цього не називає (assumption)")

# ---------------- S4: domain shift ToothFairy → Sirona; MDCT ----------------
append_row("QA17", "4", "Нормалізація сірого за профілем апарата й histogram matching до еталону HU-наборів", "усі",
           "qa.intensity_profile", "QA;SEG", "H09;H14;H23*", "код", "1", "н/з", "СТАН; ПРОМТ §4",
           "Лінійне зведення до HU-еталону TF є (СТАН); профілів апаратів і histogram matching немає; "
           "модель навчено лише на ToothFairy — придатність для Sirona покаже валідація (фази 4 і 6)")
append_row("QA18", "4", "Розпізнавання МСКТ: Modality, нахил гентрі, справжні HU; позначка «обмежений»", "усі",
           "qa.modality", "QA", "H05;H09;H19*;H23*", "код", "1", "н/з", "ПРОМТ §4; A21 фази 0",
           "У v1 МСКТ — лише QA з позначкою «обмежений», без claims (A21); порівняння КПКТ і МСКТ для дихальних шляхів недійсне")
append_row("S63", "5.1", "Сегментація й виміри на МСКТ (справжні HU)", "усі", "study.mdct_analysis", "SEG;MEAS",
           "H09;H23*", "нові дані", "3", "н/з", "ПРОМТ §1; Q3 а",
           "У дозволених наборах МСКТ немає (A21); Tier 3 — лише дослідження")
add_haz("QA09", "H23*")
for r in rows:
    if r["section"] == "5.1" and r["status"] in ("є", "донавчання") and \
            ({"SEG", "SEG-S"} & set(r["metric"].split(";"))) and SIRONA not in r["note"]:
        add_note(r["id"], SIRONA)

# ---------------- S6: items of section 6 missing from the map ----------------
append_row("F25", "5.4", "Травма зубів за Andreasen: вивихи, переломи кореня й альвеоли; стан зачатків у дітей",
           "6.3;6.6;6.10", "findings[type=dental_trauma]", "DET;CLS", "H11;H13", "нові дані", "3", "не оцінює",
           "REF-27", "Горизонтальні переломи кореня — тут; вертикальні — F17")
append_row("F26", "5.4", "Пазухи: поліпи, ретенційні кісти, антроліти, гіперденсне грибкове тіло, рівень рідини",
           "6.4;6.9", "findings[type=sinus_other]", "DET", "H11;H18*", "нові дані", "2", "не оцінює", "ПРОМТ §6.4",
           "Разом із моделлю патології; слизова — лише межа з повітрям чи кісткою (правило 3.5)")
append_row("M112", "5.3", "Протетично орієнтоване положення імплантата: вісь коронки зі скану", "6.2",
           "implant_sites[].prosthetic_axis", "MEAS", "H03;H04", "код", "2", "н/з", "ПРОМТ §6.2",
           "Потрібні злиття (X01) і віртуальна коронка; без вердиктів (Q7 а)")
append_row("M113", "5.3", "Стадіювання пародонтиту за World Workshop 2017 — рентгенологічна складова", "6.5",
           "periodontal.staging", "CLS", "H10;H13;H21*", "код", "2", "н/з", "REF-37",
           "Від RBL (M52); потрібні клінічні дані, грейд — вік (A12); критерії для 2D — на КПКТ лише наближення")
set_("F23", item="Випадкові знахідки: шийний відділ хребта, основа черепа й гіпофізарна ямка, кальцинати сонних артерій, порожнина Stafne")
set_("M79", item="Переломи (AO CMF, Loukota, Spiessl–Schroll, Le Fort, Zingg): лінія й зміщення; дно орбіти — лише якщо в полі зору",
     json_field="fractures[].classification")
add_note("QA15", "для дітей — контекст низькодозових протоколів ALADAIP і DIMITRA (ПРОМТ §6.6; джерело — verify)")
set_("QA13", item="Стан під час зйомки: прикус, положення нижньої щелепи й язика, фаза дихання, носовий цикл, положення пацієнта (PatientPosition)")
set_("M50", item="Ортогнатичне планування: лінії остеотомій, кістка вздовж ліній, сегменти, прогноз м'яких тканин; дистракція й кісткові пластики")
set_("M26", item="Експорт осей і положень імплантатів для хірургічного шаблона (STL + JSON); злиття для навігованої хірургії")

# ---------------- S7: tiers vs Q3 a; specialties ----------------
set_("M97", tier="2", note="Не доказ; лише з віковими референсами й похибкою методу (Q3 а — Tier 2)")
set_("S33", item="Язиковий канал", note="Клас TF3: 0,71 (A2); " + SIRONA)
append_row("S62", "5.1", "Серединний і латеральні язикові отвори", "6.2;6.4", "canals.lingual_foramina[]", "LMK;DET",
           "H17*", "нові дані", "2", "не оцінює", "ПРОМТ §6.4", "Окремо не розмічено; серединний — біля кінця класу S33")
add_spec("S27", "6.1")
add_spec("V03", "6.9")
add_note("M56", "у Tier 1, бо є у v0 — Q3 а цього не називає (assumption)")

# ---------------- S8: claims from «well-known descriptions» are verify ----------------
add_note("M54", "межа 3 мм між ступенями Hamp — verify (REF-36)")
set_("M47", note="Надійність методу дискусійна — verify; опис стадій CS1–CS6 — verify (REF-42); потрібні C2–C4 (S50)")

# ---------------- S9: Q8 a ----------------
for rid in ("F09", "M32", "M33", "M56"):
    add_note(rid, "прапорець вимкнено (Q8 а), вимір лишається")
set_("F21", note="Критерії — verify (REF-69 інструментом не перевірено); до них — не оцінено (Q8 а); "
                 "КПКТ не діагностує обструктивне апное сну — лише відсилання до сомнолога")

# ---------------- S10: M31 and H10 ----------------
add_haz("M31", "H10")
add_note("M31", "нижче межі роздільності — «не визначено», запас не рахується")

# ---------------- S5: confidence for every detection row ----------------
for r in rows:
    if "DET" in r["metric"].split(";") and r["confidence"] == "н/з":
        r["confidence"] = "не оцінює" if r["status"] in ("нові дані", "поза межами") else "підозрює"

# ---------------- D5: distinct JSON fields ----------------
set_("S04", json_field="supernumerary[].mask")
set_("F04", json_field="findings[type=supernumerary]")
set_("S51", json_field="incidental[type=atlanto_occipital]")
set_("S55", json_field="fractures[].line_mask")
set_("M83", json_field="findings[type=osteonecrosis].signs[]")
set_("F24", json_field="qa.not_assessed[reason=no_class]")
for rid, key in (("P01", "tmj_disc_effusion"), ("P02", "soft_tissue_internal"), ("P03", "caries_screening"),
                 ("P04", "differential_diagnosis"), ("P05", "osa_diagnosis"), ("P06", "syndromic_deformity"),
                 ("P07", "indication_justification")):
    set_(rid, json_field=f"qa.not_assessed[item={key}]")

# ---------------- D6: H01 belongs to the buccal shelf, not interradicular sites ----------------
drop_haz("M33", "H01")
add_haz("M34", "H01")
add_note("M34", "buccal shelf — поруч нижньощелепний канал")

# ---------------- D7: out-of-scope rows are tested for an explicit «не оцінено» ----------------
for rid in ("P01", "P02", "P03", "P04", "P05", "P06", "P07"):
    set_(rid, metric="QA")
set_("P06", confidence="не оцінює")

# ================= R2: fixes from the re-check (review-phase1-recheck.md) =================
# R2.1 QA17: the plan already maps Sirona grey levels to ToothFairy by histogram anchor points
set_("QA17", item="Нормалізація сірого: профілі апаратів і histogram matching до еталону HU-наборів",
     source="СТАН; ПЛАН; ПРОМТ §4",
     note="Лінійне зведення до HU-еталону TF є (СТАН); для Sirona — за опорними точками гістограми: повітря, "
          "м'які тканини, найщільніші кістка й емаль (ПЛАН) — звірити з архівом; профілів для інших апаратів і "
          "повного histogram matching немає; шкалу Sirona план радить звірити на реальних КПКТ — валідація (фази 4 і 6)")

# R2.2 rule 3.6 on every Tier-1 output that depends on tooth numbering
PER_TOOTH_KEYS = ("teeth[", "tooth_pairs[", "third_molars[", "impacted[", "tad_sites[", "implant_sites[",
                  "planner_export", "fusion.", "supernumerary[")
set_("F01", note="Інвентар — за нумерацією S01")
for r in rows:
    if r["tier"] == "1" and any(k in r["json_field"] for k in PER_TOOTH_KEYS):
        add_haz(r["id"], "H03", "H13")
        if MIXED not in r["note"].lower():
            add_note(r["id"], MIXED)
add_haz("L19", "H03")

# R2.3 the fallback-CEJ statements in the CEJ-dependent rows are a hypothesis
add_note("M27", "гіпотеза про запасний ЕЦМ — звірити з кодом")
add_note("M30", "гіпотеза про запасний ЕЦМ — звірити з кодом")
add_note("M52", "гіпотеза про запасний ЕЦМ — звірити з кодом")
by["M51"]["note"] = by["M51"]["note"].replace(
    "від запасного ЕЦМ — «не визначено», а не 1,5 мм за побудовою (OQ9)",
    "від запасного ЕЦМ — «не визначено» (OQ9); що v0 дає тут 1,5 мм за побудовою — гіпотеза, звірити з кодом")
assert "гіпотеза" in by["M51"]["note"]

# R2.6 tiers of M112 and M113 are my assumption
add_note("M112", "Tier 2 — assumption: Q3 а цього не називає, шаблони й протетика — v2 (Q7)")
add_note("M113", "Tier 2 — assumption: Q3 а для Tier 1 каже «без стадіювання», а в Tier 2 стадіювання не названо")

# R2.7 trauma of the alveolus belongs to 6.4; 6.10 has no basis in the prompt text
set_("F25", specialties="6.3;6.4;6.6")

# R2.8 one source for the third-molar ↔ canal contact
add_note("F10", "прапорець, похідний від M114 і M72: одне джерело висновку")
add_note("M114", "F10 — похідний прапорець")

# R2.10 the plan's table is a roadmap; say where the state file is silent
for rid in ("M01", "M02", "M84", "M85"):
    add_note(rid, "файл стану цього не описує")

# R2.11 the prompt's description of v0 (§2) as a source where it names the function
for rid in ("F01", "F05", "F06", "F08", "F09", "M03", "M06", "M30", "M33", "M51", "M70", "M71", "L20"):
    src = by[rid]["source"].split("; ")
    if "ПРОМТ §2" not in src:
        src.insert(1 if src[0] == "СТАН" else 0, "ПРОМТ §2")
    by[rid]["source"] = "; ".join(src)

# ---------------- final wording of rows touched by several fixes ----------------
set_("M56", note="Пропозиція за Tarnow 1992: > 5 мм — ризик, ≥ 7 мм — високий ризик (розділ 7, п. 7); "
                 "прапорець вимкнено (Q8 а), вимір лишається; контактний пункт — зі скану (L17, код), як його "
                 "знаходить v0 — звірити; у Tier 1, бо є у v0 — Q3 а цього не називає (assumption); " + MIXED)
set_("M63", note="Залежить від S07 (донавчання); у Tier 1, бо є у v0 — Q3 а цього не називає (assumption); " + MIXED)


# ================= R3: verification against the code (dental-ct-runpod.zip, 30.10) =================
def add_src(rid, s="КОД"):
    src = by[rid]["source"].split("; ")
    if s not in src:
        src.append(s)
    by[rid]["source"] = "; ".join(src)


def put(rid, note, mixed=False, src=None, **kw):
    by[rid]["note"] = note + ("; " + MIXED if mixed else "")
    if src is not None:
        by[rid]["source"] = src
    else:
        add_src(rid)
    set_(rid, **kw)


# input and QA
put("QA01", "У v0 — серії DICOM через GDCM (SimpleITK), зокрема багатокадрові; скаути, панорами й звіти "
            "пропускаються; також NIfTI, MHA, NRRD (io.py). Перевірок пропущених чи дубльованих зрізів, "
            "нерівномірного кроку й «зшитих» серій немає; стиснені transfer syntax — як уміє GDCM, не тестувалися")
put("QA02", "У v0 — приведення до LPS за заголовком, косі томи — ресемплінг із попередженням (preprocess.to_lps); "
            "перевірок невідповідностей немає")
put("QA03", "У v0 MONOCHROME1, RescaleType і PixelPaddingValue не перевіряються; значення поза полем зору "
            "шукаються за гістограмою (preprocess.detect_padding_value)")
put("QA04", "Анатомічна перевірка є лише для навчальних наборів (datasets.py); клінічний знімок орієнтується "
            "тільки за заголовком DICOM (predict.py) — для H04 це головна прогалина")
put("QA05", "У v0 немає; поріг інтенсивності для металу — verify; виміри поруч — «обмежений»")
put("QA07", "У v0 немає, крім позначки «глотка обрізана краєм поля зору» (structures.airway); позначки "
            "«зуб обрізано» з плану в коді немає")
put("QA10", "У v0 тимчасового чи змінного прикусу код не розпізнає й нумерацію не блокує (H13); змінний прикус — "
            "за віком і зачатками; вікова межа — confirm_by_clinician (A20)")
put("QA11", "У v0 — таблиця ID, спільна з aligner-seg, із sha256 вхідних файлів (anonymize.py); ID дослідження й "
            "хеша тому в JSON аналізу немає; стать і вік — після знеособлення v2 (A12)")
put("QA12", "У v0 defacing немає — лише попередження для поля зору > 200 мм; стать і вік не зберігаються; "
            "інтервали між КПКТ — у днях; серії з BurnedInAnnotation = YES пропускаються, вшитий текст не "
            "очищується (anonymize.py)")
put("QA16", "У v0 — шлях і тип моделі та фолди в segmentation.json; schema_version, версій і хешів моделі й "
            "конфігурації в JSON аналізу немає (є лише label_schema v1/v2); model.json з метаданими — в архіві "
            "моделі; реєстр версій і ревалідація — етап 5")
put("QA17", "У v0 — лінійно за двома опорними точками: повітря й м'які тканини, а без повітря (мале поле) — м'які "
            "тканини й 99,5-й перцентиль, із попередженням (preprocess.standardize_intensity); той самий спосіб "
            "для будь-якого апарата, профілів апаратів і histogram matching немає; придатність для Sirona покаже "
            "валідація (фази 4 і 6)", src="ПЛАН; КОД; ПРОМТ §4")

# segmentation and landmarks
put("S03", "Окремого класу немає (у схемі TF3 — лише 11–48); чи розмічено зачатки як зуби — звірити в даних TF3",
    src="ПРОМТ §5.1; КОД")
put("S05", "ЕЦМ — як у L14 (teeth.py); 1,5 мм — confirm_by_clinician (розділ 7, п. 2); якщо ЕЦМ запасний — "
           "«не визначено (ЕЦМ не знайдено)» (OQ9); " + SIRONA)
put("S10", "Класів немає в TF3; у v0 щільний матеріал у коронковій частині позначається «реставрація» за порогом "
           "сірого (findings.root_filling); чи потрапляють пломби й штифти в клас коронки — звірити в даних TF3")
put("S13", "У v0 — щільний матеріал у корені за порогом сірого: «схоже на пломбування каналу»; штифт від "
           "пломбування не відрізняється (findings.root_filling); біля металу — «обмежений»", mixed=True)
put("S14", "Чи входить абатмент у клас імпланта — звірити в даних TF3; " + SIRONA, src="СТАН")
put("S32", "Клас TF3 «incisive canal» (лівий/правий): 0,62/0,67 (A2); код трактує назви зі стороною як різцеві "
           "канали нижньої щелепи (labels.py) — звірити з dataset.json TF3; " + SIRONA)
put("S34", "У схемі TF3 (77 класів) немає; код уже має для нього значення 101 на майбутнє (labels.py); потрібен "
           "для імплантації в ділянці 11/21 і для SARPE", src="КОД")
put("L14", "Евристика: одна висота ЕЦМ на зуб (точка на осі), не по поверхнях; ЕЦМ — за падінням сірого під "
           "емаллю; якщо емалі не знайдено, впевненість низька або зуб під коронкою — запасний «гребінь + 1,5 мм» "
           "(гребінь — середній мезіальний і дистальний), а без гребеня — «типова висота коронки» (teeth.py); "
           "метод — у JSON і звіті; 1,5 мм — confirm_by_clinician (розділ 7, п. 2); від запасного — «не визначено» "
           "(OQ9)", mixed=True)
add_src("L15")
put("L17", "У v0 — з КПКТ: найближчі точки сусідніх коронок над гребенем (bone.interdental); точніше — зі скану "
           "після злиття (код)", mixed=True, status="є", src="КОД; ПРОМТ §5.2")
put("L18", "Від середини верхівок до центру коронкової третини зуба (teeth.raw_geometry); фантом ≤ 1,5° (ПЛАН); "
           "центроїда кореня немає, «центр коронки» — центр коронкової третини, не анатомічної коронки", mixed=True)
add_note("L20", "передається в планувальник (X07)")
add_src("L20")
put("L24", "У v0 — оклюзійна площина й дуга кожної щелепи та зубна середня лінія між центральними різцями "
           "(frame.py); серединної сагітальної площини черепа немає; системи відліку FH, оклюзійна, NHP (правило 3.7)")

# measurements
put("M01", "У v0 — висота кістки від гребеня по нормалі до оклюзійної площини (structures.implant_sites); "
           "положення ділянки — за типовими мезіодистальними ширинами (розділ 7.2)", mixed=True, src="КОД; ПЛАН")
put("M02", "У v0 — на 1, 3 і 5 мм нижче гребеня (structures.implant_sites); рівні — без джерела, "
           "confirm_by_clinician (OQ3, розділ 7.2)", mixed=True, src="КОД; ПЛАН")
for rid in ("M03", "M06", "M32", "M63", "F09", "F05"):
    add_src(rid)
put("M10", "У v0 — від гребеня до каналу із запасом 2 мм або до дна пазухи із запасом 1 мм (запаси "
           "налаштовуються; structures.implant_sites); залежить від неперевіреного запасу — вимкнено до "
           "затвердження (Q8); без вердикту (Q7); у зоні S60 — «не оцінено»", mixed=True, src="КОД; ПЛАН")
put("M19", "У v0 — довжина, діаметр і центр імпланта, без кута й положення відносно кістки (findings.restorations)")
put("M27", "У v0 корінь — від верхівки до ЕЦМ, коронка — решта (teeth.py); фантом: корінь ≤ 1 мм (ПЛАН); із "
           "запасним ЕЦМ довжини й співвідношення залежать від рівня кістки, а не від зуба — «не визначено» (OQ9)",
    mixed=True, src="КОД; ПЛАН")
put("M28", "Відносно перпендикуляра до оклюзійної площини щелепи (teeth.angles); паралельність — різниця нахилів "
           "сусідніх зубів у мезіодистальній площині (teeth.parallelism); фантом ≤ 2° (ПЛАН)", mixed=True)
put("M30", "Тонше за межу роздільності — «не визначено» (розділ 7, п. 12); у v0 такі значення показуються числом "
           "(червоним), а прапорець «< 0,5 мм — обмежити переміщення коренів» — вердикт на непідтвердженому "
           "порозі (розділ 7.2); рівні 3/6/9 мм — від гребеня (середнього міжзубного), нестандартні — зберігати й "
           "відлік від ЕЦМ і частку кореня (розділ 7, п. 3); ціль BA ±0,3 мм там, де кістка ≥ 0,6 мм (A28)",
    mixed=True)
drop_haz("M30", "H22*")
put("M31", "0,5 мм прямого джерела не має (розділ 7, п. 3); у v0 «запас» уже йде в планувальник (envelope_mm, "
           "X06) і для тонкої кістки дорівнює 0,0 — за Q8 а вимкнути до затвердження; нижче межі роздільності — "
           "«не визначено», запас не рахується", mixed=True)
add_note("M33", "у v0 — рівні 2, 4, 6, 8 мм від міжзубного гребеня; «придатне» ≥ 3 мм, «межове» ≥ 2,5 мм на 4 і 6 мм "
                "(structures.tad_sites)")
add_src("M33")
put("M37", "У v0 — міжмолярна ширина коронок, альвеолярна ширина на рівні фуркації й верхівок перших молярів, торк "
           "молярів, різниця верх − низ (structures.transverse); WALA і Penn — ні; опис Penn-аналізу підтверджено "
           "лише вторинно (REF-47 — verify)")
put("M42", "У v0 — глибина нижче оклюзійної площини й нахили (structures.eruption_status, teeth.angles); щічне чи "
           "піднебінне положення не визначається", mixed=True, status="код", src="КОД; ПЛАН; ПРОМТ §6.1")
put("M51", "У v0 — одне значення на зуб: ЕЦМ мінус середній міжзубний гребінь (cej_to_crest_mm), і висоти краю "
           "кістки по чотирьох секторах від верхівки (teeth.py); значень від ЕЦМ по кожній поверхні немає; "
           "прапорець «> 2,5 мм — можлива втрата кістки» лише з ЕЦМ за емаллю; із запасним ЕЦМ значення = 1,5 мм "
           "за побудовою — «не визначено» (OQ9); якщо реставрація закриває ЕЦМ — «не оцінено» або від краю "
           "реставрації з позначкою", mixed=True)
put("M52", "У v0 — bone_support_pct на зуб: частка кореня (верхівка–ЕЦМ) нижче середнього міжзубного гребеня "
           "(teeth.py); по поверхнях — код; із запасним ЕЦМ = гребінь / (гребінь + 1,5) за побудовою — «не "
           "визначено» (OQ9); стадіювання — Tier 2 (M113), грейд потребує віку (A12)", mixed=True,
    status="є", src="КОД; REF-37")
put("M56", "У v0 контакт — найближчі точки сусідніх коронок на КПКТ, відстань до кістки — вздовж нормалі до "
           "оклюзійної площини (bone.interdental); класи ризику v0: ≤ 5 мм низький, ≤ 6 помірний, > 6 високий; "
           "пропозиція за Tarnow 1992: > 5 мм — ризик, ≥ 7 мм — високий ризик (розділ 7, п. 7); прапорець "
           "вимкнено (Q8 а), вимір лишається; у Tier 1, бо є у v0 — Q3 а цього не називає (assumption)", mixed=True)
add_note("M63", "у v0 — об'єм пульпи й відстань від кінця каналу до верхівки (findings.pulp_info)")
put("M70", "Кут між осями 8 і 7 у мезіодистальній площині; межі класів у v0 — ±10°, 80–100°, > 100° — без джерела, "
           "verify (structures.winter_class, розділ 7.2); визначення в 3D і площина відліку — verify", mixed=True)
put("M71", "У v0 — за кінчиком 8 відносно кінчика і ЕЦМ 7 (structures.eruption_status); ЕЦМ 7 може бути запасним "
           "(OQ9); визначено для 2D — 3D-адаптація verify; першоджерело підтверджено лише вторинно (REF-14)",
    mixed=True, item="Третій моляр: глибина за Pell–Gregory (A–C)", json_field="third_molars[].pell_gregory_depth")
add_haz("M71", "H22*")
append_row("M116", "5.3", "Третій моляр: клас за Pell–Gregory (I–III, відношення до гілки)", "6.4",
           "third_molars[].pell_gregory_class", "CLS", "H03;H13;H21*", "код", "1", "н/з", "ПРОМТ §6.4; REF-14",
           "У v0 не рахується: потрібна передня межа гілки; " + MIXED)
put("M72", "У v0 — мінімальна відстань коренів і верхівки до каналу та відношення: контакт ≤ 0,3 мм, близько ≤ 2 мм "
           "(structures.relation_to; межі — розділ 7.2)", mixed=True, src="КОД; ПЛАН",
    item="Третій моляр і канал: мінімальна відстань і контакт коренів")
put("M114", "Пряма 3D-оцінка; контакт — у M72; F10 — похідний прапорець", mixed=True,
    item="Третій моляр і канал: позиція каналу (щічна, язикова, нижня, міжкоренева), кількість коренів у контакті",
    src="ПРОМТ §6.4")
put("M80", "У v0 — для верхніх зубів від ікла: мінімальна відстань коренів і верхівки до пазухи та відношення "
           "(контакт ≤ 0,3 мм, близько ≤ 2 мм, корінь у пазусі; structures.sinus_and_canal)", mixed=True,
    status="є", src="КОД; ПРОМТ §6.4")
put("M84", "У v0 — об'єм маски класу глотки й довжина, позначка «обрізана краєм поля зору» (structures.airway); "
           "явного порогу сірого немає — M115; повторюваність — у валідації", src="ПЛАН; КОД",
    item="Об'єм глотки в полі зору (маска класу)", json_field="airway.volume_mm3")
append_row("M115", "5.3", "Явний поріг сірого для просвіту дихальних шляхів як параметр виходу", "6.8",
           "airway.threshold", "MEAS;QA", "H19*", "код", "1", "н/з", "ПРОМТ §6.8",
           "Вимога промту; у v0 об'єм залежить від моделі, а не від порогу; вибір порогу — OQ4")
put("M85", "У v0 — найменша площа аксіального зрізу маски (не перпендикулярно до осі глотки) і її рівень відносно "
           "оклюзійної площини (structures.airway); прапорець v0 «< 80 мм²» — без джерела, за Q8 а вимкнути "
           "(розділ 7.2)", src="ПЛАН; КОД")

# findings
put("F02", "У v0 — кінчик > 4 мм нижче оклюзійної площини: «ретенований, неопрацьований або в інфраоклюзії» "
           "(structures.eruption_status); межа — без джерела (розділ 7.2)", mixed=True, src="ПЛАН; КОД")
put("F05", "У v0 — коронки, мости й імпланти з прив'язкою до зуба; для імпланта — довжина й діаметр "
           "(findings.restorations)")
put("F06", "Як S13: щільний матеріал у корені (findings.root_filling)", mixed=True)
add_note("F07", "у v0 — прапорець «експериментально»")
add_src("F07")
put("F08", "Лише «підозра»; у v0 — край кістки > 2,5 мм нижче ЕЦМ і > 1,5 мм нижче міжзубного гребеня "
           "(bone.dehiscence_fenestration); із запасним ЕЦМ це зводиться до «> 1,5 мм нижче міжзубного гребеня», "
           "а прапорець має приписку «ЕЦМ оцінено непрямо»; 2,5 + 1,5 мм джерела не мають (частіше > 2 мм від "
           "ЕЦМ) — confirm_by_clinician (розділ 7, пп. 2 і 4); прапорець вимкнено (Q8 а), вимір лишається",
    mixed=True)
add_note("F09", "у v0 — ділянка без кістки ≥ 1 мм під покритим краєм (bone.dehiscence_fenestration)")
put("F10", "У v0 — прапорець canal_contact для нижніх зубів від першого премоляра: контакт ≤ 0,3 мм або корінь у "
           "каналі (structures.sinus_and_canal); прапорець, похідний від M72 і M114: одне джерело висновку",
    mixed=True, status="є", src="КОД; ПРОМТ §6.4")
put("F11", "У v0 — прапорець sinus_contact для верхніх зубів від ікла: контакт ≤ 0,3 мм або корінь у пазусі "
           "(structures.sinus_and_canal)", mixed=True, status="є", src="КОД; ПРОМТ §6.4")
for rid in ("F10", "F11"):
    add_haz(rid, "H03", "H13")
put("F12", "До моделі патології — «не оцінено»; у v0 є експериментальна евристика «темніша зона біля верхівки», "
           "увімкнена за замовчуванням (findings.periapical_lucency) — не валідована, за Q8 а вимкнути (H11)",
    src="ПЛАН; КОД")
put("F21", "У v0 — лише прапорець «найменша площа < 80 мм²» без джерела (розділ 7.2); критерії — verify (REF-69 "
           "інструментом не перевірено); до них — не оцінено (Q8 а); КПКТ не діагностує обструктивне апное сну — "
           "лише відсилання до сомнолога", src="REF-69; КОД")

# fusion, export, report, viewer
put("X04", "У v0 — {ID}_planner_scan_frame.json і STL кореня, зуба з КПКТ і коронки скану в системі скану; у JSON — "
           "вісь, верхівки, центр опору, ЕЦМ, довжина кореня, envelope_mm і прапорці суміщення "
           "(fusion.export_scan_frame); метод ЕЦМ не передається (OQ9); тести ліво-право й ID дослідження "
           "(H04, H07)", mixed=True)
add_haz("X04", "H22*")
put("X05", "У v0 передається лише envelope_mm (товщина − 0,5 мм на трьох рівнях з кожного боку, X06); повної "
           "кісткової оболонки й карти товщини немає", mixed=True)
put("X06", "У v0 межі вже передаються: envelope_mm = товщина − 0,5 мм (шийка, середина, верхівка; вестибулярно й "
           "орально), для тонкої кістки — 0,0, а не «не визначено» (bone.envelope, fusion.export_scan_frame); "
           "запас 0,5 мм не затверджено (розділ 7, п. 3) — за Q8 а вимкнути до затвердження; трактування "
           "«не визначено» — OQ2", mixed=True, status="є", src="КОД; ПРОМТ §5.6")
add_haz("X06", "H10")
put("X07", "У v0 центр опору передається в планувальник (fusion.export_scan_frame); числа — confirm_by_clinician "
           "(розділ 7, п. 10)", mixed=True, status="є", src="КОД; ПРОМТ §5.6")
put("X13", "У v0 — HTML українською: позначки, зубна формула, таблиці, вестибуло-оральні зрізи, «Як виміряно»; "
           "метод ЕЦМ — у таблиці зубів (report.py); решта вимог до звіту — X15")
put("V05", "У зрізах звіту v0 — лише підписи «вестиб./орал.», без R/L і масштабу (report.py)")
put("V06", "У звіті v0 — зрізи через зуби з позначками «Увага» і через різці (report.py), не для кожної знахідки")


def hkey(h):
    return int(h[1:3])


def skey(s):
    return (0, 0) if s == "усі" else (1, int(s.split(".")[1]))


for r in rows:
    r["hazards"] = ";".join(sorted(r["hazards"].split(";"), key=hkey))
    r["specialties"] = ";".join(sorted(r["specialties"].split(";"), key=skey))

# ---------------- write back ----------------
out = ["# Coverage map rows for phase 1 (dental-ct). One tuple per row:",
       "# (id, section, item, specialties, json_field, metric, hazards, status, tier, confidence, source, note)",
       "# Generated by patch_review.py from coverage_rows.orig.py — edit the patch, not this file.",
       "ROWS = ["]
for r in rows:
    out.append("(" + ", ".join(repr(r[k]) for k in F) + "),")
out.append("]")
DST.write_text("\n".join(out) + "\n", encoding="utf-8")
print("rows:", len(rows))
