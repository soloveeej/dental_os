"""Phase-2 JSON Schemas: the copies in the package are what the generator builds, and the examples behave.

The generators live in ``tools/schemas`` and write next to themselves, so they run on a copy in a temporary
folder.  ``examples.py`` checks every positive example validates and every negative one fails at the JSON path
it was built to break.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1]
TOOLS = PKG / "tools" / "schemas"
SCHEMAS = PKG / "src" / "dentalct" / "schemas"
NAMES = ("ct_result.v3", "planner_export.v2", "run_manifest.v1")

pytest.importorskip("jsonschema")
pytest.importorskip("referencing")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    work = tmp_path_factory.mktemp("p2")
    for f in TOOLS.glob("*.py"):
        shutil.copy(f, work / f.name)
    (work / "schemas").mkdir()
    r = subprocess.run([sys.executable, "-I", str(work / "make_schemas.py"), str(work), str(work)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return work


def test_package_schemas_match_the_generator(built):
    for n in NAMES:
        ours = json.loads((SCHEMAS / f"{n}.schema.json").read_text(encoding="utf-8"))
        gen = json.loads((built / "schemas" / f"{n}.schema.json").read_text(encoding="utf-8"))
        assert ours == gen, f"{n}: src/dentalct/schemas is out of date (see tools/schemas/README.md)"


def test_examples_pass_and_negatives_fail_where_expected(built):
    r = subprocess.run([sys.executable, "-I", str(built / "examples.py"), str(built)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    report = json.loads((built / "out" / "examples_report.json").read_text(encoding="utf-8"))
    assert sum(1 for x in report if x["expect"] == "valid") >= 12
    assert sum(1 for x in report if x["expect"].startswith("invalid")) >= 180
    assert all(x["ok"] for x in report), [x for x in report if not x["ok"]][:3]
