"""Shared fixtures: the synthetic head made once per session (not a person's face; dentalface.synthetic)."""
import json

import numpy as np
import pytest

from dentalface import register, synthetic


def similarity(doc):
    M = np.array(doc["transform_moving_to_fixed"])
    return doc["scale_moving_to_fixed"], M[:3, :3], M[:3, 3]


def placed(doc, points):
    s, R, t = similarity(doc)
    return s * np.asarray(points) @ R.T + t


def worst(doc, moving, fixed):
    """The largest distance (in the fixed surface's units) between the registered and the known points."""
    return float(np.linalg.norm(placed(doc, moving) - np.asarray(fixed), axis=1).max())


def make(tmp, **options):
    made = synthetic.make(tmp, **options)
    return tmp, made


def teeth(root):
    return register.register_teeth(root / "retractor", (root / "teeth_upper.ply").read_bytes(),
                                   pairs_raw=(root / "pairs_teeth.json").read_bytes())


def states(root, state):
    return register.register_states(root / state, root / "retractor", (root / "region.json").read_bytes(),
                                    pairs_raw=(root / f"pairs_{state}.json").read_bytes())


@pytest.fixture(scope="session")
def clean(tmp_path_factory):
    """The head without noise: (folder, what was planted)."""
    return make(tmp_path_factory.mktemp("clean"))


@pytest.fixture(scope="session")
def noisy(tmp_path_factory):
    return make(tmp_path_factory.mktemp("noisy"), noise=0.1, seed=3)


@pytest.fixture(scope="session")
def clean_teeth(clean):
    return teeth(clean[0])


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))
