#!/usr/bin/env python3
"""Change a note by exact replacements, each of which must match exactly once.

A project note is written back whole, so a change made from an old copy erases what another
session added. Read the note's current text into a file, describe the change as pairs, apply
them here and write the result back. Every pair is looked up in the text as it stands BEFORE any
replacement, and nothing is written unless every pair matches exactly once and no two pairs
touch the same place.

Usage: python3 note_edit.py <note.md> <pairs.json> [<out.md>]
  pairs.json: [{"old": "text as it stands now", "new": "its replacement"}, ...]
  without <out.md> the note itself is rewritten.
Exit 0 written, 1 nothing written (the lines say why), 2 wrong arguments.
"""
import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    note = Path(argv[1])
    try:
        pairs = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    except ValueError as error:
        print(f"nothing written: {argv[2]} is not JSON ({error})")
        return 1
    out = Path(argv[3]) if len(argv) == 4 else note
    text = note.read_text(encoding="utf-8")
    problems, spans = [], []
    if not isinstance(pairs, list) or not pairs:
        problems.append("pairs.json must be a list with at least one pair")
        pairs = []
    for i, pair in enumerate(pairs, 1):
        if not (isinstance(pair, dict) and isinstance(pair.get("old"), str) and isinstance(pair.get("new"), str) and pair["old"]):
            problems.append(f'pair {i}: must be {{"old": "<text, not empty>", "new": "<text>"}}')
            continue
        n = text.count(pair["old"])
        if n != 1:
            problems.append(f"pair {i}: matches {n} times: {pair['old'][:70]!r}")
            continue
        start = text.index(pair["old"])
        spans.append((start, start + len(pair["old"]), pair["new"], i))
    spans.sort()
    for (_, end, _, i), (start, _, _, j) in zip(spans, spans[1:]):
        if start < end:
            problems.append(f"pairs {i} and {j} touch the same place in the note: join them into one pair")
    if problems:
        print("nothing written:\n  " + "\n  ".join(problems))
        return 1
    pieces, at = [], 0
    for start, end, new, _ in spans:
        pieces += [text[at:start], new]
        at = end
    result = "".join(pieces) + text[at:]
    out.write_text(result, encoding="utf-8")
    print(f"{len(spans)} replacement(s) written to {out} ({len(result)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
