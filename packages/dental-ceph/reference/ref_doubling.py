"""Independent reference implementation: contour doubling, ψ from one pair, the Ar shift.

Written ONLY from ``reference/spec/doubling.md`` (audit item P2-02).  Nothing else was read
while writing it: not ``src/dentalceph``, not the package tests, docs or configs.  The package
test compares this module with the main implementation on ≥ 10 000 inputs, so every formula is a
literal transcription of a spec line, and that line is quoted (Ukrainian) next to the code.
After the spec was extended, §3а (:func:`half_width`) and the rotation-model rule of §5 step 2
(``pair(..., omega=...)``) were added the same way, from the extended spec only.

Conventions (spec §1 and §7):

* a vector is a tuple ``(x, y)`` of floats; working coordinates are mm of the mid-sagittal
  plane, x forward (towards the face), y up;
* angles are degrees; ``rot(a, θ)`` turns counter-clockwise;
* "no value" is ``None``;
* a side is s = ±1; dictionaries use the keys ``"+"`` and ``"-"``.

Places where the spec had to be read one way out of several are marked ``SPEC AMBIGUITY``;
degenerate inputs the spec does not mention are marked ``NOT IN SPEC``.

Python standard library only (``math``).
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

__all__ = [
    "ar_directions",
    "ar_pair_directions",
    "ar_shift",
    "ar_sides",
    "ar_u_other_side",
    "central_ray_from_ear_rods",
    "central_ray_from_po",
    "geometric_doubling",
    "half_width",
    "horizontal_deg",
    "oblique",
    "pair",
    "predicted_doubling",
    "rotate",
    "single_midpoints",
    "to_model",
    "to_pixels",
]

Vec = tuple[float, float]
VecLike = Sequence[float]

#: §7 horizontal_deg: «|Or − Po| ≤ 10⁻⁶ — як немає FH, так само |N − S|».
HORIZONTAL_MIN_LEN = 1e-6
#: §1 «горизонталь Burstone: α = atan2(N_y − S_y, N_x − S_x) − 7°».
BURSTONE_DEG = 7.0
#: §2 «c = Po + rot((2,3; −10,3), α) — на 2,3 мм уперед уздовж горизонталі й на 10,3 мм униз».
PO_OFFSET_MM = (2.3, -10.3)
#: §5.2 «σ = знак(d₀ · E), коли |d₀| > 0, |E| > 0 і |d₀ · E| > 10⁻⁹·|d₀|·|E|».
ORIENT_DOT_REL = 1e-9
#: §5.2 «знак першої компоненти d₀ (спершу x, потім y), модуль якої більший за
#: 10⁻¹²·max(|d₀|, 10⁻³⁰⁰)».
ORIENT_COMPONENT_REL = 1e-12
ORIENT_COMPONENT_FLOOR = 1e-300
#: §5 «|v × u| ≤ 10⁻¹² — значення немає».
OBLIQUE_EPS = 1e-12
#: §5 «коли 2h·|u_h,y| ≤ 10⁻⁹ — ψ немає, суперечливо».
AR_PSI_DEN_EPS = 1e-9
#: §5 «|RP − Ar| < 10⁻⁶», «|Ba − Ar| ≤ 10⁻⁶»; §6 «|RP − A| > 10⁻⁶», «|Ba − A| > 10⁻⁶».
POINT_EPS = 1e-6
#: §5 «чи її довжина ≤ 10⁻⁹»; §6 «коли її дано й її довжина > 10⁻⁹».
TANGENT_EPS = 1e-9
#: §5/§6 «правило 20°».
MIN_ANGLE_DEG = 20.0
#: §3а RP: «коли однієї з трьох точок немає чи |(Ar − Go) · up| ≤ 10⁻⁶ — f = 0,5».
RP_HEIGHT_EPS = 1e-6
RP_FALLBACK_FRACTION = 0.5
#: §3а premolars: «варіант FOP PM1 чи PM2 — його position».
PREMOLAR_VARIANTS = ("PM1", "PM2")
#: §3а premolars: «fop_teeth: upper_premolar для UPM, lower_premolar для LPM».
FOP_TEETH_KEY = {"UPM": "upper_premolar", "LPM": "lower_premolar"}


# --------------------------------------------------------------------------------------------
# 2-D vector helpers — §1 «Добутки»
# --------------------------------------------------------------------------------------------

def _v(a: VecLike) -> Vec:
    return (float(a[0]), float(a[1]))


def _add(a: VecLike, b: VecLike) -> Vec:
    return (a[0] + b[0], a[1] + b[1])


def _sub(a: VecLike, b: VecLike) -> Vec:
    return (a[0] - b[0], a[1] - b[1])


def _scale(a: VecLike, k: float) -> Vec:
    return (a[0] * k, a[1] * k)


def _dot(a: VecLike, b: VecLike) -> float:
    """«a · b = a_x·b_x + a_y·b_y»."""
    return a[0] * b[0] + a[1] * b[1]


def _cross(a: VecLike, b: VecLike) -> float:
    """«a × b = a_x·b_y − a_y·b_x (скаляр)»."""
    return a[0] * b[1] - a[1] * b[0]


def _hadamard(g: VecLike, r: VecLike) -> Vec:
    """«g ⊙ r = (g_x·r_x, g_y·r_y)»."""
    return (g[0] * r[0], g[1] * r[1])


def _norm(a: VecLike) -> float:
    """«|a| = √(a · a)».

    Evaluated with ``math.hypot`` (the same number, but no underflow/overflow of a·a for
    |a| below ~1e-154 or above ~1e154; see the report).
    """
    return math.hypot(a[0], a[1])


def _unit(a: VecLike) -> Vec | None:
    """«unit(a) = a / |a|».

    NOT IN SPEC: unit of a zero (or NaN) vector is undefined -> None.
    """
    n = _norm(a)
    if not n > 0.0:
        return None
    return (a[0] / n, a[1] / n)


def _line_angle_deg(u: VecLike, v: VecLike) -> float:
    """§5/§6 «кут між прямими u і v, arccos(min(1, |u · v|))» (u, v unit), degrees 0…90."""
    return math.degrees(math.acos(min(1.0, abs(_dot(u, v)))))


def _side_sign(side: float | str) -> int:
    """Side s = ±1 (§4 «Боки позначено s = ±1»).

    SPEC AMBIGUITY: §7 does not say whether the ``side`` argument of :func:`ar_shift` and
    :func:`ar_u_other_side` is the number s = ±1 or the key "+" / "-" used by the returned
    dictionaries; both are accepted.  Anything else raises ValueError.
    """
    if isinstance(side, str):
        if side == "+":
            return 1
        if side == "-":
            return -1
    elif side == 1 or side == -1:
        return 1 if side == 1 else -1
    raise ValueError(f"side must be +1 / -1 or '+' / '-', got {side!r}")


# --------------------------------------------------------------------------------------------
# §1 Coordinates
# --------------------------------------------------------------------------------------------

def to_model(px: VecLike, width_px: float, sx: float, sy: float, mirrored: bool) -> Vec:
    """Pixel (u, v) -> working coordinates (x, y), mm.

    «Піксель (u, v): u — праворуч, v — униз, (0, 0) — лівий верхній кут знімка»;
    «x = (W − u)·sx, якщо mirrored, інакше x = u·sx; y = −v·sy».
    """
    u, v = float(px[0]), float(px[1])
    x = (width_px - u) * sx if mirrored else u * sx
    y = -v * sy
    return (x, y)


def to_pixels(xy: VecLike, width_px: float, sx: float, sy: float, mirrored: bool) -> Vec:
    """Working coordinates (x, y) -> pixel (u, v).

    «Зворотне: u = W − x/sx (mirrored) чи u = x/sx; v = −y/sy».
    """
    x, y = float(xy[0]), float(xy[1])
    u = width_px - x / sx if mirrored else x / sx
    v = -y / sy
    return (u, v)


def rotate(a: VecLike, deg: float) -> Vec:
    """«rot(a, θ) — поворот вектора a на θ° проти годинникової стрілки в робочих координатах:
    (a_x·cos θ − a_y·sin θ, a_x·sin θ + a_y·cos θ)»."""
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    return (a[0] * c - a[1] * s, a[0] * s + a[1] * c)


def horizontal_deg(po: VecLike | None = None, or_: VecLike | None = None,
                   s: VecLike | None = None, n: VecLike | None = None) -> tuple[float, str]:
    """Head-horizontal tilt α and its source: ``FH``, ``HP_SN_minus_7`` or ``image``.

    «α = atan2(Or_y − Po_y, Or_x − Po_x). Коли Po чи Or немає — горизонталь Burstone:
    α = atan2(N_y − S_y, N_x − S_x) − 7°; коли немає й S чи N — α = 0.»
    §7: «точка, якої немає, — None; |Or − Po| ≤ 10⁻⁶ — як немає FH, так само |N − S|».

    SPEC AMBIGUITY: no normalisation of α is specified.  FH gives atan2 in (−180°, 180°];
    the Burstone value atan2 − 7° is returned as is, i.e. in (−187°, 173°] (for example
    S→N pointing backwards-down gives α < −180°).  Rotations by α and α ± 360° are equal.
    """
    if po is not None and or_ is not None:
        d = _sub(or_, po)
        if _norm(d) > HORIZONTAL_MIN_LEN:
            return (math.degrees(math.atan2(d[1], d[0])), "FH")
    if s is not None and n is not None:
        d = _sub(n, s)
        if _norm(d) > HORIZONTAL_MIN_LEN:
            return (math.degrees(math.atan2(d[1], d[0])) - BURSTONE_DEG, "HP_SN_minus_7")
    return (0.0, "image")


# --------------------------------------------------------------------------------------------
# §2 Central ray (Ж2)
# --------------------------------------------------------------------------------------------

def central_ray_from_po(po: VecLike, alpha_deg: float,
                        offset_mm: VecLike = PO_OFFSET_MM) -> Vec:
    """«c = Po + rot((2,3; −10,3), α) — на 2,3 мм уперед уздовж горизонталі й на 10,3 мм униз»."""
    return _add(_v(po), rotate(offset_mm, alpha_deg))


def central_ray_from_ear_rods(p_near: VecLike, p_far: VecLike, rho: float) -> Vec:
    """«c = (ρ·p_near − p_far) / (ρ − 1), де p_near — центр меншої мітки (ближчої до
    детектора), p_far — більшої, ρ = розмір більшої / розмір меншої. ρ ≤ 1 — помилка
    (ValueError)».

    NOT IN SPEC: ρ = NaN is not "≤ 1" and is not rejected (the result is NaN).
    """
    if rho <= 1:
        raise ValueError(f"ear-rod size ratio rho must be > 1, got {rho!r}")
    k = rho - 1.0
    return ((rho * p_near[0] - p_far[0]) / k, (rho * p_near[1] - p_far[1]) / k)


# --------------------------------------------------------------------------------------------
# §3 Expected doubling (Ж1, Ж2)
# --------------------------------------------------------------------------------------------

def geometric_doubling(h: float, r: VecLike, d: float, g: VecLike) -> Vec:
    """«геометрична частина: G(h, r, D, g) = 2h·(g ⊙ r) / D»; ``d`` is D (source → mid plane, mm).

    NOT IN SPEC: D = 0 (raises ZeroDivisionError).
    """
    gr = _hadamard(g, r)
    return (2.0 * h * gr[0] / d, 2.0 * h * gr[1] / d)


def predicted_doubling(h: float, r: VecLike, d: float, g: VecLike, omega: VecLike,
                       alpha_deg: float) -> Vec:
    """«передбачене подвоєння: Δ = G + rot(2h·ω, α)», «ω = (sin ψ, sin φ) — ротація голови в
    системі голови».

    SPEC AMBIGUITY (mild): ``omega`` is taken to be ω itself, i.e. the pair of SINES
    (sin ψ, sin φ) as the spec defines ω, not the angles (ψ, φ).
    """
    G = geometric_doubling(h, r, d, g)
    turn = rotate((2.0 * h * omega[0], 2.0 * h * omega[1]), alpha_deg)
    return _add(G, turn)


# --------------------------------------------------------------------------------------------
# §3а Half-width h (Ж1, З3, З8, И2)
# --------------------------------------------------------------------------------------------

def half_width(code: str, table: Mapping | None, premolars: Mapping | None,
               sex: str | None = None, fop_variant: str | None = None,
               fop_teeth: Mapping | None = None, pts: Mapping | None = None,
               alpha_deg: float = 0.0) -> tuple[float, float] | tuple[None, None]:
    """Prior half-width h of a bilateral point and its SD: ``(h, SD)`` or ``(None, None)``.

    «h — середнє з таблиці апріорних напівширин (half_width_prior_mm ...; функції дістають її як
    словник)»; ``table`` is ``half_width_prior_mm``, ``premolars`` is ``premolar_interpolation``,
    ``pts`` the working points (code -> (x, y); used for RP).  Rules, by entry:

    * plain entry «{стать: [середнє, SD], …, any: [середнє, SD]}» (Go, Ar, Co, Po, Or, U6, L6);
    * RP «{interpolate: [Go, Ar], by: height, sd_mm}» — between Go and the condyle by height;
    * MT «{like: Go, sd_factor}» — «те саме середнє, SD × sd_factor»;
    * UPM, LPM (the keys of ``premolars["to"]``) — between the canine and the first molar;
    * «Точки, якої в таблиці немає (чи її запис без any), — h невідома (None)».

    SPEC AMBIGUITY: a premolar code is resolved by the premolar rule even if ``table`` also had
    an entry under that code.
    NOT IN SPEC: a cycle of ``like`` / ``interpolate`` references gives (None, None); a
    configuration key the spec names but the input lacks (``sd_mm``, ``sd_factor``, ``from``,
    ``position`` …) or an ``interpolate`` entry whose ``by`` is not ``height`` -> ValueError.
    """
    found = _half_width(code, table if table is not None else {}, premolars, sex, fop_variant,
                        fop_teeth, pts, alpha_deg, ())
    return found if found is not None else (None, None)


def _half_width(code: str, table: Mapping, premolars: Mapping | None, sex: str | None,
                fop_variant: str | None, fop_teeth: Mapping | None, pts: Mapping | None,
                alpha_deg: float, seen: tuple[str, ...]) -> tuple[float, float] | None:
    if code in seen:
        return None                       # NOT IN SPEC: like / interpolate reference cycle
    seen = (*seen, code)
    targets = premolars.get("to") if isinstance(premolars, Mapping) else None
    if isinstance(targets, Mapping) and code in targets:
        return _premolar_half_width(code, table, premolars, sex, fop_variant, fop_teeth, pts,
                                    alpha_deg, seen)
    rec = table.get(code)
    if not isinstance(rec, Mapping):
        return None                       # «Точки, якої в таблиці немає ... — h невідома»
    if "interpolate" in rec:
        return _interpolated_half_width(code, rec, table, premolars, sex, fop_variant, fop_teeth,
                                        pts, alpha_deg, seen)
    if "like" in rec:
        # MT (З8): «як Go: запис {like: Go, sd_factor} — те саме середнє, SD × sd_factor».
        # The target is resolved by its own rule (for Go: its table entry, by sex).
        base = _half_width(rec["like"], table, premolars, sex, fop_variant, fop_teeth, pts,
                           alpha_deg, seen)
        if base is None:
            return None
        return (base[0], base[1] * float(_required(rec, "sd_factor", code)))
    return _table_row(table, code, sex)


def _table_row(table: Mapping, code: str, sex: str | None) -> tuple[float, float] | None:
    """A plain entry: «Запис точки — {стать: [середнє, SD], …, any: [середнє, SD]}: береться запис
    статі пацієнта (M / F), якщо він є, інакше any» and «Точки, якої в таблиці немає (чи її запис
    без any), — h невідома (None)».

    SPEC AMBIGUITY: an entry without ``any`` gives None even when it has a row for the patient's
    sex — the last bullet is read literally, as a condition on the entry.  (The other reading
    would take the sex row and fail only when that is missing too.)  A null row counts as absent.
    """
    rec = table.get(code)
    if not isinstance(rec, Mapping) or rec.get("any") is None:
        return None
    row = rec.get(sex) if sex is not None else None
    if row is None:
        row = rec["any"]
    return (float(row[0]), float(row[1]))


def _interpolated_half_width(code: str, rec: Mapping, table: Mapping, premolars: Mapping | None,
                             sex: str | None, fop_variant: str | None,
                             fop_teeth: Mapping | None, pts: Mapping | None, alpha_deg: float,
                             seen: tuple[str, ...]) -> tuple[float, float] | None:
    """RP (З8): «між Go і виростком за висотою: запис {interpolate: [Go, Ar], by: height, sd_mm}
    ... h = h_Go + f·(h_Ar − h_Go) (середні за статтю), SD — sd_mm».

    The point itself is ``pts[code]``; the two ends are the codes listed in ``interpolate``.
    NOT IN SPEC: when an end has no h (missing from the table) the point has no h either.
    """
    ends = _required(rec, "interpolate", code)
    if len(ends) != 2:
        raise ValueError(f"{code}: interpolate needs two point codes, got {ends!r}")
    if rec.get("by") != "height":
        raise ValueError(f"{code}: only interpolation 'by: height' is specified, got {rec.get('by')!r}")
    low = _half_width(ends[0], table, premolars, sex, fop_variant, fop_teeth, pts, alpha_deg, seen)
    high = _half_width(ends[1], table, premolars, sex, fop_variant, fop_teeth, pts, alpha_deg, seen)
    if low is None or high is None:
        return None
    f = _height_fraction(pts, code, ends[0], ends[1], alpha_deg)
    return (low[0] + f * (high[0] - low[0]), float(_required(rec, "sd_mm", code)))


def _height_fraction(pts: Mapping | None, code: str, low: str, high: str,
                     alpha_deg: float) -> float:
    """«Частка f = ((RP − Go) · up) / ((Ar − Go) · up), up = rot((0, 1), α) — вертикаль голови,
    f обмежено [0; 1]; коли однієї з трьох точок немає чи |(Ar − Go) · up| ≤ 10⁻⁶ — f = 0,5».

    A point is missing when ``pts`` is None, has no such key, or holds None there.
    """
    if pts is None:
        return RP_FALLBACK_FRACTION
    p, lo, hi = pts.get(code), pts.get(low), pts.get(high)
    if p is None or lo is None or hi is None:
        return RP_FALLBACK_FRACTION
    up = rotate((0.0, 1.0), alpha_deg)
    den = _dot(_sub(hi, lo), up)
    if abs(den) <= RP_HEIGHT_EPS:
        return RP_FALLBACK_FRACTION
    f = _dot(_sub(p, lo), up) / den
    return min(1.0, max(0.0, f))


def _premolar_half_width(code: str, table: Mapping, premolars: Mapping, sex: str | None,
                         fop_variant: str | None, fop_teeth: Mapping | None,
                         pts: Mapping | None, alpha_deg: float,
                         seen: tuple[str, ...]) -> tuple[float, float] | None:
    """Premolars UPM, LPM (Ж1, З3): «лінійно між іклом і першим молярем за положенням на дузі
    (premolar_interpolation: from: canine, to: {UPM: U6, LPM: L6}, position: {PM1: 0,3333,
    PM2: 0,6667}, sd_mm: {LPM: 3,0}) ... h = h_ікла + p·(h_моляра − h_ікла); SD — sd_mm точки,
    якщо задано, інакше так само лінійно між SD».

    Position: «варіант FOP PM1 чи PM2 — його position; інший варіант — з номера зуба FDI
    (fop_teeth: upper_premolar для UPM, lower_premolar для LPM) ...».
    SPEC AMBIGUITY: ``fop_variant=None`` counts as «інший варіант», so the FDI number decides.
    The canine and the molar take the patient's sex like every table entry (§3а, first rule).
    ``from`` is the canine's code as in the spec; a per-premolar mapping is accepted too.
    """
    positions = _required(premolars, "position", "premolar_interpolation")
    if fop_variant in PREMOLAR_VARIANTS:
        variant = fop_variant
    else:
        key = FOP_TEETH_KEY.get(code)
        tooth = fop_teeth.get(key) if (isinstance(fop_teeth, Mapping) and key is not None) else None
        variant = _fdi_premolar_variant(tooth)
        if variant is None:
            return None                   # «інакше (молочний зуб, номера немає) — h невідома»
    p = float(_required(positions, variant, "premolar_interpolation.position"))
    source = _required(premolars, "from", "premolar_interpolation")
    canine_code = _required(source, code, "premolar_interpolation.from") \
        if isinstance(source, Mapping) else source
    molar_code = premolars["to"][code]
    canine = _half_width(canine_code, table, premolars, sex, fop_variant, fop_teeth, pts,
                         alpha_deg, seen)
    molar = _half_width(molar_code, table, premolars, sex, fop_variant, fop_teeth, pts,
                        alpha_deg, seen)
    if canine is None or molar is None:
        return None                       # NOT IN SPEC: no h for the canine or the molar
    h = canine[0] + p * (molar[0] - canine[0])
    own = premolars.get("sd_mm")
    own_sd = own.get(code) if isinstance(own, Mapping) else None
    sd = float(own_sd) if own_sd is not None else canine[1] + p * (molar[1] - canine[1])
    return (h, sd)


def _fdi_premolar_variant(tooth: Any) -> str | None:
    """«квадрант 1–4 і зуб 4 — PM1, зуб 5 — PM2; інакше (молочний зуб, номера немає) — h невідома».

    FDI = two digits: quadrant (1–4 permanent, 5–8 deciduous) and tooth.
    SPEC AMBIGUITY / NOT IN SPEC: an int, an integral float or a string of digits is a number;
    anything else is "no number".  The quadrant is not checked against the jaw (an UPM given as
    34 still counts as PM1) — the spec only asks for quadrant 1–4.
    """
    if tooth is None or isinstance(tooth, bool):
        return None
    if isinstance(tooth, str):
        text = tooth.strip()
        if not text.isdigit():
            return None
        number = int(text)
    elif isinstance(tooth, (int, float)) and float(tooth).is_integer():
        number = int(tooth)
    else:
        return None
    quadrant, tooth_no = divmod(number, 10)
    if 1 <= quadrant <= 4 and tooth_no == 4:
        return "PM1"
    if 1 <= quadrant <= 4 and tooth_no == 5:
        return "PM2"
    return None


def _required(mapping: Any, key: Any, where: str) -> Any:
    """NOT IN SPEC: a configuration key the spec names but the input lacks -> ValueError."""
    try:
        value = mapping[key]
    except (KeyError, IndexError, TypeError):
        value = None
    if value is None:
        raise ValueError(f"{where}: missing {key!r}")
    return value


# --------------------------------------------------------------------------------------------
# §4 One contour: where the midpoint can be (Ж3)
# --------------------------------------------------------------------------------------------

def single_midpoints(p: VecLike, delta: VecLike) -> dict[str, Vec]:
    """«на боці s знайдений контур зсунутий від середини на +s·Δ/2. Отже, середина:
    s = +1 («+»): m₊ = p − Δ/2; s = −1 («−»): m₋ = p + Δ/2»."""
    half = (delta[0] / 2.0, delta[1] / 2.0)
    return {"+": _sub(p, half), "-": _add(p, half)}


# --------------------------------------------------------------------------------------------
# §5 Two contours of one structure (Б6, З1) and the Ar pair (З4, И3)
# --------------------------------------------------------------------------------------------

def oblique(x: VecLike, u: VecLike, v: VecLike) -> Vec | None:
    """«коса проєкція O(u, v)·x = v·(x × u) / (v × u) (u, v — одиничні ...); |v × u| ≤ 10⁻¹² —
    значення немає»; §7 «u, v нормуються всередині».

    NOT IN SPEC: a zero u or v cannot be normalised -> None.
    """
    uu, vv = _unit(u), _unit(v)
    if uu is None or vv is None:
        return None
    den = _cross(vv, uu)
    if abs(den) <= OBLIQUE_EPS:
        return None
    t = _cross(x, uu) / den
    return (vv[0] * t, vv[1] * t)


def _orientation(d0: Vec, E: Vec | None) -> int:
    """§5.2, third case: «інакше — за геометричним очікуванням: σ = знак(d₀ · E), коли |d₀| > 0,
    |E| > 0 і |d₀ · E| > 10⁻⁹·|d₀|·|E|; інакше — знак першої компоненти d₀ (спершу x, потім y),
    модуль якої більший за 10⁻¹²·max(|d₀|, 10⁻³⁰⁰); такої немає — σ = +1».

    An E without value (oblique E of nearly parallel u, v) takes the inner «інакше» branch.
    """
    n0 = _norm(d0)
    if E is not None:
        nE = _norm(E)
        if n0 > 0.0 and nE > 0.0:
            p = _dot(d0, E)
            if abs(p) > ORIENT_DOT_REL * n0 * nE:
                return 1 if p > 0 else -1
    threshold = ORIENT_COMPONENT_REL * max(n0, ORIENT_COMPONENT_FLOOR)
    for comp in d0:
        if abs(comp) > threshold:
            return 1 if comp > 0 else -1
    return 1


def _side_closest_to_model(d0: Vec, model: Vec) -> int:
    """§5.2, second case: «σ — той із ±1, для якого |σ·d₀ − M| менше (за рівності — +1)».

    Both distances are computed as written (no shortcut through the sign of d₀ · M).
    SPEC AMBIGUITY: at a tie (d₀ ⟂ M, e.g. M = 0) σ = +1 makes d = d₀ = b − a depend on the
    order of the contours, against «від порядку контурів не залежить»; implemented as written.
    """
    plus = _norm(_sub(d0, model))
    minus = _norm(_sub(_scale(d0, -1.0), model))
    return 1 if plus <= minus else -1


def pair(a: VecLike, b: VecLike, c: VecLike, h: float | None, d: float, g: VecLike,
         alpha_deg: float, orient: int | None = None,
         ar_uv: tuple[VecLike, VecLike] | None = None,
         omega: VecLike | None = None) -> dict[str, Any]:
    """Two contours a, b of one bilateral structure (§5).

    Returns ``expected`` (E), ``observed`` (d), ``residual`` (e), ``residual_head`` (e_h),
    ``psi_deg`` (ψ ≥ 0 or None) and ``inconsistent`` (bool); h None -> ``{"status":
    "not_determined"}``.  ``d`` is D (source → mid plane); ``ar_uv = (u, v)`` makes it the Ar
    pair («E = O(u, v)·G (замість G)», ψ from the residual along v); ``omega`` is ω = (sin ψ,
    sin φ) the module computed with, for a pair NOT in the joint rotation fit — the side is then
    decided by the whole model (§5 step 2; «g — той самий g»).  E (and so e) stays geometric.
    """
    # §5.5 «h не задано — розрахунку немає (статус not_determined)».
    if h is None:
        return {"status": "not_determined"}
    a, b = _v(a), _v(b)
    # §5.1 «m = (a + b) / 2, r = m − c, d₀ = b − a, очікуване E = G(h, r, D, g)».
    m = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    r = _sub(m, c)
    d0 = _sub(b, a)
    G = geometric_doubling(h, r, d, g)
    uu = vv = None
    if ar_uv is None:
        E: Vec | None = G
    else:
        # «очікуване розходження пари Ar — E = O(u, v)·G (замість G); кроки 2–3 — з цим E»;
        # §7 «ar_uv = (u, v) — пара Ar (розділ 5; u і v нормуються всередині)».
        u_raw, v_raw = ar_uv
        E = oblique(G, u_raw, v_raw)
        uu, vv = _unit(u_raw), _unit(v_raw)

    # §5.2 «Орієнтація — від порядку контурів не залежить, у такому порядку:»
    if orient is not None:
        # «пару взято в спільну підгонку ротації — σ = orient (±1, її вирішила підгонка)»
        # NOT IN SPEC: orient other than ±1 is rejected.
        if orient not in (1, -1):
            raise ValueError(f"orient must be +1 or -1, got {orient!r}")
        sigma = 1 if orient == 1 else -1
    elif omega is not None:
        # «пару в підгонку не взято, але ротацію оцінено (дано ω і g, з якими модуль рахує): σ —
        # той із ±1, для якого |σ·d₀ − M| менше (за рівності — +1), де M — передбачене
        # подвоєння Δ (розділ 3, r = m − c) з цими ω і g, а для пари Ar — O(u, v)·Δ»
        model: Vec | None = predicted_doubling(h, r, d, g, omega, alpha_deg)
        if ar_uv is not None:
            model = oblique(model, u_raw, v_raw)
        if model is None:
            # NOT IN SPEC: Ar pair with |v × u| ≤ 1e-12 — O(u, v)·Δ has no value; the third
            # case is used (its E has no value either -> the first-component tie-break).
            sigma = _orientation(d0, E)
        else:
            sigma = _side_closest_to_model(d0, model)
    else:
        sigma = _orientation(d0, E)
    # «Спостережене розходження d = σ·d₀.»
    observed = _scale(d0, sigma)

    if E is None:
        # NOT IN SPEC / SPEC AMBIGUITY: the Ar pair with |v × u| ≤ 1e-12 (or a zero u / v):
        # O(u, v)·G «значення немає», so E, e, e_h and ψ have no value.  The flag follows the
        # spec's other no-ψ Ar case («ψ немає, суперечливо»): inconsistent = True.
        return {"expected": None, "observed": observed, "residual": None,
                "residual_head": None, "psi_deg": None, "inconsistent": True}

    # §5.3 «Залишок e = d − E; у системі голови e_h = rot(e, −α)».
    e = _sub(observed, E)
    e_h = rotate(e, -alpha_deg)

    psi_deg: float | None
    if ar_uv is None:
        # §5.4 «sin ψ = |e_h,x| / (2h); ψ = arcsin(min(1, sin ψ)), ψ ≥ 0; «суперечливо»
        # (inconsistent) — коли sin ψ > 1».
        if not h > 0:
            # SPEC AMBIGUITY / NOT IN SPEC: h ≤ 0 (division by zero, or sin ψ < 0 against
            # «ψ ≥ 0»).  Read like the Ar rule «коли 2h·|u_h,y| ≤ 10⁻⁹ — ψ немає, суперечливо»:
            # psi None, inconsistent True.  (No 1e-9 threshold is invented for the plain pair.)
            psi_deg, inconsistent = None, True
        else:
            sin_psi = abs(e_h[0]) / (2.0 * h)
            psi_deg = math.degrees(math.asin(min(1.0, sin_psi)))
            inconsistent = sin_psi > 1.0
    else:
        # §5 Ar: «|sin ψ| = |e · v|·|v_h × u_h| / (2h·|u_h,y|), u_h = rot(u, −α), v_h = rot(v, −α);
        # ψ = arcsin(min(1, |sin ψ|)) ≥ 0, суперечливо — |sin ψ| > 1; коли 2h·|u_h,y| ≤ 10⁻⁹ —
        # ψ немає, суперечливо».
        u_h = rotate(uu, -alpha_deg)
        v_h = rotate(vv, -alpha_deg)
        den = 2.0 * h * abs(u_h[1])
        if den <= AR_PSI_DEN_EPS:
            psi_deg, inconsistent = None, True
        else:
            sin_psi = abs(_dot(e, vv)) * abs(_cross(v_h, u_h)) / den
            psi_deg = math.degrees(math.asin(min(1.0, sin_psi)))
            inconsistent = sin_psi > 1.0

    return {"expected": E, "observed": observed, "residual": e, "residual_head": e_h,
            "psi_deg": psi_deg, "inconsistent": inconsistent}


def ar_pair_directions(ar: VecLike, rp: VecLike | None = None, ba: VecLike | None = None,
                       tangent: VecLike | None = None,
                       min_angle_deg: float = MIN_ANGLE_DEG) -> dict[str, Any]:
    """Directions of the Ar PAIR (§5, «Напрямки пари Ar»).

    «Ar — середина пари; u = unit(RP − Ar); v = unit(дотична контуру основи в Ar), коли її дано,
    інакше unit(Ba − Ar). Немає RP чи |RP − Ar| < 10⁻⁶ — причина ar_ramus_direction_unknown;
    немає ні дотичної (чи її довжина ≤ 10⁻⁹), ні Ba (чи |Ba − Ar| ≤ 10⁻⁶) —
    ar_base_direction_unknown; кут між прямими u і v, arccos(min(1, |u · v|)), менший за 20° —
    ar_ramus_and_base_nearly_parallel. Припущених напрямків для пари немає.»

    SPEC AMBIGUITY: (1) a tangent of length ≤ 1e-9 counts as "not given", so v falls back to
    Ba (the reason clause and §6 say so; the v sentence alone says «коли її дано»);
    (2) the reasons are checked in the order listed: ramus, base, angle;
    (3) the RP threshold is strict here («< 10⁻⁶»: exactly 1e-6 is accepted) but «> 10⁻⁶» in
    §6 (exactly 1e-6 is rejected) — each section is implemented as written.
    """
    A = _v(ar)
    if rp is None or _norm(_sub(rp, A)) < POINT_EPS:
        return {"reason": "ar_ramus_direction_unknown"}
    u = _unit(_sub(rp, A))
    if tangent is not None and _norm(tangent) > TANGENT_EPS:
        v, v_source = _unit(tangent), "contour_tangent"
    elif ba is not None and _norm(_sub(ba, A)) > POINT_EPS:
        v, v_source = _unit(_sub(ba, A)), "Ar_Ba"
    else:
        return {"reason": "ar_base_direction_unknown"}
    if _line_angle_deg(u, v) < min_angle_deg:
        return {"reason": "ar_ramus_and_base_nearly_parallel"}
    return {"u": u, "v": v, "v_source": v_source}


# --------------------------------------------------------------------------------------------
# §6 One Ar contour: the shift along the base (З4, І2, К4)
# --------------------------------------------------------------------------------------------

def ar_directions(ar: VecLike, alpha_deg: float, rp: VecLike | None = None,
                  ba: VecLike | None = None, tangent: VecLike | None = None,
                  rotation_significant: bool = False,
                  min_angle_deg: float = MIN_ANGLE_DEG) -> dict[str, Any]:
    """Directions for ONE visible Ar contour A = ``ar`` (§6 «Напрямки»).

    u: «u = unit(RP − A), коли RP є й певна і |RP − A| > 10⁻⁶ (RP того самого контуру, що й Ar);
    інакше u = rot((0, 1), α) — вертикаль голови, припущено (vertical_assumed)».
    v: «unit(дотична контуру основи в Ar), коли її дано й її довжина > 10⁻⁹; інакше unit(Ba − A),
    коли Ba є й певна і |Ba − A| > 10⁻⁶; інакше, коли ротація значна, — Ar не визначено
    (no_Ba_significant_rotation); інакше v = rot((1, 0), α) — горизонталь голови, припущено
    (horizontal_assumed)».
    «правило 20°: arccos(min(1, |u · v|)) < 20° — Ar не визначено (ramus_and_base_nearly_parallel)».
    «u — лише з точок, які на цьому боці не ковзають по основі (І2): ніколи не з уже
    виправленого Ar» — the caller passes the FOUND contour as ``ar``.
    §7: an RP or Ba that is missing or not confident is passed as None.
    """
    A = _v(ar)
    if rp is not None and _norm(_sub(rp, A)) > POINT_EPS:
        u, u_source = _unit(_sub(rp, A)), "Ar_RP"
    else:
        u, u_source = rotate((0.0, 1.0), alpha_deg), "vertical_assumed"
    if tangent is not None and _norm(tangent) > TANGENT_EPS:
        v, v_source = _unit(tangent), "contour_tangent"
    elif ba is not None and _norm(_sub(ba, A)) > POINT_EPS:
        v, v_source = _unit(_sub(ba, A)), "Ar_Ba"
    elif rotation_significant:
        return {"reason": "no_Ba_significant_rotation"}
    else:
        v, v_source = rotate((1.0, 0.0), alpha_deg), "horizontal_assumed"
    if _line_angle_deg(u, v) < min_angle_deg:
        return {"reason": "ramus_and_base_nearly_parallel"}
    return {"u": u, "v": v, "u_source": u_source, "v_source": v_source}


def ar_shift(w: VecLike, v: VecLike, side: int | str, u: VecLike | None = None,
             found: VecLike | None = None, rp_mid: VecLike | None = None) -> Vec | None:
    """Shift z_s of the true Ar from the found contour A (§6); denominator 0 -> None.

    With ``u``: «зсув справжнього Ar від A: z_s = −s·t·v, t = (w × u) / (v × u)».
    With ``rp_mid`` (and ``found`` = A), RP with two contours (І2): «a_s = r_m − A + s·w,
    t_s = (w × a_s) / (v × a_s), z_s = −s·t_s·v».
    §7 «знаменник 0 — None» — an exact zero (no tolerance is given).

    z_s does not change when u, v (or a_s) are rescaled, so they are used as given.

    SPEC AMBIGUITY: §7 does not say which wins when both ``u`` and ``rp_mid`` are given;
    ``rp_mid`` wins (the RP-pair construction replaces u, as in :func:`ar_sides`).
    NOT IN SPEC: neither ``u`` nor ``rp_mid``, or ``rp_mid`` without ``found`` -> ValueError.
    """
    s = _side_sign(side)
    if rp_mid is not None:
        if found is None:
            raise ValueError("ar_shift: rp_mid needs found (the visible Ar contour A)")
        a_s = (rp_mid[0] - found[0] + s * w[0], rp_mid[1] - found[1] + s * w[1])
        den = _cross(v, a_s)
        if den == 0.0:
            return None
        t = _cross(w, a_s) / den
    elif u is not None:
        den = _cross(v, u)
        if den == 0.0:
            return None
        t = _cross(w, u) / den
    else:
        raise ValueError("ar_shift: give u, or rp_mid with found")
    return (-s * t * v[0], -s * t * v[1])


def ar_u_other_side(found: VecLike, rp: VecLike, w_rp: VecLike,
                    side: int | str) -> Vec | None:
    """К4 — the visible RP is the contour of side −s.

    «RP = r_mid − s·w_RP ... Видимий контур гілки боку s проходить через A і через RP + 2s·w_RP:
    u_s = unit(RP + 2s·w_RP − A)».

    NOT IN SPEC: RP + 2s·w_RP = A (zero vector) -> None.
    """
    s = _side_sign(side)
    through = (rp[0] + 2.0 * s * w_rp[0], rp[1] + 2.0 * s * w_rp[1])
    return _unit(_sub(through, found))


def ar_sides(found: VecLike, w: VecLike, u: VecLike | None, v: VecLike, alpha_deg: float,
             ba: VecLike | None = None, q: float = 0.5, side_model: str = "likelihood",
             rp: VecLike | None = None, w_rp: VecLike | None = None,
             rp_other_side: bool = False, rp_mid: VecLike | None = None) -> dict[str, Any]:
    """Both side hypotheses for one visible Ar contour A = ``found`` (§6).

    Returns ``{"+": side, "-": side, "deterministic": {"side", "reason"}}``; a side has
    ``shift`` (z_s), ``midpoint`` (m_s = A + z_s), ``rp_midpoint`` (only when ``rp`` and ``w_rp``
    are given and ``rp_mid`` is not), ``name``; with Ba also ``toward`` (x_s),
    ``second_beyond_limit``, ``midpoint_beyond_limit``, ``weight``, ``probability``.

    Shift per side: ``rp_mid`` given -> through a_s (І2); ``rp_other_side`` -> u_s from
    :func:`ar_u_other_side` (К4; «аргумент u не береться»); otherwise through ``u``.

    SPEC AMBIGUITY: ``rp_midpoint`` «з rp_mid — немає» is read as "key absent" (like the
    Ba-only keys), not as a None value.
    NOT IN SPEC (raise ValueError): ``rp_other_side=True`` together with ``rp_mid`` (an RP
    cannot have one contour and two at once); ``rp_other_side`` without ``rp``/``w_rp``;
    no ``u`` in the plain case; a shift without value (zero denominator) on either side;
    Ba exactly at A (unit(Ba − A) undefined); an unknown ``side_model``.
    """
    if side_model not in ("likelihood", "reject"):
        raise ValueError(f"side_model must be 'likelihood' or 'reject', got {side_model!r}")
    if rp_other_side and rp_mid is not None:
        raise ValueError("ar_sides: rp_other_side (one RP contour) contradicts rp_mid (RP pair)")
    if rp_other_side and (rp is None or w_rp is None):
        raise ValueError("ar_sides: rp_other_side needs rp and w_rp")
    A = _v(found)

    sides: dict[str, dict[str, Any]] = {}
    for key, s in (("+", 1), ("-", -1)):
        if rp_mid is not None:
            z = ar_shift(w, v, s, found=A, rp_mid=rp_mid)
        elif rp_other_side:
            # «З rp_other_side=True u кожного боку — ar_u_other_side, а аргумент u не береться»
            u_s = ar_u_other_side(A, rp, w_rp, s)
            z = None if u_s is None else ar_shift(w, v, s, u=u_s)
        else:
            if u is None:
                raise ValueError("ar_sides: u is required unless rp_mid or rp_other_side is given")
            z = ar_shift(w, v, s, u=u)
        if z is None:
            raise ValueError(f"ar_sides: the shift of side {key} has no value (zero denominator)")
        side: dict[str, Any] = {"shift": z, "midpoint": _add(A, z)}  # «середина m_s = A + z_s»
        if rp is not None and w_rp is not None and rp_mid is None:
            # «Середина RP для боку s ...: RP того самого контуру — m_RP,s = RP − s·w_RP;
            # RP іншого боку (К4) — m_RP,s = RP + s·w_RP.»
            if rp_other_side:
                side["rp_midpoint"] = (rp[0] + s * w_rp[0], rp[1] + s * w_rp[1])
            else:
                side["rp_midpoint"] = (rp[0] - s * w_rp[0], rp[1] - s * w_rp[1])
        sides[key] = side

    if ba is not None:
        # «Межа Ba ...: e = unit(Ba − A), L = |Ba − A|, x_s = z_s · e»
        to_ba = _sub(ba, A)
        L = _norm(to_ba)
        e = _unit(to_ba)
        if e is None:
            raise ValueError("ar_sides: Ba coincides with the found Ar (unit(Ba − A) undefined)")
        for key in ("+", "-"):
            side = sides[key]
            x = _dot(side["shift"], e)
            # «другий контур Ar (... A + 2·z_s) — за Ba, коли 2·x_s > L»
            second = 2.0 * x > L
            # «середина — за Ba, коли x_s > L»
            mid = x > L
            if side_model == "likelihood":
                # «0, коли середина за Ba; 1, коли другий контур за Ba, а середина ні; q/2 — інакше»
                weight = 0.0 if mid else (1.0 if second else q / 2.0)
            else:
                # «модель К1 (reject ...): вага 0, коли другий контур за Ba, інакше 1»
                weight = 0.0 if second else 1.0
            # «з Ba — posterior ..., коли x_s < 0 (середина зсунута від A в бік, протилежний Ba),
            # інакше anterior»
            side["name"] = "posterior" if x < 0 else "anterior"
            side["toward"] = x
            side["second_beyond_limit"] = second
            side["midpoint_beyond_limit"] = mid
            side["weight"] = weight
        # «Імовірність боку — його вага / сума ваг обох боків; обидві ваги 0 — імовірностей немає»
        # SPEC AMBIGUITY: the sentence stands under the likelihood model; the same rule is
        # applied to the weights of whichever side_model is chosen.
        w_plus, w_minus = sides["+"]["weight"], sides["-"]["weight"]
        if w_plus == 0 and w_minus == 0:
            p_plus = p_minus = None
        else:
            total = w_plus + w_minus
            p_plus, p_minus = w_plus / total, w_minus / total
        sides["+"]["probability"] = p_plus
        sides["-"]["probability"] = p_minus
        # «детермінований бік (М1: правило К1): можливий бік — той, у якого другий контур не за
        # Ba. Рівно один можливий — ... з середини цього боку; жоден — Ar не визначено
        # (second_ar_beyond_limit_both_sides); обидва — бік не вибрано»
        possible = [k for k in ("+", "-") if not sides[k]["second_beyond_limit"]]
        if len(possible) == 1:
            deterministic = {"side": possible[0], "reason": None}
        elif not possible:
            deterministic = {"side": None, "reason": "second_ar_beyond_limit_both_sides"}
        else:
            deterministic = {"side": None, "reason": "both_sides_possible"}
    else:
        # «без Ba — posterior, коли z_s · rot((1, 0), α) > 0 (середина попереду A), інакше anterior»
        forward = rotate((1.0, 0.0), alpha_deg)
        for key in ("+", "-"):
            side = sides[key]
            side["name"] = "posterior" if _dot(side["shift"], forward) > 0 else "anterior"
        # «Без Ba бік не вибирається.»
        deterministic = {"side": None, "reason": "no_limit"}

    # «Коли обидва боки дістали однакову назву — plus і minus.»
    if sides["+"]["name"] == sides["-"]["name"]:
        sides["+"]["name"] = "plus"
        sides["-"]["name"] = "minus"

    return {"+": sides["+"], "-": sides["-"], "deterministic": deterministic}
