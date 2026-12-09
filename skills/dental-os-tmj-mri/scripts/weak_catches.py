#!/usr/bin/env python3
"""List the breaks of the mutation journal that only a broad test catches, and those not caught.

A break is held weakly when the first test that fails is a comparison with the stored examples
or the completeness of the glossary: the rule itself has no test of its own, and a direct test is
worth adding (tests/mutation/README.md, "What it does and does not show").

Usage: python3 weak_catches.py [journal.jsonl [safeguards.py]]
  journal.jsonl  default: the journal of the package in this clone
  safeguards.py  the set that says what each break protects; default: the file beside the journal,
                 else the set of the package in this clone
Reads only. The set is a file of plain data: it is executed to read its list, the package is not
imported.
"""
from __future__ import annotations

import collections
import json
import subprocess
import sys
from pathlib import Path

BROAD = ("the_committed_examples_are_the_generated_ones", "the_glossary_names_every")
PACKAGE_SET = "packages/dental-tmj-mri/tests/mutation"


def clone_root() -> Path | None:
    found = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(found.stdout.strip()) if found.returncode == 0 and found.stdout.strip() else None


def main(argv: list[str]) -> int:
    root = clone_root()
    if len(argv) > 1:
        journal = Path(argv[1])
    elif root:
        journal = root / PACKAGE_SET / "journal.jsonl"
    else:
        print(__doc__)
        return 2
    if not journal.is_file():
        print(f"no journal at {journal}")
        return 2
    candidates = [Path(argv[2])] if len(argv) > 2 else [journal.parent / "safeguards.py"] + ([root / PACKAGE_SET / "safeguards.py"] if root else [])
    safeguards = next((p for p in candidates if p.is_file()), None)
    what, why = _what(safeguards) if safeguards else ({}, {})
    rows = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines() if line.strip()]
    breaks = [r for r in rows if "id" in r]
    weak = [r for r in breaks if r.get("status") == "caught" and any(b in r.get("by", "").lower() for b in BROAD)]
    other = [r for r in breaks if r.get("status") != "caught"]
    by_status = collections.Counter(r.get("status", "?") for r in other)
    print(f"journal: {journal}")
    print(f"what each protects: {safeguards or 'no safeguards.py found: the column shows ?'}")
    counts = "; ".join(f"{status}: {n}" for status, n in sorted(by_status.items())) or "none"
    print(f"breaks: {len(breaks)}; caught first by a broad test: {len(weak)} (candidates: read what each protects); not caught - {counts}")
    for r in weak:
        print(f"  broad {r['id']:<10} {r['by'].split('::')[-1]}\n        protects: {what.get(r['id'], '?')[:150]}")
    for r in other:
        print(f"  {r.get('status', '?'):<10} {r['id']:<10} protects: {what.get(r['id'], '?')[:150]}")
        if why.get(r["id"]):
            print(f"        open because: {why[r['id']][:300]}")
    return 0


def _what(safeguards: Path) -> tuple[dict[str, str], dict[str, str]]:
    """id -> what the break protects; id -> why it is open (only for the open ones)."""
    scope: dict = {"__file__": str(safeguards), "__name__": "safeguards"}
    try:
        exec(compile(safeguards.read_text(encoding="utf-8"), str(safeguards), "exec"), scope)
    except Exception as error:  # the set is expected to be plain data; say so when it is not
        print(f"could not read {safeguards}: {type(error).__name__}: {error}")
        return {}, {}
    lists = [v for v in scope.values() if isinstance(v, list) and v and isinstance(v[0], dict) and "id" in v[0]]
    entries = scope.get("SAFEGUARDS") if isinstance(scope.get("SAFEGUARDS"), list) else (lists[0] if lists else [])
    return {e["id"]: e.get("what", "") for e in entries}, {e["id"]: e["open"] for e in entries if e.get("open")}


if __name__ == "__main__":
    sys.exit(main(sys.argv))
