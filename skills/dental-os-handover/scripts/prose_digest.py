#!/usr/bin/env python3
"""Print the text of chosen turns without their tool calls. Reads the store of history_store.py.

Every line of the text is printed whole (empty lines are not printed). A turn of the user is
never shortened. With
`--skip-english-narration` the one-line English remarks an assistant makes between tool calls are
left out of ASSISTANT turns, which helps when the chat itself is in another language; without the
option nothing is left out.

Usage: python3 -I prose_digest.py <turns-dir> [--skip-english-narration] <n> [<n> ...]
  every turn of a chat of 80 turns: ... <turns-dir> $(seq 0 79)
"""
import re
import sys
from pathlib import Path

TOOL = re.compile(r'<tool name=".*?\n</tool>\n?', re.S)
NON_LATIN = re.compile("[^\x00-ɏ]")


def main(argv: list[str]) -> int:
    skip = "--skip-english-narration" in argv
    args = [a for a in argv[1:] if a != "--skip-english-narration"]
    if len(args) < 2 or not all(a.isdigit() for a in args[1:]):
        print(__doc__)
        return 2
    folder = Path(args[0])
    if not folder.is_dir():
        print(f"no folder {folder}: build it with history_store.py")
        return 2
    for n in (int(a) for a in args[1:]):
        found = next(iter(sorted(folder.glob(f"{n:03d}-*.txt"))), None)
        if not found:
            print(f"===== TURN {n}: missing")
            continue
        who = found.stem.split("-")[-1]
        raw = found.read_text(encoding="utf-8")
        calls = len(TOOL.findall(raw))
        lines, dropped = [], 0
        for line in TOOL.sub("", raw).splitlines():
            text = line.strip()
            if not text:
                continue
            narration = who == "A" and not NON_LATIN.search(text) and len(text) < 400 and not text.startswith(("-", "|", "#", "*", "[", "`", ">"))
            if narration and skip:
                dropped += 1
                continue
            lines.append(line.rstrip())
        note = f"; {dropped} English one-liners left out" if dropped else ""
        print(f"===== TURN {n} ({'user' if who == 'H' else 'assistant'}; {calls} tool calls not shown{note}) =====")
        print("\n".join(lines) if lines else "(no text: the turn is an attachment or tool calls only)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
