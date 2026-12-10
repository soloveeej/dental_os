"""The three skills of the platform keep the rules a skill has here (`docs/architecture.md`, Skills; root `README.md`).

`skills/dental-os-case` tells a new chat how to work on the platform «Цифровий пацієнт» (`packages/dental-case`,
`packages/dental-face`, `apps/patient-viewer`), `skills/dental-os-case-lens` how to take a lens through its cycle and
`skills/dental-os-case-breakages` how to write, try and run its deliberate breakages. The rules of form are the ones
`tests/test_seg_skills.py` holds for the skills of dental-seg (the frontmatter, at most 200 lines, no state, every
repository path named in `SKILL.md` exists, every reference opens with its snapshot stamp, every script parses): they
are taken from that file, so the tests cannot drift apart. Two rules are added, as `tests/test_ct_skills.py` has them:
the seven parts every `SKILL.md` was asked to have, and no reference or script that `SKILL.md` does not name. Each
rule has a breakage it must catch. The test reads the skills and parses their scripts; it runs none of them.
"""
import importlib.util
import pathlib
import shutil

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAMES = ("dental-os-case", "dental-os-case-lens", "dental-os-case-breakages")
SECTIONS = ("Коли вмикати", "Перші дії", "Робочий цикл", "Правила й заборони", "Пастки", "Де лежить стан",
            "Як завершувати")


def _rules(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tests" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def problems(skill: pathlib.Path) -> list[str]:
    """What the shared rules and the two added ones find, as text; an empty list means the skill keeps them."""
    return _rules("test_seg_skills").problems(skill) + _rules("test_ct_skills").own_problems(skill)


@pytest.mark.parametrize("name", NAMES)
def test_the_skill_keeps_the_rules(name):
    assert problems(ROOT / "skills" / name) == []


def test_the_readme_names_the_three_skills():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert [n for n in NAMES if f"`skills/{n}`" not in text] == []


def test_the_added_rules_ask_for_the_same_seven_parts():
    """The parts are those of `tests/test_ct_skills.py`: a change of its list changes what is asked here too."""
    assert _rules("test_ct_skills").SECTIONS == SECTIONS


def _copy(tmp_path, name="dental-os-case"):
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
    "a test count": (lambda s: _append(s / "SKILL.md", "\nТести: 1030 passed.\n"), "holds a test count"),
    "a commit id": (lambda s: _append(s / "SKILL.md", "\nСтан: main @ a2b0697.\n"), "commit id or a hash"),
    "a path that is not there": (lambda s: _append(s / "SKILL.md", "\nДив. `packages/dental-case/docs/NO_SUCH_FILE.md`.\n"),
                                 "which does not exist"),
    "a reference without the stamp": (lambda s: (_append(s / "SKILL.md", "\n`references/extra.md`\n"),
                                                 (s / "references" / "extra.md").write_text("# Довідник\n\nТекст.\n",
                                                                                           encoding="utf-8")),
                                      "does not open with the snapshot stamp"),
    "a part of SKILL.md gone": (lambda s: _edit(s / "SKILL.md", "Де лежить стан", "Де що"), "has no section «Де лежить стан»"),
    "a script SKILL.md does not name": (lambda s: (s / "scripts" / "forgotten.py").write_text("print('x')\n", encoding="utf-8"),
                                        "scripts/forgotten.py is not named in SKILL.md"),
    "a reference SKILL.md does not name": (lambda s: (s / "references" / "forgotten.md").write_text(
        "# Довідник\n\nЗнімок на 10.12.2026, `main` @ `bc268aa`; правду кажуть файли.\n", encoding="utf-8"),
        "references/forgotten.md is not named in SKILL.md"),
    "a description YAML would refuse": (lambda s: _edit(s / "SKILL.md", "description: Вмикай, коли", "description: Вмикай: коли"),
                                        "not a plain YAML scalar"),
    "a script that does not parse": (lambda s: _append(s / "scripts" / "state.sh", "\nif then fi (\n"), "does not parse"),
}


@pytest.mark.parametrize("case", sorted(BREAKAGES))
def test_each_rule_catches_its_breakage(tmp_path, case):
    breakage, message = BREAKAGES[case]
    skill = _copy(tmp_path)
    breakage(skill)
    found = problems(skill)
    assert any(message in line for line in found), found
