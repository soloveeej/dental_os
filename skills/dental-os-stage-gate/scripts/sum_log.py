"""Totals of a per-file pytest log (files.sh / root_tests.sh): files, passed, failed, skipped, deselected, errors and
the tests' own time (the "in Ns" of each summary).  usage: sum_log.py <log> [<log> ...]

A file run more than once in the log counts once, by its LAST line.  The first line of a log names the state of the
tree and the settings it belongs to; it is printed, so two logs of two states are not added up by mistake.
A log is finished when its last line is DONE, every file any call asked for ("# asked" lines) has a result line and
no "TREE CHANGED" line is in it.
Exit status: 0 every log is finished and names no failed file; 1 a file failed (rc other than 0, or 5 = nothing
selected; rc=0 without a summary line counts as failed - a run that printed no summary is not a pass); 2 a log is
not finished - the run was cut off or the tree changed under it, and neither is a pass - or a log cannot be read,
or no log was named."""
import re
import sys

if len(sys.argv) < 2:
    print(__doc__)
    sys.exit(2)
status = 0
for path in sys.argv[1:]:
    try:
        lines = [line.rstrip("\n") for line in open(path, encoding="utf-8") if line.strip()]
    except OSError as error:
        print(path, "NOT READ:", error.strerror, "- no log, no result")
        status = max(status, 2)
        continue
    tree = lines[0][2:] if lines and lines[0].startswith("# tree ") else "no tree line"
    last, asked, changed = {}, set(), False
    for line in lines:
        if line.startswith("# asked ") and ": " in line:
            asked.update(line.split(": ", 1)[1].split())
        elif line.startswith("TREE CHANGED"):
            changed = True
        elif " rc=" in line and not line.startswith("#"):
            last[line.split(" rc=", 1)[0]] = line
    tot = {"passed": 0, "failed": 0, "skipped": 0, "deselected": 0, "error": 0, "errors": 0}
    secs, bad = 0.0, []
    for name, line in last.items():
        rest = line.split(" rc=", 1)[1]
        summary = line.split("::", 1)[1] if "::" in line else ""
        if not (rest.startswith("5 ") or (rest.startswith("0 ") and summary.strip())):
            bad.append(name)
        for n, w in re.findall(r"(\d+) (passed|failed|skipped|deselected|errors?)", summary):
            tot[w] += int(n)
        m = re.search(r" in ([0-9.]+)s", summary)
        if m:
            secs += float(m.group(1))
    missing = sorted(asked - set(last))
    note = ""
    if changed:
        note = "TREE CHANGED during the run: the log does not describe one state - run again into a new log"
    elif not lines or not lines[-1].startswith("DONE "):
        note = "NOT FINISHED: no DONE line - run the same command again"
    elif missing:
        note = f"NOT FINISHED: {len(missing)} asked files have no result ({', '.join(missing[:3])} ...) - run that call again"
    print(path, f"[{tree}]", f"files={len(last)}", {k: v for k, v in tot.items() if v}, f"test time {secs / 60:.1f} min",
          "bad:", bad, note)
    status = max(status, 1 if bad else 0, 2 if note else 0)
sys.exit(status)
