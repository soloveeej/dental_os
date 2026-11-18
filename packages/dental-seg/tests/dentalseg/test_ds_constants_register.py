"""Audit P3-07: the engineering constants are registered with a status and a source (docs/engineering_constants.csv),
and the register is tied to the code - every snippet it names must stand in its file, so a value changed in the
code fails here until the register says the same."""

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTER = ROOT / "docs" / "engineering_constants.csv"
STATUSES = {
    "decided",        # a decision or requirement ID, or the brief, fixes the value
    "measured",       # set from data named in the source
    "provisional",    # chosen by hand: no measurement behind it, at most a reason
    "verify",         # a source is cited but not confirmed
}


def _rows():
    with open(REGISTER, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_every_row_is_complete_and_its_status_known():
    rows = _rows()
    assert rows and [r["id"] for r in rows] == [f"EV-{i:02d}" for i in range(1, len(rows) + 1)]
    for r in rows:
        assert r["status"] in STATUSES, r["id"]
        assert r["value"].strip() and r["used_for"].strip() and r["source"].strip(), r["id"]
        assert r["next"].strip(), r["id"]                                # "-" when nothing is planned
        if r["status"] == "decided":
            assert re.search(r"\b(?:[DGTK]-\d\d|IN-\d\d|brief)\b", r["source"]), r["id"]


def test_every_snippet_stands_in_its_file():
    missing = []
    for r in _rows():
        text = (ROOT / r["file"]).read_text(encoding="utf-8")
        missing += [f"{r['id']} {r['file']}: {s}" for s in r["snippets"].split(" || ") if s not in text]
    assert missing == []


def test_a_changed_value_is_caught():
    r = next(x for x in _rows() if x["id"] == "EV-01")
    text = (ROOT / r["file"]).read_text(encoding="utf-8").replace("OPEN_RATIO = 0.10", "OPEN_RATIO = 0.12")
    assert r["snippets"] not in text
