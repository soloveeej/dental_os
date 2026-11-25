"""Generate docs/landmarks.md, docs/measurements.md and docs/decisions.md from the configuration (so the docs never
drift from what the code actually uses).  A test checks that the committed docs are up to date."""

from __future__ import annotations

import json
from pathlib import Path

GROUP_UK = {"skeletal": "кісткова", "dental": "зубна", "soft_tissue": "м'які тканини"}
DIFF_UK = {"low": "низька", "medium": "середня", "high": "висока"}
MGROUP_UK = {"sagittal": "сагітальні", "vertical": "вертикальні", "dental": "зубні", "soft_tissue": "м'які тканини",
             "service": "службові", "reference_3d": "опорні для 3D"}
UNIT_UK = {"deg": "°", "mm": "мм", "percent": "%"}


def _status(d: dict) -> str:
    if d.get("decided"):
        return f"затверджено {d['decided']}"
    if d.get("verify"):
        return "verify"
    return ""


def _esc(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _used_by(cfg) -> dict:
    """Landmark code -> measurement ids of the MVP report that need it (through computed points too)."""
    out: dict = {}
    for mid in cfg.report_measurements("mvp"):
        for code in cfg.computed_closure(cfg.measurement_points(mid)):
            out.setdefault(code, []).append(mid)
    return out


def landmarks_md(cfg) -> str:
    used = _used_by(cfg)
    out = ["# Точки бокової ТРГ", "",
           "Згенеровано з `configs/landmarks.yaml` командою `dentalceph docs` — не редагувати вручну.",
           "`verify` — визначення не звірене з текстом першоджерела; «затверджено» — рішення лікаря.",
           "«Потрібна для» — виміри звіту MVP, що використовують точку (зокрема через обчислювані точки).", "",
           "| Код | Назва | Група | Визначення | Джерела | Статус | Складність | Двобічна | Потрібна для |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for code, d in cfg.landmarks.items():
        need = ", ".join(used.get(code, [])) or "— (поки жоден вимір MVP)"
        out.append(f"| {code} | {_esc(d['name_uk'])} | {GROUP_UK.get(d['group'], d['group'])} | "
                   f"{_esc(d['definition_uk'])} | {_esc(', '.join(map(str, d.get('sources') or [])))} | "
                   f"{_status(d)} | {DIFF_UK.get(d.get('difficulty'), '')} | {'так' if d.get('bilateral') else ''} | "
                   f"{need} |")
    out += ["", "## Обчислювані точки", "", "| Код | Назва | Побудова | Джерела | Статус |", "| --- | --- | --- | --- | --- |"]
    for code, d in cfg.computed.items():
        c = d["construct"]
        if c["op"] == "midpoint":
            how = f"середина {c['points'][0]}–{c['points'][1]}"
        elif c["op"] == "intersection":
            (a, b), (e, f) = c["lines"]
            how = f"перетин {a}–{b} і {e}–{f}"
        else:
            how = f"проєкція {c['point']} на {c['line'][0]} → {c['line'][1]}"
        out.append(f"| {code} | {_esc(d['name_uk'])} | {how} | {_esc(', '.join(d.get('sources') or []))} | {_status(d)} |")
    return "\n".join(out) + "\n"


def _args(spec: dict) -> str:
    k = spec["kind"]
    if k in ("angle3", "signed_supplement"):
        return "–".join(spec["points"])
    if k == "line_angle":
        return " ∠ ".join("→".join(l) for l in spec["lines"])
    if k == "axis_angle":
        return f"{'→'.join(spec['line'])} ∠ вісь {'→'.join(spec['axis'])}"
    if k == "vector_angle":
        return " ∠ ".join("→".join(v) for v in spec["vectors"])
    if k == "tilt":
        base = ("⊥ " + "→".join(spec["perpendicular_to"])) if "perpendicular_to" in spec else "→".join(spec["line"])
        return f"{base}; зуб {spec['tooth']['apex']}→{spec['tooth']['tip']}"
    if k == "dist":
        return "–".join(spec["points"])
    if k == "sdist":
        return f"{spec['point']} від {'→'.join(spec['line'])}"
    if k in ("proj_dist", "perp_dist"):
        return f"{spec['points'][0]}, {spec['points'][1]} уздовж {'→'.join(spec['line'])}"
    if k == "ratio":
        return f"{'–'.join(spec['num']['points'])} / {'–'.join(spec['den']['points'])}"
    if k in ("sum", "difference"):
        return (" + " if k == "sum" else " − ").join(spec["of"])
    return ""


def _norm_text(cfg, set_name: str, mid: str) -> str:
    n = ((cfg.norm_sets.get(set_name) or {}).get("norms") or {}).get(mid)
    if not n:
        return "—"
    parts = []
    for e in n.get("entries") or []:
        who = []
        if e.get("sex"):
            who.append({"M": "♂", "F": "♀"}[e["sex"]])
        if e.get("age"):
            lo, hi = e["age"]
            who.append(f"{lo if lo is not None else ''}–{hi if hi is not None else ''} р.")
        pre = (" ".join(who) + " ") if who else ""
        if "range" in e:
            parts.append(f"{pre}{e['range'][0]:g}–{e['range'][1]:g}")
        elif "target" in e:
            parts.append(f"{pre}мета {e['target']:g}")
        elif "sd" in e:
            parts.append(f"{pre}{e['mean']:g} ± {e['sd']:g}")
        else:
            parts.append(f"{pre}{e['mean']:g}")
    src = n.get("source") or "джерело не встановлено"
    # аудит 17.11, P2-03: the PMID of the articles; огляд, № 14: an article where the norm was not found (where: null)
    # is named as such, not as a confirmation
    pm = [f"PMID {r['pmid']}" + ("" if r.get("where") else " — числа норми там не знайдено")
          for r in n.get("ref") or [] if isinstance(r, dict) and r.get("pmid")]
    if pm:
        src += "; " + ", ".join(pm)
    tail = []
    if n.get("verify"):
        tail.append("verify")
    if n.get("decided"):
        tail.append(f"затв. {n['decided']}")
    if n.get("no_z"):
        tail.append("без z")
    if n.get("magnification") == "unknown":
        tail.append("збільшення невідоме → без z")
    return "; ".join(parts) + f" ({_esc(src)}{'; ' + ', '.join(tail) if tail else ''})"


def measurements_md(cfg) -> str:
    ns = cfg.default_norm_set
    out = ["# Виміри", "",
           "Згенеровано з `configs/analyses/*.yaml` і `configs/norms/" + ns + ".yaml` командою `dentalceph docs`.",
           "Формули примітивів — `docs/primitives.md`. Лінія A→B спрямована від A до B.",
           "«Питання» — номер відкритого питання плану, від якого залежить визначення (вимір має `verify`).", ""]
    band = (cfg.norm_sets.get(ns) or {}).get("population_age_years")
    if band is not None:
        lo, hi = band
        band_uk = (f"від {lo:g} до {hi:g} років" if lo is not None and hi is not None else
                   f"від {lo:g} років" if lo is not None else f"до {hi:g} років")
        out[-1:] = [f"Норми набору `{ns}` без власних вікових меж — для пацієнтів віком {band_uk} "
                    "(`population_age_years`): іншому вікові чи без вказаного віку норму, відхилення й z показано без "
                    "статусу «норма / ↑ / ↓» (аудит 17.11, P1-03).", ""]
    by_an: dict = {}
    for mid, m in cfg.measurements.items():
        by_an.setdefault(m.analysis, []).append(m)
    for an in sorted(by_an):
        out += [f"## {an}", "", "| id | Назва | Група | Вид | Аргументи | Од. | Знак | Норма (за замовчуванням) | Питання |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for m in sorted(by_an[an], key=lambda m: list(cfg.measurements).index(m.id)):
            fb = ""
            if m.fallback:
                fb = " (запасна: " + ", ".join(f"{a}→{b}" for a, b in m.fallback.items()) + ")"
            out.append(f"| {m.id} | {_esc(m.name_uk)} | {MGROUP_UK.get(m.group, m.group)} | {m.kind} | "
                       f"{_esc(_args(m.spec))}{fb} | {UNIT_UK[m.unit]} | {_esc(m.spec.get('sign_uk') or '')} | "
                       f"{_norm_text(cfg, ns, m.id)} | {m.spec.get('open_question') or ''} |")
        out.append("")
    return "\n".join(out)


BEGIN, END = "<!-- sensitivity:begin -->", "<!-- sensitivity:end -->"


def sensitivity_block(cfg) -> str:
    from .sensitivity import markdown_table, sensitivity

    return f"{BEGIN}\n{markdown_table(cfg, sensitivity(cfg))}\n{END}"


def readme_with_sensitivity(cfg, text: str) -> str:
    """README with the sensitivity table (TZ §13: «таблиця в README») regenerated between the markers."""
    i, j = text.index(BEGIN), text.index(END) + len(END)
    return text[:i] + sensitivity_block(cfg) + text[j:]


STATUS_UK = {"in_force": "діє", "pending": "ще не зроблено", "info": "без числа й коду"}
# аудит 17.11, P2-09: the series of the plan, in the order they were decided (the ids of each series are listed in the
# order of the register)
SERIES = (("ТЗ-", "ТЗ модуля"), ("А", "Рішення 30.10 — таблиця плану"), ("Б", None), ("В", None),
          ("Ж", "Серія Ж"), ("З", "Серія З"), ("И", "Серія И"), ("І", "Серія І"), ("К", "Серія К"), ("Л", "Серія Л"),
          ("М", "Серія М"), ("Н", "Серія Н"), ("О", "Серія О"), ("П", "Серія П"), ("Р", "Етап 2 — серія Р"),
          ("РЛ-", "Аудит 17.11 — РЛ"))


def _series(did: str) -> str:
    if did.startswith("РЛ-"):
        return "РЛ-"
    for prefix, title in SERIES:
        if did.startswith(prefix):
            return prefix if title else "А"
    return "?"


def _code_list(items) -> str:
    return "<br>".join(f"`{_esc(x)}`" for x in items)


def _where_seen(d: dict) -> str:
    sets = [f"`{_esc(k)}` = {_esc(json.dumps(v, ensure_ascii=False))}" for k, v in (d.get("sets") or {}).items()]
    return "<br>".join(sets + [f"`{_esc(k)}`" for k in d.get("keys") or []])


def _decision_text(d: dict) -> str:
    out = _esc(d["summary_uk"])
    for k, label in (("later_uk", "згодом"), ("where_uk", "де і коли"), ("note_uk", "примітка")):
        if d.get(k):
            out += f"<br>*{label}:* {_esc(d[k])}"
    if d.get("see"):
        out += "<br>*див.:* " + ", ".join(_esc(s) for s in d["see"])
    return out


def decisions_md(cfg) -> str:
    """Аудит 17.11, P2-09: docs/decisions.md — every decision of the doctor (id, date, text, where it is seen in the
    configuration, the tests), the rows of 30.10 without a number and the open questions, from configs/decisions.yaml."""
    dec, unn, opn = cfg.decisions, cfg.unnumbered_decisions, cfg.open_questions
    n_st = {s: sum(1 for d in list(dec.values()) + list(unn) if d.get("status") == s) for s in STATUS_UK}
    out = ["# Рішення лікаря", "",
           "Згенеровано з `configs/decisions.yaml` командою `dentalceph docs` — не редагувати вручну (аудит 17.11, "
           "P2-09). Повний текст рішень — у плані розробки й у нотатці Проєкту `claude/ceph-analysis.md`; тут — "
           "що кожне рішення каже, де його видно в конфігурації й якими тестами перевірено.", "",
           f"Рішень з ідентифікатором — {len(dec)}, рядків таблиці 30.10 без номера — {len(unn)}: діє {n_st['in_force']}, "
           f"ще не зроблено {n_st['pending']}, без числа й коду {n_st['info']}. Відкритих питань — {len(opn)}.", "",
           "«Значення й ключі»: `файл:ключ` = значення — число, яке встановило рішення (check-config звіряє його з "
           "конфігурацією, і лише на таке рішення може спиратися число в `sources`); `файл:ключ` — де рішення діє. "
           "Тест — `файл::назва` у `tests/`. Тест пакета перевіряє, що кожне чинне рішення має значення, ключ або тест, "
           "що кожен названий тест є, і що кожен ідентифікатор рішення чи питання з конфігурації, коду й тестів є тут.",
           ""]
    head = ["| ID | Дата | Стан | Рішення | Значення й ключі | Тести |", "| --- | --- | --- | --- | --- | --- |"]
    groups: dict = {}
    for did, d in dec.items():
        groups.setdefault(_series(did), []).append((did, d))
    for prefix, title in SERIES:
        if not title or prefix not in groups:
            continue
        rows = groups.pop(prefix)
        out += [f"## {title}", ""] + head
        for did, d in rows:
            name = f"{did}. {d['title_uk']}" if d.get("title_uk") else did
            out.append(f"| {_esc(name)} | {d['date']} | {STATUS_UK.get(d.get('status'), '?')} | {_decision_text(d)} | "
                       f"{_where_seen(d)} | {_code_list(d.get('tests') or [])} |")
        if prefix == "А" and unn:
            out += ["", "Рядки таблиці 30.10 без номера в плані:", "",
                    "| Рядок | Дата | Стан | Рішення | Значення й ключі | Тести |", "| --- | --- | --- | --- | --- | --- |"]
            for d in unn:
                out.append(f"| {_esc(d['title_uk'])} | {d['date']} | {STATUS_UK.get(d.get('status'), '?')} | "
                           f"{_decision_text(d)} | {_where_seen(d)} | {_code_list(d.get('tests') or [])} |")
        out.append("")
    out += ["## Відкриті питання", "",
            "Питання без рішення лікаря: де поставлено, що діє зараз і де це видно. Вимір з `open_question` у "
            "конфігурації називає питання звідси; вирішене питання переходить у рішення.", "",
            "| ID | Де поставлено | Питання | Що діє зараз | Ключі | Тести |", "| --- | --- | --- | --- | --- | --- |"]
    for qid, q in opn.items():
        interim = _esc(q["interim_uk"]) + ("<br>*див.:* " + ", ".join(_esc(s) for s in q["see"]) if q.get("see") else "")
        out.append(f"| {_esc(qid)} | {_esc(q['where_uk'])} | {_esc(q['question_uk'])} | {interim} | "
                   f"{_code_list(q.get('keys') or [])} | {_code_list(q.get('tests') or [])} |")
    out.append("")
    return "\n".join(out)


def write_docs(cfg, out_dir: str | Path) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in (("landmarks.md", landmarks_md(cfg)), ("measurements.md", measurements_md(cfg)),
                       ("decisions.md", decisions_md(cfg))):
        p = out_dir / name
        p.write_text(text, encoding="utf-8")
        paths.append(p)
    readme = out_dir.parent / "README.md"
    if readme.is_file() and BEGIN in readme.read_text(encoding="utf-8"):
        readme.write_text(readme_with_sensitivity(cfg, readme.read_text(encoding="utf-8")), encoding="utf-8")
        paths.append(readme)
    return paths
