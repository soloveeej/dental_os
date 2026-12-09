#!/usr/bin/env python3
"""Build one store of a chat's turns from what the session saved of its history. Reads only.

The history tool returns a big turn alone, and the session saves such an answer as a file
(`<session>/tool-results/*read_conversation*.txt`); a page of small turns comes back inline and
stays only in the session's transcript (`<session>.jsonl`). This script reads both and writes
`<out>/<NNN>-<H|A>.txt`, one file per turn, then prints which turns are still missing.

A turn holds the text and the INPUT of every tool call (commands, written files, prompts given
to agents). It holds no tool RESULT and no attachment.

Usage: python3 -I history_store.py <out-dir> [<projects-dir>]
  <projects-dir> defaults to ~/.claude/projects (every session found there is read).
"""
import glob
import html
import json
import os
import re
import sys
from pathlib import Path

TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): ?')


def take(raw: str, source: str, turns: dict) -> None:
    for piece in re.split(r'(?=<turn n="\d+">)', raw):
        m = TURN.match(piece)
        if not m:
            continue
        body = piece[m.end():].split("</turn>")[0]
        n = int(m.group(1))
        if n not in turns or len(body) > len(turns[n][1]):
            turns[n] = (m.group(2), body, source)


def strings(node):
    if isinstance(node, dict):
        for value in node.values():
            yield from strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from strings(value)
    elif isinstance(node, str):
        yield node


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    out = Path(argv[1])
    projects = Path(argv[2]) if len(argv) == 3 else Path(os.path.expanduser("~/.claude/projects"))
    turns: dict = {}
    for name in sorted(glob.glob(str(projects / "*" / "*" / "tool-results" / "*read_conversation*.txt"))):
        take(Path(name).read_text(encoding="utf-8"), "file", turns)
    for name in sorted(glob.glob(str(projects / "*" / "*.jsonl"))):
        with open(name, encoding="utf-8") as fh:
            for line in fh:
                if "turn n=" not in line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                for text in strings(record):
                    if "<chat url=" in text and '<turn n="' in text:
                        take(text, "transcript", turns)
    if not turns:
        print(f"no saved history under {projects}: read the chat with the history tool first")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    for n, (who, body, _) in sorted(turns.items()):
        (out / f"{n:03d}-{who[0]}.txt").write_text(html.unescape(body), encoding="utf-8")
    print(f"turns kept: {len(turns)} (numbers {min(turns)} to {max(turns)}) in {out}")
    print("missing:", [n for n in range(0, max(turns) + 1) if n not in turns] or "none up to the last one kept")
    for n, (who, body, source) in sorted(turns.items()):
        calls = len(re.findall(r"&lt;tool name=", body))
        print(f"{n:>3} {who[0]} {len(body):>7} chars {calls:>4} tool calls  [{source}]")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
