"""Author mutants for stage 6 of the dental-ct audit of 17.11.2026 (P1-11, P2-03, P2-05, P2-09, P3-04): one exact
change per copy of the package (src, scripts, tests, configs, docs, tools, pyproject.toml); the named tests run under
the shared lock.  ``new = None`` deletes the file.  --check: only verify that every anchor occurs once."""
import json, os, shutil, subprocess, sys
from pathlib import Path

PKG = Path("/home/claude/wt_s6/packages/dental-ct")
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
PY = "/home/claude/dental_os/.venv/bin/python"
V = "tests/test_v0_fixes.py::"
TN = ["tests/test_numbers_registered.py"]
TV = [V + "test_no_unregistered_numbers_in_the_analysis_code", V + "test_no_unregistered_integer_argument_in_the_analysis_code",
      V + "test_no_number_in_a_comparison"]
TVV = ["tests/test_audit_17_11_verdicts.py", V + "test_check_config_passes_on_the_package_configuration"]
TM = ["tests/test_metamorphic.py"]
TT = ["tests/test_traceability.py"]
TP = ["tests/test_packaging.py"]
CSV2 = (PKG / "docs/ct-analysis/traceability-state.csv").read_text(encoding="utf-8").splitlines(keepends=True)[1]
M = [
 ("K0", "src/dentalct/params.py", "# sha256 of the start values this release ships", "# sha256 of the start values this release ships ", TN),
 # P1-11: the number rules
 ("N1", "src/dentalct/postprocess.py", '    other_min = float(P["postprocess_island_min_mm3"]["other"])', "    other_min = 300.0", TN),
 ("N2", "src/dentalct/predict.py", "from . import labels as L\n", "from . import labels as L\n\nMARGIN_MM = 4\n", TN),
 ("N3", "src/dentalct/postprocess.py", 'max_points=int(P["postprocess_sampling"]["arch_points"]))', "max_points=4000)", TN),
 ("N4", "src/dentalct/preprocess.py", "def _centroid(lbl: np.ndarray, values, img: sitk.Image, max_points: int):",
  "def _centroid(lbl: np.ndarray, values, img: sitk.Image, max_points: int = 20000):", TN),
 ("N5", "src/dentalct/fusion.py", '        if ok.sum() < reg["icp_min_pairs"]:', "        if ok.sum() < 20:  # numeric", TV),
 ("N6", "src/dentalct/analysis/context.py", "            inner = ndimage.binary_erosion(bone, iterations=peel)",
  "            inner = ndimage.binary_erosion(bone, iterations=2)", TV),
 ("N7", "src/dentalct/geometry.py", "from .io import zyx_to_world\n", "from .io import zyx_to_world\n\nTYPICAL_MD = {11: 8.5}\n", TN),
 ("N8", "src/dentalct/fusion.py", '    iters = int(reg["icp_iterations"]) if iters is None else iters',
  "    iters = 40 if iters is None else iters", TN + TV),            # a positional integer: outside the rule
 # P2-09
 ("V1", "src/dentalct/params.py", '(op == "<" and float(P[n]) == float(floor))', "False", TVV),
 ("V2", "src/dentalct/params.py", "            (errors if P.param(n).approved else warnings).append(text)",
  "            warnings.append(text)", TVV),
 ("V3", "src/dentalct/params.py", '"canal_contact_mm": "<=", ', "", TVV),
 ("V4", "src/dentalct/params.py", 'RESOLVED_VERDICTS = {"thin_bone_flag_mm": "<",', 'RESOLVED_VERDICTS = {"thin_bone_flag_mm": "<=",', TVV),
 ("V5", "src/dentalct/analysis/bone.py", 'if x is not None and x < P["thin_bone_flag_mm"]:',
  'if x is not None and x <= P["thin_bone_flag_mm"]:', TVV),
 # P2-03
 ("X1", "src/dentalct/analysis/structures.py", '            sign = 1.0 if side == "left" else -1.0  # numeric: sign',
  "            sign = 1.0  # numeric: sign", TM),
 ("X2", "src/dentalct/analysis/bone.py", "    ia, ib = crown_surface(a, fa), crown_surface(b, fb)",
  "    ia, ib = crown_surface(a, fa), np.argwhere(sub == fb)", TM),
 ("X3", "src/dentalct/analysis/teeth.py", "    ends = [x + y for (x, y), e in zip(pairs, exact) if e == gap]",
  "    ends = [x + y for (x, y), e in zip(pairs, exact) if e == gap][:1]", TM),
 ("X4", "src/dentalct/analysis/structures.py",
  '    out = {"structure": name, "closest_point": R[d_root == nearest].mean(0).round(2).tolist()}',
  '    out = {"structure": name, "closest_point": R[int(np.argmin(d_root))].round(2).tolist()}', TM),
 ("X5", "src/dentalct/analysis/teeth.py",
  '    h = float((p - 0.5 * (np.array(a["apex"]) + np.array(b["apex"]))) @ axis)  # numeric: the apices\' mean',
  '    h = float((p - np.array(a["apex"])) @ np.array(a["axis"]))', TM),
 # P2-05
 ("T1", "scripts/traceability.py", '"state": "test" if t else "code" if s else "none"', '"state": "test" if t or s else "none"', TT),
 ("T2", "docs/ct-analysis/traceability-state.csv", CSV2, "", TT),
 # P3-04
 ("K1", "pyproject.toml", '"share/dental-ct/configs/devices" = ["configs/devices/*.yaml"]\n', "", TP),
 ("K2", "src/dentalct/params.py", '    for c in (os.environ.get("DENTALCT_CONFIG"), SOURCE_TREE, INSTALLED):',
  '    for c in (os.environ.get("DENTALCT_CONFIG"), SOURCE_TREE, INSTALLED, Path.cwd() / "configs"):', TP),
 ("K3", "src/dentalct/params.py", 'INSTALLED = Path(sys.prefix) / "share" / "dental-ct" / "configs"',
  'INSTALLED = Path(sys.prefix) / "share" / "dentalct" / "configs"', TP),
 ("K4", "src/dentalct/__init__.py", None, None, TP),
]


def copy(d: Path) -> None:
    for sub in ("src", "scripts", "tests", "configs", "docs", "tools"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(PKG / "pyproject.toml", d / "pyproject.toml")


if "--check" in sys.argv:
    bad = [(mid, (PKG / f).read_text(encoding="utf-8").count(a)) for mid, f, a, b, _ in M if a is not None
           and (PKG / f).read_text(encoding="utf-8").count(a) != 1]
    print("anchors not found once:", bad or "none")
    sys.exit(1 if bad else 0)
OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
done = {json.loads(x)["id"] for x in log.read_text().splitlines()} if log.exists() else set()
for mid, f, a, b, tests in M:
    if mid in done:
        continue
    d = OUT / mid
    shutil.rmtree(d, ignore_errors=True)
    copy(d)
    p = d / f
    if a is None:
        p.unlink()
    else:
        s = p.read_text(encoding="utf-8")
        assert s.count(a) == 1, mid
        p.write_text(s.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    # the light tests (AST passes, the registry, packaging, the table) need no lock; the phantom's analysis does
    heavy = any("metamorphic" in t for t in tests)
    r = subprocess.run([*(["flock", LOCK] if heavy else []), "timeout", "1500", "nice", "-n", "10", PY, "-m", "pytest", *tests, "-q", "-x",
                        "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "-m", "not slow", "-p",
                        "no:logging", "--tb=line"], cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    last = (lines or [""])[-1]
    where = next((x for x in lines if x.startswith(("/", "E "))), "")
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last, "where": where[:220]}) + "\n")
    print(mid, res, last, flush=True)
    shutil.rmtree(d)
