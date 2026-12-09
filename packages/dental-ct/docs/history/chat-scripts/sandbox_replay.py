"""Replay a range of turns of the chat history inside a sandbox folder: every Write, Edit and Bash call, in order,
with the paths of that time mapped into the sandbox.  The aim is to rebuild scratch-only work (build scripts, data
files) in its LAST state - replay.py rebuilds only what Write and Edit calls hold - and to prove it: build with the
rebuilt scripts and compare the result with what the repository holds.

Mapping:  <scratchpad of that time> -> <sandbox>/scr       <its sibling>/tasks -> <sandbox>/tasks
          <home> (default /home/claude) -> <sandbox>/home   /mnt/user-data/outputs -> <sandbox>/outputs
          /mnt/user-data/uploads and /mnt/user-data/attachments are read where they are.
Not run:  commands that name a path outside the mapping (the session's own files under ~/.claude, other /tmp paths),
          commands that name the repository clone (--skip-word), and commands that wait (sleep N, time.sleep):
          they waited for agents and downloads and built nothing.
          curl, wget, pip, pip3, uv, git, npm, npx, gh are replaced by stubs that fail: nothing leaves the sandbox.
A command starts in <sandbox>/home, or where the previous command ended if that is inside <sandbox>/home (as the
shell of that time did).  Each command has a time limit (--limit seconds).

What a replay cannot give back: files that agents wrote (research notes, a reviewer's probe scripts) and files that
came from the network - the history holds tool calls, not their results.  Put stand-ins in place between two runs
(replay turns 1-17, copy the missing inputs into <sandbox>/home/..., replay 18-25, ...) and say so in the record.

Writes <sandbox>/log.tsv: turn, index, tool, ok / SKIP / FAIL / rc=N / TIMEOUT, seconds, the description or path,
the end of the error output.  Run it again with a later range to continue in the same sandbox.
usage: python3 -I sandbox_replay.py <first turn> <last turn> <sandbox dir> [--fresh] [--raw history/raw]
           [--scratch <scratchpad path of that time>] [--home /home/claude] [--skip-word dental_os] [--limit 150]
"""
import argparse
import collections
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from condense import parse_turn, read_turns  # noqa: E402

STUBS = ("curl", "wget", "pip", "pip3", "uv", "git", "npm", "npx", "gh")
ALLOWED = ("/usr/", "/bin/", "/dev/null", "/dev/stdin", "/dev/stderr", "/dev/stdout", "/etc/", "/proc/", "/lib/",
           "/opt/", "/mnt/user-data/uploads", "/mnt/user-data/attachments")
SCRATCH = re.compile(r"/tmp/claude-\d+/[^/\s\"']+/[0-9a-f-]{36}/scratchpad")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("first", type=int)
    ap.add_argument("last", type=int)
    ap.add_argument("sandbox")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--raw", default="history/raw")
    ap.add_argument("--scratch")
    ap.add_argument("--home", default="/home/claude")
    ap.add_argument("--skip-word", default="dental_os")
    ap.add_argument("--limit", type=int, default=150)
    a = ap.parse_args()
    sb = str(Path(a.sandbox).resolve())
    turns = read_turns(Path(a.raw))
    scratch = a.scratch
    if not scratch:
        seen = collections.Counter()
        for role, body in turns.values():
            seen.update(SCRATCH.findall(body))
        if not seen:
            raise SystemExit("no scratchpad path in the pages - pass --scratch")
        scratch = seen.most_common(1)[0][0]
    session_tmp = scratch.rsplit("/", 1)[0]
    inside = sb[len(scratch):] if sb.startswith(scratch + "/") else None     # the sandbox may lie in the scratchpad

    if a.fresh and Path(sb).exists():
        shutil.rmtree(sb)
    for d in ("scr", "home", "outputs", "tasks", "bin"):
        Path(sb, d).mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        stub = Path(sb, "bin", name)
        stub.write_text(f"#!/bin/bash\necho 'replay stub: {name} is not available' >&2\nexit 127\n", encoding="utf-8")
        stub.chmod(0o755)

    not_sandbox = r"(?!" + re.escape(inside) + r")" if inside else ""
    rules = [
        (re.compile(re.escape(scratch) + not_sandbox), sb + "/scr"),
        (re.compile(re.escape(session_tmp) + r"/tasks"), sb + "/tasks"),
        (re.compile(r"/mnt/user-data/outputs"), sb + "/outputs"),
        (re.compile(r"(?<![\w.-])" + re.escape(a.home) + r"(?![\w-])"), sb + "/home"),
        (re.compile(r"(?<![\w./-])~/"), sb + "/home/"),
    ]

    def mapper(text: str) -> str:
        for rx, to in rules:                       # one pass per rule: the sandbox's own path is never mapped again
            text = rx.sub(lambda m, to=to: to, text)
        return text

    def unmapped(cmd: str):
        bad = []
        for m in re.finditer(r"(?<![\w.$}/-])(/(?:tmp|home|root|mnt|var|workspace)\b[^\s\"'`;|&<>)(,:]*)", cmd):
            p = m.group(1)
            if p.startswith(sb) or p.startswith(ALLOWED) or p == "/tmp":      # `cd /tmp` alone harms nothing
                continue
            bad.append(p)
        return bad

    env = dict(os.environ, PATH=f"{sb}/bin:" + os.environ.get("PATH", ""), HOME=f"{sb}/home",
               PYTHONDONTWRITEBYTECODE="1", LC_ALL="C.UTF-8", LANG="C.UTF-8")
    for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY"):
        env.pop(k, None)
    home = f"{sb}/home"
    cwd = home
    cwd_file = Path(sb, ".cwd")
    log = Path(sb, "log.tsv").open("a", encoding="utf-8")
    counts = collections.Counter()

    def note(n, i, tool, status, secs, what, err=""):
        counts[(tool, status if status in ("ok", "SKIP", "FAIL", "TIMEOUT") else "failed")] += 1
        log.write("\t".join(map(str, (n, i, tool, status, f"{secs:.1f}", " ".join(what.split())[:110],
                                      " ".join(err.split())[-400:]))) + "\n")
        log.flush()

    for n in sorted(turns):
        if not a.first <= n <= a.last or turns[n][0] != "Assistant":
            continue
        parts, _ = parse_turn(turns[n][1])
        i = 0
        for part in parts:
            if part[0] != "tool":
                continue
            i += 1
            _, name, p = part
            if name == "Write" and "file_path" in p:
                path = mapper(p["file_path"])
                if not path.startswith(sb):
                    note(n, i, name, "SKIP", 0, p["file_path"], "outside the mapping")
                    continue
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text(mapper(p.get("content", "")), encoding="utf-8")
                note(n, i, name, "ok", 0, p["file_path"])
            elif name == "Edit" and "file_path" in p:
                path = mapper(p["file_path"])
                old, new = mapper(p.get("old_string", "")), mapper(p.get("new_string", ""))
                if not path.startswith(sb) or not Path(path).is_file():
                    note(n, i, name, "SKIP", 0, p["file_path"], "no such file in the sandbox")
                    continue
                text = Path(path).read_text(encoding="utf-8")
                if not old or old not in text:
                    note(n, i, name, "FAIL", 0, p["file_path"], "old_string not found")
                    continue
                count = -1 if str(p.get("replace_all", "")).lower() == "true" else 1
                Path(path).write_text(text.replace(old, new, count), encoding="utf-8")
                note(n, i, name, "ok", 0, p["file_path"])
            elif name == "Bash":
                cmd = mapper(p.get("command", ""))
                desc = p.get("description", "")
                bad = unmapped(cmd)
                if bad or (a.skip_word and a.skip_word in cmd):
                    note(n, i, name, "SKIP", 0, desc,
                         "unmapped: " + ", ".join(sorted(set(bad))[:3]) if bad else "names the repository")
                    continue
                if re.search(r"\bsleep\s+\d|time\.sleep\(", cmd) or re.match(r"(?i)(keep )?wait", desc):
                    note(n, i, name, "SKIP", 0, desc, "a wait loop")
                    continue
                if not Path(cwd).is_dir():
                    cwd = home
                cwd_file.unlink(missing_ok=True)
                t0 = time.time()
                try:
                    r = subprocess.run(["bash", "-c", f"trap 'pwd -P > {cwd_file}' EXIT\n{cmd}"], cwd=cwd, env=env,
                                       timeout=a.limit, capture_output=True, text=True, errors="replace",
                                       stdin=subprocess.DEVNULL)
                    rc, err = r.returncode, (r.stderr or "") + (" | " + r.stdout[-300:] if r.returncode else "")
                except subprocess.TimeoutExpired:
                    rc, err = "TIMEOUT", ""
                note(n, i, name, "ok" if rc == 0 else (rc if rc == "TIMEOUT" else f"rc={rc}"), time.time() - t0, desc,
                     "" if rc == 0 else err)
                new_cwd = cwd_file.read_text(encoding="utf-8").strip() if cwd_file.exists() else ""
                cwd = new_cwd if rc == 0 and new_cwd.startswith(home) else home
    log.close()
    print(f"scratchpad of that time: {scratch}")
    for k in sorted(counts):
        print(f"{counts[k]:5d}  {k[0]} {k[1]}")


if __name__ == "__main__":
    main()
