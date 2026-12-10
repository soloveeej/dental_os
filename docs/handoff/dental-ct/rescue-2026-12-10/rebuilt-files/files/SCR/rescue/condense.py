"""Condense the raw pages of the chat history (history/raw/turns-*.txt) into files that can be read and searched.

Writes into history/:
  condensed.md      every turn: the user's text word for word; the assistant's own text word for word; each tool call
                    as one line (tool name and its key parameter)
  user-turns.md     the user's turns only, word for word
  tools.tsv         turn, index, tool, key parameter (one line per tool call)
  commits.tsv       turn, first line of every commit message found in a Bash command
  writes/           the full content of every Write call:  t<turn>-<index>__<basename>
  agents/           the full prompt of every Agent call:    t<turn>-<index>__<description>.md
  questions.md      every AskUserQuestion call (questions and options)
Idempotent: every output is rebuilt from the raw pages.  Prints the turns covered, parse problems and counts.
usage: python3 -I condense.py"""
import html
import json
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "history" / "raw"
OUT = HERE / "history"

TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): ?(.*?)</turn>', re.S)
TOOL_OPEN = re.compile(r'&lt;tool name="([^"]+)"&gt;\n?')
PARAM_OPEN = re.compile(r'&lt;parameter name="([^"]+)"&gt;')
PARAM_END = re.compile(r'&lt;/parameter&gt;\n?(?=&lt;parameter name="|&lt;/tool&gt;)')
TOOL_CLOSE = "&lt;/tool&gt;"


def parse_turn(body: str):
    """The parts of an assistant turn, in order: ("text", str) or ("tool", name, {param: value})."""
    parts, pos, problems = [], 0, []
    while True:
        m = TOOL_OPEN.search(body, pos)
        if not m:
            tail = body[pos:]
            if tail.strip():
                parts.append(("text", tail.strip()))
            break
        text = body[pos:m.start()]
        if text.strip():
            parts.append(("text", text.strip()))
        name, p, params = m.group(1), m.end(), {}
        while True:
            while body.startswith("\n", p):                       # a call without parameters has an empty line
                p += 1
            if body.startswith(TOOL_CLOSE, p):
                p += len(TOOL_CLOSE)
                break
            pm = PARAM_OPEN.match(body, p)
            if not pm:
                close = body.find(TOOL_CLOSE, p)
                problems.append(f"tool {name}: unexpected text before its end")
                p = len(body) if close < 0 else close + len(TOOL_CLOSE)
                break
            em = PARAM_END.search(body, pm.end())
            if not em:
                problems.append(f"tool {name}: parameter {pm.group(1)} has no end")
                params[pm.group(1)] = html.unescape(body[pm.end():])
                p = len(body)
                break
            params[pm.group(1)] = html.unescape(body[pm.end():em.start()])
            p = em.end()
        parts.append(("tool", name, params))
        pos = p
        if body.startswith("\n", pos):
            pos += 1
    return parts, problems


def one_line(s: str, n: int) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[:n - 1] + "…"


def key_of(name: str, p: dict) -> str:
    if name == "Bash":
        return f"{one_line(p.get('description', ''), 110)} :: {one_line(p.get('command', ''), 170)}"
    if name in ("Write", "Read", "Edit", "NotebookEdit"):
        extra = f" ({len(p.get('content', ''))} chars)" if name == "Write" else ""
        if name == "Read" and (p.get("offset") or p.get("limit")):
            extra = f" [{p.get('offset', '')}+{p.get('limit', '')}]"
        return p.get("file_path", "?") + extra
    if name == "Agent":
        return f"{p.get('subagent_type', '')} | {one_line(p.get('description', ''), 80)} | prompt {len(p.get('prompt', ''))} chars"
    if name == "Projects":
        return f"{p.get('method', '')} {p.get('path', '') or one_line(p.get('query', ''), 80)}"
    if name == "SendUserFile":
        return f"{one_line(p.get('files', ''), 200)} | {one_line(p.get('caption', ''), 120)}"
    if name in ("TaskCreate", "TaskUpdate"):
        return one_line(p.get("subject", "") or f"#{p.get('taskId', '')} -> {p.get('status', '')}", 120)
    if name == "AskUserQuestion":
        return one_line(p.get("questions", ""), 160)
    if name == "Skill":
        return f"{p.get('skill', '')} {one_line(p.get('args', ''), 60)}"
    if name in ("Grep", "Glob"):
        return f"{one_line(p.get('pattern', ''), 80)} in {p.get('path', '')}"
    if name == "SendUserMessage":
        return one_line(p.get("message", ""), 200)
    if name == "Monitor":
        return one_line(p.get("description", ""), 120)
    return one_line(json.dumps(p, ensure_ascii=False), 200)


def safe(s: str, n: int = 60) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-")[:n] or "x"


def main() -> None:
    turns = {}
    for f in sorted(RAW.glob("turns-*.txt")):
        text = f.read_text(encoding="utf-8")
        for m in TURN.finditer(text):
            n = int(m.group(1))
            if n not in turns or len(m.group(3)) > len(turns[n][1]):
                turns[n] = (m.group(2), m.group(3))
    for d in ("writes", "agents"):
        shutil.rmtree(OUT / d, ignore_errors=True)
        (OUT / d).mkdir(parents=True)
    cond, users, tools, commits, questions, problems = [], [], [], [], [], []
    n_tools = 0
    for n in sorted(turns):
        role, body = turns[n]
        if role == "Human":
            cond.append(f"\n## turn {n} - USER\n\n{body.strip() or '(empty text: an attachment or an answer through a card)'}\n")
            users.append(f"\n## turn {n}\n\n{body.strip() or '(empty text: an attachment or an answer through a card)'}\n")
            continue
        parts, probs = parse_turn(body)
        problems += [f"turn {n}: {p}" for p in probs]
        cond.append(f"\n## turn {n} - assistant\n")
        i = 0
        for part in parts:
            if part[0] == "text":
                cond.append("\n" + part[1] + "\n")
                continue
            i += 1
            n_tools += 1
            _, name, p = part
            key = key_of(name, p)
            cond.append(f"- [{i}] {name}: {key}")
            tools.append(f"{n}\t{i}\t{name}\t{key}")
            if name == "Write" and p.get("content") is not None:
                (OUT / "writes" / f"t{n:03d}-{i:03d}__{safe(Path(p.get('file_path', 'x')).name)}").write_text(
                    p["content"], encoding="utf-8")
            if name == "Agent":
                (OUT / "agents" / f"t{n:03d}-{i:03d}__{safe(p.get('description', 'agent'))}.md").write_text(
                    f"subagent_type: {p.get('subagent_type', '')}\ndescription: {p.get('description', '')}\n"
                    f"run_in_background: {p.get('run_in_background', '')}\n\n{p.get('prompt', '')}\n", encoding="utf-8")
            if name == "AskUserQuestion":
                questions.append(f"\n## turn {n}, call {i}\n\n{p.get('questions', '')}\n")
            if name == "Bash" and "git commit" in p.get("command", ""):
                for cm in re.finditer(r"git commit[^\n]*<<'?(\w+)'?[^\n]*\n(.*?)\n\1", p["command"], re.S):
                    commits.append(f"{n}\t{one_line(cm.group(2).splitlines()[0] if cm.group(2) else '', 200)}")
                for cm in re.finditer(r'git commit[^\n]*? -m "([^"]+)"', p["command"]):
                    commits.append(f"{n}\t{one_line(cm.group(1), 200)}")
    (OUT / "condensed.md").write_text("# Chat history, condensed (rebuilt by condense.py)\n" + "\n".join(cond) + "\n",
                                      encoding="utf-8")
    (OUT / "user-turns.md").write_text("# The user's turns, word for word\n" + "\n".join(users) + "\n", encoding="utf-8")
    (OUT / "tools.tsv").write_text("turn\tindex\ttool\tkey\n" + "\n".join(tools) + "\n", encoding="utf-8")
    (OUT / "commits.tsv").write_text("turn\tsubject\n" + "\n".join(commits) + "\n", encoding="utf-8")
    (OUT / "questions.md").write_text("# AskUserQuestion calls\n" + "\n".join(questions) + "\n", encoding="utf-8")
    have = sorted(turns)
    gaps, prev = [], -1
    for n in have:
        if n != prev + 1:
            gaps.append(f"{prev + 1}-{n - 1}")
        prev = n
    print(f"turns: {len(have)} ({have[0]}..{have[-1]}); gaps: {gaps or 'none'}; user turns: {len(users)}; "
          f"tool calls: {n_tools}; writes: {len(list((OUT / 'writes').iterdir()))}; "
          f"agents: {len(list((OUT / 'agents').iterdir()))}; commits: {len(commits)}; questions: {len(questions)}")
    print(f"condensed.md: {(OUT / 'condensed.md').stat().st_size} bytes")
    for p in problems[:20]:
        print("PROBLEM", p)
    if len(problems) > 20:
        print(f"... {len(problems) - 20} more problems")


if __name__ == "__main__":
    main()
