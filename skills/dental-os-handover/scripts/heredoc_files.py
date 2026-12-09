#!/usr/bin/env python3
"""Find the files a chat wrote with a here-document (`cat > PATH <<'TAG' ... TAG`), here or on the user's computer.

tool_calls.py `files` finds what the Write tool wrote. A script typed into a shell command - above all one run on
the user's computer through the device shell - is in the history too, inside the command. This script takes such
files out of the store of history_store.py with the bytes `cat` wrote (the text and its final newline), so that
their sha256 can be compared with the file where it lies now.

Usage:
  python3 -I heredoc_files.py <turns-dir> list [<text>]          turn, tool, bytes, sha256, path (paths holding <text>)
  python3 -I heredoc_files.py <turns-dir> save <text> <out-dir>  those files as <out-dir>/turnNNN-<sha8>-<name>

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

HEREDOC = re.compile(r"cat\s*>{1,2}\s*(\"[^\"]+\"|'[^']+'|\S+)\s*<<\s*-?\s*['\"]?(\w+)['\"]?\n(.*?)\n\2(?=\n|$)", re.S)


def files(folder: Path):
    for turn, name, params in calls(folder):
        if name != "Bash" and not name.endswith("device_bash"):
            continue
        for target, _, text in HEREDOC.findall(params.get("command", "")):
            yield turn, ("here" if name == "Bash" else "device"), target.strip("\"'"), (text + "\n").encode("utf-8")


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[2] not in ("list", "save") or (argv[2] == "save" and len(argv) != 5):
        print(__doc__)
        return 2
    folder, mode = Path(argv[1]), argv[2]
    want = argv[3] if len(argv) > 3 else ""
    out = Path(argv[4]) if mode == "save" else None
    n = 0
    for turn, where, target, raw in files(folder):
        if want not in target:
            continue
        n += 1
        digest = hashlib.sha256(raw).hexdigest()
        print(f"turn {turn:>3} | {where:<6} | {len(raw):>7} bytes | {digest[:16]} | {target}")
        if out:
            out.mkdir(parents=True, exist_ok=True)
            dst = out / f"turn{turn:03d}-{digest[:8]}-{Path(target).name}"
            if not dst.exists():
                dst.write_bytes(raw)
    print(f"{n} files" + (f" saved to {out}" if out else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
