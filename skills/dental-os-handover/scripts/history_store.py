#!/usr/bin/env python3
"""Build one store of a chat's turns from what the session saved of its history.

Reads the session's own files and writes only into <out-dir>: one file per turn,
`<NNN>-<H|A>.txt`. A file already there is replaced only by a longer text of the same turn, so a
store built before the context was compacted keeps what the later run can no longer see.

The history tool returns a big turn alone, and the session saves such an answer as a file
(`<session>/tool-results/*.txt`); a page of small turns comes back inline and
stays only in the session's transcript (`<session>.jsonl`). Both are read. Only a text that
BEGINS with the page's own header is taken: a page shown again inside another output (with line
numbers, cut, quoted) is not a page. Each page names its chat; when the saved pages come from
more than one chat, name the one you want with --chat, otherwise nothing is written.

A session can also keep its big tool results outside its projects folder, in one flat folder per
session (seen on 10.12.2026: `/tmp/claude-tool-results/<id>/`), a big answer as `*.txt` and one a
little over the limit of an inline answer as `*.json` (a list of text blocks). Such folders are read
too: every `<temp>/claude-tool-results/*/` there is, and any folder named with --results. A session
of that kind may keep no transcript at all - then a turn that came back inline is in no file: read
it in the conversation, write a user's short turn into <out-dir> by hand (`<NNN>-H.txt`), and name
the assistant turns that are missing from the store.

A turn holds the text and the INPUT of every tool call (commands, written files, prompts given
to agents). It holds no tool RESULT and no attachment.

Usage: python3 -I history_store.py <out-dir> [--chat <id or part of it>] [--projects <dir>] [--results <dir> ...]
  --projects defaults to ~/.claude/projects (every session found there is read).
  --results  a folder that holds saved tool results directly (`*.txt`, `*.json`); may be given more than once.
Exit 0 written, 1 no saved history or several chats and none chosen, 2 wrong arguments.
"""
import glob
import html
import json
import os
import re
import sys
from pathlib import Path

PAGE = re.compile(r'<chat url="[^"]*/chat/([0-9a-f-]+)"([^>]*)>')
TOTAL = re.compile(r'total_turns="(\d+)"')
TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): ?')


def take(raw: str, source: str, chats: dict) -> None:
    """Add the complete turns of every page found in `raw` to chats[chat id]."""
    pages = list(PAGE.finditer(raw))
    for k, page in enumerate(pages):
        chunk = raw[page.end():pages[k + 1].start() if k + 1 < len(pages) else len(raw)]
        chat = chats.setdefault(page.group(1), {"turns": {}, "total": 0})
        total = TOTAL.search(page.group(2))
        chat["total"] = max(chat["total"], int(total.group(1)) if total else 0)
        for piece in re.split(r'(?=<turn n="\d+">)', chunk):
            m = TURN.match(piece)
            if not m or "</turn>" not in piece:  # a quoted or cut piece of a page is not a turn
                continue
            body = piece[m.end():].split("</turn>")[0]
            n = int(m.group(1))
            if n not in chat["turns"] or len(body) > len(chat["turns"][n][1]):
                chat["turns"][n] = (m.group(2), body, source)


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
    args, chat_wanted, projects = [], None, Path(os.path.expanduser("~/.claude/projects"))
    results = [Path(d) for d in sorted(glob.glob(os.path.join(os.environ.get("TMPDIR", "/tmp"), "claude-tool-results", "*")))]
    rest = argv[1:]
    while rest:
        a = rest.pop(0)
        if a in ("--chat", "--projects") and rest:
            value = rest.pop(0)
            chat_wanted, projects = (value, projects) if a == "--chat" else (chat_wanted, Path(value))
        elif a == "--results" and rest:
            results.append(Path(rest.pop(0)))
        else:
            args.append(a)
    if len(args) != 1 or args[0].startswith("--"):
        print(__doc__)
        return 2
    out = Path(args[0])
    chats: dict = {}
    saved = sorted(glob.glob(str(projects / "*" / "*" / "tool-results" / "*.txt")))
    saved += sorted(str(p) for d in results if d.is_dir() for p in d.glob("*.txt"))
    for name in saved:
        text = Path(name).read_text(encoding="utf-8", errors="replace")
        if text.lstrip().startswith("<chat url="):
            take(text, "file", chats)
    for name in sorted(str(p) for d in results if d.is_dir() for p in d.glob("*.json")):
        try:
            blocks = json.loads(Path(name).read_text(encoding="utf-8", errors="replace"))
        except ValueError:
            continue
        for text in strings(blocks):          # an answer saved as a list of text blocks
            if text.lstrip().startswith("<chat url=") and '<turn n="' in text:
                take(text, "file", chats)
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
                    if text.lstrip().startswith("<chat url=") and '<turn n="' in text:
                        take(text, "transcript", chats)
    chats = {cid: c for cid, c in chats.items() if c["turns"]}
    if not chats:
        print(f"no saved history under {projects}: read the chat with the history tool first")
        return 1
    chosen = [cid for cid in chats if chat_wanted is None or chat_wanted in cid]
    if len(chosen) != 1:
        print("the saved pages belong to these chats; name one with --chat <id>:" if chat_wanted is None else f"--chat {chat_wanted} matches {len(chosen)} chats:")
        for cid, c in chats.items():
            print(f"  {cid}  {len(c['turns'])} turns saved, the chat has {c['total'] or '?'}")
        return 1
    chat = chats[chosen[0]]
    turns = chat["turns"]
    out.mkdir(parents=True, exist_ok=True)
    written = kept = 0
    for n, (who, body, _) in sorted(turns.items()):
        target = out / f"{n:03d}-{who[0]}.txt"
        text = html.unescape(body)
        if target.is_file() and len(target.read_text(encoding="utf-8")) >= len(text):
            kept += 1
            continue
        target.write_text(text, encoding="utf-8")
        written += 1
    have = sorted(int(p.name.split("-")[0]) for p in out.glob("*-[HA].txt") if p.name.split("-")[0].isdigit())
    last = max(have + [chat["total"] - 1])
    print(f"chat {chosen[0]}: the chat has {chat['total'] or '?'} turns (numbers from 0)")
    print(f"written: {written}; left as they were (already as long): {kept}; in {out}: {len(have)} turns")
    print("missing:", [n for n in range(0, last + 1) if n not in have] or "none")
    for n, (who, body, source) in sorted(turns.items()):
        calls = len(re.findall(r"&lt;tool name=", body))
        print(f"{n:>3} {who[0]} {len(body):>7} chars {calls:>4} tool calls  [{source}]")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
