#!/usr/bin/env python3
"""Change a note by exact replacements, each of which must match exactly once.

A project note is written back whole, so a change made from an old copy erases what another
session added. Read the note's current text into a file, describe the change as pairs, apply
them here and write the result back. Nothing is written unless every pair matches exactly once.

Usage: python3 note_edit.py <note.md> <pairs.json> [<out.md>]
  pairs.json: [{"old": "text as it stands now", "new": "its replacement"}, ...]
  without <out.md> the note itself is rewritten.
"""
import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    note, pairs = Path(argv[1]), json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    out = Path(argv[3]) if len(argv) == 4 else note
    text = note.read_text(encoding="utf-8")
    problems = []
    for i, pair in enumerate(pairs, 1):
        n = text.count(pair["old"])
        if n != 1:
            problems.append(f"pair {i}: matches {n} times: {pair['old'][:70]!r}")
    if problems:
        print("nothing written:\n  " + "\n  ".join(problems))
        return 1
    for pair in pairs:
        text = text.replace(pair["old"], pair["new"])
    out.write_text(text, encoding="utf-8")
    print(f"{len(pairs)} replacement(s) written to {out} ({len(text)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
