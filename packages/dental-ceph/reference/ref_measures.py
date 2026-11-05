#!/usr/bin/env python3
"""Independent reference implementation of the cephalometric measurement formulas.

Written ONLY from the text specification in ``spec/``:

* ``spec/primitives.md``   -- coordinate system, constructs, measurement kinds, edge cases;
* ``spec/landmarks.yaml``  -- landmark codes (``landmarks``) and constructed points (``computed``);
* ``spec/analyses/*.yaml`` -- measurement definitions (``measurements``: id -> definition).

Plain scalar math from the standard library (``math``); every formula is transcribed
literally from primitives.md and the Ukrainian source line is quoted next to it.
Anything the specification does not decide is marked ``NOT IN SPEC`` in a comment.

Conventions (primitives.md, «Система координат»):

* point = (x, y) in mm of the mid-sagittal plane, **x forward**, **y up**;
* a line ``[P, Q]`` is directed P -> Q, ``u = (Q − P) / |Q − P|``;
* the line normal ``n = (−u_y, u_x)`` (u rotated +90°, counter-clockwise);
* ``incl(L) = atan2(u_y, u_x)`` in degrees;
* ``norm180(a)`` maps a to (−180°, 180°].

Public API: :func:`load_spec`, :func:`compute_all`, :func:`compute_all_with_flags`,
:func:`build_points`, :func:`spec_problems`, plus the coordinate-level primitives
(:func:`angle3`, :func:`line_angle`, :func:`tilt`, ...).
"""
from __future__ import annotations

import glob
import math
import os
from typing import Any, Callable, Mapping, Optional, Sequence

import yaml

__all__ = [
    "PARALLEL_EPS", "DEGENERATE_EPS", "MEASUREMENT_KINDS", "CONSTRUCT_OPS",
    "load_spec", "spec_problems", "measurement_ids", "build_points",
    "compute_all", "compute_all_with_flags",
    "norm180", "direction", "normal", "incl", "angle_between", "angle3", "line_angle",
    "axis_angle", "vector_angle", "tilt", "dist", "sdist", "proj_dist", "perp_dist",
    "signed_supplement", "midpoint", "intersection", "projection",
]

Point = tuple[float, float]
Line = tuple[Point, Point]

#: primitives.md, op ``intersection``: «паралельні (|cross(u1, u2)| < 1e-12) → немає значення».
PARALLEL_EPS = 1e-12

#: NOT IN SPEC.  The spec never says what happens when a direction is undefined because two
#: points coincide (|Q − P| = 0 in «u = (Q − P) / |Q − P|», a zero-length tooth axis, a zero
#: vector in angle3), or when a ratio denominator is 0.  Choice: such a quantity has no value
#: (None), by analogy with the parallel-lines rule.  Threshold borrowed from the only tolerance
#: the spec gives (1e-12, used for the parallel test).
DEGENERATE_EPS = 1e-12

MEASUREMENT_KINDS = (
    "angle3", "line_angle", "axis_angle", "vector_angle", "tilt", "dist", "sdist",
    "proj_dist", "perp_dist", "ratio", "sum", "difference", "signed_supplement",
)
CONSTRUCT_OPS = ("midpoint", "intersection", "projection")

# Kinds whose value is computed from other measurement ids (``of``) or nested measurements.
_AGGREGATE_KINDS = ("sum", "difference", "ratio")


# --------------------------------------------------------------------------------------------
# 2-D vector helpers (plain tuples)
# --------------------------------------------------------------------------------------------

def _sub(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def _add(a: Point, b: Point) -> Point:
    return (a[0] + b[0], a[1] + b[1])


def _mul(a: Point, k: float) -> Point:
    return (a[0] * k, a[1] * k)


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _length(v: Point) -> float:
    return math.hypot(v[0], v[1])


def _unit(v: Point) -> Optional[Point]:
    length = _length(v)
    # NOT IN SPEC: zero-length (or NaN) vector -> direction undefined -> None.
    if not length >= DEGENERATE_EPS:
        return None
    return (v[0] / length, v[1] / length)


def _acos_deg(c: float) -> float:
    # NOT IN SPEC (numerical only): a dot product of unit vectors can leave [−1, 1] by
    # rounding (~1e-16); clamp it into the arccos domain.
    if c > 1.0:
        c = 1.0
    elif c < -1.0:
        c = -1.0
    return math.degrees(math.acos(c))


# --------------------------------------------------------------------------------------------
# Coordinate-level primitives (primitives.md)
# --------------------------------------------------------------------------------------------

def norm180(a: float) -> float:
    """«Нормалізація кута norm180(a): привести до проміжку (−180°, 180°].»

    −180 is excluded and +180 included, so norm180(−180) == 180.
    """
    a = math.fmod(a, 360.0)          # (−360, 360), sign of the dividend
    if a <= -180.0:
        a += 360.0
    elif a > 180.0:
        a -= 360.0
    return a


def direction(P: Point, Q: Point) -> Optional[Point]:
    """«Лінія записується як [P, Q] і спрямована P → Q. Напрямок u = (Q − P) / |Q − P|.»"""
    return _unit(_sub(Q, P))


def normal(u: Point) -> Point:
    """«Нормаль лінії n — напрямок, повернутий на +90° (проти годинникової стрілки): n = (−u_y, u_x).»"""
    return (-u[1], u[0])


def incl(P: Point, Q: Point) -> Optional[float]:
    """«Нахил лінії incl(L) = atan2(u_y, u_x) у градусах.»"""
    u = direction(P, Q)
    if u is None:
        return None
    return math.degrees(math.atan2(u[1], u[0]))


def angle_between(v1: Point, v2: Point) -> Optional[float]:
    """Unsigned angle 0…180° between two vectors: arccos(v̂1·v̂2)."""
    a = _unit(v1)
    c = _unit(v2)
    if a is None or c is None:
        return None
    return _acos_deg(_dot(a, c))


def angle3(P: Point, Q: Point, R: Point) -> Optional[float]:
    """angle3: «кут при Q між векторами P − Q і R − Q: arccos(â·ĉ), 0…180»."""
    return angle_between(_sub(P, Q), _sub(R, Q))


def line_angle(L1: Line, L2: Line) -> Optional[float]:
    """line_angle: «norm180(incl(L1) − incl(L2))»."""
    i1 = incl(L1[0], L1[1])
    i2 = incl(L2[0], L2[1])
    if i1 is None or i2 is None:
        return None
    return norm180(i1 - i2)


def axis_angle(line: Line, axis: Line) -> Optional[float]:
    """axis_angle (line [P, Q], axis [A, T]): «кут між векторами Q − P і T − A, 0…180»."""
    (P, Q), (A, T) = line, axis
    return angle_between(_sub(Q, P), _sub(T, A))


def vector_angle(V1: Line, V2: Line) -> Optional[float]:
    """vector_angle ([[P1, Q1], [P2, Q2]]): «кут між векторами Q1 − P1 і Q2 − P2, 0…180»."""
    (P1, Q1), (P2, Q2) = V1, V2
    return angle_between(_sub(Q1, P1), _sub(Q2, P2))


def tilt(apex: Point, tip: Point, line: Optional[Line] = None,
         perpendicular_to: Optional[Line] = None) -> Optional[float]:
    """tilt, primitives.md § «tilt».

    «Вісь зуба â = (T − A) / |T − A|.»
    * ``line: [P, Q]`` — «u = (Q − P) / |Q − P|, n = (−u_y, u_x)»;
    * ``perpendicular_to: [P, Q]`` — «v = (Q − P) / |Q − P|, то u = (v_y, −v_x), n = (−u_y, u_x)».
    «Значення = arccos(|â·u|) · s, де s = +1, якщо (T − A)·n ≥ 0, інакше −1.»
    """
    if (line is None) == (perpendicular_to is None):
        raise ValueError("tilt needs exactly one of `line` or `perpendicular_to`")
    axis = _sub(tip, apex)                     # T − A
    a_hat = _unit(axis)
    if a_hat is None:
        return None
    if line is not None:
        u = direction(line[0], line[1])
        if u is None:
            return None
    else:
        v = direction(perpendicular_to[0], perpendicular_to[1])
        if v is None:
            return None
        # Literal formula. It points "down" («спрямований униз») only when v points forward;
        # it is NOT re-oriented here (see report).
        u = (v[1], -v[0])
    n = normal(u)
    magnitude = _acos_deg(abs(_dot(a_hat, u)))
    s = 1.0 if _dot(axis, n) >= 0 else -1.0
    return magnitude * s


def dist(P: Point, Q: Point) -> float:
    """dist: «|Q − P|»."""
    return _length(_sub(Q, P))


def sdist(X: Point, P: Point, Q: Point) -> Optional[float]:
    """sdist (point X, line [P, Q]): «(X − P)·n»."""
    u = direction(P, Q)
    if u is None:
        return None
    return _dot(_sub(X, P), normal(u))


def proj_dist(X: Point, Y: Point, P: Point, Q: Point) -> Optional[float]:
    """proj_dist (points [X, Y], line [P, Q]): «(X − Y)·u»."""
    u = direction(P, Q)
    if u is None:
        return None
    return _dot(_sub(X, Y), u)


def perp_dist(X: Point, Y: Point, P: Point, Q: Point) -> Optional[float]:
    """perp_dist (points [X, Y], line [P, Q]): «(Y − X)·n»  (note: Y − X, unlike proj_dist)."""
    u = direction(P, Q)
    if u is None:
        return None
    return _dot(_sub(Y, X), normal(u))


def signed_supplement(P: Point, Q: Point, R: Point) -> Optional[float]:
    """signed_supplement: «(180 − angle3(P, Q, R)) · s, де s = +1, якщо sdist(Q, [P, R]) ≥ 0, інакше −1»."""
    a = angle3(P, Q, R)
    d = sdist(Q, P, R)
    if a is None or d is None:
        return None
    s = 1.0 if d >= 0 else -1.0
    return (180.0 - a) * s


def midpoint(P: Point, Q: Point) -> Point:
    """op midpoint: «(P + Q) / 2»."""
    return ((P[0] + Q[0]) / 2.0, (P[1] + Q[1]) / 2.0)


def intersection(P1: Point, Q1: Point, P2: Point, Q2: Point) -> Optional[Point]:
    """op intersection: «точка перетину двох нескінченних прямих; паралельні
    (|cross(u1, u2)| < 1e-12) → немає значення».

    Solves P1 + t·u1 = P2 + s·u2:  t = cross(P2 − P1, u2) / cross(u1, u2).
    """
    u1 = direction(P1, Q1)
    u2 = direction(P2, Q2)
    if u1 is None or u2 is None:
        return None
    c = _cross(u1, u2)
    if abs(c) < PARALLEL_EPS:
        return None
    t = _cross(_sub(P2, P1), u2) / c
    return _add(P1, _mul(u1, t))


def projection(X: Point, P: Point, Q: Point) -> Optional[Point]:
    """op projection: «ортогональна проєкція X на нескінченну пряму: P + ((X − P)·u) u»."""
    u = direction(P, Q)
    if u is None:
        return None
    return _add(P, _mul(u, _dot(_sub(X, P), u)))


# --------------------------------------------------------------------------------------------
# Spec loading
# --------------------------------------------------------------------------------------------

def _require_str(value: Any, where: str) -> str:
    # YAML 1.1 pitfall guard: a code like `N`/`On`/`No` must stay a string, never a bool.
    if not isinstance(value, str):
        raise ValueError(f"{where}: expected a point/measurement code string, got {value!r}")
    return value


def load_spec(spec_dir: str) -> dict:
    """Parse ``<spec_dir>/landmarks.yaml`` and every ``<spec_dir>/analyses/*.yaml``.

    Returns a dict with:

    * ``landmarks``   -- code -> landmark definition (section ``landmarks``);
    * ``computed``    -- code -> computed-point definition (section ``computed``; has ``construct``);
    * ``analyses``    -- analysis name -> {``file``, ``name_uk``, ``version``, ``measurements``};
    * ``measurements``-- flat mapping measurement id -> definition, in file order
      (files sorted by name, then YAML order);
    * ``measurement_analysis`` -- measurement id -> analysis name.

    Measurement ids must be unique across all analyses files (``sum``/``difference`` refer
    to them without a namespace); a duplicate raises ValueError.
    """
    with open(os.path.join(spec_dir, "landmarks.yaml"), encoding="utf-8") as fh:
        lm_doc = yaml.safe_load(fh) or {}
    landmarks = dict(lm_doc.get("landmarks") or {})
    computed = dict(lm_doc.get("computed") or {})
    for code in list(landmarks) + list(computed):
        _require_str(code, "landmarks.yaml key")
    for code in computed:
        if code in landmarks:
            raise ValueError(f"computed point {code!r} collides with a landmark code")
        construct = (computed[code] or {}).get("construct")
        if not isinstance(construct, dict) or construct.get("op") not in CONSTRUCT_OPS:
            raise ValueError(f"computed point {code!r}: missing or unknown construct.op")
        for ref in _construct_refs(code, construct):
            _require_str(ref, f"computed {code}")

    analyses: dict[str, dict] = {}
    measurements: dict[str, dict] = {}
    measurement_analysis: dict[str, str] = {}
    for path in sorted(glob.glob(os.path.join(spec_dir, "analyses", "*.yaml"))):
        with open(path, encoding="utf-8") as fh:
            doc = yaml.safe_load(fh) or {}
        name = doc.get("analysis") or os.path.splitext(os.path.basename(path))[0]
        if name in analyses:
            raise ValueError(f"duplicate analysis name {name!r} ({path})")
        meas = dict(doc.get("measurements") or {})
        for mid, mdef in meas.items():
            _require_str(mid, f"{path}: measurement id")
            if mid in measurements:
                raise ValueError(f"duplicate measurement id {mid!r} in {path} and "
                                 f"{measurement_analysis[mid]}")
            if not isinstance(mdef, dict) or mdef.get("kind") not in MEASUREMENT_KINDS:
                raise ValueError(f"{mid}: missing or unknown kind {mdef!r}")
            measurements[mid] = mdef
            measurement_analysis[mid] = name
        analyses[name] = {"file": path, "name_uk": doc.get("name_uk"),
                          "version": doc.get("version"), "measurements": meas}

    return {
        "landmarks": landmarks,
        "computed": computed,
        "analyses": analyses,
        "measurements": measurements,
        "measurement_analysis": measurement_analysis,
    }


def measurement_ids(spec: dict) -> list[str]:
    """All measurement ids of all analyses, in spec order."""
    return list(spec["measurements"])


def _construct_refs(code: str, construct: Mapping) -> list[str]:
    op = construct["op"]
    if op == "midpoint":
        return list(_pair(construct.get("points"), "points", code))
    if op == "intersection":
        lines = construct.get("lines")
        if not isinstance(lines, (list, tuple)) or len(lines) != 2:
            raise ValueError(f"{code}: intersection needs `lines: [[P1, Q1], [P2, Q2]]`")
        return [*_pair(lines[0], "lines[0]", code), *_pair(lines[1], "lines[1]", code)]
    if op == "projection":
        return [construct.get("point"), *_pair(construct.get("line"), "line", code)]
    raise ValueError(f"{code}: unknown construct op {op!r}")


def _pair(seq: Any, what: str, owner: str) -> tuple[str, str]:
    if not isinstance(seq, (list, tuple)) or len(seq) != 2:
        raise ValueError(f"{owner}: `{what}` must be a list of 2 codes, got {seq!r}")
    return _require_str(seq[0], f"{owner}.{what}"), _require_str(seq[1], f"{owner}.{what}")


def _triple(seq: Any, what: str, owner: str) -> tuple[str, str, str]:
    if not isinstance(seq, (list, tuple)) or len(seq) != 3:
        raise ValueError(f"{owner}: `{what}` must be a list of 3 codes, got {seq!r}")
    return tuple(_require_str(s, f"{owner}.{what}") for s in seq)  # type: ignore[return-value]


def _measurement_point_refs(mid: str, mdef: Mapping) -> list[str]:
    """Point codes a measurement reads (primary codes, fallbacks listed separately)."""
    kind = mdef["kind"]
    if kind in ("angle3", "signed_supplement"):
        return list(_triple(mdef.get("points"), "points", mid))
    if kind == "line_angle":
        lines = mdef.get("lines") or []
        if len(lines) != 2:
            raise ValueError(f"{mid}: line_angle needs 2 lines")
        return [*_pair(lines[0], "lines[0]", mid), *_pair(lines[1], "lines[1]", mid)]
    if kind == "axis_angle":
        return [*_pair(mdef.get("line"), "line", mid), *_pair(mdef.get("axis"), "axis", mid)]
    if kind == "vector_angle":
        vecs = mdef.get("vectors") or []
        if len(vecs) != 2:
            raise ValueError(f"{mid}: vector_angle needs 2 vectors")
        return [*_pair(vecs[0], "vectors[0]", mid), *_pair(vecs[1], "vectors[1]", mid)]
    if kind == "tilt":
        tooth = mdef.get("tooth") or {}
        ref_key = "line" if "line" in mdef else "perpendicular_to"
        return [*_pair(mdef.get(ref_key), ref_key, mid),
                _require_str(tooth.get("apex"), f"{mid}.tooth.apex"),
                _require_str(tooth.get("tip"), f"{mid}.tooth.tip")]
    if kind == "dist":
        return list(_pair(mdef.get("points"), "points", mid))
    if kind == "sdist":
        return [_require_str(mdef.get("point"), f"{mid}.point"),
                *_pair(mdef.get("line"), "line", mid)]
    if kind in ("proj_dist", "perp_dist"):
        return [*_pair(mdef.get("points"), "points", mid), *_pair(mdef.get("line"), "line", mid)]
    if kind == "ratio":
        return (_measurement_point_refs(f"{mid}.num", mdef["num"])
                + _measurement_point_refs(f"{mid}.den", mdef["den"]))
    return []   # sum / difference read measurement ids, not points


def spec_problems(spec: dict) -> list[str]:
    """Static consistency check: unknown point codes, unknown or cyclic ``of`` references."""
    known_points = set(spec["landmarks"]) | set(spec["computed"])
    meas = spec["measurements"]
    problems: list[str] = []
    for code, cdef in spec["computed"].items():
        for ref in _construct_refs(code, cdef["construct"]):
            if ref not in known_points:
                problems.append(f"computed {code}: unknown point {ref!r}")
    for mid, mdef in meas.items():
        refs = _measurement_point_refs(mid, mdef)
        refs += list((mdef.get("fallback") or {}).values())
        for ref in refs:
            if ref not in known_points:
                problems.append(f"{mid}: unknown point {ref!r}")
        for ref in mdef.get("of") or []:
            if ref not in meas:
                problems.append(f"{mid}: unknown measurement id {ref!r} in `of`")
    return problems


# --------------------------------------------------------------------------------------------
# Points: input coercion and computed points
# --------------------------------------------------------------------------------------------

def _coerce_point(code: str, value: Any) -> Optional[Point]:
    """Input point -> (x, y) floats, or None when the point is missing.

    NOT IN SPEC: «Якщо бракує будь-якої точки» does not define "missing" for a Python dict.
    Choice: a point is missing when its key is absent, its value is None, or a coordinate is
    NaN/±inf.  Anything else that is not a pair of numbers is an input error (raises).
    """
    if value is None:
        return None
    if len(value) != 2:
        raise ValueError(f"point {code!r}: expected (x, y), got {value!r}")
    x, y = float(value[0]), float(value[1])
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    return (x, y)


def _apply_construct(construct: Mapping, get: Callable[[str], Optional[Point]],
                     code: str) -> Optional[Point]:
    op = construct["op"]
    refs = _construct_refs(code, construct)
    coords = [get(r) for r in refs]
    if any(c is None for c in coords):
        return None                                   # «Відсутні точки» -> no value
    if op == "midpoint":
        result = midpoint(coords[0], coords[1])
    elif op == "intersection":
        result = intersection(coords[0], coords[1], coords[2], coords[3])
    else:  # projection: point X, line [P, Q]
        result = projection(coords[0], coords[1], coords[2])
    if result is None or not (math.isfinite(result[0]) and math.isfinite(result[1])):
        return None
    return result


def build_points(points: Mapping[str, Any], spec: dict) -> dict[str, Optional[Point]]:
    """Input landmarks + every computed point of ``landmarks.yaml`` (section ``computed``).

    «Обчислювані точки можуть залежати від інших обчислюваних (AO залежить від M6c і PMc);
    порядок — за залежностями.» -> resolved recursively (depth-first, cycle = error), so the
    order of the YAML section does not matter.

    NOT IN SPEC: a value supplied in ``points`` under a computed code (e.g. ``M6c``) is ignored;
    computed points are always rebuilt from their construct («будуються з інших, без розмітки»).

    Returns code -> (x, y) for every available input point, and code -> (x, y) | None for
    every computed point.
    """
    computed = spec["computed"]
    pts: dict[str, Optional[Point]] = {}
    for code, value in points.items():
        if code in computed:
            continue
        p = _coerce_point(code, value)
        if p is not None:
            pts[code] = p

    state: dict[str, str] = {}

    def build(code: str, chain: tuple[str, ...]) -> None:
        if state.get(code) == "done":
            return
        if state.get(code) == "visiting":
            raise ValueError("cyclic computed points: " + " -> ".join(chain + (code,)))
        state[code] = "visiting"
        construct = computed[code]["construct"]
        for dep in _construct_refs(code, construct):
            if dep in computed:
                build(dep, chain + (code,))
        pts[code] = _apply_construct(construct, pts.get, code)
        state[code] = "done"

    for code in computed:
        build(code, ())
    return pts


# --------------------------------------------------------------------------------------------
# Measurements
# --------------------------------------------------------------------------------------------

def _evaluate(mid: str, mdef: Mapping, pts: Mapping[str, Optional[Point]],
              value_of: Callable[[str], Optional[float]],
              inherited_fallback: Mapping[str, str]) -> tuple[Optional[float], bool]:
    """Evaluate one measurement definition. Returns (value or None, fallback_used)."""
    kind = mdef.get("kind")
    # «Якщо в вимірі задано fallback: {U1L: U1T} і точки U1L немає, замість неї береться U1T».
    # NOT IN SPEC: single-level substitution (no chaining); it applies to every role the
    # primary code plays in this measurement; a nested ratio part inherits the parent's map.
    fallback = dict(inherited_fallback)
    fallback.update(mdef.get("fallback") or {})
    used = False

    def get(code: str) -> Optional[Point]:
        nonlocal used
        p = pts.get(code)
        if p is None and code in fallback:
            p = pts.get(fallback[code])
            if p is not None:
                used = True
        return p

    def need(codes: Sequence[str]) -> Optional[list[Point]]:
        coords = [get(c) for c in codes]
        # «Якщо бракує будь-якої точки (з урахуванням fallback), значення виміру — немає (null)»
        return None if any(c is None for c in coords) else coords  # type: ignore[return-value]

    value: Optional[float]
    if kind == "angle3":
        c = need(_triple(mdef.get("points"), "points", mid))
        value = None if c is None else angle3(c[0], c[1], c[2])

    elif kind == "line_angle":
        c = need(_measurement_point_refs(mid, mdef))
        value = None if c is None else line_angle((c[0], c[1]), (c[2], c[3]))
        # «offset_deg — стала, що додається до кута (сума Бйорка: 360° + кут SN до Go–Me, І2)»
        if value is not None and mdef.get("offset_deg") is not None:
            value = value + float(mdef["offset_deg"])

    elif kind == "axis_angle":
        c = need(_measurement_point_refs(mid, mdef))       # [P, Q, A, T]
        value = None if c is None else axis_angle((c[0], c[1]), (c[2], c[3]))

    elif kind == "vector_angle":
        c = need(_measurement_point_refs(mid, mdef))       # [P1, Q1, P2, Q2]
        value = None if c is None else vector_angle((c[0], c[1]), (c[2], c[3]))

    elif kind == "tilt":
        has_line, has_perp = "line" in mdef, "perpendicular_to" in mdef
        if has_line == has_perp:
            raise ValueError(f"{mid}: tilt needs exactly one of `line` / `perpendicular_to`")
        c = need(_measurement_point_refs(mid, mdef))       # [P, Q, apex, tip]
        if c is None:
            value = None
        elif has_line:
            value = tilt(c[2], c[3], line=(c[0], c[1]))
        else:
            value = tilt(c[2], c[3], perpendicular_to=(c[0], c[1]))

    elif kind == "dist":
        c = need(_pair(mdef.get("points"), "points", mid))
        value = None if c is None else dist(c[0], c[1])

    elif kind == "sdist":
        c = need(_measurement_point_refs(mid, mdef))       # [X, P, Q]
        value = None if c is None else sdist(c[0], c[1], c[2])

    elif kind == "proj_dist":
        c = need(_measurement_point_refs(mid, mdef))       # [X, Y, P, Q]
        value = None if c is None else proj_dist(c[0], c[1], c[2], c[3])

    elif kind == "perp_dist":
        c = need(_measurement_point_refs(mid, mdef))       # [X, Y, P, Q]
        value = None if c is None else perp_dist(c[0], c[1], c[2], c[3])

    elif kind == "ratio":
        # «100 · num / den», num/den are nested measurements («зараз лише dist»); evaluated with
        # the same evaluator, so any kind would work.
        num, used_num = _evaluate(f"{mid}.num", mdef["num"], pts, value_of, fallback)
        den, used_den = _evaluate(f"{mid}.den", mdef["den"], pts, value_of, fallback)
        used = used or used_num or used_den
        if num is None or den is None:
            value = None
        elif abs(den) < DEGENERATE_EPS:
            value = None                                   # NOT IN SPEC: den == 0 -> None
        else:
            value = 100.0 * num / den

    elif kind == "sum":
        ids = mdef.get("of")
        if not isinstance(ids, (list, tuple)) or not ids:
            raise ValueError(f"{mid}: sum needs a non-empty `of` list")
        vals = [value_of(_require_str(i, f"{mid}.of")) for i in ids]
        value = None if any(v is None for v in vals) else sum(vals, 0.0)  # type: ignore[arg-type]

    elif kind == "difference":
        id1, id2 = _pair(mdef.get("of"), "of", mid)
        v1, v2 = value_of(id1), value_of(id2)
        value = None if v1 is None or v2 is None else v1 - v2

    elif kind == "signed_supplement":
        c = need(_triple(mdef.get("points"), "points", mid))
        value = None if c is None else signed_supplement(c[0], c[1], c[2])

    else:
        raise ValueError(f"{mid}: unknown measurement kind {kind!r}")

    return value, used


def compute_all_with_flags(points: Mapping[str, Any],
                           spec: dict) -> tuple[dict[str, Optional[float]], dict[str, str]]:
    """Like :func:`compute_all`, plus the fallback flags.

    flags: measurement id -> its ``fallback_flag`` (e.g. ``from_incisal_edge``) for each
    measurement whose value was actually computed from a fallback point
    («результат отримує позначку fallback_flag»).  NOT IN SPEC: the flag is not propagated
    to sum/difference that use a flagged measurement; a fallback without ``fallback_flag``
    is flagged as ``"fallback"``.
    """
    pts = build_points(points, spec)
    measurements = spec["measurements"]
    values: dict[str, Optional[float]] = {}
    flags: dict[str, str] = {}
    in_progress: list[str] = []

    def value_of(mid: str) -> Optional[float]:
        if mid in values:
            return values[mid]
        if mid not in measurements:
            raise ValueError(f"unknown measurement id {mid!r} referenced in `of`")
        if mid in in_progress:
            raise ValueError("cyclic measurement references: " + " -> ".join(in_progress + [mid]))
        in_progress.append(mid)
        try:
            mdef = measurements[mid]
            val, used = _evaluate(mid, mdef, pts, value_of, {})
        finally:
            in_progress.pop()
        values[mid] = val
        if used and val is not None:
            flags[mid] = str(mdef.get("fallback_flag", "fallback"))
        return val

    for mid in measurements:
        value_of(mid)
    return {mid: values[mid] for mid in measurements}, flags


def compute_all(points: Mapping[str, Any], spec: dict) -> dict[str, Optional[float]]:
    """Value (float, degrees / mm / percent) or None for EVERY measurement id of every analysis.

    ``points``: landmark code -> (x, y) in mm (x forward, y up), codes as in landmarks.yaml.
    Computed points are built first (see :func:`build_points`); a missing point (also after
    fallback) gives None, and sum / difference / ratio depending on a None give None.
    """
    values, _flags = compute_all_with_flags(points, spec)
    return values
