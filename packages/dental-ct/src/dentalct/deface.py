"""Defacing before a volume leaves the clinic, and the guard of the folder that leaves (R-ANON-02, R-ANON-03,
R-ANON-04; phase 2, sections 5 and 7.3; OQ16).

**Method (A36: no tool or study for CBCT exists, so our own soft-tissue masking).**  Every voxel outside the
segmented structures - teeth, jaws, canals, sinuses, airway and the rest of the label map - takes the volume's
lowest value (air): the skin, the lips, the nose and the face's soft tissue go, the voxels of every segmented
structure stay exactly as they were (V-07 asks for identical voxels in the region of the teeth and jaws).  No
margin is kept around the structures: a margin would be a number nobody has validated yet, and none is the most
protective choice.  Whether the face is really gone (72 surface renders, two raters) and whether the model segments
the defaced volume as before (Dice of teeth and jaws >= 0.999) is validation V-07, in the clinic: until it has
passed, the method is a candidate, and the volumes it makes are still personal data (GDPR recital 26; generative
models restore faces in part).

**The guard (``guard_share``).**  A folder may leave the clinic only when every volume in it has a sidecar that
says it was defaced - with the digest of these very voxels, so that a volume changed or swapped afterwards is
refused - and the folder holds no DICOM file, no identifier table of the clinic and no file the anonymiser or the
defacing does not write.  ``dentalct phi-audit`` runs it: every transfer starts with it.  A proxy that refuses
anything the guard has not passed is the next step of stage 5(a).
"""

from __future__ import annotations

import fnmatch
from pathlib import Path

import numpy as np
import SimpleITK as sitk

from . import provenance as PV
from . import volmeta

METHOD = ("segmentation mask: every voxel outside the segmented structures set to the volume's lowest value; "
          "no margin (candidate method, validation V-07 not done)")
PRIVATE_TABLES = ("ids.csv", "*_private.csv", "*mapping*.csv", "pairs.csv", "*_pairs.csv", "test_patients.txt")
PRIVATE_DIRS = ("ceph_pending",)
VOLUME_SUFFIXES = (".nii.gz", ".nii", ".nrrd", ".mha", ".mhd")
SHAREABLE = ("manifest_cbct.csv",)
DICOM_SUFFIXES = (".dcm", ".dicom")


class DefaceError(RuntimeError):
    """A refusal: the text names no file of the patient (only the study ID or the rule)."""


def deface(image: sitk.Image, labels: sitk.Image) -> tuple[sitk.Image, dict]:
    """The defaced volume and a report: what was kept (the segmented structures, voxel for voxel) and removed."""
    if image.GetSize() != labels.GetSize():
        raise DefaceError("the label map must lie on the volume's grid (segment this very volume first)")
    arr = sitk.GetArrayFromImage(image)
    keep = sitk.GetArrayViewFromImage(labels) > 0
    if not keep.any():
        raise DefaceError("the label map is empty: nothing to keep, nothing to deface by")
    floor = arr.min()
    out = np.where(keep, arr, floor).astype(arr.dtype)
    img = sitk.GetImageFromArray(out)
    img.CopyInformation(image)
    if not np.array_equal(out[keep], arr[keep]):          # the structures' voxels stay exactly as they were
        raise DefaceError("defacing changed a voxel of a segmented structure")
    report = {"method": METHOD, "kept_fraction": round(float(keep.mean()), 4),
              "changed_voxels": int(np.count_nonzero(out != arr)), "structures_voxels_identical": True,
              "fill_value": "lowest value of the volume"}
    return img, report


def labels_on_grid(labels: sitk.Image, image: sitk.Image) -> sitk.Image:
    """The label map on the volume's grid (nearest neighbour, in patient space): predict segments a resampled copy,
    the defacing works on the anonymised volume itself."""
    if labels.GetSize() == image.GetSize() and np.allclose(labels.GetSpacing(), image.GetSpacing()) and \
            np.allclose(labels.GetOrigin(), image.GetOrigin()) and np.allclose(labels.GetDirection(),
                                                                                image.GetDirection()):
        return labels
    return sitk.Resample(labels, image, sitk.Transform(), sitk.sitkNearestNeighbor, 0, labels.GetPixelID())


def defaced_sidecar(meta: dict | None, study_id: str, defaced: sitk.Image, labels: sitk.Image, report: dict) -> dict:
    """The sidecar of the defaced volume: the anonymiser's record with the defacing state (R-ANON-02)."""
    base = dict(meta or {"schema_version": volmeta.SCHEMA, "study_id": study_id})
    if base.get("study_id") != study_id:
        raise DefaceError("the sidecar belongs to another study")
    base["deidentification"] = {**(base.get("deidentification") or {}), "defaced": True,
                                "recognizable_visual_features": "NO", "defacing": {
                                    "method": report["method"], "volume_sha256": PV.image_digest(defaced),
                                    "labels_sha256": PV.image_digest(labels), "validation": "V-07 not done"}}
    return base


# ----------------------------------------------------------------------------------------------
# The guard of a folder before it leaves the clinic
# ----------------------------------------------------------------------------------------------

def _shown(rel: Path, k: int) -> str:
    """How a refusal names a file: as it is when every part of its path is a study ID, a shareable name or a rule's
    name; otherwise by its number in the listing - a raw name may be a patient's (repo rule 4)."""
    from .ids import CLINIC, PHANTOM

    def ok(part: str) -> bool:
        stem = part.split(".")[0]
        base = stem
        for suf in ("_labels", "_orientation", "_image", "_segmentation"):
            base = base.removesuffix(suf)
        return bool(CLINIC.match(base) or PHANTOM.match(base.replace("phantom-", "phantom:", 1))) or \
            part.lower() in SHAREABLE + PRIVATE_DIRS or any(fnmatch.fnmatch(part.lower(), x) for x in PRIVATE_TABLES)
    return rel.as_posix() if all(ok(x) for x in rel.parts) else f"file {k} of the folder (its name is not a study ID)"


def _is_volume(p: Path) -> bool:
    return p.name.lower().endswith(VOLUME_SUFFIXES)


def guard_share(folder) -> list[str]:
    """Problems that stop the folder from leaving the clinic (empty list = may leave).  Each line names the file
    by its place in the folder - the anonymiser's names, never a patient's."""
    folder = Path(folder)
    problems = []
    for k, p in enumerate(sorted(folder.rglob("*")), 1):
        rel = _shown(p.relative_to(folder), k)
        if any(part.lower() in PRIVATE_DIRS for part in p.relative_to(folder).parts):
            problems.append(f"{rel}: a folder of copies not yet checked - never leaves the clinic")
            continue
        if p.is_dir():
            continue
        name = p.name.lower()
        if any(fnmatch.fnmatch(name, pat) for pat in PRIVATE_TABLES):
            problems.append(f"{rel}: an identifier table of the clinic (R-ANON-04)")
        elif name.endswith(DICOM_SUFFIXES) or _looks_like_dicom(p):
            problems.append(f"{rel}: a DICOM file - only the anonymiser's NIfTI volumes leave")
        elif _is_volume(p):
            problems += _volume_problems(p, rel)
        elif name.endswith(".json"):
            if _is_sidecar(p):
                continue
            problems.append(f"{rel}: not a file the anonymiser or defacing writes")
        elif name in SHAREABLE:
            continue
        else:
            problems.append(f"{rel}: not a file the anonymiser or defacing writes")
    return problems


def _volume_problems(p: Path, rel: str) -> list[str]:
    from .ids import StudyIdError, study_id_from_path

    try:
        sid = study_id_from_path(p)
    except StudyIdError:
        return [f"{rel}: not named by a study ID (raw names never leave)"]
    meta = volmeta.read_sidecar(p)
    if meta is None or meta.get("study_id") != sid.study_id:
        return [f"{rel}: no sidecar of this study next to it"]
    d = meta.get("deidentification") or {}
    if d.get("defaced") is not True or d.get("recognizable_visual_features") != "NO":
        return [f"{rel}: not defaced (R-ANON-02): run dentalct deface first"]
    labels = p.name.lower().split(".")[0].endswith("_labels")
    want = (d.get("defacing") or {}).get("labels_sha256" if labels else "volume_sha256")
    try:
        got = PV.image_digest(sitk.ReadImage(str(p)))
    except RuntimeError:
        return [f"{rel}: unreadable volume"]
    if not want or got != want:
        return [f"{rel}: the voxels differ from the defaced volume (or its label map) the sidecar names"]
    return []


def _is_sidecar(p: Path) -> bool:
    import json

    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return False
    return isinstance(doc, dict) and doc.get("schema_version") == volmeta.SCHEMA


def _looks_like_dicom(p: Path) -> bool:
    try:
        with open(p, "rb") as fh:
            head = fh.read(132)
        return len(head) >= 132 and head[128:132] == b"DICM"
    except OSError:
        return False
