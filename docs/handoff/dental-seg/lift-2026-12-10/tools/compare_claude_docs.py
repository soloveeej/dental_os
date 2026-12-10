#!/usr/bin/env python3
"""Compare the three Claude Docs exports of dental-seg with the package's own documents on the same subjects.

It reads files of the repository only and changes nothing:
    python3 -I docs/handoff/dental-seg/lift-2026-12-10/tools/compare_claude_docs.py [REPO] > <a file outside the repository>

For each pair it prints: how many non-empty lines of the export stand in the package's file as they are; the lines
that differ, side by side; the numbers that stand only in the export's differing lines; and every G number the
export names with the title that number has in docs/decisions.md - a reader checks that the two speak of one
decision. The export is the file under docs/history/claude-docs/ without its leading comment."""
import difflib
import re
import sys
from collections import Counter
from pathlib import Path

repo = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
PKG = repo / "packages" / "dental-seg"
DOCS = PKG / "docs" / "history" / "claude-docs"
PAIRS = [("plan-phase2-rev18-2026-12-10_uk.md", "docs/phase2/PLAN_uk.md"),
         ("runpod-phase2-run1-rev6-2026-12-10_uk.md", "docs/runpod_phase2_run1.md"),
         ("runpod-phase1-gate-rev25-2026-12-10_uk.md", "docs/runpod_phase1_gate.md")]
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def export_body(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith("<!--"), path
    return text[text.index("-->") + 3:]


def lines(text):
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


titles = {m.group(1): m.group(2) for m in
          re.finditer(r"^### (G-\d+) (.*)$", (PKG / "docs" / "decisions.md").read_text(encoding="utf-8"), re.M)}
for export, own in PAIRS:
    doc_text, own_text = export_body(DOCS / export), (PKG / own).read_text(encoding="utf-8")
    a, b = lines(doc_text), lines(own_text)
    print(f"\n{'=' * 100}\n{export}  against  {own}")
    print(f"non-empty lines: export {len(a)}, the package's file {len(b)}; "
          f"lines of the export that stand in the file as they are: {sum(1 for ln in a if ln in set(b))}")
    only_doc, only_own = Counter(), Counter()
    print("\n-- lines that differ (DOC - the export, OWN - the package's file) --")
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        print(f"[{tag}]")
        for ln in a[i1:i2]:
            print("  DOC:", ln)
            only_doc.update(NUMBER.findall(ln))
        for ln in b[j1:j2]:
            print("  OWN:", ln)
            only_own.update(NUMBER.findall(ln))
    print("\n-- numbers in the export's differing lines that the file's differing lines do not hold --")
    print(" ", dict(sorted((only_doc - only_own).items())) or "none")
    print("\n-- G numbers the export names, with the export's words and the decision log's title --")
    seen = set()
    for m in re.finditer(r"G-(\d+)(?:…G-(\d+))?", doc_text):
        if m.group(0) in seen:
            continue
        seen.add(m.group(0))
        words = doc_text[max(0, m.start() - 100):m.end() + 40].replace("\n", " ")
        print(f"  {m.group(0)}: …{words}…")
        for g in [f"G-{m.group(1)}"] + ([f"G-{m.group(2)}"] if m.group(2) else []):
            print(f"      log: {g} = {titles.get(g, 'NOT A HEADING OF THE LOG')}")
    for prefix in ("K", "D"):
        used = sorted({int(x) for x in re.findall(rf"\b{prefix}-(\d+)", doc_text)})
        in_own = {int(x) for x in re.findall(rf"\b{prefix}-(\d+)", own_text)}
        print(f"\n-- {prefix} numbers of the export: {used}; of them not in the package's file: {[x for x in used if x not in in_own]}")
