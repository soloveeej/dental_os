#!/usr/bin/env python3
"""Check a skill folder and pack it into `<name>.skill` (a zip with the folder at its top).

Checks: SKILL.md exists; its front matter has `name` equal to the folder's name and a one-line
`description`; SKILL.md has at most 200 lines; no compiled files or archives inside.

Usage: python3 pack_skill.py <skill-folder> <out-folder> [--replace]
  <out-folder>  must lie outside any git clone: the file is an archive, and archives stay out of git.
  --replace     write over a `<name>.skill` that is already there (without it the script refuses).
Exit 0 packed, 1 not packed (the lines say why), 2 wrong arguments.
The archive carries no dates: the same files give the same bytes (with the same zlib).
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

LIMIT = 200
SKIP_PARTS = {"__pycache__"}
REFUSED = (".zip", ".skill", ".tar", ".tgz", ".gz", ".bz2", ".xz", ".7z", ".rar", ".zst", ".lz4", ".whl", ".pyc")


def in_a_clone(folder: Path) -> Path | None:
    for parent in [folder, *folder.parents]:
        if (parent / ".git").exists():
            return parent
    return None


def main(argv: list[str]) -> int:
    replace = "--replace" in argv
    args = [a for a in argv[1:] if a != "--replace"]
    if len(args) != 2:
        print(__doc__)
        return 2
    skill, out = Path(args[0]).resolve(), Path(args[1]).resolve()
    main_file = skill / "SKILL.md"
    if not main_file.is_file():
        print(f"no SKILL.md in {skill}")
        return 1
    text = main_file.read_text(encoding="utf-8")
    m = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text)
    problems = []
    if not m:
        problems.append("front matter must be: ---, name: …, description: … (one line), ---")
    else:
        if m.group(1).strip() != skill.name:
            problems.append(f"name `{m.group(1).strip()}` is not the folder's name `{skill.name}`")
        if len(m.group(2)) > 1024 or "<" in m.group(2) or ">" in m.group(2):
            problems.append("description: at most 1024 characters, no angle brackets")
    lines = text.count("\n") + (0 if text.endswith("\n") else 1)
    if lines > LIMIT:
        problems.append(f"SKILL.md has {lines} lines (limit {LIMIT})")
    files = [p for p in sorted(skill.rglob("*")) if p.is_file() and not (set(p.parts) & SKIP_PARTS)]
    problems += [f"refused file: {p.relative_to(skill)}" for p in files if p.name.lower().endswith(REFUSED)]
    clone = in_a_clone(out)
    if clone:
        problems.append(f"the out-folder lies inside the clone {clone}: choose a folder outside git")
    target = out / f"{skill.name}.skill"
    if target.exists() and not replace:
        problems.append(f"{target} exists: choose another folder or pass --replace")
    if problems:
        print("not packed:\n  " + "\n  ".join(problems))
        return 1
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            info = zipfile.ZipInfo((Path(skill.name) / p.relative_to(skill)).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if p.suffix in (".sh", ".py") else 0o644) << 16
            z.writestr(info, p.read_bytes())
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        names = z.namelist()
    print(f"{target} ({target.stat().st_size} bytes): {len(names)} files, SKILL.md {lines} lines")
    for name in names:
        print("  " + name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
