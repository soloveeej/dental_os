"""Prediction to dental-seg 2.0: checks -> units -> aligner-seg model with candidate poses -> documents.

Orientation check (IN-12, IN-13): aligner-seg reports whether its two anterior cues agree and whether
the occlusal side is uncertain. When a cue disagrees, the scan is also segmented in the alternative
pose(s) and the most plausible result is kept; if no pose is clearly better the scan is deferred with
``orientation_uncertain``. The plausibility score and its margin are provisional engineering values
(D-27), to be calibrated on the clinician-reviewed test.

Refusals (NFR-21) are documents, not exceptions: a face count outside 20 000-2 000 000 (IN-07, D-13)
and undetermined units (IN-06) give a valid 2.0 document with labels 255 and a flag of severity refuse.
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from alignerseg.anonymize import scan_stats
from alignerseg.io import load_mesh

from . import conventions as cv
from . import document as dm
from .ingest import classify_scene, near_duplicate_pairs
from .units import declared, detect_units

PLAUSIBILITY_MARGIN = 0.05
FACE_RANGE = (20_000, 2_000_000)


def plausibility(res: dict) -> float:
    """Mean tooth confidence, discounted for arch-order problems and split labels (0..1)."""
    rep = res["report"]
    if not rep["teeth"]:
        return 0.0
    conf = float(np.mean([t["confidence"] for t in rep["teeth"]]))
    order_issues = sum(1 for f in rep["flags"] if str(f).startswith("numbering: "))
    split = any(str(f).startswith("label split") for f in rep["flags"])
    return conf * (0.8 ** order_issues) * (0.9 if split else 1.0)


def predict_with_candidates(model, V, F, jaw: str, name: str):
    """Returns (result, candidate_poses, uncertain, chosen_pose_name)."""
    first = model.predict(V, F, jaw, name)
    q = first["report"].get("orientation", {})
    alternatives = []
    if not q.get("front_checks_agree", True):
        alternatives.append(("anterior_flipped", {"flip_anterior": True}))
    if q.get("occlusal_uncertain"):
        alternatives.append(("occlusal_flipped", {"flip_occlusal": True}))
    if not alternatives:
        return first, 1, False, "as_estimated"
    cands = [("as_estimated", first)] + [(k, model.predict(V, F, jaw, name, **kw)) for k, kw in alternatives]
    scored = sorted(((plausibility(r), i, k, r) for i, (k, r) in enumerate(cands)), key=lambda t: (-t[0], t[1]))
    uncertain = scored[0][0] - scored[1][0] < PLAUSIBILITY_MARGIN
    if uncertain:
        return first, len(cands), True, "as_estimated"
    return scored[0][3], len(cands), False, scored[0][2]


def jaw_check(res: dict, jaw: str):
    """CONV-04 v0 (G-24): the jaw the crown widths fit better (``alignerseg.pseudo.jaw_from_widths``: upper
    central incisors are about 1.7 times wider than lower ones) against the stated jaw. Positional classes do
    not depend on the stated jaw, so the check is independent of it. A contradiction is a flag; numbers are
    never changed. The function's own thresholds (cost ratio >= 2) are not calibrated for this use yet.
    Returns (flag or None, the function's answer)."""
    from alignerseg.pseudo import jaw_from_widths

    if "decimated" not in res:
        return None, {}
    try:
        g = jaw_from_widths(res)
    except Exception:  # noqa: BLE001 - a failed check is no check, never a crash
        return None, {}
    if g.get("jaw") and g["jaw"] != jaw:
        return ({"code": "jaw_label_conflict", "target": "scan", "severity": "review",
                 "reason": f"crown widths fit the {g['jaw']} jaw better (cost ratio {g['ratio']}) but the scan is "
                           f"named {jaw}; numbers not changed - check the name and the quadrants"}, g)
    return None, g


def model_info(predictor, checkpoint) -> dict:
    meta = getattr(predictor, "meta", {}) or {}
    note = str(meta.get("licence_note") or "not recorded in the checkpoint; see docs/licenses.md")
    return {"name": Path(checkpoint).stem, "sha256": dm.sha256_file(checkpoint), "licence_note": note}


def refusal(scan_id: str, jaw: str, V, F, reason: str, code: str, input_sha256: str, mesh_format: str,
            welded: bool, units_null_reason: str = "not_applicable") -> dict:
    """A valid 2.0 document that says why the scan was not processed (NFR-21: flags never abort)."""
    labels = np.full(len(V), cv.UNKNOWN, dtype=np.int64)
    flag = {"code": code, "target": "scan", "severity": "refuse", "reason": reason[:300]}
    return dm.build(scan_id=scan_id, jaw=jaw, V=V, F=np.asarray(F, dtype=np.int64).reshape(-1, 3), labels=labels,
                    status="auto", flags=[flag], input_sha256=input_sha256, mesh_format=mesh_format,
                    welded=welded, units=None, scale_to_mm=None, units_null_reason=units_null_reason)


def predict_scan(model, mesh_path, out_dir, jaw: str | None = None, scan_id: str | None = None,
                 model_meta: dict | None = None, config: dict | None = None, device: str = "cpu",
                 units: str = "auto") -> dict:
    """Segment one scan and write ``<scan_id>.json`` (2.0) and ``<scan_id>.v1.json``; returns the 2.0 document.

    ``units``: "auto" (detect, refuse when ambiguous) or a declared unit (mm, cm, inch, um, m)."""
    mesh_path = Path(mesh_path)
    t0 = time.time()
    scan_id = scan_id or mesh_path.stem
    dm.check_scan_id(scan_id)
    m = dm.SCAN_ID_RE.match(scan_id)
    jaw = jaw or m.group(1)
    if jaw != m.group(1):
        raise ValueError(f"the jaw given ({jaw}) contradicts the scan id ({m.group(1)}); CONV-04 will turn this "
                         "into a flag, until then fix the name or the jaw")
    fmt = mesh_path.suffix.lower().lstrip(".")
    mesh = load_mesh(mesh_path)
    welded = fmt == "stl"
    sha = dm.sha256_file(mesh_path)
    nf = len(mesh.faces)
    if not FACE_RANGE[0] <= nf <= FACE_RANGE[1]:
        doc = refusal(scan_id, jaw, mesh.vertices, mesh.faces,
                      f"{nf} faces is outside {FACE_RANGE[0]}-{FACE_RANGE[1]} (IN-07, D-13)",
                      "face_count_out_of_range", sha, fmt, welded)
        dm.write(doc, out_dir)
        return doc
    ud = detect_units(mesh.vertices) if units == "auto" else declared(units, mesh.vertices)
    if ud.unit is None:
        doc = refusal(scan_id, jaw, mesh.vertices, mesh.faces, f"units not determined: {ud.reason}",
                      "unusual_arch_size", sha, fmt, welded, units_null_reason="not_detected")
        dm.write(doc, out_dir)
        return doc
    V = mesh.vertices * ud.scale_to_mm
    res, n_poses, uncertain, chosen = predict_with_candidates(model, V, mesh.faces, jaw, scan_id)
    labels = np.asarray(res["labels"], dtype=np.int64)
    codes = sorted(int(c) for c in np.unique(labels) if cv.is_tooth(c))
    instance_of = {c: k for k, c in enumerate(codes, start=1)}
    rep = res["report"]
    flags = dm.map_v1_flags(rep.get("flags", []), instance_of)
    if units != "auto":       # G-20: a unit stated by the user is a separate scale factor with a QA flag
        flags.append({"code": "units_declared", "target": "scan", "severity": "review",
                      "reason": f"unit stated by the user: {ud.unit} (scale {ud.scale_to_mm:g} to mm), not detected"})
    elif ud.rescaled:
        flags.append({"code": "rescaled_units", "target": "scan", "severity": "review",
                      "reason": f"coordinates read as {ud.unit} ({ud.reason}) and converted to mm"})
    jflag, _ = jaw_check(res, jaw)
    if jflag:
        flags.append(jflag)
    if chosen != "as_estimated":
        flags.append({"code": "orientation_uncertain", "target": "scan", "severity": "review",
                      "reason": f"cues disagreed; the {chosen.replace('_', ' ')} pose was more plausible"})
    if welded:
        n_near = near_duplicate_pairs(V)
        if n_near:
            flags.append({"code": "weld_ambiguous", "target": "scan", "severity": "review",
                          "reason": f"{n_near} vertex pairs closer than 2e-6 mm: the labeler may weld this STL "
                                    "differently; label it through the labeler's PLY export"})
    scene = classify_scene(ud.full_arch_like, rep.get("orientation", {}), scan_stats(V, mesh.faces))
    flags += scene["flags"]
    doc = dm.build(scan_id=scan_id, jaw=jaw, V=V, F=mesh.faces, labels=labels, frame=res["frame"],
                   scale_to_mm=ud.scale_to_mm, units=ud.unit, mesh_format=fmt, welded=welded,
                   colour_present=getattr(mesh, "colors", None) is not None,
                   status="auto", tooth_confidence={t["fdi"]: t["confidence"] for t in rep["teeth"]},
                   flags=flags, auto_fixes=rep.get("auto_fixes", []), candidate_poses=n_poses,
                   orientation_uncertain=uncertain,
                   deferred_reason="orientation_uncertain" if uncertain else None,
                   model=model_meta, config=config, input_sha256=sha, runtime_s=time.time() - t0, device=device,
                   seed=0, scene_type=scene["scene_type"], partial=scene["partial"])
    dm.write(doc, out_dir)
    return doc
