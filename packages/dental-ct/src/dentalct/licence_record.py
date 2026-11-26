"""Is the record of a dataset's written permission filled in docs/licences.md?  (dental-ct audit of 17.11.2026, P2-07)

Product weights on a dataset whose licence alone does not allow a commercial model (ToothFairy3, CC BY-NC-SA 4.0) are
trained only when the record of the owners' written permission is filled: the date of the letter, who wrote it, what it
allows, whether it allows training a model for a commercial product (a plain "так"), whom it covers and where the
original is kept.  The pod script asks this before anything is installed (``scripts/licence_record.py``, a wrapper of
this module), and ``dentalct import-dataset --purpose product`` asks it again.  Standard library only, and no import of
the rest of ``dentalct``: the pod runs it with a bare Python.

A field counts as filled only when it says something: a date that exists for "Дата листа"; "так" (or "yes") and nothing
else for the yes/no field - "ні", "не дозволено" or a sentence never open product training (review of stage 5 of the
audit, recheck R7); for the other fields text with at least three letters that is not a placeholder ("не записано",
"TBD", "N/A", "невідомо", "<…>", dashes, dots, question marks …).  Whether the text is true is the person's who fills it
in.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys
import unicodedata
from pathlib import Path

# datasets whose licence alone does not allow a commercial model: their product weights need the owners' written
# permission, recorded under this heading of docs/licences.md
RECORDS = {"toothfairy3": "### Запис про письмовий дозвіл ToothFairy3"}
YES_FIELD = "Лист дозволяє навчати модель для комерційного продукту"
FIELDS = ("Дата листа", "Від кого", "Що дозволено", YES_FIELD, "Кого покриває", "Де зберігається оригінал")
DATE_FIELD = "Дата листа"
YES = {"так", "yes"}            # the only values of YES_FIELD that open product training (compared as _norm gives them)
# what people write instead of a value (compared after lower-casing and dropping punctuation and spaces)
PLACEHOLDERS = {
    "", "незаписано", "незаповнено", "невідомо", "немає", "ні", "так", "todo", "tbd", "tba", "na", "none", "null",
    "unknown", "pending", "notrecorded", "notyet", "later", "x", "xx", "xxx", "див", "дивлист", "see", "seeletter",
}
_DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y")


def _norm(value: str) -> str:
    """Lower case, NFKC, without punctuation, symbols and spaces: what is left of a value's words."""
    v = unicodedata.normalize("NFKC", value).casefold()
    return "".join(ch for ch in v if unicodedata.category(ch)[0] in "LN")


def field_filled(field: str, value: str) -> bool:
    """Whether ``value`` fills ``field`` (see the module docstring)."""
    v = (value or "").strip()
    if not v or (v.startswith("<") and v.endswith(">")):
        return False
    if field == YES_FIELD:
        return _norm(v) in YES
    if field == DATE_FIELD:
        for fmt in _DATE_FORMATS:
            try:
                _dt.datetime.strptime(v, fmt)
                return True
            except ValueError:
                pass
        return False
    n = _norm(v)
    if n in PLACEHOLDERS or n.startswith(("незаписано", "notrecorded", "todo", "tbd")):
        return False
    return sum(ch.isalpha() for ch in n) >= 3  # numeric: 3 letters


def record(text: str, source: str) -> tuple[dict, list[str]]:
    """(the fields found, the fields missing or not filled) of the source's record in ``text``."""
    heading = RECORDS[source]
    start = text.find(heading)
    if start < 0:
        return {}, list(FIELDS)
    body = text[start + len(heading):]
    nxt = re.search(r"^#{1,3} ", body, flags=re.MULTILINE)
    body = body[:nxt.start()] if nxt else body
    found: dict[str, str] = {}
    for line in body.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2:  # numeric: a field and its value
            for f in FIELDS:
                if cells[0].startswith(f):
                    found[f] = cells[1]
    missing = [f for f in FIELDS if not field_filled(f, found.get(f, ""))]
    return found, missing


def default_path() -> Path:
    """docs/licences.md of the package checkout (``DENTALCT_LICENCES_MD`` overrides it)."""
    env = os.environ.get("DENTALCT_LICENCES_MD", "").strip()
    return Path(env) if env else Path(__file__).resolve().parents[2] / "docs" / "licences.md"


def missing_fields(source: str, path: str | os.PathLike | None = None) -> list[str]:
    """The fields of the source's record that are not filled ([] when the source needs no record).  A missing file
    misses every field: no record, no product weights."""
    if source not in RECORDS:
        return []
    p = Path(path) if path else default_path()
    try:
        text = p.read_text(encoding="utf-8")
    except OSError:
        return list(FIELDS)
    return record(text, source)[1]


def main(argv: list[str]) -> int:
    path, source = Path(argv[1]), argv[2]
    if source not in RECORDS:
        return 0
    missing = missing_fields(source, path)
    if missing:
        print(f"[licence] {source}: not filled in {path.name}: {', '.join(missing)}"
              + (f' ("{YES_FIELD}" opens product training only with "так")' if YES_FIELD in missing else ""))
        return 1
    print(f"[licence] {source}: the record of the written permission is filled")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
