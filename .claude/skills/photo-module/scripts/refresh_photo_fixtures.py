"""Refresh only dental-case's dental-photo fixtures with the platform's own script functions (record, photo_variants).

After any change of the photo module's example (even of `config_sha256` alone) dental-case's copies must be the
example byte for byte, or `tests/test_case_contracts.py` and dental-case's own tests go red. The platform's
`scripts/make_module_fixtures.py` rewrites the fixtures of every module; this script calls only its two functions for
dental-photo and rewrites their sha256 in `fixtures.json`.

    uv run --no-sync python .claude/skills/photo-module/scripts/refresh_photo_fixtures.py [TMP_DIR]   # from the repository root
    git diff packages/dental-case/tests/data/modules                                      # read every changed line
    uv run --no-sync pytest -q packages/dental-case/tests/test_adapters.py tests/test_case_contracts.py   # quick
    uv run --no-sync pytest -q packages/dental-case/tests -k "not every_combination"                      # full, long

The three variant fixtures (intraoral_only, extraoral_only, failed) are fresh runs of the module, so every call gives
them a new `run_id` and `duration_ms` and new sha256 lines in `fixtures.json`; the copy of the example changes only
when the example did. With nothing changed in the photo module the diff must show those two fields alone - then put
the files back (`git checkout -- packages/dental-case/tests/data/modules`) instead of committing noise. The script
refuses to start when that folder already has uncommitted changes, so putting the files back loses nothing.
Needs the photo package's own environment (packages/dental-photo/.venv) and the workspace environment (uv sync).
TMP_DIR is where the working folder is made (default: the system's temporary folder); it is removed at the end.
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip())
CASE = ROOT / "packages/dental-case"
FIXTURES = "packages/dental-case/tests/data/modules"
dirty = subprocess.run(["git", "status", "--porcelain", "--", FIXTURES], cwd=ROOT, capture_output=True, text=True).stdout
if dirty.strip():
    sys.exit(f"{FIXTURES} has uncommitted changes - commit or put them aside first: this script rewrites files there, "
             "and its advice to put them back with `git checkout` would throw those changes away")
spec = importlib.util.spec_from_file_location("make_module_fixtures", CASE / "scripts/make_module_fixtures.py")
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod                    # a module loaded by path must be registered before it is run
spec.loader.exec_module(mod)

work = Path(tempfile.mkdtemp(dir=sys.argv[1] if len(sys.argv) > 1 else None))
try:
    out = work / "out"
    mod.made_out[0] = out
    made: list = []
    mod.record(made, "dental-photo", ROOT / "packages/dental-photo/schemas/examples/mvp-case-example.json",
               "mvp-case-example.json", "copy of the module's generated example (scripts/make_examples.py)", "x")
    mod.photo_variants(made, work)

    index_path = mod.OUT / "fixtures.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    by_file = {e["file"]: e for e in index["files"]}
    unknown = [m["file"] for m in made if m["file"] not in by_file]
    if unknown:                                 # nothing is copied before every fixture is known to the index
        sys.exit(f"fixtures.json does not list {unknown}: the platform's script changed - nothing was written")
    changed = 0
    for m in made:
        e = by_file[m["file"]]
        shutil.copyfile(out / m["file"], mod.OUT / m["file"])
        if e["sha256"] != m["sha256"]:
            changed += 1
            print(m["file"], e["sha256"][:12], "->", m["sha256"][:12])
        e["sha256"] = m["sha256"]
    index_path.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(made)} fixtures written, {changed} changed")
finally:
    shutil.rmtree(work, ignore_errors=True)
