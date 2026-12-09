#!/usr/bin/env python3
"""Check that the copies kept in the repository say what the originals said. Reads only.

A copy in the repository may begin with an HTML comment that names its source; the comment is
left out of the comparison. Line ends at the two ends of a file are not compared.

Usage: python3 -I compare_copies.py <pairs.tsv>
  pairs.tsv: one pair per line, `<original file><TAB><copy in the repository>`
Exit 1 when any pair differs.
"""
import difflib
import re
import sys
from pathlib import Path


def body(text: str) -> str:
    return re.sub(r"\A(\s*<!--.*?-->\s*)+", "", text, flags=re.S).strip("\n")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    differ = 0
    for row in Path(argv[1]).read_text(encoding="utf-8").splitlines():
        if not row.strip() or row.startswith("#"):
            continue
        original, copy = (Path(part.strip()) for part in row.split("\t")[:2])
        a = original.read_text(encoding="utf-8").strip("\n")
        b = body(copy.read_text(encoding="utf-8"))
        if a == b:
            print(f"identical  {original.name}  ==  {copy}")
            continue
        differ += 1
        la, lb = a.splitlines(), b.splitlines()
        blocks = [op for op in difflib.SequenceMatcher(None, la, lb, autojunk=False).get_opcodes() if op[0] != "equal"]
        print(f"DIFFERENT  {original.name}  vs  {copy}: {len(blocks)} block(s); first at line {blocks[0][1] + 1 if blocks else '?'}")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
