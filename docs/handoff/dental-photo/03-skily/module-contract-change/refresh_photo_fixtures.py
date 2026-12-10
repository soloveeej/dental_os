"""Refresh only dental-case's dental-photo fixtures with the platform's own script functions (record, photo_variants)."""
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path("/home/claude/dental_os")
CASE = ROOT / "packages/dental-case"
spec = importlib.util.spec_from_file_location("make_module_fixtures", CASE / "scripts/make_module_fixtures.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

work = Path(tempfile.mkdtemp(dir=sys.argv[1]))
out = work / "out"
mod.made_out[0] = out
made: list = []
mod.record(made, "dental-photo", ROOT / "packages/dental-photo/schemas/examples/mvp-case-example.json",
           "mvp-case-example.json", "copy of the module's generated example (scripts/make_examples.py)", "x")
mod.photo_variants(made, work)

index_path = mod.OUT / "fixtures.json"
index = json.loads(index_path.read_text(encoding="utf-8"))
by_file = {e["file"]: e for e in index["files"]}
for m in made:
    e = by_file[m["file"]]
    shutil.copyfile(out / m["file"], mod.OUT / m["file"])
    print(m["file"], e["sha256"][:12], "->", m["sha256"][:12])
    e["sha256"] = m["sha256"]
index_path.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
