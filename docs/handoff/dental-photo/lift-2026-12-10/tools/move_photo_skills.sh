#!/usr/bin/env bash
# Move the three skills of the photo module from skills/dental-os-* to .claude/skills/photo-* and make every live
# file that names them follow. Run from the root of a clean clone; it commits nothing.
set -euo pipefail
[ -z "$(git status --porcelain)" ] || { echo "the clone has uncommitted changes"; exit 2; }
mkdir -p .claude/skills
git mv skills/dental-os-photo .claude/skills/photo-module
git mv skills/dental-os-photo-spec .claude/skills/photo-spec
git mv skills/dental-os-clinic-archive .claude/skills/photo-clinic-archive

# 1. names and paths in the live files: the three skills, their test, the README rows, the reference this chat added
#    to the shared review skill, the package's README and lessons, three READMEs of evidence folders that name a
#    script of a skill (the records of 09-10.12 keep the old names; the evidence README says so, step 4)
mapfile -t FILES < <(git ls-files .claude/skills/photo-module .claude/skills/photo-spec .claude/skills/photo-clinic-archive \
  tests/test_photo_skills.py README.md skills/dental-os-independent-review/references/other-reviews.md \
  packages/dental-photo/README.md packages/dental-photo/docs/lessons.md \
  packages/dental-photo/docs/evidence/breaks-2026-12-09/README.md \
  packages/dental-photo/docs/evidence/archive-census-2026-11/README.md \
  packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/README.md)
sed -i -E \
  -e 's#skills/dental-os-photo-spec#.claude/skills/photo-spec#g' \
  -e 's#skills/dental-os-clinic-archive#.claude/skills/photo-clinic-archive#g' \
  -e 's#skills/dental-os-photo([^-a-z]|$)#.claude/skills/photo-module\1#g' \
  -e 's#dental-os-photo-spec#photo-spec#g' \
  -e 's#dental-os-clinic-archive#photo-clinic-archive#g' \
  -e 's#dental-os-photo([^-a-z]|$)#photo-module\1#g' "${FILES[@]}"

# 2. the test: where the skills lie, the form of their names, a path may start with .claude
python3 - <<'EOF'
from pathlib import Path
p = Path("tests/test_photo_skills.py"); s = p.read_text(encoding="utf-8")
def sub(a, b):
    global s
    assert s.count(a) == 1, (a, s.count(a)); s = s.replace(a, b)
sub('SKILLS = [ROOT / "skills" / name for name in NAMES]', 'SKILLS = [ROOT / ".claude" / "skills" / name for name in NAMES]')
sub('FIRST_FOLDERS = {"packages", "docs", "scripts", "skills", "tests",', 'FIRST_FOLDERS = {".claude", "packages", "docs", "scripts", "skills", "tests",')
sub(r'if not re.fullmatch(r"dental-os-[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:', r'if not re.fullmatch(r"photo-[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:')
sub('bad.append("the name must be dental-os-<topic> in kebab-case, at most 64 characters")', 'bad.append("the name must be photo-<topic> in kebab-case, at most 64 characters")')
sub('assert [n for n in NAMES if f"`skills/{n}`" not in text] == []', 'assert [n for n in NAMES if f"`.claude/skills/{n}`" not in text] == []')
sub('shutil.copytree(ROOT / "skills" / "photo-module", dst,', 'shutil.copytree(ROOT / ".claude" / "skills" / "photo-module", dst,')
sub('"another folder name": (lambda s: s.rename(s.with_name("dental-os-other")), "is not the folder\'s name"),', '"another folder name": (lambda s: s.rename(s.with_name("photo-other")), "is not the folder\'s name"),')
sub('"a name outside dental-os-": (lambda s: (_edit(s / "SKILL.md", "name: photo-module", "name: photo-helper"),', '"a name outside photo-": (lambda s: (_edit(s / "SKILL.md", "name: photo-module", "name: dental-os-helper"),')
sub('s.rename(s.with_name("photo-helper"))), "must be dental-os-<topic>"),', 's.rename(s.with_name("dental-os-helper"))), "must be photo-<topic>"),')
p.write_text(s, encoding="utf-8")

# 3. the skill's own map of files: both homes of skills
p = Path(".claude/skills/photo-module/references/file-map.md"); s = p.read_text(encoding="utf-8")
sub("| `skills/dental-os-*/` | вихідники цих скілів |", "| `.claude/skills/photo-*/` | скіли модуля фото |\n| `skills/dental-os-*/` | спільні скіли й скіли інших модулів |")
p.write_text(s, encoding="utf-8")

# 4. the records of 09-10.12 keep the names the skills had then: say so once, where a reader of the evidence starts
p = Path("packages/dental-photo/docs/evidence/README.md"); s = p.read_text(encoding="utf-8")
sub("## Чого тут немає, хоча було\n",
    "Записи від 09–10.12 (`session-inventory-…`, `skill-commands-run-…`, `skills-fresh-agent-check-…`) називають скіли\n"
    "модуля так, як вони звались тоді: `skills/dental-os-photo`, `skills/dental-os-photo-spec`,\n"
    "`skills/dental-os-clinic-archive`. Тепер це `.claude/skills/photo-module`, `.claude/skills/photo-spec` і\n"
    "`.claude/skills/photo-clinic-archive` у корені репозиторію.\n\n"
    "## Чого тут немає, хоча було\n")
p.write_text(s, encoding="utf-8")
EOF
git add -A
git status --short | sed -n 1,60p
