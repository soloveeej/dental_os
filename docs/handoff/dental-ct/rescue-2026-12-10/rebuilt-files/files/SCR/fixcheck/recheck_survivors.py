"""The re-checker's 10 surviving mutants again, against the tests added for them (its own mutant definitions, from
recheck-age/work/mutants.py; the repository is never modified).  Usage: python3 -I recheck_survivors.py <out.json>"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/recheck-age/work")
import mutants as MU  # noqa: E402

T = MU.T
TESTS = [T + "test_age_rules.py", T + "test_anonymize.py::test_patient_characteristics"]
out = Path(sys.argv[1])
results = {}
by_id = {m[0]: m for m in MU.M}
for mid in ("C6b", "N5", "ME2", "PR4", "DE2", "DE4", "MI8", "DU1", "DU2", "DU3"):
    m = by_id[mid]
    r = MU.run(f"{mid}_again", m[1], m[2], m[3], tests=TESTS)
    results[mid] = r
    out.write_text(json.dumps(results, indent=1, ensure_ascii=False))
    status = "SURVIVED" if r.get("rc") == 0 else ("ERROR " + r["error"][:80] if "error" in r else
                                                  f"killed by {r['killed_by']}")
    print(f"{mid:5} {status:110.110} ({r.get('seconds')} s)", flush=True)
