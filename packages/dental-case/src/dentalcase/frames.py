"""Rigid transforms between the frames of a case, and the graph they make (brief 5.3; docs/phase2.md, section 1).

A transform is a 4×4 matrix, row-major, acting on column vectors `[x, y, z, 1]ᵀ`: `p_to = M · p_from` - the
convention of dental-seg's `docs/conventions.md` §1, which dental-ct's fusion follows (`p_cbct = M · p_scan`). Only
rigid transforms are taken: the last row `0 0 0 1`, an orthonormal rotation block with determinant +1, every entry a
finite number. A scale is a separate number, never folded into the matrix: an edge with a scale (dental-face's fit of
a face scan to the teeth, phase 4) acts as `p_to = scale · R · p_from + t`, and a path through it is composed with
that scale and its exact inverse (`similarity`, `inverse_similarity`). The arithmetic is plain Python floats: nothing
here needs a library, and every step can be read.

Two tolerances, both engineering constants of the arithmetic and of the modules' rounding, not clinical numbers:

- `TOL` (1e-5) for the entries of a matrix. dental-ct writes its matrices rounded to six decimals (`T.round(6)`),
  every entry within 5e-7 of its value; the rotation block's orthonormality can then be off by up to about 1.7e-6 and
  its determinant by about 2.6e-6, so 1e-6 would refuse correct matrices. 1e-5 is a scale error of 0.001 % (one
  micrometre at 100 mm); a mirror (determinant −1) is always caught.
- `POINT_TOL_MM` (0.01 mm) for a point the platform computes against the same point a module wrote: dental-ct's
  analysis writes its points to two decimals of a millimetre (half a step, 0.005 mm per coordinate).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

TOL = 1e-5
POINT_TOL_MM = 0.01
LEVELS = ("geometric", "approximate", "semantic")       # from the best to the worst (brief 5.3)
BODIES = ("cranium", "mandible")                         # brief 5.3: the cranium with the maxilla, the mandible


def _number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def problems(m) -> list[str]:
    """Why `m` is not a rigid 4×4 transform (empty when it is): `not_4x4`, `not_a_number`, `not_finite`,
    `last_row`, `not_orthonormal`, `reflection` (determinant −1: a mirror), `determinant`."""
    if not isinstance(m, (list, tuple)) or len(m) != 4 or \
            not all(isinstance(r, (list, tuple)) and len(r) == 4 for r in m):
        return ["not_4x4"]
    if not all(_number(x) for r in m for x in r):
        return ["not_a_number"]
    if not all(math.isfinite(x) for r in m for x in r):
        return ["not_finite"]
    out = []
    if any(abs(m[3][j] - (1.0 if j == 3 else 0.0)) > TOL for j in range(4)):
        out.append("last_row")
    R = [[float(m[i][j]) for j in range(3)] for i in range(3)]
    for i in range(3):
        for j in range(3):
            dot = sum(R[k][i] * R[k][j] for k in range(3))     # (Rᵀ R)ij
            if abs(dot - (1.0 if i == j else 0.0)) > TOL:
                if "not_orthonormal" not in out:
                    out.append("not_orthonormal")
    d = det3(R)
    if d < 0:
        out.append("reflection")
    elif abs(d - 1.0) > TOL:
        out.append("determinant")
    return out


def is_rigid(m) -> bool:
    return not problems(m)


def det3(R) -> float:
    return (R[0][0] * (R[1][1] * R[2][2] - R[1][2] * R[2][1])
            - R[0][1] * (R[1][0] * R[2][2] - R[1][2] * R[2][0])
            + R[0][2] * (R[1][0] * R[2][1] - R[1][1] * R[2][0]))


def matrix(m) -> tuple[tuple[float, ...], ...]:
    """`m` as a tuple of float rows, refused unless rigid."""
    bad = problems(m)
    if bad:
        raise ValueError("not a rigid transform: " + ", ".join(bad))
    return tuple(tuple(float(x) for x in r) for r in m)


def identity() -> tuple[tuple[float, ...], ...]:
    return tuple(tuple(1.0 if i == j else 0.0 for j in range(4)) for i in range(4))


def compose(a, b) -> tuple[tuple[float, ...], ...]:
    """`a · b`: apply `b`, then `a`."""
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)) for i in range(4))


def inverse(m) -> tuple[tuple[float, ...], ...]:
    """The exact inverse of a rigid transform: `[Rᵀ, −Rᵀ t]` (never the transpose of the whole matrix)."""
    R = [[m[i][j] for j in range(3)] for i in range(3)]
    t = [m[i][3] for i in range(3)]
    Rt = [[R[j][i] for j in range(3)] for i in range(3)]
    ti = [-sum(Rt[i][k] * t[k] for k in range(3)) for i in range(3)]
    return tuple(tuple(Rt[i]) + (ti[i],) for i in range(3)) + ((0.0, 0.0, 0.0, 1.0),)


def similarity(m, scale: float) -> tuple[tuple[float, ...], ...]:
    """The 4×4 of `p_to = scale · R · p_from + t` for a rigid `m = [R|t]`: for composing a path, never stored."""
    return tuple(tuple(scale * m[i][j] for j in range(3)) + (m[i][3],) for i in range(3)) + ((0.0, 0.0, 0.0, 1.0),)


def inverse_similarity(m, scale: float) -> tuple[tuple[float, ...], ...]:
    """The exact inverse of `similarity(m, scale)`: `p_from = Rᵀ (p_to − t) / scale`."""
    R = [[m[i][j] for j in range(3)] for i in range(3)]
    t = [m[i][3] for i in range(3)]
    Rt = [[R[j][i] / scale for j in range(3)] for i in range(3)]
    ti = [-sum(Rt[i][k] * t[k] for k in range(3)) for i in range(3)]
    return tuple(tuple(Rt[i]) + (ti[i],) for i in range(3)) + ((0.0, 0.0, 0.0, 1.0),)


def apply(m, p) -> tuple[float, float, float]:
    return tuple(m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3] for i in range(3))


def rotation_deg(m) -> float:
    """The angle of the rotation block, in degrees."""
    c = (m[0][0] + m[1][1] + m[2][2] - 1.0) / 2.0
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def max_distance(a, b, points) -> float:
    """The largest distance between where `a` and `b` put the same points (mm): 0.0 for no points."""
    return max((math.dist(apply(a, p), apply(b, p)) for p in points), default=0.0)


def round_trip_error(m, points) -> float:
    """How far `inverse(m) · m` moves the points: the round-trip test of a record (brief 5.3)."""
    return max_distance(compose(inverse(m), m), identity(), points)


def round_trip_problems(forward, back) -> list[str]:
    """Whether a module's own pair of transforms are each other's inverse (`back · forward` the identity): the rotation
    entries within `TOL`, the translation within `POINT_TOL_MM` - the round trip of a pair as the module wrote it."""
    P = compose(back, forward)
    out = []
    if any(abs(P[i][j] - (1.0 if i == j else 0.0)) > TOL for i in range(3) for j in range(3)):
        out.append("rotation")
    if any(abs(P[i][3]) > POINT_TOL_MM for i in range(3)):
        out.append("translation")
    return out


def worst(levels) -> str:
    """The worst of the levels of a path (an empty path is `semantic`: nothing ties it)."""
    levels = list(levels)
    if not levels:
        return "semantic"
    return max(levels, key=LEVELS.index)


@dataclass(frozen=True)
class Edge:
    """A transform from one frame to another, within one body. `checks`: check name -> its state (`passed`,
    `failed`, or `not_assessed:<reason>`); `level`: derived from the checks by the registration, never an input;
    `scale`: `p_to = scale · R · p_from + t` (1.0: a rigid edge)."""
    id: str
    frm: str
    to: str
    body: str
    matrix: tuple
    method: str
    checks: dict = field(default_factory=dict)
    level: str = "approximate"
    scale: float = 1.0

    def __post_init__(self):
        if self.body not in BODIES:
            raise ValueError(f"an edge names one body of {BODIES}, not {self.body!r}")
        if not _number(self.scale) or not math.isfinite(self.scale) or self.scale <= 0:
            raise ValueError("an edge's scale is a finite number above zero")
        if self.level not in LEVELS[:2]:
            raise ValueError("an edge is geometric or approximate; a semantic link is no edge")
        object.__setattr__(self, "matrix", matrix(self.matrix))
        if self.frm == self.to:
            raise ValueError("an edge links two different frames")


class Graph:
    """The edges of a case. A path walks an edge forward or backwards (its exact inverse) and never through the
    same frame twice; it stays inside one body."""

    def __init__(self, edges):
        self.edges = list(edges)
        ids = [e.id for e in self.edges]
        if len(ids) != len(set(ids)):
            raise ValueError("two edges share an id")

    def paths(self, a: str, b: str, body: str, max_len: int = 8) -> list[list[tuple[Edge, bool]]]:
        """Every simple path from frame `a` to frame `b` over the edges of `body`: (edge, forward) pairs."""
        out: list[list[tuple[Edge, bool]]] = []
        edges = [e for e in self.edges if e.body == body]

        def walk(at, seen, path):
            if at == b and path:
                out.append(list(path))
                return
            if len(path) >= max_len:
                return
            for e in edges:
                for frm, to, fwd in ((e.frm, e.to, True), (e.to, e.frm, False)):
                    if frm == at and to not in seen and all(p[0].id != e.id for p in path):
                        path.append((e, fwd))
                        walk(to, seen | {to}, path)
                        path.pop()

        if a != b:
            walk(a, {a}, [])
        return out

    @staticmethod
    def compose_path(path) -> tuple:
        """The transform from the first frame of the path to its last (`p_last = M · p_first`)."""
        m = identity()
        for e, fwd in path:
            if e.scale == 1.0:
                step = e.matrix if fwd else inverse(e.matrix)
            else:
                step = similarity(e.matrix, e.scale) if fwd else inverse_similarity(e.matrix, e.scale)
            m = compose(step, m)
        return m

    @staticmethod
    def path_level(path) -> str:
        return worst(e.level for e, _ in path)

    def _closure_round(self, px, py, a: str, points_of) -> tuple[str, list, float | None]:
        """(frame, its points, the closure error there) of the loop that goes from `a` along `px` and back along
        `py`, measured at the first of its frames (by name) that holds points: how far one turn round the loop
        moves them, in that frame's own units. (`a`, [], None) when none of its frames holds a point."""
        walk = list(px) + [(e, not fwd) for e, fwd in reversed(py)]
        starts, at = [], a
        for i, (e, fwd) in enumerate(walk):
            starts.append((at, i))
            at = e.to if fwd else e.frm
        for frame, i in sorted(starts):
            pts = list(points_of(frame))
            if pts:
                return frame, pts, max_distance(self.compose_path(walk[i:] + walk[:i]), identity(), pts)
        return a, [], None

    def cycles(self, points_of) -> list[dict]:
        """Every simple loop of one body, once: two paths between two of its frames that share no edge and no frame
        between their ends. Its closure error is how far one turn round the loop moves the points `points_of(frame)`
        gives (the data's own points; none, no number) - measured at the first frame **of the loop** (by name) that
        holds any, in that frame's units, never at a frame the loop does not pass (`at`: that frame; the review of
        phase 4, R4-07: a frame off the loop is another dataset, and an error read at its points is not the
        loop's). A loop none of whose frames holds a point has no number. `from`, `to`: the first two frames (by
        name) the loop was found between."""
        frames = sorted({f for e in self.edges for f in (e.frm, e.to)})
        seen, out = set(), []
        for body in BODIES:
            for i, a in enumerate(frames):
                for b in frames[i + 1:]:
                    ps = self.paths(a, b, body)
                    for x in range(len(ps)):
                        for y in range(x + 1, len(ps)):
                            ex, ey = {e.id for e, _ in ps[x]}, {e.id for e, _ in ps[y]}
                            if ex & ey or self._inner(ps[x], a) & self._inner(ps[y], a):
                                continue        # two loops in one walk: each is found between its own frames
                            key = frozenset(ex | ey)
                            if key in seen:
                                continue
                            seen.add(key)
                            at, pts, err = self._closure_round(ps[x], ps[y], a, points_of)
                            out.append({"body": body, "from": a, "to": b, "edges": sorted(key),
                                        "closure_mm": err, "points": len(pts), "at": at})
        return out

    @staticmethod
    def _inner(path, start: str) -> set:
        """The frames a path passes between its two ends."""
        at, inner = start, set()
        for e, fwd in path[:-1]:
            at = e.to if fwd else e.frm
            inner.add(at)
        return inner
