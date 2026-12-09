#!/usr/bin/env python3
"""Lay out everything the saved turns of a chat hold, as separate files. Reads the store of history_store.py
(`<turns-dir>/<NNN>-<H|A>.txt`); raw pages of the history tool are read too.

Usage: python3 -I extract_all.py <turns-dir> <out-dir>
Writes: human/ - the user's messages; said/ - what the user saw from the assistant (the text between tool calls and
the SendUserMessage texts); prose/ - the same text without those messages; agents/ - every prompt given to an agent
and every SendMessage; files/ - every file written with Write or with a heredoc in a shell command (the scripts of
the session's working folder); bash/ - every shell command with its description; commits.tsv, sent_files.tsv,
writes.tsv, web.tsv, INDEX.tsv. A turn holds the INPUT of every tool call and no tool RESULT.
"""
import collections
import html
import pathlib
import re
import sys

if len(sys.argv) != 3 or not pathlib.Path(sys.argv[1]).is_dir():
    sys.exit(__doc__)
pages, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
for d in ("human", "prose", "agents", "files", "bash"):
    (out / d).mkdir(parents=True, exist_ok=True)

TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): (.*?)</turn>', re.S)
TOOL = re.compile(r'<tool name="([^"]+)">\n?(.*?)</tool>', re.S)
PARAM = re.compile(r'<parameter name="([^"]+)">(.*?)</parameter>', re.S)
HEREDOC = re.compile(r"(?:cat|tee)\s*(>>?)?\s*(\S+)\s*<<-?\s*['\"]?(\w+)['\"]?\n(.*?)\n\3\b", re.S)

turns = {}
for f in sorted(pages.glob("*.txt")):
    one = re.fullmatch(r"(\d+)-([HA])\.txt", f.name)          # the store of history_store.py: one turn per file
    if one:
        turns[int(one.group(1))] = ("Human" if one.group(2) == "H" else "Assistant", f.read_text(encoding="utf-8"))
        continue
    for m in TURN.finditer(f.read_text(encoding="utf-8")):      # a raw page of the history tool
        n, who, body = int(m.group(1)), m.group(2), html.unescape(m.group(3))
        if n not in turns or len(body) > len(turns[n][1]):
            turns[n] = (who, body)
if not turns:
    sys.exit(f"no turns under {pages}: run history_store.py first")


def safe(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[-80:] or "unnamed"


index, commits, sent, writes, web = [], [], [], [], []
for n in sorted(turns):
    who, body = turns[n]
    if who == "Human":
        (out / "human" / f"turn_{n:03d}.md").write_text(body, encoding="utf-8")
        index.append((n, who, len(body), "", "", body[:160].replace("\n", " ")))
        continue
    prose = [s.strip() for s in TOOL.sub("\x00", body).split("\x00") if s.strip()]
    (out / "prose" / f"turn_{n:03d}.md").write_text("\n\n-----\n\n".join(prose), encoding="utf-8")
    # what the person saw, in order: the prose between tool calls and the SendUserMessage / AskUserQuestion texts
    said, pos = [], 0
    for tm in TOOL.finditer(body):
        if body[pos:tm.start()].strip():
            said.append(body[pos:tm.start()].strip())
        if tm.group(1) in ("SendUserMessage", "AskUserQuestion"):
            ps_ = dict(PARAM.findall(tm.group(2)))
            said.append(f"[{tm.group(1)}]\n" + (ps_.get("message") or ps_.get("questions") or "").strip())
        pos = tm.end()
    if body[pos:].strip():
        said.append(body[pos:].strip())
    (out / "said").mkdir(exist_ok=True)
    (out / "said" / f"turn_{n:03d}.md").write_text("\n\n-----\n\n".join(said), encoding="utf-8")
    counts, agents, bash = collections.Counter(), [], []
    for k, tm in enumerate(TOOL.finditer(body), 1):
        name, ps = tm.group(1), dict(PARAM.findall(tm.group(2)))
        counts[name] += 1
        if name == "Agent":
            agents.append(ps.get("description", ""))
            head = "\n".join(f"{key}: {ps[key]}" for key in ps if key != "prompt")
            (out / "agents" / f"turn_{n:03d}_{k:03d}.md").write_text(
                head + "\n\n---- prompt ----\n" + ps.get("prompt", ""), encoding="utf-8")
        elif name == "SendMessage":
            (out / "agents" / f"turn_{n:03d}_{k:03d}_sendmessage.md").write_text(
                f"to: {ps.get('to')}\n\n---- message ----\n" + ps.get("message", ""), encoding="utf-8")
        elif name == "Write":
            p = ps.get("file_path", "unnamed")
            (out / "files" / f"turn_{n:03d}_{k:03d}__{safe(pathlib.PurePosixPath(p).name)}").write_text(
                ps.get("content", ""), encoding="utf-8")
            writes.append((n, k, "Write", p))
        elif name == "Bash":
            cmd = ps.get("command", "")
            bash.append(f"# [{k}] {ps.get('description', '')}\n{cmd}\n")
            for hm in HEREDOC.finditer(cmd):
                mode, p, text = hm.group(1) or "", hm.group(2), hm.group(4)
                if p in ("-", "/dev/null") or p.startswith("<"):
                    continue
                tag = "append" if mode == ">>" else "heredoc"
                (out / "files" / f"turn_{n:03d}_{k:03d}__{safe(pathlib.PurePosixPath(p).name)}").write_text(
                    text + "\n", encoding="utf-8")
                writes.append((n, k, tag, p))
            for line in cmd.splitlines():
                if "git commit" in line or "git push" in line:
                    commits.append((n, k, line.strip()[:300]))
        elif name == "SendUserFile":
            sent.append((n, k, ps.get("files", ""), ps.get("caption", "")))
        elif name == "Projects" and "write" in ps.get("method", ""):
            writes.append((n, k, "project_write", ps.get("path", "")))
        elif name in ("WebFetch", "WebSearch"):
            web.append((n, k, name, ps.get("url") or ps.get("query") or ""))
    if bash:
        (out / "bash" / f"turn_{n:03d}.sh").write_text("\n".join(bash), encoding="utf-8")
    index.append((n, who, len(body), dict(counts.most_common(6)), agents,
                  (prose[-1] if prose else "")[:160].replace("\n", " ")))


def tsv(name, rows):
    (out / name).write_text("\n".join("\t".join(str(c).replace("\t", " ").replace("\n", " ") for c in r)
                                      for r in rows) + "\n", encoding="utf-8")


tsv("INDEX.tsv", index)
tsv("commits.tsv", commits)
tsv("sent_files.tsv", sent)
tsv("writes.tsv", writes)
tsv("web.tsv", web)
missing = [n for n in range(max(turns) + 1) if n not in turns]
print(f"turns on disk: {len(turns)} of {max(turns) + 1}; missing: {missing}")
print({d: len(list((out / d).iterdir())) for d in ("human", "prose", "agents", "files", "bash")},
      "commit lines", len(commits), "sent", len(sent), "writes", len(writes), "web", len(web))
