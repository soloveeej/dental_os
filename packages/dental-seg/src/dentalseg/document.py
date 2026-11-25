"""dental-seg 2.0 documents: build, validate, write, and export to the aligner-seg v1 JSON.

Two producers share one builder:
  * ``from_prediction`` - an aligner-seg prediction (labels per vertex, frame, report) -> 2.0, status auto;
  * ``from_v1``         - a v1 labels JSON (labeler 1.1, prelabel, Teeth3DS+) + its mesh -> 2.0.
Fields that Phase 1 cannot fill yet are ``null`` with a reason (D-05); nothing is guessed.
Every document is validated before it is returned or written (``DocumentInvalid`` = a bug here).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np

from alignerseg.geometry import vertex_to_face_labels
from alignerseg.io import jaw_from_name
from alignerseg.splits import patient_of

from . import __version__
from . import conventions as cv
from .privacy import scrub
from .v1map import SUPERNUMERARY as _V1_SUPERNUMERARY
from .v1map import V1_DOWN as _V1_DOWN
from .v1map import V1_IGNORE as _V1_IGNORE
from .v1map import v1_code  # noqa: F401 - the one v1 table (OUT-06, audit P1-07); dentalseg.document.v1_code stays
from .validate import validate

SCHEMA = "dental-seg/2.0"
SCHEMA_DRAFT = "2.0.0-draft.5"
SPILL_GINGIVAL_MM = 1.0        # T-17 X_g, provisional until the calibration batch is labelled twice
SPILL_INTERPROXIMAL_MM = 0.5   # T-17 X_t (G-11)
# the schema's scan_id pattern (D-26): an anonymised ID of letters and digits with at least one letter
SCAN_ID_RE = re.compile(r"^(?=[A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*_)[A-Za-z0-9]{4,40}_(upper|lower)[0-9]*$")


def check_scan_id(scan_id: str) -> None:
    """Raise without echoing the value: a rejected id may be a raw file name with a patient's name."""
    if not isinstance(scan_id, str) or not SCAN_ID_RE.match(scan_id):
        raise ValueError("the scan id must be <ID>_upper or <ID>_lower (+ visit number) with an anonymised ID of "
                         "4-40 letters and digits, at least one letter (D-26); anonymise the file or pass --scan-id")
    from .privacy import has_date

    if has_date(scan_id):
        raise ValueError("the scan id contains a date (D-06); anonymise the file or pass --scan-id")


def v1_codes(labels) -> np.ndarray:
    """Vectorised ``v1_code``: 2.0 codes -> aligner-seg v1 codes (OUT-06)."""
    a = np.asarray(labels, dtype=np.int64).copy()
    out = a.copy()
    for k, v in _V1_DOWN.items():
        out[a == k] = v
    out[(a >= _V1_SUPERNUMERARY.start) & (a < _V1_SUPERNUMERARY.stop)] = _V1_IGNORE
    return out


class DocumentInvalid(ValueError):
    """The builder produced a document that fails its own schema: a bug, never a data condition."""


def _metric_null(definition: str, reason: str, unit: str = "mm") -> dict:
    return {"value": None, "unit": unit, "status": None, "definition": definition, "landmarks": [], "ci95": None,
            "null_reasons": {"value": reason, "status": reason, "ci95": reason}}


def empty_arch(jaw: str) -> dict:
    r = "requires_landmarks"
    return {
        "protocol_version": "MP-draft-0",
        "occlusal_plane_functional": None, "occlusal_plane_anatomical": None, "arch_curve": None,
        "dental_midline": None,
        "widths": {k: _metric_null(f"MP-ARCH-W-{k.upper()}", r) for k in ("intercanine", "interpremolar", "intermolar")},
        "arch_depth": _metric_null("MP-ARCH-DEPTH", r), "arch_perimeter": _metric_null("MP-ARCH-PERIMETER", r),
        "sum_md_widths": _metric_null("MP-ARCH-SUM-MD", r), "space_analysis": [],
        "crowding_mm": _metric_null("MP-ARCH-CROWDING", r), "spacing_mm": _metric_null("MP-ARCH-SPACING", r),
        "little_irregularity_mm": _metric_null("MP-ARCH-LII", r), "curve_of_spee": None,
        "curve_of_wilson": _metric_null("MP-ARCH-WILSON", "definition_pending"),
        "tooth_angles": [], "symmetry": [], "leeway_inputs": None,
        "null_reasons": {"occlusal_plane_functional": r, "occlusal_plane_anatomical": r, "arch_curve": r,
                         "dental_midline": r, "leeway_inputs": "no_data_for_dentition",
                         "curve_of_spee": "lower_arch_only" if jaw == "upper" else r},
    }


def edentulous_unknown() -> dict:
    """Phase 1 does not assess edentulism: the state is null with a reason, never an asserted 'none'."""
    r = "not_implemented_in_this_version"
    return {"state": None, "ridge_crest": None, "ridge_profile": None, "saddles": [], "kennedy": None,
            "surveying": None, "denture_landmarks": [], "vibrating_line": None,
            "null_reasons": {"state": r, "ridge_crest": r, "ridge_profile": r, "kennedy": r,
                             "surveying": "not_requested", "vibrating_line": "not_derivable_from_scan"}}


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def _obb(P: np.ndarray) -> dict:
    c = P.mean(0)
    if len(P) < 4:
        return {"center": c.tolist(), "axes": np.eye(3).tolist(), "half_extents": [0.0, 0.0, 0.0]}
    _, vecs = np.linalg.eigh(np.cov((P - c).T))
    axes = vecs[:, ::-1].T                          # rows = principal axes, largest first
    if np.linalg.det(axes) < 0:
        axes[2] = -axes[2]
    q = (P - c) @ axes.T
    lo, hi = q.min(0), q.max(0)
    center = c + ((lo + hi) / 2) @ axes
    return {"center": center.tolist(), "axes": axes.tolist(), "half_extents": ((hi - lo) / 2).tolist()}


# --------------------------------------------------------------------------- flags from v1 reports
_FLAG_RULES = [
    (re.compile(r"^low confidence on tooth (\d+)"), "low_tooth_confidence", "tooth"),
    (re.compile(r"^numbering changed automatically"), "numbering_uncertain", "scan"),
    (re.compile(r"^numbering uncertain"), "numbering_uncertain", "scan"),
    (re.compile(r"^last molars tidied"), "numbering_uncertain", "scan"),        # G-56: a tooth taken away
    (re.compile(r"^numbering: "), "arch_order_violation", "scan"),
    (re.compile(r"^label split across separate regions"), "split_label", "scan"),
    (re.compile(r"^orientation: (occlusal direction uncertain|could not find incisors)"), "orientation_uncertain", "scan"),
    (re.compile(r"^orientation: unusual arch width"), "unusual_arch_size", "scan"),
    (re.compile(r"^orientation: arch is far from symmetric"), "arch_asymmetric", "scan"),
    (re.compile(r"^orientation: frame was left-handed"), "chirality_conflict", "scan"),
    (re.compile(r"^only (\d+) teeth found"), "few_teeth", "scan"),
]


def map_v1_flags(flags: list[str], instance_of_code: dict) -> list[dict]:
    """Free-text aligner-seg flags -> closed flag codes (D-25, D-27); unknown text is kept, never dropped."""
    out = []
    for text in flags or []:
        text = str(text)[:300]
        for rx, code, target in _FLAG_RULES:
            m = rx.match(text)
            if not m:
                continue
            tg = "scan"
            if target == "tooth" and int(m.group(1)) in instance_of_code:
                tg = {"tooth": instance_of_code[int(m.group(1))]}
            out.append({"code": code, "target": tg, "severity": "review", "reason": scrub(text)})
            break
        else:
            out.append({"code": "unmapped_v1_flag", "target": "scan", "severity": "review", "reason": scrub(text)})
    return out


# --------------------------------------------------------------------------- builder
def _orientation_block(quality: dict, candidate_poses: int, uncertain: bool) -> dict:
    method = str(quality.get("occlusal_method") or "unknown")
    occl_ok = not bool(quality.get("occlusal_uncertain", False))
    front_ok = bool(quality.get("front_checks_agree", True))
    return {"method": f"aligner-seg canonical ({method})",
            "cues": [{"name": f"occlusal:{method}", "agrees": occl_ok},
                     {"name": "anterior:incisor_strip_vs_arch_shape", "agrees": front_ok}],
            "cues_agree": occl_ok and front_ok, "candidate_poses": int(candidate_poses), "uncertain": bool(uncertain)}


def build(*, scan_id: str, jaw: str, V, F, labels, face_labels=None, frame=None, scale_to_mm: float | None = 1.0,
          units: str | None = "mm", units_null_reason: str = "not_detected", mesh_format: str = "ply", welded: bool = False, colour_present: bool = False,
          status: str = "auto", tags=(), annotation: dict | None = None, deferred_reason: str | None = None,
          tooth_confidence: dict | None = None, flags: list[dict] | None = None, auto_fixes=(),
          candidate_poses: int = 1, orientation_uncertain: bool = False, model: dict | None = None,
          config: dict | None = None, input_sha256: str | None = None, runtime_s: float = 0.0,
          device: str = "cpu", seed: int | None = None, crown_files: dict | None = None,
          object_files: dict | None = None, mesh_null_reason: str = "not_applicable",
          scene_type: str | None = None, partial: bool | None = None, repairs=None, components: dict | None = None,
          unmeasured: str = "not_implemented_in_this_version", second_route: dict | None = None,
          second_route_null_reason: str = "not_requested") -> dict:
    """Assemble and validate a dental-seg 2.0 document (geometry already in millimetres). Free text from
    outside (flag reasons, auto-fixes, model name and licence note) is scrubbed of dates (D-06).

    ``scene_type``, ``partial``, ``repairs`` and ``components`` are what the caller measured; one left as None is
    written null with the reason ``unmeasured`` - a document claims nothing it did not measure (audit P2-03,
    schema draft 4): a refusal passes ``not_applicable``, an import the default.

    ``crown_files`` / ``object_files``: ``{tooth code | object id: {file, sha256}}`` of exported meshes (OUT-51);
    None means not requested; given, a tooth or object without an entry is null with ``mesh_null_reason``
    (``not_applicable``: no face of its own; ``scan_deferred``: a deferred labelling exports nothing).

    ``second_route``: ``{name, sha256, licence_note, agrees}`` of the optional second network (G-49, schema draft
    5); without one it is null with ``second_route_null_reason`` - ``not_requested`` when the option was off,
    ``not_applicable`` for a refusal or an import. A disagreement carries the flag ``second_route_disagrees``."""
    check_scan_id(scan_id)
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    labels = np.asarray(labels, dtype=np.int64)
    bad = sorted({int(c) for c in np.unique(labels) if not cv.is_valid_code(c)})
    if bad:
        raise ValueError(f"invalid label codes {bad[:10]}")
    if face_labels is None:
        face_labels = vertex_to_face_labels(F, labels)
    face_labels = np.asarray(face_labels, dtype=np.int64)
    tooth_codes = sorted(int(c) for c in np.unique(labels) if cv.is_tooth(c))
    iid = {c: k for k, c in enumerate(tooth_codes, start=1)}
    inst = np.zeros(len(labels), dtype=np.int64)
    finst = np.zeros(len(face_labels), dtype=np.int64)
    for c, k in iid.items():
        inst[labels == c] = k
        finst[face_labels == c] = k
    obj_mask_v, obj_mask_f = labels == cv.OBJECT, face_labels == cv.OBJECT
    oinst = obj_mask_v.astype(np.int64)
    foinst = obj_mask_f.astype(np.int64)
    flags = [dict(f, reason=scrub(f.get("reason", ""))) for f in (flags or [])]
    if model is not None:
        model = dict(model, name=scrub(model.get("name", ""), 120), licence_note=scrub(model.get("licence_note", ""), 1000))
    if second_route is not None:              # draft 5 (G-49, D-88): the optional second network and its verdict
        second_route = {"name": scrub(second_route.get("name", ""), 120), "sha256": second_route["sha256"],
                        "licence_note": scrub(second_route.get("licence_note", ""), 1000),
                        "agrees": bool(second_route["agrees"])}
    tooth_flags = {k: [] for k in iid.values()}
    for f in flags:
        if isinstance(f["target"], dict) and "tooth" in f["target"]:
            tooth_flags.setdefault(f["target"]["tooth"], []).append(f["code"])
    teeth = []
    for c in tooth_codes:
        P = V[labels == c]
        conf = (tooth_confidence or {}).get(c)
        reasons = {"closed_crown": "not_implemented_in_this_version", "frame": "requires_landmarks",
                   "surfaces": "not_implemented_in_this_version", "gingival_margin": "not_implemented_in_this_version",
                   "zenith": "requires_landmarks", "long_axis_crown": "requires_landmarks",
                   "preparation": "not_implemented_in_this_version",
                   "eruption": "not_implemented_in_this_version", "restoration": "not_implemented_in_this_version"}
        sup = cv.is_supernumerary(c)
        reasons["fdi" if sup else "nearest_fdi"] = "supernumerary" if sup else "not_applicable"
        crown = (crown_files or {}).get(c)
        if crown is None:                         # exported, but the tooth has no face of its own: nothing to write
            reasons["crown_mesh"] = "not_requested" if crown_files is None else mesh_null_reason
        teeth.append({
            "instance_id": iid[c], "code": c, "fdi": cv.fdi_designation(c), "nearest_fdi": cv.nearest_fdi(c),
            "position": cv.position(c, jaw), "dentition": cv.dentition(c), "eruption": None, "restoration": None,
            "supernumerary": sup, "mesial_direction": cv.mesial_direction(c),
            "confidence": ({"value": float(conf), "calibrated": False, "null_reasons": {}} if conf is not None else
                           {"value": None, "calibrated": False,
                            "null_reasons": {"value": "not_applicable" if status in ("labeled", "reviewed")
                                             else "not_calibrated"}}),
            "centroid": P.mean(0).tolist(), "obb": _obb(P), "crown_mesh": crown, "closed_crown": None,
            "mesiodistal_width_mm": _metric_null("MP-TOOTH-MD-WIDTH", "requires_landmarks"),
            "crown_height_mm": _metric_null("MP-TOOTH-CROWN-HEIGHT", "requires_landmarks"),
            "frame": None, "surfaces": None, "gingival_margin": None, "zenith": None, "contacts": [], "landmarks": [],
            "long_axis_crown": None, "preparation": None, "covered_by_objects": [],
            "flags": sorted(set(tooth_flags.get(iid[c], []))), "null_reasons": reasons,
        })
    objects = []
    if obj_mask_v.any():
        P = V[obj_mask_v]
        omesh = (object_files or {}).get(1)                 # OUT-51 (D-89): its STL when the meshes were exported
        objects.append({"object_id": 1, "type": "removable_prosthesis" if "denture" in tags else "other",
                        "subtype": None, "attached_to_teeth": [], "bbox": {"min": P.min(0).tolist(), "max": P.max(0).tolist()},
                        "axis": None, "confidence": {"value": None, "calibrated": False,
                                                      "null_reasons": {"value": "not_applicable"}},
                        "mesh": omesh, "null_reasons": {"subtype": "not_applicable",
                                                        "axis": "not_implemented_in_this_version"}
                                                       | ({} if omesh else {"mesh": "not_requested" if object_files is None
                                                                             else mesh_null_reason})})
    regions = [{"code": c, "name": cv.REGIONS[c], "face_count": int((face_labels == c).sum())}
               for c in sorted(cv.REGIONS) if (face_labels == c).any()]
    if not teeth and not any(f["code"] == "no_teeth_detected" for f in flags):
        flags.append({"code": "no_teeth_detected", "target": "scan", "severity": "review",
                      "reason": "no tooth found on an arch that is not declared edentulous"})
    if orientation_uncertain and not any(f["code"] == "orientation_uncertain" for f in flags):
        flags.append({"code": "orientation_uncertain", "target": "scan", "severity": "review",
                      "reason": "no candidate pose was clearly more plausible"})
    quality = frame.quality if frame is not None else {}
    if frame is not None:
        T = frame.matrix()
        Rm = T[:3, :3]
        inv = np.eye(4)
        inv[:3, :3] = Rm.T
        inv[:3, 3] = frame.center
        to_c, from_c = T.tolist(), inv.tolist()
    else:
        to_c = from_c = np.eye(4).tolist()
    tags = sorted(set(tags))
    if deferred_reason and "deferred" not in tags:
        tags.append("deferred")
    meta_reasons = {} if deferred_reason else {"deferred_reason": "not_applicable"}
    if annotation is None:
        meta_reasons["annotation"] = "not_applicable"
    doc = {
        "schema": SCHEMA, "schema_draft": SCHEMA_DRAFT, "scan_id": scan_id, "id_patient": patient_of(scan_id),
        "jaw": jaw, "labels": labels.tolist(), "instances": inst.tolist(), "face_labels": face_labels.tolist(),
        "object_instances": oinst.tolist(), "face_instances": finst.tolist(), "face_object_instances": foinst.tolist(),
        "tags": tags,
        "meta": {"status": status, "prosthesis_code": 99, "producer": {"tool": "dental-seg", "version": __version__},
                 "deferred_reason": deferred_reason, "annotation": annotation, "null_reasons": meta_reasons},
        "mesh": {"format": mesh_format, "units_detected": units,
                 "scale_to_mm": float(scale_to_mm) if units is not None else None,
                 "rescaled": units not in (None, "mm"), "n_vertices": int(len(V)), "n_faces": int(len(F)),
                 "welded": bool(welded),
                 "vertex_map": None, "components": components,
                 "added_geometry": {"faces": 0, "file": None}, "colour_present": bool(colour_present),
                 "null_reasons": {"vertex_map": "not_applicable",          # identity: no vertex is removed or moved
                                  "added_geometry.file": "not_applicable"}
                                 | ({} if units is not None else {"units_detected": units_null_reason,
                                                                  "scale_to_mm": units_null_reason})
                                 | ({} if components is not None else {"components": unmeasured})},
        "frames": {"to_canonical": to_c, "from_canonical": from_c,
                   "side_table_version": cv.side_table()["version"],
                   "orientation": _orientation_block(quality, candidate_poses, orientation_uncertain)},
        "scene": {"scene_type": scene_type, "edentulous": None,
                  "partial": None if partial is None else bool(partial), "processed_by_software": None,
                  "null_reasons": {"edentulous": "not_implemented_in_this_version",
                                   "processed_by_software": "not_implemented_in_this_version"}
                                  | ({} if scene_type is not None else {"scene_type": unmeasured})
                                  | ({} if partial is not None else {"partial": unmeasured})},
        "per_vertex": {"probability": None, "uncertain": None,
                       "null_reasons": {"probability": "not_implemented_in_this_version",
                                        "uncertain": "not_implemented_in_this_version"}},
        "teeth": teeth, "objects": objects, "regions": regions,
        "arch": empty_arch(jaw), "edentulous": edentulous_unknown(), "occlusion": None, "longitudinal": None,
        "quality": {"confidence_scan": {"value": None, "calibrated": False, "null_reasons": {"value": "not_calibrated"}},
                    "bad_scan_definition": {"spill_gingival_mm": SPILL_GINGIVAL_MM,
                                            "spill_interproximal_mm": SPILL_INTERPROXIMAL_MM, "provisional": True},
                    "flags": flags,
                    "repairs": None if repairs is None else [{"op": str(r["op"]), "count": int(r["count"])}
                                                             for r in repairs],
                    "auto_fixes": [{"op": "aligner-seg", "detail": scrub(x)}
                                                                  for x in auto_fixes]},
        "provenance": {"input_sha256": input_sha256 or "0" * 64, "code_version": __version__,
                       "model": model, "config_sha256": sha256_json(config or {}), "second_route": second_route,
                       "runtime_s": float(runtime_s), "device": device, "seed": seed,
                       "null_reasons": ({} if model is not None else {"model": "not_applicable"}) |
                                       ({} if seed is not None else {"seed": "not_applicable"}) |
                                       ({} if second_route is not None else {"second_route": second_route_null_reason})},
        "null_reasons": {"occlusion": "single_arch_document", "longitudinal": "no_previous_visit"}
                        | ({} if repairs is not None else {"quality.repairs": unmeasured}),
    }
    if input_sha256 is None:
        doc["provenance"]["input_sha256"] = hashlib.sha256(V.tobytes() + F.tobytes()).hexdigest()
    errors, _ = validate(doc)
    if errors:
        raise DocumentInvalid(f"{scan_id}: {errors[:3]}")
    return doc


# --------------------------------------------------------------------------- v1 in / out
def to_v1(doc: dict) -> dict:
    """aligner-seg v1 view of a 2.0 document: codes down-mapped, labeler-style instances, no dates (D-06)."""
    labels = [v1_code(c) for c in doc["labels"]]
    face = [v1_code(c) for c in doc["face_labels"]]
    present = sorted({c for c in labels if c not in (0, 99)})
    rank = {c: k for k, c in enumerate(present, start=1)}
    meta = {"status": doc["meta"]["status"], "prosthesis_code": 99, "tool": "dental-seg v1 export",
            "version": __version__, "source_schema": doc["schema"], "n_vertices": doc["mesh"]["n_vertices"],
            "n_faces": doc["mesh"]["n_faces"]}
    ann = doc["meta"].get("annotation")
    if ann:
        meta.update({k: ann[k] for k in ("labeler", "active_seconds", "edited_vertices") if ann.get(k) is not None})
    return {"id_patient": doc["id_patient"], "jaw": doc["jaw"], "labels": labels,
            "instances": [rank.get(c, 0) for c in labels], "face_labels": face, "tags": list(doc["tags"]), "meta": meta}


def from_v1(v1: dict, V, F, *, scan_id: str, frame=None, mesh_format: str = "ply", welded: bool = False,
            input_sha256: str | None = None, status_if_missing: str | None = None,
            min_active_seconds_unedited: float | None = None) -> dict:
    """A v1 labels JSON (labeler, prelabel or Teeth3DS+) and its mesh -> 2.0 (face labels derived if absent, D-03).

    The status is never guessed: a file without ``meta.status`` (aligner-seg ``predict`` before Phase 1, plain
    datasets) needs ``status_if_missing``; an unedited ``labeled`` file becomes ``auto`` as in ``collect``
    (CONV-11, D-32)."""
    from alignerseg.collect import effective_status
    from alignerseg.fdi import normalize_jaw

    check_scan_id(scan_id)
    jaw = normalize_jaw(v1.get("jaw") or jaw_from_name(scan_id) or "")
    labels = np.asarray(v1["labels"], dtype=np.int64)
    if len(labels) != len(V):
        raise ValueError(f"{len(labels)} labels for {len(V)} vertices")
    meta = v1.get("meta") if isinstance(v1.get("meta"), dict) else {}
    if not str(meta.get("status") or ""):
        if status_if_missing is None:
            raise ValueError("the labels file has no meta.status: state whether it holds human labels (labeled, "
                             "reviewed) or model output (auto)")
        meta = dict(meta, status=status_if_missing)
    status, _ = effective_status(meta, min_active_seconds_unedited)
    if status not in ("auto", "draft", "labeled", "reviewed"):
        raise ValueError(f"unknown label status {status!r}")
    ann = None
    if any(k in meta for k in ("labeler", "active_seconds", "edited_vertices")):
        ann = {"labeler": str(meta.get("labeler") or "")[:24] or None,
               "active_seconds": float(meta["active_seconds"]) if meta.get("active_seconds") not in (None, "") else None,
               "edited_vertices": int(meta["edited_vertices"]) if meta.get("edited_vertices") not in (None, "") else None,
               "tool_version": str(meta.get("version") or "")[:16] or None}
        ann["null_reasons"] = {k: "not_applicable" for k, v in ann.items() if v is None}
    tags = [t for t in (v1.get("tags") or []) if t in ("bridge", "implant", "denture", "partial", "attachments",
                                                       "retainer", "deferred")]
    deferred = "primary_or_supernumerary" if "deferred" in tags else None
    if frame is None:
        from alignerseg.canonical import estimate_frame
        from alignerseg.geometry import clean_mesh

        Vc, Fc, _, _ = clean_mesh(np.asarray(V, float), np.asarray(F, np.int64))
        frame = estimate_frame(Vc, Fc)
    return build(scan_id=scan_id, jaw=jaw, V=V, F=F, labels=labels, face_labels=v1.get("face_labels"),
                 frame=frame, mesh_format=mesh_format, welded=welded, status=status, tags=tags, annotation=ann,
                 deferred_reason=deferred, input_sha256=input_sha256, second_route_null_reason="not_applicable")


def write(doc: dict, out_dir, v1: bool = True) -> dict:
    """Write ``<scan_id>.json`` (2.0) and ``<scan_id>.v1.json``; returns the paths."""
    errors, _ = validate(doc)
    if errors:
        raise DocumentInvalid(f"{doc.get('scan_id')}: {errors[:3]}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {"v2": out / f"{doc['scan_id']}.json"}
    paths["v2"].write_text(json.dumps(doc), encoding="utf-8")
    if v1:
        paths["v1"] = out / f"{doc['scan_id']}.v1.json"
        paths["v1"].write_text(json.dumps(to_v1(doc)), encoding="utf-8")
    return paths
