"""Mutants of the fixes for the recheck of stages 2-3 (N1-N11), and the recheck's surviving mutants on the new code:
each must fail the tests named with it; the control must pass.

Each pytest takes the shared lock itself:  python3 run.py <out dir> [ids...]"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path("/home/claude/wt_s2/packages/dental-ct")
PY = "/home/claude/dental_os/.venv/bin/python"
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
FU, CLI, PR, RE = "src/dentalct/fusion.py", "src/dentalct/cli.py", "src/dentalct/predict.py", "src/dentalct/report.py"
PI, ST = "src/dentalct/analysis/pipeline.py", "src/dentalct/analysis/structures.py"
REC, A17 = "tests/test_audit_17_11_recheck.py", "tests/test_audit_17_11.py"


def rec(k):
    return [REC, "-k", k]


def a17(k):
    return [A17, "-k", k]


M = [
    ("K0", FU, "        # by its place on the command line, never its name or path",
     "        # by its place on the command line, not its name or path", rec("registered")),
    # N1: the tooth sets
    ("N1a", FU, '    if lacking and (out["state"] == "given_fits_better" or\n',
     '    if False and (out["state"] == "given_fits_better" or\n', rec("different_teeth")),
    ("N1b", FU, '    if lacking and (out["state"] == "given_fits_better" or\n',
     '    if lacking and (False or\n', rec("different_teeth")),
    ("N1c", FU, '                    (out["state"] == "mirrored_copy_fits_better" and not mirrored_export)):',
     "                    False):", rec("different_teeth")),
    ("N1d", FU, '                    (out["state"] == "mirrored_copy_fits_better" and not mirrored_export)):',
     '                    (out["state"] == "mirrored_copy_fits_better")):',
     [A17, "-k", "mirrored_scan_is_flagged", REC, "-k", "mirrored_scan_is_flagged or different_teeth"]),
    ("N1e", FU, "    cbct_set = {f for f, t in cbct_j.items() if not t.below_plane}",
     "    cbct_set = set(cbct_j)", rec("below_the_occlusal")),
    ("N1f", FU, 'below_plane=er.get("tip_below_plane_mm") is not None)', "below_plane=False)", rec("below_the_occlusal")),
    ("N1g", FU, "    lacking = sorted(g for g in cbct_set - scan_set if L.mirror_fdi(g) in scan_set)",
     "    lacking = sorted(cbct_set)", a17("says_when_it_cannot_tell")),
    # N2: an earlier renumbering
    ("N2a", CLI, "    if (ren_map.is_file() and ren_map.resolve() == analysed) or \\\n",
     "    if False or \\\n", rec("analysed_again")),
    ("N2b", CLI, '            (doc.get("labels_scan_numbering_sha256") in digests and doc.get("event_id")):',
     "            False:", rec("analysed_again")),
    ("N2c", CLI, "    gone, events = _remove_fusion_of_other_events(out, stem, None)",
     "    gone, events = [], set()", rec("later_analysis")),
    ("N2d", CLI, "    if lines and remove_meshes(out, stem):", "    if False:", rec("later_analysis")),
    ("N2e", CLI, '    if lines and unmark_superseded(seg_path, events | {doc.get("event_id")} - {None}, removed_map):',
     "    if False:", rec("later_analysis")),
    ("N2f", PR, "        if marked not in events:", "        if marked in events:", rec("later_analysis")),
    ("N2g", CLI, "    elif carried and not is_blocked(result):", "    elif False:", rec("analysed_again")),
    ("N2h", CLI, '    prov["inputs"]["labels_renumbered_from_scan"] = renumbered or carried is not None',
     '    prov["inputs"]["labels_renumbered_from_scan"] = renumbered', rec("analysed_again")),
    ("N2i", CLI, 'mark_superseded(labels_path, f"{stem}_labels_scan_numbering.nii.gz", renumbering["event_id"])',
     'mark_superseded(labels_path, f"{stem}_labels_scan_numbering.nii.gz")', rec("later_analysis")),
    ("N2j", CLI, '        gone, _ = _remove_fusion_of_other_events(out, stem, renumbering["event_id"])',
     "        gone = []", rec("later_analysis")),
    ("N2k", RE, "    if ren and not fusion:", "    if False:", rec("analysed_again")),
    ("N2l", CLI, '            record["labels_changed_since"] = True', "            pass", rec("analysed_again")),
    ("NJ3r", CLI, "        if f.is_file() and f.resolve() != analysed:", "        if f.is_file():",
     rec("analysed_again or later_analysis")),
    # N3, N4: dental-seg's flag
    ("N3a", CLI, '    return bool(h.get("possibly_mirrored")) or h.get("state") != "given_fits_better"',
     '    return h.get("state") != "given_fits_better"', rec("reaches_the_journal")),
    ("N4a", FU, "            if any(_seg_flags_jaw(e, jaw) for e in scan_inputs):",
     '            if any("seg_possibly_mirrored" in e["warnings"] and jaw in e.get("jaws", []) for e in scan_inputs):',
     rec("only_the_jaw")),
    ("N4b", FU, '        if info.get("jaw") is None and len(crown_jaws.get(d, ())) == 1:', "        if False:",
     rec("only_the_jaw")),
    ("N4c", FU, '                jaw=doc.get("jaw") if doc.get("jaw") in SEG_JAWS else None,', "                jaw=None,",
     rec("only_the_jaw")),
    # N5: schema, producer, version
    ("N5a", FU, 'SEG_SCHEMA = re.compile(r"^dental-seg/\\d{1,3}\\.\\d{1,3}$")',
     'SEG_SCHEMA = re.compile(r"^[A-Za-z0-9_.:/+-]{1,64}$")', rec("dental_seg_s_or_left_out")),
    ("N5b", FU, '    known = {"tool": tool if tool in SEG_PRODUCERS else None,',
     '    known = {"tool": tool if isinstance(tool, str) else None,', rec("dental_seg_s_or_left_out")),
    ("N5c", FU, 'SEG_VERSION = re.compile(r"^\\d{1,3}\\.\\d{1,3}(\\.\\d{1,3})?([-.]?(a|b|rc|dev|post|test)\\d{0,3})?$")',
     'SEG_VERSION = re.compile(r"^[A-Za-z0-9_.:/+-]{1,64}$")', rec("dental_seg_s_or_left_out")),
    # N6: a jaw without a registered scan
    ("N6a", FU, '            why = ["dependency:scan_registration"] if fj.get("error") else ["no_scan"]',
     '            why = ["no_scan"]', rec("registered")),
    ("N6b", FU, "            for g in sorted(t for t in cbct if L.jaw_of(t) == jaw):\n                if str(g) not in "
                "withheld:\n                    no_pair[g] = why\n            continue",
     "            continue", rec("registered")),
    # N8: predict's superseded map analysed elsewhere
    ("N8a", CLI, "            if sup:", "            if False:", rec("analysed_again")),
    # N9: the recheck's surviving mutants on the new code
    ("NS3", PI, '            (set(teeth) if any(c["kind"] == "jaws" for c in checks) else set())', "            set()",
     a17("reversed_arch_order")),
    ("NS4", PI, '            rels = [structures.get("sinus_canal", {}).get(f), (er.get(f) or {}).get("canal")]',
     '            rels = [structures.get("sinus_canal", {}).get(f)]', a17("wrong_side_is_not_measured")),
    ("NS6", ST, '                        missing = ("dependency:canal_side" if case.dist_to([L.CANAL_UNSIDED]) is not None',
     '                        missing = ("dependency:canal_side" if False', a17("canal_without_a_side")),
    ("NJ1", CLI,
     ('            write_json(out / f"{stem}_renumbering.json",\n'
      '                       {"schema_version": "ct_renumbering.v1", "study_id": sid.study_id, **renumbering,\n'
      '                        "confirmed_by": by, "software": {"name": "dental-ct", "version": PV.software_version()}})\n'
      '            write_image(new_labels, out / f"{stem}_labels_scan_numbering.nii.gz")\n'),
     ('            write_image(new_labels, out / f"{stem}_labels_scan_numbering.nii.gz")\n'
      '            write_json(out / f"{stem}_renumbering.json",\n'
      '                       {"schema_version": "ct_renumbering.v1", "study_id": sid.study_id, **renumbering,\n'
      '                        "confirmed_by": by, "software": {"name": "dental-ct", "version": PV.software_version()}})\n'),
     rec("journal_is_written_before")),
    ("D2n", FU, '    if units not in (None, "mm") or not scale_ok or (scale is not None and not _is_one(scale)):',
     '    if not scale_ok or (scale is not None and not _is_one(scale)):', a17("free_text")),
    ("D3n", FU, '    if units not in (None, "mm") or not scale_ok or (scale is not None and not _is_one(scale)):',
     '    if units not in (None, "mm") or not scale_ok:', a17("free_text")),
    # the cosmetic of S5
    ("C1", RE, '    if obj.get(key) is None and key in (obj.get("not_assessed") or {}):\n        return NA_CELL\n',
     "", a17("implant_site_without_its_canal")),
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
    seg = PKG.parent / "dental-seg"                   # the vocabulary test reads dental-seg's schema next to it
    p = d / f
    s = p.read_text(encoding="utf-8")
    assert s.count(a) == 1, (mid, s.count(a))
    p.write_text(s.replace(a, b), encoding="utf-8")
    runs = []                                         # one or two pytest calls: [file, -k, expr] groups
    i = 0
    while i < len(tests):
        runs.append(tests[i:i + 3])
        i += 3
    res, summary, failed = "SURVIVED", "", []
    for grp in runs:
        cmd = ["flock", LOCK, PY, "-m", "pytest", *grp, "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W",
               "ignore", "-m", "not slow", "--tb=line", f"--basetemp={d}/tmp"]     # the lock per pytest: others interleave
        env = dict(os.environ, PYTHONPATH=f"{d / 'src'}:{d / 'tests'}", DENTALCT_CONFIG=str(d / "configs"),
                   MALLOC_ARENA_MAX="2")
        r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True)
        lines = r.stdout.strip().splitlines() or [""]
        summary += lines[-1] + " | "
        failed += [x for x in lines if x.startswith("FAILED ")]
        if r.returncode == 1:
            res = "killed"
            break
        if r.returncode != 0:
            res = f"rc={r.returncode}"
            break
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "file": f, "tests": " ".join(tests), "result": res, "summary": summary,
                             "failed": failed[:6]}, ensure_ascii=False) + "\n")
    print(mid, res, summary, flush=True)
    shutil.rmtree(d)
