#!/usr/bin/env python3
"""Save what this session's agents were asked and what they answered, while the session still has it.

The history of a chat keeps the prompt given to an agent and never its report. While the session
lives, each agent it launched has a transcript (`<session>/subagents/agent-<id>.jsonl`, with
`agent-<id>.meta.json` beside it). The report is what the agent handed back last. This script
writes, for every agent found, `<out>/<NN>-<slug>.prompt.txt` and `<out>/<NN>-<slug>.report.md`,
oldest first, and prints one line per agent.

Usage: python3 -I agent_reports.py <out-dir> [--projects <dir>]
  --projects defaults to ~/.claude/projects (every session found there is read).
Reads the session's files and writes only into <out-dir>. A file that is already there with other
content is not replaced: the new text goes beside it as `<name>.new`.
Exit 0 written or already there, 1 no transcript of an agent found, 2 wrong arguments.
The texts are the agents' own: read them before they go anywhere a privacy rule applies.
"""
import glob
import json
import os
import re
import sys
from pathlib import Path


def parts(record: dict) -> list:
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [p for p in content or [] if isinstance(p, dict)]


def read_agent(path: Path) -> dict:
    records = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                records.append(json.loads(line))
            except ValueError:
                continue
    meta_file = Path(str(path)[: -len(".jsonl")] + ".meta.json")
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
    prompt = next(("".join(p.get("text", "") for p in parts(r) if p.get("type") == "text") for r in records
                   if r.get("type") == "user" and any(p.get("type") == "text" and p.get("text", "").strip() for p in parts(r))), "")
    handed, last_text, calls = "", "", 0
    for r in records:
        if r.get("type") != "assistant":
            continue
        for p in parts(r):
            if p.get("type") == "tool_use":
                calls += 1
                message = (p.get("input") or {}).get("message")
                if "handback" in str(p.get("name", "")).lower() and isinstance(message, str):
                    handed = message
            elif p.get("type") == "text" and p.get("text", "").strip():
                last_text = p["text"]
    stamps = [r["timestamp"] for r in records if r.get("timestamp")]
    return {"meta": meta, "prompt": prompt, "report": handed or last_text, "calls": calls,  # a hand-back wins over plain text
            "first": stamps[0] if stamps else "", "last": stamps[-1] if stamps else ""}


def put(target: Path, text: str) -> str:
    if target.is_file():
        if target.read_text(encoding="utf-8") == text:
            return "already there"
        target = target.with_name(target.name + ".new")
    target.write_text(text, encoding="utf-8")
    return f"written {target.name}"


def main(argv: list[str]) -> int:
    args, projects = [], Path(os.path.expanduser("~/.claude/projects"))
    rest = argv[1:]
    while rest:
        a = rest.pop(0)
        if a == "--projects" and rest:
            projects = Path(rest.pop(0))
        else:
            args.append(a)
    if len(args) != 1 or args[0].startswith("--"):
        print(__doc__)
        return 2
    out = Path(args[0])
    agents = [read_agent(Path(name)) for name in glob.glob(str(projects / "*" / "*" / "subagents" / "agent-*.jsonl"))]
    agents = sorted((a for a in agents if a["prompt"] or a["report"]), key=lambda a: a["first"])
    if not agents:
        print(f"no transcript of an agent under {projects}")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    for n, a in enumerate(agents, 1):
        description = a["meta"].get("description", "agent")
        slug = re.sub(r"[^a-z0-9]+", "-", description.lower()).strip("-")[:50] or "agent"
        head = (f"description: {description}\nagent type: {a['meta'].get('agentType', '-')}\nmodel: {a['meta'].get('pickedEffortModel', '-')}\n"
                f"started: {a['first']}\nended: {a['last']}\ntool calls: {a['calls']}\nfinished: {a['meta'].get('finished', '-')}\n\n")
        did = [put(out / f"{n:02d}-{slug}.prompt.txt", head + a["prompt"] + "\n")]
        if a["report"].strip():
            did.append(put(out / f"{n:02d}-{slug}.report.md", a["report"].rstrip("\n") + "\n"))
        else:
            did.append("NO REPORT in the transcript")
        print(f"{n:02d} | {a['first'][:19]} to {a['last'][11:19]} | {a['calls']:>3} tool calls | prompt {len(a['prompt']):>6} chars | report {len(a['report']):>6} chars | {description} | {'; '.join(did)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
