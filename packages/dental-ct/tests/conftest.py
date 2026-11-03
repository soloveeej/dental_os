import warnings

import numpy as np
import pytest

warnings.filterwarnings("ignore", category=RuntimeWarning)


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: long-running tests (nnU-Net smoke test)")


@pytest.fixture(scope="session")
def phantom():
    from dentalct.synthetic import PhantomConfig, make_phantom

    return make_phantom(PhantomConfig(spacing=0.4))


@pytest.fixture(scope="session")
def analysis(phantom):
    from dentalct.analysis import analyze_case

    return analyze_case(phantom.hu, phantom.labels, "PHANTOM", log=lambda *a: None)


@pytest.fixture
def rng():
    return np.random.default_rng(0)
