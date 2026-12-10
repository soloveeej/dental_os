"""The two skills of dental-ct keep the rules a skill has here (`docs/architecture.md`, Skills; root `README.md`).

`.claude/skills/ct-module` tells a new chat how to work on `packages/dental-ct`; `.claude/skills/ct-stage-gate` how
to take a change through its gate (a module's own skill lies in `.claude/skills/<prefix>-<name>/` from 10.12.2026).
The rules of form are the ones `tests/test_seg_skills.py` holds for the skills of dental-seg (the frontmatter, at
most 200 lines, no state, every repository path named in `SKILL.md` exists, every reference opens with its snapshot
stamp, every script parses): they are taken from that file, so the two tests cannot drift apart - all but the rule
of the name, which here is `ct-<topic>`. That file reads a path only when it starts with a folder of its list, and
`.claude` is not on it, so one check is kept here: a path under `.claude/` that `SKILL.md` names exists (before the
move the same paths started with `skills/` and were checked there). Two rules are added, as
`tests/test_photo_skills.py` has them: the seven parts every `SKILL.md` was asked to have, and no reference or
script that `SKILL.md` does not name. Each rule has a breakage it must catch. The test reads the skills and parses
their scripts; it runs none of them.
"""
import importlib.util
import pathlib
import re
import shutil

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".claude" / "skills"
NAMES = ("ct-module", "ct-stage-gate")
SECTIONS = ("Коли вмикати", "Перші дії", "Робочий цикл", "Правила й заборони", "Пастки", "Де лежить стан",
            "Як завершувати")


def _seg_rules():
    spec = importlib.util.spec_from_file_location("seg_skills_rules", ROOT / "tests" / "test_seg_skills.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def own_problems(skill: pathlib.Path) -> list[str]:
    """What the two added rules find, as text; an empty list means the skill keeps them.

    `tests/test_case_skills.py` takes this function for the skills of the platform, so it holds only rules that
    fit a skill of any module; what holds for these two skills alone is in `ct_problems`."""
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


def ct_problems(skill: pathlib.Path) -> list[str]:
    """What holds for the two skills of dental-ct alone: the name, and a path under `.claude/` that is there."""
    bad = []
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    front = re.match(r"---\nname: (.+)\n", text)
    if not front or not re.fullmatch(r"ct-[a-z0-9]+(-[a-z0-9]+)*", front.group(1).strip()):
        bad.append("the name must be ct-<topic> in kebab-case")
    for token in sorted(set(re.findall(r"`(\.claude/[A-Za-z0-9_.\-/]+)`", text))):
        if not (ROOT / token).exists():
            bad.append(f"SKILL.md names {token}, which is not in the repository")
    return bad


def problems(skill: pathlib.Path) -> list[str]:
    # the borrowed rules without the one of the name: skills/ holds dental-os-<topic>, a module's own skill ct-<topic>
    borrowed = [line for line in _seg_rules().problems(skill) if "must be dental-os-<topic>" not in line]
    return borrowed + own_problems(skill) + ct_problems(skill)


@pytest.mark.parametrize("name", NAMES)
def test_the_skill_keeps_the_rules(name):
    assert problems(SKILLS / name) == []


def test_the_readme_names_the_two_skills():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert [n for n in NAMES if f"`.claude/skills/{n}`" not in text] == []


def _copy(tmp_path, name="ct-module"):
    dst = tmp_path / name
    shutil.copytree(SKILLS / name, dst, ignore=shutil.ignore_patterns("__pycache__"))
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
    "a name outside ct-": (lambda s: _edit(s / "SKILL.md", "name: ct-module", "name: module-ct"), "must be ct-<topic>"),
    "a test count": (lambda s: _append(s / "SKILL.md", "\nТести: 988 passed.\n"), "holds a test count"),
    "a commit id": (lambda s: _append(s / "SKILL.md", "\nСтан: main @ 08a6ec4.\n"), "commit id or a hash"),
    "a path that is not there": (lambda s: _append(s / "SKILL.md", "\nДив. `packages/dental-ct/docs/NO_SUCH_FILE.md`.\n"),
                                 "which does not exist"),
    "a path under .claude that is not there": (lambda s: _append(s / "SKILL.md", "\nДив. `.claude/skills/ct-module/NO_SUCH_FILE.md`.\n"),
                                               "which is not in the repository"),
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
