import copy
import shutil
import warnings
from pathlib import Path

import numpy as np
import pytest
import yaml

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "configs"


@pytest.fixture(scope="session")
def cfg():
    from dentalceph.config import load_config

    return load_config(CONFIGS)


@pytest.fixture(scope="session")
def cfg_keep(tmp_path_factory):
    """configs/ with the К1 safeguard off (one contour of Ar kept at a significant rotation) — for the tests of the
    geometry of Ar itself at large rotations, which the safeguard would otherwise hide."""
    from dentalceph.config import load_config

    dst = tmp_path_factory.mktemp("keep") / "configs"
    shutil.copytree(CONFIGS, dst)
    p = dst / "geometry.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    d["ar_shift"]["single_contour_at_significant_rotation"] = "keep"
    p.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return load_config(dst)


@pytest.fixture(scope="session")
def cfg_reject(tmp_path_factory):
    """configs/ with the К1 model of 0.6.0 — one contour of Ar: draws with the second Ar beyond Ba rejected
    (single_contour_model: reject) and the safeguard by the rotation as a whole — kept for the comparison (Л2)."""
    from dentalceph.config import load_config

    dst = tmp_path_factory.mktemp("reject") / "configs"
    shutil.copytree(CONFIGS, dst)
    p = dst / "geometry.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    d["ar_shift"]["single_contour_model"] = "reject"
    d["ar_shift"]["single_contour_at_significant_rotation"] = "not_determined"
    p.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return load_config(dst)


@pytest.fixture(scope="session")
def cfg_mark_lifts(tmp_path_factory):
    """configs/ with a usable Л6 mark lifting the safeguard (М4, as before 0.10.1) — kept for the comparison after П1 (а:
    the safeguard acts for the marked too, the default)."""
    from dentalceph.config import load_config

    dst = tmp_path_factory.mktemp("mark_lifts") / "configs"
    shutil.copytree(CONFIGS, dst)
    p = dst / "geometry.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    d["ar_shift"]["mark_lifts_safeguard"] = True
    p.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return load_config(dst)


@pytest.fixture(scope="session")
def cfg_model(tmp_path_factory):
    """configs/ with the deterministic side by the weights of the model (Л2, as in 0.7.0) and no safeguard — for the
    tests of that rule, kept for the comparison after М1 (the default is the rule of К1 until the prior of Л3)."""
    from dentalceph.config import load_config

    dst = tmp_path_factory.mktemp("model") / "configs"
    shutil.copytree(CONFIGS, dst)
    p = dst / "geometry.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    d["ar_shift"]["single_contour_at_significant_rotation"] = "keep"
    d["ar_shift"]["deterministic_side_weights"] = "model"
    p.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return load_config(dst)


@pytest.fixture(scope="session")
def typical():
    from dentalceph.phantoms import typical_tracing

    return typical_tracing()


@pytest.fixture
def typical_doc(typical):
    from dentalceph.phantoms import tracing_to_input

    return tracing_to_input(typical, sex="M", age_years=30)


@pytest.fixture
def config_copy(tmp_path):
    """A writable copy of configs/; edit(path, fn) changes one YAML file in place.  Numbers that a decision of the
    register set (configs/decisions.yaml, sets) follow into the copy's register, as a new decision would (аудит 17.11,
    P2-09) — unless follow=False: the tests of the register check the mismatch itself."""
    from dentalceph.config import follow_register

    dst = tmp_path / "configs"
    shutil.copytree(CONFIGS, dst)

    class C:
        root = dst

        @staticmethod
        def edit(rel, fn, follow=True):
            p = dst / rel
            d = yaml.safe_load(p.read_text(encoding="utf-8"))
            fn(d)
            p.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
            if follow:
                follow_register(dst, rel)

    return C


@pytest.fixture
def rng():
    return np.random.default_rng(0)


def points_with_computed(cfg, pts):
    from dentalceph.geometry.constructs import build_computed

    return build_computed({k: np.asarray(v, float) for k, v in pts.items()}, cfg.computed)


def values(cfg, pts, ids=None):
    from dentalceph.analyses import evaluate

    res = evaluate(cfg, points_with_computed(cfg, pts), ids)
    return {k: (None if v.value is None else float(v.value)) for k, v in res.items()}


def deep(d):
    return copy.deepcopy(d)
