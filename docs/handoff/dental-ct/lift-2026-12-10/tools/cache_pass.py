#!/usr/bin/env python3
"""The session cache beyond the rescue archive: what of it is lifted, and a list of what stays in the cache only.

usage: cache_pass.py <clone> <scratchpad> <built handoff folder> <out dir>

1. A short list of working files of the chat that the rescue archive of 10.12 did not take (the last logs of that
   night, the logs of the fixtures comparison, the scripts in the root of the rescue folder) goes through the same
   questions as the archive did: is the content in origin/main, in the folder being lifted, a commit message, another
   version of a file of the same name?  What is left is copied to <out dir>/cache/ under its path in the cache, with
   the end of the file as the commit hook leaves it, and listed in <out dir>/cache-lifted.tsv.
2. <out dir>/cache-files-2026-12-10.sha256.txt lists every other file of the cache whose content is neither in
   origin/main nor in the folder being lifted: sha256, bytes, path.  Clones of the repository, trial trees and
   generated outputs of the synthetic phantom are named as groups in the file's header, not file by file.
"""
from __future__ import annotations

import collections
import difflib
import hashlib
import pathlib
import subprocess
import sys

clone, scratch, built, out = sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
rescue = scratch / "rescue"
out.mkdir(parents=True, exist_ok=True)
assert not (out / "cache").exists(), "the out dir already holds a cache/ folder"


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", clone, *args], capture_output=True, check=True).stdout


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def eol_fix(data: bytes) -> bytes:
    body = data.rstrip(b"\r\n")
    if not body:
        return b""
    rest = data[len(body):]
    for seq in (b"\n", b"\r\n", b"\r"):
        if rest.startswith(seq):
            return body + seq
    return body + b"\n"


in_main: dict[str, str] = {}
name_main: dict[str, list[str]] = collections.defaultdict(list)
for rec in git("ls-tree", "-r", "-z", "origin/main").split(b"\0"):
    if rec:
        meta, path = rec.split(b"\t", 1)
        in_main.setdefault(meta.split()[2].decode(), path.decode())
        name_main[path.decode().rsplit("/", 1)[-1]].append(path.decode())
in_built: dict[str, str] = {}
name_built: dict[str, list[pathlib.Path]] = collections.defaultdict(list)
for p in sorted(q for q in built.rglob("*") if q.is_file()):
    in_built.setdefault(blob_id(p.read_bytes()), str(p.relative_to(built)))
    name_built[p.name].append(p)


def norm(text: str) -> str:
    lines, outl, blank = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")], [], False
    for ln in lines:
        if not ln:
            blank = True
            continue
        if blank and outl:
            outl.append("")
        blank = False
        outl.append(ln)
    return "\n".join(outl)


messages = {}
for rec in git("log", "origin/main", "--format=%H%x00%B%x01").decode("utf-8", "replace").split("\x01"):
    rec = rec.strip("\n")
    if "\x00" in rec:
        h, body = rec.split("\x00", 1)
        messages.setdefault(norm(body), h)


def known(data: bytes) -> str:
    """Where git already has this content ('' when it does not)."""
    for b in (blob_id(data), blob_id(eol_fix(data))):
        if b in in_main:
            return "main: " + in_main[b]
        if b in in_built:
            return "lifted: " + in_built[b]
    return ""


def version_of(name: str, data: bytes) -> str:
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return ""
    best = (0.0, "")
    for path in name_main.get(name, []):
        try:
            other = git("show", f"origin/main:{path}").decode("utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        r = difflib.SequenceMatcher(None, lines, other, autojunk=False).ratio()
        best = max(best, (r, "main: " + path))
    for p in name_built.get(name, []):
        try:
            other = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        r = difflib.SequenceMatcher(None, lines, other, autojunk=False).ratio()
        best = max(best, (r, "lifted: " + str(p.relative_to(built))))
    return f"{best[1]} ({best[0]:.2f} of the lines in common)" if best[0] >= 0.6 else ""


# --- 1. the short list --------------------------------------------------------------------------------------
PICK = ["assisted_replay.sh", "condense.py", "extract_pages.py", "planbuild-hazards-0511.py", "port_hazards.py", "replay.py",
        "sandbox_replay.py", "show_replies.py", "report-draft.md", "port.log", "uv-sync.log", "sandbox2.compare.txt",
        "sandbox2.seeds.txt", "sandbox2.seg1.out", "sandbox2.seg2.out", "sandbox2.seg3.out", "sandbox_run.out",
        "msg-ct.txt", "msg-ct2.txt", "msg-ct3.txt", "msg-ct4.txt", "msg-ct5.txt", "msg-root.txt", "msg-root2.txt", "msg-root3.txt",
        "msg-root4.txt", "msg-root5.txt", "build/values.json", "final2/texts-early.log", "final3/root-1.log", "final3/static-1.log",
        "final4/root-1.log", "final4/static-1.log", "mut_demo/log.jsonl", "inventory/scratch_files.tsv", "inventory/repo_blobs.tsv"]
PICK = ["rescue/" + rel for rel in PICK]
PICK += sorted(str(p.relative_to(scratch)) for p in (rescue / "agent-reports-2a").glob("*") if p.is_file())
PICK += ["skills/apply_shared_additions.py"]
OTHER_NAME = {"rescue/planbuild-hazards-0511.py": "packages/dental-ct/docs/ct-analysis/build/p3/hazards.py"}
rows = ["path in the cache\tbytes\tsha256\tstate\twhere"]
lifted_here: dict[str, str] = {}
count = collections.Counter()
for rel in PICK:
    data = (scratch / rel).read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    state, where = "", ""
    k = known(data)
    if k:
        state, where = "already in git", k
    elif rel.startswith("rescue/msg-") and norm(data.decode("utf-8")) in messages:
        state, where = "commit message", messages[norm(data.decode("utf-8"))][:7]
    elif blob_id(eol_fix(data)) in lifted_here:
        state, where = "same as", lifted_here[blob_id(eol_fix(data))]
    else:
        v = version_of(rel.rsplit("/", 1)[-1], data)
        if not v and rel in OTHER_NAME:                      # the same file kept under another name
            other = git("show", f"origin/main:{OTHER_NAME[rel]}").decode("utf-8").splitlines()
            r = difflib.SequenceMatcher(None, data.decode("utf-8").splitlines(), other, autojunk=False).ratio()
            if r >= 0.6:
                v = f"main: {OTHER_NAME[rel]} ({r:.2f} of the lines in common)"
        if v:
            state, where = "another version", v
    if not state:
        target = out / "cache" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(eol_fix(data))
        lifted_here[blob_id(eol_fix(data))] = "cache/" + rel
        state, where = "lifted", "cache/" + rel
    count[state] += 1
    rows.append("\t".join([rel, str(len(data)), sha, state, where]))
(out / "cache-lifted.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")

# --- 2. the list of what stays in the cache only ------------------------------------------------------------
GROUPS = {          # named as groups, not listed file by file
    "rescue/gitdemo": "a clone of the repository with trial worktrees (checks of the gate scripts)",
    "rescue/gitdemo2": "a bare trial server and clones of it (checks of the landing procedure)",
    "rescue/cmdrun2": "a throwaway server and a clone (the run of every documented command)",
    "rescue/sandbox": "a trial tree of the package with generated outputs of the synthetic phantom",
    "rescue/sandbox2": "the same, second run (the comparison of the platform fixtures)",
    "rescue/fakeproj": "a made-up project folder for the checks of the handover scripts",
    "rescue/fake_site": "a made-up page for the same checks",
    "rescue/attached-demo": "a made-up attachment folder for the same checks",
    "rescue/scan-test-2": "made-up files for the check of the scanner",
    "rescue/gate-check": "generated outputs of the synthetic phantom (checks of phantom_outputs.sh)",
    "rescue/gate-check3": "the same", "rescue/gate-check4": "the same", "rescue/gate-check5": "the same",
    "rescue/gate-check6": "the same", "rescue/gate-check7": "the same", "rescue/gate-check8": "the same",
    "rescue/gate-check9": "the same",
    "rescue/casefix": "generated outputs of the synthetic phantom (the fixtures comparison)",
    "rescue/archive": "the unpacked first draft of the rescue archive (superseded)",
    "rescue/archive2": "the unpacked first rescue archive and its zip (superseded by the second)",
    "rescue/archive3": "the unpacked second rescue archive and its zip - file by file in manifest-rescue-archive.tsv",
    "rescue/history": "the pages of the chat history as the history tool gave them (the archive's history-pages/)",
    "rescue/turns": "the turns of the chat (the archive's history-turns/, with the four turns the archive left out)",
    "rescue/replay": "an intermediate rebuild of the chat's files from history", "rescue/replay2": "the same",
    "rescue/replay3": "the same", "rescue/replay4": "the same", "rescue/replay5": "the same", "rescue/replay6": "the same",
    "rescue/replay7": "the same", "rescue/replay8": "the same",
    "rescue/replay9": "the last rebuild (the archive's rebuilt-files/)",
    "rescue/agent-check-1": "a copy of the skills as an agent read them", "rescue/agent-check-2": "the same",
    "rescue/agent-check-3": "the same", "rescue/agent-check-4": "the same",
    "rescue/skill-files-final": "the export of main the four .skill files were packed from, and the files",
    "rescue/pack-trial-2": "trial .skill files", "rescue/skills-out-trial": "trial .skill files",
    "rescue/trial1": "a trial copy of skills/", "rescue/mainskill": "a copy of two shared skills",
    "rescue/planbuild": "the build tree of the plan tables with every input (the archive's plan-tables-build-with-every-input/)",
    "rescue/trial-build": "a trial of that build", "rescue/vb2": "a trial of that build",
    "rescue/port": "a trial of porting the hazards table edits", "rescue/try_p3": "its outputs",
    "rescue/planbuild-pruned": "the build tree without the two files the package test refuses",
    "rescue/__pycache__": "compiled Python",
    "skilltest": "the trial package of 04.12 and its runs",
    "package": "the handover package of 04.12 and its zip - file by file in MANIFEST.md",
    "lift": "the working folder of the lift of 10.12: staging trees, a throwaway worktree with the prepared move of the skills, "
            "the raw Claude Docs exports (the same bytes lie in claude-docs/ under a stamp), the patterns of personal names the "
            "scan looked for; its programs and logs are in lift-2026-12-10/",
}
group_stat: dict[str, list[int]] = {g: [0, 0] for g in GROUPS}
listed = []
for p in sorted(q for q in scratch.rglob("*") if q.is_file() and not q.is_symlink()):
    rel = str(p.relative_to(scratch))
    g = next((g for g in GROUPS if rel == g or rel.startswith(g + "/")), None)
    if g:
        group_stat[g][0] += 1
        group_stat[g][1] += p.stat().st_size
        continue
    if "/.git/" in "/" + rel or rel.endswith(".pyc") or rel in PICK:
        continue
    data = p.read_bytes()
    if known(data) or blob_id(eol_fix(data)) in lifted_here:
        continue
    listed.append(f"{hashlib.sha256(data).hexdigest()}  {len(data):>9}  <scratch>/{rel}")
head = [
    "# Files of the development chat's session cache that are not in git, 10.12.2026: sha256, bytes, path.",
    "# <scratch> is the scratchpad folder of the session (it expires with the session). Listed: every file whose content is",
    "# neither in origin/main nor in docs/handoff/dental-ct/. What the groups are is said in MANIFEST.md beside this file.",
    "# The files of the short list that went through the same questions as the archive are in lift-2026-12-10/cache-lifted.tsv.",
    "# Not listed file by file - clones, trial trees, generated outputs and unpacked archives (files, bytes):",
]
for g, (n, size) in group_stat.items():
    if n:
        head.append(f"#   <scratch>/{g}/  {n} files, {size} bytes - {GROUPS[g]}")
(out / "cache-files-2026-12-10.sha256.txt").write_text("\n".join(head + listed) + "\n", encoding="utf-8")
print("short list:", dict(count))
print("listed in the cache file:", len(listed), "| groups named:", sum(1 for v in group_stat.values() if v[0]),
      "with", sum(v[0] for v in group_stat.values()), "files")
