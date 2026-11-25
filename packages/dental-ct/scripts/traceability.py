"""The chain requirement -> test -> state (dental-ct audit of 17.11.2026, P2-05).

Reads the requirements of phases 2 and 3 (`docs/ct-analysis/phase2-requirements.csv`, the new and changed rows of
`phase3-requirements-delta.csv`), the deliberate breakages (`phase3-breakage-tests.csv`, BT-n) and the hazards
(`phase3-hazards.csv`, Hnn), finds every place the tests and the code name them, and writes
`docs/ct-analysis/traceability-state.csv`: per ID its kind, release, title, the places of the test files that name it
(file::function, ``<module>`` for a docstring, comment or list at the module's level), the code files that name it,
and its state - `test` (a test function names it), `test_file` (only a test file does, outside its tests: a docstring,
a comment, a helper), `code` (only the code does) or `none`.  A test that names an ID is a claim the test is about it -
not that it proves the requirement met; that is phase 4's (the review of stage 6 of the audit, M2: a mention at a test
module's level counted as a test before).

    python scripts/traceability.py          # write the table, print the shares
    python scripts/traceability.py --check  # exit 1 when the table is not the one the files give now

Standard library only."""
from __future__ import annotations

import ast
import csv
import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs" / "ct-analysis"
OUT = SPEC / "traceability-state.csv"
PATTERNS = {"requirement": re.compile(r"\bR-[A-Z]+-\d{2}\b"), "breakage": re.compile(r"\bBT-\d{2,3}\b"),
            "hazard": re.compile(r"\bH\d{2}\b")}


def _rows(name: str) -> list[dict]:
    with open(SPEC / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def catalogue() -> dict[str, dict]:
    """ID -> {kind, release, title}: phase 2's requirements with phase 3's new and changed ones, the breakages, the
    hazards."""
    out: dict[str, dict] = {}
    for r in _rows("phase2-requirements.csv"):
        out[r["id"]] = {"kind": "requirement", "release": r["release"], "title": r["title"]}
    for r in _rows("phase3-requirements-delta.csv"):
        old = out.get(r["id"], {"kind": "requirement", "release": "", "title": ""})
        if r["change"] in ("new", "changed"):
            out[r["id"]] = {"kind": "requirement", "release": r["release"] or old["release"],
                            "title": r["title"] or old["title"]}
    for r in _rows("phase3-breakage-tests.csv"):
        out[r["id"]] = {"kind": "breakage", "release": "", "title": r["safeguard"]}
    for r in _rows("phase3-hazards.csv"):
        out[r["id"]] = {"kind": "hazard", "release": "", "title": r["hazard"]}
    return out


def _functions(text: str) -> list[tuple[int, int, str]]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    return sorted((n.lineno, n.end_lineno or n.lineno, n.name) for n in ast.walk(tree)
                  if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))


def mentions(files: list[Path], with_functions: bool) -> dict[str, set[str]]:
    """ID -> the places that name it: ``file::function`` (the innermost function around the line; the module
    otherwise) or ``file``; a place inside a test function (the outermost function around the line is ``test...``)
    is marked with a trailing ``*``."""
    out: dict[str, set[str]] = {}
    for f in files:
        text = f.read_text(encoding="utf-8")
        fns = _functions(text) if with_functions else []
        rel = f.relative_to(ROOT).as_posix()
        for i, line in enumerate(text.splitlines(), 1):
            for pat in PATTERNS.values():
                for m in pat.findall(line):
                    where = rel
                    if with_functions:
                        inner = [name for a, b, name in fns if a <= i <= b]
                        where = f"{rel}::{inner[-1] if inner else '<module>'}"
                        if inner and inner[0].startswith("test"):
                            where += "*"
                    out.setdefault(m, set()).add(where)
    return out


def table() -> tuple[list[dict], dict]:
    cat = catalogue()
    tests = mentions(sorted((ROOT / "tests").glob("test_*.py")), True)
    code = mentions(sorted((ROOT / "src" / "dentalct").rglob("*.py")) + sorted((ROOT / "scripts").glob("*.*")),
                    False)
    rows = []
    for i, (k, c) in enumerate(sorted(cat.items(), key=lambda kv: (kv[1]["kind"], kv[0]))):
        t, s = sorted(tests.get(k, ())), sorted(p for p in code.get(k, ()) if not p.endswith("traceability.py"))
        in_test = [p for p in t if p.endswith("*")]
        rows.append({"id": k, "kind": c["kind"], "release": c["release"], "title": c["title"],
                     "tests": "; ".join(p.rstrip("*") for p in t), "code": "; ".join(s),
                     "state": "test" if in_test else "test_file" if t else "code" if s else "none"})
    shares = {}
    for kind, sel in (("requirements v1", lambda r: r["kind"] == "requirement" and r["release"] == "v1"),
                      ("breakages", lambda r: r["kind"] == "breakage"), ("hazards", lambda r: r["kind"] == "hazard")):
        part = [r for r in rows if sel(r)]
        shares[kind] = tuple(sum(r["state"] == st for r in part) for st in ("test", "test_file", "code")) + (len(part),)
    return rows, shares


def render(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["id", "kind", "release", "title", "tests", "code", "state"],
                       lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def main(argv: list[str]) -> int:
    rows, shares = table()
    text = render(rows)
    if "--check" in argv:
        now = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if now != text:
            print(f"{OUT.relative_to(ROOT)} is not the one the files give now: run python scripts/traceability.py")
            return 1
    else:
        OUT.write_text(text, encoding="utf-8")
    for kind, (t, f, c, n) in shares.items():
        print(f"{kind}: {t} of {n} named in a test ({100 * t / max(n, 1):.0f} %), {f} more only outside the tests of a "
              f"test file, {c} more only in the code")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
