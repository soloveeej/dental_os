#!/usr/bin/env python3
"""Check that the copies kept in the repository say what the originals said. Reads only.

A copy in the repository may begin with an HTML comment that names its source; the comment is
left out of the comparison. Not compared either: a byte-order mark, Windows line ends, and empty
lines at the two ends of a file.

Usage: python3 -I compare_copies.py <pairs.tsv>
  pairs.tsv: one pair per line, `<original file><TAB><copy in the repository>`; `#` starts a comment.
  An attachment is stored under an id before its name: write the path as `ls` shows it.
  A relative path is taken from the folder the script is started in. Only text files are compared:
  for an image or an archive compare the sha256 (cache_inventory.py).
Exit 0 every pair identical, 1 a pair differs, 2 a row or a file could not be read, or no pair given.
"""
import difflib
import re
import sys
from pathlib import Path


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def body(text: str) -> str:
    return re.sub(r"\A(\s*<!--.*?-->\s*)+", "", text, flags=re.S).strip("\n")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    differ = unread = seen = 0
    for number, row in enumerate(Path(argv[1]).read_text(encoding="utf-8").splitlines(), 1):
        if not row.strip() or row.startswith("#"):
            continue
        parts = [part.strip() for part in row.split("\t")]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            print(f"UNREADABLE  row {number}: expected `<original><TAB><copy>`")
            unread += 1
            continue
        original, copy = Path(parts[0]), Path(parts[1])
        try:
            a, b = text_of(original).strip("\n"), body(text_of(copy))
        except (OSError, UnicodeDecodeError) as error:
            print(f"UNREADABLE  row {number}: {type(error).__name__}: {error}")
            unread += 1
            continue
        if a == b:
            seen += 1
            print(f"identical  {original.name}  ==  {copy}")
            continue
        differ += 1
        la, lb = a.splitlines(), b.splitlines()
        blocks = [op for op in difflib.SequenceMatcher(None, la, lb, autojunk=False).get_opcodes() if op[0] != "equal"]
        print(f"DIFFERENT  {original.name}  vs  {copy}: {len(blocks)} block(s); first at line {blocks[0][1] + 1 if blocks else '?'}")
    if not (differ or unread or seen):
        print("no pair in the file")
        return 2
    return 2 if unread else (1 if differ else 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
