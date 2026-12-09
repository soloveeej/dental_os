#!/usr/bin/env python3
"""Find the files a chat wrote with a here-document (`cat > PATH <<'TAG' ... TAG`), here or on the user's computer.

tool_calls.py `files` finds what the Write tool wrote, extract_all.py also takes here-documents out of the
commands of this session's shell. A script typed into a command that ran on the USER'S COMPUTER (the device shell)
is in the history too, inside the command. This script takes such files out of the store of history_store.py
with the bytes `cat` wrote (the text and its final newline) and prints their sha256, so that a file can be compared
with the copy where it lies now.

Usage:
  python3 -I heredoc_files.py <turns-dir> list [<text>]          turn, where, how, bytes, sha256, path
  python3 -I heredoc_files.py <turns-dir> save <text> <out-dir>  those files as <out-dir>/turnNNN-<sha8>-<name>
<text> narrows to paths that hold it, spelled as in the command (`$W/x.py` is not expanded); an empty string in
`save` takes every file. Exit 0 listed or saved, 1 no saved turns under <turns-dir>, 2 wrong arguments.

The column "how" says when the bytes are NOT what lay on disk:
  write           `cat > PATH <<'TAG'` - the bytes are exact;
  append          `cat >> PATH` - this is one piece of the file, not the file;
  expanded        the tag was not quoted (`<<TAG`): the shell replaced `$name`, backticks and backslashes;
  tabs-stripped   `<<-TAG`: the shell removed the leading tabs.
What it does not find: `cat <<TAG > PATH` (the redirection after the tag), `tee PATH <<TAG`, a tag followed by more
of the command on the same line, a shell tool that is named neither `Bash` nor `...device_bash`.

A file edited in place afterwards (the Edit tool, `sed -i`, a patch script) is NOT what this script gives: the
history shows that a file was written, not what it became. The last version is where the file lies - compare the
sha256 before trusting a recovered text.
"""
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # -I leaves the script's folder out of the path
from tool_calls import calls  # noqa: E402  the one reader of the store's tool calls; it warns of a call that may be cut
sys.path.pop(0)

HEREDOC = re.compile(r"(?<![\w.-])cat\s*(>{1,2})\s*(\"[^\"\n]+\"|'[^'\n]+'|[^\s&|;<>]+)\s*<<(-?)\s*(['\"]?)(\w+)\4[ \t]*\n(.*?)\n\5(?=\n|$)",
                     re.S)


def files(folder: Path):
    for turn, name, params in calls(folder):
        if name != "Bash" and not name.endswith("device_bash"):
            continue
        for redirect, target, dash, quote, _, text in HEREDOC.findall(params.get("command", "")):
            how = [h for h, yes in (("append", redirect == ">>"), ("expanded", not quote), ("tabs-stripped", bool(dash))) if yes]
            yield (turn, "here" if name == "Bash" else "device", "+".join(how) or "write", target.strip("\"'"),
                   (text + "\n").encode("utf-8"))


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[2] not in ("list", "save") or len(argv) > (4 if argv[2] == "list" else 5) \
            or (argv[2] == "save" and len(argv) != 5):
        print(__doc__)
        return 2
    folder, mode = Path(argv[1]), argv[2]
    if not folder.is_dir() or not any(folder.glob("*-A.txt")):
        print(f"no saved turns under {folder}: run history_store.py first")
        return 1
    want = argv[3] if len(argv) > 3 else ""
    out = Path(argv[4]) if mode == "save" else None
    n = 0
    for turn, where, how, target, raw in files(folder):
        if want not in target:
            continue
        n += 1
        digest = hashlib.sha256(raw).hexdigest()
        print(f"turn {turn:>3} | {where:<6} | {how:<13} | {len(raw):>7} bytes | {digest[:16]} | {target}")
        if out:
            out.mkdir(parents=True, exist_ok=True)
            dst = out / f"turn{turn:03d}-{digest[:8]}-{Path(target).name}"
            if not dst.exists():
                dst.write_bytes(raw)
    print(f"{n} files" + (f" saved to {out}" if out else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
