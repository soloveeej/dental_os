"""Restricted unpickling for third-party data files.

A plain ``pickle.load`` can execute arbitrary code, so pickles that come with a public dataset are
read with an allowlist: Python containers and scalars, numpy arrays / dtypes / scalars and (only
when pandas is installed) pandas data classes. Anything else, e.g. ``os.system`` or
``builtins.eval``, raises ``pickle.UnpicklingError`` naming the blocked global.
"""

from __future__ import annotations

import importlib
import io
import pickle

_ALLOWED = {
    ("builtins", "set"), ("builtins", "frozenset"), ("builtins", "complex"),
    ("builtins", "slice"), ("builtins", "range"), ("builtins", "bytearray"),
    ("builtins", "list"), ("builtins", "dict"), ("builtins", "tuple"), ("builtins", "int"),
    ("builtins", "float"), ("builtins", "str"), ("builtins", "bool"), ("builtins", "bytes"),
    ("collections", "OrderedDict"), ("collections", "defaultdict"),
    ("_codecs", "encode"),  # protocol-2 pickles rebuild bytes with it
    ("numpy", "ndarray"), ("numpy", "dtype"),
    ("numpy.core.multiarray", "_reconstruct"), ("numpy._core.multiarray", "_reconstruct"),
    ("numpy.core.multiarray", "scalar"), ("numpy._core.multiarray", "scalar"),
    ("numpy.core.numeric", "_frombuffer"), ("numpy._core.numeric", "_frombuffer"),
}
_DATA_PACKAGES = ("numpy", "pandas")
_FORBIDDEN_SUBMODULES = ("numpy.f2py", "numpy.distutils", "numpy.testing", "numpy.ctypeslib",
                         "pandas.io", "pandas.util", "pandas.testing", "pandas.plotting")
_PANDAS_RECONSTRUCTORS = {"_new_Index", "new_block", "_unpickle_block", "_unpickle_series_compat",
                          "_new_PeriodIndex", "_new_DatetimeIndex", "_new_IntervalIndex",
                          "__newobj__"}


class SafeUnpickler(pickle.Unpickler):
    def find_class(self, module: str, name: str):
        if (module, name) in _ALLOWED:
            return super().find_class(module, name)
        if (module.split(".")[0] in _DATA_PACKAGES and not module.startswith(_FORBIDDEN_SUBMODULES)
                and name not in ("memmap", "DataSource")):
            obj = getattr(importlib.import_module(module), name, None)
            if isinstance(obj, type) or (module.startswith("pandas") and name in _PANDAS_RECONSTRUCTORS):
                return obj
        raise pickle.UnpicklingError(f"blocked global in pickle: {module}.{name}")


def loads(data: bytes):
    return SafeUnpickler(io.BytesIO(data)).load()


def load(path):
    with open(path, "rb") as fh:
        return loads(fh.read())
