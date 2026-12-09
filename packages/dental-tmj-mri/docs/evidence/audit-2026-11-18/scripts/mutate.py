"""Audit harness: deliberate breaks. Each mutation removes or inverts ONE safeguard in a scratch
copy of the package (never the audited tree), runs the test suite with -x and records whether any
test fails, and which one. The file is restored with `git checkout` after each run."""
import json, subprocess, sys, time, pathlib

ROOT = pathlib.Path("/home/claude/audit/mut")
PKG = ROOT / "packages/dental-tmj-mri"
SRC = PKG / "src/tmjmri"
PY = "/home/claude/audit/venv311/bin/python"
ENV = {"PYTHONPATH": f"{PKG}/src", "PATH": "/home/claude/audit/venv311/bin:/usr/local/bin:/usr/bin:/bin", "HOME": "/root"}

M = [
 # id, file, old, new, what the safeguard is
 ("P01", "deid/face.py", 'return {"risk": "unknown", "basis": "no_joint_reference", "anterior_reach_mm": None}',
  'return {"risk": "no", "basis": "no_joint_reference", "anterior_reach_mm": None}', "review1 #1: no joint reference -> volume excluded"),
 ("P02", "deid/face.py", 'risk = "no" if (slab and sagittal and over) else "yes"', 'risk = "no" if slab else "yes"',
  "review1 #1: one joint known -> only a sagittal slab over it is kept"),
 ("P03", "deid/face.py", "if max(float(np.linalg.norm(p - mean)) for p in pts) > JOINT_SPREAD_MAX_MM:", "if False:",
  "review1 #7: same-side centres > 20 mm apart -> no reference"),
 ("P04", "deid/face.py", "if cut_y > float(box.lo[1]) + 1e-9:", "if False:", "invariant: no defacing cut crosses a joint box"),
 ("P05", "datasets/sources.py", 'elif s["sop_class"] not in ("mr", "enhanced_mr"):', "elif False:", "review1 #3: non-MR DICOM objects excluded"),
 ("P06", "datasets/importer.py", 'if m.ndim > 3 or (m.dtype.kind not in "iub" and (not np.all(np.isfinite(m)) or not np.all(np.mod(m, 1) == 0))):',
  "if m.ndim > 3:", "review1 #5: masks hold finite integers or the import stops"),
 ("P07", "cli.py", 'print(f"import failed: {type(exc).__name__}. Details may contain source paths; rerun with --debug "',
  'print(f"import failed: {exc}. Details may contain source paths; rerun with --debug "', "review1 #8: failures print the error type only"),
 ("P08", "ingest/convert.py", "        data[off:off + n] = bytes(n)", "        pass", "NIfTI header text fields blanked (dcm2niix writes the acquisition time)"),
 ("P09", "ingest/convert.py", 'path.write_text(json.dumps({k: v for k, v in doc.items() if k in SIDECAR_KEYS}, indent=2) + "\\n",',
  'path.write_text(json.dumps(dict(doc), indent=2) + "\\n",', "sidecar allowlist"),
 ("P10", "datasets/cloud.py", '        if not card["import"]["options"].get("ocr"):', "        if False:", "review3 B1: export refuses an import without OCR"),
 ("P11", "datasets/keys.py", "salt = secrets.token_hex(16)", 'salt = __import__("hashlib").sha256(dataset_id.encode()).hexdigest()[:32]',
  "review1 #2: the salt is a random secret, not recomputable"),
 ("P12", "datasets/importer.py", "for k in sorted({0, n // 2, n - 1}):", "for k in sorted({0}):", "OCR reads first, middle and last slice (coverage pinned by a test?)"),
 ("P13", "datasets/splits.py", "return sorted(s for s, splits in seen.items() if len(splits) > 1)", "return []", "leakage check on the written records"),
 ("P14", "deid/audit.py", "if any(elem.tag.is_private for elem in ds.iterall()):", "if False:", "PHI audit: private attributes are a leak"),
 ("P15", "deid/audit.py", "        if parts & words:", "        if False:", "PHI audit: patient name inside a retained descriptor"),
 ("C16", "ingest/laterality.py", "    if len(values) > 1:", "    if False:", "side conflict between strong sources -> unknown, report blocked"),
 ("C17a", "assemble.py", 'if inv_study["laterality"]["blocks_report"]:', "if False:", "study_from_inventory raises ReportBlocked on a side conflict"),
 ("C17b", "assemble.py", 'if inventory_study["laterality"]["blocks_report"]:', "if False:", "build_findings raises ReportBlocked on a side conflict"),
 ("C18", "assemble.py", 'DDWOR_CLEARING = ("normal", "ddwr")', 'DDWOR_CLEARING = ("normal", "ddwr", "indeterminate")', "only normal / ddwr clear a joint of DDwoR"),
 ("C19", "assemble.py", '        if review["status"] == "rejected" or any((side, item) in rejected for item in FLAG_ITEMS[name]):', "        if False:",
  "a flag whose item the clinician rejected is null"),
 ("C20", "rules/criteria.py", "    if angle_deg > ant:          # strictly anterior of 11:30", "    if angle_deg >= ant:          # strictly anterior of 11:30",
  "11:30 boundary is inclusive for normal"),
 ("C21", "rules/geometry.py", "ANTERIOR_LPS = np.array([0.0, -1.0, 0.0])", "ANTERIOR_LPS = np.array([0.0, 1.0, 0.0])", "anterior = -y in LPS"),
 ("C22", "rules/geometry.py", "    return math.degrees(math.atan2(x, y))", "    return math.degrees(math.atan2(-x, y))", "clock angle sign: positive = anterior"),
 ("C23", "rules/criteria.py", "index = (posterior_mm - anterior_mm) / total * 100.0", "index = (anterior_mm - posterior_mm) / total * 100.0", "Pullinger index sign"),
 ("C24", "rules/criteria.py", '        return "less_than_apex", reasons', '        return "beyond_apex", reasons', "translation category below the apex"),
 ("C25", "rules/criteria.py", '    if pixel_spacing_mm is None:\n        return "not_assessable", ["pixel_spacing_unknown"]', "    if pixel_spacing_mm is None:\n        pixel_spacing_mm = 1.0",
  "a missing PixelSpacing is unknown, never 1.0"),
 ("C26", "rules/criteria.py", 'return "yes" if total < rules.param("limited_opening_mm") else "no"', 'return "yes" if total <= rules.param("limited_opening_mm") else "no"',
  "limited opening: strictly < 40 mm"),
 ("C27", "rules/criteria.py", "grade = 2 if (big or len(erosions_cysts) > 1 or len(graded) >= 2) else 1", "grade = 2 if big else 1", "DJD grade 2 for several features"),
 ("C28", "rules/criteria.py", '    if most_severe.get("visible_in_two_orientations") is not True:', "    if False:", "DJD grade needs the most severe finding in two orientations"),
 ("C29", "validation.py", "    if not passes(k, n):                 # recomputed: the card's own 'passed' is not trusted", '    if not m.get("passed"):',
  "safety gate recomputed, the card's own 'passed' not trusted"),
 ("C30", "validation.py", "CONFIDENCE = 0.95 ", "CONFIDENCE = 0.90 ", "one-sided 95 % bound of the safety gate"),
 ("C31", "assemble.py", "        elif ref is None or not (ref in complete or ref in second_way):", "        elif False:", "a series without checked orientation is not processed"),
 ("R32", "report/review.py", '        if entry.get("seq") != i or entry.get("prev_sha256") != prev:', "        if False:", "audit log: the hash chain is verified"),
 ("R33", "report/review.py", '    if review_doc["findings_sha256"] != digest:', "    if False:", "a review applies only to the findings it was saved from"),
 ("R34", "report/review.py", '                if e["decision"] == "rejected" and text is None:', "                if False:", "a rejection needs a comment"),
 ("R35", "report/review.py", '_set_side(j, decisions.get((j["side"], LATERALITY), {}).get("decision") == "accepted")', "_set_side(j, True)",
  "laterality_confirmed only with the clinician's decision"),
 ("R36", "report/keyimage.py", "    if laterality is not None and laterality != side:", "    if False:", "key image: the slice's own laterality tag must be the joint's side"),
 ("S37", "ingest/inventory.py", 'for idx, side in ((split[0], "R"), (split[1], "L")):  # larger x = patient left', 'for idx, side in ((split[0], "L"), (split[1], "R")):  # larger x = patient left',
  "bilateral series: larger x = patient left"),
 ("S38", "ingest/laterality.py", '        return "L"\n    if x < -ABSOLUTE_MARGIN_MM:\n        return "R"', '        return "R"\n    if x < -ABSOLUTE_MARGIN_MM:\n        return "L"',
  "absolute side: +x = patient left"),
 ("S39", "datasets/imageio.py", "LPS_RAS = np.diag([-1.0, -1.0, 1.0, 1.0])", "LPS_RAS = np.diag([1.0, -1.0, 1.0, 1.0])", "LPS <-> RAS conversion (left-right)"),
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
