"""Totals of per-file test logs (files.sh format); a later log's line for a file replaces an earlier one.
usage: sum_runs.py <log> [<log> ...]   prints the files, the totals and the summed test time (minutes)."""
import re
import sys
from pathlib import Path

last = {}
for log in sys.argv[1:]:
    for line in Path(log).read_text(encoding="utf-8").splitlines():
        m = re.match(r"(\S+\.py) rc=(\d+) ", line)
        if m:
            last[m.group(1)] = (int(m.group(2)), line)
tot = {"passed": 0, "failed": 0, "skipped": 0, "deselected": 0, "error": 0, "xfailed": 0}
secs = 0.0
bad = []
for f, (rc, line) in sorted(last.items()):
    summary = line.split("::", 1)[1] if "::" in line else ""
    for k in tot:
        m = re.search(rf"(\d+) {k}", summary)
        tot[k] += int(m.group(1)) if m else 0
    m = re.search(r"in ([0-9.]+)s", summary)
    secs += float(m.group(1)) if m else 0.0
    if rc not in (0, 5):
        bad.append(line)
print(f"files {len(last)}; " + ", ".join(f"{v} {k}" for k, v in tot.items() if v) + f"; test time {secs / 60:.1f} min")
for line in bad:
    print("NOT PASSED:", line)
skips = [f for f, (rc, line) in sorted(last.items()) if "skipped" in line or "deselected" in line]
print("with skips/deselected:", ", ".join(Path(f).name for f in skips))
