#!/usr/bin/env python3
"""The edit of tests/test_seg_skills.py that the move of the two module skills into .claude/skills needs.

usage: python3 -I skills_move_test_edit.py <path to tests/test_seg_skills.py>
Each fragment must stand in the file exactly once, or nothing is written. It was used in the trial of 10.12.2026
only (skills_move_trial.sh); the repository's test was not changed."""
import sys
from pathlib import Path

PAIRS = [
    ('''"""The three skills of dental-seg keep the rules a skill has here (`docs/architecture.md`, Skills; root `README.md`).

`skills/dental-os-seg`, `skills/dental-os-pod-run` and `skills/dental-os-audit-fix` tell a new chat how to work on
`packages/dental-seg`. They rot silently when a path they name is renamed, a state number creeps in or a script
stops parsing, so each rule below has a breakage that it must catch. The test reads the skills and parses their
scripts; it runs none of them. The other skills of `skills/` belong to their own modules and are not held here.
"""''',
     '''"""The three skills of dental-seg keep the rules a skill has here (`docs/architecture.md`, Skills; root `README.md`).

`.claude/skills/seg-module`, `.claude/skills/seg-pod-run` (the module's own skills) and `skills/dental-os-audit-fix`
(shared with dental-ceph) tell a new chat how to work on `packages/dental-seg`. They rot silently when a path they
name is renamed, a state number creeps in or a script stops parsing, so each rule below has a breakage that it must
catch. The test reads the skills and parses their scripts; it runs none of them. The other skills belong to their
own modules and are not held here.
"""'''),
    ('''NAMES = ("dental-os-seg", "dental-os-pod-run", "dental-os-audit-fix")
SKILLS = [ROOT / "skills" / name for name in NAMES]''',
     '''HOMES = {"seg-module": ".claude/skills", "seg-pod-run": ".claude/skills", "dental-os-audit-fix": "skills"}
SKILLS = [ROOT / home / name for name, home in HOMES.items()]'''),
    ('''REPO_ROOTS = {"packages", "docs", "scripts", "skills", "tests", "models", "apps", "references", "src", "tools", "configs"}''',
     '''REPO_ROOTS = {"packages", "docs", "scripts", "skills", "tests", "models", "apps", "references", "src", "tools", "configs",
              ".claude"}'''),
    ('''        if not re.fullmatch(r"dental-os-[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
            bad.append("the name must be dental-os-<topic> in kebab-case, at most 64 characters")''',
     '''        if not re.fullmatch(r"(seg|dental-os)-[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
            bad.append("the name must be seg-<topic> (the module's skill) or dental-os-<topic> (a shared one) in "
                       "kebab-case, at most 64 characters")'''),
    ('''    assert [n for n in NAMES if f"`skills/{n}`" not in text] == []''',
     '''    assert [n for n, home in HOMES.items() if f"`{home}/{n}`" not in text] == []'''),
    ('''    dst = tmp_path / "dental-os-seg"
    shutil.copytree(ROOT / "skills" / "dental-os-seg", dst, ignore=shutil.ignore_patterns("__pycache__"))''',
     '''    dst = tmp_path / "seg-module"
    shutil.copytree(ROOT / ".claude" / "skills" / "seg-module", dst, ignore=shutil.ignore_patterns("__pycache__"))'''),
    ('''    "another folder name": (lambda s: s.rename(s.with_name("dental-os-other")), "is not the folder's name"),
    "a name outside dental-os-": (lambda s: (_edit(s / "SKILL.md", "name: dental-os-seg", "name: seg-helper"),
                                             s.rename(s.with_name("seg-helper"))), "must be dental-os-<topic>"),''',
     '''    "another folder name": (lambda s: s.rename(s.with_name("seg-other")), "is not the folder's name"),
    "a name with another prefix": (lambda s: (_edit(s / "SKILL.md", "name: seg-module", "name: helper-seg"),
                                              s.rename(s.with_name("helper-seg"))), "the name must be seg-<topic>"),'''),
    ('''    "a key between name and description": (lambda s: _edit(s / "SKILL.md", "name: dental-os-seg\\n",
                                                           "name: dental-os-seg\\nstate: x\\n"), "the frontmatter is not"),''',
     '''    "a key between name and description": (lambda s: _edit(s / "SKILL.md", "name: seg-module\\n",
                                                           "name: seg-module\\nstate: x\\n"), "the frontmatter is not"),'''),
]

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
for old, new in PAIRS:
    if text.count(old) != 1:
        sys.exit(f"NOT EDITED: a fragment stands {text.count(old)} times in {path}:\n{old[:160]}")
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8")
print(f"edited {path}: {len(PAIRS)} fragments")
