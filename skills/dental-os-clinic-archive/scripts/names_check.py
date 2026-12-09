#!/usr/bin/env python3
"""Before a saved output of a census script leaves the clinic's computer: does it look like counts only?

    python3 names_check.py FILE [FILE ...]        # on the clinic's computer; prints numbers, never the text

For each file: how many lines hold a path, how many hold two capitalised Cyrillic or Latin words in a row or
joined by `;`, `,` or `_` (a name's shape), how many distinct words there are and how many of them occur once.
Aggregate output has a small vocabulary of key names; a list of people or folders has hundreds of words that occur
once. A file that is not plain UTF-8 text (UTF-16 or cp1251 from Excel, a Word file, anything with a zero byte)
cannot be checked and is refused. Only the file's own name is printed, and only when it is plain ASCII.

Exit status: 0 - every file looks like counts; 1 - at least one looks like names, is not plain text or cannot be
read: it stays on the clinic's computer; 2 - no file given.

It is a tripwire, not a proof. It misses a short list of single words, names written in capitals and surnames with
initials. So it is used only on the saved standard output of the census scripts, which their tests keep free of
names; no other file is read or copied, whatever this check says.
"""
from __future__ import annotations

import collections
import os
import re
import sys

WORD = re.compile(r"[A-Za-zА-Яа-яІіЇїЄєҐґ'_]{3,}")
CAPITALISED = r"[А-ЯІЇЄҐA-Z][а-яіїєґa-z']{2,}"
NAME_PAIR = re.compile(rf"(?<![A-Za-zА-Яа-яІіЇїЄєҐґ']){CAPITALISED}(?:\s+|\s*[;,_]\s*){CAPITALISED}(?![a-zа-яіїєґ'])")
PATH = re.compile(r"(/Users/|/home/|/mnt/|/sessions/|[A-Za-z]:\\)")
CYR = re.compile(r"[А-Яа-яІіЇїЄєҐґ]")
PLAIN_NAME = re.compile(r"[A-Za-z0-9_.-]+")


def shown(path: str) -> str:
    name = os.path.basename(path)
    return f"…/{name}" if PLAIN_NAME.fullmatch(name) else "…/(name not shown)"


def check(path: str) -> bool:
    try:
        raw = open(path, "rb").read()
    except OSError as exc:
        print(f"{shown(path)}: CANNOT BE READ ({type(exc).__name__}) - do not copy")
        return False
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is None or "\x00" in text:
        print(f"{shown(path)}: {len(raw)} bytes, NOT PLAIN UTF-8 TEXT - cannot be checked, do not copy")
        return False
    lines = text.splitlines()
    words = collections.Counter(WORD.findall(text))
    once = sum(1 for n in words.values() if n == 1)
    paths = sum(bool(PATH.search(line)) for line in lines)
    pairs = sum(bool(NAME_PAIR.search(line)) for line in lines)
    cyr = sum(1 for w in words if CYR.search(w))
    suspicious = paths > 0 or pairs > 0 or (len(words) > 150 and once > len(words) // 2)
    print(f"{shown(path)}: lines {len(lines)}, with a path {paths}, with a name-like pair {pairs}, distinct words "
          f"{len(words)} (Cyrillic {cyr}, once-only {once}) -> "
          f"{'LOOKS LIKE NAMES - do not copy' if suspicious else 'counts only, as far as this check sees'}")
    return not suspicious


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(0 if all([check(p) for p in sys.argv[1:]]) else 1)
