"""The three skills of dental-seg keep the rules a skill has here (`docs/architecture.md`, Skills; root `README.md`).

`skills/dental-os-seg`, `skills/dental-os-pod-run` and `skills/dental-os-audit-fix` tell a new chat how to work on
`packages/dental-seg`. They rot silently when a path they name is renamed, a state number creeps in or a script
stops parsing, so each rule below has a breakage that it must catch. The test reads the skills and parses their
scripts; it runs none of them. The other skills of `skills/` belong to their own modules and are not held here.
"""
import ast
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages" / "dental-seg"          # the skills name its files as its own CLAUDE.md does: docs/STATUS.md
NAMES = ("dental-os-seg", "dental-os-pod-run", "dental-os-audit-fix")
SKILLS = [ROOT / "skills" / name for name in NAMES]
MAX_LINES = 200
STAMP = re.compile(r"Знімок на \d{2}\.\d{2}\.\d{4}, `?main`? @ `?[0-9a-f]{7,40}`?; правду кажуть файли")
REPO_ROOTS = {"packages", "docs", "scripts", "skills", "tests", "models", "apps", "references", "src", "tools", "configs"}
PLACEHOLDER = re.compile(r"[<>*{}$…]|runN|\.pt$")       # a pattern, a variable, a run number to fill in, weights


def skill_files(skill: pathlib.Path) -> list[pathlib.Path]:
    return sorted(p for p in skill.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")


def named_paths(text: str) -> list[str]:
    """Repository paths named in backticks: tokens with a slash whose first part is a folder of the repository."""
    found = set()
    for span in re.findall(r"`([^`\n]+)`", text):
        for token in span.split():
            token = token.strip("\"'").rstrip(".,;:)").lstrip("(")
            token = re.sub(r"\[[a-z,]+\]$", "", token)                  # packages/dental-seg[train,dev]
            if "/" not in token or token.startswith("/") or PLACEHOLDER.search(token):
                continue
            if re.fullmatch(r"[A-Za-z0-9_.\-/]+", token) and token.split("/")[0] in REPO_ROOTS:
                found.add(token)
    return sorted(found)


def problems(skill: pathlib.Path) -> list[str]:
    """Every rule the skill breaks, as text; an empty list means it keeps them all."""
    bad = []
    md = skill / "SKILL.md"
    if not md.is_file():
        return ["no SKILL.md"]
    if [p for p in skill_files(skill) if p.name == "SKILL.md" and p != md]:
        bad.append("more than one SKILL.md")
    text = md.read_text(encoding="utf-8")
    front = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text)        # the form the packer takes
    if not front:
        bad.append("the frontmatter is not: name, then a one-line description")
    else:
        name, description = front.group(1).strip(), front.group(2).strip()
        if name != skill.name:
            bad.append(f"frontmatter name '{name}' is not the folder's name")
        if not re.fullmatch(r"dental-os-[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
            bad.append("the name must be dental-os-<topic> in kebab-case, at most 64 characters")
        if len(description) > 1024 or "<" in description or ">" in description:
            bad.append("the description must be at most 1024 characters without angle brackets")
        # the frontmatter is read as YAML when the skill is installed, and the description is a plain scalar there:
        # ": " or " #" inside it, or an indicator character at its start, and the file is refused
        if ": " in description or " #" in description or description.endswith(":") or description[:1] in "[]{}&*!|>'\"%@`#-?,":
            bad.append("the description is not a plain YAML scalar - the skill would not install")
    lines = text.splitlines()
    if len(lines) > MAX_LINES:
        bad.append(f"SKILL.md has {len(lines)} lines, more than {MAX_LINES}")
    for n, line in enumerate(lines, 1):
        if re.search(r"\b\d+ (passed|failed|skipped)\b", line):
            bad.append(f"SKILL.md line {n} holds a test count - state belongs to the package's files")
        for word in re.findall(r"\b[0-9a-f]{7,40}\b", line):
            if re.search(r"[a-f]", word) and re.search(r"\d", word):
                bad.append(f"SKILL.md line {n} holds what reads as a commit id or a hash ({word})")
    for token in named_paths(text):
        if not any((base / token).exists() for base in (ROOT, PACKAGE, skill)):
            bad.append(f"SKILL.md names {token}, which does not exist")
    for ref in sorted((skill / "references").glob("*.md")) if (skill / "references").is_dir() else []:
        if not STAMP.search("\n".join(ref.read_text(encoding="utf-8").splitlines()[:6])):
            bad.append(f"references/{ref.name} does not open with the snapshot stamp")
    for script in skill_files(skill):
        rel = script.relative_to(skill)
        if script.suffix == ".sh":
            done = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
            if done.returncode:
                bad.append(f"{rel} does not parse: {done.stderr.strip()[:200]}")
        elif script.suffix == ".py":
            try:
                ast.parse(script.read_text(encoding="utf-8"))
            except SyntaxError as exc:
                bad.append(f"{rel} does not parse: {exc}")
    return bad


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_the_skill_keeps_the_rules(skill):
    assert problems(skill) == []


def test_the_readme_names_the_three_skills():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert [n for n in NAMES if f"`skills/{n}`" not in text] == []


def _copy(tmp_path):
    dst = tmp_path / "dental-os-seg"
    shutil.copytree(ROOT / "skills" / "dental-os-seg", dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def _append(path, text):
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def _edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_an_untouched_copy_keeps_the_rules(tmp_path):
    assert problems(_copy(tmp_path)) == []


BREAKAGES = {
    "another folder name": (lambda s: s.rename(s.with_name("dental-os-other")), "is not the folder's name"),
    "a name outside dental-os-": (lambda s: (_edit(s / "SKILL.md", "name: dental-os-seg", "name: seg-helper"),
                                             s.rename(s.with_name("seg-helper"))), "must be dental-os-<topic>"),
    "angle brackets in the description": (lambda s: _edit(s / "SKILL.md", "description: ", "description: <x> "),
                                          "without angle brackets"),
    "a colon and a space in the description": (lambda s: _edit(s / "SKILL.md", "description: ", "description: Клініка: "),
                                               "not a plain YAML scalar"),
    "a key between name and description": (lambda s: _edit(s / "SKILL.md", "name: dental-os-seg\n",
                                                           "name: dental-os-seg\nstate: x\n"), "the frontmatter is not"),
    "more than 200 lines": (lambda s: _append(s / "SKILL.md", "\n" * 200), "more than 200"),
    "a test count": (lambda s: _append(s / "SKILL.md", "\nТести: 605 passed.\n"), "holds a test count"),
    "a commit id": (lambda s: _append(s / "SKILL.md", "\nСтан: main @ 9f96fc4.\n"), "commit id or a hash"),
    "a path that is not there": (lambda s: _append(s / "SKILL.md", "\nДив. `packages/dental-seg/docs/NO_SUCH_FILE.md`.\n"),
                                 "which does not exist"),
    "a reference without the stamp": (lambda s: (s / "references" / "extra.md").write_text("# Довідник\n\nТекст.\n",
                                                                                         encoding="utf-8"),
                                      "does not open with the snapshot stamp"),
    "a shell script that does not parse": (lambda s: (s / "scripts" / "broken.sh").write_text("if true; then\n",
                                                                                           encoding="utf-8"),
                                           "broken.sh does not parse"),
    "a Python script that does not parse": (lambda s: (s / "scripts" / "broken.py").write_text("def f(:\n",
                                                                                             encoding="utf-8"),
                                            "broken.py does not parse"),
    "a second SKILL.md": (lambda s: (s / "references" / "SKILL.md").write_text("x\n", encoding="utf-8"),
                          "more than one SKILL.md"),
    "no SKILL.md": (lambda s: (s / "SKILL.md").unlink(), "no SKILL.md"),
}


@pytest.mark.parametrize("case", sorted(BREAKAGES))
def test_each_rule_catches_its_breakage(tmp_path, case):
    breakage, message = BREAKAGES[case]
    breakage(_copy(tmp_path))
    skill = next(p for p in tmp_path.iterdir() if p.is_dir())            # the folder may have been renamed
    found = problems(skill)
    assert any(message in line for line in found), found
