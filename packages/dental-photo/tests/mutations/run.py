"""Switch the safety rules off one by one and run the test suite (audit 17.11.2026, P1-14; rule 9.5).

    .venv/bin/python tests/mutations/run.py                  # every entry of catalog.py, 2 workers
    .venv/bin/python tests/mutations/run.py --only C3,E4 -j 1
    .venv/bin/python tests/mutations/run.py --out breaks.json

Each break is applied to a fresh temporary copy of the package (the working tree is never modified); the
suite runs there with `-x` and that copy first on PYTHONPATH. Expected: every break is caught, except the
entries marked `redundant`, which must be caught together with their pair (catalog.COMBINATIONS).
`tests/test_mutation_catalog.py` is left out of these runs: it fails on any change of a catalogued line and
would catch every break for the wrong reason; so are the timing tests (TIMING_TESTS), which fail under the load of
parallel runs. Exit code 1 when an expectation fails.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PKG = Path(__file__).resolve().parents[2]
IGNORE = shutil.ignore_patterns(".venv", "__pycache__", ".pytest_cache", "*.egg-info", "data", "demo-output*")
_spec = importlib.util.spec_from_file_location("mutation_catalog", Path(__file__).with_name("catalog.py"))
CATALOG = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CATALOG)
BY_ID = {m[0]: m for m in CATALOG.MUT}
# Tests that measure speed, not a rule: under the load of parallel runs they fail on their own and would count a
# break as caught for the wrong reason.
TIMING_TESTS = ("tests/stl/test_stl_occlusion.py::test_runtime_for_150k_vertex_meshes",)


def _env(work: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PHOTOANALYSIS_")}
    env.update(PYTHONPATH=str(work / "src"), PYTHONDONTWRITEBYTECODE="1")
    return env


def _run(python: str, ids: tuple[str, ...], tmp_root: Path) -> dict:
    work = Path(tempfile.mkdtemp(dir=tmp_root)) / "pkg"
    shutil.copytree(PKG, work, ignore=IGNORE)
    try:
        probe = subprocess.run([python, "-c", "import photoanalysis; print(photoanalysis.__file__)"], cwd=work,
                               env=_env(work), capture_output=True, text=True)
        if not probe.stdout.strip().startswith(str(work)):
            return {"ids": ids, "status": "ERROR", "detail": "the copy is not the imported package"}
        for mid in ids:
            _, rel, old, new = BY_ID[mid][:4]
            path = work / rel
            text = path.read_text(encoding="utf-8")
            if text.count(old) != 1:
                return {"ids": ids, "status": "NOT APPLIED", "detail": f"{mid}: {text.count(old)} matches"}
            path.write_text(text.replace(old, new), encoding="utf-8")
        t0 = time.time()
        # fast directories first: a caught break stops at its first failing test (-x)
        order = [d for d in ("tests/unit", "tests/contract", "tests/stl", "tests/evaluation", "tests/integration",
                             "tests/api") if (work / d).is_dir()]
        r = subprocess.run([python, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "-o", "addopts=",
                            "--ignore=tests/test_mutation_catalog.py", *(f"--deselect={t}" for t in TIMING_TESTS),
                            "-rf", "--no-header", *order],
                           cwd=work, env=_env(work), capture_output=True, text=True, timeout=1800)
        out = (r.stdout + r.stderr).splitlines()
        failed = [x for x in out if x.startswith(("FAILED", "ERROR"))]
        return {"ids": ids, "status": "caught" if r.returncode != 0 else "NOT CAUGHT",
                "detail": (failed[0][:160] if failed else (out[-1][:160] if out else "")), "seconds": round(time.time() - t0)}
    finally:
        shutil.rmtree(work.parent, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", help="comma-separated ids")
    ap.add_argument("-j", "--jobs", type=int, default=2)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--out", help="JSON file for the results")
    a = ap.parse_args(argv)
    ids = [i for i in (a.only.split(",") if a.only else BY_ID)]
    unknown = [i for i in ids if i not in BY_ID]
    if unknown:
        ap.error(f"unknown ids: {unknown}")
    jobs = [(i,) for i in ids] + ([] if a.only else [tuple(c) for c in CATALOG.COMBINATIONS])
    tmp_root = Path(tempfile.mkdtemp(prefix="photo-breaks-"))
    results = []
    try:
        with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as pool:
            for res in pool.map(lambda j: _run(a.python, j, tmp_root), jobs):
                key = "+".join(res["ids"])
                redundant = len(res["ids"]) == 1 and len(BY_ID[res["ids"][0]]) == 6
                res["expected"] = "not caught (redundant)" if redundant else "caught"
                res["ok"] = res["status"] == "caught" or (redundant and res["status"] == "NOT CAUGHT")
                results.append(res)
                print(json.dumps({"id": key, "status": res["status"], "ok": res["ok"], "detail": res["detail"]},
                                 ensure_ascii=False), flush=True)
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
    bad = [r for r in results if not r["ok"]]
    summary = {"total": len(results), "caught": sum(r["status"] == "caught" for r in results),
               "not_caught": sum(r["status"] == "NOT CAUGHT" for r in results),
               "redundant_as_expected": sum(r["ok"] and r["status"] == "NOT CAUGHT" for r in results),
               "failed_expectations": ["+".join(r["ids"]) for r in bad]}
    print("SUMMARY " + json.dumps(summary, ensure_ascii=False), flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=1) + "\n",
                               encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
