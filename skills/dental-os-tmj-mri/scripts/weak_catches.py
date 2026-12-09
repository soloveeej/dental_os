#!/usr/bin/env python3
"""List the breaks of the mutation journal that only a broad test catches.

A break is held weakly when the first test that fails is a comparison with the stored examples
or the completeness of the glossary: the rule itself has no test of its own, and a direct test is
worth adding (tests/mutation/README.md, "What it does and does not show").

Usage: python3 weak_catches.py [journal.jsonl]      (default: the journal of the package)
"""
import json
import subprocess
import sys
from pathlib import Path

BROAD = ("the_committed_examples_are_the_generated_ones", "the_glossary_names_every")


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        journal = Path(argv[1])
    else:
        root = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
        journal = Path(root) / "packages/dental-tmj-mri/tests/mutation/journal.jsonl"
    rows = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines() if line.strip()]
    breaks = [r for r in rows if "id" in r]
    weak = [r for r in breaks if r.get("status") == "caught" and any(b in r.get("by", "").lower() for b in BROAD)]
    other = [r for r in breaks if r.get("status") != "caught"]
    what = _what(journal.parent / "safeguards.py")
    print(f"journal: {journal}")
    print(f"breaks: {len(breaks)}; caught first by a broad test: {len(weak)} (candidates: read what each protects); not caught: {len(other)}")
    for r in weak:
        print(f"  broad {r['id']:<10} {r['by'].split('::')[-1]}\n        protects: {what.get(r['id'], '?')[:150]}")
    for r in other:
        print(f"  {r.get('status', '?'):<5} {r['id']:<10} protects: {what.get(r['id'], '?')[:150]}")
    return 0


def _what(safeguards: Path) -> dict[str, str]:
    """id -> what the break protects, read from the set without importing the package."""
    if not safeguards.is_file():
        return {}
    scope: dict = {}
    exec(compile(safeguards.read_text(encoding="utf-8"), str(safeguards), "exec"), scope)  # the set is plain data
    entries = next((v for v in scope.values() if isinstance(v, list) and v and isinstance(v[0], dict) and "id" in v[0]), [])
    return {e["id"]: e.get("what", "") for e in entries}


if __name__ == "__main__":
    sys.exit(main(sys.argv))
