"""Audit harness: deliberate breaks. Each mutation removes or inverts ONE safeguard in a scratch
copy of the package (never the audited tree), runs the test suite with -x and records whether any
test fails, and which one. The file is restored with `git checkout` after each run."""
import json, subprocess, sys, time, pathlib

ROOT = pathlib.Path("/home/claude/audit/mut2")
PKG = ROOT / "packages/dental-tmj-mri"
SRC = PKG / "src/tmjmri"
PY = "/home/claude/audit/venv311/bin/python"
ENV = {"PYTHONPATH": f"{PKG}/src", "PATH": "/home/claude/audit/venv311/bin:/usr/local/bin:/usr/bin:/bin", "HOME": "/root"}

M = [
 ("R40", "report/document.py", '    if unconfirmed:\n        out.append(("side_unconfirmed", unconfirmed))', '    if False:\n        out.append(("side_unconfirmed", unconfirmed))',
  "a report is a draft while a side is unconfirmed"),
 ("R41", "report/document.py", '    if review["status"] not in FINAL_REVIEW:\n        out.append(("review_status", review["status"]))',
  '    if False:\n        out.append(("review_status", review["status"]))', "a report is a draft until the review is accepted or edited"),
 ("R42", "report/document.py", '        if refuse_rejected:\n            raise ReportRefused', '        if False:\n            raise ReportRefused', "rejected findings get no report"),
 ("R43", "report/keyimage.py", "        if geom.plane_tolerance_mm is None or abs(dist) > geom.plane_tolerance_mm:", "        if False:", "an overlay element off its slice is never drawn"),
 ("I44", "ingest/classify.py", '    if not headers or any(not h.image_type or h.image_type[0] != "ORIGINAL" for h in headers):', "    if not headers:",
  "mm scale only from ORIGINAL MR images (H5)"),
 ("I45", "ingest/classify.py", '    if transforms_mirrored(header):\n        return ["qform_sform_mirrored"]', '    if False:\n        return ["qform_sform_mirrored"]',
  "NIfTI with mirrored qform/sform is not processed (H3)"),
 ("I46", "datasets/sources.py", '            elif s["geometry"]["pixel_spacing_mm"] is None:', "            elif False:", "DICOM series without PixelSpacing excluded from the import"),
 ("R47", "report/review.py", "        if looks_like_patient_data(text):", "        if False:", "a comment that looks like patient data is refused"),
 ("R48", "report/review.py", '    if review_doc["pseudo_id"] != findings["study"]["pseudo_id"]:', "    if False:", "a review of another study is refused"),
 ("R49", "report/review.py", '    if log.head != audit["head_sha256"]:', "    if False:", "the audit log must end where the findings say"),
 ("V50", "validation.py", '    if m.get("split") != "external_test":', "    if False:", "the safety metric must come from the external test"),
 ("V51", "validation.py", '    return bool(joint.get("acceptance_eligible"))', "    return True", "only acceptance-eligible joints enter acceptance tests"),
 ("A52", "assemble.py", '    if not j.laterality_confirmed:\n        review.append("laterality_not_confirmed")', '    if False:\n        review.append("laterality_not_confirmed")',
  "an unconfirmed side is a review reason"),
 ("A53", "assemble.py", "    mm_open = j.open_pixel_spacing_mm is not None", "    mm_open = True", "mm values of a series without its pixel size are dropped"),
 ("G54", "ingest/gates.py", "    elif max(ps) > MAX_INPLANE_PIXEL_MM:", "    elif False:", "quality gate: in-plane pixel > 0.7 mm"),
 ("G55", "ingest/gates.py", '        failed.append("pixel_spacing_missing")', "        pass", "quality gate: missing PixelSpacing fails the series"),
 ("E57", "rules/engine.py", "            if dead:", "            if False:", "rules: an unreachable (shadowed) rule refuses the load"),
 ("E58", "rules/engine.py", '            if status == "pending" and spec["value"] is not None:', "            if False:", "rules: a pending [PARAM] must be null"),
 ("C59", "datasets/cloud.py", '        if card["phi"]["leaks"] or not card["gate_stage1"]["zero_phi_leaks"]:', "        if False:", "export refuses a dataset with PHI findings in its card"),
 ("D61", "deid/audit.py", '    if str(ds.get("BurnedInAnnotation", "") or "").upper() == "YES":', "    if False:", "PHI audit: BurnedInAnnotation = YES is a leak"),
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
