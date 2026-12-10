"""A list for scripts/mutants_runner.py - the form, with two real mutants of dental-ct.
Знімок на 10.12.2026, `main` @ `f4c2ab6`; правду кажуть файли: the old text of each mutant must still occur in
its file exactly once (run 09-10.12.2026: K0 SURVIVED as a control must, A1 killed).

    PKG_DIR=/home/claude/dental_os/packages/dental-ct \
        python3 <skill>/scripts/mutants_runner.py <this file> <out dir outside the package>

(id, file relative to the package, old text - exactly once in the file, new text, pytest arguments)
An id that starts with K0 is a control: its tests must pass, or the runner ends with status 1."""
M = [
    # K0, the control: an equivalent change (a reworded comment) - its tests must PASS
    ("K0", "src/dentalct/params.py",
     "# lower bounds that are geometry, not clinical choice: a plane through crown tips needs three of them",
     "# lower bounds that come from geometry, not from a clinical choice: a plane through crown tips needs three",
     ["tests/test_v0_fixes.py", "-k", "shape_and_geometry"]),
    # A1: the guard "a plane needs three teeth" lets 2 through - the test of that guard must FAIL
    ("A1", "src/dentalct/params.py",
     'rec["value"] < HARD_MIN[name][0]:',
     'rec["value"] < HARD_MIN[name][0] - 2:',
     ["tests/test_v0_fixes.py", "-k", "shape_and_geometry"]),
]
