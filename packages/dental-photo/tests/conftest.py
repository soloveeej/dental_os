import pytest

from photoanalysis.core.config import load_config


@pytest.fixture(scope="session")
def cfg():
    return load_config()
