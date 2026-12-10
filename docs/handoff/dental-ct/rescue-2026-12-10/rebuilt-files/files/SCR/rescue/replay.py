"""Rebuild the files that earlier containers of this chat kept only in their scratch folders, from the chat history.

Replays, in order, every Write call, every Edit call and every `cat > file <<EOF` of a Bash command found in the raw
pages (history/raw/).  A file whose base was never written in the history (a repository file, a generated file) is
not rebuilt.  Bash commands that changed a file in another way (python patch, sed -i, cp, mv, a script's output) are
NOT replayed: they are listed per file, so the reader knows the rebuilt text may be older than the last version.

Writes: replay/files/<path with the scratch prefix cut>   the rebuilt files
        replay/index.tsv                                    path, writes, edits applied, edits failed, heredocs,
                                                            turns of the Bash commands that name the file and were
                                                            not replayed, first and last turn, sha256, bytes
        history/bash/t<turn>.sh                             every Bash command of the turn, whole
usage: python3 -I replay.py"""
import hashlib
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from condense import RAW, TURN, parse_turn  # noqa: E402

OUT = HERE / "replay"
SCR = re.compile(r"^/tmp/claude-0/-home-claude/[0-9a-f-]+/scratchpad/")
HEREDOC = re.compile(r"cat\s*(>>?)\s*(\S+)\s*<<-?\s*'?\"?(\w+)'?\"?[^\n]*\n(.*?)\n\3\b", re.S)
CD = re.compile(r"^\s*cd\s+(\S+)\s*(?:&&|;|\n)")
MUTATORS = ("sed -i", "write_text", ".write(", "cp ", "mv ", "> ", "tee ", "open(")


def short(path: str) -> str:
    path = SCR.sub("SCR/", path)
    return path.replace("/home/claude/dental_os/", "REPO/").replace("/mnt/user-data/outputs/", "OUT/")


def main() -> None:
    turns = {}
    for f in sorted(RAW.glob("turns-*.txt")):
        for m in TURN.finditer(f.read_text(encoding="utf-8")):
            n = int(m.group(1))
            if n not in turns or len(m.group(3)) > len(turns[n][1]):
                turns[n] = (m.group(2), m.group(3))
    state, info = {}, {}
    bash_dir = HERE / "history" / "bash"
    shutil.rmtree(bash_dir, ignore_errors=True)
    bash_dir.mkdir(parents=True)

    def rec(path):
        return info.setdefault(path, {"writes": 0, "edits": 0, "failed": 0, "heredocs": 0, "bash": [], "first": None,
                                      "last": None})

    def touch(path, n):
        r = rec(path)
        r["first"] = n if r["first"] is None else r["first"]
        r["last"] = n

    for n in sorted(turns):
        role, body = turns[n]
        if role != "Assistant":
            continue
        parts, _ = parse_turn(body)
        cmds = []
        for part in parts:
            if part[0] != "tool":
                continue
            _, name, p = part
            if name == "Write" and "file_path" in p:
                path = short(p["file_path"])
                state[path] = p.get("content", "")
                rec(path)["writes"] += 1
                touch(path, n)
            elif name == "Edit" and "file_path" in p:
                path = short(p["file_path"])
                old, new = p.get("old_string", ""), p.get("new_string", "")
                if path in state and old and old in state[path]:
                    if str(p.get("replace_all", "")).lower() == "true":
                        state[path] = state[path].replace(old, new)
                    else:
                        state[path] = state[path].replace(old, new, 1)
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
                    if target.startswith("$") or target in ("/dev/null",):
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
                        name_ = path.rsplit("/", 1)[-1]
                        if len(name_) > 5 and re.search(r"(?<![\w.-])" + re.escape(name_) + r"(?![\w-])", cmd):
                            if n not in rec(path)["bash"]:
                                rec(path)["bash"].append(n)
        if cmds:
            (bash_dir / f"t{n:03d}.sh").write_text("\n".join(cmds), encoding="utf-8")

    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "files").mkdir(parents=True)
    rows = []
    for path in sorted(state):
        if path.startswith("REPO/"):
            continue
        target = OUT / "files" / path.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        data = state[path].encode("utf-8")
        target.write_bytes(data)
        r = info[path]
        rows.append("\t".join(map(str, (path, r["writes"], r["edits"], r["failed"], r["heredocs"],
                                        ",".join(map(str, r["bash"])) or "-", r["first"], r["last"],
                                        hashlib.sha256(data).hexdigest(), len(data)))))
    (OUT / "index.tsv").write_text(
        "path\twrites\tedits_applied\tedits_failed\theredocs\tbash_turns_not_replayed\tfirst_turn\tlast_turn\tsha256\tbytes\n"
        + "\n".join(rows) + "\n", encoding="utf-8")
    repo = sum(1 for p in state if p.startswith("REPO/"))
    print(f"files rebuilt: {len(rows)} (repository files skipped: {repo}); "
          f"with failed edits: {sum(1 for p in info if not p.startswith('REPO/') and info[p]['failed'])}; "
          f"named by Bash commands not replayed: {sum(1 for p in info if not p.startswith('REPO/') and info[p]['bash'])}")


if __name__ == "__main__":
    main()
