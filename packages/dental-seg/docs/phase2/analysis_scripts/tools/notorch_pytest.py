"""Run the test suite as if torch were not installed (the dental_os monorepo's default environment)."""
import importlib.abc
import sys


class _NoTorch(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name == "torch" or name.startswith("torch."):
            raise ModuleNotFoundError(f"No module named '{name}'", name=name)
        return None


sys.meta_path.insert(0, _NoTorch())
import pytest  # noqa: E402

sys.exit(pytest.main(sys.argv[1:]))
