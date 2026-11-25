"""Second independent implementation (decision 30.10, A6): reference/ref_measures.py was written by a
separate agent from the YAML and docs/primitives.md only.  Both implementations must agree on
≥ 10 000 random plausible tracings; a discrepancy above 1e-6 is an error."""

import importlib.util
import math

import numpy as np
import pytest

from dentalceph.analyses import evaluate
from dentalceph.geometry.constructs import build_computed
from dentalceph.phantoms import random_tracings

from conftest import CONFIGS, ROOT

TOL = 1e-6
N_SETS = 10_000


def _load_ref():
    spec = importlib.util.spec_from_file_location("ref_measures", ROOT / "reference" / "ref_measures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def ref():
    rm = _load_ref()
    return rm, rm.load_spec(str(CONFIGS))


def _agree(a, b, unit):
    if a is None or b is None or (isinstance(a, float) and not math.isfinite(a)):
        a = None if a is None or not math.isfinite(a) else a
        return a is None and b is None
    d = a - b
    if unit == "deg":
        d = (d + 180.0) % 360.0 - 180.0
    return abs(d) <= TOL


def test_same_measurement_ids(cfg, ref):
    rm, spec = ref
    assert list(spec["measurements"]) and set(spec["measurements"]) == set(cfg.measurements)
    assert rm.spec_problems(spec) == []


def test_agreement_on_10000_random_tracings(cfg, ref):
    rm, spec = ref
    sets = random_tracings(N_SETS, seed=2026)
    batch = {c: np.stack([s[c] for s in sets]) for c in sets[0]}
    ours = evaluate(cfg, build_computed(batch, cfg.computed))
    bad = []
    for i, s in enumerate(sets):
        theirs = rm.compute_all({c: (float(p[0]), float(p[1])) for c, p in s.items()}, spec)
        for mid, m in cfg.measurements.items():
            a = None if ours[mid].value is None else float(ours[mid].value[i])
            if not _agree(a, theirs[mid], m.unit):
                bad.append((i, mid, a, theirs[mid]))
    assert not bad, f"{len(bad)} розбіжностей, перші: {bad[:5]}"


def test_agreement_with_missing_points_and_fallbacks(cfg, ref, rng):
    """Random removal of landmarks: same None pattern, same fallback flags."""
    rm, spec = ref
    codes = list(cfg.landmarks)
    for k, s in enumerate(random_tracings(400, seed=77)):
        drop = set(rng.choice(codes, size=rng.integers(1, 6), replace=False))
        if k % 3 == 0:
            drop |= {"U1L", "L1L"}
        pts = {c: p for c, p in s.items() if c not in drop}
        res = evaluate(cfg, build_computed(pts, cfg.computed))
        theirs, tflags = rm.compute_all_with_flags({c: (float(p[0]), float(p[1])) for c, p in pts.items()}, spec)
        for mid, m in cfg.measurements.items():
            a = None if res[mid].value is None else float(res[mid].value)
            assert _agree(a, theirs[mid], m.unit), (k, mid, sorted(drop), a, theirs[mid])
            if m.kind not in ("sum", "difference") and a is not None:
                ours_flag = m.spec.get("fallback_flag") if res[mid].substitutions else None
                assert ours_flag == tflags.get(mid), (mid, ours_flag, tflags.get(mid))


def test_agreement_on_degenerate_geometry(cfg, ref):
    """Coincident points and parallel tangents: both implementations give no value."""
    rm, spec = ref
    s = random_tracings(1, seed=5)[0]
    pts = dict(s)
    pts["N"] = pts["S"].copy()                                     # SN undefined
    d = pts["Me"] - pts["MT"]
    pts["RP"] = pts["Ar"] + d                                      # ramus tangent ∥ mandibular tangent → no tGo
    res = evaluate(cfg, build_computed(pts, cfg.computed))
    theirs = rm.compute_all({c: (float(p[0]), float(p[1])) for c, p in pts.items()}, spec)
    for mid, m in cfg.measurements.items():
        a = None if res[mid].value is None else float(res[mid].value)
        assert _agree(a, theirs[mid], m.unit), (mid, a, theirs[mid])
    assert theirs["SNA"] is None


def test_spec_snapshot_is_current():
    """Аудит 17.11, P2-02: reference/spec/ is the specification the second implementation is checked against — the
    landmarks, every analysis and docs/primitives.md exactly as the package has them.  The snapshot of 30.10 had
    fallen five analyses and primitives.md behind; a change to any of these files now means copying it there too
    (and rerunning reference/test_ref_selfcheck.py)."""
    spec = ROOT / "reference" / "spec"
    pairs = [(CONFIGS / "landmarks.yaml", spec / "landmarks.yaml"), (ROOT / "docs" / "primitives.md", spec / "primitives.md")]
    ours = sorted(p.name for p in (CONFIGS / "analyses").glob("*.yaml"))
    theirs = sorted(p.name for p in (spec / "analyses").glob("*.yaml"))
    assert ours == theirs, f"файли аналізів у reference/spec/analyses — не ті, що в configs/analyses: {ours} ≠ {theirs}"
    pairs += [(CONFIGS / "analyses" / n, spec / "analyses" / n) for n in ours]
    stale = [str(b.relative_to(ROOT)) for a, b in pairs if a.read_bytes() != b.read_bytes()]
    assert not stale, f"знімок специфікації застарів (скопіюйте з configs/ чи docs/): {stale}"
