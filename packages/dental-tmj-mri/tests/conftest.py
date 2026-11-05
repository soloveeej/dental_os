import sys
from pathlib import Path

# tests/ holds the SYNTHETIC DICOM generator used by several test modules
sys.path.insert(0, str(Path(__file__).parent))

import pytest


@pytest.fixture(autouse=True)
def _key_store_in_tmp(tmp_path_factory, monkeypatch):
    """Dataset imports keep their secret salt in a key store; tests never touch the real one."""
    monkeypatch.setenv("TMJMRI_KEY_DIR", str(tmp_path_factory.mktemp("keys") / "store"))
