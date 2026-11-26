"""Reviewer's P2-02 run: tests/test_predict_slabs.py at the tip and under the reviewer's own mutants (torch borrowed from
the system site-packages by the session's torch_pytest.sh; the copy's src is the one imported).  Usage: <out dir>"""
import json, os, shutil, subprocess, sys
from pathlib import Path
SRC = Path("/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck/trees/42d8290/packages/dental-ct")
RUN = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/runs/torch_pytest.sh"
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
F = "src/dentalct/predict.py"
M = [("BASE", None, None, "the tip as it is"),
     ("S1", "        a, b = max(0, s0 - margin), min(Z, e0 + margin)", "        a, b = s0, min(Z, e0 + margin)",
      "context only after the kept part (none before)"),
     ("S2", '    margin = max(1, patch0 // int(slabs["context_patch_divisor"]))',
      '    margin = max(1, patch0 // (2 * int(slabs["context_patch_divisor"])))', "half the context"),
     ("S3", "        e0 = min(Z, s0 + core)", "        e0 = min(Z - 1, s0 + core)", "the last slice never written"),
     ("S4", '    margin = max(1, patch0 // int(slabs["context_patch_divisor"]))',
      '    margin = max(1, patch0 // int(slabs["context_patch_divisor"])) + 1', "one more slice of context (harmless)"),
     ("S5", '    margin = max(1, patch0 // int(slabs["context_patch_divisor"]))',
      '    margin = min(2, max(1, patch0 // int(slabs["context_patch_divisor"])))',
      "the context capped at 2 slices (32 for a 128 patch in real use)")]
OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "slabs.jsonl"
ONLY = set(sys.argv[2:])
for mid, a, b, why in M:
    if ONLY and mid not in ONLY:
        continue
    d = OUT / mid
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests", "configs"):
        shutil.copytree(SRC / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    if a is not None:
        p = d / F
        s = p.read_text(encoding="utf-8")
        assert s.count(a) == 1, mid
        p.write_text(s.replace(a, b), encoding="utf-8")
    r = subprocess.run(["flock", LOCK] + ["timeout", "900", "nice", "-n", "10", RUN, str(d), "tests/test_predict_slabs.py",
                        "-q", "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "-p", "no:logging",
                        "--tb=line", f"--basetemp={d}/tmp"], capture_output=True, text=True)
    lines = [l for l in r.stdout.strip().splitlines() if l.strip()]
    res = "killed" if r.returncode == 1 else ("survived" if r.returncode == 0 else f"rc={r.returncode}")
    rec = {"id": mid, "why": why, "result": res, "rc": r.returncode, "head": lines[:1], "tail": lines[-4:]}
    with open(log, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(mid, res, lines[-1:] if lines else r.stderr[-300:], flush=True)
    shutil.rmtree(d)
