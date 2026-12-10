"""Totals of a per-file pytest log (files.sh / root_tests.sh): files, passed, failed, skipped, deselected, errors and
the tests' own time (the "in Ns" of each summary).  usage: sum_log.py <log> [<log> ...]

A file run more than once in the log counts once, by its LAST line.  The first line of a log names the state of the
tree it belongs to; it is printed, so two logs of two states are not added up by mistake.
Exit status: 0 every log is finished (its last line is DONE ...) and names no failed file; 1 a file failed (rc other
than 0, or 5 = nothing selected); 2 a log has no DONE line - the run was cut off, and a cut-off run is not a pass -
or no log was named."""
import re
import sys

if len(sys.argv) < 2:
    print(__doc__)
    sys.exit(2)
status = 0
for path in sys.argv[1:]:
    lines = [line.rstrip("\n") for line in open(path, encoding="utf-8") if line.strip()]
    tree = lines[0][2:] if lines and lines[0].startswith("# tree ") else "no tree line"
    last = {}
    for line in lines:
        if " rc=" in line and not line.startswith("#"):
            last[line.split(" rc=", 1)[0]] = line
    tot = {"passed": 0, "failed": 0, "skipped": 0, "deselected": 0, "error": 0, "errors": 0}
    secs, bad = 0.0, []
    for name, line in last.items():
        rest = line.split(" rc=", 1)[1]
        if not rest.startswith("0 ") and not rest.startswith("5 "):
            bad.append(name)
        summary = line.split("::", 1)[1] if "::" in line else ""
        for n, w in re.findall(r"(\d+) (passed|failed|skipped|deselected|errors?)", summary):
            tot[w] += int(n)
        m = re.search(r" in ([0-9.]+)s", summary)
        if m:
            secs += float(m.group(1))
    finished = bool(lines) and lines[-1].startswith("DONE ")
    print(path, f"[{tree}]", f"files={len(last)}", {k: v for k, v in tot.items() if v}, f"test time {secs / 60:.1f} min",
          "bad:", bad, "" if finished else "NOT FINISHED: no DONE line - run the same command again")
    status = max(status, 1 if bad else 0, 0 if finished else 2)
sys.exit(status)
