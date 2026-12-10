"""The skills of the photo module keep the rules a skill has here (`docs/architecture.md`, Skills; root `README.md`).

`.claude/skills/photo-module`, `.claude/skills/photo-spec` and `.claude/skills/photo-clinic-archive` tell a new chat how to
work on `packages/dental-photo`, on its specification and on the census of the clinic's archive. A skill rots
silently: a file it names is renamed, a number of the moment creeps into `SKILL.md`, a reference loses its stamp, a
script stops parsing. Each rule below therefore has a breakage that it must catch. The test reads the skills and
parses their scripts; it runs none of them (what was run by hand, and when, is in
`packages/dental-photo/docs/evidence/`). `tests/test_seg_skills.py` holds the skills of dental-seg in the same way;
the shared skills and those of other modules are not held here.
"""
import ast
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages" / "dental-photo"        # the skills write some of its paths from its own folder
NAMES = ("photo-module", "photo-spec", "photo-clinic-archive")
SKILLS = [ROOT / ".claude" / "skills" / name for name in NAMES]
MAX_LINES = 200
SECTIONS = ("Коли вмикати", "Перші дії", "Робочий цикл", "Правила й заборони", "Пастки", "Де лежить стан",
            "Як завершувати")                           # the seven parts the owner asked every SKILL.md to have
STAMP = re.compile(r"Знімок на \d{2}\.\d{2}\.\d{4}, `?main`? @ `?[0-9a-f]{7,40}`?[^;\n]*; правду кажуть файли")
# first folders of a path that lies in the repository: of its root, of the photo package, of a skill
FIRST_FOLDERS = {".claude", "packages", "docs", "scripts", "skills", "tests", "apps", "references", "src", "tools", "config",
                 "schemas", "api", "evaluation", "requirements", "docker", "training"}
NOT_A_PATH = re.compile(r"[<>*{}$…]|(^|/)\.venv(/|$)|РРРР|ММ-ДД")      # a pattern, a variable, the environment


def files_of(skill: pathlib.Path) -> list[pathlib.Path]:
    return sorted(p for p in skill.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")


def named_paths(text: str) -> list[str]:
    """Paths of the repository named in backticks: a token with a slash whose first folder is one of FIRST_FOLDERS."""
    found = set()
    for span in re.findall(r"`([^`\n]+)`", text):
        for token in span.split():
            token = token.strip("\"'").rstrip(".,;:)").lstrip("(")
            token = re.sub(r"\[[a-z,]+\]$", "", token)                  # packages/dental-photo[dev,api]
            if "/" not in token or token.startswith("/") or NOT_A_PATH.search(token):
                continue
            if re.fullmatch(r"[A-Za-z0-9_.\-/]+", token) and token.split("/")[0] in FIRST_FOLDERS:
                found.add(token)
    return sorted(found)


def problems(skill: pathlib.Path) -> list[str]:
    """Every rule the skill breaks, as text; an empty list means it keeps them all."""
    md = skill / "SKILL.md"
    if not md.is_file():
        return ["no SKILL.md"]
    bad = []
    if [p for p in files_of(skill) if p.name == "SKILL.md" and p != md]:
        bad.append("more than one SKILL.md")
    text = md.read_text(encoding="utf-8")
    front = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text)        # the form the packer takes
    if not front:
        bad.append("the frontmatter is not: name, then a one-line description")
    else:
        name, description = front.group(1).strip(), front.group(2).strip()
        if name != skill.name:
            bad.append(f"frontmatter name '{name}' is not the folder's name")
        if not re.fullmatch(r"photo-[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
            bad.append("the name must be photo-<topic> in kebab-case, at most 64 characters")
        if len(description) > 1024 or "<" in description or ">" in description:
            bad.append("the description must be at most 1024 characters without angle brackets")
    lines = text.splitlines()
    if len(lines) > MAX_LINES:
        bad.append(f"SKILL.md has {len(lines)} lines, more than {MAX_LINES}")
    for section in SECTIONS:
        if not re.search(rf"^## (\d+\. )?{re.escape(section)}", text, re.M):
            bad.append(f"SKILL.md lacks the section «{section}»")
    for n, line in enumerate(lines, 1):
        if re.search(r"\b\d+ (passed|failed|skipped)\b", line):
            bad.append(f"SKILL.md line {n} holds a test count - state belongs to the package's files")
        for word in re.findall(r"\b[0-9a-f]{7,40}\b", line):
            if re.search(r"[a-f]", word) and re.search(r"\d", word):
                bad.append(f"SKILL.md line {n} holds what reads as a commit id or a hash ({word})")
    references = sorted((skill / "references").glob("*.md")) if (skill / "references").is_dir() else []
    for document in [md, *references]:
        where = str(document.relative_to(skill))
        for token in named_paths(document.read_text(encoding="utf-8")):
            if not any((base / token).exists() for base in (ROOT, PACKAGE, skill)):
                bad.append(f"{where} names {token}, which does not exist")
    for ref in references:
        if not STAMP.search("\n".join(ref.read_text(encoding="utf-8").splitlines()[:6])):
            bad.append(f"references/{ref.name} does not open with the snapshot stamp")
    for path in files_of(skill):
        rel = path.relative_to(skill).as_posix()
        if path.parent != skill and rel not in text:
            bad.append(f"{rel} is not named in SKILL.md - a new chat would not find it")
        if path.suffix == ".sh":
            done = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
            if done.returncode:
                bad.append(f"{rel} does not parse: {done.stderr.strip()[:200]}")
        elif path.suffix == ".py":
            try:
                ast.parse(path.read_text(encoding="utf-8"))
            except SyntaxError as exc:
                bad.append(f"{rel} does not parse: {exc}")
    return bad


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_the_skill_keeps_the_rules(skill):
    assert problems(skill) == []


def test_the_readme_names_the_three_skills():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert [n for n in NAMES if f"`.claude/skills/{n}`" not in text] == []


def _copy(tmp_path):
    dst = tmp_path / "photo-module"
    shutil.copytree(ROOT / ".claude" / "skills" / "photo-module", dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def _append(path, text):
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def _edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _write(path, text):
    path.write_text(text, encoding="utf-8")


def test_an_untouched_copy_keeps_the_rules(tmp_path):
    assert problems(_copy(tmp_path)) == []


STAMPED = "# Довідник\n\nЗнімок на 10.12.2026, `main` @ `0123abc`; правду кажуть файли.\n"
BREAKAGES = {
    "another folder name": (lambda s: s.rename(s.with_name("photo-other")), "is not the folder's name"),
    "a name outside photo-": (lambda s: (_edit(s / "SKILL.md", "name: photo-module", "name: dental-os-helper"),
                                             s.rename(s.with_name("dental-os-helper"))), "must be photo-<topic>"),
    "angle brackets in the description": (lambda s: _edit(s / "SKILL.md", "description: ", "description: <x> "),
                                          "without angle brackets"),
    "a key between name and description": (lambda s: _edit(s / "SKILL.md", "name: photo-module\n",
                                                           "name: photo-module\nstate: x\n"),
                                           "the frontmatter is not"),
    "more than 200 lines": (lambda s: _append(s / "SKILL.md", "\n" * 200), "more than 200"),
    "a section renamed away": (lambda s: _edit(s / "SKILL.md", "\n## Де лежить стан", "\n## Стан"),
                               "lacks the section «Де лежить стан»"),
    "a test count": (lambda s: _append(s / "SKILL.md", "\nТести: 609 passed.\n"), "holds a test count"),
    "a commit id": (lambda s: _append(s / "SKILL.md", "\nСтан: main @ 799975a.\n"), "commit id or a hash"),
    "a path that is not there": (lambda s: _append(s / "SKILL.md",
                                                   "\nДив. `packages/dental-photo/docs/NO_SUCH_FILE.md`.\n"),
                                 "which does not exist"),
    "a path of the package that is not there": (lambda s: _append(s / "SKILL.md", "\nДив. `config/no_such.yaml`.\n"),
                                                "SKILL.md names config/no_such.yaml"),
    "a reference that names a missing path": (lambda s: _append(s / "references" / "commands.md",
                                                                "\nДив. `tests/no_such_test.py`.\n"),
                                              "references/commands.md names tests/no_such_test.py"),
    "a reference without the stamp": (lambda s: _write(s / "references" / "extra.md", "# Довідник\n\nТекст.\n"),
                                      "does not open with the snapshot stamp"),
    "a reference SKILL.md does not name": (lambda s: _write(s / "references" / "extra.md", STAMPED),
                                           "references/extra.md is not named in SKILL.md"),
    "a script SKILL.md does not name": (lambda s: _write(s / "scripts" / "extra.sh", "true\n"),
                                        "scripts/extra.sh is not named in SKILL.md"),
    "a shell script that does not parse": (lambda s: _write(s / "scripts" / "broken.sh", "if true; then\n"),
                                           "broken.sh does not parse"),
    "a Python script that does not parse": (lambda s: _write(s / "scripts" / "broken.py", "def f(:\n"),
                                            "broken.py does not parse"),
    "a second SKILL.md": (lambda s: _write(s / "references" / "SKILL.md", "x\n"), "more than one SKILL.md"),
    "no SKILL.md": (lambda s: (s / "SKILL.md").unlink(), "no SKILL.md"),
}


@pytest.mark.parametrize("case", sorted(BREAKAGES))
def test_each_rule_catches_its_breakage(tmp_path, case):
    breakage, message = BREAKAGES[case]
    breakage(_copy(tmp_path))
    skill = next(p for p in tmp_path.iterdir() if p.is_dir())            # the folder may have been renamed
    found = problems(skill)
    assert any(message in line for line in found), found
