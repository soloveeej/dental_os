"""Мітки вушних олив (етап 2, крок 4; рішення Ж2, Ж5, З7).

Розмітник ставить точки контуру кожної мітки олив цефалостата — кульки чи кільця, щонайменше 6 на мітку
(``ear_rods.marks[].outline_px`` у файлі точок 1.1). Модуль підганяє до них еліпс з осями вздовж осей знімка
(геометрична підгонка; σ параметрів — із залишків) і рахує з міток:

* центральний промінь (Ж2) — головну точку знімка, куди падає перпендикуляр із джерела: центр подібності двох міток
  по кожній осі знімка c = (ρ·p_ближня − p_дальня) / (ρ − 1), ρ — відношення розмірів дальньої мітки (ближчої до
  джерела, тож більшої) і ближньої вздовж цієї осі (обидві мітки — на одній осі, перпендикулярній до детектора, —
  моє прочитання, verify). Вісь без помітної розбіжності розмірів (ρ − 1 ≤ ``rho_min_sigma``·σ: тоді й g цієї осі
  мале, а центр по ній мало важить) — середина двох центрів; одна мітка — її центр (апарат тримає вісь олив на
  центральному промені);
* відношення кроків пікселя (Ж5, З7) — лише з кульок: проєкція сфери — коло, тож відношення діаметрів еліпса вздовж x
  і y — крок рядків / крок стовпців, але лише в серединній площині. Кулька поза нею у сканувального апарата (g різне
  по осях) витягнута ще й проєкцією на ±(w/2)·|g_x − g_y| / D (≈ 5 %), і лише середнє геометричне двох кульок по
  різні боки цю витягнутість знімає (до ≈ 0,25 %): одна кулька — лише з відомим однаковим g по осях. Еліпс, повернутий
  відносно осей знімка (член xy загального конуса, |t| > ``rotation_t_max``), — не розтяг сітки пікселів: для
  відношення не береться. Кільце — його проєкція залежить від нахилу: лише для центру й ρ (обидва кільця паралельні,
  тож їхнє скорочення в ρ скорочується).

Усе — у пікселях знімка; у модельні одиниці переводить кадр (``PixelFrame``)."""
from __future__ import annotations

import math

import numpy as np

MIN_POINTS = 6                 # точок контуру на мітку: 4 параметри еліпса + щонайменше 2 ступені свободи залишку
RHO_MIN_SIGMA = 3.0            # центр подібності по осі — лише коли ρ − 1 > 3σ (моє, verify): 1/(ρ − 1) — нелінійне
AXES = "xy"
ASPECT_DISAGREE_REL = 0.02     # А1: два джерела розходяться понад 2 % — тут лише позначка (еліпс — вимір з шумом)
Z975 = 1.959964
CHI2_2_95 = 5.991465           # 95 % квантиль χ² з 2 ступенями свободи (еліпс 95 % — у перевірці на фантомах)
# 97,5 % квантиль t Стьюдента (двобічні 95 %) за ступенями свободи — стандартна таблиця; між вузлами — за 1/dof
_T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
         12: 2.179, 15: 2.131, 20: 2.086, 30: 2.042, 60: 2.000, 120: 1.980}


def t975(dof: int) -> float:
    """97.5 % quantile of Student's t with ``dof`` degrees of freedom (the table above, interpolated in 1/dof)."""
    if dof < 1:
        return math.inf
    if dof in _T975:
        return _T975[dof]
    keys = sorted(_T975)
    if dof > keys[-1]:
        lo, hi = keys[-1], math.inf
        x_lo, x_hi, y_lo, y_hi = 1.0 / lo, 0.0, _T975[lo], Z975
    else:
        lo = max(k for k in keys if k < dof)
        hi = min(k for k in keys if k > dof)
        x_lo, x_hi, y_lo, y_hi = 1.0 / lo, 1.0 / hi, _T975[lo], _T975[hi]
    x = 1.0 / dof
    return y_hi + (y_lo - y_hi) * (x - x_hi) / (x_lo - x_hi)


def _residuals(q: np.ndarray, th: np.ndarray):
    """Radial residual of the points from the axis-aligned ellipse th = (x0, y0, a, b) — |q − c|·(1 − 1/r),
    r = ‖((x − x0)/a, (y − y0)/b)‖ — and its Jacobian (n × 4)."""
    x0, y0, a, b = th
    dx, dy = q[:, 0] - x0, q[:, 1] - y0
    u, v = dx / a, dy / b
    r = np.sqrt(u * u + v * v)
    d = np.sqrt(dx * dx + dy * dy)
    e = d * (1.0 - 1.0 / r)
    dr = np.column_stack([-u / (a * r), -v / (b * r), -u * u / (a * r), -v * v / (b * r)])
    dd = np.column_stack([-dx / d, -dy / d, np.zeros_like(d), np.zeros_like(d)])
    jac = dd * (1.0 - 1.0 / r)[:, None] + (d / (r * r))[:, None] * dr
    return e, jac


def fit_outline(points_px) -> dict:
    """Axis-aligned ellipse through the outline points of one mark (pixels): centre, semi-axes along x and y, their
    covariance (4 × 4: x0, y0, a, b — from the residuals), the residual SD and the t of the xy term of a general
    conic through the same points (the rotation test)."""
    p = np.asarray(points_px, float)
    n = int(len(p))
    if n < MIN_POINTS:
        return {"ok": False, "reason": "too_few_points", "n": n}
    if not np.all(np.isfinite(p)):
        return {"ok": False, "reason": "not_finite", "n": n}
    mean = p.mean(0)
    scale = float(np.sqrt(((p - mean) ** 2).sum(1).mean()))
    if not scale > 0:
        return {"ok": False, "reason": "degenerate", "n": n}
    q = (p - mean) / scale
    # algebraic start: A x² + B y² + C x + E y = 1
    m4 = np.column_stack([q[:, 0] ** 2, q[:, 1] ** 2, q[:, 0], q[:, 1]])
    coef, *_ = np.linalg.lstsq(m4, np.ones(n), rcond=None)
    a_, b_, c_, e_ = (float(x) for x in coef)
    if not (a_ > 0 and b_ > 0):
        return {"ok": False, "reason": "not_an_ellipse", "n": n}
    x0, y0 = -c_ / (2 * a_), -e_ / (2 * b_)
    k = 1.0 + a_ * x0 * x0 + b_ * y0 * y0
    if not k > 0:
        return {"ok": False, "reason": "not_an_ellipse", "n": n}
    th = np.array([x0, y0, math.sqrt(k / a_), math.sqrt(k / b_)])
    for _ in range(100):                                  # Gauss–Newton on the radial residual
        e, jac = _residuals(q, th)
        step, *_ = np.linalg.lstsq(jac, -e, rcond=None)
        th = th + step
        if not np.all(np.isfinite(th)) or th[2] <= 0 or th[3] <= 0:
            return {"ok": False, "reason": "fit_diverged", "n": n}
        if float(np.linalg.norm(step)) < 1e-12 * (1.0 + float(np.linalg.norm(th))):
            break
    e, jac = _residuals(q, th)
    dof = n - 4
    ss = float(e @ e) * scale * scale                      # px²
    jtj = jac.T @ jac
    if np.linalg.cond(jtj) > 1e12:
        return {"ok": False, "reason": "degenerate", "n": n}
    cov_unit = np.linalg.inv(jtj)          # params in px per unit residual variance in px² (both scale by ``scale``)
    # rotation: A x² + B xy + C y² + D x + E y = 1 about the fitted centre — B ≠ 0 only for a rotated ellipse
    qc = q - th[:2]
    m5 = np.column_stack([qc[:, 0] ** 2, qc[:, 0] * qc[:, 1], qc[:, 1] ** 2, qc[:, 0], qc[:, 1]])
    t_rot = None
    if n > 5:
        c5, *_ = np.linalg.lstsq(m5, np.ones(n), rcond=None)
        r5 = np.ones(n) - m5 @ c5
        s5 = float(r5 @ r5) / (n - 5)
        g5 = m5.T @ m5
        if np.linalg.cond(g5) < 1e12:
            var_b = s5 * float(np.linalg.inv(g5)[1, 1])
            t_rot = float(c5[1] / math.sqrt(var_b)) if var_b > 0 else (0.0 if c5[1] == 0 else math.inf)
    s2 = ss / dof
    return {"ok": True, "n": n, "dof": dof,
            "center_px": [float(mean[0] + scale * th[0]), float(mean[1] + scale * th[1])],
            "semi_axes_px": [float(scale * th[2]), float(scale * th[3])],
            "ss": ss, "cov_unit": cov_unit.tolist(), "cov": (s2 * cov_unit).tolist(),
            "residual_sd_px": float(math.sqrt(s2)), "rotation_t": t_rot,
            "rotated": t_rot is not None and abs(t_rot) > t975(n - 5)}


def _projection_g(doc: dict):
    img, sc = doc.get("image") or {}, doc.get("scale") or {}
    if img.get("acquisition") == "cbct_synthetic":
        return [0.0, 0.0]
    g = sc.get("projection_g")
    return None if g is None else [float(g[0]), float(g[1])]


def analyse(doc: dict, cfg=None) -> dict | None:
    """The ear-rod marks of a landmarks file: fits, ρ per axis, the central ray (pixels, with its covariance) and the
    pixel aspect from the balls.  None when the file has no marks."""
    er = doc.get("ear_rods")
    if not er:
        return None
    conf = ((cfg.geometry if cfg is not None else {}) or {}).get("ear_rods") or {}
    k_rho = float(conf.get("rho_min_sigma", RHO_MIN_SIGMA))
    shape = er.get("shape")
    fits = [fit_outline(m.get("outline_px") or []) for m in er.get("marks") or []]
    notes: list[str] = []
    out = {"shape": shape, "marks": [], "rho": None, "rho_sd": None, "central_ray_px": None,
           "central_ray_cov_px": None, "central_ray_source": None, "aspect_y_over_x": None, "aspect_sd_rel": None,
           "aspect_marks": 0, "residual_sd_px": None, "dof": None, "central_ray_axes": None, "notes": notes}
    good = [i for i, f in enumerate(fits) if f["ok"]]
    if len(good) < len(fits):
        notes.append("ear_rod_mark_not_fitted")
    if good:
        # one annotator, one image: the edge noise of both marks is one σ — pooled over their residuals; the
        # covariances are inflated from the normal to Student's t of that many degrees of freedom (with 6–8 points a
        # mark the 95 % intervals of the plain residual σ cover ≈ 88 %)
        dof = sum(fits[i]["dof"] for i in good)
        s2 = sum(fits[i]["ss"] for i in good) / dof
        infl = (t975(dof) / Z975) ** 2
        for i in good:
            fits[i]["cov"] = (np.asarray(fits[i]["cov_unit"], float) * s2 * infl).tolist()
        out["residual_sd_px"], out["dof"] = float(math.sqrt(s2)), int(dof)
    roles = {i: None for i in range(len(fits))}
    if not good:
        out["marks"] = [_mark_report(f, None) for f in fits]
        return out
    if len(good) == 1:
        f = fits[good[0]]
        roles[good[0]] = "single"
        c = np.asarray(f["center_px"], float)
        cov_c = np.asarray(f["cov"], float)[:2, :2]
        source = "ear_rod_mark"
        notes.append("ear_rod_single_mark")
        out["central_ray_axes"] = ["mark", "mark"]
    else:
        i1, i2 = good[0], good[1]
        size = {i: sum(fits[i]["semi_axes_px"]) for i in (i1, i2)}
        i_far = i1 if size[i1] > size[i2] else i2
        i_near = i2 if i_far == i1 else i1
        roles[i_far], roles[i_near] = "far", "near"
        fn, ff = fits[i_near], fits[i_far]
        th = np.array(fn["center_px"] + fn["semi_axes_px"] + ff["center_px"] + ff["semi_axes_px"], float)
        sig = np.zeros((8, 8))
        sig[:4, :4], sig[4:, 4:] = np.asarray(fn["cov"], float), np.asarray(ff["cov"], float)
        rho, rho_sd, jr_ = [], [], []
        for k in (0, 1):
            sn, sf = th[2 + k], th[6 + k]
            jr = np.zeros(8)
            jr[2 + k], jr[6 + k] = -sf / (sn * sn), 1.0 / sn
            rho.append(float(sf / sn))
            rho_sd.append(float(math.sqrt(max(float(jr @ sig @ jr), 0.0))))
            jr_.append(jr)
        out["rho"], out["rho_sd"] = rho, rho_sd
        s_d = sig[0:2, 0:2] + sig[4:6, 4:6]                    # covariance of the far − near centre
        # per image axis: the centre of similarity wherever the sizes differ measurably — it needs no assumption
        # about where the rod axis is (its σ is what the data allow, ≈ σ_centre / (ρ − 1) even for coinciding
        # marks); an axis along which they do not (its g small, or the fits too rough) keeps the middle of the
        # centres when they coincide along it — the rod axis on the ray there (Ж2, «центр мітки олив»); otherwise
        # the marks cannot place the ray (Po + offset, Ж2)
        c, jac, how = np.zeros(2), np.zeros((2, 8)), []
        for k in (0, 1):
            r_, pn, pf = rho[k], th[k], th[4 + k]
            if r_ > 1.0 and r_ - 1.0 > k_rho * rho_sd[k]:
                c[k] = pn + (pn - pf) / (r_ - 1.0)
                jac[k, k] += r_ / (r_ - 1.0)
                jac[k, 4 + k] += -1.0 / (r_ - 1.0)
                jac[k] += -(pn - pf) / (r_ - 1.0) ** 2 * jr_[k]
                # second order of 1/(ρ − 1): with s = σ(ρ)/(ρ − 1) up to 1/3 at the threshold, E[1/v²] ≈ (1 + 3s²)/v²
                # — the first-order σ alone covered ≈ 88 % (aligned rods) and ≈ 78 % (rods 5 mm off) on phantoms
                s_ = rho_sd[k] / (r_ - 1.0)
                jac[k] *= math.sqrt(1.0 + 3.0 * s_ * s_)
                how.append("similarity")
            elif abs(pf - pn) <= Z975 * math.sqrt(s_d[k, k]):
                c[k] = (pn + pf) / 2.0
                jac[k, k], jac[k, 4 + k] = 0.5, 0.5
                how.append("middle")
            else:
                how.append(None)
        if None in how:
            notes.append("ear_rods_ray_undetermined")
            c, cov_c, source = None, None, None
        else:
            cov_c = jac @ sig @ jac.T
            source = "ear_rods_similarity" if "similarity" in how else "ear_rod_mark"
            notes += [f"ear_rods_no_divergence_{AXES[k]}" for k in (0, 1) if how[k] == "middle"]
        out["central_ray_axes"] = how
    if c is not None:
        out.update(central_ray_px=[float(c[0]), float(c[1])], central_ray_cov_px=np.asarray(cov_c).tolist(),
                   central_ray_source=source)
    # the pixel aspect (Ж5): balls only, not rotated, both of them (or one with a known equal g)
    if shape != "ball":
        notes.append("ear_rod_not_ball_no_aspect")
    else:
        usable = [i for i in good if not fits[i]["rotated"]]
        if len(usable) < len(good):
            notes.append("ear_rod_ellipse_rotated")
        g = _projection_g(doc)
        equal_g = g is not None and abs(g[0] - g[1]) < 1e-9
        use = usable if (len(usable) == 2 or (len(usable) == 1 and equal_g)) else []
        if usable and not use:
            notes.append("ear_rod_aspect_needs_both_balls")
        if use:
            ln_r, var = [], []
            for i in use:
                (a, b), cv = fits[i]["semi_axes_px"], np.asarray(fits[i]["cov"], float)
                ln_r.append(math.log(a / b))
                var.append(cv[2, 2] / a ** 2 + cv[3, 3] / b ** 2 - 2.0 * cv[2, 3] / (a * b))
            m = len(use)
            out["aspect_y_over_x"] = float(math.exp(sum(ln_r) / m))
            out["aspect_sd_rel"] = float(math.sqrt(max(sum(var), 0.0)) / m)
            out["aspect_marks"] = m
    out["marks"] = [_mark_report(f, roles[i]) for i, f in enumerate(fits)]
    return out


def _mark_report(f: dict, role) -> dict:
    if not f["ok"]:
        return {"role": None, "fitted": False, "reason": f["reason"], "n_points": f["n"]}
    cv = np.asarray(f["cov"], float)
    sd = np.sqrt(np.clip(np.diag(cv), 0.0, None))
    return {"role": role, "fitted": True, "n_points": f["n"], "center_px": f["center_px"],
            "diameter_px": [2.0 * f["semi_axes_px"][0], 2.0 * f["semi_axes_px"][1]],
            "center_sd_px": [float(sd[0]), float(sd[1])], "diameter_sd_px": [float(2.0 * sd[2]), float(2.0 * sd[3])],
            "residual_sd_px": f["residual_sd_px"], "rotation_t": f["rotation_t"]}


def model_cov(frame, cov_px) -> np.ndarray:
    """A covariance in pixels → model units of ``frame`` (x: ±column spacing, y: −row spacing)."""
    sx, sy = frame._sx_sy()
    jac = np.diag([-sx if frame.mirrored else sx, -sy])
    return jac @ np.asarray(cov_px, float) @ jac.T


def report(er: dict | None) -> dict | None:
    """The ``ear_rods`` block of the output (schema 1.13)."""
    if er is None:
        return None
    cov = er.get("central_ray_cov_px")
    sd = None if cov is None else [float(math.sqrt(max(cov[0][0], 0.0))), float(math.sqrt(max(cov[1][1], 0.0)))]
    return {"shape": er["shape"], "marks": er["marks"], "rho": er["rho"], "rho_sd": er["rho_sd"],
            "central_ray_px": er["central_ray_px"], "central_ray_sd_px": sd,
            "central_ray_source": er["central_ray_source"], "central_ray_axes": er["central_ray_axes"],
            "aspect_y_over_x": er["aspect_y_over_x"],
            "aspect_sd_rel": er["aspect_sd_rel"], "aspect_marks": er["aspect_marks"], "aspect_used": False,
            "aspect_check": None, "notes": list(er["notes"])}
