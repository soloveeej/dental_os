"""Read files with the wording rule of dental-ct's package test, WITHOUT running or changing the test.

The test (packages/dental-ct/tests/test_data_transfer_texts.py) holds, for the texts of packages/dental-ct only, a
list of phrasings that move clinic data out of the clinic.  The handoff folder lies outside that package, so the
test does not read it.  This script borrows the test's `matches` to say which lifted files hold such phrasings -
they are quotes of the old plan and of audit findings - so that the manifest can warn the reader.

usage: <venv python> package_rule_reading.py <clone> <folder> [...]   -> path, number of phrasings; then totals
"""
import importlib.util, pathlib, sys

clone = pathlib.Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("ct_texts", clone / "packages/dental-ct/tests/test_data_transfer_texts.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
total_files = total = read = 0
for arg in sys.argv[2:]:
    root = pathlib.Path(arg)
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    for p in files:
        if p.suffix not in mod.SUFFIXES:
            continue
        read += 1
        found = mod.matches(p.read_text(encoding="utf-8", errors="replace"))
        if found:
            total_files += 1
            total += len(found)
            print(f"{len(found)}\t{p.relative_to(root) if root.is_dir() else p.name}")
print(f"# read {read} files with the suffixes the test reads; {total_files} hold {total} phrasings", file=sys.stderr)
