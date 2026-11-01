import numpy as np
import pytest

from alignerseg.synth import generate_jaw, to_scanner_frame


@pytest.fixture(scope="session")
def jaws():
    """A few synthetic jaws: (jaw, V_canonical, F, classes, V_scanner, T_canonical_to_scanner)."""
    rng = np.random.default_rng(123)
    out = []
    for jaw in ("lower", "upper", "lower", "upper"):
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=0.55)
        Vs, T = to_scanner_frame(V, jaw, rng, "random")
        out.append((jaw, V, F, cls, Vs, T))
    return out
