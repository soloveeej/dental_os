"""The two skills of dental-ct keep the rules a skill has here (`docs/architecture.md`, Skills; root `README.md`).

`skills/dental-os-ct-module` tells a new chat how to work on `packages/dental-ct`; `skills/dental-os-stage-gate` how
to take a change through its gate. The rules of form are the ones `tests/test_seg_skills.py` holds for the skills of
dental-seg (the frontmatter, at most 200 lines, no state, every repository path named in `SKILL.md` exists, every
reference opens with its snapshot stamp, every script parses): they are taken from that file, so the two tests cannot
drift apart. Two rules are added here, as `tests/test_photo_skills.py` has them: the seven parts every `SKILL.md`
was asked to have, and no reference or script that `SKILL.md` does not name. Each rule has a breakage it must
catch. The test reads the skills and parses their scripts; it runs none of them.
"""
import importlib.util
import pathlib
import shutil

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAMES = ("dental-os-ct-module", "dental-os-stage-gate")
SECTIONS = ("Коли вмикати", "Перші дії", "Робочий цикл", "Правила й заборони", "Пастки", "Де лежить стан",
            "Як завершувати")


def _seg_rules():
    spec = importlib.util.spec_from_file_location("seg_skills_rules", ROOT / "tests" / "test_seg_skills.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def own_problems(skill: pathlib.Path) -> list[str]:
    """What the two added rules find, as text; an empty list means the skill keeps them."""
    bad = []
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    for part in SECTIONS:
        if not any(part in line for line in headings):
            bad.append(f"SKILL.md has no section «{part}»")
    for folder in ("references", "scripts"):
        for path in sorted((skill / folder).glob("*")) if (skill / folder).is_dir() else []:
            if path.is_file() and path.suffix != ".pyc" and path.name not in text:
                bad.append(f"{folder}/{path.name} is not named in SKILL.md")
    return bad


def problems(skill: pathlib.Path) -> list[str]:
    return _seg_rules().problems(skill) + own_problems(skill)


@pytest.mark.parametrize("name", NAMES)
def test_the_skill_keeps_the_rules(name):
    assert problems(ROOT / "skills" / name) == []


def test_the_readme_names_the_two_skills():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert [n for n in NAMES if f"`skills/{n}`" not in text] == []


def _copy(tmp_path, name="dental-os-ct-module"):
    dst = tmp_path / name
    shutil.copytree(ROOT / "skills" / name, dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def _append(path, text):
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def _edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


@pytest.mark.parametrize("name", NAMES)
def test_an_untouched_copy_keeps_the_rules(tmp_path, name):
    assert problems(_copy(tmp_path, name)) == []


BREAKAGES = {
    "a test count": (lambda s: _append(s / "SKILL.md", "\nТести: 988 passed.\n"), "holds a test count"),
    "a commit id": (lambda s: _append(s / "SKILL.md", "\nСтан: main @ 08a6ec4.\n"), "commit id or a hash"),
    "a path that is not there": (lambda s: _append(s / "SKILL.md", "\nДив. `packages/dental-ct/docs/NO_SUCH_FILE.md`.\n"),
                                 "which does not exist"),
    "a reference without the stamp": (lambda s: (_append(s / "SKILL.md", "\n`references/extra.md`\n"),
                                                 (s / "references" / "extra.md").write_text("# Довідник\n\nТекст.\n",
                                                                                           encoding="utf-8")),
                                      "does not open with the snapshot stamp"),
    "a part of SKILL.md gone": (lambda s: _edit(s / "SKILL.md", "Де лежить стан", "Де що"), "has no section «Де лежить стан»"),
    "a script SKILL.md does not name": (lambda s: (s / "scripts" / "forgotten.py").write_text("print('x')\n", encoding="utf-8"),
                                        "scripts/forgotten.py is not named in SKILL.md"),
    "a reference SKILL.md does not name": (lambda s: (s / "references" / "forgotten.md").write_text(
        "# Довідник\n\nЗнімок на 10.12.2026, `main` @ `08a6ec4`; правду кажуть файли.\n", encoding="utf-8"),
        "references/forgotten.md is not named in SKILL.md"),
}


@pytest.mark.parametrize("case", sorted(BREAKAGES))
def test_each_rule_catches_its_breakage(tmp_path, case):
    breakage, message = BREAKAGES[case]
    skill = _copy(tmp_path)
    breakage(skill)
    found = problems(skill)
    assert any(message in line for line in found), found
