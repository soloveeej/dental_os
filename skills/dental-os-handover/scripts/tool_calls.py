#!/usr/bin/env python3
"""List what the tools were asked in the saved turns of a chat. Reads the store of history_store.py.

Usage:
  python3 -I tool_calls.py <turns-dir> count                  how many calls of each tool
  python3 -I tool_calls.py <turns-dir> agents                 one line per prompt given to an agent
  python3 -I tool_calls.py <turns-dir> dump-agents <out-dir>  each agent prompt as a file
  python3 -I tool_calls.py <turns-dir> files <text>           files written whose path holds <text>, saved to ./written/
  python3 -I tool_calls.py <turns-dir> grep <text>            shell command lines that hold <text>, each once
"""
import collections
import re
import sys
from pathlib import Path

CALL = re.compile(r'<tool name="([^"]+)">\n(.*?)\n</tool>', re.S)
PARAM = re.compile(r'<parameter name="([^"]+)">(.*?)</parameter>', re.S)


def calls(folder: Path):
    for path in sorted(folder.glob("*-A.txt")):
        turn = int(path.name[:3])
        for name, body in CALL.findall(path.read_text(encoding="utf-8")):
            yield turn, name, dict(PARAM.findall(body))


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    folder, mode = Path(argv[1]), argv[2]
    if mode == "count":
        counter = collections.Counter(name for _, name, _ in calls(folder))
        for name, n in counter.most_common():
            print(f"{n:>6}  {name}")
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
        out = Path("written")
        for turn, name, p in calls(folder):
            if name == "Write" and argv[3] in p.get("file_path", ""):
                out.mkdir(exist_ok=True)
                target = out / f"turn{turn:03d}-{Path(p['file_path']).name}"
                target.write_text(p.get("content", ""), encoding="utf-8")
                print(f"turn {turn:>3} | {len(p.get('content', '')):>7} chars | {p['file_path']} -> {target}")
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
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
