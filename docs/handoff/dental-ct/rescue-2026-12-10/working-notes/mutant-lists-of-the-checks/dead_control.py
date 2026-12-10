"""A control that is not one: the change breaks the guard, so its test fails."""
M = [
    ("K0", "src/dentalct/params.py",
     'rec["value"] < HARD_MIN[name][0]:',
     'rec["value"] < HARD_MIN[name][0] - 2:',
     ["tests/test_v0_fixes.py", "-k", "shape_and_geometry"]),
]
