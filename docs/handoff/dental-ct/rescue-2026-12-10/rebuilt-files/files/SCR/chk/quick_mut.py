"""Quick mutants for the recheck fixes: copy the package, apply one edit, run the named tests (never the repo)."""
import shutil, subprocess, sys
from pathlib import Path
SRC = Path("/home/claude/dental_os/packages/dental-ct")
WORK = Path(sys.argv[1])
MUT = {
 "R2_old_digest": ("src/dentalct/provenance.py",
    "    for v in (img.GetSpacing(), img.GetOrigin()):\n        h.update((np.asarray(v, dtype=np.float32) + np.float32(0.0)).tobytes())\n",
    "    for v in (img.GetSpacing(), img.GetOrigin()):\n        h.update((np.asarray(v, dtype=np.float64).round(5) + 0.0).tobytes())\n",
    "round_trip or run_path"),
 "R1_no_pin": ("src/dentalct/params.py",
    "        if pinned and start_values_digest(recs) != START_VALUES_SHA256:\n",
    "        if False:\n", "pinned"),
 "R5_no_converse": ("src/dentalct/params.py",
    "            if P.param(n).kind != expected:\n", "            if False:\n", "kind_is_bound"),
 "R3_no_borrow": ("src/dentalct/analysis/pipeline.py",
    "        why = [f\"dependency:frame_{j}\" for j in jaws] + P.pending(\"min_teeth_plane\")\n        for k in keys:\n",
    "        why = [f\"dependency:frame_{j}\" for j in jaws] + P.pending(\"min_teeth_plane\")\n        for k in ():\n",
    "borrowed"),
 "R7_dotted_nulls": ("src/dentalct/analysis/status.py",
    "    obj.setdefault(NA, {})\n    obj[NA][key] = _uniq(list(obj[NA].get(key, [])) + list(reasons))\n\n\ndef set_limited",
    "    obj[key] = None\n    obj.setdefault(NA, {})\n    obj[NA][key] = _uniq(list(obj[NA].get(key, [])) + list(reasons))\n\n\ndef set_limited",
    "tad_distance"),
}
for mid in sys.argv[2:]:
    rel, old, new, k = MUT[mid]
    dst = WORK / mid
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "docs"))
    p = dst / rel
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (mid, s.count(old))
    p.write_text(s.replace(old, new), encoding="utf-8")
    cmd = ["uv", "run", "--project", "/home/claude/dental_os", "--no-sync", "env", f"PYTHONPATH={dst / 'src'}",
           "python", "-m", "pytest", str(dst / "tests/test_v0_fixes.py"), "-q", "-p", "no:cacheprovider", "-o",
           "addopts=", "-k", k]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd="/home/claude/dental_os")
    last = [l for l in (r.stdout + r.stderr).splitlines() if " passed" in l or " failed" in l][-1:]
    print(mid, "KILLED" if r.returncode == 1 else "SURVIVED" if r.returncode == 0 else f"rc={r.returncode}", last, flush=True)
    shutil.rmtree(dst)
