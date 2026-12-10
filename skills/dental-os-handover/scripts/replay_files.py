#!/usr/bin/env python3
"""Rebuild the files a chat wrote into its session's working folders. Reads the store of history_store.py.

The history keeps the INPUT of every tool call, so a file that lived only in a folder of an earlier
container can be rebuilt: this script replays, in order, every Write call, every Edit call and every
heredoc a shell command wrote into a file (`cat > f <<EOF`, `cat <<EOF > f`, `tee [-a] f <<EOF`).
`tool_calls.py files` and `extract_all.py` give each version of a file as it was written; this one
applies the later edits and appends too and lays the files out by path.

Limits - the history holds what was ASKED, never what came back:
- A call the tool refused is replayed as if it had worked. Only one refusal can be told from the input:
  an Edit whose old text occurs more than once without replace_all is NOT applied (the tool refuses it)
  and is counted in `edits_not_unique`. A Write the tool refused (the file was there and had not been
  read) becomes the file's text all the same.
- A file changed by a script, `sed -i`, `cp`, `mv`, `rm`, `git checkout` or a formatter is rebuilt
  WITHOUT that change: the index names the turns of such commands, so the text may be older than the
  file's last version - or the file may have been deleted.
- A heredoc with an unquoted word (`<<EOF`) is expanded by the shell; here its body is kept as written.
  Such heredocs with `$` or a backtick in the body are counted in `heredocs_expanded`.
- The target of a heredoc may be a variable (`cat > "$OUT/x.md" <<EOF`): it is resolved from the
  assignments earlier in the same command (`OUT=...;`); when that fails, the body is kept under
  <out-dir>/unresolved/ and listed in unresolved.tsv - nothing is dropped without a line.
- A file whose first version was never written in the history (a file of the repository, a generated
  file, a file an agent wrote) is not rebuilt; one first seen in an append (`>>`) has only what was
  appended (`starts_with_append`). The history marks the end of a call with the words `</parameter>`
  and `</tool>`; a written file that holds the same words can be cut there.

Writes only into <out-dir>, which must not exist yet or be empty:
  <out-dir>/files/<path>          the rebuilt files (the session's working-folder prefix shortened to SCR/)
  <out-dir>/index.tsv             path, writes, edits applied / failed / not unique, heredocs and how many of
                                  them the shell expanded, starts_with_append, turns of the shell commands that
                                  name the file and were not replayed, first and last turn, sha256, bytes
  <out-dir>/repository-files.tsv  the files of the repository the chat wrote or edited (not rebuilt: git has them)
  <out-dir>/unresolved.tsv, unresolved/   heredocs whose target could not be worked out (the body as written;
                                  shell_expanded = 1: the shell filled in its `$` names, so the file differed)
  <out-dir>/bash/t<turn>.sh       every shell command of the turn, whole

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
HERE = re.compile(r"<<(-?)[ \t]*(\\?)(['\"]?)(\w+)\3")
CAT_TO = re.compile(r"\bcat[ \t]*(?:<<-?[ \t]*\\?['\"]?\w+['\"]?[ \t]*)?(>>?)[ \t]*([^\s<>|&;]+)")
TEE_TO = re.compile(r"\btee[ \t]+(-a[ \t]+)?([^\s<>|&;-][^\s<>|&;]*)")
ASSIGN = re.compile(r"(?:^|[\s;&(])(?:export[ \t]+)?([A-Za-z_]\w*)=(\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|)]*)")
VAR = re.compile(r"\$\{?([A-Za-z_]\w*)\}?")
CD = re.compile(r"^\s*cd\s+(\S+)\s*(?:&&|;|\n)")
MUTATORS = ("sed -i", "write_text", ".write(", "cp ", "mv ", "rm ", "> ", "tee ", "open(", "git checkout", "git restore",
            "git stash", "patch ", "ruff ", "black ", "truncate ")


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


def heredocs(cmd: str) -> list:
    """The heredocs of a shell command that go into a file: (append?, target as written, body, expanded by the
    shell?, the command text before the heredoc).  A heredoc fed to a program (`python3 - <<EOF`) is not one."""
    found, lines, i = [], cmd.split("\n"), 0
    while i < len(lines):
        m = HERE.search(lines[i])
        if not m:
            i += 1
            continue
        tabs, quoted, word = m.group(1), bool(m.group(2) or m.group(3)), m.group(4)
        j, body = i + 1, []
        while j < len(lines) and (lines[j].lstrip("\t") if tabs else lines[j]) != word:
            body.append(lines[j].lstrip("\t") if tabs else lines[j])
            j += 1
        text = "\n".join(body) + "\n" if body else ""
        to = CAT_TO.search(lines[i])
        tee = None if to else TEE_TO.search(lines[i])
        if to or tee:
            append = (to.group(1) == ">>") if to else bool(tee.group(1))
            target = (to.group(2) if to else tee.group(2)).strip("\"'")
            expanded = not quoted and ("$" in text or "`" in text)
            found.append((append, target, text, expanded, "\n".join(lines[:i + 1])))
        i = j + 1
    return found


def resolve(target: str, before: str) -> str:
    """`$VAR/x` with the value VAR was given earlier in the same command; unchanged when it was given none."""
    values = {}
    for m in ASSIGN.finditer(before):
        values[m.group(1)] = m.group(2).strip("\"'")
    for _ in range(5):
        new = VAR.sub(lambda m: values.get(m.group(1), m.group(0)), target)
        if new == target:
            break
        target = new
    return target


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
        for prefix, name in ((repo, "REPO/"), ("/mnt/user-data/outputs/", "OUT/")):
            if path.startswith(prefix):
                return name + path[len(prefix):]
        return path

    turns = {}
    for path in sorted(store.glob("*-[HA].txt")):
        if path.name.split("-")[0].isdigit():
            turns[int(path.name.split("-")[0])] = (path.name.split("-")[1][0], path)
    if not turns:
        print(f"no turn file in {store}: build it with history_store.py")
        return 1
    state, info, bash, unresolved = {}, {}, {}, []

    def rec(path):
        return info.setdefault(path, {"writes": 0, "edits": 0, "failed": 0, "not_unique": 0, "heredocs": 0,
                                      "expanded": 0, "append_first": 0, "bash": [], "first": None, "last": None})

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
                every = str(p.get("replace_all", "")).lower() == "true"
                if path in state and old and state[path].count(old) > 1 and not every:
                    rec(path)["not_unique"] += 1             # the tool refuses such an edit: nothing changed
                    touch(path, n)
                elif path in state and old and old in state[path]:
                    state[path] = state[path].replace(old, new, -1 if every else 1)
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
                for append, written, text, expanded, before in heredocs(cmd):
                    target = resolve(written, before)
                    if target == "/dev/null":
                        continue
                    if "$" in target or "`" in target:
                        unresolved.append((n, written, text, expanded))
                        continue
                    if not target.startswith("/") and base and base.startswith("/"):
                        target = base.rstrip("/") + "/" + target
                    path = short(target)
                    if append and path in state:
                        state[path] = state[path] + text
                    else:
                        if append:
                            rec(path)["append_first"] = 1
                        state[path] = text
                    rec(path)["heredocs"] += 1
                    rec(path)["expanded"] += int(expanded)
                    touch(path, n)
                    done.add(path)
                if any(k in cmd for k in MUTATORS):
                    for path in list(state):
                        if path in done:
                            continue
                        base_name = path.rsplit("/", 1)[-1]
                        if len(base_name) > 2 and re.search(r"(?<![\w.-])" + re.escape(base_name) + r"(?![\w-])", cmd):
                            if n not in rec(path)["bash"]:
                                rec(path)["bash"].append(n)
        if cmds:
            bash[n] = "\n".join(cmds)

    (out / "files").mkdir(parents=True, exist_ok=True)
    (out / "bash").mkdir(exist_ok=True)
    for n, text in bash.items():
        (out / "bash" / f"t{n:03d}.sh").write_text(text, encoding="utf-8")
    rows, repo_rows, base = [], [], (out / "files").resolve()
    for path in sorted(state):
        r = info[path]
        named = ",".join(map(str, r["bash"])) or "-"
        if path.startswith("REPO/"):
            repo_rows.append("\t".join(map(str, (path, r["writes"], r["edits"], r["failed"], r["not_unique"],
                                                 r["heredocs"], named, r["first"], r["last"]))))
            continue
        target = (base / path.lstrip("/")).resolve()
        if not target.is_relative_to(base):          # a recorded path with `..` in it: kept inside the out folder
            target = base / "_outside" / re.sub(r"[^A-Za-z0-9._-]+", "_", path)[-150:]
        target.parent.mkdir(parents=True, exist_ok=True)
        data = state[path].encode("utf-8")
        target.write_bytes(data)
        rows.append("\t".join(map(str, (path, r["writes"], r["edits"], r["failed"], r["not_unique"], r["heredocs"],
                                        r["expanded"], r["append_first"], named, r["first"], r["last"],
                                        hashlib.sha256(data).hexdigest(), len(data)))))
    (out / "index.tsv").write_text(
        "path\twrites\tedits_applied\tedits_failed\tedits_not_unique\theredocs\theredocs_expanded\tstarts_with_append\t"
        "bash_turns_not_replayed\tfirst_turn\tlast_turn\tsha256\tbytes\n" + "".join(row + "\n" for row in rows),
        encoding="utf-8")
    (out / "repository-files.tsv").write_text(
        "path\twrites\tedits_applied\tedits_failed\tedits_not_unique\theredocs\tbash_turns_not_replayed\tfirst_turn\t"
        "last_turn\n" + "".join(row + "\n" for row in repo_rows), encoding="utf-8")
    lines = []
    for k, (n, written, text, expanded) in enumerate(unresolved, 1):
        name = f"t{n:03d}-{k:03d}-" + re.sub(r"[^A-Za-z0-9._-]+", "_", written)[-80:]
        (out / "unresolved").mkdir(exist_ok=True)
        (out / "unresolved" / name).write_text(text, encoding="utf-8")
        lines.append(f"{n}\t{written}\tunresolved/{name}\t{len(text.encode('utf-8'))}\t{int(expanded)}\n")
    (out / "unresolved.tsv").write_text("turn\ttarget_as_written\tbody_kept_in\tbytes\tshell_expanded\n" + "".join(lines),
                                        encoding="utf-8")
    missing = [n for n in range(min(turns), max(turns) + 1) if n not in turns]
    own = [p for p in info if not p.startswith("REPO/")]
    print(f"turns read: {len(turns)} ({min(turns)} to {max(turns)}); missing: {missing or 'none'}")
    print(f"files rebuilt: {len(rows)} (repository files, listed and not rebuilt: {len(repo_rows)}); "
          f"with failed edits: {sum(1 for p in own if info[p]['failed'])}; "
          f"with edits the tool would have refused: {sum(1 for p in own if info[p]['not_unique'])}; "
          f"named by shell commands not replayed: {sum(1 for p in own if info[p]['bash'])}")
    print(f"heredocs the shell expanded: {sum(info[p]['expanded'] for p in own)}; "
          f"files first seen in an append: {sum(info[p]['append_first'] for p in own)}; "
          f"heredocs with a target not worked out: {len(unresolved)} (unresolved.tsv)")
    return 0 if rows else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
