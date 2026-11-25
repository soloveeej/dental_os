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
from alignerseg.dentition import NO_NUMBERS, refusal_reason
from alignerseg.dentition import STAGES as DENTITION_STAGES
from alignerseg.io import load_mesh

from . import conventions as cv
from . import document as dm
from .ingest import classify_scene, near_duplicate_pairs
from .repair import inspect_mesh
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


# D-44 second pass: off unless a run turns it on (bench / predict --midline-pass); the shift limit is provisional and
# calibrated on the CONV-05 scans in a pod run before it can become a default
MIDLINE = {"method": None, "min_shift_mm": 1.0}
POSE_KW = {"as_estimated": {}, "anterior_flipped": {"flip_anterior": True}, "occlusal_flipped": {"flip_occlusal": True}}


def second_pass(model, V, F, jaw: str, name: str, res: dict, pose: str) -> dict:
    """D-44: the frame re-centred on the dental midline found in the first pass, and the scan predicted again.
    Needs the result's decimated mesh with probabilities (``alignerseg.infer.Predictor``); without them, or when the
    midline is close to x = 0 already, the first result stays. The report keeps the estimate either way."""
    from .archshape import midline_offset

    d = res.get("decimated")
    if MIDLINE["method"] is None or not d or d.get("probs") is None:
        return res
    est = midline_offset(d["vertices"], d["faces"], d["classes"], d["probs"], jaw, MIDLINE["method"])
    est["second_pass"] = False
    if est["offset_mm"] is not None and abs(est["offset_mm"]) >= MIDLINE["min_shift_mm"]:
        res2 = model.predict(V, F, jaw, name, **POSE_KW[pose], x_shift_mm=est["offset_mm"])
        est["second_pass"] = True
        res2["report"]["midline"] = est
        res2["report"].setdefault("auto_fixes", []).append(
            f"frame re-centred by {est['offset_mm']:+.1f} mm on the central incisors ({est['method']}), scan predicted again")
        return res2
    res["report"]["midline"] = est
    return res


def arch_shape(res: dict) -> dict | None:
    """D-44 hook measure on the final result (report only until calibrated)."""
    from .archshape import arch_end_angle

    d = res.get("decimated")
    if not d:
        return None
    out = arch_end_angle(d["vertices"], d["faces"], d["classes"])
    res["report"]["arch_shape"] = out
    return out


def predict_with_candidates(model, V, F, jaw: str, name: str):
    """Returns (result, candidate_poses, uncertain, chosen_pose_name); with ``MIDLINE["method"]`` set, the chosen
    pose gets the D-44 second pass."""
    res, n, uncertain, chosen = _choose_pose(model, V, F, jaw, name)
    res = second_pass(model, V, F, jaw, name, res, chosen)
    arch_shape(res)
    return res, n, uncertain, chosen


def _choose_pose(model, V, F, jaw: str, name: str):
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
    """CONV-04 v1 (D-43, G-38): the packaged jaw model and the two-cue rule (``jawcheck.check``) on the features
    of the prediction. Positional classes do not depend on the stated jaw, so the check is independent of it.
    Conflict -> ``jaw_label_conflict``; unsure -> ``jaw_label_unverified`` (both severity review); numbers are
    never changed. A check that cannot run leaves the name unverified - never a crash, never a silent pass.
    Returns (flag or None, the check's answer)."""
    from . import jawcheck as jc

    q = (res.get("report") or {}).get("orientation") or {}
    try:
        out = jc.check(jc.packaged_model(), jc.features_from_result(res), jaw,
                       front_checks_agree=bool(q.get("front_checks_agree", True)))
    except Exception as exc:  # noqa: BLE001 - see the docstring
        return ({"code": "jaw_label_unverified", "target": "scan", "severity": "review",
                 "reason": f"the jaw check could not run ({type(exc).__name__}): the name {jaw} is not verified"},
                {"decision": "unsure", "error": f"{type(exc).__name__}: {str(exc)[:160]}"})
    if out["decision"] == "conflict":
        other = "lower" if jaw == "upper" else "upper"
        widths = "so do the crown widths" if out["v0"] else "the crown widths alone give no answer"
        return ({"code": "jaw_label_conflict", "target": "scan", "severity": "review",
                 "reason": f"the crowns and the arch fit the {other} jaw (P {1 - out['s']:.2f}) and {widths}, but "
                           f"the scan is named {jaw}; numbers not changed - check the name and the quadrants"}, out)
    if out["decision"] == "unsure":
        return ({"code": "jaw_label_unverified", "target": "scan", "severity": "review",
                 "reason": f"the name {jaw} could not be verified: {out['reason']}"}, out)
    return None, out


def jaw_check_v0(res: dict, jaw: str):
    """CONV-04 v0 (G-24), kept for comparison in ``bench``: the jaw the crown widths fit better
    (``alignerseg.pseudo.jaw_from_widths``: upper central incisors are about 1.7 times wider than lower ones)
    against the stated jaw, with the function's own thresholds (cost ratio >= 2), not calibrated for this use.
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


# Mirror test-time augmentation, adopted per model file (D-65, G-48): measured on the 600 official test scans with
# exactly this file. Another or a retrained model gets it by default only after its own measurement.
MIRROR_TTA_ADOPTED = {
    "001fe09d8d3135549b66c378ab6398c63d77cac1a116886760c93d0fcaba6436": "teeth3ds_v1 (D-65, G-48)",
}


def mirror_tta_for(sha256: str | None, choice: str = "auto") -> bool:
    """Whether a model runs with mirror test-time augmentation: ``on`` / ``off`` as asked; ``auto`` only for the model
    files it was adopted for (``MIRROR_TTA_ADOPTED``)."""
    if choice not in ("auto", "on", "off"):
        raise ValueError(f"tta_mirror must be auto, on or off, not {choice!r}")
    return choice == "on" or (choice == "auto" and (sha256 or "") in MIRROR_TTA_ADOPTED)


def document_device(predictor, requested: str = "cpu") -> str:
    """``provenance.device`` of a document - "cpu" or "gpu", the schema's values - from the device the predictor
    resolved (cuda or mps -> gpu). ``--device auto`` or ``cuda`` are options, not schema values: passed through,
    they made every document of ``dentalseg predict`` without ``--device cpu`` invalid, so none was written (D-90).
    A predictor without a resolved device (a stand-in) falls back to the request, auto meaning cpu."""
    for obj in (predictor, getattr(predictor, "intraoral", None), getattr(predictor, "stage1", None)):
        dev = getattr(obj, "device", None)
        if dev is not None:
            return "cpu" if str(getattr(dev, "type", dev)).lower() == "cpu" else "gpu"
    return "cpu" if str(requested or "cpu").lower() in ("cpu", "auto") else "gpu"


def model_info(predictor, checkpoint) -> dict:
    meta = getattr(predictor, "meta", {}) or {}
    note = str(meta.get("licence_note") or "not recorded in the checkpoint; see docs/licenses.md")
    return {"name": Path(checkpoint).stem, "sha256": dm.sha256_file(checkpoint), "licence_note": note}


def refusal(scan_id: str, jaw: str, V, F, reason: str, code: str, input_sha256: str, mesh_format: str,
            welded: bool, units_null_reason: str = "not_applicable", deferred_reason: str | None = None) -> dict:
    """A valid 2.0 document that says why the scan was not processed (NFR-21: flags never abort). Nothing of the
    mesh or the scene is measured for it: components, repairs, scene type and partial are null, not applicable
    (audit P2-03)."""
    labels = np.full(len(V), cv.UNKNOWN, dtype=np.int64)
    flag = {"code": code, "target": "scan", "severity": "refuse", "reason": reason[:300]}
    return dm.build(scan_id=scan_id, jaw=jaw, V=V, F=np.asarray(F, dtype=np.int64).reshape(-1, 3), labels=labels,
                    status="auto", flags=[flag], input_sha256=input_sha256, mesh_format=mesh_format,
                    welded=welded, units=None, scale_to_mm=None, units_null_reason=units_null_reason,
                    deferred_reason=deferred_reason, unmeasured="not_applicable",
                    second_route_null_reason="not_applicable")


SECOND_ROUTE_FLAG = "second_route_disagrees"


def second_opinion(second, V, F, jaw: str, name: str, res: dict, chosen: str):
    """G-49 (D-66, D-88): the optional second network's numbering against the pipeline's, by the measure of run 2-4
    (``numbering2.disagreement`` on the two predictions' tooth regions: a matched pair of regions with different
    numbers, a sizeable tooth only one network found, or different poses). The second network chooses its own pose,
    as it did there. Returns (flag or None, verdict). A second route that cannot run gives the flag too: the option
    promises a second opinion, so its absence is never a silent pass."""
    from alignerseg.fdi import class_to_fdi

    from .numbering2 import disagreement, scan_record

    def flag(reason: str) -> dict:
        return {"code": SECOND_ROUTE_FLAG, "target": "scan", "severity": "review", "reason": reason[:300]}

    try:
        res2, _, _, chosen2 = predict_with_candidates(second, V, F, jaw, name)
        a, b = scan_record(name, jaw, res, pose=chosen), scan_record(name, jaw, res2, pose=chosen2)
        ca, cb = ((r.get("regions") or {}).get("classes") or [] for r in (a, b))
        d = disagreement(a, ca, b, cb)
    except Exception as exc:  # noqa: BLE001 - see the docstring
        return (flag(f"the second route could not run ({type(exc).__name__}): no second opinion"),
                {"disagree": True, "reason": "could not run", "conflicts": [], "unmatched": 0})
    if not d["disagree"]:
        return None, d
    if d["conflicts"]:
        fdi = lambda c: int(class_to_fdi(np.array([c]), jaw)[0])
        pairs = ", ".join(f"{fdi(x)}/{fdi(y)}" for x, y in d["conflicts"][:6])
        reason = f"the second route numbers differently (pipeline/second): {pairs}"
    elif d["unmatched"]:
        reason = f"a tooth found by one route only ({d['unmatched']})"
    elif d["reason"] == "different poses":
        reason = "the second route chose another pose"
    else:
        reason = "only one route found teeth"
    return flag(reason), d


def write_crowns(out_dir, scan_id: str, V, F, labels) -> list[Path]:
    """One STL per labelled tooth, ``crowns/<scan_id>_<FDI>.stl``: the layout ``alignerseg predict`` writes and
    dental-ct's fusion reads (``dentalct analyze`` / ``dentalct run`` with ``--scan``; audit P2-11, CONV-10). ``V``
    in millimetres in the scan file's own frame - the frame
    the document's geometry and the fusion's "scan coordinates (mm)" use (a file whose unit was stated is scaled to
    mm, as the document is). Tooth codes only: no gingiva, objects or unlabelled vertices. A face belongs to the
    tooth that holds at least two of its vertices."""
    from alignerseg.export import crown_meshes
    from alignerseg.io import save_stl

    labels = np.asarray(labels)
    teeth = [int(c) for c in np.unique(labels) if cv.is_tooth(int(c))]
    only = np.where(np.isin(labels, teeth), labels, 0)
    paths = []
    for code, (Vc, Fc) in sorted(crown_meshes(np.asarray(V, dtype=np.float64), np.asarray(F), only).items()):
        p = Path(out_dir) / "crowns" / f"{scan_id}_{code}.stl"
        save_stl(p, Vc, Fc)
        paths.append(p)
    return paths


PROSTHESIS_RGB = (224, 229, 236)              # the labeler's colour for 99 (tools/labeler.html PROSTHESIS_COLOR)


def segmented_ply(path, V, F, labels, jaw: str) -> Path:
    """The labelled PLY of OUT-51: the scan in its own vertex order and faces with per-vertex ``label`` - the v1 code
    (``v1map``), what the labeler, ``alignerseg pack`` and the v1 tools read, as ``<name>_segmented.ply`` of
    ``alignerseg prelabel`` - and ``code`` - the 2.0 code of the document - and the labeler's colours: the palette of
    the positional classes, its prosthesis colour for 99, dark grey where neither applies. The colours only show;
    the labels are the properties."""
    from alignerseg.fdi import colors_for_classes, fdi_to_class
    from alignerseg.io import save_ply

    from .v1map import v1_code

    codes = np.asarray(labels, dtype=np.int64)
    table = {int(c): v1_code(int(c)) for c in np.unique(codes)}
    v1 = np.vectorize(table.__getitem__, otypes=[np.int64])(codes) if codes.size else codes
    colours = colors_for_classes(fdi_to_class(v1, jaw))
    colours[v1 == 99] = PROSTHESIS_RGB
    save_ply(path, np.asarray(V, dtype=np.float64), np.asarray(F), colors=colours, labels=v1, extra={"code": codes})
    return Path(path)


def write_meshes(out_dir, scan_id: str, V, F_original, F_repaired, labels, jaw: str) -> tuple[dict, dict]:
    """The mesh exports of OUT-51 (D-89), beside the document: ``<scan_id>_segmented.ply`` (``segmented_ply``, on the
    original faces), one STL per tooth (``crowns/<scan_id>_<FDI>.stl``, ``write_crowns``) and one per object
    (``objects/<scan_id>_object1.stl``: the vertices labelled 99, the document's object 1), in mm in the scan file's
    frame. Returns the references the document carries: ``{tooth code: {file, sha256}}`` for ``teeth[].crown_mesh``
    and ``{object id: {file, sha256}}`` for ``objects[].mesh``."""
    from alignerseg.export import crown_meshes
    from alignerseg.io import save_stl

    out = Path(out_dir)
    segmented_ply(out / f"{scan_id}_segmented.ply", V, F_original, labels, jaw)

    def ref(p: Path) -> dict:
        return {"file": p.relative_to(out).as_posix(), "sha256": dm.sha256_file(p)}

    crowns = {int(p.stem.rsplit("_", 1)[1]): ref(p) for p in write_crowns(out, scan_id, V, F_repaired, labels)}
    objects = {}
    labels = np.asarray(labels)
    if (labels == 99).any():
        pieces = crown_meshes(np.asarray(V, dtype=np.float64), np.asarray(F_repaired), np.where(labels == 99, 99, 0))
        if 99 in pieces:
            p = out / "objects" / f"{scan_id}_object1.stl"
            save_stl(p, *pieces[99])
            objects[1] = ref(p)
    return crowns, objects


def predict_scan(model, mesh_path, out_dir, jaw: str | None = None, scan_id: str | None = None,
                 model_meta: dict | None = None, config: dict | None = None, device: str = "cpu",
                 units: str = "auto", keep_result: bool = False, dentition: str | None = None,
                 model_metas: dict | None = None, crowns: bool = False, second=None,
                 second_meta: dict | None = None, meshes: bool = False) -> dict:
    """Segment one scan and write ``<scan_id>.json`` (2.0) and ``<scan_id>.v1.json``; returns the 2.0 document.

    ``units``: "auto" (detect, refuse when ambiguous) or a declared unit (mm, cm, inch, um, m).
    ``keep_result``: the returned document (never the written one) also carries the prediction (``_result``) and
    the chosen pose (``_pose``), for numbering records (stage 4).
    ``dentition``: the stage the technician or doctor declared (G-55, audit P1-02) - "permanent", "mixed",
    "primary", or None when not given. A mixed or primary dentition gets a refusal document flagged
    ``primary_permanent_ambiguous`` and deferred (``primary_or_supernumerary``), with no teeth and no numbers: the
    network knows permanent teeth only and would number a primary tooth as the permanent one of its position.
    ``model_metas``: the note of each model by name, for a predictor that picks one per scan (``ModelChooser``,
    ``--checkpoint-base``); the document's ``provenance.model`` is then the model that labelled this scan, as its
    report names it (audit P2-02), and ``model_meta`` is kept only when the report names none.
    ``crowns``: also write one STL per labelled tooth (``write_crowns``), what dental-ct's fusion reads (audit
    P2-11). ``meshes`` (OUT-51): the labelled PLY and one STL per tooth and per object (``write_meshes``),
    referenced from the document (``teeth[].crown_mesh``, ``objects[].mesh``); it includes the crowns of
    ``crowns``. A refused scan, or one whose labelling is deferred, has neither (D-89). ``second`` (G-49, off by
    default): a second network whose numbering is set against the pipeline's (``second_opinion``);
    ``second_meta`` names it in ``provenance.second_route``."""
    if dentition not in (None, *DENTITION_STAGES):
        raise ValueError(f"dentition must be one of {DENTITION_STAGES} or not given, not {dentition!r}")
    mesh_path = Path(mesh_path)
    t0 = time.time()
    scan_id = scan_id or mesh_path.stem
    dm.check_scan_id(scan_id)
    m = dm.SCAN_ID_RE.match(scan_id)
    jaw_given, jaw = jaw, m.group(1)
    fmt = mesh_path.suffix.lower().lstrip(".")
    mesh = load_mesh(mesh_path)
    welded = fmt == "stl"
    sha = dm.sha256_file(mesh_path)
    if jaw_given is not None and jaw_given != jaw:
        # two statements of the jaw disagree before any geometry is seen: a refusal document (audit P1-05, G-58;
        # NFR-21: never an exception), so that the document's jaw is never a guess - it keeps the scan id's (R21);
        # the geometry check (CONV-04) tests the one name that remains once the user fixes the other
        doc = refusal(scan_id, jaw, mesh.vertices, mesh.faces,
                      f"the jaw given ({jaw_given}) contradicts the scan id ({jaw}): fix the name or the jaw",
                      "jaw_label_conflict", sha, fmt, welded)
        dm.write(doc, out_dir)
        return doc
    nf = len(mesh.faces)
    if not FACE_RANGE[0] <= nf <= FACE_RANGE[1]:
        doc = refusal(scan_id, jaw, mesh.vertices, mesh.faces,
                      f"{nf} faces is outside {FACE_RANGE[0]}-{FACE_RANGE[1]} (IN-07, D-13)",
                      "face_count_out_of_range", sha, fmt, welded)
        dm.write(doc, out_dir)
        return doc
    if dentition in NO_NUMBERS:      # G-55: deferred, as the labeller's tag "deferred" defers primary teeth
        doc = refusal(scan_id, jaw, mesh.vertices, mesh.faces, refusal_reason(dentition),
                      "primary_permanent_ambiguous", sha, fmt, welded, deferred_reason="primary_or_supernumerary")
        dm.write(doc, out_dir)
        return doc
    ud = detect_units(mesh.vertices) if units == "auto" else declared(units, mesh.vertices)
    if ud.unit is None:
        doc = refusal(scan_id, jaw, mesh.vertices, mesh.faces, f"units not determined: {ud.reason}",
                      "unusual_arch_size", sha, fmt, welded, units_null_reason="not_detected")
        dm.write(doc, out_dir)
        return doc
    V = mesh.vertices * ud.scale_to_mm
    insp = inspect_mesh(V, mesh.faces)         # IN-11 / EC-23: defects logged, winding repaired, nothing deleted
    res, n_poses, uncertain, chosen = predict_with_candidates(model, V, insp.faces, jaw, scan_id)
    used = (res.get("report") or {}).get("model")
    if model_metas and used in model_metas:    # P2-02: the model that labelled this scan, not the first one given
        model_meta = model_metas[used]
    labels = np.asarray(res["labels"], dtype=np.int64).copy()
    if len(insp.unlabelled):                   # floating pieces and vertices on no face: not labelled
        labels[insp.unlabelled] = 255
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
    cues = None
    try:                                       # D-69: recorded with every prediction; no thresholds until calibrated
        from .partial import partial_cues

        frame = res.get("frame")
        cues = {**partial_cues(V, insp.faces, labels, frame.apply(V) if frame is not None else None),
                "u_shape": bool(ud.full_arch_like)}
    except Exception:  # noqa: BLE001 - a cue never fails the scan
        cues = None
    scene = classify_scene(ud.full_arch_like, rep.get("orientation", {}), scan_stats(V, mesh.faces), cues=cues)
    flags += scene["flags"]
    route = None
    if second is not None:                     # G-49: a review flag when the second network does not agree
        sflag, _ = second_opinion(second, V, insp.faces, jaw, scan_id, res, chosen)
        if sflag:
            flags.append(sflag)
        route = {**(second_meta or {"name": "second_route", "sha256": "0" * 64, "licence_note": "not recorded"}),
                 "agrees": sflag is None}
    deferred = "orientation_uncertain" if uncertain else None
    crown_refs = object_refs = None
    mesh_reason = "not_applicable"                   # exported, but a tooth or object has no face of its own
    if meshes and deferred:                  # a deferred labelling is withheld: no meshes leave with it (D-89)
        crown_refs, object_refs, mesh_reason = {}, {}, "scan_deferred"
    elif meshes:
        crown_refs, object_refs = write_meshes(out_dir, scan_id, V, mesh.faces, insp.faces, labels, jaw)
    doc = dm.build(scan_id=scan_id, jaw=jaw, V=V, F=mesh.faces, labels=labels, frame=res["frame"],
                   scale_to_mm=ud.scale_to_mm, units=ud.unit, mesh_format=fmt, welded=welded,
                   colour_present=getattr(mesh, "colors", None) is not None,
                   status="auto", tooth_confidence={t["fdi"]: t["confidence"] for t in rep["teeth"]},
                   flags=flags, auto_fixes=rep.get("auto_fixes", []), candidate_poses=n_poses,
                   orientation_uncertain=uncertain, deferred_reason=deferred,
                   model=model_meta, config=config, input_sha256=sha, runtime_s=time.time() - t0, device=device,
                   seed=0, scene_type=scene["scene_type"], partial=scene["partial"],
                   repairs=insp.repairs, components=insp.components, second_route=route,
                   crown_files=crown_refs, object_files=object_refs, mesh_null_reason=mesh_reason)
    dm.write(doc, out_dir)
    if crowns and not meshes and not deferred:
        write_crowns(out_dir, scan_id, V, insp.faces, labels)
    if keep_result:
        doc["_result"], doc["_pose"], doc["_partial_cues"] = res, chosen, cues
    return doc
