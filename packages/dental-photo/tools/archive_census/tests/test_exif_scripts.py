"""The EXIF-header scripts, which have no end-to-end check of their own, on the synthetic archive of test_q4_views.

They ran on the clinic's archive only (31.10.2026). Held here: each one runs in this layout and prints no folder
name and no path (the names of NAMES are the canaries). The two ordering scripts (q4_split.py, cards_split.py) are
not run here: they need photos with faces a detector finds, and no face photo enters the repository.
"""
import os
import shutil
import subprocess
import sys
import tempfile

TESTS = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.dirname(TESTS)          # the scripts lie one level up
sys.path[:0] = [HERE, TESTS]
import census_env  # noqa: E402
import test_q4_views as tv  # noqa: E402


def run(script, args, cwd=None):
    r = census_env.run_script(os.path.join(HERE, script), args, cwd=cwd)
    assert r.returncode == 0, (script, r.stderr[-600:])
    return r.stdout


def no_names(script, text, tmp):
    for n in tv.NAMES + [tmp]:
        assert n not in text, f"{script} prints {n!r}"


def test_exif_header_scripts_print_counts_only():
    tmp = tempfile.mkdtemp()
    try:
        photos, arch = tv.build(tmp)
        for script, args in (("structure.py", [photos, arch]), ("keywords.py", [arch]),
                             ("exif_census.py", [photos, arch]), ("flow.py", [photos, arch]),
                             ("extra.py", [photos, arch])):
            out = run(script, args)
            assert out.strip(), script
            no_names(script, out, tmp)
    finally:
        shutil.rmtree(tmp)

