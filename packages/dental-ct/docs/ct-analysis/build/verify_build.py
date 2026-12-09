"""Rebuild the tables and documents of phases 1-4 from the sources in this folder and compare them with the files
committed in docs/ct-analysis/.  Nothing in the repository is changed: the sources are copied to a temporary folder
and built there.

    python3 -I packages/dental-ct/docs/ct-analysis/build/verify_build.py            (from the repository root)
    python3 -I verify_build.py --keep <folder>                                      (keep the built files)

One line per file: IDENTICAL, DIFFERS (changed lines) or NOT BUILT, and whether that is what README.md expects.
Then what the validators of phases 3 and 4 report, against the complaints README.md names as open.
Exit status 0 when every file listed in MUST_MATCH is identical to the committed one and the validators report
nothing new; 1 otherwise.
"""
from __future__ import annotations

import difflib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent                      # docs/ct-analysis
PY = [sys.executable, "-I"]

# committed file -> where the build writes it (relative to the temporary copy)
BUILT = {
    "coverage-map.csv": "p1/asm/coverage-map.csv",
    "phase1-coverage.md": "p1/asm/phase1-coverage.md",
    "phase2-requirements.csv": "p2/out/requirements.csv",
    "phase2-traceability.csv": "p2/out/traceability.csv",
    "phase3-hazards.csv": "p3/asm/phase3-hazards.csv",
    "phase3-breakage-tests.csv": "p3/asm/phase3-breakage-tests.csv",
    "phase3-requirements-delta.csv": "p3/asm/phase3-requirements-delta.csv",
    "phase3-documents.csv": "p3/asm/phase3-documents.csv",
    "phase3-sources.csv": "p3/asm/phase3-sources.csv",
    "phase3-risk-regulatory.md": "p3/asm/phase3-risk-regulatory.md",
    "phase4-acceptance.csv": "p4/asm/phase4-acceptance.csv",
    "phase4-sets.csv": "p4/asm/phase4-sets.csv",
    "phase4-annotation.csv": "p4/asm/phase4-annotation.csv",
    "phase4-datasets.csv": "p4/asm/phase4-datasets.csv",
    "phase4-sources.csv": "p4/asm/phase4-sources.csv",
    "phase4-data-validation.md": "p4/asm/phase4-data-validation.md",
}
# files the build must give back byte for byte (README.md, "Що відтворюється")
MUST_MATCH = {
    "coverage-map.csv", "phase2-traceability.csv",
    "phase3-hazards.csv", "phase3-breakage-tests.csv", "phase3-requirements-delta.csv", "phase3-documents.csv",
    "phase3-sources.csv",
    "phase4-acceptance.csv", "phase4-sets.csv", "phase4-annotation.csv", "phase4-datasets.csv", "phase4-sources.csv",
    "phase4-data-validation.md",
}
# files known to differ, and why (README.md, "Що не відтворюється")
KNOWN = {
    "phase1-coverage.md": "section 7.1 and three fills came from research files the chat history does not hold",
    "phase2-requirements.csv": "the same rows, one of them at another place",
    "phase3-risk-regulatory.md": "three fills came from the reviewers' files; the committed text was not rebuilt "
                                 "when audit stages 2-3 changed H04 and H35 in the table",
}
# what the validators say today (README.md, "Відкрите"): the phase-3 validator's complaints about the text that audit
# stages 2-3 added to H35 straight in the table; any other complaint is new
KNOWN_ERRORS = {
    "p3": ["H35: text mentions R-REV-04 not in reqs list",
           "H35: safeguard R-REV-04 is tested only under other hazards (BT-78)",
           "snapshot: safeguards: H35 changed ['R-ANON-07', 'R-FUS-01', 'R-FUS-10'] -> "
           "['R-ANON-07', 'R-FUS-01', 'R-FUS-10', 'R-REV-04']"],
    "p4": [],
}
# inputs that are not in the repository (README.md, "Чого тут немає") and what is built from them: without an input
# its files are NOT BUILT, and that is expected - it is said, not counted as a failure
HELD_BACK = {
    "p2/requirements.py": ("phase2-requirements.csv", "phase2-traceability.csv"),
}


def run(cmd: list[str], cwd: Path) -> tuple[int, str]:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace")
    return r.returncode, (r.stdout + r.stderr).strip()


def main() -> int:
    keep = Path(sys.argv[sys.argv.index("--keep") + 1]).resolve() if "--keep" in sys.argv else None
    tmp = Path(tempfile.mkdtemp(prefix="plan-build-")) if keep is None else keep
    work = tmp / "build"
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(HERE, work, ignore=shutil.ignore_patterns("__pycache__", "verify_build*", "README.md", "*.log"))
    # the coverage rows have one home, tools/schemas/ (the schema generator reads them too)
    shutil.copy(HERE.parents[2] / "tools" / "schemas" / "coverage_rows.py", work / "p1" / "coverage_rows.py")
    req = DOCS / "phase2-requirements.csv"
    steps = [
        ("phase 1: coverage map", PY + ["build_coverage.py", ".", "out"], work / "p1"),
        ("phase 1: document", PY + ["assemble.py", ".", "..", "asm"], work / "p1"),
        ("phase 2: requirements and traceability", PY + ["build_p2.py", ".", "../p1", "out"], work / "p2"),
        ("phase 3: tables, validator, snapshot", PY + ["build_p3.py", ".", str(req), "out"], work / "p3"),
        ("phase 3: document", PY + ["assemble_p3.py", ".", str(req), "asm"], work / "p3"),
        ("phase 4: tables and validator", PY + ["p4/build_p4.py", str(work / "p4"), str(req), str(work / "p3"),
                                                str(work / "p4" / "out")], work),
        ("phase 4: document", PY + ["p4/assemble_p4.py", str(work / "p4"), str(req), str(work / "p3"),
                                    str(work / "p4" / "asm")], work),
    ]
    absent = {src: outs for src, outs in HELD_BACK.items() if not (HERE / src).is_file()}
    unbuilt = {name: src for src, outs in absent.items() for name in outs}
    print(f"sources: {HERE}\ncommitted files: {DOCS}\nbuilt in: {work}\n")
    for src in absent:
        print(f"input not in the repository: {src} (README.md, «Чого тут немає»)")
    for name, cmd, cwd in steps:
        rc, out = run(cmd, cwd)
        last = out.splitlines()[-1][:150] if out else ""
        print(f"[rc={rc}] {name}" + (f"   ... {last}" if rc else ""))
    print()
    bad = 0
    for phase, known in KNOWN_ERRORS.items():
        summary = work / phase / "out" / "summary.json"
        if not summary.is_file():
            held = [src for src in absent if src.startswith(phase + "/")]
            print(f"validator of {phase}: " + (f"not run - {held[0]} is not in the repository" if held else "NO SUMMARY"))
            bad += 0 if held else 1
            continue
        errors = json.loads(summary.read_text(encoding="utf-8")).get("errors", [])
        new_errors = [e for e in errors if e not in known]
        gone = [e for e in known if e not in errors]
        print(f"validator of {phase}: {len(errors)} errors" + (" - the known ones (README, «Відкрите»)" if errors and not new_errors
                                                                 and not gone else ""))
        for e in new_errors:
            print(f"   NEW: {e[:300]}")
        for e in gone:
            print(f"   no longer reported (update KNOWN_ERRORS and README): {e[:200]}")
        bad += 1 if new_errors else 0
    print()
    for name, rel in BUILT.items():
        built, committed = work / rel, DOCS / name
        if not built.is_file() and name in unbuilt:
            print(f"{'NOT BUILT':<22} {name}   its input {unbuilt[name]} is not in the repository")
            continue
        if not built.is_file():
            state, ok = "NOT BUILT", name not in MUST_MATCH
        elif built.read_bytes() == committed.read_bytes():
            state, ok = "IDENTICAL", True
        else:
            a = committed.read_text(encoding="utf-8", errors="replace").splitlines()
            b = built.read_text(encoding="utf-8", errors="replace").splitlines()
            n = sum(1 for line in difflib.ndiff(a, b) if line[:1] in "+-")
            state, ok = f"DIFFERS ({n} lines)", name not in MUST_MATCH
        note = "" if state == "IDENTICAL" else (f"   known: {KNOWN[name]}" if name in KNOWN else "   NOT EXPECTED")
        bad += 0 if ok else 1
        print(f"{state:<22} {name}{note}")
    same = sum(1 for name, rel in BUILT.items() if name in MUST_MATCH and (work / rel).is_file()
               and (work / rel).read_bytes() == (DOCS / name).read_bytes())
    must = len(MUST_MATCH - set(unbuilt))
    print(f"\n{'OK' if not bad else 'FAILED'}: {same} of {must} files that must match are identical to the committed "
          "ones" + (f"; {len(MUST_MATCH & set(unbuilt))} more are not built: their inputs are not in the repository"
                    if unbuilt else ""))
    if keep is None:
        shutil.rmtree(tmp, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
