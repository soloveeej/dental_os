"""Is the record of a dataset's written permission filled in docs/licences.md?  Exit 0 when it is (or when the
dataset needs none), 1 otherwise, naming the fields not filled.  The pod script runs it before the package is installed
(dental-ct audit of 17.11.2026, P2-07), so it loads ``src/dentalct/licence_record.py`` by its path: standard library
only, the same rules as ``dentalct import-dataset --purpose product``.

    python3 scripts/licence_record.py docs/licences.md toothfairy3
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src" / "dentalct" / "licence_record.py"
_spec = importlib.util.spec_from_file_location("dentalct_licence_record", _SRC)
LR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LR)
RECORDS, FIELDS, YES_FIELD, record, field_filled = LR.RECORDS, LR.FIELDS, LR.YES_FIELD, LR.record, LR.field_filled

if __name__ == "__main__":
    sys.exit(LR.main(sys.argv))
