import warnings

import numpy as np
import pytest

warnings.filterwarnings("ignore", category=RuntimeWarning)

# a synthetic approval, for tests of the enabled path only (configs/thresholds.yaml stays pending)
TEST_APPROVER, TEST_APPROVED_AT = "test:all-approved", "1970-01-01"


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: long-running tests (nnU-Net smoke test)")


@pytest.fixture(scope="session")
def phantom():
    from dentalct.synthetic import PhantomConfig, make_phantom

    return make_phantom(PhantomConfig(spacing=0.4))


@pytest.fixture(scope="session")
def analysis(phantom):
    """The package configuration: every parameter pending, so every verdict is disabled."""
    from dentalct.analysis import analyze_case

    return analyze_case(phantom.hu, phantom.labels, "phantom:main", trust_phantom_id=True, log=lambda *a: None)


@pytest.fixture(scope="session")
def approved_params():
    from dentalct.params import load_params

    return load_params().all_approved(TEST_APPROVER, TEST_APPROVED_AT)


@pytest.fixture(scope="session")
def analysis_approved(phantom, approved_params):
    """The same phantom with every parameter approved: the verdicts are given."""
    from dentalct.analysis import analyze_case

    return analyze_case(phantom.hu, phantom.labels, "phantom:approved", trust_phantom_id=True, log=lambda *a: None,
                        params=approved_params)


@pytest.fixture
def rng():
    return np.random.default_rng(0)
