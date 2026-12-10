import os
from dentalct.mod import f
def test_f():
    assert f() == 1
def test_config_env():
    assert os.environ["DENTALCT_CONFIG"].endswith("configs")
