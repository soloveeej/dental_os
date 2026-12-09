#!/usr/bin/env python3
"""List what the tools were asked in the saved turns of a chat. Reads the store of history_store.py.

Usage:
  python3 -I tool_calls.py <turns-dir> count                    how many calls of each tool
  python3 -I tool_calls.py <turns-dir> agents                   one line per prompt given to an agent
  python3 -I tool_calls.py <turns-dir> dump-agents <out-dir>    each agent prompt as a file
  python3 -I tool_calls.py <turns-dir> files <text> <out-dir>   files written with the Write tool whose path
                                                                holds <text>, each version saved to <out-dir>
  python3 -I tool_calls.py <turns-dir> grep <text>              shell command lines that hold <text>, each once

Limits. `files` gives a file as the Write tool was asked to write it: later changes made with the
Edit tool or in the shell are not applied (the line says how many Edit calls followed). The history
marks the end of a call with the words `</parameter>` and `</tool>`; a written file that holds the
same words can be cut there, and the script then prints a warning for that call.
"""
import collections
import re
import sys
from pathlib import Path

CALL = re.compile(r'<tool name="([^"]+)">\n(.*?)\n?</tool>(?=\n|\Z)', re.S)
PARAM = re.compile(r'<parameter name="([^"]+)">(.*?)</parameter>(?=\n<parameter name="|\Z)', re.S)


def calls(folder: Path):
    for path in sorted(folder.glob("*-A.txt")):
        turn = int(path.name.split("-")[0])
        for name, body in CALL.findall(path.read_text(encoding="utf-8")):
            found = PARAM.findall(body)
            left = len(body) - sum(len(k) + len(v) + len('<parameter name="">') + len("</parameter>") for k, v in found) - max(len(found) - 1, 0)
            if left > 0:
                print(f"WARNING turn {turn}: a call of {name} has {left} characters outside its parameters - its text may be cut", file=sys.stderr)
            yield turn, name, dict(found)


def main(argv: list[str]) -> int:
    need = {"count": 3, "agents": 3, "dump-agents": 4, "files": 5, "grep": 4}
    if len(argv) < 3 or argv[2] not in need or len(argv) != need[argv[2]]:
        print(__doc__)
        return 2
    folder, mode = Path(argv[1]), argv[2]
    if not folder.is_dir():
        print(f"no folder {folder}: build it with history_store.py")
        return 2
    if mode == "count":
        counter = collections.Counter(name for _, name, _ in calls(folder))
        for name, n in counter.most_common():
            print(f"{n:>6}  {name}")
        if not counter:
            print(f"no tool call found in the assistant's turns of {folder}")
            return 1
    elif mode in ("agents", "dump-agents"):
        out = Path(argv[3]) if mode == "dump-agents" else None
        if out:
            out.mkdir(parents=True, exist_ok=True)
        seen = collections.Counter()
        for turn, name, p in calls(folder):
            if name not in ("Agent", "Task"):
                continue
            seen[turn] += 1
            print(f"turn {turn:>3} | {p.get('subagent_type', '-'):<16} | model {p.get('model', '-'):<7} | {len(p.get('prompt', '')):>6} chars | {p.get('description', '')}")
            if out:
                slug = re.sub(r"[^a-z0-9]+", "-", p.get("description", "agent").lower()).strip("-")[:60]
                head = f"description: {p.get('description', '')}\nsubagent_type: {p.get('subagent_type', '-')}\nmodel: {p.get('model', '-')}\n\n"
                (out / f"turn{turn:03d}-{seen[turn]}-{slug}.txt").write_text(head + p.get("prompt", "") + "\n", encoding="utf-8")
    elif mode == "files":
        out = Path(argv[4])
        every = list(calls(folder))
        version = collections.Counter()
        for k, (turn, name, p) in enumerate(every):
            path = p.get("file_path", "")
            if name != "Write" or argv[3] not in path:
                continue
            version[path] += 1
            edits = sum(1 for _, later, q in every[k + 1:] if later == "Edit" and q.get("file_path") == path)
            out.mkdir(parents=True, exist_ok=True)
            target = out / f"turn{turn:03d}-v{version[path]}-{Path(path).name}"
            target.write_text(p.get("content", ""), encoding="utf-8")
            print(f"turn {turn:>3} | {len(p.get('content', '')):>7} chars | {edits} Edit calls after | {path} -> {target}")
        if not version:
            print(f"no Write call with `{argv[3]}` in its path")
    elif mode == "grep":
        seen = {}
        for turn, name, p in calls(folder):
            if name != "Bash":
                continue
            for line in p.get("command", "").splitlines():
                line = re.sub(r"\s+", " ", line.strip())
                if argv[3] in line:
                    seen.setdefault(line[:220], turn)
        for line, turn in seen.items():
            print(f"[turn {turn}] {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
