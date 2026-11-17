"""The catalog of deliberate breaks stays in step with the code: every entry applies exactly once."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("mutation_catalog", ROOT / "tests" / "mutations" / "catalog.py")
CATALOG = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CATALOG)


@pytest.mark.parametrize("entry", CATALOG.MUT, ids=[m[0] for m in CATALOG.MUT])
def test_every_break_applies_once(entry):
    mid, rel, old, new = entry[:4]
    text = (ROOT / rel).read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{mid}: the rule moved; update tests/mutations/catalog.py"
    assert old != new


def test_ids_are_unique_and_combinations_known():
    ids = [m[0] for m in CATALOG.MUT]
    assert len(ids) == len(set(ids))
    assert all(i in ids for combo in CATALOG.COMBINATIONS for i in combo)
    for m in CATALOG.MUT:
        assert len(m) == 5 or (len(m) == 6 and m[5].startswith("redundant: "))
