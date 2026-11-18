"""Is the record of a dataset's written permission filled in docs/licences.md?  Exit 0 when it is (or when the
dataset needs none), 1 otherwise, naming the empty fields.  Standard library only: the pod script runs it before the
package is installed (dental-ct audit of 17.11.2026, P2-07).

    python3 scripts/licence_record.py docs/licences.md toothfairy3
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# datasets whose licence alone does not allow a commercial model: their product weights need the owners' written
# permission, recorded under this heading of docs/licences.md
RECORDS = {"toothfairy3": "### Запис про письмовий дозвіл ToothFairy3"}
FIELDS = ("Дата листа", "Від кого", "Що дозволено", "Кого покриває", "Де зберігається оригінал")
EMPTY = re.compile(r"^(?:|не записано|—|-|\?|todo)$", re.IGNORECASE)


def record(text: str, source: str) -> tuple[dict, list[str]]:
    """(the fields found, the fields missing or empty) of the source's record in ``text``."""
    heading = RECORDS[source]
    start = text.find(heading)
    if start < 0:
        return {}, list(FIELDS)
    body = text[start + len(heading):]
    nxt = re.search(r"^#{1,3} ", body, flags=re.MULTILINE)
    body = body[:nxt.start()] if nxt else body
    found = {}
    for line in body.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2:
            for f in FIELDS:
                if cells[0].startswith(f):
                    found[f] = cells[1]
    missing = [f for f in FIELDS if EMPTY.match(found.get(f, "").strip())]
    return found, missing


def main(argv: list[str]) -> int:
    path, source = Path(argv[1]), argv[2]
    if source not in RECORDS:
        return 0
    _, missing = record(path.read_text(encoding="utf-8"), source)
    if missing:
        print(f"[licence] {source}: not filled in {path.name}: {', '.join(missing)}")
        return 1
    print(f"[licence] {source}: the record of the written permission is filled")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
