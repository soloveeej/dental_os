"""OUT-06 (audit P1-07): one table maps 2.0 codes to v1 labels. Every code of ``schemas/label_codes.csv`` gets its
``v1_code`` from the code (scalar and vectorised), the rule itself is pinned here, and v1 99 never trains - so an
artifact (103) can never train as gingiva. The audit's breakage B12 (artifact -> 0) fails these tests."""

import csv
from importlib import resources

import numpy as np
import pytest

from alignerseg.fdi import GINGIVA, IGNORE, fdi_to_class
from dentalseg import conventions as cv
from dentalseg import document as dm
from dentalseg import v1map


def _rows():
    with resources.files("dentalseg.schemas").joinpath("label_codes.csv").open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_every_code_of_the_table_maps_as_the_table_says():
    rows = _rows()
    assert [int(r["code"]) for r in rows] == list(cv.ALL_CODES)               # the table covers every 2.0 code
    codes = np.array([int(r["code"]) for r in rows])
    want = np.array([int(r["v1_code"]) for r in rows])
    assert [dm.v1_code(c) for c in codes] == want.tolist()
    assert dm.v1_codes(codes).tolist() == want.tolist()
    assert dm.v1_code is v1map.v1_code                                        # one table, not two


def test_the_rule_itself():
    """Written out once more on purpose: a change of the table must change this test too."""
    assert {c: v1map.v1_code(c) for c in (0, 99, 100, 101, 102, 103, 104, 255)} == \
        {0: 0, 99: 99, 100: 0, 101: 0, 102: 0, 103: 99, 104: 0, 255: 99}
    assert all(v1map.v1_code(c) == c for c in cv.PERMANENT + cv.PRIMARY)
    assert all(v1map.v1_code(c) == 99 for c in cv.SUPERNUMERARY)


@pytest.mark.parametrize("jaw", ["upper", "lower"])
def test_the_training_role_of_every_code_is_what_training_does(jaw):
    """The table's v1_training_role against ``fdi_to_class``: an artifact never trains, regions train as gingiva."""
    for r in _rows():
        code, role = int(r["code"]), r["v1_training_role"]
        cls = int(fdi_to_class(dm.v1_codes([code]), jaw)[0])
        if role.startswith("IGNORE"):
            assert cls == IGNORE, code
        elif role.startswith("class 0"):
            assert cls == GINGIVA, code
        else:
            assert role.startswith("positional class"), (code, role)
            assert (cls not in (IGNORE, GINGIVA)) == (cv.jaw_of(code) == jaw), code    # the other jaw's: IGNORE
    assert int(fdi_to_class(dm.v1_codes([103]), jaw)[0]) == IGNORE                    # OUT-06, said once more
