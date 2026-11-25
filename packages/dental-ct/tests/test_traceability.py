"""Dental-ct audit of 17.11.2026, P2-05: the table requirement -> test -> state in the repository is the one the files
give now (`scripts/traceability.py`), so it cannot go stale; its shares are counted over the whole catalogue."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("traceability", ROOT / "scripts" / "traceability.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_traceability_table_is_the_one_the_files_give():
    T = _script()
    rows, shares = T.table()
    committed = (ROOT / "docs" / "ct-analysis" / "traceability-state.csv").read_text(encoding="utf-8")
    assert committed == T.render(rows), "the table is stale: python scripts/traceability.py"
    # the catalogue as the audit counted it: 171 requirements of v1, 129 breakages, 36 hazards
    assert [shares[k][2] for k in ("requirements v1", "breakages", "hazards")] == [171, 129, 36]
    assert {r["state"] for r in rows} <= {"test", "code", "none"}
    named = [r for r in rows if r["state"] == "test"]
    assert named and all("::" in p for r in named for p in r["tests"].split("; "))
