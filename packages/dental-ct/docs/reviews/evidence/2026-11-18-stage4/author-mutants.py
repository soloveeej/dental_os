"""Author mutants for the stage-4 fixes (dental-ct audit of 17.11.2026): one exact change per mutant on a copy of the
package; the named tests run under the shared lock.  OUT must be an absolute path (PYTHONPATH is built from it)."""
import json, os, shutil, subprocess, sys
from pathlib import Path

PKG = Path("/home/claude/wt_s3/packages/dental-ct")
OUT = Path(sys.argv[1]).resolve()
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
PY = "/home/claude/dental_os/.venv/bin/python"
T = "tests/test_audit_17_11_outputs.py"
P112 = "tests/test_audit_17_11.py::test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner"
BLOCK = "tests/test_dentition.py::test_block_leaves_no_tooth_number_anywhere"
PV, ME, PL, PR, FU, CL, RE = ("src/dentalct/provenance.py", "src/dentalct/mesh.py", "src/dentalct/analysis/pipeline.py",
                              "src/dentalct/predict.py", "src/dentalct/fusion.py", "src/dentalct/cli.py",
                              "src/dentalct/report.py")
M = [
 # the reviewer's survivors, made again on the fixed code
 ("M04", PV, 'missing += [f"validation.{k}" for k in VALIDATION if k not in val] + [', 'missing += [] + [', [T]),
 ("M05", PV, "if k in val and (type(val[k]) is not type(v) or val[k] != v)]",
  'if k in val and k != "uncertainty_intervals" and (type(val[k]) is not type(v) or val[k] != v)]', [T]),
 ("M06", PV, '    "uncertainty_intervals": False,', '    "uncertainty_intervals": True,', [T]),
 ("M10", PL, "    if qa.get(\"numbering_checks\") and not is_blocked(result):\n        out[\"numbering_checks\"]",
  "    if False:\n        out[\"numbering_checks\"]", [T, P112]),
 ("M18", RE, "    H.append(VALIDATION_HTML)\n    H += _airway_html(", "    H += _airway_html(", [T, BLOCK]),
 ("M19", ME, "NO_SURFACE = frozenset({L.CANAL_LEFT, L.CANAL_RIGHT, L.CANAL_UNSIDED,", "NO_SURFACE = frozenset({L.CANAL_LEFT, L.CANAL_RIGHT,", [T]),
 ("M20", ME, "                        L.LINGUAL_CANAL, L.MENTAL_FORAMEN, L.NASOPALATINE_CANAL})",
  "                        L.MENTAL_FORAMEN, L.NASOPALATINE_CANAL})", [T]),
 ("M21", ME, "NO_SURFACE = frozenset({L.CANAL_LEFT, L.CANAL_RIGHT, L.CANAL_UNSIDED, L.INCISIVE_CANAL_LEFT, L.INCISIVE_CANAL_RIGHT,\n                        L.LINGUAL_CANAL, L.MENTAL_FORAMEN, L.NASOPALATINE_CANAL})",
  "NO_SURFACE = frozenset({L.CANAL_LEFT, L.CANAL_RIGHT, L.CANAL_UNSIDED,\n                        L.LINGUAL_CANAL, L.MENTAL_FORAMEN})", [T]),
 ("M27", CL, "    if present & set(L.UNNUMBERED_TEETH):\n        # a canal without a side",
  "    if present & (set(L.UNNUMBERED_TEETH) | {L.CANAL_UNSIDED}):\n        # a canal without a side", [T]),
 # the fixes of this round
 ("C1a", ME, "        elif v in CANALS_IN:\n            m = bone_with_canals(arr, v, lbl_img.GetSpacing()[::-1])\n", "", [T]),
 ("C1b", ME, "    R = float(ndimage.distance_transform_edt(c, sampling=sp).max()) + float(sp.max())",
  "    R = float(sp.max())", [T]),
 ("C1c", ME, "    out = m.copy()\n    out[box] |= c[box] & closed", "    out = m.copy()\n    out[box] |= c[box]", [T]),
 ("M1", PR, '        info["qa"] = {**(info.get("qa") or {}),\n', '        info["qa"] = {**({}),\n', [T]),
 ("M2", FU, '               "qa": planner_qa(analysis),', '', [T]),
 ("M3", PL, "    if qa.get(\"numbering_checks\") and not is_blocked(result):", "    if qa.get(\"numbering_checks\"):", [T]),
 ("M4a", PV, "if k in val and (type(val[k]) is not type(v) or val[k] != v)]", "if k in val and val[k] != v]", [T]),
 ("M4b", PV, '    missing += [f"validation.{k} (not of v0)" for k in sorted(set(val) - set(VALIDATION))]\n', '', [T]),
 ("M4c", PV, '    if val is not None and not isinstance(val, dict):\n        val = {}\n        missing.append("validation (not an object)")\n', '', [T]),
 ("M5a", ME, "and old.is_file() and _written_by_dentalct(old):", "and old.is_file():", [T]),
 ("M5b", ME, "        if not folder.is_symlink() and not old.is_symlink() and old.is_file()", "        if not old.is_symlink() and old.is_file()", [T]),
]
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
done = {json.loads(l)["id"] for l in log.read_text().splitlines()} if log.exists() else set()
for mid, f, a, b, tests in M:
    if mid in done:
        continue
    d = OUT / mid
    if d.exists():
        shutil.rmtree(d)
    for sub in ("src", "scripts", "tests", "configs", "docs", "tools"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub)
    p = d / f
    s = p.read_text(encoding="utf-8")
    n = s.count(a)
    if n != 1:
        raise SystemExit(f"{mid}: anchor found {n} times")
    p.write_text(s.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    r = subprocess.run(["flock", LOCK, "timeout", "1500", "nice", "-n", "10", PY, "-m", "pytest", *tests, "-q", "-x",
                        "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "-m", "not slow", "-p",
                        "no:logging", "--tb=line"], cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    last = (lines or [""])[-1]
    where = next((x for x in lines if x.startswith(("/", "tests/", "E "))), "")
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last, "where": where[:200]}) + "\n")
    print(mid, res, last, flush=True)
    shutil.rmtree(d)
