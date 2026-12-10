#!/usr/bin/env python3
"""Decide for every file of the 04.12 handover package and of the 10.12 rescue archive what happens to it.

usage: triage.py <clone> <package dir> <archive dir> <out dir>

Writes <out dir>/plan.tsv: source, relpath, bytes, sha256, state, where, note.  Nothing in the clone is changed.

States
  main            the same content lies in origin/main (where = its path)
  main-eol        the same content but for the end of the file, which the end-of-file hook fixes (where = its path)
  git-history     the same content lies in the history of origin/main, not in its tree (where = a path it had)
  commit-message  the text is the message of a commit of origin/main (where = the commit)
  package         (archive rows) the same file as one of the package (where = the package row)
  dup             the same content as a file lifted earlier in this run (where = that file)
  version         another version of a file the repository tracks (where = that file; note = how it was found)
  draft           another version of a file lifted in this run (where = that file)
  history         the raw history of the chat: pages, turns, extracts
  empty           an empty file (a turn with no text)
  lift            to be lifted (where = the path under docs/handoff/dental-ct/)
  ignored         not lifted: the repository's .gitignore refuses the path it would have (note = the rule)
"""
from __future__ import annotations

import collections
import difflib
import hashlib
import os
import pathlib
import re
import subprocess
import sys

clone, package, archive, out = sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
REF = os.environ.get("TRIAGE_REF", "origin/main")      # the commit the content is compared with
DEST = "docs/handoff/dental-ct"
RESCUE = DEST + "/rescue-2026-12-10"
RATIO = 0.6


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", clone, *args], capture_output=True, check=True).stdout


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def eol_fix(data: bytes) -> bytes:
    """What pre-commit's end-of-file-fixer leaves: one line end after the last line, nothing after it."""
    body = data.rstrip(b"\r\n")
    if not body:
        return b""
    rest = data[len(body):]
    for seq in (b"\n", b"\r\n", b"\r"):
        if rest.startswith(seq):
            return body + seq
    return body + b"\n"


# --- what origin/main holds ------------------------------------------------------------------------------
cur_blob: dict[str, list[str]] = collections.defaultdict(list)
cur_name: dict[str, list[str]] = collections.defaultdict(list)
cur_path: dict[str, str] = {}
for rec in git("ls-tree", "-r", "-z", REF).split(b"\0"):
    if rec:
        meta, path = rec.split(b"\t", 1)
        p = path.decode()
        b = meta.split()[2].decode()
        cur_blob[b].append(p)
        cur_name[p.rsplit("/", 1)[-1]].append(p)
        cur_path[p] = b
hist_blob: dict[str, str] = {}
for line in git("rev-list", "--objects", REF).decode("utf-8", "replace").splitlines():
    sha, _, path = line.partition(" ")
    if path and sha not in hist_blob:
        hist_blob[sha] = path


def norm_message(text: str) -> str:
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    outl, blank = [], False
    for ln in lines:
        if not ln:
            blank = True
            continue
        if blank and outl:
            outl.append("")
        blank = False
        outl.append(ln)
    return "\n".join(outl)


messages: dict[str, str] = {}
for rec in git("log", REF, "--format=%H%x00%B%x01").decode("utf-8", "replace").split("\x01"):
    rec = rec.strip("\n")
    if "\x00" in rec:
        h, body = rec.split("\x00", 1)
        messages.setdefault(norm_message(body), h)

_text_cache: dict[str, list[str] | None] = {}


def main_lines(path: str) -> list[str] | None:
    if path not in _text_cache:
        try:
            _text_cache[path] = git("show", f"{REF}:{path}").decode("utf-8").splitlines()
        except UnicodeDecodeError:
            _text_cache[path] = None
    return _text_cache[path]


def ratio(a: list[str], b: list[str]) -> float:
    if not a or not b:
        return 0.0
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    if m.real_quick_ratio() < RATIO or m.quick_ratio() < RATIO * 0.8:
        return m.quick_ratio() if m.real_quick_ratio() >= RATIO else m.real_quick_ratio()
    return m.ratio()


def best_in_main(name: str, lines: list[str]) -> tuple[float, str]:
    best = (0.0, "")
    for path in cur_name.get(name, []):
        other = main_lines(path)
        if other is None:
            continue
        r = ratio(lines, other)
        if r > best[0]:
            best = (r, path)
    return best


rows: list[list[str]] = []
lifted_blob: dict[str, str] = {}          # blob (as lifted, after the end-of-file fix) -> target path
lifted_name: dict[str, list[tuple[str, list[str]]]] = collections.defaultdict(list)
package_sha: dict[str, tuple[str, str, str]] = {}     # sha256 -> (relpath, state, where)
package_eol: dict[str, tuple[str, str, str]] = {}
package_rel: dict[str, tuple[str, str, str]] = {}     # relpath -> (sha256, state, where)


def decode(data: bytes) -> list[str] | None:
    try:
        return data.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None


def ws_norm(data: bytes) -> bytes:
    return b"\n".join(line.rstrip(b" \t\r") for line in data.split(b"\n")).rstrip(b"\n") + b"\n"


def common(data: bytes, name: str = "") -> tuple[str, str, str] | None:
    """The states that need no judgement: the content is already in git."""
    b, fixed = blob_id(data), blob_id(eol_fix(data))
    if b in cur_blob:
        return "main", cur_blob[b][0], ("also: " + "; ".join(cur_blob[b][1:4]) if len(cur_blob[b]) > 1 else "")
    if fixed in cur_blob:
        return "main-eol", cur_blob[fixed][0], "differs only in the end of the file"
    if b in hist_blob or fixed in hist_blob:
        return ("git-history", hist_blob.get(b) or hist_blob[fixed],
                f"blob {b if b in hist_blob else fixed}; not in the tree of origin/main now")
    if name and data.strip():
        mine = ws_norm(data)
        for path in cur_name.get(name, []):
            if ws_norm(git("show", f"{REF}:{path}")) == mine:
                return "main-eol", path, "differs only in spaces at the ends of lines and the end of the file"
    return None


def as_message(data: bytes) -> tuple[str, str, str] | None:
    lines = decode(data)
    if lines is None:
        return None
    text = norm_message("\n".join(lines))
    if text in messages:
        return "commit-message", messages[text][:7], "the whole message"
    for full, h in messages.items():                       # the draft without the trailers added at commit time
        if len(text) > 60 and full.startswith(text + "\n"):
            return "commit-message", h[:7], "the message without its last lines (trailers)"
    return None


def ignored_by(target: str) -> str:
    """The rule of the repository's .gitignore that refuses this path, or ''."""
    done = subprocess.run(["git", "-C", clone, "check-ignore", "--no-index", "-v", target], capture_output=True, text=True)
    return done.stdout.split("\t")[0] if done.returncode == 0 else ""


def lift(source: str, rel: str, data: bytes, target: str, note: str = "") -> list[str]:
    rule = ignored_by(target)
    if rule:                                              # the ignore rules are not worked around: the file stays out
        return [source, rel, str(len(data)), hashlib.sha256(data).hexdigest(), "ignored", "", f"the path is refused by {rule}"]
    fixed = eol_fix(data)
    lifted_blob[blob_id(fixed)] = target
    lines = decode(fixed)
    if lines is not None:
        lifted_name[rel.rsplit("/", 1)[-1]].append((target, lines))
    extra = "" if fixed == data else "end of the file fixed as the hook does; sha256 as lifted " + hashlib.sha256(fixed).hexdigest()
    return [source, rel, str(len(data)), hashlib.sha256(data).hexdigest(), "lift", target, "; ".join(x for x in (note, extra) if x)]


# --- the package -----------------------------------------------------------------------------------------
MESSAGE_FILE = re.compile(r"(^|/)(commit-messages/[^/]+\.txt|commit_[^/]*\.txt|msg[-_][^/]*\.txt)$")
for p in sorted(q for q in package.rglob("*") if q.is_file()):
    rel = str(p.relative_to(package))
    data = p.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    got = common(data, p.name)
    hist_note = ""
    if got is not None and got[0] == "git-history":
        hist_note = f"the same content was once {got[1]} in the history of origin/main"
        got = None
    if got is None and MESSAGE_FILE.search(rel):
        got = as_message(data)
    if got is None and rel == "05-materialy/records/README-dental-ct-section-Stan-2026-11-26.md":
        got = ("version", "packages/dental-ct/README.md", "a copy of one section of a repository document (rule 7 of the request)")
    if got is None:
        row = lift("package", rel, data, f"{DEST}/{rel}", hist_note)
    else:
        row = ["package", rel, str(len(data)), sha, got[0], got[1], got[2]]
    rows.append(row)
    package_sha[sha] = (rel, row[4], row[5])
    package_rel[rel] = (sha, row[4], row[5])
    package_eol[hashlib.sha256(eol_fix(data)).hexdigest()] = (rel, row[4], row[5])

# --- the rescue archive ----------------------------------------------------------------------------------
HISTORY = ("history-pages/", "history-turns/", "history-digest/shell-commands/", "history-digest/written-files/",
           "history-digest/condensed.md", "history-digest/tools.tsv")
REPO_ORIGIN = re.compile(r"^rebuilt-files/files/(?:home/claude/wt_[^/]+/|repo/)?((?:packages|tests|src|configs|scripts|docs|tools)/.+)$")
BUILD_TREE = re.compile(r"^rebuilt-files/files/SCR/(p[1-4]/.+)$")


PACKAGE_COPY = re.compile(r"^rebuilt-files/files/.*/dental-ct/((?:tests|src|scripts|configs|docs|tools)/.+)$")
OWN_CODE = ("packages/dental-ct/", "skills/dental-os-ct-module/", "skills/dental-os-stage-gate/", "skills/dental-os-handover/",
            "skills/dental-os-independent-review/")
CODE_SUFFIXES = {".py", ".sh", ".js", ".json", ".yaml", ".yml", ".toml"}
ROOT_LEVEL = {"rebuilt-files/files/test_anonymize.py": "packages/dental-ct/tests/test_anonymize.py"}


def repo_counterpart(rel: str) -> str | None:
    """A path of origin/main this rebuilt file was a version of, by where the chat wrote it."""
    if ROOT_LEVEL.get(rel) in cur_path:
        return ROOT_LEVEL[rel]
    m = PACKAGE_COPY.match(rel)
    if m and "packages/dental-ct/" + m.group(1) in cur_path:
        return "packages/dental-ct/" + m.group(1)
    m = BUILD_TREE.match(rel)
    if m:
        cand = "packages/dental-ct/docs/ct-analysis/build/" + m.group(1)
        if cand in cur_path:
            return cand
    m = REPO_ORIGIN.match(rel)
    if m:
        tail = m.group(1)
        for cand in (tail, "packages/dental-ct/" + tail):
            if cand in cur_path:
                return cand
    return None


for p in sorted(q for q in archive.rglob("*") if q.is_file()):
    rel = str(p.relative_to(archive))
    data = p.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    size = str(len(data))
    if not data:
        rows.append(["archive", rel, size, sha, "empty", "", "an empty file"])
        continue
    if rel.startswith("handover-package-2026-12-04/"):
        tail = rel.split("/", 1)[1]
        pk = package_rel.get(tail)
        assert pk and pk[0] == sha, rel                           # the archive's copy of the package is the package
        rows.append(["archive", rel, size, sha, "package", tail, f"package row: {pk[1]} {pk[2]}"])
        continue
    got = common(data, p.name)
    if got is not None:
        rows.append(["archive", rel, size, sha, *got])
        continue
    pk = package_sha.get(sha) or package_eol.get(hashlib.sha256(eol_fix(data)).hexdigest())
    if pk:
        rows.append(["archive", rel, size, sha, "package", pk[0], f"package row: {pk[1]} {pk[2]}"
                     + ("" if sha in package_sha else "; differs only in the end of the file")])
        continue
    fixed_blob = blob_id(eol_fix(data))
    if fixed_blob in lifted_blob:
        rows.append(["archive", rel, size, sha, "dup", lifted_blob[fixed_blob], "the same content as a file lifted in this run"])
        continue
    if rel.startswith(HISTORY):
        rows.append(["archive", rel, size, sha, "history", "", "raw history of the chat"])
        continue
    if MESSAGE_FILE.search(rel):
        got = as_message(data)
        if got is not None:
            rows.append(["archive", rel, size, sha, *got])
            continue
    counterpart = repo_counterpart(rel)
    if counterpart:
        rows.append(["archive", rel, size, sha, "version", counterpart, "by the path the chat wrote it to (rule 7 of the request)"])
        continue
    only = cur_name.get(p.name, [])
    if len(only) == 1 and only[0].startswith(OWN_CODE) and p.suffix in CODE_SUFFIXES:
        rows.append(["archive", rel, size, sha, "version", only[0],
                     "the only file of that name in the repository, a script or schema of this chat's package or skills (rule 7 of the request)"])
        continue
    lines = decode(data)
    name = rel.rsplit("/", 1)[-1]
    if lines is not None:
        r, path = best_in_main(name, lines)
        if r >= RATIO:
            rows.append(["archive", rel, size, sha, "version", path, f"same name, {r:.2f} of the lines in common (rule 7 of the request)"])
            continue
        best = (0.0, "")
        for target, other in lifted_name.get(name, []):
            rr = ratio(lines, other)
            if rr > best[0]:
                best = (rr, target)
        if best[0] >= RATIO:
            rows.append(["archive", rel, size, sha, "draft", best[1], f"same name, {best[0]:.2f} of the lines in common"])
            continue
        near = f"nearest same-named file: {path} {r:.2f}" if path and r >= 0.3 else ""
    else:
        near = "not UTF-8 text"
    rows.append(lift("archive", rel, data, f"{RESCUE}/{rel}", near))

(out / "plan.tsv").write_text("source\trelpath\tbytes\tsha256\tstate\twhere\tnote\n" + "\n".join("\t".join(r) for r in rows) + "\n",
                              encoding="utf-8")
count = collections.Counter((r[0], r[4]) for r in rows)
for key in sorted(count):
    print(f"{key[0]:8s} {key[1]:15s} {count[key]:5d}")
print("rows", len(rows))
