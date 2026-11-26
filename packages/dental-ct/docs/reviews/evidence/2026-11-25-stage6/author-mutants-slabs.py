"""P2-02 mutants: the slabs' context and stitching; each must fail tests/test_predict_slabs.py (torch borrowed)."""
import json, shutil, subprocess, sys
from pathlib import Path
PKG = Path("/home/claude/wt_s6/packages/dental-ct")
OUT = Path(sys.argv[1]).resolve()
RUN = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/runs/torch_pytest.sh"
F = "src/dentalct/predict.py"
M = [("K0", "    # beyond the budget only if it must", "    # beyond the budget, only if it must"),
     ("Z0", "        a, b = max(0, s0 - margin), min(Z, e0 + margin)", "        a, b = s0, e0"),
     ("Z1", "        a, b = max(0, s0 - margin), min(Z, e0 + margin)", "        a, b = max(0, s0 - margin), e0"),
     ("Z2", '    margin = max(1, patch0 // int(slabs["context_patch_divisor"]))', "    margin = 1"),
     ("Z3", "        out[s0:e0] = idx[s0 - a:e0 - a]", "        out[s0:e0] = idx[:e0 - s0]"),
     ("Z4", "    starts = list(range(0, Z, core))", "    starts = list(range(0, Z, core + 1))")]
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
done = {json.loads(l)["id"] for l in log.read_text().splitlines()} if log.exists() else set()
for mid, a, b in M:
    if mid in done:
        continue
    d = OUT / mid
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests", "configs"):
        shutil.copytree(PKG / sub, d / sub)
    p = d / F
    s = p.read_text(encoding="utf-8")
    assert s.count(a) == 1, mid
    p.write_text(s.replace(a, b), encoding="utf-8")
    r = subprocess.run([RUN, str(d), "tests/test_predict_slabs.py", "-q", "-x", "-p", "no:cacheprovider", "-o",
                        "addopts=", "-W", "ignore", "-p", "no:logging", "--tb=line"], capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last}) + "\n")
    print(mid, res, last, flush=True)
    shutil.rmtree(d)
