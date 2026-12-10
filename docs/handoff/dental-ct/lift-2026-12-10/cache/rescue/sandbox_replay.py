"""Replay a range of turns of the chat history inside a sandbox folder: every Write, Edit and Bash call, in order,
with the paths of that time mapped into the sandbox.  The aim is to rebuild the scratch-only build scripts of the
phase documents in their LAST state (replay.py rebuilds only what Write and Edit calls hold).

Mapping:  <scratchpad>  -> <sandbox>/scr      <scratchpad>/../tasks -> <sandbox>/tasks
          /home/claude  -> <sandbox>/home      /mnt/user-data/outputs -> <sandbox>/outputs
          /mnt/user-data/uploads and /mnt/user-data/attachments are read where they are.
Not run:  commands that name a path outside the mapping (/root/.claude, the repository clone, other /tmp paths)
          and commands that wait (sleep N): they waited for agents and downloads and built nothing.
          curl, wget, pip, uv, git, npm, npx, gh are replaced by stubs that fail: nothing leaves the sandbox.
A command starts in <sandbox>/home, or where the previous command ended if that is inside <sandbox>/home (as the
shell of that time did).  Each command has a time limit.

Writes <sandbox>/log.tsv: turn, index, tool, rc (or SKIP/ok/FAIL), seconds, first words of the description or path,
end of the error output for failures.
usage: python3 -I sandbox_replay.py <first turn> <last turn> <sandbox dir> [--fresh]"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from condense import RAW, TURN, parse_turn  # noqa: E402

SCRATCH = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad"
SESSION_TMP = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01"
STUBS = ("curl", "wget", "pip", "pip3", "uv", "git", "npm", "npx", "gh")
LIMIT = 150


def make_mapper(sb: str):
    rules = [
        (re.compile(re.escape(SCRATCH) + r"(?!/rescue/)"), sb + "/scr"),
        (re.compile(re.escape(SESSION_TMP) + r"/tasks"), sb + "/tasks"),
        (re.compile(r"/mnt/user-data/outputs"), sb + "/outputs"),
        (re.compile(r"(?<![\w.-])/home/claude(?![\w-])"), sb + "/home"),
        (re.compile(r"(?<![\w./-])~/"), sb + "/home/"),
    ]

    def mapper(text: str) -> str:
        # one pass per rule; the sandbox path itself is never mapped again (it lies under .../scratchpad/rescue/)
        for rx, to in rules:
            text = rx.sub(lambda m, to=to: to, text)
        return text
    return mapper


ALLOWED = ("/usr/", "/bin/", "/dev/null", "/dev/stdin", "/dev/stderr", "/dev/stdout", "/etc/", "/proc/", "/mnt/user-data/uploads",
           "/mnt/user-data/attachments", "/lib/", "/opt/")


def unmapped(cmd: str, sb: str):
    bad = []
    for m in re.finditer(r"(?<![\w.$}/-])(/(?:tmp|home|root|mnt|var|workspace)\b[^\s\"'`;|&<>)(,:]*)", cmd):
        p = m.group(1)
        if p.startswith(sb) or p.startswith(ALLOWED) or p == "/tmp":      # `cd /tmp` alone harms nothing
            continue
        bad.append(p)
    return bad


def main() -> None:
    first, last, sb = int(sys.argv[1]), int(sys.argv[2]), str(Path(sys.argv[3]).resolve())
    if "--fresh" in sys.argv and Path(sb).exists():
        shutil.rmtree(sb)
    for d in ("scr", "home", "outputs", "tasks", "bin"):
        Path(sb, d).mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        stub = Path(sb, "bin", name)
        stub.write_text(f"#!/bin/bash\necho 'replay stub: {name} is not available' >&2\nexit 127\n", encoding="utf-8")
        stub.chmod(0o755)
    mapper = make_mapper(sb)
    turns = {}
    for f in sorted(RAW.glob("turns-*.txt")):
        for m in TURN.finditer(f.read_text(encoding="utf-8")):
            n = int(m.group(1))
            if n not in turns or len(m.group(3)) > len(turns[n][1]):
                turns[n] = (m.group(2), m.group(3))
    env = dict(os.environ, PATH=f"{sb}/bin:" + os.environ.get("PATH", ""), HOME=f"{sb}/home",
               PYTHONDONTWRITEBYTECODE="1", LC_ALL="C.UTF-8", LANG="C.UTF-8")
    for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY"):
        env.pop(k, None)
    home = f"{sb}/home"
    cwd = home
    cwd_file = Path(sb, ".cwd")
    log = Path(sb, "log.tsv").open("a", encoding="utf-8")
    counts = {}

    def note(n, i, tool, status, secs, what, err=""):
        counts[(tool, status if status in ("ok", "SKIP", "FAIL", "TIMEOUT") else "rc")] = counts.get(
            (tool, status if status in ("ok", "SKIP", "FAIL", "TIMEOUT") else "rc"), 0) + 1
        log.write("\t".join(map(str, (n, i, tool, status, f"{secs:.1f}", " ".join(what.split())[:110],
                                      " ".join(err.split())[-400:]))) + "\n")
        log.flush()

    for n in sorted(turns):
        if not first <= n <= last or turns[n][0] != "Assistant":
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
                text = text.replace(old, new) if str(p.get("replace_all", "")).lower() == "true" else text.replace(old, new, 1)
                Path(path).write_text(text, encoding="utf-8")
                note(n, i, name, "ok", 0, p["file_path"])
            elif name == "Bash":
                cmd = mapper(p.get("command", ""))
                desc = p.get("description", "")
                bad = unmapped(cmd, sb)
                if bad or "dental_os" in cmd:
                    note(n, i, name, "SKIP", 0, desc, "unmapped: " + ", ".join(sorted(set(bad))[:3]) if bad else "repository")
                    continue
                if re.search(r"\bsleep\s+\d|time\.sleep\(", cmd) or re.match(r"(?i)(keep )?wait", desc):
                    # a wait for an agent, a download or a test run: builds nothing
                    note(n, i, name, "SKIP", 0, desc, "a wait loop")
                    continue
                if not Path(cwd).is_dir():
                    cwd = home
                cwd_file.unlink(missing_ok=True)
                full = f"trap 'pwd -P > {cwd_file}' EXIT\n{cmd}"
                t0 = time.time()
                try:
                    r = subprocess.run(["bash", "-c", full], cwd=cwd, env=env, timeout=LIMIT, capture_output=True,
                                       text=True, errors="replace", stdin=subprocess.DEVNULL)
                    rc, err = r.returncode, (r.stderr or "") + (" | " + r.stdout[-300:] if r.returncode else "")
                except subprocess.TimeoutExpired:
                    rc, err = "TIMEOUT", ""
                secs = time.time() - t0
                note(n, i, name, "ok" if rc == 0 else (rc if rc == "TIMEOUT" else f"rc={rc}"), secs, desc, "" if rc == 0 else err)
                new_cwd = cwd_file.read_text(encoding="utf-8").strip() if cwd_file.exists() else ""
                cwd = new_cwd if rc == 0 and new_cwd.startswith(home) else home
    log.close()
    for k in sorted(counts):
        print(k, counts[k])


if __name__ == "__main__":
    main()
