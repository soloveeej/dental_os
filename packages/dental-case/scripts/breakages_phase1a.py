"""Deliberate breakages of the controls added after the phase 1a review: each is applied to the package source,
the fast suite runs (`-k "not every_combination"`), and the file is restored. Every one must be caught.

    python3 -I packages/dental-case/scripts/breakages_phase1a.py .      # from the repository root, ~1 minute
"""
import pathlib, subprocess, sys
ROOT = pathlib.Path(sys.argv[1]); SRC = ROOT / "packages/dental-case/src/dentalcase"
M = [
 ("ct is_blocked rule reduced to the blocked key", "adapters.py",
  'o.set("whole_result_blocked", bool(doc.get("blocked")) or dent["blocked"] or status not in trusted)',
  'o.set("whole_result_blocked", bool(doc.get("blocked")))'),
 ("photo module contradictions ignored", "capabilities.py",
  'on_result += [f"{r[\'result_id\']}:{c}" for r in good for c in (r["module_contradictions"] or [])]', 'pass'),
 ("identifier screening off", "adapters.py",
  '    if not _REF.match(text) or suspect(text):\n        raise Refused("identifier_suspect", where)', '    pass'),
 ("derived checks off", "case.py", '    if derived and not out:\n        out += derived_problems(doc)', '    pass'),
 ("synthetic-only rule ignored", "capabilities.py", 'if row.get("available_only_synthetic"):', 'if False:'),
 ("labels renumbered from the scan accepted", "adapters.py",
  '    if (prov.get("inputs") or {}).get("labels_renumbered_from_scan"):', '    if False:'),
 ("a contradiction withholds only the numbers", "capabilities.py",
  '            add("dentition_stage", r, "result", f"clinical_input.dentition_stage={stage}",\n                "scan_segmentation',
  '            add("dentition_stage", r, "numbers", f"clinical_input.dentition_stage={stage}",\n                "scan_segmentation'),
 ("DICOM AS ages not read", "capabilities.py", '    m = _AS_AGE.match(v.upper())', '    m = None'),
 ("product model check off", "build.py", '    if read.module == "dental-seg" and not shas:', '    if False:'),
 ("photo images of any status count", "adapters.py", '        if i.get("status") != "analyzed":', '        if False:'),
 ("ct study kind unvalidated accepted", "ct_contract.yaml", 'accepted_study_kinds: [phantom, public]',
  'accepted_study_kinds: [phantom, public, unvalidated]'),
 ("result-level contradictions ignored", "capabilities.py",
  '                     if c["withholds"] == "result" and set(c["sources"]) & ids]', '                     if False]'),
]
rows = []
for name, f, old, new in M:
    p = SRC / f; orig = p.read_text(encoding="utf-8")
    assert orig.count(old) == 1, name
    p.write_text(orig.replace(old, new), encoding="utf-8")
    try:
        r = subprocess.run(["uv", "run", "pytest", "packages/dental-case/tests", "-q", "-p", "no:cacheprovider",
                            "-k", "not every_combination"], cwd=ROOT, capture_output=True, text=True, timeout=600)
        last = [l for l in r.stdout.splitlines() if " passed" in l or " failed" in l][-1]
    finally:
        p.write_text(orig, encoding="utf-8")
    rows.append((name, "caught" if "failed" in last else "NOT CAUGHT", last))
for row in rows:
    print(" | ".join(row))
print(f"{sum(r[1] == 'caught' for r in rows)} of {len(rows)} caught")
