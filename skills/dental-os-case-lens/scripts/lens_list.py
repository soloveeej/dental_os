"""List the lenses of dental-case and, for each, the places a lens must be named in - which are there, which are not.

A lens is a file `packages/dental-case/src/dentalcase/lenses/<id>.yaml`. It is whole only when its id is also in
`LENS_IDS` (lenses/__init__.py), in the case schema's list of lenses (an entry on a lens the schema does not name
breaks the stored case), in the glossary (`lens_<id>` and the term of every question), has its one-page
specification (`docs/lenses/<id>.md`), a page test in the viewer's browser tests (one that opens the page with
`"--lens", "<id>"`) and breakage entries on its file (an entry of any `scripts/breakages_phase*.py` whose file is
the lens's).

Usage: python3 -I lens_list.py [<tree>]      <tree>: default the clone the current folder lies in
Changes nothing; it runs the head of each breakage script (the part above its loop) to read the entries.
While a lens is being built it names what is still missing - the page test and the breakage entries come last.
Exit 0 every lens is whole, 1 something is missing, 2 not a dental_os tree, or a file this tool reads is laid out
otherwise than it expects (then the tool must be brought to the file, not the other way round).
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

if len(sys.argv) > 2 or (len(sys.argv) == 2 and sys.argv[1].startswith("-")):
    print(__doc__)
    sys.exit(2)
if len(sys.argv) == 2:
    root = pathlib.Path(sys.argv[1]).resolve()
else:
    done = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if done.returncode:
        print("not inside a git clone: name the tree, or cd into the clone of dental_os")
        sys.exit(2)
    root = pathlib.Path(done.stdout.strip())
pkg = root / "packages" / "dental-case"
lens_dir = pkg / "src" / "dentalcase" / "lenses"
if not lens_dir.is_dir():
    print(f"no {lens_dir}: not a dental_os tree")
    sys.exit(2)


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def layout(what: str):
    print(f"cannot read {what}: the file is laid out otherwise than this tool expects - bring the tool to it")
    sys.exit(2)


def entry_files(script: pathlib.Path) -> list[str]:
    """The file of every entry of a breakage script, as a path from the root of the tree."""
    text = script.read_text(encoding="utf-8")
    cuts = [text.index(k) for k in ("\nARGS = ", "\nCHECK = ") if k in text]
    if not cuts:
        layout(f"the entries of {script.name} (no `ARGS = ` or `CHECK = ` line)")
    saved, names = sys.argv, {}
    sys.argv = ["breakages", str(root)]
    try:
        exec(compile(text[:min(cuts)], script.name, "exec"), names)
    finally:
        sys.argv = saved
    if "M" not in names:
        layout(f"the entries of {script.name} (no list M)")
    return [m[1] if "/" in m[1] else f"packages/dental-case/src/dentalcase/{m[1]}" for m in names["M"]]


init = read(lens_dir / "__init__.py")
ids_line = re.search(r"^LENS_IDS = \((.*?)\)", init, re.S | re.M)
lens_ids = re.findall(r'"([a-z_]+)"', ids_line.group(1)) if ids_line else []
if not lens_ids:
    layout("LENS_IDS in lenses/__init__.py")
schema = read(pkg / "src" / "dentalcase" / "schemas" / "case.schema.json")
schema_enum = re.search(r'"lens": \{"enum": \[(.*?)\]', schema)
schema_ids = re.findall(r'"([a-z_]+)"', schema_enum.group(1)) if schema_enum else []
if not schema_ids:
    layout("the list of lenses in schemas/case.schema.json")
glossary = read(pkg / "src" / "dentalcase" / "glossary.yaml")
terms = set(re.findall(r"\{id: ([a-z0-9_]+),", glossary))
if not terms:
    layout("the terms of glossary.yaml")
browser = read(root / "apps" / "patient-viewer" / "tests" / "test_in_browser.py")
scripts = sorted((pkg / "scripts").glob("breakages_phase*.py"))
broken_files = [f for s in scripts for f in entry_files(s)]
missing_total = 0
files = sorted(lens_dir.glob("*.yaml"))
print(f"order of the lenses in LENS_IDS: {', '.join(lens_ids) or 'NOT FOUND'}")
for f in files:
    text = f.read_text(encoding="utf-8")
    lens_id = (re.search(r"^id: (\S+)", text, re.M) or [None, "?"])[1]
    version = (re.search(r"^version: (\S+)", text, re.M) or [None, "?"])[1]
    questions = re.findall(r"^  - id: (\S+)", text, re.M)
    q_terms = re.findall(r"^    term: (\S+)", text, re.M)
    lacking = []
    if lens_id != f.stem:
        lacking.append(f"its id is not its file's name ({f.name})")
    if lens_id not in lens_ids:
        lacking.append("not in LENS_IDS of lenses/__init__.py")
    if lens_id not in schema_ids:
        lacking.append("not in the case schema's list of lenses (schemas/case.schema.json)")
    if f"lens_{lens_id}" not in terms:
        lacking.append(f"no glossary term lens_{lens_id}")
    lacking += [f"no glossary term {t}" for t in sorted(set(q_terms)) if t not in terms]
    if not (pkg / "docs" / "lenses" / f"{lens_id}.md").is_file():
        lacking.append(f"no specification docs/lenses/{lens_id}.md")
    entries = broken_files.count(f"packages/dental-case/src/dentalcase/lenses/{f.name}")
    if not entries:
        lacking.append("no breakage entry breaks its file (scripts/breakages_phase*.py)")
    if not re.search(rf'"--lens",\s*"{re.escape(lens_id)}"', browser):
        lacking.append('no browser test opens the page with "--lens", "%s" (apps/patient-viewer/tests/test_in_browser.py)'
                       % lens_id)
    if not questions:
        lacking.append("the lens file holds no question")
    missing_total += len(lacking)
    print(f"{lens_id} {version}: questions {questions[0]}…{questions[-1]} ({len(questions)}); breakage entries on its file: {entries}"
          if questions else f"{lens_id} {version}: NO QUESTIONS")
    for item in lacking:
        print(f"    MISSING: {item}")
for lens_id in lens_ids:
    if not (lens_dir / f"{lens_id}.yaml").is_file():
        missing_total += 1
        print(f"{lens_id}: in LENS_IDS but there is no lenses/{lens_id}.yaml")
print("every lens is whole" if not missing_total else f"{missing_total} thing(s) missing")
sys.exit(1 if missing_total else 0)
