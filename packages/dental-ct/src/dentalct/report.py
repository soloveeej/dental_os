"""Clinician report: one self-contained HTML file in Ukrainian (figures embedded).

Contents: status of this version, key findings, odontogram, per-tooth table (roots, angles, bone),
bucco-lingual sections through flagged teeth and the incisors, neighbouring teeth (root proximity, papilla,
mini-screw sites), sinus and canal, unerupted teeth, implant sites, transverse widths, airway, fusion
quality, what was not assessed and why, which checks are disabled until their thresholds are approved,
methods and limitations, versions.  Every section image carries the patient's side and a 5 mm scale bar
(R-MIG-10, R-REP-04-06).  Patient-identifying data never enters the report (only the study ID).
"""

from __future__ import annotations

import base64
import html
import io
from pathlib import Path

import numpy as np

from . import labels as L
from .analysis import status as ST
from .params import load_params, load_reasons

SEV_UK = {"attention": "Увага", "note": "Примітка", "experimental": "Експериментально"}
SIDE_UK = {"buccal": "вестиб.", "lingual": "орал."}
NA_CELL = "<span class='na' title='не визначено (нижче межі роздільності) або не оцінено — див. розділ «Не оцінено»'>н/в</span>"
OFF_CELL = "<span class='off' title='вердикт вимкнено: поріг не затверджено'>вимк.</span>"
SCALE_BAR_MM = 5.0
REPORT_VERSION = 1              # version of this report for the study: 1 = automatic, before any review
SIDE_COLOUR = {"right": "#1f6feb", "left": "#d4a72c"}      # patient's right blue, left amber (R-REP-06)
KEY_UK = {
    "thickness_mm": "товщина кістки", "min_root_distance_mm": "найменша відстань від кореня",
    "apex_distance_mm": "відстань від верхівки", "root_length_mm": "довжина кореня",
    "crown_length_mm": "довжина коронки", "crown_root_ratio": "співвідношення коронка/корінь",
    "cej_to_crest_mm": "ЕЦМ → гребінь", "bone_support_pct": "кісткова опора, %",
    "margin_below_cej_mm": "край кістки нижче ЕЦМ", "dehiscence": "дегісценція", "fenestrations": "фенестрації",
    "cervical": "межа переміщення на рівні шийки", "middle": "межа переміщення посередині кореня",
    "apical": "межа переміщення біля верхівки", "contact_gap_mm": "проміжок між коронками",
    "contact_to_crest_mm": "контактний пункт → гребінь", "papilla_risk": "ризик «чорного трикутника»",
    "grey_threshold": "поріг сірого для дихальних шляхів", "bone": "кістка навколо зуба",
    "crest_to_canal_mm": "гребінь → канал", "pell_gregory_depth": "глибина за Pell–Gregory",
    "crest_to_sinus_floor_mm": "гребінь → дно пазухи", "volume_mm3": "об'єм пульпи",
    "canal_end_to_apex_mm": "кінець каналу → верхівка", "closest_to_apex_mm": "пломбування → верхівка",
    "proximity": "корені близько", "thin_bone": "тонка кістка", "kind": "пломбування каналу (клас)",
    "periapical_lucency": "темніша зона біля верхівки (експериментальна ознака)",
    "pulp_visibility": "чи видно пульпу (експериментальна ознака)",
    "angulation_deg": "ангуляція", "inclination_deg": "торк", "tilt_from_plane_normal_deg": "нахил осі",
    "arc_mm": "положення на дузі", "tip_to_occlusal_plane_mm": "кінчик коронки → оклюзійна площина",
    "bone_margin_height_mm": "рівень кістки по поверхнях", "cej": "ЕЦМ", "crest": "гребінь",
    "center_of_resistance": "центр опору", "registration": "суміщення зі сканом",
    "relation": "відношення кореня до структури", "available_length_mm": "доступна довжина імплантата",
    # rule 3.6: what the block takes away (analysis.pipeline.BLOCKED_OUTPUTS)
    "numbering": "нумерація зубів", "teeth": "виміри по зубах", "frames": "оклюзійні площини",
    "pairs": "сусідні зуби", "restorations": "реставрації й імпланти", "inventory": "зубна формула",
    "structures.sinus_canal": "корені й канал, корені й пазуха", "structures.eruption": "непрорізані зуби",
    "structures.implant_sites": "місця імплантації", "structures.tad_sites": "місця для мінігвинтів",
    "structures.transverse": "трансверзальні розміри", "flags": "позначки",
}
VERDICT_UK = {
    "short_root": "корінь коротший за коронку", "bone_loss": "можлива втрата кістки (ЕЦМ → гребінь)",
    "thin_bone": "тонка кістка — обмежити переміщення", "dehiscence": "дегісценція", "fenestrations": "фенестрація",
    "attention": "корені близько", "papilla_risk": "ризик «чорного трикутника»",
    "relation": "контакт чи близькість кореня до каналу або пазухи",
    "status": "непрорізаний / ретенований зуб", "winter": "клас Winter",
    "pell_gregory_depth": "глибина за Pell–Gregory", "available_length_mm": "доступна довжина імпланта із запасом",
    "suitability": "придатність місця для мінігвинта", "small_mcsa": "мала площа перерізу глотки",
    "proximity": "корені близько (увага / критично)",
}


def _e(x) -> str:
    return html.escape(str(x))


def _fmt(x, nd=1, dash="—"):
    if x is None:
        return dash
    if isinstance(x, float):
        return f"{x:.{nd}f}".replace(".", ",")
    return str(x)


def _num(obj: dict, key: str, nd: int = 1) -> str:
    """A value, or «н/в» when it is not assessed (with the reason in the «Не оцінено» section)."""
    if key in (obj.get("not_assessed") or {}):
        return NA_CELL
    return _fmt(obj.get(key), nd)


def _verdict(obj: dict, key: str, text: dict | None = None) -> str:
    # not assessed - «н/в», with its reason below - is neither "no value" nor a verdict waiting for its threshold: an
    # approved threshold would give no value either (recheck of stages 2-3, the cosmetic of S5)
    if obj.get(key) is None and key in (obj.get("not_assessed") or {}):
        return NA_CELL
    v = (obj.get("verdicts") or {}).get(key)
    if v is not None and v.get("status") == "disabled":
        return OFF_CELL
    val = obj.get(key)
    if val is None:
        return "—"
    return _e((text or {}).get(val, val))


def patient_side(fdi: int) -> str:
    return "права сторона пацієнта" if L.side_of(fdi) == "right" else "ліва сторона пацієнта"


def _key_uk(key: str) -> str:
    if key.startswith("inter_radicular_mm."):
        return f"міжкореневий проміжок на {key.split('.', 1)[1]} мм"
    return KEY_UK.get(key) or (f"міжкореневий проміжок на {key} мм" if key.isdigit() else key)


# ----------------------------------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------------------------------

def tooth_section_png(case, t: dict, fr, half_width: float = 10.0, margin: float = 3.0) -> bytes | None:
    """Bucco-lingual section through the tooth axis: grey levels + tooth/bone/canal outlines, the thickness
    measurements, the patient's side and a 5 mm scale bar."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from .analysis.teeth import local_dirs

    a = np.array(t["axis"])
    apex = np.array(t["apex"])
    geo = {"axis": a, "crown_center": np.array(t["crown_center"])}
    _, _, _, b, _ = local_dirs(geo, fr)
    length = float(t["length_mm"])
    hs = np.arange(-margin, length + margin, 0.1)
    ws = np.arange(-half_width, half_width, 0.1)
    H, W = np.meshgrid(hs, ws, indexing="ij")
    pts = apex[None, None] + H[..., None] * a + W[..., None] * b
    flat = pts.reshape(-1, 3)
    grey = case.sample(case.hu, flat, order=1, cval=-1000).reshape(H.shape)
    lab = case.value_at(flat).reshape(H.shape)
    g = case.grey
    lo = g.get("soft", 0.0) - 300
    hi = g.get("tooth_p95", 2500.0) + 200
    upper = L.jaw_of(t["fdi"]) == "upper"
    fig, ax = plt.subplots(figsize=(3.2, 3.2 * (np.ptp(hs) / np.ptp(ws)) * 0.9), dpi=110)
    extent = [ws[0], ws[-1], hs[0], hs[-1]]
    img = grey if not upper else grey[::-1]
    ax.imshow(img, cmap="gray", vmin=lo, vmax=hi, origin="lower", extent=extent, aspect="equal")

    def contour(mask, color, lw=1.0, ls="-"):
        if mask.any() and (~mask).any():
            m = mask if not upper else mask[::-1]
            ax.contour(ws, hs, m.astype(float), levels=[0.5], colors=[color], linewidths=lw,  # numeric: mask contour
                       linestyles=ls)
    contour(lab == t["fdi"], "#ffd23f", 1.2)
    contour(np.isin(lab, L.JAWBONES), "#4cc9f0", 0.9)
    contour(np.isin(lab, [L.CANAL_LEFT, L.CANAL_RIGHT]), "#ef476f", 1.0)
    contour(np.isin(lab, [L.SINUS_LEFT, L.SINUS_RIGHT]), "#06d6a0", 1.0)

    def yv(h):
        return h if not upper else (hs[-1] + hs[0] - h)
    cej = t.get("cej") or {}
    crest = (t.get("crest") or {}).get("height_mm")
    if cej.get("height_mm") is not None:
        est = cej.get("status") == "limited"
        ax.axhline(yv(cej["height_mm"]), color="#ffd23f", lw=0.6, ls=":")
        ax.text(ws[0] + 0.3, yv(cej["height_mm"]) + 0.3, "ЕЦМ (оцінка)" if est else "ЕЦМ", color="#ffd23f",
                fontsize=6)
    if crest is not None:
        ax.axhline(yv(crest), color="#4cc9f0", lw=0.6, ls="--")
        ax.text(ws[0] + 0.3, yv(crest) - 1.1, "гребінь", color="#4cc9f0", fontsize=6)
        bone = (t.get("bone") or {}).get("thickness_below_crest") or {}
        for dep, sides in bone.items():
            h = crest - float(dep)
            for side, v in sides.items():
                x = v.get("thickness_mm")
                label = "н/в" if x is None else _fmt(x, 1)
                sgn = 1 if side == "buccal" else -1
                ax.text(sgn * (half_width - 0.4), yv(h), label, color="white", fontsize=6,
                        ha="right" if sgn > 0 else "left", va="center",
                        bbox=dict(facecolor="#7a1f1f" if x is None else "#333", alpha=0.7, lw=0, pad=1))
    # scale bar and orientation (R-REP-06)
    y0 = hs[0] + 0.6
    x0 = ws[0] + 0.6
    ax.plot([x0, x0 + SCALE_BAR_MM], [y0, y0], color="white", lw=2.0, solid_capstyle="butt")
    ax.text(x0 + SCALE_BAR_MM / 2, y0 + 0.4, f"{SCALE_BAR_MM:.0f} мм", color="white", fontsize=6, ha="center")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(f"{t['fdi']} · {patient_side(t['fdi'])}", fontsize=7, color=SIDE_COLOUR[L.side_of(t['fdi'])])
    ax.text(ws[-1] - 0.3, hs[-1] - 1.2 if not upper else hs[0] + 1.6, "вестиб.", color="w", fontsize=6, ha="right")
    ax.text(ws[0] + 0.3, hs[-1] - 1.2 if not upper else hs[0] + 1.6, "орал.", color="w", fontsize=6)
    fig.tight_layout(pad=0.2)
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def odontogram_svg(result: dict) -> str:
    teeth = result["teeth"]
    unsure = {int(f) for f, t in teeth.items() if ((t or {}).get("not_assessed") or {}).get("numbering")}
    flags = result.get("flags", [])
    att = {f["fdi"] for f in flags if f.get("severity") == "attention" and "fdi" in f}
    rest = result.get("restorations", {})
    crowned = {c.get("on_tooth") for c in rest.get("crowns", [])}
    inv = result.get("inventory", {})
    missing = set(inv.get("missing", [])) | set(inv.get("third_molars_absent", []))
    sites = {s["fdi"]: s for s in result.get("structures", {}).get("implant_sites", [])}
    erupt = result.get("structures", {}).get("eruption", {})
    rows = [[18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28],
            [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38]]
    w, h, gap = 34, 40, 4
    width = 16 * (w + gap) + 20
    parts = [f'<svg viewBox="0 0 {width} {2 * (h + 26) + 30}" '
             'xmlns="http://www.w3.org/2000/svg" class="odo" role="img" aria-label="Зубна формула">',
             f'<text x="10" y="12" font-size="11" fill="{SIDE_COLOUR["right"]}">R — права сторона пацієнта</text>',
             f'<text x="{width - 10}" y="12" font-size="11" fill="{SIDE_COLOUR["left"]}" text-anchor="end">'
             'ліва сторона пацієнта — L</text>']
    for r, row in enumerate(rows):
        y = 30 + r * (h + 26)
        for i, f in enumerate(row):
            x = 10 + i * (w + gap) + (10 if i >= 8 else 0)  # numeric: layout
            t = teeth.get(f) or teeth.get(str(f))
            if t is None:
                site = sites.get(f, {})
                if site.get("status") == "implant present":
                    fill, txt, cls = "#cfd8e3", "імп", "imp"
                elif f in missing:
                    fill, txt, cls = "#fff", "—", "mis"
                else:
                    fill, txt, cls = "#f4f4f4", "?", "unk"
            else:
                fill, txt, cls = "#e8f4ea", "", "ok"
                if f in crowned:
                    fill, txt = "#fff1c1", "кор"
                if (erupt.get(f) or erupt.get(str(f)) or {}).get("status"):     # the verdict, only when given
                    fill, txt = "#e6e0f8", "нпл"
                if f in att:
                    fill = "#fde2e1" if not txt else fill
                    txt = txt or "!"
            parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" '
                         f'stroke="{SIDE_COLOUR[L.side_of(f)]}" class="{cls}"/>')
            parts.append(f'<text x="{x + w / 2}" y="{y + h + 14}" text-anchor="middle" '
                         f'font-size="11" fill="#333">{f}{"?" if f in unsure else ""}</text>')
            if txt:
                parts.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 4}" text-anchor="middle" '
                             f'font-size="11" fill="#7a1f1f">{_e(txt)}</text>')
    parts.append("</svg>")
    return "".join(parts)


# ----------------------------------------------------------------------------------------------
# HTML
# ----------------------------------------------------------------------------------------------

CSS = """
:root{--ink:#1d2329;--muted:#5d6b78;--line:#d9dee3;--bg:#ffffff;--warn:#b42318;--note:#475467;
--exp:#7a5af8;--chip:#f2f4f7;--banner:#fff4e5}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--ink:#e6e9ec;--muted:#a3adb8;
--line:#3a424a;--bg:#15191d;--chip:#232a31;--banner:#3a2a12}}
body{font:14px/1.45 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:var(--ink);background:var(--bg);
max-width:1100px;margin:0 auto;padding:16px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px;border-bottom:1px solid var(--line);
padding-bottom:4px}h3{font-size:15px;margin:16px 0 6px}
.meta{color:var(--muted);font-size:12px}.disc{background:var(--chip);padding:8px 10px;border-radius:6px;
font-size:12px;color:var(--muted);margin:10px 0}.banner{background:var(--banner);padding:8px 10px;
border-radius:6px;font-size:13px;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:12.5px;margin:6px 0}th,td{border-bottom:1px solid
var(--line);padding:4px 6px;text-align:left;vertical-align:top}th{color:var(--muted);font-weight:600}
td.n{text-align:right;font-variant-numeric:tabular-nums}.flag{margin:3px 0}.sev{display:inline-block;
font-size:11px;padding:1px 6px;border-radius:10px;margin-right:6px;color:#fff}.attention{background:var(--warn)}
.note{background:var(--note)}.experimental{background:var(--exp)}.na{color:var(--warn)}.off{color:var(--muted)}
.figs{display:flex;flex-wrap:wrap;gap:8px}.figs figure{margin:0;text-align:center;font-size:11px;
color:var(--muted)}.figs img{height:220px;border-radius:4px}.odo{width:100%;max-width:720px}
.wrap{overflow-x:auto}small{color:var(--muted)}code{font-size:11.5px}
"""


def _thick(t, dep, side):
    v = ((t.get("bone") or {}).get("thickness_below_crest") or {}).get(dep, {}).get(side)
    if v is None:
        return "—"
    return _num(v, "thickness_mm")


def _env(t, side, level):
    env = ((t.get("bone") or {}).get("envelope") or {}).get(side) or {}
    if level in (env.get("not_assessed") or {}):
        return "<span class='off' title='не передається: запас не затверджено або зуб не перевірено'>—</span>"
    return _fmt(env.get(level))


def _short(h: str | None, n: int = 12) -> str:  # numeric: characters of a shortened hash
    return (h or "—")[:n]


def _grouped(items: list[dict], P, R) -> list[tuple[str, str, list[str]]]:
    """Rows of the «Обмежено» table: the values are given, so every reason reads as a limitation."""
    groups: dict[tuple, list[str]] = {}
    for it in items:
        why = "; ".join(R.text(c, "uk", P, limited=True) for c in it["reasons"])
        groups.setdefault((_key_uk(it["key"]), why), []).append(it["where"] or "увесь знімок")
    rows = [(w, why, sorted(set(where), key=lambda s: (len(s), s))) for (w, why), where in groups.items()]
    rows.sort(key=lambda r: (r[0], r[1]))
    return rows


def not_assessed_rows(result: dict, P, R) -> tuple[list[tuple[str, str, list[str]]], int, float]:
    """(what, reasons text, where) grouped, the number of not-assessed values and their share among all
    values of the report."""
    items = ST.not_assessed(result)
    groups: dict[tuple, list[str]] = {}
    for it in items:
        why = "; ".join(R.text(c, "uk", P) for c in it["reasons"])
        groups.setdefault((_key_uk(it["key"]), why), []).append(it["where"] or "увесь знімок")
    rows = [(w, why, sorted(set(where), key=lambda s: (len(s), s))) for (w, why), where in groups.items()]
    rows.sort(key=lambda r: (r[0], r[1]))
    n_values = sum(1 for _, node in ST.walk(result) for k, v in node.items()
                   if isinstance(v, (int, float)) and not isinstance(v, bool)
                   and str(k).endswith(("_mm", "_deg", "_pct", "_mm2", "_mm3", "_cm3", "_ratio")))
    share = len(items) / max(1, len(items) + n_values)
    return rows, len(items), share


BASIS_UK = {"age_under_adult": "вік на дату знімка менший, ніж вік, з якого прикус вважається постійним",
            "age_unknown": "вік невідомий — вирішують ознаки на зображенні",
            "age_unreadable": "дані про вік у заголовку є, але однозначного віку на дату знімка з них не виходить — "
                              "блок, як для дитини, доки лікар не вкаже вік",
            "age_unverified": "вік не перевірено після оновлення формату — блок, доки знімок не знеособлено знову "
                              "чи лікар не вкаже вік",
            "age_implausible": "вік неправдоподібний (понад найбільший правдоподібний) — блок, як для дитини",
            "age_no_sidecar": "поруч із томом клініки немає бічного файлу знеособлювача — невідомо, чи мав заголовок "
                              "вік: блок, як для дитини, доки бічний файл не повернуто чи знімок не знеособлено знову",
            "germs": "є зачатки: коронки зубів глибоко під оклюзійною площиною",
            "extra_objects": "у квадранті більше об'єктів зубів, ніж позицій",
            "primary_classes": "модель позначила тимчасові зуби", "no_teeth": "зубів не знайдено",
            "no_plane": "оклюзійну площину щелепи не побудовано — зачатки не перевірити",
            "unnumbered_teeth": "зуби в розмітці без нумерації", "check_failed": "перевірка прикусу не вдалася",
            "adult": "дорослий", "no_sign": "ознак тимчасового чи змінного прикусу немає"}
TYPE_UK = {"permanent": "постійний", "mixed": "змінний", "primary": "тимчасовий", "unknown": "не визначено"}
SEGMENT_UK = {"upper_right": "верхній правий", "upper_left": "верхній лівий", "lower_left": "нижній лівий",
              "lower_right": "нижній правий"}


PROBLEM_UK = {"anatomy_contradicts_header:si": "верх і низ за анатомією суперечать заголовку",
              "anatomy_contradicts_header:ap": "перед і зад за анатомією суперечать заголовку",
              "anatomy_contradicts_header:lr": "ліво-право за розміткою суперечить заголовку",
              "anatomy_not_enough:si": "верх і низ за анатомією не визначити",
              "anatomy_not_enough:ap": "перед і зад за анатомією не визначити",
              "lr_no_device_profile": "ліво-право: апарат без перевіреного профілю",
              "lr_header_not_verified": "ліво-право: профіль апарата ще не перевірено фантомом",
              "check_failed": "перевірка орієнтації не вдалася"}


def orientation_line(ori: dict | None) -> str:
    """One line on the orientation check (R-QA-04), in words only."""
    ori = ori or {}
    problems = "; ".join(PROBLEM_UK.get(x, x) for x in ori.get("problems") or [])
    st = ori.get("status")
    if st == "consistent":
        why = (ori.get("lr") or {}).get("trusted_because") or ""
        return f"Орієнтація: анатомія узгоджується із заголовком; ліво-право — за заголовком ({why})."
    if st == "confirmed":
        c = ori.get("confirmed_by") or {}
        return (f"Орієнтацію підтвердив лікар (роль: {c.get('role')}, подія {c.get('event')})"
                + (f"; підтвердження знімає: {problems}" if problems else "") + ".")
    return "Орієнтацію не підтверджено" + (f" ({problems})" if problems else "") + \
        ": сторону не підтверджено — немає номерів зубів і жодного виходу зі стороною, доки лікар не підтвердить."


def dentition_line(dent: dict | None) -> str:
    """One line on the dentition check: type and why, in words only (it is also the blocked report's)."""
    dent = dent or {}
    basis = "; ".join(BASIS_UK.get(b, b) for b in dent.get("basis", []))
    doctor = ((dent.get("age") or {}).get("source") == "doctor")
    return (f"Прикус: {TYPE_UK.get(dent.get('type'), 'не визначено')}" + (f" ({basis})" if basis else "")
            + ". Перевірка — за віком і ознаками на зображенні, зі стартовими значеннями порогів (валідацію V-03 "
              "ще не проведено)." + (" Вік на дату знімка вказав лікар: у заголовку його не прочитано." if doctor
                                     else ""))


SCAN_WARNINGS_UK = {
    "no_document": "поруч зі сканом немає документа dental-seg — статус, теги й одиниці скану не перевірено",
    "status:auto": "статус «auto»: нумерація моделі dental-seg, яку ніхто не перевіряв",
    "status:draft": "статус «draft»: чернетка dental-seg, яку ніхто не перевіряв",
    "status_unknown": "документ dental-seg не називає відомого статусу",
    "orientation_uncertain": "dental-seg не визначив орієнтації скану — його нумерація може бути дзеркальною",
    "seg_possibly_mirrored": "dental-seg позначив скан можливо дзеркальним — зуби його щелепи «обмежено»",
    "crowns_without_faces": "номери з позначеними точками, але без жодної грані, пропущено (це не коронки)",
}
# why the mirror check cannot tell (fusion.handedness): its words for the report
UNDETERMINED_UK = {
    "the two orientations fit within a crown's own fit": "скан і його дзеркальна копія лягають на КПКТ однаково в "
                                                         "межах власної похибки коронок (майже симетрична дуга)",
    "no crown to compare": "немає коронки, яку можна порівняти зі своєю дзеркальною копією",
    "the scan and the CBCT hold different teeth on the two sides":
        "скан і КПКТ мають різні зуби на двох боках дуги — частковий скан або зуб, що є лише в одному з них "
        "(коронка на імплантаті, поставлена після КПКТ, зуб, якого не знайшла сегментація), може зробити кращою "
        "будь-яку з двох орієнтацій",
}


def _changes_uk(changes) -> str:
    return ", ".join(f"{int(o)} → {int(n)}" for o, n in changes or [])


def _earlier_renumberings_uk(ren: dict) -> str:
    """The renumberings the renumbered map had been through before this one, newest first (second recheck of stages
    2-3, S-1; a map without its journal is not renumbered again - third recheck)."""
    return " ".join(f"Раніше на цій мапі (запис — у тому ж файлі перенумерації): {_changes_uk(e.get('changes'))}."
                    for e in ren.get("earlier") or [])


NO_JOURNAL_UK = ("Номери зубів КПКТ цієї мапи змінено за сканом раніше, але журналу перенумерації тут немає: які "
                 "саме зміни й хто їх підтвердив, звіт не називає (R-REV-04).")


def _fusion_inputs_html(fusion: dict, result: dict) -> list[str]:
    """What the scans were (P1-02), whether one may be mirrored (P1-03), and the CBCT numbers: the doctor's confirmed
    changes, one line each, or the scan's proposal that changed nothing (P1-01; dental-ct audit of 17.11.2026)."""
    from .fusion import problem_text

    H = []
    for i, e in enumerate(fusion.get("scan_inputs") or [], 1):
        if e.get("warnings"):
            H.append(f"<p>Скан {i}: " + "; ".join(_e(SCAN_WARNINGS_UK.get(w, w)) for w in e["warnings"]) + ".</p>")
    names = {"upper": "верхньої", "lower": "нижньої"}
    doubtful = []
    for jaw in ("upper", "lower"):
        h = (fusion.get(jaw) or {}).get("handedness") or {}
        if h.get("possibly_mirrored"):
            doubtful.append(jaw)
            why = ("його дзеркальна копія (ліво-право, номери на другий бік) лягає на КПКТ краще "
                   f"({_fmt(h.get('mirrored_copy_crown_fit_mean_mm'), 3)} проти {_fmt(h.get('crown_fit_mean_mm'), 3)} "
                   "мм)" if h.get("state") == "mirrored_copy_fits_better" else "так позначив dental-seg")
            H.append(f"<p class='warn'><b>Скан {names[jaw]} щелепи може бути дзеркальним:</b> {why}. Зуби цієї щелепи "
                     "в файлі для планувальника — «обмежено». Перш ніж підтверджувати зміну номерів КПКТ за цим "
                     "сканом, перевірте його експорт.</p>")
        elif h.get("state") == "undetermined":
            doubtful.append(jaw)
            why = str(h.get("why") or "")
            sets = h.get("tooth_sets") or {}
            # the reason the check gives, never a near-symmetric arch for a copy that did not register (mutant S2c)
            how = UNDETERMINED_UK.get(why) or (
                "дзеркальну копію скану не вдалося зареєструвати на КПКТ, тож порівняти немає з чим"
                if why.startswith("the mirrored copy does not register") else "перевірка не дала відповіді")
            if sets.get("cbct_teeth_the_scan_lacks"):         # which teeth (recheck of stages 2-3, N1)
                how += " (у скані немає " + ", ".join(str(int(f)) for f in sets["cbct_teeth_the_scan_lacks"]) + \
                    ", які є на КПКТ, а їхні пари з другого боку в ньому є)"
            H.append(f"<p class='warn'>Не визначено, чи скан {names[jaw]} щелепи не дзеркальний: {how}. Зуби цієї "
                     "щелепи в файлі для планувальника — «обмежено»; перш ніж підтверджувати зміну номерів за цим "
                     "сканом, перевірте його сторону.</p>")
    ren = ((result.get("provenance") or {}).get("inputs") or {}).get("renumbering")
    prop = fusion.get("numbering_proposal") or {}
    if ren and ren.get("journal") == "not_found":
        H.append(f"<p>{NO_JOURNAL_UK}</p>")
    elif ren:
        # who confirmed it is in <ID>_renumbering.json only, as for the orientation (review of stages 2-3, minor 4)
        H.append("<p>Номери зубів КПКТ змінено за сканом — підтвердив лікар (запис — у файлі перенумерації; R-FUS-01, "
                 "R-REV-04):</p><ul>" +
                 "".join(f"<li>{int(o)} → {int(n)}</li>" for o, n in ren.get("changes") or []) + "</ul>")
        if ren.get("earlier"):
            H.append(f"<p>{_earlier_renumberings_uk(ren)}</p>")
        # the jaws the record names - the first fusion pass's, on the map's numbers before the change, as the journal
        # says (second recheck of stages 2-3, m-2); a record without them: this fusion's
        recorded = "jaws_with_doubtful_scan_side" in ren
        moved = [j for j in ren["jaws_with_doubtful_scan_side"] if j in names] if recorded else \
            sorted({L.jaw_of(int(o)) for o, _ in ren.get("changes") or []} & set(doubtful))
        if moved:
            H.append("<p class='warn'>Зміну підтверджено для щелепи, скан якої може бути дзеркальним чи сторону "
                     "якого не визначено (" + ", ".join(names[j] for j in moved) + ")"
                     + (" — так сказав перший прохід злиття, на номерах мапи до зміни й без аналізу (зуб, якого "
                        "аналіз ще не бачив глибоко під оклюзійною площиною, рахувався відсутнім у скані); запис "
                        "зміни каже те саме" if recorded else "") + ".</p>")
    if prop.get("changes"):
        pairs = ", ".join(f"{int(o)} → {int(n)}" for o, n in prop["changes"])
        H.append(f"<p>Номери КПКТ не змінено (R-FUS-01): скан пропонує {pairs}. " + (
            "Таку зміну не застосувати: " + "; ".join(_e(problem_text(q, "uk")) for q in prop.get("problems") or [])
            + "." if prop.get("problems") else
            "Застосовує лише лікар, який перевірив скан: <code>--confirm-renumbering "
            + ",".join(f"{int(o)}:{int(n)}" for o, n in prop["changes"]) + " --by &lt;ID&gt;</code>.") + "</p>")
    return H


def build_report(result: dict, out_html, fusion: dict | None = None, seg_info: dict | None = None,
                 figures: bool = True, max_figures: int = 24, config_dir=None) -> Path:  # numeric: no result
    from .analysis.pipeline import is_blocked

    if is_blocked(result):          # also a result whose checks did not clear it, without the "blocked" key (m6)
        return blocked_report(result, out_html, seg_info=seg_info, config_dir=config_dir)
    case = result.get("_case")
    frames = result.get("_frames") or {}
    P = case.P if case is not None else load_params(config_dir)
    R = load_reasons(config_dir)
    teeth = {int(k): v for k, v in result["teeth"].items()}
    flags = result.get("flags", [])
    research = result.get("mode") == "research"
    sid = result.get("study_id") or result.get("case_id")
    H = []
    H.append(f"<!doctype html><html lang='uk'><head><meta charset='utf-8'><meta name='viewport' "
             f"content='width=device-width,initial-scale=1'><title>Аналіз КПКТ {_e(sid)}"
             f"</title><style>{CSS}</style></head><body>")
    H.append(f"<h1>Аналіз КПКТ — {_e(sid)}</h1>")
    grid = result.get("grid", {})
    model = (seg_info or {}).get("model_kind", "розмітка з файлу")
    res = result.get("resolution") or {}
    H.append(f"<div class='meta'>Воксель {_fmt(grid.get('spacing_mm', [0])[0], 2)} мм · "
             f"межа роздільності {_fmt(res.get('limit_mm'), 2)} мм · сегментація: {_e(model)} · "
             f"зубів знайдено: {len(teeth)} · перевірка лікарем: не перевірено</div>")
    if research:
        H.append("<div class='banner'><b>Research use only.</b> Режим «дослідження»: є експериментальні "
                 "ознаки без валідації; для клінічних рішень не використовувати.</div>")
    H.append("<div class='banner'>Перша версія аналізу (v0) після виправлень: числа без інтервалів "
             "невизначеності й без перевірки на знімках клініки. Для клінічних рішень не використовувати "
             "(OQ10 а). Вердикти, пороги яких ще не затверджено, вимкнено — їх перелічено нижче, і "
             "відсутність позначки не означає, що проблеми немає.</div>")
    H.append("<div class='disc'>Інструмент підтримки рішень. Усі позначки — привід перевірити знімок, "
             "а не діагноз. Товщини й відстані, менші за межу роздільності, — «н/в» (не визначено), а не 0 мм. "
             "</div>")
    H.append(QA_NOT_RUN_HTML)
    H.append(VALIDATION_HTML)
    dent = (result.get("qa") or {}).get("dentition")
    H.append(f"<p class='meta'>{_e(orientation_line((result.get('qa') or {}).get('orientation')))} "
             f"{_e(dentition_line(dent))}</p>")
    ren = ((result.get("provenance") or {}).get("inputs") or {}).get("renumbering")
    if ren and not fusion:
        # a map renumbered from the scan earlier, analysed without a scan now (recheck of stages 2-3, N2): its numbers
        # are the doctor's confirmed change - the fusion section says so when there is a scan; without its journal, the
        # report says that and no change (second recheck, m-1, m-4)
        H.append(f"<p class='meta'>{NO_JOURNAL_UK}</p>" if ren.get("journal") == "not_found" else
                 "<p class='meta'>Номери зубів КПКТ цієї мапи змінено за сканом раніше — підтвердив лікар (запис — у "
                 "файлі перенумерації; R-FUS-01, R-REV-04): " + _changes_uk(ren.get("changes")) + "."
                 + (" " + _earlier_renumberings_uk(ren) if ren.get("earlier") else "") + "</p>")
    segs = (dent or {}).get("segments") or {}
    if segs:
        H.append("<div class='banner'>Номери зубів квадрантів " + ", ".join(SEGMENT_UK.get(k, k) for k in segs)
                 + " не оцінено: " + _e(R.text("no_class:primary_tooth", "uk", P)) + " — можливий тимчасовий зуб "
                 "поруч із ретенованим постійним або надкомплектний зуб. Ці зуби не передаються в планувальник; "
                 "у таблицях їхні номери позначено «номер?».</div>")

    # ---- findings
    H.append("<h2>Головне</h2>")
    if not flags:
        H.append("<p>Позначок немає.</p>")
    unsure = {f for f, t in teeth.items() if (t.get("not_assessed") or {}).get("numbering")}
    for f in flags:
        sev = f.get("severity", "note")
        mark = " (номер?)" if f.get("fdi") in unsure else ""          # m11: a number that may be a primary tooth's
        H.append(f"<div class='flag'><span class='sev {sev}'>{SEV_UK.get(sev, sev)}</span>{_e(f['text'])}{mark}"
                 "</div>")

    # ---- odontogram
    H.append("<h2>Зубна формула</h2><div class='wrap'>" + odontogram_svg(result) + "</div>")
    H.append("<small>кор — коронка (реставрація), нпл — нижче оклюзійної площини, імп — імплант, "
             "! — є позначка, «—» — зуба немає, «?» після номера — номер не оцінено. Ліворуч на схемі — права "
             "сторона пацієнта.</small>")

    # ---- per-tooth table
    with_pulp = any(t.get("pulp") is not None for t in teeth.values())
    lv = [f"{x:.1f}" for x in P["bone_levels_mm"]]
    lv_txt = "/".join(f"{x:g}" for x in P["bone_levels_mm"])
    H.append("<h2>Зуби: корені, нахили, кістка</h2><div class='wrap'><table><tr><th>Зуб</th>"
             "<th>Корінь, мм</th><th>Коронка/корінь</th><th>Корені</th><th>Ангуляція°</th>"
             f"<th>Торк°</th><th>ЕЦМ→гребінь, мм</th><th>Вестиб. {lv_txt} мм</th><th>Орал. {lv_txt} мм</th>"
             "<th>Межа вестиб. шийка/верх.</th><th>Межа орал. шийка/верх.</th><th>ЕЦМ</th>"
             + ("<th>Пульпа, мм³</th>" if with_pulp else "") + "</tr>")
    for f in sorted(teeth, key=lambda x: (L.jaw_of(x) != "upper", L.arch_order(L.jaw_of(x)).index(x))):
        t = teeth[f]
        cej = t.get("cej") or {}
        cej_m = "за емаллю" if cej.get("method") == "enamel" else \
            "не знайдено (виміри від ЕЦМ не оцінено)" if cej.get("method") else "—"
        num = f"{f} (номер?)" if (t.get("not_assessed") or {}).get("numbering") else f"{f}"
        H.append(
            f"<tr><td>{num}</td><td class='n'>{_num(t, 'root_length_mm')}</td>"
            f"<td class='n'>{_num(t, 'crown_root_ratio', 2)}</td><td class='n'>{t.get('n_roots', '—')}</td>"
            f"<td class='n'>{_fmt(t.get('angulation_deg'))}</td><td class='n'>{_fmt(t.get('inclination_deg'))}</td>"
            f"<td class='n'>{_num(t, 'cej_to_crest_mm')}</td>"
            f"<td>{' / '.join(_thick(t, d, 'buccal') for d in lv)}</td>"
            f"<td>{' / '.join(_thick(t, d, 'lingual') for d in lv)}</td>"
            f"<td>{_env(t, 'buccal', 'cervical')} / {_env(t, 'buccal', 'apical')}</td>"
            f"<td>{_env(t, 'lingual', 'cervical')} / {_env(t, 'lingual', 'apical')}</td><td>{cej_m}</td>"
            + (f"<td class='n'>{_num(t.get('pulp') or {}, 'volume_mm3')}</td>" if with_pulp else "")
            + "</tr>")
    H.append("</table></div><small>Ангуляція: + коронка нахилена мезіально; торк: + коронка "
             "вестибулярно; обидва відносно перпендикуляра до оклюзійної площини щелепи. Товщина кістки — "
             f"на {lv_txt} мм нижче гребеня; «н/в» — тонша за межу роздільності або кістки на промені не знайдено. "
             "«Межа» — скільки корінь може зміститися до кортикальної пластинки (товщина мінус запас): "
             "до затвердження запасу й перевірки зуба лікарем не обчислюється й у планувальник не "
             "передається.</small>")

    # ---- sections
    if figures and case is not None:
        chosen = [f["fdi"] for f in flags if f.get("severity") == "attention" and "fdi" in f]
        chosen += [f for f in (11, 21, 31, 41, 12, 22, 32, 42) if f in teeth]  # numeric: FDI codes (incisors)
        seen, order = set(), []
        for f in chosen:
            if f in teeth and f not in seen and teeth[f].get("bone"):
                seen.add(f)
                order.append(f)
        from .analysis.frame import frame_for
        figs = []
        for f in order[:max_figures]:
            fr = frame_for(frames, f)
            if fr is None:
                continue
            png = tooth_section_png(case, teeth[f], fr)
            if png:
                figs.append((f, base64.b64encode(png).decode()))
        if figs:
            H.append("<h2>Вестибуло-оральні зрізи</h2><div class='figs'>")
            for f, b64 in figs:
                H.append(f"<figure><img alt='Зріз зуба {f}, {patient_side(f)}' src='data:image/png;base64,{b64}'>"
                         f"<figcaption class='fig-meta'>{f} · {patient_side(f)} · лінійка {SCALE_BAR_MM:.0f} мм"
                         "</figcaption></figure>")
            H.append("</div><small>Жовтий — зуб, блакитний — кістка, червоний — канал, зелений — пазуха; "
                     "цифри — товщина кістки, мм («н/в» — не визначено).</small>")

    # ---- neighbours
    pairs = result.get("pairs", {})
    risk_uk = {"low": "низький", "moderate": "помірний", "high": "високий"}
    prox_uk = {"none": "ні", "attention": "увага", "critical": "критично"}
    H.append("<h2>Сусідні зуби</h2><div class='wrap'><table><tr><th>Пара</th><th>Між коренями, мм</th>"
             "<th>Корені близько</th><th>Різниця нахилів°</th><th>Контакт→гребінь, мм</th>"
             "<th>Ризик «чорного трикутника»</th></tr>")
    par = {tuple(p["pair"]): p for p in pairs.get("parallelism", [])}
    inter = {tuple(p["pair"]): p for p in pairs.get("interdental", [])}
    for p in pairs.get("root_proximity", []):
        k = tuple(p["pair"])
        d = _num(p, "min_root_distance_mm")
        if p.get("suspicion") == ST.POSSIBLE_CONTACT:
            d += " (можливий контакт)"
        idd = inter.get(k, {})
        c2c = _num(idd, "contact_to_crest_mm") if idd else "—"
        papilla = "—" if not idd else NA_CELL if "papilla_risk" in (idd.get("not_assessed") or {}) else \
            _verdict(idd, "papilla_risk", risk_uk)
        H.append(f"<tr><td>{k[0]}–{k[1]}</td><td class='n'>{d}</td><td>{_verdict(p, 'proximity', prox_uk)}</td>"
                 f"<td class='n'>{_fmt(par.get(k, {}).get('md_angle_difference_deg'))}</td>"
                 f"<td class='n'>{c2c}</td><td>{papilla}</td></tr>")
    H.append("</table></div><small>Відстань між коренями — між центрами найближчих вокселів, без поправок; "
             "справжня може бути меншою до одного вокселя. Ризик «чорного трикутника» — за відстанню від "
             "контакту до гребеня (Tarnow 1992).</small>")
    tads = result.get("structures", {}).get("tad_sites", [])
    if tads:
        levels = [f"{x:.0f}" for x in P["tad_levels_mm"]]
        H.append("<h3>Місця для мінігвинтів (міжкореневий проміжок, мм)</h3><div class='wrap'><table>"
                 "<tr><th>Пара</th>" + "".join(f"<th>{k} мм</th>" for k in levels) + "<th>Висновок</th></tr>")
        suit_uk = {"suitable": "придатне", "borderline": "межове", "not suitable": "непридатне"}
        for s in tads:
            v = s["inter_radicular_mm"]
            H.append(f"<tr><td>{s['pair'][0]}–{s['pair'][1]}</td>" + "".join(
                f"<td class='n'>{NA_CELL if f'inter_radicular_mm.{k}' in (s.get('not_assessed') or {}) else _fmt(v.get(k))}</td>"
                for k in levels) + f"<td>{_verdict(s, 'suitability', suit_uk)}</td></tr>")
        H.append("</table></div><small>Глибина — від міжзубного гребеня.</small>")

    # ---- structures
    st = result.get("structures", {})
    sc = st.get("sinus_canal", {})
    if sc:
        H.append("<h2>Пазухи й канали</h2><div class='wrap'><table><tr><th>Зуб</th><th>Структура</th>"
                 "<th>Корінь→структура, мм</th><th>Верхівка→структура, мм</th><th>Висновок</th></tr>")
        rel_uk = {"separate": "окремо", "close": "близько", "contact": "контакт",
                  "possible contact (below the resolution limit)": "можливий контакт"}
        for f, r in sorted(sc.items(), key=lambda kv: int(kv[0])):
            concl = _verdict(r, "relation", rel_uk)
            if r.get("suspicion") == ST.POSSIBLE_CONTACT:
                concl = "можливий контакт — перевірити" + ("" if r.get("relation") else f" ({concl})")
            H.append(f"<tr><td>{f}</td><td>{'пазуха' if r['structure'] == 'sinus' else 'канал'}</td>"
                     f"<td class='n'>{_num(r, 'min_root_distance_mm')}</td>"
                     f"<td class='n'>{_num(r, 'apex_distance_mm')}</td><td>{concl}</td></tr>")
        H.append("</table></div>")
    er = st.get("eruption", {})
    if er:
        H.append("<h3>Зуби поза оклюзійною площиною, треті моляри</h3><div class='wrap'><table>"
                 "<tr><th>Зуб</th><th>Нижче площини, мм</th><th>Кут Winter</th><th>Клас Winter</th>"
                 "<th>Глибина (Pell–Gregory)</th><th>Корені→канал, мм</th></tr>")
        from .analysis.findings import WINTER_UK
        for f, e in sorted(er.items(), key=lambda kv: int(kv[0])):
            canal = e.get("canal") or {}
            H.append(f"<tr><td>{f}</td><td class='n'>{_fmt(e.get('tip_below_plane_mm'))}</td>"
                     f"<td class='n'>{_fmt(e.get('winter_angle_deg'), 0)}</td>"
                     f"<td>{_verdict(e, 'winter', WINTER_UK) if 'winter_angle_deg' in e else '—'}</td>"
                     f"<td>{_verdict(e, 'pell_gregory_depth') if 'winter_angle_deg' in e else '—'}</td>"
                     f"<td class='n'>{_num(canal, 'min_root_distance_mm') if canal else '—'}</td></tr>")
        H.append("</table></div>")
    sites = st.get("implant_sites", [])
    if sites:
        H.append("<h2>Ділянки відсутніх зубів</h2><div class='wrap'><table><tr><th>Ділянка</th><th>Стан</th>"
                 "<th>Простір, мм</th><th>Висота кістки, мм</th><th>Гребінь→канал чи дно пазухи, мм</th>"
                 "<th>Доступна довжина, мм</th><th>Ширина гребеня " +
                 "/".join(f"{x:.0f}" for x in P["ridge_width_levels_mm"]) + " мм</th></tr>")
        for s in sites:
            rw = s.get("ridge_width_mm") or {}
            status = {"site": "без зуба", "implant present": "імплант", "no bone found under the site":
                      "кістки не знайдено"}.get(s.get("status"), s.get("status"))
            H.append(f"<tr><td>{s['fdi']}</td><td>{_e(status)}</td><td class='n'>{_fmt(s.get('mesiodistal_space_mm'))}</td>"
                     f"<td class='n'>{_fmt(s.get('bone_height_mm'))}</td>"
                     f"<td class='n'>{_num(s, 'crest_to_canal_mm') if 'crest_to_canal_mm' in s else _num(s, 'crest_to_sinus_floor_mm')}</td>"
                     f"<td class='n'>{_verdict(s, 'available_length_mm') if s.get('status') == 'site' else '—'}</td>"
                     f"<td>{' / '.join(_fmt(rw.get(f'{x:.0f}')) for x in P['ridge_width_levels_mm'])}</td></tr>")
        H.append("</table></div><small>Доступна довжина — до каналу чи дна пазухи із запасом; поки запас "
                 "не затверджено, не обчислюється.</small>")
    tv = st.get("transverse", {})
    if tv:
        H.append("<h2>Трансверзальні розміри</h2><div class='wrap'><table><tr><th>Щелепа</th>"
                 "<th>Між коронками перших молярів</th><th>Альвеолярна ширина (фуркація)</th>"
                 "<th>Ширина на рівні верхівок</th><th>Торк молярів°</th></tr>")
        for jaw, name in (("upper", "верхня"), ("lower", "нижня")):
            v = tv.get(jaw)
            if not v:
                continue
            inc = v.get("inclination_deg", {})
            H.append(f"<tr><td>{name}</td><td class='n'>{_fmt(v.get('intermolar_crown_width_mm'))}</td>"
                     f"<td class='n'>{_fmt(v.get('alveolar_width_furcation_mm'))}</td>"
                     f"<td class='n'>{_fmt(v.get('alveolar_width_apical_mm'))}</td>"
                     f"<td>{', '.join(f'{k}: {_fmt(x)}' for k, x in inc.items())}</td></tr>")
        H.append("</table></div>")
        if tv.get("upper_minus_lower_furcation_mm") is not None:
            H.append(f"<p>Верхня мінус нижня (фуркація): {_fmt(tv['upper_minus_lower_furcation_mm'])} мм.</p>")
    H += _airway_html(st.get("airway"))

    # ---- fusion
    if fusion:
        H.append("<h2>Суміщення зі сканом</h2><div class='wrap'><table><tr><th>Щелепа</th><th>Коронок</th>"
                 "<th>Відхилення, медіана / 95%, мм</th><th>Розбіжності нумерації</th></tr>")
        for jaw, name in (("upper", "верхня"), ("lower", "нижня")):
            fj = fusion.get(jaw)
            if not fj:
                continue
            if "error" in fj:
                H.append(f"<tr><td>{name}</td><td colspan='3'>{_e(fj['error'])}</td></tr>")
                continue
            dis = ", ".join(f"скан {d['scan']} = КПКТ {d['cbct']}" for d in fj["numbering_disagreements"]) or "немає"
            H.append(f"<tr><td>{name}</td><td class='n'>{len(fj['teeth'])}</td>"
                     f"<td class='n'>{_fmt(fj['crown_fit_median_mm'], 2)} / {_fmt(fj['crown_fit_p95_mm'], 2)}</td>"
                     f"<td>{_e(dis)}</td></tr>")
        H.append("</table></div>")
        H += _fusion_inputs_html(fusion, result)
        est = fusion.get("boundary_estimated") or []
        if est:
            H.append("<p>Межа коронки й кореня оцінена непрямо (ЕЦМ за емаллю не знайдено) у зубів: "
                     + ", ".join(str(f) for f in est) + ". Їхні моделі коренів у планувальнику мають позначку "
                     "<code>boundary_estimated</code>.</p>")
        moved = [(f, e) for jaw in ("upper", "lower") for f, e in ((fusion.get(jaw) or {}).get("teeth") or {}).items()
                 if e.get("flags")]
        if moved:
            H.append("<p>Зуби з позначками суміщення: " + "; ".join(
                f"{f}: {', '.join(e['flags'])}" for f, e in moved) + ".</p>")

    # ---- not assessed and disabled checks (R-REP-04)
    rows, n_na, share = not_assessed_rows(result, P, R)
    pct = 100 * share  # numeric: a percent (unit)
    H.append(f"<h2 id='not-assessed'>Не оцінено</h2><p>Значень без оцінки — {n_na} "
             f"({_fmt(pct, 0)} % усіх значень звіту). Причина — людською мовою; місце — зуб, пара чи ділянка."
             "</p><div class='wrap'><table class='na-table'><tr><th>Що</th><th>Чому</th><th>Де</th></tr>")
    for what, why, where in rows:
        H.append(f"<tr><td>{_e(what)}</td><td>{_e(why)}</td><td>{_e(', '.join(where))}</td></tr>")
    H.append("</table></div>")
    lim = ST.limited(result)
    if lim:
        H.append(f"<h3 id='limited'>Обмежено</h3><p>Значень з обмеженням — {len(lim)}: їх показано в таблицях, "
                 "але з причиною нижче.</p><div class='wrap'><table class='lim-table'><tr><th>Що</th><th>Чому</th>"
                 "<th>Де</th></tr>")
        for what, why, where in _grouped(lim, P, R):
            H.append(f"<tr><td>{_e(what)}</td><td>{_e(why)}</td><td>{_e(', '.join(where))}</td></tr>")
        H.append("</table></div>")
    dis = ST.disabled_verdicts(result)
    H.append("<h2 id='disabled'>Вимкнені перевірки (пороги не затверджено)</h2><p>Ці вердикти не "
             "видаються, доки ви не затвердите їхні пороги в <code>configs/thresholds.yaml</code> (Q8 а); "
             "виміри під ними є в таблицях.</p><div class='wrap'><table class='off-table'><tr><th>Перевірка</th>"
             "<th>Поріг</th><th>Скільки разів</th></tr>")
    for key, v in sorted(dis.items(), key=lambda kv: VERDICT_UK.get(kv[0], kv[0])):
        labels = "; ".join(P.param(n).label_uk for n in v["params"] if n in P)
        H.append(f"<tr><td>{_e(VERDICT_UK.get(key, key))}</td><td>{_e(labels)}</td><td class='n'>{v['count']}</td></tr>")
    H.append("</table></div>")

    # ---- methods
    H.append("<h2>Як виміряно</h2><ul>"
             "<li>Вісь зуба — від середини верхівок до центру коронкової частини; кути — відносно "
             "перпендикуляра до оклюзійної площини своєї щелепи.</li>"
             "<li>ЕЦМ (емалево-цементна межа) — за кінцем емалі на КПКТ. Якщо емалі не видно (коронка, пломба, "
             "артефакти), ЕЦМ «не знайдено»: від неї нічого не міряється (довжина кореня й коронки, "
             "співвідношення, ЕЦМ → гребінь, дегісценції), а модель кореня для планувальника має позначку "
             "«межа оцінена непрямо».</li>"
             "<li>Гребінь — рівень, з якого поверхня кореня дотикається до кістки; товщина кістки — "
             "на променях від кореня перпендикулярно до осі.</li>"
             f"<li>Межа роздільності цього знімка — {_fmt(res.get('limit_mm'), 2)} мм: найбільше з двох вокселів "
             "і 0,6 мм (Rédua 2020). Товщини й найменші відстані, менші за неї, не визначено; для відстані до "
             "каналу чи пазухи це «можливий контакт — перевірити».</li>"
             "<li>Пороги вердиктів (дегісценція, фенестрація, тонка кістка, близькість коренів, канал і пазуха, "
             "класи третіх молярів, запаси імплантації, мінігвинти, дихальні шляхи) — у "
             "<code>configs/thresholds.yaml</code>; поки вони не затверджені, вердиктів немає.</li>"
             "<li>Обмеження КПКТ: тонка кістка може бути не видна; метал дає артефакти.</li></ul>")
    H.append("<small>Сегментація навчена на ToothFairy3 (з дозволу власників) чи ToothFairy2 "
             "(CC BY-SA; Bolelli та ін., CVPR 2025) і/або DentalSegmentator (CC BY 4.0; Dot та ін., "
             "J Dent 2024).</small>")

    # ---- versions (R-REP-05)
    H += _versions_html(result, research)
    H.append("</body></html>")
    out = Path(out_html)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(H), encoding="utf-8")
    return out


def _airway_html(aw: dict | None) -> list[str]:
    if not aw:
        return []
    return ["<h2>Дихальні шляхи</h2>",
            f"<p>Об'єм глотки в полі зору {_fmt(aw.get('volume_cm3'))} см³; найменша площа перерізу "
            f"{_fmt(aw.get('min_area_mm2'), 0)} мм²"
            + (f" на {_fmt(aw.get('min_area_level_vs_occlusal_plane_mm'))} мм відносно оклюзійної площини"
               if aw.get("min_area_level_vs_occlusal_plane_mm") is not None else "")
            + (". Глотка обрізана краєм поля зору, тож значення обмежені." if aw.get("complete_in_fov") is False
               else ".")
            + " Маска — клас сегментації, без порогу сірого. Значення залежать від положення голови, "
              "язика й фази дихання.</p>"]


def _versions_html(result: dict, research: bool) -> list[str]:
    prov = result.get("provenance") or {}
    H: list[str] = []
    sw = (prov.get("software") or {}).get("version", "—")
    cfg = prov.get("configs") or {}
    mdl = prov.get("model") or {}
    inp = prov.get("inputs") or {}
    H.append("<h2 id='versions'>Версії й статус</h2><div class='wrap'><table class='versions'>"
             f"<tr><td>Програма</td><td>dental-ct {_e(sw)}</td></tr>"
             f"<tr><td>Формат результату</td><td>{_e(result.get('schema_version', '—'))}</td></tr>"
             f"<tr><td>Режим</td><td>{'дослідження (Research use only)' if research else 'клінічний'}</td></tr>"
             f"<tr><td>Пороги (thresholds.yaml, sha256)</td><td><code>{_short(cfg.get('thresholds.yaml'))}</code></td></tr>"
             f"<tr><td>Причини (reasons.yaml, sha256)</td><td><code>{_short(cfg.get('reasons.yaml'))}</code></td></tr>"
             f"<tr><td>Модель сегментації (sha256)</td><td>{_e(mdl.get('kind') or 'розмітка з файлу')} "
             f"<code>{_short(mdl.get('sha256'))}</code></td></tr>"
             f"<tr><td>Том і розмітка (sha256)</td><td><code>{_short(inp.get('image_sha256'))}</code> · "
             f"<code>{_short(inp.get('labels_sha256'))}</code></td></tr>"
             f"<tr><td>Перевірка лікарем</td><td>{_e((result.get('review') or {}).get('status', 'auto_unreviewed'))}"
             " — ще не перевірено</td></tr>"
             f"<tr><td>Версія звіту</td><td>{REPORT_VERSION} (автоматичний, до перевірки лікарем)</td></tr>"
             "</table></div>")
    return H


# what v0 is, in both reports and in every JSON (``validation``; dental-ct audit of 17.11.2026, P1-07): R-SEG-10 (the
# segmentation is not validated on Sirona studies), R-REV-12 (no viewer tracks the review of the whole volume) - the
# second requirement unnamed: a blocked report holds no number a tooth could have
VALIDATION_HTML = ("<div class='disc'>На Sirona не валідовано: сегментацію й виміри цієї версії не перевірено на знімках "
                   "клініки (R-SEG-10). Об'єм не переглянуто повністю: переглядача, що відстежує перегляд усього об'єму, "
                   "у цій версії немає — звіт не замінює перегляду всіх зрізів лікарем.</div>")

# phase 2, section 3 (R-QA-01-15): the checks this version does not run - said in both reports, so that a missing
# mark is not read as a passed check (repo rule 6, m10)
QA_NOT_RUN_HTML = ("<div class='disc'>Перевірки якості цієї версії ще не виконуються: цілісність серії, модальність, "
                   "апарат, крок вокселя, покриття поля, метал, якість знімка й вихід за навчальні дані (невідомий "
                   "вік чи беззуба щелепа теж не позначаються) — відсутність позначки не означає, що перевірку "
                   "пройдено.</div>")


def blocked_report(result: dict, out_html, seg_info: dict | None = None, config_dir=None) -> Path:
    """The report under rule 3.6 (R-QA-08): the study, why the numbering is blocked, what is not assessed, the
    airway (it does not depend on the numbering) and the versions.  No tooth, number, plane, pair, site, figure
    or name of a tooth type - the result it is made from has none either."""
    case = result.get("_case")
    P = case.P if case is not None else load_params(config_dir)
    R = load_reasons(config_dir)
    research = result.get("mode") == "research"
    sid = result.get("study_id") or result.get("case_id")
    dent = (result.get("qa") or {}).get("dentition") or {}
    grid = result.get("grid", {})
    res = result.get("resolution") or {}
    model = (seg_info or {}).get("model_kind", "розмітка з файлу")
    H = [f"<!doctype html><html lang='uk'><head><meta charset='utf-8'><meta name='viewport' "
         f"content='width=device-width,initial-scale=1'><title>Аналіз КПКТ {_e(sid)}</title><style>{CSS}</style>"
         f"</head><body>", f"<h1>Аналіз КПКТ — {_e(sid)}</h1>",
         f"<div class='meta'>Воксель {_fmt(grid.get('spacing_mm', [0])[0], 2)} мм · межа "
         f"роздільності {_fmt(res.get('limit_mm'), 2)} мм · сегментація: {_e(model)} · перевірка лікарем: не "
         "перевірено</div>"]
    if research:
        H.append("<div class='banner'><b>Research use only.</b> Режим «дослідження»: для клінічних рішень не "
                 "використовувати.</div>")
    ori = (result.get("qa") or {}).get("orientation")
    from .qa import dentition as DQ
    from .qa import orientation as OQ

    why = list((result.get("blocked") or {}).get("reasons") or [])
    if not why:                       # a result without the "blocked" key whose checks did not clear it (m6)
        why = (["mixed_dentition"] if DQ.blocked(dent or None) else []) + \
            (["orientation_unconfirmed"] if OQ.unconfirmed(ori) else [])
    head = []
    if "mixed_dentition" in why:
        head.append("<b>Нумерацію зубів заблоковано (правило 3.6).</b> " + _e(R.text("mixed_dentition", "uk", P))
                    + ". " + _e(dentition_line(dent)))
    if "orientation_unconfirmed" in why:
        head.append("<b>Орієнтацію знімка не підтверджено.</b> " + _e(R.text("orientation_unconfirmed", "uk", P))
                    + ". " + _e(orientation_line(ori)) + " Підтвердження — <code>dentalct confirm-orientation</code>.")
    mask = "без номерів і сторін (зуби — «верхні» й «нижні зуби», канал — «сторона не визначена», пазух немає)" \
        if (result.get("blocked") or {}).get("unsided") or "orientation_unconfirmed" in why \
        else "без номерів (класи «верхні зуби» й «нижні зуби»)"
    H.append("<div class='banner'>" + "<br>".join(head)
             + " Тож у звіті й файлах немає зубів, номерів, площин, пар, ділянок і злиття зі сканом, а маска "
               f"сегментації — {mask}. Контроль якості — обмежений. Для клінічних рішень не використовувати "
               "(OQ10 а).</div>")
    H.append(QA_NOT_RUN_HTML)
    H.append(VALIDATION_HTML)
    H += _airway_html((result.get("structures") or {}).get("airway"))
    rows, n_na, _ = not_assessed_rows(result, P, R)
    H.append(f"<h2 id='not-assessed'>Не оцінено</h2><p>Пунктів без оцінки — {n_na}.</p><div class='wrap'>"
             "<table class='na-table'><tr><th>Що</th><th>Чому</th></tr>")
    for what, why, _where in rows:
        H.append(f"<tr><td>{_e(what)}</td><td>{_e(why)}</td></tr>")
    H.append("</table></div>")
    H += _versions_html(result, research)
    H.append("</body></html>")
    out = Path(out_html)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(H), encoding="utf-8")
    return out
