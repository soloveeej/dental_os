"""Provenance of every output (R-GEN-06, R-MIG-08).

Each JSON output carries its format version (``schema_version``), the study and patient IDs, the state of this
version's validation (``validation``: dental-ct audit of 17.11.2026, P1-07) and a ``provenance`` block: software
version, mode, sha256 of the input volume and label map (of the voxel data and geometry, so the hash does not depend
on how a file was compressed), the model's weights when a model made the label map, sha256 of each configuration file
and the state of every parameter.  The planner exports are refused without these fields (``require``), and so is one
whose ``validation`` is not exactly v0's.  No time stamp: the same inputs give the same output (phase 2, section 11).
"""

from __future__ import annotations

import hashlib
from importlib import metadata
from pathlib import Path

import numpy as np
import SimpleITK as sitk

from .ids import StudyId
from .params import Params, Reasons

# the two planner files have different structures, so different names (dental-ct audit of 17.11.2026, P2-12)
SCHEMA = {"analysis": "ct_analysis.v0.2", "planner": "planner_export.v1",
          "planner_scan_frame": "planner_scan_frame.v1", "segmentation": "ct_segmentation.v0.2",
          "fusion": "ct_fusion.v0.2"}
MODES = ("clinical", "research")
RUO = "Research use only"
# the state of this version's validation, in every JSON output (dental-ct audit of 17.11.2026, P1-07): what the HTML
# report says, a planner or a script reading a file sees too.  v0 is validated nowhere: its segmentation and numbers
# were not checked on clinic studies (phase 4 is not approved), its numbers have no uncertainty interval, and no viewer
# tracks whether a doctor looked through the whole volume.
VALIDATION = {
    "state": "not_validated",
    "for_clinical_decisions": False,              # OQ10 a
    "validated_on_sirona": False,                 # R-SEG-10: lifted only by a validation record in the model registry
    "uncertainty_intervals": False,               # R-MEAS-03 (v1)
    "volume_review_recorded": False,              # R-REV-12: no record that a doctor looked through the whole
}                                                 # volume - v0 has no viewer that keeps one
# QA checks of phase 2, section 3 that this release does not run yet (stage 5(a)): said in every output, so that a
# missing warning is not read as a passed check (repo rule 6)
QA_NOT_RUN = ("integrity", "modality", "device", "voxel", "coverage", "metal", "image_quality",
              "out_of_distribution")    # R-QA-15: no detector yet (an unknown age is not marked either, m10)


class ProvenanceError(RuntimeError):
    pass


def software_version() -> str:
    try:
        return metadata.version("dental-ct")
    except metadata.PackageNotFoundError:
        return "unknown"


DIRECTION_DECIMALS = 5       # NIfTI rebuilds the direction from a float32 quaternion: up to ~3e-8 off


def image_digest(img: sitk.Image) -> str:
    """sha256 of the geometry and the voxel data of an image - the same before and after a NIfTI round trip.
    Spacing and origin are hashed in float32, the precision NIfTI keeps them in (rounding them to decimals is
    not stable for coordinates of 128 mm and more); the direction, which NIfTI stores as a quaternion, is
    rounded to ``DIRECTION_DECIMALS``."""
    h = hashlib.sha256()
    h.update(np.asarray(img.GetSize(), dtype=np.int64).tobytes())
    for v in (img.GetSpacing(), img.GetOrigin()):
        h.update((np.asarray(v, dtype=np.float32) + np.float32(0.0)).tobytes())
    h.update((np.asarray(img.GetDirection(), dtype=np.float64).round(DIRECTION_DECIMALS) + 0.0).tobytes())
    h.update(img.GetPixelIDTypeAsString().encode())
    h.update(np.ascontiguousarray(sitk.GetArrayViewFromImage(img)).tobytes())
    return h.hexdigest()


def file_digest(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):  # numeric: read buffer
            h.update(chunk)
    return h.hexdigest()


def build(sid: StudyId, P: Params, reasons: Reasons, *, mode: str, image: sitk.Image | None = None,
          labels: sitk.Image | None = None, model: dict | None = None, labels_source: str = "file",
          extra_inputs: dict | None = None, devices_sha256: str | None = None) -> dict:
    """The ``provenance`` block.  ``model``: ``{"sha256", "kind", "file", "device"}`` when a model made the
    label map (``labels_source="model"``); ``devices_sha256``: the device profiles in force (they decide whether
    left-right is trusted, m-6)."""
    if mode not in MODES:
        raise ProvenanceError(f"mode must be one of {MODES}")
    inputs = {}
    if image is not None:
        inputs["image_sha256"] = image_digest(image)
    if labels is not None:
        inputs["labels_sha256"] = image_digest(labels)
    inputs.update(extra_inputs or {})
    out = {"software": {"name": "dental-ct", "version": software_version()}, "mode": mode,
           "research_use_only": mode == "research", "labels_source": labels_source, "inputs": inputs,
           "model": model, "configs": {"thresholds.yaml": P.sha256, "reasons.yaml": reasons.sha256},
           "parameters": P.snapshot()}
    if devices_sha256:
        out["configs"]["devices"] = devices_sha256
    return out


def stamp(doc: dict, kind: str, sid: StudyId, prov: dict) -> dict:
    """Put format version, IDs and provenance at the top of an output document."""
    head = {"schema_version": SCHEMA[kind], "study_id": sid.study_id, "patient_pseudo_id": sid.patient_pseudo_id,
            "case_id": sid.case_id, "study_kind": sid.kind, "validation": dict(VALIDATION)}
    if prov.get("research_use_only"):
        head["research_use_only"] = RUO
    rest = {k: v for k, v in doc.items() if k not in head and k != "provenance"}
    return {**head, **rest, "provenance": prov}


def require(doc: dict, what: str) -> None:
    """Refuse an export without its provenance (R-GEN-06)."""
    missing = [k for k in ("schema_version", "study_id", "case_id", "provenance", "validation") if not doc.get(k)]
    val = doc.get("validation")
    if val is not None and not isinstance(val, dict):
        val = {}
        missing.append("validation (not an object)")
    val = val or {}
    # v0 is validated nowhere: a document that says otherwise is wrong, whoever wrote it (P1-07) - the same keys, the
    # same values of the same type (0 is not false), and nothing more (review of stage 4 of the audit, M4)
    wrong = [k for k, v in VALIDATION.items() if k in val and (type(val[k]) is not type(v) or val[k] != v)]
    missing += [f"validation.{k}" for k in VALIDATION if k not in val] + [f"validation.{k} (v0: {VALIDATION[k]})"
                                                                         for k in wrong]
    # a key of any type (a library call's dict, not JSON's) is named, never a TypeError (recheck of stage 4, F6)
    missing += [f"validation.{k} (not of v0)" for k in sorted(set(val) - set(VALIDATION), key=repr)]
    prov = doc.get("provenance") or {}
    for k in ("software", "mode", "inputs", "configs", "parameters"):
        if not prov.get(k):
            missing.append(f"provenance.{k}")
    if (prov.get("software") or {}).get("version") in (None, "", "unknown"):
        missing.append("provenance.software.version")
    inputs = prov.get("inputs") or {}
    for k in ("image_sha256", "labels_sha256"):
        if not inputs.get(k):
            missing.append(f"provenance.inputs.{k}")
    cfg = prov.get("configs") or {}
    if not cfg.get("thresholds.yaml"):
        missing.append("provenance.configs.thresholds.yaml")
    if prov.get("labels_source") in ("model", "edited_after_model") and not (prov.get("model") or {}).get("sha256"):
        missing.append("provenance.model.sha256")
    if missing:
        raise ProvenanceError(f"{what}: export refused, provenance or validation state incomplete: "
                              f"{', '.join(missing)}")


def model_info(seg_info: dict | None) -> tuple[dict | None, str]:
    """(model block, labels_source) from the ``info`` of ``predict.run_segmentation``."""
    if not seg_info or not seg_info.get("model_kind"):
        return None, "file"
    return ({"sha256": seg_info.get("model_sha256"), "kind": seg_info.get("model_kind"),
             "file": Path(str(seg_info.get("model") or "")).name or None,
             "folds": seg_info.get("folds"), "device": seg_info.get("device")}, "model")
