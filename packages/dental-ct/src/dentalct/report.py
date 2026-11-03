"""Clinician report: one self-contained HTML file in Ukrainian (figures embedded).

Contents: key findings, odontogram, per-tooth table (roots, angles, bone), bucco-lingual sections
through flagged teeth and the incisors, neighbouring teeth (root proximity, papilla, mini-screw
sites), sinus and canal, unerupted teeth, implant sites, transverse widths, airway, fusion quality,
methods and limitations.  Patient-identifying data never enters the report (only the anonymous ID).
"""

from __future__ import annotations

import base64
import datetime as dt
import html
import io
from pathlib import Path

import numpy as np

from . import labels as L

SEV_UK = {"attention": "Увага", "note": "Примітка", "experimental": "Експериментально"}
SIDE_UK = {"buccal": "вестиб.", "lingual": "орал."}


def _e(x) -> str:
    return html.escape(str(x))


def _fmt(x, nd=1, dash="—"):
    if x is None:
        return dash
    if isinstance(x, float):
        return f"{x:.{nd}f}".replace(".", ",")
    return str(x)


# ----------------------------------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------------------------------

def tooth_section_png(case, t: dict, fr, half_width: float = 10.0, margin: float = 3.0) -> bytes | None:
    """Bucco-lingual section through the tooth axis: grey levels + tooth/bone/canal outlines and the
    thickness measurements."""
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
    P = apex[None, None] + H[..., None] * a + W[..., None] * b
    flat = P.reshape(-1, 3)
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
            ax.contour(ws, hs, m.astype(float), levels=[0.5], colors=[color], linewidths=lw,
                       linestyles=ls)
    contour(lab == t["fdi"], "#ffd23f", 1.2)
    contour(np.isin(lab, L.JAWBONES), "#4cc9f0", 0.9)
    contour(np.isin(lab, [L.CANAL_LEFT, L.CANAL_RIGHT]), "#ef476f", 1.0)
    contour(np.isin(lab, [L.SINUS_LEFT, L.SINUS_RIGHT]), "#06d6a0", 1.0)

    def yv(h):
        return h if not upper else (hs[-1] + hs[0] - h)
    cej = (t.get("cej") or {}).get("height_mm")
    crest = (t.get("crest") or {}).get("height_mm")
    if cej is not None:
        ax.axhline(yv(cej), color="#ffd23f", lw=0.6, ls=":")
        ax.text(ws[0] + 0.3, yv(cej) + 0.3, "ЕЦМ", color="#ffd23f", fontsize=6)
    if crest is not None:
        ax.axhline(yv(crest), color="#4cc9f0", lw=0.6, ls="--")
        ax.text(ws[0] + 0.3, yv(crest) - 1.1, "гребінь", color="#4cc9f0", fontsize=6)
        bone = (t.get("bone") or {}).get("thickness_below_crest") or {}
        for dep, sides in bone.items():
            h = crest - float(dep)
            for side, v in sides.items():
                x = v.get("thickness_mm")
                if x is None:
                    continue
                sgn = 1 if side == "buccal" else -1
                ax.text(sgn * (half_width - 0.4), yv(h), _fmt(x, 1), color="white", fontsize=6,
                        ha="right" if sgn > 0 else "left", va="center",
                        bbox=dict(facecolor="#d62828" if x < 0.5 else "#333", alpha=0.7, lw=0, pad=1))
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(f"{t['fdi']}", fontsize=8, color="#222")
    ax.text(ws[-1] - 0.3, hs[0] + 0.5 if not upper else hs[-1] - 1.2, "вестиб.", color="w",
            fontsize=6, ha="right")
    ax.text(ws[0] + 0.3, hs[0] + 0.5 if not upper else hs[-1] - 1.2, "орал.", color="w", fontsize=6)
    fig.tight_layout(pad=0.2)
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def odontogram_svg(result: dict) -> str:
    teeth = result["teeth"]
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
    parts = [f'<svg viewBox="0 0 {16 * (w + gap) + 20} {2 * (h + 26) + 10}" '
             'xmlns="http://www.w3.org/2000/svg" class="odo" role="img" aria-label="Зубна формула">']
    for r, row in enumerate(rows):
        y = 10 + r * (h + 26)
        for i, f in enumerate(row):
            x = 10 + i * (w + gap) + (10 if i >= 8 else 0)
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
                if str(f) in erupt or f in erupt:
                    fill, txt = "#e6e0f8", "рет"
                if f in att:
                    fill = "#fde2e1" if not txt else fill
                    txt = txt or "!"
            parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" '
                         f'stroke="#9aa5b1" class="{cls}"/>')
            parts.append(f'<text x="{x + w / 2}" y="{y + h + 14}" text-anchor="middle" '
                         f'font-size="11" fill="#333">{f}</text>')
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
--exp:#7a5af8;--chip:#f2f4f7}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--ink:#e6e9ec;--muted:#a3adb8;
--line:#3a424a;--bg:#15191d;--chip:#232a31}}
body{font:14px/1.45 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:var(--ink);background:var(--bg);
max-width:1100px;margin:0 auto;padding:16px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px;border-bottom:1px solid var(--line);
padding-bottom:4px}h3{font-size:15px;margin:16px 0 6px}
.meta{color:var(--muted);font-size:12px}.disc{background:var(--chip);padding:8px 10px;border-radius:6px;
font-size:12px;color:var(--muted);margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:12.5px;margin:6px 0}th,td{border-bottom:1px solid
var(--line);padding:4px 6px;text-align:left;vertical-align:top}th{color:var(--muted);font-weight:600}
td.n{text-align:right;font-variant-numeric:tabular-nums}.flag{margin:3px 0}.sev{display:inline-block;
font-size:11px;padding:1px 6px;border-radius:10px;margin-right:6px;color:#fff}.attention{background:var(--warn)}
.note{background:var(--note)}.experimental{background:var(--exp)}.thin{color:var(--warn);font-weight:600}
.figs{display:flex;flex-wrap:wrap;gap:8px}.figs figure{margin:0;text-align:center;font-size:11px;
color:var(--muted)}.figs img{height:220px;border-radius:4px}.odo{width:100%;max-width:720px}
.wrap{overflow-x:auto}small{color:var(--muted)}
"""


def _thick(t, dep, side):
    v = ((t.get("bone") or {}).get("thickness_below_crest") or {}).get(dep, {}).get(side, {})
    x = v.get("thickness_mm")
    if x is None:
        return "—"
    cls = ' class="thin"' if x < 0.5 else ""
    return f"<span{cls}>{_fmt(x, 1)}</span>"


def build_report(result: dict, out_html, fusion: dict | None = None, seg_info: dict | None = None,
                 figures: bool = True, max_figures: int = 24) -> Path:
    case = result.get("_case")
    frames = result.get("_frames") or {}
    teeth = {int(k): v for k, v in result["teeth"].items()}
    flags = result.get("flags", [])
    now = dt.datetime.now().strftime("%d.%m.%Y %H:%M")
    H = []
    H.append(f"<!doctype html><html lang='uk'><head><meta charset='utf-8'><meta name='viewport' "
             f"content='width=device-width,initial-scale=1'><title>Аналіз КПКТ {_e(result['case_id'])}"
             f"</title><style>{CSS}</style></head><body>")
    H.append(f"<h1>Аналіз КПКТ — {_e(result['case_id'])}</h1>")
    grid = result.get("grid", {})
    model = (seg_info or {}).get("model_kind", "розмітка з файлу")
    H.append(f"<div class='meta'>Сформовано {now} · воксель {_fmt(grid.get('spacing_mm', [0])[0], 2)} мм · "
             f"сегментація: {_e(model)} · зубів знайдено: {len(teeth)}</div>")
    H.append("<div class='disc'>Інструмент підтримки рішень. Усі позначки — привід перевірити знімок, "
             "а не діагноз. Кістку тоншу за ~0,6 мм КПКТ показує ненадійно.</div>")

    # ---- findings
    H.append("<h2>Головне</h2>")
    if not flags:
        H.append("<p>Позначок немає.</p>")
    for f in flags:
        sev = f.get("severity", "note")
        H.append(f"<div class='flag'><span class='sev {sev}'>{SEV_UK.get(sev, sev)}</span>{_e(f['text'])}</div>")

    # ---- odontogram
    H.append("<h2>Зубна формула</h2><div class='wrap'>" + odontogram_svg(result) + "</div>")
    H.append("<small>кор — коронка (реставрація), рет — нижче оклюзійної площини, імп — імплант, "
             "! — є позначка, «—» — зуба немає.</small>")

    # ---- per-tooth table
    with_pulp = any(t.get("pulp") is not None for t in teeth.values())
    H.append("<h2>Зуби: корені, нахили, кістка</h2><div class='wrap'><table><tr><th>Зуб</th>"
             "<th>Корінь, мм</th><th>Коронка/корінь</th><th>Корені</th><th>Ангуляція°</th>"
             "<th>Торк°</th><th>ЕЦМ→гребінь, мм</th><th>Вестиб. 3/6/9 мм</th><th>Орал. 3/6/9 мм</th>"
             "<th>Запас вестиб. шийка/верх.</th><th>Запас орал. шийка/верх.</th><th>ЕЦМ</th>"
             + ("<th>Пульпа, мм³</th>" if with_pulp else "") + "</tr>")
    for f in sorted(teeth, key=lambda x: (L.jaw_of(x) != "upper", L.arch_order(L.jaw_of(x)).index(x))):
        t = teeth[f]
        env = ((t.get("bone") or {}).get("envelope")) or {}
        eb, el = env.get("buccal", {}), env.get("lingual", {})
        cej = t.get("cej") or {}
        cej_m = {"enamel": "за емаллю", "crest+1.5mm": "гребінь+1,5", "typical crown height": "типова"}.get(
            cej.get("method"), "—")
        H.append(
            f"<tr><td>{f}</td><td class='n'>{_fmt(t.get('root_length_mm'))}</td>"
            f"<td class='n'>{_fmt(t.get('crown_root_ratio'), 2)}</td><td class='n'>{t.get('n_roots', '—')}</td>"
            f"<td class='n'>{_fmt(t.get('angulation_deg'))}</td><td class='n'>{_fmt(t.get('inclination_deg'))}</td>"
            f"<td class='n'>{_fmt(t.get('cej_to_crest_mm'))}</td>"
            f"<td>{_thick(t, '3.0', 'buccal')} / {_thick(t, '6.0', 'buccal')} / {_thick(t, '9.0', 'buccal')}</td>"
            f"<td>{_thick(t, '3.0', 'lingual')} / {_thick(t, '6.0', 'lingual')} / {_thick(t, '9.0', 'lingual')}</td>"
            f"<td>{_fmt(eb.get('cervical'))} / {_fmt(eb.get('apical'))}</td>"
            f"<td>{_fmt(el.get('cervical'))} / {_fmt(el.get('apical'))}</td><td>{cej_m}</td>"
            + (f"<td class='n'>{_fmt((t.get('pulp') or {}).get('volume_mm3'))}</td>" if with_pulp else "")
            + "</tr>")
    H.append("</table></div><small>Ангуляція: + коронка нахилена мезіально; торк: + коронка "
             "вестибулярно; обидва відносно перпендикуляра до оклюзійної площини щелепи. Товщина кістки "
             "— на 3, 6 і 9 мм нижче гребеня; «запас» — товщина мінус 0,5 мм, тобто скільки корінь може "
             "зміститися до кортикальної пластинки.</small>")

    # ---- sections
    if figures and case is not None:
        chosen = [f["fdi"] for f in flags if f.get("severity") == "attention" and "fdi" in f]
        chosen += [f for f in (11, 21, 31, 41, 12, 22, 32, 42) if f in teeth]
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
                H.append(f"<figure><img alt='Зріз зуба {f}' src='data:image/png;base64,{b64}'>"
                         f"<figcaption>{f}</figcaption></figure>")
            H.append("</div><small>Жовтий — зуб, блакитний — кістка, червоний — канал, зелений — пазуха; "
                     "цифри — товщина кістки, мм (червоним — менше 0,5 мм).</small>")

    # ---- neighbours
    pairs = result.get("pairs", {})
    H.append("<h2>Сусідні зуби</h2><div class='wrap'><table><tr><th>Пара</th><th>Між коренями, мм</th>"
             "<th>Різниця нахилів°</th><th>Контакт→гребінь, мм</th><th>Ризик «чорного трикутника»</th></tr>")
    par = {tuple(p["pair"]): p for p in pairs.get("parallelism", [])}
    inter = {tuple(p["pair"]): p for p in pairs.get("interdental", [])}
    for p in pairs.get("root_proximity", []):
        k = tuple(p["pair"])
        risk = {"low": "низький", "moderate": "помірний", "high": "високий"}.get(
            inter.get(k, {}).get("papilla_risk"), "—")
        H.append(f"<tr><td>{k[0]}–{k[1]}</td><td class='n'>{_fmt(p['min_root_distance_mm'])}</td>"
                 f"<td class='n'>{_fmt(par.get(k, {}).get('md_angle_difference_deg'))}</td>"
                 f"<td class='n'>{_fmt(inter.get(k, {}).get('contact_to_crest_mm'))}</td><td>{risk}</td></tr>")
    H.append("</table></div><small>Ризик «чорного трикутника» за Tarnow (1992): ≤ 5 мм від контакту до "
             "гребеня — сосочок майже завжди заповнює простір.</small>")
    tads = result.get("structures", {}).get("tad_sites", [])
    if tads:
        H.append("<h3>Місця для мінігвинтів (міжкореневий проміжок, мм)</h3><div class='wrap'><table>"
                 "<tr><th>Пара</th><th>2 мм</th><th>4 мм</th><th>6 мм</th><th>8 мм</th><th>Висновок</th></tr>")
        uk = {"suitable": "придатне", "borderline": "межове", "not suitable": "непридатне"}
        for s in tads:
            v = s["inter_radicular_mm"]
            H.append(f"<tr><td>{s['pair'][0]}–{s['pair'][1]}</td>" + "".join(
                f"<td class='n'>{_fmt(v.get(k))}</td>" for k in ("2", "4", "6", "8")) +
                f"<td>{uk.get(s.get('suitability'), '—')}</td></tr>")
        H.append("</table></div><small>Глибина — від міжзубного гребеня. Придатне — ≥ 3 мм на 4–6 мм.</small>")

    # ---- structures
    st = result.get("structures", {})
    sc = st.get("sinus_canal", {})
    if sc:
        H.append("<h2>Пазухи й канали</h2><div class='wrap'><table><tr><th>Зуб</th><th>Структура</th>"
                 "<th>Корінь→структура, мм</th><th>Верхівка→структура, мм</th><th>Висновок</th></tr>")
        rel_uk = {"separate": "окремо", "close (<= 2 mm)": "близько (≤ 2 мм)", "contact": "контакт"}
        for f, r in sorted(sc.items(), key=lambda kv: int(kv[0])):
            rel = rel_uk.get(r["relation"], "корінь заходить у структуру")
            H.append(f"<tr><td>{f}</td><td>{'пазуха' if r['structure'] == 'sinus' else 'канал'}</td>"
                     f"<td class='n'>{_fmt(r['min_root_distance_mm'])}</td>"
                     f"<td class='n'>{_fmt(r['apex_distance_mm'])}</td><td>{rel}</td></tr>")
        H.append("</table></div>")
    er = st.get("eruption", {})
    if er:
        H.append("<h3>Зуби поза оклюзійною площиною, треті моляри</h3><div class='wrap'><table>"
                 "<tr><th>Зуб</th><th>Нижче площини, мм</th><th>Winter</th><th>Глибина (Pell–Gregory)</th>"
                 "<th>Корені→канал, мм</th></tr>")
        w_uk = {"vertical": "вертикальне", "mesioangular": "мезіоангулярне", "horizontal": "горизонтальне",
                "distoangular": "дистоангулярне", "inverted / bucco-lingual": "інвертоване"}
        for f, e in sorted(er.items(), key=lambda kv: int(kv[0])):
            H.append(f"<tr><td>{f}</td><td class='n'>{_fmt(e.get('tip_below_plane_mm'))}</td>"
                     f"<td>{w_uk.get(e.get('winter'), '—')} {('(' + _fmt(e.get('winter_angle_deg'), 0) + '°)') if e.get('winter_angle_deg') is not None else ''}</td>"
                     f"<td>{e.get('pell_gregory_depth', '—')}</td>"
                     f"<td class='n'>{_fmt((e.get('canal') or {}).get('min_root_distance_mm'))}</td></tr>")
        H.append("</table></div>")
    sites = st.get("implant_sites", [])
    if sites:
        H.append("<h2>Ділянки відсутніх зубів</h2><div class='wrap'><table><tr><th>Ділянка</th><th>Стан</th>"
                 "<th>Простір, мм</th><th>Висота кістки, мм</th><th>Доступна довжина, мм</th><th>Обмеження</th>"
                 "<th>Ширина гребеня 1/3/5 мм</th></tr>")
        lim_uk = {"canal": "канал (запас 2 мм)", "sinus floor": "дно пазухи (запас 1 мм)",
                  "end of bone": "межа кістки"}
        for s in sites:
            rw = s.get("ridge_width_mm") or {}
            status = {"site": "без зуба", "implant present": "імплант", "no bone found under the site":
                      "кістки не знайдено"}.get(s.get("status"), s.get("status"))
            H.append(f"<tr><td>{s['fdi']}</td><td>{_e(status)}</td><td class='n'>{_fmt(s.get('mesiodistal_space_mm'))}</td>"
                     f"<td class='n'>{_fmt(s.get('bone_height_mm'))}</td><td class='n'>{_fmt(s.get('available_length_mm'))}</td>"
                     f"<td>{_e(lim_uk.get(s.get('limited_by'), s.get('limited_by') or '—'))}</td>"
                     f"<td>{_fmt(rw.get('1'))} / {_fmt(rw.get('3'))} / {_fmt(rw.get('5'))}</td></tr>")
        H.append("</table></div>")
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
    aw = st.get("airway")
    if aw:
        H.append("<h2>Дихальні шляхи</h2>")
        H.append(f"<p>Об'єм глотки в полі зору {_fmt(aw.get('volume_cm3'))} см³; найменша площа перерізу "
                 f"{_fmt(aw.get('min_area_mm2'), 0)} мм²"
                 + (f" на {_fmt(aw.get('min_area_level_vs_occlusal_plane_mm'))} мм відносно оклюзійної площини"
                    if aw.get("min_area_level_vs_occlusal_plane_mm") is not None else "")
                 + (". Глотка обрізана краєм поля зору." if not aw.get("complete_in_fov") else ".")
                 + " Значення залежать від положення голови, язика й фази дихання.</p>")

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
        moved = [(f, e) for jaw in ("upper", "lower") for f, e in ((fusion.get(jaw) or {}).get("teeth") or {}).items()
                 if e.get("flags")]
        if moved:
            H.append("<p>Зуби з позначками суміщення: " + "; ".join(
                f"{f}: {', '.join(e['flags'])}" for f, e in moved) + ".</p>")

    # ---- methods
    H.append("<h2>Як виміряно</h2><ul>"
             "<li>Вісь зуба — від середини верхівок до центру коронкової третини; кути — відносно "
             "перпендикуляра до оклюзійної площини своєї щелепи.</li>"
             "<li>ЕЦМ (емалево-цементна межа) — за кінцем емалі на КПКТ; якщо емаль не видно (коронка, "
             "пломба, артефакти) — гребінь + 1,5 мм, і такі виміри позначено.</li>"
             "<li>Гребінь — рівень, з якого поверхня кореня дотикається до кістки; товщина кістки — "
             "на променях від кореня перпендикулярно до осі, з точністю до частки вокселя.</li>"
             "<li>Дегісценція — край кістки понад 2,5 мм нижче ЕЦМ і понад 1,5 мм нижче міжзубного гребеня "
             "(звичне ручне визначення — понад 2 мм; запас покриває похибку вимірювання); фенестрація — "
             "ділянка без кістки під покритим краєм.</li>"
             "<li>Ділянки імплантації — від гребеня до каналу із запасом 2 мм або до дна пазухи із "
             "запасом 1 мм (запаси налаштовуються).</li>"
             "<li>Обмеження КПКТ: тонка кістка (&lt; 0,6 мм) може бути не видна, тож дегісценції й "
             "фенестрації — це позначки ризику; метал дає артефакти.</li></ul>")
    H.append("<small>Сегментація навчена на ToothFairy3 (з дозволу власників) чи ToothFairy2 "
             "(CC BY-SA; Bolelli та ін., CVPR 2025) і/або DentalSegmentator (CC BY 4.0; Dot та ін., "
             "J Dent 2024).</small>")
    H.append("</body></html>")
    out = Path(out_html)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(H), encoding="utf-8")
    return out
