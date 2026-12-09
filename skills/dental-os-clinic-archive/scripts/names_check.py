#!/usr/bin/env python3
"""Before a script's output leaves the clinic's computer: does it look like counts only?

    python3 names_check.py FILE [FILE ...]        # on the clinic's computer; prints numbers, never the text

For each file: how many lines hold a path, how many hold two capitalised Cyrillic or Latin words in a row (a name's
shape), how many distinct words there are and how many of them occur once. Aggregate output has a small vocabulary of
key names; a list of people or folders has hundreds of words that occur once. Exit status 1 when a file looks like it
holds names - then read it on the clinic's computer only, and bring out the counts by hand.

It is a tripwire, not a proof: a file that passes is still read by a person before it goes into the repository.
"""
from __future__ import annotations

import collections
import re
import sys

WORD = re.compile(r"[A-Za-zА-Яа-яІіЇїЄєҐґ'_]{3,}")
NAME_PAIR = re.compile(r"\b[А-ЯІЇЄҐA-Z][а-яіїєґa-z']{2,}\s+[А-ЯІЇЄҐA-Z][а-яіїєґa-z']{2,}\b")
PATH = re.compile(r"(/Users/|/home/|/mnt/|/sessions/|[A-Za-z]:\\)")
CYR = re.compile(r"[А-Яа-яІіЇїЄєҐґ]")


def check(path: str) -> bool:
    text = open(path, encoding="utf-8", errors="replace").read()
    lines = text.splitlines()
    words = collections.Counter(WORD.findall(text))
    once = sum(1 for n in words.values() if n == 1)
    paths = sum(bool(PATH.search(line)) for line in lines)
    pairs = sum(bool(NAME_PAIR.search(line)) for line in lines)
    cyr = sum(1 for w in words if CYR.search(w))
    suspicious = paths > 0 or pairs > 0 or (len(words) > 150 and once > len(words) // 2)
    print(f"{path}: lines {len(lines)}, with a path {paths}, with a name-like pair {pairs}, distinct words {len(words)} "
          f"(Cyrillic {cyr}, once-only {once}) -> {'LOOKS LIKE NAMES - do not copy' if suspicious else 'counts only, as far as this check sees'}")
    return not suspicious


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(0 if all([check(p) for p in sys.argv[1:]]) else 1)
