#!/usr/bin/env python3
"""Rebuild the files a chat wrote into its session's working folders. Reads the store of history_store.py.

The history keeps the INPUT of every tool call, so a file that lived only in a folder of an earlier
container can be rebuilt: this script replays, in order, every Write call, every Edit call and every
`cat > file <<EOF` of a shell command. `tool_calls.py files` and `extract_all.py` give each version of a
file as it was written; this one applies the later edits and appends too and lays the files out by path.

Limits. A file changed by a script, `sed -i`, `cp` or `mv` is rebuilt WITHOUT that change: the index
names the turns of such commands, so the text may be older than the file's last version. A file whose
first version was never written in the history (a file of the repository, a generated file, a file an
agent wrote) is not rebuilt. The history marks the end of a call with the words `</parameter>` and
`</tool>`; a written file that holds the same words can be cut there.

Writes only into <out-dir>, which must not exist yet or be empty:
  <out-dir>/files/<path>    the rebuilt files (the session's working-folder prefix shortened to SCR/)
  <out-dir>/index.tsv       path, writes, edits applied, edits failed, heredocs, turns of the shell
                            commands that name the file and were not replayed, first and last turn,
                            sha256, bytes
  <out-dir>/bash/t<turn>.sh every shell command of the turn, whole

Usage: python3 -I replay_files.py <turns-dir> <out-dir> [--repo <clone>]
  --repo: files under this path are the repository's own and are not rebuilt (default /home/claude/dental_os;
          a file of another worktree of the repository is rebuilt like a file of the session).
Exit 0 rebuilt, 1 nothing to rebuild or <out-dir> is not empty, 2 wrong arguments.
The rebuilt texts are the chat's own: read them before they go anywhere a privacy rule applies.
"""
import hashlib
import re
import sys
from pathlib import Path

TOOL_OPEN = re.compile(r'<tool name="([^"]+)">\n?')
PARAM_OPEN = re.compile(r'<parameter name="([^"]+)">')
PARAM_END = re.compile(r'</parameter>\n?(?=<parameter name="|</tool>)')
TOOL_CLOSE = "</tool>"
SCR = re.compile(r"^/tmp/claude-\d+/[^/]+/[0-9a-f-]{36}/scratchpad/")
HEREDOC = re.compile(r"cat\s*(>>?)\s*(\S+)\s*<<-?\s*'?\"?(\w+)'?\"?[^\n]*\n(.*?)\n\3\b", re.S)
CD = re.compile(r"^\s*cd\s+(\S+)\s*(?:&&|;|\n)")
MUTATORS = ("sed -i", "write_text", ".write(", "cp ", "mv ", "> ", "tee ", "open(")


def parse_turn(body: str) -> list:
    """The tool calls of an assistant turn, in order: (name, {parameter: value})."""
    calls, pos = [], 0
    while True:
        m = TOOL_OPEN.search(body, pos)
        if not m:
            return calls
        name, p, params = m.group(1), m.end(), {}
        while True:
            while body.startswith("\n", p):
                p += 1
            if body.startswith(TOOL_CLOSE, p):
                p += len(TOOL_CLOSE)
                break
            pm = PARAM_OPEN.match(body, p)
            if not pm:
                close = body.find(TOOL_CLOSE, p)
                p = len(body) if close < 0 else close + len(TOOL_CLOSE)
                break
            em = PARAM_END.search(body, pm.end())
            if not em:
                params[pm.group(1)] = body[pm.end():]
                p = len(body)
                break
            params[pm.group(1)] = body[pm.end():em.start()]
            p = em.end()
        calls.append((name, params))
        pos = p


def main(argv: list[str]) -> int:
    args, repo = [], "/home/claude/dental_os"
    rest = argv[1:]
    while rest:
        a = rest.pop(0)
        if a == "--repo" and rest:
            repo = rest.pop(0)
        else:
            args.append(a)
    if len(args) != 2 or any(a.startswith("--") for a in args):
        print(__doc__)
        return 2
    store, out = Path(args[0]), Path(args[1]).resolve()
    if not store.is_dir():
        print(f"no folder {store}: build it with history_store.py")
        return 2
    if out.exists() and any(out.iterdir()):
        print(f"{out} is not empty: name a new folder (this script deletes nothing)")
        return 1
    repo = repo.rstrip("/") + "/"

    def short(path: str) -> str:
        path = SCR.sub("SCR/", path)
        return path.replace(repo, "REPO/").replace("/mnt/user-data/outputs/", "OUT/")

    turns = {}
    for path in sorted(store.glob("*-[HA].txt")):
        if path.name.split("-")[0].isdigit():
            turns[int(path.name.split("-")[0])] = (path.name.split("-")[1][0], path)
    if not turns:
        print(f"no turn file in {store}: build it with history_store.py")
        return 1
    state, info, bash = {}, {}, {}

    def rec(path):
        return info.setdefault(path, {"writes": 0, "edits": 0, "failed": 0, "heredocs": 0, "bash": [],
                                      "first": None, "last": None})

    def touch(path, n):
        r = rec(path)
        r["first"] = n if r["first"] is None else r["first"]
        r["last"] = n

    for n in sorted(turns):
        role, path_of_turn = turns[n]
        if role != "A":
            continue
        cmds = []
        for name, p in parse_turn(path_of_turn.read_text(encoding="utf-8")):
            if name == "Write" and "file_path" in p:
                path = short(p["file_path"])
                state[path] = p.get("content", "")
                rec(path)["writes"] += 1
                touch(path, n)
            elif name == "Edit" and "file_path" in p:
                path = short(p["file_path"])
                old, new = p.get("old_string", ""), p.get("new_string", "")
                if path in state and old and old in state[path]:
                    count = -1 if str(p.get("replace_all", "")).lower() == "true" else 1
                    state[path] = state[path].replace(old, new, count)
                    rec(path)["edits"] += 1
                    touch(path, n)
                elif path in state:
                    rec(path)["failed"] += 1
                    touch(path, n)
            elif name == "Bash":
                cmd = p.get("command", "")
                cmds.append(f"# --- {p.get('description', '')}\n{cmd}\n")
                cd = CD.match(cmd)
                base = cd.group(1) if cd else None
                done = set()
                for hm in HEREDOC.finditer(cmd):
                    target = hm.group(2).strip("\"'")
                    if target.startswith("$") or target == "/dev/null":
                        continue
                    if not target.startswith("/") and base and base.startswith("/"):
                        target = base.rstrip("/") + "/" + target
                    path = short(target)
                    if hm.group(1) == ">>" and path in state:
                        state[path] = state[path] + hm.group(4) + "\n"
                    else:
                        state[path] = hm.group(4) + "\n"
                    rec(path)["heredocs"] += 1
                    touch(path, n)
                    done.add(path)
                if any(k in cmd for k in MUTATORS):
                    for path in list(state):
                        if path in done or path.startswith("REPO/"):
                            continue
                        base_name = path.rsplit("/", 1)[-1]
                        if len(base_name) > 5 and re.search(r"(?<![\w.-])" + re.escape(base_name) + r"(?![\w-])", cmd):
                            if n not in rec(path)["bash"]:
                                rec(path)["bash"].append(n)
        if cmds:
            bash[n] = "\n".join(cmds)

    (out / "files").mkdir(parents=True, exist_ok=True)
    (out / "bash").mkdir(exist_ok=True)
    for n, text in bash.items():
        (out / "bash" / f"t{n:03d}.sh").write_text(text, encoding="utf-8")
    rows, base = [], (out / "files").resolve()
    for path in sorted(state):
        if path.startswith("REPO/"):
            continue
        target = (base / path.lstrip("/")).resolve()
        if not target.is_relative_to(base):          # a recorded path with `..` in it: kept inside the out folder
            target = base / "_outside" / re.sub(r"[^A-Za-z0-9._-]+", "_", path)[-150:]
        target.parent.mkdir(parents=True, exist_ok=True)
        data = state[path].encode("utf-8")
        target.write_bytes(data)
        r = info[path]
        rows.append("\t".join(map(str, (path, r["writes"], r["edits"], r["failed"], r["heredocs"],
                                        ",".join(map(str, r["bash"])) or "-", r["first"], r["last"],
                                        hashlib.sha256(data).hexdigest(), len(data)))))
    (out / "index.tsv").write_text(
        "path\twrites\tedits_applied\tedits_failed\theredocs\tbash_turns_not_replayed\tfirst_turn\tlast_turn\tsha256\tbytes\n"
        + "".join(row + "\n" for row in rows), encoding="utf-8")
    skipped = sum(1 for p in state if p.startswith("REPO/"))
    missing = [n for n in range(min(turns), max(turns) + 1) if n not in turns]
    print(f"turns read: {len(turns)} ({min(turns)} to {max(turns)}); missing: {missing or 'none'}")
    print(f"files rebuilt: {len(rows)} (repository files skipped: {skipped}); "
          f"with failed edits: {sum(1 for p in info if not p.startswith('REPO/') and info[p]['failed'])}; "
          f"named by shell commands not replayed: {sum(1 for p in info if not p.startswith('REPO/') and info[p]['bash'])}")
    return 0 if rows else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
