#!/usr/bin/env python3
"""Print the text of chosen turns without their tool calls. Reads the store of history_store.py.

One-line English narration between tool calls is dropped when the chat's language is not English
(`--keep-english` keeps it). Long lines can be cut with `cut -c1-800`.

Usage: python3 -I prose_digest.py <turns-dir> [--keep-english] <n> [<n> ...]
"""
import re
import sys
from pathlib import Path

TOOL = re.compile(r'<tool name=".*?</tool>\n?', re.S)
NON_LATIN = re.compile("[^\x00-ɏ]")


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--keep-english"]
    keep_english = "--keep-english" in argv
    if len(args) < 2:
        print(__doc__)
        return 2
    folder = Path(args[0])
    for n in (int(a) for a in args[1:]):
        found = next(iter(folder.glob(f"{n:03d}-*.txt")), None)
        if not found:
            print(f"===== TURN {n}: missing")
            continue
        lines = []
        for line in TOOL.sub("", found.read_text(encoding="utf-8")).splitlines():
            text = line.strip()
            if not text:
                continue
            narration = not NON_LATIN.search(text) and len(text) < 400 and not text.startswith(("-", "|", "#", "*", "["))
            if narration and not keep_english:
                continue
            lines.append(line.rstrip())
        print(f"===== TURN {n} ({found.name[-5]}) =====")
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
