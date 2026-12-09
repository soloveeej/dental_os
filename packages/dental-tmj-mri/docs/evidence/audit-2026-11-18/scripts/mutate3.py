"""Audit harness, third run: deliberate breaks of the main built controls of hazards H1, H2 and H8
(joint-level aggregation, opening adequacy, stuck disc). Same method as mutate.py: one safeguard
at a time in a scratch copy, test suite with -x, file restored with `git checkout`."""
import json, subprocess, sys, time, pathlib

ROOT = pathlib.Path("/home/claude/audit/mut")
PKG = ROOT / "packages/dental-tmj-mri"
SRC = PKG / "src/tmjmri"
PY = "/home/claude/audit/venv311/bin/python"
ENV = {"PYTHONPATH": f"{PKG}/src", "PATH": "/home/claude/audit/venv311/bin:/usr/local/bin:/usr/bin:/bin", "HOME": "/root"}

M = [
 ("H62", "rules/aggregate.py", "    if not set(THIRDS) <= covered:", "    if False:",
  "H1: joint 'normal' needs a normal slice in each third of the joint"),
 ("H63", "rules/aggregate.py", "    worst = min((c for _, c in identified), key=order.index)", "    worst = max((c for _, c in identified), key=order.index)",
  "H1: disc position is the worst case across slices"),
 ("H64", "rules/aggregate.py", "    return min(votes, key=order.index)", "    return max(votes, key=order.index)",
  "H8: reduction is the worst case across displaced slices"),
 ("H65", "rules/criteria.py", '    return "yes" if translation_mm >= rules.param("translation_min_mm") else "no"', '    return "yes"',
  "H2: a series below translation_min_mm is not taken as open"),
 ("H66", "rules/criteria.py", '    return ("no" if disc_shift_mm < minimum else "yes"), []', '    return "yes", []',
  "H8: a disc that does not move (stuck) is detected"),
]

only = set(sys.argv[1:])
results = []
for mid, rel, old, new, what in M:
    if only and mid not in only:
        continue
    path = SRC / rel
    text = path.read_text(encoding="utf-8")
    n = text.count(old)
    if n != 1:
        results.append({"id": mid, "file": rel, "what": what, "status": f"NOT APPLIED (old string occurs {n} times)"})
        print(json.dumps(results[-1]), flush=True)
        continue
    path.write_text(text.replace(old, new), encoding="utf-8")
    t0 = time.time()
    try:
        res = subprocess.run([PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "--no-header", "-o", "addopts="],
                             cwd=PKG, env=ENV, capture_output=True, text=True, timeout=420)
        out = res.stdout
        failed = [l for l in out.splitlines() if l.startswith(("FAILED", "ERROR"))]
        tail = out.strip().splitlines()[-1] if out.strip() else ""
        status = "CAUGHT" if res.returncode != 0 else "NOT CAUGHT"
    except subprocess.TimeoutExpired:
        failed, tail, status = [], "timeout", "TIMEOUT"
    finally:
        subprocess.run(["git", "-C", str(ROOT), "checkout", "--", str(path)], check=True)
    results.append({"id": mid, "file": rel, "what": what, "status": status, "first_failure": failed[:1], "summary": tail,
                    "seconds": round(time.time() - t0)})
    print(json.dumps(results[-1]), flush=True)
dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--short"], capture_output=True, text=True).stdout.strip()
print("DONE", len(results), "| caught:", sum(r["status"] == "CAUGHT" for r in results), "| not caught:",
      sum(r["status"] == "NOT CAUGHT" for r in results), "| tree clean:", not dirty, flush=True)
