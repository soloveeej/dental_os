"""Totals of a per-file pytest log (files.sh / root_tests.sh): files, passed, failed, skipped, deselected, errors and
the tests' own time (the "in Ns" of each summary).  usage: sum_log.py <log> [<log> ...]

Exit status: 0 every log is finished (its last line is DONE ...) and names no failed file; 1 a file failed (rc other
than 0, or 5 = nothing selected); 2 a log has no DONE line - the run was cut off, and a cut-off run is not a pass."""
import re
import sys

status = 0
for path in sys.argv[1:]:
    tot = {"passed": 0, "failed": 0, "skipped": 0, "deselected": 0, "error": 0, "errors": 0}
    secs, files, bad = 0.0, 0, []
    lines = [line for line in open(path, encoding="utf-8") if line.strip()]
    for line in lines:
        if " rc=" not in line:
            continue
        files += 1
        name, rest = line.split(" rc=", 1)
        if not rest.startswith("0 ") and not rest.startswith("5 "):
            bad.append(name)
        summary = line.split("::", 1)[1] if "::" in line else ""
        for n, w in re.findall(r"(\d+) (passed|failed|skipped|deselected|errors?)", summary):
            tot[w] += int(n)
        m = re.search(r" in ([0-9.]+)s", summary)
        if m:
            secs += float(m.group(1))
    finished = bool(lines) and lines[-1].startswith("DONE ")
    print(path, f"files={files}", {k: v for k, v in tot.items() if v}, f"test time {secs / 60:.1f} min", "bad:", bad,
          "" if finished else "NOT FINISHED: no DONE line - run the same command again")
    status = max(status, 1 if bad else 0, 0 if finished else 2)
sys.exit(status)
