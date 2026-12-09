#!/usr/bin/env python3
"""Check a skill folder and pack it into `<name>.skill` (a zip with the folder at its top).

Checks: SKILL.md exists; its front matter has `name` equal to the folder's name and a one-line
`description`; SKILL.md has at most 200 lines; no compiled files or archives inside.

Usage: python3 pack_skill.py <skill-folder> <out-folder>
"""
import re
import sys
import zipfile
from pathlib import Path

LIMIT = 200
SKIP_PARTS = {"__pycache__"}
REFUSED = (".zip", ".skill", ".tar", ".gz", ".pyc")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    skill, out = Path(argv[1]).resolve(), Path(argv[2])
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
    if problems:
        print("not packed:\n  " + "\n  ".join(problems))
        return 1
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{skill.name}.skill"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, (Path(skill.name) / p.relative_to(skill)).as_posix())
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        names = z.namelist()
    print(f"{target} ({target.stat().st_size} bytes): {len(names)} files, SKILL.md {lines} lines")
    for name in names:
        print("  " + name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
