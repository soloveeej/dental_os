"""Mutants of the stages 2-3 fixes after their third recheck (S-A, m-A, m-B, m-D, the chain's survivors S1c, S1e,
S1h / R13b) and the author's round-3 survivor B3: each must fail the tests named with it; the control must pass.  Each
pytest takes the shared lock itself:  python3 run.py <out dir> [ids...]"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path("/home/claude/wt_s2/packages/dental-ct")
PY = "/home/claude/dental_os/.venv/bin/python"
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
CLI, RE = "src/dentalct/cli.py", "src/dentalct/report.py"
R = "tests/test_audit_17_11_recheck.py::"
T_CHAIN = R + "test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering"
T_OTHER = R + "test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering"
T_COPY = R + "test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record"
T_DATES = R + "test_a_date_shaped_schema_or_version_is_left_out"
T_FUSIONNJ = R + "test_the_fusion_section_of_a_renumbered_map_without_its_journal_names_no_change"

M = [
    ("K0", CLI, "# renumberings the renumbered map had been through before it, newest first (second recheck of stages 2-3, S-1)",
     "# renumberings the renumbered map went through before it, newest first (second recheck of stages 2-3, S-1)",
     [T_DATES]),
    # S-A: the meshes with the numbers before a renumbering
    ("A1", CLI, "        if sum(remove_meshes(d, stem) for d in dict.fromkeys(",
     "        if 0 and sum(remove_meshes(d, stem) for d in dict.fromkeys(", [T_CHAIN]),
    ("A2", CLI, "                d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ())))):",
     "                d.resolve() for d in (out,))):", [T_OTHER]),
    # m-A: the journal in predict's folder
    ("A3", CLI, "    folders = (out.resolve(), analysed.parent) + ((Path(seg_dir).resolve(),) if seg_dir is not None else ())",
     "    folders = (out.resolve(), analysed.parent)", [T_COPY]),
    # m-B: one renumbering a folder
    ("B4", CLI, "    other = _other_renumbering_here(out, stem, labels_path, found)\n    if other:",
     "    other = _other_renumbering_here(out, stem, labels_path, found)\n    if False:", [T_OTHER]),
    ("B5", CLI, '    if doc.get("event_id") and doc["event_id"] != own:\n        return doc["event_id"]',
     '    if False:\n        return doc["event_id"]', [T_OTHER]),
    # no further renumbering of a map without its journal
    ("N1", CLI, '    if scans and confirm and found and found["how"] != "journal":', "    if False:", [T_COPY]),
    # m-D: no doctor's ID on the console
    ("D1", CLI, '            _log("[fusion] CBCT teeth renumbered from the scan, as the doctor confirmed (who: in "',
     '            _log(f"[fusion] CBCT teeth renumbered from the scan, as {by} confirmed (who: in "', [T_CHAIN]),
    # the chain's survivors of the third recheck
    ("S1c", CLI, '                          and k != "earlier"}, *[e for e in prior.get("earlier") or [] if isinstance(e, dict)]]',
     '                          and k != "earlier"}]', [T_CHAIN]),
    ("S1e", CLI, '            (seg_info or {}).get("superseded_by_event") in _chain_events({"earlier": renumbering.get("earlier")}):',
     '            (seg_info or {}).get("superseded_by_sha256") in {labels_sha, raw_sha}:', [T_CHAIN]),
    ("S1h", CLI, '    return {doc.get("event_id"), *(e.get("event_id") for e in earlier if isinstance(e, dict))} - {None}',
     '    return {doc.get("event_id")} - {None}', [T_CHAIN]),
    # the author's round-3 survivor
    ("B3", RE, '    if ren and ren.get("journal") == "not_found":', "    if False:", [T_FUSIONNJ]),
]

OUT = Path(sys.argv[1]).resolve()
ONLY = set(sys.argv[2:])
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
for mid, f, a, b, tests in M:
    if ONLY and mid not in ONLY:
        continue
    d = OUT / mid
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests", "configs", "scripts", "docs", "tools"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(PKG / "pyproject.toml", d / "pyproject.toml")
    p = d / f
    s = p.read_text(encoding="utf-8")
    assert s.count(a) == 1, (mid, s.count(a))
    p.write_text(s.replace(a, b), encoding="utf-8")
    cmd = ["flock", LOCK, PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W",
           "ignore", "-m", "not slow", "--tb=line", f"--basetemp={d}/tmp"]
    env = dict(os.environ, PYTHONPATH=f"{d / 'src'}:{d / 'tests'}", DENTALCT_CONFIG=str(d / "configs"),
               MALLOC_ARENA_MAX="2")
    r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines() or [""]
    failed = [x for x in lines if x.startswith("FAILED ")]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "file": f, "tests": " ".join(tests), "result": res, "summary": lines[-1],
                             "failed": failed[:6]}, ensure_ascii=False) + "\n")
    print(mid, res, lines[-1], flush=True)
    shutil.rmtree(d)
