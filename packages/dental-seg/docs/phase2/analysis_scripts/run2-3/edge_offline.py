"""Score the edge-case rows that run 2-3 judged before the crash (EC-24 and EC-25 complete) from the logs."""
import re
import sys

sys.path.insert(0, sys.argv[1])          # the repository's own src (trusted), not the archive
from dentalseg import edgesuite as es    # noqa: E402

LINE = re.compile(r"^(EC-\d+) (\S+) (\S+): (\S+)(?: - (.*))?$")
for log in sys.argv[2:]:
    rows = []
    for line in open(log, encoding="utf-8"):
        m = LINE.match(line.strip())
        if m:
            rows.append({"ec": m[1], "kind": m[2], "case_id": m[3], "outcome": m[4], "detail": m[5] or ""})
    print(log.rsplit("/", 1)[-1])
    for s in es.score(rows):
        print(f"  {s['ec']}: n {s['n']}, pass {s['pass']}, flagged {s['fail_flagged']}, silent {s['fail_silent']} "
              f"(n_min {s['n_min']}, k_silent {s['k_silent']}, k_any {s['k_any']}) -> {s['status']}")
